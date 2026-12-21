import datetime as dt
import unittest

import revisao_horizontes as rh
from comum import carregar_quartos

HOJE = dt.date(2026, 12, 18)
CFG = carregar_quartos()
BASE = {q["curto"]: float(q["base"]) for q in CFG["quartos"]}


def noite(q, d, preco, piso=1000, alvo=1100, teto=1600, alvo_m=None, vend=0, unid=7, tipo="sem", ordem=None,
          congelada=False, pousada=None):
    data = (HOJE + dt.timedelta(days=d)).isoformat()
    return {"quarto": q, "pousada": pousada or ("Villa" if q in ("VK7", "VK2", "Balcony") else "Recanto"),
            "data": data, "d": d, "tipo": tipo, "vendidas": vend, "unidades": unid, "preco": preco,
            "piso_plano": piso, "alvo_plano": alvo, "alvo_mercado": alvo_m or alvo, "teto_plano": teto,
            "p50_publico_plano": None, "p25_mercado": None, "p50_mercado": None, "ordem": ordem, "congelada": congelada}


class TestHorizontes(unittest.TestCase):
    def test_bordas_dos_horizontes(self):
        self.assertEqual(rh.horizonte_de(0), "7")
        self.assertEqual(rh.horizonte_de(7), "7")
        self.assertEqual(rh.horizonte_de(8), "15")
        self.assertEqual(rh.horizonte_de(60), "60")
        self.assertEqual(rh.horizonte_de(61), "120")
        self.assertEqual(rh.horizonte_de(360), "360")
        self.assertEqual(rh.horizonte_de(361), "720")
        self.assertEqual(rh.horizonte_de(720), "720")
        self.assertIsNone(rh.horizonte_de(721))

    def test_revisao_funda_pela_data(self):
        self.assertEqual(rh.fundo_devido(dt.date(2026, 12, 18)), set())            # sexta
        self.assertEqual(rh.fundo_devido(dt.date(2026, 12, 21)), {"120"})          # 3ª segunda do mês
        self.assertEqual(rh.fundo_devido(dt.date(2027, 2, 1)), {"120", "360"})     # 1ª segunda de fevereiro
        self.assertEqual(rh.fundo_devido(dt.date(2027, 1, 4)), {"120", "360", "720"})  # 1ª segunda de janeiro

    def test_percentual_inteiro_arredonda_a_favor_do_limite(self):
        p, v = rh.pct_piso(1085, 954)
        self.assertGreaterEqual(v, 1085)
        p, v = rh.pct_teto(1660, 954)
        self.assertLessEqual(v, 1660)


class TestLimites(unittest.TestCase):
    def test_flutuante_acima_do_teto_ganha_teto_e_mantem_o_piso(self):
        r = rh.limites_novos(2308, 1085, 1660, 1100, False, 1087.56, None)
        self.assertEqual(r[0], 1087.56)
        self.assertEqual(r[1], 1660)

    def test_flutuante_abaixo_do_piso_ganha_piso(self):
        r = rh.limites_novos(900, 1085, 1660, 1100, False, None, None)
        self.assertEqual(r[0], 1085)
        self.assertIsNone(r[1])

    def test_dentro_da_faixa_sem_revisao_funda_nao_muda(self):
        self.assertIsNone(rh.limites_novos(1500, 1085, 1660, 1100, False, 1087.56, None))

    def test_funda_puxa_o_teto_no_maximo_10_por_cento(self):
        pn, tn, _ = rh.limites_novos(1500, 1085, 1660, 1100, True, 1087.56, None)
        self.assertAlmostEqual(tn, 1350.0)          # 1500 × 0,90; alvo × 1,10 = 1210 fica para as próximas rodadas
        self.assertGreaterEqual(pn, 1085)

    def test_teto_nunca_abaixo_do_piso_do_plano(self):
        # alvo de mercado abaixo do piso do plano (presa no piso): o teto para no piso
        pn, tn, _ = rh.limites_novos(1200, 1085, 1660, 926, True, None, None)
        self.assertGreaterEqual(tn, 1085)
        self.assertGreaterEqual(pn, 1085)

    def test_passo_fundo_menor_que_2_por_cento_nao_prende_a_noite_no_piso(self):
        # 21/12: noite a R$ 1.088 com o piso do plano em 1.087,56 e o alvo em 926 virava piso = teto = 1.087,56
        self.assertIsNone(rh.limites_novos(1088, 1087.56, 1660, 926, True, None, None))
        self.assertIsNone(rh.limites_novos(1644, 1085, 2000, 1476, True, None, None))   # teto 1.615,95: -1,7%
        # a correção diária (fora da faixa) continua valendo mesmo pequena
        self.assertIsNotNone(rh.limites_novos(1080, 1087.56, 1660, 926, False, None, None))

    def test_noite_fixa_anda_um_passo_de_preco_fixo(self):
        pn, tn, _ = rh.limites_novos(1500, 1085, 1660, 1100, True, 1500, 1500)
        self.assertEqual(pn, tn)
        self.assertAlmostEqual(pn, 1350.0)


