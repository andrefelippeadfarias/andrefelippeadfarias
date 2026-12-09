"""Checklist SSH: configuração efetiva do servidor SSH (`sshd -T`) e algoritmos (ssh-audit)."""
from __future__ import annotations

from guardiao import higiene
from guardiao.checklist import fabricas as fb

MAX_TENTATIVAS = 4
MAX_GRACA_S = 60

AVISO_SSH = ("Mantenha a sessão SSH atual aberta. Depois de reiniciar o SSH, teste a entrada numa SEGUNDA "
             "janela; só feche a primeira quando a nova entrar. Antes de reiniciar, rode sudo sshd -t "
             "(não deve mostrar nada).")
RECARREGAR = "sudo sshd -t && sudo systemctl reload ssh"
CONF = "/etc/ssh/sshd_config.d/00-guardiao.conf"


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


def _inteiro_ate(maximo, minimo=0):
    def aprova(valor):
        texto = valor.strip()
        return texto.isdigit() and minimo <= int(texto) <= maximo
    return aprova


verificar_ssh_01 = fb.sshd("SSH-01", "permitrootlogin",
                           ("no", "prohibit-password", "without-password", "forced-commands-only"),
                           "no ou prohibit-password")


def _opcao(foto, *nomes):
    for nome in nomes:
        fato = foto.um("sshd_opcao", nome)
        if fato is not None:
            return fato.dados["valor"]
    return None


def verificar_ssh_02(foto, cfg, base):
    esperado = "passwordauthentication no e kbdinteractiveauthentication no"
    falta = fb.sem_dado("SSH-02", foto, "sshd_opcao")
    if falta:
        return fb.resultado("SSH-02", "erro", esperado=esperado, detalhe=falta.detalhe)
    senha = _opcao(foto, "passwordauthentication")
    if not isinstance(senha, str):
        return fb.resultado("SSH-02", "erro", esperado=esperado, detalhe=fb.AUSENTE)
    teclado = _opcao(foto, "kbdinteractiveauthentication", "challengeresponseauthentication")
    encontrado = f"passwordauthentication {senha}"
    if isinstance(teclado, str):
        encontrado += f", kbdinteractiveauthentication {teclado}"
    ok = senha.lower() == "no" and (teclado is None or teclado.lower() == "no")
    return fb.resultado("SSH-02", "passou" if ok else "falhou", encontrado, esperado)


verificar_ssh_03 = fb.sshd("SSH-03", "permitemptypasswords", ("no",), "no")
verificar_ssh_04 = fb.sshd("SSH-04", "pubkeyauthentication", ("yes",), "yes")
verificar_ssh_05 = fb.sshd("SSH-05", "maxauthtries", _inteiro_ate(MAX_TENTATIVAS, 1), f"de 1 a {MAX_TENTATIVAS}")
verificar_ssh_06 = fb.sshd("SSH-06", "logingracetime", _inteiro_ate(MAX_GRACA_S, 1), f"de 1 a {MAX_GRACA_S} segundos")

_ENCAMINHAMENTOS = ("x11forwarding", "permittunnel", "gatewayports")


def verificar_ssh_07(foto, cfg, base):
    esperado = "x11forwarding no, permittunnel no, gatewayports no"
    falta = fb.sem_dado("SSH-07", foto, "sshd_opcao")
    if falta:
        return fb.resultado("SSH-07", "erro", esperado=esperado, detalhe=falta.detalhe)
    valores = {nome: _opcao(foto, nome) for nome in _ENCAMINHAMENTOS}
    if not all(isinstance(v, str) for v in valores.values()):
        return fb.resultado("SSH-07", "erro", esperado=esperado, detalhe=fb.AUSENTE)
    ligados = [f"{nome} {v}" for nome, v in valores.items() if v.lower() != "no"]
    if ligados:
        return fb.resultado("SSH-07", "falhou", ", ".join(ligados), esperado)
    return fb.resultado("SSH-07", "passou", "todos desligados", esperado)


def verificar_ssh_08(foto, cfg, base):
    esperado = "AllowUsers ou AllowGroups definido"
    falta = fb.sem_dado("SSH-08", foto, "sshd_opcao")
    if falta:
        return fb.resultado("SSH-08", "erro", esperado=esperado, detalhe=falta.detalhe)
    if not foto.de("sshd_opcao"):
        return fb.resultado("SSH-08", "erro", esperado=esperado, detalhe=fb.AUSENTE)
    # sshd -T só escreve allowusers/allowgroups quando estão definidos.
    definidos = [nome for nome in ("allowusers", "allowgroups") if (_opcao(foto, nome) or "").strip()]
    if definidos:
        return fb.resultado("SSH-08", "passou", " e ".join(definidos), esperado)
    return fb.resultado("SSH-08", "falhou", "ninguém listado: qualquer conta pode tentar", esperado)


