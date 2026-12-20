"""Coletor do journald: autenticação do sshd, uso do sudo, sessões e reinícios.

O texto das mensagens é escrito em parte pelo invasor (nome de usuário tentado, comando do
sudo). Por isso: só vale entrada de origem confiável (campos que o journald preenche, não a
mensagem), o IP sai sempre do FIM da linha e o texto hostil fica só no campo hostil do fato.
"""
from __future__ import annotations

import json
import re

from guardiao import higiene, modelos, tempo
from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import ParametroInvalido

TIPOS = ("ssh_falha", "ssh_entrada", "sudo_uso", "sessao_evento", "reinicio", "journal_estado")

EXES_SSHD = frozenset({"/usr/sbin/sshd", "/usr/sbin/sshd-session", "/usr/sbin/sshd-auth"})
UNIDADES_SSH = frozenset({"ssh.service", "sshd.service"})
EXE_SUDO = "/usr/bin/sudo"
BOOT_ID = "/proc/sys/kernel/random/boot_id"
PASTA_PERSISTENTE = "/var/log/journal"
MAX_HOSTIL = 400

_USA_SSH = ("ssh_falha", "ssh_entrada", "sessao_evento", "journal_estado")
_USA_SUDO = ("sudo_uso", "sessao_evento", "journal_estado")
# consulta -> (leitura, chave do cursor, chave do último instante)
_CONSULTAS = {
    "ssh": ("journal_ssh", "cursor", "ultimo_us"),
    "sudo": ("journal_sudo", "cursor_sudo", "ultimo_us_sudo"),
}

_CURSOR_LINHA = re.compile(r"-- cursor: (\S{1,512})")
_NOME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}\$?")
_TERMINAL = re.compile(r"[A-Za-z0-9][A-Za-z0-9/._-]{0,31}")
_HEX32 = re.compile(r"[0-9a-f]{32}")

# Analisadores do sshd. O nome de usuário (.*) é guloso: o ' from <ip> port <n>' usado é sempre o
# último da linha, o que o sshd escreveu depois do nome.
_FIM = r" from (?P<ip>[0-9A-Fa-f:.]{2,45}) port (?P<porta>\d{1,5})"
_FIM_PREAUTH = r" (?P<ip>[0-9A-Fa-f:.]{2,45}) port (?P<porta>\d{1,5})"
_SSH_FALHAS = (
    (re.compile(r"Failed (?P<metodo>password|publickey|keyboard-interactive/pam|none|hostbased) for "
                r"(?P<inv>invalid user )?(?P<u>.*)" + _FIM + r" ssh2(?:: [A-Z0-9-]{1,32} SHA256:[A-Za-z0-9+/=]{1,120})?"),
     None),
    (re.compile(r"Invalid user (?P<u>.*)" + _FIM), "usuario_invalido"),
    (re.compile(r"Connection closed by (?P<quem>authenticating|invalid) user (?P<u>.*)" + _FIM_PREAUTH + r" \[preauth\]"),
     "desistiu"),
    (re.compile(r"Disconnecting (?P<quem>authenticating|invalid) user (?P<u>.*)" + _FIM_PREAUTH
                + r": Too many authentication failures \[preauth\]"), "excesso"),
    (re.compile(r"error: maximum authentication attempts exceeded for (?P<inv>invalid user )?(?P<u>.*)" + _FIM
                + r" ssh2 \[preauth\]"), "excesso"),
    (re.compile(r"User (?P<u>.*) from (?P<ip>[0-9A-Fa-f:.]{2,45}) not allowed because [a-zA-Z ]{1,60}"), "negado"),
    (re.compile(r"ROOT LOGIN REFUSED FROM (?P<ip>[0-9A-Fa-f:.]{2,45}) port (?P<porta>\d{1,5})(?: \[preauth\])?"),
     "negado"),
    (re.compile(r"Timeout before authentication for (?P<ip>[0-9A-Fa-f:.]{2,45}) port (?P<porta>\d{1,5})"),
     "tempo_esgotado"),
    (re.compile(r"Connection (?:closed|reset) by" + _FIM_PREAUTH + r"(?: \[preauth\])?"), "protocolo"),
)
# Prefixo fixo: o que vem depois do IP é a oferta do cliente e não é lido.
_SSH_PROTOCOLO = (
    re.compile(r"Unable to negotiate with (?P<ip>[0-9A-Fa-f:.]{2,45}) port (?P<porta>\d{1,5}): "),
    re.compile(r"banner exchange: Connection from (?P<ip>[0-9A-Fa-f:.]{2,45}) port (?P<porta>\d{1,5}): "),
)
_ACEITO = re.compile(r"Accepted (?P<metodo>password|publickey|keyboard-interactive/pam|hostbased|gssapi-with-mic) "
                     r"for (?P<u>\S{1,64})" + _FIM + r" ssh2(?:: (?P<tipo>[A-Z0-9-]{1,32}) (?P<fp>SHA256:[A-Za-z0-9+/=]{1,110}))?")
