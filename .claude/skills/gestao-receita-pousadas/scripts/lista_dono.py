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
anos" e "tudo conforme o planejado". Os horizontes dele (18/12) dizem de onde a suíte sai (`parametros.lista_dono.horizontes`):
até 60 dias, da base; até 120, da mediana; até 360, da nossa realidade (um quarto do caminho entre a base e a mediana, o que
paga a meta do mês); até 720, da base da categoria com o crescimento do ano. Fora das noites lidas, a régua é a suíte de cada
hotel medida em março × o índice do mês ou do evento (dados/lista_dono_sazonal.json).

Uso:
  python3 lista_dono.py regua  --de AAAA-MM-DD --ate AAAA-MM-DD            # percentis por noite, com e sem hidro
  python3 lista_dono.py plano  --hoje AAAA-MM-DD --de ... --ate ... --inventario inv.json --saida plano.json
                               [--noites VK7=2026-12-24..2026-12-26 ...]   # rotina leve: só o quarto e a noite com venda ou cancelamento
  python3 lista_dono.py ancora --de ... --ate ...                          # leva a régua a dados/ancora_mercado.json
O plano inteiro roda 1 vez por dia (rotina completa): o limite de subida e de descida é por rodada. O inventário precisa do
price1 (`beds24.py inventario --precos`). Não grava nada no PriceLabs: o plano passa pelo validar_plano.py.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comum import PASTA_SKILL, carregar_quartos  # noqa: E402
from ancora_mercado import quantil, tipo_noite  # noqa: E402
import plano_dono as PD  # noqa: E402
from pace import piso_duro_do_plano  # noqa: E402

ARQ_LISTA = PASTA_SKILL / "dados" / "concorrentes_dono.json"
ARQ_PRECOS = PASTA_SKILL / "dados" / "lista_dono_precos.json"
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
    k = ind * float(saz["crescimento"].get(str(d.year), 1.0))
    ref = saz["ref"][t]
    return {**{x: {int(i): v * k for i, v in ref[x].items()} for x in ("hidro", "sem_hidro")}, "estadia": tuple(ref["estadia"]),
            "medido": [], "indice": round(k, 3)}


def horizonte(par: dict, dias: int) -> dict:
    """Horizonte do dono (18/12) em que a noite está: {"nome", "ate", "caminho"}; caminho = de onde ela sai entre a base (0) e
    a mediana (1)."""
    return next((h for h in par.get("horizontes") or [] if dias <= h["ate"]), {"nome": "base", "ate": 9999, "caminho": 0.0})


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


def alvo_do_dia(par: dict, cfg: dict, r: dict, inv: dict, d: date, hoje: date, mover: set | None = None,
                sem_limite: bool = False) -> dict:
    """{quarto: {"de", "para", "pct", "pub", "obs"}} da noite. Só suíte livre; a noite de hoje só desce. Com `mover` (rotina
    leve), só esses quartos mudam: os outros ficam no preço atual e seguram a ordem do Recanto."""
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
        atual = float(dia[q].get("price1") or 0)
        if not atual or (not livres[q] and mover is not None):
            continue
        v = list(r["sem_hidro" if q == "Balcony" else "hidro"].values())
        if len(v) < 6:
            continue
        distante = dias > par.get("feriado_so_sobe_depois_de", 9999) and tipo == "feriado"
        pub, anda = alvo_publico(par, q, v, livres[q], ocup[q], dias)
        novo, obs = pub / fator(par, q, ds), []
        if not sem_limite and novo > atual * (1 + sub):
            novo = atual * (1 + sub); obs.append(f"limite de +{round(sub * 100)}%")
        if perto and not sem_limite and novo < atual * (1 - par["descida_max_perto"]):
            novo = atual * (1 - par["descida_max_perto"]); obs.append(f"limite de -{round(par['descida_max_perto'] * 100)}%")
        if distante and novo < atual:  # feriado distante sai do alto e só baixa perto da data (dono, 04/11)
            novo = atual; obs.append("feriado distante não desce")
        if not livres[q]:  # esgotada: só sobe, para não reabrir com o preço velho se uma reserva cair
            if novo <= atual:
                continue
            obs.append("esgotada, proteção")
        out[q] = {"de": atual, "para": novo, "pct": anda * 100, "base": quantil(v, par["base"]["percentil"] / 100), "med": quantil(v, 0.5),
                  "n": len(v), "obs": obs}
    if mover is not None:
        for q in set(out) - mover:
            out[q].update(para=out[q]["de"], obs=["sem movimento"])
        acima = None
        for q in reversed(RECANTO):  # quem vendeu sobe só até a suíte de cima, que não vendeu
            if q in out:
                if acima and q in mover and out[q]["para"] > out[acima]["para"] / (1.05 if acima == "Afrodite" else 1.0):
                    out[q]["para"] = out[acima]["para"] / (1.05 if acima == "Afrodite" else 1.0)
                    out[q]["obs"].append("até a suíte de cima")
                acima = q
    # ordem do Recanto (dono, 21 e 22/10): Moinhos <= Panorâmica II <= Panorâmica I < Afrodite, entre as livres
    ant = 0.0
    for q in RECANTO:
        if q in out:
            if mover is not None and q not in mover:
                ant = out[q]["para"]; continue
            m = ant * (1.05 if q == "Afrodite" else 1.0)
            if out[q]["para"] < m:
                out[q]["para"] = m; out[q]["obs"].append("ordem do Recanto")
            ant = out[q]["para"]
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
        if fds and q == "Afrodite" and dias > 60:
            pisos.append((float(par_g["afrodite_fds_publico"][0]) / float(par_g["fator_publico"]["Recanto"]), "Afrodite no fim de semana"))
    v, nome = max(pisos, key=lambda x: x[0])
    return v, oid, nome


