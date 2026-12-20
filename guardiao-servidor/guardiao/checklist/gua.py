"""Checklist GUA: o próprio guardião e o Ollama."""
from __future__ import annotations

import ipaddress
import re

from guardiao import higiene
from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)
OLLAMA_MINIMA = (0, 31, 2)
_E_VERSAO = re.compile(r"v?(\d+)\.(\d+)(?:\.(\d+))?")


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


def _com_ollama(id_, esperado, decide):
    """`decide(dados, foto, cfg) -> (ok, encontrado) | None` sobre o Ollama instalado; sem Ollama, nao_se_aplica."""
    def corpo(foto, cfg, base):
        falta = fb.sem_dado(id_, foto, "ollama")
        if falta:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=falta.detalhe)
        fato = foto.um("ollama")
        if fato is None:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.AUSENTE)
        if not fato.dados["instalado"]:
            return fb.resultado(id_, "nao_se_aplica", "ollama não instalado", esperado)
        decisao = decide(fato.dados, foto, cfg)
        if decisao is None:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.SEM_SABER)
        ok, encontrado = decisao
        return fb.resultado(id_, "passou" if ok else "falhou", encontrado, esperado)
    return _protegido(id_, esperado, corpo)


# -- GUA-01 a GUA-05: Ollama --------------------------------------------------------------

def _gua_01(d, foto, cfg):
    abertos = [e for e in d["enderecos"] if higiene.alcance(e) != "loopback"]
    if d["alcance"] not in (None, "loopback"):
        abertos.append(f"alcance {d['alcance']}")
    if foto.coletado("escuta"):
        for f in foto.de("escuta"):
            nome = str(f.dados["exe"] or "").rsplit("/", 1)[-1]
            ollama = nome == "ollama" or (d["porta"] is not None and f.dados["porta"] == d["porta"])
            if ollama and f.dados["alcance"] != "loopback":
                abertos.append(f.chave)
    if abertos:
        return False, "; ".join(dict.fromkeys(abertos))
    if not d["enderecos"] and d["alcance"] is None and d["ativo"]:
        return None
    return True, ", ".join(d["enderecos"]) or "não escuta"


verificar_gua_01 = _com_ollama("GUA-01", "Ollama só em 127.0.0.1 ou ::1", _gua_01)


def versao_tupla(texto):
    m = _E_VERSAO.match(str(texto).strip())
    if not m:
        return None
    return tuple(int(x or 0) for x in m.groups())


def _gua_02(d, foto, cfg):
    if d["versao"] is None:
        return None
    versao = versao_tupla(d["versao"])
    if versao is None:
        return None
    return versao >= OLLAMA_MINIMA, ".".join(str(n) for n in versao)


verificar_gua_02 = _com_ollama("GUA-02", "Ollama 0.31.2 ou mais novo", _gua_02)

ESPERADO_GUA_03 = "modelo de ollama.modelo instalado, com a impressão digital igual a ollama.digest"


def _limpa_digest(texto):
    texto = str(texto or "").strip().lower()
    return texto[len("sha256:"):] if texto.startswith("sha256:") else texto


def _gua_03(foto, cfg, base):
    falta = fb.sem_dado("GUA-03", foto, "ollama_modelo")
    if falta:
        return fb.resultado("GUA-03", "erro", esperado=ESPERADO_GUA_03, detalhe=falta.detalhe)
    if not cfg["ollama"]["ligado"]:
        return fb.resultado("GUA-03", "nao_se_aplica", "cérebro desligado no config", ESPERADO_GUA_03)
    nome = cfg["ollama"]["modelo"]
    fato = foto.um("ollama_modelo", nome)
    if fato is None:
        return fb.resultado("GUA-03", "falhou", f"{nome} não instalado", ESPERADO_GUA_03)
    fixado = _limpa_digest(cfg["ollama"]["digest"])
    if not fixado:
        return fb.resultado("GUA-03", "falhou", f"{nome} sem impressão digital fixada no config", ESPERADO_GUA_03)
    atual = _limpa_digest(fato.dados["digest"])
    if atual != fixado:
        return fb.resultado("GUA-03", "falhou", f"{nome} com impressão {atual[:12]}, fixada {fixado[:12]}",
                            ESPERADO_GUA_03)
    return fb.resultado("GUA-03", "passou", f"{nome} {atual[:12]}", ESPERADO_GUA_03)


