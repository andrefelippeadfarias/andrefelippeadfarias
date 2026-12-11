"""Registro do checklist: roda as verificações injetadas, resume e confere a costura."""
from __future__ import annotations

from guardiao import modelos
from guardiao.checklist import fabricas

FALHA_INTERNA = "falha interna na verificação"
OUTRO_ID = "a verificação devolveu resultado de outro item"


def _ordem_gravidade(gravidade: str) -> int:
    return modelos.GRAVIDADES.index(gravidade)


def executar(foto, base, cfg, verificacoes) -> list:
    """Roda cada verificação na ordem do catálogo; uma falha não derruba as outras."""
    resultados = []
    for id_ in modelos.ids_do_catalogo("verificacoes"):
        funcao = verificacoes.get(id_)
        if funcao is None:
            continue
        try:
            res = funcao(foto, cfg, base)
        except Exception:  # qualquer defeito de uma verificação vira 'erro' dela só
            resultados.append(fabricas.resultado(id_, "erro", detalhe=FALHA_INTERNA))
            continue
        if not isinstance(res, modelos.Resultado) or res.id != id_:
            res = fabricas.resultado(id_, "erro", detalhe=OUTRO_ID)
        resultados.append(res)
    return resultados


def resumo(resultados) -> dict:
    """Contagem por veredito, falhas por gravidade e ids que falharam, do mais grave ao menos grave."""
    por_veredito = {v: 0 for v in modelos.VEREDITOS}
    por_gravidade = {g: 0 for g in modelos.GRAVIDADES}
    falhas = []
    for posicao, r in enumerate(resultados):
        por_veredito[r.veredito] += 1
        if r.veredito == "falhou":
            por_gravidade[r.gravidade] += 1
            falhas.append((-_ordem_gravidade(r.gravidade), posicao, r.id))
    return {
        "total": len(resultados),
        "por_veredito": por_veredito,
        "falhas_por_gravidade": por_gravidade,
        "falharam": [id_ for _, _, id_ in sorted(falhas)],
    }


def correcao(id_, correcoes) -> dict:
    """Título e gravidade do catálogo com motivo, passos e aviso da correção."""
    item = modelos.do_catalogo("verificacoes", id_)
    dado = correcoes.get(id_) or {}
    return {
        "titulo": item["titulo"],
        "gravidade": item["gravidade"],
        "motivo": str(dado.get("motivo", "")),
        "passos": [str(p) for p in dado.get("passos", ())],
        "aviso": str(dado.get("aviso", "")),
    }


def conferir(verificacoes, correcoes) -> list:
    """Problemas de costura entre catálogo, verificações e correções. Vazio = tudo certo."""
    catalogo = modelos.ids_do_catalogo("verificacoes")
    conhecidos = set(catalogo)
    problemas = []
    for id_ in catalogo:
        if not callable(verificacoes.get(id_)):
            problemas.append(f"{id_}: sem função de verificação")
        if id_ not in correcoes:
            problemas.append(f"{id_}: sem correção")
    for id_ in sorted(set(verificacoes) - conhecidos, key=str):
        problemas.append(f"{id_}: função sem item no catálogo")
    for id_ in sorted(set(correcoes) - conhecidos, key=str):
        problemas.append(f"{id_}: correção sem item no catálogo")
    for id_ in catalogo:
        dado = correcoes.get(id_)
        if dado is None:
            continue
        if not isinstance(dado, dict):
            problemas.append(f"{id_}: correção não é um dicionário")
            continue
        motivo = dado.get("motivo")
        if not isinstance(motivo, str) or not motivo.strip():
            problemas.append(f"{id_}: correção sem motivo")
        passos = dado.get("passos")
        if not isinstance(passos, (list, tuple)) or not passos or not all(
                isinstance(p, str) and p.strip() for p in passos):
            problemas.append(f"{id_}: correção sem passos")
        if not isinstance(dado.get("aviso", ""), str):
            problemas.append(f"{id_}: aviso deve ser texto")
    return problemas
