import datetime as dt
import json
import os
import tempfile
import unittest

import escopo_lotacao as e
import plano_vigor

H = dt.date(2026, 12, 22)
CURVA = {"curvas": {p: {t: [0.6] * 75 for t in ("sem", "dom", "fds")} for p in ("Recanto", "Villa")}}


def noite(livres, mn=1, mx=7, ov="none", preco=1000):
    return {"numAvail": livres, "minStay": mn, "maxStay": mx, "override": ov, "price1": preco}


def inv(regra=lambda q, d: noite(plano_vigor.UNIDADES[q]), dias=12):
    return {q: {(H + dt.timedelta(k)).isoformat(): regra(q, H + dt.timedelta(k)) for k in range(dias)}
            for q in plano_vigor.UNIDADES}


def natal(q, d):
    """23-24/12 como estava em 22/12: só o 23→25 cabe."""
    s, u = d.isoformat(), plano_vigor.UNIDADES[q]
    if s == "2026-12-23":
        return noite(u, 2, 2)
    if s == "2026-12-24":
        return noite(u, 2, 2, "noCheckInOrCheckOut")
    return noite(u)


class TestVenda(unittest.TestCase):
    def test_natal_so_vende_23_25(self):
        i = inv(natal)
        cabem, caberiam = e.estadias_da_noite(i["Q7"], dt.date(2026, 12, 23), H)
        self.assertEqual(cabem, [(dt.date(2026, 12, 23), dt.date(2026, 12, 25))])
        self.assertEqual(len(caberiam), 5)      # 22→24, 22→25, 23→24, 23→25, 23→26
        self.assertTrue(e.travada(cabem, caberiam))
        self.assertEqual(e.venda_da_noite(i, "Recanto", dt.date(2026, 12, 23), H)["presas"], 16)

    def test_natal_aberto_nao_trava(self):
        i = inv()
        self.assertEqual(e.venda_da_noite(i, "Recanto", dt.date(2026, 12, 23), H)["presas"], 0)

    def test_sabado_comum_fechado_nao_e_trava(self):
        def r(q, d):
            return noite(3, 2, 7, "noCheckInOrCheckOut" if d.weekday() == 5 else "none")
        cabem, caberiam = e.estadias_da_noite(inv(r)["Q7"], dt.date(2026, 12, 26), H)
        self.assertEqual(len(cabem), 3)
        self.assertFalse(e.travada(cabem, caberiam))

    def test_noite_orfa_que_vende_uma_diaria_nao_trava(self):
        def r(q, d):
            return noite(1 if d == dt.date(2026, 12, 26) else 0)
        cabem, caberiam = e.estadias_da_noite(inv(r)["Q7"], dt.date(2026, 12, 26), H)
        self.assertEqual((len(cabem), len(caberiam)), (1, 1))
        self.assertFalse(e.travada(cabem, caberiam))

    def test_nao_conta_chegada_no_passado(self):
        cabem, _ = e.estadias_da_noite(inv()["Q7"], H, H)
        self.assertTrue(all(a >= H for a, _ in cabem))


class TestDecisao(unittest.TestCase):
    def test_ordem_trava_antes_do_preco(self):
        self.assertEqual(e.decidir(0.3, 0.2, 10, 9, 2000, 900)[0], "travada")
        self.assertEqual(e.decidir(0.3, 0.2, 10, 0, 2000, 900)[0], "cara")
        self.assertEqual(e.decidir(0.3, 0.2, 10, 0, 800, 900)[0], "conversão")
        self.assertEqual(e.decidir(0.3, 0.2, 10, 0, 800, None)[0], "atrás")

    def test_corte_so_com_tudo_atras_e_fora_de_ordem_e_de_fds_protegido(self):
        self.assertEqual(e.decidir(0.3, 0.95, 10, 0, 2000, 900)[0], "no escopo")          # curva no ritmo: não corta
        self.assertEqual(e.decidir(0.3, 0.2, 10, 0, 980, 900)[0], "conversão")            # dentro do prêmio de 10%
        self.assertEqual(e.decidir(0.3, 0.2, 10, 0, 2000, 900, ordem="x")[0], "cara com ordem")
        self.assertEqual(e.decidir(0.3, 0.2, 10, 0, 2000, 900, protegida=True)[0], "no escopo")
        self.assertEqual(e.decidir(1.5, 1.0, 10, 0, 500, 900, hoje=True)[0], "no escopo")  # D0 nunca sobe
        self.assertEqual(e.decidir(1.5, 1.0, 10, 0, 500, 900, ordem="x")[0], "no escopo")

    def test_no_escopo_e_a_frente(self):
        self.assertEqual(e.decidir(0.9, 0.5, 10, 0, 2000, 900)[0], "no escopo")
        self.assertEqual(e.decidir(1.3, 0.95, 10, 0, 2000, 900)[0], "à frente")
        self.assertEqual(e.decidir(1.3, 0.5, 10, 0, 2000, 900)[0], "no escopo")   # curva atrás: não sobe
        self.assertEqual(e.decidir(None, 1.0, 10, 0, 2000, 900)[0], "só curva")
        self.assertEqual(e.decidir(0.1, 0.1, 0, 0, None, 900)[0], "cheia")


