"""Roda tests/dentro_da_rede_isolada.py com o nft de verdade, dentro de `unshare -n` (rede desta máquina intacta)."""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

PROJETO = Path(__file__).resolve().parent.parent
NFT, UNSHARE = "/usr/sbin/nft", "/usr/bin/unshare"


class TestFirewallReal(unittest.TestCase):
    REAL = True  # cria processo de verdade: unshare -n, um namespace de rede novo e vazio

    def setUp(self):
        if os.geteuid() != 0:
            self.skipTest("precisa de root")
        if not (os.path.exists(NFT) and os.path.exists(UNSHARE)):
            self.skipTest("falta nft ou unshare")
        try:
            prova = subprocess.run([UNSHARE, "-n", "true"], capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            self.skipTest("unshare -n não rodou")
        if prova.returncode != 0:
            self.skipTest("unshare -n não é permitido aqui")

    def test_nft_de_verdade_na_rede_isolada(self):
        ambiente = dict(os.environ, GUARDIAO_REDE_ISOLADA="1")
        r = subprocess.run([UNSHARE, "-n", sys.executable, "-B", "-m", "unittest", "-v", "tests.dentro_da_rede_isolada"],
                           cwd=PROJETO, env=ambiente, capture_output=True, text=True, timeout=120, check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("skipped", r.stderr)
