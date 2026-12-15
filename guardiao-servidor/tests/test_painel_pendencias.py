"""Testes de guardiao/painel/pendencias.py: uma pendência por vez, o código e o prazo."""

from __future__ import annotations

import random
import unittest
from datetime import datetime, timedelta, timezone

from guardiao.painel import contrato
from guardiao.painel.pendencias import Pendencias

INICIO = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
PEDIDO = {"id": "a" * 32, "comando": "parar", "argumentos": {}, "quando": "2026-12-11T12:00:00Z"}


class SorteioFixo:
    def __init__(self, numero):
        self.numero = numero

    def randrange(self, inicio, fim):
        return self.numero


class TestPendencias(unittest.TestCase):
    def setUp(self):
        self.p = Pendencias()

    def criar(self, numero=42, agora=INICIO, pedido=PEDIDO):
        return self.p.criar(pedido, ["parar o guardião"], agora, SorteioFixo(numero))

    def test_criar_e_uma_por_vez(self):
        pendencia = self.criar()
        self.assertEqual(pendencia["codigo"], "000042")
        self.assertEqual(pendencia["pedido"], {"id": "a" * 32, "comando": "parar", "argumentos": {}})
        self.assertEqual(pendencia["erros"], 0)
        self.assertEqual(pendencia["expira_em"] - pendencia["criada_em"],
                         timedelta(seconds=contrato.VALIDADE_CONFIRMACAO_S))
        self.assertIsNone(self.criar(7))
        aberta = self.p.aberta(INICIO)
        self.assertNotIn("codigo", aberta)
        self.assertEqual(aberta["linhas"], ["parar o guardião"])

    def test_sorteio_de_verdade_tem_seis_digitos(self):
        pendencia = self.p.criar(PEDIDO, [], INICIO, random.Random(1))
        self.assertRegex(pendencia["codigo"], r"^[0-9]{6}$")

    def test_sorteio_fora_da_faixa(self):
        with self.assertRaises(ValueError):
            self.criar(10 ** 6)
        self.assertIsNone(self.p.aberta(INICIO))

    def test_vencer(self):
        self.criar()
        self.assertIsNotNone(self.p.aberta(INICIO + timedelta(seconds=599)))
        self.assertIsNone(self.p.aberta(INICIO + timedelta(seconds=600)))
        self.assertEqual(self.p.encerradas(), [({"id": "a" * 32, "comando": "parar", "argumentos": {}}, "vencida")])
        self.assertEqual(self.p.encerradas(), [])
        self.assertEqual(self.p.confirmar("000042", INICIO + timedelta(seconds=601)), (None, "sem_pendencia"))
        self.assertIsNotNone(self.criar(1, INICIO + timedelta(seconds=601)))

    def test_confirmar_certo(self):
        self.criar(123456)
        pedido, motivo = self.p.confirmar("123456", INICIO)
        self.assertIsNone(motivo)
        self.assertEqual(pedido["comando"], "parar")
        self.assertIsNone(self.p.aberta(INICIO))
        self.assertEqual(self.p.confirmar("123456", INICIO), (None, "sem_pendencia"))

    def test_tres_erros_cancelam(self):
        self.criar(123456)
        self.assertEqual(self.p.confirmar("000000", INICIO), (None, "codigo_errado"))
        self.assertEqual(self.p.confirmar("12345", INICIO), (None, "codigo_errado"))  # forma errada também conta
        self.assertEqual(self.p.confirmar(None, INICIO), (None, "cancelada_por_erros"))
        self.assertIsNone(self.p.aberta(INICIO))
        self.assertEqual(self.p.encerradas()[0][1], "cancelada_por_erros")
        self.assertEqual(self.p.confirmar("123456", INICIO), (None, "sem_pendencia"))

    def test_codigo_fora_do_ascii_nao_quebra(self):
        self.criar(123456)
        self.assertEqual(self.p.confirmar("１２３４５６", INICIO), (None, "codigo_errado"))

    def test_confirmar_sem_codigo(self):
        self.assertEqual(self.p.confirmar_sem_codigo(INICIO), (None, "sem_pendencia"))
        self.criar()
        pedido, motivo = self.p.confirmar_sem_codigo(INICIO)
        self.assertIsNone(motivo)
        self.assertEqual(pedido["id"], "a" * 32)
        self.assertIsNone(self.p.aberta(INICIO))

    def test_cancelar(self):
        self.assertIsNone(self.p.cancelar(INICIO))
        self.criar()
        self.assertEqual(self.p.cancelar(INICIO)["comando"], "parar")
        self.assertIsNone(self.p.aberta(INICIO))
        self.assertEqual(self.p.encerradas(), [])  # cancelada pelo dono não volta como encerrada

    def test_para_instantaneo_sem_codigo(self):
        self.assertEqual(self.p.para_instantaneo(INICIO), [])
        self.criar(987654)
        lista = self.p.para_instantaneo(INICIO)
        self.assertEqual(lista, [{"tipo": "parar", "id_pedido": "a" * 32, "criada_em": "2026-12-11T12:00:00Z",
                                  "expira_em": "2026-12-11T12:10:00Z", "mudancas": ["parar o guardião"]}])
        self.assertNotIn("987654", repr(lista))
        self.assertNotIn("987654", repr(self.p))
        self.assertNotIn("987654", str(self.p))
        self.assertNotIn("codigo", repr(self.p))
        self.assertEqual(self.p.para_instantaneo(INICIO + timedelta(hours=1)), [])

    def test_repr_sem_pendencia(self):
        self.assertIn("nenhuma", repr(self.p))


if __name__ == "__main__":
    unittest.main()
