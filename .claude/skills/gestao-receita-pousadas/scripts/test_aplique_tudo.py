"""Ordem do dono de 30/11 ("Aplique tudo", dono-2026-11-30-aplique-tudo) no motor de pace (pace.py) e no validador:
decisão 5 (a escada só sobe noite no ritmo ou à frente da curva), decisão 15(a) (Regra G com trava: D0 nunca sobe, um
passo por rodada, suíte em proteção não ancora), decisão 17 (noite reaberta por cancelamento de D0 a D2 desce da proteção
à reta da escada) e C4 (reserva de lote suspeito não conta como venda para subir preço nem para a regra dos 80%).
Rodar na pasta scripts/: python3 -m unittest -q test_aplique_tudo"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import tempfile
import unittest
from datetime import date

import config_de_teste
import pace
import plano_dono as PD
from validar_plano import Validador, juntar_item_data

# 11/12: as ordens da config de teste (retrato antes de 05/12 19:00 BRT), não as do arquivo real (ordens de 05 a 10/12)
ORDENS_REAIS = config_de_teste.carregar_ordens()
_ARQUIVOS_FIXOS = None


def setUpModule():
    """11/12: os testes de linha de comando (pace.py e validar_plano.py main) leem o quartos.json e o ordens_dono.json:
    na suíte inteira, os da config de teste (bases de 07/12 e ordens de antes de 05/12), não os reais."""
    global _ARQUIVOS_FIXOS
    import contextlib
    _ARQUIVOS_FIXOS = contextlib.ExitStack()
    _ARQUIVOS_FIXOS.enter_context(config_de_teste.quartos_em_arquivo())
    _ARQUIVOS_FIXOS.enter_context(config_de_teste.ordens_em_arquivo())


def tearDownModule():
    if _ARQUIVOS_FIXOS is not None:
        _ARQUIVOS_FIXOS.close()
PLANO = {PD.ORDEM_ID: ORDENS_REAIS[PD.ORDEM_ID]}
SEM_PLANO = {k: o for k, o in ORDENS_REAIS.items() if k != PD.ORDEM_ID}  # sem o plano do dono (e a regra dos 80%)
PROTECAO = ("Proteção da noite esgotada (7/7; Regra J desligada pelo dono em 31/10): piso no p90 do mercado com hidro, "
            "R$ 1856 público = R$ 2855 enviados (busca própria); teto livre")


def row(preco, mu, mn=None, mx=None):
    """Noite do recálculo: piso no preço (salvo informado) e teto livre (R$ 5.000, salvo informado)."""
    v = int(mu.split("/")[0])
    return {"price": str(preco), "min_price": str(mn if mn is not None else preco),
            "max_price": str(mx if mx is not None else 5000), "mu_occupancy": mu if not mu.endswith("/1") else "-1",
            "num_bookings": str(v)}


def anc_semana(*noites, p25=700, p50=900, p75=1100, p90=1400, mx=1600, busca="2026-11-27"):
    return {"noites": {n: {"p25": p25, "p50": p50, "p75": p75, "p90": p90, "max": mx, "n": 19, "busca_em": busca,
                           "tipo": "semana", "p50_medido": True} for n in noites}, "por_tipo": {}}


def regra_protecao(cfg, curto, n, preco):
    """Regra por data vigente gravada pela proteção da noite esgotada (piso em percent_base, teto livre)."""
    base = float(cfg["por_curto"][curto]["base"])
    return {"date": n, "min_price": str(math.ceil(preco / base * 100 - 100)), "min_price_type": "percent_base",
            "reason": PROTECAO}


def precos_de(cfg, cals):
    """--precos do validador a partir dos calendários (preço, livres, vendidas, total)."""
    out = {}
    for q, cal in cals.items():
        for n, r in cal.items():
            v, t = pace.vendidas_total(r, cfg["por_curto"][q]["unidades"])
            out[(q, n)] = {"preco": float(r["price"]), "livres": t - v, "vendidas": v, "total": t}
    out["_meta"] = {"idade_h": {q: 1.0 for q in cals}}
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.cfg = config_de_teste.carregar()
        # os testes conferem a lógica, não a calibração do dia
        self.cfg["parametros"]["fator_publico"] = {"Recanto": 0.63, "Villa": 0.65}
        self.cfg["parametros"]["pace"]["escada_vendas"] = {"ativa": True, "p_topo": 90}
        self.passos = {"passos": []}

    def plano(self, cals, hoje, dias, anc, ordens=None, **kw):
        kw.setdefault("regra_j_ativa", False)
        return pace.plano(self.cfg, anc, cals, hoje, {} if ordens is None else ordens, self.passos, dias=dias, **kw)

    @staticmethod
    def por(res):
        return {(i["quarto"], i["data"]): i for i in res["itens"]}

    @staticmethod
    def linha(res, q, n):
        return next(x for x in res["linhas"] if x["quarto"] == q and x["data"] == n)

    def validar(self, itens, hoje, cals, res=None, protegidas=None, ordens=None, suspeitas=None):
        """O validador como na rotina: com o plano do pace (`res`), a lista `ancora_em_protecao` que vai no plano; com
        `suspeitas`, o lote suspeito (C4) que a CLI lê de dados/reservas_suspeitas.json."""
        if protegidas is None and res is not None:
            protegidas = res.get("ancora_em_protecao")
        v = Validador(self.cfg, hoje, precos_de(self.cfg, cals), ordens=ORDENS_REAIS if ordens is None else ordens,
                      protegidas=protegidas, suspeitas=suspeitas)
        v.validar(itens)
        return v


class TestDecisao5EscadaSoNoRitmo(Base):
    """Decisão 5: 'A escada só sobe noite no ritmo ou à frente da curva' (pendência escada-nao-sobe-atras-20261123)."""

    def test_escada_geral_segura_noite_atras_e_sobe_no_ritmo(self):
        hoje, n = date(2026, 12, 7), "2026-12-10"  # quinta, D3 (curva de semana: 42%)
        anc = anc_semana(n)
        for mu, st in (("0/7", "muito_atras"), ("1/7", "atras")):
            res = self.plano({"VK7": {n: row(1000, mu)}}, hoje, 4, anc)
            ln = self.linha(res, "VK7", n)
            self.assertEqual(ln["status"], st)
            self.assertGreater(ln["alvo_enviado"], 1000)       # a escada pedia subir...
            self.assertEqual(res["itens"], [])                  # ...e o preço segura
            self.assertIsNone(ln["direcao"])
            self.assertIn("decisão 5", ln["segurou"])
            self.assertIn(pace.ORDEM_APLIQUE_TUDO, ln["segurou"])
        # no ritmo (3 de 7, 43% contra 42%): a escada sobe, como antes
        res = self.plano({"VK7": {n: row(1000, "3/7")}}, hoje, 4, anc)
        self.assertEqual(self.linha(res, "VK7", n)["status"], "ritmo")
        it = self.por(res)[("VK7", n)]
        self.assertEqual(it["pace"]["direcao"], "sobe")
        self.assertGreater(it["min_price"], 1000)
        self.assertNotIn("segurou", self.linha(res, "VK7", n))

    def test_noite_atras_ainda_desce(self):
        hoje, n = date(2026, 12, 7), "2026-12-10"
        res = self.plano({"VK7": {n: row(2400, "1/7")}}, hoje, 4, anc_semana(n))
        it = self.por(res)[("VK7", n)]
        self.assertEqual(it["pace"]["direcao"], "desce")
        self.assertLess(it["min_price"], 2400)

    def test_escada_da_ordem_segura_noite_atras(self):
        """Escada da ordem (alvo_por_data com escada_vendas, dono 01/11): a reta acima do preço não sobe a noite atrás."""
        hoje, n = date(2026, 11, 1), "2026-11-10"  # terça, D9 (curva de semana ~24%)
        anc = {"noites": {n: {"p25": 286, "p50": 388, "p75": 500, "p90": 579, "max": 724, "n": 19,
                              "busca_em": "2026-10-30", "tipo": "semana", "p50_medido": True}}, "por_tipo": {}}
        ordem = {"id": "o-esc", "tipo": "alvo_por_data", "quartos": ["Q7"], "de": "2026-11-01", "ate": "2026-11-30",
                 "percentil": 50, "passo_livre": True, "noites": [n], "escada_vendas": True,
                 "pisos_enviados": {"Q7": 560}, "libera": ["abaixo_piso", "acima_15"], "ocupacao_max": 0.7,
                 "frente_ocupacao": 0.5}

        def rodar(mu, preco):
            res = self.plano({"Q7": {n: row(preco, mu, mx=preco)}}, hoje, 12, anc, ordens={"o-esc": ordem})
            return res, self.por(res).get(("Q7", n))
        # 0 de 7 a D9 (muito atrás): a reta (p50 = R$ 616) está acima de R$ 580, e o preço segura
        res, it = rodar("0/7", 580)
        self.assertIsNone(it)
        self.assertIn(self.linha(res, "Q7", n)["status"], pace.STATUS_SEM_SUBIDA)
        self.assertIn("decisão 5", self.linha(res, "Q7", n)["segurou"])
        # 2 de 7 (no ritmo): sobe pela escada da ordem, como antes
        res, it = rodar("2/7", 580)
        self.assertEqual(self.linha(res, "Q7", n)["status"], "ritmo")
        self.assertEqual(it["pace"]["direcao"], "sobe")
        self.assertTrue(it["motivo"].startswith("Escada de vendas"))

    def test_excecoes_protecao_e_coerencia_do_recanto(self):
        """Sobem mesmo com a noite atrás: a proteção da noite esgotada e a coerência obrigatória (Panorâmica I >=
        Moinhos; Afrodite acima da mais cara das outras) quando a outra suíte subiu."""
        hoje, n = date(2026, 12, 7), "2026-12-10"
        anc = anc_semana(n, p25=900, p50=1200, p75=1500, p90=1900, mx=2200)
        # proteção da esgotada: a noite cheia (7/7) recebe o piso de proteção, acima do preço de agora
        res = self.plano({"VK7": {n: row(1000, "7/7")}}, hoje, 4, anc,
                         regras={"VK7": {n: {"date": n, "min_price": "-30", "min_price_type": "percent_base"}}})
        prot = self.por(res)[("VK7", n)]
        self.assertTrue(prot["protecao"])
        self.assertGreater(prot["min_price"], 1000)
        # Recanto: a Moinhos no ritmo (3/7) sobe; a Panorâmica I atrás (1/6) segura no motor, mas a coerência a leva
        # para cima da Moinhos; a Panorâmica II (pela pousada, no ritmo) fica entre as duas; a Afrodite vai acima da
        # mais cara das outras
        cals = {"Q7": {n: row(1500, "3/7")}, "Double": {n: row(1500, "1/6")}, "Q2": {n: row(1450, "1/2")},
                "Afrodite": {n: row(1600, "0/1")}}
        res = self.plano(cals, hoje, 4, anc)
        it = self.por(res)
        self.assertEqual(self.linha(res, "Double", n)["status"], "atras")
        self.assertIn("decisão 5", self.linha(res, "Double", n)["segurou"])
        q7 = pace.efetivo(self.cfg, "Q7", float(it[("Q7", n)]["min_price"]))
        self.assertGreater(q7, 1500)
        dbl = pace.efetivo(self.cfg, "Double", float(it[("Double", n)]["min_price"]))
        self.assertGreaterEqual(dbl, q7 - 1)
        self.assertIn("Panorâmica I não fica abaixo da Moinhos", it[("Double", n)]["motivo"])
        q2 = pace.efetivo(self.cfg, "Q2", float(it[("Q2", n)]["min_price"]))
        self.assertTrue(q7 - 1 <= q2 <= dbl + 1, (q7, q2, dbl))
        self.assertGreater(float(it[("Afrodite", n)]["min_price"]), max(q7, q2, dbl))
        # revisão de 01/12: a Panorâmica I atrás da curva (pelo próprio quarto) segura e a Panorâmica II no ritmo (pela
        # pousada) sobe pelo passo de pace; a ordem do Recanto corta a Panorâmica II na Panorâmica I (antes ia a R$ 1.761,
        # efetivo R$ 1.765, acima da Panorâmica I de R$ 1.700, com o motivo dizendo "entre" as duas)
        hoje, n = date(2026, 12, 9), "2026-12-10"
        anc = anc_semana(n, p25=900, p50=1200, p75=1500, p90=1900, mx=2200)
        cals = {"Q7": {n: row(1500, "3/7")}, "Double": {n: row(1700, "2/6")}, "Q2": {n: row(1600, "1/2")},
                "Afrodite": {n: row(2500, "0/1")}}
        res = self.plano(cals, hoje, 1, anc)
        it = self.por(res)
        self.assertEqual(self.linha(res, "Double", n)["status"], "atras")
        self.assertNotIn(("Double", n), it)                                # a Panorâmica I segura em R$ 1.700
        self.assertEqual(self.linha(res, "Q2", n)["status"], "ritmo")
        q7 = pace.efetivo(self.cfg, "Q7", float(it[("Q7", n)]["min_price"]))
        q2 = pace.efetivo(self.cfg, "Q2", float(it[("Q2", n)]["min_price"]))
        self.assertTrue(q7 - 1 <= q2 <= 1700, (q7, q2))
        self.assertGreater(q2, 1600)                                       # ainda sobe, até a Panorâmica I
        self.assertLessEqual(it[("Q2", n)]["max_price"], 1700)
        self.assertIn("cortada na Panorâmica I", it[("Q2", n)]["motivo"])
        self.assertEqual(it[("Q2", n)]["pace"]["novo"], it[("Q2", n)]["min_price"])   # o ledger fica com o corte
        # a Panorâmica II que não passa da Panorâmica I não é cortada (o passo de pace fica como estava)
        cals["Double"][n] = row(2400, "2/6")
        it = self.por(self.plano(cals, hoje, 1, anc))
        self.assertNotIn("cortada", it[("Q2", n)]["motivo"])


class TestDecisao15aRegraGComTrava(Base):
    """Decisão 15(a): em D0 a Balcony nunca sobe; nas outras noites sobe no máximo um passo por rodada; suíte com
    banheira no preço de proteção não serve de âncora."""

    def villa(self, n, balcony=700, vk7=1500, mu_vk7="3/7", mu_vk2="2/2"):
        return {"VK7": {n: row(vk7, mu_vk7)}, "VK2": {n: row(1500, mu_vk2)}, "Balcony": {n: row(balcony, "0/6",
                                                                                                mx=balcony)}}

    def test_d0_balcony_nunca_sobe(self):
        n = "2026-12-10"
        cals = self.villa(n, vk7=2000)
        res = self.plano(cals, date(2026, 12, 10), 0, anc_semana(n))
        self.assertNotIn(("Balcony", n), self.por(res))                 # a Regra G pedia ~R$ 1.300: segura em D0
        self.assertEqual([t["trava"] for t in res["regra_g_travas"]], ["d0"])
        # a King Spa 7 desce em D0 (muito atrás) e a Balcony fica: o validador aceita, com aviso da trava
        self.assertEqual(self.por(res)[("VK7", n)]["pace"]["direcao"], "desce")
        v = self.validar(res["itens"], date(2026, 12, 10), cals)
        self.assertEqual(v.erros, [])
        self.assertTrue(any("trava da Regra G" in a and "D0" in a for a in v.avisos), v.avisos)
        # D1: a Balcony sobe, mas um passo só (pmax de D0-D3: 20%)
        res = self.plano(cals, date(2026, 12, 9), 1, anc_semana(n))
        b = self.por(res)[("Balcony", n)]
        self.assertGreater(b["min_price"], 700)
        self.assertLessEqual(b["min_price"], 700 * 1.20 + 0.01)
        self.assertEqual(b["min_price"], b["max_price"])
        self.assertIn("20%", b["regra_g_trava"])

    def test_um_passo_por_rodada(self):
        n = "2026-12-20"  # domingo, D10 (pmax 10%)
        hoje = date(2026, 12, 10)
        cals = self.villa(n, mu_vk7="2/7", mu_vk2="2/2")   # a King Spa 2 esgotada: a referência é a King Spa 7
        res = self.plano(cals, hoje, 10, anc_semana(n))
        b = self.por(res)[("Balcony", n)]
        self.assertLessEqual(b["min_price"], 700 * 1.10 + 0.01)
        self.assertGreater(b["min_price"], 700)
        self.assertIn("10%", b["regra_g_trava"])
        self.assertIn(pace.ORDEM_APLIQUE_TUDO, b["motivo"])
        self.assertEqual([t["trava"] for t in res["regra_g_travas"]], ["um_passo"])
        # o validador, com a King Spa 7 no plano (referência do plano): a Balcony abaixo da faixa com a trava no item é
        # aviso; sem a trava, ou com a trava e descendo abaixo do preço de antes, ERRO
        vk7 = self.por(res).get(("VK7", n)) or {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500,
                                                  "motivo": "teste"}
        com = [b, vk7]
        v = self.validar(com, hoje, cals)
        self.assertEqual(v.erros, [])
        self.assertTrue(any("trava da Regra G" in a for a in v.avisos), v.avisos)
        sem = [{k: x for k, x in b.items() if k != "regra_g_trava"}, vk7]
        self.assertTrue(any("Regra G" in e for e in self.validar(sem, hoje, cals).erros))
        desce = [dict(b, min_price=650, max_price=650), vk7]
        self.assertTrue(any("Regra G" in e for e in self.validar(desce, hoje, cals).erros))
        # o plano inteiro do motor passa no validador
        self.assertEqual(self.validar(res["itens"], hoje, cals).erros, [])
        # perto da faixa (um passo basta): vai à faixa da Regra G, sem trava
        cals = self.villa(n, balcony=1250, mu_vk7="2/7", mu_vk2="2/2")
        res = self.plano(cals, hoje, 10, anc_semana(n))
        ref = pace.efetivo(self.cfg, "VK7", float(self.por(res)[("VK7", n)]["min_price"])) \
            if ("VK7", n) in self.por(res) else 1500.0
        b = self.por(res).get(("Balcony", n))
        preco_b = float(b["min_price"]) if b else 1250.0
        self.assertNotIn("regra_g_trava", b or {})
        self.assertTrue(0.95 * 0.9 * ref <= preco_b <= 0.9 * ref + 13.7, (preco_b, ref))
        self.assertEqual(res["regra_g_travas"], [])

    def test_trava_so_vai_ao_relatorio_quando_muda_a_balcony(self):
        """Revisão de 01/12: a trava entra em `regra_g_travas` (relatório) só quando muda a Balcony: item gravado com a
        trava, item removido ou subida da Regra G que a trava segurou. Balcony já na faixa do validador, sem item: nada."""
        # D0, Balcony na faixa (R$ 1.283 = 85,5% da King Spa 7 de R$ 1.500) fora do % inteiro da base: a Regra G pediria
        # o degrau de cima (R$ 1.308), a trava de D0 segura, mas a noite já estava na faixa e fica sem item
        n = "2026-12-10"
        cals = {"VK7": {n: row(1500, "3/7")}, "VK2": {n: row(1600, "1/2")}, "Balcony": {n: row(1283, "0/6")}}
        tg = []
        self.assertEqual(pace.coerencia(self.cfg, cals, {}, [], date(2026, 12, 10), {}, travas_g=tg), [])
        self.assertEqual(tg, [])
        # D37 com a King Spa no plano do dono (a Regra G vai ao alvo, 90%): pmax de 5% não chega lá, mas a Balcony está na
        # faixa (85,6%) e fica sem item; o relatório não pode dizer "Balcony R$ 5.990 → R$ 6.287"
        n = "2027-01-16"
        cals = {"VK7": {n: row(7000, "3/7")}, "VK2": {n: row(7500, "1/2")}, "Balcony": {n: row(5990, "0/6")}}
        tg = []
        its = pace.coerencia(self.cfg, cals, {}, [], date(2026, 12, 10), {}, travas_g=tg,
                             plano_finais={("VK7", n): 7000.0, ("VK2", n): 7500.0})
        self.assertEqual((its, tg), ([], []))
        # a mesma noite com a Balcony abaixo da faixa: item com a trava, e a trava no relatório
        cals["Balcony"][n] = row(5000, "0/6")
        tg = []
        its = pace.coerencia(self.cfg, cals, {}, [], date(2026, 12, 10), {}, travas_g=tg,
                             plano_finais={("VK7", n): 7000.0, ("VK2", n): 7500.0})
        self.assertEqual([t["trava"] for t in tg], ["um_passo"])
        self.assertEqual(its[0]["min_price"], tg[0]["novo"])
        self.assertIn("regra_g_trava", its[0])

    def test_regra_dos_80_em_d0_nao_sobe(self):
        """Revisão de 01/12 ("em D0 a Balcony nunca sobe"): a regra dos 80% (mercado do quarto sem banheira) também não
        sobe a Balcony em D0; desce como sempre, e de D1 em diante sobe."""
        n = "2026-12-10"
        cals = {"VK7": {n: row(1500, "6/7")}, "VK2": {n: row(1500, "2/2")}, "Balcony": {n: row(500, "0/6")}}
        res = self.plano(cals, date(2026, 12, 10), 0, anc_semana(n), ordens=PLANO)
        self.assertNotIn(("Balcony", n), self.por(res))                    # o mercado (R$ 686) fica para D1
        t = [x for x in res["regra_g_travas"] if x["data"] == n]
        self.assertEqual([(x["trava"], x["atual"], x["novo"]) for x in t], [("d0", 500.0, None)])
        self.assertGreater(t[0]["regra_80"], 500)
        v = self.validar(res["itens"], date(2026, 12, 10), cals, res)
        self.assertEqual(v.erros, [])
        # D1: sobe ao mercado, como antes
        res = self.plano(cals, date(2026, 12, 9), 1, anc_semana(n), ordens=PLANO)
        b = self.por(res)[("Balcony", n)]
        self.assertIn("regra dos 80%", b["motivo"])
        self.assertGreater(b["min_price"], 500)
        # D0 acima do mercado: desce, como antes
        cals["Balcony"][n] = row(1300, "0/6")
        res = self.plano(cals, date(2026, 12, 10), 0, anc_semana(n), ordens=PLANO)
        b = self.por(res)[("Balcony", n)]
        self.assertIn("regra dos 80%", b["motivo"])
        self.assertLess(b["min_price"], 1300)
        self.assertEqual(res["regra_g_travas"], [])

    def caso_2811(self, hoje, regras=True):
        """28/11: Balcony 29/11 (0/6 a R$ 686) com a King Spa 7 reaberta na proteção p90 (R$ 2.856) e a King Spa 2
        esgotada. Antes da decisão 15(a), a Regra G levava a Balcony a R$ 2.464 (90% da King Spa 7)."""
        n = "2026-11-29"
        cals = {"VK7": {n: row(2856, "6/7", mn=2856)}, "VK2": {n: row(2400, "2/2", mn=2400)},
                "Balcony": {n: row(686, "0/6", mx=686)}}
        rg = {"VK7": {n: regra_protecao(self.cfg, "VK7", n, 2856)}} if regras else {}
        anc = anc_semana(n, p25=400, p50=548, p75=800, p90=1856, mx=2400)
        return n, cals, self.plano(cals, hoje, (date(2026, 11, 29) - hoje).days, anc, regras=rg)

    def test_suite_em_protecao_nao_ancora_caso_de_28_11(self):
        # o caso real (D1): a Balcony não vai a R$ 2.464; a King Spa 7 desce da proteção (decisão 17) e a Balcony sobe
        # no máximo um passo
        n, cals, res = self.caso_2811(date(2026, 11, 28))
        b = self.por(res).get(("Balcony", n))
        self.assertTrue(b is None or b["min_price"] <= 686 * 1.20 + 0.01, b)
        self.assertNotEqual((b or {}).get("min_price"), 2463.8)
        vk7 = self.por(res)[("VK7", n)]
        self.assertLess(vk7["min_price"], 2856)
        self.assertEqual(self.validar(res["itens"], date(2026, 11, 28), cals, res).erros, [])
        # D3 (sem a decisão 17): a King Spa 7 segue na proteção e não ancora; só ela está livre: a Balcony não sobe
        n, cals, res = self.caso_2811(date(2026, 11, 26))
        self.assertNotIn(("VK7", n), self.por(res))
        b = self.por(res).get(("Balcony", n))
        self.assertTrue(b is None or b["min_price"] <= 686, b)
        self.assertIn("ancora_em_protecao", [t["trava"] for t in res["regra_g_travas"]])
        self.assertIn({"quarto": "VK7", "data": n, "preco": 2856.0}, res["ancora_em_protecao"])
        v = self.validar(res["itens"], date(2026, 11, 26), cals, res)
        self.assertEqual([e for e in v.erros if "Regra G" in e], [])
        # revisão de 01/12: um item de outra King Spa na noite (aqui, a King Spa 2) não basta para o aviso; vale a King
        # Spa 7 na lista `ancora_em_protecao` do plano. O validador com as ordens do pace deste caso (sem o plano do dono):
        # com ele, a noite tem 8 de 9 suítes com banheira vendidas e a Balcony de R$ 686 já está no mercado do quarto sem
        # banheira (regra dos 80%, aviso à parte; 2ª revisão de 01/12)
        vk2 = {"tipo": "data", "quarto": "VK2", "data": n, "min_price": 2500, "motivo": "teste"}
        self.assertEqual([e for e in self.validar([vk2], date(2026, 11, 26), cals, res).erros if "Regra G" in e], [])
        self.assertTrue(any("Regra G" in e for e in self.validar([vk2], date(2026, 11, 26), cals, ordens=SEM_PLANO).erros))
        v = self.validar([vk2], date(2026, 11, 26), cals)
        self.assertEqual([e for e in v.erros if "Regra G" in e], [])
        self.assertTrue(any("mercado do quarto sem banheira" in a and "sem item da Balcony" in a for a in v.avisos))
        # sem o motivo da proteção na regra, a King Spa 7 é âncora e a Balcony sobe (um passo, D3: 20%)
        n, cals, res = self.caso_2811(date(2026, 11, 26), regras=False)
        b = self.por(res)[("Balcony", n)]
        self.assertGreater(b["min_price"], 686)
        self.assertLessEqual(b["min_price"], 686 * 1.20 + 0.01)

    def test_ancora_e_a_livre_mais_barata_fora_da_protecao(self):
        n = "2026-12-20"
        hoje = date(2026, 12, 10)
        cals = {"VK7": {n: row(2800, "6/7", mn=2800)}, "VK2": {n: row(1300, "1/2")}, "Balcony": {n: row(1100, "0/6")}}
        rg = {"VK7": {n: regra_protecao(self.cfg, "VK7", n, 2800)}}
        res = self.plano(cals, hoje, 10, anc_semana(n), regras=rg)
        self.assertNotIn(("VK7", n), self.por(res))                      # à frente da curva: segue na proteção
        vk2 = pace.efetivo(self.cfg, "VK2", float(self.por(res)[("VK2", n)]["min_price"])) \
            if ("VK2", n) in self.por(res) else 1300.0
        b = self.por(res).get(("Balcony", n))
        # a âncora é a King Spa 2: a Balcony fica até 90% dela, nunca perto dos 90% da King Spa 7 (R$ 2.520)
        preco_b = float(b["min_price"]) if b else 1100.0
        self.assertLessEqual(preco_b, 0.9 * vk2 + 13.7)
        self.assertIn(f"R$ {vk2:.0f}", b["motivo"])
        self.assertNotIn("ancora_em_protecao", [t["trava"] for t in res["regra_g_travas"]])
        self.assertTrue(pace.em_protecao(rg["VK7"][n]))
        self.assertFalse(pace.em_protecao({"reason": "Pace (ritmo: 3/7 vendidas)"}))
        self.assertTrue(pace.em_protecao(item={"protecao": True, "motivo": "x"}))


class TestValidadorRegraGComTrava(Base):
    """O validador com a Regra G com trava (decisão 15a): Balcony abaixo da faixa é aviso só em D0, com a trava no item
    ou quando o plano não mexe na Balcony e a suíte de referência está no preço de proteção; descer abaixo do preço de
    antes é ERRO."""

    def precos(self, n, balcony=700):
        return {"VK7": {n: row(1500, "3/7")}, "VK2": {n: row(2000, "1/2")}, "Balcony": {n: row(balcony, "0/6")}}

    def test_plano_que_nao_mexe_na_balcony_nem_na_referencia(self):
        n, hoje = "2026-12-20", date(2026, 12, 10)
        cals = self.precos(n)
        vk2 = [{"tipo": "data", "quarto": "VK2", "data": n, "min_price": 2100, "motivo": "teste"}]
        prot_vk2 = {"tipo": "data", "quarto": "VK2", "data": n, "min_price": 2000, "protecao": True, "motivo": PROTECAO}
        # revisão de 01/12: só a King Spa 2 (mais cara, não é a referência) no plano, sem proteção: ERRO, como antes da
        # decisão 15(a) (o plano não mexer na Balcony nem na referência não basta)
        v = self.validar(vk2, hoje, cals)
        self.assertTrue(any("Regra G" in e for e in v.erros), v.erros)
        # revisão 3 de 01/12: a referência (King Spa 7) na lista `ancora_em_protecao` do plano do pace, mas a King Spa 2
        # livre fora da proteção: ela ancora a Regra G (o pace sobe a Balcony com o item da trava); sem o item, ERRO
        for prot in ([{"quarto": "VK7", "data": n}], [("VK7", n)]):
            v = self.validar(vk2, hoje, cals, protegidas=prot)
            self.assertTrue(any("mais de 5% abaixo do alvo" in e for e in v.erros), v.erros)
            self.assertFalse(any("preço de proteção" in a for a in v.avisos), v.avisos)
        # as duas livres em proteção (a King Spa 7 pela lista, a King Spa 2 pelo item de proteção): aviso
        v = self.validar([prot_vk2], hoje, cals, protegidas=[{"quarto": "VK7", "data": n}])
        self.assertEqual([e for e in v.erros if "Regra G" in e], [])
        self.assertTrue(any("preço de proteção" in a and "VK7 e VK2" in a for a in v.avisos), v.avisos)
        # as duas na lista, mas o plano dá à King Spa 2 um preço que não é o da proteção: ela ancora, ERRO
        v = self.validar(vk2, hoje, cals, protegidas=[{"quarto": "VK7", "data": n}, {"quarto": "VK2", "data": n}])
        self.assertTrue(any("Regra G" in e for e in v.erros), v.erros)
        # a suíte em proteção que não é a referência do validador (a King Spa 2, mais cara): ERRO
        v = self.validar(vk2, hoje, cals, protegidas=[{"quarto": "VK2", "data": n}])
        self.assertTrue(any("Regra G" in e for e in v.erros))
        # a referência no plano com o item da proteção (motivo da proteção da esgotada): com a King Spa 2 livre fora da
        # proteção, ERRO (revisão 3); com ela esgotada, a King Spa 7 é a única livre e não ancora: aviso
        prot_vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500, "protecao": True, "motivo": PROTECAO}
        v = self.validar([prot_vk7], hoje, cals)
        self.assertTrue(any("mais de 5% abaixo do alvo" in e for e in v.erros), v.erros)
        cals_vk2_esgotada = dict(cals, VK2={n: row(2000, "2/2")})
        v = self.validar([prot_vk7], hoje, cals_vk2_esgotada)
        self.assertEqual([e for e in v.erros if "Regra G" in e], [])
        self.assertTrue(any("preço de proteção" in a and "(VK7)" in a for a in v.avisos), v.avisos)
        # item só de estadia da King Spa 2 (sem preço) não desmente a lista do pace: o preço dela é o vigente
        so_estadia = {"tipo": "data", "quarto": "VK2", "data": n, "min_stay": 1, "motivo": "teste"}
        v = self.validar([prot_vk7, so_estadia], hoje, cals, protegidas=[{"quarto": "VK2", "data": n}])
        self.assertEqual([e for e in v.erros if "Regra G" in e], [])
        self.assertTrue(any("preço de proteção" in a for a in v.avisos), v.avisos)
        v = self.validar([prot_vk7, so_estadia], hoje, cals)
        self.assertTrue(any("mais de 5% abaixo do alvo" in e for e in v.erros), v.erros)
        # a King Spa 7 (a referência) no plano com passo de pace e a Balcony longe da faixa: ERRO, como antes
        v = self.validar([{"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500, "motivo": "teste"}], hoje, cals,
                         protegidas=[{"quarto": "VK7", "data": n}])
        self.assertTrue(any("Regra G" in e for e in v.erros))
        # a Balcony no plano sem a trava, mesmo com a referência em proteção: não é a trava (segue a conferência de
        # sempre do piso de percentual)
        balc = {"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 690, "max_price": 690, "preco_antes": 700,
                "motivo": "teste"}
        v = self.validar(vk2 + [balc], hoje, cals, protegidas=[{"quarto": "VK7", "data": n}])
        self.assertFalse(any("trava da Regra G" in a for a in v.avisos), v.avisos)

    def test_dois_itens_da_balcony_na_noite(self):
        """Revisão de 01/12: o item só de estadia da Balcony na mesma noite não apaga a trava do item de preço."""
        n, hoje = "2026-12-20", date(2026, 12, 10)
        preco_b = {"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 770, "max_price": 770,
                   "preco_antes": 700, "regra_g_trava": "sobe no máximo 10% por rodada a D10", "motivo": "teste"}
        estadia = {"tipo": "data", "quarto": "Balcony", "data": n, "min_stay": 1, "motivo": "teste"}
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500, "motivo": "teste"}
        for itens in ([preco_b, estadia, vk7], [estadia, preco_b, vk7]):
            v = self.validar(itens, hoje, self.precos(n))
            self.assertEqual(v.item_data[("Balcony", n)]["regra_g_trava"], preco_b["regra_g_trava"])
            self.assertEqual(v.item_data[("Balcony", n)]["min_price"], 770)
            self.assertEqual([e for e in v.erros if "Regra G" in e], [])          # o duplicado segue ERRO à parte
            self.assertTrue(any("item duplicado" in e for e in v.erros))
        # a trava num item e o preço no outro: junta os campos
        j = juntar_item_data({"min_price": 770, "preco_antes": 700, "motivo": "a"}, {"regra_g_trava": "x", "motivo": "b"})
        self.assertEqual((j["min_price"], j["preco_antes"], j["regra_g_trava"], j["motivo"]), (770, 700, "x", "a"))

    def test_d0(self):
        n = "2026-12-10"
        cals = self.precos(n)
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500, "motivo": "teste"}
        self.assertEqual([e for e in self.validar([vk7], date(2026, 12, 10), cals).erros if "Regra G" in e], [])
        self.assertTrue(any("Regra G" in e for e in self.validar([vk7], date(2026, 12, 9), cals).erros))   # D1: ERRO
        # em D0, a Balcony que desce abaixo do preço de antes continua ERRO
        balc = {"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 690, "max_price": 690, "preco_antes": 760,
                "motivo": "teste"}
        self.assertTrue(any("Regra G" in e for e in self.validar([vk7, balc], date(2026, 12, 10),
                                                                 self.precos(n, 760)).erros))


class TestRegraGBalconyJaNoMercado(Base):
    """Revisão de 01/12 (2ª revisão do "Aplique tudo"): a Balcony que já está no preço de mercado do quarto sem banheira
    (regra dos 80% do plano do dono de 09/11, aplicada numa rodada anterior) não ganha item no plano (pace: "já no preço
    de mercado"; a CLI tira o item sem efeito). O validador aceitava o aviso dos 80% só com o item dela e dava ERRO
    "Balcony mais de 5% abaixo do alvo" (Regra G); em dezembro, noite com 8 de 9 suítes com banheira vendidas travaria o
    plano inteiro."""
    N, HOJE = "2026-12-10", date(2026, 12, 7)

    def villa(self, balcony=686, mu_vk7="6/7"):
        """King Spa 7 a R$ 1.500, King Spa 2 esgotada (2/2: item de proteção no plano) e Balcony 0/6 com piso = teto no
        preço dela (o mercado do quarto sem banheira na noite é R$ 685,80 enviados)."""
        n = self.N
        return {"VK7": {n: row(1500, mu_vk7)}, "VK2": {n: row(1500, "2/2")},
                "Balcony": {n: row(balcony, "0/6", mn=balcony, mx=balcony)}}

    @staticmethod
    def erros_g(v):
        return [e for e in v.erros if "Regra G" in e]

    def aviso_80_sem_item(self, v):
        return any("mercado do quarto sem banheira" in a and "sem item da Balcony" in a for a in v.avisos)

    def test_king_spa_2_esgotada_com_protecao_e_balcony_ja_no_mercado(self):
        """O caso da revisão: King Spa 7 6/7 com a cadência segurando, King Spa 2 com item de proteção (R$ 2.154) e a
        Balcony a R$ 686 com piso e teto em 686: o plano só tem o item da King Spa 2."""
        n = self.N
        self.passos = {"passos": [{"quarto": "VK7", "noite": n, "de": 1400, "para": 1500, "direcao": "sobe",
                                   "status": "ritmo", "vendidas": 6, "base": "quarto", "total": 7,
                                   "gravado_em": "2026-12-07T11:00:00+00:00", "chegou_ao_canal": False}]}
        cals = self.villa()
        res = self.plano(cals, self.HOJE, 4, anc_semana(n), ordens=PLANO,
                         agora=dt.datetime(2026, 12, 7, 15, 0, tzinfo=dt.timezone.utc))
        it = self.por(res)
        self.assertEqual(set(it), {("VK2", n)})                            # a Balcony já está no mercado: sem item
        self.assertTrue(it[("VK2", n)]["protecao"])
        self.assertIn("ainda não chegou ao canal", self.linha(res, "VK7", n)["cadencia"])
        v = self.validar(res["itens"], self.HOJE, cals, res)
        # antes: "ERRO Regra G 2026-12-10: Balcony 686 mais de 5% abaixo do alvo 1350 (10% abaixo de 1500)"
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(self.aviso_80_sem_item(v), v.avisos)
        self.assertTrue(any("8/9 vendidas" in a for a in v.avisos), v.avisos)

    def test_com_item_da_king_spa_livre_e_o_caminho_da_cli(self):
        """A King Spa 7 (a referência da Regra G) com item na mesma noite e a Balcony sem item: pelo plano do pace e pelo
        caminho da CLI (o item da regra dos 80% igual ao vigente sai no sem_efeito)."""
        n = self.N
        cals = self.villa()
        res = self.plano(cals, self.HOJE, 4, anc_semana(n), ordens=PLANO)
        it = self.por(res)
        self.assertIn(("VK7", n), it)                                      # a referência sobe no plano
        self.assertNotIn(("Balcony", n), it)
        v = self.validar(res["itens"], self.HOJE, cals, res)
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(self.aviso_80_sem_item(v), v.avisos)
        # a rodada anterior: Balcony a R$ 500 vai ao mercado com o item da ordem do plano (aviso dos 80% pelo item)
        cals0 = self.villa(balcony=500)
        res0 = self.plano(cals0, self.HOJE, 4, anc_semana(n), ordens=PLANO)
        b = self.por(res0)[("Balcony", n)]
        self.assertEqual(b["ordem_id"], PD.ORDEM_ID)
        self.assertIn("regra dos 80%", b["motivo"])
        v = self.validar(res0["itens"], self.HOJE, cals0, res0)
        self.assertEqual(self.erros_g(v), [])
        self.assertFalse(self.aviso_80_sem_item(v), v.avisos)
        # o mesmo item com o calendário já no mercado: a CLI (sem_efeito) tira o item, e o plano segue sem ERRO
        cals = self.villa(balcony=b["min_price"])
        fica, nulos = pace.sem_efeito(self.cfg, [dict(x) for x in res0["itens"]], cals, {}, set())
        self.assertEqual([(x["quarto"], x["data"]) for x in nulos], [("Balcony", n)])
        self.assertIn(("VK7", n), self.por({"itens": fica}))
        v = self.validar(fica, self.HOJE, cals)
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(self.aviso_80_sem_item(v), v.avisos)

    def test_sem_a_regra_dos_80_continua_erro(self):
        """Balcony muito abaixo do alvo sem item dela: sem a regra dos 80% valer, segue ERRO da Regra G."""
        n = self.N
        vk2 = {"tipo": "data", "quarto": "VK2", "data": n, "min_price": 2154, "max_price": 5000, "protecao": True,
               "motivo": PROTECAO}
        # 7 de 9 vendidas (78%, King Spa 7 5/7): a regra dos 80% não vale
        v = self.validar([vk2], self.HOJE, self.villa(mu_vk7="5/7"))
        self.assertTrue(any("mais de 5% abaixo do alvo" in e for e in self.erros_g(v)), v.erros)
        self.assertFalse(self.aviso_80_sem_item(v), v.avisos)
        # 8 de 9, mas sem a ordem do plano do dono nas ordens: a regra dos 80% não vale
        v = self.validar([vk2], self.HOJE, self.villa(), ordens=SEM_PLANO)
        self.assertTrue(any("mais de 5% abaixo do alvo" in e for e in self.erros_g(v)), v.erros)
        # 8 de 9 e sem item, mas a Balcony (R$ 500) abaixo do mercado da noite (R$ 678 enviados): não ficou no mercado
        # numa rodada anterior (o pace a subiria com o item da ordem do plano); fora de D0, ERRO
        v = self.validar([vk2], self.HOJE, self.villa(balcony=500))
        self.assertTrue(any("mais de 5% abaixo do alvo" in e for e in self.erros_g(v)), v.erros)
        self.assertFalse(self.aviso_80_sem_item(v), v.avisos)
        # a mesma Balcony em D0 (o pace não a sobe): aviso da trava da Regra G, não da regra dos 80%
        v = self.validar([vk2], date(2026, 12, 10), self.villa(balcony=500))
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(any("trava da Regra G" in a and "D0" in a for a in v.avisos), v.avisos)
        # 8 de 9 com item da Balcony de outra ordem (Regra G, sem a trava) e a referência no plano: segue exigindo o item
        # da ordem do plano (com a King Spa 7 fora do plano, o piso de percentual da Balcony é aviso, como sempre)
        balc = {"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 686, "max_price": 686, "preco_antes": 686,
                "excecao": "dono", "ordem_id": "dono-2026-10-07-regra-g", "motivo": "teste"}
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500, "motivo": "teste"}
        v = self.validar([vk2, vk7, balc], self.HOJE, self.villa())
        self.assertTrue(any("mais de 5% abaixo do alvo" in e for e in self.erros_g(v)), v.erros)
        self.assertFalse(any("mercado do quarto sem banheira" in a for a in v.avisos), v.avisos)


class TestRelatorioAplique(Base):
    """Revisão de 01/12: o relatório do pace com o "Aplique tudo" (decisão 5 sem D0; aviso de plano sem --regras)."""

    def test_decisao_5_sem_as_noites_de_d0(self):
        hoje, n = date(2026, 12, 7), "2026-12-10"
        res = self.plano({"VK7": {n: row(1000, "1/7")}}, hoje, 4, anc_semana(n))
        ln = self.linha(res, "VK7", n)
        self.assertIn("decisão 5", ln["segurou"])
        d0 = dict(ln, D=0, data="2026-12-07", quarto="VK2")               # noite de hoje: "hoje nunca sobe" já segura
        md = pace.relatorio_md(self.cfg, dict(res, linhas=res["linhas"] + [d0]), True)
        linha5 = next(x for x in md.splitlines() if x.startswith("- Decisão 5"))
        self.assertIn("1 noites", linha5)
        self.assertIn(f"VK7 {n}", linha5)
        self.assertNotIn("VK2 2026-12-07", linha5)
        # só a noite de D0: a linha da decisão 5 não aparece
        md = pace.relatorio_md(self.cfg, dict(res, linhas=[d0]), True)
        self.assertNotIn("- Decisão 5", md)

    def test_aviso_sem_regras(self):
        n = "2026-12-10"
        res = self.plano({"VK7": {n: row(1000, "3/7")}}, date(2026, 12, 7), 4, anc_semana(n))
        self.assertIn("sem --regras", pace.relatorio_md(self.cfg, dict(res, sem_regras=True), True))
        self.assertIn("proteção", pace.AVISO_SEM_REGRAS)
        self.assertNotIn("sem --regras", pace.relatorio_md(self.cfg, res, True))


class TestDecisao17NoiteReaberta(Base):
    """Decisão 17: noite reaberta por cancelamento em D0-D2 desce do preço de proteção para a reta da escada."""

    def reaberta(self, hoje, n="2026-12-10", mu="6/7", preco=2800, regras=True, anc=None):
        """King Spa 7 esgotada que recebeu a proteção (piso R$ 2.800, teto livre) e reabriu por cancelamento (6/7)."""
        cals = {"VK7": {n: row(preco, mu, mn=preco)}}
        rg = {"VK7": {n: regra_protecao(self.cfg, "VK7", n, preco)}} if regras else {}
        return self.plano(cals, hoje, (date.fromisoformat(n) - hoje).days, anc or anc_semana(n), regras=rg)

    def test_d0_a_d2_desce_a_reta(self):
        n = "2026-12-10"
        for hoje in (date(2026, 12, 10), date(2026, 12, 9), date(2026, 12, 8)):
            res = self.reaberta(hoje)
            it = self.por(res)[("VK7", n)]
            ln = self.linha(res, "VK7", n)
            self.assertEqual(it["pace"]["direcao"], "desce")
            self.assertEqual(it["min_price"], it["max_price"])           # o teto vai junto à reta
            # direto à reta pela ocupação de agora (sem o limite de passo de 20% da antecedência)
            self.assertAlmostEqual(it["min_price"], ln["alvo_enviado"], delta=1.5)
            self.assertLess(it["min_price"], 2800 * 0.8)
            self.assertIn("decisão 17", it["motivo"])
            self.assertIn(pace.ORDEM_APLIQUE_TUDO, it["motivo"])
            self.assertFalse(pace.em_protecao(item=it))                  # a regra nova deixa de ser a da proteção
            self.assertEqual(self.validar(res["itens"], hoje, {"VK7": {n: row(2800, "6/7", mn=2800)}}).erros, [])
        # à frente da curva (D1 e D2): antes a noite segurava a proteção; agora desce
        self.assertEqual(self.linha(self.reaberta(date(2026, 12, 9)), "VK7", n)["status"], "frente")

    def test_d3_em_diante_e_sem_protecao_nada_muda(self):
        n = "2026-12-10"
        res = self.reaberta(date(2026, 12, 7))                           # D3, à frente: segura a proteção
        self.assertEqual(self.linha(res, "VK7", n)["status"], "frente")
        self.assertNotIn(("VK7", n), self.por(res))
        res = self.reaberta(date(2026, 12, 9), regras=False)             # D1 sem o motivo da proteção: segura
        self.assertNotIn(("VK7", n), self.por(res))

    def test_respeita_os_pisos_do_dono(self):
        # reta abaixo do piso (mínimo do anúncio da King Spa 7): desce só até o piso
        n = "2026-12-10"
        anc = anc_semana(n, p25=200, p50=300, p75=400, p90=500, mx=600)
        it = self.por(self.reaberta(date(2026, 12, 9), mu="1/7", anc=anc))[("VK7", n)]
        self.assertEqual(it["min_price"], math.ceil(pace.pisos_enviados(self.cfg, "VK7", date(2026, 12, 10))[0]))

    def test_cadencia_nao_segura_a_descida(self):
        n = "2026-12-10"
        self.passos = {"passos": [{"quarto": "VK7", "noite": n, "de": 2900, "para": 2800, "direcao": "desce",
                                   "status": "frente", "vendidas": 5, "base": "quarto", "total": 7,
                                   "gravado_em": "2026-12-09T10:00:00+00:00", "chegou_ao_canal": False}]}
        res = pace.plano(self.cfg, anc_semana(n), {"VK7": {n: row(2800, "5/7", mn=2800)}}, date(2026, 12, 9), {},
                         self.passos, dias=1, regra_j_ativa=False,
                         agora=dt.datetime(2026, 12, 9, 13, 0, tzinfo=dt.timezone.utc),
                         regras={"VK7": {n: regra_protecao(self.cfg, "VK7", n, 2800)}})
        self.assertEqual(self.por(res)[("VK7", n)]["pace"]["direcao"], "desce")


class TestC4LoteSuspeito(Base):
    """C4: reserva de lote suspeito não conta como venda para SUBIR preço nem para a regra dos 80% da Balcony; a noite
    cheia só com o lote não ganha a proteção da esgotada (revisão 5 de 01/12)."""

    def test_carregar_suspeitas(self):
        with tempfile.TemporaryDirectory() as tmp:
            arq = os.path.join(tmp, "s.json")
            self.assertEqual(pace.carregar_suspeitas(arq), {})          # sem o arquivo: nada muda
            with open(arq, "w", encoding="utf-8") as f:
                json.dump({"_doc": "x", "noites": {"VK7": {"2026-12-07": 1, "2026-12-08": "2", "2026-12-09": 0,
                                                           "2026-12-10": "x"}, "VK2": {}}}, f)
            self.assertEqual(pace.carregar_suspeitas(arq), {"VK7": {"2026-12-07": 1, "2026-12-08": 2}})
        # o arquivo da skill existe, com o critério no _doc e as noites por quarto
        with open(pace.ARQ_SUSPEITAS, encoding="utf-8") as f:
            real = json.load(f)
        self.assertIsInstance(real.get("noites"), dict)
        self.assertIn("mesmo minuto", real["_doc"])
        self.assertIn("comissão 0", real["_doc"])
        self.assertIsInstance(pace.carregar_suspeitas(), dict)
        self.assertEqual(pace.lote_da_noite({"VK7": {"2026-12-07": 2}}, "VK7", "2026-12-07"), 2)
        self.assertEqual(pace.lote_da_noite(None, "VK7", "2026-12-07"), 0)

    def test_lote_nao_sobe_a_escada(self):
        hoje, n = date(2026, 12, 7), "2026-12-10"
        anc = anc_semana(n)

        def item(mu, suspeitas=None):
            res = self.plano({"VK7": {n: row(1500, mu)}}, hoje, 4, anc, suspeitas=suspeitas)
            return self.por(res).get(("VK7", n)), res
        sem_lote, _ = item("3/7")
        com_lote, res = item("4/7", {"VK7": {n: 1}})      # 4 vendidas, 1 de lote: sobe como 3 de 7
        so_bruta, _ = item("4/7")
        self.assertLess(sem_lote["min_price"], so_bruta["min_price"])
        self.assertEqual(com_lote["min_price"], sem_lote["min_price"])
        self.assertEqual(com_lote["pace"]["vendidas"], 3)                # o ledger guarda a conta sem o lote
        self.assertIn("lote suspeito", com_lote["motivo"])
        self.assertEqual(self.linha(res, "VK7", n)["lote_suspeito"], 1)
        # com 2 de lote, 2 de 7 a D3 fica atrás da curva: segura (decisão 5)
        com2, res = item("4/7", {"VK7": {n: 2}})
        self.assertIsNone(com2)

    def test_descida_pelas_brutas_e_cheia_so_com_lote_sem_protecao(self):
        hoje, n = date(2026, 12, 7), "2026-12-10"
        anc = anc_semana(n)
        bruta = self.plano({"VK7": {n: row(2600, "4/7")}}, hoje, 4, anc)
        lote = self.plano({"VK7": {n: row(2600, "4/7")}}, hoje, 4, anc, suspeitas={"VK7": {n: 3}})
        self.assertEqual(self.por(bruta)[("VK7", n)]["pace"]["direcao"], "desce")
        self.assertEqual(bruta["itens"], lote["itens"])                   # a descida não conta o lote como não vendido
        # revisão 5 de 01/12: a noite cheia só com o lote (5/7 sem ele) não ganha a proteção da esgotada; fica no preço
        # vigente, no `fora` do plano. Sem o lote, a mesma noite segue protegida (antes, as duas iam à proteção)
        rg = {"VK7": {n: {"date": n, "min_price": "-30", "min_price_type": "percent_base"}}}
        res = self.plano({"VK7": {n: row(1000, "7/7")}}, hoje, 4, anc, suspeitas={"VK7": {n: 2}}, regras=rg)
        self.assertNotIn(("VK7", n), self.por(res))
        self.assertEqual([x["motivo"] for x in res["fora"] if (x["quarto"], x["data"]) == ("VK7", n)],
                         ["esgotada só com lote suspeito (7/7, 2 de lote; C4): sem proteção, fica o preço vigente"])
        res = self.plano({"VK7": {n: row(1000, "7/7")}}, hoje, 4, anc, regras=rg)
        self.assertTrue(self.por(res)[("VK7", n)]["protecao"])
        # sem arquivo (None), vazio ou com outra noite: o mesmo plano de hoje
        cals = {"VK7": {n: row(1500, "4/7")}}
        a = self.plano(cals, hoje, 4, anc)["itens"]
        self.assertEqual(a, self.plano(cals, hoje, 4, anc, suspeitas={})["itens"])
        self.assertEqual(a, self.plano(cals, hoje, 4, anc, suspeitas={"VK7": {"2026-12-11": 3}})["itens"])

    def test_cadencia_por_venda_sem_o_lote(self):
        """Reserva de lote não libera mais um passo para cima no mesmo dia (cadência por venda)."""
        hoje, n = date(2026, 12, 7), "2026-12-10"
        anc = anc_semana(n)
        agora = dt.datetime(2026, 12, 7, 15, 0, tzinfo=dt.timezone.utc)
        self.passos = {"passos": [{"quarto": "VK7", "noite": n, "de": 1450, "para": 1500, "direcao": "sobe",
                                   "status": "ritmo", "vendidas": 3, "base": "quarto", "total": 7,
                                   "gravado_em": "2026-12-07T11:00:00+00:00", "chegou_ao_canal": False}]}
        livre = self.plano({"VK7": {n: row(1500, "4/7")}}, hoje, 4, anc, agora=agora)
        self.assertIn(("VK7", n), self.por(livre))                       # venda nova de verdade: libera o passo
        lote = self.plano({"VK7": {n: row(1500, "4/7")}}, hoje, 4, anc, agora=agora, suspeitas={"VK7": {n: 1}})
        self.assertNotIn(("VK7", n), self.por(lote))
        self.assertIn("ainda não chegou ao canal", self.linha(lote, "VK7", n)["cadencia"])

    def test_cadencia_por_venda_sem_o_lote_longe_do_alvo(self):
        """Revisão de 01/12: preço longe do alvo, o passo com e sem o lote é o mesmo (os dois no pmax de D3, 20%) e o
        motor fica com a decisão pelas brutas; a cadência e o ledger contam assim mesmo sem o lote."""
        hoje, n = date(2026, 12, 7), "2026-12-10"
        anc = anc_semana(n)
        cals = {"VK7": {n: row(1000, "4/7")}}
        # sem passo no ledger: sobe o mesmo passo, com a conta sem o lote no ledger e no motivo
        bruta = self.por(self.plano(cals, hoje, 4, anc))[("VK7", n)]
        res = self.plano(cals, hoje, 4, anc, suspeitas={"VK7": {n: 1}})
        it = self.por(res)[("VK7", n)]
        self.assertEqual(it["min_price"], bruta["min_price"])
        self.assertEqual((bruta["pace"]["vendidas"], it["pace"]["vendidas"]), (4, 3))
        self.assertIn("1 de lote suspeito", it["motivo"])
        self.assertEqual(self.linha(res, "VK7", n)["lote_suspeito"], 1)
        # passo para cima de hoje às 11:00 com 3 vendidas que ainda não chegou ao canal: a reserva de lote não libera
        # outro passo (antes o plano subia a R$ 1.200 com pace.vendidas = 4)
        agora = dt.datetime(2026, 12, 7, 15, 0, tzinfo=dt.timezone.utc)
        self.passos = {"passos": [{"quarto": "VK7", "noite": n, "de": 900, "para": 1000, "direcao": "sobe",
                                   "status": "ritmo", "vendidas": 3, "base": "quarto", "total": 7,
                                   "gravado_em": "2026-12-07T11:00:00+00:00", "chegou_ao_canal": False}]}
        for preco in (1000, 900, 700):
            res = self.plano({"VK7": {n: row(preco, "4/7")}}, hoje, 4, anc, agora=agora, suspeitas={"VK7": {n: 1}})
            self.assertNotIn(("VK7", n), self.por(res), preco)
            self.assertIn("ainda não chegou ao canal", self.linha(res, "VK7", n)["cadencia"])
        # a 4ª venda de verdade (sem lote) libera o passo, como antes
        res = self.plano(cals, hoje, 4, anc, agora=agora)
        self.assertEqual(self.por(res)[("VK7", n)]["pace"]["vendidas"], 4)

    def test_regra_dos_80_sem_o_lote(self):
        n = "2026-12-10"
        hoje = date(2026, 12, 7)
        cals = {"VK7": {n: row(1500, "6/7")}, "VK2": {n: row(1500, "2/2")}, "Balcony": {n: row(1300, "0/6")}}
        res = self.plano(cals, hoje, 4, anc_semana(n), ordens=PLANO)
        self.assertIn("regra dos 80%", self.por(res)[("Balcony", n)]["motivo"])       # 8 de 9: mercado
        res = self.plano(cals, hoje, 4, anc_semana(n), ordens=PLANO, suspeitas={"VK7": {n: 1}})
        b = self.por(res).get(("Balcony", n))
        self.assertTrue(b is None or "regra dos 80%" not in b["motivo"], b)            # 7 de 9 sem o lote: Regra G
        self.assertEqual(pace.ocupacao_pousada(self.cfg, cals, n, {"VK7": {n: 1}})["Villa"], [7, 9])

    def test_plano_do_dono_degraus_sem_lote_descida_com_as_brutas(self):
        n = "2027-01-16"  # sábado: plano do dono (fim de semana), régua sem o teto nos degraus
        d = date.fromisoformat(n)
        with PD.com_ordens(PLANO):
            def pn(mu, k, suspeitas=None):
                cals = {"VK7": {n: row(2000, mu)}}
                return pace.plano_da_noite(self.cfg, cals, d, k, PLANO, set(), suspeitas)["VK7"]
            # degraus de +7% pelas vendidas sem lote: 6 de 7 com 2 de lote sobe como 4 de 7
            lote = pn("6/7", 20, {"VK7": {n: 2}})
            self.assertEqual(lote["degraus"], pn("4/7", 20)["degraus"])
            self.assertAlmostEqual(lote["enviado"], pn("4/7", 20)["enviado"], delta=0.01)
            self.assertLess(lote["enviado"], pn("6/7", 20)["enviado"])
            self.assertEqual((lote["vendidas"], lote["vendidas_liq"]), (6, 4))
            self.assertTrue(any("lote suspeito" in x for x in lote["partes"]))
            # descida de 10% a D5 pelas brutas: 5 de 7 (71%) não desce, mesmo com 2 de lote (3 de 7 = 43%)
            self.assertTrue(pn("3/7", 5)["desceu"])
            self.assertFalse(pn("5/7", 5)["desceu"])
            com = pn("5/7", 5, {"VK7": {n: 2}})
            self.assertFalse(com["desceu"])
            self.assertEqual(com["degraus"], pn("3/7", 5)["degraus"])      # e os degraus seguem a conta sem lote
            self.assertAlmostEqual(com["enviado"], pn("3/7", 20)["enviado"], delta=0.01)


class TestRevisao3(Base):
    """Revisão 3 de 01/12 do "Aplique tudo": (1) o validador desconta o lote suspeito da regra dos 80% (C4), como o pace;
    (2) a Balcony sem item abaixo da Regra G só é aviso com TODAS as suítes com banheira livres em proteção; (3) a trava
    da Regra G nunca corta a Balcony abaixo do piso dela, do limite de segurança nem da subida do motor."""

    @staticmethod
    def erros_g(v):
        return [e for e in v.erros if "Regra G" in e]

    # ---------- (1) C4 no validador
    def caso_lote(self):
        """07/12, noite 10/12 (D3): King Spa 7 6/7 a R$ 1.500 com 1 unidade de lote suspeito (5/7 sem ele, 7/9 na
        Villa), King Spa 2 2/2 e Balcony 0/6 a R$ 686 com piso e teto em 686 (o mercado do quarto sem banheira)."""
        n = "2026-12-10"
        cals = {"VK7": {n: row(1500, "6/7")}, "VK2": {n: row(1500, "2/2")},
                "Balcony": {n: row(686, "0/6", mn=686, mx=686)}}
        return n, date(2026, 12, 7), cals, {"VK7": {n: 1}}

    def test_validador_conta_os_80_sem_o_lote(self):
        n, hoje, cals, susp = self.caso_lote()
        res = self.plano(cals, hoje, 4, anc_semana(n), ordens=PLANO, suspeitas=susp)
        b = self.por(res)[("Balcony", n)]                       # sem a regra dos 80%: Regra G com a trava (D3: 20%)
        self.assertNotEqual(b.get("ordem_id"), PD.ORDEM_ID)
        self.assertIn("20%", b["regra_g_trava"])
        # o plano do pace, com o mesmo lote no validador: só o aviso da trava
        v = self.validar(res["itens"], hoje, cals, res, suspeitas=susp)
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(any("trava da Regra G" in a for a in v.avisos), v.avisos)
        self.assertFalse(any("mercado do quarto sem banheira" in a for a in v.avisos), v.avisos)
        self.assertEqual(v.vendidas_banheira_villa(n), (7, 9))
        # plano sem o item da Balcony (só a King Spa 2 na proteção, ou só a King Spa 7): ERRO, como em 89b6367 (antes,
        # o lote levava a conta a 8/9 e a Balcony passava como "já no mercado")
        vk2 = {"tipo": "data", "quarto": "VK2", "data": n, "min_price": 2154, "max_price": 5000, "protecao": True,
               "motivo": PROTECAO}
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500, "motivo": "teste"}
        for itens in ([vk2], [vk7]):
            v = self.validar(itens, hoje, cals, suspeitas=susp)
            self.assertTrue(any("mais de 5% abaixo do alvo" in e for e in self.erros_g(v)), v.erros)
            self.assertFalse(any("mercado do quarto sem banheira" in a for a in v.avisos), v.avisos)
            # sem o lote, segue o aviso dos 80% sem item (Balcony já no mercado desde uma rodada anterior)
            v = self.validar(itens, hoje, cals)
            self.assertEqual(self.erros_g(v), [])
            self.assertTrue(any("sem item da Balcony" in a and "8/9 vendidas" in a for a in v.avisos), v.avisos)
        # lote de outra noite ou de outro quarto não muda a conta
        v = self.validar([vk2], hoje, cals, suspeitas={"VK7": {"2026-12-11": 1}, "Q7": {n: 2}})
        self.assertEqual(self.erros_g(v), [])
        self.assertEqual(v.vendidas_banheira_villa(n), (8, 9))

    def test_escopo_r4_do_plano_sem_o_lote(self):
        """O item da regra dos 80% (ordem do plano do dono) na noite que só chega a 8 de 9 com o lote: R4 do escopo do
        plano recusa (ERRO), com o lote no texto."""
        n, hoje, cals, susp = self.caso_lote()
        cals0 = dict(cals, Balcony={n: row(500, "0/6")})
        res = self.plano(cals0, hoje, 4, anc_semana(n), ordens=PLANO)              # sem o lote: regra dos 80%
        b = self.por(res)[("Balcony", n)]
        self.assertEqual(b["ordem_id"], PD.ORDEM_ID)
        self.assertEqual(self.erros_g(self.validar(res["itens"], hoje, cals0, res)), [])
        v = self.validar(res["itens"], hoje, cals0, res, suspeitas=susp)
        self.assertTrue(any("80% ou mais" in e and "7/9 vendidas, sem 1 de lote suspeito" in e for e in v.erros),
                        v.erros)

    def test_cli_le_o_arquivo_de_lote(self):
        """A CLI do validador lê dados/reservas_suspeitas.json (--suspeitas, o mesmo padrão do pace.py plano)."""
        import io
        from contextlib import redirect_stdout
        import validar_plano as VP
        n, hoje, cals, susp = self.caso_lote()
        agora = dt.datetime.now(dt.timezone.utc).isoformat()
        coleta = {"rooms": {q: {"last_refreshed_at": agora, "days": [
            {"date": n, "price": float(r["price"]), "min_price": float(r["min_price"]),
             "multi_unit_occupancy": r["mu_occupancy"]}]} for q, cal in cals.items() for r in [cal[n]]}}
        plano = {"hoje": hoje.isoformat(), "itens": [{"tipo": "data", "quarto": "VK2", "data": n, "min_price": 2154,
                                                      "max_price": 5000, "protecao": True, "motivo": PROTECAO}]}
        self.assertEqual(VP.ARQ_SUSPEITAS, pace.ARQ_SUSPEITAS)
        with tempfile.TemporaryDirectory() as tmp:
            arqs = {}
            for nome, dados in (("coleta", coleta), ("plano", plano), ("lote", {"noites": susp}),
                                ("vazio", {"noites": {}})):
                arqs[nome] = os.path.join(tmp, nome + ".json")
                with open(arqs[nome], "w", encoding="utf-8") as f:
                    json.dump(dados, f)

            def rodar(lote):
                out = io.StringIO()
                with redirect_stdout(out):
                    VP.main([arqs["plano"], "--hoje", hoje.isoformat(), "--precos", arqs["coleta"], "--suspeitas", lote])
                return out.getvalue()
            self.assertIn("ERRO Regra G 2026-12-10: Balcony 686 mais de 5% abaixo do alvo", rodar(arqs["lote"]))
            saida = rodar(arqs["vazio"])
            self.assertNotIn("ERRO Regra G", saida)
            self.assertIn("sem item da Balcony", saida)

    # ---------- (2) trava_regra_g: todas as livres em proteção
    def test_livre_fora_da_protecao_ancora(self):
        """07/12, noite 17/12 (quinta, D10): King Spa 2 1/2 reaberta, na regra por data da proteção (R$ 2.154); King Spa
        7 5/7 a R$ 2.400, livre fora da proteção; Balcony 0/6 a R$ 700. O pace sobe a Balcony pela King Spa 7 (com a
        trava); o plano sem esse item é ERRO (antes, aviso: "a suíte de referência (VK2) está no preço de proteção")."""
        hoje, n = date(2026, 12, 7), "2026-12-17"
        cals = {"VK7": {n: row(2400, "5/7")}, "VK2": {n: row(2154, "1/2")}, "Balcony": {n: row(700, "0/6")}}
        regras = {"VK2": {n: regra_protecao(self.cfg, "VK2", n, 2154)}}
        res = self.plano(cals, hoje, 12, anc_semana(n), ordens={}, regras=regras)
        self.assertEqual([x["quarto"] for x in res["ancora_em_protecao"]], ["VK2"])
        b = self.por(res)[("Balcony", n)]
        self.assertIn("10%", b["regra_g_trava"])
        self.assertLessEqual(b["min_price"], 700 * 1.10 + 0.01)
        v = self.validar(res["itens"], hoje, cals, res, ordens=SEM_PLANO)
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(any("trava da Regra G" in a and "10%" in a for a in v.avisos), v.avisos)
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 2400, "motivo": "teste"}
        v = self.validar([vk7], hoje, cals, res, ordens=SEM_PLANO)
        self.assertTrue(any("mais de 5% abaixo do alvo" in e for e in self.erros_g(v)), v.erros)
        self.assertFalse(any("preço de proteção" in a for a in v.avisos), v.avisos)
        # com a King Spa 7 também na proteção (as duas livres em proteção), o pace não sobe a Balcony e o validador avisa
        regras["VK7"] = {n: regra_protecao(self.cfg, "VK7", n, 2400)}
        res = self.plano(cals, hoje, 12, anc_semana(n), ordens={}, regras=regras)
        self.assertEqual(sorted(x["quarto"] for x in res["ancora_em_protecao"]), ["VK2", "VK7"])
        self.assertNotIn(("Balcony", n), self.por(res))
        v = self.validar([vk7], hoje, cals, res, ordens=SEM_PLANO)
        self.assertTrue(any("mais de 5% abaixo do alvo" in e for e in self.erros_g(v)), v.erros)  # item sem proteção
        v = self.validar(res["itens"] or [dict(vk7, protecao=True, motivo=PROTECAO)], hoje, cals, res, ordens=SEM_PLANO)
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(any("preço de proteção" in a and "VK7 e VK2" in a for a in v.avisos), v.avisos)

    # ---------- (3) a trava nunca corta abaixo do piso
    def test_trava_nao_corta_o_piso_da_ordem(self):
        """01/12, noite 14/12 (segunda, D13), ordens reais: o motor põe a Balcony (R$ 686) presa no piso da ordem
        dono-2026-11-04-faixa-villa-20261214 (R$ 887,53); a trava da Regra G (pmax de 10%) regravava R$ 749."""
        hoje, n = date(2026, 12, 1), "2026-12-14"
        piso = 887.53
        self.assertEqual(pace.piso_com_ordem(self.cfg, "Balcony", date.fromisoformat(n), ORDENS_REAIS)[0], piso)
        cals = {"VK7": {n: row(1500, "2/7")}, "VK2": {n: row(1600, "0/2")}, "Balcony": {n: row(686, "0/6")}}
        res = self.plano(cals, hoje, 30, anc_semana(n), ordens=ORDENS_REAIS)
        b = self.por(res)[("Balcony", n)]
        self.assertGreaterEqual(b["min_price"], piso)
        self.assertEqual(b["min_price"], b["max_price"])
        self.assertIn("presa no piso", self.linha(res, "Balcony", n).get("preso_no_piso", ""))
        # a Regra G pede mais (R$ 1.206): a trava fica, no piso, e o validador só avisa
        self.assertIn("nunca abaixo do piso da Balcony", b["regra_g_trava"])
        self.assertLess(b["min_price"], 1206)
        t = [x for x in res["regra_g_travas"] if x["data"] == n]
        self.assertEqual([(x["trava"], x["novo"]) for x in t], [("um_passo", b["min_price"])])
        v = self.validar(res["itens"], hoje, cals, res)
        self.assertEqual(v.erros, [])
        self.assertTrue(any("trava da Regra G" in a for a in v.avisos), v.avisos)
        # 21/12 (D20, Balcony a R$ 760): o piso da ordem (R$ 1.201,84) já chega à Regra G: sem trava
        n = "2026-12-21"
        cals = {"VK7": {n: row(1500, "2/7")}, "VK2": {n: row(1600, "0/2")}, "Balcony": {n: row(760, "0/6")}}
        res = self.plano(cals, hoje, 30, anc_semana(n), ordens=ORDENS_REAIS)
        b = self.por(res)[("Balcony", n)]
        self.assertGreaterEqual(b["min_price"], 1201.84)
        self.assertNotIn("regra_g_trava", b)
        self.assertEqual([x for x in res["regra_g_travas"] if x["data"] == n], [])
        self.assertEqual(self.validar(res["itens"], hoje, cals, res).erros, [])

    def test_trava_nao_corta_o_limite_de_seguranca(self):
        """07/12, noite 10/12 (D3), sem ordens: Balcony a R$ 500 (abaixo do mínimo do anúncio, R$ 690). A trava (20%)
        dava R$ 596,90, abaixo do limite de segurança (R$ 630): ERRO no validador e o plano inteiro travado."""
        hoje = date(2026, 12, 7)
        lim = pace.limite_seguranca(self.cfg, "Balcony", date(2026, 12, 10))
        for n, kd, balc in (("2026-12-10", 3, 500), ("2026-12-10", 3, 520), ("2026-12-17", 10, 560),
                            ("2027-01-07", 31, 600)):
            cals = {"VK7": {n: row(1500, "3/7")}, "VK2": {n: row(1600, "1/2")}, "Balcony": {n: row(balc, "0/6")}}
            res = self.plano(cals, hoje, kd + 1, anc_semana(n), ordens={})
            b = self.por(res)[("Balcony", n)]
            self.assertGreaterEqual(b["min_price"], 690, (n, balc))
            self.assertGreaterEqual(b["min_price"], lim)
            self.assertIn("nunca abaixo do piso da Balcony (R$ 690)", b["regra_g_trava"])
            v = self.validar(res["itens"], hoje, cals, res, ordens={})
            self.assertFalse(any("limite de segurança" in e for e in v.erros), v.erros)
            self.assertEqual(self.erros_g(v), [])

    def test_trava_segue_limitando_acima_do_piso(self):
        """Balcony já no piso (R$ 700, mínimo do anúncio R$ 690) e a Regra G longe: a trava segue em um passo (pmax),
        sem o texto do piso; em D0 nada sobe, nem ao piso."""
        hoje, n = date(2026, 12, 10), "2026-12-20"   # domingo, D10 (pmax 10%)
        cals = {"VK7": {n: row(1500, "2/7")}, "VK2": {n: row(1500, "2/2")}, "Balcony": {n: row(700, "0/6")}}
        res = self.plano(cals, hoje, 10, anc_semana(n), ordens={})
        b = self.por(res)[("Balcony", n)]
        self.assertGreater(b["min_price"], 700)
        self.assertLessEqual(b["min_price"], 700 * 1.10 + 0.01)
        self.assertNotIn("nunca abaixo", b["regra_g_trava"])
        # D0 com a Balcony abaixo do mínimo do anúncio: a trava segura no preço de agora (o motor não sobe ao piso em D0)
        n = "2026-12-10"
        cals = {"VK7": {n: row(1500, "3/7")}, "VK2": {n: row(1600, "1/2")}, "Balcony": {n: row(500, "0/6")}}
        res = self.plano(cals, date(2026, 12, 10), 0, anc_semana(n), ordens={})
        self.assertNotIn(("Balcony", n), self.por(res))
        self.assertEqual([x["trava"] for x in res["regra_g_travas"]], ["d0"])

    def test_trava_nao_corta_a_subida_do_motor(self):
        """O item do motor que já subia a Balcony (pelo passo ou ao piso) fica: a trava só limita a subida que a Regra G
        pede além dele."""
        hoje, n = date(2026, 12, 10), "2026-12-20"
        cals = {"VK7": {n: row(2600, "2/7")}, "VK2": {n: row(2600, "2/2")}, "Balcony": {n: row(800, "0/6")}}
        itens = [{"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 950, "max_price": 950, "preco_antes": 800,
                  "motivo": "Pace (teste): passo do motor"}]
        tg = []
        out = pace.coerencia(self.cfg, cals, {("Balcony", n): pace.efetivo(self.cfg, "Balcony", 950)}, itens, hoje, {},
                             travas_g=tg)
        b = next(x for x in out if x["quarto"] == "Balcony")
        self.assertGreaterEqual(b["min_price"], 950)                       # não volta ao passo da trava (R$ 880)
        self.assertLess(b["min_price"], 0.855 * 2600)                       # e a Regra G segue travada
        self.assertIn("nunca abaixo da subida do motor", b["regra_g_trava"])
        self.assertEqual([x["trava"] for x in tg], ["um_passo"])



class TestRevisao4(Base):
    """Revisão 4 de 01/12 do "Aplique tudo": (1) com todas as suítes com banheira livres no preço de proteção, o teto do
    item do motor da Balcony não passa de 90% da suíte (o validador dava ERRO de teto acima da suíte e o plano inteiro
    não gravava); (2) trava_regra_g só aceita a Balcony abaixo da faixa quando o valor planejado dela (no preço fixo, o
    'preco') não desce abaixo do preco_antes do item nem do preço do calendário de --precos."""

    @staticmethod
    def erros_g(v):
        return [e for e in v.erros if "Regra G" in e]

    # ---------- (1) teto da Balcony com a âncora em proteção
    def caso_1812(self, n):
        """18/12 com as ordens reais: King Spa 7 5/7 a R$ 2.154, noite reaberta com a regra da proteção vigente e o passo
        de cadência dela ainda sem chegar ao canal; King Spa 2 2/2 (a proteção nova vai a R$ 2.308); Balcony 5/6 a
        R$ 900 (piso 900, teto 5000); âncora p75 1300, p90 1500. 28/12 é D10, sem ordem de faixa da Villa para a Balcony."""
        hoje = date(2026, 12, 18)
        cals = {"VK7": {n: row(2154, "5/7")}, "VK2": {n: row(2154, "2/2")},
                "Balcony": {n: row(900, "5/6", mn=900, mx=5000)}}
        rg = {"VK7": {n: regra_protecao(self.cfg, "VK7", n, 2154)}}
        self.passos = {"passos": [{"quarto": "VK7", "noite": n, "de": 2000, "para": 2154, "direcao": "sobe",
                                   "status": "ritmo", "vendidas": 5, "base": "quarto", "total": 7,
                                   "gravado_em": "2026-12-18T10:00:00+00:00", "chegou_ao_canal": False}]}
        res = self.plano(cals, hoje, (date.fromisoformat(n) - hoje).days + 1, anc_semana(n, p75=1300, p90=1500),
                         ordens=ORDENS_REAIS, regras=rg, agora=dt.datetime(2026, 12, 18, 15, 0, tzinfo=dt.timezone.utc))
        return hoje, cals, rg, res

    def test_teto_da_balcony_nao_passa_da_suite_em_protecao(self):
        # antes: item da Balcony com min 945 e max 2222 e "ERRO Regra G 2026-12-28: teto da Balcony 2210 acima da suíte
        # com banheira mais barata livre (2154)", no plano e no caminho da CLI (na 29/12, o mesmo)
        for n, piso in (("2026-12-28", 945), ("2026-12-29", 1887)):
            hoje, cals, rg, res = self.caso_1812(n)
            it = self.por(res)
            self.assertNotIn(("VK7", n), it)                                  # a cadência segura a King Spa 7
            self.assertEqual([x["quarto"] for x in res["ancora_em_protecao"]], ["VK7"])
            self.assertIn("ancora_em_protecao", [t["trava"] for t in res["regra_g_travas"]])
            b = it[("Balcony", n)]
            ref = res["ancora_em_protecao"][0]["preco"]
            self.assertEqual(b["min_price"], piso)                             # o piso do motor fica
            self.assertLessEqual(b["max_price"], math.floor(0.9 * ref))
            self.assertGreaterEqual(b["max_price"], b["min_price"])
            self.assertIn("não ancora", b["motivo"])
            self.assertNotIn("prote", b["motivo"].lower())                     # o aviso dos 15% segue valendo
            v = self.validar(res["itens"], hoje, cals, res)
            self.assertEqual(self.erros_g(v), [], n)
            with PD.com_ordens(ORDENS_REAIS):
                its, apg = pace.ajustar_tetos(self.cfg, [dict(x) for x in res["itens"]], rg, cals, hoje=hoje)
                fica, _ = pace.sem_efeito(self.cfg, its, cals, rg, {(x["quarto"], x["data"]) for x in apg})
            bf = self.por({"itens": fica})[("Balcony", n)]
            self.assertLessEqual(bf["max_price"], math.floor(0.9 * ref))
            self.assertEqual(self.erros_g(self.validar(fica, hoje, cals, res)), [], n)

    def test_teto_nunca_abaixo_do_piso_do_item(self):
        """O item do motor com o piso logo acima dos 90% (dentro do degrau de 1% da base) fica com teto = piso."""
        hoje, n = date(2026, 12, 12), "2026-12-20"
        cals = {"VK7": {n: row(2000, "5/7")}, "VK2": {n: row(2400, "2/2")}, "Balcony": {n: row(1700, "3/6")}}
        rg = {"VK7": {n: regra_protecao(self.cfg, "VK7", n, 2000)}}
        bb = float(self.cfg["por_curto"]["Balcony"]["base"])
        ref = pace.efetivo(self.cfg, "VK7", 2000)
        piso = math.floor(0.9 * ref) + 0.005 * bb                              # acima dos 90%, abaixo da folga
        itens = [{"tipo": "data", "quarto": "Balcony", "data": n, "min_price": piso, "max_price": 3000,
                  "preco_antes": 1700, "motivo": "Pace (teste): passo do motor"}]
        tg = []
        out = pace.coerencia(self.cfg, cals, {("Balcony", n): piso, ("VK7", n): ref}, itens, hoje, {}, regras=rg,
                             travas_g=tg)
        b = next(x for x in out if x["quarto"] == "Balcony")
        self.assertEqual((b["min_price"], b["max_price"]), (piso, piso))
        self.assertEqual([t["trava"] for t in tg], ["ancora_em_protecao"])

    # ---------- (2) trava_regra_g: o valor planejado contra o preco_antes e o calendário
    def test_trava_compara_o_valor_planejado_com_o_calendario(self):
        n = "2026-12-10"
        cals = {"VK7": {n: row(1500, "3/7")}, "VK2": {n: row(2000, "1/2")}, "Balcony": {n: row(900, "0/6")}}
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500, "motivo": "teste"}
        fixo = {"tipo": "data", "quarto": "Balcony", "data": n, "price_type": "fixed", "preco": 700, "min_price": 900,
                "preco_antes": 900, "excecao": "dono", "ordem_id": "dono-2026-10-07-regra-g", "motivo": "teste"}
        trava = "sobe no máximo 20% por rodada a D3"

        def erro_5(v):
            return any("mais de 5% abaixo do alvo" in e for e in self.erros_g(v))

        def aviso_trava(v):
            return any("trava da Regra G" in a for a in v.avisos)
        # (a) preço fixo a R$ 700 com min_price R$ 900: a Balcony desce de 900 a 700. Antes, aviso "em D0 a Balcony
        # nunca sobe" (e, a D3, aviso pela trava do item); agora ERRO
        for hoje, it in ((date(2026, 12, 10), fixo), (date(2026, 12, 7), dict(fixo, regra_g_trava=trava))):
            v = self.validar([vk7, it], hoje, cals)
            self.assertTrue(erro_5(v), (hoje, v.erros))
            self.assertFalse(aviso_trava(v), v.avisos)
        # o mesmo fixo sem descer (R$ 900, o preço do calendário): aviso, como antes
        for hoje, it in ((date(2026, 12, 10), dict(fixo, preco=900)),
                         (date(2026, 12, 7), dict(fixo, preco=900, regra_g_trava=trava))):
            v = self.validar([vk7, it], hoje, cals)
            self.assertEqual(self.erros_g(v), [], hoje)
            self.assertTrue(aviso_trava(v), v.avisos)
        # (b) item da trava com preco_antes velho (R$ 700) e o calendário já a R$ 900: ERRO (antes, aviso); sem a trava,
        # o mesmo ERRO
        it_b = {"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 700, "max_price": 700, "preco_antes": 700,
                "regra_g_trava": trava, "motivo": "teste"}
        for it in (it_b, {k: x for k, x in it_b.items() if k != "regra_g_trava"}):
            v = self.validar([vk7, it], date(2026, 12, 7), cals)
            self.assertTrue(erro_5(v), v.erros)
            self.assertFalse(aviso_trava(v), v.avisos)
        # o mesmo item com o calendário a R$ 700 (o preco_antes da coleta certa): aviso da trava
        v = self.validar([vk7, it_b], date(2026, 12, 7), dict(cals, Balcony={n: row(700, "0/6")}))
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(aviso_trava(v), v.avisos)
        # sem item da Balcony em D0: aviso, como antes
        v = self.validar([vk7], date(2026, 12, 10), cals)
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(any("em D0 a Balcony nunca sobe" in a for a in v.avisos), v.avisos)

    def test_item_da_trava_do_pace_continua_aviso(self):
        """O pace só grava a trava acima do preço atual da Balcony: o item dele segue aviso com o calendário da coleta."""
        n, hoje = "2026-12-20", date(2026, 12, 10)
        cals = {"VK7": {n: row(1500, "2/7")}, "VK2": {n: row(1500, "2/2")}, "Balcony": {n: row(700, "0/6", mx=700)}}
        res = self.plano(cals, hoje, 10, anc_semana(n))
        b = self.por(res)[("Balcony", n)]
        self.assertIn("regra_g_trava", b)
        self.assertGreater(b["min_price"], 700)
        v = self.validar(res["itens"], hoje, cals, res)
        self.assertEqual(v.erros, [])
        self.assertTrue(any("trava da Regra G" in a for a in v.avisos), v.avisos)
        # D1 (test_d0_balcony_nunca_sobe): o item da trava de 20% também
        n = "2026-12-10"
        cals = {"VK7": {n: row(2000, "3/7")}, "VK2": {n: row(1500, "2/2")}, "Balcony": {n: row(700, "0/6", mx=700)}}
        res = self.plano(cals, date(2026, 12, 9), 1, anc_semana(n))
        self.assertIn("regra_g_trava", self.por(res)[("Balcony", n)])
        v = self.validar(res["itens"], date(2026, 12, 9), cals, res)
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(any("trava da Regra G" in a for a in v.avisos), v.avisos)


class TestRevisao5(Base):
    """Revisão 5 de 01/12 do "Aplique tudo": (1) e (3) o validador não lê a subida da trava da Regra G como descida contra
    o calendário velho que o pace já pôs no preço vigente (pace.preco_no_vigente; o item da Balcony leva
    `preco_recalculo`); (2) o teto e o apagar da Balcony na noite contam como o plano mexendo nela, e o valor dela no
    plano é o menor entre o preço e o teto efetivo; (4) a noite cheia só com o lote suspeito não ganha a proteção da
    esgotada (C4)."""

    @staticmethod
    def erros_g(v):
        return [e for e in v.erros if "Regra G" in e]

    @staticmethod
    def erro_5(v):
        return any("mais de 5% abaixo do alvo" in e for e in v.erros if "Regra G" in e)

    @staticmethod
    def aviso_trava(v):
        return any("trava da Regra G" in a for a in v.avisos)

    def regra_piso_teto(self, curto, n, preco, motivo="Regra G (gravada na rodada da manhã)"):
        """Regra por data vigente com piso = teto no preço (percent_base), como a rodada anterior grava a Balcony."""
        p = math.ceil((preco / float(self.cfg["por_curto"][curto]["base"]) - 1) * 100 - 1e-9)
        return {"date": n, "min_price": str(p), "min_price_type": "percent_base", "max_price": str(p),
                "max_price_type": "percent_base", "reason": motivo}

    @staticmethod
    def rodar_cli(plano, cals, hoje, horas_balcony=1.0, aceitar_velho=False):
        """validar_plano.main com a coleta dos calendários (a Balcony com `horas_balcony` de idade) e sem lote suspeito:
        (código de saída, texto impresso)."""
        import io
        from contextlib import redirect_stdout
        import validar_plano as VP
        agora = dt.datetime.now(dt.timezone.utc)
        coleta = {"rooms": {q: {"last_refreshed_at": (agora - dt.timedelta(hours=horas_balcony if q == "Balcony" else 1))
                                .isoformat(),
                                "days": [{"date": n, "price": float(r["price"]), "min_price": float(r["min_price"]),
                                          "multi_unit_occupancy": r["mu_occupancy"]} for n, r in cal.items()]}
                            for q, cal in cals.items()}}
        with tempfile.TemporaryDirectory() as tmp:
            arqs = {}
            for nome, dados in (("coleta", coleta), ("plano", plano), ("lote", {"noites": {}})):
                arqs[nome] = os.path.join(tmp, nome + ".json")
                with open(arqs[nome], "w", encoding="utf-8") as f:
                    json.dump(dados, f, ensure_ascii=False)
            out = io.StringIO()
            with redirect_stdout(out):
                cod = VP.main([arqs["plano"], "--hoje", hoje.isoformat(), "--precos", arqs["coleta"], "--suspeitas",
                               arqs["lote"]] + (["--aceitar-velho"] if aceitar_velho else []))
        return cod, out.getvalue()

    # ---------- (1) rotina leve: o calendário da Balcony acima do preço vigente, pelo caminho da CLI
    def test_trava_contra_o_calendario_velho_pela_cli(self):
        """10/12 (rotina leve), noite 20/12 (D10), ordens reais: recálculo da manhã da Balcony a R$ 1.600 (0/6) e a regra
        vigente dela com piso = teto em R$ 1.350, gravada pela rodada da manhã; King Spa 7 4/7 a R$ 1.850 (recálculo
        novo) e King Spa 2 2/2. Antes: "ERRO Regra G 2026-12-20: Balcony 1486 mais de 5% abaixo do alvo 1838" e "NÃO
        GRAVE", com ou sem --aceitar-velho."""
        hoje, n = date(2026, 12, 10), "2026-12-20"
        cals = {"VK7": {n: row(1850, "4/7")}, "VK2": {n: row(1850, "2/2")}, "Balcony": {n: row(1600, "0/6")}}
        rg = {"Balcony": {n: self.regra_piso_teto("Balcony", n, 1350)}}
        res = self.plano(cals, hoje, 10, anc_semana(n), ordens=ORDENS_REAIS, regras=rg,
                         noites_filtro={("VK7", n), ("VK2", n)})
        b = self.por(res)[("Balcony", n)]
        self.assertAlmostEqual(b["preco_antes"], 1358.9, places=2)          # o preço vigente, não o do calendário
        self.assertEqual(b["preco_recalculo"], 1600.0)
        self.assertIn("10% por rodada a D10", b["regra_g_trava"])
        self.assertGreater(b["min_price"], b["preco_antes"])
        with PD.com_ordens(ORDENS_REAIS):
            its, apg = pace.ajustar_tetos(self.cfg, [dict(x) for x in res["itens"]], rg, cals, hoje=hoje)
            fica, _ = pace.sem_efeito(self.cfg, its, cals, rg, {(x["quarto"], x["data"]) for x in apg})
        self.assertEqual(self.por({"itens": fica})[("Balcony", n)]["preco_recalculo"], 1600.0)
        plano = {"hoje": hoje.isoformat(), "itens": fica, "ancora_em_protecao": res["ancora_em_protecao"]}
        # calendário fresco sem --aceitar-velho, e a Balcony com 20 h (coleta das 07:53) com --aceitar-velho: só o aviso
        for horas, velho in ((1, False), (20, True)):
            cod, saida = self.rodar_cli(plano, cals, hoje, horas, velho)
            self.assertEqual(cod, 0, saida)
            self.assertNotIn("ERRO", saida)
            self.assertIn("pela trava da Regra G", saida)
        # sem --aceitar-velho e a Balcony com 20 h: o calendário velho segue ERRO à parte, a Regra G não
        cod, saida = self.rodar_cli(plano, cals, hoje, 20, False)
        self.assertNotIn("ERRO Regra G", saida)
        self.assertIn("calendário de Balcony com 20 h", saida)
        # o mesmo item sem preco_recalculo (à mão): o calendário de --precos é o preço de antes, ERRO como na revisão 4
        sem_rec = [{k: x for k, x in it.items() if k != "preco_recalculo"} for it in fica]
        cod, saida = self.rodar_cli(dict(plano, itens=sem_rec), cals, hoje)
        self.assertEqual(cod, 1, saida)
        self.assertIn("ERRO Regra G 2026-12-20: Balcony 1486 mais de 5% abaixo do alvo", saida)

    # ---------- (3) rotina leve: a Balcony fora do filtro, com o recálculo das 07:53 e a regra gravada depois
    def test_rotina_leve_com_o_calendario_da_manha(self):
        """07/12, noite 17/12 (D10). Manhã: King Spa 7 R$ 1.450 (3/7), King Spa 2 R$ 1.250 (1/2), Balcony R$ 1.400
        (0/6); o pace desce a Balcony a R$ 1.244,60 (piso = teto). Rotina leve: a King Spa 2 esgota e a King Spa 7 vende
        (4/7), recálculo novo só delas; a Balcony fica com o calendário das 07:53 (R$ 1.400) e a regra da manhã. Antes:
        "ERRO Regra G 2026-12-17: Balcony 1359 mais de 5% abaixo do alvo 1545" no item da trava do próprio pace."""
        hoje, n = date(2026, 12, 7), "2026-12-17"
        manha = {"VK7": {n: row(1450, "3/7")}, "VK2": {n: row(1250, "1/2")}, "Balcony": {n: row(1400, "0/6")}}
        res_m = self.plano(manha, hoje, 10, anc_semana(n))
        bm = self.por(res_m)[("Balcony", n)]
        self.assertEqual((bm["min_price"], bm["max_price"]), (1244.6, 1244.6))
        self.assertNotIn("preco_recalculo", bm)                              # sem --regras: nada trocado
        self.assertEqual(self.validar(res_m["itens"], hoje, manha, res_m).erros, [])
        rg = {"Balcony": {n: self.regra_piso_teto("Balcony", n, bm["min_price"], bm["motivo"])}}
        tarde = {"VK7": {n: row(1583, "4/7")}, "VK2": {n: row(1375, "2/2")}, "Balcony": {n: row(1400, "0/6")}}
        res = self.plano(tarde, hoje, 10, anc_semana(n), regras=rg, noites_filtro={("VK2", n), ("VK7", n)},
                         agora=dt.datetime(2026, 12, 7, 16, 53, tzinfo=dt.timezone.utc))
        b = self.por(res)[("Balcony", n)]
        self.assertAlmostEqual(b["preco_antes"], 1244.6, places=2)
        self.assertEqual(b["preco_recalculo"], 1400.0)
        self.assertIn("10% por rodada a D10", b["regra_g_trava"])
        v = self.validar(res["itens"], hoje, tarde, res)
        self.assertEqual(v.erros, [])
        self.assertTrue(self.aviso_trava(v), v.avisos)
        # sem o item da Balcony (o pace a sobe com a trava), fora de D0: ERRO
        v = self.validar([x for x in res["itens"] if x["quarto"] != "Balcony"], hoje, tarde, res)
        self.assertTrue(self.erro_5(v), v.erros)
        # o item da trava sem preco_recalculo, ou com o de outro recálculo (R$ 1.300 contra o calendário a R$ 1.400): o
        # calendário conta como preço de antes e a Balcony "desce" de 1.400 a 1.359, ERRO
        for rec in (None, 1300):
            itens = [dict(x, preco_recalculo=rec) if x["quarto"] == "Balcony" else x for x in res["itens"]]
            v = self.validar(itens, hoje, tarde, res)
            self.assertTrue(self.erro_5(v), (rec, v.erros))
            self.assertFalse(self.aviso_trava(v), v.avisos)
        # caso (b) da revisão 4: item da trava com preco_antes velho (R$ 700) e o calendário já a R$ 900, sem
        # preco_recalculo, ou com um que não bate com o calendário: segue ERRO
        n = "2026-12-10"
        cals = {"VK7": {n: row(1500, "3/7")}, "VK2": {n: row(2000, "1/2")}, "Balcony": {n: row(900, "0/6")}}
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500, "motivo": "teste"}
        it_b = {"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 700, "max_price": 700, "preco_antes": 700,
                "regra_g_trava": "sobe no máximo 20% por rodada a D3", "motivo": "teste"}
        for it in (it_b, dict(it_b, preco_recalculo=1200)):
            v = self.validar([vk7, it], date(2026, 12, 7), cals)
            self.assertTrue(self.erro_5(v), v.erros)
            self.assertFalse(self.aviso_trava(v), v.avisos)

    # ---------- (2) o teto e o apagar da Balcony
    def test_teto_e_apagar_da_balcony_contam_como_item(self):
        """10/12, noite 10/12 (D0): King Spa 7 R$ 1.500 (3/7), King Spa 2 R$ 2.000 (1/2), Balcony R$ 1.000 (0/6, piso
        R$ 700). O plano com a Balcony só com teto de R$ 700 a derruba a 47% da suíte; antes, aviso "em D0 a Balcony
        nunca sobe" (o valor comparado era o do calendário). O mesmo item com regra_g_trava a D3 e o apagar da Balcony
        em D0, idem."""
        n = "2026-12-10"
        cals = {"VK7": {n: row(1500, "3/7")}, "VK2": {n: row(2000, "1/2")}, "Balcony": {n: row(1000, "0/6", mn=700)}}
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500, "motivo": "teste"}
        teto = {"tipo": "data", "quarto": "Balcony", "data": n, "max_price": 700, "preco_antes": 1000, "motivo": "teste"}
        apagar = {"tipo": "apagar", "quarto": "Balcony", "data": n, "motivo": "teste"}
        d0, d3 = date(2026, 12, 10), date(2026, 12, 7)
        for hoje, itens in ((d0, [vk7, teto]), (d3, [vk7, dict(teto, regra_g_trava="sobe no máximo 20% por rodada a D3")]),
                            (d0, [vk7, apagar])):
            v = self.validar(itens, hoje, cals)
            self.assertTrue(self.erro_5(v), (hoje, v.erros))
            self.assertFalse(self.aviso_trava(v), v.avisos)
        self.assertTrue(any("Balcony 698 mais de 5%" in e for e in self.validar([vk7, teto], d0, cals).erros))
        # o teto acima do preço da Balcony (e abaixo da suíte) não a segura: em D0, o aviso de sempre
        v = self.validar([vk7, dict(teto, max_price=1100)], d0, cals)
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(any("em D0 a Balcony nunca sobe" in a for a in v.avisos), v.avisos)
        # só o teto da Balcony no plano, com ela dentro da faixa (R$ 1.350) e teto de R$ 700 a D3: ERRO (antes, nada)
        cals_ok = dict(cals, Balcony={n: row(1350, "0/6", mn=700)})
        self.assertEqual(self.erros_g(self.validar([], d3, cals_ok)), [])
        v = self.validar([dict(teto, preco_antes=1350)], d3, cals_ok)
        self.assertTrue(self.erro_5(v), v.erros)

    def test_teto_da_balcony_na_regra_dos_80(self):
        """07/12, noite 10/12: King Spa 7 6/7 a R$ 1.500, King Spa 2 2/2 com item de proteção, Balcony a R$ 686 (piso
        R$ 630; o mercado do quarto sem banheira é R$ 678 enviados). A Balcony só com teto de R$ 640 passava como "sem
        item da Balcony no plano: já no mercado"; com teto, vale só o item da ordem do plano, como o de preço."""
        n, hoje = "2026-12-10", date(2026, 12, 7)
        cals = {"VK7": {n: row(1500, "6/7")}, "VK2": {n: row(1500, "2/2")}, "Balcony": {n: row(686, "0/6", mn=630)}}
        vk2 = {"tipo": "data", "quarto": "VK2", "data": n, "min_price": 2154, "max_price": 5000, "protecao": True,
               "motivo": PROTECAO}
        teto = {"tipo": "data", "quarto": "Balcony", "data": n, "max_price": 640, "preco_antes": 686, "motivo": "teste"}
        apagar = {"tipo": "apagar", "quarto": "Balcony", "data": n, "motivo": "teste"}

        def aviso_80(v):
            return [a for a in v.avisos if "mercado do quarto sem banheira" in a]
        for itens in ([vk2, teto], [vk2, apagar]):
            v = self.validar(itens, hoje, cals)
            self.assertTrue(self.erro_5(v), v.erros)
            self.assertEqual(aviso_80(v), [])
        # o teto com a ordem do plano (escopo R4: 8/9 vendidas): aviso dos 80% pelo item, como o item de preço
        v = self.validar([vk2, dict(teto, excecao="dono", ordem_id=PD.ORDEM_ID)], hoje, cals)
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(aviso_80(v) and not any("sem item da Balcony" in a for a in aviso_80(v)), v.avisos)
        # sem nada da Balcony no plano: o aviso de "já no mercado", como antes
        v = self.validar([vk2], hoje, cals)
        self.assertEqual(self.erros_g(v), [])
        self.assertTrue(any("sem item da Balcony" in a for a in aviso_80(v)), v.avisos)

    # ---------- (4) C4: a noite cheia só com o lote não ganha a proteção da esgotada
    def test_noite_cheia_so_com_lote_sem_protecao(self):
        """01/12, noite 14/12 (D13): King Spa 7 7/7 a R$ 1.110, 4 delas de lote suspeito. O pace gravava a proteção (piso
        R$ 2.924, o mesmo item que sem o lote); cancelado o lote (3/7 a D12, à frente da curva), a noite ficava em
        R$ 2.924 sem item. Sem a proteção, o motor a leva a R$ 1.221."""
        hoje, n = date(2026, 12, 1), "2026-12-14"
        anc = anc_semana(n, p25=900, p50=1200, p75=1500, p90=1900, mx=2200)
        rg = {"VK7": {n: {"date": n, "min_price": "-30", "min_price_type": "percent_base", "reason": "Pace"}}}
        cheia = {"VK7": {n: row(1110, "7/7")}}
        sem_lote = self.por(self.plano(cheia, hoje, 13, anc, regras=rg))[("VK7", n)]
        self.assertTrue(sem_lote["protecao"])                                # noite cheia sem lote: protegida
        self.assertEqual(sem_lote["min_price"], 2924)
        res = self.plano(cheia, hoje, 13, anc, regras=rg, suspeitas={"VK7": {n: 4}})
        self.assertNotIn(("VK7", n), self.por(res))
        self.assertIn("esgotada só com lote suspeito (7/7, 4 de lote; C4): sem proteção",
                      [x["motivo"] for x in res["fora"] if (x["quarto"], x["data"]) == ("VK7", n)][0])
        # cheia mesmo sem o lote (overbooking 8/7 com 1 de lote): segue protegida
        res = self.plano({"VK7": {n: row(1110, "8/7")}}, hoje, 13, anc, regras=rg, suspeitas={"VK7": {n: 1}})
        self.assertTrue(self.por(res)[("VK7", n)]["protecao"])
        # a rodada depois do cancelamento do lote (3/7, D12): sem a proteção gravada, o motor sobe da reta
        res = self.plano({"VK7": {n: row(1110, "3/7")}}, date(2026, 12, 2), 12, anc)
        self.assertEqual(self.linha(res, "VK7", n)["status"], "frente")
        self.assertEqual(self.por(res)[("VK7", n)]["min_price"], 1221)
        # com a proteção gravada (o que o pace fazia), a mesma noite ficava nos R$ 2.924
        res = self.plano({"VK7": {n: row(2924, "3/7")}}, date(2026, 12, 2), 12, anc,
                         regras={"VK7": {n: regra_protecao(self.cfg, "VK7", n, 2924)}})
        self.assertNotIn(("VK7", n), self.por(res))


