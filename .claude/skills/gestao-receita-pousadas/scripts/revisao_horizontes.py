"""Revisão diária por horizonte (dono, 18/12/2026; ordem dono-2026-12-18-revisao-horizontes; regras.md seção 4h).

Pedido do dono: "Vamos fazer sempre uma revisão dos nossos valores de acordo com o planejado . Devemos fazer isso
diariamente [...] 7 dias (Urgente) 15 Dias (Atenção) 30 dias (Observação) 60 dias (Analisar e Estudar) 120 dias
(Acompanhar o Mercado de forma mediana) 360 dias (Precificar de acordo com nossa realidade atual) 720 dias (Valores de
Base de Mercado para a Categoria)". Respostas: "Todos os horizontes", "Leve diária, funda periódica", "Painel online".

Uso:
  python3 revisao_horizontes.py --hoje AAAA-MM-DD Q7=<calendário> Double=<calendário> ... \\
      [--inventario inv.json] [--fundo auto|nenhum|120,360,720] [--saida-json painel.json] [--md dia.md] \\
      [--plano plano_alinhamento.json]

Calendário: recálculo do PriceLabs (data.pricing_array) ou get_listing_prices (data[0].data) — os dois servem.
Inventário: beds24.py inventario --json (numAvail por quarto e noite; vale sobre o calendário onde existir).

Mede cada horizonte por pousada (ocupação vendida contra a meta e a curva de antecedência, preço enviado contra o
plano de 24 meses e contra o mercado), dá o sinal e as recomendações, e monta o plano de alinhamento das noites de
61 a 720 dias no formato do validar_plano.py:
  - todo dia: noite fora da faixa do plano (abaixo do piso ou acima do teto) volta à faixa;
  - na revisão funda (segunda: 61-120; primeira segunda do mês: 121-360; primeira segunda de jan/abr/jul/out:
    361-720; ou --fundo explícito): um passo de até 10% em direção ao alvo do plano (61-120: alvo de mercado).
Ficam fora do alinhamento: D0-D60 (motor de pace), noites com ordem do dono por data, noites congeladas, feriados de
quartos.json, pacotes (Natal/Réveillon) e noites esgotadas. O preço base do anúncio só vira recomendação.
Sem dados de hóspedes.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import statistics as st
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ordens as ordmod  # noqa: E402
import pace  # noqa: E402
import plano_vigor  # noqa: E402
import sazonalidade  # noqa: E402
from comum import carregar_quartos, vendidas_total  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DADOS = os.path.join(RAIZ, "dados")
ORDEM_ID = "dono-2026-12-18-revisao-horizontes"

HORIZONTES = [
    ("7", 0, 7, "Urgente"),
    ("15", 8, 15, "Atenção"),
    ("30", 16, 30, "Observação"),
    ("60", 31, 60, "Analisar e estudar"),
    ("120", 61, 120, "Acompanhar o mercado pela mediana"),
    ("360", 121, 360, "Precificar pela nossa realidade atual"),
    ("720", 361, 720, "Valores de base de mercado da categoria"),
]
# Até 60 dias, janela cumulativa de D0 contra a curva própria (dono, 21/12: "Aplicar plano todo"; plano_vigor.py), no
# lugar das metas fixas de 70/50/35/15%. A curva mede a pousada inteira: aqui a Mansão também conta.
JANELAS = ("7", "15", "30", "60")
POUSADAS = {"Recanto": ["Q7", "Double", "Afrodite", "Q2"], "Villa": ["VK7", "Balcony", "VK2"]}
HIDRO = {"Q7", "Double", "Afrodite", "Q2", "VK7", "VK2"}
PASSO_MAX = 0.10
DESVIO_MIN = 0.02


# ---------------------------------------------------------------- leitura
def ler_json(caminho: str):
    t = open(caminho, encoding="utf-8").read()
    return json.loads(t[min(i for i in (t.find("{"), t.find("[")) if i >= 0):])


def ler_calendario(caminho: str) -> dict:
    """{data: dia} de um recálculo (data.pricing_array) ou de um get_listing_prices (data[0].data)."""
    j = ler_json(caminho)
    d = j.get("data", j) if isinstance(j, dict) else j
    if isinstance(d, dict) and "pricing_array" in d:
        arr = d["pricing_array"]
    elif isinstance(d, list) and d and isinstance(d[0], dict) and "data" in d[0]:
        arr = d[0]["data"]
    elif isinstance(d, list):
        arr = d
    else:
        arr = []
    return {r["date"][:10]: r for r in arr if r.get("date")}


def preco(r: dict) -> float | None:
    for k in ("user_price", "price"):
        v = r.get(k)
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if v > 0:
            return v
    return None


# ---------------------------------------------------------------- tipo da noite e faixa do plano
def indexar_faixas(plano: dict) -> dict:
    idx = {}
    for f in plano.get("faixas", []):
        idx.setdefault((f["mes"], f["tipo"], f["quarto"]), f)
    return idx


def feriado(cfg: dict, s: str) -> dict | None:
    for f in cfg.get("feriados", []):
        if f.get("inicio") <= s <= f.get("fim"):
            return f
    return None


def noites_pacote(plano: dict) -> set:
    out = set()
    for ev in plano.get("eventos", []):
        if ev.get("tipo") == "pac":
            out.update(ev.get("noites") or [])
    return out


def tipo_noite(cfg: dict, saz: dict, pacotes: set, d: dt.date) -> str:
    """sem, fds, fds_pico, fer ou pac (os tipos das faixas do plano de 24 meses)."""
    s = d.isoformat()
    if s in pacotes:
        return "pac"
    if feriado(cfg, s):
        return "fer"
    if d.weekday() in (4, 5):
        per = sazonalidade.periodo(saz, d) if saz else None
        return "fds_pico" if per and per.get("nivel") == "muito alta" else "fds"
    return "sem"


def faixa_da_noite(idx: dict, mes: str, tipo: str, quarto: str) -> dict | None:
    f = idx.get((mes, tipo, quarto))
    if f is None and tipo == "fds_pico":
        f = idx.get((mes, "fds", quarto))
    if f is None and tipo in ("fer", "pac"):
        f = next((v for (m, t, q), v in idx.items() if m == mes and t == tipo and q == quarto), None)
    return f


def tipo_curva(tipo: str) -> str:
    return {"sem": "semana", "fds": "fds", "fds_pico": "fds"}.get(tipo, "feriado")


# ---------------------------------------------------------------- noites
def preco_da_ordem(ordem: list[dict], quarto: str, s: str) -> float | None:
    """Preço enviado que a ordem do dono mais nova fixou para o quarto na noite: é o alvo em vigor da noite."""
    for o in sorted(ordem, key=lambda o: o.get("criada_em") or o.get("data") or "", reverse=True):
        v = ((o.get("precos_enviados") or {}).get(s) or {}).get(quarto)
        if v is not None:
            return float(v[1] if isinstance(v, list) else v)
    return None


def montar_noites(cfg, saz, plano, ancora, ordens, cals, inv, hoje, ate):
    idx = indexar_faixas(plano)
    pac = noites_pacote(plano)
    unid = {q["curto"]: int(q.get("unidades") or 1) for q in cfg["quartos"]}
    pousada_de = {q: p for p, qs in POUSADAS.items() for q in qs}
    out = []
    for q, cal in cals.items():
        for s, r in sorted(cal.items()):
            d = dt.date.fromisoformat(s)
            lead = (d - hoje).days
            if lead < 0 or lead > ate:
                continue
            u = unid.get(q, 1)
            v, t = vendidas_total(r, u)
            t = t or u
            inv_q = (inv or {}).get(q) or {}
            if isinstance(inv_q, dict) and isinstance(inv_q.get(s), dict) and inv_q[s].get("numAvail") is not None:
                v = max(0, u - int(inv_q[s]["numAvail"]))
                t = u
            tp = tipo_noite(cfg, saz, pac, d)
            fx = faixa_da_noite(idx, s[:7], tp, q)
            anc = (ancora.get("noites") or {}).get(s) or {}
            ordem = ordmod.ordens_por_data(ordens, q, d)
            aprovado = preco_da_ordem(ordem, q, s)
            if fx and aprovado:
                fx = dict(fx, alvo=aprovado, piso=min(fx.get("piso") or aprovado, aprovado),
                          teto=max(fx.get("teto") or aprovado, aprovado))
            out.append({
                "quarto": q, "pousada": pousada_de.get(q), "data": s, "d": lead, "tipo": tp,
                "vendidas": v, "unidades": t, "preco": preco(r),
                "piso_plano": fx.get("piso") if fx else None, "alvo_plano": fx.get("alvo") if fx else None,
                "alvo_mercado": fx.get("alvo_mercado_enviado") if fx else None, "teto_plano": fx.get("teto") if fx else None,
                "p50_publico_plano": fx.get("p50_publico") if fx else None,
                "p25_mercado": anc.get("p25"), "p50_mercado": anc.get("p50"),
                "ordem": ordem[0]["id"] if ordem else None,
                "congelada": bool(ordmod.congelada(ordens, q, d)),
            })
    return out


def horizonte_de(lead: int) -> str | None:
    for h, a, b, _ in HORIZONTES:
        if a <= lead <= b:
            return h
    return None


# ---------------------------------------------------------------- medida por horizonte
def posicao_preco(n: dict) -> str | None:
    p, lo, hi = n["preco"], n["piso_plano"], n["teto_plano"]
    if p is None or lo is None or hi is None:
        return None
    if p < lo - 0.5:
        return "abaixo"
    if p > hi + 0.5:
        return "acima"
    return "faixa"


def esperado_da_janela(curva: dict, noites: list[dict]) -> float | None:
    """Ocupação que a curva própria espera hoje no conjunto de noites (peso = unidades); None além do alcance dela."""
    num = den = 0.0
    for n in noites:
        e = plano_vigor.esperado(curva, n["pousada"], dt.date.fromisoformat(n["data"]), n["d"], n["tipo"] in ("fer", "pac"))
        if e is None:
            return None
        num += e * n["unidades"]
        den += n["unidades"]
    return round(num / den, 3) if den else None


def medir(cfg: dict, noites: list[dict], curva: dict | None = None) -> dict:
    """{h: {pousada: medida}} — ocupação, curva, preço contra plano e mercado."""
    curva = curva or plano_vigor.carregar_curva()
    res = {}
    for h, a, b, rot in HORIZONTES:
        res[h] = {}
        for pz, qs in POUSADAS.items():
            seg = [n for n in noites if n["pousada"] == pz and a <= n["d"] <= b]
            cum = [n for n in noites if n["pousada"] == pz and 0 <= n["d"] <= b] if h in JANELAS else seg
            hid = cum if h in JANELAS else [n for n in cum if n["quarto"] in HIDRO]
            cap = sum(n["unidades"] for n in hid)
            vend = sum(n["vendidas"] for n in hid)
            status = defaultdict(int)
            for n in seg:
                if n["unidades"] and n["vendidas"] < n["unidades"]:
                    stt, _, _ = pace.status_da_noite(cfg, tipo_curva(n["tipo"]), n["d"], n["vendidas"], n["unidades"])
                    status[stt] += 1
                else:
                    status["esgotada"] += 1
            pos = defaultdict(int)
            desv_plano, desv_merc = [], []
            fp = pace.fator_publico(cfg, pz)
            for n in seg:
                if n["tipo"] in ("fer", "pac") or n["quarto"] not in REFERENCIA:
                    # feriados e pacotes têm regra e ordem próprias; Afrodite e Mansão seguem a relação com as outras
                    continue
                k = posicao_preco(n)
                if k:
                    pos[k] += 1
                if n["preco"] and n["alvo_plano"]:
                    desv_plano.append(n["preco"] / n["alvo_plano"] - 1)
                ref = n["p50_mercado"] or n["p50_publico_plano"]
                if n["preco"] and ref:
                    desv_merc.append(n["preco"] * fp / ref - 1)
            res[h][pz] = {
                "noites": len({n["data"] for n in seg}), "ocupacao": round(vend / cap, 3) if cap else None,
                "meta": esperado_da_janela(curva, cum) if h in JANELAS else None, "status": dict(status), "preco": dict(pos),
                "desvio_plano": round(st.median(desv_plano), 3) if desv_plano else None,
                "desvio_mercado": round(st.median(desv_merc), 3) if desv_merc else None,
            }
    return res


def sinal(h: str, m: dict) -> str:
    """🟢/🟡/🔴 de uma pousada num horizonte."""
    if m["noites"] == 0:
        return "⚪"
    s = "🟢"
    if m["meta"] is not None and m["ocupacao"] is not None:
        if m["ocupacao"] < 0.7 * m["meta"]:
            s = "🔴"
        elif m["ocupacao"] < plano_vigor.RITMO_OK * m["meta"]:
            s = "🟡"
    else:
        livres = sum(v for k, v in m["status"].items() if k != "esgotada") or 0
        atras = m["status"].get("atras", 0) + m["status"].get("muito_atras", 0)
        if livres and atras / livres > 0.5:
            s = "🔴"
        elif livres and atras / livres > 0.25:
            s = "🟡"
    fora = m["preco"].get("abaixo", 0) + m["preco"].get("acima", 0)
    tot = sum(m["preco"].values())
    if tot and fora / tot > 0.10 and s == "🟢":
        s = "🟡"
    return s


def pior(a: str, b: str) -> str:
    ordem = ["⚪", "🟢", "🟡", "🔴"]
    return max(a, b, key=ordem.index)


# ---------------------------------------------------------------- plano de alinhamento (61-720)
def fundo_devido(hoje: dt.date) -> set:
    """Horizontes com revisão funda hoje: segunda → 120; 1ª segunda do mês → 360; 1ª segunda de jan/abr/jul/out → 720."""
    out = set()
    if hoje.weekday() == 0:
        out.add("120")
        if hoje.day <= 7:
            out.add("360")
            if hoje.month in (1, 4, 7, 10):
                out.add("720")
    return out


def alvo_do_horizonte(h: str, n: dict) -> float | None:
    if h == "120":
        return n["alvo_mercado"] or n["alvo_plano"]
    return n["alvo_plano"]


def passo(atual: float, alvo: float, lo: float, hi: float, fundo: bool) -> float | None:
    """Novo preço: fora da faixa volta à faixa (todo dia); na revisão funda, até 10% em direção ao alvo."""
    if atual < lo - 0.5:
        novo = lo
    elif atual > hi + 0.5:
        novo = hi
    elif fundo and alvo:
        delta = max(-PASSO_MAX * atual, min(PASSO_MAX * atual, alvo - atual))
        novo = min(hi, max(lo, atual + delta))
    else:
        return None
    if abs(novo - atual) < DESVIO_MIN * atual:
        return None
    return novo


def para_percentual(novo: float, base: float, lo: float, hi: float) -> tuple[int, float]:
    """% inteiro da base (o PriceLabs grava percent_base inteiro), mantido dentro de [lo, hi]."""
    p = round((novo / base - 1) * 100)
    v = base * (1 + p / 100)
    if v < lo - 0.5:
        p = math.ceil((lo / base - 1) * 100)
    elif v > hi + 0.5:
        p = math.floor((hi / base - 1) * 100)
    return p, round(base * (1 + p / 100), 2)


# Suítes de referência seguem o plano; Afrodite e Mansão seguem a relação com as outras pelas regras (regras.md:
# Afrodite acima da Panorâmica I, ordem do Recanto; Mansão pela Regra G contra a King Spa livre mais barata), porque a
# faixa delas no plano foi calculada sobre o piso PLANEJADO das outras, não sobre o preço real.
REFERENCIA = ("Q7", "Q2", "Double", "VK7", "VK2")
AFRODITE_FATOR = {"sem": 1.20, "fds": 1.15, "fds_pico": 1.15}
REGRA_G_TETO, REGRA_G_PISO = 0.90, 0.855


def motivo_fora(n: dict) -> str | None:
    if n["tipo"] in ("fer", "pac"):
        return "feriado ou pacote (regra própria)"
    if n["ordem"]:
        return f"ordem do dono por data ({n['ordem']})"
    if n["congelada"]:
        return "noite congelada por mudança manual"
    if n["unidades"] and n["vendidas"] >= n["unidades"]:
        return "esgotada"
    if n["preco"] is None:
        return "sem preço"
    return None


def trava_regra_g(d: int) -> float:
    """Subida máxima da Mansão por rodada (decisão 15a, dono-2026-11-30-aplique-tudo): 10% até D30, 5% depois."""
    return 0.10 if d <= 30 else 0.05


def limites_vigentes(reg: dict | None, base: float) -> tuple[float | None, float | None]:
    """(piso, teto) em R$ da regra por data vigente (percent_base ou fixed); None quando não há."""
    if not reg:
        return None, None
    out = []
    for k in ("min_price", "max_price"):
        v, tp = reg.get(k), reg.get(f"{k}_type") or "percent_base"
        if v in (None, ""):
            out.append(None)
            continue
        v = float(v)
        out.append(v if tp == "fixed" else (base * (1 + v / 100) if tp == "percent_base" else None))
    return out[0], out[1]


def pct_piso(valor: float, base: float) -> tuple[int, float]:
    """% inteiro da base que fica no valor ou ACIMA (piso)."""
    p = math.ceil((valor / base - 1) * 100 - 1e-9)
    return p, round(base * (1 + p / 100), 2)


def pct_teto(valor: float, base: float) -> tuple[int, float]:
    """% inteiro da base que fica no valor ou ABAIXO (teto)."""
    p = math.floor((valor / base - 1) * 100 + 1e-9)
    return p, round(base * (1 + p / 100), 2)


def limites_novos(atual: float, lo: float, hi: float, alvo: float | None, fundo: bool,
                  piso_v: float | None, teto_v: float | None) -> tuple[float | None, float | None, str] | None:
    """Novos (piso, teto) para a noite, ou None se nada muda.

    A noite distante flutua (o PriceLabs dá o preço dentro dos limites): em vez de fixar preço, o alinhamento move
    os limites. Noite com preço fixo (piso = teto) anda o passo de até 10% como preço fixo.
    - todo dia: acima do teto do plano → teto = teto do plano; abaixo do piso → piso = piso do plano;
    - revisão funda: mais de 10% acima do alvo → teto puxa até 10% para baixo (nunca abaixo de alvo × 1,10);
      mais de 10% abaixo → piso puxa até 10% para cima (nunca acima de alvo × 0,90)."""
    fixo = piso_v is not None and teto_v is not None and abs(piso_v - teto_v) < 1
    if fixo:
        v = passo(atual, alvo, lo, hi, fundo)
        if v is None:
            return None
        return v, v, ("volta à faixa do plano" if (atual < lo - 0.5 or atual > hi + 0.5)
                      else "um passo de até 10% em direção ao alvo do plano")
    piso_n, teto_n = piso_v, teto_v
    passo_fundo = False
    if atual > hi + 0.5:
        teto_n, como = hi, f"teto na faixa do plano (R$ {hi:.0f})"
    elif atual < lo - 0.5:
        piso_n, como = lo, f"piso na faixa do plano (R$ {lo:.0f})"
    elif fundo and alvo and atual > alvo * (1 + PASSO_MAX) + 0.5:
        teto_n, como = max(alvo * (1 + PASSO_MAX), atual * (1 - PASSO_MAX)), f"teto puxa até 10% rumo ao alvo do plano (R$ {alvo:.0f})"
        passo_fundo = True
    elif fundo and alvo and atual < alvo * (1 - PASSO_MAX) - 0.5:
        piso_n, como = min(alvo * (1 - PASSO_MAX), atual * (1 + PASSO_MAX)), f"piso puxa até 10% rumo ao alvo do plano (R$ {alvo:.0f})"
        passo_fundo = True
    else:
        return None
    # o piso do plano já traz os pisos do dono (vitrine de semana e de fds, padrão de qualidade): nenhum limite abaixo
    piso_n = lo if piso_n is None else max(piso_n, lo)
    if teto_n is not None:
        teto_n = max(teto_n, lo)
        if teto_n < piso_n:
            piso_n = teto_n
    # passo da revisão funda que quase não mexe no preço (< 2%, como no passo da noite fixa) não grava: com o alvo
    # abaixo do piso do plano, o teto colava no piso e prendia a noite (21/12: 44 noites de março a R$ 1.087,56 fixos,
    # sem a subida do PriceLabs até D60)
    if passo_fundo and abs(efetivo(atual, piso_n, teto_n) - atual) < DESVIO_MIN * atual:
        return None
    return piso_n, teto_n, como


def efetivo(atual: float, piso: float | None, teto: float | None) -> float:
    v = atual
    if piso is not None:
        v = max(v, piso)
    if teto is not None:
        v = min(v, teto)
    return v


def plano_alinhamento(cfg: dict, noites: list[dict], hoje: dt.date, fundo: set,
                      regras: dict | None = None) -> tuple[list[dict], list[dict]]:
    base = {q["curto"]: float(q["base"]) for q in cfg["quartos"]}
    rot = dict((x[0], x[3]) for x in HORIZONTES)
    regras = regras or {}
    por_noite = defaultdict(dict)
    for n in noites:
        por_noite[n["data"]][n["quarto"]] = n
    itens, fora = [], []

    for s in sorted(por_noite):
        qs = por_noite[s]
        h = horizonte_de(next(iter(qs.values()))["d"])
        if h not in ("120", "360", "720"):
            continue
        livres = {}
        for q, n in qs.items():
            mf = motivo_fora(n)
            if mf:
                fora.append({"quarto": q, "data": s, "motivo": mf})
            else:
                livres[q] = n
        vig = {q: limites_vigentes((regras.get(q) or {}).get(s), base[q]) for q in qs}
        novo = {}  # quarto -> [piso, teto, como]
        # 1) suítes de referência: faixa e alvo do plano
        for q in REFERENCIA:
            n = livres.get(q)
            if not n or n["piso_plano"] is None:
                continue
            # noite que já vendeu segue a escada de vendas (dono 01/11): a revisão funda não mexe nela; só a correção
            # diária de fora da faixa
            r = limites_novos(n["preco"], float(n["piso_plano"]), float(n["teto_plano"]), alvo_do_horizonte(h, n),
                              h in fundo and n["vendidas"] == 0, *vig[q])
            if r:
                novo[q] = list(r)

        def ef(q):
            if q not in qs:
                return None
            if q in novo:
                return efetivo(qs[q]["preco"], novo[q][0], novo[q][1])
            return qs[q]["preco"]

        # 2) ordem do Recanto (Moinhos <= Panorâmica II <= Panorâmica I < Afrodite), só nas noites que mudam: a de baixo
        #    ganha teto na de cima; se a de baixo mudou e a de cima ficou abaixo do piso dela, a de cima ganha piso
        for baixo, cima in (("Q7", "Q2"), ("Q2", "Double")):
            if not (baixo in novo or cima in novo):
                continue
            pb, pc = ef(baixo), ef(cima)
            if pb is None or pc is None or pb <= pc + 0.5:
                continue
            if baixo in livres:
                pv, tv = novo.get(baixo, list(vig[baixo]) + [None])[:2]
                piso_b = min(pv if pv is not None else pc, pc)
                novo[baixo] = [piso_b, pc, f"ordem do Recanto (teto na {cima}, R$ {pc:.0f})"]
            elif cima in livres:
                pv, tv = novo.get(cima, list(vig[cima]) + [None])[:2]
                novo[cima] = [pb, max(tv, pb) if tv is not None else None, f"ordem do Recanto (piso na {baixo})"]
        if "Afrodite" in livres and "Double" in novo and ef("Double") >= ef("Afrodite") - 0.5:
            fat = AFRODITE_FATOR.get(qs["Afrodite"]["tipo"], 1.15)
            pv, tv = vig["Afrodite"]
            alvo_a = ef("Double") * fat
            novo["Afrodite"] = [alvo_a, max(tv, alvo_a) if tv is not None else None,
                                f"acima da Panorâmica I (× {fat:.2f}, ordem do Recanto)"]
        # 3) Mansão pela Regra G onde uma King Spa mudou: teto em 90% da King Spa livre mais barata; abaixo de 85,5%,
        #    o piso sobe com a trava por rodada
        if "Balcony" in livres and ("VK7" in novo or "VK2" in novo):
            # a King Spa vale pelo piso do item (como o validador a lê) ou, sem item, pelo preço de hoje
            ks = [(novo[q][0] if q in novo and novo[q][0] is not None else qs[q]["preco"])
                  for q in ("VK7", "VK2") if q in livres and qs[q]["preco"]]
            if ks:
                k = min(ks)
                b = qs["Balcony"]["preco"]
                pv, tv = vig["Balcony"]
                if b > REGRA_G_TETO * k + 0.5:
                    t_n = REGRA_G_TETO * k
                    novo["Balcony"] = [min(pv, t_n) if pv is not None else min(b, t_n), t_n,
                                       f"Regra G: teto em 90% da King Spa livre mais barata (R$ {k:.0f})"]
                elif b < REGRA_G_PISO * k - 0.5:
                    p_n = min(REGRA_G_PISO * k, b * (1 + trava_regra_g(qs["Balcony"]["d"])))
                    t_n = REGRA_G_TETO * k
                    trava = trava_regra_g(qs["Balcony"]["d"])
                    novo["Balcony"] = [p_n, t_n, f"Regra G: Balcony 10% abaixo da suíte com banheira livre mais barata "
                                                 f"(R$ {k:.0f}); trava da Regra G (decisão 15a, dono-2026-11-30-aplique-tudo): "
                                                 f"sobe no máximo {trava * 100:.0f}% por rodada a D{qs['Balcony']['d']}", True]
        # 4) itens em % inteiro da base (piso arredonda para cima, teto para baixo)
        for q, v_novo in novo.items():
            pn, tn, como = v_novo[:3]
            trava_g = len(v_novo) > 3 and v_novo[3]
            n = qs[q]
            if pn is not None and tn is not None and abs(pn - tn) < 1:
                pp, vp = pct_piso(pn, base[q])
                vt = vp
            else:
                pp, vp = pct_piso(pn, base[q]) if pn is not None else (None, None)
                vt = pct_teto(tn, base[q])[1] if tn is not None else None
                if vt is not None and vp is not None and vt < vp:
                    vt = vp
            pv, tv = vig[q]
            if (vp is None or (pv is not None and abs(vp - pv) < 0.5)) and \
                    (vt is None or (tv is not None and abs(vt - tv) < 0.5)):
                continue
            it = {
                "tipo": "data", "quarto": q, "data": s, "min_price": vp, "max_price": vt,
                "preco_antes": n["preco"], "excecao": "dono", "ordem_id": ORDEM_ID, "horizonte": h,
                "preco_estimado": round(efetivo(n["preco"], vp, vt), 2),
                "motivo": (f"Revisão por horizonte (dono 18/12), {h} dias — {rot[h]}: {como}; "
                           f"{n['vendidas']}/{n['unidades']} vendidas; antes R$ {n['preco']:.0f}"),
            }
            if trava_g:
                it["regra_g_trava"] = True
            itens.append(it)
    return itens, fora


# ---------------------------------------------------------------- recomendações
def fds_no_ritmo(noites: list[dict], curva: dict | None = None) -> set:
    """{(data, pousada)}: sextas e sábados comuns com a venda no ritmo da curva própria; não recebem corte (dono, 21/12)."""
    curva = curva or plano_vigor.carregar_curva()
    soma = defaultdict(lambda: [0, 0, 0])
    for n in noites:
        if n["tipo"] in ("fds", "fds_pico"):
            x = soma[(n["data"], n["pousada"])]
            x[0], x[1], x[2] = x[0] + n["vendidas"], x[1] + n["unidades"], n["d"]
    out = set()
    for (s, pz), (v, u, lead) in soma.items():
        e = plano_vigor.esperado(curva, pz, dt.date.fromisoformat(s), lead)
        if u and e is not None and v >= plano_vigor.RITMO_OK * e * u:
            out.add((s, pz))
    return out


def recomendacoes(cfg: dict, h: str, noites: list[dict], med: dict, itens: list[dict], saz: dict, hoje: dt.date) -> list[str]:
    a, b = next((x[1], x[2]) for x in HORIZONTES if x[0] == h)
    seg = [n for n in noites if a <= n["d"] <= b]
    rec = []
    if h == "7":
        prot = fds_no_ritmo(seg)
        if prot:
            rec.append("Fim de semana no ritmo da nossa curva, sem corte de última hora: "
                       + "; ".join(f"{pz} {s[8:10]}/{s[5:7]}" for s, pz in sorted(prot)))
        caras = [n for n in seg if n["vendidas"] < n["unidades"] and n["p50_mercado"] and n["preco"]
                 and (n["data"], n["pousada"]) not in prot and not n["ordem"]
                 and n["preco"] * pace.fator_publico(cfg, n["pousada"]) > 1.10 * n["p50_mercado"]]
        caras.sort(key=lambda n: -(n["preco"] * pace.fator_publico(cfg, n["pousada"]) / n["p50_mercado"]))
        for n in caras[:3]:
            rec.append(f"{plano_vigor.NOMES[n['quarto']]} {n['data'][8:10]}/{n['data'][5:7]}: {n['unidades'] - n['vendidas']} livre(s) a "
                       f"R$ {n['preco'] * pace.fator_publico(cfg, n['pousada']):.0f} na Booking, contra R$ {n['p50_mercado']:.0f} do "
                       "mercado com hidro: conferir a vitrine e usar o corte de última hora, dentro dos pisos")
    elif h in ("15", "30"):
        for pz in POUSADAS:
            m = med[h][pz]
            at = m["status"].get("atras", 0) + m["status"].get("muito_atras", 0)
            if at:
                rec.append(f"{pz}: {at} suítes-noite atrás do ritmo: o preço já está na tabela da meta ou na base da lista e não desce "
                           "sozinho; conferir a vitrine e as estadias das mais vazias")
    elif h == "60":
        vistos = set()
        for n in seg:
            if n["tipo"] in ("fer", "pac") and n["data"] not in vistos:
                f = feriado(cfg, n["data"])
                nome = (f or {}).get("nome") or "pacote"
                if nome not in vistos:
                    vistos.add(nome)
                    rec.append(f"estudar {nome} (a partir de {n['data'][8:10]}/{n['data'][5:7]}): mercado, estadia e pacote")
            vistos.add(n["data"])
        rec = rec[:3]
    else:
        hs = [i for i in itens if i["horizonte"] == h]
        if hs:
            sob = sum(1 for i in hs if i["preco_estimado"] > i["preco_antes"] + 0.5)
            rec.append(f"{len(hs)} noite(s) para alinhar ao plano ({sob} sobem, {len(hs) - sob} descem)")
        for pz in POUSADAS:
            m = med[h][pz]
            if m["desvio_plano"] is not None and abs(m["desvio_plano"]) > 0.10:
                lado = "acima" if m["desvio_plano"] > 0 else "abaixo"
                rec.append(f"{pz}: preço mediano {abs(m['desvio_plano']) * 100:.0f}% {lado} do alvo do plano")
        if h == "720":
            rec.append("o calendário do PriceLabs vai até ~18 meses; o resto do horizonte fica no plano de 24 meses")
    return rec[:3]


def recomendacao_base(med: dict) -> str | None:
    d = [med[h][pz]["desvio_plano"] for h in ("120", "360") for pz in POUSADAS if med[h][pz]["desvio_plano"] is not None]
    if d and abs(st.median(d)) > 0.15:
        return (f"Preço base do anúncio: o calendário de 61-360 dias está {abs(st.median(d)) * 100:.0f}% "
                f"{'acima' if st.median(d) > 0 else 'abaixo'} do plano; rever a base é decisão do dono (reescala todas as regras por data)")
    return None


# ---------------------------------------------------------------- saídas
def painel(cfg, hoje, noites, med, itens, fora, saz, fundo):
    horiz = []
    for h, a, b, rot in HORIZONTES:
        s = "⚪"
        for pz in POUSADAS:
            s = pior(s, sinal(h, med[h][pz]))
        horiz.append({"horizonte": h, "rotulo": rot, "de": a, "ate": b, "sinal": s,
                      "pousadas": med[h], "fundo_hoje": h in fundo,
                      "recomendacoes": recomendacoes(cfg, h, noites, med, itens, saz, hoje),
                      "alinhamento": sum(1 for i in itens if i["horizonte"] == h)})
    meses = defaultdict(lambda: {"preco": [], "alvo": [], "vend": 0, "cap": 0})
    for n in noites:
        m = meses[(n["data"][:7], n["pousada"])]
        if n["preco"]:
            m["preco"].append(n["preco"])
        if n["alvo_plano"]:
            m["alvo"].append(n["alvo_plano"])
        if n["quarto"] in HIDRO:
            m["vend"] += n["vendidas"]
            m["cap"] += n["unidades"]
    lin_meses = [{"mes": k[0], "pousada": k[1], "preco_medio": round(st.mean(v["preco"])) if v["preco"] else None,
                  "alvo_medio": round(st.mean(v["alvo"])) if v["alvo"] else None,
                  "ocupacao_vendida": round(v["vend"] / v["cap"], 3) if v["cap"] else None}
                 for k, v in sorted(meses.items())]
    det = [{k: n[k] for k in ("quarto", "pousada", "data", "d", "tipo", "vendidas", "unidades", "preco", "piso_plano",
                              "alvo_plano", "teto_plano", "p50_mercado")} for n in noites if n["d"] <= 120]
    return {"hoje": hoje.isoformat(), "ordem_id": ORDEM_ID, "horizontes": horiz, "meses": lin_meses, "noites": det,
            "acoes": [{k: i.get(k) for k in ("quarto", "data", "horizonte", "preco_antes", "min_price", "max_price",
                                          "preco_estimado", "motivo")} for i in itens],
            "base": recomendacao_base(med), "fora_do_alinhamento": len(fora)}


def arquivos_painel(p: dict, cfg: dict, pasta: str) -> list[str]:
    """Os 5 arquivos do painel online (dono, 18/12: "Painel online diário"), linhas planas, sem dados de hóspedes."""
    os.makedirs(pasta, exist_ok=True)
    hoje = p["hoje"]
    hz, rec = [], []
    for i, h in enumerate(p["horizontes"]):
        for pz in POUSADAS:
            m = h["pousadas"][pz]
            hz.append({"hoje": hoje, "ordem": i + 1, "horizonte": f"{h['horizonte']} dias", "faixa": f"D{h['de']}-D{h['ate']}",
                       "papel": h["rotulo"], "pousada": pz, "chave": f"{h['horizonte']}-{pz}", "sinal": sinal(h["horizonte"], m),
                       "sinal_horizonte": h["sinal"], "ocupacao": m["ocupacao"], "meta": m["meta"],
                       "atras": m["status"].get("atras", 0) + m["status"].get("muito_atras", 0),
                       "esgotadas": m["status"].get("esgotada", 0), "noites": m["noites"],
                       "abaixo_do_piso": m["preco"].get("abaixo", 0), "acima_do_teto": m["preco"].get("acima", 0),
                       "desvio_plano": m["desvio_plano"], "desvio_mercado": m["desvio_mercado"],
                       "alinhamento": h["alinhamento"], "revisao_funda": h["fundo_hoje"]})
        for j, r in enumerate(h["recomendacoes"]):
            rec.append({"hoje": hoje, "ordem": (i + 1) * 10 + j, "horizonte": f"{h['horizonte']} dias", "papel": h["rotulo"],
                        "recomendacao": r})
    if p.get("base"):
        rec.append({"hoje": hoje, "ordem": 999, "horizonte": "base", "papel": "Preço base do anúncio (decisão do dono)",
                    "recomendacao": p["base"]})
    fp = {pz: pace.fator_publico(cfg, pz) for pz in POUSADAS}
    noites = [dict(n, hoje=hoje, chave=f"{n['quarto']}|{n['data']}",
                   publico=round(n["preco"] * fp[n["pousada"]]) if n["preco"] else None) for n in p["noites"]]
    acoes = [dict(a, hoje=hoje, chave=f"{a['quarto']}|{a['data']}") for a in p["acoes"]]
    meses = [dict(m, hoje=hoje, chave=f"{m['mes']}|{m['pousada']}") for m in p["meses"]]
    saida = []
    for nome, linhas in (("horizontes", hz), ("recomendacoes", rec), ("meses", meses), ("noites", noites), ("acoes", acoes)):
        caminho = os.path.join(pasta, f"{nome}.json")
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in linhas) + "\n]\n")
        saida.append(caminho)
    return saida


def fmt_pct(x):
    return "—" if x is None else f"{x * 100:.0f}%"


def markdown(p: dict) -> str:
    L = [f"# Revisão por horizonte — {p['hoje']}", "",
         "| Horizonte | Papel | Sinal | Recanto: vendido (curva própria) | Villa: vendido (curva própria) | Preço × plano (Recanto / Villa) | Preço × mercado (Recanto / Villa) | Alinhamento |",
         "|---|---|---|---|---|---|---|---|"]
    for h in p["horizontes"]:
        r, v = h["pousadas"]["Recanto"], h["pousadas"]["Villa"]
        meta = lambda m: f"{fmt_pct(m['ocupacao'])} ({fmt_pct(m['meta'])})" if m["meta"] is not None else fmt_pct(m["ocupacao"])
        dp = lambda m: "—" if m["desvio_plano"] is None else f"{m['desvio_plano'] * 100:+.0f}%"
        dm = lambda m: "—" if m["desvio_mercado"] is None else f"{m['desvio_mercado'] * 100:+.0f}%"
        L.append(f"| {h['horizonte']} dias (D{h['de']}-D{h['ate']}) | {h['rotulo']} | {h['sinal']} | {meta(r)} | {meta(v)} | "
                 f"{dp(r)} / {dp(v)} | {dm(r)} / {dm(v)} | {h['alinhamento'] or '—'}{' (funda hoje)' if h['fundo_hoje'] else ''} |")
    L += ["", "Preço × plano: mediana do enviado contra o alvo do plano de 24 meses. Preço × mercado: público contra o p50 "
          "(âncora até onde ela vai; depois o p50 público do plano). Vendido: até 60 dias, janela cumulativa "
          "da pousada inteira contra a curva própria de vendas; depois, suítes com banheira.", "", "## Recomendações", ""]
    for h in p["horizontes"]:
        if h["recomendacoes"]:
            L.append(f"**{h['horizonte']} dias — {h['rotulo']}**")
            L += [f"- {r}" for r in h["recomendacoes"]]
            L.append("")
    if p.get("base"):
        L += [f"- {p['base']}", ""]
    L.append(f"Plano de alinhamento: {len(p['acoes'])} noite(s); fora do alinhamento: {p['fora_do_alinhamento']}.")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hoje", required=True)
    ap.add_argument("calendarios", nargs="+", help="Q7=<calendário> ...")
    ap.add_argument("--inventario")
    ap.add_argument("--regras", nargs="*", default=[], help="Q7=<get_listing_date_overrides> ... (limites vigentes)")
    ap.add_argument("--fundo", default="auto", help="auto (pela data), nenhum ou lista: 120,360,720")
    ap.add_argument("--ate", type=int, default=720)
    ap.add_argument("--saida-json")
    ap.add_argument("--md")
    ap.add_argument("--plano")
    ap.add_argument("--painel", help="pasta dos 5 arquivos do painel online")
    a = ap.parse_args(argv)
    hoje = dt.date.fromisoformat(a.hoje)
    cfg = carregar_quartos()
    saz = sazonalidade.carregar()
    plano = json.load(open(os.path.join(DADOS, "plano_24_meses.json"), encoding="utf-8"))
    anc_p = os.path.join(DADOS, "ancora_mercado.json")
    ancora = json.load(open(anc_p, encoding="utf-8")) if os.path.exists(anc_p) else {}
    ordens = ordmod.carregar_ordens()
    cals = {}
    for par in a.calendarios:
        k, v = par.split("=", 1)
        cals[k] = ler_calendario(v)
    inv = ler_json(a.inventario) if a.inventario else None
    if a.fundo == "auto":
        fundo = fundo_devido(hoje)
    elif a.fundo == "nenhum":
        fundo = set()
    else:
        fundo = {x.strip() for x in a.fundo.split(",") if x.strip()}
    noites = montar_noites(cfg, saz, plano, ancora, ordens, cals, inv, hoje, a.ate)
    med = medir(cfg, noites)
    regras = pace.ler_regras(a.regras) if a.regras else {}
    itens, fora = plano_alinhamento(cfg, noites, hoje, fundo, regras)
    p = painel(cfg, hoje, noites, med, itens, fora, saz, fundo)
    if a.saida_json:
        json.dump(p, open(a.saida_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    md = markdown(p)
    if a.md:
        os.makedirs(os.path.dirname(os.path.abspath(a.md)), exist_ok=True)
        open(a.md, "w", encoding="utf-8").write(md)
    if a.painel:
        arquivos_painel(p, cfg, a.painel)
    if a.plano:
        json.dump({"hoje": hoje.isoformat(), "itens": itens}, open(a.plano, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