def plano(cfg: dict, lista: dict, precos: dict, inv: dict, hoje: date, de: date, ate: date,
          so: dict | None = None, sem_limite: bool = False, so_subir: bool = False, saz: dict | None = None) -> tuple[list, list]:
    """Com `saz`, a noite sem leitura (ou lida em menos de `leitura_min_hoteis` hotéis depois de 30 dias) usa a régua sazonal."""
    par = cfg["parametros"]["lista_dono"]
    itens, quadro = [], []
    for d in noites(max(de, hoje), ate):
        ds = d.isoformat()
        mover = {q for q, v in so.items() if ds in v} if so is not None else None
        if mover is not None and not mover:
            continue
        dias, r = (d - hoje).days, regua(precos, lista, cfg, d)
        if saz and dias > 30 and (not r or dias > 60 or len(r["hidro"]) < par.get("leitura_min_hoteis", 15)):
            r = regua_sazonal(saz, cfg, d)
        if not r:
            quadro.append((ds, None, "sem leitura da lista")); continue
        man = {q for m in par.get("mantidas") or [] if m["de"] <= ds <= m["ate"] for q in m.get("quartos") or UNIDADES}
        alv = alvo_do_dia(par, cfg, r, inv, d, hoje, mover, sem_limite)
        for q in man & set(alv):
            alv[q].update(para=alv[q]["de"], obs=["mantida"])
        oid = next((x["ordem_id"] for x in par.get("ordem_por_data") or [] if x["de"] <= ds <= x["ate"]), par["ordem_id"])
        ant = 0.0
        for q, a in alv.items():
            if mover is not None and q not in mover and a["para"] == a["de"]:  # rotina leve: quem não vendeu não muda
                continue
            if q in RECANTO:  # o piso e o arredondamento não invertem Moinhos <= Panorâmica II <= Panorâmica I < Afrodite
                a["para"], ant = max(a["para"], ant), max(a["para"], ant)
            if q in man or (mover is not None and a["para"] == a["de"]):
                continue
            piso, ordem, nome = piso_da_noite(cfg, par, q, d, oid, dias)
            if a["para"] < piso:
                a["para"] = piso; a["obs"].append(nome)
            if a["para"] >= cfg["por_curto"][q]["min"] and ordem != oid:
                ordem = oid
            k, v = pct_base(cfg, q, a["para"])
            ant = v if q in RECANTO else ant
            if d == hoje and v > a["de"]:  # a noite de hoje nunca sobe
                a["obs"].append("hoje não sobe"); a["para"] = a["de"]; continue
            if so_subir and v < a["de"]:
                a["obs"].append("já no patamar"); a["para"] = a["de"]; continue
            a["para"] = v
            if abs(v / a["de"] - 1) < par["tolerancia"]:
                a["obs"].append("igual"); a["para"] = a["de"]; continue
            # depois de 120 dias o PriceLabs pode subir até +20% sozinho; a Mansão fica fixa, por causa da Regra G
            f, folga = fator(par, q, ds), par.get("teto_distante", 0) if dias > 120 and q != "Balcony" else 0
            itens.append({"tipo": "data", "quarto": q, "data": ds, "min_price": round(v, 2), "max_price": round(v * (1 + folga), 2),
                          "preco_antes": a["de"], "excecao": "dono", "ordem_id": ordem,
                          "motivo": f"Base da lista do dono: R$ {round(a['base'])} (10% mais baratos de {a['n']} hotéis; mediana R$ {round(a['med'])}); "
                                    f"{horizonte(par, dias)['nome']}, andou {round(a['pct'])}%"
                                    f"{' (quarto sem banheira)' if q == 'Balcony' else ' (suíte com banheira)'}; público ~R$ {round(v * f)}; "
                                    f"antes R$ {round(a['de'])}{'; ' + ', '.join(a['obs']) if a['obs'] else ''}"})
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
    x.add_argument("--so-subir", action="store_true", help="não baixa a suíte que já está no patamar da lista ou acima")
    x.add_argument("--sem-limite", action="store_true", help="reajuste único pedido pelo dono: vai direto ao alvo, sem o limite por rodada")
    a = ap.parse_args()
    cfg, lista, precos = carregar_quartos(), json.loads(ARQ_LISTA.read_text()), json.loads(ARQ_PRECOS.read_text())
    if a.cmd == "plano":
        inv = json.loads(Path(a.inventario).read_text())
        saz = json.loads(ARQ_SAZONAL.read_text()) if ARQ_SAZONAL.exists() else None
        itens, quadro = plano(cfg, lista, precos, inv, *(date.fromisoformat(z) for z in (a.hoje, a.de, a.ate)),
                              ler_faixas(a.noites) if a.noites else None, a.sem_limite, a.so_subir, saz)
        Path(a.saida).write_text(json.dumps({"hoje": a.hoje, "itens": itens}, ensure_ascii=False, indent=1))
        par = cfg["parametros"]["lista_dono"]
        for ds, alv, obs in quadro:
            print(ds[5:], "seg ter qua qui sex sab dom".split()[date.fromisoformat(ds).weekday()], obs, " | ".join(
                f"{q} {round(v['de'] * fator(par, q, ds))}→{round(v['para'] * fator(par, q, ds))} {round(v['pct'])}%" for q, v in (alv or {}).items()))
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
