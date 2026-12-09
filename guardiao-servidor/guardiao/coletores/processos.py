"""Coletor de processos: um fato por processo, lido de /proc pelo `Leitor`.

A identidade é (pid, inicio) mais o destino de /proc/<pid>/exe. `comm` e `cmdline` são
escolhidos pelo próprio processo: só vão nos campos hostis.
"""
from __future__ import annotations

from guardiao import higiene, modelos, tempo
from guardiao.coletores.comum import Coleta
from guardiao.coletores.rede_local import _unidade_de_cgroup

TIPOS = ("processo",)

MAX_PROCESSOS = 4096
CLK_TCK = 100  # o Linux entrega 100 ticks por segundo ao espaço do usuário em todas as arquiteturas comuns
PF_KTHREAD = 0x00200000
_ESTADOS = frozenset("RSDTtZXI")
_CONTEINER = ("docker", "containerd", "lxc", "libpod", "kubepods", "machine.slice")
_ERROS = (OSError, ValueError, KeyError, IndexError)


# ---------------------------------------------------------------------------
# Analisadores (funções puras)
# ---------------------------------------------------------------------------

def _analisar_stat(texto: str) -> dict:
    """/proc/<pid>/stat. O nome pode conter ') S 1 (': separa pelo ÚLTIMO ')'."""
    abre, fecha = texto.index("("), texto.rindex(")")
    campos = texto[fecha + 2:].split()  # campos[0] é o campo 3 (estado)
    estado = campos[0]
    return {
        "pid": int(texto[:abre]),
        "comm": texto[abre + 1:fecha],
        "estado": estado if len(estado) == 1 and estado in _ESTADOS else "?",
        "ppid": int(campos[1]),
        "flags": int(campos[6]),
        "cpu_ticks": int(campos[11]) + int(campos[12]),
        "inicio": int(campos[19]),
    }


def _analisar_status(texto: str) -> dict:
    """uid real e efetivo, e VmRSS (kB; thread de kernel não tem)."""
    valores = {}
    for linha in texto.splitlines():
        nome, _, resto = linha.partition(":")
        valores[nome] = resto.split()
    uids = valores["Uid"]
    rss = valores.get("VmRSS") or ["0"]
    return {"uid": int(uids[0]), "euid": int(uids[1]), "mem_kb": int(rss[0])}


def _analisar_cmdline(dados: bytes):
    """Argumentos separados por NUL -> texto unido por espaço, até o limite hostil; None se vazio."""
    texto = dados.replace(b"\x00", b" ").decode("utf-8", "replace").rstrip(" ")
    return texto[:modelos.LIMITE_HOSTIL] or None


def _analisar_exe(alvo):
    """Destino de /proc/<pid>/exe -> (exe seguro ou None, apagado, em_memoria)."""
    if alvo is None:
        return None, False, False
    apagado = alvo.endswith(" (deleted)")
    if apagado:
        alvo = alvo[:-len(" (deleted)")]
    em_memoria = alvo.startswith("/memfd:") or alvo.startswith("memfd:") or alvo.startswith("/dev/shm/")
    if alvo.startswith("/memfd:") or alvo.startswith("memfd:") or not alvo.startswith("/"):
        return None, apagado, em_memoria
    return higiene.caminho_seguro(alvo), apagado, em_memoria


def _tipo_fd(alvo) -> str:
    if alvo.startswith("socket:["):
        return "socket"
    if alvo.startswith("pipe:["):
        return "pipe"
    if alvo == "/dev/null":
        return "nulo"
    if alvo.startswith(("/dev/pts/", "/dev/tty", "/dev/console")):
        return "terminal"
    if alvo.startswith("/"):
        return "arquivo"
    return "outro"


def _analisar_passwd(texto: str) -> dict:
    contas = {}
    for linha in texto.splitlines():
        partes = linha.split(":")
        if len(partes) >= 3 and partes[2].isdigit():
            nome = higiene.limpar(partes[0], 64)
            if nome and int(partes[2]) not in contas:
                contas[int(partes[2])] = nome
    return contas


# ---------------------------------------------------------------------------
# Coleta
# ---------------------------------------------------------------------------

def _link(leitor, caminho: str):
    try:
        return leitor.link(caminho)
    except OSError:
        return None


def _exe_confere(leitor, base: str, exe, apagado: bool, em_memoria: bool) -> bool:
    """Prova por dispositivo e inode que o exe em execução é o arquivo desse caminho; na dúvida, falso."""
    if not exe or apagado or em_memoria:
        return False
    try:
        return leitor.mesmo_arquivo(base + "/exe", exe)
    except OSError:
        return False


