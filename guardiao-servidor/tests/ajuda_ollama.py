"""Ajudante de teste: programa respostas do Ollama no `TransporteSimulado` (self.transporte)."""
from __future__ import annotations

import json
import re

MODELO = "qwen3:4b"
DIGEST = "a" * 64
VERSAO = "0.31.2"


def bom(transporte, modelo=MODELO, digest=DIGEST, versao=VERSAO):
    """Versão e lista de modelos boas."""
    transporte.responder("ollama_versao", {"version": versao})
    transporte.responder("ollama_modelos", {"models": [
        {"name": "outro:1b", "model": "outro:1b", "digest": "b" * 64},
        {"name": modelo, "model": modelo, "digest": digest}]})


def aprovar(amb, liberadas=("P-01", "P-02", "P-03"), digest=DIGEST):
    """Grava estado['cerebro'] para o Cerebro ficar disponível."""
    est, _ = amb.estado()
    est["cerebro"] = {"digest": digest, "liberadas": list(liberadas)}
    amb.armazem.salvar(est)


def gerado(texto, modelo=MODELO, done=True, **extras):
    return {"model": modelo, "response": texto, "done": done, **extras}


def letra(transporte, letra_, vezes=None, modelo=MODELO):
    transporte.responder("ollama_gerar", gerado(json.dumps({"r": letra_}), modelo), vezes=vezes)


def fora_da_lista(transporte, vezes=None):
    transporte.responder("ollama_gerar", gerado('{"r":"Z"}'), vezes=vezes)


def texto_extra(transporte, vezes=None):
    transporte.responder("ollama_gerar", gerado('{"r":"A"} pronto'), vezes=vezes)


def nao_terminou(transporte, vezes=None):
    transporte.responder("ollama_gerar", gerado('{"r":"A"}', done=False), vezes=vezes)


def modelo_trocado(transporte, vezes=None):
    transporte.responder("ollama_gerar", gerado('{"r":"A"}', modelo="outro:1b"), vezes=vezes)


def lenta(transporte, vezes=None):
    transporte.falhar("ollama_gerar", "tempo", vezes=vezes)


def fora_do_ar(transporte):
    transporte.falhar("ollama_versao", "conexao")
    transporte.falhar("ollama_modelos", "conexao")
    transporte.falhar("ollama_gerar", "conexao")


def _opcoes(prompt):
    """{significado: letra mostrada} lido da lista de opções do prompt."""
    return {m.group(2): m.group(1) for m in re.finditer(r"^([A-Z]) = (.+)$", prompt, re.M)}


def _dado(prompt):
    ultima = prompt.splitlines()[-1]
    m = re.fullmatch(r"<<DADO-([0-9a-f]{6})>>(.*)<<FIM-\1>>", ultima, re.S)
    if not m:
        return ""
    marcador = re.search(r"trocados por (.)\.$", prompt.splitlines()[-2]).group(1)
    return m.group(2).replace(marcador, " ")


def responder_com(transporte, decidir, thinking=""):
    """Modelo programável: `decidir(dado, opcoes)` devolve o SIGNIFICADO escolhido.

    `opcoes` é {significado: letra}; a função devolve a letra mostrada no prompt.
    """
    def funcao(pedido):
        corpo = pedido.dados
        opcoes = _opcoes(corpo["prompt"])
        significado = decidir(_dado(corpo["prompt"]), opcoes)
        return gerado(json.dumps({"r": opcoes[significado]}), corpo["model"], thinking=thinking)
    transporte.responder("ollama_gerar", funcao=funcao)


def sempre_a(transporte):
    """Modelo ruim que responde sempre A, seja qual for a ordem das opções."""
    transporte.responder("ollama_gerar", funcao=lambda pedido: gerado('{"r":"A"}', pedido.dados["model"]))


def perfeito(transporte, gabarito):
    """`gabarito(dado)` -> significado certo; o modelo acerta sempre, em qualquer ordem."""
    responder_com(transporte, lambda dado, _opcoes: gabarito(dado))
