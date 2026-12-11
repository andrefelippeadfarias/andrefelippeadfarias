"""Séries por minuto das últimas 24 horas, para os gráficos do painel (docs/painel.md, seção 4).

O vigia soma contagens a cada ciclo (`somar`) e exporta no instantâneo (`exportar`). Módulo puro:
o instante chega por parâmetro. Relógio que volta para trás não quebra nada: a soma cai no minuto
informado e a exportação mostra só até o minuto corrente.
"""

from __future__ import annotations

from guardiao import tempo
from guardiao.painel import contrato

VERSAO = 1
_PASSO = contrato.PASSO_SERIE_S
_JANELA = contrato.MAX_PONTOS_SERIE


def _minuto(agora) -> int | None:
    """Número do minuto desde 1970, ou None se o instante não serve."""
    try:
        return tempo.epoch(agora) // _PASSO
    except (TypeError, ValueError, OverflowError):
        return None


def _inteiro(valor) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


class Series:
    """Contagens por minuto de cada série de `contrato.SERIES`, guardadas por até 24 horas."""

    def __init__(self):
        self._dados: dict = {nome: {} for nome in contrato.SERIES}

    def _podar(self, minuto: int) -> None:
        """Esquece o que saiu da janela, para trás e para a frente (relógio que andou e voltou)."""
        for pontos in self._dados.values():
            for m in [m for m in pontos if not minuto - _JANELA < m < minuto + _JANELA]:
                del pontos[m]

    def somar(self, nome: str, quantidade: int, agora) -> None:
        """Soma `quantidade` no minuto de `agora`. Nome fora do contrato ou quantidade negativa: ignora."""
        if nome not in self._dados or not _inteiro(quantidade) or quantidade < 0:
            return
        minuto = _minuto(agora)
        if minuto is None:
            return
        self._podar(minuto)
        if quantidade:
            pontos = self._dados[nome]
            pontos[minuto] = pontos.get(minuto, 0) + quantidade

    def exportar(self, agora) -> dict:
        """O trecho `series` do instantâneo: todas as séries, do mesmo tamanho, até o minuto corrente."""
        fim = _minuto(agora)
        if fim is None:
            raise ValueError("instante inválido para exportar as séries")
        inicio_janela = fim - _JANELA + 1
        usados = [m for pontos in self._dados.values() for m in pontos if inicio_janela <= m <= fim]
        inicio = min(usados) if usados else fim
        dados = {nome: [self._dados[nome].get(m, 0) for m in range(inicio, fim + 1)] for nome in contrato.SERIES}
        return {"passo_s": _PASSO, "fim": tempo.iso(tempo.de_epoch(fim * _PASSO)), "dados": dados}

    def para_dict(self) -> dict:
        """Forma simples (JSON) para sobreviver à recarga do config."""
        return {"versao": VERSAO,
                "dados": {nome: {str(m): q for m, q in sorted(pontos.items())} for nome, pontos in self._dados.items()}}

    @classmethod
    def de_dict(cls, d, agora) -> Series:
        """Séries de `para_dict`. Dado estragado vira séries vazias; o que saiu da janela é esquecido."""
        series = cls()
        minuto = _minuto(agora)
        try:
            if minuto is None or not isinstance(d, dict) or d.get("versao") != VERSAO \
                    or not isinstance(d.get("dados"), dict):
                return series
            for nome, pontos in d["dados"].items():
                if nome not in series._dados or not isinstance(pontos, dict):
                    return cls()
                for m, q in pontos.items():
                    if not isinstance(m, str) or not m.isdigit() or len(m) > 12 or not _inteiro(q) or q < 0:
                        return cls()
                    series._dados[nome][int(m)] = q
        except (TypeError, ValueError, AttributeError):
            return cls()
        series._podar(minuto)
        return series


__all__ = ["Series"]
