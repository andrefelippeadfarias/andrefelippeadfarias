"""Checklist FW: firewall (ufw e nftables) e portas publicadas pelo Docker."""
from __future__ import annotations

from guardiao import higiene
from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)

AVISO_FW = ("Antes de ligar o firewall, libere TODAS as portas que o público usa: a do SSH (22 ou a sua) e, "
            "se este servidor tem site, a 80 e a 443. Quem liga o firewall só com o SSH liberado tira os sites "
            "do ar. Mantenha a sessão atual aberta e teste numa SEGUNDA janela (o SSH e o site) antes de fechar "
            "a primeira.")

_LIBERAR = ["sudo ufw allow 22/tcp (troque 22 pela porta do seu SSH, se for outra)",
            "Se este servidor tem site: sudo ufw allow 80/tcp e depois sudo ufw allow 443/tcp",
            "Libere do mesmo jeito cada outra porta que o público precisa alcançar "
            "(a lista aparece no resultado desta verificação)"]
_VER_PORTAS = ("Veja o que este servidor atende para fora: sudo guardiao linha-de-base mostrar "
               "(seção \"Portas abertas para fora\") ou sudo ss -tulnH")
_MAX_PORTAS = 12


def _portas_publicas(foto) -> str:
    """Detalhe com as portas que hoje atendem para fora (fato `escuta`), ou "" sem o fato."""
    if not foto.coletado("escuta"):
        return ""
    portas = sorted({(f.dados["porta"], f.dados["proto"]) for f in foto.de("escuta")
                     if f.dados["alcance"] in higiene.ALCANCES_PUBLICOS})
    if not portas:
        return ""
    nomes = [f"{p}/{proto}" for p, proto in portas]
    texto = ", ".join(nomes[:_MAX_PORTAS])
    if len(nomes) > _MAX_PORTAS:
        texto += f" e mais {len(nomes) - _MAX_PORTAS}"
    return f"portas que hoje atendem para fora: {texto}. Libere as que o público usa antes de ligar."


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


def _com_firewall(id_, esperado, decide, portas=False):
    """Verificação sobre o fato único `firewall`; `decide(dados)` devolve (veredito, encontrado)."""
    def corpo(foto, cfg, base):
        falta = fb.sem_dado(id_, foto, "firewall")
        if falta:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=falta.detalhe)
        fato = foto.um("firewall")
        if fato is None:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.AUSENTE)
        veredito, encontrado = decide(fato.dados)
        if veredito == "erro":
            return fb.resultado(id_, "erro", encontrado, esperado, fb.SEM_SABER)
        if veredito == "falhou" and portas:
            return fb.resultado(id_, veredito, encontrado, esperado, _portas_publicas(foto))
        return fb.resultado(id_, veredito, encontrado, esperado)
    return _protegido(id_, esperado, corpo)


def _fw_01(d):
    if d["ufw_ativo"] is True:
        return "passou", "ufw ativo"
    if d["entrada_padrao"] == "descarta":
        return "passou", "nftables descarta a entrada por padrão"
    if d["entrada_padrao"] == "desconhecida" and d["ufw_ativo"] is None and d["ufw_instalado"]:
        return "erro", ""
    if not d["ufw_instalado"]:
        return "falhou", "ufw não instalado e entrada aceita"
    return "falhou", "ufw inativo"


verificar_fw_01 = _com_firewall("FW-01", "ufw ativo, ou nftables descartando a entrada", _fw_01, portas=True)


def _fw_02(d):
    if d["ufw_ativo"] is True and d["ufw_entrada"] in ("deny", "reject"):
        return "passou", f"ufw: {d['ufw_entrada']}"
    if d["entrada_padrao"] == "descarta":
        return "passou", "nftables: descarta"
    if d["entrada_padrao"] == "desconhecida" and d["ufw_entrada"] is None:
        return "erro", ""
    return "falhou", f"ufw: {d['ufw_entrada'] or '?'}; kernel: {d['entrada_padrao']}"


verificar_fw_02 = _com_firewall("FW-02", "deny ou reject", _fw_02, portas=True)


def _fw_03(d):
    if d["ufw_ativo"] is not True:
        return "nao_se_aplica", "ufw inativo"
    if d["ufw_ipv6"] is None:
        return "erro", ""
    return ("passou", "IPV6=yes") if d["ufw_ipv6"] else ("falhou", "IPV6=no")


verificar_fw_03 = _com_firewall("FW-03", "IPV6=yes em /etc/default/ufw", _fw_03, portas=True)


