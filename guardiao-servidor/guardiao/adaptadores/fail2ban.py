"""Adaptador do fail2ban: só leitura de `fail2ban-client status` e do status de cada jaula.

O cliente separa rótulo e valor com tabulação depois dos dois-pontos. Sem servidor ou sem
root ele sai com código 255: servidor parado vira estado `desligado`; o resto, `erro`.
"""
from __future__ import annotations

import re

from guardiao import higiene
from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import ErroSistema

TIPOS = ("fail2ban", "fail2ban_jaula")
MAX_JAULAS = 100
MAX_IPS = 10000
_ERROS = (OSError, ValueError, KeyError, IndexError, ErroSistema)
_NOME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_LINHA = re.compile(r"^[\s|`-]*([A-Za-z ]+):\t?(.*)$")
_CONTADORES = {"currently failed": "falhas_atuais", "total failed": "falhas_total",
               "currently banned": "banidos_atuais", "total banned": "banidos_total"}


# -- analisadores (puros) -------------------------------------------------------
def _campos(texto: str) -> dict:
    """`|- Rótulo:\tvalor` -> {"rótulo em minúsculas": "valor"}."""
    campos = {}
    for linha in texto.splitlines():
        casou = _LINHA.match(linha)
        if casou:
            campos[casou.group(1).strip().lower()] = casou.group(2).strip()
    return campos


def _analisar_estado(texto: str) -> list:
    """Saída de `fail2ban-client status` -> nomes das jaulas. Sem a linha `Jail list` levanta ValueError."""
    campos = _campos(texto)
    if "jail list" not in campos:
        raise ValueError("sem lista de jaulas")
    nomes = [n.strip() for n in campos["jail list"].split(",") if n.strip()]
    if any(not _NOME.fullmatch(n) for n in nomes):
        raise ValueError("nome de jaula inválido")
    return sorted(set(nomes))


def _analisar_jaula(texto: str) -> dict:
    """Saída de `fail2ban-client status <jaula>` -> contadores e IPs banidos (canônicos)."""
    campos = _campos(texto)
    dados = {}
    for rotulo, campo in _CONTADORES.items():
        dados[campo] = int(campos[rotulo])
        if dados[campo] < 0:
            raise ValueError("contador negativo")
    ips = {higiene.ip_canonico(p) for p in campos.get("banned ip list", "").split()}
    ips.discard(None)
    dados["ips"] = sorted(ips)[:MAX_IPS]
    return dados


# -- coleta ---------------------------------------------------------------------
def _estado_falho(saida) -> str:
    if saida.codigo == 255 and "is fail2ban running" in (saida.erro or "").lower():
        return "desligado"
    return "erro"


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer(*TIPOS):
        return c

    def estado(valor, jaulas=()):
        if c.quer("fail2ban"):
            c.fato("fail2ban", "fail2ban", {"estado": valor, "versao": None, "jaulas": list(jaulas)})

    if not bool((cfg.get("adaptadores") or {}).get("fail2ban", True)):
        estado("desligado")
        return c
    try:
        s = leitor.rodar("fail2ban_estado")
        if s.ausente:
            estado("ausente")
            return c
        if motivo(s):
            valor = _estado_falho(s)
            estado(valor)
            c.erro("fail2ban_jaula", "fail2ban parado" if valor == "desligado" else motivo(s))
            return c
        jaulas = _analisar_estado(s.saida)
    except _ERROS:
        estado("erro")
        c.erro("fail2ban_jaula", "estado do fail2ban ilegível")
        return c
    if len(jaulas) > MAX_JAULAS:
        estado("erro")
        c.erro("fail2ban_jaula", "jaulas demais")
        return c
    estado("ok", jaulas)
    if not c.quer("fail2ban_jaula"):
        return c
    for nome in jaulas:
        try:
            sj = leitor.rodar("fail2ban_jaula", jaula=nome)
            if motivo(sj):
                c.erro("fail2ban_jaula", motivo(sj))
                return c
            dados = _analisar_jaula(sj.saida)
        except _ERROS:
            c.erro("fail2ban_jaula", "status de jaula ilegível")
            return c
        c.fato("fail2ban_jaula", nome, {"nome": nome, **dados})
    return c