class TestPlanoAlinhamento(unittest.TestCase):
    def plano(self, noites, fundo=frozenset({"120", "360", "720"}), regras=None):
        return rh.plano_alinhamento(CFG, noites, HOJE, set(fundo), regras)

    def test_ate_60_dias_nada_entra(self):
        itens, _ = self.plano([noite("Q7", 60, 2308, teto=1660)])
        self.assertEqual(itens, [])

    def test_ordens_congeladas_feriados_e_esgotadas_ficam_fora(self):
        ns = [noite("Q7", 90, 2308, teto=1660, ordem="dono-x"),
              noite("Q2", 90, 2308, teto=1660, congelada=True, unid=2),
              noite("Double", 91, 2308, teto=1660, tipo="fer", unid=6),
              noite("VK7", 92, 2308, teto=1660, vend=7)]
        itens, fora = self.plano(ns)
        self.assertEqual(itens, [])
        self.assertEqual({f["motivo"].split(" ")[0] for f in fora}, {"ordem", "noite", "feriado", "esgotada"})

    def test_noite_vendida_nao_recebe_passo_da_revisao_funda(self):
        itens, _ = self.plano([noite("VK7", 90, 1500, piso=839, teto=2000, alvo=1100, vend=1)])
        self.assertEqual(itens, [])
        # mas a correção diária (fora da faixa) vale para ela
        itens, _ = self.plano([noite("VK7", 90, 2500, piso=839, teto=2000, alvo=1100, vend=1)])
        self.assertEqual(len(itens), 1)
        self.assertLessEqual(itens[0]["max_price"], 2000)

    def test_moinhos_acima_da_panoramica_ii_ganha_teto_nela(self):
        ns = [noite("Q7", 150, 2308, piso=1085, teto=1660), noite("Q2", 150, 1094, piso=1085, teto=1700, unid=2),
              noite("Double", 150, 1517, piso=1085, teto=1800, unid=6)]
        itens, _ = self.plano(ns, fundo=set())
        q7 = [i for i in itens if i["quarto"] == "Q7"][0]
        self.assertLessEqual(q7["max_price"], 1094)
        self.assertFalse([i for i in itens if i["quarto"] == "Q2"])   # a Panorâmica II não sobe por causa da Moinhos

    def test_mansao_acompanha_a_king_spa_pela_regra_g_com_trava(self):
        ns = [noite("VK7", 100, 1632, piso=1314, teto=1600, alvo=1476),
              noite("VK2", 100, 1556, piso=1314, teto=2000, alvo=1476, unid=2),
              noite("Balcony", 100, 873, piso=690, teto=1500, alvo=1200, unid=6)]
        itens, _ = self.plano(ns, fundo=set())
        b = [i for i in itens if i["quarto"] == "Balcony"][0]
        self.assertTrue(b.get("regra_g_trava"))
        self.assertLessEqual(b["min_price"], 873 * 1.05 + BASE["Balcony"] * 0.01 + 1)
        ks = min(i["min_price"] for i in itens if i["quarto"] == "VK7")
        self.assertLessEqual(b["max_price"], 0.90 * ks + 0.5)

    def test_itens_levam_a_ordem_e_o_horizonte(self):
        itens, _ = self.plano([noite("Q7", 400, 2308, piso=1085, teto=1660)], fundo=set())
        self.assertEqual(itens[0]["ordem_id"], rh.ORDEM_ID)
        self.assertEqual(itens[0]["excecao"], "dono")
        self.assertEqual(itens[0]["horizonte"], "720")


