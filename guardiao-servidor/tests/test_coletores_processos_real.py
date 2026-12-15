"""exe_confere contra processos de verdade: o texto de /proc/<pid>/exe é forjável, o inode não."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import unittest

from guardiao.coletores import processos
from guardiao.sistema import Leitor, Sistema


class TestExeConfereReal(unittest.TestCase):
    REAL = True  # cria só os próprios filhos (sleep e uma cópia dele), sempre recolhidos no fim

    def setUp(self):
        if not os.path.exists("/bin/sleep") or not os.path.exists("/proc/self/exe"):
            self.skipTest("sem /bin/sleep ou /proc")
        self.leitor = Leitor(Sistema())
        self.pasta = tempfile.mkdtemp(prefix="guardiao-exe-")
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def filho(self, argv):
        p = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def recolher():
            if p.poll() is None:
                p.kill()
            p.wait(timeout=10)
        self.addCleanup(recolher)
        return p

    def test_processo_comum_confere(self):
        p = self.filho(["/bin/sleep", "300"])
        for _ in range(50):  # espera o exec terminar
            if os.readlink(f"/proc/{p.pid}/exe").endswith("sleep"):
                break
            time.sleep(0.1)
        dados = processos._um_processo(self.leitor, p.pid, {})
        self.assertTrue(dados["exe"])
        self.assertTrue(dados["exe_confere"])

    def test_montagem_por_cima_do_caminho_nao_confere(self):
        if shutil.which("unshare") is None:
            self.skipTest("sem unshare")
        if subprocess.run(["unshare", "-m", "true"], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode != 0:
            self.skipTest("unshare -m não é permitido neste ambiente")
        falsa, alvo = os.path.join(self.pasta, "falsa"), os.path.join(self.pasta, "alvo")
        os.mkdir(falsa)
        os.mkdir(alvo)
        shutil.copy2("/bin/sleep", os.path.join(falsa, "sshd"))
        shutil.copy2("/bin/true", os.path.join(alvo, "sshd"))
        p = self.filho(["unshare", "-m", "sh", "-c", f"mount --bind {falsa} {alvo} && exec {alvo}/sshd 300"])
        visto = ""
        for _ in range(50):
            try:
                visto = os.readlink(f"/proc/{p.pid}/exe")
            except OSError:
                visto = ""
            if visto.endswith("/alvo/sshd"):
                break
            time.sleep(0.1)
        self.assertEqual(visto, os.path.join(alvo, "sshd"))
        self.assertTrue(os.path.isfile(visto))  # aqui fora o caminho existe (é a cópia de /bin/true)
        dados = processos._um_processo(self.leitor, p.pid, {})
        self.assertEqual(dados["exe"], os.path.join(alvo, "sshd"))
        self.assertFalse(dados["exe_confere"])


if __name__ == "__main__":
    unittest.main()
