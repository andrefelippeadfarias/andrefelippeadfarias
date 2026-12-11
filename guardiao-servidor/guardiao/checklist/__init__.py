"""Registro fechado do checklist: junta as verificações e correções dos 16 módulos de categoria."""

from __future__ import annotations

from guardiao.checklist import arq, atu, bkp, con, doc, fw, gua, ia, ker, log, per, por, ssh, tls, web
from guardiao.checklist import int as int_
from guardiao.checklist.registro import executar as rodar_itens

_MODULOS = (arq, atu, bkp, con, doc, fw, gua, ia, int_, ker, log, per, por, ssh, tls, web)


def _juntar(atributo: str) -> dict:
    junto: dict = {}
    for modulo in _MODULOS:
        for id_, valor in getattr(modulo, atributo).items():
            if id_ in junto:
                raise RuntimeError(f"id repetido em {atributo}: {id_}")
            junto[id_] = valor
    return junto


VERIFICACOES = _juntar("VERIFICACOES")
CORRECOES = _juntar("CORRECOES")


def verificar(foto, base, cfg) -> list:
    """Roda todas as verificações na ordem do catálogo; uma falha não derruba as outras."""
    return rodar_itens(foto, base, cfg, VERIFICACOES)


__all__ = ["VERIFICACOES", "CORRECOES", "verificar"]
