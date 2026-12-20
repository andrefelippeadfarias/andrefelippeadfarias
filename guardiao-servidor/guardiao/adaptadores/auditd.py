"""Adaptador do auditd: estado do daemon e das regras do guardião, e os eventos das três chaves.

Os eventos vêm do `ausearch -k guardiao_<chave> --format raw` (um registro por linha; o CSV não
traz chave, PID nem argumentos). O `--checkpoint` não foi confirmado no servidor, então a busca
é sempre completa e o que é novo se separa pelo maior (instante, série) já visto, guardado em
`memoria["ultimo"]`. A regra carregada se confere pela chave, nunca pelo texto da listagem
(`auditctl -l` mostra `exe!=` como `exe=`).
"""
from __future__ import annotations

import re
import string

from guardiao import higiene, modelos, tempo
from guardiao.coletores.comum import Coleta, motivo

TIPOS = ("auditd", "audit_isca", "audit_exec_web", "audit_sensivel")
CHAVES = ("guardiao_isca", "guardiao_sensivel", "guardiao_exec_web")
# tipo de evento -> (leitura, chave da regra)
EVENTOS = {
    "audit_isca": ("ausearch_isca", "guardiao_isca"),
    "audit_sensivel": ("ausearch_sensivel", "guardiao_sensivel"),
    "audit_exec_web": ("ausearch_exec_web", "guardiao_exec_web"),
}
MAX_EVENTOS = 500          # por tipo e por coleta; o resto fica para o próximo ciclo
MAX_COMANDO = 4000
MAX_ARGS = 256
_SEM_UID = 4294967295      # (uint32)-1: auid "unset"
_ERROS = (OSError, ValueError, KeyError, IndexError)
_SEP_ENRIQUECIDO = "\x1d"  # o raw do ausearch 3.x cola UID="nome" SYSCALL=nome depois deste byte
_MSG = re.compile(r"msg=audit\((\d{1,12})\.(\d{1,6}):(\d{1,20})\):")
_TIPO = re.compile(r"^type=([A-Z_]{1,40}) ")
_CAMPO = re.compile(r'([A-Za-z_][A-Za-z0-9_]{0,40})=("[^"]*"|\S*)')
_HEX = set(string.hexdigits)


# -- analisadores (puros) -------------------------------------------------------
def _campos(texto: str) -> dict:
    """`a=1 b="x y" c=414243` -> {nome: valor cru}; aspas ficam para `_valor` decidir."""
    campos: dict = {}
    for nome, valor in _CAMPO.findall(texto):
        campos.setdefault(nome, valor)
    return campos


def _bruto(valor) -> bytes | None:
    """Valor de campo do auditd em bytes: entre aspas é literal; sem aspas é hexadecimal.

    `(null)` e `(none)` viram None; hex malformado também (valor estranho não se adivinha).
    """
    if valor is None or valor == "" or valor in ("(null)", "(none)"):
        return None
    if len(valor) >= 2 and valor[0] == valor[-1] == '"':
        return valor[1:-1].encode("utf-8", "surrogateescape")
    if len(valor) % 2 or not set(valor) <= _HEX:
        return None
    return bytes.fromhex(valor)


def _texto(valor) -> str:
    dados = _bruto(valor)
    return "" if dados is None else dados.decode("utf-8", "replace")


def _inteiro(valor):
    try:
        n = int(valor)
    except (TypeError, ValueError):
        return None
    return None if n < 0 or n >= _SEM_UID else n


def _eventos(texto: str) -> list:
    """Saída do `ausearch --format raw` (ou padrão, com `----`) -> eventos em ordem (instante, série).

    Cada evento: {"ms", "serie", "segundos", "registros": {tipo: [campos]}, "enriquecido": {...}}.
    Linha que não tem `msg=audit(epoch:serie)` é ignorada.
    """
    eventos: dict = {}
    for linha in texto.split("\n"):  # splitlines() quebraria no separador 0x1d
        tipo = _TIPO.match(linha)
        msg = _MSG.search(linha)
        if not tipo or not msg:
            continue
        seg, fracao, serie = msg.group(1), msg.group(2), int(msg.group(3))
        ms = int(seg) * 1000 + int(fracao.ljust(3, "0")[:3])
        resto = linha[msg.end():]
        cru, _, rico = resto.partition(_SEP_ENRIQUECIDO)
        ev = eventos.setdefault((ms, serie), {"ms": ms, "serie": serie, "segundos": int(seg),
                                              "registros": {}, "enriquecido": {}})
        ev["registros"].setdefault(tipo.group(1), []).append(_campos(cru))
        for nome, valor in _campos(rico).items():
            ev["enriquecido"].setdefault(nome, valor)
    return [eventos[k] for k in sorted(eventos)]