def _fw_06(d):
    if d["ufw_ativo"] is not True:
        return "nao_se_aplica", "ufw inativo"
    if d["ufw_registro"] is None:
        return "erro", ""
    return ("passou", "ligado") if d["ufw_registro"] else ("falhou", "desligado")


verificar_fw_06 = _com_firewall("FW-06", "logging ligado", _fw_06)


def _cobre(portas, porta: int) -> bool:
    if not portas:
        return True
    for p in portas:
        inicio, _, fim = str(p).partition(":")
        if int(inicio) <= porta <= int(fim or inicio):
            return True
    return False


def _portas_ssh(foto, cfg):
    servico = foto.um("ssh_servico") if foto.coletado("ssh_servico") else None
    if servico is not None and servico.dados["portas"]:
        return set(servico.dados["portas"])
    return set(cfg["ssh"]["portas"])


def _verificar_fw_04(foto, cfg, base):
    esperado = "limit, ou allow só de origens conhecidas"
    falta = fb.sem_dado("FW-04", foto, "ufw_regra")
    if falta:
        return fb.resultado("FW-04", "erro", esperado=esperado, detalhe=falta.detalhe)
    portas = _portas_ssh(foto, cfg)
    regras = [f.dados for f in foto.de("ufw_regra")
              if f.dados["direcao"] == "in" and f.dados["proto"] in ("tcp", "qualquer")
              and f.dados["acao"] in ("allow", "limit") and any(_cobre(f.dados["portas"], p) for p in portas)]
    if not regras:
        return fb.resultado("FW-04", "nao_se_aplica", "nenhuma regra libera o SSH", esperado)
    abertas = [r["para"] for r in regras if r["acao"] == "allow" and r["qualquer_origem"]]
    if abertas:
        return fb.resultado("FW-04", "falhou", "allow de qualquer origem: " + ", ".join(abertas[:5]), esperado)
    return fb.resultado("FW-04", "passou", f"{len(regras)} regras conferidas", esperado)


verificar_fw_04 = _protegido("FW-04", "limit, ou allow só de origens conhecidas", _verificar_fw_04)

verificar_fw_05 = fb.nenhum(
    "FW-05", "ufw_regra",
    lambda d, c, b: d["direcao"] == "in" and d["acao"] == "allow" and d["qualquer_origem"] and not d["portas"],
    "nenhuma regra 'allow' de qualquer origem para todas as portas",
    lambda f: f"{f.dados['para']} de {f.dados['de']}")


def _verificar_fw_07(foto, cfg, base):
    esperado = "nft disponível e firewall capaz"
    falta = fb.sem_dado("FW-07", foto, "firewall")
    if falta:
        return fb.resultado("FW-07", "erro", esperado=esperado, detalhe=falta.detalhe)
    fato = foto.um("firewall")
    if fato is None:
        return fb.resultado("FW-07", "erro", esperado=esperado, detalhe=fb.AUSENTE)
    if fato.dados["nft_disponivel"] is not True:
        return fb.resultado("FW-07", "falhou", "comando nft não respondeu", esperado)
    proprio = foto.um("guardiao") if foto.coletado("guardiao") else None
    if proprio is not None and proprio.dados["firewall_capaz"] is not True:
        return fb.resultado("FW-07", "falhou", "nft responde, mas faltam módulos do kernel", esperado)
    return fb.resultado("FW-07", "passou", "nft disponível", esperado)


verificar_fw_07 = _protegido("FW-07", "nft disponível e firewall capaz", _verificar_fw_07)


def _alcancavel(publicada: str) -> bool:
    _, ip, _ = publicada.split("/")
    return higiene.alcance(ip) != "loopback"


def _fw_08_com_base(foto, cfg, base):
    esperado = "só portas já aprovadas na linha de base"
    conhecidas = set()
    for dados in (base.get("conteiner") or {}).values():
        conhecidas.update(dados["publicadas"])
    novas = sorted({p for f in foto.de("conteiner") for p in f.dados["publicadas"]
                    if p not in conhecidas and _alcancavel(p)})
    if novas:
        return fb.resultado("FW-08", "falhou", ", ".join(novas[:5]) + f" ({len(novas)} no total)", esperado)
    return fb.resultado("FW-08", "passou", f"{len(foto.de('conteiner'))} contêineres conferidos", esperado)


_fw_08 = fb.com_base("FW-08", "conteiner", _fw_08_com_base)


