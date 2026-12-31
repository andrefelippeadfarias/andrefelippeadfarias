import datetime as dt
import unittest

import plano_vigor as P

HOJE = dt.date(2026, 12, 21)
CURVA = P.carregar_curva()


def inv_livre(noites):
    return {q: {s: {"numAvail": u} for s in noites} for q, u in P.UNIDADES.items()}


def vender(inv, q, s, n):
    inv[q][s]["numAvail"] -= n


class TestCurva(unittest.TestCase):
    def test_curva_completa_e_crescente_perto_da_noite(self):
        for pz in ("Recanto", "Villa"):
            for t in ("sem", "dom", "fds"):
                c = CURVA["curvas"][pz][t]
                self.assertEqual(len(c), 75)
                self.assertGreater(c[0], c[30])
                self.assertTrue(all(0 <= x <= 1 for x in c))

    def test_tipo_da_noite(self):
        self.assertEqual(P.tipo_curva(dt.date(2027, 1, 8)), "fds")    # sexta
        self.assertEqual(P.tipo_curva(dt.date(2027, 1, 10)), "dom")
        self.assertEqual(P.tipo_curva(dt.date(2027, 1, 11)), "sem")
        self.assertEqual(P.tipo_curva(dt.date(2027, 1, 11), feriado=True), "fds")

    def test_alem_do_alcance_nao_inventa(self):
        self.assertIsNone(P.esperado(CURVA, "Villa", dt.date(2027, 6, 1), 75))
        self.assertIsNone(P.esperado(CURVA, "Villa", dt.date(2027, 6, 1), -1))

    def test_alvo_por_tipo_soma_perto_da_meta_do_mes(self):
        # 30 dias: 17 de semana, 4,3 domingos e 8,7 de fim de semana
        nts = {"sem": 17.1, "dom": 4.3, "fds": 8.6}
        tot = sum(nts[t] * P.capacidade(p) * a["ocupacao"] * a["diaria"]
                  for p in ("Recanto", "Villa") for t, a in CURVA["alvo_por_tipo"][p].items())
        self.assertLess(abs(tot / CURVA["meta_mes"] - 1), 0.05)


class TestEscadaPacotes(unittest.TestCase):
    N = ["2026-12-30", "2026-12-31"]

    def ordem(self, atual=0):
        return {"id": "o", "escada_pacotes": {"pousada": "Recanto", "livres_base": {self.N[0]: 13, self.N[1]: 8},
                                              "passo": 0.05, "degrau_atual": atual, "precos_base": {"Q7": 3129.12}}}

    def inv(self, livres30, livres31):
        i = inv_livre(self.N)
        vender(i, "Q7", self.N[0], 7 if livres30 <= 9 else 16 - livres30)
        if livres30 <= 9:
            vender(i, "Double", self.N[0], 9 - livres30)
        vender(i, "Q7", self.N[1], 7)
        vender(i, "Double", self.N[1], 9 - livres31)
        return i

    def test_sem_venda_nova_nada_muda(self):
        e = P.escada_pacotes(self.ordem(), self.inv(13, 8))
        self.assertEqual((e["pacotes_novos"], e["troca"], e["precos"]["Q7"]), (0, False, 3129.12))

    def test_pacote_novo_sobe_um_degrau_por_rotina(self):
        e = P.escada_pacotes(self.ordem(), self.inv(11, 6))
        self.assertEqual((e["pacotes_novos"], e["degrau_alvo"], e["proximo_degrau"]), (2, 2, 1))
        self.assertAlmostEqual(e["precos"]["Q7"], 3285.58, places=1)

    def test_venda_so_de_uma_noite_nao_conta_como_pacote(self):
        e = P.escada_pacotes(self.ordem(), self.inv(11, 8))
        self.assertEqual((e["pacotes_novos"], e["troca"]), (0, False))

    def test_cancelamento_desce_mas_nunca_abaixo_da_base(self):
        e = P.escada_pacotes(self.ordem(atual=1), self.inv(13, 8))
        self.assertEqual((e["proximo_degrau"], e["precos"]["Q7"]), (0, 3129.12))
        e = P.escada_pacotes(self.ordem(), self.inv(14, 9))
        self.assertEqual((e["pacotes_novos"], e["proximo_degrau"]), (-1, 0))

    def test_sem_leitura_completa_nao_decide(self):
        i = self.inv(11, 6)
        del i["Q2"][self.N[1]]
        self.assertIsNone(P.escada_pacotes(self.ordem(), i))


