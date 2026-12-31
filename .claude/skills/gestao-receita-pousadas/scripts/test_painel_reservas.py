"""Painel: a lista do PriceLabs (uma importação por dia) acertada pela situação do Beds24 (28/12)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "painel_receita"))
from atualizar import com_beds24, completar_hoje  # noqa: E402
from plano_painel import receita_das_noites, reservadas, reveillon_a_vender  # noqa: E402

N = ["2026-12-30", "2026-12-31"]


def pl(i, quarto="722805", ci="2026-12-30", n=2, v="3000", st="booked"):
    return {"listing_id": f"350362___{quarto}", "reservation_id": f"{i}___{quarto}", "check_in": ci, "no_of_days": n,
            "booking_status": st, "rental_revenue": v, "total_cost": v}


def bd(i, quarto=722805, de="2026-12-30", ate="2027-01-01", st="confirmed"):
    return {"id": i, "propertyId": 350362, "roomId": quarto, "arrival": de, "departure": ate, "status": st}


class ReservasDoPainel(unittest.TestCase):
    def test_reveillon_a_vender_conta_pacote_e_preco_da_tela(self):
        ns = ["2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02"]
        cfg = {"parametros": {"lista_dono": {"fator_publico": {"Recanto": 0.5, "Villa": 0.7},
                                             "fator_tela_por_data": [{"quarto": "Q7", "de": ns[0], "ate": ns[3], "fator": 0.4}]}}}
        noite = lambda *livres: {s: {"numAvail": n, "price1": 1000} for s, n in zip(ns, livres)}
        self.assertAlmostEqual(reveillon_a_vender({"Q7": noite(5, 2, 1, 3)}, cfg, ns), (2 + 1) * 2000 * 0.4 * 0.82)
        # Villa: a Booking vende o 01→03 sozinho, mesmo com o 30→01 esgotado ou fechado à mão com reserva
        self.assertAlmostEqual(reveillon_a_vender({"VK7": noite(3, 0, 4, 3)}, cfg, ns), 3 * 2000 * 0.7 * 0.79)
        self.assertAlmostEqual(reveillon_a_vender({"Balcony": noite(1, -2, 6, 6)}, cfg, ns), 6 * 2000 * 0.7 * 0.79)
        self.assertEqual(reveillon_a_vender({"Balcony": noite(1, -2, 0, 6)}, cfg, ns), 0)

    def test_cancelada_no_beds24_sai_da_receita(self):
        l, n = com_beds24([pl(1), pl(2)], [bd(1), bd(2, st="cancelled")])
        self.assertEqual(n, {"canceladas": 1, "mudaram": 0, "novas": 0, "repetidas": 0})
        self.assertEqual(receita_das_noites(l, N), 3000)
        self.assertEqual(reservadas(l, "Recanto", N[1]), 1)

    def test_nova_conta_como_vendida_sem_receita(self):
        l, n = com_beds24([pl(1)], [bd(1), bd(3, st="new"), bd(4, st="inquiry"), bd(5, st="cancelled")])
        self.assertEqual(n["novas"], 1)
        self.assertEqual((receita_das_noites(l, N), reservadas(l, "Recanto", N[1])), (3000, 2))
        self.assertTrue(l[-1]["sem_valor"])

    def test_troca_de_suite_e_de_data_acompanha(self):
        l, n = com_beds24([pl(1)], [bd(1, quarto=722806, de="2026-12-31", ate="2027-01-02")])
        self.assertEqual((n["mudaram"], l[0]["listing_id"], l[0]["check_in"]), (1, "350362___722806", "2026-12-31"))
        self.assertEqual(receita_das_noites(l, N), 1500)

    def test_trocada_que_aparece_nas_duas_suites_conta_uma_vez(self):
        l, n = com_beds24([pl(1), pl(1, quarto="722808")], [bd(1, quarto=722808)])
        self.assertEqual((n["mudaram"], n["repetidas"]), (1, 1))
        self.assertEqual((receita_das_noites(l, N), reservadas(l, "Recanto", N[1])), (3000, 1))

    def test_fora_do_beds24_ou_ja_cancelada_nao_muda(self):
        a = [pl(1), pl(2, st="cancelled")]
        l, n = com_beds24(a, [bd(2)])
        self.assertEqual((l, sum(n.values())), (a, 0))

    def test_noite_de_hoje_depois_das_21h_vem_da_leitura_anterior(self):
        # 30/12 21:03: o Beds24 (já no dia 31 em UTC) não devolveu a noite de 30/12 e dezembro ficou com uma noite só
        nova = {"Q7": {"2026-12-31": {"numAvail": 2}}, "VK2": {"2026-12-31": {"numAvail": 1}}, "_lido_em": "x"}
        velha = {"Q7": {"2026-12-30": {"numAvail": 3}, "2026-12-31": {"numAvail": 9}}}
        self.assertEqual(completar_hoje(nova, velha, "2026-12-30"), ["VK2"])
        self.assertEqual(nova["Q7"], {"2026-12-31": {"numAvail": 2}, "2026-12-30": {"numAvail": 3}})
        self.assertEqual(completar_hoje(nova, None, "2026-12-31"), [])


if __name__ == "__main__":
    unittest.main()