class TestRevisao6(Base):
    """Revisão 6 de 01/12 do "Aplique tudo": (1) o sem_efeito compara o item com o piso e o teto da regra vigente, não
    com os do recálculo (na rotina leve, o das 07:53, anterior à gravação da manhã); (2) C4: no empate do passo com e sem
    o lote suspeito, fica a decisão sem o lote (status, alvo e teto do item)."""

    ANC = {"p25": 900, "p50": 1200, "p75": 1500, "p90": 1900, "mx": 2200, "busca": "2026-11-30"}

    def caminho_cli(self, res, regras, cals, hoje, ordens):
        """Os itens do plano pelo caminho da CLI (pace.main): ajustar_tetos e sem_efeito, com os calendários crus."""
        with PD.com_ordens(ordens):
            its, apg = pace.ajustar_tetos(self.cfg, [dict(x) for x in res["itens"]], regras, cals, hoje=hoje) \
                if regras else ([dict(x) for x in res["itens"]], [])
            return pace.sem_efeito(self.cfg, its, cals, regras, {(x["quarto"], x["data"]) for x in apg})

    # ---------- (1) sem_efeito com a regra vigente
    def test_sem_efeito_usa_a_regra_vigente(self):
        n = "2026-12-10"
        rp = TestRevisao5.regra_piso_teto
        it = {"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 1562.1, "max_price": 1562.1, "motivo": "teste"}
        rec = {"Balcony": {n: row(1562.1, "0/6", 1562.1, 1562.1)}}            # recálculo das 07:53 (regra de ontem)
        # a regra gravada de manhã (R$ 1.422,40) é a vigente: o item muda o preço e fica (antes: "sem efeito")
        fica, nulos = pace.sem_efeito(self.cfg, [it], rec, {"Balcony": {n: rp(self, "Balcony", n, 1422.4)}}, set())
        self.assertEqual((fica, nulos), ([it], []))
        # a regra vigente já no valor do item: sem efeito, como antes (com o recálculo dela ou sem recálculo da noite)
        for cal in (rec, {}):
            fica, nulos = pace.sem_efeito(self.cfg, [it], cal, {"Balcony": {n: rp(self, "Balcony", n, 1562.1)}}, set())
            self.assertEqual((fica, nulos), ([], [it]))
        # revisão 7 de 01/12: com o recálculo velho (R$ 1.422,40, de antes da gravação da regra), o item fica: o --precos
        # do validador traz esse calendário, e sem o item ele conferiria o preço velho
        cal = {"Balcony": {n: row(1422.4, "0/6", 1422.4, 1422.4)}}
        fica, nulos = pace.sem_efeito(self.cfg, [it], cal, {"Balcony": {n: rp(self, "Balcony", n, 1562.1)}}, set())
        self.assertEqual((fica, nulos), ([it], []))
        # sem regra na noite: vale o recálculo, como antes
        self.assertEqual(pace.sem_efeito(self.cfg, [it], rec, {}, set()), ([], [it]))
        self.assertEqual(pace.sem_efeito(self.cfg, [it], {"Balcony": {n: row(1422.4, "0/6", 1422.4, 1422.4)}}, {},
                                         set()), ([it], []))
        # regra vigente só com piso no valor do item (sem teto): o teto do item é novo, fica (o recálculo não conta)
        so_piso = {k: x for k, x in rp(self, "Balcony", n, 1562.1).items() if not k.startswith("max_price")}
        self.assertEqual(pace.sem_efeito(self.cfg, [it], rec, {"Balcony": {n: so_piso}}, set()), ([it], []))

    def test_rotina_leve_trava_da_regra_g_nao_some(self):
        """01/12, noite 10/12 (D9), ordens reais. Ontem: Balcony com piso = teto em +23% (R$ 1.562,10). Manhã: King Spa 7
        R$ 1.430 (6/7), King Spa 2 R$ 1.900 (0/2); o pace leva a King Spa 7 a R$ 1.574, a King Spa 2 a R$ 2.090 e desce a
        Balcony a R$ 1.422,40 (Regra G). Rotina leve: a King Spa 7 vende a última unidade (recálculo novo só dela); King
        Spa 2 e Balcony com o recálculo das 07:53. Antes: o item da trava da Balcony (R$ 1.422 a R$ 1.562) saía como "sem
        efeito (já vigente)" e o validador dava "ERRO Regra G 2026-12-10: Balcony 1562 mais de 5% abaixo do alvo 1710",
        travando o plano leve (com a proteção da King Spa 7). Em 9fa810a, sem a trava, o plano passava."""
        hoje, n = date(2026, 12, 1), "2026-12-10"
        anc = anc_semana(n, **self.ANC)
        rp = TestRevisao5.regra_piso_teto
        b = float(self.cfg["por_curto"]["Balcony"]["base"])
        ontem = {"Balcony": {n: rp(self, "Balcony", n, round(b * 1.23, 2), "Regra G (ontem)")},
                 "VK7": {n: {"date": n, "min_price": "-4", "min_price_type": "percent_base", "max_price": "62",
                             "max_price_type": "percent_base", "reason": "Escada (ontem)"}}}
        manha = {"VK7": {n: row(1430, "6/7", 1420.8, 2400)}, "VK2": {n: row(1900, "0/2", 1900, 2400)},
                 "Balcony": {n: row(1562.1, "0/6", 1562.1, 1562.1)}}
        agora_m = dt.datetime(2026, 12, 1, 10, 53, tzinfo=dt.timezone.utc)
        res_m = self.plano(manha, hoje, 9, anc, ordens=ORDENS_REAIS, regras=ontem, agora=agora_m)
        its_m, _ = self.caminho_cli(res_m, ontem, manha, hoje, ORDENS_REAIS)
        pm = self.por({"itens": its_m})
        self.assertEqual((pm[("VK7", n)]["min_price"], pm[("VK2", n)]["min_price"], pm[("Balcony", n)]["min_price"]),
                         (1574, 2090, 1422.4))
        # gravado de manhã: as regras vigentes passam a ser as dos itens (piso = teto)
        rg = dict(ontem, **{q: {n: rp(self, q, n, float(pm[(q, n)]["min_price"]))} for q in ("VK7", "VK2", "Balcony")})
        lo7 = round(float(self.cfg["por_curto"]["VK7"]["base"]) * (1 + float(rg["VK7"][n]["min_price"]) / 100), 2)
        leve = dict(manha, VK7={n: row(lo7, "7/7", lo7, lo7)})
        res = self.plano(leve, hoje, 9, anc, ordens=ORDENS_REAIS, regras=rg, noites_filtro={("VK7", n)},
                         agora=dt.datetime(2026, 12, 1, 19, 53, tzinfo=dt.timezone.utc))
        fica, nulos = self.caminho_cli(res, rg, leve, hoje, ORDENS_REAIS)
        self.assertEqual(nulos, [])
        p = self.por({"itens": fica})
        self.assertTrue(p[("VK7", n)]["protecao"])
        bi = p[("Balcony", n)]
        self.assertEqual((bi["min_price"], bi["max_price"], bi["preco_recalculo"]), (1562.1, 1562.1, 1562.1))
        self.assertAlmostEqual(bi["preco_antes"], 1422.4, places=2)
        self.assertIn("10% por rodada a D9", bi["regra_g_trava"])
        plano = {"hoje": hoje.isoformat(), "itens": fica, "ancora_em_protecao": res["ancora_em_protecao"]}
        cod, saida = TestRevisao5.rodar_cli(plano, leve, hoje, 9, True)        # a Balcony com a coleta das 07:53
        self.assertEqual(cod, 0, saida)
        self.assertNotIn("ERRO", saida)
        self.assertIn("pela trava da Regra G", saida)
        # sem o item da Balcony (o que o sem_efeito fazia): ERRO, o plano leve inteiro trava
        cod, saida = TestRevisao5.rodar_cli(dict(plano, itens=[x for x in fica if x["quarto"] != "Balcony"]), leve,
                                            hoje, 9, True)
        self.assertEqual(cod, 1, saida)
        self.assertIn("ERRO Regra G 2026-12-10: Balcony 1562 mais de 5% abaixo do alvo 1710", saida)

    def test_rotina_leve_regra_g_sem_trava_nao_some(self):
        """Variante silenciosa (já em 9fa810a): 07/12, noite 17/12. Recálculo das 07:53 da Balcony a R$ 1.511,30 (regra de
        ontem, piso = teto) e a regra da manhã a R$ 1.422,40; a King Spa 7 vende (4/7) e sobe a R$ 1.742. O item da Regra
        G a R$ 1.511,30 saía como "sem efeito" e a Balcony ficava nos R$ 1.422 (alvo R$ 1.568)."""
        hoje, n = date(2026, 12, 7), "2026-12-17"
        anc = anc_semana(n, **self.ANC)
        rp = TestRevisao5.regra_piso_teto
        rg = {"Balcony": {n: rp(self, "Balcony", n, 1422.4)}, "VK7": {n: rp(self, "VK7", n, 1574)},
              "VK2": {n: rp(self, "VK2", n, 2030)}}
        lo7 = round(float(self.cfg["por_curto"]["VK7"]["base"]) * (1 + float(rg["VK7"][n]["min_price"]) / 100), 2)
        leve = {"VK7": {n: row(lo7, "4/7", lo7, lo7)}, "VK2": {n: row(2500, "0/2")},
                "Balcony": {n: row(1511.3, "0/6", 1511.3, 1511.3)}}
        res = self.plano(leve, hoje, 10, anc, ordens=ORDENS_REAIS, regras=rg, noites_filtro={("VK7", n)},
                         agora=dt.datetime(2026, 12, 7, 19, 53, tzinfo=dt.timezone.utc))
        fica, nulos = self.caminho_cli(res, rg, leve, hoje, ORDENS_REAIS)
        self.assertEqual(nulos, [])
        p = self.por({"itens": fica})
        self.assertEqual(p[("VK7", n)]["min_price"], 1742)
        self.assertEqual((p[("Balcony", n)]["min_price"], p[("Balcony", n)]["preco_recalculo"]), (1511.3, 1511.3))
        v = self.validar(fica, hoje, leve, res)
        self.assertEqual(v.erros, [])

    # ---------- (2) C4: empate do passo com e sem o lote
    def test_lote_no_empate_nao_sobe_o_teto(self):
        """King Spa 7 a R$ 1.500 com 5/7, 2 delas de lote suspeito; King Spa 2 1/2, Balcony 1/6; mercado p50 R$ 1.500 e
        p90 R$ 2.600. O passo com e sem o lote é o mesmo, e o motor ficava com a decisão pelas brutas: teto de R$ 3.487
        (p83, "frente") no Natal (ordens reais, D14) e na noite sem ordem de escada (D11). Tem de dar o mesmo item que as
        mesmas 3 vendas de verdade sem lote."""
        casos = ((date(2026, 12, 9), "2026-12-23", ORDENS_REAIS, (2565, 2729.0), "ritmo"),
                 (date(2026, 12, 4), "2026-12-15", {}, (1651, 2974.0), "frente"))
        for hoje, n, ordens, (mn, mx), st in casos:
            k = (date.fromisoformat(n) - hoje).days
            anc = anc_semana(n, p25=1100, p50=1500, p75=1900, p90=2600, mx=3200)
            rg = {"VK7": {n: {"date": n, "min_price": "1", "min_price_type": "percent_base", "reason": "Pace"}}}

            def item(mu, suspeitas):
                cals = {"VK7": {n: row(1500, mu)}, "VK2": {n: row(1500, "1/2")}, "Balcony": {n: row(1200, "1/6")}}
                res = self.plano(cals, hoje, k, anc, ordens=ordens, regras=rg, suspeitas=suspeitas)
                fica, _ = self.caminho_cli(res, rg, cals, hoje, ordens)
                v = self.validar(fica, hoje, cals, res, ordens=ORDENS_REAIS, suspeitas=suspeitas)
                return self.por({"itens": fica})[("VK7", n)], self.linha(res, "VK7", n), v
            gemeo, ln_g, _ = item("3/7", None)
            lote, ln, v = item("5/7", {"VK7": {n: 2}})
            self.assertEqual((gemeo["min_price"], gemeo["max_price"]), (mn, mx), n)
            self.assertEqual((lote["min_price"], lote["max_price"]), (mn, mx), n)     # antes: max 3487
            self.assertEqual(ln["status"], st)
            self.assertEqual((ln["status"], ln["alvo_enviado"]), (ln_g["status"], ln_g["alvo_enviado"]))
            self.assertEqual(lote["pace"]["vendidas"], 3)
            self.assertEqual(ln["lote_suspeito"], 2)
            self.assertIn("2 de lote suspeito fora da conta da subida", lote["motivo"])
            self.assertEqual(v.erros, [])
            # sem o arquivo de lote, as 5 vendidas contam (como antes): teto pelo p83
            bruta, ln_b, _ = item("5/7", None)
            self.assertEqual((bruta["min_price"], bruta["max_price"], ln_b["status"]), (mn, 3487.0, "frente"))
            self.assertNotIn("lote suspeito", bruta["motivo"])



class TestRevisao7(Base):
    """Revisão 7 de 01/12 do "Aplique tudo": o validador vê o preço vigente do pace. Na rotina leve, o --precos traz o
    recálculo das 07:53 dos quartos sem movimento (o SKILL.md proíbe recalcular quarto só para a coerência e manda
    validar com --aceitar-velho), anterior à gravação da manhã; o pace usa o preço dentro do piso/teto vigente
    (preco_no_vigente) e grava no plano a lista `precos_vigentes`; o validador usa o preço da lista quando o --precos
    bate com o `preco_recalculo` dela. O sem_efeito só tira o item quando o recálculo também mostra o valor dele.
    Cenários A a G pela CLI de verdade (pace.py plano -> gravação simulada -> rotina leve -> validar_plano.py com
    --aceitar-velho), com dados/quartos.json e as ordens reais; nada é gravado em dados/."""

    @classmethod
    def setUpClass(cls):
        from comum import carregar_quartos
        cls.real = carregar_quartos()  # pace.main e validar_plano.main leem dados/quartos.json

    # ---------- ajudas
    def b(self, q):
        return float(self.real["por_curto"][q]["base"])

    def pct(self, q, reais, cima=True):
        x = (float(reais) / self.b(q) - 1) * 100
        return math.ceil(x - 1e-9) if cima else math.floor(x + 1e-9)

    def ef(self, q, p):
        return round(self.b(q) * (1 + float(p) / 100), 2)

    def regra(self, q, n, piso=None, teto=None, motivo="ontem"):
        r = {"date": n, "reason": motivo}
        if piso is not None:
            r.update(min_price=str(self.pct(q, piso)), min_price_type="percent_base")
        if teto is not None:
            r.update(max_price=str(max(self.pct(q, teto, False), self.pct(q, piso) if piso is not None else -100)),
                     max_price_type="percent_base")
        return r

    def vig(self, q, g, campo):
        return self.ef(q, g[campo]) if g and g.get(campo) not in (None, "") else None

    @staticmethod
    def dia(n, preco, mu, mn=None, mx=None):
        return {"date": n, "price": preco, "min_price": preco if mn is None else mn,
                "max_price": 5000 if mx is None else mx, "mu_occupancy": mu, "num_bookings": int(mu.split("/")[0])}

    @staticmethod
    def anc(n, p25, p50, p75, p90, mx, tipo="semana", busca="2026-11-30"):
        return {"noites": {n: {"p25": p25, "p50": p50, "p75": p75, "p90": p90, "max": mx, "n": 19, "busca_em": busca,
                               "tipo": tipo, "p50_medido": True}}, "por_tipo": {}}

    def regra_de_item(self, q, it, antiga):
        """A regra por data depois de gravar o item (a API mescla os campos; piso e teto em percent_base)."""
        r = dict(antiga or {"date": it["data"]}, reason=it.get("motivo", "")[:250])
        if it.get("min_price") is not None:
            r.update(min_price=str(self.pct(q, it["min_price"])), min_price_type="percent_base")
        if it.get("max_price") is not None:
            pm = self.pct(q, it["max_price"], False)
            if r.get("min_price") not in (None, ""):
                pm = max(pm, int(r["min_price"]))
            r.update(max_price=str(pm), max_price_type="percent_base")
        return r

    def rodar(self, tmp, tag, hoje, dias, rec, regras, anc, noites, idades, lote=None, velho=True):
        """pace.py plano (main) e validar_plano.py (main) como na rotina: (cod do validador, saída do validador, plano,
        plano de apagar, saída do pace). Recálculo, regras, âncora, ledger e lote em arquivos temporários."""
        import io
        from contextlib import redirect_stdout
        from unittest import mock
        import validar_plano as VP

        def w(nome, obj):
            caminho = os.path.join(tmp, f"{tag}_{nome}.json")
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False)
            return caminho
        lt = w("lote", {"noites": lote or {}})
        saida = os.path.join(tmp, f"{tag}_plano.json")
        args = ["plano", "--hoje", hoje.isoformat()]
        args += [f"{q}=" + w(f"rec_{q}", {"data": {"pricing_array": ls}}) for q, ls in rec.items()]
        args += ["--dias", str(dias), "--ancora", w("anc", anc), "--passos", w("passos", {"passos": []}),
                 "--suspeitas", lt, "--saida", saida, "--regras"]
        args += [f"{q}=" + w(f"ov_{q}", {"data": {"overrides": list(d.values())}}) for q, d in regras.items()]
        if noites is not None:
            args += ["--noites"] + noites
        out = io.StringIO()
        with mock.patch.object(pace, "hoje_brt", lambda cfg=None: hoje), redirect_stdout(out):
            self.assertEqual(pace.main(args), 0, out.getvalue()[-1500:])
        with open(saida, encoding="utf-8") as f:
            plano = json.load(f)
        ap = saida.replace(".json", "_apagar.json")
        apagar = []
        if os.path.exists(ap):
            with open(ap, encoding="utf-8") as f:
                apagar = json.load(f)["itens"]
        agora = dt.datetime.now(dt.timezone.utc)
        coleta = {"rooms": {q: {"last_refreshed_at": (agora - dt.timedelta(hours=idades.get(q, 1))).isoformat(),
                                "days": [{"date": r["date"], "price": float(r["price"]),
                                          "min_price": float(r["min_price"]),
                                          "multi_unit_occupancy": r["mu_occupancy"]} for r in ls]}
                            for q, ls in rec.items()}}
        cod, txt = self.validar_cli(saida, w("coleta", coleta), hoje, lt, velho)
        return cod, txt, plano, apagar, out.getvalue()

    @staticmethod
    def validar_cli(plano, coleta, hoje, lote, velho=True):
        import io
        from contextlib import redirect_stdout
        import validar_plano as VP
        out = io.StringIO()
        with redirect_stdout(out):
            cod = VP.main([plano, "--hoje", hoje.isoformat(), "--precos", coleta, "--suspeitas", lote]
                          + (["--aceitar-velho"] if velho else []))
        return cod, out.getvalue()

    def sequencia(self, tmp, hoje, dias, rec, regras, anc, mov, idade=9, lote=None):
        """Manhã (07:53, rotina completa) -> gravação (apagar antes, depois os itens) -> rotina leve com os movimentos
        `mov` [(quarto, noite, +1/-1)]: só os quartos com movimento ganham recálculo novo (preço dentro da regra
        gravada); os outros ficam com o recálculo da manhã (`idade` h, --aceitar-velho), --noites do movimento."""
        regras = {q: dict(d) for q, d in regras.items()}
        cod_m, txt_m, pm, apg_m, _ = self.rodar(tmp, "m", hoje, dias, rec, regras, anc, None, {}, lote, velho=False)
        self.assertEqual(cod_m, 0, txt_m)
        for a in apg_m:
            regras.get(a["quarto"], {}).pop(a["data"], None)
        for it in pm["itens"]:
            if it.get("tipo") == "data":
                regras.setdefault(it["quarto"], {})[it["data"]] = self.regra_de_item(
                    it["quarto"], it, regras.get(it["quarto"], {}).get(it["data"]))
        leve = json.loads(json.dumps(rec))
        movidos, noites = set(), []
        for q, n, d in mov:
            for r in leve[q]:
                if r["date"] == n:
                    v, t = (int(x) for x in r["mu_occupancy"].split("/"))
                    r["mu_occupancy"], r["num_bookings"] = f"{v + d}/{t}", v + d
            movidos.add(q)
            noites.append(f"{q}={n}")
        for q in movidos:
            for r in leve[q]:
                g = regras.get(q, {}).get(r["date"])
                lo, hi = self.vig(q, g, "min_price"), self.vig(q, g, "max_price")
                p = float(r["price"])
                p = max(p, lo) if lo is not None else p
                p = max(min(p, hi), lo or 0) if hi is not None else p
                r.update(price=round(p, 2), min_price=lo if lo is not None else r["min_price"],
                         max_price=hi if hi is not None else 5000)
        idades = {q: (1 if q in movidos else idade) for q in leve}
        cod, txt, pl, apg, txt_p = self.rodar(tmp, "l", hoje, dias, leve, regras, anc, noites, idades, lote)
        return {"manha": pm, "regras": regras, "leve": leve, "cod": cod, "txt": txt, "plano": pl, "apagar": apg,
                "pace": txt_p, "plano_arq": os.path.join(tmp, "l_plano.json"), "coleta": os.path.join(tmp, "l_coleta.json"),
                "lote": os.path.join(tmp, "l_lote.json")}

    def sem_lista(self, tmp, r, hoje, tirar=()):
        """O mesmo plano leve validado sem a lista `precos_vigentes` (e sem os itens dos quartos `tirar`)."""
        pl = dict(r["plano"], itens=[x for x in r["plano"]["itens"] if x["quarto"] not in tirar])
        pl.pop("precos_vigentes", None)
        arq = os.path.join(tmp, "sem_lista.json")
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(pl, f, ensure_ascii=False)
        return self.validar_cli(arq, r["coleta"], hoje, r["lote"])

    def com_lista_sem(self, tmp, r, hoje, tirar):
        """O mesmo plano leve com a lista, sem os itens dos quartos `tirar` (o que o sem_efeito de dcb3e71 fazia)."""
        pl = dict(r["plano"], itens=[x for x in r["plano"]["itens"] if x["quarto"] not in tirar])
        arq = os.path.join(tmp, "com_lista.json")
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(pl, f, ensure_ascii=False)
        return self.validar_cli(arq, r["coleta"], hoje, r["lote"])

    @staticmethod
    def itens(r, q):
        return [x for x in r["plano"]["itens"] if x["quarto"] == q]

    # ---------- A: regra dos 80% gravada de manhã, venda e cancelamento na leve
    def test_a_regra_dos_80_na_leve(self):
        """Completa 04/12, noite 05/12: a regra dos 80% leva a Balcony de R$ 2.540 ao mercado do quarto sem banheira
        (R$ 1.003,30). Leve: a King Spa 7 vende (7/7) e a King Spa 2 cancela (1/2; 8 de 9). Em dcb3e71: "sem efeito (já
        vigente): Balcony ... 1003.3" e "ERRO Regra G 2026-12-05: Balcony 2540 acima da suíte ... (2210)"; em 9fa810a,
        01312b6 e 8aad066, cod 0. Também em D0 e em D3."""
        for hoje, n in ((date(2026, 12, 4), "2026-12-05"), (date(2026, 12, 4), "2026-12-04"),
                        (date(2026, 12, 2), "2026-12-05")):
            with self.subTest(hoje=hoje, noite=n), tempfile.TemporaryDirectory() as tmp:
                rec = {"VK7": [self.dia(n, 2915.2, "6/7", 1613.2)], "VK2": [self.dia(n, 2376.8, "2/2")],
                       "Balcony": [self.dia(n, 2540.0, "4/6", 2540.0, 2540.0)]}
                regras = {"VK7": {n: {"date": n, "min_price": "9", "min_price_type": "percent_base", "reason": "Pace"}},
                          "VK2": {}, "Balcony": {n: self.regra("Balcony", n, 2540.0, 2540.0, "Regra G (ontem)")}}
                r = self.sequencia(tmp, hoje, (date.fromisoformat(n) - hoje).days, rec, regras,
                                   self.anc(n, 1173, 1564, 1955, 2502, 2972), [("VK7", n, 1), ("VK2", n, -1)], idade=7)
                self.assertEqual(r["cod"], 0, r["txt"])
                self.assertNotIn("sem efeito (já vigente): Balcony", r["pace"])
                bi = self.itens(r, "Balcony")
                self.assertEqual([(x["min_price"], x["max_price"], x["ordem_id"]) for x in bi],
                                 [(1003.3, 1003.3, PD.ORDEM_ID)])
                self.assertIn(f"no mercado do quarto sem banheira pela ordem {PD.ORDEM_ID} (8/9", r["txt"])
                vg = {(x["quarto"], x["data"]): x for x in r["plano"]["precos_vigentes"]}
                self.assertEqual((vg[("Balcony", n)]["preco"], vg[("Balcony", n)]["preco_recalculo"]), (1003.3, 2540.0))
                # sem o item da Balcony (o sem_efeito de dcb3e71), a lista basta: "já no mercado"
                cod, txt = self.com_lista_sem(tmp, r, hoje, ("Balcony",))
                self.assertEqual(cod, 0, txt)
                self.assertIn("já no mercado", txt)
                self.assertIn("aviso calendário velho", txt)
                # sem o item e sem a lista: o calendário velho, ERRO como em dcb3e71 (o validador segue conservador)
                cod, txt = self.sem_lista(tmp, r, hoje, ("Balcony",))
                self.assertEqual(cod, 1, txt)
                self.assertIn("Balcony 2540 acima da suíte com banheira mais barata livre", txt)

    # ---------- B: King Spa de referência com o calendário das 07:53
    def test_b_suite_de_referencia_com_calendario_velho(self):
        """Completa 02/12, noite 12/12 (D10): a trava sobe a Balcony a R$ 2.082,80 e a manhã grava a King Spa 2 a
        R$ 2.502. Leve: a King Spa 7 vende; King Spa 2 e Balcony com o calendário das 07:53. Em 01312b6, 8aad066 e
        dcb3e71: "ERRO Regra G 2026-12-12: teto da Balcony 2261 acima da suíte ... (1826)"; em 9fa810a, cod 0. Também
        em D3 e D1."""
        n = "2026-12-12"
        for hoje in (date(2026, 12, 2), date(2026, 12, 9), date(2026, 12, 11)):
            with self.subTest(hoje=hoje), tempfile.TemporaryDirectory() as tmp:
                rec = {"VK7": [self.dia(n, 1803.5, "1/7")], "VK2": [self.dia(n, 1825.9, "0/2")],
                       "Balcony": [self.dia(n, 1341.2, "1/6")]}
                r = self.sequencia(tmp, hoje, (date.fromisoformat(n) - hoje).days, rec, {"VK7": {}, "VK2": {}, "Balcony": {}},
                                   self.anc(n, 1188, 1584, 1980, 2534, 3010), [("VK7", n, 1)])
                self.assertEqual(r["cod"], 0, r["txt"])
                self.assertNotIn("ERRO", r["txt"])
                b = self.itens(r, "Balcony")[0]
                vg = {(x["quarto"], x["data"]): x for x in r["plano"]["precos_vigentes"]}
                self.assertEqual(vg[("VK2", n)]["preco_recalculo"], 1825.9)
                self.assertGreater(vg[("VK2", n)]["preco"], b["max_price"])
                self.assertIn(f"VK2 {n} R$ 1826 → R$", r["txt"])
                # sem a lista: o validador lê a King Spa 2 velha e barra (como em dcb3e71)
                cod, txt = self.sem_lista(tmp, r, hoje)
                self.assertEqual(cod, 1, txt)
                self.assertIn("acima da suíte com banheira mais barata livre (1826)", txt)

    # ---------- C: D0, a trava segura a Balcony sem item
    def test_c_d0_trava_sem_item(self):
        """D0 07/12: a manhã desce a Balcony de R$ 1.400 a R$ 1.117,60. Leve: a King Spa 7 vende (4/7) e a King Spa 2
        esgota; a trava (D0 nunca sobe) segura a Balcony sem item e o validador conferia o calendário das 07:53: "ERRO
        ... Balcony 1400 acima da suíte ... (1391)". Em 9fa810a, cod 0."""
        n = "2026-12-07"
        hoje = date(2026, 12, 7)
        for mov in ([("VK7", n, 1), ("VK2", n, 1)], [("VK2", n, 1)]):
            with self.subTest(mov=mov), tempfile.TemporaryDirectory() as tmp:
                rec = {"VK7": [self.dia(n, 1450, "3/7")], "VK2": [self.dia(n, 1250, "1/2")],
                       "Balcony": [self.dia(n, 1400, "0/6")]}
                r = self.sequencia(tmp, hoje, 0, rec, {"VK7": {}, "VK2": {}, "Balcony": {}},
                                   self.anc(n, 700, 900, 1100, 1400, 1600, busca="2026-11-27"), mov)
                self.assertEqual(r["cod"], 0, r["txt"])
                self.assertEqual(self.itens(r, "Balcony"), [])
                self.assertIn("Balcony 1118 abaixo do alvo", r["txt"])
                self.assertIn("em D0 a Balcony nunca sobe", r["txt"])
                self.assertNotIn("Balcony 1400", r["txt"])

    # ---------- D: regra dos 80% e cancelamento na leve (cli_80)
    def test_d_regra_dos_80_e_cancelamento(self):
        """01/12, noite 04/12 (D3). Ontem: Balcony piso = teto em R$ 965,20; manhã 9 de 9 vendidas, a regra dos 80% leva
        a Balcony a R$ 1.003,30. Leve: a King Spa 2 cancela (8 de 9). Em dcb3e71: "sem efeito" e "ERRO ... Balcony 965
        mais de 5% abaixo do alvo 1989"; em 8aad066, cod 0."""
        hoje, n = date(2026, 12, 1), "2026-12-04"
        pb = self.ef("Balcony", self.pct("Balcony", 965.2))
        p7, p2 = self.ef("VK7", self.pct("VK7", 1200)), self.ef("VK2", self.pct("VK2", 1070))
        regras = {"Balcony": {n: self.regra("Balcony", n, pb, pb, "Regra G (ontem)")},
                  "VK7": {n: self.regra("VK7", n, p7, None, "Pace (ontem)")},
                  "VK2": {n: self.regra("VK2", n, p2, None, "Pace (ontem)")}}
        rec = {"VK7": [self.dia(n, p7, "7/7")], "VK2": [self.dia(n, p2, "2/2")], "Balcony": [self.dia(n, pb, "0/6", pb, pb)]}
        with tempfile.TemporaryDirectory() as tmp:
            r = self.sequencia(tmp, hoje, 3, rec, regras, self.anc(n, 1300, 1700, 2100, 2600, 3200, tipo="fds"),
                               [("VK2", n, -1)], idade=12)
            self.assertEqual(r["cod"], 0, r["txt"])
            self.assertEqual([(x["min_price"], x["ordem_id"]) for x in self.itens(r, "Balcony")], [(1003.3, PD.ORDEM_ID)])
            self.assertIn("Balcony 1003 abaixo do alvo 1989 no mercado do quarto sem banheira", r["txt"])

    # ---------- E: trava de manhã e King Spa 2 velha na leve (cli_ref)
    def test_e_trava_com_king_spa_velha(self):
        """01/12, noites 11/12 e 12/12. Ontem: King Spa 7 e 2 com piso e a Balcony na Regra G; a manhã (4/7, 1/2) sobe a
        King Spa 2 e a trava sobe a Balcony um passo; leve: a King Spa 7 vende, King Spa 2 com o calendário velho.
        Antes: "ERRO ... teto da Balcony 2235 acima da suíte ... (2108)"; em 9fa810a, cod 0."""
        hoje = date(2026, 12, 1)
        for n, (q7, q2) in (("2026-12-11", (2150, 2100)), ("2026-12-12", (2250, 2200))):
            with self.subTest(noite=n), tempfile.TemporaryDirectory() as tmp:
                p7, p2 = self.ef("VK7", self.pct("VK7", q7)), self.ef("VK2", self.pct("VK2", q2))
                pb = self.ef("Balcony", self.pct("Balcony", 0.88 * min(p7, p2)))
                regras = {"Balcony": {n: self.regra("Balcony", n, pb, pb, "Regra G (ontem)")},
                          "VK7": {n: self.regra("VK7", n, p7, None, "Pace (ontem)")},
                          "VK2": {n: self.regra("VK2", n, p2, None, "Pace (ontem)")}}
                rec = {"VK7": [self.dia(n, p7, "4/7")], "VK2": [self.dia(n, p2, "1/2")],
                       "Balcony": [self.dia(n, pb, "0/6", pb, pb)]}
                r = self.sequencia(tmp, hoje, (date.fromisoformat(n) - hoje).days, rec, regras,
                                   self.anc(n, 1300, 1700, 2100, 2600, 3200, tipo="fds"), [("VK7", n, 1)], idade=12)
                self.assertEqual(r["cod"], 0, r["txt"])
                self.assertNotIn("ERRO", r["txt"])
                cod, txt = self.sem_lista(tmp, r, hoje)
                self.assertEqual(cod, 1, txt)
                self.assertIn("ERRO Regra G", txt)

    # ---------- F: 9 de 9 -> 8 de 9 na leve, com a descida da decisão 17 da King Spa 2
    def test_f_regra_dos_80_e_decisao_17(self):
        """01/12, noite 03/12 (D2). Ontem: King Spa 7 e 2 esgotadas na proteção (R$ 2.923) e a Balcony a R$ 635; a manhã
        leva a Balcony ao mercado (R$ 685,80). Leve: a King Spa 2 cancela (decisão 17: desce da proteção à reta). Em
        dcb3e71: "sem efeito" da Balcony e "ERRO ... Balcony 635 mais de 5% abaixo do alvo 2423", travando a descida da
        King Spa 2 junto."""
        hoje, n = date(2026, 12, 1), "2026-12-03"
        p7, p2 = self.pct("VK7", 2923), self.pct("VK2", 2923)
        lo7, lo2 = self.ef("VK7", p7), self.ef("VK2", p2)
        pb = self.pct("Balcony", 635)
        xb = self.ef("Balcony", pb)
        regras = {"VK7": {n: {"date": n, "min_price": str(p7), "min_price_type": "percent_base", "reason": PROTECAO}},
                  "VK2": {n: {"date": n, "min_price": str(p2), "min_price_type": "percent_base",
                              "reason": PROTECAO.replace("7/7", "2/2")}},
                  "Balcony": {n: {"date": n, "min_price": str(pb), "min_price_type": "percent_base", "max_price": str(pb),
                                  "max_price_type": "percent_base", "reason": "Balcony no mercado (régua anterior)"}}}
        rec = {"VK7": [self.dia(n, lo7, "7/7")], "VK2": [self.dia(n, lo2, "2/2")],
               "Balcony": [self.dia(n, xb, "1/6", xb, xb)]}
        with tempfile.TemporaryDirectory() as tmp:
            r = self.sequencia(tmp, hoje, 2, rec, regras, self.anc(n, 900, 1200, 1500, 1900, 2200), [("VK2", n, -1)])
            self.assertEqual(r["cod"], 0, r["txt"])
            self.assertIn("decisão 17", self.itens(r, "VK2")[0]["motivo"])
            self.assertEqual([(x["min_price"], x["ordem_id"]) for x in self.itens(r, "Balcony")], [(685.8, PD.ORDEM_ID)])
            self.assertIn("no mercado do quarto sem banheira", r["txt"])

    # ---------- G: rotina real de 30/11 (noite 14/12, lote suspeito na King Spa 7), reduzida à Villa
    def test_g_cancelamento_com_lote_e_balcony_sem_item(self):
        """30/11, noite 14/12 (D14), regras e recálculos de 30/11: King Spa 7 7/7 a R$ 1.110 com 2 de lote suspeito (C4:
        sem proteção), King Spa 2 2/2 a R$ 1.105 (a manhã grava a proteção) e a Balcony 0/6 a R$ 965 (a manhã a sobe).
        Leve: cancelamento na King Spa 7; a Balcony fica sem item, dentro da faixa, e o validador lia o calendário das
        07:53: "ERRO ... Balcony 965 mais de 5% abaixo do alvo" em 8aad066 e dcb3e71; em 01312b6 e 9fa810a, cod 0."""
        hoje, n = date(2026, 11, 30), "2026-12-14"
        regras = {"VK7": {n: {"date": n, "min_stay": 2, "min_price": "-25", "min_price_type": "percent_base",
                              "max_price": "-25", "max_price_type": "percent_base", "reason": "Escada de vendas"}},
                  "VK2": {n: {"date": n, "min_stay": 2, "min_price": "-13", "min_price_type": "percent_base",
                              "max_price": "-13", "max_price_type": "percent_base", "reason": "Escada de vendas"}},
                  "Balcony": {n: {"date": n, "min_stay": 2, "min_price": "-24", "min_price_type": "percent_base",
                                  "max_price": "-24", "max_price_type": "percent_base", "reason": "Regra G"}}}
        rec = {"VK7": [self.dia(n, 1110, "7/7", 1110, 1110)], "VK2": [self.dia(n, 1105, "2/2", 1105, 1105)],
               "Balcony": [self.dia(n, 965, "0/6", 965, 965)]}
        with tempfile.TemporaryDirectory() as tmp:
            r = self.sequencia(tmp, hoje, 14, rec, regras, self.anc(n, 630, 918, 1277, 2006, 2990, busca="2026-11-29"),
                               [("VK7", n, -1)], lote={"VK7": {n: 2}})
            self.assertEqual(r["cod"], 0, r["txt"])
            self.assertEqual(self.itens(r, "Balcony"), [])
            vg = {(x["quarto"], x["data"]): x for x in r["plano"]["precos_vigentes"]}
            self.assertEqual(vg[("Balcony", n)]["preco_recalculo"], 965.0)
            self.assertGreater(vg[("Balcony", n)]["preco"], 965.0)
            cod, txt = self.sem_lista(tmp, r, hoje)
            self.assertEqual(cod, 1, txt)
            self.assertIn("Balcony 965 mais de 5% abaixo do alvo", txt)


    # ---------- o pace: a lista no plano
    def test_pace_grava_a_lista_so_do_que_trocou(self):
        """precos_vigentes: só a suíte-noite cujo preço preco_no_vigente trocou, de D0 a `dias`; na rotina leve, só as
        noites do filtro e dos itens."""
        hoje, n, n2, fora = date(2026, 12, 7), "2026-12-17", "2026-12-15", "2026-12-20"
        rp = TestRevisao5.regra_piso_teto
        cals = {"VK7": {n: row(1450, "3/7"), n2: row(1450, "3/7")}, "VK2": {n: row(1250, "1/2"), n2: row(1250, "1/2")},
                "Balcony": {n: row(1400, "0/6"), n2: row(1400, "0/6"), fora: row(1400, "0/6")}}
        rg = {"Balcony": {x: rp(self, "Balcony", x, 1244.6) for x in (n, n2, fora)},
              "VK7": {n: {"date": n, "min_price": "-20", "min_price_type": "percent_base", "reason": "Pace"}}}
        res = self.plano(cals, hoje, 10, anc_semana(n, n2), regras=rg)
        vg = {(x["quarto"], x["data"]): x for x in res["precos_vigentes"]}
        self.assertEqual(set(vg), {("Balcony", n), ("Balcony", n2)})          # a King Spa 7 já estava dentro da regra
        self.assertEqual((vg[("Balcony", n)]["preco"], vg[("Balcony", n)]["preco_recalculo"]), (1244.6, 1400.0))
        res = self.plano(cals, hoje, 10, anc_semana(n, n2), regras=rg, noites_filtro={("VK7", n)})
        self.assertEqual({(x["quarto"], x["data"]) for x in res["precos_vigentes"]}, {("Balcony", n)})
        self.assertEqual(self.plano(cals, hoje, 10, anc_semana(n, n2))["precos_vigentes"], [])  # sem --regras

    def test_sem_efeito_exige_o_recalculo(self):
        """O item piso = teto já na regra vigente só sai como "sem efeito" quando o recálculo também mostra o valor dele
        (o --precos do validador é esse recálculo)."""
        n = "2026-12-05"
        rp = TestRevisao5.regra_piso_teto
        it = {"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 1003.3, "max_price": 1003.3, "motivo": "t"}
        rg = {"Balcony": {n: rp(self, "Balcony", n, 1003.3)}}
        for cal, sai in (({n: row(2540, "4/6", 2540, 2540)}, False),        # recálculo das 07:53 (antes da gravação)
                         ({n: row(1003.3, "4/6", 2540, 2540)}, False),      # preço já no valor, piso/teto velhos
                         ({n: row(1003.3, "4/6", 1003.3, 1003.3)}, True),   # recálculo novo
                         ({n: row(1003, "4/6", 1003, 1003)}, True),         # o PriceLabs arredonda ao real
                         ({}, True)):                                       # sem recálculo da noite: vale a regra
            fica, nulos = pace.sem_efeito(self.cfg, [it], {"Balcony": cal}, rg, set())
            self.assertEqual((fica, nulos), (([], [it]) if sai else ([it], [])), cal)

    # ---------- o validador: só vale a entrada que bate com o --precos
    def test_preco_cal_so_com_o_mesmo_calendario(self):
        hoje, n = date(2026, 12, 2), "2026-12-12"
        cals = {"VK2": {n: row(1825.9, "0/2")}}
        lst = [{"quarto": "VK2", "data": n, "preco": 2502, "preco_recalculo": 1825.9},
               {"quarto": "Balcony"}, {"quarto": "Xis", "data": n, "preco": 1, "preco_recalculo": 1}, "lixo",
               {"quarto": "VK7", "data": n, "preco": "abc", "preco_recalculo": 10}]
        v = Validador(self.cfg, hoje, precos_de(self.cfg, cals), ordens=ORDENS_REAIS, vigentes=lst)
        self.assertEqual(v.preco_cal("VK2", n), 2502.0)
        self.assertEqual(set(v.vigentes), {("VK2", n)})
        for preco in (1830, 1838.5):                                         # dentro de 1% da base (R$ 12,70)
            v = Validador(self.cfg, hoje, precos_de(self.cfg, {"VK2": {n: row(preco, "0/2")}}), vigentes=lst)
            self.assertEqual(v.preco_cal("VK2", n), 2502.0)
        for preco in (2000, 1800):                                           # outro calendário: vale o --precos
            v = Validador(self.cfg, hoje, precos_de(self.cfg, {"VK2": {n: row(preco, "0/2")}}), vigentes=lst)
            self.assertEqual(v.preco_cal("VK2", n), float(preco))
        v = Validador(self.cfg, hoje, precos_de(self.cfg, cals))             # sem a lista: o --precos
        self.assertEqual(v.preco_cal("VK2", n), 1825.9)

    def test_king_spa_de_calendario_fresco_abaixo_da_balcony_segue_erro(self):
        """A King Spa 2 sem item com calendário fresco (R$ 2.000, não bate com o preco_recalculo da lista) de fato abaixo
        da Balcony: ERRO, com ou sem a lista. Com o --precos igual ao recálculo trocado, vale o vigente da lista."""
        hoje, n = date(2026, 12, 2), "2026-12-12"
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 2506, "motivo": "teste"}
        bal = {"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 2260.6, "max_price": 2260.6,
               "preco_antes": 2082.8, "motivo": "teste"}
        lst = [{"quarto": "VK2", "data": n, "preco": 2502, "preco_recalculo": 1825.9}]
        for vk2, lista, erro in ((2000, lst, True), (2000, None, True), (1825.9, None, True), (1825.9, lst, False)):
            cals = {"VK7": {n: row(2506, "2/7")}, "VK2": {n: row(vk2, "0/2")}, "Balcony": {n: row(2082.8, "1/6")}}
            v = Validador(self.cfg, hoje, precos_de(self.cfg, cals), ordens=ORDENS_REAIS, vigentes=lista)
            v.validar([vk7, bal])
            g = [e for e in v.erros if "Regra G" in e]
            self.assertEqual(bool(g), erro, (vk2, lista, v.erros))
            if erro:
                self.assertIn(f"acima da suíte com banheira mais barata livre ({vk2:.0f})", g[0])

    def test_balcony_de_fato_abaixo_do_alvo_segue_erro(self):
        """Balcony sem item a R$ 965 (calendário fresco) com a King Spa 7 a R$ 1.850 e a King Spa 2 esgotada, fora de D0,
        sem a regra dos 80%: ERRO sem a lista e com a entrada da Balcony que não bate com o --precos."""
        hoje, n = date(2026, 12, 7), "2026-12-17"
        cals = {"VK7": {n: row(1850, "4/7")}, "VK2": {n: row(2000, "2/2")}, "Balcony": {n: row(965, "0/6")}}
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1850, "motivo": "teste"}
        for lista in (None, [], [{"quarto": "Balcony", "data": n, "preco": 1600, "preco_recalculo": 1200}],
                      [{"quarto": "VK7", "data": n, "preco": 1850, "preco_recalculo": 1400}]):
            v = Validador(self.cfg, hoje, precos_de(self.cfg, cals), ordens=ORDENS_REAIS, vigentes=lista)
            v.validar([vk7])
            self.assertTrue(any("Balcony 965 mais de 5% abaixo do alvo" in e for e in v.erros), (lista, v.erros))
            self.assertNotIn("calendário velho", " ".join(v.avisos))

    def test_caso_b_da_revisao_4_segue_erro_com_a_lista(self):
        """Item da trava à mão com preco_antes R$ 700, o calendário já a R$ 900 e sem preco_recalculo: ERRO, com a lista
        vazia, com entrada de outro quarto e com a da Balcony que não bate com o --precos."""
        hoje, n = date(2026, 12, 7), "2026-12-10"
        cals = {"VK7": {n: row(1500, "3/7")}, "VK2": {n: row(2000, "1/2")}, "Balcony": {n: row(900, "0/6")}}
        vk7 = {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1500, "motivo": "teste"}
        it_b = {"tipo": "data", "quarto": "Balcony", "data": n, "min_price": 700, "max_price": 700, "preco_antes": 700,
                "regra_g_trava": "sobe no máximo 20% por rodada a D3", "motivo": "teste"}
        for lista in ([], [{"quarto": "VK2", "data": n, "preco": 2000, "preco_recalculo": 1800}],
                      [{"quarto": "Balcony", "data": n, "preco": 700, "preco_recalculo": 1200}]):
            v = Validador(self.cfg, hoje, precos_de(self.cfg, cals), ordens=ORDENS_REAIS, vigentes=lista)
            v.validar([vk7, it_b])
            self.assertTrue(TestRevisao5.erro_5(v), (lista, v.erros))
            self.assertFalse(TestRevisao5.aviso_trava(v), v.avisos)

    def test_juntar_planos_leva_as_listas(self):
        """reveillon_250k.juntar_planos (e o `payloads`) levam `ancora_em_protecao` e `precos_vigentes` do plano do pace."""
        import reveillon_250k as RV
        n = "2026-12-12"
        x = {"quarto": "VK2", "data": n, "preco": 2502, "preco_recalculo": 1825.9}
        a = {"hoje": "2026-12-02", "itens": [], "precos_vigentes": [x], "ancora_em_protecao": [{"quarto": "VK7", "data": n}]}
        b = {"hoje": "2026-12-02", "itens": [], "precos_vigentes": [dict(x)]}
        out = RV.juntar_planos([a, b, {"hoje": "2026-12-02", "itens": []}])
        self.assertEqual(out["precos_vigentes"], [x])
        self.assertEqual(out["ancora_em_protecao"], [{"quarto": "VK7", "data": n}])
        self.assertNotIn("precos_vigentes", RV.juntar_planos([{"hoje": "2026-12-02", "itens": []}]))



