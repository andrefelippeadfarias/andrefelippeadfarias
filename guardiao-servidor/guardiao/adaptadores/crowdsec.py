"""Adaptador do CrowdSec: só leitura das decisões, dos alertas da última hora e dos bloqueadores.

`cscli decisions list -o json` muda de forma conforme a versão: na 1.4.6 vazio é `null` e com
decisões vem uma lista de ALERTAS com `decisions[]` dentro e `duration` na notação do Go
(`1h59m59.57s`); nas versões novas pode vir a lista plana de decisões. As duas são aceitas.
A saída de `bouncers list` traz `api_key` (hash da chave): o campo nunca é lido.
`allowlists list -o json` (CrowdSec 1.6.8 ou mais novo) preenche `permitidos`; versão antiga
(código 1 ou saída que não é JSON), ferramenta ausente ou tempo esgotado deixam `permitidos` nulo.
"""
from __future__ import annotations

import json
import re

from guardiao import higiene, tempo
from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import ErroSistema

TIPOS = ("crowdsec", "crowdsec_decisao")
MAX_DECISOES = 100000
MAX_BLOQUEADORES = 100
MAX_PERMITIDOS = 500
ATIVO_S = 600  # bloqueador que puxou decisões há até 10 min conta como ativo
_ERROS = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, ErroSistema)
_DURACAO = re.compile(r"(-?)((?:[0-9]+(?:\.[0-9]+)?(?:h|ms|us|µs|ns|m|s))+)")
_PARTE = re.compile(r"([0-9]+(?:\.[0-9]+)?)(h|ms|us|µs|ns|m|s)")
_UNIDADE = {"h": 3600, "m": 60, "s": 1, "ms": 0.001, "us": 1e-6, "µs": 1e-6, "ns": 1e-9}
_VAZIO = {"versao": None, "bloqueadores": [], "bloqueador_ativo": None, "decisoes": None,
          "alertas_1h": None, "permitidos": None}


# -- analisadores (puros) -------------------------------------------------------
def _segundos(duracao):
    """`1h59m59.57s` -> 7199; negativa (já venceu) -> 0; fora do formato -> None."""
    if not isinstance(duracao, str):
        return None
    casou = _DURACAO.fullmatch(duracao.strip())
    if not casou:
        return None
    if casou.group(1):
        return 0
    total = sum(float(n) * _UNIDADE[u] for n, u in _PARTE.findall(casou.group(2)))
    return int(total)


def _json(texto: str):
    """Texto -> lista; `null` e vazio viram []. Outra forma levanta ValueError."""
    t = (texto or "").strip()
    if t in ("", "null"):
        return []
    dados = json.loads(t)
    if dados is None:
        return []
    if not isinstance(dados, list):
        raise ValueError("esperada lista")
    return dados


def _decisao(d: dict):
    """Uma decisão crua -> dados do fato (valor None quando não é IP/rede válido)."""
    escopo_cru = str(d.get("scope", "")).strip().lower()
    valor_cru = d.get("value")
    if escopo_cru == "ip":
        escopo, valor = "ip", higiene.ip_canonico(valor_cru)
    elif escopo_cru == "range":
        escopo, valor = "rede", higiene.rede_canonica(valor_cru, estrita=False)
    else:
        escopo, valor = "outro", higiene.limpar(valor_cru, 100) or None
    ident = d.get("id")
    return {
        "id": ident if isinstance(ident, int) and not isinstance(ident, bool) else None,
        "valor": valor,
        "escopo": escopo,
        "tipo": higiene.limpar(d.get("type", ""), 40),
        "origem": higiene.limpar(d.get("origin", ""), 40),
        "cenario": higiene.limpar(d.get("scenario", ""), 200),
        "restante_s": _segundos(d.get("duration")),
    }


def _analisar_decisoes(texto: str) -> list:
    """Saída de `decisions list -o json` (alertas com decisões dentro, ou lista plana) -> decisões."""
    saida, vistos = [], set()
    for item in _json(texto):
        if not isinstance(item, dict):
            raise ValueError("item não é objeto")
        cruas = item.get("decisions") if "decisions" in item else [item]
        for d in cruas or []:
            if not isinstance(d, dict):
                raise ValueError("decisão não é objeto")
            dec = _decisao(d)
            if dec["id"] is not None:
                if dec["id"] in vistos:
                    continue
                vistos.add(dec["id"])
            saida.append(dec)
    return saida