def verificar_fw_08(foto, cfg, base):
    if foto.coletado("docker"):
        docker = foto.um("docker")
        if docker is not None and docker.dados.get("estado") in ("ausente", "desligado"):
            return fb.resultado("FW-08", "nao_se_aplica", f"Docker {docker.dados['estado']}")
    return _fw_08(foto, cfg, base)


VERIFICACOES = {
    "FW-01": verificar_fw_01,
    "FW-02": verificar_fw_02,
    "FW-03": verificar_fw_03,
    "FW-04": verificar_fw_04,
    "FW-05": verificar_fw_05,
    "FW-06": verificar_fw_06,
    "FW-07": verificar_fw_07,
    "FW-08": verificar_fw_08,
}

CORRECOES = {
    "FW-01": {
        "motivo": "Sem firewall, todo serviço que escuta na rede fica exposto para a internet inteira.",
        "passos": ["sudo apt install -y ufw", _VER_PORTAS, *_LIBERAR,
                   "sudo ufw default deny incoming", "sudo ufw default allow outgoing",
                   "sudo ufw enable",
                   "Para conferir: sudo ufw status verbose, e abra o site no navegador"],
        "aviso": AVISO_FW,
    },
    "FW-02": {
        "motivo": "Negar a entrada por padrão faz que só passem as portas que você liberou de propósito.",
        "passos": [_VER_PORTAS, *_LIBERAR,
                   "sudo ufw default deny incoming", "sudo ufw reload",
                   "Para conferir: sudo ufw status verbose (deve mostrar 'deny (incoming)')"],
        "aviso": AVISO_FW,
    },
    "FW-03": {
        "motivo": "Se o firewall só cuida do IPv4, os serviços continuam abertos pelo IPv6.",
        "passos": ["sudo sed -i 's/^IPV6=.*/IPV6=yes/' /etc/default/ufw",
                   "Depois dessa troca, as regras antigas só valem para o IPv4. Repita as liberações "
                   "abaixo para valerem também no IPv6.",
                   *_LIBERAR,
                   "sudo ufw reload",
                   "Para conferir: grep IPV6 /etc/default/ufw e sudo ufw status (devem aparecer regras '(v6)')"],
        "aviso": AVISO_FW,
    },
    "FW-04": {
        "motivo": "SSH liberado sem limite deixa robôs tentarem senhas sem parar. O 'limit' do ufw "
                  "corta quem tenta demais.",
        "passos": ["sudo ufw limit 22/tcp (troque 22 pela porta do seu SSH, se for outra)",
                   "sudo ufw delete allow 22/tcp",
                   "Ou, para liberar só o seu IP (troque SEU_IP): sudo ufw allow from SEU_IP to any port 22 proto tcp",
                   "Para conferir: sudo ufw status numbered"],
        "aviso": AVISO_FW + " Se liberar só o seu IP e ele mudar, você perderá o acesso.",
    },
    "FW-05": {
        "motivo": "Uma regra que libera todas as portas para qualquer um anula o firewall.",
        "passos": ["sudo ufw status numbered (ache a regra 'ALLOW IN Anywhere' sem porta)",
                   "sudo ufw delete NUMERO_DA_REGRA",
                   "Para conferir: sudo ufw status numbered"],
        "aviso": AVISO_FW,
    },
    "FW-06": {
        "motivo": "O registro do firewall mostra quem tentou entrar. Sem ele, um ataque passa sem deixar rastro.",
        "passos": ["sudo ufw logging low",
                   "Para conferir: sudo ufw status verbose (deve mostrar 'Logging: on')"],
        "aviso": "",
    },
    "FW-07": {
        "motivo": "O guardião usa o nftables para bloquear atacantes. Sem ele, os bloqueios automáticos "
                  "não funcionam.",
        "passos": ["sudo apt install -y nftables",
                   "Para conferir: sudo nft list tables"],
        "aviso": "",
    },
    "FW-08": {
        "motivo": "Portas publicadas pelo Docker passam por fora do ufw e ficam abertas para a internet "
                  "mesmo com o firewall ligado.",
        "passos": ["sudo docker ps --format '{{.Names}} {{.Ports}}' (veja quais portas estão em 0.0.0.0)",
                   "Se a porta só precisa ser usada no próprio servidor, publique em 127.0.0.1: troque "
                   "'-p 8080:80' por '-p 127.0.0.1:8080:80' (ou 'ports: - \"127.0.0.1:8080:80\"' no compose) "
                   "e recrie o contêiner: sudo docker compose up -d",
                   "Se a porta é esperada, aprove de novo a linha de base do guardião.",
                   "Para conferir: sudo ss -tlnp"],
        "aviso": "",
    },
}