class TestDegraus(unittest.TestCase):
    S = "2027-01-08"

    def ordem(self, atual=0):
        return {"id": "f", "noites": ["2026-12-19", self.S], "degrau_atual": {self.S: atual},
                "degraus_por_lotacao": {"pousada": "Recanto", "entrada_ordem": "e"},
                "degraus": [{"recanto_vendidas_min": 0, "Q7": 1250, "Q2": 1400, "Double": 1500},
                            {"recanto_vendidas_min": 8, "Q7": 1350, "Q2": 1510, "Double": 1620},
                            {"recanto_vendidas_min": 10, "Q7": 1450, "Q2": 1625, "Double": 1740}]}

    def test_oito_vendidas_sobem_um_degrau_e_noite_passada_sai(self):
        i = inv_livre([self.S])
        vender(i, "Q7", self.S, 6); vender(i, "Double", self.S, 4)
        d = P.degraus_lotacao(self.ordem(), i, HOJE)
        self.assertEqual(len(d), 1)
        self.assertEqual((d[0]["vendidas"], d[0]["degrau_alvo"], d[0]["proximo_degrau"]), (10, 2, 1))
        self.assertEqual(d[0]["precos"], {"Q7": 1350.0, "Q2": 1510.0, "Double": 1620.0})

    def test_moinhos_fora_da_entrada_nunca_passa_da_panoramica_ii(self):
        i = inv_livre([self.S])
        vender(i, "Q7", self.S, 5)
        ent = {"e": {"noites_fora": {"Q7": [self.S]}, "precos_normais": {self.S: {"Q7": 1603.0}}}}
        d = P.degraus_lotacao(self.ordem(), i, HOJE, ent)[0]
        self.assertEqual(d["precos"]["Q7"], 1400.0)
        self.assertLessEqual(d["precos"]["Q7"], d["precos"]["Q2"])

    def test_cancelamento_desce(self):
        d = P.degraus_lotacao(self.ordem(atual=1), inv_livre([self.S]), HOJE)[0]
        self.assertEqual((d["proximo_degrau"], d["troca"]), (0, True))


class TestAgenda(unittest.TestCase):
    def ag(self, itens, hoje):
        return P.agenda({"o": {"id": "o", "agenda": itens}}, hoje)

    def test_avisa_tres_dias_antes_no_dia_e_atrasado(self):
        it = [{"em": "2026-12-26", "acao": "rever"}]
        self.assertEqual(self.ag(it, dt.date(2026, 12, 22)), [])
        self.assertEqual(self.ag(it, dt.date(2026, 12, 23))[0]["quando"], "em 3 dia(s)")
        self.assertEqual(self.ag(it, dt.date(2026, 12, 26))[0]["quando"], "hoje")
        self.assertEqual(self.ag(it, dt.date(2026, 12, 29))[0]["quando"], "atrasado")
        self.assertEqual(self.ag([dict(it[0], feito=["2026-12-26"])], dt.date(2026, 12, 29)), [])
        self.assertEqual(self.ag([dict(it[0], ate="2026-12-28")], dt.date(2026, 12, 29)), [])

    def test_recorrentes(self):
        seg = [{"toda": 0, "acao": "medir"}]
        self.assertEqual(len(self.ag(seg, dt.date(2026, 12, 28))), 1)
        self.assertEqual(self.ag(seg, dt.date(2026, 12, 29)), [])
        dia = [{"todo_dia": True, "de": "2026-12-21", "ate": "2026-12-29", "acao": "m", "feito": ["2026-12-22"]}]
        self.assertEqual(self.ag(dia, dt.date(2026, 12, 22)), [])
        self.assertEqual(len(self.ag(dia, dt.date(2026, 12, 23))), 1)
        self.assertEqual(self.ag(dia, dt.date(2026, 12, 30)), [])


class TestFimDeSemanaProtegido(unittest.TestCase):
    H = dt.date(2027, 1, 11)                     # segunda; sexta 15 (D4) e sábado 16 (D5)

    def test_no_ritmo_fica_protegido_e_corte_sai_do_plano(self):
        ns = ["2027-01-15", "2027-01-16"]
        i = inv_livre(ns)
        vender(i, "Q7", ns[0], 7); vender(i, "Double", ns[0], 5)          # Recanto 12 de 16 na sexta
        p = P.fds_protegido(CURVA, i, self.H)
        prot = {(x["data"], x["pousada"]) for x in p if x["protegido"]}
        self.assertEqual(prot, {(ns[0], "Recanto")})
        itens = [{"quarto": "Double", "data": ns[0], "preco_antes": 1499, "min_price": 1300, "max_price": 1300},
                 {"quarto": "Double", "data": ns[0], "preco_antes": 1499, "min_price": 1620, "max_price": 1620},
                 {"quarto": "VK7", "data": ns[0], "preco_antes": 1499, "min_price": 1300, "max_price": 1300},
                 {"quarto": "Q7", "data": ns[0], "preco_antes": 1350, "min_price": 1250, "max_price": 1250, "ordem_id": "o"}]
        fica, sai = P.tirar_cortes_protegidos(itens, p)
        self.assertEqual((len(fica), sai), (3, [itens[0]]))

    def test_feriado_e_dia_de_semana_nao_entram(self):
        ns = ["2027-01-15", "2027-01-16"]
        self.assertEqual(P.fds_protegido(CURVA, inv_livre(ns), self.H, feriados=set(ns)), [])


