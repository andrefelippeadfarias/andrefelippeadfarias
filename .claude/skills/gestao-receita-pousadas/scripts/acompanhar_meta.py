"""Acompanhamento da tabela de preços da meta (dono, 28/12: "Acompanhe durante uma semana para verificarmos se será possível
atingir o objetivo com os números atuais e proponha as alterações"; ordem dono-2026-12-28-tabela-meta).

Uso (rotina completa, com o Beds24 lido na hora):
  python3 acompanhar_meta.py medir --hoje AAAA-MM-DD --inventario inv_precos.json --reservas reservas_pl.json [--mes 2027-01]
                                   [--desde 2026-12-29T00:30:00Z] [--sem-gravar]
`--reservas` é a resposta do get_pms_reservations (só para o valor; aceita mais de um arquivo). Por pousada e tipo de noite
(semana = domingo a quinta; fds = sexta e sábado; feriado), diz: vendido e lotação de agora; noites novas, canceladas e valor
por noite desde a tabela, contra os 7 dias de antes; quantas noites por dia faltam para a lotação que o dono espera; e a
projeção do mês (vendido + o que a curva própria ainda costuma vender, ao preço que está no ar). Guarda uma linha por dia em
dados/acompanhamento_meta.json, só com totais. Não grava preço."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comum import PASTA_SKILL, carregar_quartos  # noqa: E402
from ancora_mercado import tipo_noite  # noqa: E402
import lista_dono as ld  # noqa: E402
import plano_vigor as pv  # noqa: E402

ARQ = PASTA_SKILL / "dados" / "acompanhamento_meta.json"
LID = {722805: "Q7", 722806: "Double", 722807: "Afrodite", 722808: "Q2", 722813: "VK7", 722814: "Balcony", 722815: "VK2"}
LIVRO = {"Recanto": 0.82, "Villa": 0.79}   # valor da reserva ÷ preço ao hóspede na Booking (medido em 28/12)
ATIVA = {"new", "confirmed"}


def valores(listas: list[dict]) -> dict:
    """{id da reserva: valor por noite} da lista do PriceLabs; lançamento acima de R$ 20 mil por noite é erro de digitação."""
    out = {}
    for d in listas:
        for r in d["data"]["data"]:
            n, v = int(r.get("no_of_days") or 0), float(r.get("rental_revenue") or 0) or float(r.get("total_cost") or 0)
            i = int(str(r["reservation_id"]).split("_")[0])
            if n > 0 and 0 < v <= 20000 * n and (r.get("booking_status") == "booked" or i not in out):
                out[i] = v / n
    return out


def noites_do_mes(b: dict, mes: str) -> list[dt.date]:
    a, z = dt.date.fromisoformat(b["arrival"]), dt.date.fromisoformat(b["departure"])
    return [d for d in (a + dt.timedelta(k) for k in range((z - a).days)) if d.isoformat()[:7] == mes]


def medir(cfg: dict, curva: dict, inv: dict, beds: list[dict], val: dict, hoje: dt.date, mes: str, desde: str, agora: str) -> dict:
    par, ini = cfg["parametros"]["lista_dono"], dt.date.fromisoformat(mes + "-01")
    dias = [d for d in (ini + dt.timedelta(k) for k in range(31)) if d.month == ini.month]
    tab = next((t for t in par.get("tabela_meta") or [] if t["de"][:7] == mes), None)
    rit = next((e for e in par.get("ritmo") or [] if e["de"][:7] == mes and e.get("teste")), None)   # teste do dono de 31/12
    t0 = dt.datetime.fromisoformat(desde.replace("Z", "+00:00"))
    corrido = max((dt.datetime.fromisoformat(agora.replace("Z", "+00:00")) - t0).total_seconds() / 86400, 1e-9)
    antes = (t0 - dt.timedelta(7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {"em": agora, "mes": mes, "dias_de_teste": round(corrido, 1), "pousadas": {}}
    for p in ("Recanto", "Villa"):
        cap, meta, tipos = pv.capacidade(p), pv.minimo_do_mes(curva, p, mes), {}
        for t in ("semana", "fds", "feriado"):
            ns = {d for d in dias if tipo_noite(cfg, d) == t}
            x = dict(noites=len(ns), vendidas=0, receita=0.0, sem_valor=0, novas=0, canceladas=0, novas_valor=0.0, novas_com_valor=0,
                     antes_novas=0, antes_canceladas=0)
            por_noite = dict.fromkeys(ns, 0)
            for b in beds:
                q = LID.get(b.get("roomId"))
                if not q or pv.POUSADA[q] != p or b["status"] not in ATIVA | {"cancelled"}:
                    continue
                m = [d for d in noites_do_mes(b, mes) if d in ns]
                if not m:
                    continue
                v, feita, caiu = val.get(int(b["id"])), b.get("bookingTime") or "", b.get("cancelTime") or ""
                if b["status"] in ATIVA:
                    for d in m:
                        por_noite[d] += 1
                    x["vendidas"] += len(m); x["receita"] += (v or 0) * len(m); x["sem_valor"] += 0 if v else len(m)
                    if feita >= desde and v:
                        x["novas_valor"] += v * len(m); x["novas_com_valor"] += len(m)
                elif feita < desde <= caiu:
                    x["canceladas"] += len(m)
                elif feita < antes <= caiu < desde:
                    x["antes_canceladas"] += len(m)
                if feita >= desde and b["status"] in ATIVA:   # reserva feita e cancelada na mesma janela não conta
                    x["novas"] += len(m)
                elif antes <= feita < desde and not (b["status"] == "cancelled" and caiu < desde):
                    x["antes_novas"] += len(m)
            livre = soma = falta = novo_valor = 0.0
            for d in sorted(ns):
                s, lead = d.isoformat(), (d - hoje).days
                pr = [(float(z["price1"]) * ld.fator_tela(par, q, s), int(z["numAvail"])) for q in ld.UNIDADES if pv.POUSADA[q] == p
                      for z in [(inv.get(q) or {}).get(s) or {}] if z.get("price1") and int(z.get("numAvail") or 0) > 0]
                un = sum(u for _, u in pr)
                livre += un; soma += sum(a * u for a, u in pr)
                if lead < 0 or not un:
                    continue
                c = curva["curvas"][p][pv.tipo_curva(d, t == "feriado")]
                mais = max(0.0, min(un, cap * 0.97 - por_noite[d], cap * (c[0] - c[min(lead, len(c) - 1)])))
                falta += mais; novo_valor += mais * sum(a * u for a, u in pr) / un * LIVRO[p]
            media = x["receita"] / (x["vendidas"] - x["sem_valor"]) if x["vendidas"] > x["sem_valor"] else 0.0
            x["receita"] += x["sem_valor"] * media
            alvo = {"semana": 0.55, "fds": 0.95}.get(t) if not tab else tab["lotacao"].get(t)
            pend = max(0.0, alvo * cap * len(ns) - x["vendidas"]) if alvo else 0.0
            x.update(lotacao=round(x["vendidas"] / (cap * len(ns)), 3) if ns else 0, preco_no_ar=round(soma / livre) if livre else None,
                     projecao_noites=round(x["vendidas"] + falta), projecao_receita=round(x["receita"] + novo_valor),
                     faltam_para_o_alvo=round(pend), por_dia_preciso=round(pend / max((dias[-1] - hoje).days, 1), 1),
                     por_dia_novas=round(x["novas"] / corrido, 1), por_dia_antes=round(x["antes_novas"] / 7, 1),
                     valor_noite_novas=round(x["novas_valor"] / x["novas_com_valor"]) if x["novas_com_valor"] else None,
                     tela_das_novas=round(x["novas_valor"] / x["novas_com_valor"] / LIVRO[p]) if x["novas_com_valor"] else None)
            x["receita"], x["novas_valor"] = round(x["receita"]), round(x["novas_valor"])
            tipos[t] = x
        rec, proj = sum(x["receita"] for x in tipos.values()), sum(x["projecao_receita"] for x in tipos.values())
        out["pousadas"][p] = {"meta": round(meta), "vendido": rec, "projecao": proj, "falta_na_projecao": round(max(0, meta - proj)),
                              "lotacao": round(sum(x["vendidas"] for x in tipos.values()) / (cap * len(dias)), 3),
                              "lotacao_projetada": round(sum(x["projecao_noites"] for x in tipos.values()) / (cap * len(dias)), 3),
                              "tipos": tipos}
        if rit:   # quinzena contra os 60% e noites brutas por dia: toda reserva feita desde o início do teste, cancelada depois ou não
            z, m = rit["teste"], [b for b in beds if pv.POUSADA.get(LID.get(b.get("roomId"))) == p]
            qz = sum(1 for b in m if b["status"] in ATIVA for d in noites_do_mes(b, mes) if z["quinzena"][0] <= d.isoformat() <= z["quinzena"][1])
            novas = [(b, sum(1 for d in noites_do_mes(b, mes) if rit["de"] <= d.isoformat() <= rit["ate"])) for b in m
                     if b["status"] in ATIVA | {"cancelled"} and (b.get("bookingTime") or "") >= desde]
            cabe = cap * ((dt.date.fromisoformat(z["quinzena"][1]) - dt.date.fromisoformat(z["quinzena"][0])).days + 1)
            out["pousadas"][p]["teste"] = {
                "quinzena": qz, "cabe": cabe, "ocupacao": round(qz / cabe, 3), "faltam": max(0, math.ceil(z["ocupacao"] * cabe) - qz),
                "brutas": sum(n for _, n in novas), "brutas_por_dia": round(sum(n for _, n in novas) / corrido, 1),
                "valor_bruto": round(sum((val.get(int(b["id"])) or 0) * n for b, n in novas))}
    if rit:
        out["teste"] = {**rit["teste"], "brutas_por_dia": round(sum(x["teste"]["brutas"] for x in out["pousadas"].values()) / corrido, 1)}
    return out


def texto(r: dict) -> str:
    mil = lambda v: f"R$ {v / 1000:.0f} mil"
    L = [f"## Meta de {r['mes']}: {r['dias_de_teste']} dia(s) com o preço atual", "",
         "| Pousada | Vendido | Projeção | Meta | Lotação hoje → projetada |", "|---|---|---|---|---|"]
    for p, x in r["pousadas"].items():
        L.append(f"| {p} | {mil(x['vendido'])} | {mil(x['projecao'])} | {mil(x['meta'])} | {x['lotacao']:.0%} → {x['lotacao_projetada']:.0%} |")
    L += ["", "| Noites | Vendidas | Novas por dia (7 dias antes) | Canceladas | Preciso por dia | Tela das novas | Tela no ar |",
          "|---|---|---|---|---|---|---|"]
    for p, x in r["pousadas"].items():
        for t, z in x["tipos"].items():
            L.append(f"| {p}, {t} | {z['vendidas']} ({z['lotacao']:.0%}) | {z['por_dia_novas']} ({z['por_dia_antes']}) | {z['canceladas']} | "
                     f"{z['por_dia_preciso'] if t != 'feriado' else '-'} | {z['tela_das_novas'] or '-'} | {z['preco_no_ar'] or '-'} |")
    if r.get("teste"):
        z = r["teste"]
        dia = lambda s: f"{s[8:]}/{s[5:7]}"
        L += ["", f"### Teste do ritmo ({dia(z['quinzena'][0])} a {dia(z['quinzena'][1])} contra {z['ocupacao']:.0%})", "",
              "| Pousada | Vendidas na quinzena | Faltam para o alvo | Noites brutas novas no mês | Por dia | Valor bruto |", "|---|---|---|---|---|---|"]
        for p, x in r["pousadas"].items():
            t = x["teste"]
            L.append(f"| {p} | {t['quinzena']} de {t['cabe']} ({t['ocupacao']:.0%}) | {t['faltam']} | {t['brutas']} | {t['brutas_por_dia']} | R$ {t['valor_bruto']} |")
        L.append(f"As duas somadas: **{z['brutas_por_dia']} noites brutas por dia** (antes: {z['referencia_brutas_por_dia']}). Em {dia(z['primeira_decisao'])}: "
                 f"{z['resolveu']} ou mais, o preço resolveu; menos de {z['nao_e_preco']}, o problema não é preço.")
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = ap.add_subparsers(dest="cmd", required=True).add_parser("medir")
    s.add_argument("--hoje", required=True); s.add_argument("--inventario", required=True); s.add_argument("--reservas", nargs="+", required=True)
    s.add_argument("--mes", default="2027-01"); s.add_argument("--desde"); s.add_argument("--beds", help="reservas do Beds24 em arquivo (sem nomes)")
    s.add_argument("--sem-gravar", action="store_true")
    a = ap.parse_args(argv)
    ler = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    g = ler(ARQ) if ARQ.exists() else {"medicoes": {}}
    desde = a.desde or g.get("desde")
    if not desde:
        sys.exit("informe --desde na primeira medição (hora em que a tabela foi ao ar, UTC)")
    agora = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if a.beds:
        beds = ler(a.beds); beds = beds["data"] if isinstance(beds, dict) else beds
    else:
        import beds24
        fim = (dt.date.fromisoformat(a.mes + "-01") + dt.timedelta(32)).replace(day=1)
        beds = beds24.reservas(a.mes + "-01", fim.isoformat(), beds24.token_de_acesso())
    r = medir(carregar_quartos(), pv.carregar_curva(), ler(a.inventario), beds, valores([ler(x) for x in a.reservas]),
              dt.date.fromisoformat(a.hoje), a.mes, desde, agora)
    if not a.sem_gravar:
        g["desde"] = desde
        g["medicoes"][a.hoje] = r
        ARQ.write_text(json.dumps(g, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(texto(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
