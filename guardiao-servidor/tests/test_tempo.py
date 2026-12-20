"""Tempo: instantes em UTC, durações de lista fixa, prazos e rajadas. Nenhum teste lê o relógio para decidir."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from guardiao import tempo

T0 = datetime(2026, 12, 9, 3, 0, 0, tzinfo=timezone.utc)


def mais(segundos: int) -> datetime:
    return T0 + timedelta(seconds=segundos)


class TestInstantes(unittest.TestCase):
    def test_iso_e_sempre_utc_com_z(self):
        self.assertEqual(tempo.iso(T0), "2026-12-09T03:00:00Z")
        brasilia = datetime(2026, 12, 9, 0, 0, 0, 999999, tzinfo=timezone(timedelta(hours=-3)))
        self.assertEqual(tempo.iso(brasilia), "2026-12-09T03:00:00Z")
        for ruim in (datetime(2026, 12, 9), "2026-12-09T03:00:00Z", None):
            with self.assertRaises(ValueError):
                tempo.iso(ruim)

    def test_agora_tem_fuso(self):
        self.assertIs(tempo.agora().tzinfo, timezone.utc)

    def test_valido_so_aceita_a_forma_canonica(self):
        self.assertTrue(tempo.valido("2026-12-09T03:00:00Z"))
        for ruim in ("2026-12-09T03:00:00", "2026-12-09T03:00:00+00:00", "2026-12-09 03:00:00Z", "2026-02-30T03:00:00Z",
                     "2026-12-09T25:00:00Z", "2026-12-09T03:00:00.5Z", "", None, 5, "2026-12-09T03:00:00Z\n"):
            self.assertFalse(tempo.valido(ruim), repr(ruim))

    def test_ler_aceita_fuso_e_fracao(self):
        self.assertEqual(tempo.ler("2026-12-09T03:00:00Z"), T0)
        self.assertEqual(tempo.ler("2026-12-09T00:00:00-03:00"), T0)
        self.assertEqual(tempo.ler(" 2026-12-09T03:00:00z "), T0)
        self.assertEqual(tempo.ler("2026-12-09T03:00:00.123456789Z"), T0.replace(microsecond=123456))
        self.assertEqual(tempo.ler("2026-12-09T03:00:00.5+00:00"), T0.replace(microsecond=500000))
        self.assertEqual(tempo.ler("2026-12-09T08:30:00.25+05:30"), T0.replace(microsecond=250000))

    def test_ler_recusa_sem_fuso_e_lixo(self):
        for ruim in ("2026-12-09T03:00:00", "2026-12-09", "ontem às três da tarde!", "", None, 5, "x" * 50,
                     "2026-13-40T03:00:00Z"):
            self.assertIsNone(tempo.ler(ruim), repr(ruim))

    def test_epoch_ida_e_volta(self):
        self.assertEqual(tempo.epoch(T0), 1796785200)
        self.assertEqual(tempo.epoch("2026-12-09T03:00:00Z"), 1796785200)
        self.assertEqual(tempo.de_epoch(1796785200), T0)
        self.assertEqual(tempo.iso(tempo.de_epoch(1796785200.9)), "2026-12-09T03:00:00Z")
        for ruim in (True, "1796785200", None, 1e30):
            with self.assertRaises(ValueError):
                tempo.de_epoch(ruim)
        for ruim in ("ontem", datetime(2026, 12, 9), None):
            with self.assertRaises(ValueError):
                tempo.epoch(ruim)

    def test_formatar_para_o_dono(self):
        self.assertEqual(tempo.formatar(T0), "09/12/2026 03:00")
        self.assertEqual(tempo.formatar("2026-12-09T03:00:00Z", -3), "09/12/2026 00:00")
        self.assertEqual(tempo.formatar(T0, -5), "08/12/2026 22:00")

    def test_idade(self):
        self.assertEqual(tempo.idade(T0, mais(90)), 90)
        self.assertEqual(tempo.idade("2026-12-09T03:00:00Z", "2026-12-10T05:00:00Z"), 26 * 3600)
        self.assertEqual(tempo.idade(mais(90), T0), 0)


class TestDuracoes(unittest.TestCase):
    def test_lista_fixa_crescente_ate_7_dias(self):
        valores = list(tempo.DURACOES.values())
        self.assertEqual(valores, sorted(valores))
        self.assertEqual(len(set(valores)), len(valores))
        self.assertEqual(tempo.DURACOES["1h"], 3600)
        self.assertEqual(tempo.DURACOES["24h"], 86400)
        self.assertEqual(max(valores), tempo.TETO_S)
        self.assertEqual(tempo.TETO_S, 7 * 86400)

    def test_segundos_e_validade(self):
        self.assertEqual(tempo.segundos("7d"), 604800)
        self.assertTrue(tempo.duracao_valida("1h"))
        for ruim in ("90min", "1 h", "1H", "", None, 3600, "8d", "1h; flush ruleset"):
            self.assertFalse(tempo.duracao_valida(ruim))
            with self.assertRaises(ValueError):
                tempo.segundos(ruim)

    def test_forma_do_nft_tem_o_mesmo_valor(self):
        unidades = {"s": 1, "m": 60, "h": 3600, "d": 86400}
        for nome, esperado in tempo.DURACOES.items():
            nft = tempo.para_nft(nome)
            self.assertRegex(nft, r"^[0-9]+[smhd]$")
            self.assertEqual(int(nft[:-1]) * unidades[nft[-1]], esperado, nome)
        self.assertEqual(tempo.para_nft("24h"), "1d")
        self.assertEqual(tempo.para_nft("1min"), "1m")
        with self.assertRaises(ValueError):
            tempo.para_nft("1m")

    def test_tempo_restante_na_forma_do_nft(self):
        self.assertEqual(tempo.nft_restante(3540), "3540s")
        self.assertEqual(tempo.nft_restante(tempo.TETO_S), "604800s")
        for ruim in (0, -1, tempo.TETO_S + 1, 1.5, True, "60", None):
            with self.assertRaises(ValueError):
                tempo.nft_restante(ruim)

    def test_expira_e_restante(self):
        self.assertEqual(tempo.expira(T0, 3600), mais(3600))
        self.assertEqual(tempo.restante(T0, 3600, mais(60)), 3540)
        self.assertEqual(tempo.restante("2026-12-09T03:00:00Z", 3600, "2026-12-09T03:59:59Z"), 1)
        self.assertEqual(tempo.restante(T0, 3600, mais(3600)), 0)
        self.assertEqual(tempo.restante(T0, 3600, mais(99999)), 0)
        self.assertEqual(tempo.restante(T0, 3600, mais(-60)), 3660)
        for ruim in (-1, 1.5, True, "3600"):
            with self.assertRaises(ValueError):
                tempo.expira(T0, ruim)


class TestRajadas(unittest.TestCase):
    def test_oito_falhas_em_dez_minutos(self):
        pontos = [mais(i * 60) for i in range(8)]
        rajadas = tempo.rajadas(pontos, 600, 8)
        self.assertEqual(rajadas, [tempo.Rajada(T0, mais(420), 8)])
        self.assertEqual(tempo.rajadas(pontos[:7], 600, 8), [])

    def test_espalhado_nao_e_rajada(self):
        pontos = [mais(i * 601) for i in range(20)]
        self.assertEqual(tempo.rajadas(pontos, 600, 2), [])

    def test_borda_da_janela_conta(self):
        self.assertEqual(len(tempo.rajadas([T0, mais(600)], 600, 2)), 1)
        self.assertEqual(tempo.rajadas([T0, mais(601)], 600, 2), [])

    def test_duas_rajadas_separadas(self):
        pontos = [mais(i) for i in range(5)] + [mais(5000 + i) for i in range(6)]
        rajadas = tempo.rajadas(pontos, 60, 5)
        self.assertEqual([(r.inicio, r.fim, r.quantidade) for r in rajadas],
                         [(T0, mais(4), 5), (mais(5000), mais(5005), 6)])

    def test_rajada_longa_vira_um_grupo_so(self):
        pontos = [mais(i * 30) for i in range(100)]
        rajadas = tempo.rajadas(pontos, 60, 3)
        self.assertEqual(len(rajadas), 1)
        self.assertEqual(rajadas[0].quantidade, 100)

    def test_aceita_texto_e_qualquer_ordem(self):
        textos = ["2026-12-09T03:00:20Z", "2026-12-09T03:00:00Z", "2026-12-09T03:00:10Z"]
        self.assertEqual(tempo.rajadas(textos, 60, 3), [tempo.Rajada(T0, mais(20), 3)])
        self.assertEqual(tempo.rajadas(iter(textos), 60, 3)[0].quantidade, 3)
        self.assertEqual(tempo.rajadas([], 60, 1), [])
        self.assertEqual(tempo.rajadas([T0], 60, 1), [tempo.Rajada(T0, T0, 1)])

    def test_parametros_invalidos(self):
        for janela, minimo in ((0, 1), (-5, 1), (60, 0), (True, 1), (60, True), (1.5, 2), (60, "3")):
            with self.assertRaises(ValueError):
                tempo.rajadas([T0], janela, minimo)
        with self.assertRaises(ValueError):
            tempo.rajadas(["sem fuso"], 60, 1)


if __name__ == "__main__":
    unittest.main()
