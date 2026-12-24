"""Preço pela lista de concorrentes do dono (23/12/2026): régua, posição, limites e âncora. Dados sintéticos."""
import copy
import datetime as dt
import unittest

import ancora_mercado
import lista_dono as L
from comum import carregar_quartos

HOJE = dt.date(2027, 3, 1)  # segunda, fora de feriado
SEG, SEX = dt.date(2027, 3, 15), dt.date(2027, 3, 19)
LISTA = {"hoteis": [{"id": i} for i in range(1, 11)]}


def precos():
    est = [("2027-03-15", "2027-03-16", 1), ("2027-03-19", "2027-03-21", 2)]
    return {"lido_em": "2027-03-01T10:00Z",
            "a_partir_de": [{"checkin": a, "checkout": b, "hoteis": [{"id": i, "total": 100 * i * n} for i in range(1, 11)]
                             + [{"id": 99, "total": 1}]} for a, b, n in est],
            "hidro": [{"checkin": a, "checkout": b, "id": i, "disponivel": True, "hidro": [{"total": 200 * i * n}],
                       "sem_hidro": [{"total": 100 * i * n}]} for a, b, n in est for i in range(1, 11)]}


def inv(preco=1500, livres=None):
    ds = [(HOJE + dt.timedelta(k)).isoformat() for k in range(30)]
    return {q: {d: {"numAvail": (livres or {}).get(q, u), "price1": preco} for d in ds} for q, u in L.UNIDADES.items()}


