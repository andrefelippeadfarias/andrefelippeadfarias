"""Roteiros: transformam um evento numa decisão (gravidade final, passos e ações).

Funções puras: não leem relógio, ambiente nem rede. O cérebro só entra pelas
respostas já recebidas, sobe a gravidade no máximo um degrau e nunca a desce.
"""
from __future__ import annotations

from guardiao import higiene, modelos, tempo

# Pergunta -> campos de Evento.hostil que ela julga, na ordem de preferência.
_DADO_DA_PERGUNTA = {"P-01": ("cmdline", "comando"), "P-03": ("amostra",)}


def aviso_de(detector_id: str) -> str:
    """Id do modelo de mensagem do alerta: o id do detector em minúsculas (forma de Decisao.aviso)."""
    return detector_id.lower()


def _detector(evento: modelos.Evento):
    return modelos.do_catalogo("detectores", evento.detector)


def _pergunta(pergunta_id: str):
    return modelos.do_catalogo("perguntas", pergunta_id)


def _acao_cat(tipo: str):
    return modelos.do_catalogo("acoes", tipo)


def _secao(cfg, nome: str) -> dict:
    valor = cfg.get(nome) if hasattr(cfg, "get") else None
    return valor if hasattr(valor, "get") else {}


def _dado(evento: modelos.Evento, pergunta_id: str) -> str | None:
    for campo in _DADO_DA_PERGUNTA.get(pergunta_id, ()):
        if campo in evento.hostil:
            return evento.hostil[campo]
    return None


def _tem_injecao(evento: modelos.Evento) -> bool:
    return any(higiene.padrao_de_injecao(texto) is not None for texto in evento.hostil.values())


def _pode_perguntar(evento: modelos.Evento, cfg) -> bool:
    """Regras comuns a toda pergunta: cérebro ligado, regra abaixo de crítica, sem texto de injeção."""
    if not _secao(cfg, "ollama").get("ligado", False):
        return False
    if evento.gravidade == "critica":
        return False
    return not _tem_injecao(evento)


def perguntas_para(evento: modelos.Evento, cfg) -> list:
    """Perguntas a fazer ao cérebro já na hora: [(pergunta_id, dado_hostil, alto_impacto)]."""
    pergunta_id = _detector(evento)["pergunta"]
    if not pergunta_id or not _pode_perguntar(evento, cfg):
        return []
    dado = _dado(evento, pergunta_id)
    if dado is None:
        return []
    return [(pergunta_id, dado, bool(_pergunta(pergunta_id)["alto_impacto"]))]


def _seguintes_ids(pergunta_id: str, letra: str) -> list:
    saida = []
    for item in modelos.catalogo("perguntas")["perguntas"]:
        dep = item["depende_de"]
        if dep and dep["pergunta"] == pergunta_id and dep["letra"] == letra:
            saida.append(item["id"])
    return saida


def seguinte(evento: modelos.Evento, cfg, respostas) -> list:
    """Perguntas que só cabem depois de uma resposta (P-02 quando P-01 deu a letra de `depende_de`)."""
    respostas = respostas or {}
    saida = []
    for pergunta_id, dado, _alto in perguntas_para(evento, cfg):
        resposta = respostas.get(pergunta_id)
        if resposta is None:
            continue
        for seguinte_id in _seguintes_ids(pergunta_id, resposta.letra):
            if seguinte_id not in respostas:
                saida.append((seguinte_id, dado, bool(_pergunta(seguinte_id)["alto_impacto"])))
    return saida


def _resposta_do_catalogo(pergunta_id: str, letra: str):
    for item in _pergunta(pergunta_id)["respostas"]:
        if item["letra"] == letra:
            return item
    raise modelos.ContratoInvalido(f"letra fora da pergunta {pergunta_id}")  # Resposta já confere; defesa


def _parametros(tipo: str, detector_id: str, gravidade_final: str, cfg, anteriores: int) -> dict:
    if tipo == "alertar":
        return {"aviso": aviso_de(detector_id), "urgente": gravidade_final in ("alta", "critica")}
    catalogada = _acao_cat(tipo)
    if "duracao" not in catalogada["parametros"]:
        return {}
    if tipo == "bloquear_ip":
        degraus = list(catalogada["escalada"])
        bloqueio = _secao(cfg, "bloqueio")
        for i, chave in enumerate(("primeiro", "segundo", "teto")):
            if bloqueio.get(chave):
                degraus[i] = bloqueio[chave]
        return {"duracao": degraus[min(max(int(anteriores), 0), 2)]}
    if tipo == "congelar_processo":
        prazo = _secao(cfg, "congelamento").get("prazo")
        teto = catalogada.get("prazo_teto")
        if tempo.duracao_valida(prazo) and tempo.duracao_valida(teto) \
                and tempo.segundos(prazo) <= tempo.segundos(teto):
            return {"duracao": prazo}
    return {"duracao": catalogada["prazo_padrao"]}