verificar_gua_03 = _protegido("GUA-03", ESPERADO_GUA_03, _gua_03)

LIMITES_OLLAMA = (("OLLAMA_NUM_PARALLEL", ("1",)), ("OLLAMA_MAX_LOADED_MODELS", ("1",)),
                  ("OLLAMA_NO_CLOUD", ("1", "true")))


def _gua_04(d, foto, cfg):
    variaveis = d["variaveis"]
    erradas = [f"{nome}={variaveis.get(nome, '(ausente)')}" for nome, aceitos in LIMITES_OLLAMA
               if str(variaveis.get(nome, "")).strip().lower() not in aceitos]
    if erradas:
        # Só os nomes fixos e o valor deles; valores longos são cortados pelo resultado.
        return False, "; ".join(higiene.limpar(e, 60) for e in erradas)
    return True, "paralelo 1, um modelo, sem nuvem"


verificar_gua_04 = _com_ollama("GUA-04", "OLLAMA_NUM_PARALLEL=1, OLLAMA_MAX_LOADED_MODELS=1, OLLAMA_NO_CLOUD=1",
                               _gua_04)


def _gua_05(d, foto, cfg):
    if d["uid"] is None:
        if not d["ativo"]:
            return True, "ollama parado"
        return None
    if d["uid"] == 0:
        return False, "uid 0 (root)"
    esperado = cfg["ollama"]["uid"]
    if esperado is not None and d["uid"] != esperado:
        return False, f"uid {d['uid']}, config diz {esperado}"
    return True, f"uid {d['uid']}"


verificar_gua_05 = _com_ollama("GUA-05", "Ollama com usuário próprio (uid de ollama.uid), nunca root", _gua_05)


# -- GUA-06 a GUA-09: arquivos do guardião ---------------------------------------------------

def _arquivo(id_, caminho_de, proibidos, esperado):
    """Arquivo crítico do guardião: existe, é do root (uid e gid 0) e o modo não tem os bits `proibidos`."""
    def corpo(foto, cfg, base):
        falta = fb.sem_dado(id_, foto, "arquivo_critico")
        if falta:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=falta.detalhe)
        caminho = higiene.caminho_seguro(caminho_de(cfg))
        fato = foto.um("arquivo_critico", caminho)
        if fato is None:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=f"{caminho} fora da lista de críticos")
        d = fato.dados
        if not d["existe"]:
            return fb.resultado(id_, "falhou", f"{caminho} não existe", esperado)
        if d["modo"] is None or d["uid"] is None or d["gid"] is None:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.SEM_SABER)
        problemas = []
        if d["uid"] != 0 or d["gid"] != 0:
            problemas.append(f"dono {d['uid']}:{d['gid']}")
        if int(d["modo"], 8) & proibidos:
            problemas.append(f"modo {d['modo']}")
        if problemas:
            return fb.resultado(id_, "falhou", f"{caminho}: {', '.join(problemas)}", esperado)
        return fb.resultado(id_, "passou", f"{caminho}: root:root {d['modo']}", esperado)
    return _protegido(id_, esperado, corpo)


verificar_gua_06 = _arquivo("GUA-06", lambda c: "/etc/guardiao/config.json", 0o077, "root:root, modo 0600")
verificar_gua_07 = _arquivo("GUA-07", lambda c: c["telegram"]["arquivo_token"], 0o077, "root:root, modo 0600")
verificar_gua_08 = _arquivo("GUA-08", lambda c: "/opt/guardiao", 0o022, "root:root, sem escrita do grupo e de outros")
verificar_gua_09 = _arquivo("GUA-09", lambda c: c["dados"]["pasta"], 0o077, "root:root, modo 0700")

# -- GUA-10 a GUA-14 --------------------------------------------------------------------------

verificar_gua_10 = fb.campo_em("GUA-10", "tabela_guardiao", None, "presente", (True,), "tabela inet guardiao presente")

ESPERADO_GUA_11 = "pelo menos um IP ou rede em administradores.ips"


def _gua_11(dados, cfg, base):
    ips = cfg["administradores"]["ips"]
    if ips:
        return True, f"{len(ips)} IPs ou redes de administrador"
    aprende = " (só aprendizado por chave)" if cfg["administradores"]["aprender_por_chave"] else ""
    return False, f"nenhum IP de administrador{aprende}, modo {dados['modo']}"


