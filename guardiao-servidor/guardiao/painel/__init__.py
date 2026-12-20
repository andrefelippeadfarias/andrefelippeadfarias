"""Painel do Guardião no navegador (docs/painel.md).

Dois lados que não se misturam:

- lado do vigia (root): `troca` e `instantaneo` publicam o que o painel mostra e leem a fila de
  pedidos dele, tratando cada pedido como vindo de um desconhecido;
- lado do painel (conta sem poderes): `servidor`, `api`, `autenticacao`, `vitais`, `conversa` e
  `formulario`. Só `servidor.py` importa rede, threads e relógio; os outros recebem tudo por parâmetro.

`contrato` vale para os dois lados.
"""

from __future__ import annotations
