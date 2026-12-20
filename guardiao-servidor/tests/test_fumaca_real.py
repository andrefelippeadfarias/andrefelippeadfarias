"""Fumaça contra o sistema de verdade: caminho fixo que é link não pode mais passar despercebido."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from guardiao import config, fotografia, principal
from guardiao.coletores import maquina

RAIZ = Path(__file__).resolve().parent.parent
TIPOS = ("maquina", "montagem", "disco", "sysctl", "processo")


@unittest.skipUnless(sys.platform.startswith("linux") and os.path.exists("/proc/1/mounts"),
                     "só em Linux com /proc/1/mounts")
class TestFumacaReal(unittest.TestCase):
    REAL = True  # só leitura: lê /proc e /etc e roda comandos de leitura da tabela LEITURAS; não cria processo próprio, não manda sinal, não altera nada

    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="guardiao-fumaca-")
        dados = json.loads((RAIZ / "config.exemplo.json").read_text(encoding="utf-8"))
        dados["dados"]["pasta"] = self.pasta
        self.amb = principal.ambiente_real(config.validar(dados))

    def tearDown(self):
        shutil.rmtree(self.pasta, ignore_errors=True)

    def test_coleta_basica_sem_erro(self):
        fatos, erros = fotografia.coletar(self.amb, TIPOS, {}, self.amb.relogio())
        for tipo in TIPOS:
            self.assertNotIn(tipo, erros)
        self.assertEqual(len(fatos.get("maquina", [])), 1)
        dados = fatos["maquina"][0].dados
        self.assertTrue(dados["distro_id"])
        self.assertTrue(dados["kernel"])
        for tipo in ("montagem", "sysctl", "processo"):
            self.assertGreaterEqual(len(fatos.get(tipo, [])), 1, tipo)
        self.assertIn(os.getpid(), [f.dados["pid"] for f in fatos["processo"]])

    def test_origens_legiveis(self):
        leitor = self.amb.leitor
        grupos = ([(c, True) for c in maquina.ORIGENS_OS_RELEASE[0:1]], list(maquina.ORIGENS_MONTAGENS))
        for grupo in grupos:
            lidas = []
            for caminho, seguir in grupo:
                try:
                    leitor.ler_texto(caminho, 2 * 1024 * 1024, seguir_link=seguir)
                except OSError:
                    continue
                lidas.append(caminho)
            self.assertTrue(lidas, grupo)


if __name__ == "__main__":
    unittest.main()