class TestRevisao8(Base):
    """Revisão 8 de 01/12: regra por data com validade (`lead_time_expiry` N) a N dias ou menos da noite não vale (o
    PriceLabs a ignora; aprendizado de 09/10). get_listing_date_overrides ainda a devolve, e o pace.preco_no_vigente
    trocava o preço real do recálculo (fresco, `dso_flag 0`) pelo da regra morta: a King Spa 2 entrava na Regra G e em
    `precos_vigentes` a R$ 2.870 com R$ 1.800 no PriceLabs, a Balcony subia pela trava a R$ 2.032 e o validador
    (2142aaa) a conferia contra a regra morta. Em 9fa810a, 8aad066 e dcb3e71 o validador conferia pelo --precos e barrava
    ("Balcony 2032 acima da suíte ... (1800)"). Cenário pela CLI de verdade, como em TestRevisao7."""

    @classmethod
    def setUpClass(cls):
        from comum import carregar_quartos
        cls.real = carregar_quartos()  # pace.main e validar_plano.main leem dados/quartos.json

    b, pct, ef, regra, rodar = TestRevisao7.b, TestRevisao7.pct, TestRevisao7.ef, TestRevisao7.regra, TestRevisao7.rodar
    dia, anc, validar_cli = (staticmethod(TestRevisao7.dia), staticmethod(TestRevisao7.anc),
                             staticmethod(TestRevisao7.validar_cli))

    def caso(self, n, leve, p2=1800.0, regra_vk2=2862.0):
        """Hoje 07/12. King Spa 2 com regra piso = teto R$ 2.862, estadia 2 e validade 3 (lte.py da revisão); recálculo
        com o preço do algoritmo (R$ 1.800, 0/2). King Spa 7 a R$ 2.604,80 (3/7; na leve vende, 4/7) e Balcony com regra
        a R$ 1.701,80 (1/6). Na leve, King Spa 2 e Balcony com o recálculo de 9 h e --aceitar-velho."""
        p7, pb = self.ef("VK7", self.pct("VK7", 2600)), self.ef("Balcony", self.pct("Balcony", 1700))
        rec = {"VK7": [self.dia(n, p7, "4/7" if leve else "3/7", p7, p7)], "VK2": [self.dia(n, p2, "0/2", 944, 5000)],
               "Balcony": [self.dia(n, pb, "1/6", pb, pb)]}
        regras = {"VK7": {n: self.regra("VK7", n, p7, p7, "Pace (ontem)")},
                  "VK2": {n: dict(self.regra("VK2", n, regra_vk2, regra_vk2, "Véspera de feriado: política de 2 diárias"),
                                  min_stay=2, lead_time_expiry=3)},
                  "Balcony": {n: self.regra("Balcony", n, pb, pb, "Regra G (ontem)")}}
        anc = self.anc(n, 1300, 1700, 2100, 2600, 3200)
        return rec, regras, anc

    def test_regra_vencida(self):
        hoje, g = date(2026, 12, 7), {"lead_time_expiry": 3}
        for noite, venc in (("2026-12-07", True), ("2026-12-09", True), ("2026-12-10", True), ("2026-12-11", False)):
            self.assertEqual(pace.regra_vencida(g, noite, hoje), venc, noite)
            self.assertEqual(pace.regra_vencida({"lead_time_expiry": "3"}, noite, hoje), venc, noite)
        for lte in (None, "", 0, "0"):                                       # sem validade
            self.assertFalse(pace.regra_vencida({"lead_time_expiry": lte}, "2026-12-08", hoje))
        self.assertFalse(pace.regra_vencida({}, "2026-12-08", hoje))
        self.assertFalse(pace.regra_vencida(None, "2026-12-08", hoje))
        self.assertFalse(pace.regra_vencida(g, "2026-12-08", None))         # sem hoje: como antes
        self.assertTrue(pace.regra_vencida({"lead_time_expiry": "abc"}, "2026-12-20", hoje))  # ilegível: não confia

    def test_preco_no_vigente_ignora_a_regra_vencida(self):
        hoje = date(2026, 12, 7)
        for n, troca in (("2026-12-09", False), ("2026-12-10", False), ("2026-12-11", True)):
            rec, regras, _ = self.caso(n, False)
            cal = {"VK2": {n: row(1800, "0/2", 944, 5000)}}
            aj = pace.preco_no_vigente(self.cfg, cal, {"VK2": regras["VK2"]}, hoje)
            r = aj["VK2"][n]
            self.assertEqual((float(r["price"]) > 2800, "preco_recalculo" in r), (troca, troca), n)
            # sem `hoje` (chamada antiga): troca sempre, como antes
            self.assertGreater(float(pace.preco_no_vigente(self.cfg, cal, {"VK2": regras["VK2"]})["VK2"][n]["price"]), 2800)
            # a regra sem validade segue valendo
            sem = {"VK2": {n: {k: v for k, v in regras["VK2"][n].items() if k != "lead_time_expiry"}}}
            self.assertIn("preco_recalculo", pace.preco_no_vigente(self.cfg, cal, sem, hoje)["VK2"][n])

    def test_king_spa_com_regra_vencida_ancora_pelo_preco_real(self):
        """Completa e leve, D1 e D2: a King Spa 2 fica fora de `precos_vigentes`, a Balcony não passa de 90% do preço
        real dela (ou do item novo da King Spa 2) e o plano passa. O plano de 2142aaa (Balcony a R$ 2.032 pela trava, sem
        item da King Spa 2) volta a dar ERRO com a lista do pace, como em 9fa810a, 8aad066 e dcb3e71."""
        hoje = date(2026, 12, 7)
        bb = self.b("Balcony")
        for n in ("2026-12-08", "2026-12-09"):
            for leve in (False, True):
                with self.subTest(noite=n, leve=leve), tempfile.TemporaryDirectory() as tmp:
                    rec, regras, anc = self.caso(n, leve)
                    cod, txt, pl, _, _ = self.rodar(tmp, "r8", hoje, (date.fromisoformat(n) - hoje).days, rec, regras, anc,
                                                    [f"VK7={n}"] if leve else None,
                                                    {"VK2": 9, "Balcony": 9} if leve else {}, velho=leve)
                    self.assertEqual(cod, 0, txt)
                    self.assertNotIn("VK2", [x["quarto"] for x in pl["precos_vigentes"]])
                    self.assertNotIn(f"VK2 {n} R$ 1800 →", txt)
                    vk2 = [x for x in pl["itens"] if x["quarto"] == "VK2"]
                    ref = float(vk2[0]["min_price"]) if vk2 else 1800.0
                    if leve:
                        self.assertEqual(vk2, [])                            # fora do filtro: a King Spa 2 fica a R$ 1.800
                    bal = [x for x in pl["itens"] if x["quarto"] == "Balcony"]
                    self.assertEqual(len(bal), 1, pl["itens"])
                    for campo in ("min_price", "max_price"):
                        self.assertLessEqual(float(bal[0][campo]), 0.9 * ref + 0.01 * bb + 1, (campo, bal[0]))
                    # o plano de 2142aaa: Balcony a R$ 2.032 pela trava, sem item da King Spa 2
                    velho = dict(pl, itens=[dict(x, min_price=2032.0, max_price=2032.0) if x["quarto"] == "Balcony" else x
                                            for x in pl["itens"] if x["quarto"] != "VK2"])
                    arq = os.path.join(tmp, "plano_2142aaa.json")
                    with open(arq, "w", encoding="utf-8") as f:
                        json.dump(velho, f, ensure_ascii=False)
                    cod, txt = self.validar_cli(arq, os.path.join(tmp, "r8_coleta.json"), hoje,
                                                os.path.join(tmp, "r8_lote.json"), leve)
                    self.assertEqual(cod, 1, txt)
                    self.assertIn("Balcony 2032 acima da suíte com banheira mais barata livre (1800)", txt)

    def test_protecao_vencida_ancora(self):
        """A proteção da esgotada com validade vencida (herdada na mescla) já não vale: a King Spa 2 reaberta está no
        preço do algoritmo (R$ 2.000), ancora a Regra G e não vai em `ancora_em_protecao` (o validador não afrouxa a
        conferência da Balcony por ela). A proteção sem validade segue fora da âncora (decisão 15a)."""
        hoje, n = date(2026, 12, 7), "2026-12-09"
        cals = {"VK7": {n: row(2604.8, "4/7")}, "VK2": {n: row(2000, "1/2", 944, 5000)},
                "Balcony": {n: row(1905, "1/6", 1905, 1905)}}
        anc = anc_semana(n, p25=1300, p50=1700, p75=2100, p90=2600, mx=3200)
        bb = float(self.cfg["por_curto"]["Balcony"]["base"])
        for lte in (3, None):
            g = regra_protecao(self.cfg, "VK2", n, 2862)
            if lte is not None:
                g["lead_time_expiry"] = lte
            rg = {"VK2": {n: g}, "Balcony": {n: TestRevisao5.regra_piso_teto(self, "Balcony", n, 1905)}}
            with self.subTest(lead_time_expiry=lte):
                res = self.plano(cals, hoje, 2, anc, regras=rg, noites_filtro={("VK7", n)})
                bal = self.por(res)[("Balcony", n)]
                if lte is not None:
                    self.assertEqual(res["ancora_em_protecao"], [])
                    self.assertEqual(res["precos_vigentes"], [])
                    self.assertLessEqual(bal["min_price"], 0.9 * 2000 + 0.01 * bb + 1)
                else:
                    self.assertEqual([x["quarto"] for x in res["ancora_em_protecao"]], ["VK2"])
                    self.assertGreater(bal["min_price"], 2000)       # a suíte em proteção (R$ 2.870) não ancora

    def test_regra_com_validade_no_prazo_segue_valendo(self):
        """Noite 11/12 a D4 com validade 3: a regra vale. Na leve, a King Spa 2 com o recálculo de antes da gravação
        da manhã (R$ 1.800) segue trocada pelo preço da regra e vai em `precos_vigentes` (como em 2142aaa)."""
        hoje, n = date(2026, 12, 7), "2026-12-11"
        with tempfile.TemporaryDirectory() as tmp:
            rec, regras, anc = self.caso(n, True)
            cod, txt, pl, _, _ = self.rodar(tmp, "r8", hoje, 4, rec, regras, anc, [f"VK7={n}"], {"VK2": 9, "Balcony": 9})
            self.assertEqual(cod, 0, txt)
            vg = {(x["quarto"], x["data"]): x for x in pl["precos_vigentes"]}
            self.assertEqual(vg[("VK2", n)]["preco_recalculo"], 1800.0)
            self.assertGreater(vg[("VK2", n)]["preco"], 2800)
            self.assertIn(f"VK2 {n} R$ 1800 → R$", txt)



