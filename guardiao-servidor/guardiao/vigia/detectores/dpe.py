"""Detectores de persistência (DPE): agendamento novo, unidade do systemd nova ou alterada, inicialização alterada."""
from __future__ import annotations

import json

from guardiao import higiene, modelos, tempo

_CAMPOS_UNIDADE = ("tipo", "caminho", "origem", "exec_start", "habilitada", "sha256", "usuario")
_CAMPOS_INICIALIZACAO = ("classe", "usuario", "sha256", "modo", "uid")


def _gravidade(id_detector: str) -> str:
    return modelos.do_catalogo("detectores", id_detector)["gravidade"]


def _ordenar(eventos: list) -> list:
    return sorted(eventos, key=lambda e: (json.dumps(modelos.descongelar(e.entidade), sort_keys=True), e.id))


def detectar_dpe_01(foto, cfg, agora, ctx) -> list:
    """Agendamento (cron, anacron, at) que não está na linha de base. Linha alterada tem chave nova."""
    if not foto.coletado("agendamento") or not ctx.tem_base("agendamento"):
        return []
    eventos = []
    for f in ctx.novos(foto, "agendamento"):
        d = f.dados
        usuario = higiene.limpar(d["usuario"], 255) if d.get("usuario") else None
        if d.get("arquivo"):
            entidade = {"tipo": "arquivo", "caminho": d["arquivo"], "detalhe": f.chave}
            origem = d["arquivo"]
        elif usuario:
            entidade = {"tipo": "usuario", "nome": usuario, "detalhe": f.chave}
            origem = d["origem"]
        else:
            entidade = {"tipo": "arquivo", "caminho": higiene.caminho_seguro("/var/spool/cron"), "detalhe": f.chave}
            origem = d["origem"]
        resumo = {"origem": origem, "tipo_origem": d["origem"]}
        if usuario:
            resumo["usuario"] = usuario
        if d.get("horario"):
            resumo["horario"] = higiene.limpar(d["horario"], 100)
        if d.get("sha256"):
            resumo["sha256"] = d["sha256"]
        hostil = {"comando": d["comando"]} if d.get("comando") else {}
        eventos.append(modelos.novo_evento("DPE-01", tempo.iso(agora), _gravidade("DPE-01"), entidade, resumo,
                                           hostil, fatos=(f.ref,)))
    return _ordenar(eventos)


def detectar_dpe_02(foto, cfg, agora, ctx) -> list:
    """Unidade do systemd que não está na base, ou cuja definição mudou desde a aprovação."""
    if not foto.coletado("unidade_systemd") or not ctx.tem_base("unidade_systemd"):
        return []
    achados = [(f, None) for f in ctx.novos(foto, "unidade_systemd")]
    achados += list(ctx.mudados(foto, "unidade_systemd", _CAMPOS_UNIDADE))
    eventos = []
    for f, antes in achados:
        d = f.dados
        nome = higiene.limpar(d["nome"], 255)
        mudou = [] if antes is None else [c for c in _CAMPOS_UNIDADE if d.get(c) != antes.get(c)]
        resumo = {"origem": d["caminho"] or nome, "unidade": nome, "tipo_unidade": d["tipo"],
                  "local": d["origem"], "habilitada": d["habilitada"], "nova": antes is None, "mudou": mudou}
        if d.get("usuario"):
            resumo["usuario"] = higiene.limpar(d["usuario"], 255)
        hostil = {"comando": d["exec_start"]} if d.get("exec_start") else {}
        entidade = {"tipo": "servico", "nome": nome, "detalhe": "nova" if antes is None else "alterada"}
        eventos.append(modelos.novo_evento("DPE-02", tempo.iso(agora), _gravidade("DPE-02"), entidade, resumo,
                                           hostil, fatos=(f.ref,)))
    return _ordenar(eventos)


def detectar_dpe_03(foto, cfg, agora, ctx) -> list:
    """Arquivo de inicialização novo ou alterado. /etc/ld.so.preload com conteúdo é sempre crítico."""
    if not foto.coletado("arquivo_inicializacao") or not ctx.tem_base("arquivo_inicializacao"):
        return []
    achados = [(f, None) for f in ctx.novos(foto, "arquivo_inicializacao")]
    achados += list(ctx.mudados(foto, "arquivo_inicializacao", _CAMPOS_INICIALIZACAO))
    eventos = []
    for f, antes in achados:
        d = f.dados
        mudou = [] if antes is None else [c for c in _CAMPOS_INICIALIZACAO if d.get(c) != antes.get(c)]
        grave = d["classe"] == "ld_preload" and d["tamanho"] > 0
        resumo = {"classe": d["classe"], "novo": antes is None, "mudou": mudou, "tamanho": d["tamanho"],
                  "modo": d["modo"], "uid": d["uid"]}
        if d.get("usuario"):
            resumo["usuario"] = higiene.limpar(d["usuario"], 255)
        entidade = {"tipo": "arquivo", "caminho": d["caminho"], "detalhe": "novo" if antes is None else "alterado"}
        eventos.append(modelos.novo_evento("DPE-03", tempo.iso(agora), "critica" if grave else _gravidade("DPE-03"),
                                           entidade, resumo, {}, fatos=(f.ref,)))
    return _ordenar(eventos)


DETECTORES = {"DPE-01": detectar_dpe_01, "DPE-02": detectar_dpe_02, "DPE-03": detectar_dpe_03}