def _alcanca(acao_cat, final_i: int, regra_i: int) -> bool:
    """A gravidade final alcança o mínimo da ação e, na ação que não se desfaz, a da regra também."""
    if final_i < modelos.indice(acao_cat["gravidade_minima"]):
        return False
    minima_regra = acao_cat["gravidade_regra_minima"]
    return minima_regra is None or regra_i >= modelos.indice(minima_regra)


def _permitida_pela_config(tipo: str, detector_id: str, cfg) -> bool:
    if detector_id in ("DWE-02", "DIA-07") and tipo == "bloquear_ip":
        return bool(_secao(cfg, "web").get("bloqueio_automatico", False))
    return True


def decidir(evento: modelos.Evento, cfg, agora, respostas=None, anteriores: int = 0) -> modelos.Decisao:
    """Decisão para um evento. `agora` não é usado: o instante das ações é o do evento (ids estáveis)."""
    del agora
    respostas = respostas or {}
    catalogado = _detector(evento)
    detector_id = evento.detector
    gravidade_regra = evento.gravidade
    gravidade_final = gravidade_regra
    passos = [{"nome": detector_id, "tipo": "regra", "resultado": f"gravidade da regra: {gravidade_regra}"}]
    considerou = False

    pergunta_id = catalogado["pergunta"]
    cabiveis = {p for p, _d, _a in perguntas_para(evento, cfg)}
    if pergunta_id and pergunta_id in respostas and pergunta_id not in cabiveis:
        passos.append({"nome": "pergunta_cancelada", "tipo": "regra",
                       "resultado": f"resposta de {pergunta_id} ignorada: vale a regra"})
    if pergunta_id in cabiveis and pergunta_id in respostas:
        resposta = respostas[pergunta_id]
        item = _resposta_do_catalogo(pergunta_id, resposta.letra)
        gravidade_final = modelos.agravar(gravidade_regra, item["gravidade"])
        considerou = True
        passos.append({"nome": pergunta_id, "tipo": "pergunta", "pergunta": pergunta_id,
                       "letra": resposta.letra, "resultado": item["rotulo"]})
        for seguinte_id in _seguintes_ids(pergunta_id, resposta.letra):
            if seguinte_id in respostas:
                extra = respostas[seguinte_id]
                rotulo = _resposta_do_catalogo(seguinte_id, extra.letra)["rotulo"]
                passos.append({"nome": seguinte_id, "tipo": "pergunta", "pergunta": seguinte_id,
                               "letra": extra.letra, "resultado": rotulo})
    origem = "regra+cerebro" if considerou else "regra"

    final_i, regra_i = modelos.indice(gravidade_final), modelos.indice(gravidade_regra)
    acoes, incluidas = [], set()
    # Etapa de contenção: a lista do detector, a partir da primeira ação que exige evidência
    # (DPR: encerrar, quarentena, bloquear saída), só vale quando essa ação alcança a gravidade
    # dela. É o "se virar crítica" da resposta padrão do catálogo.
    na_etapa, etapa_aberta = False, True
    for tipo in catalogado["acoes"]:
        acao_cat = _acao_cat(tipo)
        alcanca = _alcanca(acao_cat, final_i, regra_i)
        if acao_cat["exige_evidencia"] and not na_etapa:
            na_etapa, etapa_aberta = True, alcanca
        if not alcanca or (na_etapa and not etapa_aberta):
            continue
        if not _permitida_pela_config(tipo, detector_id, cfg):
            continue
        if acao_cat["exige_evidencia"] and "coletar_evidencias" not in incluidas:
            continue
        try:
            alvo = modelos.montar_alvo(evento, tipo)
        except modelos.ContratoInvalido:
            passos.append({"nome": "acao_de_fora", "tipo": "regra",
                           "resultado": f"{tipo} ficou de fora: o evento não traz o alvo"})
            continue
        parametros = _parametros(tipo, detector_id, gravidade_final, cfg, anteriores)
        acoes.append(modelos.nova_acao(tipo, alvo, parametros, evento.id, origem, evento.quando))
        incluidas.add(tipo)

    aviso = aviso_de(detector_id) if "alertar" in incluidas else ""
    return modelos.Decisao(evento.id, gravidade_regra, gravidade_final, tuple(passos), tuple(acoes), aviso, origem)
