"""Marca de motivo para falha causada pelo alvo da ação, não pelo mecanismo.

O disjuntor abre com duas falhas seguidas de ações que alteram o servidor. Só que o invasor
provoca "falhou" quando quer: arquivo com hard link, arquivo apagado logo depois de criado,
arquivo maior que o teto, processo que termina antes do sinal, sessão que fecha antes do
loginctl. Se isso contasse, duas provocações desligariam o guardião.

Regra: falha causada pelo ALVO (sumiu, mudou, não está na forma segura) continua registrada
como "falhou" no diário, mas com o motivo começando por `DO_ALVO`, e não conta para o disjuntor
(nem soma nem zera a contagem). Falha do MECANISMO (nft recusou, disco cheio, permissão negada,
exceção inesperada) vai sem a marca e conta como sempre.
"""

from __future__ import annotations

DO_ALVO = "alvo: "


def marcar(texto: str) -> str:
    """O motivo com a marca de falha causada pelo alvo."""
    return DO_ALVO + texto


def do_alvo(motivo) -> bool:
    """True se o motivo é texto e leva a marca de falha causada pelo alvo."""
    return isinstance(motivo, str) and motivo.startswith(DO_ALVO)


__all__ = ["DO_ALVO", "do_alvo", "marcar"]