class TestRevisao9(Base):
    """Revisão 9 de 01/12 do "Aplique tudo". (1) Regra G no feriado com item do motor da Balcony: o teto do item ficava
    no alvo do motor (ou livre depois do ajustar_tetos), acima da suíte com banheira livre mais barata. Com a C4, a noite
    de Natal com 8/9 brutos e 1 de lote na King Spa 2 (7/9 líquidos) sai da regra dos 80% e cai nesse ramo: com preços
    baixos o validador dava ERRO e a manhã inteira travava (25e1366; 9fa810a gravava a Balcony no mercado); com os preços
    de Natal a Balcony ia só com piso, o validador aceitava e o PriceLabs podia levá-la a R$ 5.000. (2) O apagar
    automático da regra com validade (ajustar_tetos) foi desfeito na revisão 11: o item fica como em 25e1366 e a noite
    vai em `regras_com_validade`, com aviso (TestRevisao11). (3) Arquivo de lotes suspeitos vazio ou inválido. (5) Aviso
    do recálculo novo fora da regra na rotina leve. Pela CLI de verdade (pace.py plano -> ajustar_tetos ->
    validar_plano.main), como em TestRevisao7 e 8."""

    @classmethod
    def setUpClass(cls):
        from comum import carregar_quartos
        cls.real = carregar_quartos()  # pace.main e validar_plano.main leem dados/quartos.json

    b, pct, ef, regra, rodar = TestRevisao7.b, TestRevisao7.pct, TestRevisao7.ef, TestRevisao7.regra, TestRevisao7.rodar
    dia, anc, validar_cli = (staticmethod(TestRevisao7.dia), staticmethod(TestRevisao7.anc),
                             staticmethod(TestRevisao7.validar_cli))

    def natal(self, n, p7, p2, v2, pb):
        """Manhã de Natal (natal_manha3.py da revisão 8): King Spa 7 7/7 (esgotada), King Spa 2 `v2`/2 com regra piso =
        teto em `p2` (escada de ontem), Balcony 4/6 com regra piso = teto em `pb` (Regra G de ontem)."""
        rec = {"VK7": [self.dia(n, p7, "7/7", 1346.8, 5000)], "VK2": [self.dia(n, p2, f"{v2}/2", p2, p2)],
               "Balcony": [self.dia(n, pb, "4/6", pb, pb)]}
        regras = {"VK7": {n: {"date": n, "min_price": "-9", "min_price_type": "percent_base", "reason": "Pace"}},
                  "VK2": {n: self.regra("VK2", n, p2, p2, "Escada (ontem)")},
                  "Balcony": {n: self.regra("Balcony", n, pb, pb, "Regra G (ontem)")}}
        return rec, regras

    def conferir_teto(self, pl, n):
        """A Balcony livre tem teto explícito entre o piso do item e 90% da suíte com banheira livre mais barata (a King
        Spa 2: o piso efetivo do item dela), também no % inteiro da base que o payload grava."""
        import validar_plano as VP
        por = {(x["quarto"], x["data"]): x for x in pl["itens"]}
        bal, vk2 = por[("Balcony", n)], por[("VK2", n)]
        ref = pace.efetivo(self.real, "VK2", float(vk2["min_price"]))
        self.assertIsNotNone(bal.get("max_price"), bal)
        self.assertGreaterEqual(float(bal["max_price"]), float(bal["min_price"]), bal)
        self.assertLessEqual(float(bal["max_price"]), 0.9 * ref + 0.01, (bal, ref))
        q = self.real["por_curto"]["Balcony"]
        self.assertLessEqual(VP.em_reais(q, VP.teto_pct(q, float(bal["max_price"]))), 0.9 * ref + 1, (bal, ref))
        return bal, ref

    def test_natal_com_lote_na_king_spa_2_precos_baixos(self):
        """06/12, noite 26/12 (D20): 8/9 brutos com 1 de lote na King Spa 2 (7/9 líquidos). 25e1366: Balcony com piso
        R$ 1.887 e teto R$ 3.528 e "ERRO Regra G 2026-12-26: teto da Balcony 3518 acima da suíte ... (2565)"."""
        hoje, n = date(2026, 12, 6), "2026-12-26"
        with tempfile.TemporaryDirectory() as tmp:
            rec, regras = self.natal(n, 2208.6, 1828.8, 1, 1270.0)
            cod, txt, pl, apagar, _ = self.rodar(tmp, "r9", hoje, 20, rec, regras, self.anc(n, 1224, 1632, 2040, 2611, 3100),
                                                 None, {}, lote={"VK2": {n: 1}}, velho=False)
            self.assertEqual(cod, 0, txt)
            self.assertNotIn("teto da Balcony", txt)
            bal, ref = self.conferir_teto(pl, n)
            self.assertEqual(float(bal["max_price"]), 2298.7)               # 81% da base: o % inteiro abaixo de 90%
            self.assertNotIn(("Balcony", n), {(x["quarto"], x["data"]) for x in apagar})

    def test_natal_com_lote_na_king_spa_2_precos_de_natal(self):
        """06/12, noite 24/12: com os preços de Natal a Balcony ia só com piso (R$ 3.842) e sem teto (25e1366): o
        validador aceitava e o PriceLabs podia subi-la a R$ 5.000, acima da King Spa 2 (piso R$ 4.736)."""
        hoje, n = date(2026, 12, 6), "2026-12-24"
        with tempfile.TemporaryDirectory() as tmp:
            rec, regras = self.natal(n, 3863.0, 4305.0, 1, 3480.0)
            cod, txt, pl, apagar, _ = self.rodar(tmp, "r9", hoje, 20, rec, regras, self.anc(n, 2000, 2600, 3200, 3900, 4800),
                                                 None, {}, lote={"VK2": {n: 1}}, velho=False)
            self.assertEqual(cod, 0, txt)
            bal, ref = self.conferir_teto(pl, n)
            self.assertGreaterEqual(ref, 4700)
            self.assertNotIn(("Balcony", n), {(x["quarto"], x["data"]) for x in apagar})  # o teto não solta
            self.assertNotIn("teto livre da Balcony", txt)
            # o plano de 25e1366 (Balcony só com piso, teto livre): o validador avisa (não sabe se a regra deixa um teto)
            velho = dict(pl, itens=[{k: v for k, v in x.items() if k != "max_price"} if x["quarto"] == "Balcony" else x
                                    for x in pl["itens"]])
            arq = os.path.join(tmp, "plano_25e1366.json")
            with open(arq, "w", encoding="utf-8") as f:
                json.dump(velho, f, ensure_ascii=False)
            cod, txt = self.validar_cli(arq, os.path.join(tmp, "r9_coleta.json"), hoje, os.path.join(tmp, "r9_lote.json"),
                                        False)
            self.assertEqual(cod, 0, txt)
            self.assertIn(f"aviso Regra G {n}: teto livre da Balcony acima da suíte com banheira mais barata livre", txt)

    def test_natal_7_de_9_sem_lote(self):
        """7/9 genuíno (King Spa 2 0/2, sem lote): fora da regra dos 80% também em 9fa810a, que já dava o mesmo ERRO
        (raiz anterior ao branch). Agora passa, com o teto da Balcony até 90% da King Spa 2."""
        hoje, n = date(2026, 12, 6), "2026-12-26"
        with tempfile.TemporaryDirectory() as tmp:
            rec, regras = self.natal(n, 2208.6, 1270.0, 0, 1270.0)
            cod, txt, pl, _, _ = self.rodar(tmp, "r9", hoje, 20, rec, regras, self.anc(n, 1224, 1632, 2040, 2611, 3100),
                                            None, {}, velho=False)
            self.assertEqual(cod, 0, txt)
            self.conferir_teto(pl, n)

    def test_negativo_balcony_acima_da_suite_continua_erro(self):
        """O validador segue barrando a Balcony de fato acima da suíte com banheira livre: teto e piso acima dela."""
        hoje, n = date(2026, 12, 6), "2026-12-26"
        with tempfile.TemporaryDirectory() as tmp:
            rec, regras = self.natal(n, 2208.6, 1828.8, 1, 1270.0)
            cod, txt, pl, _, _ = self.rodar(tmp, "r9", hoje, 20, rec, regras, self.anc(n, 1224, 1632, 2040, 2611, 3100),
                                            None, {}, lote={"VK2": {n: 1}}, velho=False)
            self.assertEqual(cod, 0, txt)
            for campos, msg in (({"max_price": 3528.0}, "teto da Balcony"), ({"min_price": 2700.0, "max_price": 2700.0},
                                                                             "Balcony 2705 acima da suíte")):
                with self.subTest(campos=campos):
                    forjado = dict(pl, itens=[dict(x, **campos) if x["quarto"] == "Balcony" else x for x in pl["itens"]])
                    arq = os.path.join(tmp, "forjado.json")
                    with open(arq, "w", encoding="utf-8") as f:
                        json.dump(forjado, f, ensure_ascii=False)
                    cod, txt = self.validar_cli(arq, os.path.join(tmp, "r9_coleta.json"), hoje,
                                                os.path.join(tmp, "r9_lote.json"), False)
                    self.assertEqual(cod, 1, txt)
                    self.assertIn(msg, txt)
                    self.assertIn("acima da suíte com banheira mais barata livre (2565)", txt)

    def test_negativo_piso_de_feriado_acima_da_suite_continua_erro(self):
        """Piso de feriado da Balcony acima da própria suíte livre é conflito real: o pace não inventa (o teto do item
        fica no piso, nunca abaixo dele) e o validador dá ERRO."""
        hoje, n = date(2026, 12, 6), "2026-12-26"
        for fer in self.cfg["feriados"]:
            if fer.get("inicio", "") <= n <= fer.get("fim", ""):
                fer["piso_real_por_quarto"] = {"Balcony": 1500}         # R$ 1.500 na vitrine = R$ 2.830 enviados
        cals = {"VK7": {n: row(2208.6, "7/7", 1346.8)}, "VK2": {n: row(1828.8, "1/2", 1828.8, 1828.8)},
                "Balcony": {n: row(1270, "4/6", 1270, 1270)}}
        rg = {"VK2": {n: TestRevisao5.regra_piso_teto(self, "VK2", n, 1828.8, "Escada (ontem)")},
              "Balcony": {n: TestRevisao5.regra_piso_teto(self, "Balcony", n, 1270)}}
        res = self.plano(cals, hoje, 20, anc_semana(n, p25=1224, p50=1632, p75=2040, p90=2611, mx=3100),
                         ORDENS_REAIS, regras=rg, suspeitas={"VK2": {n: 1}})
        with PD.com_ordens(ORDENS_REAIS):
            itens, _ = pace.ajustar_tetos(self.cfg, res["itens"], rg, cals, hoje=hoje)
        por = {(x["quarto"], x["data"]): x for x in itens}
        bal, vk2 = por[("Balcony", n)], por[("VK2", n)]
        self.assertGreater(float(bal["min_price"]), float(vk2["min_price"]))
        self.assertEqual(float(bal["max_price"]), float(bal["min_price"]))   # teto no piso, nunca abaixo
        v = self.validar(itens, hoje, cals, res, suspeitas={"VK2": {n: 1}})
        self.assertTrue(any("ERRO Regra G" in e and "acima da suíte com banheira mais barata livre" in e
                            for e in v.erros), v.erros)

    def test_caso_1204_regra_com_validade_aviso(self):
        """lte_seq_m.py da revisão 8, caso 1204: hoje 07/12, noite 08/12, King Spa 2 1/2 com regra piso = teto
        R$ 2.755,90, estadia 2 e validade 7 (vencida: o PriceLabs está no algoritmo, R$ 1.634,05). Revisão 11 de 01/12: o
        plano é o de 25e1366 (King Spa 2 a R$ 1.961, sem apagar a regra, sem estadia nem máscara no item) e a noite vai em
        `regras_com_validade`, com o aviso do passo 6 do SKILL.md no pace e no validador (sem ERRO). A revisão 9 apagava a
        regra e o item herdava a máscara e a estadia dela (desfeito: órfã, sábado e janela errados)."""
        hoje, n = date(2026, 12, 7), "2026-12-08"
        p7, pb = 2012.8, 1435.1
        rec = {"VK7": [self.dia(n, p7, "4/7", p7, p7)], "VK2": [self.dia(n, 1634.05, "1/2", 944, 5000)],
               "Balcony": [self.dia(n, pb, "1/6", pb, pb)]}
        g2 = dict(self.regra("VK2", n, 2755.9, 2755.9, "Véspera de feriado: 2 diárias"), min_stay=2,
                  check_in="1111111", check_out="1111111", check_in_check_out_enabled="1", lead_time_expiry=7)
        regras = {"VK7": {n: self.regra("VK7", n, p7, p7, "Pace (ontem)")}, "VK2": {n: g2},
                  "Balcony": {n: self.regra("Balcony", n, pb, pb, "Regra G (ontem)")}}
        with tempfile.TemporaryDirectory() as tmp:
            cod, txt, pl, apagar, out = self.rodar(tmp, "r9", hoje, 1, rec, regras,
                                                   self.anc(n, 1139, 1519, 1899, 2354, 2886, busca="2026-12-06"), None,
                                                   {}, velho=False)
            self.assertEqual(cod, 0, txt)
            self.assertEqual(apagar, [])
            vk2 = next(x for x in pl["itens"] if x["quarto"] == "VK2")
            self.assertEqual((vk2["min_price"], vk2["max_price"]), (1961, 1961))          # o item de 25e1366
            for campo in ("min_stay", "check_in", "check_out", "lead_time_expiry"):
                self.assertNotIn(campo, vk2)
            self.assertEqual(pl["regras_com_validade"], [{"quarto": "VK2", "data": n, "lead_time_expiry": 7}])
            self.assertIn(f"AVISO {pace.AVISO_VALIDADE}: VK2 {n} (lead_time_expiry 7)", out)
            self.assertIn("AVISO regra com validade na noite do item: apague e recrie sem validade (passo 6 do "
                          f"SKILL.md): VK2 {n} (lead_time_expiry 7)", txt)
            self.assertNotIn("ERRO", txt)
            bal = next(x for x in pl["itens"] if x["quarto"] == "Balcony")
            self.assertLessEqual(float(bal["max_price"]), 0.9 * pace.efetivo(self.real, "VK2", float(vk2["min_price"])) + 1)

    def test_ajustar_tetos_como_25e1366(self):
        """Revisão 11 de 01/12: ajustar_tetos voltou a 25e1366. A regra com validade só vai para `apagar` quando o item
        solta o teto (e aí o item herda estadia e máscara, como sempre); sem soltar, o item fica como veio e a noite vai
        em `regras_com_validade` (aviso). Validade vazia ou 0 não avisa; a noite que vai para `apagar` também não."""
        n = "2026-12-08"                                                    # terça
        g = {"date": n, "min_price": "117", "min_price_type": "percent_base", "max_price": "117",
             "max_price_type": "percent_base", "min_stay": 2, "check_in": "1111101", "check_out": "1111110",
             "check_in_check_out_enabled": "1", "reason": "Véspera de feriado: 2 diárias", "lead_time_expiry": 7}
        item = {"tipo": "data", "quarto": "VK2", "data": n, "min_price": 1961, "motivo": "Pace"}
        itens, apagar = pace.ajustar_tetos(self.cfg, [dict(item)], {"VK2": {n: g}})
        self.assertEqual((itens, apagar), ([item], []))                     # o item fica como veio (a mescla mantém o resto)
        self.assertEqual(pace.regras_com_validade(itens, apagar, {"VK2": {n: g}}),
                         [{"quarto": "VK2", "data": n, "lead_time_expiry": 7}])
        # só de estadia: também fica como veio
        so_ms = {"tipo": "data", "quarto": "VK2", "data": n, "min_stay": 1, "motivo": "x"}
        itens, apagar = pace.ajustar_tetos(self.cfg, [dict(so_ms)], {"VK2": {n: g}})
        self.assertEqual((itens, apagar), ([so_ms], []))
        # o item que solta o teto de propósito apaga a regra (teto ou validade, como em 25e1366) e herda estadia e
        # máscara; a noite apagada não avisa
        mx = float(self.cfg["por_curto"]["VK2"]["max"])
        itens, apagar = pace.ajustar_tetos(self.cfg, [dict(item, max_price=mx)], {"VK2": {n: g}})
        self.assertEqual([(a["quarto"], a["data"]) for a in apagar], [("VK2", n)])
        self.assertIn("solta o teto", apagar[0]["motivo"])
        self.assertNotIn("max_price", itens[0])
        self.assertEqual((itens[0]["check_in"], itens[0]["check_out"]), ("1111101", "1111110"))
        self.assertEqual(pace.regras_com_validade(itens, apagar, {"VK2": {n: g}}), [])
        # sem validade: nada a apagar e nada a avisar
        for lte in (None, "", 0, "0", "0.0"):
            with self.subTest(lead_time_expiry=lte):
                g_ = dict(g, lead_time_expiry=lte)
                itens, apagar = pace.ajustar_tetos(self.cfg, [dict(item)], {"VK2": {n: g_}})
                self.assertEqual((itens, apagar), ([item], []))
                self.assertEqual(pace.regras_com_validade(itens, apagar, {"VK2": {n: g_}}), [])
        # item de apagar, de outro quarto ou de outra noite não avisa; o mesmo quarto-noite não se repete
        self.assertEqual(pace.regras_com_validade(
            [{"tipo": "apagar", "quarto": "VK2", "data": n}, {"tipo": "data", "quarto": "VK7", "data": n, "min_price": 1},
             dict(item), dict(item, min_stay=2)], [], {"VK2": {n: g}}),
            [{"quarto": "VK2", "data": n, "lead_time_expiry": 7}])

    def test_carregar_suspeitas_vazio_e_invalido(self):
        """Arquivo vazio (0 bytes ou só espaço): {} com aviso em stderr. JSON inválido: SystemExit citando o arquivo e a
        C4 (ignorar o arquivo faria o lote contar como venda); o pace.py plano para antes de montar o plano."""
        import contextlib
        import io
        from comum import carregar_suspeitas
        with tempfile.TemporaryDirectory() as tmp:
            for nome, txt in (("vazio.json", ""), ("espaco.json", "  \n\t")):
                arq = os.path.join(tmp, nome)
                with open(arq, "w", encoding="utf-8") as f:
                    f.write(txt)
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertEqual(carregar_suspeitas(arq), {})
                self.assertIn("vazio", err.getvalue())
                self.assertIn(arq, err.getvalue())
            arq = os.path.join(tmp, "quebrado.json")
            with open(arq, "w", encoding="utf-8") as f:
                f.write('{"noites": {"VK2": {"2026-12-26": 1}')
            with self.assertRaises(SystemExit) as cm:
                carregar_suspeitas(arq)
            self.assertIn(arq, str(cm.exception))
            self.assertIn("C4", str(cm.exception))
            self.assertIn("lote", str(cm.exception))
            # o arquivo válido segue lido como antes
            with open(arq, "w", encoding="utf-8") as f:
                f.write('{"noites": {"VK2": {"2026-12-26": 1}}}')
            self.assertEqual(carregar_suspeitas(arq), {"VK2": {"2026-12-26": 1}})

    def test_aviso_recalculo_novo_fora_da_regra(self):
        """Rotina leve: o quarto do --noites tem recálculo novo; se o preço dele ainda cai fora da regra lida, o plano
        avisa "recálculo novo fora da regra vigente: --regras desatualizadas?" (no stdout, no md e em `avisos` do plano)
        e segue como antes (a entrada fica em `precos_vigentes`). Sem o quarto no --noites, nada muda."""
        hoje, n = date(2026, 12, 7), "2026-12-11"
        p7, pb = self.ef("VK7", self.pct("VK7", 2600)), self.ef("Balcony", self.pct("Balcony", 1700))
        p2 = self.ef("VK2", self.pct("VK2", 2200))
        rec = {"VK7": [self.dia(n, 2000.0, "4/7", 944, 5000)], "VK2": [self.dia(n, p2, "0/2", p2, p2)],
               "Balcony": [self.dia(n, pb, "1/6", pb, pb)]}
        regras = {"VK7": {n: self.regra("VK7", n, p7, p7, "Pace (ontem)")},
                  "VK2": {n: self.regra("VK2", n, p2, p2, "Escada (ontem)")},
                  "Balcony": {n: self.regra("Balcony", n, pb, pb, "Regra G (ontem)")}}
        with tempfile.TemporaryDirectory() as tmp:
            cod, txt, pl, _, out = self.rodar(tmp, "r9", hoje, 4, rec, regras, self.anc(n, 1300, 1700, 2100, 2600, 3200),
                                              [f"VK7={n}"], {"VK2": 9, "Balcony": 9})
            self.assertIn(f"AVISO: VK7 {n}: recálculo novo fora da regra vigente: --regras desatualizadas?", out)
            self.assertIn("--regras desatualizadas?", "".join(pl.get("avisos") or []))
            self.assertIn(("VK7", n), {(x["quarto"], x["data"]) for x in pl["precos_vigentes"]})
        self.assertEqual(pace.recalculo_fora_da_regra(pl["precos_vigentes"], None), [])   # rotina completa: sem aviso
        self.assertEqual(pace.recalculo_fora_da_regra(pl["precos_vigentes"], {("VK2", n)}), [])


