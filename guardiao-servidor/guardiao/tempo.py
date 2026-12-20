"""Tempo do guardião: instantes em UTC, durações de lista fixa e rajadas.

Todo instante que circula entre os módulos é texto ISO 8601 em UTC, na forma
única `AAAA-MM-DDTHH:MM:SSZ`. Uma forma só evita comparação errada de textos e
deixa o diário legível. O relógio de verdade só é lido em `agora()`; todo o
resto recebe o instante por parâmetro, para os testes controlarem o tempo.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Iterable, NamedTuple

UTC = timezone.utc
FORMATO = "%Y-%m-%dT%H:%M:%SZ"
_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")

# Durações aceitas em bloqueios (nome -> segundos). Lista fixa: nenhum prazo livre
# chega ao kernel. A ordem é crescente e faz parte do contrato.
DURACOES = {
    "1min": 60, "5min": 300, "15min": 900, "30min": 1800,
    "1h": 3600, "2h": 7200, "6h": 21600, "12h": 43200, "24h": 86400,
    "2d": 172800, "3d": 259200, "7d": 604800,
}
_NFT = {"1min": "1m", "5min": "5m", "15min": "15m", "30min": "30m", "1h": "1h", "2h": "2h", "6h": "6h",
        "12h": "12h", "24h": "1d", "2d": "2d", "3d": "3d", "7d": "7d"}
TETO_S = DURACOES["7d"]  # nenhum bloqueio passa de 7 dias


def agora() -> datetime:
    """Relógio de verdade, em UTC. Único ponto do projeto que lê a hora do sistema."""
    return datetime.now(UTC)


def iso(instante: datetime) -> str:
    """Instante com fuso -> texto canônico em UTC, com precisão de segundo."""
    if not isinstance(instante, datetime) or instante.tzinfo is None:
        raise ValueError("instante sem fuso: use datetime com tzinfo")
    return instante.astimezone(UTC).strftime(FORMATO)


def valido(texto) -> bool:
    """O texto está na forma canônica e é uma data que existe?"""
    if not isinstance(texto, str) or not _ISO.fullmatch(texto):
        return False
    try:
        datetime.strptime(texto, FORMATO)
    except ValueError:
        return False
    return True


def ler(texto) -> datetime | None:
    """ISO 8601 com fuso (Z ou deslocamento, com ou sem fração) -> datetime em UTC.

    Sem fuso devolve None: em registro de segurança, adivinhar o fuso é pior que não saber.
    """
    if not isinstance(texto, str) or not 20 <= len(texto.strip()) <= 40:
        return None
    t = texto.strip()
    if t[-1] in "Zz":
        t = t[:-1] + "+00:00"
    fracao = re.search(r"\.([0-9]+)", t)
    if fracao:  # o Python 3.10 só aceita 3 ou 6 casas
        t = t.replace(fracao.group(0), "." + fracao.group(1)[:6].ljust(6, "0"), 1)
    try:
        instante = datetime.fromisoformat(t)
    except ValueError:
        return None
    return instante.astimezone(UTC) if instante.tzinfo else None


def de_epoch(segundos) -> datetime:
    """Segundos desde 1970 (inteiro ou fração) -> datetime em UTC."""
    if isinstance(segundos, bool) or not isinstance(segundos, (int, float)):
        raise ValueError("epoch deve ser número")
    try:
        return datetime.fromtimestamp(segundos, UTC)
    except (OverflowError, OSError, ValueError):
        raise ValueError("epoch fora da faixa") from None


def epoch(instante) -> int:
    """Instante (datetime com fuso ou texto canônico) -> segundos inteiros desde 1970."""
    return int(_instante(instante).timestamp())


def _instante(valor) -> datetime:
    if isinstance(valor, datetime):
        if valor.tzinfo is None:
            raise ValueError("instante sem fuso")
        return valor
    lido = ler(valor)
    if lido is None:
        raise ValueError("instante inválido: esperado ISO 8601 com fuso")
    return lido


def formatar(instante, fuso_utc: int = 0) -> str:
    """Texto para o dono ler: `09/12/2026 14:30`, no fuso pedido (horas em relação ao UTC)."""
    local = _instante(instante).astimezone(timezone(timedelta(hours=fuso_utc)))
    return local.strftime("%d/%m/%Y %H:%M")


def idade(desde, agora_) -> int:
    """Segundos entre `desde` e `agora_`. Instante no futuro conta como zero."""
    return max(0, int((_instante(agora_) - _instante(desde)).total_seconds()))


# -- durações -----------------------------------------------------------------
def duracao_valida(nome) -> bool:
    return isinstance(nome, str) and nome in DURACOES


def segundos(nome: str) -> int:
    """Duração da lista fixa -> segundos. Fora da lista é erro, nunca um palpite."""
    if not duracao_valida(nome):
        raise ValueError(f"duração fora da lista fixa: {str(nome)[:20]!r} (aceitas: {', '.join(DURACOES)})")
    return DURACOES[nome]


def para_nft(nome: str) -> str:
    """Duração da lista fixa na forma que o `nft` escreve em `timeout`."""
    segundos(nome)
    return _NFT[nome]


def nft_restante(restam_s: int) -> str:
    """Tempo restante em segundos na forma do `nft` (ex.: `3540s`), para reaplicar bloqueio."""
    if isinstance(restam_s, bool) or not isinstance(restam_s, int) or not 1 <= restam_s <= TETO_S:
        raise ValueError(f"tempo restante fora de 1 a {TETO_S} segundos")
    return f"{restam_s}s"


def expira(desde, duracao_s: int) -> datetime:
    """Instante em que vence um prazo de `duracao_s` segundos contado de `desde`."""
    if isinstance(duracao_s, bool) or not isinstance(duracao_s, int) or duracao_s < 0:
        raise ValueError("duração deve ser inteiro de segundos, zero ou mais")
    return _instante(desde) + timedelta(seconds=duracao_s)


def restante(desde, duracao_s: int, agora_) -> int:
    """Segundos que faltam para o prazo vencer; zero se já venceu."""
    falta = (expira(desde, duracao_s) - _instante(agora_)).total_seconds()
    return max(0, int(falta))


# -- rajadas ------------------------------------------------------------------
class Rajada(NamedTuple):
    inicio: datetime
    fim: datetime
    quantidade: int


def rajadas(instantes: Iterable, janela_s: int, minimo: int) -> list[Rajada]:
    """Grupos de `minimo` ou mais instantes dentro de uma janela deslizante de `janela_s`.

    Marca cada instante que cai numa janela cheia e junta os marcados em grupos
    separados por mais que a janela. Aceita datetime com fuso ou texto ISO, em
    qualquer ordem. É a base dos detectores de força bruta.
    """
    if isinstance(janela_s, bool) or not isinstance(janela_s, int) or janela_s <= 0:
        raise ValueError("janela_s deve ser inteiro positivo")
    if isinstance(minimo, bool) or not isinstance(minimo, int) or minimo < 1:
        raise ValueError("minimo deve ser inteiro de 1 para cima")
    pontos = sorted(_instante(x) for x in instantes)
    janela = timedelta(seconds=janela_s)
    marcados, i = set(), 0
    for j in range(len(pontos)):
        while pontos[j] - pontos[i] > janela:
            i += 1
        if j - i + 1 >= minimo:
            marcados.update(range(i, j + 1))
    grupos, atual = [], []
    for k in sorted(marcados):
        if atual and pontos[k] - pontos[atual[-1]] > janela:
            grupos.append(atual)
            atual = []
        atual.append(k)
    if atual:
        grupos.append(atual)
    return [Rajada(pontos[g[0]], pontos[g[-1]], len(g)) for g in grupos]