def _analisar_bloqueadores(texto: str, agora) -> tuple:
    """Saída de `bouncers list -o json` -> (nomes, algum ativo há pouco)."""
    nomes, ativo = [], False
    for b in _json(texto):
        if not isinstance(b, dict):
            raise ValueError("bloqueador não é objeto")
        nome = higiene.limpar(b.get("name", ""), 64)
        if nome and nome not in nomes:
            nomes.append(nome)
        ultimo = tempo.ler(b.get("last_pull"))
        if not b.get("revoked") and ultimo is not None and tempo.idade(ultimo, agora) <= ATIVO_S:
            ativo = True
    return sorted(nomes)[:MAX_BLOQUEADORES], ativo


def _canonico(valor):
    if not isinstance(valor, str):
        return None
    valor = valor.strip()
    if "/" in valor:
        return higiene.rede_canonica(valor, estrita=False)
    return higiene.ip_canonico(valor)


def _analisar_permitidos(texto: str) -> list:
    """Saída de `allowlists list -o json` -> IPs e redes canônicos, sem repetir, até 500.

    Aceita a lista de listas e a forma `{"allowlists": [...]}`; item como objeto (`value`) ou texto.
    Valor que não é IP nem rede fica de fora. Outra forma levanta ValueError.
    """
    t = (texto or "").strip()
    dados = None if t in ("", "null") else json.loads(t)
    if isinstance(dados, dict):
        dados = dados.get("allowlists")
    if dados is None:
        return []
    if not isinstance(dados, list):
        raise ValueError("esperada lista")
    saida = []
    for lista in dados:
        if not isinstance(lista, dict):
            raise ValueError("lista de permissão não é objeto")
        for item in lista.get("items") or []:
            valor = _canonico(item.get("value") if isinstance(item, dict) else item)
            if valor is not None and valor not in saida:
                saida.append(valor)
                if len(saida) >= MAX_PERMITIDOS:
                    return saida
    return saida


def _permitidos(leitor):
    try:
        s = leitor.rodar("cscli_permitidos")
        if motivo(s) or s.codigo != 0:
            return None
        return _analisar_permitidos(s.saida)
    except _ERROS:
        return None


# -- coleta ---------------------------------------------------------------------
def _parado(saida) -> bool:
    return "connection refused" in (saida.erro or "").lower()


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer(*TIPOS):
        return c
    if not bool((cfg.get("adaptadores") or {}).get("crowdsec", True)):
        if c.quer("crowdsec"):
            c.fato("crowdsec", "crowdsec", {"estado": "desligado", **_VAZIO})
        return c
    try:
        s = leitor.rodar("cscli_decisoes")
    except _ERROS:
        c.erro_em(TIPOS, "leitura das decisões falhou")
        return c
    if s.ausente:
        if c.quer("crowdsec"):
            c.fato("crowdsec", "crowdsec", {"estado": "ausente", **_VAZIO})
        return c
    decisoes = None
    if motivo(s):
        estado = "desligado" if s.codigo != -1 and _parado(s) else "erro"
        c.erro("crowdsec_decisao", "CrowdSec parado" if estado == "desligado" else motivo(s))
    else:
        try:
            decisoes = _analisar_decisoes(s.saida)
            estado = "ok"
        except _ERROS:
            estado = "erro"
            c.erro("crowdsec_decisao", "decisões do CrowdSec malformadas")
        if decisoes is not None and len(decisoes) > MAX_DECISOES:
            decisoes, estado = None, "erro"
            c.erro("crowdsec_decisao", "decisões demais")
    if c.quer("crowdsec_decisao") and decisoes is not None:
        for d in decisoes:
            c.fato("crowdsec_decisao", str(d["id"]), d)
    if not c.quer("crowdsec"):
        return c
    dados = {"estado": estado, **_VAZIO, "decisoes": None if decisoes is None else len(decisoes)}
    if estado == "ok":
        try:
            a = leitor.rodar("cscli_alertas")
            if not motivo(a):
                dados["alertas_1h"] = len(_json(a.saida))
        except _ERROS:
            pass
        try:
            b = leitor.rodar("cscli_bloqueadores")
            if not motivo(b):
                dados["bloqueadores"], dados["bloqueador_ativo"] = _analisar_bloqueadores(b.saida, agora)
        except _ERROS:
            pass
        dados["permitidos"] = _permitidos(leitor)
    c.fato("crowdsec", "crowdsec", dados)
    return c
