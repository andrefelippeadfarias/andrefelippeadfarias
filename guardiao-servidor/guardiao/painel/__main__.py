"""Entrada do painel: python3 -m guardiao.painel."""

from __future__ import annotations

import sys

from guardiao.painel.servidor import principal

if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
