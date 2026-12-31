"""Acompanhamento da tabela da meta (dono, 28/12). Dados sintéticos."""
import datetime as dt
import unittest

import acompanhar_meta as A
import lista_dono as L
import plano_vigor as pv
from comum import carregar_quartos

HOJE = dt.date(2026, 12, 30)


def res(i, quarto, de, ate, feita, status="new", caiu=None):
    return {"id": i, "roomId": quarto, "status": status, "arrival": de, "departure": ate, "bookingTime": feita, "cancelTime": caiu}


class TestAcompanhar(unittest.TestCase):
    def setUp(self):
        dias = [(dt.date(2027, 1, 1) + dt.timedelta(k)).isoformat() for k in range(31)]
        self.inv = {q: {d: {"numAvail": u, "price1": 1000} for d in dias} for q, u in L.UNIDADES.items()}

    def medir(self, beds, val):
        return A.medir(carregar_quartos(), pv.carregar_curva(), self.inv, beds, val, HOJE, "2027-01", "2026-12-29T00:00:00Z", "2026-12-31T00:00:00Z")

    def test_separa_semana_e_fim_de_semana_e_conta_o_que_e_novo(self):
        b = [res(1, 722805, "2027-01-14", "2027-01-17", "2026-12-29T10:00:00Z"),          # quinta, sexta e sábado, nova
             res(2, 722805, "2027-01-12", "2027-01-13", "2026-12-20T10:00:00Z"),          # antiga
             res(3, 722805, "2027-01-12", "2027-01-13", "2026-12-24T10:00:00Z", "cancelled", "2026-12-30T10:00:00Z"),
             res(4, 722813, "2027-01-29", "2027-02-02", "2026-12-23T10:00:00Z"),          # passa do mês: só 3 noites contam
             res(5, 722805, "2027-01-12", "2027-01-13", "2026-12-29T10:00:00Z", "cancelled", "2026-12-29T11:00:00Z"),
             res(6, 722805, "2027-01-12", "2027-01-13", "2026-12-29T10:00:00Z", "inquiry")]
        r = self.medir(b, {1: 820.0, 2: 410.0, 4: 790.0})["pousadas"]
        s, f = r["Recanto"]["tipos"]["semana"], r["Recanto"]["tipos"]["fds"]
        self.assertEqual((s["vendidas"], f["vendidas"], s["novas"], f["novas"]), (2, 2, 1, 2))
        self.assertEqual((s["canceladas"], s["antes_novas"]), (1, 1))
        self.assertEqual((s["por_dia_novas"], f["tela_das_novas"], f["receita"]), (0.5, 1000, 1640))
        v = r["Villa"]["tipos"]
        self.assertEqual((v["semana"]["vendidas"], v["fds"]["vendidas"], v["fds"]["antes_novas"]), (1, 2, 2))

    def test_projecao_usa_o_preco_no_ar_e_reserva_sem_valor_entra_pela_media(self):
        b = [res(1, 722805, "2027-01-12", "2027-01-13", "2026-12-20T10:00:00Z"), res(2, 722805, "2027-01-13", "2027-01-14", "2026-12-20T10:00:00Z")]
        r = self.medir(b, {1: 500.0})["pousadas"]["Recanto"]
        self.assertEqual(r["vendido"], 1000)
        self.assertGreater(r["projecao"], 1000)
        self.assertEqual(r["falta_na_projecao"], max(0, r["meta"] - r["projecao"]))
        self.assertIn("| Recanto |", A.texto(self.medir(b, {1: 500.0})))

    def test_teste_do_ritmo_conta_noites_brutas_e_a_quinzena(self):
        b = [res(1, 722805, "2027-01-14", "2027-01-19", "2026-12-29T10:00:00Z"),          # 5 noites novas, 4 na quinzena (14 a 17)
             res(2, 722805, "2027-01-12", "2027-01-13", "2026-12-20T10:00:00Z"),          # antiga
             res(3, 722813, "2027-01-20", "2027-01-23", "2026-12-29T10:00:00Z", "cancelled", "2026-12-30T10:00:00Z"),  # bruta conta
             res(4, 722813, "2027-01-01", "2027-01-03", "2026-12-29T10:00:00Z")]          # antes de 03/01: fora do teste
        r = self.medir(b, {1: 500.0})
        t = r["pousadas"]["Recanto"]["teste"]
        self.assertEqual((t["quinzena"], t["cabe"], t["faltam"], t["brutas"], t["valor_bruto"]), (5, 240, 139, 5, 2500))
        self.assertEqual((r["pousadas"]["Villa"]["teste"]["brutas"], r["teste"]["brutas_por_dia"]), (3, 4.0))
        self.assertEqual(r["pousadas"]["Recanto"]["meta"], 200000)
        self.assertIn("Teste do ritmo", A.texto(r))


if __name__ == "__main__":
    unittest.main()
