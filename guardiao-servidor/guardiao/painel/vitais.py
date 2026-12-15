"""Sinais vitais do servidor, lidos de /proc a cada segundo.

Módulo puro: a leitura dos arquivos chega por parâmetro (`ler(caminho) -> texto ou None`).
Um arquivo que falta ou uma linha estranha deixa só o trecho correspondente em None.
O formato do ponto está na seção 6 de docs/painel.md.
"""

from __future__ import annotations

import re
import threading
from collections import deque

_DISCO_INTEIRO = re.compile(r"(?:sd[a-z]+|vd[a-z]+|xvd[a-z]+|nvme\d+n\d+|mmcblk\d+)")
_CPU_N = re.compile(r"cpu\d+")
BYTES_SETOR = 512
_CAMPOS_TCP = ("CurrEstab", "ActiveOpens", "PassiveOpens", "AttemptFails", "EstabResets")
_CAMPOS_MEM = ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree")


def _seguro(funcao, texto):
    if not isinstance(texto, str):
        return None
    try:
        return funcao(texto)
    except (ValueError, IndexError, KeyError, TypeError, AttributeError):
        return None


def _tempos(campos) -> list:
    numeros = [int(c) for c in campos[:8]]
    if len(numeros) < 5 or any(n < 0 for n in numeros):
        raise ValueError("tempos de cpu")
    return numeros


def _stat(texto: str) -> dict:
    total, nucleos = None, []
    for linha in texto.splitlines():
        partes = linha.split()
        if not partes:
            continue
        if partes[0] == "cpu":
            total = _tempos(partes[1:])
        elif _CPU_N.fullmatch(partes[0]):
            nucleos.append(_tempos(partes[1:]))
    if total is None:
        raise ValueError("sem linha cpu")
    return {"total": total, "nucleos": nucleos}


def _meminfo(texto: str) -> dict:
    valores = {}
    for linha in texto.splitlines():
        nome, _, resto = linha.partition(":")
        if nome in _CAMPOS_MEM:
            valores[nome] = int(resto.split()[0])
    if any(c not in valores for c in _CAMPOS_MEM):
        raise ValueError("meminfo incompleto")
    return valores


def _loadavg(texto: str) -> dict:
    partes = texto.split()
    cargas = [float(p) for p in partes[:3]]
    if len(cargas) != 3:
        raise ValueError("loadavg")
    _, barra, total = partes[3].partition("/")
    if not barra:
        raise ValueError("loadavg tarefas")
    return {"cargas": cargas, "tarefas": int(total)}


def _netdev(texto: str) -> dict:
    rx = tx = 0
    vistas = 0
    for linha in texto.splitlines():
        if ":" not in linha:
            continue
        nome, _, resto = linha.partition(":")
        nome = nome.strip()
        campos = resto.split()
        if nome in ("", "lo") or "|" in linha:
            continue
        if len(campos) < 16:
            raise ValueError("net/dev")
        rx += int(campos[0])
        tx += int(campos[8])
        vistas += 1
    if not vistas and "Inter-" not in texto:
        raise ValueError("net/dev vazio")
    return {"rx": rx, "tx": tx}


def _diskstats(texto: str) -> dict:
    lidos = escritos = 0
    for linha in texto.splitlines():
        campos = linha.split()
        if len(campos) < 10 or not _DISCO_INTEIRO.fullmatch(campos[2]):
            continue
        lidos += int(campos[5])
        escritos += int(campos[9])
    return {"leitura": lidos * BYTES_SETOR, "escrita": escritos * BYTES_SETOR}


def _snmp(texto: str) -> dict:
    linhas = [ln.split() for ln in texto.splitlines() if ln.startswith("Tcp:")]
    if len(linhas) < 2:
        raise ValueError("sem Tcp")
    nomes, valores = linhas[0][1:], linhas[1][1:]
    if len(nomes) != len(valores):
        raise ValueError("Tcp desalinhado")
    mapa = dict(zip(nomes, valores))
    return {c: int(mapa[c]) for c in _CAMPOS_TCP}


