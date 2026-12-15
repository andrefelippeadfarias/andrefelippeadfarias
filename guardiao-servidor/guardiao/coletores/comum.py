"""Peças comuns de coletores e adaptadores: o acumulador `Coleta` e a leitura padrão de `Saida`.

Todo `coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None)` devolve uma `Coleta`.
Erro de um tipo nunca derruba os outros tipos nem os outros coletores.
"""
from __future__ import annotations

from guardiao import higiene, modelos, tempo


class Coleta:
    """Fatos e erros de UMA chamada de `coletar`.

    - `fatos`: lista de `Fato` válidos.
    - `erros`: {tipo: motivo curto}. Tipo com erro NÃO conta como coletado e perde os
      fatos que já tinha (lista de estado pela metade faria o vigia ver sumiços falsos).
    - `descartados`: {tipo: quantidade} de fatos recusados pelo contrato, um a um. O tipo
      continua coletado: uma linha malformada não pode cegar o tipo inteiro.
    - `coletados`: tipos pedidos que não deram erro (mesmo com zero fatos).
    """

    def __init__(self, tipos_do_modulo, pedidos, agora):
        self.agora = agora
        self.quando = tempo.iso(agora)
        self._tipos = tuple(tipos_do_modulo)
        self._pedidos = tuple(t for t in self._tipos if pedidos is None or t in pedidos)
        self._fatos: list = []
        self.erros: dict = {}
        self.descartados: dict = {}

    def quer(self, *tipos) -> bool:
        """Algum destes tipos foi pedido? Use para não rodar comando à toa."""
        return any(t in self._pedidos for t in tipos)

    def fato(self, tipo: str, chave: str, dados: dict, quando=None):
        """Acrescenta um fato. Fora do contrato: conta em `descartados` e devolve None."""
        if tipo not in self._tipos:
            raise ValueError(f"tipo {tipo!r} não está em TIPOS deste módulo")
        try:
            fato = modelos.novo_fato(tipo, chave, dados, quando or self.quando)
        except modelos.ContratoInvalido:
            self.descartados[tipo] = self.descartados.get(tipo, 0) + 1
            return None
        self._fatos.append(fato)
        return fato

    def erro(self, tipo: str, motivo: str) -> None:
        """Marca o tipo como não coletado. Vale o primeiro motivo. Nunca ponha texto hostil no motivo."""
        if tipo not in self._tipos:
            raise ValueError(f"tipo {tipo!r} não está em TIPOS deste módulo")
        self.erros.setdefault(tipo, higiene.limpar(str(motivo), 200))

    def erro_em(self, tipos, motivo: str) -> None:
        for tipo in tipos:
            self.erro(tipo, motivo)

    @property
    def fatos(self) -> list:
        return [f for f in self._fatos if f.tipo not in self.erros]

    @property
    def coletados(self) -> tuple:
        return tuple(t for t in self._pedidos if t not in self.erros)


def motivo(saida) -> str:
    """Por que a `Saida` não serve, em texto curto e seguro; "" se serve.

    Ordem fixa: ausente, esgotou, truncada, código recusado. O texto nunca repete a
    saída do comando (que pode trazer texto do invasor).
    """
    if saida.ausente:
        return "ferramenta ausente"
    if saida.esgotou:
        return "tempo esgotado"
    if saida.truncada:
        return "saída truncada"
    if not saida.ok:
        return f"código de saída {saida.codigo}"
    return ""