verificar_gua_11 = fb.um_fato("GUA-11", "guardiao", None, _gua_11, ESPERADO_GUA_11)

ESPERADO_GUA_12 = "todo IP de administradores.ips coberto pela lista de permissões do CrowdSec"


def _rede(texto):
    texto = str(texto).strip()
    if "%" in texto:
        raise ValueError("rede não tem zona IPv6")  # o texto depois do `%` seria livre
    return ipaddress.ip_network(texto, strict=False)


def _coberto(admin, permitidos):
    return any(admin.version == p.version and admin.subnet_of(p) for p in permitidos)


def _gua_12(foto, cfg, base):
    falta = fb.sem_dado("GUA-12", foto, "crowdsec")
    if falta:
        return fb.resultado("GUA-12", "erro", esperado=ESPERADO_GUA_12, detalhe=falta.detalhe)
    fato = foto.um("crowdsec")
    if fato is None:
        return fb.resultado("GUA-12", "erro", esperado=ESPERADO_GUA_12, detalhe=fb.AUSENTE)
    d = fato.dados
    if d["estado"] in ("ausente", "desligado"):
        return fb.resultado("GUA-12", "nao_se_aplica", f"crowdsec {d['estado']}", ESPERADO_GUA_12)
    if d["estado"] == "erro" or d["permitidos"] is None:
        return fb.resultado("GUA-12", "erro", esperado=ESPERADO_GUA_12, detalhe="lista de permissões ilegível")
    admins = cfg["administradores"]["ips"]
    if not admins:
        return fb.resultado("GUA-12", "nao_se_aplica", "nenhum IP de administrador no config", ESPERADO_GUA_12)
    permitidos = []
    for p in d["permitidos"]:
        try:
            permitidos.append(_rede(p))
        except ValueError:
            continue
    faltam = [a for a in admins if not _coberto(_rede(a), permitidos)]
    if faltam:
        return fb.resultado("GUA-12", "falhou", f"fora da lista: {', '.join(faltam[:fb.MAX_DESCRITOS])}",
                            ESPERADO_GUA_12)
    return fb.resultado("GUA-12", "passou", f"{len(admins)} cobertos", ESPERADO_GUA_12)


verificar_gua_12 = _protegido("GUA-12", ESPERADO_GUA_12, _gua_12)

PRONTIDAO = (("base_aprovada", "linha de base não aprovada"), ("telegram_testado", "Telegram não testado"),
             ("ensaio_feito", "ensaio não feito"), ("modelo_avaliado", "modelo não avaliado"))


def _gua_13(dados, cfg, base):
    faltam = [texto for campo, texto in PRONTIDAO if dados[campo] is not True]
    if faltam:
        return False, f"{'; '.join(faltam)} (modo {dados['modo']})"
    return True, f"pronto (modo {dados['modo']})"


verificar_gua_13 = fb.um_fato("GUA-13", "guardiao", None, _gua_13,
                              "base aprovada, Telegram testado, ensaio feito e modelo avaliado")


def _gua_14(dados, cfg, base):
    if dados["estado"] != "ok":
        return False, f"aviso de queda {dados['estado']}"
    if dados["ultimo_ok"] is None:
        return None
    return dados["ultimo_ok"], "último sinal aceito" if dados["ultimo_ok"] else "último sinal recusado"


verificar_gua_14 = fb.um_fato("GUA-14", "batimento", None, _gua_14,
                              "adaptadores.batimento ligado e o último sinal aceito")

VERIFICACOES = {
    "GUA-01": verificar_gua_01,
    "GUA-02": verificar_gua_02,
    "GUA-03": verificar_gua_03,
    "GUA-04": verificar_gua_04,
    "GUA-05": verificar_gua_05,
    "GUA-06": verificar_gua_06,
    "GUA-07": verificar_gua_07,
    "GUA-08": verificar_gua_08,
    "GUA-09": verificar_gua_09,
    "GUA-10": verificar_gua_10,
    "GUA-11": verificar_gua_11,
    "GUA-12": verificar_gua_12,
    "GUA-13": verificar_gua_13,
    "GUA-14": verificar_gua_14,
}