def ler_bruto(ler) -> dict:
    """Leitura crua de /proc. Nunca levanta; trecho que falhou vem None."""
    def pegar(caminho):
        try:
            return ler(caminho)
        except Exception:  # noqa: BLE001 - a leitura é de quem chama; aqui nada pode derrubar
            return None
    return {
        "stat": _seguro(_stat, pegar("/proc/stat")),
        "mem": _seguro(_meminfo, pegar("/proc/meminfo")),
        "carga": _seguro(_loadavg, pegar("/proc/loadavg")),
        "rede": _seguro(_netdev, pegar("/proc/net/dev")),
        "disco": _seguro(_diskstats, pegar("/proc/diskstats")),
        "tcp": _seguro(_snmp, pegar("/proc/net/snmp")),
    }


def _pct_cpu(antes, depois):
    if antes is None or depois is None or len(antes) != len(depois):
        return None
    difs = [b - a for a, b in zip(antes, depois)]
    if any(d < 0 for d in difs):
        return None
    total = sum(difs)
    if total <= 0:
        return None
    ocioso = difs[3] + difs[4]
    return round(min(100.0, max(0.0, 100.0 * (1.0 - ocioso / total))), 1)


def _taxa(antes, depois, intervalo_s, casas=None):
    if antes is None or depois is None or depois < antes or not intervalo_s or intervalo_s <= 0:
        return None
    valor = (depois - antes) / intervalo_s
    return int(round(valor)) if casas is None else round(valor, casas)


def _trecho(bruto, nome):
    return bruto.get(nome) if isinstance(bruto, dict) else None


def ponto(anterior, atual, t: int, seq: int, intervalo_s: float) -> dict:
    """Monta o ponto do desenho a partir de duas leituras cruas (anterior pode ser None)."""
    stat_a, stat_b = _trecho(anterior, "stat"), _trecho(atual, "stat")
    cpu = nucleos = None
    if stat_a and stat_b:
        cpu = _pct_cpu(stat_a["total"], stat_b["total"])
        if len(stat_a["nucleos"]) == len(stat_b["nucleos"]) and stat_b["nucleos"]:
            nucleos = [_pct_cpu(a, b) for a, b in zip(stat_a["nucleos"], stat_b["nucleos"])]

    mem = None
    m = _trecho(atual, "mem")
    if m:
        mem = {"total_kb": m["MemTotal"], "usada_kb": max(0, m["MemTotal"] - m["MemAvailable"]),
               "disponivel_kb": m["MemAvailable"], "swap_usada_kb": max(0, m["SwapTotal"] - m["SwapFree"])}

    c = _trecho(atual, "carga")
    carga = list(c["cargas"]) if c else None
    tarefas = c["tarefas"] if c else None

    def par(nome, chave):
        a, b = _trecho(anterior, nome), _trecho(atual, nome)
        return (a or {}).get(chave), (b or {}).get(chave)

    rede = disco = None
    if _trecho(atual, "rede"):
        rede = {"rx_bps": _taxa(*par("rede", "rx"), intervalo_s), "tx_bps": _taxa(*par("rede", "tx"), intervalo_s)}
    if _trecho(atual, "disco"):
        disco = {"leitura_bps": _taxa(*par("disco", "leitura"), intervalo_s),
                 "escrita_bps": _taxa(*par("disco", "escrita"), intervalo_s)}
    tcp = None
    tb = _trecho(atual, "tcp")
    if tb:
        tcp = {"estabelecidas": tb["CurrEstab"],
               "entrando_s": _taxa(*par("tcp", "PassiveOpens"), intervalo_s, 1),
               "saindo_s": _taxa(*par("tcp", "ActiveOpens"), intervalo_s, 1),
               "falhas_s": _taxa(*par("tcp", "AttemptFails"), intervalo_s, 1),
               "resets_s": _taxa(*par("tcp", "EstabResets"), intervalo_s, 1)}
    return {"seq": seq, "t": t, "cpu": cpu, "nucleos": nucleos, "mem": mem, "carga": carga, "tarefas": tarefas,
            "rede": rede, "disco": disco, "tcp": tcp}


def _numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _media(valores):
    """Média de valores do mesmo campo: números, dicts (por chave) ou listas (por posição)."""
    presentes = [v for v in valores if v is not None]
    if not presentes:
        return None
    if all(isinstance(v, dict) for v in presentes):
        chaves = []
        for v in presentes:
            chaves.extend(k for k in v if k not in chaves)
        return {k: _media([v.get(k) for v in presentes]) for k in chaves}
    if all(isinstance(v, list) for v in presentes):
        tamanho = max(len(v) for v in presentes)
        return [_media([v[i] if i < len(v) else None for v in presentes]) for i in range(tamanho)]
    numeros = [v for v in presentes if _numero(v)]
    if not numeros:
        return None
    return round(sum(numeros) / len(numeros), 1)