_SESSAO = re.compile(r"pam_unix\((?P<servico>[a-z][a-z0-9-]{0,31}):session\): session (?P<acao>opened|closed) "
                     r"for user (?P<u>[^ (]{1,64})(?:\(uid=\d+\))?(?: by (?P<por>[^ (]{0,64})(?:\(uid=\d+\))?)?")
_SUDO = re.compile(r"\s*(?P<u>\S{1,64}) : (?:(?!TTY=|PWD=)(?P<pre>[^;]{1,80}) ; )?(?:TTY=(?P<tty>[^ ;]{1,64}) ; )?"
                   r"PWD=(?P<pwd>.*?) ; USER=(?P<como>[^ ;]{1,64}) ; (?:GROUP=[^ ;]{1,64} ; )?"
                   r"(?:ENV=.*? ; )?COMMAND=(?P<cmd>.*)")
_METODOS = {"password": "senha", "publickey": "chave", "keyboard-interactive/pam": "senha"}


# -- leitura -------------------------------------------------------------------------------


def _texto(valor):
    """Valor de campo do `journalctl -o json` -> texto, ou None se não serve."""
    if isinstance(valor, str):
        return valor
    if isinstance(valor, list) and valor and all(isinstance(n, int) and not isinstance(n, bool) and 0 <= n < 256
                                                 for n in valor):
        return bytes(valor).decode("utf-8", "replace")
    return None  # null (mensagem grande), campo repetido (lista de textos) ou outro tipo


def _entradas(texto: str):
    """Saída do journalctl -> (entradas, cursor novo ou None, linhas que não eram JSON).

    Cada entrada é um dict só de textos. Campo que não vira texto (MESSAGE null, campo
    repetido) fica de fora: na conferência de origem, campo ausente reprova.
    """
    entradas, cursor, ruins = [], None, 0
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha:
            continue
        m = _CURSOR_LINHA.fullmatch(linha)
        if m:
            cursor = m.group(1)
            continue
        try:
            bruto = json.loads(linha)
        except ValueError:
            ruins += 1
            continue
        if not isinstance(bruto, dict):
            ruins += 1
            continue
        entrada = {}
        for nome, valor in bruto.items():
            t = _texto(valor)
            if t is not None and isinstance(nome, str):
                entrada[nome] = t
        entradas.append(entrada)
    if cursor is None:
        for entrada in reversed(entradas):
            if entrada.get("__CURSOR"):
                cursor = entrada["__CURSOR"]
                break
    return entradas, cursor, ruins


def _confiavel_ssh(entrada: dict) -> bool:
    return (entrada.get("_UID") == "0" and entrada.get("_EXE") in EXES_SSHD
            and entrada.get("_SYSTEMD_UNIT") in UNIDADES_SSH)


def _confiavel_sudo(entrada: dict) -> bool:
    return entrada.get("_EXE") == EXE_SUDO


def _instante_us(entrada: dict):
    t = entrada.get("__REALTIME_TIMESTAMP", "")
    return int(t) if t.isdigit() and len(t) <= 19 else None


def _boot(texto) -> str | None:
    """boot_id com ou sem hífens -> 32 hex minúsculos, ou None."""
    if not isinstance(texto, str):
        return None
    b = texto.strip().replace("-", "").lower()
    return b if _HEX32.fullmatch(b) else None


# -- análise de mensagens --------------------------------------------------------------------


def _ip_externo(texto):
    """IP canônico, ou None se inválido ou loopback (o ssh-audit do próprio guardião)."""
    ip = higiene.ip_canonico(texto)
    if ip is None or higiene.alcance(ip) == "loopback":
        return None
    return ip


def _porta(texto):
    if texto is None:
        return None
    n = int(texto)
    return n if 1 <= n <= 65535 else None


def _hostil(texto) -> str:
    return higiene.limpar(texto, MAX_HOSTIL)


def _nome(texto):
    return texto if isinstance(texto, str) and _NOME.fullmatch(texto) else None


def _analisar_ssh(mensagem: str):
    """Mensagem do sshd -> (tipo, dados sem pid) ou None. Origem loopback vira None."""
    m = _ACEITO.fullmatch(mensagem)
    if m:
        ip, usuario = _ip_externo(m.group("ip")), _nome(m.group("u"))
        if ip is None or usuario is None:
            return None
        return "ssh_entrada", {
            "usuario": usuario, "ip": ip, "porta": _porta(m.group("porta")),
            "metodo": _METODOS.get(m.group("metodo"), "outro"),
            "impressao_chave": m.group("fp"), "tipo_chave": m.group("tipo")}
    for padrao in _SSH_PROTOCOLO:
        m = padrao.match(mensagem)
        if m:
            return _falha(m, "protocolo")
    for padrao, classe in _SSH_FALHAS:
        m = padrao.fullmatch(mensagem)
        if m:
            return _falha(m, classe)
    return None


