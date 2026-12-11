"""Resumo diário que o guardião manda ao dono.

Função que só lê o que recebe (e o modo atual, por `principal.modo_efetivo`).
"""

from __future__ import annotations

from guardiao import modelos, principal, tempo
from guardiao.alertas import mensagens

JANELA_S = 86400
FRASE_FINAL = ("Este resumo chega todo dia. Se um dia ele não chegar, é sinal de que o guardião parou: "
               "confira o servidor.")


def _campo(item, nome):
    return item.get(nome) if isinstance(item, dict) else getattr(item, nome, None)


def _titulo(catalogo: str, id_) -> str:
    try:
        return modelos.do_catalogo(catalogo, id_)["titulo"]
    except (KeyError, ValueError):
        return "item desconhecido"


def _recente(instante, agora) -> bool:
    try:
        return 0 <= tempo.epoch(agora) - tempo.epoch(instante) <= JANELA_S
    except (TypeError, ValueError):
        return False


def _peso(gravidade) -> int:
    return modelos.GRAVIDADES.index(gravidade) if gravidade in modelos.GRAVIDADES else -1


def vigentes(registros, agora) -> list:
    """Ações cujo último registro é `feito` ou `reaplicado` e ainda estão no prazo.

    `registros` são linhas do diário (`amb.diario.ultimos(n)`), da mais velha para a mais nova.
    """
    ultimo = {}
    for r in registros:
        acao = r.get("acao") if isinstance(r, dict) else None
        if isinstance(acao, dict) and r.get("registro") in ("feito", "reaplicado", "desfeito", "expirado"):
            ultimo[acao.get("id")] = r
    valendo = []
    for r in ultimo.values():
        if r["registro"] not in ("feito", "reaplicado"):
            continue
        duracao = (r["acao"].get("parametros") or {}).get("duracao")
        try:
            if duracao and tempo.epoch(r["ts"]) + tempo.segundos(duracao) <= tempo.epoch(agora):
                continue
        except (KeyError, TypeError, ValueError):
            continue
        valendo.append(r["acao"])
    return valendo


def resumo_diario(amb, resultados, eventos, acoes, agora) -> str:
    """`resultados`: lista de `modelos.Resultado`; `eventos`: `Evento` (ou o dict dele);
    `acoes`: registros do diário. Devolve o texto, com no máximo 3.500 caracteres."""
    fuso = amb.cfg["fuso_utc"]
    linhas = [f"Resumo diário do guardião ({tempo.formatar(agora, fuso)})",
              f"Modo atual: {principal.modo_efetivo(amb)}", ""]

    recentes = [e for e in eventos or [] if _recente(_campo(e, "quando"), agora)]
    linhas.append(f"Eventos nas últimas 24 h: {len(recentes)}")
    for g in reversed(modelos.GRAVIDADES):
        n = sum(1 for e in recentes if _campo(e, "gravidade") == g)
        if n:
            linhas.append(f"- {mensagens.GRAVIDADES[g]}: {n}")
    graves = sorted(recentes, key=lambda e: -_peso(_campo(e, "gravidade")))[:5]
    if graves:
        linhas.append("Os mais graves:")
        linhas += [f"- {_titulo('detectores', _campo(e, 'detector'))}" for e in graves]

    feitas = {}
    for r in acoes or []:
        acao = r.get("acao") if isinstance(r, dict) else None
        if isinstance(acao, dict) and r.get("registro") == "feito" and _recente(r.get("ts"), agora):
            feitas[acao.get("tipo")] = feitas.get(acao.get("tipo"), 0) + 1
    linhas += ["", "Ações feitas nas últimas 24 h:" if feitas else "Nenhuma ação feita nas últimas 24 h."]
    linhas += [f"- {_titulo('acoes', tipo)}: {n}" for tipo, n in sorted(feitas.items(), key=lambda x: str(x[0]))]
    valendo = vigentes([r for r in acoes or [] if isinstance(r, dict)], agora)
    linhas.append(f"Ações valendo agora: {len(valendo)}")
    linhas += [f"- {_titulo('acoes', a.get('tipo'))} (id {a.get('id')})" for a in valendo[:10]]

    resultados = list(resultados or [])
    falhas = [r for r in resultados if r.veredito == "falhou"]
    passaram = sum(1 for r in resultados if r.veredito == "passou")
    linhas += ["", f"Checklist: {passaram} passaram, {len(falhas)} falharam."]
    if falhas:
        linhas.append("Os mais graves que falharam:")
        falhas.sort(key=lambda r: -_peso(r.gravidade))
        linhas += [f"- [{mensagens.GRAVIDADES[r.gravidade]}] {_titulo('verificacoes', r.id)}" for r in falhas[:5]]

    final = "\n\n" + FRASE_FINAL
    corpo = mensagens.cortar("\n".join(linhas), mensagens.LIMITE - len(final))
    return corpo + final
