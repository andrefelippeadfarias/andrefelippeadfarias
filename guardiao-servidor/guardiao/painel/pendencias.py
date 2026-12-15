"""A pendência de confirmação: um pedido do painel que só vale depois do código do dono.

Uma pendência por vez, só em memória (docs/painel.md, seção 5). O código de 6 dígitos é
sorteado por quem chama (o sorteio chega por parâmetro) e nunca sai daqui, a não ser no
retorno de `criar`, que o laço manda só pelo Telegram. Não aparece em repr, no instantâneo
nem em exceção. Módulo puro: o instante também chega por parâmetro.
"""

from __future__ import annotations

import hmac
from datetime import timedelta

from guardiao import tempo
from guardiao.painel import contrato

ESTADO_VENCIDA = "vencida"
ESTADO_CANCELADA_POR_ERROS = "cancelada_por_erros"
SEM_PENDENCIA = "sem_pendencia"
CODIGO_ERRADO = "codigo_errado"


def _codigo(sorteio) -> str:
    """Seis dígitos sorteados, com zeros à esquerda."""
    numero = sorteio.randrange(0, 10 ** 6)
    if isinstance(numero, bool) or not isinstance(numero, int) or not 0 <= numero < 10 ** 6:
        raise ValueError("sorteio fora da faixa")
    return f"{numero:06d}"


def _sem_codigo(pendencia: dict) -> dict:
    return {chave: valor for chave, valor in pendencia.items() if chave != "codigo"}


class Pendencias:
    """A pendência de confirmação em vigor e as que se encerraram sozinhas (venceram ou erraram o código)."""

    def __init__(self):
        self._aberta = None
        self._encerradas: list = []

    def __repr__(self) -> str:
        return f"Pendencias({'uma aberta' if self._aberta is not None else 'nenhuma aberta'})"

    __str__ = __repr__

    def _encerrar(self, estado: str) -> None:
        self._encerradas.append((dict(self._aberta["pedido"]), estado))
        self._aberta = None

    def _vigente(self, agora):
        if self._aberta is not None and agora >= self._aberta["expira_em"]:
            self._encerrar(ESTADO_VENCIDA)
        return self._aberta

    def aberta(self, agora):
        """A pendência em vigor (sem o código), ou None. A que venceu é encerrada aqui."""
        pendencia = self._vigente(agora)
        return _sem_codigo(pendencia) if pendencia is not None else None

    def criar(self, pedido: dict, linhas: list, agora, sorteio):
        """Guarda o pedido e devolve a pendência (com o código). Se já há uma aberta, devolve None."""
        if self._vigente(agora) is not None:
            return None
        self._aberta = {
            "pedido": {"id": pedido.get("id"), "comando": pedido.get("comando"),
                       "argumentos": dict(pedido.get("argumentos") or {})},
            "linhas": [str(linha) for linha in linhas],
            "codigo": _codigo(sorteio),
            "criada_em": agora,
            "expira_em": agora + timedelta(seconds=contrato.VALIDADE_CONFIRMACAO_S),
            "erros": 0,
        }
        return dict(self._aberta)

    def confirmar(self, codigo, agora) -> tuple:
        """(pedido, None) se o código confere; senão (None, motivo). O terceiro erro cancela."""
        pendencia = self._vigente(agora)
        if pendencia is None:
            return None, SEM_PENDENCIA
        certo = isinstance(codigo, str) and contrato.E_CODIGO.fullmatch(codigo) is not None \
            and hmac.compare_digest(codigo.encode("ascii"), pendencia["codigo"].encode("ascii"))
        if certo:
            self._aberta = None
            return dict(pendencia["pedido"]), None
        pendencia["erros"] += 1
        if pendencia["erros"] >= contrato.MAX_ERROS_DE_CODIGO:
            self._encerrar(ESTADO_CANCELADA_POR_ERROS)
            return None, ESTADO_CANCELADA_POR_ERROS
        return None, CODIGO_ERRADO

    def confirmar_sem_codigo(self, agora) -> tuple:
        """Para a linha de comando do root: (pedido, None) ou (None, 'sem_pendencia')."""
        pendencia = self._vigente(agora)
        if pendencia is None:
            return None, SEM_PENDENCIA
        self._aberta = None
        return dict(pendencia["pedido"]), None

    def cancelar(self, agora):
        """Cancela a pendência em vigor e devolve o pedido dela, ou None."""
        pendencia = self._vigente(agora)
        if pendencia is None:
            return None
        self._aberta = None
        return dict(pendencia["pedido"])

    def encerradas(self) -> list:
        """[(pedido, estado)] das que venceram ou foram canceladas por erros desde a última chamada."""
        saida, self._encerradas = self._encerradas, []
        return saida

    def para_instantaneo(self, agora) -> list:
        """A pendência em vigor no formato do contrato, sem o código."""
        pendencia = self._vigente(agora)
        if pendencia is None:
            return []
        return [{"tipo": str(pendencia["pedido"]["comando"]), "id_pedido": str(pendencia["pedido"]["id"]),
                 "criada_em": tempo.iso(pendencia["criada_em"]), "expira_em": tempo.iso(pendencia["expira_em"]),
                 "mudancas": list(pendencia["linhas"])}]


__all__ = ["Pendencias", "ESTADO_VENCIDA", "ESTADO_CANCELADA_POR_ERROS", "SEM_PENDENCIA", "CODIGO_ERRADO"]
