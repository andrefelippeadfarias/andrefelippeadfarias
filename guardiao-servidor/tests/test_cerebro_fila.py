"""Testes de guardiao/cerebro/fila.py."""
from __future__ import annotations

import threading
import unittest

from guardiao import modelos
from guardiao.cerebro import fila as F
from tests.base import Base


class CerebroFalso:
    def __init__(self, letra="A", falha=False):
        self.letra = letra
        self.falha = falha
        self.chamadas = []
        self.trava = threading.Lock()

    def perguntar(self, pergunta_id, dado="", alto_impacto=False, avaliando=False):
        with self.trava:
            self.chamadas.append((pergunta_id, alto_impacto))
        if self.falha:
            raise RuntimeError("falhou")
        if self.letra is None:
            return None
        leituras = (self.letra, self.letra) if alto_impacto else (self.letra,)
        return modelos.Resposta(pergunta_id, self.letra, leituras, "m", "modelo", 5)


class TestFila(Base):
    CONFIG = {"ollama": {"fila": 3, "orcamento_hora": 5}}

    def setUp(self):
        super().setUp()
        self.f = F.Fila(self.cfg, self.relogio)
        self.c = CerebroFalso()

    def test_pedir_atender_prontas(self):
        self.assertTrue(self.f.pedir("e1", "P-01", "ls", False))
        self.assertEqual(self.f.tamanho(), 1)
        self.assertTrue(F.atender(self.f, self.c))
        self.assertFalse(F.atender(self.f, self.c))
        prontas = self.f.prontas()
        self.assertEqual([(e, p, r.letra, r.origem) for e, p, r in prontas], [("e1", "P-01", "A", "modelo")])
        self.assertEqual(self.f.prontas(), [])

    def test_fila_cheia(self):
        for i in range(3):
            self.assertTrue(self.f.pedir(f"e{i}", "P-01", f"d{i}", False))
        self.assertFalse(self.f.pedir("e9", "P-01", "d9", False))

    def test_igual_na_fila_junta_evento(self):
        self.f.pedir("e1", "P-01", "ls", True)
        self.assertTrue(self.f.pedir("e2", "P-01", "ls", True))
        self.assertEqual(self.f.tamanho(), 1)
        p = self.f.proxima()
        self.assertTrue(self.f.pedir("e3", "P-01", "ls", True))  # em curso também junta
        self.f.entregar(p, None)
        self.assertEqual([e for e, _, r in self.f.prontas()], ["e1", "e2", "e3"])

    def test_cache_por_24h(self):
        self.f.pedir("e1", "P-01", "ls", False)
        F.atender(self.f, self.c)
        self.f.prontas()
        self.avancar(3600 * 23)
        self.assertTrue(self.f.pedir("e2", "P-01", "ls", False))
        (ev, pid, r), = self.f.prontas()
        self.assertEqual((ev, r.origem, r.letra), ("e2", "cache", "A"))
        self.assertEqual(self.f.tamanho(), 0)
        self.avancar(3601)
        self.f.pedir("e3", "P-01", "ls", False)
        self.assertEqual(self.f.tamanho(), 1)
        # outro alto_impacto é outro pedido
        self.f.pedir("e4", "P-01", "ls", True)
        self.assertEqual(self.f.tamanho(), 2)

    def test_resposta_none_nao_vai_ao_cache(self):
        self.c.letra = None
        self.f.pedir("e1", "P-01", "ls", False)
        F.atender(self.f, self.c)
        self.assertEqual(self.f.prontas(), [("e1", "P-01", None)])
        self.f.pedir("e2", "P-01", "ls", False)
        self.assertEqual(self.f.tamanho(), 1)

    def test_cerebro_que_levanta_ainda_entrega(self):
        self.c.falha = True
        self.f.pedir("e1", "P-01", "ls", False)
        with self.assertRaises(RuntimeError):
            F.atender(self.f, self.c)
        self.assertEqual(self.f.prontas(), [("e1", "P-01", None)])

    def test_orcamento_janela_deslizante(self):
        self.f.pedir("a", "P-01", "1", True)
        self.f.pedir("b", "P-01", "2", True)
        self.assertFalse(self.f.pedir("c", "P-01", "3", True))  # 4 reservadas + 2 > 5
        self.assertTrue(self.f.pedir("c", "P-01", "3", False))
        while F.atender(self.f, self.c):
            pass
        self.assertEqual(self.f.usado_na_hora(), 5)
        self.assertFalse(self.f.pedir("d", "P-01", "4", False))
        self.avancar(3599)
        self.assertFalse(self.f.pedir("d", "P-01", "4", False))
        self.avancar(1)
        self.assertTrue(self.f.pedir("d", "P-01", "4", False))
        self.assertEqual(self.f.usado_na_hora(), 0)

    def test_cache_limitado_e_sem_dado(self):
        f = F.Fila(self.montar_config({"ollama": {"fila": 50, "orcamento_hora": 240}}), self.relogio)
        for i in range(F.CACHE_MAX + 20):
            self.assertTrue(f.pedir(f"e{i}", "P-01", f"dado-hostil-{i}", False))
            F.atender(f, self.c)
            self.avancar(20)
        self.assertEqual(len(f._cache), F.CACHE_MAX)
        self.assertNotIn("dado-hostil", repr(f._cache))
        self.assertNotIn("dado-hostil", repr(F.Pedido("k" * 64, "P-01", "dado-hostil", False, [])))

    def test_duas_threads(self):
        f = F.Fila(self.montar_config({"ollama": {"fila": 50, "orcamento_hora": 240}}), self.relogio)
        pare = threading.Event()

        def trabalhador():
            while not pare.is_set():
                if not F.atender(f, self.c):
                    pare.wait(0.0005)

        t = threading.Thread(target=trabalhador)
        t.start()
        recebidas, aceitos = [], 0
        try:
            for i in range(300):
                while not f.pedir(f"e{i}", "P-01", f"d{i % 120}", False):
                    recebidas += f.prontas()
                aceitos += 1
                recebidas += f.prontas()
            for _ in range(5000):
                if len(recebidas) >= aceitos:
                    break
                pare.wait(0.001)
                recebidas += f.prontas()
        finally:
            pare.set()
            t.join(5)
        recebidas += f.prontas()
        self.assertEqual(sorted(e for e, _, _ in recebidas), sorted(f"e{i}" for i in range(300)))
        self.assertTrue(all(r is not None for _, _, r in recebidas))
        self.assertLessEqual(len(self.c.chamadas), 300)


if __name__ == "__main__":
    unittest.main()
