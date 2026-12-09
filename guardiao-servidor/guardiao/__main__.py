"""Entrada de `python3 -m guardiao`: só repassa os argumentos à linha de comando."""

from __future__ import annotations

import sys

from guardiao.cli import principal, sair_limpo_com_sinais

if __name__ == "__main__":  # importar o módulo (o teste de arquitetura importa todos) não roda nada
    sair_limpo_com_sinais()
    sys.exit(principal(sys.argv[1:]))
