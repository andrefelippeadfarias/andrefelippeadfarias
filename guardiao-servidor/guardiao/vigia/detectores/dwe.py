"""Detectores do grupo DWE (web): executável em pasta de upload e rajada de erros de um IP nos sites.

Funções puras `detectar_<id>(foto, cfg, agora, ctx)`. Nome de arquivo enviado, caminho pedido e
agente do navegador são do invasor: só vão para `Evento.hostil`.
"""
from __future__ import annotations

import json

from guardiao import modelos, tempo

_MAX_REFS = 20
_MAX_HOSTIS = 20


def _evento(id_, agora, entidade, resumo, hostil=None, fatos=()):
    item = modelos.do_catalogo("detectores", id_)
    return modelos.novo_evento(id_, tempo.iso(agora), item["gravidade"], entidade, resumo, hostil or {},
                               fatos=tuple(f.ref for f in fatos)[-_MAX_REFS:])


def _ordenar(eventos) -> list:
    return sorted(eventos, key=lambda e: (json.dumps(modelos.descongelar(e.entidade), sort_keys=True), e.id))


def _juntar(fatos, campo: str) -> dict:
    """{campo: textos distintos do invasor, um por linha}; vazio se não há nenhum."""
    vistos = []
    for f in fatos:
        valor = f.dados.get(campo)
        if isinstance(valor, str) and valor and valor not in vistos:
            vistos.append(valor)
    texto = "\n".join(vistos[:_MAX_HOSTIS])[:modelos.LIMITE_HOSTIL]
    return {campo: texto} if texto else {}


def detectar_dwe_01(foto, cfg, agora, ctx) -> list:
    """Um evento por arquivo suspeito em pasta de upload. Vale sempre: a base não silencia."""
    if not foto.coletado("upload_suspeito"):
        return []
    eventos = []
    for f in foto.de("upload_suspeito"):
        d = f.dados
        resumo = {"pasta": d["pasta"], "classe": d["classe"], "executavel": d["executavel"],
                  "tamanho": d["tamanho"], "uid": d["uid"], "modo": d["modo"], "modificado_em": d["modificado_em"]}
        if d.get("sha256"):
            resumo["sha256"] = d["sha256"]
        # nome e começo do arquivo são do invasor: só em `hostil` (a P-03 julga a amostra)
        hostil = {"nome": d["nome"]} if d.get("nome") else {}
        if isinstance(d.get("amostra"), str) and d["amostra"]:
            hostil["amostra"] = d["amostra"][:modelos.LIMITE_HOSTIL]
        eventos.append(_evento("DWE-01", agora, {"tipo": "arquivo", "caminho": d["caminho"]}, resumo, hostil, (f,)))
    return _ordenar(eventos)


def detectar_dwe_02(foto, cfg, agora, ctx) -> list:
    """Erros 4xx de um mesmo IP, somados nas janelas que terminam dentro de `web.janela_s`."""
    if not foto.coletado("web_ip"):
        return []
    janela, limiar = cfg["web"]["janela_s"], cfg["web"]["limiar_erros"]
    grupos: dict = {}
    for f in ctx.eventos(foto, "web_ip"):
        fim = tempo.ler(f.dados["fim"])
        if fim is None or tempo.idade(fim, agora) > janela:
            continue
        grupos.setdefault(f.dados["ip"], []).append(f)
    eventos = []
    for ip, fatos in grupos.items():
        falhas = sum(f.dados["s4xx"] for f in fatos)
        if falhas < limiar:
            continue
        soma = {c: sum(f.dados[c] for f in fatos) for c in ("total", "negados", "nao_encontrados", "wp_login",
                                                               "xmlrpc", "posts")}
        resumo = {"ip": ip, "falhas": falhas, "janela_s": janela,
                  "bloqueio_automatico": bool(cfg["web"]["bloqueio_automatico"]), **soma}
        hostil = {**_juntar(fatos, "caminho"), **_juntar(fatos, "agente")}
        eventos.append(_evento("DWE-02", agora, {"tipo": "ip", "ip": ip}, resumo, hostil, fatos))
    return _ordenar(eventos)


DETECTORES = {"DWE-01": detectar_dwe_01, "DWE-02": detectar_dwe_02}
