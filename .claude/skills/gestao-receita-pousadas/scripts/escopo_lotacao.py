#!/usr/bin/env python3
"""Escopo de lotação (dono, 22/12: "cria um plano para a gente poder manter sempre nossos hotéis dentro desse escopo
planejado, baseado na nossa lotação"; regras.md 4j). Diagnóstico antes do desconto, por noite e pousada, D0 a D60:

  1. índice = nossa ocupação ÷ ocupação do mercado (PriceLabs, dados do bairro). Complementa a curva própria, que
     sozinha confunde "mercado ainda não reservou" (janeiro) com "estamos perdendo venda" (Natal). Só vale com o mercado
     a partir de 20%: abaixo disso uma venda nossa (6 pontos) muda o índice inteiro, e fica só a curva.
  2. a noite está à venda? Conta as estadias de 1 a 3 noites que cobrem a noite e cabem no Beds24 (stayThrough). Com
     suíte livre e quase nenhuma estadia possível, a noite está TRAVADA: preço não resolve, abrir resolve.
  3. só então o preço: nosso menor preço público contra a mediana com hidro mais 10% de prêmio (a medida na Booking e
     guardada em `medianas_booking`; sem ela, a âncora do motor). Corte só com índice < 0,8 E curva < 90%, fora de noite
     com ordem do dono e de sexta e sábado protegidos (4i, regra 3), um passo do motor por dia, Moinhos e Mansão primeiro.

Só lê e recomenda; não grava preço nem estadia.

Uso:
  python3 escopo_lotacao.py mercado --bruto <resposta do get_listing_neighborhood_market> --em AAAA-MM-DD   (grava dados/mercado_ocupacao.json)
  python3 escopo_lotacao.py mediana --em AAAA-MM-DD --noites 2026-12-23 [...] --p25 N --p50 N --p75 N --n N --estadia "23→24"
  python3 escopo_lotacao.py ver --hoje AAAA-MM-DD --inventario <inv_precos.json> [--json saida.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os

import plano_vigor
import vender_janelas as vj

AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS = os.path.join(AQUI, "..", "dados")
MERCADO = os.path.join(DADOS, "mercado_ocupacao.json")
UM = dt.timedelta(days=1)
ATRAS, NA_FRENTE = 0.80, 1.20      # índice contra o mercado
MERCADO_MIN = 0.20                 # abaixo disso o índice é ruído: vale só a curva própria
PREMIO = 0.10                      # prêmio da suíte de entrada sobre a mediana com hidro (4i, regra 2)
NOITES_BUSCA = 3                   # estadias de 1 a 3 noites, as que o hóspede de Campos mais procura
VELHO_DIAS = 3
JANELAS = [(0, 0), (1, 2), (3, 7), (8, 15), (16, 30), (31, 60)]
POUSADAS = ("Recanto", "Villa")


# ---------------------------------------------------------------- mercado
def _achar(o, teste):
    if isinstance(o, dict):
        if teste(o):
            return o
        for v in o.values():
            r = _achar(v, teste)
            if r is not None:
                return r
    elif isinstance(o, list):
        for v in o[:3]:
            r = _achar(v, teste)
            if r is not None:
                return r
    return None


def _do_listing_market(bruto: dict) -> dict | None:
    """Mesmo formato do occupancy.daily, a partir do get_listing_neighborhood_market (o get_neighbourhood_data saiu do conector
    em 28/12): junta os anúncios de 0 a 2 quartos pelo número de anúncios disponíveis. Não traz o ganho de 7 dias."""
    g = _achar(bruto, lambda x: "Future Occ/New/Canc" in x)
    if not g:
        return None
    g = g["Future Occ/New/Canc"]
    col = {r: i for i, r in enumerate(g["Labels"])}
    cats = [c for k, c in g["Category"].items() if k in ("0", "1", "2")]

    def serie(ocup: str, anuncios: str) -> list:
        out = []
        for d in dias:
            i = pos[d]
            v = [(c["Y_values"][col[ocup]][0][i], c["Y_values"][col[anuncios]][0][i]) for c in cats]
            v = [(o, n) for o, n in v if o is not None and n]
            out.append(sum(o * n for o, n in v) / sum(n for _, n in v) if v else None)
        return out

    dias = max((c["X_values"] for c in cats), key=len)
    cats, pos = [c for c in cats if c["X_values"] == dias], {d: i for i, d in enumerate(dias)}
    return {"period": dias, "market_occupancy": serie("Occupancy", "Total_Available_Listings"),
            "market_occupancy_ly": serie("Occupancy_LY", "Total_Available_Listings_LY"),
            "market_occupancy_stly": serie("Occupancy_STLY", "Total_Available_Listings_LY")}


def ler_mercado(bruto: dict) -> dict:
    """{data: {ocup, final_ano_passado, mesma_antecedencia_ano_passado, ganho_7_dias}} (0 a 1) do get_neighbourhood_data ou
    do get_listing_neighborhood_market."""
    oc = _achar(bruto, lambda x: isinstance(x.get("market_occupancy"), list) and len(x["market_occupancy"]) > 60
                and isinstance(x.get("period"), list)) or _do_listing_market(bruto)
    if not oc:
        raise ValueError("a resposta não traz a ocupação do mercado por data (occupancy.daily ou Future Occ/New/Canc)")
    campos = {"ocup": "market_occupancy", "final_ano_passado": "market_occupancy_ly",
              "mesma_antecedencia_ano_passado": "market_occupancy_stly", "ganho_7_dias": "pickup_7_days"}
    out = {}
    for i, d in enumerate(oc["period"]):
        linha = {}
        for nosso, deles in campos.items():
            v = (oc.get(deles) or [])
            v = v[i] if i < len(v) else None
            linha[nosso] = round(float(v) / 100, 4) if v is not None else None
        if linha["ocup"] is not None:
            out[str(d)[:10]] = linha
    return out


def carregar_mercado(caminho: str | None = None) -> dict | None:
    c = caminho or MERCADO
    if not os.path.exists(c):
        return None
    with open(c, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- a noite está à venda?
def _livre(inv_q: dict, d: dt.date) -> bool:
    return vj.vende((inv_q or {}).get(d.isoformat()))


def estadias_da_noite(inv_q: dict, n: dt.date, hoje: dt.date, max_noites: int = NOITES_BUSCA) -> tuple[list, list]:
    """(cabem, caberiam): estadias de 1 a 3 noites que cobrem n. `cabem` = vendem com as restrições de hoje; `caberiam` =
    só pela disponibilidade (noites livres), sem estadia mínima, máxima, chegada nem saída fechada."""
    cabem, caberiam = [], []
    for atras in range(max_noites):
        a = n - atras * UM
        if a < hoje:
            break
        for L in range(atras + 1, max_noites + 1):
            b = a + L * UM
            if all(_livre(inv_q, a + k * UM) for k in range(L)):
                caberiam.append((a, b))
                if vj.estadia_valida(inv_q, a, b, hoje, max_noites):
                    cabem.append((a, b))
    return cabem, caberiam


def travada(cabem: list, caberiam: list) -> bool:
    """Suíte livre com até 1 de cada 4 estadias possíveis à venda. Sábado comum (fechado para entrada e saída por ordem do
    dono) ainda vende 3 de 6 e não conta."""
    return len(caberiam) >= 2 and len(cabem) * 4 <= len(caberiam)


def venda_da_noite(inv: dict, pousada: str, n: dt.date, hoje: dt.date) -> dict:
    qs = [q for q, p in plano_vigor.POUSADA.items() if p == pousada]
    livres, presos, vistas = 0, 0, set()
    for q in qs:
        v = (inv.get(q) or {}).get(n.isoformat())
        if not vj.vende(v):
            continue
        k = int(v["numAvail"])
        livres += k
        cabem, caberiam = estadias_da_noite(inv[q], n, hoje)
        vistas |= set(cabem)
        if travada(cabem, caberiam):
            presos += k
    return {"livres": livres, "presas": presos, "estadias": sorted(vistas)}


# ---------------------------------------------------------------- preço
def preco_publico(inv: dict, pousada: str, n: str, fator: float) -> float | None:
    """Menor preço público das suítes livres com hidro (a Mansão, sem hidro, fica fora)."""
    v = [float(x["price1"]) for q, p in plano_vigor.POUSADA.items() if p == pousada and q != "Balcony"
         for x in [(inv.get(q) or {}).get(n)] if vj.vende(x) and x.get("price1")]
    return round(min(v) * fator, 2) if v else None


def decidir(indice: float | None, ritmo: float | None, livres: int, presas: int, preco: float | None, mediana: float | None,
            ordem: str | None = None, protegida: bool = False, hoje: bool = False) -> tuple[str, str]:
    """(situação, ação) da noite. Ordem fixa: trava, preço, conversão. `ordem` = noite com preço por ordem do dono;
    `protegida` = sexta ou sábado de D0 a D7 no ritmo da curva; `hoje` = D0, que nunca sobe."""
    if not livres:
        return "cheia", "esgotada: nada a fazer"
    if presas * 2 >= livres and (indice is None or indice < NA_FRENTE):
        return "travada", (f"{presas} de {livres} livres quase sem estadia possível: abrir chegada, saída ou estadia antes de mexer no "
                           "preço (pacote e sábado: só com o sim do dono)")
    curva_atras = ritmo is not None and ritmo < plano_vigor.RITMO_OK
    if indice is None:
        return ("só curva", "mercado abaixo de 20%: vale a curva própria" + (" (atrás)" if curva_atras else ""))
    if indice < ATRAS and (curva_atras or ritmo is None):
        if preco and mediana and preco > mediana * (1 + PREMIO):
            if ordem:
                return "cara com ordem", f"acima da mediana, preço por ordem do dono ({ordem}): levar proposta, não cortar"
            if protegida:
                return "no escopo", "fim de semana no ritmo da curva: sem corte"
            return "cara", "atrás do mercado e da curva, acima da mediana + 10%: um passo do motor por dia, Moinhos e Mansão primeiro"
        if preco and mediana:
            return "conversão", "atrás com o preço certo: não cortar; anúncio, venda direta e estadias"
        return "atrás", "atrás do mercado, sem mediana medida: medir na Booking antes de cortar"
    if indice >= NA_FRENTE and not curva_atras and not hoje and not ordem:
        return "à frente", "à frente do mercado: sobe um passo na próxima venda"
    return "no escopo", "manter"


# ---------------------------------------------------------------- conta
def _ordem_de_preco(ordens: dict | None, pousada: str, d: dt.date) -> str | None:
    """Id da ordem do dono mais nova que fixa o preço da noite em alguma suíte com hidro da pousada."""
    if not ordens:
        return None
    from ordens import ordens_por_data
    v = [o for q, p in plano_vigor.POUSADA.items() if p == pousada and q != "Balcony" for o in ordens_por_data(ordens, q, d)]
    return max(v, key=lambda o: str(o.get("criada_em") or o.get("data") or ""))["id"] if v else None


def medir(inv: dict, mercado: dict, hoje: dt.date, curva: dict, feriados: set, ancora: dict | None = None,
          fatores: dict | None = None, dias: int = 60, ordens: dict | None = None) -> list[dict]:
    noites, out = mercado.get("noites") or {}, []
    prot = {(x["pousada"], x["data"]) for x in plano_vigor.fds_protegido(curva, inv, hoje, feriados) if x["protegido"]}
    for k in range(dias + 1):
        d = hoje + k * UM
        s = d.isoformat()
        for p in POUSADAS:
            vend = plano_vigor.vendidas(inv, p, s)
            if vend is None:
                continue
            cap = plano_vigor.capacidade(p)
            m = (noites.get(s) or {}).get("ocup")
            occ = vend / cap
            ind = round(occ / m, 2) if m and m >= MERCADO_MIN else None
            esp = plano_vigor.esperado(curva, p, d, k, s in feriados)
            ritmo = round(occ / esp, 2) if esp else None
            ven = venda_da_noite(inv, p, d, hoje)
            preco = preco_publico(inv, p, s, (fatores or {}).get(p) or 0) if fatores else None
            med = ((mercado.get("medianas_booking") or {}).get(s) or (ancora or {}).get(s) or {}).get("p50")
            od = _ordem_de_preco(ordens, p, d)
            sit, acao = decidir(ind, ritmo, ven["livres"], ven["presas"], preco, med, od, (p, s) in prot, k == 0)
            out.append({"noite": s, "antecedencia": k, "pousada": p, "vendidas": vend, "capacidade": cap,
                        "ocupacao": round(occ, 4), "mercado": m, "indice": ind, "ritmo_curva": ritmo,
                        "livres": ven["livres"], "presas": ven["presas"],
                        "estadias": [f"{a:%d/%m}→{b:%d/%m}" for a, b in ven["estadias"]],
                        "preco_publico": preco, "mediana": med, "ordem": od, "situacao": sit, "acao": acao})
    return out


def janelas(linhas: list[dict]) -> list[dict]:
    out = []
    for a, b in JANELAS:
        x = {"de": a, "ate": b}
        for p in POUSADAS:
            v = [y for y in linhas if y["pousada"] == p and a <= y["antecedencia"] <= b and y["mercado"] is not None]
            if not v:
                continue
            occ = sum(y["ocupacao"] for y in v) / len(v)
            mer = sum(y["mercado"] for y in v) / len(v)
            x[p] = {"ocupacao": round(occ, 4), "mercado": round(mer, 4), "indice": round(occ / mer, 2) if mer else None}
        out.append(x)
    return out


def _faixas(ds: list[str]) -> str:
    """Junta noites seguidas: 23-24/12, 31/12."""
    ds, grupos = sorted(dt.date.fromisoformat(x) for x in set(ds)), []
    for d in ds:
        if grupos and d - grupos[-1][-1] == UM and d.month == grupos[-1][-1].month:
            grupos[-1].append(d)
        else:
            grupos.append([d])
    return ", ".join(f"{g[0]:%d/%m}" if len(g) == 1 else f"{g[0]:%d}-{g[-1]:%d/%m}" for g in grupos)


def sinal(i: float | None) -> str:
    return "⚪" if i is None else "🟢" if i >= 1 else "🟡" if i >= ATRAS else "🔴"


def markdown(linhas: list[dict], mercado: dict, hoje: dt.date) -> list[str]:
    L = ["## Escopo de lotação (dono, 22/12): nós contra o mercado", ""]
    em = mercado.get("medido_em")
    if em and (hoje - dt.date.fromisoformat(em[:10])).days > VELHO_DIAS:
        L += [f"⚠️ mercado medido em {em[:10]}: medir de novo na rotina completa.", ""]
    L += ["| Prazo | Mercado | Recanto | Villa |", "|---|---|---|---|"]
    for x in janelas(linhas):
        nome = "hoje" if x["ate"] == 0 else f"D{x['de']}-D{x['ate']}"
        cel = [f"{sinal(x[p]['indice'])} {x[p]['ocupacao']:.0%} ({x[p]['indice']:.2f})".replace(".", ",") if x.get(p) and
               x[p]["indice"] is not None else "—" for p in POUSADAS]
        m = next((x[p]["mercado"] for p in POUSADAS if x.get(p)), None)
        L.append(f"| {nome} | {m:.0%} | {cel[0]} | {cel[1]} |" if m is not None else f"| {nome} | — | — | — |")
    L.append("")
    for sit, titulo in (("travada", "⛔ Travadas (abrir antes de mexer no preço)"), ("cara", "💸 Caras e atrás do mercado (um passo por dia)"),
                        ("cara com ordem", "📌 Acima da mediana por ordem do dono (levar proposta, não cortar)"),
                        ("conversão", "📣 Preço certo, venda atrás (conversão, sem corte)")):
        for p in POUSADAS:
            v = [y for y in linhas if y["situacao"] == sit and y["pousada"] == p]
            if v:
                L.append(f"- {titulo} — {p}: {_faixas([y['noite'] for y in v])}")
    L.append("")
    return L


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mercado")
    m.add_argument("--bruto", required=True)
    m.add_argument("--em", required=True)
    m.add_argument("--saida", default=MERCADO)
    b = sub.add_parser("mediana", help="guarda a mediana com hidro medida na Booking, por noite (não mexe na âncora do motor)")
    b.add_argument("--em", required=True)
    b.add_argument("--noites", nargs="+", required=True)
    for c in ("p25", "p50", "p75"):
        b.add_argument(f"--{c}", type=float, required=True)
    b.add_argument("--n", type=int, required=True)
    b.add_argument("--estadia", required=True)
    b.add_argument("--saida", default=MERCADO)
    v = sub.add_parser("ver")
    v.add_argument("--hoje", required=True)
    v.add_argument("--inventario", required=True)
    v.add_argument("--mercado", default=MERCADO)
    v.add_argument("--json")
    a = ap.parse_args(argv)
    if a.cmd == "mercado":
        with open(a.bruto, encoding="utf-8") as f:
            n = ler_mercado(json.load(f))
        n = {k: x for k, x in sorted(n.items()) if k >= a.em}
        med = {k: x for k, x in ((carregar_mercado(a.saida) or {}).get("medianas_booking") or {}).items() if k >= a.em}
        with open(a.saida, "w", encoding="utf-8") as f:
            json.dump({"_doc": "Ocupação do mercado por noite (PriceLabs, get_listing_neighborhood_market do Recanto: anúncios de até 2 quartos no "
                               "bairro), base do índice de lotação (escopo_lotacao.py; regras.md 4j). Refeito em toda rotina completa.",
                       "medido_em": a.em, "medianas_booking": med, "noites": n}, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print(f"{len(n)} noites de mercado gravadas em {a.saida}")
        return 0
    if a.cmd == "mediana":
        m = carregar_mercado(a.saida)
        if not m:
            print("sem dados de mercado: rode `escopo_lotacao.py mercado` antes")
            return 1
        for x in a.noites:
            dt.date.fromisoformat(x)
            m.setdefault("medianas_booking", {})[x] = {"p25": a.p25, "p50": a.p50, "p75": a.p75, "n": a.n,
                                                       "estadia": a.estadia, "em": a.em}
        m["medianas_booking"] = dict(sorted(m["medianas_booking"].items()))
        with open(a.saida, "w", encoding="utf-8") as f:
            json.dump(m, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print(f"mediana de {len(a.noites)} noite(s) guardada")
        return 0
    with open(a.inventario, encoding="utf-8") as f:
        inv = json.load(f)
    r = tudo(inv, dt.date.fromisoformat(a.hoje), a.mercado)
    if r is None:
        print("sem dados de mercado: rode `escopo_lotacao.py mercado`")
        return 1
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
    print("\n".join(r["markdown"]))
    return 0


def tudo(inv: dict, hoje: dt.date, mercado: str | None = None) -> dict | None:
    """Tudo com os dados do repositório: {linhas, janelas, markdown}; None sem mercado medido."""
    mer = carregar_mercado(mercado)
    if not mer:
        return None
    with open(os.path.join(DADOS, "quartos.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    with open(os.path.join(DADOS, "ancora_mercado.json"), encoding="utf-8") as f:
        anc = json.load(f).get("noites") or {}
    fp = (cfg.get("parametros") or {}).get("fator_publico") or {}
    from ordens import carregar_ordens
    lin = medir(inv, mer, hoje, plano_vigor.carregar_curva(), plano_vigor.noites_feriado(cfg), anc,
                {p: fp.get(p) for p in POUSADAS}, ordens=carregar_ordens())
    return {"hoje": hoje.isoformat(), "mercado_medido_em": mer.get("medido_em"), "linhas": lin, "janelas": janelas(lin),
            "markdown": markdown(lin, mer, hoje)}


if __name__ == "__main__":
    raise SystemExit(main())
