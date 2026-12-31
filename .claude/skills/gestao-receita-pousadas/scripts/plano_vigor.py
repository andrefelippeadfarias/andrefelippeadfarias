"""Plano de faturamento em vigor (dono, 21/12/2026: "Aplicar plano todo"; regras.md 4i).

Funções puras, sem rede, usadas pela rotina (rotina.py), pela revisão por horizonte e pelo painel:
- curva própria (dados/curva_propria.json): quanto a pousada costuma ter vendido a N dias da noite; é o termômetro;
- escada por pacote (Réveillon do Recanto): +5% nos quartos a cada pacote novo que cubra todas as noites da ordem;
- degraus por lotação (fins de semana do Recanto): o preço de partida sobe com as vendidas da pousada na noite;
- agenda das ordens: o que tem data marcada (revisão, medição, decisão), para nenhum gatilho passar em branco;
- fim de semana protegido: sexta e sábado de D0 a D7 no ritmo da curva própria não recebem corte.

Uso:  python3 plano_vigor.py --hoje AAAA-MM-DD --inventario inv_precos.json [--json saida.json]
Não grava preço: só diz o que fazer. Sem dados de hóspedes.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
DADOS = os.path.join(os.path.dirname(AQUI), "dados")

UNIDADES = {"Q7": 7, "Double": 6, "Afrodite": 1, "Q2": 2, "VK7": 7, "Balcony": 6, "VK2": 2}
POUSADA = {"Q7": "Recanto", "Double": "Recanto", "Afrodite": "Recanto", "Q2": "Recanto",
           "VK7": "Villa", "Balcony": "Villa", "VK2": "Villa"}
NOMES = {"Q7": "Moinhos", "Double": "Panorâmica I", "Afrodite": "Afrodite", "Q2": "Panorâmica II",
         "VK7": "King Spa 7", "Balcony": "Mansão", "VK2": "King Spa 2"}
RITMO_OK = 0.90        # vendido >= 90% da curva própria conta como "no ritmo"
DIAS_PROTEGIDOS = 7    # sexta e sábado de D0 a D7
DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


# ---------------------------------------------------------------- curva própria
def carregar_curva(caminho: str | None = None) -> dict:
    with open(caminho or os.path.join(DADOS, "curva_propria.json"), encoding="utf-8") as f:
        return json.load(f)


def tipo_curva(d: dt.date, feriado: bool = False) -> str:
    if feriado or d.weekday() in (4, 5):
        return "fds"
    return "dom" if d.weekday() == 6 else "sem"


def esperado(curva: dict, pousada: str, d: dt.date, lead: int, feriado: bool = False) -> float | None:
    """Fração que a pousada costuma ter vendido a `lead` dias da noite; None além do alcance da curva."""
    c = curva["curvas"][pousada][tipo_curva(d, feriado)]
    return c[lead] if 0 <= lead < len(c) else None


def alcance(curva: dict) -> int:
    return min(len(v) for p in curva["curvas"].values() for v in p.values()) - 1


def vendidas(inv: dict, pousada: str, s: str) -> int | None:
    """Suítes vendidas da pousada na noite pelo Beds24; None sem leitura completa."""
    qs = [q for q, p in POUSADA.items() if p == pousada]
    leit = [(inv.get(q) or {}).get(s) for q in qs]
    if not all(isinstance(v, dict) and v.get("numAvail") is not None for v in leit):
        return None
    return sum(min(UNIDADES[q], max(0, UNIDADES[q] - int(v["numAvail"]))) for q, v in zip(qs, leit))


def minimo_do_mes(curva: dict, pousada: str, mes: str) -> float:
    """Meta mínima de receita da pousada no mês (`minimo_mes`; o mês com meta própria do dono em `por_mes` vence)."""
    mm = curva["minimo_mes"]
    return float(((mm.get("por_mes") or {}).get(mes) or mm)[pousada])


def capacidade(pousada: str) -> int:
    return sum(UNIDADES[q] for q, p in POUSADA.items() if p == pousada)


# ---------------------------------------------------------------- escada por pacote (Réveillon do Recanto)
def escada_pacotes(o: dict, inv: dict) -> dict | None:
    """Pacote novo = uma suíte a menos em TODAS as noites da escada, contra `livres_base`. Um degrau por rotina, nunca
    abaixo da base. Preço do quarto = precos_base × (1 + passo) ^ degrau."""
    c = o.get("escada_pacotes")
    if not isinstance(c, dict):
        return None
    livres = {}
    for s, base in c["livres_base"].items():
        v = vendidas(inv, c["pousada"], s)
        if v is None:
            return None
        livres[s] = capacidade(c["pousada"]) - v
    novos = min(int(base) - livres[s] for s, base in c["livres_base"].items())
    atual = int(c.get("degrau_atual") or 0)
    alvo = max(0, novos)
    prox = atual + (1 if alvo > atual else -1 if alvo < atual else 0)
    precos = {q: round(p * (1 + c["passo"]) ** prox, 2) for q, p in c["precos_base"].items()}
    return {"ordem": o["id"], "noites": sorted(c["livres_base"]), "livres": livres, "pacotes_novos": novos,
            "pacotes_meta": min(int(v) for v in c["livres_base"].values()), "degrau_atual": atual, "degrau_alvo": alvo,
            "proximo_degrau": prox, "troca": prox != atual, "precos": precos}


# ---------------------------------------------------------------- degraus por lotação (fins de semana do Recanto)
def degraus_lotacao(o: dict, inv: dict, hoje: dt.date, ordens: dict | None = None) -> list[dict]:
    """Uma linha por noite futura da ordem com `degraus_por_lotacao`: degrau de hoje, degrau pedido pelas vendidas e os
    preços (um degrau por noite por rotina). A Moinhos em noite que já saiu do preço de entrada de janeiro usa o maior
    entre o degrau e o preço normal, sem passar da Panorâmica II."""
    c = o.get("degraus_por_lotacao")
    if not isinstance(c, dict):
        return []
    degraus = sorted(o["degraus"], key=lambda x: x["recanto_vendidas_min"])
    ent = (ordens or {}).get(c.get("entrada_ordem") or "") or {}
    fora = ((ent.get("noites_fora") or {}).get("Q7") or []) if isinstance(ent.get("noites_fora"), dict) else []
    out = []
    for s in o.get("noites") or []:
        if s < hoje.isoformat() or s in (o.get("pela_lista") or []):  # preço pela lista do dono (regras.md 4k)
            continue
        v = vendidas(inv, c["pousada"], s)
        if v is None:
            continue
        alvo = max(i for i, g in enumerate(degraus) if v >= g["recanto_vendidas_min"])
        atual = int((o.get("degrau_atual") or {}).get(s) or 0)
        prox = atual + (1 if alvo > atual else -1 if alvo < atual else 0)
        precos = {q: float(degraus[prox][q]) for q in ("Q7", "Q2", "Double") if q in degraus[prox]}
        normal = ((ent.get("precos_normais") or {}).get(s) or {}).get("Q7")
        if s in fora and normal and "Q7" in precos:
            precos["Q7"] = min(max(precos["Q7"], float(normal)), precos.get("Q2", float("inf")))
        out.append({"ordem": o["id"], "data": s, "vendidas": v, "capacidade": capacidade(c["pousada"]),
                    "degrau_atual": atual, "degrau_alvo": alvo, "proximo_degrau": prox, "troca": prox != atual,
                    "precos": precos})
    return out


# ---------------------------------------------------------------- agenda das ordens
def agenda(ordens: dict, hoje: dt.date, avisar_dias: int = 3) -> list[dict]:
    """Itens de `agenda` das ordens: {em, acao, [ate], [feito]} ou {toda: 0-6, acao, [de], [ate], [feito]}.
    `feito` guarda as datas em que a ação foi cumprida. Item vencido sem `feito` continua aparecendo como atrasado."""
    out = []
    h = hoje.isoformat()
    for o in (ordens or {}).values():
        for a in o.get("agenda") or []:
            feito = set(a.get("feito") or [])
            if a.get("toda") is not None or a.get("todo_dia"):
                if (a.get("de") and h < a["de"]) or (a.get("ate") and h > a["ate"]) or h in feito:
                    continue
                if a.get("todo_dia") or hoje.weekday() == int(a["toda"]):
                    out.append({"ordem": o["id"], "em": h, "acao": a["acao"], "quando": "hoje", "diaria": bool(a.get("todo_dia"))})
                continue
            if feito or (a.get("ate") and h > a["ate"]):
                continue
            dias = (dt.date.fromisoformat(a["em"]) - hoje).days
            if dias <= avisar_dias:
                out.append({"ordem": o["id"], "em": a["em"], "acao": a["acao"],
                            "quando": "atrasado" if dias < 0 else "hoje" if dias == 0 else f"em {dias} dia(s)"})
    return sorted(out, key=lambda x: (x["em"], x["ordem"]))


# ---------------------------------------------------------------- fim de semana protegido
def fds_protegido(curva: dict, inv: dict, hoje: dt.date, feriados: set | None = None,
                  dias: int = DIAS_PROTEGIDOS) -> list[dict]:
    """Sextas e sábados comuns de D0 a D7: vendido contra a curva própria. No ritmo (>= 90% dela) = protegido de corte."""
    out = []
    for lead in range(dias + 1):
        d = hoje + dt.timedelta(days=lead)
        s = d.isoformat()
        if d.weekday() not in (4, 5) or s in (feriados or set()):
            continue
        for pz in ("Recanto", "Villa"):
            v = vendidas(inv, pz, s)
            e = esperado(curva, pz, d, lead)
            if v is None or e is None:
                continue
            esp = e * capacidade(pz)
            out.append({"data": s, "pousada": pz, "vendidas": v, "capacidade": capacidade(pz), "esperado": round(esp, 1),
                        "protegido": v >= RITMO_OK * esp})
    return out


def tirar_cortes_protegidos(itens: list[dict], protegidas: list[dict]) -> tuple[list[dict], list[dict]]:
    """Separa do plano do dia os cortes em fim de semana protegido. Item com ordem do dono (ordem_id) fica: a escada
    dele desce com cancelamento por ordem própria. Item sem preço de antes conhecido também fica."""
    prot = {(p["data"], p["pousada"]) for p in protegidas if p["protegido"]}
    fica, sai = [], []
    for i in itens:
        antes, novo = i.get("preco_antes"), i.get("max_price") or i.get("min_price")
        corte = antes and novo and float(novo) < float(antes) - 0.5
        if corte and not i.get("ordem_id") and (i.get("data"), POUSADA.get(i.get("quarto"))) in prot:
            sai.append(i)
        else:
            fica.append(i)
    return fica, sai


def noites_feriado(cfg: dict) -> set:
    out = set()
    for f in cfg.get("feriados") or []:
        d, fim = dt.date.fromisoformat(f["inicio"]), dt.date.fromisoformat(f["fim"])
        while d <= fim:
            out.add(d.isoformat())
            d += dt.timedelta(days=1)
    return out


# ---------------------------------------------------------------- texto
def reais(v) -> str:
    return "R$ " + f"{round(float(v)):,}".replace(",", ".")


def dia(s: str) -> str:
    return f"{s[8:10]}/{s[5:7]}"


def precos_txt(p: dict) -> str:
    return "; ".join(f"{NOMES[q]} {reais(v)}" for q, v in p.items())


def resumo(ordens: dict, inv: dict, hoje: dt.date, curva: dict, feriados: set) -> dict:
    esc, deg = [], []
    for o in (ordens or {}).values():
        if (o.get("ate") or "9999") < hoje.isoformat():
            continue
        e = escada_pacotes(o, inv)
        if e and max(e["noites"]) >= hoje.isoformat():
            esc.append(e)
        deg += degraus_lotacao(o, inv, hoje, ordens)
    return {"escadas": esc, "degraus": deg, "agenda": agenda(ordens, hoje),
            "protegidas": fds_protegido(curva, inv, hoje, feriados)}


def markdown(r: dict) -> list[str]:
    L = ["## Plano de faturamento (dono, 21/12)", ""]
    for a in r["agenda"]:
        marca = "⏰" if a["quando"] in ("hoje", "atrasado") else "📅"
        L.append(f"- {marca} {a['quando']} ({dia(a['em'])}): {a['acao']} (ordem {a['ordem']})")
    for e in r["escadas"]:
        ns = " e ".join(dia(s) for s in e["noites"])
        L.append(f"- Pacotes {ns}: {max(0, e['pacotes_novos'])} de {e['pacotes_meta']} vendidos; degrau {e['degrau_atual']}"
                 + (f" → **{e['proximo_degrau']}**: {precos_txt(e['precos'])} (ordem {e['ordem']})" if e["troca"] else ", sem mudança."))
    trocas = [d for d in r["degraus"] if d["troca"]]
    for d in trocas:
        L.append(f"- Fim de semana {dia(d['data'])}: Recanto com {d['vendidas']} de {d['capacidade']}; degrau {d['degrau_atual']} "
                 f"→ **{d['proximo_degrau']}**: {precos_txt(d['precos'])} (ordem {d['ordem']})")
    if r["degraus"] and not trocas:
        L.append(f"- Fins de semana de janeiro e fevereiro no Recanto: {len(r['degraus'])} noites no degrau certo.")
    for p in r["protegidas"]:
        L.append(f"- {DIAS_SEMANA[dt.date.fromisoformat(p['data']).weekday()]} {dia(p['data'])}, {p['pousada']}: {p['vendidas']} de "
                 f"{p['capacidade']} (curva própria: {str(p['esperado']).replace('.', ',')}) → "
                 + ("**sem corte** (no ritmo)" if p["protegido"] else "atrás da curva: pode receber o corte de última hora"))
    if any(e["troca"] for e in r["escadas"]) or trocas:
        L += ["", "Grave piso = teto com `excecao: dono` e o `ordem_id`; depois atualize `degrau_atual` e `passos` na ordem. "
              "Item da agenda cumprido: ponha a data em `feito`."]
    return L + [""]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hoje", required=True)
    ap.add_argument("--inventario", required=True)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    from comum import carregar_quartos
    from ordens import carregar_ordens
    with open(a.inventario, encoding="utf-8") as f:
        inv = json.load(f)
    r = resumo(carregar_ordens(), inv, dt.date.fromisoformat(a.hoje), carregar_curva(), noites_feriado(carregar_quartos()))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
    print("\n".join(markdown(r)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