class TestListaDono(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(carregar_quartos())
        self.par = self.cfg["parametros"]["lista_dono"]
        # base neutra (10% mais baratos × 1,0), sobe de 30% a 70% vendido, fica na base de D0 a D3
        self.par["base"] = {"percentil": 10, "nivel": dict.fromkeys(L.UNIDADES, 1.0), "sobe_em": 0.3, "patamar_em": 0.7,
                            "ultima_hora_dias": 3, "nivel_ultima_hora": {}}
        self.par.update(nivel={"Q7": 0.95, "Q2": 0.98, "Double": 1.0, "Afrodite": 1.12, "VK7": 1.02, "VK2": 1.0, "Balcony": 1.0},
                        escada=0.2, abaixo_do_minimo=[], fator_publico={"Recanto": 0.5, "Villa": 0.5}, fator_por_data=[], mantidas=[], ordem_por_data=[],
                        subida_max_por_data=[])

    def plano(self, i, de=SEG, ate=SEG, hoje=HOJE, so=None, **k):
        itens, _ = L.plano(self.cfg, LISTA, precos(), i, hoje, de, ate, so, **k)
        return {(x["quarto"], x["data"]): x for x in itens}

    def test_regua_divide_pelas_noites_e_ignora_hotel_fora_da_lista(self):
        r = L.regua(precos(), LISTA, self.cfg, SEX)
        self.assertEqual(r["hidro"][3], 600)
        self.assertEqual(r["sem_hidro"][3], 300)
        self.assertNotIn(99, r["hidro"])

    def test_noite_sem_leitura_fica_fora(self):
        self.assertIsNone(L.regua(precos(), LISTA, self.cfg, dt.date(2027, 3, 26)))
        self.assertEqual(self.plano(inv(), dt.date(2027, 3, 26), dt.date(2027, 3, 26)), {})

    def test_mansao_compara_com_quarto_sem_hidro(self):
        p = self.plano(inv(), SEX, SEX)
        self.assertIn("quarto sem banheira", p[("Balcony", "2027-03-19")]["motivo"])
        self.assertLess(p[("Balcony", "2027-03-19")]["min_price"], p[("VK7", "2027-03-19")]["min_price"])

    def test_entra_na_base_da_lista_e_chega_a_mediana_com_a_casa_enchendo(self):
        # dono, 24/12: "mude nossa base de preço para a base da nossa concorrência"; com banheira: 10% = R$ 380, mediana = R$ 1.100
        p = self.plano(inv(9000), SEX, SEX, sem_limite=True)
        self.assertAlmostEqual(L.quantil([200 * i for i in range(1, 11)], 0.1), 380)
        self.assertIn("R$ 380 (10% mais baratos de 10 hotéis; mediana R$ 1100); andou 0%", p[("VK7", "2027-03-19")]["motivo"])
        cheia = {"VK7": 2, "VK2": 1, "Balcony": 1}  # Villa com 73% vendida, King Spa 7 com 71%: a mediana, e um pouco mais
        p = self.plano(inv(1500, cheia), SEX, SEX, sem_limite=True)[("VK7", "2027-03-19")]
        self.assertIn("andou 100%", p["motivo"])
        self.assertAlmostEqual(p["min_price"] * 0.5, 1100 * 1.02 * (1 + 0.2 * ((5 / 7 + 11 / 15) / 2 - 0.7) / 0.3), delta=8)

    def test_preco_medido_vence_a_estimativa(self):
        pr = precos()
        for x in pr["a_partir_de"]:
            for h in x["hoteis"]:
                h["total"] *= 9
        r = L.regua(pr, LISTA, self.cfg, SEX)
        self.assertEqual((r["hidro"][3], r["medido"]), (600, ["hidro", "sem_hidro"]))

    def test_so_subir_nao_baixa_quem_ja_esta_no_patamar(self):
        self.assertEqual(self.plano(inv(9000), SEX, SEX, sem_limite=True, so_subir=True), {})
        self.assertTrue(self.plano(inv(9000), SEX, SEX, sem_limite=True))

    def test_esgotada_so_sobe_e_noite_de_hoje_so_desce(self):
        p = self.plano(inv(700, {"VK2": 0, "VK7": 0, "Balcony": 0}), SEX, SEX, sem_limite=True)
        self.assertIn("esgotada, proteção", p[("VK2", "2027-03-19")]["motivo"])
        self.assertNotIn(("VK2", "2027-03-19"), self.plano(inv(9000, {"VK2": 0}), SEX, SEX, sem_limite=True))
        self.assertEqual(self.plano(inv(100), SEG, SEG, hoje=SEG), {})
        hoje = self.plano(inv(9000), SEG, SEG, hoje=SEG, sem_limite=True)
        self.assertTrue(hoje and all(x["min_price"] < 9000 for x in hoje.values()))

    def test_subida_e_descida_perto_da_data_tem_limite(self):
        h = SEX - dt.timedelta(2)
        i = {q: {"2027-03-19": {"numAvail": u, "price1": 1000 if q == "Q7" else 9000}} for q, u in L.UNIDADES.items()}
        i["Q7"]["2027-03-19"]["price1"] = 1100
        self.par["base"]["nivel"]["Q7"] = 9
        p = self.plano(i, SEX, SEX, hoje=h)
        self.assertLessEqual(p[("Q7", "2027-03-19")]["min_price"], 1100 * 1.15 + 10)
        self.assertGreaterEqual(p[("VK7", "2027-03-19")]["min_price"], 9000 * 0.75)

    def test_minimo_do_anuncio_segura(self):
        self.par["base"]["nivel"]["Q7"] = 0.1
        p = self.plano(inv(900))[("Q7", "2027-03-15")]
        self.assertGreaterEqual(p["min_price"], self.cfg["por_curto"]["Q7"]["min"])
        self.assertIn("mínimo do anúncio", p["motivo"])

    def test_piso_do_feriado_e_do_natal(self):
        d = dt.date(2026, 12, 29)
        v, oid, _ = L.piso_da_noite(self.cfg, self.par, "Q7", d, "x")
        self.assertAlmostEqual(v, self.cfg["limites_seguranca"]["piso_feriado_real_seguranca"] / self.cfg["por_curto"]["Q7"]["fator_real"])
        natal = self.cfg["limites_seguranca"]["excecoes_feriado_dono"][0]
        d = dt.date.fromisoformat(natal["de"])
        com = L.piso_da_noite(self.cfg, self.par, "Q7", d, natal["ordem_id"])[0]
        self.assertLess(com, L.piso_da_noite(self.cfg, self.par, "Q7", d, "outra")[0])

    def test_ordem_do_recanto(self):
        p = self.plano(inv(3000), SEX, SEX)
        v = [p[(q, "2027-03-19")]["min_price"] for q in ("Q7", "Q2", "Double", "Afrodite")]
        self.assertLessEqual(v[0], v[1] + 10); self.assertLessEqual(v[1], v[2] + 10); self.assertLess(v[2], v[3])

    def test_o_preco_anda_com_as_vendas_e_fica_na_base_na_ultima_hora(self):
        v = [200 * i for i in range(1, 11)]
        a = lambda livres, ocup, dias=20: L.alvo_publico(self.par, "VK7", v, livres, ocup, dias)
        self.assertEqual(a(7, 0.0), (380, 0.0))
        self.assertEqual(a(5, 0.3), (380, 0.0))  # 29% vendido: ainda na base
        self.assertAlmostEqual(a(3.5, 0.5)[0], 380 + (1122 - 380) / 2)
        self.assertAlmostEqual(a(2.1, 0.7)[0], 1100 * 1.02)
        self.assertAlmostEqual(a(0, 1.0)[0], 1100 * 1.02 * 1.2)
        self.assertEqual(a(1, 0.9, dias=3), (380, 0.0))  # última hora: vende o que sobrou
        self.par["base"]["nivel_ultima_hora"] = {"VK7": 0.9}
        self.assertAlmostEqual(a(1, 0.9, dias=3)[0], 342)

    def test_preco_de_entrada_do_dono_abaixo_do_minimo_so_na_semana(self):
        self.par["abaixo_do_minimo"] = [{"quarto": "Q7", "de": "2027-03-15", "ate": "2027-03-19", "tipo": "semana", "piso": 700,
                                         "ordem_id": "dono-entrada", "fora": ["2027-03-16"]}]
        self.par["base"]["nivel"]["Q7"] = 0.5
        p = self.plano(inv(1500), sem_limite=True)[("Q7", "2027-03-15")]
        self.assertEqual(p["ordem_id"], "dono-entrada")
        self.assertLess(p["min_price"], self.cfg["por_curto"]["Q7"]["min"])
        for d in (dt.date(2027, 3, 16), SEX):  # noite tirada da ordem e fim de semana: vale o mínimo do anúncio
            self.assertGreaterEqual(L.piso_da_noite(self.cfg, self.par, "Q7", d, "x")[0], self.cfg["por_curto"]["Q7"]["min"])

    def test_so_as_noites_pedidas_e_noite_mantida(self):
        i = inv(3000)
        i["Balcony"]["2027-03-19"]["price1"] = 700  # já abaixo de 90% da King Spa: a Regra G não a move
        p = self.plano(i, SEG, SEX, so=L.ler_faixas(["VK7=2027-03-19..2027-03-20", "VK2=2027-03-19"]))
        self.assertEqual(set(p), {("VK7", "2027-03-19"), ("VK2", "2027-03-19")})
        self.par["mantidas"] = [{"de": "2027-03-19", "ate": "2027-03-19", "quartos": ["VK7"]}]
        self.assertNotIn(("VK7", "2027-03-19"), self.plano(inv(3000), SEX, SEX))

    def test_leve_quem_vendeu_sobe_so_ate_a_suite_de_cima(self):
        i = inv(1100)
        i["Q2"]["2027-03-19"]["price1"] = 1200
        i["Balcony"]["2027-03-19"]["price1"] = 700
        self.par["base"]["nivel"]["Q7"] = 9
        p = self.plano(i, SEX, SEX, so={"Q7": {"2027-03-19"}})
        self.assertEqual({q for q, _ in p}, {"Q7"})
        self.assertLessEqual(p[("Q7", "2027-03-19")]["min_price"], 1200 + 10)

    def test_movimento_anterior_a_gravacao_nao_conta_de_novo(self):
        import json, tempfile
        import rotina
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump({"gravado_em": "2026-12-23T21:28:08Z"}, f); f.flush()
            m = [{"reservada_em": "2026-12-23T21:15:25Z"}, {"reservada_em": "2026-12-23T21:46:04Z"},
                 {"reservada_em": "2026-12-01T00:00:00Z", "cancelada_em": "2026-12-23T22:00:00Z"}]
            self.assertEqual(rotina.depois_da_lista(m, f.name), m[1:])

    def test_cancelamento_sem_hora_usa_a_hora_da_alteracao(self):
        import beds24
        b = {"id": 1, "roomId": 722813, "status": "cancelled", "arrival": "2026-12-23", "departure": "2026-12-26", "price": 0,
             "bookingTime": "2026-11-02T12:40:00Z", "cancelTime": None, "modifiedTime": "2026-12-24T00:43:00Z"}
        m = beds24.movimento_de([b], "2026-12-23T23:15:00Z")[0]
        self.assertEqual((m["tipo"], m["cancelada_em"]), ("cancelada", "2026-12-24T00:43:00Z"))
        self.assertEqual(beds24.movimento_de([dict(b, cancelTime="2026-12-20T10:00:00Z")], "2026-12-23T23:15:00Z")[0]["tipo"], "alterada")
        self.assertIsNone(beds24.movimento_de([dict(b, status="new")], "2026-12-23T23:15:00Z")[0]["cancelada_em"])

    def test_ancora_da_lista_nao_sai_para_outra_busca_enquanto_fresca(self):
        a = L.ancora(self.cfg, LISTA, precos(), {"noites": {}, "por_tipo": {}}, SEG, SEX)
        x = a["noites"]["2027-03-19"]
        self.assertEqual((x["n"], x["max"]), (10, 2000))
        outra = {"p50_medido": True, "comparaveis": True, "n": 60, "busca_em": "2027-03-05"}
        self.assertFalse(ancora_mercado.substitui(outra, x, dt.date(2027, 3, 5), 10))
        self.assertTrue(ancora_mercado.substitui(outra, x, dt.date(2027, 4, 5), 10))


if __name__ == "__main__":
    unittest.main()
