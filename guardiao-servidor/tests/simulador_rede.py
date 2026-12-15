"""Transporte de mentira para `Rede(transporte=...)`: nenhum pedido sai da máquina.

Cada chamada é reconhecida pela tabela `ROTAS` (método e URL), respondida conforme o
que o teste programou e registrada em `chamadas`. Rota sem resposta programada se
comporta como serviço fora do ar (erro de conexão).

    sim = TransporteSimulado()
    sim.responder("ollama_gerar", {"response": "{\\"r\\": \\"A\\"}", "done": True})
    sim.responder("telegram_enviar", {"ok": False, "description": "Unauthorized"}, status=401)
    sim.falhar("spamhaus_v4", "tempo")
    rede = Rede(transporte=sim)

Os simuladores do Ollama e do Telegram se apoiam aqui, com `funcao=` em `responder`.
"""

from __future__ import annotations

import json
import re
import socket
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Mapping, Optional
from unittest import mock

from guardiao import rede
from tests.simulador_sistema import ToqueReal

FALHAS = {"tempo": TimeoutError, "conexao": ConnectionRefusedError}


@dataclass(frozen=True)
class Pedido:
    """Um pedido que chegou ao transporte, como a `Rede` o montou."""

    rota: str
    metodo: str
    url: str
    cabecalhos: Mapping
    corpo: Optional[bytes]
    tempo_s: float
    max_bytes: int
    usar_proxy: bool

    @property
    def dados(self):
        """O corpo como JSON, ou None se não houver corpo."""
        return None if self.corpo is None else json.loads(self.corpo.decode("utf-8"))


@dataclass
class _Programada:
    rota: str
    status: int
    corpo: object
    cabecalhos: Mapping
    falha: Optional[str]
    estouro: bool
    vezes: Optional[int]
    funcao: Optional[Callable]


def rota_de(metodo: str, url: str) -> Optional[str]:
    """Nome da rota de `ROTAS` que casa com o método e a URL, ou None."""
    partes = urllib.parse.urlsplit(url)
    for rota in rede.ROTAS.values():
        if rota.metodo != metodo or partes.query or partes.fragment:
            continue
        if rota.servico == "ollama":
            if partes.scheme == "http" and partes.path == rota.caminho:
                return rota.nome
            continue
        molde = re.escape(rota.caminho).replace(re.escape("{segredo}"), "[^/]+")
        if f"{partes.scheme}://{partes.netloc}" == rede._BASES[rota.servico] and re.fullmatch(molde, partes.path):
            return rota.nome
    return None


def _em_bytes(corpo) -> bytes:
    if isinstance(corpo, bytes):
        return corpo
    return (corpo if isinstance(corpo, str) else json.dumps(corpo, ensure_ascii=False)).encode("utf-8")


def barrar_real(caso) -> None:
    """Faz o teste falhar (`ToqueReal`) se abrir conexão de verdade. Chamar no `setUp`."""
    def proibido(*args, **kwargs):
        raise ToqueReal("o teste tocou a rede de verdade")

    for alvo, nome in ((urllib.request.OpenerDirector, "open"), (socket, "create_connection")):
        remendo = mock.patch.object(alvo, nome, side_effect=proibido)
        remendo.start()
        caso.addCleanup(remendo.stop)


class TransporteSimulado:
    """Chamável com a mesma assinatura de `rede.transporte_urllib` (sem o relógio)."""

    def __init__(self):
        self.chamadas: list = []
        self._programadas: list = []

    # -- programação ---------------------------------------------------------
    def _programar(self, rota: str, **campos) -> None:
        if rota not in rede.ROTAS:
            raise ValueError(f"'{rota}' não é rota de ROTAS")
        vezes = campos.get("vezes")
        if vezes is not None and vezes < 1:
            raise ValueError("'vezes' começa em 1")
        padrao = dict(status=200, corpo=b"", cabecalhos={}, falha=None, estouro=False, vezes=None, funcao=None)
        self._programadas.append(_Programada(rota, **{**padrao, **campos}))

    def responder(self, rota: str, corpo=b"", status: int = 200, cabecalhos: Optional[Mapping] = None,
                  vezes: Optional[int] = None, funcao: Optional[Callable] = None) -> None:
        """Resposta de uma rota. `corpo` em bytes ou texto vai como está; qualquer outra coisa vira JSON.

        `status` fora de 2xx simula erro HTTP. `vezes` limita a N pedidos (as temporárias saem em
        fila, antes da permanente; entre permanentes vale a mais nova). `funcao(pedido)` calcula a
        resposta na hora e devolve o corpo ou `(status, corpo)`.
        """
        self._programar(rota, corpo=corpo, status=status, cabecalhos=dict(cabecalhos or {}), vezes=vezes, funcao=funcao)

    def falhar(self, rota: str, tipo: str, vezes: Optional[int] = None) -> None:
        """`tipo` 'tempo' (prazo esgotado) ou 'conexao' (ninguém atende)."""
        if tipo not in FALHAS:
            raise ValueError(f"falha fora de {tuple(FALHAS)}")
        self._programar(rota, falha=tipo, vezes=vezes)

    def redirecionar(self, rota: str, para: str = "https://outro.exemplo/", status: int = 302,
                     vezes: Optional[int] = None) -> None:
        """Resposta 3xx com `Location`. A `Rede` tem de tratar como erro e não ir atrás."""
        self._programar(rota, status=status, cabecalhos={"Location": para}, vezes=vezes)

    def estourar(self, rota: str, vezes: Optional[int] = None) -> None:
        """Corpo maior que o teto da rota (o transporte entrega um byte além do teto, como o real)."""
        self._programar(rota, estouro=True, vezes=vezes)

    # -- consulta ------------------------------------------------------------
    def pedidos(self, rota: Optional[str] = None) -> list:
        return [p for p in self.chamadas if rota in (None, p.rota)]

    # -- transporte ----------------------------------------------------------
    def __call__(self, metodo: str, url: str, cabecalhos: Mapping, corpo: Optional[bytes], tempo_s: float,
                 max_bytes: int, usar_proxy: bool) -> tuple:
        nome = rota_de(metodo, url)
        if nome is None:
            raise AssertionError("pedido fora da tabela de rotas chegou ao transporte")
        pedido = Pedido(nome, metodo, url, dict(cabecalhos), corpo, tempo_s, max_bytes, usar_proxy)
        self.chamadas.append(pedido)
        programada = self._escolher(nome)
        if programada is None:
            raise ConnectionRefusedError("serviço simulado fora do ar")
        if programada.falha:
            raise FALHAS[programada.falha]("falha simulada")
        status, conteudo = programada.status, programada.corpo
        if programada.funcao is not None:
            conteudo = programada.funcao(pedido)
            if isinstance(conteudo, tuple):
                status, conteudo = conteudo
        bruto = b"x" * (max_bytes + 1) if programada.estouro else _em_bytes(conteudo)
        return status, {str(k).lower(): str(v) for k, v in programada.cabecalhos.items()}, bruto[:max_bytes + 1]

    def _escolher(self, rota: str) -> Optional[_Programada]:
        candidatas = [p for p in self._programadas if p.rota == rota]
        temporarias = [p for p in candidatas if p.vezes is not None]
        if temporarias:
            escolhida = temporarias[0]
            escolhida.vezes -= 1
            if escolhida.vezes == 0:
                self._programadas.remove(escolhida)
            return escolhida
        return candidatas[-1] if candidatas else None