def _portas_ssh(foto, cfg):
    servico = foto.um("ssh_servico") if foto.coletado("ssh_servico") else None
    if servico is not None and servico.dados["portas"]:
        return set(servico.dados["portas"])
    return set(cfg["ssh"]["portas"])


def _segundo_fator(metodos: str) -> bool:
    # Cada lista separada por espaço é uma alternativa; todas precisam ter dois métodos ou mais.
    alternativas = metodos.split()
    return bool(alternativas) and all("," in a for a in alternativas)


def verificar_ssh_09(foto, cfg, base):
    esperado = "SSH só em rede privada, ou com AuthenticationMethods de dois fatores"

    def corpo(foto, cfg, base):
        falta = fb.sem_dado("SSH-09", foto, "escuta")
        if falta:
            return fb.resultado("SSH-09", "erro", esperado=esperado, detalhe=falta.detalhe)
        portas = _portas_ssh(foto, cfg)
        expostas = sorted({f.dados["porta"] for f in foto.de("escuta")
                           if f.dados["proto"] == "tcp" and f.dados["porta"] in portas
                           and f.dados["alcance"] in higiene.ALCANCES_PUBLICOS})
        if not expostas:
            return fb.resultado("SSH-09", "passou", "SSH não escuta em endereço público", esperado)
        falta = fb.sem_dado("SSH-09", foto, "sshd_opcao")
        if falta:
            return fb.resultado("SSH-09", "erro", esperado=esperado, detalhe=falta.detalhe)
        metodos = _opcao(foto, "authenticationmethods") or "any"
        texto_portas = ", ".join(str(p) for p in expostas)
        if _segundo_fator(metodos):
            return fb.resultado("SSH-09", "passou", f"porta {texto_portas} pública com {metodos}", esperado)
        return fb.resultado("SSH-09", "falhou", f"porta {texto_portas} aberta para a internet, sem segundo fator",
                            esperado)
    return _protegido("SSH-09", esperado, corpo)(foto, cfg, base)


def verificar_ssh_10(foto, cfg, base):
    esperado = "nenhum algoritmo fraco"

    def corpo(foto, cfg, base):
        falta = fb.sem_dado("SSH-10", foto, "ssh_audit")
        if falta:
            return fb.resultado("SSH-10", "erro", esperado=esperado, detalhe=falta.detalhe)
        fato = foto.um("ssh_audit")
        if fato is None:
            return fb.resultado("SSH-10", "erro", esperado=esperado, detalhe=fb.AUSENTE)
        d = fato.dados
        if d["estado"] in ("ausente", "desligado"):
            return fb.resultado("SSH-10", "nao_se_aplica", f"ssh-audit {d['estado']}", esperado)
        if d["estado"] != "ok":
            return fb.resultado("SSH-10", "erro", esperado=esperado, detalhe="o ssh-audit falhou")
        fracos = []
        for campo, rotulo in (("fracos_kex", "kex"), ("fracos_chave", "chave"),
                              ("fracos_cifra", "cifra"), ("fracos_mac", "mac")):
            fracos += [f"{rotulo} {nome}" for nome in d[campo]]
        if fracos:
            return fb.resultado("SSH-10", "falhou", ", ".join(fracos[:fb.MAX_DESCRITOS]) + f" ({len(fracos)} no total)", esperado)
        return fb.resultado("SSH-10", "passou", "nenhum", esperado)
    return _protegido("SSH-10", esperado, corpo)(foto, cfg, base)


VERIFICACOES = {
    "SSH-01": verificar_ssh_01,
    "SSH-02": verificar_ssh_02,
    "SSH-03": verificar_ssh_03,
    "SSH-04": verificar_ssh_04,
    "SSH-05": verificar_ssh_05,
    "SSH-06": verificar_ssh_06,
    "SSH-07": verificar_ssh_07,
    "SSH-08": verificar_ssh_08,
    "SSH-09": verificar_ssh_09,
    "SSH-10": verificar_ssh_10,
}


def _passos(linha, conferir):
    return [f"echo '{linha}' | sudo tee -a {CONF}", RECARREGAR, f"Para conferir: sudo sshd -T | grep -i {conferir}"]


