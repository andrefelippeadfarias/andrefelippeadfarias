"""Natal 2026 dentro da categoria (dono, 16/12: "vamos trabalhar dentro das categorias [...] verifica só a questão da
gente sempre estar trabalhando dentro da mesma categoria que os nossos concorrentes [...] começando a entrar as
reservas, você vai qualificando ela da régua para cima"; ordem dono-2026-12-16-natal-decrescente).

Lê o scan da Booking feito pelo leitor barato (prompt em references/natal-scan.md) e calcula, por período, a faixa de
preço por noite de cada categoria:
  - "hidro": hotéis com hidro (Jacuzzi/banheira na lista da propriedade) — Moinhos, Panorâmicas, Afrodite e King Spa;
  - "sem_hidro": hotéis sem hidro — a Mansão (Balcony), que na Booking aparece sem hidro.
Os nossos dois anúncios (Recanto 7562933, Villa 14824789) ficam fora da faixa e saem à parte.

Uso:
  python3 natal_categoria.py faixas --scan scan.json [--noites 2] [--json saida.json]
  python3 natal_categoria.py avaliar --scan scan.json --precos precos.json --fator Recanto=0.575 Villa=0.55
     precos.json: {"P1": {"Q7": 1908, "VK7": 3100, ...}, "P2": {...}} (enviado por noite, média das noites do período)
Saída do avaliar: público estimado (enviado × fator), categoria, posição na régua (percentil) e a leitura:
  "acima" (> p75: pode descer), "faixa" (p25-p75), "abaixo" (< p25: não desce mais).
"""
from __future__ import annotations

import argparse
import json
import statistics

NOSSOS = {7562933: "Recanto", 14824789: "Villa"}
CATEGORIA = {"Q7": "hidro", "Double": "hidro", "Q2": "hidro", "Afrodite": "hidro", "VK7": "hidro", "VK2": "hidro",
             "Balcony": "sem_hidro"}
POUSADA = {"Q7": "Recanto", "Double": "Recanto", "Q2": "Recanto", "Afrodite": "Recanto", "VK7": "Villa", "VK2": "Villa",
           "Balcony": "Villa"}


def quantil(vals: list[float], p: float) -> float:
    v = sorted(vals)
    k = (len(v) - 1) * p
    f = int(k)
    return v[f] + (v[min(f + 1, len(v) - 1)] - v[f]) * (k - f)


def percentil(vals: list[float], x: float) -> int:
    """Percentual de concorrentes da categoria com preço por noite abaixo de x."""
    if not vals:
        return 0
    return round(100 * sum(1 for v in vals if v < x) / len(vals))


def carregar(scan: dict, noites: int = 2) -> dict:
    """{periodo: {"hidro": {id: (nome, nota, por_noite)}, "sem_hidro": {...}, "nossos": {nome: por_noite}}}.
    Cada hotel entra uma vez por período, com o menor preço visto nas buscas."""
    out = {}
    for per, buscas in scan.items():
        if not isinstance(buscas, dict) or not per.startswith("P"):
            continue
        cat = {"hidro": {}, "sem_hidro": {}, "nossos": {}}
        for _, hoteis in buscas.items():
            for h in hoteis or []:
                total = h.get("total")
                if not total:
                    continue
                noite = float(total) / noites
                hid = int(h["id"])
                if hid in NOSSOS:
                    nome = NOSSOS[hid]
                    cat["nossos"][nome] = min(noite, cat["nossos"].get(nome, noite))
                    continue
                k = "hidro" if h.get("hidro") else "sem_hidro"
                atual = cat[k].get(hid)
                if atual is None or noite < atual[2]:
                    cat[k][hid] = (h.get("nome"), h.get("nota"), noite)
        out[per] = cat
    return out


def faixas(scan: dict, noites: int = 2) -> dict:
    res = {}
    for per, cat in carregar(scan, noites).items():
        res[per] = {"nossos": {k: round(v, 2) for k, v in cat["nossos"].items()}}
        for k in ("hidro", "sem_hidro"):
            vals = [x[2] for x in cat[k].values()]
            top = [x[2] for x in cat[k].values() if (x[1] or 0) >= 9.0]
            if not vals:
                res[per][k] = {"n": 0}
                continue
            res[per][k] = {"n": len(vals), "p25": round(quantil(vals, .25)), "p50": round(statistics.median(vals)),
                           "p75": round(quantil(vals, .75)), "p90": round(quantil(vals, .90)),
                           "nota9_n": len(top), "nota9_p50": round(statistics.median(top)) if top else None,
                           "valores": sorted(round(v) for v in vals)}
    return res


def avaliar(scan: dict, precos: dict, fator: dict, noites: int = 2) -> list[dict]:
    fx = faixas(scan, noites)
    linhas = []
    for per, quartos in precos.items():
        if per not in fx:
            continue
        for q, enviado in quartos.items():
            c = CATEGORIA[q]
            f = fx[per].get(c) or {}
            if not f.get("n"):
                continue
            pub = float(enviado) * fator[POUSADA[q]]
            pos = "acima" if pub > f["p75"] else ("abaixo" if pub < f["p25"] else "faixa")
            linhas.append({"periodo": per, "quarto": q, "categoria": c, "enviado": enviado, "publico": round(pub),
                           "percentil": percentil(f["valores"], pub), "posicao": pos, "p25": f["p25"], "p50": f["p50"],
                           "p75": f["p75"], "nota9_p50": f["nota9_p50"]})
    return linhas


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("faixas")
    a.add_argument("--scan", required=True)
    a.add_argument("--noites", type=int, default=2)
    a.add_argument("--json")
    b = sub.add_parser("avaliar")
    b.add_argument("--scan", required=True)
    b.add_argument("--precos", required=True)
    b.add_argument("--fator", nargs="+", required=True, help="Recanto=0.575 Villa=0.55")
    b.add_argument("--noites", type=int, default=2)
    args = ap.parse_args(argv)
    scan = json.load(open(args.scan, encoding="utf-8"))
    if args.cmd == "faixas":
        fx = faixas(scan, args.noites)
        for per, d in fx.items():
            print(f"{per}: nossos {d['nossos']}")
            for k in ("hidro", "sem_hidro"):
                f = d[k]
                if f.get("n"):
                    print(f"  {k:9} n={f['n']:2} p25 R$ {f['p25']} | p50 R$ {f['p50']} | p75 R$ {f['p75']} | p90 R$ {f['p90']}"
                          f" | nota 9+ (n={f['nota9_n']}) p50 R$ {f['nota9_p50']}")
        if args.json:
            json.dump(fx, open(args.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return 0
    fator = {k: float(v) for k, v in (x.split("=") for x in args.fator)}
    precos = json.load(open(args.precos, encoding="utf-8"))
    for l in avaliar(scan, precos, fator, args.noites):
        print(f"{l['periodo']} {l['quarto']:8} {l['categoria']:9} enviado R$ {l['enviado']:>7} público ~R$ {l['publico']:>5}"
              f" p{l['percentil']:<3} {l['posicao']:6} (faixa R$ {l['p25']}-{l['p75']}, mediana R$ {l['p50']},"
              f" nota 9+ R$ {l['nota9_p50']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