_AJUSTE_OLLAMA = ("Crie o ajuste do serviço: sudo systemctl edit ollama e escreva, entre as linhas indicadas: "
                  "[Service] / Environment=\"OLLAMA_HOST=127.0.0.1:11434\" / Environment=\"OLLAMA_NUM_PARALLEL=1\" / "
                  "Environment=\"OLLAMA_MAX_LOADED_MODELS=1\" / Environment=\"OLLAMA_NO_CLOUD=1\"")
_REINICIAR_OLLAMA = "Aplique: sudo systemctl daemon-reload && sudo systemctl restart ollama"
_AVISO_ACESSO = ("Mantenha uma sessão SSH aberta enquanto muda isto e teste o acesso em outra sessão antes de "
                 "sair, para não se trancar para fora.")

CORRECOES = {
    "GUA-01": {
        "motivo": "O Ollama não tem senha. Se ele atende fora do próprio servidor, qualquer pessoa na internet "
                  "usa e manipula o modelo.",
        "passos": [
            _AJUSTE_OLLAMA,
            _REINICIAR_OLLAMA,
            "Confira depois: sudo ss -ltnp | grep ollama (deve mostrar só 127.0.0.1:11434)",
        ],
        "aviso": "",
    },
    "GUA-02": {
        "motivo": "Versões do Ollama anteriores à 0.31.2 têm um defeito que faz o guardião receber respostas "
                  "fora do formato combinado.",
        "passos": [
            "Atualize pelo instalador oficial: curl -fsSL https://ollama.com/install.sh | sudo sh",
            "Reaplique o ajuste do serviço, se o instalador o tiver trocado: sudo systemctl cat ollama",
            _REINICIAR_OLLAMA,
            "Confira depois: ollama --version",
        ],
        "aviso": "",
    },
    "GUA-03": {
        "motivo": "O guardião só confia no modelo que foi avaliado. A impressão digital fixada garante que o "
                  "modelo não foi trocado por outro.",
        "passos": [
            "Baixe o modelo aprovado: sudo -u ollama ollama pull qwen3:4b (ou o nome em ollama.modelo)",
            "Veja a impressão digital: curl -s http://127.0.0.1:11434/api/tags | python3 -m json.tool | grep -A3 '\"name\"'",
            "Avalie o modelo com o guardião: sudo guardiao avaliar-modelo",
            "Copie o digest (64 letras e números) para ollama.digest: sudo nano /etc/guardiao/config.json",
            "Confira depois: sudo guardiao checklist",
        ],
        "aviso": "",
    },
    "GUA-04": {
        "motivo": "Limitar o Ollama a uma chamada e um modelo por vez evita que ele tome toda a memória, e "
                  "desligar a nuvem impede que dados saiam do servidor.",
        "passos": [
            _AJUSTE_OLLAMA,
            _REINICIAR_OLLAMA,
            "Confira depois: sudo systemctl show ollama -p Environment",
        ],
        "aviso": "",
    },
    "GUA-05": {
        "motivo": "Se o Ollama roda como root, uma falha nele entrega o servidor inteiro. Ele deve ter um "
                  "usuário só dele.",
        "passos": [
            "Crie o usuário, se não existir: sudo useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama",
            "Faça o serviço usar esse usuário: sudo systemctl edit ollama e escreva [Service] / User=ollama / Group=ollama",
            "Acerte o dono dos modelos: sudo chown -R ollama:ollama /usr/share/ollama",
            _REINICIAR_OLLAMA,
            "Anote o uid em ollama.uid do config (id -u ollama) e confira: ps -o user= -C ollama",
        ],
        "aviso": "",
    },
    "GUA-06": {
        "motivo": "O config diz quem é administrador e o que o guardião pode fazer. Se outro usuário mexe nele, "
                  "pode desligar a proteção.",
        "passos": [
            "Acerte dono e modo: sudo chown root:root /etc/guardiao/config.json && sudo chmod 0600 /etc/guardiao/config.json",
            "Confira depois: sudo stat -c '%a %U:%G' /etc/guardiao/config.json (deve dar 600 root:root)",
        ],
        "aviso": "",
    },
    "GUA-07": {
        "motivo": "Com o token do Telegram, alguém pode falar em nome do guardião e enganar você com alertas "
                  "falsos.",
        "passos": [
            "Acerte dono e modo: sudo chown root:root /etc/guardiao/segredos/telegram && "
            "sudo chmod 0600 /etc/guardiao/segredos/telegram",
            "Feche a pasta de segredos: sudo chmod 0700 /etc/guardiao/segredos",
            "Confira depois: sudo stat -c '%a %U:%G' /etc/guardiao/segredos/telegram (deve dar 600 root:root)",
        ],
        "aviso": "",
    },
    "GUA-08": {
        "motivo": "Quem consegue alterar o código do guardião passa a rodar comandos como root.",
        "passos": [
            "Acerte o dono: sudo chown -R root:root /opt/guardiao",
            "Tire a escrita de outros: sudo chmod -R go-w /opt/guardiao",
            "Confira depois: sudo find /opt/guardiao \\( -perm /022 -o ! -user root \\) -ls (não deve mostrar nada)",
        ],
        "aviso": "",
    },
    "GUA-09": {
        "motivo": "A pasta de dados guarda o diário, a linha de base e as evidências. Só o root pode ler e "
                  "alterar.",
        "passos": [
            "Acerte dono e modo: sudo chown root:root /var/lib/guardiao && sudo chmod 0700 /var/lib/guardiao",
            "Confira depois: sudo stat -c '%a %U:%G' /var/lib/guardiao (deve dar 700 root:root)",
        ],
        "aviso": "",
    },
    "GUA-10": {
        "motivo": "Sem a tabela do guardião no firewall, os bloqueios não valem.",
        "passos": [
            "Veja se a tabela existe: sudo nft list table inet guardiao",
            "Reinicie o guardião, que recria a tabela: sudo systemctl restart guardiao",
            "Veja o motivo, se não voltar: sudo journalctl -u guardiao -n 50",
            "Confira depois: sudo nft list table inet guardiao",
        ],
        "aviso": _AVISO_ACESSO,
    },
    "GUA-11": {
        "motivo": "Os IPs de administrador nunca são bloqueados. Sem eles, o guardião pode bloquear você mesmo.",
        "passos": [
            "Descubra o seu IP de casa ou do escritório: curl -s https://ifconfig.me (rode no seu computador)",
            "Coloque-o em administradores.ips: sudo nano /etc/guardiao/config.json",
            "Reinicie o guardião: sudo systemctl restart guardiao",
            "Confira depois: sudo guardiao checklist",
        ],
        "aviso": _AVISO_ACESSO,
    },
    "GUA-12": {
        "motivo": "Se o CrowdSec não conhece os seus IPs, ele pode bloquear o administrador por engano.",
        "passos": [
            "Crie a lista de permissões: sudo cscli allowlists create administradores -d 'IPs do dono'",
            "Acrescente cada IP ou rede: sudo cscli allowlists add administradores SEU-IP",
            "Confira depois: sudo cscli allowlists inspect administradores",
        ],
        "aviso": _AVISO_ACESSO,
    },
    "GUA-13": {
        "motivo": "Antes de deixar o guardião agir sozinho, ele precisa de uma linha de base aprovada, um "
                  "Telegram que funcione, um ensaio e um modelo avaliado.",
        "passos": [
            "Crie e confira a linha de base: sudo guardiao linha-de-base criar && sudo guardiao linha-de-base mostrar",
            "Aprove a linha de base: sudo guardiao linha-de-base aprovar",
            "Teste o alerta: sudo guardiao testar-alerta",
            "Faça o ensaio: sudo guardiao ensaio --confirmar (bloqueia um IP de teste por 1 minuto e desfaz)",
            "Avalie o modelo: sudo guardiao avaliar-modelo",
            "Confira depois: sudo guardiao checklist",
        ],
        "aviso": "",
    },
    "GUA-14": {
        "motivo": "O aviso de queda avisa você quando o servidor ou o guardião param de responder.",
        "passos": [
            "Crie um verificador em https://healthchecks.io e copie o endereço de ping",
            "Guarde o endereço: sudo install -m 0600 -o root -g root /dev/null /etc/guardiao/segredos/batimento && "
            "sudo nano /etc/guardiao/segredos/batimento",
            "Ligue em adaptadores.batimento: sudo nano /etc/guardiao/config.json e reinicie: sudo systemctl restart guardiao",
            "Confira depois no painel do healthchecks.io que o sinal chegou",
        ],
        "aviso": "",
    },
}
