"""Adaptador de backup: idade do último instantâneo do restic ou arquivo do borg.

- restic: `snapshots --json --latest 1` devolve o último POR GRUPO (host + caminhos); vale o
  mais novo. Hora em UTC.
- borg: `list --json --last 1 <repo>`; `time` vem em hora local SEM fuso: converte-se com
  `fuso_utc` do config.
- Sem ferramenta no config (ou adaptador desligado): fato com estado `desligado`, para o
  checklist cobrar. Repositório que não responde (senha errada, inexistente): fato com estado
  `erro`, porque "backup não responde" é achado, não falha de coleta. Tempo esgotado ou saída
  ilegível: erro do tipo.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from guardiao import tempo
from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import ErroSistema, ParametroInvalido

TIPOS = ("backup",)
FERRAMENTAS = ("restic", "borg", "nenhuma")
LEITURA = {"restic": "restic_instantaneos", "borg": "borg_arquivos"}
_ERROS = (OSError, ValueError, KeyError, IndexError, TypeError, ErroSistema)
_RESTIC_LOCAL = re.compile(r"^(/|local:)")
_BORG_REMOTO = re.compile(r"^(ssh://|[^/:]+:)")


# -- analisadores (puros) ---------------------------------------------------------
def _remoto(ferramenta: str, repositorio: str):
    """O repositório fica fora deste servidor? None se não dá para dizer (vazio)."""
    if not repositorio:
        return None
    if ferramenta == "restic":
        return not _RESTIC_LOCAL.match(repositorio)
    return bool(_BORG_REMOTO.match(repositorio))


def _restic(texto: str) -> tuple:
    """JSON do `restic snapshots` -> (instante UTC mais novo ou None, quantidade de itens)."""
    itens = json.loads(texto)
    if not isinstance(itens, list):
        raise ValueError("esperada lista de instantâneos")
    instantes = []
    for item in itens:
        instante = tempo.ler(item.get("time")) if isinstance(item, dict) else None
        if instante is None:
            raise ValueError("instantâneo sem hora")
        instantes.append(instante)
    return (max(instantes) if instantes else None), len(instantes)


def _hora_local(texto, fuso_utc: int):
    """`2026-12-09T01:16:30.000000` em hora local -> datetime UTC. Com fuso explícito, respeita-o."""
    if not isinstance(texto, str) or not 19 <= len(texto) <= 32:
        return None
    try:
        instante = datetime.fromisoformat(texto)
    except ValueError:
        return None
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=timezone(timedelta(hours=fuso_utc)))
    return instante.astimezone(timezone.utc)


def _borg(texto: str, fuso_utc: int) -> tuple:
    """JSON do `borg list --json` -> (instante UTC mais novo ou None, quantidade de arquivos listados)."""
    dados = json.loads(texto)
    arquivos = dados.get("archives") if isinstance(dados, dict) else None
    if not isinstance(arquivos, list):
        raise ValueError("esperada lista de arquivos")
    instantes = []
    for item in arquivos:
        instante = _hora_local(item.get("time") or item.get("start"), fuso_utc) if isinstance(item, dict) else None
        if instante is None:
            raise ValueError("arquivo sem hora")
        instantes.append(instante)
    return (max(instantes) if instantes else None), len(instantes)


# -- coleta ---------------------------------------------------------------------
def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer("backup"):
        return c
    conf = cfg.get("backup") or {}
    ferramenta = conf.get("ferramenta") or "nenhuma"
    ferramenta = ferramenta if ferramenta in FERRAMENTAS else "nenhuma"
    repositorio = str(conf.get("repositorio") or "")
    dados = {"estado": "desligado", "ferramenta": ferramenta, "ultimo": None, "idade_h": None,
             "copias": None, "remoto": _remoto(ferramenta, repositorio)}
    ligado = bool((cfg.get("adaptadores") or {}).get("backup", False))
    if not ligado or ferramenta == "nenhuma":
        c.fato("backup", "backup", dados)
        return c
    try:
        if ferramenta == "restic":
            s = leitor.rodar(LEITURA["restic"])
        else:
            s = leitor.rodar(LEITURA["borg"], repositorio=repositorio)
    except ParametroInvalido:
        c.erro("backup", "repositório do borg fora dos caminhos aceitos")
        return c
    except _ERROS:
        c.erro("backup", "consulta do backup falhou")
        return c
    if s.ausente:
        c.fato("backup", "backup", {**dados, "estado": "ausente"})
        return c
    if s.esgotou or s.truncada:
        c.erro("backup", motivo(s))
        return c
    if not s.ok:
        c.fato("backup", "backup", {**dados, "estado": "erro"})
        return c
    try:
        if ferramenta == "restic":
            ultimo, quantos = _restic(s.saida)
        else:
            ultimo, quantos = _borg(s.saida, int(cfg.get("fuso_utc", 0)))
    except _ERROS:
        c.erro("backup", "saída do backup ilegível")
        return c
    dados.update(estado="ok", copias=0 if quantos == 0 else None)
    if ultimo is not None:
        dados.update(ultimo=tempo.iso(ultimo), idade_h=tempo.idade(ultimo, agora) // 3600)
    c.fato("backup", "backup", dados)
    return c
