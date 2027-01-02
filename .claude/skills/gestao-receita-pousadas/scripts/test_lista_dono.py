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
        self.cfg["limites_seguranca"].update(piso_vitrine_fds_suites=1, piso_vitrine_semana_suites=1, padrao_qualidade_diaria=1)
        self.par.pop("horizontes")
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
        self.assertIn("R$ 380 (10% mais baratos de 10 hotéis; mediana R$ 1100); base, andou 0%", p[("VK7", "2027-03-19")]["motivo"])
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

    def _tabela(self, **k):
        t = {"ordem_id": "x-tabela", "de": "2027-03-10", "ate": "2027-03-20", "lotacao": {"semana": 0.5, "fds": 1.0}, "inicio": 0.9, "teto": 1.2,
             "segura_ultima_hora": 0.4, "preco": {"semana": dict.fromkeys(L.UNIDADES, 800), "fds": dict.fromkeys(L.UNIDADES, 1000)}, **k}
        self.par["tabela_meta"] = [t]
        return t

    def test_tabela_da_meta_comeca_abaixo_e_a_media_das_vendas_da_a_tabela(self):
        t = L.tabela_da_noite(self.par | {"tabela_meta": [self._tabela()]}, SEG, "semana")
        p = lambda livres, ocup, dias=20: L.alvo_tabela(t, "VK7", livres, ocup, dias, 3)
        self.assertAlmostEqual(p(7, 0.0)[0], 720)          # nada vendido: 10% abaixo
        self.assertAlmostEqual(p(5.25, 0.25)[0], 800)      # metade da lotação esperada: a média
        self.assertAlmostEqual(p(3.5, 0.5)[0], 880)        # lotação esperada: 10% acima
        self.assertAlmostEqual(p(0, 1.0)[0], 960)          # teto de 20%
        self.assertIsNone(p(5, 0.39, 3))                   # última hora com a casa vazia: vale a base da lista
        self.assertAlmostEqual(p(3.5, 0.5, 3)[0], 880)     # com 40% vendidos, segura
        self.assertIsNone(L.tabela_da_noite(self.par, SEG, "feriado"))
        self.assertIsNone(L.tabela_da_noite(self.par, dt.date(2027, 3, 21), "semana"))

    def test_tabela_da_meta_no_plano_cita_a_ordem_e_segue_a_venda(self):
        self._tabela()
        x = self.plano(inv(1000))[("VK7", SEG.isoformat())]
        self.assertEqual(x["ordem_id"], "x-tabela"); self.assertIn("Tabela da meta", x["motivo"])
        self.assertAlmostEqual(x["min_price"] * 0.5, 720, delta=10)
        # suíte esgotada que reabre por cancelamento sai do preço de proteção na rotina completa e na leve
        for k in ({}, {"so": {"VK7": {SEG.isoformat()}}, "cancelou": {"VK7": {SEG.isoformat()}}}):
            self.assertAlmostEqual(self.plano(inv(3000), **k)[("VK7", SEG.isoformat())]["min_price"] * 0.5, 720, delta=10)

    def test_tabela_da_meta_na_ultima_hora(self):
        self._tabela()
        hoje = SEG - dt.timedelta(3)
        vazia = self.plano(inv(1400), hoje=hoje)[("VK7", SEG.isoformat())]
        self.assertIn("Base da lista", vazia["motivo"])                    # menos de 40%: base da lista
        cheia = {"VK7": 2, "VK2": 1, "Balcony": 3}
        self.assertNotIn(("VK7", SEG.isoformat()), self.plano(inv(1900, cheia), hoje=hoje))
        self.assertNotIn(("VK7", SEG.isoformat()), self.plano(inv(1400, cheia), hoje=hoje))  # segura, não sobe sozinha
        so = {"VK7": {SEG.isoformat()}}                                                       # quem vendeu sobe
        self.assertGreater(self.plano(inv(1400, cheia), hoje=hoje, so=so)[("VK7", SEG.isoformat())]["min_price"], 1400)

    def _escala(self, **k):
        e = {"ordem_id": "x-escala", "de": "2027-03-10", "ate": "2027-03-20",
             "degraus": [[0, 50], [0.3, 55], [0.4, 60], [0.5, 65], [0.6, 70], [0.7, 75]], **k}
        self.par["escala_lotacao"] = [e]
        return e

    def test_escala_sobe_de_5_em_5_do_nivel_50_ao_75(self):
        e, v = self._escala(), [100 * i for i in range(1, 102)]             # percentil p = 100 + 100p
        n = lambda livres, ocup: L.alvo_escala(e, self.par, "Double", v, livres, ocup)
        self.assertEqual([n(6 - 6 * x, x)[1] for x in (0, .29, .3, .45, .5, .69, .7, 1)], [50, 50, 55, 60, 65, 70, 75, 75])
        self.assertAlmostEqual(n(6, 0.0)[0], 5100 * self.par["nivel"]["Double"])
        self.assertIsNone(L.escala_da_noite(self.par, dt.date(2027, 3, 21)))
        self._escala(fora=[SEG.isoformat()])
        self.assertIsNone(L.escala_da_noite(self.par, SEG))

    def test_escala_vence_a_tabela_nao_desce_na_ultima_hora_e_usa_o_preco_da_tela(self):
        self._tabela(); self._escala()
        longe = self.plano(inv(1000), sem_limite=True)[("VK7", SEG.isoformat())]
        self.assertEqual(longe["ordem_id"], "x-escala"); self.assertIn("nível de 50% da lista", longe["motivo"])
        self.par["fator_tela_por_data"] = [{"quarto": "VK7", "de": "2027-03-01", "ate": "2027-03-31", "fator": 0.25}]
        tela = self.plano(inv(1000), sem_limite=True)[("VK7", SEG.isoformat())]
        self.assertAlmostEqual(tela["min_price"], 2 * longe["min_price"], delta=15)
        # última hora com a casa vazia: segue a escala (não vai à base) e não sobe sem venda
        hoje = SEG - dt.timedelta(3)
        self.assertNotIn(("VK7", SEG.isoformat()), self.plano(inv(1000), hoje=hoje))
        self.assertIn("nível de 50%", self.plano(inv(1000), hoje=hoje, so={"VK7": {SEG.isoformat()}})[("VK7", SEG.isoformat())]["motivo"])

    def _ritmo(self, **k):
        pr = {t: {q: v * m for q, v in zip(L.UNIDADES, (600, 700, 750, 950, 800, 720, 420))} for t, m in (("semana", 1), ("fds", 1.4))}
        lot = {c: {"semana": 0.5, "fds": 0.8} for c in ("Recanto", "Villa")}
        e = {"ordem_id": "x-ritmo", "de": "2027-03-10", "ate": "2027-03-20", "precos": [{"ate": "2027-03-20", "preco": pr, "lotacao": lot}],
             "curva": [[0, 1.0], [3, 0.8], [14, 0.4], [30, 0.2]], "entrada": 0.85, "entrada_fds": 0.9, "cheio": 1.2, "lotado": 0.8,
             "teto": 1.3, "segura_depois_de": 14, "passo": 0.1, "vespera": {"dias": 1, "casa_ate": 0.4, "mult": 0.8}, **k}
        self.par["ritmo"] = [e]
        return e

    def test_ritmo_preco_segue_a_venda_contra_a_curva(self):
        self._ritmo()
        e = L.ritmo_da_noite(self.par, SEG)
        a = lambda livres, ocup, dias, q="VK7": L.alvo_ritmo(e, q, livres, ocup, dias)[0]
        self.assertAlmostEqual(L.curva_ritmo(e, 14), 0.4); self.assertAlmostEqual(L.curva_ritmo(e, 40), 0.2)
        self.assertAlmostEqual(a(7, 0.0, 10), 800 * 0.85)                   # vazia dentro de 14 dias: entrada
        self.assertAlmostEqual(a(7, 0.0, 20), 800)                          # longe da data segura o normal
        self.assertAlmostEqual(a(7 * 0.8, 0.2, 14), 800)                    # no ritmo (20% de 20%): normal
        self.assertAlmostEqual(a(7 * 0.7, 0.3, 14), 960)                    # 50% acima do ritmo: cheio
        self.assertAlmostEqual(a(7 * 0.2, 0.8, 5), 1040)                    # quase tudo vendido: teto
        self.assertAlmostEqual(a(7, 0.3, 1), 640)                           # véspera de semana com a casa vazia
        self.assertGreater(a(1, 0.35, 1), 800 * 0.85)                       # véspera: quem vende no ritmo não baixa
        self.assertGreater(a(1, 0.2, 14, "Afrodite"), 950 * 0.95)           # 1 unidade: vale a casa, não a própria venda
        f = L.ritmo_da_noite(self.par, SEX)
        self.assertAlmostEqual(L.alvo_ritmo(f, "VK7", 7, 0.0, 1)[0], 800 * 1.4 * 0.9)  # fim de semana não liquida na véspera
        self._ritmo(ate="2027-04-30")
        self.assertIsNone(L.ritmo_da_noite(self.par, dt.date(2027, 4, 10)))  # sem preço para a quinzena: volta às outras regras

    def test_ritmo_vence_a_escala_cita_a_ordem_e_anda_um_passo_por_dia(self):
        self._escala(); self._ritmo()
        x = self.plano(inv(1600), sem_limite=True)[("VK7", SEG.isoformat())]
        self.assertEqual(x["ordem_id"], "x-ritmo"); self.assertIn("Ritmo", x["motivo"])
        self.assertAlmostEqual(self.plano(inv(1700))[("VK7", SEG.isoformat())]["min_price"], 1530, delta=20)
        self._ritmo(fora=[SEG.isoformat()])
        self.assertIsNone(L.ritmo_da_noite(self.par, SEG))

    def test_ritmo_so_de_uma_casa_herda_o_primeiro_bloco_e_nao_toca_a_outra(self):
        """Dono, 01/01/2027: "Pode aplicar os dois na Recanto". 22 a 24/01 muda só no Recanto; a Villa segue na escala."""
        self._escala(); e, ds = self._ritmo(fora=[SEG.isoformat()]), SEG.isoformat()
        novo = {"Q7": 1000, "Q2": 1200, "Double": 1400, "Afrodite": 1750}
        pr = [{"ate": "2027-03-20", "lotacao": e["precos"][0]["lotacao"], "preco": {"semana": novo, "fds": novo}}]
        antes = self.plano(inv(1600), sem_limite=True)
        self.par["ritmo"].append({"ordem_id": "x-recanto", "quartos": list(L.RECANTO), "de": ds, "ate": ds, "precos": pr,
                                  "entrada": 1.0, "entrada_fds": 1.0, "entrada_por_quarto": {}})
        self.assertIsNone(L.ritmo_da_noite(self.par, SEG)); self.assertIsNone(L.ritmo_da_noite(self.par, SEG, "VK7"))
        r = L.ritmo_da_noite(self.par, SEG, "Q7")
        self.assertEqual((r["curva"], r["teto"]), (e["curva"], e["teto"]))  # o que o bloco não diz vem do primeiro
        for dias in (20, 7, 1, 0):
            self.assertGreaterEqual(L.alvo_ritmo({**r, "vespera": {**r["vespera"], "casa_ate": 0}}, "Q7", 7, 0.0, dias)[0], 1000)
        depois = self.plano(inv(1600), sem_limite=True)
        for q in L.UNIDADES:
            x = depois.get((q, ds))
            if q in L.RECANTO:
                self.assertEqual(x["ordem_id"], "x-recanto")
                self.assertAlmostEqual(x["min_price"] * L.fator_tela(self.par, q, ds), novo[q], delta=15)
            else:
                self.assertEqual(x, antes.get((q, ds)))

    def test_ritmo_bloco_de_uma_casa_vence_o_geral_e_so_cobre_o_tipo_com_preco(self):
        # 02/01/2027 (dono: "Seja mais agressivo na recanto para dias de semana"): o bloco do Recanto na semana fica dentro do geral
        e = self._ritmo(); lot = e["precos"][0]["lotacao"]
        pr = {"semana": {q: 500 + 10 * i for i, q in enumerate(L.RECANTO)}, "fds": {}}
        self.par["ritmo"].append({"ordem_id": "x-semana", "quartos": list(L.RECANTO), "de": e["de"], "ate": e["ate"], "entrada": 1.0,
                                  "precos": [{"ate": e["ate"], "preco": pr, "lotacao": lot}], "vespera": {"dias": 1, "casa_ate": 0.4, "mult": 1.0}})
        self.assertEqual(L.ritmo_da_noite(self.par, SEG, "Q7")["ordem_id"], "x-semana")
        self.assertEqual(L.ritmo_da_noite(self.par, SEG, "VK7")["ordem_id"], "x-ritmo")
        self.assertEqual(L.ritmo_da_noite(self.par, SEX, "Q7")["ordem_id"], "x-ritmo")
        self.assertEqual(L.ritmo_da_noite(self.par, SEG)["ordem_id"], "x-ritmo")
        r = L.ritmo_da_noite(self.par, SEG, "Q7")
        for dias in (0, 1, 7, 30):  # casa vazia: nunca abaixo do preço de saída, nem na véspera
            self.assertAlmostEqual(L.alvo_ritmo(r, "Q7", 7, 0.0, dias)[0], 500)
        self.assertGreater(L.alvo_ritmo(r, "Q7", 1, 0.9, 7)[0], 600)  # vendendo, sobe

    def test_ritmo_suite_que_reabre_vai_direto_ao_alvo(self):
        self._ritmo()
        x = self.plano(inv(3000))[("VK7", SEG.isoformat())]                 # 3.000 era preço de proteção de esgotada
        f = L.fator_tela(self.par, "VK7", SEG.isoformat())
        self.assertLessEqual(x["min_price"] * f, 820)

    def test_ritmo_desconto_de_ultima_hora_e_compensado_uma_vez(self):
        d = HOJE + dt.timedelta(3)
        self._ritmo(de="2027-03-01")
        f = L.fator_tela(self.par, "VK7", d.isoformat())
        r, iv = {"hidro": {}, "sem_hidro": {}, "medido": {}}, inv(680 / f)
        base = L.alvo_do_dia(self.par, self.cfg, r, iv, d, HOJE)["VK7"]["para"]  # e o ritmo roda sem leitura da lista
        self._ritmo(de="2027-03-01", promo_ultima_hora={"VK7": {"dias": 3, "fator": f * 0.85}})
        com = L.alvo_do_dia(self.par, self.cfg, r, iv, d, HOJE)["VK7"]
        self.assertAlmostEqual(com["para"] * 0.85, base, delta=1); self.assertAlmostEqual(com["fator"], f * 0.85)
        depois = L.alvo_do_dia(self.par, self.cfg, r, inv(com["para"]), d, HOJE + dt.timedelta(1))["VK7"]
        self.assertLessEqual(depois["para"], com["para"] + 0.01)
        self._ritmo(de="2027-03-01", promo_ultima_hora={"VK7": {"dias": 3, "fator": f * 0.85, "ate": (d - dt.timedelta(1)).isoformat()}})
        self.assertAlmostEqual(L.alvo_do_dia(self.par, self.cfg, r, iv, d, HOJE)["VK7"]["para"], base, delta=1)  # a chegada já passou do `ate`

    def _vespera(self, d, **k):
        self._ritmo(de="2027-03-01")
        lo, hi = {"Q7": 400, "Q2": 435, "Double": 470, "Afrodite": 600}, {"Q7": 450, "Q2": 490, "Double": 530, "Afrodite": 680}
        self.par["vespera"] = [{"ordem_id": "x-vespera", "quartos": list(L.RECANTO), "de": "2027-03-01", "ate": "2027-03-31", "dias": 1,
                                "degraus": [{"ate_vendidas": 5, "preco": lo}, {"ate_vendidas": 9, "preco": hi}], **k}]
        return d.isoformat(), lo, hi

    def _dia(self, d, hoje, iv, so=None, dec=None):
        r = {"hidro": {}, "sem_hidro": {}, "medido": {}}
        return L.alvo_do_dia(self.par, self.cfg, r, iv, d, hoje, so, decisoes=dec)

    def test_vespera_do_recanto_pela_conta_das_vendidas(self):
        """Dono, 02/01/2027 ("Pode executar."): até 5 vendidas, 6 a 9, 10 ou mais; domingo a quinta; só o Recanto."""
        d = HOJE + dt.timedelta(1); ds, lo, hi = self._vespera(d)
        f = {q: L.fator_tela(self.par, q, ds) for q in L.UNIDADES}
        for livres, alvo in (({"Q7": 4, "Q2": 1}, lo), ({"Q7": 2, "Q2": 1}, hi)):        # 4 e 6 vendidas
            x = self._dia(d, HOJE, inv(1600, livres))
            for q in L.RECANTO:
                self.assertAlmostEqual(x[q]["para"] * f[q], alvo[q], delta=1); self.assertEqual(x[q]["vespera"], "x-vespera")
            self.assertIsNone(x["VK7"]["vespera"])
        x = self._dia(d, HOJE, inv(1600, {"Q7": 0, "Q2": 1, "Double": 4}))                # 10 vendidas: não muda
        self.assertEqual([x[q]["para"] for q in ("Q2", "Double", "Afrodite")], [1600] * 3)
        self.assertEqual(self._dia(d, HOJE, inv(700))["Q7"]["para"], 700)                 # nunca sobe
        iv = inv(lo["Q2"] / f["Q2"], {"Q7": 2, "Q2": 1}); iv["Q7"][ds]["price1"] = 3000    # reabriu e iria a 450; a II está a 435 e não sobe
        x = self._dia(d, HOJE, iv, {"Q7", "Q2"})
        self.assertAlmostEqual(x["Q7"]["para"] * f["Q7"], lo["Q2"], delta=1); self.assertAlmostEqual(x["Q2"]["para"] * f["Q2"], lo["Q2"], delta=1)
        longe = self._dia(HOJE + dt.timedelta(2), HOJE, inv(1600))["Q7"]                  # D2: segue o ritmo
        self.assertIsNone(longe["vespera"]); self.assertGreater(longe["para"] * f["Q7"], 450)
        self.par["vespera"][0]["fora"] = [ds]
        self.assertIsNone(self._dia(d, HOJE, inv(1600))["Q7"]["vespera"])
        self.assertIsNone(L.vespera_da_noite(self.par, SEX, "Q7", 1)); self.assertIsNone(L.vespera_da_noite(self.par, SEG, "Q7", 2))

    def test_vespera_decidida_de_manha_vale_ate_o_fim_do_dia(self):
        """Nem venda, nem cancelamento, nem nova rodada mudam a suíte que já estava à venda na decisão; a que reabre recebe o
        degrau da decisão (revisão de 02/01/2027)."""
        d = HOJE + dt.timedelta(1); ds, lo, hi = self._vespera(d); f = L.fator_tela(self.par, "Q7", ds)
        conta = lambda vend, *esg: {ds: {"vendidas": vend, "esgotadas": list(esg)}}
        rodadas = ((HOJE, {"Q7"}), (HOJE, None), (d, None), (d, {"Q7"}))
        for dec, preco, livres in ((conta(6), 450 / f, {"Q7": 7}), (conta(4), 400 / f, {"Q7": 1}), (conta(10), 1183, {"Q7": 5}), (None, 1183, {"Q7": 5})):
            for hoje, so in rodadas:
                if dec or (hoje, so) != (HOJE, None):  # sem decisão guardada, a completa da véspera decide
                    self.assertAlmostEqual(self._dia(d, hoje, inv(preco, livres), so, dec)["Q7"]["para"], preco)
        for hoje, so in rodadas:
            x = self._dia(d, hoje, inv(3000), so, conta(7, "Q7"))["Q7"]                       # esgotada na decisão, com preço de proteção
            self.assertAlmostEqual(x["para"] * f, hi["Q7"], delta=1); self.assertTrue(x["reabre"])
            x = self._dia(d, hoje, inv(1183), so, conta(7, "Q7"))["Q7"]                       # esgotada com preço comum
            self.assertAlmostEqual(x["para"] * f, hi["Q7"], delta=1)
        self.assertAlmostEqual(self._dia(d, d, inv(3000), {"Q7"})["Q7"]["para"] * f, lo["Q7"], delta=1)  # sem decisão guardada: conta de agora
        x = self._dia(d, HOJE, inv(1183), None, conta(10, "Q7"))["Q7"]                        # 10 ou mais: não muda nem a que reabriu
        self.assertEqual(x["para"], 1183)

    def test_vespera_segura_a_moinhos_quando_a_de_cima_reabre_mais_barata(self):
        d = HOJE + dt.timedelta(1); ds, lo, hi = self._vespera(d); f = {q: L.fator_tela(self.par, q, ds) for q in L.RECANTO}
        iv = inv(450 / f["Q7"]); iv["Q2"][ds]["price1"] = 3000
        x = self._dia(d, HOJE, iv, {"Q7", "Q2"}, {ds: {"vendidas": 5, "esgotadas": ["Q2"]}})
        self.assertAlmostEqual(x["Q7"]["para"] * f["Q7"], 450); self.assertAlmostEqual(x["Q2"]["para"] * f["Q2"], 450)

    def test_vespera_reaberta_com_venda_no_meio_tambem_baixa(self):
        d = HOJE + dt.timedelta(1); ds, lo, hi = self._vespera(d); f = L.fator_tela(self.par, "Q2", ds)
        iv = inv(450 / f); iv["Q2"][ds]["price1"], iv["Double"][ds]["price1"] = 3000, 530 / f
        x = self.plano(iv, d, d, so={"Q2": {ds}}, decisoes={ds: {"vendidas": 7, "esgotadas": ["Q2"]}})
        self.assertAlmostEqual(x[("Q2", ds)]["min_price"] * f, hi["Q2"], delta=10)
        self.assertNotIn(("Q7", ds), x)

    def test_vespera_inventario_incompleto_nao_muda_e_nao_decide(self):
        d = HOJE + dt.timedelta(1); ds, *_ = self._vespera(d); iv = inv(1600)
        self.assertEqual(L.decisoes_vespera(self.par, iv, HOJE, d, d), {ds: {"ordem_id": "x-vespera", "vendidas": 0, "esgotadas": []}})
        self.assertEqual(L.decisoes_vespera(self.par, iv, HOJE, d, d, {ds: {}}), {})               # já decidida
        self.assertEqual(L.decisoes_vespera(self.par, iv, d, d, d), {})                            # no dia não decide
        del iv["Double"]
        self.assertEqual(self._dia(d, HOJE, iv)["Q7"]["para"], 1600); self.assertEqual(L.decisoes_vespera(self.par, iv, HOJE, d, d), {})

    def test_vespera_registrada_a_primeira_decisao_vale_e_a_passada_sai(self):
        g = {"vespera": {"2027-03-01": {"vendidas": 1}, "2027-03-02": {"vendidas": 6}}}
        g = L.registrar(g, [], "2027-03-02T11:00:00Z", {"2027-03-02": {"vendidas": 5}, "2027-03-03": {"vendidas": 2}}, "2027-03-02T10:54:00Z")
        self.assertEqual(g["vespera"], {"2027-03-02": {"vendidas": 6}, "2027-03-03": {"vendidas": 2}})
        self.assertEqual((g["lido_em"], g["gravado_em"]), ("2027-03-02T10:54:00Z", "2027-03-02T11:00:00Z"))

    def test_rotina_passa_a_noite_de_hoje_so_com_preco_de_vespera(self):
        """A suíte que cancela no dia da chegada recebe o degrau: a rotina leve ignorava a noite de hoje (revisão de 02/01)."""
        import tempfile
        from unittest import mock
        import comum
        import rotina
        ds, am = HOJE.isoformat(), (HOJE + dt.timedelta(1)).isoformat()
        def args(noites=None):
            visto = []
            def rodar(passos, nome, a, log):
                visto.append(a); passos.append({"ok": False, "fim": ""})
            with tempfile.TemporaryDirectory() as t, mock.patch.object(rotina, "rodar", rodar), \
                    mock.patch.object(comum, "carregar_quartos", lambda: self.cfg):
                rotina.lista_dono_md([], t, HOJE, "inv", noites)
            return " ".join(visto[-1]) if visto else ""
        self._vespera(HOJE)
        x = args({"Afrodite": [ds], "VK7": [ds]})
        self.assertIn(f"--de {ds} --ate {ds}", x); self.assertIn(f"Afrodite={ds}", x); self.assertNotIn("VK7", x)
        self.assertIn(f"--de {ds}", args()); self.assertIn("--hoje-so-vespera", args())
        self.par["vespera"] = []
        self.assertEqual(args({"Afrodite": [ds], "VK7": [ds]}), ""); self.assertIn(f"--de {am}", args())

    def test_validador_recusa_o_preco_de_vespera_antes_da_vespera(self):
        from validar_plano import Validador
        self._vespera(HOJE)
        it = {"tipo": "data", "quarto": "Q7", "data": (HOJE + dt.timedelta(2)).isoformat(), "min_price": 763.2, "max_price": 763.2,
              "preco_antes": 1200.0, "excecao": "dono", "ordem_id": "x-vespera", "motivo": "teste"}
        for hoje, erra in ((HOJE, True), (HOJE + dt.timedelta(1), False), (HOJE + dt.timedelta(2), False)):
            v = Validador(self.cfg, hoje, {}, ordens={}); v.validar([dict(it)])
            self.assertEqual(any("só vai de D1 a D0" in e for e in v.erros), erra)

    def test_hoje_so_com_preco_de_vespera(self):
        ds, *_ = self._vespera(HOJE); iv = inv(1600, {"Q7": 7}); iv["Afrodite"][ds]["price1"] = 3300
        dec = {ds: {"vendidas": 6, "esgotadas": ["Afrodite"]}}
        x = self.plano(iv, HOJE, HOJE, hoje_so_vespera=True, decisoes=dec)
        self.assertEqual(list(x), [("Afrodite", ds)])
        self.par["vespera"] = []
        self.assertEqual(self.plano(iv, HOJE, HOJE, hoje_so_vespera=True), {})

    def test_vespera_ordem_na_tela_com_o_desconto_da_moinhos_e_piso_do_dono(self):
        """Em 03/01 a Moinhos tem 15% a mais de desconto: o enviado dela passa o da Panorâmica II e a tela fica na ordem."""
        d = HOJE + dt.timedelta(1); ds, lo, _ = self._vespera(d)
        f = L.fator_tela(self.par, "Q7", ds)
        self.par["ritmo"][0]["promo_ultima_hora"] = {"Q7": {"dias": 3, "fator": f * 0.85}}
        self.cfg["limites_seguranca"]["piso_vitrine_semana_suites"] = 500
        it = [i for i in self.plano(inv(1600), d, d).values() if i["quarto"] in L.RECANTO]
        self.assertEqual([i["ordem_id"] for i in it], ["x-vespera"] * 4)
        tela = [i["min_price"] * (f * 0.85 if i["quarto"] == "Q7" else L.fator_tela(self.par, i["quarto"], ds)) for i in it]
        self.assertEqual(tela, sorted(tela)); self.assertGreater(it[0]["min_price"], it[1]["min_price"])
        for t, q in zip(tela, L.RECANTO):
            self.assertAlmostEqual(t, lo[q], delta=10)
            self.assertGreaterEqual(t, lo[q] - 0.01)
        self.assertIn("Véspera do Recanto", it[0]["motivo"])

    def test_ritmo_venda_nova_nao_baixa_preco(self):
        self._ritmo()
        alto, ds = inv(1900), SEG.isoformat()
        self.assertNotIn(("VK7", ds), self.plano(alto, so={"VK7": {ds}}))
        self.assertIn(("VK7", ds), self.plano(alto, so={"VK7": {ds}}, cancelou={"VK7": {ds}}))

    def _reavalia(self):
        self._ritmo(de="2027-03-01", ate="2027-03-31", precos=[{**self._ritmo()["precos"][0], "ate": "2027-03-31"}])
        self.par["vespera"], self.par["reavalia_leve"] = [], {"quartos": list(L.RECANTO), "dias": [2, 7], "de": "2027-03-01", "ate": "2027-03-31"}

    def test_reavalia_as_irmas_do_recanto_na_rotina_leve(self):
        """Dono, 02/01/2027: "ajustes de forma mais rapida". A venda de uma suíte refaz as outras na mesma rodada."""
        self._reavalia()
        d5, d3 = HOJE + dt.timedelta(7), HOJE + dt.timedelta(3)  # segunda (D7) e quinta (D3)
        i = inv(1300, {"Q7": 1, "Q2": 1, "Double": 1})
        so = {"Q7": {d5.isoformat(), d3.isoformat()}, "VK7": {d5.isoformat()}}
        p = self.plano(i, HOJE, d5, so=so, reavalia=True)
        self.assertTrue({(q, d5.isoformat()) for q in ("Q7", "Q2", "Double", "Afrodite")} <= set(p))
        for q in ("Q2", "Double", "Afrodite"):                                 # um passo de 10% por rodada (ou o mínimo do anúncio)
            self.assertLessEqual(p[(q, d5.isoformat())]["min_price"], max(1300 * 1.1, self.cfg["por_curto"][q]["min"]) + 20)
            self.assertNotIn((q, d3.isoformat()), p)                            # última hora: sem venda nela, não sobe
        self.assertNotIn(("VK2", d5.isoformat()), p); self.assertNotIn(("Balcony", d5.isoformat()), p)
        self.assertEqual({q for q, _ in self.plano(i, HOJE, d5, so=so) if q in L.RECANTO}, set())  # sem a opção, a de cima parada segura até quem vendeu

    def test_reavalia_desce_so_com_cancelamento_na_casa(self):
        self._reavalia()
        d = HOJE + dt.timedelta(3); ds = d.isoformat()
        alto = inv(1900)
        self.assertEqual(self.plano(alto, d, d, so={}, reavalia=True), {})
        p = self.plano(alto, d, d, so={"Double": {ds}}, cancelou={"Double": {ds}}, reavalia=True)
        self.assertTrue({"Q7", "Q2", "Double"} <= {q for q, _ in p} <= set(L.RECANTO))
        self.assertTrue(all(x["min_price"] < 1900 for x in p.values()))

    def test_reavalia_so_domingo_a_quinta_e_na_janela(self):
        self._reavalia()
        f = lambda k: L.reavalia_da_noite(self.par, HOJE + dt.timedelta(k), k)
        self.assertEqual([k for k in range(12) if f(k)], [2, 3, 6, 7])          # quarta, quinta, domingo, segunda
        self.par["ritmo"] = []
        self.assertEqual(f(2), set())

    def test_rotina_leve_reavalia_mesmo_sem_movimento_e_nao_decide_a_vespera(self):
        import tempfile
        from unittest import mock
        import comum
        import rotina
        self._reavalia(); visto = []
        def rodar(passos, nome, a, log):
            visto.append(" ".join(a)); passos.append({"ok": False, "fim": ""})
        with tempfile.TemporaryDirectory() as t, mock.patch.object(rotina, "rodar", rodar), mock.patch.object(comum, "carregar_quartos", lambda: self.cfg):
            rotina.lista_dono_md([], t, HOJE, "inv", {})
            self.assertIn("--reavalia", visto[-1]); self.assertNotIn("--noites", visto[-1])
            self.assertIn(f"--ate {(HOJE + dt.timedelta(7)).isoformat()}", visto[-1])
            rotina.lista_dono_md([], t, HOJE, "inv")
            self.assertNotIn("--reavalia", visto[-1])
            self.par["reavalia_leve"] = None
            self.assertEqual(rotina.lista_dono_md([], t, HOJE, "inv", {}), [])

    def test_esgotada_nao_empurra_a_suite_livre_do_recanto(self):
        self._tabela()
        x = inv(1500, {"Q2": 0})
        x["Q2"][SEG.isoformat()]["price1"] = 3000                          # esgotada com preço de proteção
        p = self.plano(x)
        self.assertAlmostEqual(p.get(("Double", SEG.isoformat()), {"min_price": 1500})["min_price"] * 0.5, 740, delta=25)

    def _horizontes(self):
        self.par.update(horizontes=[{"nome": "base", "ate": 60, "caminho": 0.0}, {"nome": "mediana", "ate": 120, "caminho": 1.0},
                                    {"nome": "nossa realidade", "ate": 360, "caminho": 0.25},
                                    {"nome": "base da categoria", "ate": 720, "caminho": 0.0}], teto_distante=0.2,
                        passo_depois_de=60, passo_distante=0.1, alta_so_sobe=[], horizonte_por_data=[])

    def test_horizontes_do_dono(self):
        # dono, 18/12: "120 dias (mediana) 360 dias (nossa realidade atual) 720 dias (valores de base de mercado)"
        self._horizontes()
        v = [200 * i for i in range(1, 11)]
        a = lambda dias, livres=7, ocup=0.0: L.alvo_publico(self.par, "VK7", v, livres, ocup, dias)[0]
        self.assertAlmostEqual(a(60), 380)
        self.assertAlmostEqual(a(61), 1122)
        self.assertAlmostEqual(a(120), 1122)
        self.assertAlmostEqual(a(121), 380 + 0.25 * (1122 - 380))
        self.assertAlmostEqual(a(361), 380)
        self.assertAlmostEqual(a(200, 2.1, 0.7), 1122)  # venda leva à mediana em qualquer horizonte
        self.assertEqual(L.horizonte(self.par, 900)["caminho"], 0.0)

    SAZ = {"ref": {t: {"estadia": ["2027-03-09", "2027-03-10"], "hidro": {str(i): 200 * i * k for i in range(1, 11)},
                       "sem_hidro": {str(i): 100 * i * k for i in range(1, 11)}} for t, k in (("semana", 1), ("fds", 1.5))},
           "indice": {t: {str(m): {"indice": 1.5 if m == 7 else 1.0} for m in range(1, 13)} for t in ("semana", "fds")},
           "eventos": [{"nome": "9 de Julho", "de": "2027-07-08", "ate": "2027-07-10", "indice": 1.2}], "crescimento": {"2028": 1.05}}

    def test_regua_sazonal_mes_evento_e_ano(self):
        r = lambda *d: L.regua_sazonal(self.SAZ, self.cfg, dt.date(*d))
        self.assertAlmostEqual(r(2027, 7, 13)["hidro"][1], 300)
        self.assertAlmostEqual(r(2028, 7, 18)["hidro"][1], 315)
        self.assertAlmostEqual(r(2027, 7, 8)["hidro"][1], 300 * 1.2)   # quinta de feriado: o que o evento mede
        self.assertAlmostEqual(r(2027, 7, 9)["hidro"][1], 300 * 1.5)   # sexta: nunca abaixo do fim de semana do mês
        self.assertAlmostEqual(r(2027, 7, 13)["sem_hidro"][2], 300)

    def test_plano_de_longe_usa_a_regua_sazonal_e_feriado_nao_desce(self):
        self._horizontes()
        d, fer = dt.date(2027, 8, 10), dt.date(2027, 9, 4)
        i = {q: {x.isoformat(): {"numAvail": u, "price1": 9000} for x in (d, fer)} for q, u in L.UNIDADES.items()}
        k = dict(hoje=HOJE, sem_limite=True, saz=self.SAZ)
        p = self.plano(i, d, d, **k)[("VK7", "2027-08-10")]
        self.assertAlmostEqual(p["min_price"] * 0.5, 380 + 0.25 * (1122 - 380), delta=8)
        self.assertAlmostEqual(p["max_price"], p["min_price"] * 1.2, delta=1)
        self.assertIn("nossa realidade", p["motivo"])
        self.assertFalse({"Q7", "VK7", "VK2"} & {q for q, _ in self.plano(i, fer, fer, **k)})
        self.assertEqual(self.plano(i, d, d, hoje=HOJE, sem_limite=True), {})  # sem régua sazonal, noite não lida fica fora

    def test_pisos_do_dono_de_semana_e_fim_de_semana(self):
        cfg = carregar_quartos()
        par = cfg["parametros"]["lista_dono"]
        lim, fv = cfg["limites_seguranca"], cfg["parametros"]
        self.assertAlmostEqual(L.piso_da_noite(cfg, par, "Q7", dt.date(2027, 5, 14), "x", 141)[0],
                               lim["piso_vitrine_fds_suites"] / fv["fator_vitrine_fds"]["Recanto"])
        self.assertGreaterEqual(L.piso_da_noite(cfg, par, "VK7", dt.date(2027, 5, 11), "x", 138)[0],
                                lim["piso_vitrine_semana_suites"] / fv["fator_vitrine_semana"]["Villa"] - 1)
        self.assertGreater(L.piso_da_noite(cfg, par, "Afrodite", dt.date(2027, 5, 14), "x", 141)[0], 2500)

    def test_passo_depois_de_60_dias(self):
        self._horizontes()
        self.par.update(passo_depois_de=60, passo_distante=0.1, alta_so_sobe=[7], horizonte_por_data=[])
        self.par["base"]["nivel"]["VK7"] = 1.2
        d, jul = dt.date(2027, 9, 14), dt.date(2027, 7, 13)
        def vk7(preco, dia=d, **k):
            i = {q: {dia.isoformat(): {"numAvail": u, "price1": preco if q == "VK7" else 1}} for q, u in L.UNIDADES.items()}
            p = self.plano(i, dia, dia, hoje=HOJE, saz=self.SAZ, so={"VK7": {dia.isoformat()}} if k.pop("so", 0) else None, **k)
            return (p.get(("VK7", dia.isoformat())) or {}).get("min_price")
        # alvo = 456 + 0,25 × (1122 − 456) = R$ 622 ao hóspede = 1.245 enviados; base da lista = R$ 380 = 760
        self.par["abaixo_do_minimo"] = []
        self.cfg["por_curto"]["VK7"]["min"] = 1
        self.cfg["por_curto"]["VK7"]["min_referencia"] = 1
        self.assertAlmostEqual(vk7(500), 760, delta=10)     # abaixo da base: vai à base na hora
        self.assertAlmostEqual(vk7(1000), 1100, delta=10)   # acima dela: um passo de 10%
        self.assertAlmostEqual(vk7(2000), 1800, delta=10)   # desce também em passo
        self.assertIsNone(vk7(2000, jul))                   # na alta não desce
        self.assertIsNone(vk7(1000, fundo={120}))           # fora da revisão funda não mexe
        self.assertAlmostEqual(vk7(1000, fundo=set(), so=1), 1100, delta=10)  # com venda, mexe
        # 24/12: a Mansão de 21-22/05/2027 foi cancelada e o plano subiu mais um passo; cancelamento só desce
        so_saiu = {"VK7": {d.isoformat()}}
        self.assertIsNone(vk7(1000, fundo=set(), so=1, cancelou=so_saiu))
        self.assertAlmostEqual(vk7(2000, fundo=set(), so=1, cancelou=so_saiu), 1800, delta=10)
        self.assertEqual(L.fundo_do_dia(dt.date(2027, 1, 4)), {120, 360, 720})
        self.assertEqual(L.fundo_do_dia(dt.date(2026, 12, 28)), {120})
        self.assertEqual(L.fundo_do_dia(dt.date(2026, 12, 24)), set())

    def test_premio_da_afrodite(self):
        self.assertEqual([L.premio_afrodite(dt.date(2027, 2, 10), "semana"), L.premio_afrodite(dt.date(2027, 2, 12), "fds"),
                          L.premio_afrodite(dt.date(2027, 3, 12), "fds"), L.premio_afrodite(dt.date(2027, 2, 10), "semana", 7)],
                         [1.20, 1.15, 1.05, 1.05])

    def test_rampa_da_mediana_ate_a_base(self):
        self.par["horizontes"] = [{"nome": "mediana", "ate": 120, "caminho": 1.0, "rampa": [60, 90]}]
        self.assertEqual([round(L.horizonte(self.par, x)["caminho"], 2) for x in (60, 75, 90, 120)], [0.0, 0.5, 1.0, 1.0])

    def test_registrar_e_ordem_com_precos_em_arquivo(self):
        import json, pathlib, tempfile
        from ordens import carregar_ordens
        g = L.registrar({"precos": {"2027-02-01": {"Q7": 1.0}}}, [{"data": "2027-01-25", "quarto": "VK7", "min_price": 900}], "x")
        self.assertEqual(list(g["precos"]), ["2027-01-25", "2027-02-01"])
        with tempfile.TemporaryDirectory() as t:
            (pathlib.Path(t) / "g.json").write_text(json.dumps(g))
            o = {"id": "a", "de": "2027-01-30", "ate": "2027-12-31", "precos_enviados_em": "g.json"}
            (pathlib.Path(t) / "ordens.json").write_text(json.dumps({"ordens": [o]}))
            self.assertEqual(carregar_ordens(pathlib.Path(t) / "ordens.json")["a"]["precos_enviados"], {"2027-02-01": {"Q7": 1.0}})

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
            f.seek(0); f.truncate()  # a venda que entrou entre a leitura e a gravação conta (Panorâmica II, 02/01/2027 15:21Z)
            json.dump({"gravado_em": "2026-12-23T22:30:00Z", "lido_em": "2026-12-23T21:20:00Z"}, f); f.flush()
            self.assertEqual(rotina.depois_da_lista(m, f.name), m[1:])

    def test_cancelamento_sem_hora_usa_a_hora_da_alteracao(self):
        import beds24
        b = {"id": 1, "roomId": 722813, "status": "cancelled", "arrival": "2026-12-23", "departure": "2026-12-26", "price": 0,
             "bookingTime": "2026-11-02T12:40:00Z", "cancelTime": None, "modifiedTime": "2026-12-24T00:43:00Z"}
        m = beds24.movimento_de([b], "2026-12-23T23:15:00Z")[0]
        self.assertEqual((m["tipo"], m["cancelada_em"]), ("cancelada", "2026-12-24T00:43:00Z"))
        self.assertEqual(beds24.movimento_de([dict(b, cancelTime="2026-12-20T10:00:00Z")], "2026-12-23T23:15:00Z")[0]["tipo"], "alterada")
        self.assertIsNone(beds24.movimento_de([dict(b, status="new")], "2026-12-23T23:15:00Z")[0]["cancelada_em"])

    def test_desconto_da_booking_so_muda_a_tela(self):
        antes = self.plano(inv(), SEX, SEX)
        self.par["fator_tela_por_data"] = [{"quarto": "Q7", "de": "2027-03-19", "ate": "2027-03-19", "fator": 0.4}]
        self.assertEqual(L.fator_tela(self.par, "Q7", "2027-03-19"), 0.4)
        self.assertEqual(L.fator_tela(self.par, "Q7", "2027-03-20"), L.fator(self.par, "Q7", "2027-03-20"))
        self.assertEqual(L.fator_tela(self.par, "VK7", "2027-03-19"), 0.5)
        self.assertEqual(self.plano(inv(), SEX, SEX), antes)   # o preço enviado não compensa o desconto

    def test_ancora_da_lista_nao_sai_para_outra_busca_enquanto_fresca(self):
        a = L.ancora(self.cfg, LISTA, precos(), {"noites": {}, "por_tipo": {}}, SEG, SEX)
        x = a["noites"]["2027-03-19"]
        self.assertEqual((x["n"], x["max"]), (10, 2000))
        outra = {"p50_medido": True, "comparaveis": True, "n": 60, "busca_em": "2027-03-05"}
        self.assertFalse(ancora_mercado.substitui(outra, x, dt.date(2027, 3, 5), 10))
        self.assertTrue(ancora_mercado.substitui(outra, x, dt.date(2027, 4, 5), 10))


if __name__ == "__main__":
    unittest.main()