class TestMercado(unittest.TestCase):
    def bruto(self, n=70):
        ds = [(H + dt.timedelta(k)).isoformat() for k in range(n)]
        return {"data": {"data": {"initialize_detail": {"occupancy": {"monthly": {"period": ["2026-12"], "market_occupancy": [40]},
                "daily": {"period": ds, "market_occupancy": [50] * (n - 1) + [None], "market_occupancy_ly": [60] * n,
                          "market_occupancy_stly": [45] * n, "pickup_7_days": [5] * n}}}}}}

    def test_le_o_diario_e_nao_o_mensal(self):
        m = e.ler_mercado(self.bruto())
        self.assertEqual(len(m), 69)      # a noite sem ocupação fica fora
        self.assertEqual(m["2026-12-22"], {"ocup": 0.5, "final_ano_passado": 0.6,
                                           "mesma_antecedencia_ano_passado": 0.45, "ganho_7_dias": 0.05})
        with self.assertRaises(ValueError):
            e.ler_mercado({"data": {}})

    def test_le_o_formato_novo_e_pesa_pelo_numero_de_anuncios(self):
        ds = [(H + dt.timedelta(k)).isoformat() for k in range(3)]
        rot = ["Occupancy", "Occupancy_LY", "Occupancy_STLY", "Total_Available_Listings", "Total_Available_Listings_LY"]
        cat = lambda o, n: {"X_values": ds, "Y_values": [[[o, None, o]], [[60, 60, 60]], [[45, 45, 45]], [[n] * 3], [[n] * 3]]}
        b = {"data": {"data": {"Future Occ/New/Canc": {"Labels": rot, "Category": {
            "1": cat(40, 30), "2": cat(80, 10), "-1": cat(0, 500)}}}}}
        m = e.ler_mercado(b)
        self.assertEqual(sorted(m), [ds[0], ds[2]])     # a noite sem ocupação fica fora
        self.assertEqual(m[ds[0]], {"ocup": 0.5, "final_ano_passado": 0.6,
                                    "mesma_antecedencia_ano_passado": 0.45, "ganho_7_dias": None})

    def test_medianas_sobrevivem_a_nova_leitura_e_vencem_quando_passam(self):
        with tempfile.TemporaryDirectory() as t:
            b, s = os.path.join(t, "b.json"), os.path.join(t, "m.json")
            with open(b, "w") as f:
                json.dump(self.bruto(), f)
            self.assertEqual(e.main(["mercado", "--bruto", b, "--em", "2026-12-22", "--saida", s]), 0)
            self.assertEqual(e.main(["mediana", "--em", "2026-12-22", "--noites", "2026-12-23", "2026-12-30", "--p25", "1",
                                     "--p50", "900", "--p75", "3", "--n", "30", "--estadia", "x", "--saida", s]), 0)
            self.assertEqual(e.main(["mercado", "--bruto", b, "--em", "2026-12-24", "--saida", s]), 0)
            with open(s) as f:
                m = json.load(f)
            self.assertEqual(list(m["medianas_booking"]), ["2026-12-30"])
            self.assertNotIn("2026-12-23", m["noites"])

    def test_medir_e_markdown(self):
        mer = {"medido_em": "2026-12-22", "noites": e.ler_mercado(self.bruto()),
               "medianas_booking": {"2026-12-25": {"p50": 500}}}
        lin = e.medir(inv(natal), mer, H, CURVA, set(), {"2026-12-25": {"p50": 5000}}, {"Recanto": 0.6, "Villa": 0.65}, dias=5)
        por = {(x["noite"], x["pousada"]): x for x in lin}
        self.assertEqual(por[("2026-12-23", "Recanto")]["situacao"], "travada")
        self.assertEqual(por[("2026-12-25", "Recanto")]["situacao"], "cara")      # a mediana medida vence a âncora
        t = "\n".join(e.markdown(lin, mer, H))
        self.assertIn("Travadas (abrir antes de mexer no preço) — Recanto: 23-24/12", t)
        self.assertIn("| D1-D2 | 50% |", t)
        self.assertIn("medir de novo", "\n".join(e.markdown(lin, mer, H + dt.timedelta(9))))

    def test_mercado_quase_vazio_nao_gera_indice(self):
        mer = {"noites": {H.isoformat(): {"ocup": 0.19}}}
        self.assertIsNone(e.medir(inv(), mer, H, CURVA, set(), dias=0)[0]["indice"])


if __name__ == "__main__":
    unittest.main()