def _falha(m, classe):
    ip = _ip_externo(m.group("ip"))
    if ip is None:
        return None
    grupos = m.groupdict()
    usuario = grupos.get("u")
    existe = None
    metodo = "nenhum"
    if classe is None:  # Failed <metodo>
        metodo = _METODOS.get(grupos["metodo"], "outro")
        classe = "chave_recusada" if metodo == "chave" else "senha_errada"
    if "inv" in grupos:
        existe = grupos["inv"] is None
    elif grupos.get("quem"):
        existe = grupos["quem"] == "authenticating"
    elif classe == "usuario_invalido":
        existe = False
    return "ssh_falha", {
        "classe": classe, "usuario": None if usuario is None else _hostil(usuario), "usuario_existe": existe,
        "ip": ip, "porta": _porta(grupos.get("porta")), "metodo": metodo}


def _analisar_sessao(mensagem: str):
    m = _SESSAO.fullmatch(mensagem)
    if not m or _nome(m.group("u")) is None:
        return None
    return "sessao_evento", {
        "acao": "aberta" if m.group("acao") == "opened" else "fechada", "usuario": m.group("u"),
        "servico": m.group("servico"), "por": _nome(m.group("por"))}


def _analisar_sudo(mensagem: str):
    m = _SUDO.fullmatch(mensagem)
    if not m or _nome(m.group("u")) is None:
        return None
    pre = (m.group("pre") or "").strip()
    if not pre:
        classe = "ok"
    elif pre == "user NOT in sudoers" or pre.startswith("command not allowed") or pre.startswith("user NOT authorized"):
        classe = "nao_autorizado"
    elif "incorrect password attempt" in pre:
        classe = "senha_errada"
    else:
        classe = "outro"
    return "sudo_uso", {
        "usuario": m.group("u"), "como": _nome(m.group("como")), "comando": _hostil(m.group("cmd")),
        "pasta": _hostil(m.group("pwd")), "terminal": m.group("tty") if m.group("tty") and _TERMINAL.fullmatch(m.group("tty")) else None,
        "sucesso": classe == "ok", "classe": classe}


def _analisar(consulta: str, mensagem: str):
    """(tipo, dados) da mensagem conforme a consulta que a trouxe, ou None."""
    achado = _analisar_sessao(mensagem)
    if achado:
        servico = achado[1]["servico"]
        if (consulta == "ssh") != (servico == "sshd"):
            return None
        return achado
    return _analisar_ssh(mensagem) if consulta == "ssh" else _analisar_sudo(mensagem)


# -- coleta ----------------------------------------------------------------------------------


def _iniciar(leitor, mem: dict, consultas) -> str:
    """Primeira vez (ou cursor perdido): guarda a posição atual do diário. Devolve motivo de falha ou ""."""
    s = leitor.rodar("journal_cursor")
    if motivo(s):
        return motivo(s)
    entradas, cursor, _ = _entradas(s.saida)
    if cursor is None:
        return "cursor do journald ilegível" if s.saida.strip() else "journald vazio"
    for q in consultas:
        _, chave_cursor, chave_us = _CONSULTAS[q]
        mem[chave_cursor] = cursor
        us = _instante_us(entradas[-1]) if entradas else None
        if us is not None:
            mem[chave_us] = max(us, mem.get(chave_us, 0) or 0)
    boot = _boot(entradas[-1].get("_BOOT_ID")) if entradas else None
    if boot and not mem.get("boot_id"):
        mem["boot_id"] = boot
    return ""


