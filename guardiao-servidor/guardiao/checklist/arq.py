"""Checklist ARQ: permissões de arquivos sensíveis, SUID e binários de pacotes."""
from __future__ import annotations

from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


def modo(texto) -> int:
    """Permissões em 4 dígitos octais ('0644') como número."""
    if not isinstance(texto, str):
        raise TypeError("modo deve ser texto")
    return int(texto, 8)


def criticos(id_, regras, esperado):
    """Confere arquivos de `arquivo_critico`.

    `regras`: {caminho: (mascara_arquivo, mascara_pasta, exigir_gid_root)}. Bits da máscara
    acesos no modo reprovam. Item que não existe é ignorado; nenhum fato dos caminhos é `erro`.
    """
    def corpo(foto, cfg, base):
        falta = fb.sem_dado(id_, foto, "arquivo_critico")
        if falta:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=falta.detalhe)
        achados = [f for f in foto.de("arquivo_critico") if f.chave in regras]
        if not achados:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.AUSENTE)
        existentes = [f for f in achados if f.dados["existe"]]
        if not existentes:
            return fb.resultado(id_, "nao_se_aplica", "nenhum dos arquivos existe", esperado)
        ruins, sem_saber = [], False
        for f in existentes:
            d = f.dados
            mascara_arq, mascara_pasta, gid_root = regras[f.chave]
            if d["modo"] is None or d["uid"] is None or (gid_root and d["gid"] is None):
                sem_saber = True
                continue
            mascara = mascara_pasta if d["tipo"] == "pasta" else mascara_arq
            if d["uid"] != 0 or (gid_root and d["gid"] != 0) or modo(d["modo"]) & mascara:
                ruins.append(f"{d['caminho']} {d['modo']} uid={d['uid']} gid={d['gid']}")
        if ruins:
            return fb.resultado(id_, "falhou", "; ".join(ruins), esperado)
        if sem_saber:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.SEM_SABER)
        return fb.resultado(id_, "passou", f"{len(existentes)} conferidos", esperado)
    return _protegido(id_, esperado, corpo)


verificar_arq_01 = criticos("ARQ-01", {"/etc/passwd": (0o133, 0o022, False), "/etc/group": (0o133, 0o022, False)},
                            "dono root, 0644 ou mais fechado")
verificar_arq_02 = criticos("ARQ-02", {"/etc/shadow": (0o137, 0o027, False), "/etc/gshadow": (0o137, 0o027, False)},
                            "dono root, 0640 ou mais fechado (grupo shadow pode ler)")
verificar_arq_03 = criticos("ARQ-03", {"/etc/sudoers": (0o337, 0o027, True), "/etc/sudoers.d": (0o337, 0o027, True)},
                            "root:root; arquivo 0440, pasta 0750 ou mais fechados")
verificar_arq_04 = criticos("ARQ-04", {"/etc/ssh/sshd_config": (0o133, 0o022, False),
                                       "/etc/ssh/sshd_config.d": (0o133, 0o022, False)},
                            "dono root, sem escrita de grupo e outros (0644 ou 0600)")


verificar_arq_05 = fb.todos(
    "ARQ-05", "chave_servidor",
    lambda d, c, b: d["uid"] == 0 and not modo(d["modo"]) & 0o077,
    "dono root, 0600", lambda f: f"{f.dados['caminho']} {f.dados['modo']} uid={f.dados['uid']}")


