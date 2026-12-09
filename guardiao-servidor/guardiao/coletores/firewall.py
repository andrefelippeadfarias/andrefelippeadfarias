"""Coletor de firewall: `firewall`, `ufw_regra`, `tabela_guardiao` e `nft_elemento`.

Só lê. O ufw, o nftables e o iptables são opcionais: ausente vira campo de presença
falso, nunca erro. A tabela `inet guardiao` ausente (nft com código 1) é fato com
`presente` falso.
"""
from __future__ import annotations

import json
import re

from guardiao import modelos
from guardiao.coletores.comum import Coleta, motivo

TIPOS = ("firewall", "ufw_regra", "tabela_guardiao", "nft_elemento")
_ERROS = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError)
MAX_REGRAS_UFW = 2000
MAX_TABELAS = 200
MAX_ELEMENTOS = 100000
MAX_DEFAULT_UFW = 64 * 1024
_CONJUNTOS_COM_PRAZO = ("banidos4", "banidos6", "saida4", "saida6", "portas_tcp", "portas_udp", "isolamento")
_POLITICAS = ("deny", "reject", "allow")
# Perfis de aplicativo comuns do ufw: o status mostra o nome do perfil no lugar da porta.
_PERFIS = {
    "openssh": (["22"], "tcp"), "nginx full": (["80", "443"], "tcp"), "nginx http": (["80"], "tcp"),
    "nginx https": (["443"], "tcp"), "nginx quic": (["443"], "udp"), "apache": (["80"], "tcp"),
    "apache full": (["80", "443"], "tcp"), "apache secure": (["443"], "tcp"), "postfix": (["25"], "tcp"),
    "postfix smtps": (["465"], "tcp"), "postfix submission": (["587"], "tcp"),
}
_REGRA = re.compile(r"^(?P<para>\S.*?)\s{2,}(?P<acao>ALLOW|DENY|REJECT|LIMIT)(?: (?P<dir>IN|OUT|FWD))?\s+"
                    r"(?P<de>\S.*?)(?:\s+#.*)?\s*$")
_PORTAS = re.compile(r"^(\d{1,5}(?::\d{1,5})?(?:,\d{1,5}(?::\d{1,5})?)*)(?:/(tcp|udp))?$")


# -- analisadores (puros) ---------------------------------------------------------
def _analisar_ufw(texto: str) -> dict:
    """{ativo, entrada, saida, registro, regras: [linhas cruas]} de `ufw status verbose`."""
    r = {"ativo": None, "entrada": None, "saida": None, "registro": None, "regras": []}
    na_tabela = False
    for linha in texto.splitlines():
        if linha.startswith("Status:"):
            r["ativo"] = linha.split(":", 1)[1].strip() == "active"
        elif linha.startswith("Logging:"):
            r["registro"] = linha.split(":", 1)[1].strip().startswith("on")
        elif linha.startswith("Default:"):
            for parte in linha.split(":", 1)[1].split(","):
                m = re.match(r"\s*(\w+) \((incoming|outgoing)\)", parte)
                if m and m.group(1) in _POLITICAS:
                    r["entrada" if m.group(2) == "incoming" else "saida"] = m.group(1)
        elif linha.startswith("--"):
            na_tabela = True
        elif na_tabela and linha.strip():
            r["regras"].append(linha.rstrip())
    if r["ativo"] is None:
        raise ValueError("saída do ufw sem a linha Status")
    return r


def _analisar_regra(linha: str):
    """Dados de `ufw_regra` de uma linha da tabela, ou None se a linha não se entende."""
    m = _REGRA.match(linha)
    if not m:
        return None
    para, de = m.group("para"), m.group("de")
    ipv6 = para.endswith(" (v6)") or de.endswith(" (v6)")
    para_sem = para[:-5] if para.endswith(" (v6)") else para
    interface = None
    if " on " in para_sem:
        para_sem, interface = para_sem.rsplit(" on ", 1)
    alvo = para_sem.split()[-1] if para_sem.split() else ""
    if alvo == "Anywhere" or para_sem == "Anywhere":
        portas, proto = [], "qualquer"
    elif _PORTAS.match(alvo):
        p = _PORTAS.match(alvo)
        portas, proto = p.group(1).split(","), p.group(2) or "qualquer"
    elif para_sem.lower() in _PERFIS:
        portas, proto = list(_PERFIS[para_sem.lower()][0]), _PERFIS[para_sem.lower()][1]
    else:
        return None
    return {"para": para.strip(), "acao": m.group("acao").lower(), "direcao": (m.group("dir") or "IN").lower(),
            "de": de.strip(), "qualquer_origem": de.startswith("Anywhere"), "portas": portas, "proto": proto,
            "interface": interface, "ipv6": ipv6}


