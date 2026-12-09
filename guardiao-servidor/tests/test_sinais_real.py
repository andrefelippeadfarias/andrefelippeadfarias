"""SIGTERM e SIGHUP fora do vigia: o comando do sistema que estava rodando não pode ficar órfão.

Os testes criam um processo auxiliar Python (filho do teste) que roda, pelo `Sistema` de
verdade, um `/bin/sh` que vira `/bin/sleep 60` (neto do teste). Só esses dois recebem sinal,
e os dois são sempre recolhidos no fim.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from guardiao import cli

RAIZ = Path(__file__).resolve().parent.parent

AUXILIAR = '''\
import sys
sys.path.insert(0, {raiz!r})
from guardiao import cli
from guardiao.sistema import Comando, Sistema
if {limpo!r}:
    cli.sair_limpo_com_sinais()
lento = Comando("lento", ("/bin/sh",), ("-c", "echo $$ > {arquivo}; exec /bin/sleep 60"), tempo_s=120)
Sistema().executar(lento, {{}})
'''


def _vivo(pid: int) -> bool:
    """O processo existe e não é zumbi."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            texto = f.read()
    except OSError:
        return False
    return texto.rsplit(")", 1)[1].split()[0] != "Z"


def _esperar(condicao, prazo_s: float) -> bool:
    fim = time.monotonic() + prazo_s
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.05)
    return condicao()


class TestSinaisReal(unittest.TestCase):
    REAL = True  # cria e sinaliza só o próprio auxiliar e o sleep que ele abre, sempre recolhidos

    def setUp(self):
        if not os.path.exists("/bin/sh") or not os.path.exists("/bin/sleep") or not os.path.exists("/proc/self"):
            self.skipTest("sem /bin/sh, /bin/sleep ou /proc")
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.arquivo_pid = os.path.join(self.pasta.name, "pid")
        self.pid_sleep = None

    def _matar_sleep(self) -> None:
        pid = self.pid_sleep
        if pid is None or not _vivo(pid):
            return
        try:
            with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
                nome = f.read().split("(", 1)[1].rsplit(")", 1)[0]
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                linha = f.read()
        except OSError:
            return
        if nome == "sleep" and b"60" in linha:
            subprocess.run(["/bin/kill", "-9", str(pid)], check=False)
            _esperar(lambda: not _vivo(pid), 5)

    def lancar(self, limpo: bool) -> subprocess.Popen:
        auxiliar = os.path.join(self.pasta.name, "auxiliar.py")
        with open(auxiliar, "w", encoding="utf-8") as f:
            f.write(AUXILIAR.format(raiz=str(RAIZ), limpo=limpo, arquivo=self.arquivo_pid))
        processo = subprocess.Popen([sys.executable, "-B", auxiliar])
        self.addCleanup(self._matar_sleep)  # roda depois de recolher o auxiliar (ordem inversa)
        self.addCleanup(lambda: (processo.kill(), processo.wait()) if processo.poll() is None else None)

        def pid_escrito():
            try:
                return Path(self.arquivo_pid).read_text().strip().isdigit()
            except OSError:
                return False
        self.assertTrue(_esperar(pid_escrito, 10), "o auxiliar não abriu o comando lento")
        self.pid_sleep = int(Path(self.arquivo_pid).read_text())
        self.assertTrue(_esperar(lambda: self._e_sleep(), 5))
        return processo

    def _e_sleep(self) -> bool:
        try:
            with open(f"/proc/{self.pid_sleep}/stat", encoding="utf-8") as f:
                return "(sleep)" in f.read()
        except OSError:
            return False

    def test_sigterm_mata_o_grupo_do_comando(self):
        processo = self.lancar(limpo=True)
        self.assertTrue(os.path.exists(f"/proc/{self.pid_sleep}"))
        processo.terminate()
        self.assertEqual(processo.wait(timeout=10), 128 + signal.SIGTERM)
        self.assertTrue(_esperar(lambda: not _vivo(self.pid_sleep), 5), "o sleep ficou órfão")

    def test_sem_o_tratador_o_comando_fica_orfao(self):
        processo = self.lancar(limpo=False)
        processo.terminate()
        self.assertEqual(processo.wait(timeout=10), -signal.SIGTERM)
        time.sleep(0.3)
        self.assertTrue(_vivo(self.pid_sleep), "sem o tratador, o sleep continuaria vivo (o defeito antigo)")
        self._matar_sleep()
        self.assertFalse(_vivo(self.pid_sleep))


class TestSairLimpo(unittest.TestCase):
    def setUp(self):
        for sinal in (signal.SIGTERM, signal.SIGHUP):
            self.addCleanup(signal.signal, sinal, signal.getsignal(sinal))

    def test_respeita_sighup_ignorado(self):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        cli.sair_limpo_com_sinais()
        self.assertIs(signal.getsignal(signal.SIGHUP), signal.SIG_IGN)
        self.assertTrue(callable(signal.getsignal(signal.SIGTERM)))

    def test_troca_o_padrao(self):
        signal.signal(signal.SIGHUP, signal.SIG_DFL)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        cli.sair_limpo_com_sinais()
        tratador = signal.getsignal(signal.SIGHUP)
        self.assertTrue(callable(tratador))
        with self.assertRaises(SystemExit) as erro:
            tratador(signal.SIGHUP, None)
        self.assertEqual(erro.exception.code, 128 + signal.SIGHUP)


if __name__ == "__main__":
    unittest.main()
