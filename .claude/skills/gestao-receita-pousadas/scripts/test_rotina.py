import datetime as dt
import json
import os
import tempfile
import unittest

import rotina as R

HOJE = dt.date(2026, 12, 18)


class TestNoites(unittest.TestCase):
    def test_so_cancelamento_tira_a_noite_que_vendeu_de_novo(self):
        d = lambda n: (HOJE + dt.timedelta(n)).isoformat()
        mov = [{"tipo": "cancelada", "quarto": "Balcony", "chegada": d(5), "noites": 2},
               {"tipo": "nova", "quarto": "Balcony", "chegada": d(6), "noites": 1},
               {"tipo": "alterada", "quarto": "Q7", "chegada": d(5), "noites": 1}]
        self.assertEqual(R.so_cancelamento(mov, HOJE), {"Balcony": [d(5)]})

    def test_noites_com_movimento_sem_a_saida_e_dentro_de_60_dias(self):
        mov = [{"tipo": "nova", "quarto": "Q7", "chegada": "2026-12-20", "noites": 3},
               {"tipo": "cancelada", "quarto": "Double", "chegada": "2026-12-22", "noites": 1},
               {"tipo": "nova", "quarto": "VK7", "chegada": "2027-03-01", "noites": 2},     # além de D60
               {"tipo": "nova", "quarto": "XX", "chegada": "2026-12-20", "noites": 1}]      # quarto desconhecido
        n = R.noites_com_movimento(mov, HOJE)
        self.assertEqual(n, {"Q7": ["2026-12-20", "2026-12-21", "2026-12-22"], "Double": ["2026-12-22"]})

    def test_faixas_continuas_para_o_pace(self):
        self.assertEqual(R.faixas_de_noites({"Q7": ["2026-12-20", "2026-12-21", "2026-12-23"], "VK2": ["2027-02-11"]}),
                         ["Q7=2026-12-20..2026-12-21", "Q7=2026-12-23", "VK2=2027-02-11"])

    def test_diferenca_de_inventario(self):
        a = {"Q7": {"2026-12-20": {"numAvail": 6}, "2026-12-21": {"numAvail": 4}}}
        b = {"Q7": {"2026-12-20": {"numAvail": 5}, "2026-12-21": {"numAvail": 4}}}
        self.assertEqual(R.diferenca_inventario(a, b),
                         [{"quarto": "Q7", "data": "2026-12-20", "livres_antes": 6, "livres_agora": 5}])

    def test_diferenca_de_bloqueio(self):
        # 25/12: a chegada e a saída de 26/12 foram abertas na tela e nenhuma rotina avisou
        a = {"Q7": {"2026-12-26": {"numAvail": 1, "override": "noCheckInOrCheckOut"}, "2026-12-27": {"numAvail": 6}}}
        b = {"Q7": {"2026-12-26": {"numAvail": 1, "override": "none"}, "2026-12-27": {"numAvail": 5, "override": "none"}}}
        self.assertEqual(R.diferenca_bloqueio(a, b), [{"quarto": "Q7", "data": "2026-12-26",
                                                       "antes": "noCheckInOrCheckOut", "agora": "none"}])
        self.assertEqual(R.diferenca_bloqueio(a, b, "2026-12-27"), [])
        self.assertEqual(R.diferenca_bloqueio(None, b), [])

    def test_ocupacao_do_natal_por_pousada(self):
        inv = {q: {s: {"numAvail": R.UNIDADES[q]} for s in R.NATAL} for q in R.QUARTOS}
        inv["VK7"]["2026-12-23"]["numAvail"] = 3
        inv["Double"]["2026-12-23"]["numAvail"] = 5
        lin = R.ocupacao_natal(inv)
        self.assertEqual(lin[0], {"noite": "2026-12-23", "recanto": 1, "villa": 4, "total": 5})
        self.assertEqual(lin[1]["total"], 0)


class TestSuiteEntrada(unittest.TestCase):
    """Dono, 18/12: suíte de entrada agressiva até a pousada chegar a 30% da capacidade na noite."""

    def _inv(self, noites, vend):
        inv = {q: {s: {"numAvail": R.UNIDADES[q]} for s in noites} for q in R.QUARTOS}
        for (q, s), n in vend.items():
            inv[q][s]["numAvail"] = R.UNIDADES[q] - n
        return inv

    def _ordem(self, noites, fora=None):
        return {"o": {"id": "o", "tipo": "preco_por_data", "quartos": ["Q7", "Balcony"], "de": noites[0],
                      "ate": noites[-1], "noites": noites, "noites_fora": fora or {},
                      "entrada": {"Q7": {"limiar": 5, "sem": 696.42, "fds": 1249.74},
                                  "Balcony": {"limiar": 5, "sem": 523.8, "fds": 937.02}},
                      "precos_normais": {noites[0]: {"Q7": 1212.0}}}}

    def test_pousada_a_30_por_cento_volta_ao_normal(self):
        n = ["2027-01-05", "2027-01-06"]
        # Recanto com 5 de 16 em 05/01 (2 Moinhos + 3 Panorâmica I): a Moinhos volta ao normal
        inv = self._inv(n, {("Q7", n[0]): 2, ("Double", n[0]): 3, ("Q7", n[1]): 4})
        t = R.suite_entrada(self._ordem(n), inv, HOJE)
        self.assertEqual([(x["quarto"], x["data"], x["para"], x["vendidas"]) for x in t],
                         [("Q7", "2027-01-05", "normal", 5)])
        self.assertEqual(t[0]["preco_normal"], 1212.0)
        self.assertEqual(t[0]["capacidade"], 16)

    def test_cancelamento_abaixo_de_30_volta_a_entrada(self):
        n = ["2027-01-05"]
        inv = self._inv(n, {("VK7", n[0]): 4})            # Villa com 4 de 15 (era normal)
        t = R.suite_entrada(self._ordem(n, {"Balcony": n}), inv, HOJE)
        self.assertEqual([(x["quarto"], x["para"], x["preco_entrada"]) for x in t], [("Balcony", "entrada", 523.8)])

    def test_estado_certo_sem_troca_e_noite_sem_leitura_fica_fora(self):
        n = ["2027-01-08", "2027-01-09"]                  # sexta e sábado
        inv = self._inv(n, {("VK7", n[0]): 6})            # Villa a 6 de 15 em 08/01, já normal
        del inv["VK2"][n[1]]                              # 09/01 sem leitura completa da Villa
        t = R.suite_entrada(self._ordem(n, {"Balcony": [n[0]]}), inv, HOJE)
        self.assertEqual(t, [])
        # noite passada nunca troca
        self.assertEqual(R.suite_entrada(self._ordem(["2026-12-10"]), self._inv(["2026-12-10"], {}), HOJE), [])

    def test_preco_de_fim_de_semana_e_texto(self):
        n = ["2027-01-08"]
        t = R.suite_entrada(self._ordem(n, {"Q7": n}), self._inv(n, {}), HOJE)
        self.assertEqual(t[0]["preco_entrada"], 1249.74)
        md = "\n".join(R.suite_entrada_md(t))
        self.assertIn("Moinhos 2027-01-08: pousada com 0 de 16 → entrada (R$ 1249.74", md)