def _ler_consulta(leitor, mem: dict, consulta: str, estado: dict):
    """Entradas novas de uma consulta: (lista, motivo de erro). Atualiza `mem` e `estado`."""
    nome, chave_cursor, chave_us = _CONSULTAS[consulta]
    try:
        s = leitor.rodar(nome, cursor=mem[chave_cursor])
    except (ParametroInvalido, ValueError):  # cursor guardado não passa no validador
        s = None
    if s is None or (s.codigo == 1 and not s.ausente and not s.esgotou):
        estado["cursor_perdido"] = True
        return [], _iniciar(leitor, mem, (consulta,))
    if motivo(s):
        return [], motivo(s)
    entradas, cursor, _ = _entradas(s.saida)
    anterior = mem.get(chave_us)
    novas = []
    for entrada in entradas:
        us = _instante_us(entrada)
        if us is None:
            continue
        if anterior is not None and us <= anterior:
            estado["cursor_perdido"] = True  # cursor inexistente devolve o diário inteiro
            estado["descartadas"] += 1
            continue
        novas.append((us, entrada))
    estado["lidas"] += len(entradas)
    if cursor:
        mem[chave_cursor] = cursor
    if novas:
        mais_nova = max(us for us, _ in novas)
        mem[chave_us] = mais_nova
        if anterior is not None:
            estado["intervalo_s"] = max(estado["intervalo_s"], (mais_nova - anterior) // 1_000_000)
    return novas, ""


def _teto(cfg) -> int:
    try:
        n = int(cfg["registros"]["max_linhas_ciclo"])
    except (KeyError, TypeError, ValueError):
        n = 5000
    return max(1, n)


def _boot_atual(leitor):
    try:
        return _boot(leitor.ler_texto(BOOT_ID, 256))
    except OSError:
        return None


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    mem = memoria if memoria is not None else {}
    consultas = [q for q, usa in (("ssh", _USA_SSH), ("sudo", _USA_SUDO)) if c.quer(*usa)]
    precisa_diario = bool(consultas)
    estado = {"lidas": 0, "aceitas": 0, "recusadas": 0, "descartadas": 0, "intervalo_s": 0,
              "cursor_perdido": False}
    falhas = {}
    novas = []
    if precisa_diario:
        try:
            if not all(mem.get(_CONSULTAS[q][1]) for q in consultas):
                falha = _iniciar(leitor, mem, _CONSULTAS)
                if falha:
                    for q in consultas:
                        falhas[q] = falha
            else:
                for q in consultas:
                    lista, falha = _ler_consulta(leitor, mem, q, estado)
                    if falha:
                        falhas[q] = falha
                    novas += [(us, q, e) for us, e in lista]
        except (OSError, ValueError, KeyError, IndexError):
            for q in consultas:
                falhas.setdefault(q, "leitura do journald falhou")
    novas.sort(key=lambda item: item[0])
    teto = _teto(cfg)
    if len(novas) > teto:
        estado["descartadas"] += len(novas) - teto
        novas = novas[-teto:]

    _eventos(c, novas, estado)
    _reinicios(c, leitor, mem, novas)

    for q, falha in falhas.items():
        for tipo in (_USA_SSH if q == "ssh" else _USA_SUDO):
            if c.quer(tipo):
                c.erro(tipo, falha)
    if c.quer("journal_estado") and "journal_estado" not in c.erros:
        try:
            persistente = leitor.existe(PASTA_PERSISTENTE)
        except (OSError, ValueError):
            persistente = None
        c.fato("journal_estado", "journal_estado", {**estado, "persistente": persistente})
    return c


def _eventos(c: Coleta, novas, estado: dict) -> None:
    for us, consulta, entrada in novas:
        mensagem = entrada.get("MESSAGE")
        if not mensagem:
            continue
        try:
            achado = _analisar(consulta, mensagem)
            if achado is None:
                continue
            tipo, dados = achado
            confiavel = _confiavel_ssh(entrada) if consulta == "ssh" else _confiavel_sudo(entrada)
            if not confiavel:
                estado["recusadas"] += 1
                continue
            if not c.quer(tipo):
                continue
            pid = entrada.get("_PID", "")
            dados["pid"] = int(pid) if pid.isdigit() and len(pid) <= 10 else None
            quando = tempo.iso(tempo.de_epoch(us // 1_000_000))
            chave = modelos.chave_de(entrada.get("__CURSOR") or f"{consulta}:{us}")
            if c.fato(tipo, chave, dados, quando) is not None:
                estado["aceitas"] += 1
        except (ValueError, KeyError, IndexError):
            continue


def _reinicios(c: Coleta, leitor, mem: dict, novas) -> None:
    if not c.quer("reinicio"):
        for _, _, entrada in novas:  # mantém a referência em dia mesmo sem emitir
            b = _boot(entrada.get("_BOOT_ID"))
            if b:
                mem["boot_id"] = b
        return
    try:
        sequencia = [(us, _boot(e.get("_BOOT_ID"))) for us, _, e in novas]
        atual = _boot_atual(leitor)
        if atual:
            sequencia.append((None, atual))
        anterior = mem.get("boot_id")
        for us, boot in sequencia:
            if not boot or boot == anterior:
                continue
            if anterior:
                quando = tempo.iso(tempo.de_epoch(us // 1_000_000)) if us is not None else None
                c.fato("reinicio", boot, {"boot_id": boot, "boot_anterior": anterior}, quando)
            anterior = boot
        if anterior:
            mem["boot_id"] = anterior
    except (OSError, ValueError, KeyError, IndexError):
        c.erro("reinicio", "leitura do boot falhou")