def _arq_06(foto, cfg, base):
    esperado = "arquivo do próprio usuário (ou do root), sem escrita de grupo e outros"
    falta = fb.sem_dado("ARQ-06", foto, "chave_autorizada", "usuario")
    if falta:
        return fb.resultado("ARQ-06", "erro", esperado=esperado, detalhe=falta.detalhe)
    chaves = foto.de("chave_autorizada")
    if not chaves:
        return fb.resultado("ARQ-06", "nao_se_aplica", "nenhuma chave autorizada", esperado)
    uids = {f.dados["nome"]: f.dados["uid"] for f in foto.de("usuario")}
    ruins, vistos = [], set()
    for f in chaves:
        d = f.dados
        dono_ok = d["dono_uid"] == 0 or d["dono_uid"] == uids.get(d["usuario"])
        if (not dono_ok or modo(d["modo"]) & 0o022) and d["arquivo"] not in vistos:
            vistos.add(d["arquivo"])
            ruins.append(f"{d['arquivo']} {d['modo']} dono_uid={d['dono_uid']}")
    if ruins:
        return fb.resultado("ARQ-06", "falhou", "; ".join(ruins[:fb.MAX_DESCRITOS]) + f" ({len(ruins)} no total)",
                            esperado)
    return fb.resultado("ARQ-06", "passou", f"{len(chaves)} conferidas", esperado)


verificar_arq_06 = _protegido("ARQ-06", "", _arq_06)

verificar_arq_07 = fb.todos(
    "ARQ-07", "montagem", lambda d, c, b: d["nosuid"] is True and d["nodev"] is True,
    "/tmp, /var/tmp e /dev/shm com nosuid e nodev",
    lambda f: f"{f.dados['caminho']}: " + ",".join(
        n for n in ("nosuid", "nodev") if not f.dados[n]) + " ausente", vazio="erro")


def _arq_08(foto, cfg, base):
    esperado = "todo SUID/SGID pertence a um pacote"
    falta = fb.sem_dado("ARQ-08", foto, "suid")
    if falta:
        return fb.resultado("ARQ-08", "erro", esperado=esperado, detalhe=falta.detalhe)
    fatos = foto.de("suid")
    fora = [f for f in fatos if f.dados["de_pacote"] is False]
    if fora:
        return fb.resultado("ARQ-08", "falhou", "; ".join(f.dados["caminho"] for f in fora[:fb.MAX_DESCRITOS])
                            + f" ({len(fora)} no total)", esperado)
    if any(f.dados["de_pacote"] is None for f in fatos):
        return fb.resultado("ARQ-08", "erro", esperado=esperado, detalhe=fb.SEM_SABER)
    return fb.resultado("ARQ-08", "passou", f"{len(fatos)} conferidos", esperado)


verificar_arq_08 = _protegido("ARQ-08", "", _arq_08)

verificar_arq_09 = fb.nenhum(
    "ARQ-09", "pacote_alterado", lambda d, c, b: d["soma_difere"] is True,
    "nenhum binário de pacote com conteúdo diferente do original",
    lambda f: f"{f.dados['caminho']} ({f.dados['pacote'] or '?'})")


VERIFICACOES = {
    "ARQ-01": verificar_arq_01, "ARQ-02": verificar_arq_02, "ARQ-03": verificar_arq_03,
    "ARQ-04": verificar_arq_04, "ARQ-05": verificar_arq_05, "ARQ-06": verificar_arq_06,
    "ARQ-07": verificar_arq_07, "ARQ-08": verificar_arq_08, "ARQ-09": verificar_arq_09,
}

AVISO_ACESSO = ("Mantenha uma sessão de root aberta enquanto mexe nisso e teste o login (ssh e sudo) "
                "em OUTRA janela antes de fechar a primeira. Permissão errada aqui pode impedir sua entrada.")