def _itens_nft(texto: str) -> list:
    dados = json.loads(texto)
    itens = dados["nftables"]
    if not isinstance(itens, list):
        raise ValueError("JSON do nft sem lista")
    return [i for i in itens if isinstance(i, dict)]


def _analisar_ruleset(texto: str) -> dict:
    """{tabelas: ['inet guardiao', ...], entrada: 'descarta'|'aceita'|'desconhecida'} de `nft -j list ruleset`."""
    tabelas, politicas = [], []
    for item in _itens_nft(texto):
        if "table" in item:
            tabelas.append(f"{item['table']['family']} {item['table']['name']}")
        elif "chain" in item:
            cadeia = item["chain"]
            if cadeia.get("hook") == "input" and cadeia.get("family") in ("ip", "ip6", "inet"):
                politicas.append(cadeia.get("policy", "accept"))
    if "drop" in politicas:
        entrada = "descarta"
    elif politicas:
        entrada = "aceita"
    else:
        entrada = "desconhecida"
    return {"tabelas": tabelas, "entrada": entrada}


def _analisar_iptables(texto: str) -> str:
    for linha in texto.splitlines():
        partes = linha.split()
        if partes[:2] == ["-P", "INPUT"] and len(partes) == 3:
            return {"DROP": "descarta", "ACCEPT": "aceita"}.get(partes[2], "desconhecida")
    return "desconhecida"


def _texto_elemento(valor) -> str:
    if isinstance(valor, dict) and "prefix" in valor:
        return f"{valor['prefix']['addr']}/{int(valor['prefix']['len'])}"
    if isinstance(valor, dict) and "range" in valor:
        a, b = valor["range"]
        return f"{_texto_elemento(a)}-{_texto_elemento(b)}"
    if isinstance(valor, bool) or not isinstance(valor, (str, int)):
        raise ValueError("elemento do nft em forma desconhecida")
    return str(valor)


def _segundos(valor):
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        raise ValueError("prazo do nft fora da forma")
    return valor


def _analisar_tabela(texto: str) -> dict:
    """{cadeias, conjuntos, regras, elementos: {conjunto: [(elemento, prazo_s, restante_s)]}} de `nft -j list table`."""
    cadeias, conjuntos, regras, elementos = [], [], 0, {}
    for item in _itens_nft(texto):
        if "chain" in item:
            cadeias.append(str(item["chain"]["name"]))
        elif "rule" in item:
            regras += 1
        elif "set" in item:
            nome = str(item["set"]["name"])
            conjuntos.append(nome)
            lista = []
            for e in item["set"].get("elem", []):
                if isinstance(e, dict) and "elem" in e:
                    interno = e["elem"]
                    lista.append((_texto_elemento(interno["val"]), _segundos(interno.get("timeout")),
                                  _segundos(interno.get("expires"))))
                else:
                    lista.append((_texto_elemento(e), None, None))
            elementos[nome] = lista
    return {"cadeias": cadeias, "conjuntos": conjuntos, "regras": regras, "elementos": elementos}


def _erro_em(c: Coleta, tipos, texto: str) -> None:
    c.erro_em([t for t in tipos if c.quer(t)], texto)


# -- coleta -----------------------------------------------------------------------
def _ufw_ipv6(leitor):
    try:
        texto = leitor.ler_texto("/etc/default/ufw", MAX_DEFAULT_UFW)
    except OSError:
        return None
    for linha in texto.splitlines():
        nome, _, valor = linha.strip().partition("=")
        if nome == "IPV6":
            return valor.strip().strip("\"'").lower() == "yes"
    return None


def _coletar_ufw(c: Coleta, leitor):
    """Lê o ufw uma vez para `firewall` e `ufw_regra`. Devolve o analisado, {} se ausente, None se erro."""
    s = leitor.rodar("ufw_estado")
    if s.ausente:
        return {}
    if motivo(s):
        _erro_em(c, ("firewall", "ufw_regra"), motivo(s))
        return None
    try:
        return _analisar_ufw(s.saida)
    except ValueError:
        _erro_em(c, ("firewall", "ufw_regra"), "saída do ufw fora do formato")
        return None


