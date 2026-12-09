"""Detector do grupo DIJ: texto de injeção de prompt em campo hostil de um fato.

Lê só os campos marcados como hostis em cada fato dos tipos do catálogo. O texto que casou vai
só para `Evento.hostil`; o resumo leva o nome do padrão (nosso, de `higiene.padrao_de_injecao`),
o tipo e a referência do fato.
"""
from __future__ import annotations

import json

from guardiao import higiene, modelos, tempo


def _tipos() -> tuple:
    return tuple(x["fato"] for x in modelos.do_catalogo("detectores", "DIJ-01")["fatos"])


def _textos(valor) -> list:
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, (list, tuple)):
        return [v for v in valor if isinstance(v, str)]
    return []


def detectar_dij_01(foto, cfg, agora, ctx) -> list:
    gravidade = modelos.do_catalogo("detectores", "DIJ-01")["gravidade"]
    eventos = []
    for tipo in _tipos():
        if not foto.coletado(tipo):
            continue
        for f in foto.de(tipo):
            padrao, achados = None, {}
            for campo in f.hostil:
                for texto in _textos(f.dados.get(campo)):
                    nome = higiene.padrao_de_injecao(texto)
                    if nome is not None:
                        padrao = padrao or nome
                        achados[campo] = texto[:modelos.LIMITE_HOSTIL]
                        break
            if padrao is None:
                continue
            # o detalhe junta o padrão a um resumo da referência: um evento (e uma impressão) por fato
            entidade = {"tipo": "sistema", "item": tipo, "detalhe": f"{padrao}:{modelos.chave_de(f.ref)}"}
            resumo = {"padrao": padrao, "fato_tipo": tipo, "ref": f.ref, "campos": sorted(achados)}
            eventos.append(modelos.novo_evento("DIJ-01", tempo.iso(agora), gravidade, entidade, resumo, achados,
                                               fatos=(f.ref,)))
    return sorted(eventos, key=lambda e: (json.dumps(modelos.descongelar(e.entidade), sort_keys=True), e.id))


DETECTORES = {"DIJ-01": detectar_dij_01}
