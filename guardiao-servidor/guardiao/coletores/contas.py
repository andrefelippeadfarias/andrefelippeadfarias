"""Coletor de contas: `usuario`, `grupo_privilegiado` e `sudo_regra`.

Do /etc/shadow sai só o estado da senha (travada, vazia, definida), o algoritmo e a idade.
O hash nunca deixa `_estado_da_senha`.
"""
from __future__ import annotations

from guardiao import higiene, modelos, tempo
from guardiao.coletores.comum import Coleta

TIPOS = ("usuario", "grupo_privilegiado", "sudo_regra")
MAX_ARQUIVO = 4 * 1024 * 1024
MAX_SUDOERS_D = 200
UID_MIN_PADRAO = 1000
_ERROS = (OSError, ValueError, KeyError, IndexError)
_ALGORITMOS = (("$gy$", "gost_yescrypt"), ("$y$", "yescrypt"), ("$6$", "sha512"), ("$5$", "sha256"),
               ("$2a$", "bcrypt"), ("$2b$", "bcrypt"), ("$2y$", "bcrypt"), ("$1$", "md5"))
_SEM_LOGIN = ("nologin", "false", "sync", "halt", "shutdown")
_APELIDOS = ("User_Alias", "Runas_Alias", "Host_Alias", "Cmnd_Alias", "Cmd_Alias")
_ETIQUETAS = ("NOPASSWD", "PASSWD", "NOEXEC", "EXEC", "SETENV", "NOSETENV", "LOG_INPUT", "NOLOG_INPUT",
              "LOG_OUTPUT", "NOLOG_OUTPUT", "MAIL", "NOMAIL", "FOLLOW", "NOFOLLOW", "INTERCEPT", "NOINTERCEPT")


# -- analisadores (puros) -------------------------------------------------------
def _analisar_passwd(texto: str) -> list:
    """[{nome, uid, gid, home, shell}] das linhas bem formadas."""
    contas = []
    for linha in texto.splitlines():
        partes = linha.split(":")
        if len(partes) != 7 or not partes[0]:
            continue
        try:
            uid, gid = int(partes[2]), int(partes[3])
        except ValueError:
            continue
        if uid < 0 or gid < 0:
            continue
        # shell vazio no passwd quer dizer /bin/sh (login(1)): vale como shell de login
        contas.append({"nome": partes[0], "uid": uid, "gid": gid, "home": partes[5], "shell": partes[6] or "/bin/sh"})
    return contas


def _estado_da_senha(campo: str) -> tuple:
    """(estado, algoritmo) de um campo de senha do shadow. O campo não sai daqui."""
    if campo == "":
        return "vazia", None
    if campo[0] in "!*":
        return "travada", None
    for prefixo, nome in _ALGORITMOS:
        if campo.startswith(prefixo):
            return "definida", nome
    if len(campo) == 13 and not campo.startswith("$"):
        return "definida", "des"
    return "definida", "outro"


def _analisar_shadow(texto: str) -> dict:
    """{nome: (estado, algoritmo, ultima_troca_em_dias_desde_1970 ou None)}."""
    senhas = {}
    for linha in texto.splitlines():
        partes = linha.split(":")
        if len(partes) < 3 or not partes[0]:
            continue
        estado, algoritmo = _estado_da_senha(partes[1])
        try:
            troca = int(partes[2]) if partes[2] else None
        except ValueError:
            troca = None
        senhas[partes[0]] = (estado, algoritmo, troca)
    return senhas


def _analisar_uid_min(texto: str) -> int:
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) >= 2 and partes[0] == "UID_MIN":
            try:
                return int(partes[1])
            except ValueError:
                break
    return UID_MIN_PADRAO


def _analisar_group(texto: str) -> dict:
    """{nome: (gid, [membros])}."""
    grupos = {}
    for linha in texto.splitlines():
        partes = linha.split(":")
        if len(partes) != 4 or not partes[0]:
            continue
        try:
            gid = int(partes[2])
        except ValueError:
            continue
        grupos[partes[0]] = (gid, [m for m in partes[3].split(",") if m])
    return grupos


def _linhas_logicas(texto: str) -> list:
    """[(numero_da_primeira_linha, texto)] juntando as continuações com barra invertida."""
    saida, atual, inicio = [], "", 0
    for numero, linha in enumerate(texto.splitlines(), 1):
        if not atual:
            inicio = numero
        if linha.endswith("\\"):
            atual += linha[:-1] + " "
            continue
        saida.append((inicio, atual + linha))
        atual = ""
    if atual:
        saida.append((inicio, atual))
    return saida


