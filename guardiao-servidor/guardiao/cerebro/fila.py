"""Fila de perguntas ao cérebro, segura para duas threads.

O laço principal pede e recolhe (`pedir`, `prontas`); uma thread de trabalho atende
(`atender`). Orçamento por hora em janela deslizante, tamanho máximo e cache pelo hash do
pedido. O cache nunca guarda o dado em claro.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import threading
from collections import OrderedDict, deque

JANELA_S = 3600
VALIDADE_CACHE_S = 24 * 3600
CACHE_MAX = 500


def chave_do_pedido(pergunta_id: str, dado: str, alto_impacto: bool) -> str:
    texto = json.dumps([pergunta_id, dado, bool(alto_impacto)], ensure_ascii=False)
    return hashlib.sha256(texto.encode("utf-8", "surrogatepass")).hexdigest()


@dataclasses.dataclass
class Pedido:
    chave: str
    pergunta_id: str
    dado: str
    alto_impacto: bool
    eventos: list

    def __repr__(self) -> str:  # o dado é hostil: fora do repr
        return f"Pedido({self.chave[:12]}, {self.pergunta_id}, eventos={len(self.eventos)})"

    @property
    def leituras(self) -> int:
        return 2 if self.alto_impacto else 1


class Fila:
    def __init__(self, cfg, relogio):
        self._tamanho = int(cfg["ollama"]["fila"])
        self._orcamento = int(cfg["ollama"]["orcamento_hora"])
        self._relogio = relogio
        self._trava = threading.Lock()
        self._espera: deque = deque()
        self._em_curso: dict = {}
        self._gastos: deque = deque()  # (instante, leituras)
        self._cache: OrderedDict = OrderedDict()  # chave -> (instante, resposta)
        self._prontas: list = []

    # -- contas (chamar com a trava) ------------------------------------------------
    def _usado(self, agora) -> int:
        while self._gastos and (agora - self._gastos[0][0]).total_seconds() >= JANELA_S:
            self._gastos.popleft()
        return sum(n for _, n in self._gastos)

    def _limpar_cache(self, agora) -> None:
        for chave in [c for c, (quando, _) in self._cache.items()
                      if (agora - quando).total_seconds() >= VALIDADE_CACHE_S]:
            del self._cache[chave]

    def _pendente(self, chave):
        for p in self._espera:
            if p.chave == chave:
                return p
        return self._em_curso.get(chave)

    # -- laço principal -------------------------------------------------------------
    def pedir(self, evento_id, pergunta_id, dado, alto_impacto) -> bool:
        """False: fila cheia ou orçamento da hora acabado (vale a regra fixa)."""
        chave = chave_do_pedido(pergunta_id, dado, alto_impacto)
        with self._trava:
            agora = self._relogio()
            self._limpar_cache(agora)
            if chave in self._cache:
                resposta = dataclasses.replace(self._cache[chave][1], origem="cache")
                self._prontas.append((evento_id, pergunta_id, resposta))
                return True
            pendente = self._pendente(chave)
            if pendente is not None:
                pendente.eventos.append(evento_id)
                return True
            if len(self._espera) >= self._tamanho:
                return False
            reservado = sum(p.leituras for p in self._espera)
            if self._usado(agora) + reservado + (2 if alto_impacto else 1) > self._orcamento:
                return False
            self._espera.append(Pedido(chave, pergunta_id, dado, bool(alto_impacto), [evento_id]))
            return True

    def prontas(self) -> list:
        with self._trava:
            saida, self._prontas = self._prontas, []
            return saida

    # -- thread de trabalho ---------------------------------------------------------
    def proxima(self):
        with self._trava:
            if not self._espera:
                return None
            pedido = self._espera.popleft()
            self._em_curso[pedido.chave] = pedido
            return pedido

    def gastar(self, leituras: int) -> None:
        with self._trava:
            self._gastos.append((self._relogio(), int(leituras)))

    def entregar(self, pedido, resposta) -> None:
        with self._trava:
            self._em_curso.pop(pedido.chave, None)
            if resposta is not None:
                self._cache[pedido.chave] = (self._relogio(), resposta)
                self._cache.move_to_end(pedido.chave)
                while len(self._cache) > CACHE_MAX:
                    self._cache.popitem(last=False)
            for evento_id in pedido.eventos:
                self._prontas.append((evento_id, pedido.pergunta_id, resposta))

    def tamanho(self) -> int:
        with self._trava:
            return len(self._espera)

    def usado_na_hora(self) -> int:
        with self._trava:
            return self._usado(self._relogio())


def atender(fila: Fila, cerebro) -> bool:
    """Atende um pedido. False se não havia pedido."""
    pedido = fila.proxima()
    if pedido is None:
        return False
    fila.gastar(pedido.leituras)
    resposta = None
    try:
        resposta = cerebro.perguntar(pedido.pergunta_id, pedido.dado, alto_impacto=pedido.alto_impacto)
    finally:
        fila.entregar(pedido, resposta)
    return True
