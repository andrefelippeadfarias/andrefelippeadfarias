"""Atualiza os arquivos do painel de receita (dono, 19/12: "Atualize nosso painel de receita 2 x ao dia").

Roda nas rotinas das 07:53 e das 19:53. Uso:
    python3 atualizar.py --pasta <rascunho>/painel_receita --reservas <get_pms_reservations.json> [--hoje AAAA-MM-DD]

1. Copia a pesquisa de concorrentes da Booking guardada em dados/painel_concorrentes (comp_*.json e
   estadias_*.json; refeita na revisão de segunda ou no começo do mês).
2. Lê o inventário do Beds24 de hoje a hoje + 730 com preço (beds24.py inventario --precos). Depois das 21:00 BRT o Beds24
   já está no dia seguinte (UTC) e não devolve a noite de hoje: passe --anterior com uma leitura de hoje feita antes das
   21:00; sem ela o script para (30/12: a noite saía vazia e o mês corrente ficava com um dia a menos).
3. Copia as reservas do PriceLabs (get_pms_reservations, estadias de 01/12/2026 a 31/12/2028, limit 1000: a resposta
   inteira, com success e data.data) como res24.json, com a situação de agora no Beds24 (`com_beds24`, 28/12): a lista do
   PriceLabs só é importada uma vez por dia, perto do meio-dia, e às 19:53 ainda trazia como ativas as canceladas do dia.
4. Roda montar_painel.py, analises_ia.py e plano_painel.py (quadro "Plano em vigor").
5. Aba Horizontes (dono, 21/12: "mantenha o nosso painel atualizado e de acordo com o plano ao menos 2x ao dia"):
   às 07:53, com --horizontes <pasta>, copia os 5 arquivos que a revisão do dia gerou (rotina.py preparar → painel/); sem a
   opção (19:53), mede de novo com a venda e o preço do Beds24 deste momento, sem chamada ao PriceLabs, e deixa o quadro
   "alinhamento de hoje" (acoes.json) como a revisão da manhã o publicou.
6. Escreve <pasta>/saida/enviar.json: os arquivos que mudaram desde a última atualização (sha256 guardado em
   dados/painel_concorrentes/ultimo_envio.json), para subir ao painel só o que mudou.
Não grava nada no PriceLabs nem no Beds24.
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(AQUI)
SKILL = os.path.dirname(SCRIPTS)
CONC = os.path.join(SKILL, "dados", "painel_concorrentes")
ARQUIVOS = ["dias.json", "meses_painel.json", "eventos.json", "concorrentes.json", "estadias_conc.json", "analises_ia.json",
            "plano.json"]
HORIZONTES = ["horizontes.json", "recomendacoes.json", "meses.json", "noites.json"]
FIM_CALENDARIO = "2028-06-10"    # depois daqui o PriceLabs não abre calendário e o Beds24 não tem preço


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def com_beds24(reservas, beds):
    """Lista do PriceLabs com a situação de agora no Beds24: a cancelada sai da receita, a trocada de suíte ou de data anda
    junto e a nova entra sem valor (conta como suíte vendida, não como receita). Devolve (lista, contagem)."""
    atual = {int(b["id"]): b for b in beds}
    ativa = {"new", "confirmed"}
    lista, n, vistas, contadas = [], {"canceladas": 0, "mudaram": 0, "novas": 0, "repetidas": 0}, set(), set()
    for r in reservas:
        i = int(str(r["reservation_id"]).split("_")[0])
        b = atual.get(i)
        vistas.add(i)
        if b and r.get("booking_status") == "booked":
            if i in contadas:       # a trocada de suíte às vezes aparece como ativa nas duas
                r = {**r, "booking_status": "cancelled"}
                n["repetidas"] += 1
            elif b["status"] not in ativa:
                r = {**r, "booking_status": "cancelled"}
                n["canceladas"] += 1
            else:
                contadas.add(i)
                noites = (dt.date.fromisoformat(b["departure"]) - dt.date.fromisoformat(b["arrival"])).days
                novo = {"listing_id": f"{b['propertyId']}___{b['roomId']}", "check_in": b["arrival"], "no_of_days": noites}
                if noites > 0 and any(r.get(k) != v for k, v in novo.items()):
                    r = {**r, **novo}
                    n["mudaram"] += 1
        lista.append(r)
    for i, b in atual.items():
        noites = (dt.date.fromisoformat(b["departure"]) - dt.date.fromisoformat(b["arrival"])).days
        if i not in vistas and b["status"] in ativa and noites > 0:
            lista.append({"listing_id": f"{b['propertyId']}___{b['roomId']}", "reservation_id": f"{i}___{b['roomId']}",
                          "check_in": b["arrival"], "no_of_days": noites, "booking_status": "booked", "rental_revenue": "0",
                          "total_cost": "0", "sem_valor": True})
            n["novas"] += 1
    return lista, n


def completar_hoje(inv, anterior, dia):
    """Põe em `inv` a noite `dia` que o Beds24 já não devolve, tirada de uma leitura anterior do mesmo dia. Devolve os quartos
    que continuam sem a noite."""
    faltam = []
    for q, noites in inv.items():
        if not isinstance(noites, dict) or dia in noites:
            continue
        x = ((anterior or {}).get(q) or {}).get(dia)
        if x:
            noites[dia] = x
        else:
            faltam.append(q)
    return faltam


def medir_horizontes(pasta, inv, hoje, saida):
    """Revisão por horizonte com o preço e a venda do Beds24 (mesmo cálculo da manhã, sem plano de alinhamento)."""
    cals = []
    for q, noites in inv.items():
        if not isinstance(noites, dict):     # aviso do inventário, não é quarto
            continue
        dias = [{"date": s, "user_price": x["price1"]} for s, x in sorted(noites.items())
                if s <= FIM_CALENDARIO and isinstance(x, dict) and x.get("price1")]
        p = os.path.join(pasta, f"cal24_{q}.json")
        with open(p, "w") as f:
            json.dump({"data": {"pricing_array": dias}}, f)
        cals.append(f"{q}={p}")
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "revisao_horizontes.py"), "--hoje", hoje.isoformat(), *cals,
                        "--inventario", os.path.join(pasta, "inv24.json"), "--fundo", "nenhum", "--painel", saida],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("revisão por horizonte falhou: " + r.stderr[-800:])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--horizontes", help="pasta com os 5 arquivos da revisão da manhã (rotina.py preparar)")
    ap.add_argument("--pasta", required=True)
    ap.add_argument("--reservas", required=True)
    ap.add_argument("--hoje")
    ap.add_argument("--anterior", help="inventário de hoje lido antes das 21:00 BRT (--precos --json), para a noite de hoje")
    a = ap.parse_args()
    hoje = dt.date.fromisoformat(a.hoje) if a.hoje else (dt.datetime.utcnow() - dt.timedelta(hours=3)).date()
    os.makedirs(a.pasta, exist_ok=True)

    for f in glob.glob(os.path.join(CONC, "comp_*.json")) + glob.glob(os.path.join(CONC, "estadias_*.json")):
        shutil.copy(f, a.pasta)

    res = json.load(open(a.reservas, encoding="utf-8"))
    if not res.get("success") or res.get("data", {}).get("next_page"):
        sys.exit("reservas incompletas: use limit 1000 (next_page precisa ser false)")
    fim = hoje + dt.timedelta(days=730)
    sys.path.insert(0, SCRIPTS)
    import beds24
    beds = beds24.reservas(hoje.replace(day=1).isoformat(), fim.isoformat(), beds24.token_de_acesso())
    res["data"]["data"], n = com_beds24(res["data"]["data"], beds)
    print("reservas acertadas pelo Beds24:", ", ".join(f"{v} {k}" for k, v in n.items()))
    with open(os.path.join(a.pasta, "res24.json"), "w", encoding="utf-8") as f:
        json.dump(res, f)

    with open(os.path.join(a.pasta, "inv24.json"), "w") as out:
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "beds24.py"), "inventario", "--de", hoje.isoformat(),
                            "--ate", fim.isoformat(), "--precos"], stdout=out, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        sys.exit("Beds24 falhou: " + r.stderr[-500:])
    inv_p = os.path.join(a.pasta, "inv24.json")
    inv = json.load(open(inv_p, encoding="utf-8"))
    ant = json.load(open(a.anterior, encoding="utf-8")) if a.anterior else None
    faltam = completar_hoje(inv, ant, hoje.isoformat())
    if faltam:
        sys.exit(f"o Beds24 não devolveu a noite de {hoje.isoformat()} ({', '.join(faltam)}): depois das 21:00 BRT passe "
                 "--anterior com o inventário lido hoje antes das 21:00")
    with open(inv_p, "w", encoding="utf-8") as f:
        json.dump(inv, f)

    for s in ("montar_painel.py", "analises_ia.py"):
        r = subprocess.run([sys.executable, "-I", os.path.join(AQUI, s), a.pasta, "--hoje", hoje.isoformat()],
                           capture_output=True, text=True)
        print(r.stdout.strip())
        if r.returncode != 0:
            sys.exit(f"{s} falhou: " + r.stderr[-800:])

    saida = os.path.join(a.pasta, "saida")
    r = subprocess.run([sys.executable, os.path.join(AQUI, "plano_painel.py"), a.pasta, "--hoje", hoje.isoformat()],
                       capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode != 0:
        sys.exit("plano_painel.py falhou: " + r.stderr[-800:])
    if a.horizontes:
        for f in HORIZONTES + ["acoes.json"]:
            shutil.copy(os.path.join(a.horizontes, f), saida)
        arquivos = ARQUIVOS + HORIZONTES + ["acoes.json"]
    else:
        with open(os.path.join(a.pasta, "inv24.json")) as f:
            medir_horizontes(a.pasta, json.load(f), hoje, saida)
        os.remove(os.path.join(saida, "acoes.json"))
        arquivos = ARQUIVOS + HORIZONTES

    ult_p = os.path.join(CONC, "ultimo_envio.json")
    ult = json.load(open(ult_p)) if os.path.exists(ult_p) else {}
    enviar = [f for f in arquivos if ult.get(f) != sha(os.path.join(saida, f))]
    json.dump({"hoje": hoje.isoformat(), "enviar": enviar, "sha": {f: sha(os.path.join(saida, f)) for f in arquivos}},
              open(os.path.join(saida, "enviar.json"), "w"), indent=1)
    print("mudaram:", ", ".join(enviar) or "nenhum")


if __name__ == "__main__":
    main()
