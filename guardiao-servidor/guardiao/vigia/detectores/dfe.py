"""Detectores do grupo DFE (ferramentas): CrowdSec, auditd, Lynis, WordPress, YARA-X e backup.

Funções puras `detectar_<id>(foto, cfg, agora, ctx)`. O único campo hostil lido aqui é a `amostra`
de `wp_arquivo` e `yara_achado` (começo do arquivo, do invasor): vai só para `Evento.hostil`.
"""
from __future__ import annotations

import ipaddress
import json

from guardiao import higiene, modelos, tempo

_MAX_REFS = 20


def _evento(id_, agora, entidade, resumo, fatos=(), hostil=None):
    item = modelos.do_catalogo("detectores", id_)
    refs = tuple(dict.fromkeys(f.ref for f in fatos))[-_MAX_REFS:]
    return modelos.novo_evento(id_, tempo.iso(agora), item["gravidade"], entidade, resumo, hostil or {}, fatos=refs)


def _amostra(fatos) -> dict:
    """{"amostra": texto} do primeiro fato que a traz; vazio se nenhum traz."""
    for f in fatos:
        valor = f.dados.get("amostra")
        if isinstance(valor, str) and valor:
            return {"amostra": valor[:modelos.LIMITE_HOSTIL]}
    return {}


def _ordenar(eventos) -> list:
    return sorted(eventos, key=lambda e: (json.dumps(modelos.descongelar(e.entidade), sort_keys=True), e.id))


def _rede(texto):
    if not isinstance(texto, str) or "%" in texto:
        return None  # zona IPv6: o texto depois do `%` é livre
    try:
        return ipaddress.ip_network(texto, strict=False)
    except (ValueError, TypeError):
        return None


def _em_pasta(caminho: str, pastas) -> bool:
    for pasta in pastas:
        raiz = pasta.rstrip("/") + "/"
        if caminho.startswith(raiz):
            return True
    return False


# ---- DFE-01 ----
def _admins(cfg, ctx) -> list:
    """Redes dos administradores: as do config e os IPs aprendidos pelo vigia."""
    textos = [*cfg["administradores"]["ips"], *sorted(ctx.memoria.get("ips_admin") or {})]
    redes = []
    for t in textos:
        r = _rede(t)
        if r is not None and r not in redes:
            redes.append(r)
    return redes


def detectar_dfe_01(foto, cfg, agora, ctx) -> list:
    """Decisão do CrowdSec cujo IP ou faixa alcança um administrador."""
    if not foto.coletado("crowdsec_decisao"):
        return []
    admins = _admins(cfg, ctx)
    eventos = {}
    for f in foto.de("crowdsec_decisao"):
        d = f.dados
        banida = _rede(d["valor"]) if d["escopo"] in ("ip", "rede") else None
        if banida is None:
            continue
        alcancado = next((a for a in admins if a.version == banida.version and a.overlaps(banida)), None)
        if alcancado is None:
            continue
        if banida.num_addresses == 1:
            ip = str(banida.network_address)
        elif alcancado.num_addresses == 1:
            ip = str(alcancado.network_address)  # a faixa banida pegou um administrador: é ele que se solta
        else:
            # faixa contra faixa: o endereço que as duas têm em comum primeiro
            ip = str(max(banida.network_address, alcancado.network_address))
        resumo = {"origem": "crowdsec", "ip": ip, "decisao": d["id"], "valor": str(banida), "escopo": d["escopo"],
                  "decisao_tipo": higiene.limpar(d["tipo"], 40), "decisao_origem": higiene.limpar(d["origem"], 40),
                  "cenario": higiene.limpar(d["cenario"], 200), "administrador": str(alcancado)}
        if ip not in eventos:
            eventos[ip] = _evento("DFE-01", agora, {"tipo": "ip", "ip": ip}, resumo, (f,))
    return _ordenar(eventos.values())


# ---- DFE-02 ----
def _problemas_crowdsec(atual: dict, aprovado: dict) -> list:
    if aprovado.get("estado") != "ok":
        return []
    saida = []
    if atual["estado"] != "ok":
        saida.append(f"estado_{atual['estado']}")
    elif aprovado.get("bloqueador_ativo") and not atual.get("bloqueador_ativo"):
        saida.append("bloqueador_parado")
    return saida


def _problemas_auditd(atual: dict, aprovado: dict) -> list:
    if aprovado.get("estado") != "ok":
        return []
    if atual["estado"] != "ok":
        return [f"estado_{atual['estado']}"]
    saida = []
    if (aprovado.get("regras_guardiao") or 0) > 0 and not atual.get("regras_guardiao"):
        saida.append("regras_ausentes")
    faltam = sorted(set(aprovado.get("chaves") or ()) - set(atual.get("chaves") or ()))
    if faltam:
        saida.append("chaves_ausentes")
    return saida