def _analisar_estado(texto: str) -> dict:
    """`auditctl -s` -> {nome: inteiro} das linhas `nome valor`."""
    estado = {}
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) >= 2 and partes[1].isdigit():
            estado[partes[0]] = int(partes[1])
    return estado


def _analisar_regras(texto: str) -> tuple:
    """`auditctl -l` -> (total de regras, regras com chave guardiao_*, chaves do guardião presentes)."""
    total, nossas, chaves = 0, 0, set()
    for linha in texto.splitlines():
        partes = linha.split()
        if not partes or partes[0] not in ("-a", "-w", "-A"):
            continue
        total += 1
        achadas = set()
        for i, p in enumerate(partes):
            if p == "-k" and i + 1 < len(partes):
                achadas.add(partes[i + 1])
            elif p.startswith("key="):
                achadas.add(p[4:])
            elif p == "-F" and i + 1 < len(partes) and partes[i + 1].startswith("key="):
                achadas.add(partes[i + 1][4:])
        guardiao = {k for k in achadas if k.startswith("guardiao_")}
        if guardiao:
            nossas += 1
            chaves |= guardiao & set(CHAVES)
    return total, nossas, [k for k in CHAVES if k in chaves]


# -- montagem dos dados de um evento ---------------------------------------------
def _primeiro(ev: dict, tipo: str) -> dict:
    lista = ev["registros"].get(tipo) or [{}]
    return lista[0]


def _caminho(ev: dict):
    """Caminho acessado (PATH que não é a pasta-mãe), absoluto pelo CWD quando vem relativo."""
    nomes, maes = [], []
    for reg in ev["registros"].get("PATH", []):
        nome = _bruto(reg.get("name"))
        if nome:
            (maes if reg.get("nametype") == "PARENT" else nomes).append(nome)
    if not nomes:
        return None
    nome = nomes[0]
    if not nome.startswith(b"/"):
        # nome relativo: a pasta-mãe absoluta do mesmo evento vale mais que o CWD (openat com dirfd)
        absolutas = [m for m in maes if m.startswith(b"/")]
        pasta = absolutas[0] if absolutas else _bruto(_primeiro(ev, "CWD").get("cwd"))
        if not pasta or not pasta.startswith(b"/"):
            return None
        nome = pasta.rstrip(b"/") + b"/" + nome
    try:
        return higiene.caminho_seguro(nome)
    except ValueError:
        return None


def _seguro_ou_nulo(valor):
    dados = _bruto(valor)
    if not dados or not dados.startswith(b"/"):
        return None
    try:
        return higiene.caminho_seguro(dados)
    except ValueError:
        return None


def _comando(ev: dict):
    execve = _primeiro(ev, "EXECVE")
    if "argc" in execve:
        n = _inteiro(execve.get("argc")) or 0
        partes = [_texto(execve.get(f"a{i}")) for i in range(min(n, MAX_ARGS))]
    else:
        titulo = _bruto(_primeiro(ev, "PROCTITLE").get("proctitle"))
        if titulo is None:
            return None
        partes = [p.decode("utf-8", "replace") for p in titulo.split(b"\x00")]
    linha = higiene.limpar(" ".join(partes), MAX_COMANDO)
    return linha or None


def _dados(ev: dict, chave: str) -> dict:
    sc = _primeiro(ev, "SYSCALL")
    rico = ev["enriquecido"]
    uid = _inteiro(sc.get("uid"))
    usuario = _texto(rico.get("UID")) if "UID" in rico else ""
    usuario = higiene.limpar(usuario, 64) or None
    if usuario in ("unset", "unknown") or (usuario and usuario.startswith("unknown(")):
        usuario = None
    pid = _inteiro(sc.get("pid"))
    comm = higiene.limpar(_texto(sc.get("comm")), 64) or None
    return {
        "serie": ev["serie"],
        "chave_regra": chave,
        "sucesso": sc.get("success") == "yes",
        "usuario": usuario,
        "uid": uid,
        "auid": _inteiro(sc.get("auid")),
        "pid": pid if pid else None,
        "ppid": _inteiro(sc.get("ppid")),
        "exe": _seguro_ou_nulo(sc.get("exe")),
        "comm": comm,
    }


