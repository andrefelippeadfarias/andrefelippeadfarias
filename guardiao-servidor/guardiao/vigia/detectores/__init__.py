"""Registro fechado dos detectores: junta os 14 grupos."""

from __future__ import annotations

from guardiao.vigia.detectores import dac, dar, dau, dch, dco, ddo, dfe, dia, dij, din, dpe, dpo, dpr, dwe

_GRUPOS = (dac, dar, dau, dch, dco, ddo, dfe, dia, dij, din, dpe, dpo, dpr, dwe)


def _juntar() -> dict:
    junto: dict = {}
    for grupo in _GRUPOS:
        for id_, funcao in grupo.DETECTORES.items():
            if id_ in junto:
                raise RuntimeError(f"id de detector repetido: {id_}")
            junto[id_] = funcao
    return junto


DETECTORES = _juntar()

__all__ = ["DETECTORES"]