class TestMontar(unittest.TestCase):
    def test_monta_a_coleta_das_respostas_cruas(self):
        with tempfile.TemporaryDirectory() as P:
            dias = [{"date": "2026-12-18", "price": 1355, "user_price": 1355, "min_stay": 2, "booking_status": "",
                     "multi_unit_occupancy": "3/7"},
                    {"date": "2027-06-01", "price": 1200, "user_price": 1200, "min_stay": 1, "booking_status": "",
                     "multi_unit_occupancy": "0/7"}]
            cru = {"success": True, "data": [{"id": "x", "last_refreshed_at": "2026-12-18T10:14:38+00:00", "data": dias}]}
            for q in R.QUARTOS:
                json.dump(cru, open(os.path.join(P, f"cal_{q}.json"), "w"))
                json.dump({"data": {"overrides": [{"date": "2026-12-18", "min_price": 42,
                                                   "min_price_type": "percent_base"}]}},
                          open(os.path.join(P, f"ov_{q}.json"), "w"))
            # Afrodite: calendário diz "Blocked" e o Beds24 diz vendida
            afro = {"success": True, "data": [{"last_refreshed_at": "t", "data": [
                {"date": "2026-12-20", "price": 1512, "user_price": -1, "min_stay": 1, "booking_status": "Blocked"}]}]}
            json.dump(afro, open(os.path.join(P, "cal_Afrodite.json"), "w"))
            res = {"summary": "s", "result": {"hoje": "2026-12-18", "fim": "2027-02-15", "modo": "completo",
                                              "rooms": {}, "contexto": {"logs": []}}}
            origem = R.montar(P, res, {"Afrodite": {"2026-12-20": {"numAvail": 0}},
                                       "Q7": {"2026-12-18": {"numAvail": 2}}})   # Beds24: 5/7 (o PriceLabs dizia 3/7)
            self.assertEqual(json.load(open(os.path.join(P, "rc_Q7.json")))["data"]["pricing_array"][0]
                             ["multi_unit_occupancy"], "5/7")
            self.assertEqual(set(origem.values()), {"cru"})
            col = json.load(open(os.path.join(P, "coleta.json")))
            self.assertEqual(len(col["rooms"]["Q7"]["days"]), 1)                 # só até o fim da coleta
            self.assertEqual(col["rooms"]["Q7"]["overrides"][0]["min_price_type"], "percent_base")
            self.assertEqual(col["contexto"], {"logs": []})
            rc = json.load(open(os.path.join(P, "rc_Q7.json")))["data"]
            self.assertEqual(len(rc["pricing_array"]), 2)                         # o longo inteiro
            self.assertEqual(rc["last_refreshed_at"], "2026-12-18T10:14:38+00:00")
            ra = json.load(open(os.path.join(P, "rc_Afrodite.json")))["data"]["pricing_array"]
            self.assertEqual(ra[0]["num_bookings"], "1")

    def test_sem_respostas_cruas_usa_a_coleta_antiga(self):
        with tempfile.TemporaryDirectory() as P:
            rooms = {q: {"listing_id": q, "last_refreshed_at": "t", "units": R.UNIDADES[q],
                         "days": [{"date": "2026-12-18", "price": 1, "user_price": 1, "min_stay": 1,
                                   "booking_status": ""}], "overrides": []} for q in R.QUARTOS}
            origem = R.montar(P, {"hoje": "2026-12-18", "fim": "2027-02-15", "rooms": rooms})
            self.assertEqual(set(origem.values()), {"coleta"})
            self.assertTrue(os.path.exists(os.path.join(P, "rc_VK2.json")))

    def test_desembrulha_a_saida_do_workflow(self):
        r = {"hoje": "h", "rooms": {}}
        self.assertIs(R.desembrulhar({"summary": "x", "result": r}), r)
        self.assertIs(R.desembrulhar(r), r)


if __name__ == "__main__":
    unittest.main()