def _operacao(ev: dict):
    nome = ev["enriquecido"].get("SYSCALL")
    if nome and re.fullmatch(r"[a-z0-9_]{1,40}", nome):
        return nome
    numero = _inteiro(_primeiro(ev, "SYSCALL").get("syscall"))
    return None if numero is None else f"syscall {numero}"


def _chave_fato(ev: dict) -> str:
    instante = tempo.de_epoch(ev["ms"] / 1000)
    return modelos.chave_de(instante.strftime("%Y-%m-%d"), instante.strftime("%H:%M:%S.") +
                            f"{ev['ms'] % 1000:03d}", ev["serie"])


# -- coleta ----------------------------------------------------------------------
def _coletar_estado(c: Coleta, leitor) -> bool:
    """Fato `auditd`. Devolve se a ferramenta está ausente (os eventos saem vazios)."""
    s = leitor.rodar("auditctl_estado")
    dados = {"estado": "ok", "versao": None, "habilitado": None, "regras": None,
             "regras_guardiao": None, "chaves": [], "perdidos": None}
    if s.ausente:
        dados["estado"] = "ausente"
        c.fato("auditd", "auditd", dados)
        return True
    if motivo(s):
        dados["estado"] = "erro"
        c.fato("auditd", "auditd", dados)
        return False
    st = _analisar_estado(s.saida)
    if "enabled" not in st:
        raise ValueError("auditctl -s ilegível")
    dados["habilitado"] = st["enabled"] if 0 <= st["enabled"] <= 2 else None
    dados["perdidos"] = st.get("lost")
    if st["enabled"] == 0 or st.get("pid", 0) == 0:
        dados["estado"] = "desligado"
    r = leitor.rodar("auditctl_regras")
    if motivo(r):
        dados["estado"] = "erro"
    else:
        dados["regras"], dados["regras_guardiao"], dados["chaves"] = _analisar_regras(r.saida)
    c.fato("auditd", "auditd", dados)
    return False


def _coletar_eventos(c: Coleta, leitor, tipo: str, ultimos: dict, ausente: bool) -> None:
    leitura, chave = EVENTOS[tipo]
    if ausente:
        return
    s = leitor.rodar(leitura)
    if s.ausente:
        return
    if motivo(s):
        c.erro(tipo, motivo(s))
        return
    eventos = [e for e in _eventos(s.saida) if (_primeiro(e, "SYSCALL").get("key") or "") == f'"{chave}"']
    anterior = ultimos.get(tipo)
    if anterior is None:
        ultimos[tipo] = [eventos[-1]["ms"], eventos[-1]["serie"]] if eventos else [0, 0]
        return
    base = (int(anterior[0]), int(anterior[1]))
    novos = [e for e in eventos if (e["ms"], e["serie"]) > base][:MAX_EVENTOS]
    for ev in novos:
        dados = _dados(ev, chave)
        if tipo == "audit_isca":
            dados["caminho"] = _caminho(ev)
        elif tipo == "audit_sensivel":
            dados["caminho"] = _caminho(ev)
            dados["operacao"] = _operacao(ev)
        else:
            dados["comando"] = _comando(ev)
            dados["pasta"] = _seguro_ou_nulo(_primeiro(ev, "CWD").get("cwd"))
        c.fato(tipo, _chave_fato(ev), dados, quando=tempo.iso(tempo.de_epoch(ev["segundos"])))
    if novos:
        ultimos[tipo] = [novos[-1]["ms"], novos[-1]["serie"]]


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    memoria = {} if memoria is None else memoria
    ultimos = memoria.get("ultimo")
    if not isinstance(ultimos, dict):
        ultimos = memoria["ultimo"] = {}
    ligado = bool((cfg.get("adaptadores") or {}).get("auditd", True))
    if not ligado:
        if c.quer("auditd"):
            c.fato("auditd", "auditd", {"estado": "desligado", "versao": None, "habilitado": None, "regras": None,
                                        "regras_guardiao": None, "chaves": [], "perdidos": None})
        return c
    ausente = False
    if c.quer("auditd"):
        try:
            ausente = _coletar_estado(c, leitor)
        except _ERROS:
            c.erro("auditd", "estado do auditd ilegível")
    for tipo in EVENTOS:
        if not c.quer(tipo):
            continue
        try:
            _coletar_eventos(c, leitor, tipo, ultimos, ausente)
        except _ERROS:
            c.erro(tipo, "saída do ausearch ilegível")
    return c
