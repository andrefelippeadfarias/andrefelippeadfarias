"""Junta a `dados/lista_dono_precos.json` as buscas da Booking feitas pelo leitor-dados, direto do registro do agente.

O leitor não transcreve resposta que veio inteira na conversa (regra dele), então os números saem do .jsonl do agente:
    python3 scripts/lista_da_leitura.py <agent-*.jsonl ...> [--aplicar] [--reveillon <arquivo>]
Sem --aplicar só mostra a comparação com a leitura anterior. Busca sem hotel_names (Réveillon com hidro) vai ao arquivo."""
import argparse
import datetime as dt
import json
import re
import statistics as st
from pathlib import Path

DADOS = Path(__file__).resolve().parent.parent / "dados"


def buscas(arquivos: list[str]):
    """(entrada, resposta) de cada busca de hotéis do registro; a resposta grande é lida do arquivo que a ferramenta salvou."""
    for f in arquivos:
        usos = {}
        for linha in open(f, encoding="utf-8"):
            try:
                c = (json.loads(linha).get("message") or {}).get("content")
            except ValueError:
                continue
            for b in c if isinstance(c, list) else []:
                if b.get("type") == "tool_use" and "accommodations_search" in b["name"]:
                    usos[b["id"]] = b["input"]
                if b.get("type") == "tool_result" and b.get("tool_use_id") in usos:
                    t = b.get("content")
                    t = "".join(x.get("text", "") for x in t if isinstance(x, dict)) if isinstance(t, list) else t or ""
                    m = re.search(r"saved to:? (/\S+\.(?:txt|json))", t)
                    try:
                        yield usos[b["tool_use_id"]], json.loads(Path(m.group(1)).read_text() if m else t)
                    except (ValueError, OSError):
                        continue


def ler(arquivos: list[str], ids: set) -> tuple[list[dict], list[dict]]:
    """Estadias no formato do lista_dono_precos.json e as buscas livres (sem nome de hotel)."""
    est, livres = {}, []
    for e, r in buscas(arquivos):
        hs = [a for a in r.get("accommodations") or [] if a.get("price")]
        if not e.get("hotel_names"):
            livres.append({"checkin": e["checkin_date"], "checkout": e["checkout_date"],
                           "hoteis": [{"id": a["id"], "nome": a["name"], "total": a["price"]["book"]} for a in hs]})
            continue
        g = "G1" if "Pousada D'Biagy Premium" in e["hotel_names"] else "G2"
        est[(e["checkin_date"], e["checkout_date"], g)] = [
            {"id": a["id"], "total": a["price"]["book"], "taxas_fora": round(sum(
                c["amount"] for c in a["price"].get("charges") or [] if not c.get("included_in_display_price")), 2),
             "nota": (a.get("rating") or {}).get("review_score")} for a in hs if a["id"] in ids]
    return [{"checkin": k[0], "checkout": k[1], "grupo": k[2], "hoteis": v} for k, v in sorted(est.items())], livres


def juntar(atual: dict, novas: list[dict], em: str) -> dict:
    """Troca as estadias relidas e mantém as outras; estadia que voltou vazia não apaga a leitura anterior."""
    novas = [x for x in novas if x["hoteis"]]
    ch = {(x["checkin"], x["checkout"], x["grupo"]) for x in novas}
    cheias = {c[:2] for c in ch if (c[0], c[1], "G1") in ch and (c[0], c[1], "G2") in ch}
    fica = [x for x in atual["a_partir_de"] if (x["checkin"], x["checkout"]) not in cheias
            and (x["checkin"], x["checkout"], x.get("grupo")) not in ch]
    return {**atual, "lido_em": em, "a_partir_de": sorted(fica + novas, key=lambda x: (x["checkin"], x["checkout"], x.get("grupo") or ""))}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("arquivos", nargs="+")
    p.add_argument("--aplicar", action="store_true")
    p.add_argument("--reveillon")
    a = p.parse_args()
    nomes = {h["id"]: h["nome"] for h in json.loads((DADOS / "concorrentes_dono.json").read_text())["hoteis"]}
    arq = DADOS / "lista_dono_precos.json"
    atual = json.loads(arq.read_text())
    novas, livres = ler(a.arquivos, set(nomes))
    por = lambda l: {k: {h["id"]: h["total"] for x in l if (x["checkin"], x["checkout"]) == k for h in x["hoteis"] if h["id"] in nomes}
                     for k in sorted({(x["checkin"], x["checkout"]) for x in l})}
    antes, agora = por(atual["a_partir_de"]), por(novas)
    for k, v in agora.items():
        o = antes.get(k, {})
        mud = [f"{nomes[i][:24]} {o[i]:.0f} → {v[i]:.0f}" for i in v if i in o and abs(v[i] / o[i] - 1) > 0.01]
        print(f"{k[0]} → {k[1]}: {len(v)} hotéis, mínimo {min(v.values(), default=0):.0f}, mediana {st.median(v.values()) if v else 0:.0f}"
              f" (antes {st.median(o.values()) if o else 0:.0f}); " + ("; ".join(mud) or "sem mudança"))
    if a.reveillon:
        Path(a.reveillon).write_text(json.dumps(livres, ensure_ascii=False, indent=1))
    if a.aplicar:
        novo = juntar(atual, novas, dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"))
        arq.write_text(json.dumps(novo, ensure_ascii=False, indent=1) + "\n")
        print(f"gravado: {len(novas)} buscas em {arq.name}")


if __name__ == "__main__":
    main()
