"""Testes dos scripts da Skill. Rodar na pasta scripts/: python3 -m unittest test_scripts"""

from __future__ import annotations

import math
import datetime as dt
import unittest
from datetime import date

import os

from comum import carregar_quartos, periodo_feriado
from ocupacao import calcular
from validar_plano import Validador, montar_payload

import config_de_teste  # noqa: E402

# a config real muda com a operação do Réveillon (16/11 16:35 BRT: portão do 01→03 do Recanto aberto, `*_por_quarto` em
# regra_h_beds24; a partir de 23/11, o `max` de R$ 6.000): os testes conferem a lógica com a config de antes do portão, das
# exceções das noites soltas e do máximo novo (config_de_teste)
CFG = config_de_teste.carregar()
# 30/10: excecao "dono" exige ordem_id vigente. Os testes conferem a lógica, não o calendário das ordens: as ordens reais
# valem para todos os quartos e datas aqui, e "teste-dono" é a ordem genérica dos itens de teste.
# A liberação da Regra G (`regra_g`) é por noite e por quarto (dono 01/11, Balcony 08-09/11): ampliada a todas as datas
# ela tiraria o erro de "Balcony muito abaixo" de todo teste; os testes que precisam dela criam a própria ordem.
# As ordens vêm da cópia com as noites de 19 a 23/11 fixas (config_de_teste.carregar_ordens: sem as ordens por data
# registradas a partir da ordem de lotar de 16/11 e com as `noites_fora` dessas noites como estavam). Aqui é estabilização
# preventiva: as quebras de 16/11 neste arquivo vieram do feriado (a Consciência Negra passou a começar em 20/11 no
# quartos.json real; o CFG acima usa o período fixo de 19 a 21/11). O congelamento manual de 19 a 22/11 (mudanças do dono
# de 15/11) não entra no ORDENS ampliado (as ordens `manual` ficam de fora); só os testes que usam ORDENS_FIXAS no escopo
# real das ordens o veem.
ORDENS_FIXAS = config_de_teste.carregar_ordens()
ORDENS = {k: dict(v, quartos=["*"], de="2020-01-01", ate="2030-12-31",
                  libera=[x for x in (v.get("libera") or []) if x != "regra_g"])
          for k, v in ORDENS_FIXAS.items() if v.get("tipo") != "manual"}
# a ordem do Réveillon 2026/27 (16/11) tem travas por noite no validador (restricoes): fica no escopo real dela
ORDENS["dono-2026-11-16-reveillon-250k"] = ORDENS_FIXAS["dono-2026-11-16-reveillon-250k"]
ORDENS["teste-dono"] = {"id": "teste-dono", "quartos": ["*"], "de": "2020-01-01", "ate": "2030-12-31", "tipo": "regra", "libera": []}
# ordem de teste que libera a estadia, dada ANTES da regra do dia de chegada (04/11) e outra DEPOIS dela (revisão 05/11)
ORDENS["teste-dono-estadia"] = {"id": "teste-dono-estadia", "data": "2026-10-23", "quartos": ["*"], "de": "2020-01-01",
                                "ate": "2030-12-31", "tipo": "regra", "libera": ["estadia"]}
ORDENS["teste-dono-estadia-nova"] = dict(ORDENS["teste-dono-estadia"], id="teste-dono-estadia-nova", data="2026-11-06")
# os testes conferem a lógica, não a calibração do dia: fatores de vitrine fixos (medição de 14/10)
CFG["parametros"]["fator_vitrine_semana"].update({"Recanto": 0.63, "Villa": 0.53})
CFG["parametros"]["fator_vitrine_fds"].update({"Recanto": 0.61, "Villa": 0.66})
# o mecanismo "sem desconto" do validador continua testado na Queen (2) como antes; no arquivo real ela saiu dessa regra
# em 21/10 (ordem do dono: entre a Queen 7 e a Double, ordem_recanto.py)
CFG["por_curto"]["Q2"].update({"sem_desconto": True, "fator_real": 0.34})
# escada e Afrodite foram calibradas com o fator público de 15459723 (0,59); o arquivo real passou a 0,63/0,65 em 30/10
CFG["parametros"]["regra_j"]["fator_publico"] = {"Recanto": 0.59, "Villa": 0.589}
CFG["parametros"]["fator_publico"] = {"Recanto": 0.59, "Villa": 0.589}
# mínimos do anúncio de antes do passo 1 da ordem do dono de 09/11 (dono-2026-11-09-minimo-piso-semana): os testes
# conferem a lógica com os preços de outubro, escritos com estes mínimos; o arquivo real sobe até o piso em passos
for _q, _m in {"Q7": 800, "Double": 900, "Q2": 850, "VK2": 879}.items():
    CFG["por_curto"][_q]["min"] = _m
HOJE = date(2026, 10, 6)  # terça


def item(**kw):
    base = {"tipo": "data", "motivo": "teste"}
    base.update(kw)
    if base.get("excecao") == "dono" and not base.get("ordem_id"):
        base["ordem_id"] = "teste-dono"
    return base


def ocup(quarto, dia, vendidas, total, preco=None, idade_h=1.0):
    """Entrada de --precos para uma noite (com a idade do calendário do quarto)."""
    return {(quarto, dia): {"preco": preco, "livres": total - vendidas, "vendidas": vendidas, "total": total},
            "_meta": {"idade_h": {quarto: idade_h}}}


def erros(itens, precos=None, hoje=HOJE, **kw):
    kw.setdefault("ordens", ORDENS)
    v = Validador(CFG, hoje, dict(precos or {}), **kw)
    v.validar(itens)
    return v.erros


def avisos(itens, precos=None, hoje=HOJE, **kw):
    kw.setdefault("ordens", ORDENS)
    v = Validador(CFG, hoje, dict(precos or {}), **kw)
    v.validar(itens)
    return v.avisos


class TestValidador(unittest.TestCase):
    def test_regra_i_valida(self):
        # Regra I segue valendo na Balcony (sem banheira): 20% abaixo do mínimo, travado em 70% de R$ 900 = R$ 630
        self.assertEqual(erros([item(quarto="Balcony", data="2026-10-08", preco=-35, price_type="percent", min_price=630)],
                               ocup("Balcony", "2026-10-08", 3, 6)), [])
        # nas suítes com banheira, dia de semana não desce abaixo de R$ 500 no preço final (dono, 14/10)
        e = erros([item(quarto="Q7", data="2026-10-08", preco=-35, price_type="percent", min_price=640)],
                  ocup("Q7", "2026-10-08", 3, 7))
        self.assertTrue(any("piso de dia de semana" in x for x in e))

    def test_piso_vitrine_dia_de_semana(self):
        # Recanto: R$ 500 ÷ 0,63 = R$ 794 enviados; Villa: R$ 500 ÷ 0,53 = R$ 943
        self.assertEqual(erros([item(quarto="Q7", data="2026-10-21", preco=-30, price_type="percent", min_price=800)]), [])
        self.assertTrue(any("piso de dia de semana" in x for x in erros(
            [item(quarto="VK7", data="2026-10-21", preco=-30, price_type="percent", min_price=850)])))
        self.assertEqual(erros([item(quarto="VK7", data="2026-10-21", preco=-30, price_type="percent", min_price=944)]), [])
        self.assertEqual(erros([item(quarto="VK2", data="2026-10-21", preco=-30, price_type="percent", min_price=944)]), [])
        # sexta não entra (vale o padrão de qualidade); a Balcony não entra
        self.assertEqual(erros([item(quarto="Balcony", data="2026-10-21", preco=-30, price_type="percent", min_price=690)]), [])
        # teto abaixo do piso de semana também é barrado
        self.assertTrue(any("piso de dia de semana" in x for x in erros(
            [item(quarto="VK2", data="2026-10-21", max_price=800)])))
        # ordem do dono libera com aviso
        v = Validador(CFG, HOJE, {}, ordens=ORDENS)
        v.validar([item(quarto="VK7", data="2026-10-21", preco=-30, price_type="percent", min_price=850, excecao="dono")])
        self.assertFalse(any("piso de dia de semana" in x for x in v.erros))

    def test_regra_i_exige_calendario_e_respeita_ocupacao_e_classe(self):
        it = item(quarto="Balcony", data="2026-10-08", preco=-35, price_type="percent", min_price=630)
        self.assertTrue(any("exige --precos" in e for e in erros([it])))
        self.assertTrue(any("esgotada" in e for e in erros([it], ocup("Balcony", "2026-10-08", 6, 6))))
        self.assertTrue(any("70%" in e for e in erros([it], ocup("Balcony", "2026-10-08", 5, 6))))      # 83% a D2
        it0 = item(quarto="Balcony", data="2026-10-06", preco=-35, price_type="percent", min_price=630)
        self.assertEqual(erros([it0], ocup("Balcony", "2026-10-06", 5, 6)), [])                         # D0: só aviso
        self.assertTrue(any("D0" in a for a in avisos([it0], ocup("Balcony", "2026-10-06", 5, 6))))
        alta = item(quarto="VK7", data="2026-10-08", preco=-50, price_type="percent", min_price=760)   # VK7 é alta
        self.assertTrue(any("última unidade" in e for e in erros([alta], ocup("VK7", "2026-10-08", 3, 7))))
        # em alta e com 7 unidades, a última unidade já passa de 70%: só em D0 o corte segue (aviso), nunca começa em D1+
        alta0 = item(quarto="VK7", data="2026-10-06", preco=-50, price_type="percent", min_price=760)
        e0 = erros([alta0], ocup("VK7", "2026-10-06", 6, 7))
        self.assertTrue(e0 and all("piso de dia de semana" in x for x in e0))  # só a regra de R$ 500 barra (dono, 14/10)
        # calendário velho barra decisão por ocupação; --aceitar-velho rebaixa para aviso
        self.assertTrue(any("calendário" in e for e in erros([it], ocup("Balcony", "2026-10-08", 3, 6, idade_h=20))))
        self.assertEqual(erros([it], ocup("Balcony", "2026-10-08", 3, 6, idade_h=20), aceitar_velho=True), [])

    def test_estadia_de_feriado_duplicata_e_queen2_sem_antes(self):
        fin = item(quarto="Q7", data="2026-10-30", preco=0, price_type="percent", min_price=1905, min_stay=1)
        self.assertTrue(any("estadia mínima 3" in e for e in erros([fin])))                           # Finados: 3 noites
        dup = [item(quarto="Q7", data="2026-10-21", min_stay=1), item(quarto="Q7", data="2026-10-21", min_stay=2)]
        self.assertTrue(any("duplicado" in e for e in erros(dup)))
        q2 = item(quarto="Q2", data="2026-10-21", preco=0, price_type="percent", min_price=900)
        self.assertTrue(any("preco_antes" in e for e in erros([q2])))
        self.assertEqual(erros([dict(q2, preco_antes=900)]), [])

    def test_balcony_teto_acima_da_suite(self):
        itens = [item(quarto="VK2", data="2026-10-21", preco=-24, price_type="percent", min_price=765),
                 item(quarto="Balcony", data="2026-10-21", preco=-31, price_type="percent", min_price=689, max_price=900)]
        self.assertTrue(any("teto da Balcony" in e for e in erros(itens)))

    def test_regra_i_sem_min_price(self):
        self.assertTrue(erros([item(quarto="Q7", data="2026-10-08", preco=-35, price_type="percent")]))

    def test_fixo_so_com_ordem_do_dono(self):
        e = erros([item(quarto="Q7", data="2026-10-08", preco=640, price_type="fixed", min_price=640)])
        self.assertTrue(any("percentual" in x for x in e))
        self.assertEqual(erros([item(quarto="Q7", data="2026-10-20", preco=900, price_type="fixed",
                                     excecao="dono")]), [])

    def test_percentual_piso_abaixo_do_minimo_longe(self):
        self.assertTrue(erros([item(quarto="VK7", data="2026-10-20", preco=-35, price_type="percent", min_price=700)]))
        self.assertEqual(erros([item(quarto="VK7", data="2026-10-20", preco=-35, price_type="percent", min_price=944)]), [])

    def test_max_price_abaixo_do_piso(self):
        self.assertTrue(erros([item(quarto="Q7", data="2026-10-20", preco=-10, price_type="percent",
                                    min_price=1200, max_price=1100)]))

    def test_abaixo_do_minimo_longe(self):
        self.assertTrue(erros([item(quarto="Q7", data="2026-10-20", preco=-30, price_type="percent", min_price=700)]))

    def test_limite_seguranca(self):
        e = erros([item(quarto="Q7", data="2026-10-07", preco=-50, price_type="percent", min_price=500)])
        self.assertTrue(any("segurança" in x for x in e))

    def test_limite_seguranca_com_excecao_do_dono(self):
        cfg = dict(CFG, limites_seguranca=dict(CFG["limites_seguranca"], excecoes_dono=[
            {"quarto": "Afrodite", "de": "2026-10-26", "ate": "2026-11-08", "limite": 800}]))
        it = dict(tipo="data", motivo="teste", quarto="Afrodite", min_price=800, max_price=800, excecao="dono")
        v = Validador(cfg, date(2026, 10, 26), {}, ordens=ORDENS)
        v.validar([dict(it, data="2026-10-27")])
        self.assertFalse(any("segurança" in x for x in v.erros))
        v = Validador(cfg, date(2026, 10, 26), {}, ordens=ORDENS)
        v.validar([dict(it, data="2026-11-10")])  # fora do período: o limite normal volta
        self.assertTrue(any("segurança" in x for x in v.erros))

    def test_limite_feriado_com_excecao_do_dono(self):
        # dono, 16/12: Natal decrescente em todas as suítes; o limite de feriado cai só com a ordem da exceção
        oid = "dono-2026-12-16-natal-decrescente"
        cfg = dict(CFG, limites_seguranca=dict(CFG["limites_seguranca"], excecoes_feriado_dono=[
            {"quartos": ["Q7"], "de": "2026-12-23", "ate": "2026-12-26", "limite_real": 600, "ordem_id": oid}]))
        ordens = dict(ORDENS, **{oid: {"id": oid, "data": "2026-12-16", "quartos": ["Q7"], "de": "2026-12-23",
                                       "ate": "2026-12-26", "tipo": "preco_por_data",
                                       "libera": ["data", "fixo", "abaixo_piso"]}})
        it = dict(tipo="data", motivo="teste", quarto="Q7", data="2026-12-24", min_price=1700, max_price=1700)

        def seg(item, c=cfg):
            v = Validador(c, date(2026, 12, 16), {}, ordens=ordens)
            v.validar([item])
            return [x for x in v.erros if "limite de segurança" in x]
        self.assertFalse(seg(dict(it, excecao="dono", ordem_id=oid)))          # 1700 x 0,42 = 714 >= 600
        # sem a exceção, 800 volta (cópia sem exceções: desde 17/12 o quartos.json real traz as do Natal)
        sem_exc = dict(CFG, limites_seguranca=dict(CFG["limites_seguranca"], excecoes_feriado_dono=[]))
        self.assertTrue(seg(dict(it, excecao="dono", ordem_id=oid), sem_exc))
        self.assertTrue(seg(dict(it, excecao="dono", ordem_id="outra")))        # outra ordem não abre
        self.assertTrue(seg(dict(it, excecao="dono", ordem_id=oid, min_price=1300, max_price=1300)))  # 546 < 600
        self.assertTrue(seg(dict(it, data="2026-12-30", excecao="dono", ordem_id=oid)))  # fora do período

    def test_escada_por_reserva(self):
        from escada_reservas import passo, ordem, teto
        hoje = date(2026, 10, 26)
        self.assertEqual(passo(CFG, "Q7", date(2026, 10, 27), 739, 1, hoje)["novo"], 791)
        # D0 não sobe; o teto segura; cancelamento desce
        self.assertEqual(passo(CFG, "Q7", hoje, 739, 1, hoje)["novo"], 739)
        lim = teto(CFG, "Q7", date(2026, 10, 27))
        self.assertLessEqual(passo(CFG, "Q7", date(2026, 10, 27), lim - 5, 3, hoje)["novo"], lim)
        self.assertLess(passo(CFG, "Q7", date(2026, 10, 27), 791, -1, hoje)["novo"], 791)
        # fim de semana usa o teto de sexta e sábado; Balcony fica abaixo da VK2
        self.assertGreater(teto(CFG, "Q7", date(2026, 11, 6)), lim)
        self.assertLess(teto(CFG, "Balcony", date(2026, 10, 27)), teto(CFG, "VK2", date(2026, 10, 27)))
        self.assertEqual(ordem(791, 747, 755, 800), {"Q7": 791, "Q2": 791, "Double": 791, "Afrodite": 950})
        self.assertEqual(ordem(791, 747, 755, 800, premio=0.05)["Afrodite"], 831)

    def test_escada_proporcional_ao_topo(self):
        import escada_reservas as e
        from datetime import date as D
        # reta: 0/7 a R$ 739, alvo R$ 3117; 3 vendas -> 3117 - 2378*4/7
        self.assertAlmostEqual(e.proporcional(739, 3117, 7, 0, 3), 3117 - 2378 * 4 / 7)
        # a última unidade chega ao alvo; vendas em passos somam o mesmo que de uma vez
        self.assertAlmostEqual(e.proporcional(739, 3117, 7, 0, 7), 3117)
        um = e.proporcional(739, 3117, 7, 0, 1)
        self.assertAlmostEqual(e.proporcional(um, 3117, 7, 1, 3), e.proporcional(739, 3117, 7, 0, 3))
        hidro = {"periodos": [{"rotulo": "Finados", "datas": ["2026-10-31"], "topo_a": 2244}],
                 "referencias_topo": [{"tipo": "semana", "data": "2026-11-03", "rotulo": "s", "topo_a": 1839},
                                      {"tipo": "fds", "data": "2026-11-06", "rotulo": "f", "topo_a": 1989}]}
        self.assertEqual(e.alvo(CFG, hidro, "Q7", D(2026, 11, 4))[0], round(1839 / 0.59, 2))
        self.assertEqual(e.alvo(CFG, hidro, "Q7", D(2026, 11, 7))[0], round(1989 / 0.59, 2))
        self.assertEqual(e.alvo(CFG, hidro, "Q7", D(2026, 10, 31))[0], round(2244 / 0.59, 2))
        self.assertEqual(e.alvo(CFG, hidro, "Balcony", D(2026, 11, 4))[0], round(0.9 * round(1839 / 0.589, 2), 2))
        r = lambda p, v, fixo=True: {"price": str(p), "mu_occupancy": f"{v}/7",  # noqa: E731
                                     "min_price": str(p) if fixo else None, "max_price": str(p) if fixo else None}
        antes = {"Q7": {"2026-11-04": r(739, 0), "2026-11-05": r(739, 2), "2026-11-10": r(1232, 6)},
                 "Q2": {"2026-11-04": {"price": "747", "mu_occupancy": "0/2", "min_price": "747", "max_price": "747"}},
                 "Double": {"2026-11-04": {"price": "755", "mu_occupancy": "0/6", "min_price": "755", "max_price": "755"}},
                 "Afrodite": {"2026-11-04": {"price": "920", "num_bookings": 0, "min_price": "920", "max_price": "920"}}}
        depois = {"Q7": {"2026-11-04": r(739, 2), "2026-11-05": r(739, 1), "2026-11-10": r(1232, 7)},
                  "Q2": antes["Q2"], "Double": antes["Double"], "Afrodite": antes["Afrodite"]}
        it = {(i["quarto"], i["data"]): i for i in e.plano(CFG, hidro, antes, depois, D(2026, 10, 27))}
        q = it[("Q7", "2026-11-04")]
        self.assertEqual(q["min_price"], q["max_price"])
        self.assertEqual(q["min_price"], math.ceil(e.proporcional(739, round(1839 / 0.59, 2), 7, 0, 2)))
        self.assertNotIn(("Q7", "2026-11-10"), it)            # esgotou: Regra J
        self.assertGreaterEqual(it[("Q2", "2026-11-04")]["min_price"], q["min_price"])     # ordem
        self.assertGreaterEqual(it[("Double", "2026-11-04")]["min_price"], q["min_price"])
        self.assertGreaterEqual(it[("Afrodite", "2026-11-04")]["min_price"], round(q["min_price"] * 1.2))
        # cancelamento desce, mas não abaixo do piso do dono (R$ 300 no Genius 3 até 08/11)
        c = it[("Q7", "2026-11-05")]
        self.assertLessEqual(c["min_price"], 739)
        self.assertGreaterEqual(c["min_price"], math.ceil(min(e.piso_dono(CFG, "Q7", D(2026, 11, 5)), 739)))
        # lote do Beds24 (3+ no mesmo segundo) não conta
        lote = {("Q7", "2026-11-04"): 2}
        self.assertNotIn(("Q7", "2026-11-04"),
                         {(i["quarto"], i["data"]) for i in e.plano(CFG, hidro, antes, depois, D(2026, 10, 27), lote)})

    def test_regra_j_topo_do_mercado(self):
        import topo_mercado as tm
        from datetime import date as D
        cal = {"Q7": {"2026-10-31": {"date": "2026-10-31", "price": "2471", "mu_occupancy": "7/7"},
                      "2026-11-03": {"date": "2026-11-03", "price": "739", "mu_occupancy": "2/7"}},
               "VK7": {"2026-11-01": {"date": "2026-11-01", "price": "2294", "mu_occupancy": "6/7"}}}
        per = [("Finados", {"2026-10-31", "2026-11-01"}, 2600.0, "classe A")]
        res = [{"listing_id": "350364___722813", "booking_status": "booked", "check_in": "2026-11-01", "no_of_days": 1}] * 8
        over = tm.overbooking(res, CFG)
        self.assertEqual(over, {("VK7", "2026-11-01"): 8})
        itens = tm.plano(CFG, cal, D(2026, 10, 27), 10, per, over)
        por = {(i["quarto"], i["data"]): i for i in itens}
        self.assertIn(("Q7", "2026-10-31"), por)          # esgotada
        self.assertIn(("VK7", "2026-11-01"), por)         # overbooking pela lista
        self.assertNotIn(("Q7", "2026-11-03"), por)       # 2/7: não lotada
        q = por[("Q7", "2026-10-31")]
        self.assertEqual(q["min_price"], q["max_price"])
        self.assertGreater(q["min_price"], 2471)
        self.assertIn("antes R$ 2471", q["motivo"])
        # reabriu: restaurar volta ao preço de antes como piso
        cal2 = {"Q7": {"2026-10-31": {"date": "2026-10-31", "price": "4400", "mu_occupancy": "6/7"}}}
        r = tm.restaurar(CFG, cal2, {"Q7": [{"date": "2026-10-31", "reason": q["motivo"]}]}, D(2026, 10, 27))
        self.assertEqual(r[0]["min_price"], 2471)
        # já com a Regra J: o × 1,5 parte do preço de antes e não se acumula
        cal3 = {"Q7": {"2026-11-04": {"date": "2026-11-04", "price": "1500", "mu_occupancy": "7/7"}}}
        regras = {"Q7": [{"date": "2026-11-04", "reason": "Regra J (dono 27/10): suíte esgotada; antes R$ 1000"}]}
        self.assertEqual(tm.plano(CFG, cal3, D(2026, 10, 27), 10, [], {}, regras), [])
        sem = tm.plano(CFG, cal3, D(2026, 10, 27), 10, [], {})
        self.assertEqual(sem[0]["min_price"], 2250)

    def test_afrodite_fora_da_regra_i(self):
        self.assertTrue(erros([item(quarto="Afrodite", data="2026-10-07", preco=-30, price_type="percent", min_price=1300)]))

    def test_q2_sem_desconto(self):
        self.assertTrue(erros([item(quarto="Q2", data="2026-10-20", preco=-15, price_type="percent", min_price=850)]))
        self.assertEqual(erros([item(quarto="Q2", data="2026-10-09", preco=-17, price_type="percent", min_price=2950,
                                     preco_antes=3550, excecao="piso_feriado")]), [])

    def test_teto_e_desconto_e_piso_vigente(self):
        # 19/10: teto abaixo do preço atual na Queen (2) é desconto
        e = erros([item(quarto="Q2", data="2026-10-30", max_price=3389, preco_antes=3987)])
        self.assertTrue(any("não recebe desconto" in x for x in e))
        self.assertTrue(erros([item(quarto="Q2", data="2026-10-30", max_price=3389)]))
        self.assertFalse(any("não recebe desconto" in x for x in
                             erros([item(quarto="Q2", data="2026-10-30", max_price=4200, preco_antes=3987)])))
        # piso vigente (personalização de fim de semana) acima do teto deixa o teto sem efeito
        p = ocup("VK2", "2026-12-04", 0, 2, preco=1863)
        p[("VK2", "2026-12-04")]["piso"] = 1816
        self.assertTrue(any("piso vigente" in x for x in erros([item(quarto="VK2", data="2026-12-04", max_price=1584)], p)))
        self.assertFalse(any("piso vigente" in x for x in erros(
            [item(quarto="VK2", data="2026-12-04", min_price=1560, max_price=1584)], p)))

    def test_sabado_sozinho(self):
        self.assertTrue(erros([item(quarto="Double", data="2026-10-17", min_stay=1)]))
        quarta = date(2026, 10, 14)
        self.assertEqual(erros([item(quarto="Double", data="2026-10-17", min_stay=1, excecao="regra_h",
                                     ocupacao_sabado=26)], hoje=quarta), [])
        # feriado nunca libera sábado sozinho
        self.assertTrue(erros([item(quarto="Double", data="2026-10-10", min_stay=1, excecao="regra_h",
                                    ocupacao_sabado=10)], hoje=date(2026, 10, 7)))
        # ordem expressa do dono que libere 'estadia' libera fora de feriado (dono, 23/10: Moinhos em 24/10)
        self.assertFalse(any("sábado com 1 noite" in x for x in erros(
            [item(quarto="Double", data="2026-10-17", min_stay=1, excecao="dono", ordem_id="teste-dono-estadia")],
            hoje=quarta)))
        self.assertTrue(any("sábado com 1 noite" in x for x in erros(
            [item(quarto="Double", data="2026-10-10", min_stay=1, excecao="dono", ordem_id="teste-dono-estadia")],
            hoje=date(2026, 10, 7))))
        # revisão de 05/11: ordem válida que não libera 'estadia' (ex.: de preço) não abre o sábado
        self.assertTrue(any("sábado com 1 noite" in x for x in erros(
            [item(quarto="Double", data="2026-10-17", min_stay=1, excecao="dono")], hoje=quarta)))

    def test_sabado_de_feriado_so_com_a_noite_nomeada(self):
        """Dono, 01/01/2027: "Sim" a 1 diária em 01 e 02/01. Só a ordem que nomeia noite, suíte e estadia abre o sábado de
        feriado; a genérica, outra suíte, outra noite ou outro número continuam barrados."""
        nova = ORDENS["teste-dono-estadia-nova"]
        def barra(estadia, quarto="Double"):
            o = dict(ORDENS, nomeada=dict(nova, id="nomeada", estadia=estadia))
            return any("sábado com 1 noite" in x for x in erros(
                [item(quarto=quarto, data="2027-01-02", min_stay=1, excecao="dono", ordem_id="nomeada")],
                hoje=date(2027, 1, 1), ordens=o))
        self.assertFalse(barra({"2027-01-02": {"Double": 1}}))
        for estadia in ({}, {"2027-01-02": {"Q7": 1}}, {"2027-01-01": {"Double": 1}}, {"2027-01-02": {"Double": 2}}):
            self.assertTrue(barra(estadia), estadia)

    def test_piso_feriado(self):
        piso = CFG["feriados"][0]["piso_real"]
        ok, baixo = round(piso / 0.42) + 5, round(piso / 0.42) - 50
        self.assertEqual(erros([item(quarto="Q7", data="2026-10-09", preco=-10, price_type="percent", min_price=ok)]), [])
        self.assertTrue(erros([item(quarto="Q7", data="2026-10-09", preco=-10, price_type="percent", min_price=baixo)]))
        # percentual sem piso no feriado: o mais baixo possível é o mínimo do anúncio, abaixo do piso
        self.assertTrue(erros([item(quarto="Q7", data="2026-10-09", preco=0, price_type="percent")]))
        self.assertEqual(erros([item(quarto="Balcony", data="2026-10-09", preco=0, price_type="percent", min_price=1890)]), [])

    def test_piso_feriado_por_quarto(self):
        fer = CFG["feriados"][0]
        if (fer.get("piso_real_por_quarto") or {}).get("VK7"):
            piso = fer["piso_real_por_quarto"]["VK7"]
            ok = round(piso / 0.39) + 10
            self.assertEqual(erros([item(quarto="VK7", data="2026-10-09", preco=-20, price_type="percent", min_price=ok)]), [])

    def test_noite_de_volta_nao_e_feriado(self):
        self.assertIsNone(periodo_feriado(CFG, date(2026, 10, 12)))
        self.assertIsNotNone(periodo_feriado(CFG, date(2026, 10, 11)))

    def test_regra_g_balcony(self):
        # Regra G (07/10): Balcony cerca de 10% abaixo da suíte com banheira mais barata e livre
        precos = {("VK2", "2026-10-12"): {"preco": 1000, "livres": 1}, ("Balcony", "2026-10-12"): {"preco": 900, "livres": 5}}
        ok = [item(quarto="VK7", data="2026-10-12", preco=-35, price_type="percent", min_price=1100),
              item(quarto="Balcony", data="2026-10-12", preco=-35, price_type="percent", min_price=900)]
        self.assertEqual(erros(ok, precos), [])
        # acima da suíte com banheira: erro
        caro = [item(quarto="VK7", data="2026-10-12", preco=-35, price_type="percent", min_price=1100),
                item(quarto="Balcony", data="2026-10-12", preco=-35, price_type="percent", min_price=1050)]
        self.assertTrue(any("Regra G" in x for x in erros(caro, precos)))
        # muito abaixo do alvo (900) com a VK2 também no plano: erro
        barato = [item(quarto="VK2", data="2026-10-12", preco=-24, price_type="percent", min_price=1000),
                  item(quarto="Balcony", data="2026-10-12", preco=-35, price_type="percent", min_price=800)]
        self.assertTrue(any("Regra G" in x for x in erros(barato, precos)))
        # a mesma Balcony contra a VK2 fora do plano: só aviso (o preço final pode subir)
        v = Validador(CFG, HOJE, precos, ordens=ORDENS)
        v.validar([item(quarto="Balcony", data="2026-10-12", preco=-35, price_type="percent", min_price=800)])
        self.assertEqual(v.erros, [])
        self.assertTrue(any("Regra G" in x for x in v.avisos))
        # VK2 esgotada: a referência vira a VK7 (1100 -> alvo 990)
        precos[("VK2", "2026-10-12")]["livres"] = 0
        self.assertTrue(any("Regra G" in x for x in erros(ok, precos)))
        # dono 01/11 ("Pode baixar a Balcony de 08 e 09/11"): ordem que libera regra_g tira o erro de "muito abaixo"
        precos[("VK2", "2026-10-12")]["livres"] = 1
        ordens = dict(ORDENS)
        ordens["o-balc"] = {"id": "o-balc", "tipo": "preco_por_data", "quartos": ["Balcony"], "de": "2026-10-12",
                            "ate": "2026-10-12", "libera": ["regra_g", "abaixo_piso", "fixo"]}
        v = Validador(CFG, HOJE, precos, ordens=ordens)
        v.validar(barato)
        self.assertFalse(any("Regra G" in x for x in v.erros))
        self.assertTrue(any("o-balc" in x for x in v.avisos))

    def test_padrao_de_qualidade(self):
        # sexta 23/10 e sábado 24/10 (fora de feriado), suítes com banheira: a partir de R$ 1.000
        base = dict(data="2026-10-23", preco=-20, price_type="percent")
        e = erros([item(quarto="Q7", min_price=800, **base)])
        self.assertTrue(any("padrão de qualidade" in x for x in e))
        self.assertTrue(any("padrão de qualidade" in x for x in erros(
            [item(quarto="VK2", data="2026-10-24", preco=-30, price_type="percent", min_price=765)])))
        # sem min_price o piso é o mínimo do anúncio, também abaixo do padrão
        self.assertTrue(any("padrão de qualidade" in x for x in erros(
            [item(quarto="Double", data="2026-10-23", preco=-10, price_type="percent")])))
        # dono (14/10): sexta e sábado a partir de R$ 850 no preço final = R$ 1.394 enviados no Recanto (0,61) e
        # R$ 1.288 na Villa (0,66); o R$ 1.000 enviado de antes já não basta
        self.assertTrue(any("piso de fim de semana" in x for x in erros([item(quarto="Q7", min_price=1000, **base)])))
        self.assertEqual(erros([item(quarto="Q7", min_price=1394, **base)]), [])
        self.assertEqual(erros([item(quarto="VK2", data="2026-10-24", preco=-30, price_type="percent", min_price=1288)]), [])
        self.assertEqual(erros([item(quarto="Q7", data="2026-10-21", preco=-35, price_type="percent",
                                     min_price=800)]), [])
        self.assertEqual(erros([item(quarto="Balcony", data="2026-10-23", preco=-30, price_type="percent",
                                     min_price=765)]), [])
        self.assertEqual(erros([item(quarto="Afrodite", min_price=1500, **base)]), [])

    def test_padrao_de_qualidade_com_justificativa_de_mercado(self):
        base = dict(quarto="VK2", data="2026-10-24", preco=-30, price_type="percent", min_price=879)
        # justificativa curta demais não vale
        self.assertTrue(erros([item(mercado="fraco", **base)]))
        just = "mediana Booking 23-25/10 R$ 1.015 e mercado a 13% de ocupação"
        # desde 14/10 o piso de R$ 850 no preço final de sexta e sábado não aceita exceção de mercado (só o dono)
        v = Validador(CFG, HOJE, {}, ordens=ORDENS)
        v.validar([item(mercado=just, **base)])
        self.assertTrue(any("piso de fim de semana" in e for e in v.erros))
        self.assertTrue(any("exceção de mercado" in a for a in v.avisos))
        # o campo 'mercado' não vai para o payload do PriceLabs
        pl = montar_payload(CFG, [item(mercado=just, **base)])
        self.assertNotIn("mercado", str(pl))

    def test_padrao_de_qualidade_teto_e_mercado_com_numero(self):
        # item só com teto abaixo do padrão em sexta de suíte com banheira: ERRO
        self.assertTrue(any("padrão de qualidade" in x for x in erros(
            [item(quarto="Q7", data="2026-10-23", max_price=700)])))
        # teto abaixo do limite de segurança: ERRO mesmo em dia útil
        self.assertTrue(any("limite de segurança" in x for x in erros(
            [item(quarto="Q7", data="2026-10-21", max_price=400)])))
        # justificativa sem número, ou que não é texto, não vale
        base = dict(quarto="VK2", data="2026-10-24", preco=-30, price_type="percent", min_price=879)
        self.assertTrue(erros([item(mercado="sem dado nenhum aqui ok mesmo", **base)]))
        self.assertTrue(erros([item(mercado=["mediana", "booking", 1015], **base)]))
        self.assertTrue(erros([item(mercado=12345678901234567890, **base)]))
        # fronteira: o piso vai ao PriceLabs como variação % sobre a base (dono 14/10), então vale o valor efetivo:
        # 1.385 vira +19% = R$ 1.396 e passa; 1.380 vira +18% = R$ 1.384 e não passa (piso R$ 1.393)
        self.assertEqual(erros([item(quarto="Q7", data="2026-10-23", preco=-20, price_type="percent",
                                     min_price=1385)]), [])
        self.assertTrue(erros([item(quarto="Q7", data="2026-10-23", preco=-20, price_type="percent",
                                    min_price=1380)]))

    def test_padrao_de_qualidade_so_o_dono_muda(self):
        import copy
        cfg = copy.deepcopy(CFG)
        cfg["limites_seguranca"]["padrao_qualidade_diaria"] = 0
        v = Validador(cfg, HOJE, {}, ordens=ORDENS)
        v.validar([item(quarto="Q7", data="2026-10-21", preco=-35, price_type="percent", min_price=800)])
        self.assertTrue(any("padrão de qualidade ausente" in x for x in v.erros))
        # ordem do dono libera, mas avisa
        v = Validador(CFG, HOJE, {}, ordens=ORDENS)
        v.validar([item(quarto="Q7", data="2026-10-23", preco=900, price_type="fixed", min_price=900,
                        excecao="dono")])
        self.assertFalse(any("padrão de qualidade" in x for x in v.erros))
        self.assertTrue(any("ordem do dono" in a for a in v.avisos))

    def test_padrao_de_qualidade_no_feriado(self):
        # feriado: o piso de segurança de R$ 800 reais já leva o preço enviado a mais de R$ 1.000
        self.assertEqual(erros([item(quarto="Q7", data="2026-11-13", preco=0, price_type="percent",
                                     min_price=1905)]), [])

    def test_anuncio_limite_semanal(self):
        # dono (14/10): correções só em percentual por data; mudar o anúncio exige a ordem do dono
        self.assertTrue(any("correções percentuais" in e for e in erros(
            [{"tipo": "anuncio", "quarto": "VK7", "campo": "min", "valor": 900, "motivo": "x"}])))
        self.assertTrue(erros([{"tipo": "anuncio", "quarto": "VK7", "campo": "min", "valor": 700, "motivo": "x", "excecao": "dono",
                                "ordem_id": "teste-dono"}]))
        self.assertEqual(erros([{"tipo": "anuncio", "quarto": "VK7", "campo": "min", "valor": 900, "motivo": "x", "excecao": "dono",
                                 "ordem_id": "teste-dono"}]), [])
        # revisão de 16/11 (3ª verificação, R3-04): a exceção do dono no anúncio cita uma ordem registrada e vigente
        self.assertTrue(any("sem ordem registrada" in e for e in erros(
            [{"tipo": "anuncio", "quarto": "VK7", "campo": "min", "valor": 900, "motivo": "x", "excecao": "dono"}])))

    def test_base_abaixo_do_minimo_so_com_ordem_que_libera_base_do_quarto(self):
        # 10/12 (P10 do plano de janeiro): base abaixo do mínimo do anúncio só com ordem do dono que libera base_<curto>
        import copy
        cfg = copy.deepcopy(CFG)
        mn = cfg["por_curto"]["Q2"]["min"]
        cfg["referencia_semanal"]["valores"]["Q2"] = {"min": mn, "base": mn - 100}
        ords = dict(ORDENS, **{"o-base": {"id": "o-base", "quartos": ["*"], "de": "2020-01-01", "ate": "2030-12-31",
                                          "tipo": "regra", "libera": ["anuncio", "base_q2"]}})
        it = {"tipo": "anuncio", "quarto": "Q2", "campo": "base", "valor": mn - 90, "motivo": "x", "excecao": "dono",
              "ordem_id": "o-base"}
        v = Validador(cfg, HOJE, {}, ordens=ords)
        v.validar([it])
        self.assertEqual(v.erros, [])
        self.assertTrue(any("abaixo do mínimo do anúncio" in a for a in v.avisos))
        v = Validador(cfg, HOJE, {}, ordens=ords)
        v.validar([dict(it, ordem_id="teste-dono")])
        self.assertTrue(any("base abaixo do mínimo" in e for e in v.erros))
        v = Validador(cfg, HOJE, {}, ordens=ords)
        v.validar([dict(it, quarto="Q7")])
        self.assertTrue(any("base abaixo do mínimo" in e for e in v.erros))

    def test_proibidos(self):
        self.assertTrue(erros([{"tipo": "personalizacao", "quarto": "VK7", "descricao": "tirar oferta Genius",
                                "motivo": "x", "como_desfazer": "y"}]))
        self.assertTrue(erros([{"tipo": "desconto_ota", "quarto": "VK7", "motivo": "x"}]))

    def test_payload(self):
        p = montar_payload(CFG, [item(quarto="Q7", data="2026-10-08", preco=-35, price_type="percent", min_price=640,
                                      max_price=900, min_stay=1)])
        o = p["update_listing_date_overrides"][0]
        self.assertEqual(o["listing_id"], "350362___722805")
        self.assertEqual(o["overrides"][0]["price"], "-35")
        self.assertEqual(o["overrides"][0]["price_type"], "percent")
        # regra do dono (14/10): piso e teto sempre em percentual da base, como VARIAÇÃO sobre a base (Q7 base 1.173):
        # piso 640 = base -45,4% arredonda para cima (-45% = R$ 645); teto 900 = base -23,3% arredonda para baixo (-24% = R$ 891)
        self.assertEqual(o["overrides"][0]["min_price"], "-45")
        self.assertEqual(o["overrides"][0]["min_price_type"], "percent_base")
        self.assertEqual(o["overrides"][0]["max_price"], "-24")
        self.assertEqual(o["overrides"][0]["max_price_type"], "percent_base")
        self.assertEqual(o["overrides"][0]["currency"], "BRL")
        self.assertNotIn("fixed", str(o["overrides"][0]))

    def test_payload_teto_nunca_abaixo_do_piso_em_percentual(self):
        from validar_plano import piso_pct, teto_pct, em_reais
        q = CFG["por_curto"]["Q7"]
        # convenção medida em 14/10 (VK2 18/10): -39 percent_base = base x 0,61 = R$ 775; 61 daria R$ 2.045
        self.assertEqual(piso_pct(CFG["por_curto"]["VK2"], 765), -39)
        self.assertEqual(em_reais(CFG["por_curto"]["VK2"], -39), 775)
        self.assertEqual(piso_pct(q, 800), -31)       # 800/1173 = base -31,8% -> -31% (R$ 809, nunca abaixo do pedido)
        self.assertGreaterEqual(em_reais(q, piso_pct(q, 800)), 800)
        self.assertEqual(teto_pct(q, 1173), 0)
        self.assertEqual(piso_pct(q, 1173), 0)
        self.assertEqual(piso_pct(q, 2000), 71)       # acima da base o percentual é positivo
        self.assertEqual(em_reais(q, 71), 2006)
        # piso e teto iguais em reais: o teto em % nunca fica abaixo do piso em %
        p = montar_payload(CFG, [item(quarto="Q7", data="2026-10-08", preco=-30, price_type="percent",
                                      min_price=805, max_price=805)])
        o = p["update_listing_date_overrides"][0]["overrides"][0]
        self.assertEqual(o["min_price"], "-31")
        self.assertEqual(o["max_price"], "-31")


class TestOcupacao(unittest.TestCase):
    def test_janelas_e_noites(self):
        dias = [{"date": f"2026-10-{6 + i:02d}", "price": 800, "user_price": 800, "min_stay": 1,
                 "multi_unit_occupancy": "7/7" if i < 3 else "0/7", "booking_status": ""} for i in range(7)]
        afro = [{"date": f"2026-10-{6 + i:02d}", "price": 1500, "user_price": 1500, "min_stay": 1,
                 "multi_unit_occupancy": "", "booking_status": "Booked" if i == 0 else ""} for i in range(7)]
        r = calcular({"Q7": {"id": "q7", "data": dias}, "Afrodite": {"id": "af", "data": afro}}, CFG, HOJE, 3)
        self.assertEqual(r["janelas"]["Q7"]["7"]["vendidas"], 21)
        self.assertEqual(r["janelas"]["Q7"]["7"]["total"], 49)
        self.assertEqual(r["janelas"]["Afrodite"]["7"]["vendidas"], 1)
        self.assertEqual(r["janelas"]["Hotel"]["7"]["total"], 56)
        self.assertEqual(r["noites"][0]["quartos"]["Q7"]["livres"], 0)


class TestPercentual(unittest.TestCase):
    def dia(self, x, cust, suav=True):
        passos = [("listing_occ_pricing_factor", "-3%", x)] + ([("price_smoothing", "+0", cust)] if suav else [])
        return {"price": cust, "cust": cust, "passos": passos, "mu": "0/2"}

    def test_bloco_com_data_esgotada_no_meio(self):
        from percentual import blocos, calcular
        det = {"2026-10-25": self.dia(1060, 1058), "2026-10-26": self.dia(974, 974, suav=False),
               "2026-10-27": self.dia(949, 1058), "2026-10-28": self.dia(1078, 1058), "2026-10-29": self.dia(1147, 1058)}
        self.assertIn(["2026-10-25", "2026-10-27", "2026-10-28", "2026-10-29"], blocos(det))
        # alvo só no domingo: o percentual vaza para o bloco e o simulado fica longe do alvo
        so_domingo = calcular(det, {"2026-10-25": 765}, 765)["2026-10-25"]
        self.assertTrue(so_domingo["vaza_para"])
        # alvo no bloco inteiro: todos chegam ao mínimo
        r = calcular(det, {d: 765 for d in ("2026-10-25", "2026-10-27", "2026-10-28", "2026-10-29")}, 765)
        self.assertTrue(all(abs(v["simulado"] - 765) <= 5 for v in r.values()))

    def test_minimo_por_data(self):
        # minimo como função: sexta e sábado sobem para 1000, dia útil fica no mínimo do quarto
        det = {d: {"price": 1100.0, "cust": 1100.0, "mu": 0,
                   "passos": [("price_smoothing", "+0", 1100.0)]} for d in ("2026-10-22", "2026-10-23")}
        alvos = {"2026-10-22": 1100.0, "2026-10-23": 1100.0}
        from percentual import calcular as calc_pct
        r = calc_pct(det, alvos, lambda d: 1000.0 if d == "2026-10-23" else 800.0)
        self.assertEqual(r["2026-10-23"]["piso"], 1000)
        self.assertEqual(r["2026-10-22"]["piso"], 800)

    def test_alvo_maior_vira_piso(self):
        from percentual import calcular
        det = {"2026-10-12": self.dia(1534, 1147), "2026-10-13": self.dia(992, 1147),
               "2026-10-14": self.dia(995, 1147), "2026-10-15": self.dia(1069, 1147)}
        r = calcular(det, {"2026-10-12": 970, "2026-10-13": 800, "2026-10-14": 800, "2026-10-15": 800}, 800)
        self.assertEqual(r["2026-10-12"]["piso"], 970)
        self.assertEqual(r["2026-10-12"]["simulado"], 970)
        self.assertEqual(r["2026-10-13"]["piso"], 800)


class TestRecalculo(unittest.TestCase):
    def test_regra_vencida_por_validade_nao_vale(self):
        from ler_recalculo import regra_inativa
        item = {"tipo": "data", "quarto": "Q7", "data": "2026-10-11", "preco": 0, "price_type": "percent", "min_price": 1905}
        # recálculo de uma data com lead_time_expiry vencido: dso_flag 0 e piso do anúncio
        self.assertIn("dso_flag 0", regra_inativa(item, {"dso_flag": "0", "min_price": "800", "price": "2416"}))
        # regra viva com o piso gravado
        self.assertEqual(regra_inativa(item, {"dso_flag": "1", "min_price": "1905"}), "")
        # regra viva, mas com outro piso (ex.: algo sobrescreveu)
        self.assertIn("diferente", regra_inativa(item, {"dso_flag": "1", "min_price": "850"}))
        # item só de estadia mínima não entra na checagem
        self.assertEqual(regra_inativa({"tipo": "data", "quarto": "Q7", "data": "2026-10-11", "min_stay": 2}, {"dso_flag": "0"}), "")

    def test_tolerancia_do_percentual_inteiro_usa_a_base(self):
        """02/11: King Spa 7 03/11 planejada a R$ 744 (piso = teto) foi gravada -49% da base de R$ 1.480 = R$ 755 (o
        payload arredonda o percentual para cima). A conferência dava ❌ por 1% do valor (R$ 8,44); a folga certa é 1%
        da base (R$ 14,80) + R$ 1. Um desvio de verdade (R$ 40) continua ❌."""
        import json
        import tempfile, json
        import io
        import contextlib
        from ler_recalculo import main, tolerancia_percentual
        self.assertGreaterEqual(tolerancia_percentual(744, 1480), 11)
        self.assertLess(tolerancia_percentual(744, 1480), 40)
        with tempfile.TemporaryDirectory() as tmp:
            plano = os.path.join(tmp, "plano.json")
            rec = os.path.join(tmp, "rec.json")
            with open(plano, "w", encoding="utf-8") as f:
                json.dump({"hoje": "2026-11-02", "itens": [
                    {"tipo": "data", "quarto": "VK7", "data": "2026-11-03", "min_price": 744, "max_price": 744},
                    {"tipo": "data", "quarto": "VK7", "data": "2026-11-04", "min_price": 744, "max_price": 744}]}, f)
            with open(rec, "w", encoding="utf-8") as f:
                json.dump({"data": {"pricing_array": [
                    {"date": "2026-11-03", "price": "755", "min_price": "755", "max_price": "755", "dso_flag": "1", "min_stay": "1"},
                    {"date": "2026-11-04", "price": "784", "min_price": "784", "max_price": "784", "dso_flag": "1", "min_stay": "1"}]}}, f)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                main(["--plano", plano, f"VK7={rec}"])
            linhas = {l.split("|")[2].strip(): l for l in out.getvalue().splitlines() if l.startswith("| VK7")}
            self.assertIn("✅", linhas["2026-11-03"])
            self.assertIn("❌", linhas["2026-11-04"])


class TestMesclar(unittest.TestCase):
    def test_mescla_ocupacao_e_preco_do_recalculo(self):
        from datetime import datetime, timezone
        from mesclar_recalculo import mesclar_quarto, quartos_velhos
        quarto = {"last_refreshed_at": "2026-10-12T17:59:15+00:00", "days": [
            {"date": "2026-10-16", "price": 1456, "user_price": 1404, "min_stay": 1, "multi_unit_occupancy": "5/7", "booking_status": "Booked (Check-In)"},
            {"date": "2026-10-17", "price": 1456, "user_price": 1404, "min_stay": 2, "multi_unit_occupancy": "5/7", "booking_status": "Booked"},
            {"date": "2026-12-11", "price": 900, "user_price": 900, "min_stay": 1, "multi_unit_occupancy": "0/7", "booking_status": ""}]}
        refresh = {"data": {"pricing_array": [
            {"date": "2026-10-16", "price": "1366", "user_price": "-1", "min_stay": "1", "mu_occupancy": "7/7", "uncustomized_price": "3060"},
            {"date": "2026-10-17", "price": "1553", "user_price": "1456", "min_stay": "1", "mu_occupancy": "6/7", "uncustomized_price": "3169"}]}}
        m, n = mesclar_quarto(quarto, refresh)
        self.assertEqual(n, 2)
        self.assertEqual(m["days"][0]["multi_unit_occupancy"], "7/7")
        self.assertEqual(m["days"][0]["user_price"], -1.0)
        self.assertEqual(m["days"][1]["min_stay"], 1)
        self.assertEqual(m["days"][2]["price"], 900)  # data fora do recálculo não muda
        # unidade única (Afrodite): mu_occupancy "-1"; vendida pelo num_bookings
        afro = {"days": [{"date": "2026-10-13", "price": 1546, "user_price": -1, "min_stay": 1, "multi_unit_occupancy": None, "booking_status": "Booked"},
                         {"date": "2026-10-16", "price": 2288, "user_price": 2292, "min_stay": 1, "multi_unit_occupancy": None, "booking_status": ""}]}
        ra = {"data": {"pricing_array": [
            {"date": "2026-10-13", "price": "1728", "user_price": "-1", "min_stay": "1", "mu_occupancy": "-1", "num_bookings": "1"},
            {"date": "2026-10-16", "price": "2506", "user_price": "-1", "min_stay": "1", "mu_occupancy": "-1", "num_bookings": "0"}]}}
        ma, _ = mesclar_quarto(afro, ra)
        self.assertEqual([d["booking_status"] for d in ma["days"]], ["Booked", ""])
        self.assertIsNone(ma["days"][0]["multi_unit_occupancy"])
        agora = datetime(2026, 10, 13, 12, 0, tzinfo=timezone.utc)
        self.assertEqual([c for c, _ in quartos_velhos({"rooms": {"VK7": quarto, "Q7": {"last_refreshed_at": "2026-10-13T11:00:00Z"}}}, 6, agora)], ["VK7"])
        # refresh vazio: zero trocados (o chamador não grava)
        self.assertEqual(mesclar_quarto(quarto, {"success": False})[1], 0)
        # sem last_refreshed_at no arquivo: vale o instante passado (hora do arquivo), não "agora" (23/11)
        mv, _ = mesclar_quarto(quarto, refresh, "2026-10-12T10:56:25+00:00")
        self.assertEqual(mv["last_refreshed_at"], "2026-10-12T10:56:25+00:00")
        self.assertEqual([c for c, _ in quartos_velhos({"rooms": {"VK7": mv}}, 6, agora)], ["VK7"])


class TestFaixas(unittest.TestCase):
    def test_cortes_e_faixa(self):
        from faixas_de_preco import cortes, faixa, quantil
        vals = [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000]
        self.assertEqual(cortes(vals), [280.0, 460.0, 640.0, 820.0])
        self.assertEqual(quantil([5], 50), 5.0)
        c = [200, 400, 600, 800]
        self.assertEqual([faixa(p, c) for p in (100, 200, 399, 600, 799, 800, 5000)], [0, 1, 1, 3, 3, 4, 4])

    def test_regra_de_flutuacao(self):
        from faixas_de_preco import acao_sugerida as a
        # esgotada: nada
        self.assertEqual(a(2, 2, 1.0, 0.7, True, 5)[1], 0)
        # atrás da meta: desce; em alto desce mais
        self.assertEqual(a(2, 2, 0.2, 0.7, False, 5)[1], -10)
        self.assertEqual(a(3, 2, 0.2, 0.7, False, 5)[1], -15)
        # atrás, mas já uma faixa abaixo do alvo: segura (Regra I cuida de D0 a D3)
        self.assertEqual(a(1, 2, 0.2, 0.7, False, 5)[1], 0)
        # atrás, em "baixo", a mais de 3 dias: não desce abaixo de baixo
        self.assertEqual(a(1, 3, 0.1, 0.5, False, 10)[1], 0)
        # à frente: sobe até alvo+1
        self.assertEqual(a(2, 2, 0.9, 0.7, False, 5)[1], 10)
        self.assertEqual(a(3, 2, 0.9, 0.7, False, 5)[1], 0)
        self.assertEqual(a(4, 4, 0.9, 0.7, False, 5)[1], 0)
        # na meta: aproxima devagar
        self.assertEqual(a(0, 2, 0.6, 0.7, False, 5)[1], 5)
        self.assertEqual(a(4, 2, 0.6, 0.7, False, 5)[1], -5)
        self.assertEqual(a(2, 2, 0.6, 0.7, False, 5)[1], 0)
        # classe alta: na meta ainda sobe devagar até alvo+1 e, à frente, chega a alvo+2
        self.assertEqual(a(2, 2, 0.6, 0.7, False, 5, "alta")[1], 5)
        self.assertEqual(a(3, 2, 0.9, 0.7, False, 5, "alta")[1], 10)
        # classe baixa: na meta desce devagar até alvo−1 (não abaixo de 'baixo' fora de D0-D3)
        self.assertEqual(a(2, 2, 0.6, 0.7, False, 5, "baixa")[1], -5)
        self.assertEqual(a(1, 1, 0.6, 0.7, False, 5, "baixa")[1], 0)

    def test_meta_da_janela(self):
        from faixas_de_preco import meta_da_janela
        self.assertEqual([meta_da_janela(CFG, d) for d in (0, 6, 7, 14, 15, 29, 30, 44, 45, 90)],
                         [0.7, 0.7, 0.5, 0.5, 0.35, 0.35, 0.25, 0.25, 0.15, 0.15])

    def test_juntar_varredura_e_conjuntos(self):
        from faixas_de_preco import juntar_varredura, tabela_mercado, conjunto
        res = {"datas": [
            {"rotulo": "semana-20/10-baixa", "checkin": "2026-10-20", "checkout": "2026-10-22", "noites": 2, "tipo": "semana",
             "props": [{"id": i, "name": f"h{i}", "stars": 3, "score": 8.5, "price_total": 400 * i, "jacuzzi": False, "spa": False, "pool": False} for i in range(1, 8)]},
            {"rotulo": "semana-20/10-alta", "checkin": "2026-10-20", "checkout": "2026-10-22", "noites": 2, "tipo": "semana",
             "props": [{"id": 7, "name": "h7", "stars": 3, "score": 8.5, "price_total": 2000, "jacuzzi": False, "spa": False, "pool": False},
                       {"id": 15459723, "name": "Recanto", "stars": 5, "score": 8.4, "price_total": 1800, "jacuzzi": True, "spa": False, "pool": False, "nosso": True}]},
        ]}
        v = juntar_varredura(res)
        self.assertEqual(set(v), {"semana-20/10"})
        self.assertEqual(v["semana-20/10"]["props"][7]["noite"], 1000.0)  # duplicata: fica o menor preço
        tab = tabela_mercado(v)
        self.assertEqual(tab["semana-20/10"]["conjuntos"]["geral"]["n"], 7)  # os nossos ficam fora
        self.assertEqual(tab["semana-20/10"]["nossos"], {"Recanto": 900.0})
        self.assertEqual(len(conjunto(list(v["semana-20/10"]["props"].values()), "recanto")), 0)


class TestClassificarQuartos(unittest.TestCase):
    def test_sem_desconto_nao_desce_e_esgotada_segura(self):
        from faixas_de_preco import classificar_quartos
        from sazonalidade import carregar
        coleta = {"rooms": {
            "Q2": {"days": [{"date": "2026-10-27", "price": 1519, "user_price": 1519, "min_stay": 1, "multi_unit_occupancy": "0/2", "booking_status": ""}]},
            "Q7": {"days": [{"date": "2026-10-27", "price": 919, "user_price": -1, "min_stay": 1, "multi_unit_occupancy": "7/7", "booking_status": "Booked"}]}}}
        tab = {"semana-27/10": {"tipo": "semana", "noites": 2, "checkin": "2026-10-27", "completa": True, "nossos": {},
                                 "conjuntos": {"recanto": {"n": 50, "cortes": [330, 727, 1258, 1787], "mediana": 888}}}}
        linhas = classificar_quartos(coleta, tab, carregar(), CFG, date(2026, 10, 14), 21)
        por = {l["quarto"]: l for l in linhas}
        self.assertGreaterEqual(por["Q2"]["passo"], 0)   # sem desconto: nunca desce (2 unidades: usa a ocupação da pousada)
        self.assertEqual(por["Q2"]["faixa"], 2)          # 1519 × 0,61 = 927 → médio no conjunto do Recanto
        self.assertEqual(por["Q7"]["passo"], 0)          # esgotada
        self.assertTrue(por["Q7"]["acao"].startswith("esgotada"))

    def test_fator_de_vitrine_de_fim_de_semana_na_villa(self):
        from faixas_de_preco import classificar_quartos
        from sazonalidade import carregar
        coleta = {"rooms": {"VK7": {"days": [
            {"date": "2026-10-23", "price": 1101, "user_price": 1101, "min_stay": 1, "multi_unit_occupancy": "5/7", "booking_status": "Booked"},
            {"date": "2026-10-21", "price": 850, "user_price": 850, "min_stay": 1, "multi_unit_occupancy": "2/7", "booking_status": "Booked"}]}}}
        tab = {"x": {"tipo": "semana", "noites": 1, "checkin": "2026-10-21", "completa": True, "nossos": {},
                     "conjuntos": {"villa": {"n": 40, "cortes": [221, 305, 480, 744], "mediana": 400}}}}
        linhas = {l["data"]: l for l in classificar_quartos(coleta, tab, carregar(), CFG, date(2026, 10, 14), 21)}
        self.assertEqual(linhas["2026-10-23"]["vitrine"], round(1101 * 0.66))   # sexta: fator de fim de semana
        self.assertEqual(linhas["2026-10-21"]["vitrine"], round(850 * 0.53))    # quarta: fator de semana


class TestFaixasBordas(unittest.TestCase):
    def test_meta_no_arquivo_e_feriado_sem_busca(self):
        from faixas_de_preco import cortes_da_noite, classificar_quartos
        from sazonalidade import carregar
        tab = {"_meta": {"versao": "x", "conjuntos": {"recanto": "texto"}},
               "semana-20/10": {"tipo": "semana", "noites": 2, "checkin": "2026-10-20", "completa": True, "nossos": {},
                                "conjuntos": {"recanto": {"n": 50, "cortes": [330, 727, 1258, 1787], "mediana": 888}}},
               "fimdesemana-23/10": {"tipo": "fim de semana", "noites": 2, "checkin": "2026-10-23", "completa": True, "nossos": {},
                                     "conjuntos": {"recanto": {"n": 58, "cortes": [530, 719, 1165, 1679], "mediana": 826}}}}
        c, origem = cortes_da_noite(tab, date(2026, 10, 30), "recanto", "feriado")   # não quebra com _meta
        self.assertEqual((c, origem), ([530, 719, 1165, 1679], "tipo:fim de semana"))  # feriado sem busca própria usa fim de semana
        coleta = {"rooms": {"Q7": {"days": [{"date": "2026-10-30", "price": 2325, "user_price": 2325, "min_stay": 3, "multi_unit_occupancy": "0/7", "booking_status": ""}]}}}
        linhas = classificar_quartos(coleta, tab, carregar(), CFG, date(2026, 10, 14), 21)
        self.assertEqual(linhas[0]["passo"], 0)
        self.assertIn("feriado sem busca própria", linhas[0]["acao"])


class TestDiaIsolado(unittest.TestCase):
    def test_sabado_entre_esgotadas(self):
        from ler_recalculo import dia_isolado
        q = {"2026-10-16": {"mu_occupancy": "7/7"}, "2026-10-17": {"mu_occupancy": "6/7", "min_stay": "1"}, "2026-10-18": {"mu_occupancy": "7/7"}}
        self.assertTrue(dia_isolado(q, "2026-10-17"))
        q["2026-10-18"]["mu_occupancy"] = "5/7"
        self.assertFalse(dia_isolado(q, "2026-10-17"))


class TestSazonalidade(unittest.TestCase):
    def test_calendario_cobre_cada_noite_uma_vez(self):
        from sazonalidade import carregar, validar, periodo, datas_especiais
        cal = carregar()
        self.assertEqual(validar(cal), [])
        p = periodo(cal, date(2027, 7, 9))
        self.assertEqual((p["nivel"], p["faixa_alvo"], p["estadia_minima"]), ("muito alta", "muito alto", 3))
        # sexta e quarta do mesmo intervalo caem em períodos diferentes
        self.assertNotEqual(periodo(cal, date(2026, 11, 6))["nome"], periodo(cal, date(2026, 11, 4))["nome"])
        self.assertTrue(any("Finados" in x["nome"] for x in datas_especiais(cal, date(2026, 10, 31))))




class TestModoFaturamento(unittest.TestCase):
    def test_modo_sobrepoe_classe(self):
        import faixas_de_preco as fp
        q = {"pousada": "Villa", "demanda": "media"}
        self.assertEqual(fp.demanda_efetiva(q, {}), "media")
        self.assertEqual(fp.demanda_efetiva(q, {"modo": {"Villa": "volume"}}), "baixa")
        self.assertEqual(fp.demanda_efetiva(q, {"modo": {"Villa": "preco"}}), "alta")
        self.assertEqual(fp.demanda_efetiva(q, {"modo": {"Recanto": "preco"}}), "media")
        self.assertEqual(fp.demanda_efetiva({"pousada": "Recanto", "demanda": "alta"}, {"modo": {"Recanto": "volume"}}), "baixa")


class TestPisosPercentual(unittest.TestCase):
    """Conversão das regras antigas (piso/teto em reais) para variação % sobre a base (dono, 14/10)."""

    def setUp(self):
        # 11/12: o pisos_percentual.py lê o quartos.json; os casos usam as bases de 07/12 (config de teste fixa)
        ctx = config_de_teste.quartos_em_arquivo()
        ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
    ANTES = [
        {"date": "2026-10-21", "price": "-24", "price_type": "percent", "min_price": 765, "min_price_type": "fixed",
         "currency": "BRL", "max_price": 765, "max_price_type": "fixed", "reason": "teto"},
        {"date": "2026-10-30", "price": "20", "price_type": "percent", "min_stay": 3, "min_price": 2060,
         "min_price_type": "fixed", "currency": "BRL", "reason": "feriado"},
        {"date": "2026-11-06", "min_price": 1000, "min_price_type": "fixed", "currency": "BRL", "reason": "padrao"},
        {"date": "2026-12-29", "min_stay": 3, "reason": "so estadia"},
        {"date": "2026-10-18", "price": "-24", "price_type": "percent", "min_price": -39, "min_price_type": "percent_base"},
    ]

    def _arquivos(self, depois):
        import json
        import tempfile, json
        d = tempfile.mkdtemp()
        a, b = os.path.join(d, "antes.json"), os.path.join(d, "depois.json")
        with open(a, "w") as f:
            json.dump({"success": True, "data": {"overrides": self.ANTES}}, f)
        with open(b, "w") as f:
            json.dump(depois, f)
        return a, b, os.path.join(d, "payload.json")

    def test_gerar_converte_so_os_fixos(self):
        import json
        import pisos_percentual as pp
        a, _, saida = self._arquivos([])
        self.assertEqual(pp.main(["gerar", a, "VK2", "--saida", saida, "--lote", "2"]), 0)
        p = json.load(open(saida))
        self.assertEqual(p["listing_id"], "350364___722815")
        lotes = p["lotes"]
        self.assertEqual([len(l) for l in lotes], [2, 1])
        o = {x["date"]: x for l in lotes for x in l}
        self.assertEqual(set(o), {"2026-10-21", "2026-10-30", "2026-11-06"})
        self.assertEqual(o["2026-10-21"], {"date": "2026-10-21", "min_price": "-39", "min_price_type": "percent_base",
                                           "currency": "BRL", "max_price": "-39", "max_price_type": "percent_base"})
        self.assertEqual(o["2026-10-30"]["min_price"], "63")     # 2060/1270 = +62,2% -> +63% = R$ 2.070
        self.assertEqual(o["2026-11-06"]["min_price"], "-21")    # 1000/1270 = -21,3% -> -21% = R$ 1.003
        for x in o.values():  # só piso/teto: a gravação junta campos e preço, estadia e motivo ficam
            self.assertFalse({"price", "min_stay", "reason"} & set(x))

    def test_conferir_aceita_a_conversao_certa_e_barra_a_errada(self):
        import copy
        import pisos_percentual as pp
        certo = [
            {"date": "2026-10-21", "price": "-24", "price_type": "percent", "min_price": -39,
             "min_price_type": "percent_base", "max_price": -39, "max_price_type": "percent_base", "reason": "teto"},
            {"date": "2026-10-30", "price": "20", "price_type": "percent", "min_stay": 3, "min_price": 63,
             "min_price_type": "percent_base", "reason": "feriado"},
            {"date": "2026-11-06", "min_price": -21, "min_price_type": "percent_base", "reason": "padrao"},
            {"date": "2026-12-29", "min_stay": 3, "reason": "so estadia"},
            {"date": "2026-10-18", "price": "-24", "price_type": "percent", "min_price": -39, "min_price_type": "percent_base"},
        ]
        a, b, _ = self._arquivos(certo)
        self.assertEqual(pp.main(["conferir", a, b, "VK2"]), 0)
        ruim = copy.deepcopy(certo)
        ruim[0]["max_price"] = -45                 # teto abaixo do piso
        ruim[1]["min_price"] = 62                  # piso efetivo abaixo do antigo
        ruim[2]["price"] = "-10"                   # campo que mudou sem ser conversão
        ruim[3].update(min_price=700, min_price_type="fixed")  # fixed que sobrou
        del ruim[4]                                # regra que sumiu
        a, b, _ = self._arquivos(ruim)
        self.assertEqual(pp.main(["conferir", a, b, "VK2"]), 1)

    def test_conferir_piso_zero_por_cento_com_teto_levantado(self):
        # Balcony 16/10 (14/10): piso e teto R$ 1.264 na base 1.270 viram 0% e 0% (R$ 1.270). O teto sobe R$ 6
        # porque nunca fica abaixo do piso; o 0 não pode ser lido como "sem piso".
        import json
        import tempfile, json
        import pisos_percentual as pp
        d = tempfile.mkdtemp()
        a, b = os.path.join(d, "a.json"), os.path.join(d, "b.json")
        json.dump([{"date": "2026-10-16", "min_price": 1264, "min_price_type": "fixed", "max_price": 1264,
                    "max_price_type": "fixed"}], open(a, "w"))
        json.dump([{"date": "2026-10-16", "min_price": 0, "min_price_type": "percent_base", "max_price": 0,
                    "max_price_type": "percent_base"}], open(b, "w"))
        self.assertEqual(pp.main(["conferir", a, b, "Balcony"]), 0)


class TestBeds24(unittest.TestCase):
    """Contagem do beds24.py: checkout exclusivo, status separados, receita por itens de fatura."""

    def test_janelas(self):
        import beds24
        lista = [{"propertyId": 350362, "status": "confirmed", "arrival": "2026-10-19", "departure": "2026-10-21", "price": 1000},
                 {"propertyId": 350362, "status": "new", "arrival": "2026-10-20", "departure": "2026-10-21", "price": 600},
                 {"propertyId": 350364, "status": "inquiry", "arrival": "2026-10-19", "departure": "2026-10-20", "price": 500},
                 {"propertyId": 350364, "status": "confirmed", "arrival": "2026-10-19", "departure": "2026-10-20", "price": 0,
                  "invoiceItems": [{"type": "charge", "amount": 450, "qty": 1}, {"type": "payment", "amount": 450}]}]
        rec, villa = beds24.janelas(lista, date(2026, 10, 19), dias=(7,))
        self.assertEqual((rec["un_confirmadas"], rec["un_novas"], rec["un_ocupadas"], rec["capacidade"]), (2, 1, 3, 112))
        self.assertEqual(rec["receita"], 1600.0)
        self.assertEqual((villa["un_ocupadas"], villa["receita"], villa["outros_status"]), (1, 450.0, {"inquiry": 1}))

    def test_sem_credencial(self):
        import beds24
        antes = {k: os.environ.pop(k, None) for k in ("BEDS24_TOKEN", "BEDS24_REFRESH_TOKEN", "BEDS24_REFRESH_TOKEN_FILE")}
        os.environ["BEDS24_REFRESH_TOKEN_FILE"] = "/nao/existe"
        os.environ["BEDS24_SEM_SEGREDO_DE_REDE"] = "1"
        arq_leitura, beds24.ARQ_LEITURA = beds24.ARQ_LEITURA, "/nao/existe/token_leitura"  # sessão pode ter o token (01/11)
        try:
            self.assertEqual(beds24.main(["teste"]), 2)
            os.environ.pop("BEDS24_SEM_SEGREDO_DE_REDE")
            self.assertIsNone(beds24.token_de_acesso())  # modo segredo de rede: o proxy põe o token
        finally:
            beds24.ARQ_LEITURA = arq_leitura
            os.environ.pop("BEDS24_SEM_SEGREDO_DE_REDE", None)
            os.environ.pop("BEDS24_REFRESH_TOKEN_FILE", None)
            for k, v in antes.items():
                if v is not None:
                    os.environ[k] = v


class TestBeds24Extra(unittest.TestCase):
    def setUp(self):
        self.lista = [{"propertyId": 350362, "roomId": 722805, "status": "confirmed", "arrival": "2026-10-30",
                       "departure": "2026-11-02", "price": 3000, "channel": "booking"},
                      {"propertyId": 350364, "roomId": 722815, "status": "new", "arrival": "2026-10-31",
                       "departure": "2026-11-01", "price": 900, "channel": "airbnb"},
                      {"propertyId": 350364, "roomId": 722813, "status": "inquiry", "arrival": "2026-10-31",
                       "departure": "2026-11-01", "price": 900}]

    def test_livro_por_mes(self):
        import beds24
        res = beds24.livro(self.lista, date(2026, 10, 1), date(2026, 12, 1))
        por = {(r["mes"], r["pousada"]): r for r in res}
        self.assertEqual(por[("2026-10", "Recanto")]["receita"], 2000.0)
        self.assertEqual(por[("2026-11", "Recanto")]["unidades_noite"], 1)
        self.assertEqual(por[("2026-10", "Villa")]["receita_confirmadas"], 0.0)
        self.assertEqual(por[("2026-10", "Villa")]["por_canal"], {"airbnb": 900.0})

    def test_comparar(self):
        import beds24
        coleta = {"rooms": {"Q7": {"days": [{"date": "2026-10-30", "multi_unit_occupancy": "1/7"},
                                             {"date": "2026-10-31", "multi_unit_occupancy": "3/7"}]},
                            "VK7": {"days": [{"date": "2026-10-31", "multi_unit_occupancy": "0/7"}]}}}
        dif = beds24.comparar(self.lista, coleta, date(2026, 10, 30), date(2026, 11, 2))
        self.assertEqual(dif, [{"quarto": "Q7", "data": "2026-10-31", "pricelabs": 3, "beds24": 1, "diferenca": 2}])


class TestConcorrenciaHidroVista(unittest.TestCase):
    def test_corta_sem_q2_e_respeita_bloqueio(self):
        import concorrencia_hidro_vista as c
        dia = lambda d, p, mu: {"date": d, "price": p, "min_stay": 2, "multi_unit_occupancy": mu, "booking_status": ""}
        coleta = {"rooms": {
            "Q7": {"days": [dia("2026-12-04", 2000, "0/7")]},
            "Q2": {"days": [dia("2026-12-04", 3000, "0/2")]},
            "VK7": {"days": [dia("2026-12-04", 2100, "7/7")]},   # fechado no calendário
            "VK2": {"days": [dia("2026-12-04", 1860, "0/2")], "overrides": [{"date": "2026-12-04", "min_price": 43}]},
            "Balcony": {"days": [dia("2026-12-04", 1640, "0/6")]}}}
        comp = {"periodos": [{"rotulo": "t", "datas": ["2026-12-04"], "mediana_a": 600, "recanto": 1100}]}
        # sem a ordem do plano do dono de 09/11 (com ela, sexta 04/12 é noite do plano e o script não gera item)
        itens, _ = c.montar(CFG, comp, coleta, date(2026, 10, 19), {("VK7", "2026-12-04"): 1}, ordens={})
        por = {i["quarto"]: i for i in itens}
        self.assertNotIn("Q2", por)                      # sem desconto
        self.assertNotIn("VK7", por)                     # bloqueado: não está à venda
        self.assertEqual(por["Q7"]["max_price"], 1700)   # -15% no máximo
        self.assertIn("min_price", por["VK2"])           # piso de 43% vigente baixa junto com o teto
        self.assertLess(por["VK2"]["min_price"], por["VK2"]["max_price"])
        self.assertLessEqual(por["Balcony"]["max_price"], round(por["VK2"]["max_price"] * 0.9))


class TestMercadoDiario(unittest.TestCase):
    def test_estadias_do_dia(self):
        import mercado_diario as m
        e = m.estadias(date(2026, 10, 20), CFG)
        datas = [(a.isoformat(), b.isoformat()) for a, b, _ in e]
        self.assertIn(("2026-10-23", "2026-10-25"), datas)          # próxima sexta a domingo
        self.assertIn(("2026-10-21", "2026-10-22"), datas)          # próxima quarta
        self.assertIn(("2026-10-30", "2026-11-02"), datas)          # Finados (feriado a até 60 dias)
        self.assertEqual(len([1 for _, _, t in e if t == "fim de semana"]), 3)


class TestDesempenhoMes(unittest.TestCase):
    def test_feitas_e_estadias(self):
        import datetime as dt
        import desempenho_mes as m
        b = lambda i, st, ch, chegada, saida, preco, feita, canc=None: {
            "id": i, "propertyId": 350362, "roomId": 722805, "status": st, "channel": ch, "referer": "x",
            "arrival": chegada, "departure": saida, "price": preco, "bookingTime": feita, "cancelTime": canc}
        L = [b(1, "confirmed", "booking", "2026-10-10", "2026-10-12", 1000, "2026-10-02T12:00:00Z"),
             b(2, "cancelled", "airbnb", "2026-10-25", "2026-10-26", 500, "2026-10-03T12:00:00Z", "2026-10-05T12:00:00Z"),
             b(3, "confirmed", "booking", "2026-10-30", "2026-11-01", 2000, "2026-09-20T12:00:00Z")]
        r = m.calcular(L, "2026-10", dt.datetime(2026, 10, 21, 14, tzinfo=dt.timezone.utc))
        g = r["feitas"]["Recanto"]["geral"]
        self.assertEqual((g["reservas"], g["canceladas"], g["ativas"], g["diarias"], g["adr"]), (2, 1, 1, 2, 500))
        e = r["estadias"]["Recanto"]
        self.assertEqual(e["realizado"]["receita"], 1000)          # 10 e 11/10, antes de hoje
        self.assertEqual(e["vendido_ate_o_fim"]["receita"], 2000)  # 30 e 31/10, reserva feita em setembro
        self.assertEqual(r["cancelamentos_no_mes"]["Recanto"]["quantidade"], 1)


class TestPainelSemanal(unittest.TestCase):
    def test_semanas_e_estadias(self):
        import datetime as dt
        import painel_semanal as ps
        b = lambda i, st, chegada, saida, preco, feita: {"id": i, "propertyId": 350364, "roomId": 722813, "status": st,
                                                          "channel": "booking", "arrival": chegada, "departure": saida,
                                                          "price": preco, "bookingTime": feita}
        L = [b(1, "confirmed", "2026-10-20", "2026-10-22", 1200, "2026-10-13T15:00:00Z"),
             b(2, "confirmed", "2026-10-24", "2026-10-25", 900, "2026-10-20T15:00:00Z")]
        r = ps.montar(L, dt.datetime(2026, 10, 21, 14, tzinfo=dt.timezone.utc))
        s = {(x["semana"], x["pousada"]): x for x in r["semanas"]}
        self.assertTrue(s[("2026-10-12", "Villa")]["completa"])
        self.assertEqual(s[("2026-10-12", "Villa")]["receita"], 1200)
        self.assertFalse(s[("2026-10-19", "Villa")]["completa"])
        e = {(x["semana"], x["pousada"]): x for x in r["estadias"]}
        self.assertEqual(e[("2026-10-19", "Villa")]["diarias"], 3)   # 20, 21 e 24/10
        self.assertEqual(e[("2026-10-19", "Villa")]["momento"], "atual")


class TestCalendario12m(unittest.TestCase):
    def test_exigencias_e_comparacao(self):
        import datetime as dt
        import calendario_12m as c12
        # sábado comum de maio/27 na Queen 7: piso de fim de semana (850 ÷ 0,425 = 2.000) e 2 noites
        ex = c12.exigencias(CFG, CFG["por_curto"]["Q7"], dt.date(2027, 5, 1))
        self.assertEqual(ex["min_stay"], 2)
        fat = CFG["parametros"]["fator_vitrine_fds"]["Recanto"]
        self.assertEqual(ex["piso"], round(max(CFG["por_curto"]["Q7"]["min"], CFG["limites_seguranca"]["piso_vitrine_fds_suites"] / fat)))
        # Balcony fora de feriado: sem piso de vitrine
        self.assertIsNone(c12.exigencias(CFG, CFG["por_curto"]["Balcony"], dt.date(2027, 5, 4))["piso"])
        cal = {"2027-05-01": {"min_price": "900", "min_stay": "1", "price": "2179", "check_in": "-1", "check_out": "-1"},
               "2027-05-04": {"min_price": "1300", "min_stay": "1", "price": "1400", "check_in": "-1", "check_out": "-1"}}
        dif = c12.comparar(CFG, "Q7", cal, dt.date(2027, 5, 1), dt.date(2027, 5, 4))
        datas = {x["data"]: x for x in dif}
        self.assertIn("2027-05-01", datas)                         # piso e estadia abaixo da regra
        self.assertEqual(datas["2027-05-01"]["item"]["min_stay"], 2)
        self.assertNotIn("2027-05-04", datas)                      # terça com piso acima de 1.220: nada a fazer
        self.assertIn("sem dado de preço no recálculo", datas["2027-05-02"]["falta"])

    def test_validador_chegada_saida(self):
        from datetime import date
        v = Validador(CFG, date(2026, 10, 21))
        v.validar([{"tipo": "data", "quarto": "Double", "data": "2027-05-04", "check_in": "1011111", "motivo": "teste"}])
        self.assertTrue(any("não é sábado" in e for e in v.erros))
        # dono 02/11: sábado fechado para entrada e saída, sempre; abrir qualquer um dos dois no sábado é erro
        for campo, s in (("check_in", "1111111"), ("check_out", "1111111")):
            v = Validador(CFG, date(2026, 10, 21))
            v.validar([{"tipo": "data", "quarto": "Double", "data": "2027-05-01", campo: s, "min_stay": 2, "motivo": "teste"}])
            self.assertTrue(any("abre o sábado" in e for e in v.erros), campo)
        v = Validador(CFG, date(2026, 10, 21))
        v.validar([{"tipo": "data", "quarto": "Double", "data": "2027-05-01", "check_in": "1111101", "check_out": "1111100",
                    "min_stay": 2, "motivo": "teste"}])
        self.assertFalse(any("sábado" in e or "check_" in e for e in v.erros))

    def test_beds24_sabados_fechados_365(self):
        """Dono 02/11: todo sábado noCheckInOrCheckOut, sempre (inclusive feriado); o que estiver diferente vira item do
        lote; outras noites com restrição (Afrodite às sextas) vão ao relatório, sem item."""
        import datetime as dt
        import calendario_12m as c12
        inv = {"Afrodite": {"2027-01-08": {"numAvail": 1, "minStay": 2, "override": "noCheckInOrCheckOut"},
                            "2027-01-09": {"numAvail": 1, "minStay": 2, "override": "noCheckInOrCheckOut"},
                            "2027-01-02": {"numAvail": 1, "minStay": 3, "override": "none"}},
               "Double": {"2027-01-09": {"numAvail": 6, "minStay": 2, "override": "noCheckIn"},
                          "2027-01-16": {"numAvail": 6, "minStay": 1, "override": "none"},
                          "2026-12-26": {"numAvail": 5, "minStay": 2, "override": "none"}},
               "VK7": {"2026-11-14": {"numAvail": 7, "minStay": 2, "override": "noCheckOut"}}}
        cl = {x["quarto"]: x for x in c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 1), dt.date(2027, 10, 31))}
        # 26/12 segue sábado de festa aberto (dono 02/11); 02/01 fechou de novo pelo pacote do Ano Novo (dono 03/11)
        # sexta 08/01 da Afrodite com a chegada e a saída fechadas: desde 05/11 (dono: "pode abrir Afrodite, saída de
        # sexta") a auditoria devolve a sexta sem override (entrada e saída abertas)
        self.assertEqual([(s["data"], s["troca"]) for s in cl["Afrodite"]["sabados_fora_da_regra"]],
                         [("2027-01-02", "noCheckInOrCheckOut"), ("2027-01-08", "none")])
        self.assertEqual(cl["Afrodite"]["outras_noites_bloqueadas"], [])
        self.assertEqual(sorted(s["data"] for s in cl["Double"]["sabados_fora_da_regra"]), ["2027-01-09", "2027-01-16"])
        self.assertEqual(cl["Double"]["sabados_estadia_abaixo"], ["2027-01-16"])
        self.assertEqual([s["troca"] for s in cl["VK7"]["sabados_fora_da_regra"]], ["noCheckInOrCheckOut"])
        lote = c12.plano_beds24_sabados(list(cl.values()), "teste")
        self.assertTrue(all(i.get("override") == "noCheckInOrCheckOut" for i in lote
                            if i["quarto"] != "Afrodite" and "max_stay" not in i))
        # 5 de chegada/saída + a estadia máxima 4 do pacote do Ano Novo na Afrodite em 02/01 (dono 03/11)
        self.assertEqual(len(lote), 6)
        self.assertEqual([(i["de"], i["max_stay"]) for i in lote if "max_stay" in i], [("2027-01-02", 4)])
        self.assertFalse(any("min_stay" in i or "num_avail" in i for i in lote))   # só a restrição; nada de preço

    def test_pacotes_festas_beds24(self):
        """Dono 03/11: Natal só 23→25 e Ano Novo só 30→01 ou 30→03. A auditoria do Beds24 leva cada quarto à chegada/saída
        por data (acima da sexta da Afrodite e do sábado) e à estadia mínima/máxima por data (stayThrough); o lote leva
        min_stay também ao PriceLabs e max_stay só ao Beds24; 24/12 fechado não vai a 'outras noites'. Dono 30/11 (decisões
        1 e 2, 'Aplique tudo'): 24/12 com entrada aberta e saída fechada (noCheckOut), máxima 3 em 23, 24 e 29/12."""
        import datetime as dt
        import calendario_12m as c12
        f = "noCheckInOrCheckOut"
        inv = {"Afrodite": {"2026-12-25": {"numAvail": 1, "minStay": 2, "override": "noCheckOut"},   # sexta: saída abre
                            "2027-01-01": {"numAvail": 1, "minStay": 3, "override": "noCheckOut"}},  # sexta: só chegada fechada
               "Double": {"2026-12-23": {"numAvail": 6, "minStay": 1, "override": "none"},
                          "2026-12-24": {"numAvail": 5, "minStay": 2, "override": "none"},
                          "2026-12-26": {"numAvail": 5, "minStay": 2, "override": "none"},              # festa (02/11) segue aberta
                          "2026-12-29": {"numAvail": 6, "minStay": 3, "maxStay": 365, "override": "none"},
                          "2026-12-31": {"numAvail": 3, "minStay": 3, "maxStay": 4, "override": "none"},
                          "2027-01-02": {"numAvail": 4, "minStay": 3, "maxStay": 4, "override": "none"}}}
        cl = {x["quarto"]: x for x in c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 3), dt.date(2027, 1, 31))}
        self.assertEqual([(s["data"], s["troca"]) for s in cl["Afrodite"]["sabados_fora_da_regra"]],
                         [("2026-12-25", "none"), ("2027-01-01", "noCheckIn")])
        self.assertTrue(all(s.get("pricelabs_tambem") for s in cl["Afrodite"]["sabados_fora_da_regra"]))
        self.assertEqual([(s["data"], s["troca"]) for s in cl["Double"]["sabados_fora_da_regra"]],
                         [("2026-12-24", "noCheckOut"), ("2026-12-31", f), ("2027-01-02", f)])
        self.assertEqual(cl["Double"]["outras_noites_bloqueadas"], [])
        est = {s["data"]: s for s in cl["Double"]["estadia_por_data"]}
        self.assertEqual((est["2026-12-23"]["min_alvo"], est["2026-12-23"]["max_alvo"]), (2, 3))
        self.assertEqual((est["2026-12-29"]["min_alvo"], est["2026-12-29"]["max_alvo"]), (1, 3))
        self.assertEqual(est["2026-12-31"]["min_alvo"], 2)            # 3 barrava o 30→01 (stayThrough)
        self.assertNotIn("max_alvo", est["2026-12-31"])                # já 4
        self.assertNotIn("2027-01-02", est)                            # mínima 3 e máxima 4: certo
        lote = c12.plano_beds24_sabados(list(cl.values()), "teste")
        l29 = [i for i in lote if i["quarto"] == "Double" and i["de"] == "2026-12-29"][0]
        self.assertEqual((l29["min_stay"], l29["max_stay"], l29.get("pricelabs_tambem")), (1, 3, True))
        self.assertFalse(any(k.startswith("price") and k != "pricelabs_tambem" for i in lote for k in i))

    def test_beds24_estadia_maxima_no_corpo(self):
        """Dono 03/11: o beds24.py grava maxStay (1 a 30) e recusa mínima acima da máxima (a noite ficaria sem venda)."""
        import beds24
        c = beds24.corpo_edicao("VK7", "2026-12-29", "2026-12-29", min_stay=1, max_stay=2)
        self.assertEqual(c[0]["calendar"][0], {"from": "2026-12-29", "to": "2026-12-29", "minStay": 1, "maxStay": 2})
        with self.assertRaises(beds24.ErroBeds24):
            beds24.corpo_edicao("VK7", "2026-12-29", "2026-12-29", min_stay=3, max_stay=2)
        with self.assertRaises(beds24.ErroBeds24):
            beds24.corpo_edicao("VK7", "2026-12-29", "2026-12-29", max_stay=0)

    def test_validador_pacotes_festas_pricelabs(self):
        """Dono 03/11: fechar a chegada/saída de 24/12 e 31/12 (quinta) e a chegada de 01/01 na Afrodite passa com a ordem
        do dono; estadia 1 em 29/12 passa (véspera fora do pacote) e estadia 1 em 30/12 não (Réveillon, 2 noites)."""
        v = Validador(CFG, date(2026, 11, 3))
        v.validar([{"tipo": "data", "quarto": "Afrodite", "data": "2026-12-24", "check_in_check_out_enabled": "1",
                    "check_in": "1110111", "check_out": "1110111", "min_stay": 2, "excecao": "dono",
                    "ordem_id": "dono-2026-11-03-festas-pacotes", "motivo": "teste"},
                   {"tipo": "data", "quarto": "Afrodite", "data": "2027-01-01", "check_in_check_out_enabled": "1",
                    "check_in": "1111011", "check_out": "1111111", "excecao": "dono",
                    "ordem_id": "dono-2026-11-03-festas-pacotes", "motivo": "teste"},
                   {"tipo": "data", "quarto": "Q7", "data": "2026-12-29", "min_stay": 1, "motivo": "teste"}])
        self.assertEqual([e for e in v.erros if "check_" in e or "estadia" in e], [])
        v = Validador(CFG, date(2026, 11, 3))
        v.validar([{"tipo": "data", "quarto": "Q7", "data": "2026-12-30", "min_stay": 1, "motivo": "teste"}])
        self.assertTrue(v.erros)

    def test_beds24_sabado_orfao_e_festas(self):
        """Dono 02/11 ("Pode fazer"): sábado esgotado com sexta livre abre só a saída do sábado naquele quarto; sexta
        esgotada com sábado livre abre só a entrada; a noite órfã com estadia acima de 1 sai em orfas_estadia (fora de
        feriado); com o lado esgotado reaberto, o sábado volta a fechar; 26/12 e 02/01 ficam abertos."""
        import datetime as dt
        import calendario_12m as c12
        f = "noCheckInOrCheckOut"
        inv = {"Q7": {"2026-11-06": {"numAvail": 1, "minStay": 1, "override": "none"},
                      "2026-11-07": {"numAvail": 0, "minStay": 2, "override": f}},
               "Q2": {"2026-11-06": {"numAvail": 1, "minStay": 2, "override": "none"},
                      "2026-11-07": {"numAvail": 0, "minStay": 2, "override": f}},
               "Double": {"2026-11-13": {"numAvail": 0, "minStay": 1, "override": "none"},     # sexta esgotada
                          "2026-11-14": {"numAvail": 3, "minStay": 2, "override": f},
                          "2026-11-27": {"numAvail": 0, "minStay": 1, "override": "none"},
                          "2026-11-28": {"numAvail": 2, "minStay": 1, "override": "noCheckOut"},  # já aberto, estadia 1 ok
                          "2026-12-04": {"numAvail": 2, "minStay": 1, "override": "none"},
                          "2026-12-05": {"numAvail": 1, "minStay": 2, "override": "noCheckIn"},   # reabriu: volta a fechar
                          "2026-12-25": {"numAvail": 5, "minStay": 2, "override": "none"},
                          "2026-12-26": {"numAvail": 5, "minStay": 2, "override": f}},           # festa: abre
               "VK7": {"2026-11-20": {"numAvail": 2, "minStay": 2, "override": "none"},        # sexta de feriado
                       "2026-11-21": {"numAvail": 0, "minStay": 2, "override": f},
                       "2027-01-08": {"numAvail": 0, "minStay": 2, "override": "none"},
                       "2027-01-09": {"numAvail": 0, "minStay": 2, "override": f}}}             # os dois esgotados: fecha
        cl = {x["quarto"]: x for x in c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 2), dt.date(2027, 10, 31))}
        self.assertEqual([(s["data"], s["troca"]) for s in cl["Q7"]["sabados_fora_da_regra"]], [("2026-11-07", "noCheckIn")])
        self.assertIn("sábado esgotado", cl["Q7"]["sabados_fora_da_regra"][0]["motivo"])
        self.assertEqual(cl["Q7"]["orfas_estadia"], [])
        self.assertEqual(cl["Q7"]["estadia_dia_chegada"], [])          # sexta órfã já com 1
        # dono 04/11 ("libera órfã"): a sexta livre com o sábado esgotado é a noite órfã geral (noite seguinte esgotada)
        self.assertEqual(cl["Q2"]["orfas_estadia"], [])
        self.assertEqual(cl["Q2"]["estadia_dia_chegada"], [{"data": "2026-11-06", "min_stay": 2, "alvo": 1, "orfa": "seguinte"}])
        self.assertEqual([(s["data"], s["troca"]) for s in cl["Double"]["sabados_fora_da_regra"]],
                         [("2026-11-14", "noCheckOut"), ("2026-12-05", f), ("2026-12-26", "none")])
        self.assertEqual(cl["Double"]["orfas_estadia"], [{"data": "2026-11-14", "min_stay": 2, "alvo": 1, "lado": "sábado"}])
        self.assertEqual(cl["Double"]["sabados_estadia_abaixo"], [])   # sábado órfão com estadia 1 não é falta
        # dono 04/11: as sextas com estadia 1 sem o sábado esgotado voltam a 2 (esgotadas também: vale no cancelamento);
        # o sábado órfão fica fora do lote de estadia (regra de 02/11, em orfas_estadia); a sexta de Natal é feriado
        self.assertEqual([(s["data"], s["alvo"], s.get("orfa")) for s in cl["Double"]["estadia_dia_chegada"]],
                         [("2026-11-13", 2, None), ("2026-11-27", 2, None), ("2026-12-04", 2, None)])
        # sexta de feriado (Consciência Negra): a saída do sábado abre e, desde 05/11 (dono: "As noites órfãs do feriado,
        # a gente pode abrir"), a sexta livre com o sábado esgotado é noite órfã também no feriado: 1
        self.assertEqual([(s["data"], s["troca"]) for s in cl["VK7"]["sabados_fora_da_regra"]], [("2026-11-21", "noCheckIn")])
        self.assertEqual(cl["VK7"]["orfas_estadia"], [])
        self.assertEqual(cl["VK7"]["estadia_dia_chegada"], [{"data": "2026-11-20", "min_stay": 2, "alvo": 1,
                                                             "orfa": "seguinte", "feriado": "Consciência Negra"}])
        lote = c12.plano_beds24_sabados(list(cl.values()), "teste")
        self.assertEqual(sorted((i["quarto"], i["de"], i["override"]) for i in lote if "override" in i),
                         [("Double", "2026-11-14", "noCheckOut"), ("Double", "2026-12-05", f), ("Double", "2026-12-26", "none"),
                          ("Q2", "2026-11-07", "noCheckIn"), ("Q7", "2026-11-07", "noCheckIn"), ("VK7", "2026-11-21", "noCheckIn")])
        est = sorted((i["quarto"], i["de"], i["min_stay"]) for i in lote if "min_stay" in i)
        self.assertEqual(est, [("Double", "2026-11-13", 2), ("Double", "2026-11-27", 2), ("Double", "2026-12-04", 2),
                               ("Q2", "2026-11-06", 1), ("VK7", "2026-11-20", 1)])
        vk7 = next(i for i in lote if i["quarto"] == "VK7" and "min_stay" in i)
        self.assertIn("em feriado (Consciência Negra), dono 05/11", vk7["motivo"])
        self.assertTrue(all(i.get("pricelabs_tambem") and "override" not in i for i in lote if "min_stay" in i))

    def test_revisao_0211_sabado_orfao_no_plano_12m_e_feriado(self):
        """Revisão de 02/11: (1) o plano de 12 meses aceita a estadia 1 do sábado órfão (sexta esgotada, sábado livre,
        fora de feriado) como informação, sem devolver a estadia 2; (2) sábado de FERIADO com estadia 1 era falta mesmo
        com a sexta esgotada; desde 05/11 (dono: "As noites órfãs do feriado, a gente pode abrir") o sábado órfão de
        feriado também é aceito, menos em pacote; (3) o lote leva `pricelabs_tambem` da Afrodite e o motivo do item."""
        import datetime as dt
        import calendario_12m as c12
        from ordens import carregar_ordens
        ordens = carregar_ordens()
        cal = {"2026-11-13": {"min_price": "3000", "min_stay": "1", "price": "3000", "mu_occupancy": "6/6"},
               "2026-11-14": {"min_price": "3000", "min_stay": "1", "price": "3000", "mu_occupancy": "4/6"},
               "2026-11-15": {"min_price": "1300", "min_stay": "1", "price": "1300", "mu_occupancy": "1/6"}}
        dif = {x["data"]: x for x in c12.comparar(CFG, "Double", cal, dt.date(2026, 11, 13), dt.date(2026, 11, 15), ordens)}
        self.assertEqual(dif["2026-11-14"]["falta"], [])
        self.assertIn("sábado órfão", dif["2026-11-14"]["info"][0])
        # sexta livre: a estadia 1 do sábado volta a ser falta (o sábado volta a fechar)
        cal["2026-11-13"]["mu_occupancy"] = "5/6"
        dif = {x["data"]: x for x in c12.comparar(CFG, "Double", cal, dt.date(2026, 11, 13), dt.date(2026, 11, 15), ordens)}
        self.assertEqual(dif["2026-11-14"]["item"]["min_stay"], 2)
        f = "noCheckInOrCheckOut"
        inv = {"VK7": {"2027-01-22": {"numAvail": 0, "minStay": 2, "override": "none"},
                       "2027-01-23": {"numAvail": 3, "minStay": 1, "override": f}},
               "Afrodite": {"2026-11-13": {"numAvail": 1, "minStay": 1, "override": "none"},
                            "2026-11-14": {"numAvail": 0, "minStay": 2, "override": f}}}
        cl = {x["quarto"]: x for x in c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 2), dt.date(2027, 10, 31))}
        self.assertEqual(cl["VK7"]["sabados_estadia_abaixo"], [])             # sábado órfão de feriado (dono 05/11)
        self.assertEqual(cl["VK7"]["orfas_estadia"], [])
        import copy
        cfg = copy.deepcopy(CFG)
        cfg["parametros"]["regra_h_beds24"]["orfas"]["em_feriado"] = False      # sem a decisão de 05/11: falta, como antes
        cl2 = {x["quarto"]: x for x in c12.classificar_beds24(cfg, inv, dt.date(2026, 11, 2), dt.date(2027, 10, 31))}
        self.assertEqual(cl2["VK7"]["sabados_estadia_abaixo"], ["2027-01-23"])
        lote = c12.plano_beds24_sabados(list(cl.values()), "base")
        afro = [i for i in lote if i["quarto"] == "Afrodite" and i["de"] == "2026-11-14"]
        self.assertEqual(len(afro), 1)
        self.assertTrue(afro[0].get("pricelabs_tambem"))
        self.assertIn("sábado esgotado", afro[0]["motivo"])

    def test_sexta_da_afrodite_com_saida_fechada(self):
        """02/11: a auditoria confere a sexta da Afrodite (dono 01/11: chegada liberada, saída fechada); o envio do
        PriceLabs tinha aberto as 52 sextas por um check_out 1111100 gravado por engano. Desde 05/11 (dono: "Isso, pode
        abrir Afrodite, saída de sexta") o alvo da sexta é sem override: o noCheckOut antigo volta a "none"."""
        import datetime as dt
        import calendario_12m as c12
        inv = {"Afrodite": {"2026-11-06": {"numAvail": 1, "minStay": 2, "override": "none"},
                            "2026-11-13": {"numAvail": 1, "minStay": 2, "override": "noCheckOut"}}}
        cl = c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 2), dt.date(2027, 10, 31))[0]
        self.assertEqual([(s["data"], s["troca"]) for s in cl["sabados_fora_da_regra"]], [("2026-11-13", "none")])
        self.assertEqual(cl["outras_noites_bloqueadas"], [])
        lote = c12.plano_beds24_sabados([cl], "base")
        self.assertTrue(lote[0]["pricelabs_tambem"])
        self.assertIn("dono 05/11", lote[0]["motivo"])
        # o check_out da sexta no PriceLabs fechava a sexta (5º caractere, segunda a domingo); a abertura mantém o resto
        from comum import abrir_dia
        self.assertEqual("1111011"[dt.date(2026, 11, 6).weekday()], "0")
        self.assertEqual(abrir_dia("1111011", dt.date(2026, 11, 6)), "1111111")
        self.assertEqual(abrir_dia("0111000", dt.date(2026, 11, 6)), "0111100")

    def test_revisao_0211_validador_ordens_do_sabado(self):
        """Revisão de 02/11: só ordem que libera abrir o sábado abre; ordem de acompanhamento e noite fora de `noites`
        não valem como exceção; a estadia 1 da ordem do órfão só na noite órfã, fora de feriado."""
        from datetime import date
        v = Validador(CFG, date(2026, 11, 2))
        v.validar([{"tipo": "data", "quarto": "Afrodite", "data": "2026-11-14", "check_in": "1111111", "check_out": "1111111",
                    "min_stay": 2, "motivo": "t", "excecao": "dono", "ordem_id": "dono-2026-11-02-nov-fds-regua-lista"}])
        self.assertTrue(any("não libera 'sabado_aberto'" in e for e in v.erros), v.erros)
        v = Validador(CFG, date(2026, 11, 2))
        v.validar([{"tipo": "data", "quarto": "VK7", "data": "2027-01-22", "min_stay": 1, "motivo": "t", "excecao": "dono",
                    "ordem_id": "dono-2026-11-02-aniv-sp-gatilho"}])
        self.assertTrue(any("sem ordem_id vigente" in e for e in v.erros), v.erros)
        v = Validador(CFG, date(2026, 11, 2))
        v.validar([{"tipo": "data", "quarto": "Q7", "data": "2026-11-20", "min_stay": 1, "motivo": "t", "excecao": "dono",
                    "ordem_id": "dono-2026-11-02-sabado-orfao", "orfa": "sexta"}])
        self.assertTrue(any("só na noite órfã" in e for e in v.erros), v.erros)
        # dono 04/11 (desde 05/11): a sexta órfã passou à noite órfã geral (orfa 'seguinte' com prova), não pela de 02/11
        v = Validador(CFG, date(2026, 11, 2))
        v.validar([{"tipo": "data", "quarto": "Q2", "data": "2026-11-06", "min_stay": 1, "motivo": "t", "excecao": "dono",
                    "ordem_id": "dono-2026-11-02-sabado-orfao", "orfa": "sexta"}])
        self.assertTrue(any("noite órfã geral" in e for e in v.erros), v.erros)
        v = Validador(CFG, date(2026, 11, 2))
        v.validar([{"tipo": "data", "quarto": "Q2", "data": "2026-11-06", "min_stay": 1, "motivo": "t", "orfa": "seguinte",
                    "orfa_prova": {"noite_vendidas": 1, "noite_total": 2, "seguinte_vendidas": 2, "seguinte_total": 2}}])
        self.assertEqual(v.erros, [])

    def test_validador_sabado_orfao(self):
        """A ordem do sábado órfão abre só o lado órfão e exige o campo 'orfa'."""
        from datetime import date
        base = {"tipo": "data", "quarto": "Afrodite", "data": "2026-11-14", "min_stay": 2, "motivo": "teste",
                "excecao": "dono", "ordem_id": "dono-2026-11-02-sabado-orfao"}
        v = Validador(CFG, date(2026, 11, 2))
        v.validar([dict(base, check_in="1111101", check_out="1111111", orfa="sexta")])
        self.assertFalse(any("sábado" in e for e in v.erros), v.erros)
        v = Validador(CFG, date(2026, 11, 2))
        v.validar([dict(base, check_in="1111111", check_out="1111111", orfa="sexta")])
        self.assertTrue(any("vai além" in e for e in v.erros))
        v = Validador(CFG, date(2026, 11, 2))
        v.validar([dict(base, check_in="1111101", check_out="1111111")])
        self.assertTrue(any("campo 'orfa'" in e for e in v.erros))
        # sábado de festa (ordem dono-2026-11-02-festas-sabado-aberto): entrada e saída abertas
        v = Validador(CFG, date(2026, 11, 2))
        v.validar([{"tipo": "data", "quarto": "Afrodite", "data": "2026-12-26", "check_in": "1111111", "check_out": "1111111",
                    "min_stay": 2, "motivo": "teste", "excecao": "dono", "ordem_id": "dono-2026-11-02-festas-sabado-aberto"}])
        self.assertFalse(any("sábado" in e or "ordem_id" in e for e in v.erros), v.erros)

    def test_beds24_semana_estadia_pelo_calendario(self):
        """Dono 01/11 ('Sim'): domingo a quinta fora de feriado seguem a estadia do calendário no Beds24; feriado, sexta
        e o pico de julho (calendário 2) ficam; Afrodite com sexta noCheckOut não é mais 'outra noite bloqueada' (desde
        05/11 volta a 'none': o dono abriu a saída de sexta dela)."""
        import datetime as dt
        import calendario_12m as c12
        inv = {"Q7": {"2026-12-01": {"numAvail": 7, "minStay": 2, "override": "none"},      # terça, calendário 1
                      "2026-12-04": {"numAvail": 7, "minStay": 2, "override": "none"},      # sexta: fica
                      "2026-11-19": {"numAvail": 7, "minStay": 2, "override": "none"},      # feriado: fica
                      "2027-07-13": {"numAvail": 7, "minStay": 2, "override": "none"}},     # pico de julho (2): fica
               "Afrodite": {"2026-12-04": {"numAvail": 1, "minStay": 2, "override": "noCheckOut"}}}
        inv["Q7"]["2026-11-03"] = {"numAvail": 7, "minStay": 2, "override": "none"}    # terça antes de 05/11
        cl = {x["quarto"]: x for x in c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 1), dt.date(2027, 10, 31))}
        # dono 04/11 (desde 05/11): a regra do dia de chegada substitui a "Regra A no Beds24" (semana_estadia_acima), que
        # segue só nas noites de antes; a terça desce a 1 pela regra nova, a sexta fica 2, o pico de julho fica 2
        self.assertEqual(cl["Q7"]["semana_estadia_acima"], [{"data": "2026-11-03", "min_stay": 2, "calendario": 1}])
        self.assertEqual(cl["Q7"]["estadia_dia_chegada"], [{"data": "2026-12-01", "min_stay": 2, "alvo": 1}])
        self.assertEqual(cl["Afrodite"]["outras_noites_bloqueadas"], [])
        self.assertEqual(cl["Afrodite"]["estadia_dia_chegada"], [])
        lote = c12.plano_beds24_sabados(list(cl.values()), "sáb", "semana")
        self.assertEqual(sorted((i["quarto"], i["de"], i["min_stay"]) for i in lote if "min_stay" in i),
                         [("Q7", "2026-11-03", 1), ("Q7", "2026-12-01", 1)])
        self.assertEqual([(i["quarto"], i["de"], i["override"]) for i in lote if "override" in i],
                         [("Afrodite", "2026-12-04", "none")])

    def test_calendario_ordem_do_dono_e_dia_orfao_viram_informacao(self):
        """01/11: piso abaixo do padrão pela ordem 'base do mercado' e o dia órfão (estadia 1 entre noites esgotadas)
        não são falta: saem como informação, sem item no plano."""
        import datetime as dt
        import calendario_12m as c12
        ordens = {"o1": {"id": "o1", "tipo": "alvo_por_data", "quartos": ["Q7"], "de": "2026-11-10",
                         "ate": "2026-11-12", "pisos_enviados": {"Q7": 560}}}
        cal = {"2026-11-10": {"min_price": "563", "min_stay": "1", "price": "563", "mu_occupancy": "1/7"},
               "2026-11-11": {"min_price": "540", "min_stay": "1", "price": "540", "mu_occupancy": "1/7"},
               "2026-11-12": {"min_price": "563", "min_stay": "1", "price": "563", "mu_occupancy": "1/7"}}
        dif = {x["data"]: x for x in c12.comparar(CFG, "Q7", cal, dt.date(2026, 11, 10), dt.date(2026, 11, 12), ordens)}
        self.assertEqual(dif["2026-11-10"]["falta"], [])
        self.assertIn("pela ordem o1", dif["2026-11-10"]["info"][0])
        self.assertTrue(dif["2026-11-11"]["falta"])                          # abaixo do piso da própria ordem: falta
        orfa = {"2026-11-18": {"min_price": "1228", "min_stay": "1", "price": "1228", "mu_occupancy": "6/6"},
                "2026-11-19": {"min_price": "2102", "min_stay": "1", "price": "2102", "mu_occupancy": "5/6"},
                "2026-11-20": {"min_price": "2161", "min_stay": "2", "price": "4156", "mu_occupancy": "6/6"}}
        dif = {x["data"]: x for x in c12.comparar(CFG, "Double", orfa, dt.date(2026, 11, 19), dt.date(2026, 11, 19), {})}
        self.assertEqual(dif["2026-11-19"]["falta"], [])
        self.assertIn("dia órfão", dif["2026-11-19"]["info"][0])
        self.assertNotIn("item", dif["2026-11-19"])


class TestEstadiaDiaDeChegada(unittest.TestCase):
    """Dono 04/11/2026 21:00 BRT: "Abriremos apenas para uma diária. A diária de domingo, a diária de terça e a diária
    de quinta. Todas as outras deverão ser com no mínimo 2 dias." / "Sim, mantém feriados e pacotes; libera órfã; começa
    amanhã". Requisitos da implementação (1 payload só de estadia, 2 descer e nunca mexer em sábado/feriado/pacote,
    3 lotes do Beds24 por pousada) e achados (a)-(g) da fase de entendimento."""

    H = date(2026, 11, 5)
    PROVA = {"noite_vendidas": 3, "noite_total": 7, "seguinte_vendidas": 7, "seguinte_total": 7}

    @staticmethod
    def noite(ms, mu, preco="1500", **kw):
        return dict({"min_price": preco, "min_stay": str(ms), "price": preco, "mu_occupancy": mu}, **kw)

    # ---------- (b) estadia exigida por dia, com feriado, pacote e temporada
    def test_b_exigida_por_dia_feriado_pacote_temporada(self):
        from validar_plano import estadia_exigida
        D = dt.date

        def ex(d):
            return estadia_exigida(CFG, d, periodo_feriado(CFG, d))
        # semana de 09 a 15/11/2026: seg 2, ter 1, qua 2, qui 1, sex 2, sáb 2, dom 1
        self.assertEqual([ex(D(2026, 11, 9) + dt.timedelta(days=i)) for i in range(7)], [2, 1, 2, 1, 2, 2, 1])
        self.assertEqual(ex(D(2026, 11, 5)), 1)                     # primeira noite da regra (quinta)
        self.assertIsNone(ex(D(2026, 11, 2)))                      # segunda antes de 05/11: regra antiga (nada)
        self.assertEqual(ex(D(2026, 11, 19)), 2)                    # quinta da Consciência Negra: feriado
        self.assertEqual(ex(D(2026, 12, 29)), 1)                    # terça 29/12: pacote do dono (03/11)
        self.assertEqual(ex(D(2026, 12, 30)), 2)                    # quarta 30/12: pacote
        self.assertEqual(ex(D(2026, 12, 28)), 2)                    # segunda entre Natal e Réveillon: dia de chegada
        self.assertEqual(ex(D(2027, 1, 3)), 1)                      # domingo 03/01 (saída do pacote): dia de chegada
        self.assertEqual(ex(D(2027, 2, 7)), 3)                      # domingo de Carnaval: 3 noites (feriado)
        self.assertEqual(ex(D(2027, 7, 13)), 2)                     # terça no pico de julho: temporada 2 vence o 1
        self.assertEqual(ex(D(2027, 7, 11)), 2)                     # domingo no pico de julho
        self.assertEqual(ex(D(2027, 7, 27)), 1)                     # terça depois do pico
        self.assertEqual(ex(D(2027, 9, 16)), 2)                     # quinta do congresso (CBQ): temporada 2

    def test_estadia_planejada_sobe_desce_e_fica(self):
        from validar_plano import estadia_planejada
        import copy
        D = dt.date

        def P(d, atual, livre=False, seg=False, cfg=CFG):
            return estadia_planejada(cfg, d, atual, livre, seg)
        self.assertEqual(P(D(2026, 11, 9), 1), (2, None))                  # segunda 1 -> 2
        self.assertEqual(P(D(2026, 11, 13), 1), (2, None))                 # sexta 1 -> 2
        self.assertEqual(P(D(2026, 11, 9), None), (2, None))               # sem estadia por data: 2
        self.assertEqual(P(D(2026, 11, 11), 3), (3, None))                 # quarta 3 fica ("no mínimo 2")
        self.assertEqual(P(D(2026, 11, 10), 3), (1, None))                 # terça 3 -> 1
        self.assertEqual(P(D(2026, 11, 15), 2), (1, None))                 # domingo 2 -> 1
        self.assertEqual(P(D(2026, 11, 9), 2, True, True), (1, "seguinte"))  # segunda órfã 2 -> 1
        self.assertEqual(P(D(2026, 11, 9), 1, True, True), (1, "seguinte"))  # segunda órfã já com 1: fica
        self.assertEqual(P(D(2026, 11, 9), 2, False, True), (2, None))     # segunda esgotada: não é órfã
        self.assertEqual(P(D(2027, 7, 11), 3), (3, None))                  # pico de julho: não desce
        self.assertEqual(P(D(2027, 7, 11), 1), (2, None))                  # e sobe a 2
        for d in (D(2026, 11, 14), D(2026, 12, 29), D(2026, 12, 30), D(2027, 1, 1), D(2027, 1, 3), D(2026, 11, 2)):
            # sábado, pacote (inclusive a saída 03/01) e antes de 05/11: nada decide, nem a órfã
            self.assertEqual(P(d, 3, True, True), (None, None), d)
            self.assertEqual(P(d, 1, True, True), (None, None), d)
        for d in (D(2026, 11, 19), D(2026, 11, 20), D(2027, 9, 6)):
            # feriado e véspera (dono 05/11: "As noites órfãs do feriado, a gente pode abrir"): a órfã desce a 1; fora
            # dela o feriado fica com a estadia própria (a volta da órfã reaberta é do plano completo)
            self.assertEqual(P(d, 3, True, True), (1, "seguinte"), d)
            self.assertEqual(P(d, 1, True, True), (1, "seguinte"), d)
            self.assertEqual(P(d, 3, True, False), (None, None), d)
            self.assertEqual(P(d, 1, True, False), (None, None), d)
        cfg = copy.deepcopy(CFG)
        cfg["parametros"]["estadia_por_dia_chegada"]["orfa_em_feriado"] = False        # sem a decisão de 05/11
        for d in (D(2026, 11, 19), D(2026, 11, 20)):
            self.assertEqual(P(d, 3, True, True, cfg), (None, None), d)
            self.assertEqual(P(d, 1, True, False, cfg), (None, None), d)
        cfg = copy.deepcopy(CFG)
        cfg["parametros"]["estadia_por_dia_chegada"]["orfa_noite_seguinte"] = False
        self.assertEqual(P(D(2026, 11, 9), 2, True, True, cfg), (2, None))
        cfg["parametros"]["estadia_por_dia_chegada"]["ativa"] = False
        self.assertEqual(P(D(2026, 11, 9), 1, cfg=cfg), (None, None))

    # ---------- validador
    def test_validador_dia_de_chegada(self):
        h = self.H
        self.assertTrue(any("exige estadia mínima 2" in e for e in erros([item(quarto="Q7", data="2026-11-09", min_stay=1)], hoje=h)))
        self.assertTrue(any("exige estadia mínima 2" in e for e in erros([item(quarto="Q7", data="2026-11-06", min_stay=1)], hoje=h)))
        self.assertTrue(any("abre 1 diária" in e for e in erros([item(quarto="Q7", data="2026-11-10", min_stay=2)], hoje=h)))
        self.assertEqual(erros([item(quarto="Q7", data="2026-11-10", min_stay=1)], hoje=h), [])
        self.assertEqual(erros([item(quarto="Q7", data="2026-11-11", min_stay=2)], hoje=h), [])
        self.assertEqual(erros([item(quarto="Q7", data="2026-11-11", min_stay=3)], hoje=h), [])     # "no mínimo 2"
        self.assertTrue(any("acima da do dia" in a for a in avisos([item(quarto="Q7", data="2026-11-11", min_stay=3)], hoje=h)))
        self.assertEqual(erros([item(quarto="Q7", data="2027-07-13", min_stay=2)], hoje=h), [])     # pico de julho
        self.assertTrue(erros([item(quarto="Q7", data="2027-07-13", min_stay=1)], hoje=h))
        self.assertEqual(erros([item(quarto="Q7", data="2026-11-19", min_stay=3)], hoje=h), [])     # feriado acima: fica
        # antes de 05/11 a segunda com 1 passava (Regra A antiga)
        self.assertEqual(erros([item(quarto="Q7", data="2026-11-02", min_stay=1)], hoje=date(2026, 11, 1)), [])
        # apagar numa segunda (ou sexta) avisa que a estadia some; numa terça (1) não
        self.assertTrue(any("remove a estadia mínima (2" in a for a in avisos(
            [{"tipo": "apagar", "quarto": "Q7", "data": "2026-11-09", "motivo": "t"}], hoje=h)))
        self.assertFalse(any("remove a estadia" in a for a in avisos(
            [{"tipo": "apagar", "quarto": "Q7", "data": "2026-11-10", "motivo": "t"}], hoje=h)))
        # item de preço numa segunda sem min_stay não avisa (mescla com a regra da data); no sábado avisa
        p = {"tipo": "data", "quarto": "Balcony", "data": "2026-11-09", "preco": 0, "price_type": "percent",
             "min_price": 800, "motivo": "t"}
        self.assertFalse(any("sem min_stay" in a for a in avisos([p], hoje=h)))
        self.assertTrue(any("sem min_stay" in a for a in avisos([dict(p, data="2026-11-14")], hoje=h)))

    def test_validador_noite_orfa(self):
        h = self.H
        orf = item(quarto="Q7", data="2026-11-09", min_stay=1, orfa="seguinte", orfa_prova=dict(self.PROVA))
        self.assertEqual(erros([orf], hoje=h), [])
        self.assertEqual(erros([dict(orf, data="2026-11-13")], hoje=h), [])                       # sexta órfã
        for ruim in (dict(self.PROVA, seguinte_vendidas=6), dict(self.PROVA, noite_vendidas=7), {}, None):
            self.assertTrue(any("sem prova" in e for e in erros([dict(orf, orfa_prova=ruim)], hoje=h)), ruim)
        # --precos com o calendário mais novo desmente (a seguinte reabriu, ou a noite esgotou) ou confirma
        self.assertTrue(any("desmente" in e for e in erros([orf], ocup("Q7", "2026-11-10", 5, 7), hoje=h)))
        p = ocup("Q7", "2026-11-10", 7, 7)
        self.assertEqual(erros([orf], p, hoje=h), [])
        p[("Q7", "2026-11-09")] = {"preco": None, "livres": 0, "vendidas": 7, "total": 7}
        self.assertTrue(any("desmente" in e for e in erros([orf], p, hoje=h)))
        # fora de pacote e sábado, e só com 1; em feriado e véspera desde 05/11 (dono: órfãs do feriado abertas)
        for d in ("2026-12-30", "2026-11-14"):
            self.assertTrue(any("noite órfã (dono 04/11) só" in e for e in erros([dict(orf, data=d)], hoje=h)), d)
        self.assertEqual(erros([dict(orf, data="2026-11-19")], hoje=h), [])
        import copy
        cfg = copy.deepcopy(CFG)
        cfg["parametros"]["estadia_por_dia_chegada"]["orfa_em_feriado"] = False        # sem a decisão de 05/11
        v = Validador(cfg, h, {}, ordens=ORDENS)
        v.validar([dict(orf, data="2026-11-19")])
        self.assertTrue(any("noite órfã (dono 04/11) só" in e for e in v.erros), v.erros)
        # última hora não libera: segunda de amanhã com 1 sem ser órfã é erro
        self.assertTrue(erros([item(quarto="Q7", data="2026-11-09", min_stay=1)], hoje=date(2026, 11, 8)))

    def test_f_excecao_do_dono_na_estadia_exige_ordem_que_libere(self):
        """Achado (f): a exceção 'dono' do feriado e do sábado aceitava qualquer ordem válida, até uma de preço (o pace
        carimba 'dono' com a ordem da Afrodite e herda a estadia da regra apagada)."""
        h = self.H
        preco = "dono-2026-10-22-afrodite-mais-cara"                    # ordem de preço (acima_15, fixo)
        e = erros([item(quarto="Afrodite", data="2026-11-19", min_stay=1, excecao="dono", ordem_id=preco)], hoje=h)
        self.assertTrue(any("não libera 'estadia'" in x for x in e), e)
        self.assertTrue(any("sábado com 1 noite" in x for x in erros(
            [item(quarto="Afrodite", data="2026-11-14", min_stay=1, excecao="dono", ordem_id=preco)], hoje=h)))
        # ordem que libera 'estadia', mas de 01/11 (antes da regra de 04/11): não passa por cima dela
        velha = "dono-2026-11-01-beds24-edicao"
        for d, ms in (("2026-11-19", 1), ("2026-11-09", 1), ("2026-11-10", 2), ("2026-11-14", 1)):
            self.assertTrue(erros([item(quarto="Q7", data=d, min_stay=ms, excecao="dono", ordem_id=velha)], hoje=h), d)
        # a própria ordem da regra não abre exceção contra ela
        self.assertTrue(erros([item(quarto="Q7", data="2026-11-10", min_stay=2, excecao="dono",
                                    ordem_id="dono-2026-11-04-estadia-dia-chegada")], hoje=h))
        # ordem do dono mais nova que libere 'estadia': passa (feriado, segunda, terça acima, sábado)
        for d, ms in (("2026-11-19", 1), ("2026-11-09", 1), ("2026-11-10", 2), ("2026-11-14", 1)):
            self.assertEqual(erros([item(quarto="Q7", data=d, min_stay=ms, excecao="dono",
                                         ordem_id="teste-dono-estadia-nova")], hoje=h), [], d)
        # antes da regra (noites até 04/11) basta a ordem liberar 'estadia'; a de preço não
        self.assertEqual(erros([item(quarto="Q7", data="2026-10-30", min_stay=2, excecao="dono",
                                     ordem_id="teste-dono-estadia")], hoje=date(2026, 10, 29)), [])
        self.assertTrue(erros([item(quarto="Afrodite", data="2026-10-30", min_stay=2, excecao="dono", ordem_id=preco)],
                              hoje=date(2026, 10, 29)))
        # sábado: a Regra H de última hora não libera mais; o sábado órfão (02/11) sim
        self.assertTrue(any("sábado com 1 noite" in x for x in erros(
            [item(quarto="Double", data="2026-11-14", min_stay=1, excecao="regra_h", ocupacao_sabado=20)],
            hoje=date(2026, 11, 11))))
        self.assertEqual(erros([item(quarto="Double", data="2026-11-14", min_stay=1, excecao="dono",
                                     ordem_id="dono-2026-11-02-sabado-orfao", orfa="sábado")], hoje=h), [])

    # ---------- requisito 1: payload só com date e min_stay
    def test_1_payload_so_estadia_sem_reason_na_data_com_regra(self):
        it_regra = {"tipo": "data", "quarto": "Q7", "data": "2026-11-09", "min_stay": 2, "manter_reason": True,
                    "preco_antes": 900.0, "motivo": "Estadia por dia de chegada (dono 04/11): chegada de seg, 2 noite(s)"}
        it_nova = {k: v for k, v in it_regra.items() if k != "manter_reason"}
        it_nova["data"] = "2026-11-11"
        orf = dict(it_regra, data="2026-11-13", min_stay=1, orfa="seguinte", orfa_prova=dict(self.PROVA))
        self.assertEqual(erros([it_regra, it_nova, orf], hoje=self.H), [])
        ovs = montar_payload(CFG, [it_regra, it_nova, orf])["update_listing_date_overrides"][0]["overrides"]
        self.assertEqual(ovs[0], {"date": "2026-11-09", "min_stay": "2"})
        self.assertEqual(ovs[1], {"date": "2026-11-11", "reason": it_nova["motivo"], "min_stay": "2"})
        self.assertEqual(ovs[2], {"date": "2026-11-13", "min_stay": "1"})
        # com preço o reason vai sempre e o validador barra o manter_reason
        com_preco = dict(it_regra, min_price=1300)
        self.assertIn("reason", montar_payload(CFG, [com_preco])["update_listing_date_overrides"][0]["overrides"][0])
        self.assertTrue(any("manter_reason só" in e for e in erros([com_preco], hoje=self.H)))

    def test_1_plano_marca_manter_reason_e_motivo(self):
        import calendario_12m as c12
        n = self.noite
        cal = {"2026-11-09": n(1, "2/7"), "2026-11-10": n(1, "1/7"), "2026-11-11": n(1, "2/7"), "2026-11-12": n(1, "1/7")}
        regras = {"2026-11-09": {"date": "2026-11-09", "reason": "Regra J (dono 27/10) antes R$ 900", "price": "0"}}
        dif = c12.comparar(CFG, "Q7", cal, dt.date(2026, 11, 9), dt.date(2026, 11, 12), {}, so_estadia=True, regras=regras)
        plano = c12.montar_plano(dif, self.H)
        por = {x["data"]: x for x in plano["itens"]}
        self.assertEqual(sorted(por), ["2026-11-09", "2026-11-11"])
        self.assertTrue(por["2026-11-09"]["manter_reason"])
        self.assertNotIn("manter_reason", por["2026-11-11"])
        self.assertTrue(por["2026-11-11"]["motivo"].startswith("Estadia por dia de chegada (dono 04/11): chegada de qua"))
        ovs = {o["date"]: o for o in montar_payload(CFG, plano["itens"])["update_listing_date_overrides"][0]["overrides"]}
        self.assertEqual(ovs["2026-11-09"], {"date": "2026-11-09", "min_stay": "2"})
        self.assertEqual(set(ovs["2026-11-11"]), {"date", "reason", "min_stay"})
        # sem --regras (None): o reason vai, como antes
        dif = c12.comparar(CFG, "Q7", cal, dt.date(2026, 11, 9), dt.date(2026, 11, 9), {}, so_estadia=True)
        self.assertNotIn("manter_reason", dif[0]["item"])

    # ---------- requisito 2: sobe, desce, órfã; nunca sábado, feriado, pacote
    def test_2_plano_sobe_desce_orfa_e_nunca_sabado_feriado_pacote(self):
        import calendario_12m as c12
        n = self.noite

        def dif(cal, de, ate, so=True):
            return {x["data"]: x for x in c12.comparar(CFG, "Double", cal, dt.date.fromisoformat(de),
                                                        dt.date.fromisoformat(ate), {}, so_estadia=so)}
        cal = {"2026-11-08": n(1, "0/6"), "2026-11-09": n(1, "2/6"), "2026-11-10": n(3, "1/6"), "2026-11-11": n(2, "3/6"),
               "2026-11-12": n(2, "6/6"), "2026-11-13": n(1, "2/6"), "2026-11-14": n(1, "2/6"), "2026-11-15": n(2, "0/6"),
               "2026-11-16": n(1, "2/6"), "2026-11-17": n(1, "6/6")}
        r = dif(cal, "2026-11-08", "2026-11-16")
        self.assertNotIn("2026-11-08", r)                                         # domingo com 1: certo
        self.assertEqual(r["2026-11-09"]["item"]["min_stay"], 2)                  # segunda 1 -> 2
        self.assertEqual(r["2026-11-10"]["item"]["min_stay"], 1)                  # terça 3 -> 1 (desce)
        it11 = r["2026-11-11"]["item"]                                            # quarta livre, quinta esgotada
        self.assertEqual((it11["min_stay"], it11["orfa"], it11["orfa_prova"]["seguinte_vendidas"]), (1, "seguinte", 6))
        self.assertEqual(r["2026-11-12"]["item"]["min_stay"], 1)                  # quinta esgotada 2 -> 1
        self.assertEqual(r["2026-11-13"]["item"]["min_stay"], 2)                  # sexta 1 -> 2
        self.assertNotIn("item", r["2026-11-14"])                                 # sábado com 1: só relatório
        self.assertIn("fora do plano só de estadia", r["2026-11-14"]["falta"][0])
        self.assertEqual(r["2026-11-15"]["item"]["min_stay"], 1)                  # domingo 2 -> 1
        self.assertEqual(r["2026-11-16"]["falta"], [])                            # segunda órfã com 1: fica
        self.assertIn("noite órfã", r["2026-11-16"]["info"][0])
        self.assertTrue(all(set(x["item"]) <= {"min_stay", "orfa", "orfa_prova", "preco_antes"} for x in r.values()
                            if "item" in x))                                      # nada de piso no só estadia
        plano = c12.montar_plano(list(r.values()), self.H)
        self.assertEqual(len(plano["itens"]), 6)
        self.assertEqual(erros(plano["itens"], hoje=self.H), [])
        # sem --so-estadia o sábado com 1 sobe a 2 como antes (Regra H)
        self.assertEqual(dif(cal, "2026-11-14", "2026-11-14", so=False)["2026-11-14"]["item"]["min_stay"], 2)
        # feriado, véspera e pacote nem sobem nem descem no plano só de estadia, nem com a noite órfã
        fer = {"2026-11-18": n(1, "0/6"), "2026-11-19": n(3, "1/6"), "2026-11-20": n(1, "2/6"), "2026-11-21": n(2, "6/6"),
               "2026-11-22": n(1, "0/6")}
        r = dif(fer, "2026-11-19", "2026-11-20")
        self.assertNotIn("2026-11-19", r)                                         # véspera com 3: não desce
        self.assertNotIn("item", r["2026-11-20"])                                 # sexta de feriado órfã com 1: não mexe
        pac = {"2026-12-29": n(2, "0/6"), "2026-12-30": n(3, "0/6"), "2026-12-31": n(3, "0/6"), "2027-01-01": n(3, "0/6"),
               "2027-01-02": n(3, "0/6"), "2027-01-03": n(2, "0/6"), "2027-01-04": n(1, "0/6")}
        r = dif(pac, "2026-12-29", "2027-01-04")
        self.assertEqual(sorted(k for k, x in r.items() if "item" in x), ["2027-01-04"])   # só a segunda 04/01 sobe
        # temporada acima do dia: domingo de julho com 3 fica, com 1 sobe a 2
        jul = {"2027-07-11": n(3, "0/6"), "2027-07-12": n(1, "0/6"), "2027-07-18": n(1, "0/6"), "2027-07-19": n(1, "0/6")}
        self.assertNotIn("2027-07-11", dif(jul, "2027-07-11", "2027-07-11"))
        self.assertEqual(dif(jul, "2027-07-18", "2027-07-18")["2027-07-18"]["item"]["min_stay"], 2)

    # ---------- (c) noite órfã com piso faltando não regrava a estadia
    def test_c_orfa_com_piso_faltando_nao_regrava_estadia(self):
        import calendario_12m as c12
        from ordens import carregar_ordens
        n = self.noite
        # segunda órfã (terça esgotada) com estadia 1 e piso abaixo do padrão: o item leva o piso, não a estadia
        cal = {"2026-11-09": n(1, "2/6", preco="100"), "2026-11-10": n(1, "6/6")}
        x = c12.comparar(CFG, "Double", cal, dt.date(2026, 11, 9), dt.date(2026, 11, 9), {})[0]
        self.assertTrue(any(f.startswith("piso") for f in x["falta"]))
        self.assertNotIn("min_stay", x["item"])
        # sábado órfão (02/11: sexta esgotada) idem; antes o item levava max(2, 1) = 2 e desfazia a órfã
        cal = {"2026-11-13": n(1, "6/6", preco="3000"), "2026-11-14": n(1, "4/6", preco="100")}
        x = c12.comparar(CFG, "Double", cal, dt.date(2026, 11, 14), dt.date(2026, 11, 14), carregar_ordens())[0]
        self.assertTrue(any(f.startswith("piso") for f in x["falta"]))
        self.assertNotIn("min_stay", x["item"])
        # noite comum com piso faltando segue com a estadia explícita do dia
        cal = {"2026-11-11": n(1, "2/6", preco="100"), "2026-11-12": n(1, "2/6")}
        x = c12.comparar(CFG, "Double", cal, dt.date(2026, 11, 11), dt.date(2026, 11, 11), {})[0]
        self.assertEqual(x["item"]["min_stay"], 2)

    # ---------- (d) Afrodite (1 unidade): mu_occupancy "-1", venda em num_bookings
    def test_d_afrodite_esgotada_pelo_num_bookings(self):
        import calendario_12m as c12
        from ler_recalculo import dia_isolado
        # segunda 09/11 livre entre o domingo e a terça vendidos (a quarta da Afrodite aguarda o dono, revisão 05/11)
        cal = {"2026-11-08": self.noite(1, "-1", num_bookings="1"), "2026-11-09": self.noite(2, "-1", num_bookings="0"),
               "2026-11-10": self.noite(1, "-1", num_bookings="1")}
        self.assertTrue(c12._cheia(cal["2026-11-10"], 1))
        self.assertFalse(c12._cheia(cal["2026-11-09"], 1))
        self.assertEqual(c12.estadia_da_noite(CFG, "Afrodite", dt.date(2026, 11, 9), cal, 2)[:2], (1, "seguinte"))
        x = c12.comparar(CFG, "Afrodite", cal, dt.date(2026, 11, 9), dt.date(2026, 11, 9), {}, so_estadia=True)[0]
        self.assertEqual((x["item"]["min_stay"], x["item"]["orfa_prova"]["seguinte_vendidas"]), (1, 1))
        # dia isolado entre noites vendidas da Afrodite (antes nunca era, pelo mu_occupancy "-1")
        self.assertTrue(dia_isolado(cal, "2026-11-09", 1))
        self.assertFalse(dia_isolado(dict(cal, **{"2026-11-10": self.noite(1, "-1", num_bookings="0")}), "2026-11-09", 1))
        # a própria noite vendida não é dia isolado (revisão 05/11)
        self.assertFalse(dia_isolado(dict(cal, **{"2026-11-09": self.noite(1, "-1", num_bookings="1")}), "2026-11-09", 1))

    # ---------- (e) pace.ajustar_tetos regrava a estadia da regra do dia, não a herdada
    def test_e_pace_ajustar_tetos_usa_a_estadia_da_regra(self):
        import pace
        mx = {k: float(CFG["por_curto"][k]["max"]) for k in ("Q2", "Q7")}

        def reg(d, ms):
            return {"date": d, "max_price": "-20", "max_price_type": "percent_base", "min_stay": ms}

        def it(q, d):
            return {"tipo": "data", "quarto": q, "data": d, "min_price": 2000, "max_price": mx[q], "motivo": "p"}
        regras = {"Q2": {"2026-11-06": reg("2026-11-06", "1")},
                  "Q7": {"2026-11-09": reg("2026-11-09", "1"), "2026-11-11": reg("2026-11-11", "2"),
                         "2026-11-14": reg("2026-11-14", "1"), "2026-11-19": reg("2026-11-19", "3"),
                         "2026-11-10": reg("2026-11-10", None)}}
        cals = {"Q2": {"2026-11-06": {"mu_occupancy": "2/2"}, "2026-11-07": {"mu_occupancy": "2/2"}},
                "Q7": {"2026-11-09": {"mu_occupancy": "7/7"}, "2026-11-10": {"mu_occupancy": "1/7"},
                       "2026-11-11": {"mu_occupancy": "2/7"}, "2026-11-12": {"mu_occupancy": "7/7"}}}
        itens = [it("Q2", "2026-11-06")] + [it("Q7", d) for d in ("2026-11-09", "2026-11-10", "2026-11-11", "2026-11-14",
                                                                   "2026-11-19")]
        saida, apagar = pace.ajustar_tetos(CFG, itens, regras, cals)
        por = {(x["quarto"], x["data"]): x for x in saida}
        self.assertEqual(len(apagar), 6)
        self.assertEqual(por[("Q2", "2026-11-06")]["min_stay"], 2)        # 04/11: a sexta 06/11 voltava com 1
        self.assertEqual(por[("Q7", "2026-11-09")]["min_stay"], 2)        # herdada 1 (Regra A antiga) -> 2 (segunda)
        self.assertEqual(por[("Q7", "2026-11-10")]["min_stay"], 1)        # regra sem estadia: escreve a do dia
        x11 = por[("Q7", "2026-11-11")]                                   # quarta órfã: 1 com prova
        self.assertEqual((x11["min_stay"], x11["orfa"], x11["orfa_prova"]["seguinte_vendidas"]), (1, "seguinte", 7))
        # sábado (revisão 05/11, Regra H): a estadia 1 herdada volta a 2 (a sexta 13/11 não está esgotada)
        self.assertEqual(por[("Q7", "2026-11-14")]["min_stay"], 2)
        self.assertNotIn("orfa", por[("Q7", "2026-11-14")])
        self.assertEqual(por[("Q7", "2026-11-19")]["min_stay"], 3)        # feriado: herda a estadia do dono
        self.assertEqual(erros([por[("Q7", d)] for d in ("2026-11-09", "2026-11-10", "2026-11-11")], hoje=self.H), [])
        # sem os recálculos, como antes (herda)
        saida, _ = pace.ajustar_tetos(CFG, itens, regras)
        self.assertEqual({(x["quarto"], x["data"]): x.get("min_stay") for x in saida}[("Q7", "2026-11-09")], 1)

    # ---------- (g) a ordem é do tipo "regra": não congela, não tira do motor nem das faixas
    def test_g_ordem_tipo_regra(self):
        from ordens import carregar_ordens, congelada, ordens_por_data, ordem_valida, piso_da_ordem, alvo_da_ordem
        import faixas_dono as f
        reais_ = carregar_ordens()
        o = reais_["dono-2026-11-04-estadia-dia-chegada"]
        self.assertEqual((o["tipo"], o["de"], o["criada_em"]), ("regra", "2026-11-05", "2026-11-05T00:00+00:00"))
        self.assertEqual(o["id"], CFG["parametros"]["estadia_por_dia_chegada"]["ordem_id"])
        self.assertNotIn("estadia", o["libera"])          # a regra não abre exceção contra si mesma
        self.assertEqual(sorted(o["quartos"]), sorted(CFG["por_curto"]))
        d = dt.date(2027, 3, 3)
        self.assertTrue(ordem_valida(reais_, o["id"], "VK7", d))
        so = {o["id"]: o}
        self.assertIsNone(congelada(so, "VK7", d))
        self.assertEqual(ordens_por_data(so, "VK7", d), [])
        self.assertIsNone(piso_da_ordem(so, "VK7", d))
        self.assertIsNone(alvo_da_ordem(so, "VK7", d))
        # faixas do dono: mais nova que a regra de faixa, mas do tipo "regra", não tira quarto nenhum da faixa; os
        # outros tipos tirariam (por isso não pode ser acompanhamento, manual nem preço por data)
        from comum import carregar_quartos
        cfg = carregar_quartos()
        hid = {"25": 600, "50": 700, "65": 900, "75": 1100, "90": 5000}
        fx = {"estadias": [], "por_tipo": {t: {"hidro": dict(hid)} for t in f.TIPOS}}
        regra = {"id_base": "t-faixa", "data": "2026-11-04", "criada_em": "2026-11-04T14:00+00:00", "texto": "t",
                 "regras": [{"tipos": ["semana"], "faixa": 2}]}
        hoje, sem = date(2026, 11, 4), "2026-11-17"

        def quartos_na_faixa(existentes):
            novas, _ = f.gerar_ordens(fx, cfg, regra, {}, hoje, 16, existentes, "2026-11-04T14:00+00:00")
            return sorted(q for x in novas if x["de"] == sem for q in x["quartos"])
        todos = quartos_na_faixa({})
        self.assertEqual(quartos_na_faixa(so), todos)
        for tipo in ("acompanhamento", "manual", "preco_por_data"):
            self.assertNotEqual(quartos_na_faixa({o["id"]: dict(o, tipo=tipo)}), todos, tipo)

    # ---------- (a) e requisito 3: Beds24 pelo dia de chegada, lotes só de min_stay por pousada
    def test_a_beds24_segunda_quarta_sexta_e_desce_terca(self):
        import calendario_12m as c12
        f = "noCheckInOrCheckOut"
        inv = {"VK7": {"2026-11-09": {"numAvail": 5, "minStay": 1, "override": "none"},   # seg 1 -> 2
                       "2026-11-10": {"numAvail": 5, "minStay": 2, "override": "none"},   # ter 2 -> 1
                       "2026-11-11": {"numAvail": 2, "minStay": 2, "override": "none"},   # qua livre, qui esgotada: 1
                       "2026-11-12": {"numAvail": 0, "minStay": 1, "override": "none"},
                       "2026-11-13": {"numAvail": 3, "minStay": 1, "override": "none"},   # sex 1 -> 2 (antes nem auditava)
                       "2026-11-14": {"numAvail": 3, "minStay": 1, "override": f},        # sábado com 1: fica fora
                       "2026-11-15": {"numAvail": 3, "minStay": 3, "override": "none"},   # dom 3 -> 1
                       "2026-11-19": {"numAvail": 3, "minStay": 1, "override": "none"},   # feriado: fica
                       "2026-11-20": {"numAvail": 0, "minStay": 2, "override": "none"}},
               "Q2": {"2027-07-11": {"numAvail": 2, "minStay": 3, "override": "none"},    # domingo no pico: 3 fica
                      "2027-07-12": {"numAvail": 2, "minStay": 1, "override": "none"},    # seg 1 -> 2
                      "2027-07-13": {"numAvail": 2, "minStay": 1, "override": "none"},    # ter no pico 1 -> 2
                      "2026-12-29": {"numAvail": 2, "minStay": 2, "maxStay": 2, "override": "none"},  # pacote: só estadia por data
                      "2027-01-03": {"numAvail": 2, "minStay": 2, "override": "none"},    # saída do pacote: não mexe
                      "2027-01-04": {"numAvail": 2, "minStay": 1, "override": "none"}},   # segunda depois: 1 -> 2
               "Balcony": {"2027-02-04": {"numAvail": 6, "minStay": 3, "override": "none"}}}   # quinta com 3 -> 1
        # sem ordens do dono (ordens={}): o teste é da Regra A; desde 14/12 a ordem "Faça tudo" (B4) põe estadia 1 nas
        # segundas de dez/jan do Recanto, e 04/01 ficaria fora pela ordem, não pela regra
        cl = {x["quarto"]: x for x in c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 9), dt.date(2027, 7, 13),
                                                              ordens={})}
        self.assertEqual(cl["VK7"]["semana_estadia_acima"], [])
        self.assertEqual([(s["data"], s["min_stay"], s["alvo"], s.get("orfa")) for s in cl["VK7"]["estadia_dia_chegada"]],
                         [("2026-11-09", 1, 2, None), ("2026-11-10", 2, 1, None), ("2026-11-11", 2, 1, "seguinte"),
                          ("2026-11-13", 1, 2, None), ("2026-11-15", 3, 1, None)])
        self.assertEqual(cl["VK7"]["sabados_estadia_abaixo"], ["2026-11-14"])   # vai ao relatório, não ao lote
        self.assertEqual([(s["data"], s["alvo"]) for s in cl["Q2"]["estadia_dia_chegada"]],
                         [("2027-01-04", 2), ("2027-07-12", 2), ("2027-07-13", 2)])
        self.assertEqual([s["data"] for s in cl["Q2"]["estadia_por_data"]], ["2026-12-29"])   # pacote (min 1)
        self.assertEqual([(s["data"], s["alvo"]) for s in cl["Balcony"]["estadia_dia_chegada"]], [("2027-02-04", 1)])
        # requisito 3: um lote por pousada, só min_stay, só nas noites que mudam, no formato do beds24.editar_lote
        import beds24
        lotes = c12.lotes_estadia_por_pousada(CFG, list(cl.values()))
        self.assertEqual(sorted(lotes), ["Recanto", "Villa"])
        self.assertEqual({i["quarto"] for i in lotes["Recanto"]}, {"Q2"})
        self.assertEqual({i["quarto"] for i in lotes["Villa"]}, {"VK7", "Balcony"})
        self.assertEqual(len(lotes["Villa"]), 6)
        for i in lotes["Recanto"] + lotes["Villa"]:
            self.assertEqual(i["de"], i["ate"])
            self.assertNotEqual(i["min_stay"], i["min_stay_antes"])
            self.assertFalse({"override", "num_avail", "max_stay", "canais_max"} & set(i))
            self.assertFalse(any(k.startswith("price") and k != "pricelabs_tambem" for k in i))
            corpo = beds24.corpo_edicao(i["quarto"], i["de"], i["ate"], i.get("min_stay"), i.get("override"),
                                        i.get("num_avail"), i.get("max_stay"), i.get("canais_max"))
            self.assertEqual(set(corpo[0]["calendar"][0]), {"from", "to", "minStay"})
        self.assertFalse(any(i["de"] == "2026-12-29" for i in lotes["Recanto"]))   # pacote fora do lote de estadia
        self.assertIn("libera órfã", [i for i in lotes["Villa"] if i["de"] == "2026-11-11"][0]["motivo"])

    def test_beds24_noite_seguinte_ao_ultimo_dia_e_dia_isolado(self):
        """A leitura vai até --ate + 1: a sexta do último dia é órfã se o sábado seguinte esgotou. Dia isolado entre
        noites esgotadas com 1 fica (o PriceLabs manda 1 pela regra de dia órfão dele)."""
        import calendario_12m as c12
        inv = {"Q7": {"2026-11-13": {"numAvail": 2, "minStay": 2, "override": "none"},
                      "2026-11-14": {"numAvail": 0, "minStay": 2, "override": "noCheckInOrCheckOut"},
                      "2026-11-16": {"numAvail": 0, "minStay": 1, "override": "none"},
                      "2026-11-17": {"numAvail": 0, "minStay": 1, "override": "none"},
                      "2026-11-18": {"numAvail": 0, "minStay": 1, "override": "none"}}}
        cl = c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 13), dt.date(2026, 11, 13))[0]
        self.assertEqual(cl["estadia_dia_chegada"], [{"data": "2026-11-13", "min_stay": 2, "alvo": 1, "orfa": "seguinte"}])
        cl = c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 17), dt.date(2026, 11, 18))[0]
        # quarta 18/11 esgotada com 1, sem a seguinte no inventário: sobe a 2; terça 17/11 (1) está certa
        self.assertEqual(cl["estadia_dia_chegada"], [{"data": "2026-11-18", "min_stay": 1, "alvo": 2}])
        inv["Q7"]["2026-11-19"] = {"numAvail": 0, "minStay": 2, "override": "none"}
        cl = c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 18), dt.date(2026, 11, 18))[0]
        # revisão 05/11: a própria noite esgotada não é dia isolado (três esgotadas seguidas): a quarta sobe a 2
        self.assertEqual(cl["estadia_dia_chegada"], [{"data": "2026-11-18", "min_stay": 1, "alvo": 2}])
        inv["Q7"]["2026-11-18"] = {"numAvail": 1, "minStay": 1, "override": "none"}
        cl = c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 18), dt.date(2026, 11, 18))[0]
        self.assertEqual(cl["estadia_dia_chegada"], [])                   # livre e isolada entre esgotadas: fica com 1

    def test_cli_plano_so_estadia_lotes_e_payload(self):
        """Ponta a ponta (requisitos 1, 3 e 5): calendario_12m plano --so-estadia com --regras, --inventario e
        --lotes-estadia; validar_plano --payload sai com 0 erro e só date/min_stay (reason só onde não há regra)."""
        import calendario_12m as c12
        import contextlib
        import io
        import json as _json
        import tempfile, json
        import validar_plano
        tmp = tempfile.mkdtemp()
        ms = {"Q7": {"05": 1, "06": 1, "07": 2, "08": 2, "09": 1, "10": 1, "11": 2, "12": 1, "13": 1, "14": 1, "15": 1,
                     "16": 1, "17": 1},
              "VK7": {f"{i:02d}": (2 if i in (7, 14) else 1) for i in range(5, 18)}}
        vend = {"Q7": {"07": 7, "12": 7, "17": 7}, "VK7": {}}   # sábado 07, quinta 12 e terça 17 esgotados na Q7

        def arq(nome, obj):
            p = os.path.join(tmp, nome)
            with open(p, "w", encoding="utf-8") as fh:
                _json.dump(obj, fh)
            return p
        recs, inv = {}, {}
        for q in ("Q7", "VK7"):
            arr, inv[q] = [], {}
            for dd, m in ms[q].items():
                v = vend[q].get(dd, 2)
                arr.append({"date": f"2026-11-{dd}", "min_stay": str(m), "mu_occupancy": f"{v}/7", "price": "1500",
                            "min_price": "1500"})
                inv[q][f"2026-11-{dd}"] = {"numAvail": 7 - v, "minStay": m, "maxStay": 7,
                                          "override": "noCheckInOrCheckOut" if dd in ("07", "14") else "none"}
            recs[q] = arq(f"rec_{q}.json", {"data": {"pricing_array": arr}})
            # revisão de 16/11 (vender as janelas, ordem desde 16/11): a busca da janela da segunda 16/11 precisa do
            # inventário até 23/11 (noite + 7); sem ele a noite não se avalia e a regra não sobe a estadia 1 dela
            # (pode ser janela aberta: calendario_12m, `nao_avaliadas`). Noites livres, sem prender nada
            for dd in range(18, 24):
                dia = dt.date(2026, 11, dd)
                inv[q][dia.isoformat()] = {"numAvail": 5, "minStay": 2 if dia.weekday() in (0, 2, 4, 5) else 1,
                                           "maxStay": 7, "override": "noCheckInOrCheckOut" if dia.weekday() == 5 else "none"}
        ov_q7 = arq("ov_Q7.json", {"success": True, "data": {"overrides": [
            {"date": "2026-11-13", "price": "0", "price_type": "percent", "reason": "Escada"},
            {"date": "2026-11-09", "price": "0", "price_type": "percent", "reason": "Regra J (dono 27/10) antes R$ 900"}]}})
        ov_vk7 = arq("ov_VK7.json", {"success": True, "data": {"overrides": []}})
        inv_arq, plano_arq, pref = arq("inv.json", inv), os.path.join(tmp, "plano.json"), os.path.join(tmp, "lote_b24")
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            rc = c12.main(["plano", f"Q7={recs['Q7']}", f"VK7={recs['VK7']}", "--so-estadia", "--hoje", "2026-11-05",
                           "--de", "2026-11-05", "--ate", "2026-11-16", "--saida", plano_arq,
                           "--regras", f"Q7={ov_q7}", f"VK7={ov_vk7}", "--inventario", inv_arq, "--lotes-estadia", pref,
                           "--inventario-lido-em", "2026-11-05T10:00:00+00:00"])
        self.assertEqual(rc, 0, saida.getvalue())
        plano = _json.load(open(plano_arq, encoding="utf-8"))
        por = {(x["quarto"], x["data"]): x for x in plano["itens"]}
        self.assertEqual(sorted((q, d[-2:], x["min_stay"]) for (q, d), x in por.items()),
                         [("Q7", "08", 1), ("Q7", "09", 2), ("Q7", "11", 1), ("Q7", "13", 2),
                          ("VK7", "06", 2), ("VK7", "09", 2), ("VK7", "11", 2), ("VK7", "13", 2), ("VK7", "16", 2)])
        self.assertEqual(por[("Q7", "2026-11-11")]["orfa"], "seguinte")
        # fonte única (revisão 05/11): com o inventário, a prova da órfã é do Beds24, com a hora da leitura
        self.assertEqual(por[("Q7", "2026-11-11")]["orfa_prova"],
                         {"fonte": "beds24", "unidades": 7, "noite_numAvail": 5, "seguinte_numAvail": 0,
                          "lido_em": "2026-11-05T10:00:00+00:00"})
        self.assertTrue(por[("Q7", "2026-11-09")]["manter_reason"] and por[("Q7", "2026-11-13")]["manter_reason"])
        self.assertNotIn(("Q7", "2026-11-06"), por)                  # sexta órfã (sábado 07 esgotado) já com 1
        self.assertNotIn(("Q7", "2026-11-16"), por)                  # segunda órfã (terça 17 esgotada) já com 1
        self.assertNotIn(("Q7", "2026-11-14"), por)                  # sábado com 1: fora do plano só de estadia
        self.assertNotIn("min_price", str(plano))
        # gravação segura (revisão 05/11): por pousada, o lote urgente (D0 a D14) e os demais por quarto
        lotes = {p: _json.load(open(f"{pref}_{p}_urgente.json", encoding="utf-8")) for p in ("recanto", "villa")}
        self.assertFalse(os.path.exists(f"{pref}_recanto_Q7.json"))      # tudo cabe no urgente
        self.assertEqual(sorted((i["de"][-2:], i["min_stay"]) for i in lotes["recanto"]),
                         [("08", 1), ("09", 2), ("11", 1), ("13", 2)])
        self.assertEqual(sorted((i["de"][-2:], i["min_stay"]) for i in lotes["villa"]),
                         [("06", 2), ("09", 2), ("11", 2), ("13", 2), ("16", 2)])
        self.assertTrue(all(set(i) == {"quarto", "de", "ate", "min_stay", "min_stay_antes", "pricelabs_tambem", "motivo"}
                            for lote in lotes.values() for i in lote))
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            rc = validar_plano.main([plano_arq, "--payload", "--hoje", "2026-11-05"])
        texto = saida.getvalue()
        self.assertEqual(rc, 0, texto)
        self.assertIn("0 erro(s)", texto)
        pay = _json.loads(texto[texto.index("OK para gravar.") + len("OK para gravar."):])
        self.assertEqual(pay["delete_listing_date_overrides"], [])
        self.assertEqual(pay["update_listing_data"], [])
        ovs = {(o["listing_id"], x["date"]): x for o in pay["update_listing_date_overrides"] for x in o["overrides"]}
        q7 = CFG["por_curto"]["Q7"]["id"]
        self.assertEqual(ovs[(q7, "2026-11-09")], {"date": "2026-11-09", "min_stay": "2"})
        self.assertEqual(ovs[(q7, "2026-11-13")], {"date": "2026-11-13", "min_stay": "2"})
        self.assertEqual(set(ovs[(q7, "2026-11-08")]), {"date", "reason", "min_stay"})
        self.assertTrue(ovs[(q7, "2026-11-08")]["reason"].startswith("Estadia por dia de chegada (dono 04/11): chegada de dom"))
        self.assertTrue(all(set(x) <= {"date", "reason", "min_stay"} for x in ovs.values()))


class TestRevisao0511Estadia(unittest.TestCase):
    """Correções da revisão adversarial de 05/11 da estadia pelo dia de chegada (dono 04/11): fonte única da órfã,
    estadia efetiva, regra explícita de seg/qua/sex, reason, Aniversário de SP, sábado do pace, ordem da regra no
    validador, gravação segura e a pendência da Afrodite."""

    H = date(2026, 11, 5)
    LIDO = "2026-11-05T01:00:00+00:00"   # 04/11 22:00 BRT

    @staticmethod
    def noite(ms, mu, preco="1500", **kw):
        return dict({"min_price": preco, "min_stay": str(ms), "price": preco, "mu_occupancy": mu}, **kw)

    @staticmethod
    def av(n, ms=1, ov="none"):
        return {"numAvail": n, "minStay": ms, "maxStay": 7, "override": ov}

    def tmpdir(self):
        import tempfile, json
        return tempfile.mkdtemp()

    # ---------- 1. fonte única da órfã: o inventário do Beds24 decide no plano do PriceLabs e no lote do Beds24
    def test_1_fonte_unica_orfa_pelo_inventario(self):
        import calendario_12m as c12
        n, av = self.noite, self.av
        D = dt.date
        # segunda 09/11 da Double: o recálculo vê a terça livre (3/6); o Beds24, esgotada (numAvail 0)
        cal = {"2026-11-08": n(1, "1/6"), "2026-11-09": n(2, "2/6"), "2026-11-10": n(1, "3/6")}
        inv = {"2026-11-08": av(5), "2026-11-09": av(4, 2), "2026-11-10": av(0)}
        sem = c12.comparar(CFG, "Double", cal, D(2026, 11, 9), D(2026, 11, 9), {}, so_estadia=True)
        self.assertEqual(sem, [])                                            # pelo recálculo: segunda com 2, certa
        x = c12.comparar(CFG, "Double", cal, D(2026, 11, 9), D(2026, 11, 9), {}, so_estadia=True, inv=inv,
                         lido_em=self.LIDO)[0]
        self.assertEqual((x["item"]["min_stay"], x["item"]["orfa"], x["tipo_estadia"]), (1, "seguinte", "órfã"))
        self.assertEqual(x["item"]["orfa_prova"], {"fonte": "beds24", "unidades": 6, "noite_numAvail": 4,
                                                   "seguinte_numAvail": 0, "lido_em": self.LIDO})
        # o lote do Beds24, com o mesmo inventário, decide igual
        cl = c12.classificar_beds24(CFG, {"Double": inv}, D(2026, 11, 9), D(2026, 11, 9))[0]
        self.assertEqual(cl["estadia_dia_chegada"], [{"data": "2026-11-09", "min_stay": 2, "alvo": 1, "orfa": "seguinte"}])
        # o contrário: o recálculo vê a terça esgotada (órfã já com 1), o Beds24 vê a terça reaberta: sobe a 2 nos dois
        cal2 = dict(cal, **{"2026-11-09": n(1, "2/6"), "2026-11-10": n(1, "6/6")})
        inv2 = dict(inv, **{"2026-11-09": av(4, 1), "2026-11-10": av(1)})
        self.assertIn("noite órfã", c12.comparar(CFG, "Double", cal2, D(2026, 11, 9), D(2026, 11, 9), {},
                                                 so_estadia=True)[0]["info"][0])
        x = c12.comparar(CFG, "Double", cal2, D(2026, 11, 9), D(2026, 11, 9), {}, so_estadia=True, inv=inv2)[0]
        self.assertEqual(x["item"]["min_stay"], 2)
        cl = c12.classificar_beds24(CFG, {"Double": inv2}, D(2026, 11, 9), D(2026, 11, 9))[0]
        self.assertEqual(cl["estadia_dia_chegada"], [{"data": "2026-11-09", "min_stay": 1, "alvo": 2}])
        # dia isolado exige a própria noite livre: quarta 11/11 com 1 entre a terça e a quinta esgotadas
        cal3 = {"2026-11-10": n(1, "6/6"), "2026-11-11": n(1, "6/6"), "2026-11-12": n(1, "6/6")}
        x = c12.comparar(CFG, "Double", cal3, D(2026, 11, 11), D(2026, 11, 11), {}, so_estadia=True)[0]
        self.assertEqual(x["item"]["min_stay"], 2)                           # esgotada também: não é dia isolado
        cal3["2026-11-11"] = n(1, "5/6")
        x = c12.comparar(CFG, "Double", cal3, D(2026, 11, 11), D(2026, 11, 11), {}, so_estadia=True)[0]
        self.assertNotIn("item", x)
        self.assertIn("noite órfã", x["info"][0])                            # livre: é a noite órfã (seguinte esgotada)
        # sábado (a regra do dia não decide): entre a sexta e o domingo esgotados, só livre é dia órfão
        cal4 = {"2026-11-13": n(1, "6/6", preco="3000"), "2026-11-14": n(1, "6/6", preco="3000"),
                "2026-11-15": n(1, "6/6", preco="3000")}
        x = c12.comparar(CFG, "Double", cal4, D(2026, 11, 14), D(2026, 11, 14), {})[0]
        self.assertEqual(x["item"]["min_stay"], 2)
        cal4["2026-11-14"] = n(1, "5/6", preco="3000")
        x = c12.comparar(CFG, "Double", cal4, D(2026, 11, 14), D(2026, 11, 14), {})[0]
        self.assertNotIn("item", x)
        self.assertIn("dia órfão", x["info"][0])
        # o motivo diz de onde veio a prova
        plano = c12.montar_plano(c12.comparar(CFG, "Double", cal, D(2026, 11, 9), D(2026, 11, 9), {}, so_estadia=True,
                                              inv=inv, lido_em=self.LIDO), self.H)
        self.assertIn("noite órfã (noite seguinte esgotada no Beds24)", plano["itens"][0]["motivo"])
        self.assertEqual(erros(plano["itens"], hoje=self.H), [])

    def test_1_validador_prova_do_beds24(self):
        base = item(quarto="Double", data="2026-11-09", min_stay=1, orfa="seguinte",
                    orfa_prova={"fonte": "beds24", "unidades": 6, "noite_numAvail": 4, "seguinte_numAvail": 0,
                                "lido_em": self.LIDO})
        self.assertEqual(erros([base], hoje=self.H), [])                     # vale por si (leitura de ontem, BRT)
        self.assertEqual(erros([base], hoje=date(2026, 11, 4)), [])          # leitura de hoje
        self.assertEqual(erros([dict(base, orfa_prova=dict(base["orfa_prova"], seguinte_numAvail=-1))], hoje=self.H), [])
        for ruim, txt in ((dict(base["orfa_prova"], seguinte_numAvail=1), "não mostra"),
                          (dict(base["orfa_prova"], noite_numAvail=0), "não mostra"),
                          ({k: v for k, v in base["orfa_prova"].items() if k != "lido_em"}, "sem lido_em"),
                          ({k: v for k, v in base["orfa_prova"].items() if k != "unidades"}, "incompleta")):
            e = erros([dict(base, orfa_prova=ruim)], hoje=self.H)
            self.assertTrue(any(txt in x for x in e), (ruim, e))
        e = erros([base], hoje=date(2026, 11, 7))                            # leitura de 2 dias antes: velha
        self.assertTrue(any("leia o inventário de novo" in x for x in e), e)
        # --precos com o calendário que souber: confere (a terça reaberta desmente; esgotada confirma)
        self.assertTrue(any("desmente" in x for x in erros([base], ocup("Double", "2026-11-10", 5, 6), hoje=self.H)))
        self.assertEqual(erros([base], ocup("Double", "2026-11-10", 6, 6), hoje=self.H), [])

    # ---------- 2. estadia efetiva do get_listing_prices vence o min_stay do recálculo
    def test_2_estadia_efetiva(self):
        import calendario_12m as c12
        import contextlib
        import io
        import json as _json
        tmp = self.tmpdir()
        balc = CFG["por_curto"]["Balcony"]["id"]
        arq = os.path.join(tmp, "precos_pl_Balcony.json")
        with open(arq, "w", encoding="utf-8") as fh:
            _json.dump({"success": True, "status_code": 200, "data": [{"id": balc, "pms": "beds24", "data": [
                {"date": "2027-02-03", "price": 1745, "min_stay": 1, "multi_unit_occupancy": "0/6"},
                {"date": "2027-02-04", "price": 1745, "min_stay": 3, "multi_unit_occupancy": "0/6"}]}]}, fh)
        ef, lid = c12.ler_efetiva(arq)
        self.assertEqual((ef, lid), ({"2027-02-03": 1, "2027-02-04": 3}, balc))
        # o recálculo mostra 1 na quinta 04/02/2027; a efetiva é 3: desce a 1, como no lote do Beds24
        cal = {"2027-02-04": self.noite(1, "0/6"), "2027-02-05": self.noite(3, "0/6")}
        self.assertEqual(c12.comparar(CFG, "Balcony", cal, dt.date(2027, 2, 4), dt.date(2027, 2, 4), {}, so_estadia=True), [])
        x = c12.comparar(CFG, "Balcony", cal, dt.date(2027, 2, 4), dt.date(2027, 2, 4), {}, so_estadia=True, efetiva=ef)[0]
        self.assertEqual((x["item"]["min_stay"], x["tipo_estadia"], x["estadia_antes"]), (1, "desce", 3))
        cl = c12.classificar_beds24(CFG, {"Balcony": {"2027-02-04": self.av(6, 3)}}, dt.date(2027, 2, 4),
                                    dt.date(2027, 2, 4))[0]
        self.assertEqual([(s["data"], s["alvo"]) for s in cl["estadia_dia_chegada"]], [("2027-02-04", 1)])
        # arquivo de outro quarto: ERRO
        rec = os.path.join(tmp, "rec.json")
        with open(rec, "w", encoding="utf-8") as fh:
            _json.dump({"data": {"pricing_array": [dict(self.noite(1, "0/6"), date="2027-02-04")]}}, fh)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = c12.main(["plano", f"Q7={rec}", "--so-estadia", "--sem-beds24", "--hoje", "2027-02-01", "--de",
                           "2027-02-04", "--ate", "2027-02-04", "--saida", os.path.join(tmp, "p.json"), "--efetiva",
                           f"Q7={arq}"])
        self.assertEqual(rc, 1)
        self.assertIn("arquivo trocado", out.getvalue())

    # ---------- 3. regra explícita nas segundas, quartas e sextas
    def test_3_regra_explicita_seg_qua_sex(self):
        import calendario_12m as c12
        n = self.noite
        D = dt.date
        cal = {f"2026-11-{d:02d}": n(2 if d in (9, 11, 13) else 1, "1/7") for d in range(8, 17)}
        cal["2026-11-16"] = n(1, "1/7")
        cal["2026-11-17"] = n(1, "7/7")                                      # segunda 16 órfã (terça esgotada)
        regras = {"2026-11-11": {"date": "2026-11-11", "min_stay": 2, "reason": "x"},
                  "2026-11-13": {"date": "2026-11-13", "min_price": "-20", "min_price_type": "percent_base", "reason": "Escada"}}
        r = {x["data"]: x for x in c12.comparar(CFG, "Q7", cal, D(2026, 11, 8), D(2026, 11, 16), {}, so_estadia=True,
                                                regras=regras)}
        self.assertEqual(sorted(r), ["2026-11-09", "2026-11-13", "2026-11-14", "2026-11-16"])
        self.assertEqual((r["2026-11-09"]["item"]["min_stay"], r["2026-11-09"]["tipo_estadia"]), (2, "explícita"))
        self.assertNotIn("manter_reason", r["2026-11-09"]["item"])            # sem regra na data: reason novo
        self.assertTrue(r["2026-11-13"]["item"]["manter_reason"])              # regra com piso: o reason dela fica
        self.assertNotIn("item", r["2026-11-16"])                             # órfã já com 1: info, sem regra nova
        self.assertNotIn("item", r["2026-11-14"])                             # sábado: fora do plano só de estadia
        # domingo, terça e quinta com 1: nenhuma regra nova; sem --regras, nada de explícita
        self.assertEqual(c12.comparar(CFG, "Q7", cal, D(2026, 11, 9), D(2026, 11, 13), {}, so_estadia=True), [])
        plano = c12.montar_plano(list(r.values()), self.H)
        mot = {x["data"]: x["motivo"] for x in plano["itens"]}
        self.assertIn("regra explícita", mot["2026-11-09"])
        self.assertEqual(erros(plano["itens"], hoje=self.H), [])
        # temporada no domingo, terça e quinta (pico de julho, alvo 2) também fica explícita, e o motivo cita a temporada
        jul = {"2027-07-15": n(2, "0/7"), "2027-07-16": n(2, "0/7")}
        x = c12.comparar(CFG, "Q7", jul, D(2027, 7, 15), D(2027, 7, 15), {}, so_estadia=True, regras={})[0]
        self.assertEqual((x["item"]["min_stay"], x["temporada"]), (2, "Pico de julho 2027"))
        self.assertIn("pela temporada (Pico de julho 2027", c12.montar_plano([x], self.H)["itens"][0]["motivo"])
        # efetiva acima do alvo sem estadia na regra (verificação de 05/11): fica a efetiva, gravada explícita, como o
        # lote do Beds24 e estadia_planejada ("no mínimo 2" deixa o 3); nunca desce a 2
        x = c12.comparar(CFG, "Q7", {"2026-11-09": n(3, "0/7"), "2026-11-10": n(1, "0/7")}, D(2026, 11, 9),
                         D(2026, 11, 9), {}, so_estadia=True, regras={})[0]
        self.assertEqual((x["item"]["min_stay"], x["tipo_estadia"]), (3, "explícita"))
        # a regra por data com estadia acima do alvo fica como está (decisão gravada)
        self.assertEqual(c12.comparar(CFG, "Q7", {"2026-11-09": n(3, "0/7"), "2026-11-10": n(1, "0/7")}, D(2026, 11, 9),
                                      D(2026, 11, 9), {}, so_estadia=True,
                                      regras={"2026-11-09": {"date": "2026-11-09", "min_stay": 3}}), [])

    # ---------- 4. reason: manter só quando a regra tem preço, piso, teto, chegada/saída ou Regra J
    def test_4_reason_manter_so_com_preco_e_temporada_no_motivo(self):
        import calendario_12m as c12
        n = self.noite
        self.assertFalse(c12.regra_tem_preco({"date": "x", "min_stay": 2, "reason": "Estadia"}))
        self.assertFalse(c12.regra_tem_preco(None))
        for reg in ({"price": "0"}, {"min_price": "-10"}, {"max_price": "5"}, {"base_price": "900"},
                    {"check_in": "1111101"}, {"check_out": "1111011"}, {"reason": "Regra J (dono 27/10) antes R$ 900"}):
            self.assertTrue(c12.regra_tem_preco(reg), reg)
        cal = {"2026-11-09": n(1, "1/7"), "2026-11-10": n(1, "1/7")}
        for reg, manter in (({"min_stay": 1, "reason": "Regra A antiga"}, False), ({"min_price": "-5"}, True),
                            ({"reason": "Regra J antes R$ 800"}, True), ({"check_in": "1111101", "check_out": "1111111"}, True)):
            x = c12.comparar(CFG, "Afrodite", cal, dt.date(2026, 11, 9), dt.date(2026, 11, 9), {}, so_estadia=True,
                             regras={"2026-11-09": dict(reg, date="2026-11-09")})[0]
            self.assertEqual(bool(x["item"].get("manter_reason")), manter, reg)
            ov = montar_payload(CFG, c12.montar_plano([x], self.H)["itens"])["update_listing_date_overrides"][0]["overrides"][0]
            self.assertEqual("reason" in ov, not manter, reg)
        # CBQ 16/09/2027 (quinta, temporada 2): o motivo cita o congresso
        x = c12.comparar(CFG, "VK7", {"2027-09-16": n(1, "0/7"), "2027-09-17": n(1, "0/7")}, dt.date(2027, 9, 16),
                         dt.date(2027, 9, 16), {}, so_estadia=True)[0]
        mot = c12.montar_plano([x], self.H)["itens"][0]["motivo"]
        self.assertIn("pela temporada (XXII Congresso Brasileiro do Quadril – CBQ 2027, sazonalidade)", mot)

    # ---------- 5. Aniversário de SP: o período da sazonalidade que é o próprio feriado não vira piso de temporada
    def test_5_aniversario_sp_gatilho_domingo_vai_a_1(self):
        import copy
        from validar_plano import estadia_exigida, estadia_planejada, periodo_temporada
        D = dt.date
        dom = D(2027, 1, 24)
        self.assertIsNotNone(periodo_feriado(CFG, dom))                      # hoje 24/01 é feriado (estadia própria)
        self.assertEqual(estadia_planejada(CFG, dom, 2), (None, None))
        cfg = copy.deepcopy(CFG)
        for f in cfg["feriados"]:
            if f["nome"].startswith("Aniversário de São Paulo"):
                f["fim"] = "2027-01-23"                                      # o gatilho de 01/01 tira o domingo
        self.assertIsNone(periodo_feriado(cfg, dom))
        self.assertIsNone(periodo_temporada(cfg, dom))                       # "noites sex 22 a dom 24/1" é o feriado
        self.assertEqual(estadia_exigida(cfg, dom, None), 1)
        self.assertEqual(estadia_planejada(cfg, dom, 2), (1, None))
        # a temporada que não é feriado segue valendo: pico de julho e CBQ com 2; Carnaval (feriado) com 3
        self.assertEqual(estadia_exigida(cfg, D(2027, 7, 13), None), 2)
        self.assertEqual(estadia_exigida(cfg, D(2027, 9, 16), None), 2)
        self.assertEqual(estadia_exigida(cfg, D(2027, 2, 7), periodo_feriado(cfg, D(2027, 2, 7))), 3)
        v = Validador(cfg, self.H, {}, ordens=ORDENS)
        v.validar([item(quarto="Q7", data="2027-01-24", min_stay=1)])
        self.assertEqual(v.erros, [])

    # ---------- 6. pace.ajustar_tetos no sábado e o sábado órfão no validador
    def test_6_pace_sabado_e_sabado_orfao(self):
        import copy
        import pace
        mx = float(CFG["por_curto"]["Double"]["max"])
        reg = {"date": "2026-11-14", "max_price": "-20", "max_price_type": "percent_base", "min_stay": "1"}
        it = {"tipo": "data", "quarto": "Double", "data": "2026-11-14", "min_price": 2000, "max_price": mx, "motivo": "p",
              "excecao": "dono", "ordem_id": "teste-dono"}
        livre = {"2026-11-13": {"mu_occupancy": "3/6"}, "2026-11-14": {"mu_occupancy": "4/6"}}
        orfao = {"2026-11-13": {"mu_occupancy": "6/6"}, "2026-11-14": {"mu_occupancy": "4/6"}}
        (x,), _ = pace.ajustar_tetos(CFG, [it], {"Double": {"2026-11-14": reg}}, {"Double": livre})
        self.assertEqual(x["min_stay"], 2)                                   # herdada 1 sem órfão: 2 (Regra H)
        (x,), _ = pace.ajustar_tetos(CFG, [it], {"Double": {"2026-11-14": dict(reg, min_stay=None)}}, {"Double": livre})
        self.assertEqual(x["min_stay"], 2)                                   # sem estadia herdada: 2 explícito
        (x,), _ = pace.ajustar_tetos(CFG, [it], {"Double": {"2026-11-14": reg}}, {"Double": orfao})
        self.assertEqual((x["min_stay"], x["orfa"]), (1, "sábado"))
        self.assertEqual(x["orfa_prova"], {"noite_vendidas": 4, "noite_total": 6, "anterior_vendidas": 6,
                                           "anterior_total": 6})
        so = {k: v for k, v in x.items() if k not in ("min_price",)}         # só a estadia (o piso tem as travas dele)
        self.assertEqual(erros([so], hoje=self.H), [])                       # vale com a ordem da escada/faixa
        cfg = copy.deepcopy(CFG)
        cfg["parametros"]["regra_h_beds24"]["orfas"]["ativa"] = False
        v = Validador(cfg, self.H, {}, ordens=ORDENS)
        v.validar([so])
        self.assertTrue(any("desligada" in e for e in v.erros), v.erros)
        (x2,), _ = pace.ajustar_tetos(cfg, [it], {"Double": {"2026-11-14": reg}}, {"Double": orfao})
        self.assertEqual(x2["min_stay"], 2)                                  # regra desligada: sem órfão
        # prova que não fecha (sexta com unidade livre) e --precos que desmente
        e = erros([dict(so, orfa_prova=dict(so["orfa_prova"], anterior_vendidas=5))], hoje=self.H)
        self.assertTrue(any("sábado órfão sem prova" in m for m in e), e)
        self.assertTrue(any("desmente" in m for m in erros([so], ocup("Double", "2026-11-13", 4, 6), hoje=self.H)))
        # sábado órfão pela ordem de 02/11: com excecao 'dono' passa como antes; sem excecao nem prova, não
        o2 = item(quarto="Double", data="2026-11-14", min_stay=1, orfa="sábado", ordem_id="dono-2026-11-02-sabado-orfao")
        e = erros([o2], hoje=self.H)
        self.assertTrue(any("sem excecao 'dono' nem orfa_prova" in m for m in e), e)
        self.assertEqual(erros([dict(o2, excecao="dono")], hoje=self.H), [])
        v = Validador(cfg, self.H, {}, ordens=ORDENS)
        v.validar([dict(o2, excecao="dono")])
        self.assertTrue(v.erros)                                             # com a regra desligada, nem assim
        # o sábado órfão de feriado passa desde 05/11 (dono: "As noites órfãs do feriado, a gente pode abrir"); sem a
        # chave, no pacote (02/01) e no sábado de festa (26/12), não
        self.assertEqual(erros([dict(so, data="2026-11-21")], hoje=self.H), [])
        cfg = copy.deepcopy(CFG)
        cfg["parametros"]["regra_h_beds24"]["orfas"]["em_feriado"] = False
        v = Validador(cfg, self.H, {}, ordens=ORDENS)
        v.validar([dict(so, data="2026-11-21")])
        self.assertTrue(v.erros)
        for d in ("2027-01-02", "2026-12-26"):
            self.assertTrue(any("orfa 'sábado' só num sábado fora de pacote" in m
                                for m in erros([dict(so, data=d)], hoje=self.H)), d)

    # ---------- 7. a ordem da regra do dia de chegada não é exceção "dono" genérica
    def test_7_ordem_regra_nao_e_excecao_generica(self):
        regra = "dono-2026-11-04-estadia-dia-chegada"
        e = erros([item(quarto="Q7", data="2026-11-10", preco=900, price_type="fixed", excecao="dono", ordem_id=regra)],
                  hoje=self.H)
        self.assertTrue(any("regra da estadia pelo dia de chegada" in x for x in e), e)
        self.assertTrue(any("preço fixo" in x for x in e), e)               # e a exceção não vale para o fixo
        self.assertFalse(any("preço fixo" in x for x in erros(
            [item(quarto="Q7", data="2026-11-10", preco=900, price_type="fixed", excecao="dono", ordem_id="teste-dono")],
            hoje=self.H)))
        e = erros([item(quarto="Q7", data="2026-11-14", min_stay=2, check_in="1111111", check_out="1111101",
                        excecao="dono", ordem_id=regra)], hoje=self.H)
        self.assertTrue(any("abre o sábado contra a ordem" in x for x in e), e)
        e = erros([item(quarto="Q7", data="2026-11-19", min_price=600, excecao="dono", ordem_id=regra)], hoje=self.H)
        self.assertTrue(any("regra da estadia pelo dia de chegada" in x for x in e), e)
        self.assertTrue(any("abaixo do piso do período" in x or "limite de" in x for x in e), e)
        # só de estadia com a ordem da regra: sem o erro de "fora da estadia", mas sem abrir exceção contra ela
        e = erros([item(quarto="Q7", data="2026-11-10", min_stay=2, excecao="dono", ordem_id=regra)], hoje=self.H)
        self.assertFalse(any("não serve de exceção" in x for x in e), e)
        self.assertTrue(any("própria regra do dia de chegada" in x for x in e), e)
        # mensagens distintas: não libera estadia x anterior à regra de 04/11
        e = erros([item(quarto="Q7", data="2026-11-09", min_stay=1, excecao="dono",
                        ordem_id="dono-2026-10-22-afrodite-mais-cara")], hoje=self.H)
        self.assertTrue(any("não libera 'estadia'" in x for x in e), e)
        e = erros([item(quarto="Q7", data="2026-11-09", min_stay=1, excecao="dono",
                        ordem_id="dono-2026-11-01-beds24-edicao")], hoje=self.H)
        self.assertTrue(any("anterior à regra de 04/11" in x for x in e), e)
        self.assertFalse(any("não libera 'estadia'" in x for x in e), e)

    # ---------- 8a. payload fatiado: até 70 datas por quarto, D0 e D1 em chamadas próprias
    def test_8a_payload_fatiado(self):
        import contextlib
        import io
        import json as _json
        import validar_plano
        from fatiar_payload import fatiar, gravar_fatias
        h = self.H
        datas = [(h + dt.timedelta(days=k)).isoformat() for k in range(150)]
        q7, vk = CFG["por_curto"]["Q7"]["id"], CFG["por_curto"]["VK7"]["id"]
        pay = {"update_listing_date_overrides": [{"listing_id": q7, "pms": "beds24",
                                                  "overrides": [{"date": d, "min_stay": "2"} for d in reversed(datas)]},
                                                 {"listing_id": vk, "pms": "beds24",
                                                  "overrides": [{"date": datas[1], "min_stay": "1"},
                                                                {"date": datas[5], "min_stay": "2"}]}],
               "delete_listing_date_overrides": [{"listing_id": vk, "pms": "beds24", "overrides": [{"date": datas[9]}]}],
               "update_listing_data": []}
        f = fatiar(CFG, pay, h)
        rot = [(x["ferramenta"][:6], x["quarto"], x["rotulo"], x["datas"]) for x in f]
        self.assertEqual(rot, [("delete", "VK7", "1/1", 1), ("update", "Q7", "D0", 1), ("update", "Q7", "D1", 1),
                               ("update", "VK7", "D1", 1), ("update", "Q7", "1/3", 70), ("update", "Q7", "2/3", 70),
                               ("update", "Q7", "3/3", 8), ("update", "VK7", "1/1", 1)])
        self.assertTrue(all(x["datas"] <= 70 for x in f))
        self.assertEqual(sum(x["datas"] for x in f if x["ferramenta"].startswith("update")), 152)
        self.assertEqual(f[4]["args"]["overrides"][0]["date"], datas[2])       # em ordem de data, sem D0/D1
        with self.assertRaises(ValueError):
            fatiar(CFG, {"update_listing_date_overrides": [{"listing_id": q7, "pms": "beds24", "overrides": [
                {"date": datas[3]}, {"date": datas[3]}]}]}, h)
        tmp = self.tmpdir()
        linhas = gravar_fatias(f, tmp)
        self.assertIn("8 chamadas", linhas[-1])
        idx = _json.load(open(os.path.join(tmp, "fatias.json"), encoding="utf-8"))
        self.assertEqual(len(idx), 8)
        self.assertEqual(set(_json.load(open(idx[4]["arquivo"], encoding="utf-8"))), {"listing_id", "pms", "overrides"})
        # pelo validar_plano --fatias
        plano = os.path.join(tmp, "plano.json")
        with open(plano, "w", encoding="utf-8") as fh:
            _json.dump({"hoje": h.isoformat(), "itens": [item(quarto="Q7", data=d, min_stay=1) for d in
                                                         ("2026-11-05", "2026-11-06", "2026-11-08")]}, fh)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = validar_plano.main([plano, "--hoje", h.isoformat(), "--fatias", os.path.join(tmp, "f2")])
        self.assertEqual(rc, 1)                                              # sexta 06/11 com 1: erro, nada fatiado
        self.assertFalse(os.path.exists(os.path.join(tmp, "f2")))
        with open(plano, "w", encoding="utf-8") as fh:
            _json.dump({"hoje": h.isoformat(), "itens": [item(quarto="Q7", data=d, min_stay=m) for d, m in
                                                         (("2026-11-05", 1), ("2026-11-06", 2), ("2026-11-08", 1))]}, fh)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = validar_plano.main([plano, "--hoje", h.isoformat(), "--fatias", os.path.join(tmp, "f2")])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertEqual([x["rotulo"] for x in _json.load(open(os.path.join(tmp, "f2", "fatias.json")))], ["D0", "D1", "1/1"])

    # ---------- 8b. beds24.editar_lote: confere min_stay_antes, blocos de até 100 faixas, cada bloco relido
    def test_8b_editar_lote_blocos_e_min_stay_antes(self):
        import copy
        import beds24
        estado = {"Q7": {}, "VK7": {}}
        d0 = dt.date(2026, 11, 9)
        plano = []
        for k in range(250):
            q = "Q7" if k % 2 else "VK7"
            ds = (d0 + dt.timedelta(days=k)).isoformat()
            estado[q][ds] = {"numAvail": 3, "minStay": 1, "maxStay": 7, "override": "none"}
            plano.append({"quarto": q, "de": ds, "ate": ds, "min_stay": 2, "min_stay_antes": 1, "motivo": "t"})
        estado["Q7"][plano[1]["de"]]["minStay"] = 3                         # mudou desde o plano: pula
        estado["VK7"][plano[2]["de"]]["minStay"] = 2                        # já no alvo: pula também
        posts, leituras = [], []
        id_q = {v: k for k, v in beds24.ID_DO_CURTO.items()}

        def inventario(_tok, de, ate, quartos=None):
            leituras.append((de, ate))
            return {q: {ds: dict(v) for ds, v in estado[q].items() if de <= ds <= ate} for q in (quartos or estado)}

        def post(_c, corpo, _cab):
            posts.append(sum(len(x["calendar"]) for x in corpo))
            for x in corpo:
                for fx in x["calendar"]:
                    if len(posts) == 2 and fx["from"] == plano[150]["de"]:
                        continue                                            # o Beds24 "não gravou" uma faixa
                    estado[id_q[x["roomId"]]][fx["from"]]["minStay"] = fx["minStay"]
            return [{"success": True}]
        orig = (beds24.inventario, beds24._post, beds24.token_escrita, beds24.token_de_acesso)
        beds24.inventario, beds24._post = inventario, post
        beds24.token_escrita = beds24.token_de_acesso = lambda: "x"
        try:
            sim = beds24.editar_lote(copy.deepcopy(plano), aplicar=False)
            self.assertEqual((sim["a_gravar"], sim["n_blocos"], len(sim["pulados"])), (248, 3, 2))
            self.assertEqual(posts, [])
            leituras.clear()
            r = beds24.editar_lote(copy.deepcopy(plano), aplicar=True)
        finally:
            beds24.inventario, beds24._post, beds24.token_escrita, beds24.token_de_acesso = orig
        self.assertEqual(posts, [100, 100, 48])
        self.assertEqual(len(leituras), 1 + 3)                               # antes + uma releitura por bloco
        self.assertEqual(sorted(p["por_que"].split(" ")[0] for p in r["pulados"]), ["já", "minStay"])
        self.assertEqual(estado["Q7"][plano[1]["de"]]["minStay"], 3)         # o pulado ficou como estava
        self.assertEqual([b["faixas"] for b in r["blocos"]], [100, 100, 48])
        self.assertEqual(len(r["erros"]), 1)
        self.assertIn(plano[150]["de"], r["erros"][0])
        self.assertEqual(r["conferidos"], 247)
        # bloco com erro de gravação para o lote
        def post_falha(*a, **k):
            raise beds24.ErroBeds24("HTTP 500")
        beds24.inventario, beds24._post = inventario, post_falha
        beds24.token_escrita = beds24.token_de_acesso = lambda: "x"
        try:
            r = beds24.editar_lote([dict(plano[3], min_stay_antes=2)], aplicar=True)
        finally:
            beds24.inventario, beds24._post, beds24.token_escrita, beds24.token_de_acesso = orig
        self.assertEqual((r["parou_no_bloco"], r["resposta_ok"]), (1, False))

    # ---------- 8c. lotes de estadia: por pousada, urgente (até D14) e os demais por quarto
    def test_8c_lotes_estadia_urgente_e_por_quarto(self):
        import calendario_12m as c12
        av = self.av
        inv = {"Q7": {"2026-11-09": av(3), "2026-11-23": av(3), "2026-11-30": av(3)},
               "Double": {"2026-11-16": av(3), "2026-12-07": av(3)},
               "VK2": {"2026-11-13": av(2, 1), "2026-11-27": av(2, 1)}}
        cl = c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 5), dt.date(2026, 12, 31), ordens=ORDENS_FIXAS)
        lotes = c12.lotes_estadia(CFG, cl, self.H)
        self.assertEqual(list(lotes), ["recanto_urgente", "recanto_Double", "recanto_Q7", "villa_urgente", "villa_VK2"])
        self.assertEqual(sorted(i["de"] for i in lotes["recanto_urgente"]), ["2026-11-09", "2026-11-16"])
        self.assertEqual([i["de"] for i in lotes["recanto_Q7"]], ["2026-11-23", "2026-11-30"])
        self.assertEqual([i["de"] for i in lotes["recanto_Double"]], ["2026-12-07"])
        self.assertEqual([i["de"] for i in lotes["villa_urgente"]], ["2026-11-13"])
        self.assertEqual([i["de"] for i in lotes["villa_VK2"]], ["2026-11-27"])
        self.assertEqual(sum(len(v) for v in lotes.values()), len(c12.lote_estadia_dia_chegada(cl)))

    # ---------- 9. Afrodite: quartas seguem a regra do dia (dono 05/11 abriu a saída de sexta); o mecanismo de espera
    def test_9_afrodite_quartas_seguem_a_regra_e_mecanismo_de_espera(self):
        """Dono 05/11 ("Isso, pode abrir Afrodite, saída de sexta"): a chave aguardando_dono saiu e as quartas da
        Afrodite seguem a regra do dia (2 noites, qua→sex). O mecanismo de espera continua: com a chave, a noite nem
        sobe nem desce e o validador não acusa."""
        import copy
        import calendario_12m as c12
        from comum import aguardando_dono
        from validar_plano import estadia_planejada
        n, av = self.noite, self.av
        D = dt.date
        qua = D(2026, 11, 11)
        self.assertNotIn("aguardando_dono", CFG["parametros"]["estadia_por_dia_chegada"])
        self.assertIsNone(aguardando_dono(CFG, "Afrodite", qua))
        self.assertEqual(estadia_planejada(CFG, qua, 1, quarto="Afrodite"), (2, None))
        self.assertEqual(estadia_planejada(CFG, qua, 3, quarto="Afrodite"), (3, None))     # "no mínimo 2"
        cal = {f"2026-11-{d:02d}": n(1, "-1", num_bookings="0") for d in range(9, 15)}
        r = {x["data"]: x for x in c12.comparar(CFG, "Afrodite", cal, D(2026, 11, 9), D(2026, 11, 13), {}, so_estadia=True,
                                                regras={})}
        self.assertEqual(sorted(k for k, x in r.items() if "item" in x), ["2026-11-09", "2026-11-11", "2026-11-13"])
        self.assertEqual(r["2026-11-11"]["item"]["min_stay"], 2)                       # quarta 1 -> 2
        cal["2026-11-12"] = n(1, "-1", num_bookings="1")                                # quinta vendida: quarta órfã
        r = {x["data"]: x for x in c12.comparar(CFG, "Afrodite", cal, qua, qua, {}, so_estadia=True, regras={})}
        self.assertIn("noite órfã", r["2026-11-11"]["info"][0])
        inv = {"Afrodite": {"2026-11-09": av(1), "2026-11-11": av(1), "2026-11-12": av(1), "2026-11-13": av(1)}}
        cl = c12.classificar_beds24(CFG, inv, D(2026, 11, 9), D(2026, 11, 13))[0]
        self.assertEqual([(s["data"], s["alvo"]) for s in cl["estadia_dia_chegada"]],
                         [("2026-11-09", 2), ("2026-11-11", 2), ("2026-11-13", 2)])
        self.assertTrue(erros([item(quarto="Afrodite", data="2026-11-11", min_stay=1)], hoje=self.H))
        self.assertEqual(erros([item(quarto="Afrodite", data="2026-11-11", min_stay=2)], hoje=self.H), [])
        # o mecanismo de espera segue disponível para uma decisão pendente do dono
        cfg = copy.deepcopy(CFG)
        cfg["parametros"]["estadia_por_dia_chegada"]["aguardando_dono"] = {"Afrodite": ["qua"], "motivo": "teste"}
        self.assertEqual(aguardando_dono(cfg, "Afrodite", qua), "teste")
        self.assertEqual(estadia_planejada(cfg, qua, 1, quarto="Afrodite"), (None, None))
        self.assertEqual(estadia_planejada(cfg, qua, 1, quarto="Q7"), (2, None))
        v = Validador(cfg, self.H, {}, ordens=ORDENS)
        v.validar([item(quarto="Afrodite", data="2026-11-11", min_stay=1)])
        self.assertEqual(v.erros, [])
        x = c12.comparar(cfg, "Afrodite", {"2026-11-11": n(1, "-1", num_bookings="0")}, qua, qua, {}, so_estadia=True)[0]
        self.assertIn("aguardando o dono (teste)", x["info"][0])


class TestDecisoes0511AfroditeSextaOrfasFeriado(unittest.TestCase):
    """Dono 05/11/2026 ~12:05 BRT: "Isso, pode abrir Afrodite, saída de sexta. As faixas por dia, eu acho que está dentro
    do escopo por enquanto. As noites órfãs do feriado, a gente pode abrir." (ordem
    dono-2026-11-05-afrodite-sexta-orfas-feriado). (a) noite órfã pela seguinte em feriado e véspera, nunca em pacote;
    (b) sábado órfão em feriado; (c) dia isolado de feriado com 1 aceito; (d) sexta da Afrodite com a saída aberta no
    Beds24 e no PriceLabs por data; (e) quartas da Afrodite pela regra (test_9 da revisão de 05/11)."""

    H = date(2026, 11, 5)
    LIDO = "2026-11-05T15:00:00+00:00"
    OID = "dono-2026-11-05-afrodite-sexta-orfas-feriado"

    @staticmethod
    def noite(ms, mu, preco="2500", **kw):
        return dict({"min_price": preco, "min_stay": str(ms), "price": preco, "mu_occupancy": mu}, **kw)

    @staticmethod
    def av(n, ms=2, ov="none"):
        return {"numAvail": n, "minStay": ms, "maxStay": 7, "override": ov}

    # ---------- dados e ordem
    def test_0_quartos_e_ordem(self):
        from ordens import ordem_valida
        P = CFG["parametros"]
        self.assertTrue(P["estadia_por_dia_chegada"]["orfa_em_feriado"])
        self.assertTrue(P["regra_h_beds24"]["orfas"]["em_feriado"])
        self.assertNotIn("Afrodite", P["regra_h_beds24"]["sexta_override_por_quarto"])
        self.assertEqual(P["regra_h_beds24"]["sexta_reaberta_por_quarto"], {"Afrodite": "noCheckOut"})
        self.assertNotIn("aguardando_dono", P["estadia_por_dia_chegada"])
        ords = config_de_teste.carregar_ordens()       # noites de 19 a 23/11 fixas (operação de 16/11 nelas)
        o = ords[self.OID]
        self.assertEqual((o["tipo"], o["data"], o["de"], o["ate"]), ("regra", "2026-11-05", "2026-11-05", "2099-12-31"))
        self.assertEqual(o["libera"], ["beds24_inventario", "chegada_saida_afrodite_sexta", "estadia_1_orfa_feriado"])
        self.assertEqual(len(o["quartos"]), 7)
        self.assertTrue(o["texto"].startswith("Isso, pode abrir Afrodite, saída de sexta."))
        self.assertTrue(ordem_valida(ords, self.OID, "VK7", dt.date(2026, 11, 19)))
        for antiga in ("dono-2026-11-01-beds24-semana-afrodite-vk7", "dono-2026-11-01-afrodite-sextas-feriado"):
            self.assertEqual(ords[antiga]["substituida_em_parte"][0]["por"], self.OID)   # marcada, não apagada

    # ---------- (a) noite órfã pela seguinte em feriado e véspera
    def test_a_orfa_de_feriado_plano_lote_e_validador(self):
        import copy
        import calendario_12m as c12
        from comum import orfa_permitida
        n, av = self.noite, self.av
        D = dt.date
        self.assertTrue(orfa_permitida(CFG, D(2026, 11, 19)))                          # véspera da Consciência Negra
        self.assertFalse(orfa_permitida(CFG, D(2026, 12, 30)))                         # pacote do Ano Novo
        self.assertFalse(orfa_permitida(CFG, D(2026, 12, 24)))                         # pacote do Natal
        # King Spa 7 e Panorâmica II em 19/11 (20/11 esgotado): desce a 1 no plano do PriceLabs, também só de estadia
        for q, u in (("VK7", 7), ("Q2", 2)):
            inv = {"2026-11-18": av(u - 1), "2026-11-19": av(1), "2026-11-20": av(0)}
            cal = {"2026-11-19": n(2, f"{u - 1}/{u}"), "2026-11-20": n(2, f"{u}/{u}")}
            for so in (True, False):
                x = c12.comparar(CFG, q, cal, D(2026, 11, 19), D(2026, 11, 19), {}, so_estadia=so, inv=inv,
                                 lido_em=self.LIDO)[0]
                self.assertEqual((x["item"]["min_stay"], x["item"]["orfa"], x["tipo_estadia"]), (1, "seguinte", "órfã"))
                self.assertEqual(x["item"]["orfa_prova"]["fonte"], "beds24")
            plano = c12.montar_plano([x], self.H)
            self.assertIn("Noite órfã em feriado (Consciência Negra", plano["itens"][0]["motivo"])
            self.assertEqual(erros(plano["itens"], hoje=self.H), [])
            # o lote do Beds24 decide igual (mesma fonte)
            cl = c12.classificar_beds24(CFG, {q: inv}, D(2026, 11, 19), D(2026, 11, 19))[0]
            self.assertEqual(cl["estadia_dia_chegada"], [{"data": "2026-11-19", "min_stay": 2, "alvo": 1, "orfa": "seguinte",
                                                          "feriado": "Consciência Negra"}])
        # a noite seguinte reabriu: a estadia volta à do feriado pelo plano completo; o plano só de estadia lista a falta
        # sem item e o lote do Beds24 não mexe (não desfaz liberação de feriado dada pelo dono); acima dela fica
        inv = {"2026-11-19": av(1, 1), "2026-11-20": av(2)}
        cal = {"2026-11-19": n(1, "6/7"), "2026-11-20": n(2, "5/7")}
        x = c12.comparar(CFG, "VK7", cal, D(2026, 11, 19), D(2026, 11, 19), {}, so_estadia=True, inv=inv)[0]
        self.assertNotIn("item", x)
        self.assertIn("fora do plano só de estadia", x["falta"][0])
        x = c12.comparar(CFG, "VK7", cal, D(2026, 11, 19), D(2026, 11, 19), {}, inv=inv)[0]
        self.assertEqual((x["item"]["min_stay"], x["tipo_estadia"]), (2, "sobe"))
        cl = c12.classificar_beds24(CFG, {"VK7": inv}, D(2026, 11, 19), D(2026, 11, 19))[0]
        self.assertEqual(cl["estadia_dia_chegada"], [])
        self.assertEqual(c12.comparar(CFG, "VK7", dict(cal, **{"2026-11-19": n(3, "6/7")}), D(2026, 11, 19),
                                      D(2026, 11, 19), {}, so_estadia=True, inv=dict(inv, **{"2026-11-19": av(1, 3)})), [])
        # pacote nunca: 30/12 livre com 31/12 esgotado fica com a estadia do pacote
        pac = {"2026-12-30": n(2, "3/7"), "2026-12-31": n(2, "7/7")}
        r = c12.comparar(CFG, "VK7", pac, D(2026, 12, 30), D(2026, 12, 30), {}, so_estadia=True)
        self.assertFalse(any("item" in x for x in r))
        e = erros([item(quarto="VK7", data="2026-12-30", min_stay=1, orfa="seguinte",
                        orfa_prova={"noite_vendidas": 3, "noite_total": 7, "seguinte_vendidas": 7, "seguinte_total": 7})],
                  hoje=self.H)
        self.assertTrue(any("noite órfã (dono 04/11) só" in m for m in e), e)
        # sem a chave de 05/11 volta o comportamento de 04/11 (feriado fora)
        cfg = copy.deepcopy(CFG)
        cfg["parametros"]["estadia_por_dia_chegada"]["orfa_em_feriado"] = False
        inv = {"2026-11-19": av(1), "2026-11-20": av(0)}
        self.assertEqual(c12.comparar(cfg, "VK7", {"2026-11-19": n(2, "6/7"), "2026-11-20": n(2, "7/7")},
                                      D(2026, 11, 19), D(2026, 11, 19), {}, so_estadia=True, inv=inv), [])

    def test_a_pace_ajustar_tetos_orfa_de_feriado(self):
        import pace
        mx = float(CFG["por_curto"]["VK7"]["max"])
        reg = {"date": "2026-11-19", "max_price": "-20", "max_price_type": "percent_base", "min_stay": "2"}
        it = {"tipo": "data", "quarto": "VK7", "data": "2026-11-19", "min_price": 2100, "max_price": mx, "motivo": "p"}
        cals = {"VK7": {"2026-11-19": {"mu_occupancy": "5/7"}, "2026-11-20": {"mu_occupancy": "7/7"}}}
        (x,), apagar = pace.ajustar_tetos(CFG, [it], {"VK7": {"2026-11-19": reg}}, cals)
        self.assertEqual(len(apagar), 1)
        self.assertEqual((x["min_stay"], x["orfa"], x["orfa_prova"]["seguinte_vendidas"]), (1, "seguinte", 7))

    # ---------- (b) sábado órfão em feriado
    def test_b_sabado_orfao_de_feriado(self):
        import copy
        import calendario_12m as c12
        n, av = self.noite, self.av
        D = dt.date
        f = "noCheckInOrCheckOut"
        # King Spa 7 e King Spa 2 em 21/11 (sexta 20/11 esgotada, sábado livre): entrada do sábado aberta e estadia 1
        inv = {"VK7": {"2026-11-20": av(0), "2026-11-21": av(2, 2, f)},
               "VK2": {"2026-11-20": av(0), "2026-11-21": av(1, 2, f)}}
        cl = {x["quarto"]: x for x in c12.classificar_beds24(CFG, inv, D(2026, 11, 20), D(2026, 11, 21))}
        for q in ("VK7", "VK2"):
            self.assertEqual([(s["data"], s["troca"]) for s in cl[q]["sabados_fora_da_regra"]], [("2026-11-21", "noCheckOut")])
            self.assertEqual(cl[q]["orfas_estadia"], [{"data": "2026-11-21", "min_stay": 2, "alvo": 1, "lado": "sábado"}])
            self.assertEqual(cl[q]["sabados_estadia_abaixo"], [])
        # com 1 no sábado órfão de feriado: não é falta no Beds24 nem no plano de 12 meses
        inv["VK7"]["2026-11-21"] = av(2, 1, "noCheckOut")
        cl = {x["quarto"]: x for x in c12.classificar_beds24(CFG, inv, D(2026, 11, 20), D(2026, 11, 21))}
        self.assertEqual((cl["VK7"]["sabados_estadia_abaixo"], cl["VK7"]["orfas_estadia"]), ([], []))
        cal = {"2026-11-20": n(2, "7/7"), "2026-11-21": n(1, "5/7"), "2026-11-22": n(1, "1/7")}
        x = {y["data"]: y for y in c12.comparar(CFG, "VK7", cal, D(2026, 11, 21), D(2026, 11, 21), ORDENS_FIXAS,
                                                so_estadia=True)}["2026-11-21"]
        self.assertEqual(x["falta"], [])
        self.assertIn("sábado órfão", x["info"][0])
        self.assertIn("feriado (Consciência Negra), dono 05/11", x["info"][0])
        self.assertIsNotNone(c12.prova_sabado_orfao(CFG, "VK7", D(2026, 11, 21), cal))
        # validador: pela ordem de 02/11 com excecao "dono" e pela prova
        o2 = item(quarto="VK7", data="2026-11-21", min_stay=1, orfa="sábado", excecao="dono",
                  ordem_id="dono-2026-11-02-sabado-orfao")
        # verificação de 05/11: em feriado a exceção do dono sozinha não basta (sem prova de que a sexta esgotou)
        self.assertTrue(erros([o2], hoje=self.H))
        prova0 = {"noite_vendidas": 5, "noite_total": 7, "anterior_vendidas": 7, "anterior_total": 7}
        self.assertEqual(erros([dict(o2, orfa_prova=prova0)], hoje=self.H), [])
        prova = {"noite_vendidas": 5, "noite_total": 7, "anterior_vendidas": 7, "anterior_total": 7}
        self.assertEqual(erros([item(quarto="VK7", data="2026-11-21", min_stay=1, orfa="sábado", orfa_prova=prova)],
                               hoje=self.H), [])
        # nunca no sábado de festa (26/12, exceção própria) nem no pacote (02/01)
        for d in ("2026-12-26", "2027-01-02"):
            self.assertIsNone(c12.prova_sabado_orfao(CFG, "VK7", D.fromisoformat(d),
                                                     {(D.fromisoformat(d) - dt.timedelta(days=1)).isoformat(): n(2, "7/7"),
                                                      d: n(1, "5/7")}), d)
            self.assertTrue(erros([dict(o2, data=d)], hoje=self.H), d)
        inv = {"VK7": {"2026-12-25": av(0), "2026-12-26": av(2, 1, "none")}}
        cl = c12.classificar_beds24(CFG, inv, D(2026, 12, 25), D(2026, 12, 26))[0]
        self.assertEqual(cl["sabados_estadia_abaixo"], ["2026-12-26"])
        # sem a chave de 05/11: o sábado de feriado com 1 volta a ser falta
        cfg = copy.deepcopy(CFG)
        cfg["parametros"]["regra_h_beds24"]["orfas"]["em_feriado"] = False
        v = Validador(cfg, self.H, {}, ordens=ORDENS)
        v.validar([o2])
        self.assertTrue(v.erros)

    # ---------- (c) dia isolado de feriado com 1: informação aceita
    def test_c_dia_isolado_de_feriado(self):
        import calendario_12m as c12
        n, av = self.noite, self.av
        D = dt.date
        # Panorâmica I (Double) e King Spa 2 em 19/11, entre 18/11 e 20/11 esgotados, com estadia 1
        for q, u in (("Double", 6), ("VK2", 2)):
            inv = {"2026-11-18": av(0), "2026-11-19": av(1, 1), "2026-11-20": av(0)}
            cal = {"2026-11-18": n(1, f"{u}/{u}"), "2026-11-19": n(1, f"{u - 1}/{u}"), "2026-11-20": n(2, f"{u}/{u}")}
            for so in (True, False):
                x = c12.comparar(CFG, q, cal, D(2026, 11, 19), D(2026, 11, 19), {}, so_estadia=so, inv=inv,
                                 lido_em=self.LIDO)[0]
                self.assertEqual(x["falta"], [], (q, so))
                self.assertIn("dia órfão", x["info"][0])
                self.assertNotIn("item", x)
            cl = c12.classificar_beds24(CFG, {q: inv}, D(2026, 11, 19), D(2026, 11, 19))[0]
            self.assertEqual(cl["estadia_dia_chegada"], [])
            self.assertEqual(erros([item(quarto=q, data="2026-11-19", min_stay=1, orfa="seguinte",
                                         orfa_prova={"fonte": "beds24", "unidades": u, "noite_numAvail": 1,
                                                     "seguinte_numAvail": 0, "lido_em": self.LIDO})], hoje=self.H), [])
        # o recálculo também não acusa (ler_recalculo.dia_isolado)
        from ler_recalculo import dia_isolado
        self.assertTrue(dia_isolado({"2026-11-18": n(1, "2/2"), "2026-11-19": n(1, "1/2"), "2026-11-20": n(2, "2/2")},
                                    "2026-11-19", 2))

    # ---------- (d) sexta da Afrodite: entrada e saída abertas
    def test_d_sexta_da_afrodite_pricelabs_por_data(self):
        import calendario_12m as c12
        n = self.noite
        D = dt.date
        sex = D(2026, 11, 13)
        cal = {"2026-11-13": n(2, "-1", num_bookings="0"), "2026-11-14": n(2, "-1", num_bookings="0")}
        reg = {"date": "2026-11-13", "price": "10", "price_type": "percent", "min_price": "-5", "min_stay": "2",
               "check_in_check_out_enabled": "1", "check_in": "1111111", "check_out": "1111011", "reason": "motor"}
        for so in (True, False):
            x = c12.comparar(CFG, "Afrodite", cal, sex, sex, {}, so_estadia=so, regras={"2026-11-13": reg})[0]
            self.assertEqual({k: x["item"][k] for k in ("check_in", "check_out")}, {"check_in": "1111111", "check_out": "1111111"})
            self.assertNotIn("min_stay", x["item"])                                      # só a chegada/saída
            self.assertTrue(x["item"]["manter_reason"])                                  # o reason do motor fica
        plano = c12.montar_plano([x], self.H)
        it = plano["itens"][0]
        self.assertTrue(it["motivo"].startswith("Dono 05/11 ('Isso, pode abrir Afrodite, saída de sexta')"))
        self.assertEqual(erros(plano["itens"], hoje=self.H), [])
        ov = montar_payload(CFG, plano["itens"])["update_listing_date_overrides"][0]["overrides"][0]
        self.assertEqual(ov, {"date": "2026-11-13", "check_in_check_out_enabled": "1", "check_in": "1111111",
                              "check_out": "1111111"})
        # o resto da máscara e o check_in ficam como estavam
        x = c12.comparar(CFG, "Afrodite", cal, sex, sex, {}, so_estadia=True,
                         regras={"2026-11-13": dict(reg, check_in="1111101", check_out="0101001")})[0]
        self.assertEqual((x["item"]["check_in"], x["item"]["check_out"]), ("1111101", "0101101"))
        # junto com a estadia (sexta com 1 -> 2): um item só, motivo com as duas coisas
        x = c12.comparar(CFG, "Afrodite", dict(cal, **{"2026-11-13": n(1, "-1", num_bookings="0")}), sex, sex, {},
                         so_estadia=True, regras={"2026-11-13": reg})[0]
        self.assertEqual((x["item"]["min_stay"], x["item"]["check_out"]), (2, "1111111"))
        mot = c12.montar_plano([x], self.H)["itens"][0]["motivo"]
        self.assertIn("chegada de sex", mot)
        self.assertIn("saída de sexta aberta (dono 05/11)", mot)
        # saída já aberta, regra sem chegada/saída, outro quarto, ou chegada/saída desligada: nada
        for regras, q in (({"2026-11-13": dict(reg, check_out="1111111")}, "Afrodite"),
                          ({"2026-11-13": {"date": "2026-11-13", "min_stay": "2"}}, "Afrodite"),
                          ({"2026-11-13": dict(reg, check_in_check_out_enabled="0")}, "Afrodite"),
                          ({"2026-11-13": reg}, "Q7")):
            r = c12.comparar(CFG, q, {"2026-11-13": n(2, "1/7"), "2026-11-14": n(2, "1/7")} if q == "Q7" else cal,
                             sex, sex, {}, so_estadia=True, regras=regras)
            self.assertFalse(any("check_out" in (y.get("item") or {}) for y in r), (q, regras))
        # sem --regras: a máscara do recálculo, quando vier como máscara ("-1" = nada)
        x = c12.comparar(CFG, "Afrodite", dict(cal, **{"2026-11-13": n(2, "-1", num_bookings="0", check_in="1111111",
                                                                       check_out="1111011")}), sex, sex, {}, so_estadia=True)
        self.assertEqual(x[0]["item"]["check_out"], "1111111")
        self.assertEqual(c12.comparar(CFG, "Afrodite", dict(cal, **{"2026-11-13": n(2, "-1", num_bookings="0",
                                                                                    check_out="-1")}),
                                      sex, sex, {}, so_estadia=True), [])
        # verificação de 05/11: regra por data sem máscara (ou sem --regras) e o padrão do anúncio fechando sexta e sábado
        # (1111001) no recálculo: abre a sexta nos dois campos
        cal2 = dict(cal, **{"2026-11-13": n(2, "-1", num_bookings="0", check_in="1111001", check_out="1111001")})
        for regras in ({"2026-11-13": {"date": "2026-11-13", "min_stay": "2", "reason": "Estadia por dia de chegada"}}, None):
            x = c12.comparar(CFG, "Afrodite", cal2, sex, sex, {}, so_estadia=True, regras=regras)[0]
            self.assertEqual((x["item"]["check_in"], x["item"]["check_out"]), ("1111101", "1111101"))
            self.assertEqual(erros(c12.montar_plano([x], self.H)["itens"], hoje=self.H), [])
        # regra só de chegada/saída (sem preço): o reason novo entra (o antigo dizia "saída de sexta segue fechada")
        so_masc = {"date": "2026-11-13", "check_in_check_out_enabled": "1", "check_in": "1111111", "check_out": "1111011",
                   "reason": "Dono 01/11: chegada liberada na sexta da Afrodite; saída de sexta e sábado segue fechada"}
        x = c12.comparar(CFG, "Afrodite", cal, sex, sex, {}, so_estadia=True, regras={"2026-11-13": so_masc})[0]
        self.assertNotIn("manter_reason", x["item"])
        # get_listing_prices com erro (LISTING_NO_DATA) não vale como estadia efetiva
        import tempfile, json
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({"success": True, "data": {"error": "Listing data does not exist in PriceLabs",
                                                 "error_status": "LISTING_NO_DATA"}}, fh)
        with self.assertRaises(SystemExit):
            c12.ler_efetiva(fh.name)
        # pacote (sexta 25/12 e 01/01): a chegada/saída é a do pacote
        for d in ("2026-12-25", "2027-01-01"):
            dd = D.fromisoformat(d)
            r = c12.comparar(CFG, "Afrodite", {d: n(2, "-1", num_bookings="0")}, dd, dd, {}, so_estadia=True,
                             regras={d: dict(reg, date=d)})
            self.assertFalse(any("check_out" in (y.get("item") or {}) for y in r), d)

    def test_d_sexta_da_afrodite_validador_e_pace(self):
        import pace
        sexta = {"tipo": "data", "quarto": "Afrodite", "data": "2026-11-13", "motivo": "t"}
        # aberta passa; fechar de novo só com ordem do dono mais nova que a de 05/11
        self.assertEqual(erros([dict(sexta, check_in="1111111", check_out="1111111")], hoje=self.H), [])
        fecha = dict(sexta, check_in="1111111", check_out="1111011")
        self.assertTrue(any("não é sábado" in m for m in erros([fecha], hoje=self.H)))
        for antiga in ("dono-2026-11-01-afrodite-sextas-feriado", "dono-2026-11-01-beds24-semana-afrodite-vk7"):
            e = erros([dict(fecha, excecao="dono", ordem_id=antiga)], hoje=self.H)
            self.assertTrue(any("contra a ordem do dono de 05/11" in m for m in e), (antiga, e))
        self.assertEqual(erros([dict(fecha, excecao="dono", ordem_id="teste-dono-estadia-nova")], hoje=self.H), [])
        # outros quartos e a chegada da sexta: como antes (fechar só com excecao 'dono'); sábado aberto segue barrado
        self.assertEqual(erros([dict(fecha, quarto="Q7", excecao="dono", ordem_id="dono-2026-11-01-afrodite-sextas-feriado")],
                               hoje=self.H), [])
        sab = dict(sexta, data="2026-11-14", min_stay=2, check_in="1111111", check_out="1111111")
        self.assertTrue(any("abre o sábado" in m for m in erros([sab], hoje=self.H)))
        # pacote: 01/01 (sexta) com a chegada fechada segue pela ordem dos pacotes
        self.assertEqual(erros([dict(sexta, data="2027-01-01", check_in="1111011", check_out="1111111", excecao="dono",
                                     ordem_id="dono-2026-11-03-festas-pacotes")], hoje=self.H), [])
        # a ordem de 05/11 é regra aplicada por script: não vira exceção "dono" genérica
        e = erros([item(quarto="Afrodite", data="2026-11-10", preco=900, price_type="fixed", excecao="dono",
                        ordem_id=self.OID)], hoje=self.H)
        self.assertTrue(any("regra da saída de sexta da Afrodite e das órfãs de feriado" in m for m in e), e)
        # manter_reason vale em item sem preço, piso nem teto; com piso, não
        self.assertEqual(erros([dict(sexta, check_in="1111111", check_out="1111111", manter_reason=True)], hoje=self.H), [])
        self.assertTrue(any("manter_reason só" in m for m in erros(
            [dict(sexta, check_out="1111111", min_price=2500, manter_reason=True)], hoje=self.H)))
        # pace: a regra apagada trazia a saída de sexta fechada; o item regrava com a sexta aberta
        mx = float(CFG["por_curto"]["Afrodite"]["max"])
        reg = {"date": "2026-11-13", "max_price": "-20", "max_price_type": "percent_base", "min_stay": "2",
               "check_in": "1111111", "check_out": "1111011"}
        it = {"tipo": "data", "quarto": "Afrodite", "data": "2026-11-13", "min_price": 2500, "max_price": mx, "motivo": "p"}
        (x,), _ = pace.ajustar_tetos(CFG, [it], {"Afrodite": {"2026-11-13": reg}})
        self.assertEqual((x["check_in"], x["check_out"]), ("1111111", "1111111"))
        # numa quinta, a máscara herdada fica como está
        (y,), _ = pace.ajustar_tetos(CFG, [dict(it, data="2026-11-12")], {"Afrodite": {"2026-11-12": dict(reg, date="2026-11-12")}})
        self.assertEqual(y["check_out"], "1111011")


class TestRevisao12m(unittest.TestCase):
    def test_devida_e_meses(self):
        import datetime as dt
        import revisao_12m as r
        self.assertTrue(r.devida(dt.date(2026, 10, 21), {"revisoes": []})[0])
        h = {"revisoes": [{"hoje": "2026-10-21", "linhas": []}]}
        self.assertFalse(r.devida(dt.date(2026, 11, 4), h)[0])     # 14 dias
        self.assertTrue(r.devida(dt.date(2026, 11, 5), h)[0])      # 15 dias
        m = r.meses(dt.date(2026, 10, 21))
        self.assertEqual((m[0], m[-1], len(m)), ("2026-10", "2027-10", 13))


class TestOrdemRecanto(unittest.TestCase):
    def test_faixa(self):
        import datetime as dt
        import ordem_recanto as o
        d = dt.date(2027, 5, 4)   # terça comum
        f = o.faixa(CFG, d, {"price": "1232"}, {"price": "1302"}, {"price": "1613", "min_price": "1232"})
        self.assertTrue(f["fora"])
        self.assertGreaterEqual(f["teto"], f["piso"])
        self.assertTrue(1232 <= f["teto"] <= 1302)
        f = o.faixa(CFG, d, {"price": "1232"}, {"price": "1302"}, {"price": "1290", "min_price": "1232"})
        self.assertFalse(f["fora"])
        p = o.montar_plano([{"data": "2027-05-04", "quarto": "Q2", "moinhos": 1232, "panoramica_1": 1302, "panoramica_2": 1613,
                             "piso": 1232, "teto": 1284}], dt.date(2026, 10, 21))
        v = Validador(CFG, dt.date(2026, 10, 21))
        v.validar(p["itens"])
        self.assertEqual(v.erros, [])


class TestOrdemAfrodite(unittest.TestCase):
    def test_afrodite_mais_cara(self):
        import datetime as dt
        import ordem_recanto as o
        g = o.faixa_afrodite(CFG, dt.date(2027, 5, 4), {"price": "1232"}, {"price": "2235"}, 1300, {"price": "1500"})
        self.assertTrue(g["fora"])
        self.assertGreaterEqual(g["piso"], round(2235 * 1.20))
        # dono 27/10: de domingo a quinta 20% acima da mais cara das outras
        g = o.faixa_afrodite(CFG, dt.date(2027, 5, 4), {"price": "1232"}, {"price": "1288"}, 1274, {"price": "1500"})
        self.assertTrue(g["fora"])
        self.assertEqual(g["piso"], round(1288 * 1.20))
        g = o.faixa_afrodite(CFG, dt.date(2027, 5, 4), {"price": "1232"}, {"price": "1288"}, 1274, {"price": "1560"})
        self.assertFalse(g["fora"])

    def test_afrodite_respeita_excecao_do_dono(self):
        import copy
        import datetime as dt
        import ordem_recanto as o
        cfg = copy.deepcopy(CFG)
        cfg["limites_seguranca"]["excecoes_dono"] = [{"quarto": "Afrodite", "de": "2026-10-26", "ate": "2026-11-08", "limite": 800}]
        g = o.faixa_afrodite(cfg, dt.date(2026, 11, 3), {"price": "739"}, {"price": "755"}, 747, {"price": "800"})
        self.assertEqual(g["piso"], round(755 * 1.20))

    def test_afrodite_fim_de_semana_e_feriado(self):
        import datetime as dt
        import ordem_recanto as o
        sab = dt.date(2027, 5, 8)
        # fim de semana fora de feriado: 5% basta; acima da faixa do mercado vai teto de R$ 1.800 ÷ 0,59
        g = o.faixa_afrodite(CFG, sab, {"price": "2018"}, {"price": "2028"}, 1900, {"price": "3523"})
        self.assertTrue(g["fora"])
        self.assertEqual(g["teto"], round(1800 / 0.59))
        self.assertEqual(g["piso"], round(1600 / 0.59))
        g = o.faixa_afrodite(CFG, sab, {"price": "2018"}, {"price": "2028"}, 1900, {"price": "2969"})
        self.assertFalse(g["fora"])
        # a ordem vence a faixa: outra suíte cara, o teto não fica abaixo do piso da ordem
        g = o.faixa_afrodite(CFG, sab, {"price": "2018"}, {"price": "3100"}, 1900, {"price": "3600"})
        self.assertGreaterEqual(g["teto"], round(3100 * 1.05))
        # feriado (Réveillon): 5%, sem teto de fim de semana
        g = o.faixa_afrodite(CFG, dt.date(2026, 12, 31), {"price": "3190"}, {"price": "3789"}, 3000, {"price": "4369"})
        self.assertFalse(g["fora"])
        self.assertIsNone(g["teto"])
        p = o.montar_plano([{"data": "2027-05-08", "quarto": "Afrodite", **o.faixa_afrodite(
            CFG, sab, {"price": "2018"}, {"price": "2028"}, 1900, {"price": "3523"})}], dt.date(2027, 5, 1))
        self.assertEqual(p["itens"][0]["max_price"], round(1800 / 0.59))
        # 30/10: o teto do fds vale só até hoje + 95 dias (a faixa é do mercado de out/26); fora dele, só a ordem
        hoje = dt.date(2026, 10, 30)
        self.assertEqual(o.horizonte_teto_fds(CFG, hoje), dt.date(2027, 2, 2))
        g = o.faixa_afrodite(CFG, sab, {"price": "2018"}, {"price": "2028"}, 1900, {"price": "3523"}, o.horizonte_teto_fds(CFG, hoje))
        self.assertFalse(g["fora"])
        self.assertIsNone(g["teto"])
        g = o.faixa_afrodite(CFG, dt.date(2026, 11, 7), {"price": "2018"}, {"price": "2028"}, 1900, {"price": "3523"}, o.horizonte_teto_fds(CFG, hoje))
        self.assertEqual(g["teto"], round(1800 / 0.59))
        # pelo comparar (um fds de 2027 com a Afrodite a R$ 3.523): nenhum item de teto
        cal = lambda pr: {"2027-05-08": {"date": "2027-05-08", "price": pr, "mu_occupancy": "0/7", "min_price": "800"}}
        fora = o.comparar(CFG, cal("2018"), cal("2028"), cal("1900"), hoje, dt.date(2027, 5, 9), cal("3523"))
        self.assertEqual([x for x in fora if x["quarto"] == "Afrodite"], [])


class TestBeds24LimiteCanal(unittest.TestCase):
    """Dono 03/11: fechar só a Booking pelo limite de reservas do canal (maxBookings 0)."""

    def test_corpo_fecha_e_reabre_so_a_booking(self):
        import beds24
        c = beds24.corpo_edicao("Q7", "2026-11-03", "2028-11-02", canais_max={"booking": 0})
        self.assertEqual(c, [{"roomId": 722805, "calendar": [{"from": "2026-11-03", "to": "2028-11-02",
                                                              "channels": {"booking": {"maxBookings": "0"}}}]}])
        r = beds24.corpo_edicao("VK2", "2026-11-03", "2026-11-03", canais_max={"booking": None})
        self.assertEqual(r[0]["calendar"][0]["channels"], {"booking": {"maxBookings": None}})
        with self.assertRaises(beds24.ErroBeds24):
            beds24.corpo_edicao("Q7", "2026-11-03", "2026-11-04", canais_max={"decolar": 0})
        with self.assertRaises(beds24.ErroBeds24):
            beds24.corpo_edicao("Q2", "2026-11-03", "2026-11-04", canais_max={"booking": 3})


class TestVigiaSeguranca(unittest.TestCase):
    """Dono 03/11: Booking invadida; vigilância em toda rotina."""

    def test_origem_desconhecida_rajada_e_valor_zero(self):
        import vigia_seguranca as vs
        par = dict(vs.PADRAO)
        base = {"roomId": "722805", "arrival": "2026-11-10", "departure": "2026-11-11", "price": 500}
        rs = [
            dict(base, id=1, status="confirmed", channel="direct", referer="Desconhecido9",
                 bookingTime="2026-11-03T16:00:00Z", modifiedTime="2026-11-03T16:00:00Z"),
            dict(base, id=2, status="new", channel="direct", referer="VillaRecep1", price=0,
                 bookingTime="2026-11-03T16:10:00Z", modifiedTime="2026-11-03T16:10:00Z"),
            dict(base, id=3, status="cancelled", channel="booking", referer="Booking.com",
                 bookingTime="2026-10-01T10:00:00Z", cancelTime="2026-11-03T11:53:00Z", modifiedTime="2026-11-03T11:53:00Z"),
            dict(base, id=4, status="cancelled", channel="booking", referer="Booking.com",
                 bookingTime="2026-10-01T10:00:00Z", cancelTime="2026-11-03T14:25:00Z", modifiedTime="2026-11-03T14:25:00Z"),
            dict(base, id=5, status="cancelled", channel="booking", referer="Booking.com",
                 bookingTime="2026-10-01T10:00:00Z", cancelTime="2026-11-03T14:37:00Z", modifiedTime="2026-11-03T14:37:00Z"),
            dict(base, id=6, status="confirmed", channel="booking", referer="Booking.com",
                 bookingTime="2026-10-01T10:00:00Z", modifiedTime="2026-10-02T10:00:00Z"),
        ]
        al = vs.classificar(rs, "2026-11-03T00:00:00Z", par, {"722805": "Q7"})
        tipos = sorted(a["alerta"] for a in al)
        self.assertEqual(tipos, ["origem desconhecida", "rajada de cancelamentos", "reserva sem valor"])
        raj = next(a for a in al if a["alerta"] == "rajada de cancelamentos")
        self.assertEqual(raj["reservas"], [3, 4, 5])
        # 2 cancelamentos só não são rajada; fora da janela de 3 h também não
        al2 = vs.classificar(rs[2:4], "2026-11-03T00:00:00Z", par)
        self.assertEqual(al2, [])

    def test_revisao_0611_todas_as_rajadas_e_reserva_reativada_sem_valor(self):
        import vigia_seguranca as vs
        par = dict(vs.PADRAO)
        base = {"roomId": "722813", "arrival": "2026-11-08", "departure": "2026-11-09", "price": 400,
                "status": "cancelled", "channel": "booking", "referer": "Booking.com", "bookingTime": "2026-10-01T10:00:00Z"}
        horas = ["11:26", "11:45", "11:45", "11:48", "11:51", "14:42", "14:43", "14:44", "14:51", "21:00"]
        rs = [dict(base, id=100 + n, cancelTime=f"2026-11-06T{h}:00Z", modifiedTime=f"2026-11-06T{h}:00Z")
              for n, h in enumerate(horas)]
        # reserva antiga reativada com R$ 0 (criada antes da rodada, alterada nela)
        rs.append({"id": 95217196, "roomId": "722814", "arrival": "2026-11-08", "departure": "2026-11-11", "price": 0,
                   "status": "confirmed", "channel": "booking", "referer": "Booking.com",
                   "bookingTime": "2026-10-25T15:15:29Z", "modifiedTime": "2026-11-06T13:00:00Z"})
        al = vs.classificar(rs, "2026-11-06T10:50:00Z", par)
        raj = [a for a in al if a["alerta"] == "rajada de cancelamentos"]
        # 11:26-14:51 cabem em janelas encadeadas de 3 h: uma onda só com os 9; o das 21:00 fica sozinho (não é rajada)
        self.assertEqual(len(raj), 1)
        self.assertEqual(len(raj[0]["reservas"]), 9)
        self.assertNotIn(109, raj[0]["reservas"])
        self.assertEqual([a["id"] for a in al if a["alerta"] == "reserva alterada sem valor"], [95217196])
        # duas ondas separadas por mais de 3 h viram dois alertas
        rs2 = [dict(base, id=200 + n, cancelTime=f"2026-11-06T{h}:00Z", modifiedTime=f"2026-11-06T{h}:00Z")
               for n, h in enumerate(["08:00", "08:10", "08:20", "15:00", "15:05", "15:10"])]
        al2 = vs.classificar(rs2, "2026-11-06T00:00:00Z", par)
        self.assertEqual([len(a["reservas"]) for a in al2], [3, 3])

    def test_3012_leitura_sem_o_campo_de_preco_nao_vira_alerta(self):
        # 30/12: o acesso ao Beds24 não traz `price` em reserva nenhuma; duas reservas certas saíram como "sem valor"
        import contextlib
        import io
        import reservas_abaixo as ra
        import vigia_seguranca as vs
        r = {"id": 7, "roomId": "722805", "propertyId": 350362, "arrival": "2026-12-30", "departure": "2027-01-01",
             "status": "confirmed", "channel": "booking", "referer": "Booking.com",
             "bookingTime": "2026-12-30T15:00:00Z", "modifiedTime": "2026-12-30T15:00:00Z"}
        par, desde = dict(vs.PADRAO), "2026-12-30T00:00:00Z"
        self.assertEqual(vs.classificar([r], desde, par), [])
        self.assertEqual(vs.valores_nao_lidos([r, dict(r, status="cancelled"), dict(r, price=900)]), 1)
        self.assertEqual([x["alerta"] for x in vs.classificar([dict(r, price=0)], desde, par)], ["reserva sem valor"])
        self.assertEqual(vs.valores_nao_lidos([dict(r, price=0)]), 0)
        for func in (lambda: vs.imprimir(1, desde, [], 1), lambda: ra.imprimir([], 0.7, nao_lidos=1)):
            tela = io.StringIO()
            with contextlib.redirect_stdout(tela):
                func()
            self.assertIn("não traz", tela.getvalue())


class TestOrdensDono(unittest.TestCase):
    """30/10: excecao 'dono' só com ordem_id vigente; mudança manual do dono congela a noite."""

    def test_noites_fora_tira_a_noite_da_ordem(self):
        import ordens
        o = {"id": "x", "tipo": "alvo_por_data", "quartos": ["Q7"], "de": "2026-11-10", "ate": "2026-11-12",
             "percentil": 65, "noites_fora": ["2026-11-11"], "vendidas_base": {"Q7": {"2026-11-11": 2}}}
        self.assertTrue(ordens.cobre(o, "Q7", date(2026, 11, 10)))
        self.assertFalse(ordens.cobre(o, "Q7", date(2026, 11, 11)))
        self.assertIsNone(ordens.alvo_da_ordem({"x": o}, "Q7", date(2026, 11, 11)))
        self.assertIsNone(ordens.vendidas_base_escada({"x": o}, "Q7", date(2026, 11, 11)))
        o2 = dict(o, quartos=["VK7", "Balcony"], noites_fora={"VK7": ["2026-11-11"]})
        self.assertFalse(ordens.cobre(o2, "VK7", date(2026, 11, 11)))
        self.assertTrue(ordens.cobre(o2, "Balcony", date(2026, 11, 11)))

    def test_dono_sem_ordem_e_barrado_e_com_ordem_passa(self):
        it = {"tipo": "data", "quarto": "Q7", "data": "2026-10-20", "preco": 900, "price_type": "fixed", "excecao": "dono", "motivo": "t"}
        self.assertTrue(any("ordem_id" in x for x in erros([it])))
        self.assertEqual(erros([dict(it, ordem_id="teste-dono")]), [])
        ordens = dict(ORDENS, vencida={"id": "vencida", "quartos": ["*"], "de": "2026-01-01", "ate": "2026-10-10", "tipo": "regra", "libera": []})
        self.assertTrue(any("ordem_id" in x for x in erros([dict(it, ordem_id="vencida")], ordens=ordens)))

    def test_noite_congelada_por_mudanca_manual(self):
        ordens = dict(ORDENS, manual1={"id": "manual1", "quartos": ["Q7"], "de": "2026-10-20", "ate": "2026-10-21", "tipo": "manual", "libera": []})
        it = item(quarto="Q7", data="2026-10-20", preco=-10, price_type="percent", min_price=900)
        self.assertTrue(any("mudança manual" in x for x in erros([it], ordens=ordens)))
        self.assertEqual(erros([item(quarto="Q7", data="2026-10-22", preco=-10, price_type="percent", min_price=900)], ordens=ordens), [])

    def test_scripts_nao_carimbam_dono_sem_ordem_id(self):
        import glob
        import re as _re
        for f in glob.glob(os.path.join(os.path.dirname(__file__), "*.py")):
            if os.path.basename(f) in ("validar_plano.py", "test_scripts.py", "ordens.py"):
                continue
            for linha in open(f, encoding="utf-8"):
                if '"excecao": "dono"' in linha or "'excecao': 'dono'" in linha:
                    self.assertTrue(_re.search(r"ordem_id", linha), f"{os.path.basename(f)}: excecao dono sem ordem_id: {linha.strip()}")


class TestBeds24Edicao(unittest.TestCase):
    """Dono 01/11: editar o inventário do Beds24 quando precisar, nunca preço nem reserva."""
    def test_corpo_edicao_e_travas(self):
        import beds24
        c = beds24.corpo_edicao("Double", "2026-11-06", "2026-11-06", min_stay=1)
        self.assertEqual(c, [{"roomId": 722806, "calendar": [{"from": "2026-11-06", "to": "2026-11-06", "minStay": 1}]}])
        c = beds24.corpo_edicao("VK7", "2026-11-05", "2026-11-05", override="none", num_avail=6)
        self.assertEqual(c[0]["calendar"][0], {"from": "2026-11-05", "to": "2026-11-05", "override": "none", "numAvail": 6})
        for kw in ({"num_avail": 8}, {"min_stay": 0}, {"override": "fechado"}, {}):
            with self.assertRaises(beds24.ErroBeds24):
                beds24.corpo_edicao("VK7", "2026-11-05", "2026-11-05", **kw)
        with self.assertRaises(beds24.ErroBeds24):
            beds24.corpo_edicao("VK7", "2026-11-06", "2026-11-05", min_stay=2)

    def test_conferencia_num_avail_liquido(self):
        """01/11: gravar 7 na King Spa 7 com 1 reserva relê 6; com num_avail_esperado 6 é sucesso, e ler 7 é erro."""
        import beds24
        orig = (beds24.inventario, beds24._post, beds24.token_escrita, beds24.token_de_acesso)
        leituras = iter([{"VK7": {"2026-11-06": {"numAvail": 4}}}, {"VK7": {"2026-11-06": {"numAvail": 6}}},
                         {"VK7": {"2026-11-06": {"numAvail": 4}}}, {"VK7": {"2026-11-06": {"numAvail": 7}}}])
        beds24.inventario = lambda *a, **k: next(leituras)
        beds24._post = lambda *a, **k: [{"success": True}]
        beds24.token_escrita = beds24.token_de_acesso = lambda: "x"
        try:
            item = {"quarto": "VK7", "de": "2026-11-06", "ate": "2026-11-06", "num_avail": 7, "num_avail_esperado": 6,
                    "motivo": "teste"}
            self.assertEqual(beds24.editar_lote([item], aplicar=True)["erros"], [])
            self.assertTrue(beds24.editar_lote([item], aplicar=True)["erros"])
        finally:
            beds24.inventario, beds24._post, beds24.token_escrita, beds24.token_de_acesso = orig

    def test_escrita_sem_credencial_explica(self):
        import beds24
        antes = {k: os.environ.pop(k, None) for k in ("BEDS24_REFRESH_TOKEN", "BEDS24_INVITE_CODE")}
        arq, beds24.ARQ_REFRESH = beds24.ARQ_REFRESH, "/nao/existe/refresh_token"
        try:
            with self.assertRaises(beds24.ErroBeds24) as e:
                beds24.refresh_token_escrita()
            self.assertIn("BEDS24_INVITE_CODE", str(e.exception))
        finally:
            beds24.ARQ_REFRESH = arq
            for k, v in antes.items():
                if v is not None:
                    os.environ[k] = v


class TestAncoraMercado(unittest.TestCase):
    def test_percentis_da_busca_e_posicao(self):
        from ancora_mercado import percentil_de, percentis_da_busca, valor_percentil
        s = {"checkin": "2026-11-06", "checkout": "2026-11-08", "properties_found": 18, "price_total_min": 518,
             "price_total_median": 1301.88, "hidro_median": 1306.89, "hidro_max": 2288.97,
             "comparables": [{"name": "A", "price_total": 2288.97, "hydro_or_spa": "Jacuzzi"}, {"name": "B", "price_total": 2268, "hydro_or_spa": "Sem hidro/spa listado"},
                             {"name": "C", "price_total": 2160, "hydro_or_spa": "Jacuzzi"}, {"name": "D", "price_total": 1326.78, "hydro_or_spa": "Jacuzzi + sauna"},
                             {"name": "E", "price_total": 1287, "hydro_or_spa": "ofurô"}, {"name": "F", "price_total": 1100, "hydro_or_spa": "não listado"}]}
        p = percentis_da_busca(s)
        self.assertEqual((p["p50"], p["max"]), (653, 1144))
        self.assertTrue(p["p50"] <= p["p75"] <= p["p90"] <= p["max"])
        self.assertTrue(p["p25"] < p["p50"])
        self.assertEqual(p["n_comparaveis"], 4)  # B e F não têm hidro
        self.assertAlmostEqual(percentil_de(p["p50"], p), 50.0)
        self.assertAlmostEqual(percentil_de(p["max"], p), 100.0)
        self.assertAlmostEqual(valor_percentil(p, 50), p["p50"])
        self.assertTrue(p["p75"] <= valor_percentil(p, 82) <= p["p90"])
        # sem mediana com hidro, vale a mediana geral, nunca a dos comparáveis (metade de cima)
        s2 = dict(s); s2.pop("hidro_median"); s2.pop("hidro_max")
        self.assertEqual(percentis_da_busca(s2)["p50"], 651)

    def test_busca_sem_hidro_medida_nao_troca_medida_recente(self):
        """31/10: as buscas do dia vieram sem mediana com hidro (dom-qui 257 x 388 medido em 30/10); a âncora fica com a
        medida enquanto ela tiver até idade_max_dias, e a nova medida sempre entra."""
        import json
        import tempfile, json
        from ancora_mercado import construir
        def busca(ci, co, med, hidro, em):
            b = {"checkin": ci, "checkout": co, "price_total_median": med, "price_total_min": med * 0.5,
                 "properties_found": 10, "busca_em": em, "comparables": []}
            if hidro:
                b["hidro_median"] = med
            return b
        with tempfile.TemporaryDirectory() as t:
            a1, a2 = os.path.join(t, "a1.json"), os.path.join(t, "a2.json")
            json.dump({"buscas": [busca("2026-11-03", "2026-11-04", 388, True, "2026-10-30")]}, open(a1, "w"))
            json.dump({"buscas": [busca("2026-11-03", "2026-11-04", 257, False, "2026-10-31"),
                                  busca("2026-11-10", "2026-11-11", 300, False, "2026-10-31")]}, open(a2, "w"))
            base = construir(CFG, [a1], date(2026, 10, 30))
            nova = construir(CFG, [a2], date(2026, 10, 31), anterior=base)
            self.assertEqual(nova["noites"]["2026-11-03"]["p50"], 388)  # a medida fica
            self.assertEqual(nova["noites"]["2026-11-10"]["p50"], 300)  # noite sem busca recebe a nova
            velha = construir(CFG, [a2], date(2026, 11, 20), anterior=base)  # medida com 21 dias: perde
            self.assertEqual(velha["noites"]["2026-11-03"]["p50"], 257)


class TestPace(unittest.TestCase):
    def setUp(self):
        import copy
        self.cfg = copy.deepcopy(CFG)
        self.cfg["parametros"]["fator_publico"] = {"Recanto": 0.63, "Villa": 0.65}
        # os testes do motor conferem a lógica de 31/10; a escada de vendas (dono 01/11) tem testes próprios
        self.cfg["parametros"].setdefault("pace", {})["escada_vendas"] = {"ativa": False, "p_topo": 90}

    def test_escada_vendas_percentil_e_cadencia(self):
        """Dono 01/11: 'aumentando o valor gradualmente de acordo com que as datas ... reservas forem entrando'."""
        import pace
        self.assertEqual(pace.percentil_com_vendas(50, 0, 90), 50)
        self.assertAlmostEqual(pace.percentil_com_vendas(50, 3 / 7, 90), 50 + 40 * 3 / 7)
        self.assertEqual(pace.percentil_com_vendas(90, 0.5, 90), 90)          # nunca desce o percentil
        self.assertAlmostEqual(pace.piso_com_vendas(560, 1220, 3 / 7), 560 + 660 * 3 / 7)
        # cadência: passo para cima no mesmo dia só com reserva nova desde o último passo
        agora = dt.datetime(2026, 11, 1, 20, 0, tzinfo=dt.timezone.utc)
        led = {"passos": [{"quarto": "Q7", "noite": "2026-11-10", "direcao": "sobe", "gravado_em": "2026-11-01T15:00",
                           "chegou_ao_canal": False, "vendidas": 2}]}
        self.assertFalse(pace.cadencia_permite(led, "Q7", "2026-11-10", "sobe", agora, 2)[0])
        self.assertTrue(pace.cadencia_permite(led, "Q7", "2026-11-10", "sobe", agora, 3)[0])
        self.assertFalse(pace.cadencia_permite(led, "Q7", "2026-11-10", "sobe", agora)[0])   # sem a contagem: regra antiga
        # motor fora de ordem: com a escada ligada, a noite com reservas mira mais alto
        hoje = date(2026, 11, 1)
        n = "2026-11-24"
        anc = {"noites": {n: {"p25": 286, "p50": 388, "p75": 500, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30",
                              "tipo": "semana"}}, "por_tipo": {}}
        cal = {"VK7": {n: {"price": "947", "min_price": "947", "max_price": "5000", "mu_occupancy": "4/7"}}}
        sem = pace.plano(self.cfg, anc, cal, hoje, {}, {"passos": []}, dias=30, regra_j_ativa=False)["linhas"][0]
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        com = pace.plano(self.cfg, anc, cal, hoje, {}, {"passos": []}, dias=30, regra_j_ativa=False)["linhas"][0]
        self.assertGreater(com["percentil_alvo"], sem["percentil_alvo"])
        self.assertGreaterEqual(com["alvo_enviado"], sem["alvo_enviado"])

    def test_escada_vendas_na_base_do_mercado(self):
        """A noite da ordem de base do mercado sobe uma reta por reserva, sem o salto para o piso padrão."""
        import pace
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        hoje = date(2026, 11, 1)
        n = "2026-11-10"  # terça, D9
        anc = {"noites": {n: {"p25": 286, "p50": 388, "p75": 500, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30",
                              "tipo": "semana", "p50_medido": True}}, "por_tipo": {}}
        ordem = {"id": "o-esc", "tipo": "alvo_por_data", "quartos": ["Q7"], "de": "2026-11-01", "ate": "2026-11-30",
                 "percentil": 50, "passo_livre": True, "noites": [n], "escada_vendas": True,
                 "pisos_enviados": {"Q7": 560}, "libera": ["abaixo_piso", "acima_15"], "ocupacao_max": 0.7,
                 "frente_ocupacao": 0.5}
        piso_pad = pace.pisos_enviados(self.cfg, "Q7", date(2026, 11, 10))[0]

        def item(mu, preco):
            cal = {"Q7": {n: {"price": str(preco), "min_price": str(preco), "max_price": str(preco), "mu_occupancy": mu}}}
            res = pace.plano(self.cfg, anc, cal, hoje, {"o-esc": ordem}, {"passos": []}, dias=12, regra_j_ativa=False)
            its = [i for i in res["itens"] if i["quarto"] == "Q7"]
            return its[0] if its else None
        an = anc["noites"][n]

        def esperado(vend):
            oc = vend / 7
            alvo = pace.valor_percentil(an, pace.percentil_com_vendas(50, oc, 90)) / 0.63
            return max(alvo, pace.piso_com_vendas(560, piso_pad, oc))
        lim = pace.pmax(self.cfg, 9) / 100.0  # D9: degrau de no máximo 10% por vez

        def degrau(atual, vend):
            return min(esperado(vend), atual * (1 + lim))
        # 0/7 na base (p50): nada muda; cada reserva sobe a noite um degrau em direção à reta (percentil e piso
        # proporcionais), sem passar do limite de passo da antecedência
        self.assertIsNone(item("0/7", round(esperado(0))))
        i1 = item("1/7", 616)
        self.assertEqual(i1["pace"]["direcao"], "sobe")
        self.assertAlmostEqual(i1["min_price"], degrau(616, 1), delta=1.5)
        self.assertEqual(i1["max_price"], i1["min_price"])                    # teto no degrau: o algoritmo não pula
        self.assertEqual(i1["ordem_id"], "o-esc")
        i3 = item("3/7", i1["min_price"])
        self.assertAlmostEqual(i3["min_price"], degrau(i1["min_price"], 3), delta=1.5)
        self.assertLessEqual(i3["min_price"], i1["min_price"] * (1 + lim) + 1)    # gradual: nunca mais que o limite
        # 6/7 (vende bem) a R$ 563: sobe só um degrau, sem o salto de uma vez para o piso padrão
        i6 = item("6/7", 563)
        self.assertAlmostEqual(i6["min_price"], 563 * (1 + lim), delta=1.5)
        self.assertLess(i6["min_price"], piso_pad)
        # noite que já vende bem e está acima da reta não desce
        self.assertIsNone(item("5/7", 1500))
        # cancelamento numa noite fraca: desce direto à reta
        i_c = item("1/7", 900)
        self.assertEqual(i_c["pace"]["direcao"], "desce")
        self.assertAlmostEqual(i_c["min_price"], esperado(1), delta=1.5)

    def test_curva_status_alvo_passo(self):
        import pace
        self.assertEqual(pace.curva(self.cfg, "semana", 0), 100)
        self.assertEqual(pace.curva(self.cfg, "fds", 7), 50)
        self.assertAlmostEqual(pace.curva(self.cfg, "fds", 10), 50 + (32 - 50) * 3 / 7, places=6)
        self.assertEqual(pace.curva(self.cfg, "feriado", 90), 12)
        # 2 de 7 vendidas a D30 em dia de semana: 29% contra 8% esperados = à frente
        self.assertEqual(pace.status_da_noite(self.cfg, "semana", 30, 2, 7)[0], "frente")
        # 1 de 7 a D3 em fds: 14% contra 68% = muito atrás; 3 de 7 (43%) = atrás; 4 de 7 (57%) = no ritmo
        self.assertEqual(pace.status_da_noite(self.cfg, "fds", 3, 1, 7)[0], "muito_atras")
        self.assertEqual(pace.status_da_noite(self.cfg, "fds", 3, 3, 7)[0], "atras")
        self.assertEqual(pace.status_da_noite(self.cfg, "fds", 3, 4, 7)[0], "ritmo")
        # zero vendida perto da noite é sempre muito atrás
        self.assertEqual(pace.status_da_noite(self.cfg, "semana", 5, 0, 7)[0], "muito_atras")
        self.assertEqual(pace.percentil_alvo(self.cfg, "Recanto", "frente", 5), 90)
        self.assertEqual(pace.percentil_alvo(self.cfg, "Recanto", "frente", 20), 75)
        self.assertEqual(pace.percentil_alvo(self.cfg, "Villa", "ritmo", 20), 50)
        # passo: k=0,5 da distância, limitado por D (D20: 10%; D2: 20%)
        self.assertAlmostEqual(pace.passo(self.cfg, 1000, 1100, 20), 1050)
        self.assertAlmostEqual(pace.passo(self.cfg, 2000, 1000, 20), 1800)   # −25% pedido, limitado a −10%
        self.assertAlmostEqual(pace.passo(self.cfg, 2000, 1000, 2), 1600)    # D2: −20%
        self.assertAlmostEqual(pace.passo(self.cfg, 2000, 1000, 2, fraco=True), 1800)  # âncora fraca: metade

    def test_ordem_so_desce_e_ordem_nova_uma_vez(self):
        """Ordem só para baixar (Consciência Negra, 01/11) nunca sobe a noite; ordem criada hoje passa pela cadência
        uma vez só por noite (passo gravado depois de `criada_em` volta a valer a cadência)."""
        import pace
        hoje = date(2026, 11, 1)
        n = "2026-11-10"  # terça, D9
        anc = {"noites": {n: {"p25": 286, "p50": 388, "p75": 500, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30",
                              "tipo": "semana", "p50_medido": True}}, "por_tipo": {}}
        ordem = {"id": "o-cn", "data": "2026-11-01", "criada_em": "2026-11-01T20:55+00:00", "tipo": "alvo_por_data",
                 "quartos": ["Q7"], "de": n, "ate": n, "percentil": 75, "passo_livre": True, "escada_vendas": False,
                 "so_desce": True, "noites": [n], "pisos_enviados": {"Q7": 560}, "libera": ["abaixo_piso", "acima_15"],
                 "ocupacao_max": 0.7, "frente_ocupacao": 0.5}
        agora = dt.datetime(2026, 11, 1, 21, 30, tzinfo=dt.timezone.utc)

        def item(preco, passos=None, o=ordem):
            cal = {"Q7": {n: {"price": str(preco), "min_price": str(preco), "max_price": str(preco), "mu_occupancy": "1/7"}}}
            res = pace.plano(self.cfg, anc, cal, hoje, {o["id"]: o}, passos or {"passos": []}, dias=12,
                             agora=agora, regra_j_ativa=False)
            its = [i for i in res["itens"] if i["quarto"] == "Q7"]
            return its[0] if its else None
        # abaixo do p75 a ordem não sobe a noite
        self.assertIsNone(item(600))
        # acima, desce
        i = item(1500)
        self.assertEqual(i["pace"]["direcao"], "desce")
        self.assertEqual(i["ordem_id"], "o-cn")

        def passo(quando):
            return {"passos": [{"quarto": "Q7", "noite": n, "de": 1600, "para": 1500, "direcao": "desce", "status": "atras",
                                "vendidas": 1, "gravado_em": quando, "chegou_ao_canal": False}]}
        # passo do motor de manhã (antes da ordem): a ordem nova vale na hora
        self.assertIsNotNone(item(1500, passo("2026-11-01T10:04+00:00")))
        # passo já gravado pela ordem: nova rodada no mesmo dia segue a cadência
        self.assertIsNone(item(1500, passo("2026-11-01T21:03+00:00")))
        # sem criada_em: cadência normal
        sem = dict(ordem)
        sem.pop("criada_em")
        self.assertIsNone(item(1500, passo("2026-11-01T10:04+00:00"), sem))

    def _recanto_forte(self, n, q7="5/7", dbl="4/6", q2="1/2"):
        anc = {"noites": {n: {"p25": 286, "p50": 388, "p75": 500, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30",
                              "tipo": "semana", "p50_medido": True}}, "por_tipo": {}}
        ordem = {"id": "o-esc", "tipo": "alvo_por_data", "quartos": ["Q7", "Double", "Q2"], "de": "2026-11-01",
                 "ate": "2026-11-30", "percentil": 50, "passo_livre": True, "noites": [n], "escada_vendas": True,
                 "pisos_enviados": {"Q7": 560, "Double": 630, "Q2": 595}, "libera": ["abaixo_piso", "acima_15"],
                 "ocupacao_max": 0.7, "frente_ocupacao": 0.5}

        def r(preco, mu):
            return {"price": str(preco), "min_price": str(preco), "max_price": str(preco), "mu_occupancy": mu}
        cal = {"Q7": {n: r(650, q7)}, "Double": {n: r(700, dbl)}, "Q2": {n: r(660, q2)}, "Afrodite": {n: r(1600, "0/1")}}
        return anc, {"o-esc": ordem}, cal

    def test_escada_panoramica_ii_sem_salto(self):
        """Revisão 01/11: com a escada, a Panorâmica II (fora do motor, só coerência) fica entre Moinhos e Panorâmica I
        mesmo quando a pousada vende bem (antes saltava para o piso padrão de R$ 1.220, acima das duas)."""
        import pace
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        n = "2026-11-10"
        anc, ordens, cal = self._recanto_forte(n)
        res = pace.plano(self.cfg, anc, cal, date(2026, 11, 1), ordens, {"passos": []}, dias=12, regra_j_ativa=False)
        its = {i["quarto"]: i for i in res["itens"] if i["data"] == n}
        q7 = float(its["Q7"]["min_price"]) if "Q7" in its else 650.0
        dbl = float(its["Double"]["min_price"]) if "Double" in its else 700.0
        self.assertIn("Q2", its)
        q2 = float(its["Q2"]["min_price"])
        self.assertLessEqual(q2, max(q7, dbl) + 1)
        self.assertGreaterEqual(q2, min(q7, dbl) - 1)
        self.assertLess(q2, 1000)                                   # sem o salto para o piso padrão
        self.assertLessEqual(float(its["Q2"]["max_price"]), max(q7, dbl) + 1)

    def test_revisao_0211_panoramica_ii_com_vendidas_base(self):
        """Revisão de 02/11: na coerência, o teto da Panorâmica II pela escada também parte da base (vendidas_base da
        pousada), como no motor: sem reserva nova, fica no p50, não no percentil da ocupação existente."""
        import pace
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        n = "2026-11-10"
        anc, ordens, cal = self._recanto_forte(n, q7="2/7", dbl="2/6", q2="0/2")
        cal["Double"][n].update(price="2000", min_price="2000", max_price="2000")
        cal["Q7"][n].update(price="400", min_price="400", max_price="400")
        cal["Q2"][n].update(price="1900", min_price="1900", max_price="1900")

        def teto_q2(ords):
            res = pace.plano(self.cfg, anc, cal, date(2026, 11, 1), ords, {"passos": []}, dias=12, regra_j_ativa=False)
            its = [i for i in res["itens"] if i["quarto"] == "Q2" and i["data"] == n]
            return float(its[0]["max_price"]) if its else None
        sem = teto_q2(ordens)
        base = dict(ordens, **{"o-regua": {"id": "o-regua", "tipo": "regra", "quartos": ["Q2"], "de": n, "ate": n,
                                           "noites": [n], "libera": [], "vendidas_base": {"Q2": {n: 4}}}})
        com = teto_q2(base)
        self.assertIsNotNone(sem)
        self.assertIsNotNone(com)
        self.assertLess(com, sem)   # sem a base, a ocupação da pousada (4/16) já subia o teto acima do p50

    def test_escada_desligada_nao_age(self):
        """Revisão 01/11: com parametros.pace.escada_vendas.ativa = false a ordem com escada não gera degrau de escada
        e a cadência volta à regra das 24 h."""
        import pace
        n = "2026-11-10"
        anc, ordens, cal = self._recanto_forte(n, q7="3/7")
        res = pace.plano(self.cfg, anc, cal, date(2026, 11, 1), ordens, {"passos": []}, dias=12, regra_j_ativa=False)
        self.assertFalse(any(i.get("motivo", "").startswith("Escada de vendas") for i in res["itens"]))
        agora = dt.datetime(2026, 11, 1, 20, 0, tzinfo=dt.timezone.utc)
        led = {"passos": [{"quarto": "Q7", "noite": n, "de": 563, "para": 620, "direcao": "sobe", "status": "atras",
                           "vendidas": 2, "gravado_em": "2026-11-01T15:00", "chegou_ao_canal": False}]}
        cal["Q7"][n]["price"] = cal["Q7"][n]["min_price"] = cal["Q7"][n]["max_price"] = "560"
        res = pace.plano(self.cfg, anc, cal, date(2026, 11, 1), ordens, led, dias=12, agora=agora, regra_j_ativa=False)
        self.assertFalse(any(i["quarto"] == "Q7" and i["data"] == n and (i.get("pace") or {}).get("direcao") == "sobe"
                             for i in res["itens"]))

    def test_filtro_de_noites_e_registro(self):
        """Revisão 01/11: na rotina leve só as noites com venda nova recebem passo (o resto não vai ao ledger), a
        coerência segue com os outros calendários, e `registrar` grava o valor final do plano gravado."""
        import pace, tempfile, os, json
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        self.assertEqual(pace.ler_filtro_noites(["Q7=2026-11-10..2026-11-12", "VK7=2026-11-20"]),
                         {("Q7", "2026-11-10"), ("Q7", "2026-11-11"), ("Q7", "2026-11-12"), ("VK7", "2026-11-20")})
        n1, n2 = "2026-11-10", "2026-11-11"
        anc, ordens, cal = self._recanto_forte(n1)
        anc["noites"][n2] = dict(anc["noites"][n1])
        ordens["o-esc"]["noites"] = [n1, n2]
        for k in list(cal):
            cal[k][n2] = dict(cal[k][n1])
        res = pace.plano(self.cfg, anc, cal, date(2026, 11, 1), ordens, {"passos": []}, dias=12, regra_j_ativa=False,
                         noites_filtro={("Q7", n1)})
        com_pace = [(i["quarto"], i["data"]) for i in res["itens"] if (i.get("pace") or {}).get("direcao")]
        self.assertEqual(com_pace, [("Q7", n1)])
        # a coerência continua: a Panorâmica II da noite filtrada fica entre as duas
        q2 = [i for i in res["itens"] if i["quarto"] == "Q2" and i["data"] == n1]
        self.assertTrue(q2)
        # registrar: o ledger recebe o valor final (aqui editado à mão para 700) e a base da contagem
        it = [i for i in res["itens"] if i["quarto"] == "Q7" and i["data"] == n1][0]
        it["min_price"] = it["max_price"] = 700
        with tempfile.TemporaryDirectory() as tmp:
            pl, led = os.path.join(tmp, "p.json"), os.path.join(tmp, "l.json")
            with open(pl, "w", encoding="utf-8") as f:
                json.dump({"hoje": "2026-11-01", "itens": [it], "sombra": False}, f)
            self.assertEqual(pace.main(["registrar", "--plano", pl, "--passos", led, "--agora", "2026-11-01T21:00Z"]), 0)
            with open(led, encoding="utf-8") as f:
                x = json.load(f)["passos"][-1]
        self.assertEqual((x["quarto"], x["noite"], x["para"], x["direcao"], x["base"]), ("Q7", n1, 700.0, "sobe", "quarto"))

    def test_pace_sincronizado_com_a_coerencia_e_base_da_contagem(self):
        """Revisão 01/11: o ledger registra o que a coerência deixou (Panorâmica I subida pela Moinhos não é 'desce'); a
        contagem da cadência só compara com a do mesmo tipo (quarto x pousada)."""
        import pace
        its = [{"quarto": "Double", "data": "2026-11-10", "min_price": 786,
                "pace": {"status": "atras", "direcao": "desce", "atual": 693.0, "novo": 630}},
               {"quarto": "Q7", "data": "2026-11-10", "min_price": 700,
                "pace": {"status": "atras", "direcao": "desce", "atual": 701.0, "novo": 650}}]
        pace.sincronizar_pace(its, 0.03)
        self.assertEqual((its[0]["pace"]["direcao"], its[0]["pace"]["novo"]), ("sobe", 786.0))
        self.assertIsNone(its[1]["pace"]["direcao"])                   # sem mudança real: fora do ledger
        agora = dt.datetime(2026, 11, 1, 20, 0, tzinfo=dt.timezone.utc)
        velho = {"passos": [{"quarto": "VK2", "noite": "2026-11-10", "direcao": "sobe", "gravado_em": "2026-11-01T15:00",
                             "chegou_ao_canal": False, "vendidas": 0}]}           # passo antigo: contagem do quarto
        self.assertFalse(pace.cadencia_permite(velho, "VK2", "2026-11-10", "sobe", agora, 5, "pousada")[0])
        novo = {"passos": [dict(velho["passos"][0], vendidas=3, base="pousada")]}
        self.assertTrue(pace.cadencia_permite(novo, "VK2", "2026-11-10", "sobe", agora, 5, "pousada")[0])
        self.assertFalse(pace.cadencia_permite(novo, "VK2", "2026-11-10", "sobe", agora, 3, "pousada")[0])
        # contagem com calendários parciais (total diferente) não libera passo (2ª revisão de 01/11)
        led_t = {"passos": [dict(velho["passos"][0], direcao="desce", vendidas=6, base="pousada", total=16)]}
        self.assertFalse(pace.cadencia_permite(led_t, "VK2", "2026-11-10", "desce", agora, 4, "pousada", 8)[0])
        self.assertTrue(pace.cadencia_permite(led_t, "VK2", "2026-11-10", "desce", agora, 4, "pousada", 16)[0])
        # registrar recusa o payload do validador; --noites vazio desliga os passos
        import tempfile, os, json
        with tempfile.TemporaryDirectory() as tmp:
            pl = os.path.join(tmp, "payload.json")
            with open(pl, "w", encoding="utf-8") as f:
                json.dump({"update_listing_date_overrides": []}, f)
            self.assertEqual(pace.main(["registrar", "--plano", pl, "--passos", os.path.join(tmp, "l.json")]), 1)
        self.assertEqual(pace.ler_filtro_noites([]), set())

    def test_rotina_leve_coerencia_so_no_filtro_e_preco_vigente(self):
        """Revisão 01/11 (2ª): com --noites a Regra G não varre as 60 noites, e o preço do calendário velho fica dentro do
        piso/teto vigente das regras (o recálculo da manhã não vê o que foi gravado depois)."""
        import pace
        n1, n2 = "2026-11-24", "2026-11-25"

        def r(preco, mu):
            return {"price": str(preco), "min_price": str(preco), "max_price": str(preco), "mu_occupancy": mu}
        anc = {"noites": {n: {"p25": 286, "p50": 388, "p75": 500, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30",
                              "tipo": "semana", "p50_medido": True} for n in (n1, n2)}, "por_tipo": {}}
        cal = {"VK7": {n1: r(947, "1/7"), n2: r(947, "1/7")}, "VK2": {n1: r(952, "0/2"), n2: r(952, "0/2")},
               "Balcony": {n1: r(500, "0/6"), n2: r(500, "0/6")}}
        res = pace.plano(self.cfg, anc, cal, date(2026, 11, 1), {}, {"passos": []}, dias=30, regra_j_ativa=False,
                         noites_filtro={("VK7", n1)})
        balc = sorted(i["data"] for i in res["itens"] if i["quarto"] == "Balcony")
        self.assertNotIn(n2, balc)                                   # fora do filtro: fica para a rodada completa
        sem = pace.plano(self.cfg, anc, cal, date(2026, 11, 1), {}, {"passos": []}, dias=30, regra_j_ativa=False)
        self.assertIn(n2, [i["data"] for i in sem["itens"] if i["quarto"] == "Balcony"])   # a completa varre
        # preço velho da King Spa 2 (1600) com regra vigente piso = teto −12% da base: vale o da regra
        base = float(self.cfg["por_curto"]["VK2"]["base"])
        regras = {"VK2": {n1: {"date": n1, "min_price": -12, "min_price_type": "percent_base", "max_price": -12,
                               "max_price_type": "percent_base"}}}
        aj = pace.preco_no_vigente(self.cfg, {"VK2": {n1: r(1600, "0/2")}}, regras)
        self.assertAlmostEqual(float(aj["VK2"][n1]["price"]), round(base * 0.88, 2), delta=0.01)
        self.assertEqual(aj["VK2"][n1]["preco_recalculo"], 1600.0)
        self.assertIs(pace.preco_no_vigente(self.cfg, cal, {}), cal)

    def test_panoramica_ii_esgotada_e_noite_forte(self):
        """Revisão 01/11 (2ª): a Panorâmica I esgotada não puxa a Panorâmica II para baixo da Moinhos; na noite forte a
        Panorâmica II com escada não desce para a reta (só o que passar da Panorâmica I)."""
        import pace
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        n = "2026-11-10"
        anc, ordens, cal = self._recanto_forte(n, q7="4/7", dbl="6/6", q2="1/2")
        cal["Double"][n]["price"] = "636"
        res = pace.plano(self.cfg, anc, cal, date(2026, 11, 1), ordens, {"passos": []}, dias=12, regra_j_ativa=False)
        its = {i["quarto"]: i for i in res["itens"] if i["data"] == n}
        q7 = float(its["Q7"]["min_price"]) if "Q7" in its else 650.0
        if "Q2" in its:
            self.assertGreaterEqual(float(its["Q2"]["min_price"]), q7 - 1)
        # noite forte (pousada à frente), Panorâmica II já entre as duas: não é cortada para a Moinhos
        anc, ordens, cal = self._recanto_forte(n, q7="5/7", dbl="4/6", q2="1/2")
        cal["Double"][n].update(price="1400", min_price="1400", max_price="1400")
        cal["Q2"][n].update(price="1100", min_price="1100", max_price="1100")
        res = pace.plano(self.cfg, anc, cal, date(2026, 11, 1), ordens, {"passos": []}, dias=12, regra_j_ativa=False)
        q2 = [i for i in res["itens"] if i["quarto"] == "Q2" and i["data"] == n]
        if q2:
            self.assertGreaterEqual(float(q2[0].get("max_price") or 1e9), 1100 - 1)
            self.assertLessEqual(float(q2[0]["min_price"]), 1100 + 1)

    def test_escada_degrau_pelo_valor_efetivo(self):
        """Revisão 01/11 (2ª): o degrau de uma reserva compara o valor que o PriceLabs aplica (piso arredondado para cima
        em 1% da base); com o valor cru, 2,9% acima ficava na tolerância e a reserva não subia a noite."""
        import pace
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        n = "2026-11-24"
        d = date(2026, 11, 24)
        an = {"p25": 286, "p50": 388, "p75": 500, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30",
              "tipo": "semana", "p50_medido": True}
        ordem = {"id": "o-v", "tipo": "alvo_por_data", "quartos": ["VK7"], "de": "2026-11-02", "ate": "2026-11-30",
                 "percentil": 50, "passo_livre": True, "noites": [n], "escada_vendas": True,
                 "pisos_enviados": {"VK7": 710}, "libera": ["abaixo_piso", "acima_15"], "ocupacao_max": 0.7,
                 "frente_ocupacao": 0.5}
        ordens = {"o-v": ordem}
        oc = 2 / 7
        piso = pace.piso_com_ordem(self.cfg, "VK7", d, ordens)[0]
        piso_pad = pace.piso_com_ordem(self.cfg, "VK7", d, pace.sem_alvo(ordens))[0]
        alvo = pace.valor_percentil(an, pace.percentil_com_vendas(50, oc, 90)) / 0.65
        reta = max(alvo, pace.piso_com_vendas(piso, piso_pad, oc))
        atual = round(reta / 1.029, 2)
        if pace.efetivo(self.cfg, "VK7", reta) <= atual * 1.03:
            self.skipTest("reta cai exatamente num degrau de 1% da base")
        cal = {"VK7": {n: {"price": str(atual), "min_price": str(atual), "max_price": str(atual), "mu_occupancy": "2/7"}}}
        res = pace.plano(self.cfg, {"noites": {n: an}, "por_tipo": {}}, cal, date(2026, 11, 1), ordens, {"passos": []},
                         dias=30, regra_j_ativa=False)
        it = [i for i in res["itens"] if i["quarto"] == "VK7" and i["data"] == n]
        self.assertTrue(it)
        self.assertEqual(it[0]["pace"]["direcao"], "sobe")

    def test_escada_topo_da_rampa(self):
        """Revisão 01/11 (19:53): com ordem piso_por_data na noite, o topo da rampa é o piso padrão do dono (a escada não
        fica plana); com `topo_enviados`, a rampa vai do alvo da ordem ao preço de antes, pelas vendas."""
        import pace
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        n = "2026-11-24"
        d = date(2026, 11, 24)
        an = {"p25": 200, "p50": 250, "p75": 300, "p90": 350, "max": 400, "n": 19, "busca_em": "2026-10-30", "tipo": "semana",
              "p50_medido": True}
        esc = {"id": "o-esc", "tipo": "alvo_por_data", "quartos": ["VK7"], "de": n, "ate": n, "percentil": 50,
               "passo_livre": True, "noites": [n], "escada_vendas": True, "pisos_enviados": {"VK7": 710},
               "libera": ["abaixo_piso", "acima_15"], "ocupacao_max": 0.7, "frente_ocupacao": 0.5}
        pisod = {"id": "o-piso", "tipo": "piso_por_data", "quartos": ["VK7"], "de": n, "ate": n, "noites": [n],
                 "pisos_enviados": {"VK7": 710}, "libera": ["fixo", "abaixo_piso"]}
        padrao = pace.pisos_enviados(self.cfg, "VK7", d)[0]
        self.assertGreater(padrao, 710)

        def item(mu, preco, ordens):
            cal = {"VK7": {n: {"price": str(preco), "min_price": str(preco), "max_price": str(preco), "mu_occupancy": mu}}}
            res = pace.plano(self.cfg, {"noites": {n: an}, "por_tipo": {}}, cal, date(2026, 11, 1), ordens, {"passos": []},
                             dias=30, regra_j_ativa=False)
            its = [i for i in res["itens"] if i["quarto"] == "VK7" and i["data"] == n]
            return its[0] if its else None
        # piso_por_data + escada: 3/7 vendidas a R$ 710 sobe (antes ficava plana em 710)
        i = item("3/7", 710, {"o-esc": esc, "o-piso": pisod})
        self.assertIsNotNone(i)
        self.assertEqual(i["pace"]["direcao"], "sobe")
        self.assertGreater(i["min_price"], 710)
        # topo_enviados: alvo 1500, topo 2871; 2/7 vendidas a R$ 2871 desce para a reta 1500 + 1371 × 2/7
        fest = dict(esc, pisos_enviados={"VK7": 1500}, topo_enviados={"VK7": 2871})
        i = item("2/7", 2871, {"o-esc": fest})
        self.assertEqual(i["pace"]["direcao"], "desce")
        self.assertAlmostEqual(i["min_price"], 1500 + 1371 * 2 / 7, delta=2)
        # e cada venda nova sobe pela mesma reta (3/7 a partir de 1892)
        i = item("3/7", 1892, {"o-esc": fest})
        self.assertEqual(i["pace"]["direcao"], "sobe")
        self.assertAlmostEqual(i["min_price"], min(1500 + 1371 * 3 / 7, 1892 * 1.10), delta=2)

    def test_ancora_noite_do_dono_nao_cai_para_amostra_menor(self):
        """Dono 02/11: a régua fixada por ordem (62 hotéis) não é trocada pela busca da coleta (10), mesmo mais nova."""
        from ancora_mercado import substitui
        velho = {"p50": 827, "n": 62, "p50_medido": True, "busca_em": "2026-11-01", "ordem_id": "o"}
        self.assertFalse(substitui({"p50": 650, "n": 10, "p50_medido": True, "busca_em": "2026-11-02"}, velho, date(2026, 11, 2), 10))
        self.assertTrue(substitui({"p50": 840, "n": 70, "p50_medido": True, "busca_em": "2026-11-05"}, velho, date(2026, 11, 5), 10))
        sem = dict(velho); sem.pop("ordem_id")
        self.assertTrue(substitui({"p50": 650, "n": 10, "p50_medido": True, "busca_em": "2026-11-02"}, sem, date(2026, 11, 2), 10))

    def test_escada_vendidas_base(self):
        """Dono 02/11 ("Pode fazer", régua nova de novembro): com `vendidas_base` na ordem, a escada parte do p50 da régua
        e sobe só com as reservas que entrarem depois; sem ela, a reta já sai no percentil da ocupação existente."""
        import pace
        from ancora_mercado import valor_percentil
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        n = "2026-11-24"
        an = {"p25": 800, "p50": 1000, "p75": 1200, "p90": 1400, "max": 1600, "n": 62, "busca_em": "2026-10-30",
              "tipo": "semana", "p50_medido": True}
        esc = {"id": "o-esc", "tipo": "alvo_por_data", "quartos": ["VK7"], "de": n, "ate": n, "percentil": 50,
               "passo_livre": True, "noites": [n], "escada_vendas": True, "pisos_enviados": {"VK7": 710},
               "libera": ["abaixo_piso", "acima_15"], "ocupacao_max": 0.7, "frente_ocupacao": 0.5}
        regua = {"id": "o-regua", "tipo": "regra", "quartos": ["VK7"], "de": n, "ate": n, "noites": [n], "libera": [],
                 "vendidas_base": {"VK7": {n: 3}}}
        fp = pace.fator_publico(self.cfg, "Villa")

        def item(mu, preco, ordens):
            cal = {"VK7": {n: {"price": str(preco), "min_price": str(preco), "max_price": str(preco), "mu_occupancy": mu}}}
            res = pace.plano(self.cfg, {"noites": {n: an}, "por_tipo": {}}, cal, date(2026, 11, 1), ordens, {"passos": []},
                             dias=30, regra_j_ativa=False)
            its = [i for i in res["itens"] if i["quarto"] == "VK7" and i["data"] == n]
            return its[0] if its else None
        p50 = valor_percentil(an, 50) / fp
        atual = round(p50 * 0.95)
        # com a base: 3/7 já vendidas na troca -> alvo no p50 da régua (sobe até ele, dentro do passo de 10%)
        i = item("3/7", atual, {"o-esc": esc, "o-regua": regua})
        self.assertEqual(i["pace"]["direcao"], "sobe")
        self.assertAlmostEqual(i["min_price"], min(p50, atual * 1.10), delta=2)
        # sem a base: a reta sai no percentil da ocupação (p67) e o passo vai até o limite de 10%
        i = item("3/7", atual, {"o-esc": esc})
        self.assertAlmostEqual(i["min_price"], min(valor_percentil(an, 50 + 40 * 3 / 7) / fp, atual * 1.10), delta=2)
        # reserva nova depois da troca (4/7): sobe pela escada a partir da base (1 de 4 restantes -> p60)
        i = item("4/7", round(p50), {"o-esc": esc, "o-regua": regua})
        self.assertEqual(i["pace"]["direcao"], "sobe")
        self.assertAlmostEqual(i["min_price"], min(valor_percentil(an, 60) / fp, round(p50) * 1.10), delta=2)
        # cancelamento abaixo da base (2/7): fica no p50, nunca abaixo dele pela escada
        i = item("2/7", round(p50), {"o-esc": esc, "o-regua": regua})
        self.assertTrue(i is None or i["pace"]["direcao"] is None, i and (i["pace"]["direcao"], i["min_price"]))

    def test_escada_reta_usa_vendidas_base(self):
        """Revisão de 03/11: com `vendidas_base` igual às vendas de hoje, a noite na régua com hidro (piso e topo da ordem)
        fica no piso e só sobe com reserva nova; sem a base, a reta sai pela ocupação inteira e a noite sobe sem venda."""
        import pace
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        n = "2026-11-24"
        an = {"p25": 300, "p50": 400, "p75": 500, "p90": 600, "max": 700, "n": 62, "busca_em": "2026-10-30",
              "tipo": "semana", "p50_medido": True}
        esc = {"id": "o-hidro", "tipo": "alvo_por_data", "quartos": ["VK7"], "de": n, "ate": n, "percentil": 65,
               "passo_livre": True, "noites": [n], "escada_vendas": True, "pisos_enviados": {"VK7": 2400},
               "topo_enviados": {"VK7": 3600}, "libera": ["acima_15"], "ocupacao_max": 0.7, "frente_ocupacao": 0.5}
        base = dict(esc, vendidas_base={"VK7": {n: 4}})

        def item(mu, ordens):
            cal = {"VK7": {n: {"price": "2400", "min_price": "2400", "max_price": "2400", "mu_occupancy": mu}}}
            res = pace.plano(self.cfg, {"noites": {n: an}, "por_tipo": {}}, cal, date(2026, 11, 1), ordens, {"passos": []},
                             dias=30, regra_j_ativa=False)
            its = [i for i in res["itens"] if i["quarto"] == "VK7" and i["data"] == n]
            return its[0] if its else None
        # sem a base: 4/7 vendidas antes da ordem -> reta acima do piso e um passo para cima sem venda nova
        i = item("4/7", {"o-hidro": esc})
        self.assertIsNotNone(i)
        self.assertEqual(i["pace"]["direcao"], "sobe")
        # com a base (4 vendidas na troca): fica no piso
        i = item("4/7", {"o-hidro": base})
        self.assertTrue(i is None or i["pace"]["direcao"] is None, i and (i["pace"]["direcao"], i["min_price"]))
        # reserva nova (5/7): sobe pela reta das vendas depois da troca
        i = item("5/7", {"o-hidro": base})
        self.assertIsNotNone(i)
        self.assertEqual(i["pace"]["direcao"], "sobe")
        self.assertLessEqual(i["min_price"], 2400 + (3600 - 2400) * (1 / 3) + 2)

    def test_gatilho_d7_sem_venda_nova(self):
        """Dono 03/11 ("1. Sim"): na régua com hidro, a noite a até 7 dias sem reserva nova desce do piso da ordem (p65)
        ao `piso_atras` (p50); longe da data, ou com reserva nova, fica no piso da ordem."""
        import pace
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        an = {"p25": 300, "p50": 400, "p75": 500, "p90": 600, "max": 700, "n": 62, "busca_em": "2026-10-30",
              "tipo": "semana", "p50_medido": True}

        def item(n, mu, vb):
            o = {"id": "o-hidro", "tipo": "alvo_por_data", "quartos": ["VK7"], "de": n, "ate": n, "percentil": 65,
                 "passo_livre": True, "noites": [n], "escada_vendas": True, "pisos_enviados": {"VK7": 2400},
                 "topo_enviados": {"VK7": 3600}, "piso_atras": {"VK7": 2000}, "gatilho_dias": 7,
                 "vendidas_base": {"VK7": {n: vb}}, "libera": ["acima_15", "abaixo_piso"], "ocupacao_max": 0.7,
                 "frente_ocupacao": 0.5}
            cal = {"VK7": {n: {"price": "2400", "min_price": "2400", "max_price": "2400", "mu_occupancy": mu}}}
            res = pace.plano(self.cfg, {"noites": {n: an}, "por_tipo": {}}, cal, date(2026, 11, 3), {"o-hidro": o},
                             {"passos": []}, dias=30, regra_j_ativa=False)
            its = [i for i in res["itens"] if i["quarto"] == "VK7" and i["data"] == n]
            return its[0] if its else None
        # a 5 dias, sem venda nova (1/7 com base 1): desce ao p50
        i = item("2026-11-08", "1/7", 1)
        self.assertIsNotNone(i)
        self.assertEqual(i["pace"]["direcao"], "desce")
        self.assertAlmostEqual(i["min_price"], 2000, delta=2)
        # a 12 dias, sem venda nova: fica no piso da ordem (sem item)
        i = item("2026-11-15", "1/7", 1)
        self.assertTrue(i is None or i["pace"]["direcao"] is None, i and (i["pace"]["direcao"], i["min_price"]))
        # a 5 dias com reserva nova (2/7, base 1): não desce
        i = item("2026-11-08", "2/7", 1)
        self.assertTrue(i is None or i["pace"]["direcao"] != "desce", i and (i["pace"]["direcao"], i["min_price"]))

    def test_descida_gradual_do_feriado(self):
        """Dono 04/11 ("Para feriados, vamos aplicar o F5 e baixar gradualmente caso a lotação esteja abaixo da
        expectativa 7 dias antes"): piso na F5; a partir de D7, abaixo da curva, desce um degrau por marco (7, 5, 3, 1)."""
        import pace
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        an = {"p25": 300, "p50": 400, "p75": 500, "p90": 600, "max": 700, "n": 62, "busca_em": "2026-10-30",
              "tipo": "semana", "p50_medido": True}

        def item(n, mu, hoje):
            o = {"id": "o-f5", "tipo": "alvo_por_data", "quartos": ["VK7"], "de": n, "ate": n, "percentil": 90,
                 "passo_livre": True, "noites": [n], "escada_vendas": True, "pisos_enviados": {"VK7": 4000},
                 "topo_enviados": {"VK7": 4000}, "degraus_atras": {"VK7": [3600, 3200, 2800, 2400]},
                 "degraus_dias": [7, 5, 3, 1], "vendidas_base": {"VK7": {n: 1}}, "libera": ["acima_15"],
                 "ocupacao_max": 0.7, "frente_ocupacao": 0.5}
            cal = {"VK7": {n: {"price": "4000", "min_price": "4000", "max_price": "4000", "mu_occupancy": mu}}}
            res = pace.plano(self.cfg, {"noites": {n: an}, "por_tipo": {}}, cal, hoje, {"o-f5": o},
                             {"passos": []}, dias=30, regra_j_ativa=False)
            its = [i for i in res["itens"] if i["quarto"] == "VK7" and i["data"] == n]
            return its[0] if its else None
        n = "2026-11-20"
        # a 10 dias: fica na F5 (sem item)
        i = item(n, "1/7", date(2026, 11, 10))
        self.assertTrue(i is None or i["pace"]["direcao"] is None, i and i["min_price"])
        # a 6 dias, 1/7 vendido (14%, curva bem acima): 1º degrau (F4)
        i = item(n, "1/7", date(2026, 11, 14))
        self.assertAlmostEqual(i["min_price"], 3600, delta=2)
        # a 4 dias ainda na F5: um degrau por vez (F4), não dois de uma vez
        i = item(n, "1/7", date(2026, 11, 16))
        self.assertAlmostEqual(i["min_price"], 3600, delta=2)
        # a 4 dias já na F4: 2º degrau (F3)
        self.assertEqual(pace.degrau_atras_da_ordem(self.cfg, {"degraus_atras": {"VK7": [3600, 3200, 2800, 2400]}},
                                                    "VK7", date(2026, 11, 20), 4, 10, 60, 3600)[1], 2)
        # com venda nova depois da ordem o preço fica na reta (acima do degrau): o degrau alcançado é medido pela reta
        # (revisão de 04/11: sem isso a descida travava no 1º degrau)
        dg4 = {"degraus_atras": {"VK7": [3600, 3200, 2800, 2400]}}
        self.assertEqual(pace.degrau_atras_da_ordem(self.cfg, dg4, "VK7", date(2026, 11, 20), 4, 10, 60, 4100,
                                                    reta=lambda x: x + 500)[1], 2)
        self.assertEqual(pace.degrau_atras_da_ordem(self.cfg, dg4, "VK7", date(2026, 11, 20), 4, 10, 60, 4100)[1], 1)
        # a 2 dias na F5, abaixo da curva: só o 1º degrau (antes pulava direto para a F2)
        self.assertEqual(pace.degrau_atras_da_ordem(self.cfg, {"degraus_atras": {"VK7": [3600, 3200, 2800, 2400]}},
                                                    "VK7", date(2026, 11, 20), 2, 80, 87, 4000)[1], 1)
        # a 6 dias com a noite quase cheia (6/7, acima da curva): fica na F5
        i = item(n, "6/7", date(2026, 11, 14))
        self.assertTrue(i is None or i["min_price"] >= 3999, i and i["min_price"])
        # revisão de 04/11: a D3 com 5/7 (71%, curva 82%) a noite também desce (antes ficava parada por ter 70% ou mais)
        i = item(n, "5/7", date(2026, 11, 17))
        self.assertIsNotNone(i)
        self.assertLess(i["min_price"], 3999)

        # revisão de 04/11: voltando à curva depois de descer, sobe no máximo o passo da antecedência por vez
        def volta(mu, hoje, preco):
            o = {"id": "o-f5", "tipo": "alvo_por_data", "quartos": ["VK7"], "de": n, "ate": n, "percentil": 90,
                 "passo_livre": True, "noites": [n], "escada_vendas": True, "pisos_enviados": {"VK7": 4000},
                 "topo_enviados": {"VK7": 4000}, "degraus_atras": {"VK7": [3600, 3200, 2800, 2400]},
                 "degraus_dias": [7, 5, 3, 1], "vendidas_base": {"VK7": {n: 1}}, "libera": ["acima_15"],
                 "ocupacao_max": 0.7, "frente_ocupacao": 0.5}
            cal = {"VK7": {n: {"price": str(preco), "min_price": str(preco), "max_price": str(preco), "mu_occupancy": mu}}}
            res = pace.plano(self.cfg, {"noites": {n: an}, "por_tipo": {}}, cal, hoje, {"o-f5": o},
                             {"passos": []}, dias=30, regra_j_ativa=False)
            return [x for x in res["itens"] if x["quarto"] == "VK7" and x["data"] == n][0]
        hoje3 = date(2026, 11, 17)
        i = volta("6/7", hoje3, 2800)
        self.assertGreater(i["min_price"], 2800)
        self.assertLessEqual(i["min_price"], 2800 * (1 + pace.pmax(self.cfg, 3) / 100) + 2)
        # nunca abaixo do piso do dono
        cfg = self.cfg
        v = pace.degrau_atras_da_ordem(cfg, {"degraus_atras": {"VK7": [10, 10, 10, 10]}}, "VK7", date(2026, 11, 10), 1, 0, 50)
        self.assertGreaterEqual(v[0], pace.pisos_enviados(cfg, "VK7", date(2026, 11, 10))[0])
        self.assertIsNone(pace.degrau_atras_da_ordem(cfg, {"degraus_atras": {"VK7": [1, 1, 1, 1]}}, "VK7",
                                                     date(2026, 11, 10), 9, 0, 50))

    def test_piso_nunca_acima_do_maximo_do_anuncio(self):
        """Revisão de 04/11: com a ordem no máximo do anúncio (Natal), o piso em % inteiro da base fica dentro do máximo,
        e a ordem do Recanto (Moinhos <= Panorâmica II <= Panorâmica I) se mantém."""
        import pace
        from validar_plano import em_reais, piso_pct
        self.cfg["parametros"]["pace"]["escada_vendas"]["ativa"] = True
        n = "2026-12-24"
        an = {"p25": 1000, "p50": 1500, "p75": 2000, "p90": 3000, "max": 4000, "n": 40, "busca_em": "2026-11-03",
              "tipo": "natal", "p50_medido": True}
        qs = ["Q7", "Q2", "Double"]
        o = {"id": "o-natal", "tipo": "alvo_por_data", "quartos": qs, "de": n, "ate": n, "percentil": 90, "noites": [n],
             "passo_livre": True, "escada_vendas": True, "pisos_enviados": {q: 5000 for q in qs},
             "topo_enviados": {q: 5000 for q in qs}, "vendidas_base": {q: {n: 0} for q in qs}, "libera": ["acima_15"],
             "ocupacao_max": 0.7, "frente_ocupacao": 0.5}
        cal = {q: {n: {"price": "3000", "min_price": "3000", "max_price": "5000",
                       "mu_occupancy": f"0/{self.cfg['por_curto'][q]['unidades']}"}} for q in qs}
        res = pace.plano(self.cfg, {"noites": {n: an}, "por_tipo": {}}, cal, date(2026, 11, 4), {"o-natal": o},
                         {"passos": []}, dias=60, regra_j_ativa=False)
        ef = {}
        for it in res["itens"]:
            if it["data"] == n and it["quarto"] in qs:
                q = self.cfg["por_curto"][it["quarto"]]
                ef[it["quarto"]] = em_reais(q, piso_pct(q, float(it["min_price"])))
                self.assertLessEqual(ef[it["quarto"]], float(q["max"]))
        self.assertEqual(set(ef), set(qs))
        self.assertLessEqual(ef["Q7"], ef["Q2"] + 1)
        self.assertLessEqual(ef["Q2"], ef["Double"] + 1)
        self.assertGreater(ef["Q7"], 4900)
        # o validador barra piso efetivo acima do máximo
        e = erros([item(quarto="Q7", data=n, min_price=5005, excecao="dono", ordem_id="o")])
        self.assertTrue(any("acima do máximo do anúncio" in x for x in e), e)

    def test_pisos_enviados(self):
        import pace
        # dia de semana fora de feriado: R$ 500 Genius ÷ 0,63 (CFG do teste) = R$ 794 > mínimo R$ 800? não: vale o mínimo
        piso, origem = pace.pisos_enviados(self.cfg, "Q7", date(2026, 11, 10))
        self.assertAlmostEqual(piso, max(800, 500 / 0.63), places=0)
        # fds: R$ 850 ÷ 0,61 = R$ 1.393 (fora do plano do dono de 09/11: sexta 05/03/2027)
        piso, origem = pace.pisos_enviados(self.cfg, "Q7", date(2027, 3, 5))
        self.assertAlmostEqual(piso, 850 / 0.61, places=0)
        # no plano do dono (10/11/2026 a 28/02/2027, decisão 2): sem o R$ 850, vale o padrão de qualidade (R$ 1.000)
        piso, origem = pace.pisos_enviados(self.cfg, "Q7", date(2026, 11, 13))
        self.assertAlmostEqual(piso, 1000, places=0)
        self.assertIn("padrão de qualidade", origem)
        # feriado (Finados): piso real R$ 800 ÷ 0,42 = R$ 1.905
        piso, origem = pace.pisos_enviados(self.cfg, "Q7", date(2026, 11, 1))
        self.assertAlmostEqual(piso, 800 / 0.42, places=0)
        self.assertIn("feriado", origem)

    def _cal(self, preco, vend, u, noite="2026-11-24", piso=None):
        return {noite: {"date": noite, "price": str(preco), "mu_occupancy": f"{vend}/{u}", "num_bookings": str(vend),
                        "min_price": str(piso if piso is not None else preco), "max_price": "5000", "min_stay": "1"}}

    def test_plano_desce_quando_atras_e_sobe_quando_a_frente(self):
        import pace
        hoje = date(2026, 10, 30)
        anc = {"noites": {"2026-11-04": {"p25": 302, "p50": 388, "p75": 600, "p90": 745, "max": 846, "n": 20, "busca_em": "2026-10-30", "tipo": "semana"},
                          "2026-11-24": {"p25": 286, "p50": 348, "p75": 373, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30", "tipo": "semana"}}, "por_tipo": {}}
        ordens = {}
        passos = {"passos": []}
        # Moinhos a R$ 1.232 (público R$ 776), 0 de 7 vendidas a D5: muito atrás → alvo p40 R$ 345 público = R$ 548
        # enviados; passo limitado a −15% (D4-7) → R$ 1.047, acima do piso do dono (R$ 500 ÷ 0,63 = R$ 794) e do mínimo
        cals = {"Q7": self._cal(1232, 0, 7, noite="2026-11-04")}
        res = pace.plano(self.cfg, anc, cals, hoje, ordens, passos, dias=30, regra_j_ativa=True)
        it = [x for x in res["itens"] if x["quarto"] == "Q7"][0]
        self.assertEqual(it["min_price"], 1047)
        self.assertNotIn("max_price", it)  # preço preso no piso: basta baixar o piso, sem teto
        # com o algoritmo acima do piso vigente (R$ 1.232 contra piso R$ 900), a descida vai com teto no novo valor
        cals = {"Q7": self._cal(1232, 0, 7, noite="2026-11-04", piso=900)}
        res = pace.plano(self.cfg, anc, cals, hoje, ordens, passos, dias=30, regra_j_ativa=True)
        it = [x for x in res["itens"] if x["quarto"] == "Q7"][0]
        self.assertEqual((it["min_price"], it["max_price"]), (1047, 1047))
        # 1 de 7 a D25 (14% contra ~10%): no ritmo; alvo p65 (R$ 576 enviados) bem abaixo de R$ 1.232 → desce o passo
        # máximo de D8-30 (−10%) = R$ 1.108, ainda longe do piso do dono (R$ 800)
        res = pace.plano(self.cfg, anc, {"Q7": self._cal(1232, 1, 7)}, hoje, ordens, passos, dias=30)
        it = [x for x in res["itens"] if x["quarto"] == "Q7"][0]
        self.assertEqual((it["pace"]["direcao"], it["min_price"]), ("desce", 1108))
        self.assertEqual(res["linhas"][0]["novo"], 1108)
        # já no piso do dono (R$ 800 = mínimo do anúncio): o alvo pede menos, o piso segura → sem item, presa no piso
        res = pace.plano(self.cfg, anc, {"Q7": self._cal(800, 1, 7)}, hoje, ordens, passos, dias=30)
        self.assertEqual(res["itens"], [])
        self.assertTrue(res["linhas"][0]["preso_no_piso"])
        # VK7 à frente (5 de 7 a D25 contra 10%) em dia de semana: o alvo p65 (R$ 558 enviados) está abaixo do preço,
        # e à frente nunca desce → segura, sem item (e com R$ 2.500 também segura)
        res = pace.plano(self.cfg, anc, {"VK7": self._cal(947, 5, 7)}, hoje, ordens, passos, dias=30)
        self.assertEqual(res["itens"], [])
        self.assertEqual((res["linhas"][0]["status"], res["linhas"][0]["direcao"]), ("frente", None))
        res = pace.plano(self.cfg, anc, {"VK7": self._cal(2500, 5, 7)}, hoje, ordens, passos, dias=30)
        self.assertEqual([x for x in res["itens"] if x["quarto"] == "VK7"], [])
        # Moinhos à frente numa sexta a D7 (5 de 7 contra curva 50%): alvo p90 do Recanto (R$ 1.080 público = R$ 1.714
        # enviados), passo limitado a +15% → R$ 1.417 pelo piso, teto no alvo (revisão de 31/10: teto solto deixava o
        # algoritmo pular além do passo)
        anc_fds = {"noites": {"2026-11-06": {"p25": 456, "p50": 653, "p75": 653, "p90": 1080, "max": 1144, "n": 24,
                                             "busca_em": "2026-10-30", "tipo": "fds"}}, "por_tipo": {}}
        res = pace.plano(self.cfg, anc_fds, {"Q7": self._cal(1232, 5, 7, noite="2026-11-06")}, hoje, ordens, passos, dias=30)
        it = [x for x in res["itens"] if x["quarto"] == "Q7"][0]
        self.assertEqual((it["pace"]["direcao"], it["min_price"], it["max_price"]), ("sobe", 1417, 1714))
        # noite esgotada fica fora (Regra J)
        cals = {"VK7": self._cal(947, 7, 7)}
        res = pace.plano(self.cfg, anc, cals, hoje, ordens, passos, dias=30)
        self.assertEqual(res["itens"], [])
        self.assertTrue(any("esgotada" in x["motivo"] for x in res["fora"]))

    def test_protecao_esgotada_e_ajuste_de_tetos(self):
        import pace
        hoje = date(2026, 10, 30)
        anc = {"noites": {"2026-11-24": {"p25": 286, "p50": 348, "p75": 373, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30", "tipo": "semana"}}, "por_tipo": {}}
        # Regra J ativa: esgotada fica fora, sem item
        cal = {"2026-11-24": {"date": "2026-11-24", "price": "1848", "mu_occupancy": "7/7", "num_bookings": "7", "min_price": "1848", "max_price": "1848", "min_stay": "1"}}
        res = pace.plano(self.cfg, anc, {"Q7": cal}, hoje, {}, {"passos": []}, dias=30, regra_j_ativa=True)
        self.assertEqual(res["itens"], [])
        # Regra J desligada, piso = teto sem regra por data conhecida (legado da Regra J): piso de proteção p90 (R$ 579 ÷
        # 0,63 = R$ 919 → 920) e teto livre
        res = pace.plano(self.cfg, anc, {"Q7": cal}, hoje, {}, {"passos": []}, dias=30, regra_j_ativa=False)
        it = res["itens"][0]
        self.assertTrue(it["protecao"])
        self.assertEqual((it["min_price"], it["max_price"]), (920, 5000.0))
        # revisão de 12/11 (a proteção só sobe o piso): piso = teto da escada (regra por data sem Regra J) acima do p90 →
        # o teto sai e o piso da escada fica; o da Regra J antiga desce ao p90 como antes
        rg_escada = {"Q7": {"2026-11-24": {"date": "2026-11-24", "min_price": 58, "min_price_type": "percent_base", "max_price": 58,
                                           "max_price_type": "percent_base", "reason": "Escada de vendas (dono 01/11): 6/7 vendidas"}}}
        it_e = pace.plano(self.cfg, anc, {"Q7": cal}, hoje, {}, {"passos": []}, dias=30, regra_j_ativa=False, regras=rg_escada)["itens"][0]
        self.assertEqual(it_e["max_price"], 5000.0)
        self.assertGreaterEqual(it_e["min_price"], 1848)
        self.assertIn("mantido", it_e["motivo"])
        rg_j = {"Q7": {"2026-11-24": dict(rg_escada["Q7"]["2026-11-24"], reason="Regra J: suíte esgotada no topo do mercado")}}
        it_j = pace.plano(self.cfg, anc, {"Q7": cal}, hoje, {}, {"passos": []}, dias=30, regra_j_ativa=False, regras=rg_j)["itens"][0]
        self.assertEqual(it_j["min_price"], 920)
        # já protegida (piso igual, sem teto): sem item
        cal2 = {"2026-11-24": dict(cal["2026-11-24"], min_price="920", max_price="5000")}
        res = pace.plano(self.cfg, anc, {"Q7": cal2}, hoje, {}, {"passos": []}, dias=30, regra_j_ativa=False)
        self.assertEqual(res["itens"], [])
        # 31/10: a proteção só sobe o piso (piso vigente mais alto e sem teto fica) e, sem min_price no calendário
        # (coleta resumida), lê o piso da regra vigente em percent_base (Q7 base 1173: -21% = R$ 926,67)
        cal3 = {"2026-11-24": dict(cal["2026-11-24"], min_price="1100", max_price="5000")}
        self.assertEqual(pace.plano(self.cfg, anc, {"Q7": cal3}, hoje, {}, {"passos": []}, dias=30, regra_j_ativa=False)["itens"], [])
        cal4 = {"2026-11-24": {k: v for k, v in cal["2026-11-24"].items() if k not in ("min_price", "max_price")}}
        rg = {"Q7": {"2026-11-24": {"date": "2026-11-24", "min_price": -21, "min_price_type": "percent_base"}}}
        self.assertEqual(pace.plano(self.cfg, anc, {"Q7": cal4}, hoje, {}, {"passos": []}, dias=30, regra_j_ativa=False, regras=rg)["itens"], [])
        # sem piso no calendário e sem regra: piso efetivo desconhecido (o PriceLabs pode ter piso de fds próprio), não grava
        self.assertEqual(pace.plano(self.cfg, anc, {"Q7": cal4}, hoje, {}, {"passos": []}, dias=30, regra_j_ativa=False)["itens"], [])
        # ajustar_tetos: regra vigente com teto → apagar + item sem max_price herdando min_stay; sem teto → só tira o max_price
        regras = {"Q7": {"2026-11-24": {"date": "2026-11-24", "min_price": "57", "max_price": "57", "min_stay": 2}}}
        itens, apagar = pace.ajustar_tetos(self.cfg, [it, {"tipo": "data", "quarto": "Q7", "data": "2026-11-25", "min_price": 1000, "max_price": 5000.0, "motivo": "x"}], regras)
        self.assertEqual(len(apagar), 1)
        self.assertEqual(apagar[0]["data"], "2026-11-24")
        self.assertNotIn("max_price", itens[0])
        self.assertEqual(itens[0]["min_stay"], 2)
        self.assertNotIn("max_price", itens[1])
        # regra com validade também é apagada e regravada
        regras = {"Q7": {"2026-11-25": {"date": "2026-11-25", "min_price": "10", "lead_time_expiry": 5}}}
        itens, apagar = pace.ajustar_tetos(self.cfg, [{"tipo": "data", "quarto": "Q7", "data": "2026-11-25", "min_price": 1000, "max_price": 5000.0, "motivo": "x"}], regras)
        self.assertEqual([x["data"] for x in apagar], ["2026-11-25"])
        # 04/11: noite esgotada numa ordem de régua (alvo_por_data com pisos_enviados) não fica abaixo do piso da ordem
        ordem = {"id": "dono-teste-regua", "tipo": "alvo_por_data", "quartos": ["Q7"], "de": "2026-11-24", "ate": "2026-11-24",
                 "noites": ["2026-11-24"], "percentil": 65, "escada_vendas": True, "pisos_enviados": {"Q7": 1400},
                 "piso_atras": {"Q7": 1220}, "gatilho_dias": 7}
        res = pace.plano(self.cfg, anc, {"Q7": cal}, hoje, {"dono-teste-regua": ordem}, {"passos": []}, dias=30,
                         regra_j_ativa=False)
        self.assertEqual(res["itens"][0]["min_price"], 1400)
        # piso de ordem menor que a proteção (base do mercado): fica a proteção p90
        ordem2 = dict(ordem, pisos_enviados={"Q7": 600})
        res = pace.plano(self.cfg, anc, {"Q7": cal}, hoje, {"dono-teste-regua": ordem2}, {"passos": []}, dias=30,
                         regra_j_ativa=False)
        self.assertEqual(res["itens"][0]["min_price"], 920)

    def test_vendidas_total_aceita_formato_da_coleta(self):
        from comum import vendidas_total
        self.assertEqual(vendidas_total({"multi_unit_occupancy": "4/7"}, 7), (4, 7))
        self.assertEqual(vendidas_total({"mu_occupancy": "2/6", "multi_unit_occupancy": "4/6"}, 6), (2, 6))
        self.assertEqual(vendidas_total({"mu_occupancy": "-1", "num_bookings": "1"}, 1), (1, 1))

    def test_revisao_rotina_3110_coleta_resumida_e_regra_g_em_todas_as_noites(self):
        import pace
        hoje = date(2026, 10, 31)
        # (1) coleta resumida (sem min/max): o piso vigente vem da regra; preço no piso → desce só com piso, sem teto
        noite = "2026-12-04"
        anc = {"noites": {noite: {"p25": 400, "p50": 554, "p75": 650, "p90": 789, "max": 900, "n": 18, "busca_em": "2026-10-30",
                                  "tipo": "fds", "p50_medido": True}}, "por_tipo": {}}
        base = {"date": noite, "price": "2472", "num_bookings": "0", "multi_unit_occupancy": "1/6"}
        regras = {"Double": {noite: {"date": noite, "min_price": 67, "min_price_type": "percent_base"}}}
        for cal in ({"Double": {noite: dict(base)}}, {"Double": {noite: dict(base, min_price="2472", max_price="5000")}}):
            its = pace.plano(self.cfg, anc, cal, hoje, {}, {"passos": []}, dias=40, regra_j_ativa=False, regras=regras)["itens"]
            self.assertEqual([(i["min_price"], i.get("max_price")) for i in its if i["quarto"] == "Double"], [(2348, None)])
        # (2) Regra G em noite que o motor não mexeu: Balcony a 99% da King Spa 7 livre desce a 90% (−33% = R$ 850,90)
        n2 = "2026-12-14"
        cals = {"VK7": {n2: {"price": "947", "min_price": "947", "max_price": "5000", "mu_occupancy": "1/7"}},
                "VK2": {n2: {"price": "1041", "min_price": "1041", "max_price": "5000", "mu_occupancy": "1/2"}},
                "Balcony": {n2: {"price": "940", "min_price": "940", "max_price": "940", "mu_occupancy": "0/6"}}}
        its = pace.coerencia(self.cfg, cals, {}, [], hoje, {})
        self.assertEqual([(i["quarto"], i["min_price"], i["max_price"], i["ordem_id"]) for i in its],
                         [("Balcony", 850.9, 850.9, "dono-2026-10-07-regra-g")])
        # noite bloqueada sem reserva fica de fora
        self.assertEqual(pace.coerencia(self.cfg, cals, {}, [], hoje, {}, bloqueios={("Balcony", n2)}), [])
        # (3) feriado: a Regra G só baixa (25/12: VK2 R$ 2.578 → Balcony até 90%, sem passar do piso de feriado)
        n3 = "2026-12-25"
        cal3 = {"VK7": {n3: {"price": "3000", "mu_occupancy": "0/7"}}, "VK2": {n3: {"price": "2578.1", "mu_occupancy": "0/2"}},
                "Balcony": {n3: {"price": "2425.7", "min_price": "2425.7", "max_price": "2425.7", "mu_occupancy": "0/6"}}}
        its = pace.coerencia(self.cfg, cal3, {}, [], hoje, {})
        self.assertEqual(len(its), 1)
        piso_fer = pace.piso_com_ordem(self.cfg, "Balcony", date(2026, 12, 25), {})[0]
        self.assertTrue(its[0]["min_price"] == its[0]["max_price"] <= max(2578.1 * 0.9, piso_fer + 13))
        self.assertTrue(its[0]["min_price"] >= piso_fer - 0.01)
        # feriado com a Balcony já abaixo dos 90%: não sobe
        cal4 = {k: {n3: dict(v[n3])} for k, v in cal3.items()}
        cal4["Balcony"][n3].update(price="2000", min_price="2000", max_price="2000")
        self.assertEqual(pace.coerencia(self.cfg, cal4, {}, [], hoje, {}), [])

    def test_ordem_alvo_por_data_base_do_mercado(self):
        """Dono 01/11: 'baixar o valor para a base do mercado para forçar as reservas' (Recanto)."""
        import pace
        hoje = date(2026, 11, 1)
        n = "2026-11-10"  # terça, D9
        anc = {"noites": {n: {"p25": 286, "p50": 388, "p75": 500, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30",
                              "tipo": "semana", "p50_medido": True}}, "por_tipo": {}}
        ordem = {"id": "dono-teste-base", "tipo": "alvo_por_data", "quartos": ["Q7", "Double", "Q2"], "de": "2026-11-01",
                 "ate": "2026-11-30", "percentil": 50, "passo_livre": True, "noites": [n],
                 "pisos_enviados": {"Q7": 560, "Double": 630, "Q2": 595}, "libera": ["abaixo_piso", "acima_15"]}
        ordens = {ordem["id"]: ordem}
        cal = {"Q7": {n: {"price": "1232", "min_price": "1232", "max_price": "5000", "mu_occupancy": "3/7"}},
               "Double": {n: {"price": "1300", "min_price": "1220", "max_price": "5000", "mu_occupancy": "1/6"}},
               "Q2": {n: {"price": "1260", "min_price": "1260", "max_price": "1260", "mu_occupancy": "0/2"}}}
        res = pace.plano(self.cfg, anc, cal, hoje, ordens, {"passos": []}, dias=12, regra_j_ativa=False)
        its = {(i["quarto"], i["data"]): i for i in res["itens"]}
        q7 = its[("Q7", n)]
        # p50 R$ 388 público ÷ 0,63 = R$ 616 enviados, direto (sem o limite de 10% a D9), com a ordem citada
        self.assertEqual(q7["min_price"], 615)
        self.assertEqual(q7["ordem_id"], "dono-teste-base")
        self.assertEqual(q7["excecao"], "dono")
        # Panorâmica I no piso de segurança (R$ 630), Panorâmica II entre as duas pelo piso da ordem (não pelo R$ 500 Genius)
        self.assertEqual(its[("Double", n)]["min_price"], 630)
        self.assertTrue(615 <= its[("Q2", n)]["min_price"] <= 630)
        # sem a ordem: passo limitado (10% a D9) e piso do dono (R$ 500 no Genius 3 = R$ 1.220)
        sem = {(i["quarto"], i["data"]): i for i in pace.plano(self.cfg, anc, cal, hoje, {}, {"passos": []}, dias=12, regra_j_ativa=False)["itens"]}
        self.assertGreaterEqual(sem[("Q7", n)]["min_price"], 1108)
        # noite que vende bem (70% ou mais, ou à frente com metade ou mais) não desce mesmo com a ordem
        cal_f = {"Q7": {n: dict(cal["Q7"][n], mu_occupancy="5/7")}}
        res_f = pace.plano(self.cfg, anc, cal_f, hoje, ordens, {"passos": []}, dias=12, regra_j_ativa=False)
        self.assertFalse([i for i in res_f["itens"] if i["quarto"] == "Q7" and (i.get("pace") or {}).get("direcao") == "desce"])
        # revisão 01/11: noite que vende bem (5/7 = 71%) fica com o motor E com os pisos do dono (R$ 500 no Genius 3 =
        # R$ 1.220), sem citar a ordem da base; a D1 o status cai para ritmo e o motor desce, mas nunca abaixo do piso
        n9 = "2026-11-09"
        anc9 = {"noites": {n9: dict(anc["noites"][n])}, "por_tipo": {}}
        ordem9 = dict(ordem, noites=[n9])
        cal9 = {"Q7": {n9: {"price": "1232", "min_price": "1232", "max_price": "5000", "mu_occupancy": "5/7"}}}
        res9 = pace.plano(self.cfg, anc9, cal9, date(2026, 11, 8), {ordem9["id"]: ordem9}, {"passos": []}, dias=3, regra_j_ativa=False)
        piso_dono = pace.pisos_enviados(self.cfg, "Q7", date(2026, 11, 9))[0]
        self.assertGreater(piso_dono, 560)
        for i in res9["itens"]:
            self.assertGreaterEqual(i["min_price"], math.floor(piso_dono))
            self.assertNotEqual(i.get("ordem_id"), "dono-teste-base")
        # noite fora da lista `noites` (feriado) não entra na ordem
        ordem2 = dict(ordem, noites=["2026-11-11"])
        sem2 = {(i["quarto"], i["data"]): i for i in pace.plano(self.cfg, anc, cal, hoje, {ordem2["id"]: ordem2}, {"passos": []}, dias=12, regra_j_ativa=False)["itens"]}
        self.assertEqual(sem2[("Q7", n)]["min_price"], sem[("Q7", n)]["min_price"])

    def test_sem_efeito_tira_item_igual_ao_vigente(self):
        import pace
        cal = {"Balcony": {"2026-11-04": {"price": "724", "min_price": "724", "max_price": "724"}}}
        it = {"tipo": "data", "quarto": "Balcony", "data": "2026-11-04", "min_price": 723.9, "max_price": 723.9, "pace": {"direcao": "desce"}}
        fica, nulos = pace.sem_efeito(self.cfg, [it], cal, {}, set())
        self.assertEqual((fica, len(nulos)), ([], 1))
        # sem min/max no calendário, vale a regra vigente em percent_base (-43% de 1270 = 723,90)
        rg = {"Balcony": {"2026-11-04": {"min_price": -43, "max_price": -43}}}
        self.assertEqual(pace.sem_efeito(self.cfg, [it], {"Balcony": {"2026-11-04": {"price": "724"}}}, rg, set())[0], [])
        # valor diferente, noite a apagar ou min_stay novo: fica
        it2 = dict(it, min_price=635, max_price=635)
        self.assertEqual(pace.sem_efeito(self.cfg, [it2], cal, {}, set())[0], [it2])
        self.assertEqual(pace.sem_efeito(self.cfg, [it], cal, {}, {("Balcony", "2026-11-04")})[0], [it])
        self.assertEqual(pace.sem_efeito(self.cfg, [dict(it, min_stay=2)], cal, {}, set())[0][0]["min_stay"], 2)

    def test_piso_da_ordem_teto_vigente_e_ultima_unidade(self):
        import pace
        hoje = date(2026, 10, 31)
        anc = {"noites": {"2026-11-03": {"p25": 290, "p50": 388, "p75": 600, "p90": 745, "max": 846, "n": 20, "busca_em": "2026-10-30", "tipo": "semana"}}, "por_tipo": {}}
        ordem = {"o25": {"id": "o25", "quartos": ["Q7"], "de": "2026-11-02", "ate": "2026-11-08", "tipo": "piso_por_data",
                         "noites": ["2026-11-03"], "pisos_enviados": {"Q7": 739}, "libera": ["fixo", "abaixo_piso"]}}
        # Moinhos 1/7 a D3 com piso = teto da escada (R$ 1.079): atrás → −20% = R$ 863, acima do piso da ordem (R$ 739);
        # o teto antigo desce junto e o item leva a ordem do dono
        cal = {"2026-11-03": {"date": "2026-11-03", "price": "1079", "mu_occupancy": "1/7", "num_bookings": "1",
                              "min_price": "1079", "max_price": "1079", "min_stay": "1"}}
        res = pace.plano(self.cfg, anc, {"Q7": cal}, hoje, ordem, {"passos": []}, dias=10)
        it = [x for x in res["itens"] if x["quarto"] == "Q7"][0]
        self.assertEqual((it["min_price"], it["max_price"]), (863, 863))
        self.assertEqual((it["excecao"], it["ordem_id"]), ("dono", "o25"))
        # ordem do tipo piso_por_data não tira a noite do motor (preco_por_data tira)
        from ordens import ordens_por_data, piso_da_ordem
        self.assertEqual(ordens_por_data(ordem, "Q7", date(2026, 11, 3)), [])
        self.assertEqual(piso_da_ordem(ordem, "Q7", date(2026, 11, 3))[0], 739)
        self.assertIsNone(piso_da_ordem(ordem, "Q7", date(2026, 11, 4)))  # fora das noites listadas
        # sem a ordem, o item não leva exceção do dono; com o piso da ordem acima do passo, a noite fica presa nele
        res = pace.plano(self.cfg, anc, {"Q7": cal}, hoje, {}, {"passos": []}, dias=10)
        self.assertNotIn("excecao", res["itens"][0])
        ordem["o25"]["pisos_enviados"]["Q7"] = 950
        res = pace.plano(self.cfg, anc, {"Q7": cal}, hoje, ordem, {"passos": []}, dias=10)
        self.assertEqual(res["itens"][0]["min_price"], 950)
        self.assertIn("ordem do dono o25", res["linhas"][0]["preso_no_piso"])

    def test_protecao_ignora_piso_de_venda_e_respeita_afrodite(self):
        import pace
        hoje = date(2026, 10, 31)
        cfg = self.cfg
        cfg["parametros"]["regra_j"]["fator_publico"] = {"Recanto": 0.63, "Villa": 0.65}
        anc = {"noites": {"2026-11-08": {"p25": 300, "p50": 380, "p75": 450, "p90": 590, "max": 700, "n": 20, "busca_em": "2026-10-30", "tipo": "semana"},
                          "2026-11-14": {"p25": 456, "p50": 653, "p75": 653, "p90": 1080, "max": 1144, "n": 24, "busca_em": "2026-10-30", "tipo": "fds"}}, "por_tipo": {}}
        ordem = {"g300": {"id": "g300", "quartos": ["Afrodite", "Q7"], "de": "2026-11-02", "ate": "2026-11-08", "tipo": "piso_por_data",
                          "pisos_enviados": {"Afrodite": 800, "Q7": 739}, "libera": ["fixo", "abaixo_piso"]}}
        row = lambda noite, pr, nb, mn=None, mx=None, mu="-1": {"date": noite, "price": str(pr), "mu_occupancy": mu, "num_bookings": str(nb),
                                                                "min_price": str(mn if mn is not None else pr), "max_price": str(mx if mx is not None else pr), "min_stay": "1"}
        # Afrodite vendida no domingo 08/11 com a Regra J (R$ 2.460): a proteção não usa o piso de venda (R$ 800) e fica
        # acima da mais cara das outras à venda (+20%) e do mínimo do anúncio
        cals = {"Afrodite": {"2026-11-08": row("2026-11-08", 2460, 1)}, "Double": {"2026-11-08": row("2026-11-08", 1391, 3, mu="3/6")}}
        res = pace.plano(cfg, anc, cals, hoje, ordem, {"passos": []}, dias=10, regra_j_ativa=False)
        it = [x for x in res["itens"] if x["quarto"] == "Afrodite"][0]
        self.assertGreaterEqual(it["min_price"], round(1391 * 1.2))
        self.assertEqual(it["ordem_id"], "dono-2026-10-22-afrodite-mais-cara")
        # sábado 14/11 dentro de 95 dias: faixa R$ 1.600-1.800 públicos ÷ 0,63 = R$ 2.540-2.857, piso e teto (sem a
        # ordem do plano do dono de 09/11 nas ordens: apagar a ordem devolve a regra de antes; revisão de 10/11)
        cals = {"Afrodite": {"2026-11-14": row("2026-11-14", 5840, 1)}}
        res = pace.plano(cfg, anc, cals, hoje, ordem, {"passos": []}, dias=20, regra_j_ativa=False)
        it = [x for x in res["itens"] if x["quarto"] == "Afrodite"][0]
        self.assertEqual((it["min_price"], it["max_price"]), (round(1600 / 0.63), 2857))
        # com a ordem do plano (decisão 7, noites de 10/11/2026 a 28/02/2027) a faixa sai: só a proteção
        from ordens import carregar_ordens
        import plano_dono as PD
        com_plano = dict(ordem, **{PD.ORDEM_ID: carregar_ordens()[PD.ORDEM_ID]})
        res = pace.plano(cfg, anc, cals, hoje, com_plano, {"passos": []}, dias=20, regra_j_ativa=False)
        self.assertFalse([x for x in res["itens"] if x["quarto"] == "Afrodite" and x.get("max_price") == 2857])
        with PD.com_ordens(com_plano):
            self.assertIsNone(pace.regra_afrodite(cfg, cals, {}, date(2026, 11, 14), hoje)[1])
        with PD.com_ordens({}):
            self.assertEqual(pace.regra_afrodite(cfg, cals, {}, date(2026, 11, 14), hoje)[1], 2857)
        # fora do período (sábado 06/03/2027, dentro dos 95 dias de 01/03/2027) a faixa continua
        self.assertEqual(pace.regra_afrodite(cfg, {}, {}, date(2027, 3, 6), date(2027, 3, 1)),
                         (round(1600 / 0.63), round(1800 / 0.63)))

    def test_revisao_3110_afrodite_toda_noite_q2_no_piso_e_libera(self):
        import pace
        hoje = date(2026, 10, 31)
        noite = "2026-11-11"  # quarta
        anc = {"noites": {noite: {"p25": 286, "p50": 348, "p75": 373, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30", "tipo": "semana"}}, "por_tipo": {}}
        row = lambda pr, v, u, mn=None: {"date": noite, "price": str(pr), "mu_occupancy": f"{v}/{u}" if u > 1 else "-1",
                                         "num_bookings": str(v), "min_price": str(mn if mn is not None else pr), "max_price": "10000", "min_stay": "1"}
        # só a Afrodite tem passo (a Panorâmica I a R$ 1.687 fica): o piso dela não cai abaixo de 1,20 × 1.687
        cals = {"Afrodite": {noite: row(2040, 0, 1)}, "Double": {noite: row(1687, 3, 6)}, "Q7": {noite: row(1232, 0, 7)}}
        res = pace.plano(self.cfg, anc, cals, hoje, {}, {"passos": []}, dias=15)
        af = [x for x in res["itens"] if x["quarto"] == "Afrodite"]
        self.assertTrue(not af or af[0]["min_price"] >= 1.2 * 1687)
        # Panorâmica II na coerência nunca abaixo do piso dela (sexta: R$ 850 no Genius 3)
        sexta = "2026-11-06"
        anc2 = {"noites": {sexta: {"p25": 456, "p50": 653, "p75": 653, "p90": 1080, "max": 1144, "n": 24, "busca_em": "2026-10-30", "tipo": "fds"}}, "por_tipo": {}}
        r2 = lambda pr, v, u: {"date": sexta, "price": str(pr), "mu_occupancy": f"{v}/{u}", "num_bookings": str(v),
                               "min_price": str(pr), "max_price": str(pr), "min_stay": "1"}
        cals = {"Q7": {sexta: r2(2276, 6, 7)}, "Double": {sexta: r2(2279, 0, 6)}, "Q2": {sexta: r2(2274, 1, 2)}}
        ordem = {"fds": {"id": "fds", "quartos": ["Q7", "Double"], "de": sexta, "ate": sexta, "tipo": "piso_por_data",
                         "pisos_enviados": {"Q7": 720, "Double": 760}, "libera": ["fixo", "abaixo_piso"]}}
        res = pace.plano(self.cfg, anc2, cals, hoje, ordem, {"passos": []}, dias=10)
        q2 = [x for x in res["itens"] if x["quarto"] == "Q2"]
        piso_q2, _ = pace.pisos_enviados(self.cfg, "Q2", date(2026, 11, 6))
        self.assertTrue(q2 and q2[0]["min_price"] >= piso_q2 - 1)
        # validador: abaixo do piso de vitrine com ordem que não libera 'abaixo_piso' é ERRO
        it = item(quarto="Q7", data="2026-10-14", min_price=700, excecao="dono", ordem_id="dono-2026-10-21-ordem-recanto", preco_antes=1232)
        self.assertTrue(any("não libera 'abaixo_piso'" in e for e in erros([it])))
        it = item(quarto="Q7", data="2026-10-14", min_price=700, excecao="dono", ordem_id="dono-2026-10-26-genius-300", preco_antes=1232)
        self.assertFalse(any("não libera 'abaixo_piso'" in e for e in erros([it])))

    def test_coerencia_ultima_unidade_e_panoramica_2(self):
        import pace
        hoje = date(2026, 10, 31)
        noite = "2026-11-24"
        anc = {"noites": {noite: {"p25": 286, "p50": 348, "p75": 373, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30", "tipo": "semana"}}, "por_tipo": {}}
        row = lambda pr, v, u, mn=None, mx="5000": {"date": noite, "price": str(pr), "mu_occupancy": f"{v}/{u}", "num_bookings": str(v),
                                                   "min_price": str(mn if mn is not None else pr), "max_price": mx, "min_stay": "1"}
        # Moinhos com a última unidade a R$ 2.000 (6/7, à frente: segura); Panorâmica I 3/6 a R$ 1.500 desce; a
        # última unidade da Moinhos NÃO puxa a Panorâmica I de volta para R$ 2.000
        cals = {"Q7": {noite: row(2000, 6, 7)}, "Double": {noite: row(1500, 1, 6, mn=1100)}, "Q2": {noite: row(1950, 0, 2)}}
        res = pace.plano(self.cfg, anc, cals, hoje, {}, {"passos": []}, dias=30)
        db = [x for x in res["itens"] if x["quarto"] == "Double"][0]
        self.assertLess(db["min_price"], 1500)
        # a Panorâmica II (fora do passo de pace) entra na coerência: entre a Panorâmica I nova e a Moinhos
        q2 = [x for x in res["itens"] if x["quarto"] == "Q2"][0]  # R$ 1.950 acima do teto da faixa (75% do caminho)
        self.assertEqual(q2["ordem_id"], "dono-2026-10-21-ordem-recanto")
        self.assertGreaterEqual(q2["min_price"], db["min_price"])
        self.assertLessEqual(q2["max_price"], 2000)
        # Panorâmica II já dentro da faixa: a coerência não cria item (não mexe no piso vigente)
        cals["Q2"] = {noite: row(1700, 0, 2)}
        res = pace.plano(self.cfg, anc, cals, hoje, {}, {"passos": []}, dias=30)
        self.assertEqual([x for x in res["itens"] if x["quarto"] == "Q2"], [])

    def test_plano_respeita_ordem_do_dono_cadencia_e_quarto_fora(self):
        import pace
        hoje = date(2026, 10, 30)
        anc = {"noites": {"2026-11-24": {"p25": 286, "p50": 348, "p75": 373, "p90": 579, "max": 724, "n": 19, "busca_em": "2026-10-30", "tipo": "semana"}}, "por_tipo": {}}
        cals = {"Q7": self._cal(1232, 1, 7)}
        ordens = {"o1": {"id": "o1", "quartos": ["Q7"], "de": "2026-11-24", "ate": "2026-11-24", "tipo": "preco_por_data", "libera": ["fixo"]}}
        res = pace.plano(self.cfg, anc, cals, hoje, ordens, {"passos": []}, dias=30)
        self.assertEqual(res["itens"], [])
        self.assertIn("ordem do dono por data", res["fora"][0]["motivo"])
        # passo recente na mesma direção ainda não chegado ao canal: segura
        passos = {"passos": [{"quarto": "Q7", "noite": "2026-11-24", "direcao": "desce", "gravado_em": "2026-10-30T10:00+00:00", "chegou_ao_canal": False}]}
        import datetime as _dt
        res = pace.plano(self.cfg, anc, cals, hoje, {}, passos, dias=30, agora=_dt.datetime(2026, 10, 30, 14, tzinfo=_dt.timezone.utc))
        self.assertEqual(res["itens"], [])
        self.assertTrue(any(x.get("cadencia") for x in res["linhas"]))
        # Panorâmica II fora do motor (tarifa fixa na Booking)
        cfg = self.cfg
        cfg["por_curto"]["Q2"]["fora_do_motor"] = True
        res = pace.plano(cfg, anc, {"Q2": self._cal(1240, 0, 2)}, hoje, {}, {"passos": []}, dias=30)
        self.assertEqual(res["itens"], [])


class TestFaixasDono(unittest.TestCase):
    """Faixas de preço do dono (pedido de 04/11/2026): percentis do mercado com hidro por tipo de noite."""

    def test_quantil_posicao_e_tipo(self):
        import faixas_dono as f
        cfg = config_de_teste.carregar()       # Consciência Negra de 19 a 21/11 (feriado fixo dos testes)
        self.assertEqual(f.quantil([100, 200, 300, 400, 500], 50), 300)
        self.assertEqual(f.quantil([100, 200], 25), 125)
        fx = {"F1": 400, "F2": 650, "F3": 880, "F4": 1100, "F5": 1570}
        self.assertEqual(f.posicao(300, fx), "abaixo da F1")
        self.assertEqual(f.posicao(660, fx), "≈F2")
        self.assertEqual(f.posicao(770, fx), "entre F2 e F3")
        self.assertEqual(f.posicao(2000, fx), "acima da F5")
        casos = {date(2026, 11, 17): "semana", date(2026, 11, 28): "fds", date(2026, 11, 20): "feriado",
                 date(2026, 12, 23): "natal", date(2026, 12, 27): "entre_festas", date(2026, 12, 28): "entre_festas",
                 date(2026, 12, 29): "entre_festas", date(2026, 12, 30): "reveillon", date(2027, 1, 2): "reveillon",
                 date(2027, 1, 23): "fds",              # Aniversário de SP: o mercado trata como fim de semana
                 date(2027, 7, 13): "inverno_semana", date(2027, 5, 27): "inverno_fds", date(2027, 7, 9): "inverno_fds",
                 date(2027, 4, 21): "feriado"}
        for d, t in casos.items():
            self.assertEqual(f.tipo_da_noite(d, cfg), t, d)

    def test_gerar_ordens_por_faixa(self):
        """Ordem do dono de 04/11: F5 no feriado com descida gradual, F2 na semana com gatilho de D7, piso do dono e
        máximo do anúncio; a ordem antiga perde a noite por quarto e a ordem do dono mais nova vence a regra."""
        import faixas_dono as f
        from pace import pisos_enviados
        cfg = config_de_teste.carregar()       # Consciência Negra de 19 a 21/11 (feriado fixo dos testes)
        hid = {"25": 600, "50": 700, "65": 900, "75": 1100, "90": 5000}
        fx = {"estadias": [], "por_tipo": {t: {"hidro": dict(hid)} for t in f.TIPOS}}
        regra = {"id_base": "t-faixa", "data": "2026-11-04", "texto": "t",
                 "regras": [{"tipos": ["feriado"], "faixa": 5, "descida_gradual": True},
                            {"tipos": ["semana"], "faixa": 2}]}
        hoje, fer, sem = date(2026, 11, 4), date(2026, 11, 20), date(2026, 11, 17)
        velha = {"id": "velha", "data": "2026-11-01", "tipo": "alvo_por_data", "quartos": ["Q7", "VK7"],
                 "de": "2026-11-17", "ate": "2026-11-20"}
        nova = {"id": "nova", "data": "2026-11-05", "tipo": "alvo_por_data", "quartos": ["VK7"],
                "de": "2026-11-17", "ate": "2026-11-17"}
        novas, fora = f.gerar_ordens(fx, cfg, regra, {}, hoje, 16, {"velha": velha, "nova": nova}, "2026-11-04T14:00+00:00")
        por = {(o["pousada_faixa"], o["de"]): o for o in novas}
        o5 = por[("Recanto", fer.isoformat())]
        self.assertEqual(o5["faixa"], 5)
        # F5 acima do máximo: o máximo da noite (dono 16/11: R$ 6.000 só de 30/12 a 02/01; R$ 5.000 nas outras)
        from comum import maximo_da_noite
        self.assertEqual(o5["pisos_enviados"]["Q7"], maximo_da_noite(cfg, "Q7", fer))
        self.assertEqual(o5["degraus_dias"], [7, 5, 3, 1])
        self.assertEqual(len(o5["degraus_atras"]["Q7"]), 4)                                 # F4, F3, F2, F1
        o2 = por[("Recanto", sem.isoformat())]
        piso_dono = pisos_enviados(cfg, "Q7", sem)[0]
        self.assertGreaterEqual(o2["pisos_enviados"]["Q7"], piso_dono)                      # nunca abaixo do piso do dono
        # gatilho por semana: terça 17/11 dispara quando o domingo 15/11 chega a D7 (7 + 2), depois de 2 dias de ordem
        self.assertEqual((o2["gatilho_dias"], o2["gatilho_min_dias"]), (9, 2))
        self.assertGreaterEqual(o2["piso_atras"]["Q7"], piso_dono)
        self.assertNotIn("abaixo_piso", o2["libera"])
        # Afrodite (+5% no feriado) e Balcony (-10%) entram como na tabela; tudo dentro do máximo do anúncio
        rz = f.razao("Recanto", 16)
        self.assertEqual(o5["pisos_enviados"]["Afrodite"], round(min(10000, max(hid["90"] * 1.05 / rz, 1500)), 2))
        ov = por[("Villa", fer.isoformat())]
        self.assertEqual(ov["quartos"], ["VK7", "VK2", "Balcony"])
        self.assertLessEqual(ov["pisos_enviados"]["Balcony"], ov["pisos_enviados"]["VK2"])
        for o in novas:
            for q in o["quartos"]:
                self.assertLessEqual(o["pisos_enviados"][q], float(cfg["por_curto"][q]["max"]))
                for v in (o.get("degraus_atras") or {}).get(q, []):
                    self.assertLessEqual(v, o["pisos_enviados"][q])
        # a ordem do dono de 05/11 (mais nova que a regra) fica com a King Spa 7 em 17/11; a King Spa 2 entra na faixa
        self.assertEqual(por[("Villa", sem.isoformat())]["quartos"], ["VK2", "Balcony"])
        self.assertNotIn("nova", fora)
        noites = ["2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"]   # 18/11 semana; 19-20/11 Consciência Negra
        self.assertEqual(fora["velha"], {"Q7": noites, "VK7": noites[1:]})
        self.assertNotIn(("Recanto", "2026-11-21"), por)                                    # sábado comum de nov: fora da regra
        # F3 (sexta 27/11): gatilho de D7 desce à F2, mas nunca abaixo do piso do dono, nem herdando a suspensão de
        # piso ('abaixo_piso') da ordem antiga substituída (página "Como pedir": "Nunca abaixo do seu piso")
        regra3 = dict(regra, regras=[{"tipos": ["fds"], "faixa": 3, "noites": ["2026-11-27"]}])
        sus = {"id": "sus", "data": "2026-11-01", "tipo": "alvo_por_data", "quartos": ["Q7"], "de": "2026-11-27",
               "ate": "2026-11-27", "libera": ["abaixo_piso"], "pisos_enviados": {"Q7": 500}}
        n3, f3s = f.gerar_ordens(fx, cfg, regra3, {}, hoje, 30, {"sus": sus}, "2026-11-04T14:00+00:00")
        o3 = [o for o in n3 if o["pousada_faixa"] == "Recanto"][0]
        self.assertEqual(o3["gatilho_dias"], 7)                                      # sexta abre o bloco do fds
        import plano_dono as PD
        with PD.com_ordens({"sus": sus}):  # as mesmas ordens do gerar_ordens (sem a do plano: o R$ 850 de antes)
            piso_fds = pisos_enviados(cfg, "Q7", date(2026, 11, 27))[0]
        self.assertEqual(o3["piso_atras"]["Q7"], round(max(hid["50"] / f.razao("Recanto", 0), piso_fds), 2))
        self.assertNotIn("abaixo_piso", o3["libera"])
        self.assertEqual(f3s["sus"], {"Q7": ["2026-11-27"]})
        # noites fora da regra (Consciência Negra até o dono confirmar) e preço por data do dono: sem ordem de faixa
        regra_f = dict(regra, noites_fora=[fer.isoformat()])
        ppd = {"id": "ppd", "data": "2026-11-01", "tipo": "preco_por_data", "quartos": ["Balcony"], "de": sem.isoformat(),
               "ate": sem.isoformat()}
        nf, _ = f.gerar_ordens(fx, cfg, regra_f, {}, hoje, 16, {"ppd": ppd}, "x")
        self.assertFalse(any(o["de"] == fer.isoformat() for o in nf))
        self.assertNotIn("Balcony", [o for o in nf if o["de"] == sem.isoformat() and o["pousada_faixa"] == "Villa"][0]["quartos"])
        # ordem do dono no mesmo dia da regra, mas depois dela, também vence
        mesma = {"id": "mesma", "data": "2026-11-04", "criada_em": "2026-11-04T20:00+00:00", "tipo": "alvo_por_data",
                 "quartos": ["Q7"], "de": sem.isoformat(), "ate": sem.isoformat()}
        nm, fm = f.gerar_ordens(fx, cfg, dict(regra, criada_em="2026-11-04T14:00+00:00"), {}, hoje, 16, {"mesma": mesma}, "x")
        self.assertNotIn("Q7", [o for o in nm if o["de"] == sem.isoformat() and o["pousada_faixa"] == "Recanto"][0]["quartos"])
        self.assertNotIn("mesma", fm)
        # acompanhamento: só o de preço listado na regra perde a noite (o de estadia/calendário fica)
        ac = {"id": "acomp-cal", "data": "2026-11-01", "tipo": "acompanhamento", "quartos": ["*"], "de": "2026-11-27",
              "ate": "2026-11-27"}
        ap = dict(ac, id="acomp-preco")
        r3a = dict(regra3, substitui_acompanhamento=["acomp-preco"])
        _, f3 = f.gerar_ordens(fx, cfg, r3a, {}, hoje, 30, {"acomp-preco": ap}, "x")
        self.assertIn("Q7", f3["acomp-preco"])
        # o de calendário (ex.: gatilho do Aniversário de SP) segura a noite fora da faixa até ser resolvido
        n3c, f3c = f.gerar_ordens(fx, cfg, r3a, {}, hoje, 30, {"acomp-cal": ac}, "x")
        self.assertNotIn("acomp-cal", f3c)
        self.assertFalse(any(o["de"] == "2026-11-27" for o in n3c))

    def test_construir_mes_fator_incerto_e_valores_por_quarto(self):
        import json as _json
        import tempfile, json
        import faixas_dono as f
        from comum import carregar_quartos
        cfg = carregar_quartos()
        cad = {"r_hidro_padrao": 1.5, "hoteis": [{"slug": f"h{i}", "r_hidro": None} for i in range(20)]
               + [{"slug": "villa-dolce-amore-boutique-panoramica"}]}
        cad["hoteis"][0] = {"slug": "h0", "r_hidro": 2.8, "r_hidro_fonte": "escada 20/10 (k=4, certeza incerto)"}
        self.assertEqual(f.r_hidro(cad["hoteis"][0], 1.5), 2.0)           # fator incerto limitado a 2,0
        self.assertEqual(f.r_hidro({"r_hidro": 2.8, "r_hidro_fonte": "medido"}, 1.5), 2.8)

        def est(ci, co, base):
            return {"checkin": ci, "checkout": co,
                    "hoteis": [{"slug": f"h{i}", "preco_total": base + 10 * i} for i in range(20)]
                    + [{"slug": "villa-dolce-amore-boutique-panoramica", "preco_total": 5}, {"slug": "fora", "preco_total": 9}]}
        # 3 noites de novembro (mesmo nível) e 1 de março (mais cara): a mediana por mês não deixa novembro dominar
        es = [est("2026-11-17", "2026-11-18", 100), est("2026-11-18", "2026-11-19", 100), est("2026-11-24", "2026-11-25", 100),
              est("2027-03-03", "2027-03-04", 300)]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as t:
            _json.dump({"estadias": es}, t)
        fx = f.construir([t.name], cad, {})
        pt = fx["por_tipo"]["semana"]
        self.assertEqual(pt["concorrentes"], 20)          # sem a Villa e sem hotel fora do cadastro
        self.assertEqual(pt["meses"], ["2026-11", "2027-03"])
        self.assertTrue(pt["amostra_pequena"])            # 4 estadias mas só 20 concorrentes
        nov = fx["estadias"][0]["hidro"]["50"]
        mar = fx["estadias"][-1]["hidro"]["50"]
        self.assertEqual(pt["hidro"]["50"], round((nov + mar) / 2))
        fx2 = f.construir([t.name], cad, {"2027-03-03/2027-03-04": "ignorar"})
        self.assertEqual(fx2["por_tipo"]["semana"]["estadias"], 3)
        v = f.valores_quartos(cfg, "Recanto", 1000, "semana")
        self.assertEqual(v["Afrodite"]["publico"], 1200)  # +20% de domingo a quinta
        self.assertEqual(v["Q7"]["enviado"], round(1000 / cfg["parametros"]["fator_publico"]["Recanto"]))
        self.assertEqual(f.valores_quartos(cfg, "Villa", 1000, "fds")["Balcony"]["publico"], 900)    # Regra G
        self.assertEqual(f.valores_quartos(cfg, "Recanto", 1000, "fds")["Afrodite"]["publico"], 1050)
        self.assertEqual(f.valores_quartos(cfg, "Recanto", 1000, "fds", True)["Afrodite"]["publico"], 1600)  # faixa 27/10
        self.assertEqual(f.valores_quartos(cfg, "Recanto", 2000, "fds", True)["Afrodite"]["publico"], 2100)
        self.assertEqual(f.valores_quartos(cfg, "Recanto", 1000, "entre_festas")["Afrodite"]["publico"], 1200)
        self.assertIn("acima da sua faixa", f.valores_quartos(cfg, "Recanto", 2000, "fds", True)["Afrodite"]["nota"])
        self.assertEqual(f.nome_curto("Réveillon (véspera 29/12)"), "véspera do Réveillon, 29/12")
        self.assertEqual(f.nome_curto("Revolução Constitucionalista, 9 de Julho (feriado estadual SP)"), "9 de Julho")
        self.assertEqual(f.nome_curto("Dia dos Namorados 2027 (pico)"), "Dia dos Namorados")


class TestEstrategiaFaixasJson(unittest.TestCase):
    """06/11: `registrar` (e a tabela em markdown) com a tabela lida de JSON, que traz as faixas como "1".."5"
    (KeyError 2 na rotina de 06/11; o mesmo de `texto_pergunta` em 05/11)."""

    def _tabela_json(self):
        import json as _json
        ln = {"pousada": "Recanto", "periodo": "p1", "nivel": "alta", "antecedencia": 3, "vendidas": 10,
              "capacidade": 16, "em_vigor": None, "recomendada": 2, "hoje_publico": 1200,
              "previsto": {f: {"ocupacao": 50 + f, "receita": 1000.0 * f} for f in range(1, 6)},
              "faixas": {f: 900 + 100 * f for f in range(1, 6)}, "abaixo_piso": [],
              "nome": "Novembro 2026", "de": "2026-11-06", "ate": "2026-11-07", "noites": 2,
              "vendido_pct": 62, "curva_pct": 71}
        return _json.loads(_json.dumps({"hoje": "2026-11-06", "linhas": [ln]}))

    def test_registrar_e_markdown_com_chaves_texto(self):
        import json
        import tempfile
        from pathlib import Path
        import estrategia_faixas as ef
        tab = self._tabela_json()
        self.assertIn("2", tab["linhas"][0]["faixas"])
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "res.json"
            self.assertEqual(ef.registrar(tab, arq), 1)
            foto = json.loads(arq.read_text())["fotos"][0]
        self.assertEqual(foto["preco_publico"], 1100)
        self.assertEqual(foto["previsto_ocupacao"], 52)
        md = ef.markdown(tab, [])
        self.assertIn("F2", md)
        self.assertIn("1.100", md)


class TestMarcarEnvioPorQuarto(unittest.TestCase):
    """06/11: o marcar-envio não rodou de 01/11 a 06/11 (493 passos presos em "não chegou ao canal"). A coleta traz o
    last_date_pushed por quarto; `marcar-envio --coleta` marca cada quarto pelo próprio envio."""

    def test_marca_por_quarto_pelo_envio_de_cada_um(self):
        import datetime as _dt
        import tempfile
        from pathlib import Path
        import pace
        cfg = carregar_quartos()
        idq = {q["curto"]: q["id"] for q in cfg["quartos"]}
        coleta = {"result": {"contexto": {"sync": [
            {"listing_id": idq["Q7"], "push_enabled": True, "last_date_pushed": "2026-11-05T19:52:25.000Z"},
            {"listing_id": idq["Balcony"], "push_enabled": True, "last_date_pushed": "2026-11-05T18:15:48.000Z"},
            {"listing_id": idq["VK2"], "push_enabled": False, "last_date_pushed": "2026-11-05T18:15:48.000Z"}]}}}
        env = pace.envios_da_coleta(cfg, coleta)
        self.assertEqual(sorted(env), ["Balcony", "Q7"])
        passos = {"passos": [
            {"quarto": "Q7", "gravado_em": "2026-11-05T19:00+00:00"},
            {"quarto": "Balcony", "gravado_em": "2026-11-05T19:00+00:00"},   # depois do envio da Balcony
            {"quarto": "Balcony", "gravado_em": "2026-11-05T12:00+00:00"},
            {"quarto": "VK2", "gravado_em": "2026-11-05T12:00+00:00"},       # push desligado: fica
            {"quarto": "Q7", "gravado_em": "2026-11-04T12:00+00:00", "chegou_ao_canal": "2026-11-04T19:00+00:00"}]}
        with tempfile.TemporaryDirectory() as d:
            n = pace.marcar_envio(passos, env, Path(d) / "p.json")
        self.assertEqual(n, 2)
        self.assertTrue(passos["passos"][0]["chegou_ao_canal"].startswith("2026-11-05T19:52"))
        self.assertFalse(passos["passos"][1].get("chegou_ao_canal"))
        self.assertTrue(passos["passos"][2]["chegou_ao_canal"].startswith("2026-11-05T18:15"))
        self.assertFalse(passos["passos"][3].get("chegou_ao_canal"))
        self.assertEqual(passos["passos"][4]["chegou_ao_canal"], "2026-11-04T19:00+00:00")
        # instante único continua valendo
        p2 = {"passos": [{"quarto": "VK2", "gravado_em": "2026-11-05T12:00+00:00"}]}
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(pace.marcar_envio(p2, _dt.datetime(2026, 11, 5, 13, tzinfo=_dt.timezone.utc),
                                               Path(d) / "p.json"), 1)

    def test_revisao_0611_data_ilegivel_mesmo_minuto_e_envio_desligado(self):
        import contextlib
        import datetime as _dt
        import io
        import json
        import tempfile
        from pathlib import Path
        import pace
        cfg = carregar_quartos()
        idq = {q["curto"]: q["id"] for q in cfg["quartos"]}
        # data ilegível pula só aquele quarto (antes: ValueError e nada marcado)
        fora = []
        env = pace.envios_da_coleta(cfg, {"contexto": {"sync": [
            {"listing_id": idq["Q7"], "push_enabled": True, "last_date_pushed": "2026-11-05T19:52:25.000Z"},
            {"listing_id": idq["Double"], "push_enabled": True, "last_date_pushed": "null"},
            {"listing_id": idq["Q2"], "push_enabled": True, "last_date_pushed": "05/11/2026 19:52"}]}}, fora)
        self.assertEqual(sorted(env), ["Q7"])
        self.assertEqual(len(fora), 2)
        # passo gravado no mesmo minuto do envio (ledger só com minutos) não conta como enviado; com segundos, compara certo
        lim = {"Q7": _dt.datetime(2026, 11, 5, 19, 52, 25, tzinfo=_dt.timezone.utc)}
        passos = {"passos": [{"quarto": "Q7", "gravado_em": "2026-11-05T19:52+00:00"},
                             {"quarto": "Q7", "gravado_em": "2026-11-05T19:51+00:00"},
                             {"quarto": "Q7", "gravado_em": "2026-11-05T19:52:10+00:00"},
                             {"quarto": "Q7", "gravado_em": "2026-11-05T19:52:40+00:00"}]}
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(pace.marcar_envio(passos, lim, Path(d) / "p.json"), 2)
        self.assertEqual([bool(x.get("chegou_ao_canal")) for x in passos["passos"]], [False, True, True, False])
        # registrar grava com segundos
        with tempfile.TemporaryDirectory() as d:
            led = {"passos": []}
            pace.registrar_passos(led, [{"quarto": "Q7", "data": "2026-11-10", "pace": {
                "direcao": "sobe", "atual": 1, "novo": 2, "status": "ritmo"}}],
                _dt.datetime(2026, 11, 6, 11, 14, 33, tzinfo=_dt.timezone.utc), Path(d) / "p.json")
        self.assertEqual(led["passos"][0]["gravado_em"], "2026-11-06T11:14:33+00:00")
        # todos com envio desligado: erro claro, sem sugerir --ate, nada marcado
        with tempfile.TemporaryDirectory() as d:
            col = Path(d) / "c.json"
            col.write_text(json.dumps({"result": {"contexto": {"sync": [
                {"listing_id": i, "push_enabled": False, "last_date_pushed": "2026-11-05T19:52:25.000Z"}
                for i in idq.values()]}}}))
            led = Path(d) / "p.json"
            led.write_text(json.dumps({"passos": [{"quarto": "Q7", "gravado_em": "2026-11-05T10:00+00:00"}]}))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = pace.main(["marcar-envio", "--coleta", str(col), "--passos", str(led)])
            self.assertEqual(rc, 1)
            self.assertIn("envio desligado", out.getvalue())
            self.assertIn("Não use --ate", out.getvalue())
            self.assertFalse(json.loads(led.read_text())["passos"][0].get("chegou_ao_canal"))


class TestConfigDeTesteJanela1923(unittest.TestCase):
    """Cópia fixa dos testes para as noites de 19 a 23/11/2026 (16/11: o dono liberou a quinta 19/11 e mandou lotar as
    duas pousadas; o quartos.json e o ordens_dono.json reais seguem mudando nessas noites). A cópia não depende de id,
    nome de feriado nem texto de motivo: feriado casado pelo período, ordens por data novas pela hora do registro e
    `noites_fora` da janela pela tabela fixa."""

    def test_feriado_fixo_pelo_periodo(self):
        import copy
        fixo = config_de_teste.FERIADOS_FIXOS[0]
        # o CFG dos testes: Consciência Negra de 19 a 21/11, com a entrada inteira de antes de 16/11
        self.assertEqual(periodo_feriado(CFG, date(2026, 11, 19)), fixo)
        base = config_de_teste.bruta()
        cn = next(i for i, p in enumerate(base["feriados"]) if p["inicio"] == fixo["inicio"])
        cn27 = {"nome": fixo["nome"], "inicio": "2027-11-19", "fim": "2027-11-21", "piso_real": 1000}

        def neutra(feriados):
            c = copy.deepcopy(base)
            c["feriados"] = feriados
            return config_de_teste.neutra(c)["feriados"]

        def confere(fer):
            self.assertEqual([p for p in fer if p["inicio"] <= "2026-11-21" and p["fim"] >= "2026-11-19"], [fixo])
            i = fer.index(fixo)                                               # no lugar, pela data de início
            self.assertEqual((fer[i - 1]["nome"], fer[i + 1]["inicio"]), ("Finados", "2026-12-23"))
            self.assertEqual(len(fer), len(base["feriados"]) + 1)              # + a de 2027
            self.assertIn(cn27, fer)                                          # a de 2027, de mesmo nome: intocada

        outros = base["feriados"][:cn] + base["feriados"][cn + 1:]
        # renomeada, encurtada e com outro piso e estadia (a operação de 16/11 e o que vier dela)
        mudada = dict(fixo, nome="Consciência Negra (sexta e sábado)", inicio="2026-11-20", piso_real=1000,
                      estadia_minima=3, nota="16/11: ...")
        confere(neutra(base["feriados"][:cn] + [mudada] + base["feriados"][cn + 1:] + [cn27]))
        # apagada: volta no lugar certo; partida em duas (véspera e feriado): uma só, a fixa
        confere(neutra(outros + [cn27]))
        partes = [dict(fixo, nome="Véspera", inicio="2026-11-19", fim="2026-11-19"),
                  dict(fixo, inicio="2026-11-20", fim="2026-11-21")]
        confere(neutra(base["feriados"][:cn] + partes + base["feriados"][cn + 1:] + [cn27]))

    def test_ordens_fixas_na_janela(self):
        import copy
        from ordens import congelada
        corte = "2026-11-16T20:25:00Z"
        q7 = {"quartos": ["Q7"], "libera": []}
        ords = {
            # mudança manual de 15/11 que a operação tirou com `noites_fora` (motivo citando qualquer ordem)
            "manual-a": dict(q7, id="manual-a", tipo="manual", data="2026-11-15", de="2026-11-19", ate="2026-11-22",
                             noites_fora=["2026-11-19", "2026-11-20", "2026-11-21", "2026-11-22"],
                             noites_fora_motivo="20 a 22/11 passam à ordem dono-2026-11-18-qualquer"),
            # ordem antiga com noites fora da janela: essas ficam
            "antiga": dict(q7, id="antiga", tipo="alvo_por_data", data="2026-11-04", de="2026-11-01",
                           ate="2026-11-30", noites_fora={"Q7": ["2026-11-20", "2026-11-27"]}, noites_fora_motivo="x"),
            # ordem com `noites_fora` na janela já no corte (NOITES_FORA_FIXAS)
            "dono-2026-11-03-recanto-semana-hidro-1122": dict(
                q7, id="dono-2026-11-03-recanto-semana-hidro-1122", tipo="alvo_por_data", data="2026-11-03",
                quartos=["Q7", "Q2", "Double"], de="2026-11-22", ate="2026-11-22",
                noites_fora={"Q7": ["2026-11-19", "2026-11-22"], "Q2": ["2026-11-22"]}),
            # ordens por data registradas a partir do corte, cobrindo a janela: qualquer id e qualquer formato de hora
            "nova-preco": dict(q7, id="nova-preco", tipo="preco_por_data", data="2026-11-18",
                               criada_em="2026-11-18T12:00:00Z", de="2026-11-20", ate="2026-11-21"),
            "nova-brt": dict(q7, id="nova-brt", tipo="alvo_por_data", data="2026-11-16",
                             criada_em="2026-11-16T19:25-03:00", de="2026-11-19", ate="2026-11-23"),
            "manual-nova": dict(q7, id="manual-nova", tipo="manual", data="2026-11-16", de="2026-11-21",
                                ate="2026-11-23"),                              # ordens.py manual: sem a hora
            # ficam: registrada antes do corte; nova fora da janela; nova só com noites fora dela; regra nova
            "antes": dict(q7, id="antes", tipo="preco_por_data", data="2026-11-16", criada_em="2026-11-16T16:15+00:00",
                          de="2026-11-20", ate="2026-11-20"),
            "nova-fora": dict(q7, id="nova-fora", tipo="preco_por_data", data="2026-11-18",
                              criada_em="2026-11-18T12:00:00Z", de="2026-11-27", ate="2026-11-28"),
            "nova-noites": dict(q7, id="nova-noites", tipo="alvo_por_data", data="2026-11-18",
                                criada_em="2026-11-18T12:00:00Z", de="2026-11-01", ate="2026-11-30",
                                noites=["2026-11-27"]),
            "regra-nova": dict(q7, id="regra-nova", tipo="regra", data="2026-11-18", criada_em="2026-11-18T12:00:00Z",
                               de="2026-11-18", ate="2099-12-31", quartos=["*"], libera=["estadia"]),
        }
        entrada = copy.deepcopy(ords)
        fx = config_de_teste.ordens_fixas(ords)
        self.assertEqual(ords, entrada)                                                  # não muda a entrada
        self.assertEqual(sorted(fx), sorted(set(ords) - {"nova-preco", "nova-brt", "manual-nova"}))
        self.assertNotIn("noites_fora", fx["manual-a"])                                  # sem noite fora: sem chave
        self.assertNotIn("noites_fora_motivo", fx["manual-a"])
        self.assertEqual(congelada(fx, "Q7", date(2026, 11, 20))["id"], "manual-a")       # congelamento de 19 a 22/11
        self.assertIsNone(congelada(ords, "Q7", date(2026, 11, 20)))                     # no arquivo mudado: não
        self.assertEqual(fx["antiga"]["noites_fora"], {"Q7": ["2026-11-27"]})
        self.assertEqual(fx["dono-2026-11-03-recanto-semana-hidro-1122"]["noites_fora"],
                         {"Q7": ["2026-11-22"], "Q2": ["2026-11-22"], "Double": ["2026-11-22"]})
        for k in ("antes", "nova-fora", "nova-noites", "regra-nova"):
            self.assertEqual(fx[k], ords[k], k)
        self.assertEqual(config_de_teste.registrada_em({"criada_em": corte}), config_de_teste.CORTE_ORDENS)
        # a cópia fixa do arquivo real: toda mudança manual registrada antes do corte (as de 15/11) congela as noites
        # dela na janela, seja qual for a `noites_fora` que a operação pôs nela no arquivo
        for o in ORDENS_FIXAS.values():
            if o.get("tipo") == "manual" and config_de_teste.registrada_em(o) < config_de_teste.CORTE_ORDENS:
                for n in config_de_teste.JANELA:
                    if o["de"] <= n <= o["ate"]:
                        for q in o["quartos"]:
                            self.assertTrue(congelada(ORDENS_FIXAS, q, date.fromisoformat(n)), (o["id"], q, n))


class TestSuitesComparaveis(unittest.TestCase):
    """Dono 18/11: régua só de suítes com banheira + café ("Ignore todos os outros valores de suítes sem banheira e
    café da manhã")."""

    def test_percentis_noite_e_prioridade_na_ancora(self):
        from ancora_mercado import percentis_da_busca, substitui
        s = {"checkin": "2026-11-25", "checkout": "2026-11-26",
             "percentis_noite": {"p25": 565, "p50": 795, "p75": 1242, "p90": 1606, "max": 2400, "n": 25}}
        p = percentis_da_busca(s)
        self.assertEqual((p["p50"], p["n"], p["comparaveis"]), (795, 25, True))
        geral = {"p50": 309, "n": 65, "p50_medido": True, "busca_em": "2026-11-19"}
        comp = dict(p, busca_em="2026-11-19")
        self.assertTrue(substitui(comp, geral, date(2026, 11, 19), 10))       # comparável troca a geral, mesmo com n menor
        self.assertFalse(substitui(geral, comp, date(2026, 11, 20), 10))      # geral não volta enquanto a comparável é fresca
        self.assertTrue(substitui(geral, comp, date(2026, 12, 5), 10))        # comparável velha: a geral volta
        dono = dict(geral, ordem_id="o", n=62)
        self.assertTrue(substitui(comp, dono, date(2026, 11, 19), 10))       # a régua de lista (menor quarto) da ordem de 02/11 também sai
        dono_comp = dict(comp, ordem_id="o", n=62)
        self.assertFalse(substitui(comp, dono_comp, date(2026, 11, 19), 10)) # entre comparáveis, a régua de ordem só sai por amostra maior

    def test_ranking_so_comprovados_e_sem_balcony(self):
        import json
        import tempfile
        import ranking_comparaveis as rc
        cad = {"r_hidro_padrao": 1.4, "hoteis": [
            {"slug": "a", "nome": "A", "r_hidro": 1.0, "r_hidro_fonte": "escada 20/10 (k=1, certeza alta)", "nota": 9.0},
            {"slug": "b", "nome": "B", "r_hidro": 2.0, "r_hidro_fonte": "escada 20/10 (k=3, certeza incerto)", "nota": 9.2},
            {"slug": "c", "nome": "C", "r_hidro": None, "r_hidro_fonte": "não medido; usa r_hidro_padrao", "nota": 8.8}]}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(cad, f)
        antigo = rc.CADASTRO
        rc.CADASTRO = f.name
        try:
            resp = {"estadias": [{"checkin": "2026-11-25", "checkout": "2026-11-26", "hoteis": [
                {"slug": "a", "preco_total": 600}, {"slug": "b", "preco_total": 400}, {"slug": "c", "preco_total": 300},
                {"slug": "europa-brasilia1", "preco_total": 100},
                {"slug": "villa-dolce-amore-boutique-panoramica", "preco_total": 500}]}]}
            inv = {q: {"2026-11-25": {"numAvail": 1, "override": "none", "price1": 1000}}
                   for q in ("Q7", "Double", "Afrodite", "Q2", "VK7", "VK2")}
            inv["Balcony"] = {"2026-11-25": {"numAvail": 3, "override": "none", "price1": 900}}
            r = rc.ranking(date(2026, 11, 19), resp, inv, {}, {})
        finally:
            rc.CADASTRO = antigo
            os.unlink(f.name)
        e = r["estadias"][0]
        self.assertEqual([c["slug"] for c in e["ranking"]], ["a"])              # B (certeza incerto), C (estimado) e Brasília fora
        self.assertEqual(e["principal"]["p50"], 600)
        self.assertEqual(sorted(c["slug"] for c in e["estimados"]), ["b", "c"])
        self.assertNotIn("Balcony", [s["quarto"] for s in e["nossas"]])         # sem banheira: fora da régua
        self.assertEqual(e["fonte_fator"]["Villa"], "padrão (menor quarto livre da Villa é a Balcony)")
        self.assertEqual(e["certeza_alta_media"]["n"], 1)
        self.assertEqual(rc.buscas_ancora(r)["buscas"], [])                    # 1 comparável < mínimo: não vira âncora


class TestEstadiaDaOrdem(unittest.TestCase):
    """19/11: estadia fixada por ordem do dono por data (plano liberado, 1 diária na segunda 23/11) vence a regra do dia
    de chegada na auditoria do PriceLabs e na do Beds24."""

    def test_ordem_com_estadia_vence_a_regra(self):
        import calendario_12m as c12
        o = {"id": "o-est", "tipo": "preco_por_data", "quartos": ["Q7"], "de": "2026-11-23", "ate": "2026-11-23",
             "noites": ["2026-11-23"], "libera": ["estadia"], "estadia": {"2026-11-23": {"Q7": 1}}, "criada_em": "2026-11-19"}
        ords = dict(ORDENS_FIXAS, **{"o-est": o})
        self.assertEqual(c12.estadia_da_ordem(ords, "Q7", dt.date(2026, 11, 23)), (1, "o-est"))
        self.assertIsNone(c12.estadia_da_ordem(ords, "Double", dt.date(2026, 11, 23)))
        sem = dict(o, libera=[])
        self.assertIsNone(c12.estadia_da_ordem(dict(ORDENS_FIXAS, **{"o-est": sem}), "Q7", dt.date(2026, 11, 23)))
        # 10/12: ordem do tipo "regra" com mapa de estadia (plano de janeiro; datas fora do mapa real) também vale; sem o mapa, não
        r = {"id": "o-regra", "tipo": "regra", "quartos": ["Q7", "Afrodite"], "de": "2026-12-10", "ate": "2027-03-31",
             "libera": ["estadia"], "estadia": {"2027-03-15": {"Q7": 1, "Afrodite": 1}}, "criada_em": "2026-12-10"}
        ordr = dict(ORDENS_FIXAS, **{"o-regra": r})
        self.assertEqual(c12.estadia_da_ordem(ordr, "Afrodite", dt.date(2027, 3, 15)), (1, "o-regra"))
        self.assertIsNone(c12.estadia_da_ordem(ordr, "Q7", dt.date(2027, 3, 16)))
        self.assertIsNone(c12.estadia_da_ordem(ordr, "VK7", dt.date(2027, 3, 15)))
        self.assertIsNone(c12.estadia_da_ordem(dict(ORDENS_FIXAS, **{"o-regra": dict(r, estadia={})}), "Q7",
                                               dt.date(2027, 3, 15)))
        self.assertIsNone(c12.estadia_da_ordem(dict(ORDENS_FIXAS, **{"o-regra": dict(r, libera=["data"])}), "Q7",
                                               dt.date(2027, 3, 15)))
        av = {"numAvail": 3, "minStay": 1, "maxStay": 7, "override": "none"}
        inv = {"Q7": {"2026-11-23": dict(av)}}
        cl = c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 23), dt.date(2026, 11, 23), ordens=ords)
        q7 = next(x for x in cl if x["quarto"] == "Q7")
        self.assertEqual(q7.get("estadia_dia_chegada") or [], [])           # com a ordem: nada a subir
        cl2 = c12.classificar_beds24(CFG, inv, dt.date(2026, 11, 23), dt.date(2026, 11, 23), ordens=ORDENS_FIXAS)
        q7b = next(x for x in cl2 if x["quarto"] == "Q7")
        self.assertEqual([e["alvo"] for e in q7b.get("estadia_dia_chegada") or []], [2])  # sem ela: segunda = 2


class TestAncoraPorTipoComparavel(unittest.TestCase):
    def test_por_tipo_e_noite_preferem_comparaveis(self):
        from ancora_mercado import ancora_da_noite, construir
        geral = {"buscas": [{"checkin": "2026-11-24", "checkout": "2026-11-25", "price_total_median": 300,
                             "hidro_median": 300, "price_total_min": 200, "busca_em": "2026-11-18"}]}
        comp = {"buscas": [{"checkin": "2026-11-25", "checkout": "2026-11-26", "busca_em": "2026-11-19",
                            "percentis_noite": {"p25": 534, "p50": 999, "p75": 1228, "p90": 1500, "max": 2000, "n": 27}}]}
        import json, tempfile
        arqs = []
        for d in (geral, comp):
            f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
            json.dump(d, f); f.close(); arqs.append(f.name)
        try:
            a = construir(CFG, arqs, date(2026, 11, 19))
        finally:
            for f in arqs:
                os.unlink(f)
        self.assertTrue(a["por_tipo"]["semana"]["2026-11"].get("comparaveis"))
        self.assertEqual(a["por_tipo"]["semana"]["2026-11"]["p50"], 999)          # só a comparável entra no tipo/mês
        anc, origem = ancora_da_noite(a, CFG, date(2026, 11, 24))                 # noite com busca geral própria
        self.assertEqual((anc["p50"], "comparáveis" in origem), (999, True))
        anc2, _ = ancora_da_noite(a, CFG, date(2026, 11, 26))                     # sem busca: tipo e mês comparável
        self.assertEqual(anc2["p50"], 999)
        anc3, origem3 = ancora_da_noite(a, CFG, date(2026, 12, 9))                # mês sem régua: o comparável mais próximo
        self.assertEqual((anc3["p50"], "mais próximo" in origem3), (999, True))


if __name__ == "__main__":
    unittest.main()
