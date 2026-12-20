"""Ações de processo contra um processo filho inofensivo de verdade (/bin/sleep)."""

from __future__ import annotations

import os
import subprocess
import time
import unittest

from guardiao import modelos, principal, tempo
from guardiao.acoes import processos
from guardiao.sistema import Sistema, inicio_do_stat
from tests.base import Base


class TestProcessosReal(Base):
    REAL = True  # cria e sinaliza só o próprio filho /bin/sleep, sempre recolhido no fim
    CONFIG = {"administradores": {"ips": ["198.51.100.0/24"]}, "telegram": {"id_dono": 1}}

    def setUp(self):
        super().setUp()
        if not os.path.exists("/bin/sleep") or not os.path.exists("/proc/self/stat"):
            self.skipTest("sem /bin/sleep ou /proc")
        self.filho = subprocess.Popen(["/bin/sleep", "300"])
        self.addCleanup(self.recolher)
        with open(f"/proc/{self.filho.pid}/stat", encoding="utf-8") as f:
            self.inicio = inicio_do_stat(f.read())
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as f:
            self.boot = f.read().strip()
        self.amb = principal.ambiente_de_teste(self.cfg, Sistema(), self.transporte, self.relogio, self.dados,
                                               dormir=time.sleep)
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = tempo.iso(self.agora)
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")

    def recolher(self):
        if self.filho.poll() is None:
            self.filho.kill()
        self.filho.wait(timeout=10)

    def acao(self, tipo="congelar_processo", inicio=None):
        alvo = {"pid": self.filho.pid, "inicio": self.inicio if inicio is None else inicio, "boot_id": self.boot}
        parametros = {"duracao": "1h"} if tipo == "congelar_processo" else {}
        return modelos.nova_acao(tipo, alvo, parametros, "", "dono", tempo.iso(self.agora))

    def letra(self):
        with open(f"/proc/{self.filho.pid}/stat", encoding="utf-8") as f:
            return f.read().rsplit(")", 1)[1].split()[0]

    def test_congelar_e_descongelar(self):
        acao = self.acao()
        self.assertEqual(processos.congelar(self.amb, acao), "feito")
        self.assertEqual(self.letra(), "T")
        self.assertEqual(processos.descongelar(self.amb, acao), "desfeito")
        self.assertNotIn(self.letra(), ("T", "t"))

    def test_encerrar(self):
        self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "feito")
        self.assertEqual(self.filho.wait(timeout=10), -15)

    def test_inicio_errado_nada_enviado(self):
        self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo", inicio=self.inicio + 1)),
                         "divergente")
        self.assertEqual(processos.congelar(self.amb, self.acao(inicio=self.inicio + 1)), "divergente")
        self.assertIsNone(self.filho.poll())
        self.assertNotIn(self.letra(), ("T", "t"))


if __name__ == "__main__":
    unittest.main()
