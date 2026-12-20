"""Detectores de arquivos (DAR): arquivo crítico alterado, SUID ou SGID novo, log que encolheu."""
from __future__ import annotations

import json

from guardiao import modelos, tempo

_CAMPOS_CRITICO = ("existe", "sha256", "modo", "uid", "gid")
_CAMPOS_SUID = ("sha256", "modo", "uid")


def _gravidade(id_detector: str) -> str:
    return modelos.do_catalogo("detectores", id_detector)["gravidade"]


def _ordenar(eventos: list) -> list:
    return sorted(eventos, key=lambda e: (json.dumps(modelos.descongelar(e.entidade), sort_keys=True), e.id))


def _o_que_mudou(campos, agora: dict, antes: dict) -> list:
    return [c for c in campos if agora.get(c) != antes.get(c)]


def detectar_dar_01(foto, cfg, agora, ctx) -> list:
    """Arquivo crítico (fora os do próprio guardião, que são do DIN-05) diferente do aprovado."""
    if not foto.coletado("arquivo_critico") or not ctx.tem_base("arquivo_critico"):
        return []
    eventos = []
    for f, antes in ctx.mudados(foto, "arquivo_critico", _CAMPOS_CRITICO):
        if f.dados["papel"] == "guardiao":
            continue
        mudou = _o_que_mudou(_CAMPOS_CRITICO, f.dados, antes)
        resumo = {"papel": f.dados["papel"], "mudou": mudou, "existe": f.dados["existe"],
                  "modo": f.dados["modo"], "uid": f.dados["uid"], "modo_antes": antes.get("modo"),
                  "uid_antes": antes.get("uid")}
        entidade = {"tipo": "arquivo", "caminho": f.dados["caminho"], "detalhe": ",".join(mudou)}
        eventos.append(modelos.novo_evento("DAR-01", tempo.iso(agora), _gravidade("DAR-01"), entidade, resumo,
                                           {}, fatos=(f.ref,)))
    return _ordenar(eventos)


def detectar_dar_02(foto, cfg, agora, ctx) -> list:
    """SUID ou SGID que não está na base (ou cujo conteúdo, dono ou modo mudou).

    Fica crítico quando é SUID de root e não pertence a nenhum pacote.
    """
    if not foto.coletado("suid") or not ctx.tem_base("suid"):
        return []
    achados = [(f, None) for f in ctx.novos(foto, "suid")] + list(ctx.mudados(foto, "suid", _CAMPOS_SUID))
    eventos = []
    for f, antes in achados:
        d = f.dados
        mudou = [] if antes is None else _o_que_mudou(_CAMPOS_SUID, d, antes)
        grave = d["suid"] and d["uid"] == 0 and d["de_pacote"] is False
        resumo = {"novo": antes is None, "mudou": mudou, "modo": d["modo"], "uid": d["uid"], "suid": d["suid"],
                  "sgid": d["sgid"], "de_pacote": d["de_pacote"]}
        entidade = {"tipo": "arquivo", "caminho": d["caminho"], "detalhe": "novo" if antes is None else "alterado"}
        eventos.append(modelos.novo_evento("DAR-02", tempo.iso(agora), "critica" if grave else _gravidade("DAR-02"),
                                           entidade, resumo, {}, fatos=(f.ref,)))
    return _ordenar(eventos)


def detectar_dar_03(foto, cfg, agora, ctx) -> list:
    """Log com o mesmo inode do ciclo anterior e tamanho menor: alguém apagou linhas (rotação troca o inode)."""
    if not foto.coletado("arquivo_log"):
        return []
    eventos = []
    for f in foto.de("arquivo_log"):
        antes = ctx.antes("arquivo_log", f.chave)
        if antes is None or antes.get("inode") != f.dados["inode"] or f.dados["tamanho"] >= antes.get("tamanho", 0):
            continue
        resumo = {"inode": f.dados["inode"], "tamanho": f.dados["tamanho"], "tamanho_antes": antes["tamanho"],
                  "encolheu": antes["tamanho"] - f.dados["tamanho"]}
        entidade = {"tipo": "arquivo", "caminho": f.dados["caminho"], "detalhe": "encolheu"}
        eventos.append(modelos.novo_evento("DAR-03", tempo.iso(agora), _gravidade("DAR-03"), entidade, resumo,
                                           {}, fatos=(f.ref,)))
    return _ordenar(eventos)


DETECTORES = {"DAR-01": detectar_dar_01, "DAR-02": detectar_dar_02, "DAR-03": detectar_dar_03}
