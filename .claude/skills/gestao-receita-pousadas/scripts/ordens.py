"""Ordens literais do dono (dados/ordens_dono.json): quem libera exceção no validador e quem congela uma noite.

Criado em 30/10/2026. Antes, os scripts carimbavam `"excecao": "dono"` sozinhos (escada, Regra J, ordem do Recanto) e a
trava "preço fixo só com ordem expressa do dono" não era verificável. Agora todo item com excecao "dono" leva `ordem_id`;
o validador confere se a ordem existe, cobre o quarto e a noite e ainda vale. Ordem vencida = item barrado.

Uso:
  python3 ordens.py listar [--hoje AAAA-MM-DD]
  python3 ordens.py manual --quarto Q7 --de AAAA-MM-DD --ate AAAA-MM-DD --texto "..." [--dias-congelados 7]
      (registra uma mudança feita pela tela do PriceLabs; a noite fica congelada para os scripts por 7 dias)

Tipos de ordem: preco_por_data (o motor não mexe na noite), piso_por_data (o motor trata a noite com o piso do dono no
lugar dos pisos padrão; 31/10), regra (regra permanente aplicada por script), manual (congela a noite por 7 dias).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comum import PASTA_SKILL, data, hoje_brt  # noqa: E402

ARQ_ORDENS = PASTA_SKILL / "dados" / "ordens_dono.json"


def carregar_ordens(caminho: Path | str | None = None) -> dict:
    """{id: ordem}. Sem arquivo, dicionário vazio (o validador então barra toda excecao 'dono')."""
    p = Path(caminho or ARQ_ORDENS)
    if not p.exists():
        return {}
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    ordens = {o["id"]: o for o in d.get("ordens", [])}
    for o in ordens.values():  # ordem da lista de concorrentes: os preços gravados moram no arquivo do plano (24/12)
        arq = p.parent / str(o.get("precos_enviados_em") or "")
        if o.get("precos_enviados_em") and arq.is_file():
            with open(arq, encoding="utf-8") as f:
                g = json.load(f).get("precos") or {}
            o["precos_enviados"] = {**{n: v for n, v in g.items() if o["de"] <= n <= o["ate"]}, **(o.get("precos_enviados") or {})}
    return ordens


def cobre(ordem: dict, quarto: str, d: date) -> bool:
    """A ordem cobre o quarto e a noite. `noites_fora` (04/11): noites que passaram para uma ordem mais nova do dono
    (ex.: faixas de 04/11), em lista (todos os quartos) ou {quarto: [noites]}; a ordem antiga fica no arquivo como
    registro, mas não vale mais nelas."""
    quartos = ordem.get("quartos") or []
    if "*" not in quartos and quarto not in quartos:
        return False
    nf = ordem.get("noites_fora") or []
    if isinstance(nf, dict):  # {quarto: [noites]}: só esses quartos saem (ex.: suítes; a Balcony fica na ordem dela)
        if d.isoformat() in (nf.get(quarto) or []):
            return False
    elif d.isoformat() in nf:
        return False
    return data(ordem["de"]) <= d <= data(ordem["ate"])


def ordem_valida(ordens: dict, ordem_id: str | None, quarto: str, d: date) -> dict | None:
    """A ordem, se existe e cobre o quarto e a noite; senão None. Revisão 02/11: ordem com `noites` só vale nessas
    noites, e ordem de acompanhamento (gatilho a conferir) não libera exceção nenhuma por si."""
    o = ordens.get(ordem_id or "")
    if not o or not cobre(o, quarto, d) or o.get("tipo") == "acompanhamento":
        return None
    if o.get("noites") and d.isoformat() not in o["noites"]:
        return None
    return o


def congelada(ordens: dict, quarto: str, d: date) -> dict | None:
    """Noite com mudança manual do dono pela tela ainda vigente: nenhum script mexe nela (SKILL.md: 'respeite e registre')."""
    for o in ordens.values():
        if o.get("tipo") == "manual" and cobre(o, quarto, d):
            return o
    return None


def ordens_por_data(ordens: dict, quarto: str, d: date) -> list[dict]:
    """Ordens de preço por data do dono (6b) que cobrem a noite: o motor de pace não mexe nessas noites."""
    return [o for o in ordens.values() if o.get("tipo") == "preco_por_data" and cobre(o, quarto, d)]


def vendidas_base_escada(ordens: dict, quarto: str, d: date) -> tuple[int, dict] | None:
    """Ponto de partida da escada de vendas (dono 02/11, "Pode fazer": a base do mercado passa à mediana da lista medida
    em 01/11 e "a escada continua subindo a cada reserva"): uma ordem com `vendidas_base` {curto: {noite: n}} diz quantas
    vendidas a noite já tinha quando a régua mudou; a escada conta só as reservas que entrarem depois. Na suíte de 1-2
    unidades, n é o da pousada (a mesma contagem que move a reta). None sem ordem."""
    for o in ordens.values():
        if not cobre(o, quarto, d):
            continue
        v = ((o.get("vendidas_base") or {}).get(quarto) or {}).get(d.isoformat())
        if v is not None:
            return int(v), o
    return None


def piso_da_ordem(ordens: dict, quarto: str, d: date) -> tuple[float, dict] | None:
    """Ordem do dono do tipo piso_por_data (31/10): o piso enviado que o dono fixou para o quarto naquelas noites
    (`pisos_enviados` {curto: reais}, opcionalmente só nas `noites` listadas). O motor de pace TRATA a noite, com esse
    valor no lugar dos pisos padrão do dono; se houver mais de uma, vale o menor. None sem ordem."""
    achados = []
    for o in ordens.values():
        # 19/11: ordem de preço por data com `precos_enviados` {noite: {quarto: reais}} (plano liberado, régua comparável
        # de 22-23/11): o preço fixado pelo dono é o piso daquela noite (a auditoria não o sobe aos pisos padrão)
        if o.get("tipo") == "preco_por_data" and cobre(o, quarto, d) and \
                (not o.get("noites") or d.isoformat() in o["noites"]):
            v = ((o.get("precos_enviados") or {}).get(d.isoformat()) or {}).get(quarto)
            if v is not None:
                achados.append((float(v), o))
            continue
        # alvo_por_data (dono, 01/11) também traz o piso dele (o limite de segurança) no lugar dos pisos padrão
        if o.get("tipo") not in ("piso_por_data", "alvo_por_data") or not cobre(o, quarto, d):
            continue
        if o.get("noites") and d.isoformat() not in o["noites"]:
            continue
        v = (o.get("pisos_enviados") or {}).get(quarto)
        if v is not None:
            achados.append((float(v), o))
    return min(achados, key=lambda x: x[0]) if achados else None


def alvo_da_ordem(ordens: dict, quarto: str, d: date) -> dict | None:
    """Ordem do dono do tipo alvo_por_data (01/11: "baixar o valor para a base do mercado para forçar as reservas"):
    nas noites cobertas (opcionalmente só as `noites` listadas), o motor de pace usa no máximo o percentil `percentil` da
    âncora como alvo (noite à frente da curva não desce) e, com `passo_livre`, desce direto ao alvo, sem o limite de
    passo por antecedência; o piso é o `pisos_enviados` da ordem (piso_da_ordem). Com mais de uma, vale a de menor
    percentil. None sem ordem."""
    achados = []
    for o in ordens.values():
        if o.get("tipo") != "alvo_por_data" or not cobre(o, quarto, d):
            continue
        if o.get("noites") and d.isoformat() not in o["noites"]:
            continue
        achados.append(o)
    return min(achados, key=lambda o: float(o.get("percentil", 50))) if achados else None


def registrar_manual(quarto: str, de: str, ate: str, texto: str, dias_congelados: int = 7,
                     caminho: Path | str | None = None, hoje: date | None = None) -> dict:
    p = Path(caminho or ARQ_ORDENS)
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    hoje = hoje or hoje_brt()
    oid = f"manual-{hoje.isoformat()}-{quarto.lower()}-{de}"
    fim = min(data(ate), hoje + timedelta(days=dias_congelados))
    o = {"id": oid, "data": hoje.isoformat(), "texto": texto, "quartos": [quarto], "de": de,
         "ate": fim.isoformat(), "tipo": "manual", "libera": []}
    d["ordens"] = [x for x in d.get("ordens", []) if x["id"] != oid] + [o]
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return o


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("listar")
    ls.add_argument("--hoje")
    mn = sub.add_parser("manual")
    mn.add_argument("--quarto", required=True)
    mn.add_argument("--de", required=True)
    mn.add_argument("--ate", required=True)
    mn.add_argument("--texto", required=True)
    mn.add_argument("--dias-congelados", type=int, default=7)
    a = ap.parse_args(argv)
    if a.cmd == "listar":
        hoje = data(a.hoje) if a.hoje else hoje_brt()
        for o in carregar_ordens().values():
            vig = "vigente" if data(o["de"]) <= hoje <= data(o["ate"]) else ("futura" if data(o["de"]) > hoje else "vencida")
            print(f"{o['id']:45} {o.get('tipo', ''):15} {o['de']}→{o['ate']} {vig:8} {','.join(o.get('quartos') or [])}")
        return 0
    o = registrar_manual(a.quarto, a.de, a.ate, a.texto, a.dias_congelados)
    print(json.dumps(o, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