class TestRevisao11(Base):
    """Revisão 11 de 01/12 (decisão da gestora): o apagar automático da regra com validade (item 2 da revisão 9) e toda
    a revisão 10 saíram; ajustar_tetos e validar_chegada_saida voltaram a 25e1366. Nos cenários dos revisores (órfã da
    sexta da Afrodite, sábado, Carnaval, terça com a máscara desligada, 24/12) a regra fica intacta, como em 25e1366, e
    o plano leva `regras_com_validade` com o aviso do passo 6 do SKILL.md (pace e validador, sem ERRO). Também: Regra G
    no ramo "só suíte em proteção" não sobe a Balcony em D0 nem no feriado (menor 4) e carregar_suspeitas com a forma
    errada (menor 5)."""

    @classmethod
    def setUpClass(cls):
        from comum import carregar_quartos
        cls.real = carregar_quartos()  # pace.main e validar_plano.main leem dados/quartos.json

    b, pct, ef, regra, rodar = TestRevisao7.b, TestRevisao7.pct, TestRevisao7.ef, TestRevisao7.regra, TestRevisao7.rodar
    dia, anc, validar_cli = (staticmethod(TestRevisao7.dia), staticmethod(TestRevisao7.anc),
                             staticmethod(TestRevisao7.validar_cli))

    def payload(self, itens, q, n):
        import validar_plano as VP
        lid = self.real["por_curto"][q]["id"]
        pay = VP.montar_payload(self.real, itens)
        return next(o for bl in pay["update_listing_date_overrides"] if bl["listing_id"] == lid for o in bl["overrides"]
                    if o["date"] == n)

    def intacta(self, cod, txt, pl, apagar, out, q, n, lte):
        """A regra fica intacta (como em 25e1366): sem apagar, item sem estadia nem máscara (o payload não liga a
        máscara), aviso da validade no pace e no validador, sem ERRO."""
        self.assertEqual(cod, 0, txt)
        self.assertNotIn("ERRO", txt)
        self.assertEqual(apagar, [])
        it = next(x for x in pl["itens"] if x["quarto"] == q and x["data"] == n)
        for campo in ("min_stay", "check_in", "check_out", "orfa", "janela"):
            self.assertNotIn(campo, it)
        o = self.payload(pl["itens"], q, n)
        for campo in ("min_stay", "check_in_check_out_enabled", "check_in", "check_out"):
            self.assertNotIn(campo, o)
        self.assertIn({"quarto": q, "data": n, "lead_time_expiry": lte}, pl["regras_com_validade"])
        self.assertIn(f"AVISO {pace.AVISO_VALIDADE}: {q} {n}", out)
        self.assertIn(f"AVISO {pace.AVISO_VALIDADE}: {q} {n}", txt)
        return it

    def test_afrodite_saida_da_sexta_orfa(self):
        """rev9/rev2/rx/repro_orfa_sexta.sh: 10/12, sábado 09/01/2027 da Afrodite esgotado com a sexta livre (dono 02/11,
        orfas.sabado_esgotado: a saída do sábado abre); a regra do sábado tem a máscara do fluxo das órfãs (check_out
        1111111, ligada), estadia 2 e validade 3. 3697c0a apagava a regra e regravava check_out 1111101 (a saída da sexta
        órfã fechada em silêncio); 25e1366 e agora: só piso e teto, a regra fica."""
        hoje, sab = date(2026, 12, 10), "2027-01-09"
        sx, dm = "2027-01-08", "2027-01-10"
        precos = {"Q7": 1300.0, "Double": 1600.0, "Q2": 1450.0, "Afrodite": 2300.0}
        occ = {"Q7": "3/7", "Double": "2/6", "Q2": "1/2"}
        rec = {q: [self.dia(n_, p, ("1/1" if n_ == sab else "0/1") if q == "Afrodite" else occ[q], p,
                            10000 if q == "Afrodite" else 5000) for n_ in (sx, sab, dm)] for q, p in precos.items()}
        g = dict(self.regra("Afrodite", sab, 2300, 2300, "Plano do dono (ontem)"), check_in="1111101",
                 check_out="1111111", check_in_check_out_enabled="1", min_stay="2", lead_time_expiry=3)
        regras = {"Q7": {}, "Double": {}, "Q2": {}, "Afrodite": {sab: g}}
        anc = {"noites": {}, "por_tipo": {}}
        for n_, tipo in ((sx, "sexta"), (sab, "sabado"), (dm, "semana")):
            anc["noites"].update(self.anc(n_, 1500, 2000, 2500, 3100, 3800, tipo=tipo, busca="2026-12-10")["noites"])
        with tempfile.TemporaryDirectory() as tmp:
            res = self.rodar(tmp, "r11", hoje, (date.fromisoformat(dm) - hoje).days, rec, regras, anc, None, {},
                             velho=False)
            self.intacta(*res, "Afrodite", sab, 3)

    def cen_1204(self, n, mascara=None, min_stay=2, lte=7, p7=2900.0, pb=1900.0, mu2="0/2", mu7="3/7", cal2=None):
        """A regra do caso 1204 ("Véspera de feriado: 2 diárias", piso = teto R$ 2.755,90, estadia 2, validade `lte`) na
        King Spa 2, com a `mascara` (check_in, check_out, check_in_check_out_enabled ou None); f10/rx/repro_f1.sh."""
        p2 = self.ef("VK2", self.pct("VK2", 2755.9))
        rec = {"VK7": [self.dia(n, p7, mu7, p7, p7)], "VK2": [cal2 or self.dia(n, p2, mu2, p2, p2)],
               "Balcony": [self.dia(n, pb, "1/6", pb, pb)]}
        g2 = dict(self.regra("VK2", n, 2755.9, 2755.9, "Véspera de feriado: 2 diárias"), lead_time_expiry=lte)
        if min_stay is not None:
            g2["min_stay"] = min_stay
        if mascara:
            g2.update(check_in=mascara[0], check_out=mascara[1])
            if mascara[2] is not None:
                g2["check_in_check_out_enabled"] = mascara[2]
        regras = {"VK7": {n: self.regra("VK7", n, p7, p7, "Pace (ontem)")}, "VK2": {n: g2},
                  "Balcony": {n: self.regra("Balcony", n, pb, pb, "Regra G (ontem)")}}
        return rec, regras

    def test_regra_com_validade_fica_intacta_nos_cenarios_dos_revisores(self):
        """f10/rx/repro_f1.sh e o menor do 24/12: sábado de festa 26/12, sábado 12/12 "sem chegada no sábado", segunda
        de Carnaval (o feriado exige 3; a regra tem 2), terça 08/12 com a máscara desligada e quinta 24/12 com a saída
        de quinta fechada (pacote de Natal; 3697c0a: "check_out fecha uma noite que não é sábado" e a rotina parava).
        Em todos, como em 25e1366: a regra fica, o item só leva piso e teto, e o aviso da validade sai."""
        casos = (
            ("26/12", date(2026, 12, 10), "2026-12-26", 16, dict(mascara=("1111111", "1111111", "1")),
             ("sabado", "2026-12-10")),
            ("12/12", date(2026, 12, 6), "2026-12-12", 10,
             dict(mascara=("1111101", "1111111", "1"), lte=3, p7=2012.8, pb=1435.1, mu2="1/2", mu7="4/7"),
             ("sabado", "2026-12-05")),
            ("Carnaval", date(2026, 12, 10), "2027-02-08", 60, dict(pb=2000.0, mu7="2/7"), ("semana", "2026-12-09")),
            ("08/12", date(2026, 12, 6), "2026-12-08", 12,
             dict(mascara=("1011111", "1111111", "0"), p7=2012.8, pb=1435.1, mu7="4/7",
                  cal2=self.dia("2026-12-08", 1634.05, "1/2", 944, 5000)), ("semana", "2026-12-05")),
            ("24/12", date(2026, 12, 10), "2026-12-24", 14, dict(mascara=("1111111", "1110111", "1")),
             ("semana", "2026-12-10")),
        )
        for nome, hoje, n, dias, kw, (tipo, busca) in casos:
            with self.subTest(nome), tempfile.TemporaryDirectory() as tmp:
                rec, regras = self.cen_1204(n, **kw)
                if nome == "Carnaval":
                    regras["VK7"][n]["min_stay"] = 3
                    regras["Balcony"][n]["min_stay"] = 3
                res = self.rodar(tmp, "r11", hoje, dias, rec, regras,
                                 self.anc(n, 1500, 2000, 2500, 3100, 3800, tipo=tipo, busca=busca), None, {}, velho=False)
                self.intacta(*res, "VK2", n, kw.get("lte", 7))

    def test_janela_de_feriado_regra_intacta(self):
        """rev9/rev2/integ/janela/cli/repro_janela_feriado.sh: sexta 22/01/2027 (Aniversário de SP, exige 2) da
        Afrodite com a janela aberta na regra (estadia 1, máscara ligada) e validade 7, com --janelas. 3697c0a apagava a
        regra e regravava a estadia 2 e a máscara (a janela fechada em silêncio); agora o item não toca a regra."""
        n = "2027-01-22"
        g = {"date": n, "min_price": "60", "min_price_type": "percent_base", "max_price": "60",
             "max_price_type": "percent_base", "min_stay": "1", "check_in": "1111111", "check_out": "1111111",
             "check_in_check_out_enabled": "1", "reason": "Janela: estadia 1", "lead_time_expiry": 7}
        it = {"tipo": "data", "quarto": "Afrodite", "data": n, "min_price": 2196, "max_price": 2196, "motivo": "Plano"}
        jan = {"Afrodite": {n: {"min_stay": 1, "tipo": "noite", "prova": {"lida_em": "2026-11-30"}}}}
        cal = {"Afrodite": {n: {"price": "2196", "mu_occupancy": "-1", "num_bookings": "0"}}}
        itens, apagar = pace.ajustar_tetos(self.real, [dict(it)], {"Afrodite": {n: g}}, cal, hoje=date(2026, 11, 30),
                                           janelas=jan)
        self.assertEqual((itens, apagar), ([it], []))
        self.assertEqual(pace.regras_com_validade(itens, apagar, {"Afrodite": {n: g}}),
                         [{"quarto": "Afrodite", "data": n, "lead_time_expiry": 7}])

    def test_validador_repete_o_aviso_sem_erro(self):
        """O validador repete o aviso de `regras_com_validade` (nunca ERRO), só para noite com item de data no plano e
        sem item de apagar nele; o mesmo quarto-noite uma vez só."""
        from validar_plano import Validador
        hoje, n = date(2026, 12, 10), "2026-12-15"
        it = {"tipo": "data", "quarto": "Q7", "data": n, "min_stay": 2, "motivo": "teste"}
        lst = [{"quarto": "Q7", "data": n, "lead_time_expiry": 3}, {"quarto": "Q7", "data": n, "lead_time_expiry": 3},
               {"quarto": "Q2", "data": n, "lead_time_expiry": 3}]

        def rodar(itens, validade):
            v = Validador(self.cfg, hoje, {}, ordens=ORDENS_REAIS, validade=validade)
            v.validar(itens)
            return v
        v = rodar([dict(it)], lst)
        av = [a for a in v.avisos if "regra com validade" in a]
        self.assertEqual(av, [f"AVISO regra com validade na noite do item: apague e recrie sem validade (passo 6 do "
                              f"SKILL.md): Q7 {n} (lead_time_expiry 3)"])
        self.assertFalse(any("validade" in e for e in v.erros), v.erros)
        self.assertEqual(rodar([dict(it)], None).erros, v.erros)                   # o aviso não muda os erros
        apg = {"tipo": "apagar", "quarto": "Q7", "data": n, "motivo": "teste"}
        self.assertFalse(any("regra com validade" in a for a in rodar([apg, dict(it)], lst).avisos))
        self.assertFalse(any("regra com validade" in a for a in rodar([], lst).avisos))

    def test_juntar_planos_leva_regras_com_validade(self):
        import reveillon_250k as RV
        x = {"quarto": "VK2", "data": "2026-12-08", "lead_time_expiry": 7}
        y = {"quarto": "Afrodite", "data": "2027-01-09", "lead_time_expiry": 3}
        a = {"hoje": "2026-12-07", "itens": [], "regras_com_validade": [x]}
        b = {"hoje": "2026-12-07", "itens": [], "regras_com_validade": [x, y]}
        self.assertEqual(RV.juntar_planos([a, b])["regras_com_validade"], [x, y])
        self.assertNotIn("regras_com_validade", RV.juntar_planos([{"hoje": "2026-12-07", "itens": []}]))

    # ---------- menor 4: ramo "só suíte em proteção" da Regra G
    def protecao(self, n, kd, atual_b, p7, itens=None):
        """King Spa 7 6/7 no preço de proteção (regra vigente com o motivo, sem item novo), King Spa 2 esgotada, Balcony
        3/6 a `atual_b`. Devolve (itens da Balcony, travas, piso da Balcony)."""
        d = date.fromisoformat(n)
        hoje = d - dt.timedelta(days=kd)
        cals = {"VK7": {n: row(p7, "6/7")}, "VK2": {n: row(2500, "2/2")}, "Balcony": {n: row(atual_b, "3/6")}}
        rg = {"VK7": {n: regra_protecao(self.cfg, "VK7", n, p7)}}
        tg = []
        out = pace.coerencia(self.cfg, cals, {}, [dict(x) for x in itens or []], hoje, {}, regras=rg, travas_g=tg)
        return [x for x in out if x["quarto"] == "Balcony"], [t["trava"] for t in tg]

    def test_protecao_balcony_abaixo_do_piso_nao_sobe_em_d0_nem_no_feriado(self):
        """Antes (25e1366 e 3697c0a): D0, Balcony a R$ 639,20 com piso R$ 690 e a King Spa 7 em proteção a R$ 668
        (90% = R$ 601): a Balcony ia a R$ 698,50 (decisão 15a: "em D0 a Balcony nunca sobe"); no Natal (D0 e D3, sem item
        do motor), de R$ 1.836 ao piso de feriado. Agora fica no preço de agora, com a trava no relatório."""
        bb = float(self.cfg["por_curto"]["Balcony"]["base"])
        for n, kd, trava in (("2026-12-09", 0, "d0"), ("2026-12-25", 0, "d0"), ("2026-12-25", 3, "feriado")):
            with self.subTest(n=n, kd=kd):
                piso_b = pace.piso_com_ordem(self.cfg, "Balcony", date.fromisoformat(n), {})[0]
                atual_b = round(piso_b - 0.04 * bb, 2)
                p7 = math.ceil((atual_b - 0.03 * bb) / 0.9)
                bal, travas = self.protecao(n, kd, atual_b, p7)
                self.assertEqual(bal, [])
                self.assertEqual(travas, ["ancora_em_protecao", trava])

    def test_protecao_negativos_como_antes(self):
        """Fora de D0 e do feriado a Balcony abaixo do piso vai ao piso (a trava de um passo nunca corta abaixo do piso,
        como no ramo da âncora fora da proteção); acima do piso e dos 90% da suíte ela desce aos 90% também em D0; no
        feriado com o item do motor já no piso, o item fica no piso (piso = teto), como antes."""
        bb = float(self.cfg["por_curto"]["Balcony"]["base"])
        n = "2026-12-09"
        piso_b = pace.piso_com_ordem(self.cfg, "Balcony", date.fromisoformat(n), {})[0]
        p_piso = round(bb * (1 + math.ceil((piso_b / bb - 1) * 100 - 1e-9) / 100), 2)
        atual_b = round(piso_b - 0.04 * bb, 2)
        p7 = math.ceil((atual_b - 0.03 * bb) / 0.9)
        for kd in (1, 3, 10):
            with self.subTest(kd=kd):
                bal, travas = self.protecao(n, kd, atual_b, p7)
                self.assertEqual([(x["min_price"], x["max_price"]) for x in bal], [(p_piso, p_piso)])
                self.assertEqual(travas, ["ancora_em_protecao"])
        # acima do piso e dos 90% da suíte: desce aos 90% (no % inteiro da base), também em D0
        alto = round(piso_b + 0.30 * bb, 2)
        p7b = math.ceil((piso_b + 0.15 * bb) / 0.9)
        for kd in (0, 3):
            with self.subTest(desce=kd):
                bal, _ = self.protecao(n, kd, alto, p7b)
                self.assertEqual(len(bal), 1)
                self.assertLess(bal[0]["min_price"], alto)
                self.assertLessEqual(bal[0]["min_price"], 0.9 * p7b)
                self.assertGreaterEqual(bal[0]["min_price"], piso_b)
        # feriado a D3 com o item do motor já no piso de feriado: fica no piso, com teto = piso
        nf = "2026-12-25"
        piso_f = pace.piso_com_ordem(self.cfg, "Balcony", date.fromisoformat(nf), {})[0]
        pf = round(bb * (1 + math.ceil((piso_f / bb - 1) * 100 - 1e-9) / 100), 2)
        atual_f = round(piso_f - 0.04 * bb, 2)
        p7f = math.ceil((atual_f - 0.03 * bb) / 0.9)
        motor = {"tipo": "data", "quarto": "Balcony", "data": nf, "min_price": pf, "max_price": 4000,
                 "preco_antes": atual_f, "motivo": "Pace (teste): presa no piso de feriado"}
        bal, _ = self.protecao(nf, 3, atual_f, p7f, [motor])
        self.assertEqual([(x["min_price"], x["max_price"]) for x in bal], [(pf, pf)])

    # ---------- menor 5: carregar_suspeitas com a forma errada
    def test_carregar_suspeitas_forma_errada(self):
        """JSON válido com a forma errada para com SystemExit e a mensagem da C4 (antes: AttributeError, ou o quarto
        ignorado em silêncio); quarto que não é nome curto, arquivo sem a chave `noites` e unidade que não é número dão
        aviso em stderr. O arquivo certo segue lido sem aviso."""
        import contextlib
        import io
        from comum import carregar_suspeitas
        with tempfile.TemporaryDirectory() as tmp:
            arq = os.path.join(tmp, "lote.json")

            def ler(obj):
                with open(arq, "w", encoding="utf-8") as f:
                    json.dump(obj, f, ensure_ascii=False)
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    out = carregar_suspeitas(arq)
                return out, err.getvalue()
            for obj in ({"noites": [1]}, {"noites": []}, {"noites": "VK7"}, {"noites": {"VK7": [1]}},
                        {"noites": {"VK7": 3}}):
                with self.subTest(obj=obj):
                    with self.assertRaises(SystemExit) as cm:
                        ler(obj)
                    self.assertIn(arq, str(cm.exception))
                    self.assertIn("C4", str(cm.exception))
                    self.assertIn("lote", str(cm.exception))
            out, err = ler({"noites": {"King Spa 7": {"2026-12-14": 2}, "VK2": {"2026-12-14": 1}}})
            self.assertIn('"King Spa 7" não é nome curto', err)
            self.assertEqual(out.get("VK2"), {"2026-12-14": 1})
            out, err = ler({"VK7": {"2026-12-14": 2}})
            self.assertEqual(out, {})
            self.assertIn('sem a chave "noites"', err)
            out, err = ler({"noites": {"VK7": {"2026-12-14": "dois", "2026-12-15": 1}}})
            self.assertEqual(out, {"VK7": {"2026-12-15": 1}})
            self.assertIn("não é número", err)
            for obj in ({"noites": {}}, {"_doc": "x", "noites": {"VK7": {"2026-12-14": 2}}}, {"_doc": "x"},
                        {"noites": None}):
                with self.subTest(sem_aviso=obj):
                    _, err = ler(obj)
                    self.assertEqual(err, "")
            # o pace para antes de montar o plano (como no JSON inválido)
            with open(arq, "w", encoding="utf-8") as f:
                json.dump({"noites": [1]}, f)
            with self.assertRaises(SystemExit):
                pace.carregar_suspeitas(arq)


if __name__ == "__main__":
    unittest.main()
