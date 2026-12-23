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
        self.par.update(posicao={"Q7": 15, "Q2": 20, "Double": 25, "Afrodite": 45, "VK7": 35, "VK2": 32, "Balcony": 40},
                        fator_publico={"Recanto": 0.5, "Villa": 0.5}, fator_por_data=[], mantidas=[], ordem_por_data=[],
                        ordem_abaixo_do_minimo=[], subida_max_por_data=[])

    def plano(self, i, de=SEG, ate=SEG, hoje=HOJE, so=None):
        itens, _ = L.plano(self.cfg, LISTA, precos(), i, hoje, de, ate, so)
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
        self.assertIn("quarto sem hidro", p[("Balcony", "2027-03-19")]["motivo"])
        self.assertLess(p[("Balcony", "2027-03-19")]["min_price"], p[("VK7", "2027-03-19")]["min_price"])

    def test_suite_esgotada_e_noite_de_hoje_nao_entram(self):
        p = self.plano(inv(livres={"VK2": 0}), SEX, SEX)
        self.assertNotIn(("VK2", "2027-03-19"), p)
        self.assertEqual(self.plano(inv(), SEG, SEG, hoje=SEG), {})

    def test_subida_e_descida_perto_da_data_tem_limite(self):
        h = SEX - dt.timedelta(2)
        i = {q: {"2027-03-19": {"numAvail": u, "price1": 1000 if q == "Q7" else 9000}} for q, u in L.UNIDADES.items()}
        i["Q7"]["2027-03-19"]["price1"] = 1100
        self.par["posicao"]["Q7"] = 90
        p = self.plano(i, SEX, SEX, hoje=h)
        self.assertLessEqual(p[("Q7", "2027-03-19")]["min_price"], 1100 * 1.15 + 10)
        self.assertGreaterEqual(p[("VK7", "2027-03-19")]["min_price"], 9000 * 0.75)

    def test_minimo_do_anuncio_segura_e_so_a_ordem_do_dono_passa(self):
        p = self.plano(inv(900))[("Q7", "2027-03-15")]
        self.assertGreaterEqual(p["min_price"], self.cfg["por_curto"]["Q7"]["min"])
        self.par["fator_publico"]["Recanto"] = 0.6
        self.par["ordem_abaixo_do_minimo"] = [{"quarto": "Q7", "de": "2027-03-01", "ate": "2027-03-31", "tipo": "semana", "ordem_id": "o1"}]
        p = self.plano(inv(500))[("Q7", "2027-03-15")]
        self.assertLess(p["min_price"], self.cfg["por_curto"]["Q7"]["min"])
        self.assertEqual(p["ordem_id"], "o1")
        # pousada em 30%: a suíte de entrada volta ao normal e o mínimo vale de novo
        p = self.plano(inv(900, {"Double": 1}))[("Q7", "2027-03-15")]
        self.assertGreaterEqual(p["min_price"], self.cfg["por_curto"]["Q7"]["min"])

    def test_piso_do_feriado_e_do_natal(self):
        d = dt.date(2026, 12, 29)
        v, oid, _ = L.piso_da_noite(self.cfg, self.par, "Q7", d, "x", False)
        self.assertAlmostEqual(v, self.cfg["limites_seguranca"]["piso_feriado_real_seguranca"] / self.cfg["por_curto"]["Q7"]["fator_real"])
        natal = self.cfg["limites_seguranca"]["excecoes_feriado_dono"][0]
        d = dt.date.fromisoformat(natal["de"])
        com = L.piso_da_noite(self.cfg, self.par, "Q7", d, natal["ordem_id"], False)[0]
        self.assertLess(com, L.piso_da_noite(self.cfg, self.par, "Q7", d, "outra", False)[0])

    def test_ordem_do_recanto(self):
        p = self.plano(inv(3000), SEX, SEX)
        v = [p[(q, "2027-03-19")]["min_price"] for q in ("Q7", "Q2", "Double", "Afrodite")]
        self.assertLessEqual(v[0], v[1] + 10); self.assertLessEqual(v[1], v[2] + 10); self.assertLess(v[2], v[3])

    def test_mais_vendas_sobem_a_posicao(self):
        a = L.posicao(self.par, "VK7", 7, 0.0, 20, "semana")
        self.assertGreater(L.posicao(self.par, "VK7", 2, 0.6, 20, "semana"), a)
        self.assertLess(L.posicao(self.par, "VK7", 7, 0.0, 2, "semana"), a)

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
        self.par["posicao"]["Q7"] = 90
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

    def test_ancora_da_lista_nao_sai_para_outra_busca_enquanto_fresca(self):
        a = L.ancora(self.cfg, LISTA, precos(), {"noites": {}, "por_tipo": {}}, SEG, SEX)
        x = a["noites"]["2027-03-19"]
        self.assertEqual((x["n"], x["max"]), (10, 2000))
        outra = {"p50_medido": True, "comparaveis": True, "n": 60, "busca_em": "2027-03-05"}
        self.assertFalse(ancora_mercado.substitui(outra, x, dt.date(2027, 3, 5), 10))
        self.assertTrue(ancora_mercado.substitui(outra, x, dt.date(2027, 4, 5), 10))


if __name__ == "__main__":
    unittest.main()