CORRECOES = {
    "ARQ-01": {
        "motivo": "Quem consegue escrever na lista de contas pode criar um usuário com poder de root.",
        "passos": ["sudo chown root:root /etc/passwd /etc/group",
                   "sudo chmod 644 /etc/passwd /etc/group",
                   "ls -l /etc/passwd /etc/group"],
        "aviso": AVISO_ACESSO},
    "ARQ-02": {
        "motivo": "Esses arquivos guardam as senhas cifradas. Se outros lerem, podem tentar descobrir as senhas.",
        "passos": ["sudo chown root:shadow /etc/shadow /etc/gshadow",
                   "sudo chmod 640 /etc/shadow /etc/gshadow",
                   "ls -l /etc/shadow /etc/gshadow"],
        "aviso": AVISO_ACESSO},
    "ARQ-03": {
        "motivo": "O sudoers decide quem vira root. Se outro usuário puder alterá-lo, ele se dá poder total.",
        "passos": ["sudo chown -R root:root /etc/sudoers /etc/sudoers.d",
                   "sudo chmod 440 /etc/sudoers",
                   "sudo chmod 750 /etc/sudoers.d",
                   "sudo find /etc/sudoers.d -type f -exec chmod 440 {} +",
                   "sudo visudo -c"],
        "aviso": AVISO_ACESSO},
    "ARQ-04": {
        "motivo": "Quem altera a configuração do SSH pode abrir uma porta de entrada para si.",
        "passos": ["sudo chown -R root:root /etc/ssh/sshd_config /etc/ssh/sshd_config.d",
                   "sudo chmod 644 /etc/ssh/sshd_config",
                   "sudo chmod 755 /etc/ssh/sshd_config.d",
                   "sudo sshd -t && ls -l /etc/ssh/sshd_config"],
        "aviso": AVISO_ACESSO},
    "ARQ-05": {
        "motivo": "As chaves privadas identificam o servidor. Quem as lê pode se passar por ele.",
        "passos": ["sudo chown root:root /etc/ssh/ssh_host_*_key",
                   "sudo chmod 600 /etc/ssh/ssh_host_*_key",
                   "ls -l /etc/ssh/ssh_host_*_key"],
        "aviso": ""},
    "ARQ-06": {
        "motivo": "Se outra pessoa pode escrever no authorized_keys, ela põe a própria chave e entra como aquele usuário.",
        "passos": ["sudo chown USUARIO:USUARIO /home/USUARIO/.ssh/authorized_keys (troque USUARIO pelo nome da conta)",
                   "sudo chmod 600 /home/USUARIO/.ssh/authorized_keys",
                   "sudo chmod 700 /home/USUARIO/.ssh",
                   "ls -l /home/USUARIO/.ssh/authorized_keys"],
        "aviso": AVISO_ACESSO},
    "ARQ-07": {
        "motivo": "Pastas temporárias aceitam arquivos de qualquer um. Sem nosuid e nodev, um invasor pode usá-las "
                  "para ganhar poder de root.",
        "passos": ["Para /dev/shm, acrescente ao /etc/fstab: tmpfs /dev/shm tmpfs defaults,nosuid,nodev,noexec 0 0",
                   "Para /tmp: sudo systemctl enable --now tmp.mount (ou uma linha tmpfs /tmp tmpfs defaults,nosuid,nodev 0 0 no /etc/fstab)",
                   "sudo mount -o remount /dev/shm && sudo mount -o remount /tmp",
                   "findmnt -no OPTIONS /tmp /var/tmp /dev/shm"],
        "aviso": ""},
    "ARQ-08": {
        "motivo": "Um programa SUID roda como root. Se não veio de um pacote, pode ser uma porta dos fundos.",
        "passos": ["Veja de onde veio: dpkg -S /caminho/do/arquivo",
                   "Se ninguém sabe o que é, tire o bit: sudo chmod u-s,g-s /caminho/do/arquivo",
                   "sudo find / -xdev -perm /6000 -type f -exec ls -l {} +"],
        "aviso": ""},
    "ARQ-09": {
        "motivo": "Um programa do sistema diferente do original pode ter sido trocado por um invasor.",
        "passos": ["Veja quais mudaram: sudo dpkg --verify",
                   "Reinstale o pacote dono do arquivo: sudo apt install --reinstall NOME_DO_PACOTE",
                   "sudo dpkg --verify NOME_DO_PACOTE (não deve listar nada com 5 na terceira coluna)"],
        "aviso": ""},
}