CORRECOES = {
    "SSH-01": {
        "motivo": "O root pode tudo no servidor. Se ele entra por senha, basta um invasor adivinhar uma senha "
                  "para tomar a máquina.",
        "passos": ["Confirme que você entra com uma conta comum e usa sudo.",
                   *_passos("PermitRootLogin no", "permitrootlogin")],
        "aviso": AVISO_SSH,
    },
    "SSH-02": {
        "motivo": "Senha pode ser adivinhada por robôs que tentam milhares de vezes. Chave SSH não.",
        "passos": ["Confirme que você já entra com chave SSH (ssh -i sua_chave usuario@servidor).",
                   f"printf 'PasswordAuthentication no\\nKbdInteractiveAuthentication no\\n' | sudo tee -a {CONF}",
                   RECARREGAR,
                   "Para conferir: sudo sshd -T | grep -Ei 'passwordauthentication|kbdinteractive'"],
        "aviso": AVISO_SSH + " Sem uma chave SSH funcionando, você ficará trancado para fora.",
    },
    "SSH-03": {
        "motivo": "Uma conta sem senha deixaria qualquer pessoa entrar sem digitar nada.",
        "passos": _passos("PermitEmptyPasswords no", "permitemptypasswords"),
        "aviso": AVISO_SSH,
    },
    "SSH-04": {
        "motivo": "Chave pública é o jeito seguro de entrar. Ela precisa estar ligada para você poder "
                  "desligar a senha.",
        "passos": _passos("PubkeyAuthentication yes", "pubkeyauthentication"),
        "aviso": AVISO_SSH,
    },
    "SSH-05": {
        "motivo": "Limitar as tentativas por conexão atrasa quem tenta adivinhar senhas.",
        "passos": _passos(f"MaxAuthTries {MAX_TENTATIVAS}", "maxauthtries"),
        "aviso": AVISO_SSH,
    },
    "SSH-06": {
        "motivo": "Conexões que ficam muito tempo sem se autenticar ocupam o servidor e facilitam ataques.",
        "passos": _passos(f"LoginGraceTime {MAX_GRACA_S}", "logingracetime"),
        "aviso": AVISO_SSH,
    },
    "SSH-07": {
        "motivo": "Encaminhamentos permitem usar o servidor como ponte para outras redes. "
                  "Quem não usa deve desligar.",
        "passos": [f"printf 'X11Forwarding no\\nPermitTunnel no\\nGatewayPorts no\\n' | sudo tee -a {CONF}",
                   RECARREGAR,
                   "Para conferir: sudo sshd -T | grep -Ei 'x11forwarding|permittunnel|gatewayports'"],
        "aviso": AVISO_SSH,
    },
    "SSH-08": {
        "motivo": "Com uma lista de quem pode entrar, contas esquecidas ou criadas por um invasor não "
                  "conseguem usar o SSH.",
        "passos": ["Troque SEU_USUARIO pela sua conta (e outras que precisem entrar, separadas por espaço).",
                   f"echo 'AllowUsers SEU_USUARIO' | sudo tee -a {CONF}",
                   RECARREGAR,
                   "Para conferir: sudo sshd -T | grep -Ei 'allowusers|allowgroups'"],
        "aviso": AVISO_SSH + " Se sua conta não estiver na lista, você ficará trancado para fora.",
    },
    "SSH-09": {
        "motivo": "SSH aberto para toda a internet recebe ataques o dia inteiro. Limitar quem chega a ele, "
                  "ou exigir um segundo fator, reduz muito o risco.",
        "passos": ["Opção 1, liberar só o seu IP (troque SEU_IP): sudo ufw allow from SEU_IP to any port 22 proto tcp",
                   "Depois de testar a entrada pelo seu IP: sudo ufw delete allow 22/tcp",
                   "Opção 2, segundo fator: sudo apt install -y libpam-google-authenticator, rode "
                   "google-authenticator com sua conta, e acrescente "
                   f"'AuthenticationMethods publickey,keyboard-interactive' em {CONF}",
                   RECARREGAR,
                   "Para conferir: sudo ufw status numbered e sudo sshd -T | grep -i authenticationmethods"],
        "aviso": AVISO_SSH + " Se o seu IP mudar, você perderá o acesso: tenha um console de emergência do "
                             "provedor à mão.",
    },
    "SSH-10": {
        "motivo": "Algoritmos antigos de criptografia podem ser quebrados. Remover os fracos deixa a conexão "
                  "segura.",
        "passos": ["sudo ssh-audit localhost (veja a lista marcada como 'remove')",
                   f"Acrescente em {CONF} as linhas KexAlgorithms, Ciphers, MACs e HostKeyAlgorithms só com os "
                   "algoritmos recomendados (veja o guia de endurecimento em https://www.ssh-audit.com/hardening_guides.html)",
                   RECARREGAR,
                   "Para conferir: sudo ssh-audit localhost"],
        "aviso": AVISO_SSH + " Clientes SSH muito antigos podem deixar de conectar.",
    },
}