def _coletar_firewall(c: Coleta, leitor, ufw: dict) -> None:
    s = leitor.rodar("nft_tudo")
    if s.esgotou or s.truncada:
        c.erro("firewall", motivo(s))
        return
    nft = _analisar_ruleset(s.saida) if s.ok else {"tabelas": [], "entrada": "desconhecida"}
    if len(nft["tabelas"]) > MAX_TABELAS:
        c.erro("firewall", "tabelas do nftables demais")
        return
    entrada = nft["entrada"]
    if entrada == "desconhecida":
        ipt = leitor.rodar("iptables_regras")
        if not motivo(ipt):
            entrada = _analisar_iptables(ipt.saida)
    instalado = bool(ufw)
    c.fato("firewall", "firewall", {
        "ufw_instalado": instalado, "ufw_ativo": ufw.get("ativo") if instalado else None,
        "ufw_entrada": ufw.get("entrada"), "ufw_saida": ufw.get("saida"), "ufw_registro": ufw.get("registro"),
        "ufw_ipv6": _ufw_ipv6(leitor) if instalado else None,
        "nft_disponivel": s.ok, "tabelas": nft["tabelas"], "entrada_padrao": entrada})


def _coletar_regras(c: Coleta, ufw: dict) -> None:
    linhas = ufw.get("regras", [])
    if len(linhas) > MAX_REGRAS_UFW:
        c.erro("ufw_regra", "regras do ufw demais")
        return
    for linha in linhas:
        dados = _analisar_regra(linha)
        chave = modelos.chave_de(linha.split("#", 1)[0].strip())
        if dados is None:
            c.descartados["ufw_regra"] = c.descartados.get("ufw_regra", 0) + 1
            continue
        c.fato("ufw_regra", chave, dados)


def tabela_ausente(saida) -> bool:
    """A tabela do guardião não existe: nft ausente, ou `nft list table` com código 1 e sem saída.

    Tempo esgotado ou saída truncada não contam: aí não se sabe. Usada também por `acoes.firewall`.
    """
    return bool(saida.ausente or (saida.codigo == 1 and not saida.esgotou and not saida.truncada
                                  and not saida.saida.strip()))


def _coletar_tabela(c: Coleta, leitor) -> None:
    s = leitor.rodar("nft_guardiao")
    tipos = ("tabela_guardiao", "nft_elemento")
    if tabela_ausente(s):
        tabela = {"cadeias": [], "conjuntos": [], "regras": 0, "elementos": {}}
        presente = False
    elif motivo(s):
        _erro_em(c, tipos, motivo(s))
        return
    else:
        tabela, presente = _analisar_tabela(s.saida), True
    total = sum(len(v) for v in tabela["elementos"].values())
    if total > MAX_ELEMENTOS:
        _erro_em(c, tipos, "elementos demais na tabela do guardião")
        return
    c.fato("tabela_guardiao", "tabela_guardiao", {
        "presente": presente, "cadeias": tabela["cadeias"], "conjuntos": tabela["conjuntos"],
        "regras": tabela["regras"], "elementos": {k: len(v) for k, v in tabela["elementos"].items()}})
    for conjunto in _CONJUNTOS_COM_PRAZO:
        for elemento, prazo, restante in tabela["elementos"].get(conjunto, []):
            c.fato("nft_elemento", f"{conjunto}/{elemento}", {"conjunto": conjunto, "elemento": elemento,
                                                              "prazo_s": prazo, "restante_s": restante})


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if c.quer("firewall", "ufw_regra"):
        ufw = None
        try:
            ufw = _coletar_ufw(c, leitor)
        except _ERROS as e:
            _erro_em(c, ("firewall", "ufw_regra"), f"falha de leitura ({type(e).__name__})")
        if ufw is not None:
            for tipo, passo in (("firewall", lambda: _coletar_firewall(c, leitor, ufw)),
                                ("ufw_regra", lambda: _coletar_regras(c, ufw))):
                if c.quer(tipo):
                    try:
                        passo()
                    except _ERROS as e:
                        c.erro(tipo, f"falha de leitura ({type(e).__name__})")
    if c.quer("tabela_guardiao", "nft_elemento"):
        try:
            _coletar_tabela(c, leitor)
        except _ERROS as e:
            _erro_em(c, ("tabela_guardiao", "nft_elemento"), f"falha de leitura ({type(e).__name__})")
    return c