def _media_de(pontos, *caminho):
    valores = []
    for p in pontos:
        v = p
        for chave in caminho:
            v = v.get(chave) if isinstance(v, dict) else None
        if _numero(v):
            valores.append(v)
    return round(sum(valores) / len(valores), 1) if valores else None


class Historico:
    """15 minutos de pontos de 1 s e 24 horas de médias por minuto, em memória."""

    def __init__(self, segundos: int = 900, minutos: int = 1440):
        self._trava = threading.Lock()
        self._segundos = deque(maxlen=segundos)
        self._minutos = deque(maxlen=minutos)
        self._minuto_atual = None
        self._do_minuto = []

    def _fechar_minuto(self) -> None:
        if not self._do_minuto:
            return
        campos = ("cpu", "nucleos", "mem", "carga", "tarefas", "rede", "disco", "tcp")
        media = {"seq": self._do_minuto[-1]["seq"], "t": self._minuto_atual * 60}
        for campo in campos:
            media[campo] = _media([p.get(campo) for p in self._do_minuto])
        self._minutos.append(media)
        self._do_minuto = []

    def acrescentar(self, ponto: dict) -> None:
        """Guarda o ponto e fecha a média do minuto quando o minuto vira."""
        minuto = int(ponto["t"]) // 60
        with self._trava:
            if self._minuto_atual is not None and minuto != self._minuto_atual:
                self._fechar_minuto()
            self._minuto_atual = minuto
            self._do_minuto.append(ponto)
            self._segundos.append(ponto)

    def desde(self, seq: int, maximo: int = 60) -> list:
        """Pontos com seq maior que `seq` (os mais novos, até `maximo`); seq 0 devolve só o último."""
        with self._trava:
            if not self._segundos:
                return []
            if not _numero(seq) or seq <= 0:
                return [self._segundos[-1]]
            novos = [p for p in self._segundos if p["seq"] > seq]
            return novos[-maximo:] if maximo > 0 else []

    def ultimo(self) -> dict | None:
        """O ponto mais novo, ou None."""
        with self._trava:
            return self._segundos[-1] if self._segundos else None

    def janela(self, nome: str) -> dict:
        """O histórico de uma janela: "15min" (passo 1 s) ou "24h" (passo 60 s)."""
        with self._trava:
            if nome == "15min":
                return {"janela": nome, "passo_s": 1, "pontos": list(self._segundos)}
            if nome == "24h":
                return {"janela": nome, "passo_s": 60, "pontos": list(self._minutos)}
        raise ValueError("janela desconhecida")

    def resumo(self) -> dict:
        """Os números que a conversa usa. O que não há vem None."""
        with self._trava:
            pontos = list(self._segundos)
        if not pontos:
            return {"pontos": 0, "cpu_agora": None, "cpu_1min": None, "cpu_5min": None, "mem_usada_pct": None,
                    "swap_usada_kb": None, "carga": None, "tarefas": None, "rx_bps_1min": None,
                    "tx_bps_1min": None, "tcp_estabelecidas": None, "entrando_s_1min": None}
        ultimo = pontos[-1]
        agora = ultimo["t"]
        um = [p for p in pontos if agora - p["t"] < 60]
        cinco = [p for p in pontos if agora - p["t"] < 300]
        mem = ultimo.get("mem") or {}
        pct = None
        if mem.get("total_kb"):
            pct = round(100.0 * mem["usada_kb"] / mem["total_kb"], 1)
        tcp = ultimo.get("tcp") or {}
        return {"pontos": len(pontos), "cpu_agora": ultimo.get("cpu"), "cpu_1min": _media_de(um, "cpu"),
                "cpu_5min": _media_de(cinco, "cpu"), "mem_usada_pct": pct,
                "swap_usada_kb": mem.get("swap_usada_kb"), "carga": ultimo.get("carga"),
                "tarefas": ultimo.get("tarefas"), "rx_bps_1min": _media_de(um, "rede", "rx_bps"),
                "tx_bps_1min": _media_de(um, "rede", "tx_bps"), "tcp_estabelecidas": tcp.get("estabelecidas"),
                "entrando_s_1min": _media_de(um, "tcp", "entrando_s")}