def _analisar_sudoers(texto: str) -> list:
    """[{linha, quem, como, comandos, nopasswd, tudo}] das regras de usuário."""
    regras = []
    for numero, linha in _linhas_logicas(texto):
        limpa = linha.strip()
        if not limpa or limpa.startswith(("#", "@")) or limpa.startswith("Defaults"):
            continue  # comentário, #include/@include e Defaults
        if limpa.split()[0] in _APELIDOS or "=" not in limpa:
            continue
        esquerda, direita = limpa.split("=", 1)
        nomes = esquerda.split()
        if len(nomes) < 2:
            continue
        quem = " ".join(nomes[:-1])
        direita = direita.strip()
        como = None
        if direita.startswith("("):
            fim = direita.find(")")
            if fim < 0:
                continue
            como = direita[1:fim].strip() or None
            direita = direita[fim + 1:].strip()
        nopasswd = False
        while True:
            cabeca, sep, resto = direita.partition(":")
            if sep and cabeca.strip() in _ETIQUETAS:
                nopasswd = nopasswd or cabeca.strip() == "NOPASSWD"
                direita = resto.strip()
                continue
            break
        if not direita:
            continue
        regras.append({"linha": numero, "quem": quem, "como": como, "comandos": direita,
                       "nopasswd": nopasswd, "tudo": direita == "ALL"})
    return regras


# -- coleta -------------------------------------------------------------------
def _ler(leitor, caminho: str) -> str:
    return leitor.ler_texto(caminho, MAX_ARQUIVO)


def _shell_de_login(shell: str) -> bool:
    return bool(shell) and shell.startswith("/") and shell.rsplit("/", 1)[-1] not in _SEM_LOGIN


def _modo(leitor, caminho: str):
    try:
        return f"{leitor.estado(caminho).modo:04o}"
    except OSError:
        return None


def _usuarios(c: Coleta, leitor, agora) -> None:
    contas = _analisar_passwd(_ler(leitor, "/etc/passwd"))
    try:
        senhas = _analisar_shadow(_ler(leitor, "/etc/shadow"))
    except OSError:
        senhas = None
    try:
        uid_min = _analisar_uid_min(_ler(leitor, "/etc/login.defs"))
    except OSError:
        uid_min = UID_MIN_PADRAO
    hoje = tempo.epoch(agora) // 86400
    for conta in contas:
        estado, algoritmo, troca = ("desconhecido", None, None)
        if senhas is not None:
            estado, algoritmo, troca = senhas.get(conta["nome"], ("desconhecido", None, None))
        home = conta["home"]
        home_ok = home.startswith("/")
        dados = {
            "nome": conta["nome"],
            "uid": conta["uid"],
            "gid": conta["gid"],
            "shell": higiene.limpar(conta["shell"], 200),
            "home": higiene.caminho_seguro(home) if home_ok else None,
            "home_modo": _modo(leitor, home) if home_ok else None,
            "shell_de_login": _shell_de_login(conta["shell"]),
            "de_sistema": conta["uid"] < uid_min or conta["uid"] >= 65534,
            "senha_estado": estado,
            "senha_algoritmo": algoritmo,
            "senha_dias": max(0, hoje - troca) if troca is not None else None,
        }
        c.fato("usuario", conta["nome"], dados)


def _grupos(c: Coleta, leitor) -> None:
    grupos = _analisar_group(_ler(leitor, "/etc/group"))
    contas = _analisar_passwd(_ler(leitor, "/etc/passwd"))
    fixos = modelos.tipo_de_fato("grupo_privilegiado")["chaves_fixas"]
    for nome in fixos:
        if nome not in grupos:
            continue
        gid, membros = grupos[nome]
        todos = set(membros) | {conta["nome"] for conta in contas if conta["gid"] == gid}
        c.fato("grupo_privilegiado", nome, {"nome": nome, "gid": gid, "membros": sorted(todos)})


def _arquivos_sudoers(leitor) -> list:
    arquivos = ["/etc/sudoers"]
    try:
        nomes = leitor.listar("/etc/sudoers.d", MAX_SUDOERS_D + 1)
    except FileNotFoundError:
        return arquivos
    if len(nomes) > MAX_SUDOERS_D:
        raise ValueError("arquivos demais em sudoers.d")
    # o sudo ignora nomes com ponto ou terminados em ~ (README, cópias do editor)
    arquivos += [f"/etc/sudoers.d/{n}" for n in nomes if "." not in n and not n.endswith("~")]
    return arquivos


def _sudo(c: Coleta, leitor) -> None:
    vistas = set()
    for arquivo in _arquivos_sudoers(leitor):
        seguro = higiene.caminho_seguro(arquivo)
        for regra in _analisar_sudoers(_ler(leitor, arquivo)):
            dados = {
                "arquivo": seguro,
                "linha": regra["linha"],
                "quem": higiene.limpar(regra["quem"], 200),
                "como": higiene.limpar(regra["como"], 200) if regra["como"] else None,
                "comandos": higiene.limpar(regra["comandos"], 500),
                "nopasswd": regra["nopasswd"],
                "tudo": regra["tudo"],
            }
            chave = modelos.chave_de(seguro, dados["quem"], dados["como"], dados["comandos"], dados["nopasswd"])
            if chave not in vistas:
                vistas.add(chave)
                c.fato("sudo_regra", chave, dados)


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if c.quer("usuario"):
        try:
            _usuarios(c, leitor, agora)
        except _ERROS:
            c.erro("usuario", "falha ao ler /etc/passwd")
    if c.quer("grupo_privilegiado"):
        try:
            _grupos(c, leitor)
        except _ERROS:
            c.erro("grupo_privilegiado", "falha ao ler /etc/group ou /etc/passwd")
    if c.quer("sudo_regra"):
        try:
            _sudo(c, leitor)
        except _ERROS:
            c.erro("sudo_regra", "falha ao ler o sudoers")
    return c
