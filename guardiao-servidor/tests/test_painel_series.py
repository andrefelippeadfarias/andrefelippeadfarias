"""Testes de guardiao/painel/series.py: contagens por minuto das últimas 24 horas."""

from __future__ import annotations

import copy
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from guardiao.painel import contrato
from guardiao.painel.series import Series

EXEMPLO = json.loads((Path(__file__).resolve().parent / "amostras" / "painel" / "instantaneo.exemplo.json")
                     .read_text(encoding="utf-8"))
T0 = datetime(2026, 12, 11, 12, 0, 30, tzinfo=timezone.utc)


def confere(caso, trecho) -> None:
    inst = copy.deepcopy(EXEMPLO)
    inst["series"] = trecho
    caso.assertEqual(contrato.conferir_instantaneo(inst), [])


class TestSeries(unittest.TestCase):
    def test_vazia_tem_um_zero_em_cada_serie(self):
        trecho = Series().exportar(T0)
        self.assertEqual(trecho["passo_s"], 60)
        self.assertEqual(trecho["fim"], "2026-12-11T12:00:00Z")
        self.assertEqual(set(trecho["dados"]), set(contrato.SERIES))
        self.assertTrue(all(v == [0] for v in trecho["dados"].values()))
        confere(self, trecho)

    def test_soma_e_minutos_vazios(self):
        s = Series()
        s.somar("ssh_falhas", 3, T0 - timedelta(minutes=3))
        s.somar("ssh_falhas", 2, T0 - timedelta(minutes=3, seconds=20))
        s.somar("acoes", 1, T0)
        s.somar("inventada", 5, T0)
        s.somar("acoes", -4, T0)
        s.somar("acoes", True, T0)
        s.somar("acoes", 0, T0)
        s.somar("acoes", 1, "não é instante")
        trecho = s.exportar(T0)
        self.assertEqual(trecho["dados"]["ssh_falhas"], [5, 0, 0, 0])
        self.assertEqual(trecho["dados"]["acoes"], [0, 0, 0, 1])
        self.assertEqual(trecho["dados"]["web_erros"], [0, 0, 0, 0])
        confere(self, trecho)

    def test_teto_de_24_horas(self):
        s = Series()
        for minuto in sorted(list(range(0, 2000, 7)) + [1439, 1440], reverse=True):
            s.somar("eventos", 1, T0 - timedelta(minutes=minuto))
        trecho = s.exportar(T0)
        self.assertTrue(all(len(v) == contrato.MAX_PONTOS_SERIE for v in trecho["dados"].values()))
        self.assertEqual(sum(trecho["dados"]["eventos"]), len(range(0, 1440, 7)) + 1)
        confere(self, trecho)
        # um dia depois, o que era velho sumiu
        depois = s.exportar(T0 + timedelta(days=2))
        self.assertTrue(all(v == [0] for v in depois["dados"].values()))

    def test_ida_e_volta(self):
        s = Series()
        s.somar("bloqueios", 2, T0 - timedelta(minutes=10))
        s.somar("perguntas_cerebro", 1, T0)
        d = json.loads(json.dumps(s.para_dict()))
        r = Series.de_dict(d, T0)
        self.assertEqual(r.exportar(T0), s.exportar(T0))
        # na volta, o que saiu da janela é esquecido
        tarde = Series.de_dict(d, T0 + timedelta(hours=30))
        self.assertTrue(all(v == [0] for v in tarde.exportar(T0 + timedelta(hours=30))["dados"].values()))

    def test_relogio_para_tras(self):
        s = Series()
        s.somar("eventos", 4, T0)
        antes = T0 - timedelta(minutes=5)
        s.somar("eventos", 1, antes)
        trecho = s.exportar(antes)
        self.assertEqual(trecho["dados"]["eventos"], [1])
        self.assertEqual(trecho["fim"], "2026-12-11T11:55:00Z")
        confere(self, trecho)
        self.assertEqual(s.exportar(T0)["dados"]["eventos"], [1, 0, 0, 0, 0, 4])
        # volta enorme: o que ficou "no futuro" é esquecido na próxima soma
        s.somar("eventos", 1, T0 - timedelta(days=3))
        self.assertEqual(s.exportar(T0)["dados"]["eventos"], [0])
        with self.assertRaises(ValueError):
            s.exportar("lixo")

    def test_dado_estragado_vira_vazio(self):
        bons = Series()
        bons.somar("eventos", 1, T0)
        bom = bons.para_dict()
        ruins = [None, [], {"versao": 2, "dados": {}}, {"versao": 1}, {"versao": 1, "dados": []},
                 {"versao": 1, "dados": {"inventada": {}}}, {"versao": 1, "dados": {"eventos": []}},
                 {"versao": 1, "dados": {"eventos": {"abc": 1}}}, {"versao": 1, "dados": {"eventos": {"1": -1}}},
                 {"versao": 1, "dados": {"eventos": {"1": True}}}, {"versao": 1, "dados": {"eventos": {"1": 1.5}}},
                 {"versao": 1, "dados": {"eventos": {"9" * 20: 1}}}]
        for d in ruins:
            with self.subTest(d=d):
                self.assertTrue(all(v == [0] for v in Series.de_dict(d, T0).exportar(T0)["dados"].values()))
        self.assertTrue(all(v == [0] for v in Series.de_dict(bom, "lixo").exportar(T0)["dados"].values()))


if __name__ == "__main__":
    unittest.main()
