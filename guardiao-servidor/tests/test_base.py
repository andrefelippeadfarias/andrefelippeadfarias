"""Prova a trava e os ajudantes de `tests.base.Base`."""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import unittest
import urllib.request
from datetime import timedelta
from pathlib import Path

from guardiao import modelos
from guardiao.sistema import Efeitos, permitidos_por_modo
from tests import base
from tests.base import Base


class TestTrava(Base):
    def afirmar_barrado(self, funcao, nome):
        with self.assertRaises(AssertionError) as ctx:
            funcao()
        self.assertIn(nome, str(ctx.exception))
        self.assertIn("TRAVA", str(ctx.exception))

    def test_popen(self):
        self.afirmar_barrado(lambda: subprocess.Popen(["/bin/true"]), "subprocess.Popen")

    def test_run_passa_pelo_popen(self):
        self.afirmar_barrado(lambda: subprocess.run(["/bin/true"]), "subprocess.Popen")

    def test_kill(self):
        self.afirmar_barrado(lambda: os.kill(os.getpid(), 0), "os.kill")

    @unittest.skipUnless(hasattr(os, "pidfd_open"), "sem pidfd")
    def test_pidfd_open(self):
        self.afirmar_barrado(lambda: os.pidfd_open(os.getpid()), "os.pidfd_open")

    @unittest.skipUnless(hasattr(signal, "pidfd_send_signal"), "sem pidfd")
    def test_pidfd_send_signal(self):
        self.afirmar_barrado(lambda: signal.pidfd_send_signal(0, 0), "signal.pidfd_send_signal")

    def test_socket_connect(self):
        def conectar():
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.connect(("127.0.0.1", 9))
            finally:
                s.close()
        self.afirmar_barrado(conectar, "socket.socket.connect")

    def test_urlopen(self):
        self.afirmar_barrado(lambda: urllib.request.urlopen("http://127.0.0.1:9/"), "urllib.request.urlopen")

    def test_trava_ligada_durante_o_teste(self):
        # Os remendos foram iniciados neste setUp; o cleanup os desfaz (provado em TestTravaSeDesfaz).
        self.assertTrue(hasattr(subprocess.Popen, "side_effect"))


class TestTravaSeDesfaz(unittest.TestCase):
    def test_cleanup_restaura_os_originais(self):
        originais = {d: getattr(a, n) for a, n, d in base.TRAVADOS if hasattr(a, n)}
        caso = Base("run")
        base.ligar_trava(caso)
        self.assertIsNot(subprocess.Popen, originais["subprocess.Popen"])
        caso.doCleanups()
        for alvo, nome, descricao in base.TRAVADOS:
            if hasattr(alvo, nome):
                self.assertIs(getattr(alvo, nome), originais[descricao], descricao)


class TestReal(Base):
    REAL = True

    def test_classe_real_fica_livre(self):
        self.assertFalse(hasattr(subprocess.Popen, "side_effect"))
        self.assertFalse(hasattr(os.kill, "side_effect"))
        os.kill(os.getpid(), 0)  # sinal 0 só confere: inofensivo


class TestAjudantes(Base):
    def test_pastas_temporarias(self):
        self.assertTrue(Path(self.raiz).is_dir())
        self.assertTrue(Path(self.dados).is_dir())
        self.assertNotEqual(self.raiz, self.dados)
        self.assertEqual(self.cfg["dados"]["pasta"], self.dados)
        self.assertEqual(self.amb.raiz, self.raiz)

    def test_relogio_avanca(self):
        inicio = self.relogio()
        self.assertEqual(inicio, base.INICIO)
        self.avancar(90)
        self.assertEqual(self.amb.agora() - inicio, timedelta(seconds=90))
        with self.assertRaises(ValueError):
            self.avancar(-1)

    def test_aleatorio_com_semente(self):
        import random
        self.assertEqual(self.aleatorio.random(), random.Random(base.SEMENTE).random())

    def test_config_minima_e_extras(self):
        self.assertEqual(self.cfg["modo_inicial"], "observar")
        cfg = self.montar_config({"telegram": {"id_dono": 42}, "fuso_utc": 0})
        self.assertEqual(cfg["telegram"]["id_dono"], 42)
        self.assertEqual(cfg["fuso_utc"], 0)
        self.assertEqual(cfg["dados"]["pasta"], self.dados)

    def test_diario(self):
        self.assertEqual(self.diario(), [])
        self.amb.diario.registrar("faria", motivo="teste")
        self.assertEqual([r["registro"] for r in self.diario()], ["faria"])

    def test_zero_efeitos(self):
        self.afirmar_zero_efeitos()
        self.sim.processo(4242, inicio=7)
        Efeitos(self.sim, permitidos_por_modo("proteger")).sinalizar(4242, 7, "sinal_parar", self.sim.boot_id)
        with self.assertRaises(AssertionError):
            self.afirmar_zero_efeitos()

    def test_fato_padrao_e_sobrescrito(self):
        f = self.fato("maquina")
        modelos.validar_fato(f)
        self.assertEqual(f.quando, "2026-12-09T12:00:00Z")
        g = self.fato("maquina", hostname="servidor-1")
        self.assertEqual(g.dados["hostname"], "servidor-1")

    def test_fato_campo_desconhecido(self):
        with self.assertRaises(KeyError):
            self.fato("maquina", inventado=1)

    def test_fato_invalido(self):
        with self.assertRaises(modelos.ContratoInvalido):
            self.fato("maquina", hostname=12)

    def test_fato_com_chave(self):
        item = next(t for t in modelos.catalogo("fatos")["tipos"] if not t["unico"] and not t.get("chaves_fechadas"))
        self.assertEqual(self.fato(item["tipo"], chave_="outra").chave, "outra")

    def test_fato_de_todo_tipo(self):
        for t in modelos.catalogo("fatos")["tipos"]:
            with self.subTest(t["tipo"]):
                modelos.validar_fato(self.fato(t["tipo"]))

    def test_fotografia(self):
        foto = self.fotografia(self.fato("maquina"), erros={"processo": "sem /proc"})
        self.assertTrue(foto.coletado("maquina"))
        self.assertFalse(foto.coletado("processo"))
        self.assertEqual(foto.erros["processo"], "sem /proc")
        self.assertEqual(foto.quando, "2026-12-09T12:00:00Z")
        self.assertEqual(len(self.fotografia().fatos), 0)

    def test_amostra(self):
        self.assertTrue(self.amostra("reais/INDICE.md").startswith(b"#"))
        with self.assertRaises(ValueError):
            self.amostra("../base.py")


class TestValorPadrao(unittest.TestCase):
    def test_tipos(self):
        self.assertEqual(base.valor_padrao({"tipo": "lista_int", "minimo": 2}), [2])
        self.assertEqual(base.valor_padrao({"tipo": "float"}), 1.5)
        self.assertEqual(base.valor_padrao({"tipo": "dict"}), {})
        self.assertEqual(base.valor_padrao({"tipo": "str", "valores": ["a", "b"]}), "a")


if __name__ == "__main__":
    unittest.main()