class TestPlanoDeFaturamento(unittest.TestCase):
    """Dono, 21/12 ("Aplicar plano todo"): curva própria como termômetro e preço aprovado como alvo da noite."""

    def test_meta_da_janela_sai_da_curva_propria_com_a_mansao(self):
        import plano_vigor
        c = plano_vigor.carregar_curva()
        d = HOJE + dt.timedelta(days=3)                     # segunda, 21/12
        ns = [noite("VK7", 3, 900), noite("Balcony", 3, 700, unid=6)]
        self.assertAlmostEqual(rh.esperado_da_janela(c, ns), c["curvas"]["Villa"]["sem"][3], places=3)
        self.assertEqual(d.weekday(), 0)
        self.assertIsNone(rh.esperado_da_janela(c, [noite("VK7", 80, 900)]))
        med = rh.medir(CFG, ns, c)
        self.assertEqual(med["7"]["Villa"]["ocupacao"], 0.0)
        self.assertIsNone(med["120"]["Villa"]["meta"])

    def test_preco_da_ordem_mais_nova(self):
        velha = {"id": "a", "criada_em": "2026-12-10T00:00Z", "precos_enviados": {"2027-01-08": {"Q2": 1781}}}
        nova = {"id": "b", "criada_em": "2026-12-21T00:00Z", "precos_enviados": {"2027-01-08": {"Q2": 1402.95}}}
        self.assertEqual(rh.preco_da_ordem([velha, nova], "Q2", "2027-01-08"), 1402.95)
        self.assertEqual(rh.preco_da_ordem([velha, {"id": "c", "criada_em": "2026-12-22"}], "Q2", "2027-01-08"), 1781)
        self.assertIsNone(rh.preco_da_ordem([nova], "Q7", "2027-01-08"))

    def test_fim_de_semana_no_ritmo(self):
        ns = [noite("Q7", 0, 1250, vend=7, tipo="fds"), noite("Double", 0, 1500, vend=6, unid=6, tipo="fds"),
              noite("VK7", 0, 1300, vend=1, tipo="fds")]
        self.assertEqual(rh.fds_no_ritmo(ns), {(HOJE.isoformat(), "Recanto")})


class TestSinal(unittest.TestCase):
    def test_sinal_pela_meta_da_janela(self):
        m = {"noites": 7, "ocupacao": 0.34, "meta": 0.70, "status": {}, "preco": {}}
        self.assertEqual(rh.sinal("7", m), "🔴")
        m["ocupacao"] = 0.60
        self.assertEqual(rh.sinal("7", m), "🟡")
        m["ocupacao"] = 0.75
        self.assertEqual(rh.sinal("7", m), "🟢")

    def test_sinal_pela_curva_nos_horizontes_longos(self):
        m = {"noites": 60, "ocupacao": 0.02, "meta": None, "status": {"ritmo": 10, "atras": 2}, "preco": {}}
        self.assertEqual(rh.sinal("120", m), "🟢")
        m["status"] = {"ritmo": 4, "atras": 6}
        self.assertEqual(rh.sinal("120", m), "🔴")


if __name__ == "__main__":
    unittest.main()
