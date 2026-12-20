"""Coletor de sessões de login abertas (loginctl): tipo `sessao`.

`loginctl list-sessions` dá os ids; `loginctl show-session` dá as propriedades de cada um.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from guardiao import higiene, tempo
from guardiao.coletores.comum import Coleta, motivo

TIPOS = ("sessao",)
MAX_SESSOES = 500
_ID_NUMERICO = re.compile(r"[1-9][0-9]{0,9}")
# "Tue 2026-12-08 10:00:00 UTC" ou com fuso numérico ("-03", "+0530").
_TIMESTAMP = re.compile(r"(?:[A-Za-z]{3} )?(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2}) ([A-Za-z]+|[+-]\d{2}(?::?\d{2})?)")


def _analisar_lista(texto: str) -> list:
    """Ids da `list-sessions --no-legend`: primeiro campo de cada linha não vazia."""
    ids = []
    for linha in texto.splitlines():
        partes = linha.split()
        if partes and partes[0] not in ids:
            ids.append(partes[0])
    return ids


def _analisar_propriedades(texto: str) -> dict:
    """Linhas `Chave=valor` de `loginctl show-session`."""
    props = {}
    for linha in texto.splitlines():
        if "=" in linha:
            chave, valor = linha.split("=", 1)
            props[chave.strip()] = valor.strip()
    return props


def _instante(texto: str):
    """Timestamp do loginctl -> instante canônico, ou None se o fuso não for UTC ou numérico."""
    m = _TIMESTAMP.fullmatch(texto.strip())
    if not m:
        return None
    data, hora, fuso = m.groups()
    if fuso in ("UTC", "GMT", "Z"):
        desvio = timedelta(0)
    elif fuso[0] in "+-":
        digitos = fuso[1:].replace(":", "")
        desvio = timedelta(hours=int(digitos[:2]), minutes=int(digitos[2:] or 0))
        desvio = -desvio if fuso[0] == "-" else desvio
    else:
        return None
    try:
        local = datetime.strptime(f"{data} {hora}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return tempo.iso(local.replace(tzinfo=timezone(desvio)))


def _int(texto, minimo: int):
    try:
        valor = int(texto)
    except (TypeError, ValueError):
        return None
    return valor if valor >= minimo else None


def _texto(valor, limite: int = 100):
    limpo = higiene.limpar(valor or "", limite)
    return limpo or None


def _dados(props: dict) -> dict:
    remota = props.get("Remote", "") == "yes"
    ip = higiene.ip_canonico(props.get("RemoteHost", "")) if remota else None
    return {
        "id": higiene.limpar(props.get("Id", ""), 40),
        "usuario": _texto(props.get("Name")),
        "uid": _int(props.get("User"), 0),
        "terminal": _texto(props.get("TTY")),
        "ip_origem": ip,
        "remota": remota,
        "tipo": _texto(props.get("Type")),
        "servico": _texto(props.get("Service")),
        "classe": _texto(props.get("Class")),
        "estado": _texto(props.get("State")),
        "desde": _instante(props.get("Timestamp", "")),
        "lider_pid": _int(props.get("Leader"), 1),
    }


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer("sessao"):
        return c
    try:
        s = leitor.rodar("loginctl_sessoes")
        if motivo(s):
            c.erro("sessao", motivo(s))
            return c
        ids = _analisar_lista(s.saida)
        if len(ids) > MAX_SESSOES:
            c.erro("sessao", "sessões demais")
            return c
        for id_ in ids:
            if not _ID_NUMERICO.fullmatch(id_):
                # id como "c1" não passa no parâmetro inteiro da leitura: contado, nunca inventado
                c.descartados["sessao"] = c.descartados.get("sessao", 0) + 1
                continue
            r = leitor.rodar("loginctl_sessao", sessao=int(id_))
            if motivo(r):
                if r.ok is False and not r.ausente and not r.esgotou and not r.truncada:
                    continue  # sessão fechou entre a lista e a consulta
                c.erro("sessao", motivo(r))
                return c
            props = _analisar_propriedades(r.saida)
            props["Id"] = id_
            c.fato("sessao", id_, _dados(props))
    except (OSError, ValueError, KeyError, IndexError):
        c.erro("sessao", "falha ao ler as sessões")
    return c
