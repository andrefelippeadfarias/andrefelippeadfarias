"""Vigia: roda todos os detectores sobre a fotografia."""

from __future__ import annotations

from guardiao import modelos

RETORNO_INVALIDO = "retorno inválido"


def detectar(foto, cfg, agora, ctx) -> tuple:
    """(eventos, falhas). Roda os detectores em ordem de id; um defeito não derruba os outros.

    `falhas` = {id: nome da classe da exceção} ou {id: "retorno inválido"}.
    """
    from guardiao.vigia.detectores import DETECTORES  # tardio: os detectores importam guardiao.vigia.contexto

    eventos: list = []
    falhas: dict = {}
    for id_ in sorted(DETECTORES):
        try:
            saida = DETECTORES[id_](foto, cfg, agora, ctx)
        except Exception as e:  # um detector com defeito não pode cegar os outros
            falhas[id_] = type(e).__name__
            continue
        try:
            itens = list(saida)
        except TypeError:
            falhas[id_] = RETORNO_INVALIDO
            continue
        validos = [e for e in itens if isinstance(e, modelos.Evento)]
        if len(validos) != len(itens):
            falhas[id_] = RETORNO_INVALIDO
        eventos.extend(validos)
    return eventos, falhas


__all__ = ["detectar", "RETORNO_INVALIDO"]