def detectar_dfe_02(foto, cfg, agora, ctx) -> list:
    """Ferramenta que na base estava instalada e funcionando e agora não está."""
    eventos = []
    for tipo, problemas in (("crowdsec", _problemas_crowdsec), ("auditd", _problemas_auditd)):
        if not foto.coletado(tipo) or not ctx.tem_base(tipo):
            continue
        for f in foto.de(tipo):
            aprovado = ctx.na_base(tipo, f.chave)
            if aprovado is None:
                continue
            achados = problemas(f.dados, aprovado)
            if not achados:
                continue
            resumo = {"servico": tipo, "problemas": achados, "estado": f.dados["estado"],
                      "estado_aprovado": aprovado.get("estado")}
            if tipo == "auditd":
                resumo["chaves_ausentes"] = sorted(set(aprovado.get("chaves") or ()) - set(f.dados["chaves"]))
            eventos.append(_evento("DFE-02", agora, {"tipo": "servico", "nome": tipo, "detalhe": achados[0]},
                                   resumo, (f,)))
    return _ordenar(eventos)


# ---- DFE-03 ----
def detectar_dfe_03(foto, cfg, agora, ctx) -> list:
    """Achado do Lynis que não está na linha de base. Um evento por id de teste."""
    if not foto.coletado("lynis_achado") or not ctx.tem_base("lynis_achado"):
        return []
    lynis = foto.um("lynis") if foto.coletado("lynis") else None
    grupos: dict = {}
    for f in ctx.novos(foto, "lynis_achado"):
        grupos.setdefault(f.dados["teste"], []).append(f)
    eventos = []
    for teste, fatos in grupos.items():
        fatos.sort(key=lambda x: x.chave)
        resumo = {"teste": teste, "achados": len(fatos), "classes": sorted({f.dados["classe"] for f in fatos}),
                  "texto": higiene.limpar(fatos[0].dados["texto"], 500)}
        if lynis is not None and lynis.dados.get("indice") is not None:
            resumo["indice"] = lynis.dados["indice"]
        refs = (*fatos, lynis) if lynis is not None else fatos
        eventos.append(_evento("DFE-03", agora, {"tipo": "sistema", "item": "lynis", "detalhe": teste}, resumo, refs))
    return _ordenar(eventos)


# ---- DFE-04 ----
def detectar_dfe_04(foto, cfg, agora, ctx) -> list:
    """Arquivo do WordPress alterado ou que não devia existir. Vale sempre: a base não silencia."""
    if not foto.coletado("wp_arquivo"):
        return []
    pastas = cfg["web"]["pastas_upload"]
    eventos = []
    for f in foto.de("wp_arquivo"):
        d = f.dados
        resumo = {"site": d["site"], "classe": d["classe"], "origem": d["origem"],
                  "em_upload": _em_pasta(d["caminho"], pastas)}
        if d.get("plugin"):
            resumo["plugin"] = higiene.limpar(d["plugin"], 200)
        eventos.append(_evento("DFE-04", agora, {"tipo": "arquivo", "caminho": d["caminho"]}, resumo, (f,),
                               _amostra((f,))))
    return _ordenar(eventos)


# ---- DFE-05 ----
def detectar_dfe_05(foto, cfg, agora, ctx) -> list:
    """Arquivo que casou com regra de webshell do YARA-X. Um evento por arquivo, com as regras."""
    if not foto.coletado("yara_achado"):
        return []
    pastas = cfg["web"]["pastas_upload"]
    grupos: dict = {}
    for f in foto.de("yara_achado"):
        grupos.setdefault(f.dados["arquivo"], []).append(f)
    eventos = []
    for caminho, fatos in grupos.items():
        fatos.sort(key=lambda x: x.chave)
        regras = sorted({higiene.limpar(f.dados["regra"], 200) for f in fatos})
        resumo = {"regras": regras, "em_upload": _em_pasta(caminho, pastas)}
        entidade = {"tipo": "arquivo", "caminho": caminho, "detalhe": regras[0][:255]}
        eventos.append(_evento("DFE-05", agora, entidade, resumo, fatos, _amostra(fatos)))
    return _ordenar(eventos)


# ---- DFE-06 ----
def detectar_dfe_06(foto, cfg, agora, ctx) -> list:
    """Último backup mais velho que `backup.idade_max_h`."""
    if not foto.coletado("backup"):
        return []
    limite = cfg["backup"]["idade_max_h"]
    eventos = []
    for f in foto.de("backup"):
        d = f.dados
        if d["estado"] != "ok" or d.get("idade_h") is None or d["idade_h"] <= limite:
            continue
        resumo = {"idade_h": d["idade_h"], "idade_max_h": limite, "ferramenta": d["ferramenta"]}
        if d.get("ultimo"):
            resumo["ultimo"] = d["ultimo"]
        eventos.append(_evento("DFE-06", agora, {"tipo": "sistema", "item": "backup"}, resumo, (f,)))
    return _ordenar(eventos)


DETECTORES = {"DFE-01": detectar_dfe_01, "DFE-02": detectar_dfe_02, "DFE-03": detectar_dfe_03,
              "DFE-04": detectar_dfe_04, "DFE-05": detectar_dfe_05, "DFE-06": detectar_dfe_06}
