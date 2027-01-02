"""Régua de preço pela lista de concorrentes do dono (ordem dono-2026-12-23-lista-concorrentes).

A lista fica em dados/concorrentes_dono.json (só o dono muda) e os preços lidos na Booking em dados/lista_dono_precos.json:
o menor preço de cada hotel por estadia ("a partir de") e, em 4 estadias de amostra, a suíte com hidro e o quarto sem
hidro mais baratos. Muitos "a partir de" são de quarto sem hidro; para comparar suíte com suíte, o preço com hidro de cada
noite é estimado por hotel: "a partir de" da noite × (com hidro ÷ "a partir de") medido na amostra do mesmo tipo de noite.
Noite com a suíte medida em 6 hotéis ou mais usa só o preço medido.

Dono, 23/12 ~20:23 (ordem dono-2026-12-23-mesmo-patamar): "Temos que estar no mesmo valor que nossos concorrentes [...]
suítes com banheira para trabalharmos no mesmo patamar". Dono, 24/12 ~00:15 (ordem dono-2026-12-24-base-agressiva): "mude
nossa base de preço para a base da nossa concorrência" e "vamos ser agressivos para poder vender todas as suítes". A suíte
ENTRA na base da lista (os 10% mais baratos) e só anda até a mediana conforme vende; de D0 a D3 fica na base.

Dono, 24/12 ~00:44 (ordem dono-2026-12-24-escopo-2-anos): "faça os ajustes com o escopo que te ensinei para os próximos 2
anos" e "tudo conforme o planejado". Os horizontes dele (18/12) dizem aonde a suíte vai (`parametros.lista_dono.horizontes`):
até 60 dias, a base; de 61 a 120, a mediana (o alvo desce em linha reta de 90 a 60 dias, sem degrau); até 360, a nossa
realidade (um quarto do caminho entre a base e a mediana); até 720, a base da categoria com o crescimento do ano. Depois de 60
dias o preço vai à base da lista na hora e, dela em diante, anda até 10% por revisão funda (toda segunda até 120 dias;
primeira segunda do mês até 360; do trimestre até 720), como aprovado em 18/12. Na alta e em feriado, só sobe. Fora das
noites lidas, a régua é a suíte de cada hotel medida em março × o índice do mês ou do evento (dados/lista_dono_sazonal.json).

Dono, 28/12 ~21:00 (ordem dono-2026-12-28-tabela-meta): "vamos aplicar todos as mudanças que precisamos para atingir nossos
objetivos". Nas noites de `parametros.lista_dono.tabela_meta` o alvo é a tabela de semana e fim de semana aprovada por ele
(preço médio ao hóspede por suíte), não a base da lista: começa 10% abaixo, passa pela média na metade da lotação esperada e
chega a 10% acima nela. De D0 a D3 a casa com 40% vendidos fica na tabela; abaixo disso, volta à base da lista.

Dono, 30/12 ~15:55 (ordem dono-2026-12-30-escala-50-75): "Vamos colocar ali o valor de 50% da nossa lista de concorrentes, né?
Daquela escala de preço, e vamos subindo de acordo com a lotação até chegar a 75% passo a passo". Nas noites de
`parametros.lista_dono.escala_lotacao` o alvo é o nível da lista (percentil) do degrau em que a venda está, × `nivel` da suíte:
50% até 30% vendido, mais 5 pontos a cada 10% de venda, 75% com 70% vendido. Vence a tabela da meta e a base; não desce na
última hora. O preço é o que o hóspede vê (`fator_tela`).

Dono, 31/12 ~15:00: "Esquece tudo que eu já passei para você. Vamos fazer um teste agora com uma nova estratégia". Nas noites de
`parametros.lista_dono.ritmo` o alvo sai do nosso ritmo de venda, não da lista: preço normal da suíte (semana, domingo e fim de
semana, por quinzena) × um multiplicador que compara o vendido com o que a nossa curva pede naquela antecedência. Vence a
escala, a tabela e a base. Estudo em pricelabs/estrategia-ritmo-janeiro-2026-12-31.md.

Uso:
  python3 lista_dono.py regua  --de AAAA-MM-DD --ate AAAA-MM-DD            # percentis por noite, com e sem hidro
  python3 lista_dono.py plano  --hoje AAAA-MM-DD --de ... --ate ... --inventario inv.json --saida plano.json
                               [--noites VK7=2026-12-24..2026-12-26 ...]   # rotina leve: só o quarto e a noite com venda ou cancelamento
                               [--fundo auto|nenhum|120,360,720]           # horizontes em revisão funda (auto: pela data)
  python3 lista_dono.py registrar --plano plano.json [--em 2026-12-24T03:25:07Z]   # depois de gravar no PriceLabs
  python3 lista_dono.py ancora --de ... --ate ...                          # leva a régua a dados/ancora_mercado.json
O plano inteiro roda 1 vez por dia (rotina completa): o limite de subida e de descida é por rodada. O inventário precisa do
price1 (`beds24.py inventario --precos`). Não grava nada no PriceLabs: o plano passa pelo validar_plano.py.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comum import PASTA_SKILL, carregar_quartos  # noqa: E402
from ancora_mercado import quantil, tipo_noite  # noqa: E402
import plano_dono as PD  # noqa: E402
from pace import piso_duro_do_plano  # noqa: E402

ARQ_LISTA = PASTA_SKILL / "dados" / "concorrentes_dono.json"
ARQ_PRECOS = PASTA_SKILL / "dados" / "lista_dono_precos.json"
ARQ_GRAVADO = PASTA_SKILL / "dados" / "lista_dono_plano_gravado.json"
ARQ_SAZONAL = PASTA_SKILL / "dados" / "lista_dono_sazonal.json"
ARQ_ANCORA = PASTA_SKILL / "dados" / "ancora_mercado.json"
UNIDADES = {"Q7": 7, "Q2": 2, "Double": 6, "Afrodite": 1, "VK7": 7, "VK2": 2, "Balcony": 6}
RECANTO, VILLA = ("Q7", "Q2", "Double", "Afrodite"), ("VK7", "VK2", "Balcony")


def noites(de: date, ate: date):
    while de <= ate:
        yield de
        de += timedelta(days=1)


def amostras(precos: dict, cfg: dict) -> dict:
    """{tipo: {id: {"hidro": razão, "sem_hidro": razão}}}: preço com (e sem) hidro ÷ 'a partir de' da mesma estadia."""
    ap = {(b["checkin"], b["checkout"], h["id"]): h["total"] for b in precos["a_partir_de"] for h in b["hoteis"]}
    soma: dict = {}
    for x in precos["hidro"]:
        base = ap.get((x["checkin"], x["checkout"], x["id"]))
        if not x.get("disponivel") or not base:
            continue
        t = tipo_noite(cfg, date.fromisoformat(x["checkin"]))
        for k in ("hidro", "sem_hidro"):
            v = [q["total"] for q in x.get(k) or [] if q.get("total")]
            if v:
                soma.setdefault(t, {}).setdefault(x["id"], {}).setdefault(k, []).append(min(v) / base)
    return {t: {i: {k: sum(v) / len(v) for k, v in d.items()} for i, d in hs.items()} for t, hs in soma.items()}


def estadia_da_noite(precos: dict, d: date) -> tuple | None:
    """Estadia lida que cobre a noite; sem ela, a de um dia de semana vizinho (até 1 dia) do mesmo bloco dom-qui."""
    es = sorted({(b["checkin"], b["checkout"]) for b in precos["a_partir_de"]})
    for a, b in es:
        if a <= d.isoformat() < b:
            return a, b
    if d.weekday() in (4, 5):
        return None
    for p in (1, -1):
        v = d + timedelta(days=p)
        if v.weekday() in (4, 5):
            continue
        for a, b in es:
            if a <= v.isoformat() < b:
                return a, b
    return None


def medidos(precos: dict, d: date) -> dict:
    """{"hidro": {id: R$/noite}, "sem_hidro": {...}} das leituras de quarto cuja estadia cobre a noite."""
    out: dict = {"hidro": {}, "sem_hidro": {}}
    for x in precos["hidro"]:
        if x.get("disponivel") and x["checkin"] <= d.isoformat() < x["checkout"]:
            n = (date.fromisoformat(x["checkout"]) - date.fromisoformat(x["checkin"])).days
            for k in out:
                v = [q["total"] for q in x.get(k) or [] if q.get("total")]
                if v:
                    out[k][x["id"]] = min(v) / n
    return out


def regua(precos: dict, lista: dict, cfg: dict, d: date) -> dict | None:
    """Preços por noite dos hotéis da lista na noite `d`: {"hidro": {id: R$}, "sem_hidro": {id: R$}, "estadia": (a, b)}."""
    es = estadia_da_noite(precos, d)
    if not es:
        return None
    n = (date.fromisoformat(es[1]) - date.fromisoformat(es[0])).days
    raz, t = amostras(precos, cfg), tipo_noite(cfg, d)
    ids, out = {h["id"] for h in lista["hoteis"]}, {"hidro": {}, "sem_hidro": {}, "estadia": es}
    med = {k: {i: v for i, v in m.items() if i in ids} for k, m in medidos(precos, d).items()}
    out["medido"] = [k for k in med if len(med[k]) >= 6]
    for b in precos["a_partir_de"]:
        if (b["checkin"], b["checkout"]) != es:
            continue
        for h in b["hoteis"]:
            if h["id"] not in ids:
                continue
            r = raz.get(t, {}).get(h["id"]) or {}
            for k in ("hidro", "sem_hidro"):
                if r.get(k):
                    out[k][h["id"]] = h["total"] / n * r[k]
    for k in out["medido"]:
        out[k] = med[k]
    return out


def regua_sazonal(saz: dict, cfg: dict, d: date) -> dict | None:
    """Régua de uma noite que ninguém leu: suíte de cada hotel medida na baixa temporada × índice do mês (ou do evento, sempre
    pela referência de fim de semana) × crescimento do ano."""
    t = "semana" if tipo_noite(cfg, d) == "semana" else "fds"
    ind = saz["indice"][t][str(d.month)]["indice"]
    if tipo_noite(cfg, d) == "feriado":
        ev = next((x["indice"] for x in saz["eventos"] if x["de"] <= d.isoformat() <= x["ate"]), None)
        # sexta e sábado de feriado nunca abaixo do fim de semana comum; de domingo a quinta vale só o que o evento mede
        ind = (max(ind, ev) if d.weekday() in (4, 5) else ev) if ev else ind
    # o índice sai do "a partir de" (quase sempre quarto sem banheira); a suíte com banheira sobe menos (`peso_hidro`)
    ano, ref = float(saz["crescimento"].get(str(d.year), 1.0)), saz["ref"][t]
    k = {"hidro": (1 + (ind - 1) * saz.get("peso_hidro", 1.0)) * ano, "sem_hidro": ind * ano}
    return {**{x: {int(i): v * k[x] for i, v in ref[x].items()} for x in k}, "estadia": tuple(ref["estadia"]),
            "medido": [], "indice": round(ind * ano, 3)}


def horizonte(par: dict, dias: int) -> dict:
    """Horizonte do dono (18/12) em que a noite está: {"nome", "ate", "caminho"}; caminho = aonde ela vai entre a base (0) e
    a mediana (1). Com `rampa` [a, b], o caminho cresce de 0 em `a` dias até o valor cheio em `b` dias."""
    h = next((h for h in par.get("horizontes") or [] if dias <= h["ate"]), {"nome": "base", "ate": 9999, "caminho": 0.0})
    if h.get("rampa"):
        a, b = h["rampa"]
        h = {**h, "caminho": h["caminho"] * max(0.0, min(1.0, (dias - a) / (b - a)))}
    return h


def fundo_do_dia(hoje: date) -> set[int]:
    """Horizontes em revisão funda na data: 120 toda segunda, 360 na primeira segunda do mês, 720 na do trimestre."""
    if hoje.weekday() != 0:
        return set()
    return {120} | ({360} if hoje.day <= 7 else set()) | ({720} if hoje.day <= 7 and hoje.month in (1, 4, 7, 10) else set())


def premio_afrodite(d: date, tipo: str, dias: int = 99) -> float:
    """Quanto a Afrodite fica acima da Panorâmica I: 20% de domingo a quinta (dono, 27/10); em fim de semana e feriado, 15%
    até 28/02/2027 (plano de 09/11, decisão 7) e 5% depois. Na última semana, 5% em qualquer noite: a suíte que sobrou não
    sobe para vender (dono, 26/10: 5% acima; 24/12: "agressivos para poder vender todas as suítes")."""
    if dias <= 7:
        return 1.05
    return 1.20 if tipo == "semana" else 1.15 if d <= date(2027, 2, 28) else 1.05


def tabela_da_noite(par: dict, d: date, tipo: str) -> dict | None:
    """Tabela de meta do dono (28/12) que cobre a noite: {"ordem_id", "preco": {suíte: R$ ao hóspede}, "lotacao", ...}."""
    ds = d.isoformat()
    for t in par.get("tabela_meta") or []:
        if t["de"] <= ds <= t["ate"] and ds not in (t.get("fora") or []) and tipo in t["preco"]:
            return {**t, "preco": t["preco"][tipo], "lotacao": t["lotacao"][tipo]}
    return None


def alvo_tabela(t: dict, q: str, livres: int, ocup: float, dias: int, ultima_hora: int) -> tuple[float, float] | None:
    """(preço ao hóspede, quanto da lotação esperada já vendeu) pela tabela; None na última hora com a casa vazia, quando vale
    a base da lista. O preço anda em linha reta de `inicio` × a média (nada vendido) a (2 - `inicio`) × a média na lotação
    esperada, para a média das vendas dar o preço da tabela; acima dela segue até `teto` × a média. O preço segue a
    venda de cada dia: cancelamento desce sozinho na rodada seguinte."""
    if dias <= ultima_hora and ocup < t["segura_ultima_hora"]:
        return None
    anda = ((1 - livres / UNIDADES[q]) + ocup) / 2 / t["lotacao"]
    return t["preco"][q] * min(t["teto"], t["inicio"] + 2 * (1 - t["inicio"]) * anda), anda


def escala_da_noite(par: dict, d: date) -> dict | None:
    """Escala de lotação do dono (30/12) que cobre a noite: {"ordem_id", "degraus": [[venda, percentil], ...], ...}."""
    ds = d.isoformat()
    return next((e for e in par.get("escala_lotacao") or [] if e["de"] <= ds <= e["ate"] and ds not in (e.get("fora") or [])), None)


def alvo_escala(e: dict, par: dict, q: str, v: list, livres: int, ocup: float) -> tuple[float, int]:
    """(preço ao hóspede, percentil da lista) do degrau em que a venda está. Venda = metade a suíte, metade a pousada."""
    venda = ((1 - livres / UNIDADES[q]) + ocup) / 2
    pc = max(p for x, p in e["degraus"] if venda >= x - 1e-9)
    return quantil(v, pc / 100) * par["nivel"][q], pc


def ritmo_da_noite(par: dict, d: date, q: str | None = None) -> dict | None:
    """Bloco de ritmo (teste de 31/12) que cobre a noite, com `preco` e `lotacao` já no tipo e na quinzena dela. Bloco com
    `quartos` vale só para eles (01/01/2027: Recanto em 22 a 24/01; a Villa segue na escala) e herda do primeiro o que não
    disser. Ele vence o bloco geral na mesma noite (02/01/2027: semana do Recanto mais agressiva) e só cobre o tipo de noite
    para o qual traz preço da suíte. Sem `q`, só os blocos da casa toda."""
    ds, fds = d.isoformat(), d.weekday() in (4, 5)
    for e in sorted(par.get("ritmo") or [], key=lambda e: not e.get("quartos")):
        if e.get("quartos"):
            if q not in e["quartos"]:
                continue
            e = {**par["ritmo"][0], "fora": [], **e}
        x = next((x for x in e["precos"] if ds <= x["ate"]), None)
        t = "fds" if fds else "semana"
        if x and e["de"] <= ds <= e["ate"] and ds not in (e.get("fora") or []) and (q is None or q in x["preco"][t]):
            return {**e, "fds": fds, "preco": x["preco"][t], "lotacao": {c: v[t] for c, v in x["lotacao"].items()}}
    return None


def curva_ritmo(e: dict, dias: int) -> float:
    """Quanto da lotação final já costuma estar vendido a `dias` da noite (reta entre os pontos de `curva`)."""
    pts = sorted(e["curva"])
    if dias <= pts[0][0]:
        return pts[0][1]
    for (a, x), (b, y) in zip(pts, pts[1:]):
        if dias <= b:
            return x + (y - x) * (dias - a) / (b - a)
    return pts[-1][1]


def alvo_ritmo(e: dict, q: str, livres: int, ocup: float, dias: int) -> tuple[float, float]:
    """(preço ao hóspede, vendido ÷ esperado). Vendido = suíte e pousada; a suíte de poucas unidades pesa menos (a Afrodite, 1
    unidade, quase só a casa). Metade do esperado ou menos: preço de entrada; no ritmo: preço normal; 50% acima do ritmo: preço
    cheio; quase tudo vendido (`lotado`): `teto`. Longe da data (`segura_depois_de`) não desce do normal. Na véspera de semana
    com a casa vazia (`vespera`), a suíte atrasada baixa mais."""
    casa, peso = "Recanto" if q in RECANTO else "Villa", min(0.5, UNIDADES[q] / 14)
    venda = peso * (1 - livres / UNIDADES[q]) + (1 - peso) * ocup
    r = venda / max(e["lotacao"][casa] * curva_ritmo(e, dias), 1e-9)
    entrada = 1.0 if dias > e["segura_depois_de"] else (e.get("entrada_por_quarto") or {}).get(q, e["entrada_fds" if e["fds"] else "entrada"])
    m = entrada if r <= 0.5 else entrada + (1 - entrada) * (r - 0.5) / 0.5 if r <= 1 else min(e["cheio"], 1 + (e["cheio"] - 1) * (r - 1) / 0.5)
    v = e["vespera"]
    if venda >= e["lotado"]:
        m = e["teto"]
    elif not e["fds"] and dias <= v["dias"] and ocup < v["casa_ate"] and r < 1:
        m = min(m, v["mult"])
    return e["preco"][q] * m, r


def vespera_da_noite(par: dict, d: date, q: str, dias: int) -> dict | None:
    """Preço de véspera do dono (02/01/2027, Recanto) que cobre a noite: domingo a quinta, de D0 a `dias`. {"ordem_id",
    "degraus": [{"ate_vendidas", "preco": {suíte: R$ na tela}}, ...], ...}."""
    ds = d.isoformat()
    return next((e for e in par.get("vespera") or [] if q in e["quartos"] and e["de"] <= ds <= e["ate"] and ds not in (e.get("fora") or [])
                 and d.weekday() not in (4, 5) and 0 <= dias <= e["dias"]), None)


def reavalia_da_noite(par: dict, d: date, dias: int) -> set:
    """Suítes que a rotina leve refaz na noite mesmo sem venda nelas (dono, 02/01/2027: "ajustes de forma mais rapida"): o
    preço que só mudaria às 07:53 do dia seguinte muda na rodada. Só domingo a quinta, noite do Ritmo."""
    e, ds = par.get("reavalia_leve") or {}, d.isoformat()
    if not e or not e["de"] <= ds <= e["ate"] or ds in (e.get("fora") or []) or d.weekday() in (4, 5) or not e["dias"][0] <= dias <= e["dias"][1]:
        return set()
    return {q for q in e["quartos"] if ritmo_da_noite(par, d, q)}


def conta_vespera(e: dict, inv: dict, ds: str) -> dict | None:
    """{"vendidas", "esgotadas"} da casa na noite; None com a leitura incompleta (suíte ausente não conta como vendida)."""
    livres = {q: ((inv.get(q) or {}).get(ds) or {}).get("numAvail") for q in e["quartos"]}
    if None in livres.values():
        return None
    return {"vendidas": sum(UNIDADES[q] - max(0, int(n)) for q, n in livres.items()), "esgotadas": [q for q, n in livres.items() if int(n) <= 0]}


def decisoes_vespera(par: dict, inv: dict, hoje: date, de: date, ate: date, ja: dict | None = None) -> dict:
    """{noite: conta} que a rotina completa decide hoje. O `registrar` guarda, e ela vale até o fim do dia da chegada:
    venda, cancelamento ou nova rodada não contam de novo. Inclui o "não muda" (10 ou mais), que não gera item."""
    out = {}
    for d in noites(max(de, hoje), ate):
        e, ds = next((e for e in par.get("vespera") or [] if (d - hoje).days == e["dias"] and vespera_da_noite(par, d, e["quartos"][0], e["dias"]) is e), None), d.isoformat()
        c = conta_vespera(e, inv, ds) if e and ds not in (ja or {}) else None
        if c:
            out[ds] = {"ordem_id": e["ordem_id"], **c}
    return out


def alvo_vespera(e: dict, q: str, vend: int, decidida: bool, atual: float, f: float, reabriu: bool) -> tuple[float | None, str]:
    """(preço enviado, motivo) pelo degrau das `vend` vendidas na manhã da véspera; None devolve a noite ao ritmo.
    `decidida`: a suíte já estava à venda na decisão e fica com o preço que tem. Nunca sobe a suíte à venda."""
    if decidida:
        return atual, "preço da véspera vale até o fim do dia"
    casa, p = sum(UNIDADES[c] for c in e["quartos"]), next((x["preco"][q] for x in e["degraus"] if vend <= x["ate_vendidas"]), None)
    if p is None:
        return (None, "") if reabriu else (atual, f"{vend} de {casa} vendidas, não muda")
    return min(atual, p / f), f"{vend} de {casa} vendidas"


def alvo_publico(par: dict, q: str, v: list, livres: int, ocup: float, dias: int) -> tuple[float, float]:
    """(preço ao hóspede, quanto já andou da base à mediana: 0 a 1). Entra na base da lista (`base.percentil`) × nível da
    suíte e fica nela até `base.sobe_em` da casa vendida (metade suíte, metade pousada; dono 18/12: "nos dias que atingirmos
    30% da capacidade do hotel subimos"); chega à mediana em `base.patamar_em` e passa dela só com a casa quase cheia. De D0
    a `base.ultima_hora_dias` o que sobrou fica na base, para vender. Depois de 60 dias, sai do ponto do horizonte."""
    b, venda = par["base"], ((1 - livres / UNIDADES[q]) + ocup) / 2
    perto = dias <= b["ultima_hora_dias"]
    ini = quantil(v, b["percentil"] / 100) * ((perto and (b.get("nivel_ultima_hora") or {}).get(q)) or b["nivel"][q])
    topo = max(ini, quantil(v, 0.5) * par["nivel"][q])
    if perto:
        return ini, 0.0
    anda = max(horizonte(par, dias)["caminho"], min(1.0, (venda - b["sobe_em"]) / (b["patamar_em"] - b["sobe_em"])))
    extra = max(0.0, (venda - b["patamar_em"]) / (1 - b["patamar_em"]))
    return (ini + anda * (topo - ini)) * (1 + par["escada"] * extra), anda


def fator(par: dict, q: str, ds: str) -> float:
    for x in par.get("fator_por_data") or []:
        if x["quarto"] == q and x["de"] <= ds <= x["ate"]:
            return x["fator"]
    return par["fator_publico"]["Recanto" if q in RECANTO else "Villa"]


def fator_tela(par: dict, q: str, ds: str) -> float:
    """Preço que o hóspede vê ÷ enviado, com o desconto que só existe na Booking. Serve para mostrar e medir (painel e
    acompanhar_meta.py); o preço enviado sai sempre de `fator`, para não compensar um desconto que o dono pode tirar."""
    for x in par.get("fator_tela_por_data") or []:
        if x["quarto"] == q and x["de"] <= ds <= x["ate"]:
            return x["fator"]
    return fator(par, q, ds)


def fator_preco(par: dict, q: str, d: date) -> float:
    """Fator do preço enviado: na escala de lotação e no ritmo vale o que o hóspede vê na tela; nas outras noites, `fator`."""
    return (fator_tela if ritmo_da_noite(par, d, q) or escala_da_noite(par, d) else fator)(par, q, d.isoformat())


def alvo_do_dia(par: dict, cfg: dict, r: dict, inv: dict, d: date, hoje: date, mover: set | None = None,
                sem_limite: bool = False, decisoes: dict | None = None, sem_venda: set | None = None) -> dict:
    """{quarto: {"de", "para", "pct", "pub", "obs"}} da noite. Só suíte livre; a noite de hoje só desce. Com `mover` (rotina
    leve), só esses quartos mudam: os outros ficam no preço atual e seguram a ordem do Recanto. `decisoes`: {noite: conta da
    manhã da véspera} já registradas. `sem_venda`: as de `mover` que a rotina leve só reavalia."""
    ds, dias, tipo = d.isoformat(), (d - hoje).days, tipo_noite(cfg, d)
    dia = {q: (inv.get(q) or {}).get(ds) or {} for q in UNIDADES}
    livres = {q: max(0, int(x.get("numAvail") or 0)) for q, x in dia.items()}
    ocup = {}
    for g in (RECANTO, VILLA):
        o = 1 - sum(livres[q] for q in g) / sum(UNIDADES[q] for q in g)
        ocup.update({q: o for q in g})
    sub = next((v for k, v in sorted(par["subida_max"].items(), key=lambda z: int(z[0])) if dias <= int(k)), None)
    perto, sub = sub is not None, sub if sub is not None else par["subida_max_geral"]
    sub = next((x["max"] for x in par.get("subida_max_por_data") or [] if x["de"] <= ds <= x["ate"]), sub)
    out = {}
    for q in UNIDADES:
        ritmo = ritmo_da_noite(par, d, q)
        escala = None if ritmo else escala_da_noite(par, d)
        tabela = None if escala or ritmo else tabela_da_noite(par, d, tipo)
        atual = float(dia[q].get("price1") or 0)
        if not atual or (not livres[q] and mover is not None):
            continue
        v = list(r["sem_hidro" if q == "Balcony" else "hidro"].values())
        if len(v) < 6 and not ritmo:
            continue
        longe = dias > par.get("passo_depois_de", 9999)
        distante = longe and (tipo == "feriado" or d.month in par.get("alta_so_sobe", []))
        tab = tabela and alvo_tabela(tabela, q, livres[q], ocup[q], dias, par["base"]["ultima_hora_dias"])
        pub, anda = (alvo_ritmo(ritmo, q, livres[q], ocup[q], dias) if ritmo else
                     alvo_escala(escala, par, q, v, livres[q], ocup[q]) if escala else
                     tab or alvo_publico(par, q, v, livres[q], ocup[q], dias))
        f, obs = fator_preco(par, q, d), []
        promo = ((ritmo or {}).get("promo_ultima_hora") or {}).get(q)  # desconto da Booking que só vale perto da data
        promo = promo if promo and ds <= promo.get("ate", ds) else None  # `ate`: última chegada que leva o desconto
        if promo and dias <= promo["dias"]:
            f = min(f, promo["fator"])
        entra = bool(promo) and dias == promo["dias"]  # no dia em que ele entra, o enviado sobe para o hóspede ver o mesmo preço
        novo = pub / f
        reabriu = ritmo and atual * f > ritmo["preco"][q] * ritmo["teto"] * 1.05  # estava esgotada, com preço de proteção
        if ritmo and not sem_limite and livres[q] and not entra and not reabriu and abs(novo / atual - 1) > ritmo["passo"]:
            novo = atual * (1 + math.copysign(ritmo["passo"], novo - atual)); obs.append(f"passo de {round(ritmo['passo'] * 100)}%")
        if not sem_limite and not entra and novo > atual * (1 + sub):
            novo = atual * (1 + sub); obs.append(f"limite de +{round(sub * 100)}%")
        if perto and not sem_limite and not reabriu and novo < atual * (1 - par["descida_max_perto"]):
            novo = atual * (1 - par["descida_max_perto"]); obs.append(f"limite de -{round(par['descida_max_perto'] * 100)}%")
        if longe and not sem_limite and not ritmo:  # até a base da lista vai na hora; dela em diante, um passo por revisão
            chao = quantil(v, par["base"]["percentil"] / 100) * min(1.0, par["base"]["nivel"][q]) / fator(par, q, ds)
            lim = max(min(novo, chao), atual * (1 + par["passo_distante"])) if novo > atual else atual * (1 - par["passo_distante"])
            if (novo > lim) == (novo > atual):
                novo = lim; obs.append(f"passo de {round(par['passo_distante'] * 100)}%")
        if (tab or escala or ritmo) and (mover is None or q in (sem_venda or ())) and dias <= par["base"]["ultima_hora_dias"] and novo > atual and not entra:
            novo = atual; obs.append("última hora: segura, não sobe")  # sobe só quem vendeu (rotina leve); evita o vaivém dos 40%
        vesp, regra, segura = vespera_da_noite(par, d, q, dias), None, False
        if vesp and livres[q]:  # direto ao degrau: sem o passo de 10% nem o limite de descida
            dec, conta = (decisoes or {}).get(ds), conta_vespera(vesp, inv, ds)
            # sem decisão guardada, só a rotina completa da véspera decide; fora dela, só a suíte que reabriu muda
            segura = not (dec or conta) or (q not in dec["esgotadas"] if dec else not reabriu and not (dias == vesp["dias"] and mover is None))
            x, motivo = alvo_vespera(vesp, q, (dec or conta or {}).get("vendidas", 0), segura, atual, f, bool(reabriu))
            if x is not None:
                novo, obs, regra = x, [motivo if dec or conta else "inventário incompleto, não muda"], vesp["ordem_id"]
        if distante and novo < atual:  # feriado e alta saem do alto e só baixam perto da data (dono, 04/11 e 08/12)
            novo = atual; obs.append("feriado ou alta, longe da data não desce")
        if not livres[q]:  # esgotada: só sobe, para não reabrir com o preço velho se uma reserva cair
            if novo <= atual:
                continue
            obs.append("esgotada, proteção")
        out[q] = {"de": atual, "para": novo, "pct": anda if escala else anda * 100, "escala": escala and anda, "ritmo": ritmo and (round(anda * 100), round(ritmo["preco"][q])), "fator": f,
                  "base": quantil(v, par["base"]["percentil"] / 100) if v else 0, "med": quantil(v, 0.5) if v else 0,
                  "n": len(v), "obs": obs, "livres": livres[q], "tabela": round(tabela["preco"][q]) if tab else None,
                  "vespera": regra, "segura": segura, "reabre": bool(vesp and livres[q] and not segura), "peso": f if vesp else 1.0}  # na véspera a ordem entre as suítes vale na tela (o desconto da Moinhos em 03/01)
    if mover is not None:
        for q in set(out) - mover:
            out[q].update(para=out[q]["de"], obs=["sem movimento"])
        acima = None
        for q in reversed(RECANTO):  # quem vendeu sobe só até a suíte de cima, que não vendeu
            if q in out:
                pa = premio_afrodite(d, tipo, dias) if acima == "Afrodite" else 1.0
                teto = acima and out[acima]["para"] * out[acima]["peso"] / pa / out[q]["peso"]
                if acima and q in mover and not out[q]["segura"] and out[q]["para"] > teto + 0.01:
                    out[q]["para"] = teto
                    out[q]["obs"].append("até a suíte de cima")
                acima = q
    # ordem do Recanto (dono, 21 e 22/10): Moinhos <= Panorâmica II <= Panorâmica I < Afrodite, entre as livres
    ant = 0.0
    for q in RECANTO:
        if q in out:
            if mover is not None and q not in mover:
                ant = out[q]["para"] * out[q]["peso"]; continue
            m = ant * (premio_afrodite(d, tipo, dias) if q == "Afrodite" else 1.0) / out[q]["peso"]
            m = min(m, out[q]["de"]) if out[q]["vespera"] else m  # na véspera ninguém sobe, nem pela ordem
            if out[q]["para"] < m:
                out[q]["para"] = m; out[q]["obs"].append("ordem do Recanto")
            ant = out[q]["para"] * out[q]["peso"] if livres[q] else ant  # a esgotada (preço de proteção) não empurra a que está à venda
    ks = [out[q]["para"] for q in ("VK7", "VK2") if q in out]
    if "Balcony" in out and ks and out["Balcony"]["para"] > 0.9 * min(ks):
        out["Balcony"]["para"] = 0.9 * min(ks); out["Balcony"]["obs"].append("Regra G")
    return out


def pct_base(cfg: dict, q: str, v: float) -> tuple[int, float]:
    b = next(x["base"] for x in cfg["quartos"] if x["curto"] == q)
    k = math.ceil(round((v / b - 1) * 100, 4))
    return k, b * (1 + k / 100)


def piso_da_noite(cfg: dict, par: dict, q: str, d: date, oid: str, dias: int = 0) -> tuple[float, str, str]:
    """(piso enviado, ordem a citar, nome do piso). Os limites do dono valem acima da lista: mínimo do anúncio, R$ 500 na
    semana e R$ 850 no fim de semana na vitrine (este só fora do plano de 09/11, que vai até 28/02/2027), R$ 800 líquidos no
    feriado (ou o valor que o dono deu ao Natal, só com a ordem dele) e, depois de 60 dias, os R$ 1.600 da Afrodite no fim de
    semana (dono, 27/10)."""
    ds, quarto = d.isoformat(), cfg["por_curto"][q]
    for e in cfg["limites_seguranca"].get("excecoes_feriado_dono") or []:
        if q in e["quartos"] and e["de"] <= ds <= e["ate"] and e["ordem_id"] == oid:
            f = quarto["fator_vitrine" if quarto.get("piso_feriado_base") == "vitrine" else "fator_real"]
            return float(e["limite_real"]) / f, oid, "limite do Natal"
    duro, origem = piso_duro_do_plano(cfg, q, d)
    for x in par.get("abaixo_do_minimo") or []:
        if x["quarto"] == q and x["de"] <= ds <= x["ate"] and ds not in (x.get("fora") or []) and tipo_noite(cfg, d) == x["tipo"]:
            return max(duro, float(x["piso"])), x["ordem_id"], "preço de entrada do dono"
    pisos = [(duro, origem), (float(quarto["min"]), "mínimo do anúncio")]
    t, par_g, lim = tipo_noite(cfg, d), cfg["parametros"], cfg["limites_seguranca"]
    if quarto.get("banheira") and t != "feriado":
        fds = t == "fds"
        if fds:
            pisos.append((float(lim["padrao_qualidade_diaria"]), "padrão de qualidade"))
        if not fds or not PD.ativo(ds, None, q):
            pisos.append((float(lim["piso_vitrine_fds_suites" if fds else "piso_vitrine_semana_suites"])
                          / float(par_g["fator_vitrine_fds" if fds else "fator_vitrine_semana"][quarto["pousada"]]),
                          "R$ 850 no fim de semana" if fds else "R$ 500 na semana"))
    if q == "Afrodite" and dias > 60 and d.weekday() in (4, 5):
        pisos.append((float(par_g["afrodite_fds_publico"][0]) / float(par_g["fator_publico"]["Recanto"]), "Afrodite no fim de semana"))
    v, nome = max(pisos, key=lambda x: x[0])
    return v, oid, nome


def plano(cfg: dict, lista: dict, precos: dict, inv: dict, hoje: date, de: date, ate: date,
          so: dict | None = None, sem_limite: bool = False, so_subir: bool = False, saz: dict | None = None,
          fundo: set[int] | None = None, gravado: dict | None = None, cancelou: dict | None = None,
          decisoes: dict | None = None, hoje_so_vespera: bool = False, reavalia: bool = False) -> tuple[list, list]:
    """Com `saz`, a noite a mais de 30 dias usa a régua sazonal, a não ser que a suíte tenha sido medida nela. `fundo`: os
    horizontes em revisão funda; fora dela, a noite a mais de 60 dias só muda com venda. `gravado`: {noite: {quarto: R$}} da
    última gravação; a noite que o PriceLabs subiu sozinho dentro da folga não é regravada. `cancelou`: {quarto: noites} em
    que só houve cancelamento na rotina leve; ali o preço pode descer, nunca subir (24/12, Mansão 21-22/05/2027).
    `decisoes`: contas da véspera já registradas. `hoje_so_vespera`: da noite de hoje, só a suíte com preço de véspera.
    `reavalia`: na rotina leve, refaz também as suítes de `reavalia_da_noite`; sem venda nelas, sobem só até o alvo e fora da
    última hora, e descem só quando a casa perdeu reserva na noite."""
    par = cfg["parametros"]["lista_dono"]
    itens, quadro = [], []
    for d in noites(max(de, hoje), ate):
        ds = d.isoformat()
        mover = {q for q, v in so.items() if ds in v} if so is not None else None
        sem_venda = reavalia_da_noite(par, d, (d - hoje).days) - mover if reavalia and mover is not None else set()
        mover = mover | sem_venda if mover is not None else None
        if mover is not None and not mover:
            continue
        dias = (d - hoje).days
        if fundo is not None and mover is None and dias > par.get("passo_depois_de", 9999) and horizonte(par, dias)["ate"] not in fundo:
            continue
        r = regua(precos, lista, cfg, d)
        if saz and dias > 30 and (not r or "hidro" not in r["medido"] or len(r["hidro"]) < par.get("leitura_min_hoteis", 15)):
            r = regua_sazonal(saz, cfg, d)
        if not r and any(ritmo_da_noite(par, d, q) for q in UNIDADES):  # o ritmo não usa a lista: segue sem a leitura dela
            r = {"hidro": {}, "sem_hidro": {}, "medido": {}}
        if not r:
            quadro.append((ds, None, "sem leitura da lista")); continue
        man = {q for m in par.get("mantidas") or [] if m["de"] <= ds <= m["ate"] for q in m.get("quartos") or UNIDADES}
        for h in par.get("horizonte_por_data") or []:  # noite que segue outro horizonte por ordem do dono
            if h["de"] <= ds <= h["ate"]:
                dias = min(dias, h["dias"])
        alv = alvo_do_dia(par, cfg, r, inv, d, d - timedelta(days=dias), mover, sem_limite, decisoes, sem_venda)
        if d == hoje and hoje_so_vespera:
            alv = {q: a for q, a in alv.items() if a["vespera"]}
            if not alv:
                continue
        for q in man & set(alv):
            alv[q].update(para=alv[q]["de"], obs=["mantida"])
        padrao = next((x["ordem_id"] for x in par.get("ordem_por_data") or [] if x["de"] <= ds <= x["ate"]), par["ordem_id"])
        ant = 0.0
        for q, a in alv.items():
            caiu = any(ds in (cancelou or {}).get(x, ()) for x in (RECANTO if q in sem_venda else (q,)))
            oid = a["vespera"] or (ritmo_da_noite(par, d, q) or escala_da_noite(par, d) or tabela_da_noite(par, d, tipo_noite(cfg, d)) or {}).get("ordem_id", padrao)
            if mover is not None and q not in mover and a["para"] == a["de"]:  # rotina leve: quem não vendeu não muda
                continue
            pa = (premio_afrodite(d, tipo_noite(cfg, d), dias) if q == "Afrodite" else 1.0) / a["peso"]
            sobe_ant = q in RECANTO and a["livres"] > 0
            if q in man:
                ant = a["para"] * a["peso"] if sobe_ant else ant
                continue
            if mover is not None and a["para"] == a["de"]:
                continue
            piso, ordem, nome = (piso_duro_do_plano(cfg, q, d)[0], oid, "limite de segurança") if a["vespera"] else piso_da_noite(cfg, par, q, d, oid, dias)
            if a["para"] < piso:
                a["para"] = piso; a["obs"].append(nome)
            if q in RECANTO:  # o piso e o arredondamento não invertem Moinhos <= Panorâmica II <= Panorâmica I < Afrodite
                a["para"] = max(a["para"], min(ant * pa, a["de"]) if a["vespera"] else ant * pa)
            if a["para"] >= cfg["por_curto"][q]["min"] and ordem != oid:
                ordem = oid
            k, v = pct_base(cfg, q, a["para"])
            if d == hoje and v > a["de"]:  # a noite de hoje nunca sobe
                a["obs"].append("hoje não sobe"); a["para"] = a["de"]; continue
            if v > a["de"] and caiu:
                a["obs"].append("cancelamento não sobe preço"); a["para"] = a["de"]; continue
            if a["ritmo"] and mover is not None and not a["reabre"] and v < a["de"] and not caiu:
                a["obs"].append("venda não baixa preço"); a["para"] = a["de"]; continue
            if so_subir and v < a["de"]:
                a["obs"].append("já no patamar"); a["para"] = a["de"]; continue
            # depois de 120 dias o PriceLabs pode subir até +20% sozinho (dono, 14/10: "flutuação de preço natural")
            folga = par.get("teto_distante", 0) if dias > 120 else 0
            g = ((gravado or {}).get(ds) or {}).get(q)
            solto = folga if g and abs(v / g - 1) < 0.005 else 0
            fora_da_ordem = q in RECANTO and not a["vespera"] and a["de"] < ant * pa * 0.995
            if 1 - par["tolerancia"] < a["de"] / v < (1 + solto) * (1 + par["tolerancia"]) and not fora_da_ordem:
                a["obs"].append("igual"); a["para"] = a["de"]
                ant = a["de"] * a["peso"] if sobe_ant else ant
                continue
            a["para"], a["teto"] = v, v * (1 + folga)
            ant = v * a["peso"] if sobe_ant else ant
            f = a["fator"]
            itens.append({"tipo": "data", "quarto": q, "data": ds, "min_price": round(v, 2), "max_price": round(v * (1 + folga), 2),
                          "preco_antes": a["de"], "excecao": "dono", "ordem_id": ordem,
                          "motivo": (f"Véspera do Recanto (dono, 02/01)" if a["vespera"] else
                                     f"Ritmo (teste do dono, 31/12): vendido {a['ritmo'][0]}% do que a nossa curva pede; preço normal R$ {a['ritmo'][1]}" if a["ritmo"] else
                                     f"Escala do dono (30/12): nível de {a['escala']}% da lista (50% R$ {round(a['med'])}, {a['n']} hotéis)" if a["escala"] else
                                     f"Tabela da meta (dono, 28/12): média R$ {a['tabela']}; vendido {round(a['pct'])}% da lotação esperada; "
                                     f"lista R$ {round(a['base'])} a {round(a['med'])}" if a["tabela"] else
                                     f"Base da lista do dono: R$ {round(a['base'])} (10% mais baratos de {a['n']} hotéis; mediana R$ {round(a['med'])}); "
                                     f"{horizonte(par, dias)['nome']}, andou {round(a['pct'])}%")
                                  + f"{' (quarto sem banheira)' if q == 'Balcony' else ' (suíte com banheira)'}; público ~R$ {round(v * f)}; "
                                    f"antes R$ {round(a['de'])}{'; ' + ', '.join(a['obs']) if a['obs'] else ''}"})
        for x in itens[::-1]:  # a folga não deixa a suíte de baixo passar da de cima, nem a Mansão dos 90% da King Spa
            if x["data"] != ds:
                break
            q, k = x["quarto"], [alv[c]["para"] for c in ("VK7", "VK2") if c in alv]
            cima = next((alv[c]["para"] for c in RECANTO[RECANTO.index(q) + 1:] if c in alv), None) if q in RECANTO else \
                0.9 * min(k) if q == "Balcony" and k else None
            if cima:
                x["max_price"] = round(max(x["min_price"], min(x["max_price"], cima)), 2)
        quadro.append((ds, alv, ""))
    return itens, quadro


def ancora(cfg: dict, lista: dict, precos: dict, atual: dict, de: date, ate: date) -> dict:
    """Âncora do motor de pace com os percentis da lista (suíte com hidro) nas noites lidas, e a mediana delas em
    `por_tipo` do mês, para as noites do mesmo tipo e mês ainda sem leitura."""
    em, grupos = precos["lido_em"][:10], {}
    for d in noites(de, ate):
        r = regua(precos, lista, cfg, d)
        v = sorted((r or {}).get("hidro", {}).values())
        if len(v) < 6:
            continue
        t = tipo_noite(cfg, d)
        p = {f"p{k}": round(quantil(v, k / 100)) for k in (25, 50, 75, 90)}
        atual["noites"][d.isoformat()] = {**p, "max": round(v[-1]), "n": len(v), "n_comparaveis": len(v), "p50_medido": True,
                                          "tipo": t, "fonte": "lista do dono (dono-2026-12-23-lista-concorrentes)",
                                          "busca_em": em, "comparaveis": True, "lista_dono": True}
        grupos.setdefault((t, d.isoformat()[:7]), []).append({**p, "max": round(v[-1])})
    for (t, mes), g in grupos.items():
        if t == "feriado":  # cada feriado tem o seu preço: 01-02/01 não serve de régua para 22-24/01
            continue
        med = {k: round(sorted(x[k] for x in g)[len(g) // 2]) for k in g[0]}
        atual["por_tipo"].setdefault(t, {})[mes] = {**med, "n_noites": len(g), "busca_em": em, "comparaveis": True}
    atual["atualizado_em"] = em
    return atual


def registrar(gravado: dict, itens: list[dict], em: str, vespera: dict | None = None, lido_em: str | None = None) -> dict:
    """Junta à última gravação os preços que foram ao PriceLabs (só depois da resposta conferida) e a decisão da véspera (a
    primeira vale). `lido_em`: hora do inventário do plano; a rotina leve olha o movimento a partir dela, não da gravação."""
    v = {**(vespera or {}), **(gravado.get("vespera") or {})}
    gravado["vespera"] = {d: x for d, x in sorted(v.items()) if d >= em[:10]}
    if lido_em:
        gravado["lido_em"] = lido_em
    for i in itens:
        gravado.setdefault("precos", {}).setdefault(i["data"], {})[i["quarto"]] = round(float(i["min_price"]), 2)
    gravado["precos"] = dict(sorted((gravado.get("precos") or {}).items()))
    gravado["gravado_em"] = em
    return gravado


def ler_faixas(itens: list[str]) -> dict:
    """["VK7=2026-12-24..2026-12-26", "Q7=2026-12-24"] -> {quarto: {noites}} (o formato do rotina.faixas_de_noites)."""
    out: dict = {}
    for x in itens:
        q, f = x.split("=")
        a, _, b = f.partition("..")
        out.setdefault(q, set()).update(d.isoformat() for d in noites(date.fromisoformat(a), date.fromisoformat(b or a)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = ap.add_subparsers(dest="cmd", required=True)
    for c in ("regua", "ancora"):
        x = s.add_parser(c); x.add_argument("--de", required=True); x.add_argument("--ate", required=True)
    x = s.add_parser("plano")
    for c in ("--hoje", "--de", "--ate", "--inventario", "--saida"):
        x.add_argument(c, required=True)
    x.add_argument("--noites", nargs="+")
    x.add_argument("--fundo", default="auto", help="auto (pela data), nenhum ou lista: 120,360,720")
    x.add_argument("--cancelou", nargs="+", help="noites só com cancelamento (formato do --noites): o preço delas não sobe")
    x.add_argument("--hoje-so-vespera", action="store_true", help="da noite de hoje, só a suíte com preço de véspera (Recanto, janeiro de 2027)")
    x.add_argument("--reavalia", action="store_true", help="rotina leve: refaz também as suítes de `reavalia_leve`, mesmo sem --noites")
    x.add_argument("--so-subir", action="store_true", help="não baixa a suíte que já está no patamar da lista ou acima")
    x.add_argument("--sem-limite", action="store_true", help="reajuste único pedido pelo dono: vai direto ao alvo, sem o limite por rodada")
    x = s.add_parser("registrar"); x.add_argument("--plano", required=True)
    x.add_argument("--parcial", action="store_true", help="plano à parte da rotina: não muda a hora a partir da qual a rotina leve olha as vendas")
    x.add_argument("--em", default=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    a = ap.parse_args()
    if a.cmd == "registrar":
        g = json.loads(ARQ_GRAVADO.read_text()) if ARQ_GRAVADO.exists() else {}
        p = json.loads(Path(a.plano).read_text())
        ARQ_GRAVADO.write_text(json.dumps(registrar(g, p["itens"], a.em, p.get("vespera"), None if a.parcial else p.get("lido_em")), ensure_ascii=False, indent=1))
        print(f"{len(p['itens'])} preços registrados em {a.em}" + "".join(f"; véspera {d}: {x['vendidas']} vendidas" for d, x in (p.get("vespera") or {}).items()))
        return
    cfg, lista, precos = carregar_quartos(), json.loads(ARQ_LISTA.read_text()), json.loads(ARQ_PRECOS.read_text())
    if a.cmd == "plano":
        inv = json.loads(Path(a.inventario).read_text())
        saz = json.loads(ARQ_SAZONAL.read_text()) if ARQ_SAZONAL.exists() else None
        grav = json.loads(ARQ_GRAVADO.read_text()) if ARQ_GRAVADO.exists() else {}
        itens, quadro = plano(cfg, lista, precos, inv, *(date.fromisoformat(z) for z in (a.hoje, a.de, a.ate)),
                              ler_faixas(a.noites) if a.noites else {} if a.reavalia else None, a.sem_limite, a.so_subir, saz,
                              fundo_do_dia(date.fromisoformat(a.hoje)) if a.fundo == "auto" else set() if a.fundo == "nenhum" else
                              {int(z) for z in a.fundo.split(",")},
                              grav.get("precos"), ler_faixas(a.cancelou) if a.cancelou else None, grav.get("vespera"), a.hoje_so_vespera, a.reavalia)
        par = cfg["parametros"]["lista_dono"]
        vesp = {} if a.noites or a.reavalia else decisoes_vespera(par, inv, *(date.fromisoformat(z) for z in (a.hoje, a.de, a.ate)), grav.get("vespera"))
        Path(a.saida).write_text(json.dumps({"hoje": a.hoje, "itens": itens, "vespera": vesp, "lido_em": inv.get("_lido_em")}, ensure_ascii=False, indent=1))
        for ds, x in vesp.items():
            print(f"Véspera do Recanto {ds[8:]}/{ds[5:7]}: {x['vendidas']} de {sum(UNIDADES[q] for q in RECANTO)} vendidas. Decisão do dia: depois de gravar, rode `registrar --plano` mesmo sem item dessa noite.")
        for ds, alv, obs in quadro:
            print(ds[5:], "seg ter qua qui sex sab dom".split()[date.fromisoformat(ds).weekday()], obs, " | ".join(
                f"{q} {round(v['de'] * fator_preco(par, q, date.fromisoformat(ds)))}→{round(v['para'] * fator_preco(par, q, date.fromisoformat(ds)))} {round(v['pct'])}%" for q, v in (alv or {}).items()))
        print(len(itens), "itens")
        return
    if a.cmd == "ancora":
        novo = ancora(cfg, lista, precos, json.loads(ARQ_ANCORA.read_text()), date.fromisoformat(a.de), date.fromisoformat(a.ate))
        ARQ_ANCORA.write_text(json.dumps(novo, ensure_ascii=False, indent=1))
        print("âncora atualizada pela lista do dono"); return
    for d in noites(date.fromisoformat(a.de), date.fromisoformat(a.ate)):
        r = regua(precos, lista, cfg, d)
        if not r:
            print(d, "sem leitura"); continue
        h, z = list(r["hidro"].values()), list(r["sem_hidro"].values())
        f = lambda v: " ".join(f"{quantil(v, p):6.0f}" for p in (.10, .15, .25, .35, .50, .75)) if v else "-"
        print(d.isoformat()[5:], "seg ter qua qui sex sab dom".split()[d.weekday()], tipo_noite(cfg, d).ljust(7), "medido  " if "hidro" in r["medido"] else "estimado", "hidro", str(len(h)).rjust(2), f(h), "| sem", str(len(z)).rjust(2), f(z))


if __name__ == "__main__":
    main()
