"""Quadro "Plano em vigor" do painel (dono, 21/12: "mantenha o nosso painel atualizado e de acordo com o plano").

Uso: python3 plano_painel.py <pasta das entradas> --hoje AAAA-MM-DD [--hora HH:MM]
Lê inv24.json (Beds24 com preço), res24.json (reservas do PriceLabs), saida/meses_painel.json (metas) e as ordens do dono;
grava <pasta>/saida/plano.json: uma linha por frente do plano, com o preço que está nos canais e a situação de hoje.
Sem dados de hóspedes. As regras vêm de ../plano_vigor.py.
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lista_dono as ld  # noqa: E402
import plano_vigor as pv  # noqa: E402
from acompanhar_meta import LIVRO  # noqa: E402
from comum import PASTA_SKILL, carregar_quartos  # noqa: E402
from ordens import carregar_ordens  # noqa: E402

LID = {"722805": "Q7", "722806": "Double", "722807": "Afrodite", "722808": "Q2", "722813": "VK7", "722814": "Balcony",
       "722815": "VK2"}
MES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def receita_do_mes(res, hoje):
    """Valor das reservas confirmadas nas noites do mês corrente inteiro (as já dormidas e as que faltam)."""
    ini = hoje.replace(day=1)
    fim = (ini + dt.timedelta(days=32)).replace(day=1)
    tot = 0.0
    for r in res:
        if r.get("booking_status") != "booked" or r["listing_id"].split("___")[1] not in LID:
            continue
        n = int(r.get("no_of_days") or 0)
        if n <= 0:
            continue
        v = float(r.get("rental_revenue") or 0) or float(r.get("total_cost") or 0)
        if v > 20000 * n:      # lançamento claramente errado: fica de fora
            continue
        ci = dt.date.fromisoformat(r["check_in"][:10])
        tot += v / n * sum(1 for i in range(n) if ini <= ci + dt.timedelta(days=i) < fim)
    return tot, (fim - ini).days


def receita_das_noites(res, noites):
    """Valor das reservas confirmadas nas `noites` (datas ISO), antes da comissão: rental_revenue ou, zerado, total_cost."""
    ns, tot = {dt.date.fromisoformat(s) for s in noites}, 0.0
    for r in res:
        n = int(r.get("no_of_days") or 0)
        if r.get("booking_status") != "booked" or r["listing_id"].split("___")[1] not in LID or n <= 0:
            continue
        v = float(r.get("rental_revenue") or 0) or float(r.get("total_cost") or 0)
        if v > 20000 * n:
            continue
        ci = dt.date.fromisoformat(r["check_in"][:10])
        tot += v / n * sum(1 for i in range(n) if ci + dt.timedelta(days=i) in ns)
    return tot


def reservadas(res, pousada, noite):
    """Suítes com reserva confirmada na `noite` (data ISO). Não conta a suíte fechada à mão no Beds24, que o inventário
    mostra como sem vaga."""
    s, n = dt.date.fromisoformat(noite), 0
    for r in res:
        dias = int(r.get("no_of_days") or 0)
        q = LID.get(r["listing_id"].split("___")[1])
        if r.get("booking_status") != "booked" or not q or dias <= 0 or pv.POUSADA[q] != pousada:
            continue
        ci = dt.date.fromisoformat(r["check_in"][:10])
        n += ci <= s < ci + dt.timedelta(days=dias)
    return n


def preco(inv, q, s):
    p = ((inv.get(q) or {}).get(s) or {}).get("price1")
    return float(p) if p else None


def faixa(v):
    v = [x for x in v if x]
    if not v:
        return "—"
    a, b = min(v), max(v)
    return pv.reais(a) if b - a < 1 else f"{pv.reais(a)} a {pv.reais(b).replace('R$ ', '')}"


def precos_quartos(inv, quartos, noites):
    return " · ".join(f"{pv.NOMES[q]} {faixa([preco(inv, q, s) for s in noites if ((inv.get(q) or {}).get(s) or {}).get('numAvail', 0) > 0])}"
                      for q in quartos)


LISTA = "dono-2026-12-23-lista-concorrentes"
TABELA = "dono-2026-12-28-tabela-meta"
ESCALA = "dono-2026-12-30-escala-50-75"
RITMO = "dono-2026-12-31-ritmo-janeiro"


def publicos_quartos(inv, cfg, quartos, noites):
    """Como precos_quartos, no preço que o hóspede vê na Booking (enviado × fator medido da suíte na noite)."""
    par = cfg["parametros"]["lista_dono"]
    return " · ".join(f"{pv.NOMES[q]} {faixa([preco(inv, q, s) * ld.fator_tela(par, q, s) for s in noites if preco(inv, q, s) and ((inv.get(q) or {}).get(s) or {}).get('numAvail', 0) > 0])}"
                      for q in quartos)


def reveillon_a_vender(inv, cfg, noites):
    """Valor de reserva do que ainda dá para vender no Réveillon: pacotes de 30→01 e 01→03 com as duas noites livres, no
    preço que o hóspede vê hoje. O 01→03 da Villa conta sozinho: o Beds24 fecha a chegada em 01/01, mas a Booking vende
    esse pacote pelas tarifas antigas, que ignoram a trava (lido em 29/12 12:54)."""
    par, total = cfg["parametros"]["lista_dono"], 0.0
    for q in ld.UNIDADES:
        livre = {s: int(((inv.get(q) or {}).get(s) or {}).get("numAvail") or 0) for s in noites}
        for par_noites in (noites[:2], noites[2:]):
            n = min(livre[s] for s in par_noites)
            if n > 0:   # o Beds24 devolve negativo quando há reserva em unidade fechada à mão
                total += n * sum((preco(inv, q, s) or 0) * ld.fator_tela(par, q, s) for s in par_noites) * LIVRO[pv.POUSADA[q]]
    return total


def ultima_medicao(mes, hoje):
    """Última linha de dados/acompanhamento_meta.json do mês (acompanhar_meta.py medir): totais por pousada."""
    try:
        m = json.loads((PASTA_SKILL / "dados" / "acompanhamento_meta.json").read_text(encoding="utf-8"))["medicoes"]
    except (OSError, ValueError, KeyError):
        return None
    ds = [d for d, x in sorted(m.items()) if x.get("mes") == mes and d <= hoje.isoformat()]
    return (ds[-1], m[ds[-1]]["pousadas"]) if ds else None


def quadro(ordens, inv, res, hoje, curva, cfg, fp, meses=()):
    L = []

    def linha(chave, frente, precos, situacao, regra, sinal):
        L.append({"chave": chave, "ordem": len(L) + 1, "frente": frente, "preco": precos, "situacao": situacao, "regra": regra,
                  "sinal": sinal})

    baixas = "29 e 30/12" if ordens.get("dono-2026-12-30-aplicar-tudo") else "29/12"   # as baixas do Réveillon que o dono aprovou
    rec, nd = receita_do_mes(res, hoje)
    mn = curva["minimo_alta"]
    alta = hoje.month in mn["meses"]
    mm = curva.get("minimo_mes") or {}
    novo = bool(mm) and hoje.isoformat()[:7] >= mm["de"]  # dono, 28/12: mínimo de todo mês, com 60% de lotação
    meta = sum(pv.minimo_do_mes(curva, pz, hoje.isoformat()[:7]) for pz in ("Recanto", "Villa")) if novo else mn["Recanto"] + mn["Villa"] if alta else curva["meta_mes"]
    linha("meta", "Meta do mês" + (", alta temporada" if alta else ""), pv.reais(meta),
          f"{MES[hoje.month - 1].capitalize()} tem {pv.reais(rec)} em reservas confirmadas, no mês inteiro. De 01/11 a 20/12 a média foi "
          f"{pv.reais(curva['atingido_30_dias']['receita'])} a cada 30 dias.",
          ("".join(f"{MES[int(m[5:]) - 1].capitalize()} de {m[:4]}: no mínimo " + " e ".join(f"{pv.reais(v)} {'no' if k == 'Recanto' else 'na'} {k}" for k, v in x.items() if not k.startswith("_")) + ". "
                   for m, x in sorted((mm.get("por_mes") or {}).items()) if m >= hoje.isoformat()[:7]) +
           f"{'Nos outros meses de 2027' if mm.get('por_mes') else 'De janeiro de 2027 em diante'}: no mínimo {pv.reais(mm['Recanto'])} no Recanto e {pv.reais(mm['Villa'])} na Villa por mês, "
           f"com {mm['ocupacao']:.0%} de lotação. Objetivo da alta: {pv.reais(mn['Recanto'])} e {pv.reais(mn['Villa'])}.") if mm else
          f"Alta (dezembro, janeiro, junho, julho e agosto): no mínimo {pv.reais(mn['Recanto'])} no Recanto e {pv.reais(mn['Villa'])} na "
          f"Villa. Mês comum: {pv.reais(curva['meta_mes'])} nas duas.",
          "bom" if rec >= 0.95 * meta else "atencao" if rec >= 0.7 * meta else "ruim")
    prox = [m for m in meses if m["mes"] > hoje.isoformat()[:7] and m.get("minimo_alta") and m["pousada"] != "Ambas"]
    if prox:
        ms = [m for m in prox if m["mes"] == prox[0]["mes"]]
        nome = MES[int(prox[0]["mes"][5:]) - 1]
        linha("alta-proxima", f"{nome.capitalize()}, meta mínima",
              " · ".join(f"{m['pousada']} {pv.reais(m['meta_receita_mes'])}" for m in ms),
              " ".join(f"{m['pousada']}: {pv.reais(m['receita_livro'])} no livro; cada noite que falta precisa render "
                       f"{pv.reais(m['diaria_necessaria'])} e hoje rende {pv.reais(m['diaria_de_hoje'])}." for m in ms
                       if m.get("diaria_necessaria") and m.get("diaria_de_hoje")),
              f"Valor da reserva por noite, já com os descontos da Booking e antes da comissão, se a lotação chegar à meta ({mm['ocupacao']:.0%})."
              if mm else "Valor da reserva por noite, já com os descontos da Booking e antes da comissão, se a lotação chegar à meta (67% a 70%).",
              "ruim" if any((m.get("diaria_necessaria") or 0) > 1.25 * (m.get("diaria_de_hoje") or 1e9) for m in ms) else "atencao")
    fer = pv.noites_feriado(cfg)
    rit = ordens.get(RITMO)
    esc = None if rit else ordens.get(ESCALA)
    tab = rit or esc or ordens.get(TABELA) or {}
    da_tabela = [s for s in tab.get("noites") or [] if s > hoje.isoformat() and (rit or esc or s not in fer)]
    if da_tabela:   # janeiro: escala de lotação do dono (30/12) ou, sem ela, a tabela de 28/12; preço que o hóspede vê
        fds = [s for s in da_tabela if dt.date.fromisoformat(s).weekday() in (4, 5)]
        sem = [s for s in da_tabela if s not in fds and s not in fer]
        med = ultima_medicao(da_tabela[-1][:7], hoje)
        faltam = [p["projecao"] / p["meta"] for p in med[1].values()] if med else []
        linha("tabela-meta", f"Preço de {pv.dia(da_tabela[0])} a {pv.dia(da_tabela[-1])}, " + ("pelo ritmo de venda (teste aprovado em 31/12)" if rit else "na sua escala de 50% a 75% da lista" if esc else "pela tabela que você aprovou em 28/12"),
              "; ".join(f"{n} {publicos_quartos(inv, cfg, ['Q7', 'VK7'], ns)}" for n, ns in (("Semana:", sem), ("Fim de semana:", fds)) if ns)
              + " (o que o hóspede vê na Booking)",
              (f"Medido em {pv.dia(med[0])}: " + " ".join(f"{pz} com {pv.reais(p['vendido'])} vendidos e projeção de {pv.reais(p['projecao'])}, "
                                                       f"para a meta de {pv.reais(p['meta'])}." for pz, p in med[1].items()))
              if med else "Sem medição ainda.",
              "Noite atrasada contra a nossa curva entra até 15% abaixo do preço normal; a que enche sobe até 30%. 1 diária de domingo a quinta. " +
              ("No Recanto, 22 e 23/01 têm preço aprovado em 01/01, que só sobe; na Villa, 22 a 24/01 ficam na escala da sua lista. "
               if ordens.get("dono-2027-01-01-recanto-aniv-sp") else "22 a 24/01 não mudam. ") + "Alvo: 60% de 03 a 17/01. Primeira decisão em 06/01; relatórios em 10 e 17/01." if rit else
              ("Entra no preço do meio da lista (50%) e sobe um degrau a cada 10% de lotação, até o nível de 75%. Não baixa por estar perto da data. " if esc else
               "Começa 10% abaixo da média da tabela e sobe a cada venda, até 20% acima dela. Fora: 22 a 24/01. ") + "Acompanhado todo dia até 04/01; "
              "em 05/01 sai o relatório com as mudanças propostas.",
              "neutro" if not faltam else "bom" if min(faltam) >= 1 else "atencao" if min(faltam) >= 0.8 else "ruim")
    lista = ordens.get(LISTA) or {}
    escopo = ordens.get("dono-2026-12-24-escopo-2-anos") or {}
    janela = [(hoje + dt.timedelta(i)).isoformat() for i in range(1, 61)]
    # 60 dias: noites lidas da lista e, depois delas, o escopo de 2 anos; sem feriado, Réveillon e tabela da meta
    na_lista = [s for s in janela if s >= "2027-01-03" and s not in fer and s not in da_tabela
                and (s in (lista.get("noites") or []) or (escopo and escopo["de"] <= s <= escopo["ate"]))]
    if na_lista:
        fds = [s for s in na_lista if dt.date.fromisoformat(s).weekday() in (4, 5)]
        sem = [s for s in na_lista if s not in fds]
        linha("lista-dono", f"Preço de {pv.dia(na_lista[0])} a {pv.dia(na_lista[-1])}, pela sua lista de concorrentes",
              " · ".join(f"{n} {precos_quartos(inv, ['Q7'], ns)}" for n, ns in (("Semana:", sem), ("Fim de semana:", fds)) if ns) or None,
              "19 hotéis escolhidos em 23/12. Desde 24/12 entramos na base da lista (os 10% mais baratos com banheira), para vender todas as suítes.",
              "Fica na base até 30% vendido e chega à mediana em 70%. Depois de 60 dias, anda até 10% por revisão rumo ao alvo do seu escopo. A lista é relida às segundas e quintas; nada passa dos seus limites.", "bom")
    natal = [s for s in ("2026-12-23", "2026-12-24") if s >= hoje.isoformat()]
    if natal:
        v = {s: [reservadas(res, pz, s) or 0 for pz in ("Recanto", "Villa")] for s in natal}
        fora = {s: max(0, sum(pv.vendidas(inv, pz, s) or 0 for pz in ("Recanto", "Villa")) - sum(x)) for s, x in v.items()}
        abertos = [q for q in pv.NOMES if ((inv.get(q) or {}).get("2026-12-24") or {}).get("override") == "none"]
        linha("natal", "Natal, 23 e 24/12", precos_quartos(inv, ["Q7", "VK7", "Balcony"], natal),
              " ".join(f"{pv.dia(s)}: {sum(x)} de 31 suítes vendidas ({x[0]} no Recanto, {x[1]} na Villa)."
                       + (f" Outras {fora[s]} estão sem vaga no Beds24 (fechadas à mão ou reserva nova ainda não importada)." if fora[s] else "")
                       for s, x in v.items())
              + ("" if len(abertos) >= 7 else f" A entrada e a saída em 24/12 estão fechadas em {7 - len(abertos)} quartos."),
              "1 diária liberada em 22/12. O preço segue a lista de concorrentes e sobe um degrau no quarto que vende.",
              "ruim" if len(abertos) < 7 else "atencao")
    mr = (ordens.get("dono-2026-12-22-escopo-lotacao") or {}).get("meta_reveillon")
    if mr and hoje.isoformat() <= mr["noites"][-1]:
        rv = receita_das_noites(res, mr["noites"])
        prox_m = next(((k, m) for k, m in sorted(mr["marcos"].items()) if k >= hoje.isoformat()), None)
        linha("reveillon-meta", "Réveillon, 30/12 a 03/01, as duas pousadas", pv.reais(mr["valor"]),
              f"{pv.reais(rv)} em reservas confirmadas, antes da comissão. Vendendo tudo o que ainda cabe aos preços de hoje: cerca de {pv.reais(round(rv + reveillon_a_vender(inv, cfg, mr['noites']), -3))}.",
              (f"Preço baixado em {baixas} para lotar." if ordens.get("dono-2026-12-29-reveillon-lotar") else "Preço mantido.") +
              (" 30 e 31/12 subiram em 30/12 para o valor de 75% da região, com 1 diária." if ordens.get("dono-2026-12-30-regiao-75") else "") +
              (" 01 e 02/01: no mínimo R$ 1.200 ao hóspede em todos os quartos." if ordens.get("dono-2026-12-30-minimo-1200") else "") +
              (f" Próximo ponto de controle: {pv.reais(prox_m[1])} em {pv.dia(prox_m[0])}." if prox_m else ""),
              "bom" if prox_m and rv >= prox_m[1] else "atencao" if prox_m and rv >= 0.8 * prox_m[1] else "ruim")
    r = pv.resumo(ordens, inv, hoje, curva, pv.noites_feriado(cfg))
    for e in r["escadas"]:
        o = ordens[e["ordem"]]
        qs = [q for q in ("Q7", "Q2", "Double", "Afrodite") if q in o["quartos"]]
        n = max(0, e["pacotes_novos"])
        linha("reveillon-recanto", "Réveillon do Recanto, 30 e 31/12", precos_quartos(inv, qs, e["noites"]),
              f"{n} de {e['pacotes_meta']} pacotes vendidos desde 21/12. As duas noites da Moinhos saem por cerca de "
              f"{pv.reais(sum(preco(inv, 'Q7', s) or 0 for s in e['noites']) * o['escada_pacotes'].get('fator_booking', fp['Recanto']))} na Booking.",
              "Sobe 5% a cada pacote vendido. Revisão em 26/12; nada desce sozinho.", "bom" if n >= 4 else "atencao")
    lotar = ordens.get("dono-2026-12-29-reveillon-lotar")   # dono, 29/12: preço para lotar, nas duas pousadas
    med = lotar or ordens.get("dono-2026-12-28-reveillon-media-mercado")
    uma = "No mínimo R$ 1.200 ao hóspede, com 1 diária (ordens de 30/12 e 01/01)." if ordens.get("dono-2027-01-01-uma-diaria-0101-0201") else ""
    if med and hoje.isoformat() <= med["ate"]:  # a escada por pacote acabou em 28/12
        ns = [s for s in med["noites"] if s >= hoje.isoformat()]
        livres = {s: pv.capacidade("Recanto") - v for s in ns if (v := pv.vendidas(inv, "Recanto", s)) is not None}
        linha("reveillon-recanto", "Réveillon do Recanto, 30/12 a 02/01", precos_quartos(inv, [q for q in med["quartos"] if pv.POUSADA[q] == "Recanto"], ns),
              "Suítes livres: " + ", ".join(f"{pv.dia(s)} {n}" for s, n in livres.items()) + ".",
              (uma if uma else f"Preço baixado em {baixas} para lotar, na faixa que o mercado está vendendo." if lotar else
               "Preço na média do mercado das suítes com banheira (28/12).") + " Só muda com a palavra do dono.",
              "bom" if livres and min(livres.values()) <= 3 else "atencao")
    villa = ["2026-12-30", "2026-12-31"]
    if hoje.isoformat() <= villa[-1]:
        v31, semvaga = reservadas(res, "Villa", villa[-1]), pv.vendidas(inv, "Villa", villa[-1]) or 0
        k = semvaga - v31
        fechadas = ("" if k <= 0 else " A outra está fechada à mão no Beds24." if k == 1
                    else f" Outras {k} estão fechadas à mão no Beds24.")
        linha("reveillon-villa", "Réveillon da Villa, 30 e 31/12", precos_quartos(inv, ["VK7", "VK2", "Balcony"], villa),
              f"{v31} de 15 suítes vendidas em 31/12.{fechadas}",
              f"King Spa 7 e Mansão baixadas em {baixas} para vender o que sobrou. Só muda com a palavra do dono."
              if ordens.get("dono-2026-12-29-janelas") else "Segura o preço; só sobe se o mercado subir.",
              "bom" if (v31 or 0) >= 10 else "atencao")
    if lotar and hoje.isoformat() <= lotar["ate"]:
        ns = [s for s in lotar["noites"][2:] if s >= hoje.isoformat()]
        livres = {s: pv.capacidade("Villa") - v for s in ns if (v := pv.vendidas(inv, "Villa", s)) is not None}
        fechada = ((inv.get("VK7") or {}).get("2027-01-01") or {}).get("override") == "noCheckIn"
        linha("reveillon-villa-0103", "Réveillon da Villa, 01 e 02/01", precos_quartos(inv, ["VK7", "VK2", "Balcony"], ns),
              "Suítes livres: " + ", ".join(f"{pv.dia(s)} {n}" for s, n in livres.items()) + ".",
              (uma or f"Preço baixado em {baixas} para lotar, com mínimo de 2 noites.") +
              (" Só aparece na Booking depois de a equipe abrir a chegada de 01/01 no Beds24." if fechada else ""),
              "bom" if livres and min(livres.values()) <= 3 else "atencao")
    if r["degraus"]:
        ds = r["degraus"]
        ns = [d["data"] for d in ds]
        esp = sum((pv.esperado(curva, "Recanto", dt.date.fromisoformat(s), (dt.date.fromisoformat(s) - hoje).days) or 0) * 16 for s in ns)
        vend = sum(d["vendidas"] for d in ds)
        subiu = sum(1 for d in ds if d["degrau_atual"] > 0)
        linha("fds-recanto", f"Fins de semana do Recanto, {pv.dia(min(ns))} a {pv.dia(max(ns))}", precos_quartos(inv, ["Q7", "Q2", "Double"], ns),
              f"{vend} suítes-noite vendidas em {len(ns)} noites; pela nossa curva caberiam {round(esp)}. "
              + ("Nenhuma noite subiu de degrau ainda." if not subiu else f"{subiu} noite(s) já subiram de degrau."),
              "Abre perto do mercado e sobe com 8, 10 e 12 das 16 suítes vendidas na noite. Fora: 22 a 24/01 e Carnaval.",
              "bom" if vend >= 0.9 * esp else "atencao" if vend >= 0.7 * esp else "ruim")
    ent = next((o for o in ordens.values() if isinstance(o.get("entrada"), dict) and (o.get("ate") or "") >= hoje.isoformat()), None)
    if ent:
        sem = [s for s in ent["noites"] if s >= hoje.isoformat() and s not in (ent.get("pela_lista") or []) and dt.date.fromisoformat(s).weekday() not in (4, 5)]
    if ent and sem:
        lot = {pz: sum(1 for s in sem if (pv.vendidas(inv, pz, s) or 0) >= 5) for pz in ("Recanto", "Villa")}
        linha("entrada-janeiro", f"Dias de semana de {pv.dia(min(sem))} a {pv.dia(max(sem))}, preço de entrada",
              f"Moinhos {pv.reais(ent['entrada']['Q7']['sem'])} · Mansão {pv.reais(ent['entrada']['Balcony']['sem'])}",
              f"{lot['Recanto']} de {len(sem)} noites do Recanto e {lot['Villa']} da Villa já têm 5 suítes vendidas e voltaram ao preço normal.",
              "Sobe quando a pousada chega a 30% na noite. Em 10/01 decide se o teste continua.", "atencao")
    ks = (ordens.get("dono-2026-12-21-plano-faturamento") or {}).get("king_spa_7_semana_janeiro") or {}
    ns = [s for s in ks.get("noites") or [] if s >= hoje.isoformat() and s not in na_lista and s not in da_tabela]
    if ns:
        linha("king-spa", "King Spa 7, dias de semana de janeiro", precos_quartos(inv, ["VK7"], ns),
              f"{len(ns)} noites com a venda à frente da nossa curva; +7% aprovado em 21/12.",
              "Segura o padrão; sobe um degrau a cada venda.", "bom")
    pr = r["protegidas"]
    if pr:
        linha("fds-proximo", "Próximo fim de semana", precos_quartos(inv, ["Q7", "VK7"], sorted({p["data"] for p in pr})),
              "; ".join(f"{p['pousada']} {pv.dia(p['data'])}: {p['vendidas']} de {p['capacidade']} (curva: {round(p['esperado'])})" for p in pr) + ".",
              ("Atrasada contra a curva, entra até 10% abaixo do preço normal; a que enche sobe até 30%. 1 diária a partir de 7 dias antes, "
               "se a pousada estiver abaixo de 50%.") if rit and pr[0]["data"] in da_tabela else
              "No ritmo da curva, sexta e sábado não recebem corte nos últimos 7 dias.",
              "bom" if all(p["protegido"] for p in pr) else "atencao")
    ag = [a for a in pv.agenda(ordens, hoje, avisar_dias=21) if not a["acao"].startswith(("Rotina completa", "Apagar"))
          and not a.get("diaria")]
    for i, a in enumerate(ag[:4]):
        linha(f"agenda-{i}", f"Próxima data: {pv.dia(a['em'])}", None, a["acao"], None, "ruim" if a["quando"] == "atrasado" else "neutro")
    return L


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta")
    ap.add_argument("--hoje", required=True)
    ap.add_argument("--hora")
    a = ap.parse_args()
    hoje = dt.date.fromisoformat(a.hoje)

    def ler(n):
        with open(os.path.join(a.pasta, n), encoding="utf-8") as f:
            return json.load(f)
    cfg = carregar_quartos()
    L = quadro(carregar_ordens(), ler("inv24.json"), ler("res24.json")["data"]["data"], hoje, pv.carregar_curva(), cfg,
               cfg["parametros"]["fator_publico"], ler(os.path.join("saida", "meses_painel.json")))
    hora = a.hora or (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).strftime("%H:%M")
    for x in L:
        x.update(hoje=a.hoje, hora=hora)
    with open(os.path.join(a.pasta, "saida", "plano.json"), "w", encoding="utf-8") as f:
        json.dump(L, f, ensure_ascii=False, separators=(",", ":"))
    print(len(L), "linhas do plano em vigor")


if __name__ == "__main__":
    main()