def _fd(leitor, pid: int, n: int) -> str:
    try:
        return _tipo_fd(leitor.link(f"/proc/{pid}/fd/{n}"))
    except FileNotFoundError:
        return "fechado"
    except OSError:
        return "desconhecido"


def _um_processo(leitor, pid: int, contas: dict) -> dict:
    """Dados do fato. OSError aqui quer dizer que o processo sumiu (ou é ilegível): quem chama pula."""
    base = f"/proc/{pid}"
    stat = _analisar_stat(leitor.ler_texto(base + "/stat", 4096))
    status = _analisar_status(leitor.ler_texto(base + "/status", 65536))
    cmdline = _analisar_cmdline(leitor.ler(base + "/cmdline", modelos.LIMITE_HOSTIL * 4))
    try:
        comm = leitor.ler_texto(base + "/comm", 256).rstrip("\n")
    except OSError:
        comm = stat["comm"]
    exe, apagado, em_memoria = _analisar_exe(_link(leitor, base + "/exe"))
    cwd = _link(leitor, base + "/cwd")
    try:
        cgroup, unidade = _unidade_de_cgroup(leitor.ler_texto(base + "/cgroup", 65536))
    except OSError:
        cgroup, unidade = None, None
    return {
        "pid": pid,
        "ppid": stat["ppid"],
        "inicio": stat["inicio"],
        "uid": status["uid"],
        "euid": status["euid"],
        "usuario": contas.get(status["uid"]),
        "exe": exe,
        "exe_apagado": apagado,
        "exe_em_memoria": em_memoria,
        "exe_confere": _exe_confere(leitor, base, exe, apagado, em_memoria),
        "comm": comm[:64],
        "cmdline": cmdline,
        "cwd": higiene.caminho_seguro(cwd) if cwd and cwd.startswith("/") else None,
        "unidade": higiene.limpar(unidade, 200) if unidade else None,
        "cgroup": higiene.limpar(cgroup, 500) or None if cgroup else None,
        "em_conteiner": bool(cgroup) and any(m in cgroup for m in _CONTEINER),
        "fd0": _fd(leitor, pid, 0),
        "fd1": _fd(leitor, pid, 1),
        "fd2": _fd(leitor, pid, 2),
        "thread_de_kernel": bool(stat["flags"] & PF_KTHREAD),
        "estado": stat["estado"],
        "cpu_ticks": stat["cpu_ticks"],
        "cpu_pct": None,
        "mem_kb": status["mem_kb"],
    }


def _processos(c: Coleta, leitor, agora, memoria: dict) -> None:
    limite = MAX_PROCESSOS + 1024  # /proc também tem umas 60 entradas que não são processo
    nomes = leitor.listar("/proc", limite)
    pids = sorted(int(n) for n in nomes if n.isdigit() and n[0] != "0")
    if len(nomes) >= limite or len(pids) > MAX_PROCESSOS:
        c.erro("processo", f"mais de {MAX_PROCESSOS} processos")
        return
    try:
        contas = _analisar_passwd(leitor.ler_texto("/etc/passwd", 4 * 1024 * 1024))
    except OSError:
        contas = {}
    agora_s = tempo.epoch(agora)
    antes = memoria.get("cpu") if isinstance(memoria.get("cpu"), dict) else {}
    antes_s = memoria.get("epoch")
    intervalo = agora_s - antes_s if isinstance(antes_s, int) and not isinstance(antes_s, bool) else 0
    ticks = {}
    for pid in pids:
        try:
            dados = _um_processo(leitor, pid, contas)
        except _ERROS:
            continue  # sumiu no meio da leitura
        chave = f"{pid}-{dados['inicio']}"
        anterior = antes.get(chave)
        if intervalo > 0 and isinstance(anterior, int) and 0 <= anterior <= dados["cpu_ticks"]:
            dados["cpu_pct"] = round((dados["cpu_ticks"] - anterior) * 100 / CLK_TCK / intervalo, 2)
        if c.fato("processo", chave, dados):
            ticks[chave] = dados["cpu_ticks"]
    memoria["cpu"] = ticks
    memoria["epoch"] = agora_s


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    memoria = {} if memoria is None else memoria
    if c.quer("processo"):
        try:
            _processos(c, leitor, agora, memoria)
        except _ERROS:
            c.erro("processo", "/proc ilegível")
    return c
