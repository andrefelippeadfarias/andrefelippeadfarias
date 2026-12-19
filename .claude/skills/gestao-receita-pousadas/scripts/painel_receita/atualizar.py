"""Atualiza os arquivos do painel de receita (dono, 19/12: "Atualize nosso painel de receita 2 x ao dia").

Roda nas rotinas das 07:53 e das 19:53. Uso:
    python3 atualizar.py --pasta <rascunho>/painel_receita --reservas <get_pms_reservations.json> [--hoje AAAA-MM-DD]

1. Copia a pesquisa de concorrentes da Booking guardada em dados/painel_concorrentes (comp_*.json e
   estadias_*.json; refeita na revisão de segunda ou no começo do mês).
2. Lê o inventário do Beds24 de hoje a hoje + 730 com preço (beds24.py inventario --precos).
3. Copia as reservas do PriceLabs (get_pms_reservations, estadias de 01/12/2026 a 31/12/2028, limit 1000: a resposta
   inteira, com success e data.data) como res24.json.
4. Roda montar_painel.py e analises_ia.py.
5. Escreve <pasta>/saida/enviar.json: os arquivos que mudaram desde a última atualização (sha256 guardado em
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
ARQUIVOS = ["dias.json", "meses_painel.json", "eventos.json", "concorrentes.json", "estadias_conc.json", "analises_ia.json"]


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasta", required=True)
    ap.add_argument("--reservas", required=True)
    ap.add_argument("--hoje")
    a = ap.parse_args()
    hoje = dt.date.fromisoformat(a.hoje) if a.hoje else (dt.datetime.utcnow() - dt.timedelta(hours=3)).date()
    os.makedirs(a.pasta, exist_ok=True)

    for f in glob.glob(os.path.join(CONC, "comp_*.json")) + glob.glob(os.path.join(CONC, "estadias_*.json")):
        shutil.copy(f, a.pasta)

    res = json.load(open(a.reservas, encoding="utf-8"))
    if not res.get("success") or res.get("data", {}).get("next_page"):
        sys.exit("reservas incompletas: use limit 1000 (next_page precisa ser false)")
    shutil.copy(a.reservas, os.path.join(a.pasta, "res24.json"))

    fim = hoje + dt.timedelta(days=730)
    with open(os.path.join(a.pasta, "inv24.json"), "w") as out:
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "beds24.py"), "inventario", "--de", hoje.isoformat(),
                            "--ate", fim.isoformat(), "--precos"], stdout=out, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        sys.exit("Beds24 falhou: " + r.stderr[-500:])

    for s in ("montar_painel.py", "analises_ia.py"):
        r = subprocess.run([sys.executable, "-I", os.path.join(AQUI, s), a.pasta, "--hoje", hoje.isoformat()],
                           capture_output=True, text=True)
        print(r.stdout.strip())
        if r.returncode != 0:
            sys.exit(f"{s} falhou: " + r.stderr[-800:])

    saida = os.path.join(a.pasta, "saida")
    ult_p = os.path.join(CONC, "ultimo_envio.json")
    ult = json.load(open(ult_p)) if os.path.exists(ult_p) else {}
    enviar = [f for f in ARQUIVOS if ult.get(f) != sha(os.path.join(saida, f))]
    json.dump({"hoje": hoje.isoformat(), "enviar": enviar, "sha": {f: sha(os.path.join(saida, f)) for f in ARQUIVOS}},
              open(os.path.join(saida, "enviar.json"), "w"), indent=1)
    print("mudaram:", ", ".join(enviar) or "nenhum")


if __name__ == "__main__":
    main()