class TestPainel(unittest.TestCase):
    def setUp(self):
        import os, sys
        sys.path.insert(0, os.path.join(P.AQUI, "painel_receita"))
        import plano_painel
        self.pp = plano_painel

    def test_receita_do_mes_so_confirmadas_sem_valor_errado(self):
        def r(ci, n, v, st="booked"):
            return {"booking_status": st, "listing_id": "350362___722805", "check_in": ci, "no_of_days": n, "rental_revenue": v}
        res = [r("2026-12-10", 2, 1000), r("2026-12-31", 2, 800), r("2026-12-12", 1, 500, "cancelled"),
               r("2026-12-20", 1, 35030)]
        tot, dias = self.pp.receita_do_mes(res, HOJE)
        self.assertEqual((tot, dias), (1400.0, 31))          # 1.000 + metade de 800; cancelada e erro de digitação fora

    def test_faixa_de_preco_e_noite_esgotada(self):
        self.assertEqual(self.pp.faixa([1250.0, 1250.4]), "R$ 1.250")
        self.assertEqual(self.pp.faixa([1654, 1778]), "R$ 1.654 a 1.778")
        self.assertEqual(self.pp.faixa([]), "—")
        inv = {"Q7": {"a": {"numAvail": 0, "price1": 9999}, "b": {"numAvail": 2, "price1": 1250}}}
        self.assertEqual(self.pp.precos_quartos(inv, ["Q7"], ["a", "b"]), "Moinhos R$ 1.250")


class TestMinimoDaAlta(unittest.TestCase):
    """Dono, 21/12: "nos meses de alta temporada nossos objetivos tem que ser ao menos 250 na villa e 300 na recanto"."""

    def test_valores_e_meses(self):
        m = CURVA["minimo_alta"]
        self.assertEqual((m["Recanto"], m["Villa"], m["meses"]), (300000, 250000, [1, 6, 7, 8, 12]))

    def test_reservadas_nao_conta_suite_fechada_a_mao(self):
        import plano_painel as pp

        def r(lid, ci, n, st="booked"):
            return {"booking_status": st, "listing_id": lid, "check_in": ci, "no_of_days": n}
        res = [r("350364___722814", "2026-12-30", 2), r("350364___722813", "2026-12-31", 1),
               r("350364___722813", "2026-12-29", 2), r("350364___722815", "2026-12-31", 1, "cancelled"),
               r("350362___722805", "2026-12-31", 1)]
        self.assertEqual(pp.reservadas(res, "Villa", "2026-12-31"), 2)
        self.assertEqual(pp.reservadas(res, "Recanto", "2026-12-31"), 1)

    def test_meta_do_mes_no_quadro(self):
        import os, sys
        sys.path.insert(0, os.path.join(P.AQUI, "painel_receita"))
        import plano_painel as pp
        from comum import carregar_quartos
        cfg = carregar_quartos()
        def meta(hoje, meses=()):
            return pp.quadro({}, {}, [], hoje, CURVA, cfg, {"Recanto": .63, "Villa": .65}, meses)
        self.assertEqual(meta(dt.date(2026, 12, 29))[0]["preco"], "R$ 550.000")
        # dono, 28/12: "alvo mínimo de R$200 mil na vila e 250 na Recanto [...] lotação de 60%", em todo mês desde janeiro
        # janeiro: "pelo menos atingir os 200 mil reais aí em cada pousada, no mínimo" (dono, 31/12)
        self.assertEqual(meta(dt.date(2027, 1, 5))[0]["preco"], "R$ 400.000")
        self.assertEqual(meta(dt.date(2027, 2, 5))[0]["preco"], "R$ 450.000")
        jan = [{"mes": "2027-01", "pousada": "Villa", "minimo_alta": 250000, "meta_receita_mes": 250000, "receita_livro": 55550,
                "diaria_necessaria": 819, "diaria_de_hoje": 556}]
        lin = meta(HOJE, jan)[1]
        self.assertEqual((lin["frente"], lin["sinal"]), ("Janeiro, meta mínima", "ruim"))
        self.assertIn("precisa render R$ 819 e hoje rende R$ 556", lin["situacao"])


class TestTexto(unittest.TestCase):
    def test_markdown_mostra_troca_e_como_gravar(self):
        o = TestEscadaPacotes()
        e = P.escada_pacotes(o.ordem(), o.inv(11, 6))
        L = "\n".join(P.markdown({"escadas": [e], "degraus": [], "agenda": [], "protegidas": []}))
        self.assertIn("2 de 8 vendidos; degrau 0 → **1**: Moinhos R$ 3.286", L)
        self.assertIn("excecao: dono", L)


if __name__ == "__main__":
    unittest.main()
