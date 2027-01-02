"""Rotina única (dono, 18/12/2026: "faça uma integração de tudo que já fizemos até agora para que tudo funcione de forma
única, síncrona e perfeita").

Um comando encadeia, sobre a mesma fotografia dos dados, os passos locais que a rotina fazia em comandos soltos. Ele não
grava nada no PriceLabs nem no Beds24: só lê o Beds24 (scripts de sempre), roda os motores, junta e valida os planos e
escreve o resumo. Gravar continua na sessão, uma chamada por vez (SKILL.md, "Rotina única").

Uso:
  python3 rotina.py montar   --pasta <rascunho> --resultado <saída do workflow coleta-pricelabs> [--inventario inv.json]
  python3 rotina.py preparar --pasta <rascunho> --hoje AAAA-MM-DD --desde <UTC da rodada anterior>
                             [--natal-scan scan.json] [--fundo auto|nenhum|120,360,720] [--sem-beds24]
  python3 rotina.py leve     --pasta <rascunho> --hoje AAAA-MM-DD --desde <UTC da rodada anterior>

`montar`: a coleta vira `coleta.json` (o formato de sempre, que ocupacao.py, beds24.py comparar e validar_plano.py leem)
e, por quarto, `rc_<Q>.json` (formato do recálculo: o motor de pace, a revisão por horizonte e o validador leem) e
`ov_<Q>.json` (regras por data completas). Quando a coleta salvou as respostas cruas do PriceLabs na pasta (`cal_<Q>.json`
= get_listing_prices de hoje a hoje + 720; `ov_<Q>.json` = get_listing_date_overrides), tudo sai delas, sem números
copiados por agente. Na Afrodite (1 unidade), a venda vem do inventário do Beds24 quando houver (o calendário dela mostra
"Blocked" em noite vendida).

`preparar` (rotina completa), nesta ordem, cada passo com a saída na pasta:
   1. Beds24: inventário D0-D68 (com price1), reservas D0-D60, `rodada` (movimento, vigia e reservas abaixo, sem nomes);
   2. ocupação real (janelas do Beds24) e comparação Beds24 × PriceLabs (overbooking e bloqueio);
   3. auditoria do calendário (`calendario_12m.py auditar`: estadia, chegada/saída, janelas, lote do Beds24 para o dono);
   4. motor de pace nas noites com movimento desde a rodada anterior (escada de vendas e coerência) e a passada geral de
      60 noites, só para o relatório (as subidas seguem seguradas: ordem de 08/12 e plano de janeiro);
   5. revisão por horizonte (7 a 720 dias), com o plano de alinhamento e os arquivos do painel;
   6. Natal (até 26/12, com o scan da Booking): faixas da categoria;
   7. junta os planos (pace e alinhamento) num `plano_dia.json` e valida (`validar_plano.py`), com as fatias para gravar;
   8. `resumo.md`: o que a sessão lê para decidir e relatar.
`leve`: Beds24 (rodada e inventário D0-D68), diferença de inventário contra a rodada anterior, noites com movimento (as
que pedem recálculo e passo de pace) e a ocupação do Natal (até 26/12).
Sem dados de hóspedes em arquivo.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

QUARTOS = ["Q7", "Double", "Afrodite", "Q2", "VK7", "Balcony", "VK2"]
UNIDADES = {"Q7": 7, "Double": 6, "Afrodite": 1, "Q2": 2, "VK7": 7, "Balcony": 6, "VK2": 2}
POUSADA = {"Q7": "Recanto", "Double": "Recanto", "Afrodite": "Recanto", "Q2": "Recanto",
           "VK7": "Villa", "Balcony": "Villa", "VK2": "Villa"}
NOMES = {"Q7": "Moinhos", "Double": "Panorâmica I", "Afrodite": "Afrodite", "Q2": "Panorâmica II",
         "VK7": "King Spa 7", "Balcony": "Mansão", "VK2": "King Spa 2"}
NATAL = ["2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26"]
FIM_NATAL = "2026-12-26"
CAMPOS_DIA = ("date", "price", "user_price", "uncustomized_price", "min_stay", "booked_price", "booking_status",
              "unbookable", "multi_unit_occupancy", "demand_desc", "min_price", "max_price", "num_bookings")


# ---------------------------------------------------------------- utilidades
def ler_json(caminho: str):
    t = open(caminho, encoding="utf-8").read()
    i = min(x for x in (t.find("{"), t.find("[")) if x >= 0)
    return json.loads(t[i:])


def gravar_json(caminho: str, obj) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    return caminho


def desembrulhar(res):
    """Saída do Workflow ({summary, result}) ou o próprio resultado da coleta."""
    if isinstance(res, dict) and "result" in res and isinstance(res["result"], dict) and "rooms" in res["result"]:
        return res["result"]
    return res


def dias_do_calendario(j) -> tuple[list[dict], str | None]:
    """(dias, last_refreshed_at) de um get_listing_prices cru (data[0].data) ou de um recálculo (data.pricing_array)."""
    d = j.get("data", j) if isinstance(j, dict) else j
    if isinstance(d, dict) and "pricing_array" in d:
        return d["pricing_array"], d.get("last_refreshed_at") or (j.get("last_refreshed_at") if isinstance(j, dict) else None)
    if isinstance(d, list) and d and isinstance(d[0], dict) and "data" in d[0]:
        return d[0]["data"], d[0].get("last_refreshed_at")
    if isinstance(d, list):
        return d, None
    return [], None


def regras_cruas(j) -> list[dict]:
    if isinstance(j, list):
        return j
    d = j.get("data")
    if isinstance(d, dict) and isinstance(d.get("overrides"), list):
        return d["overrides"]
    return j.get("overrides") or []


def vendida_afrodite(inv: dict | None, data: str) -> str | None:
    x = ((inv or {}).get("Afrodite") or {}).get(data)
    if isinstance(x, dict) and x.get("numAvail") is not None:
        return "1" if int(x["numAvail"]) == 0 else "0"
    return None


# ---------------------------------------------------------------- 1. montar
def montar(pasta: str, resultado, inventario: dict | None = None) -> dict:
    """Escreve coleta.json, rc_<Q>.json e ov_<Q>.json na pasta; devolve {quarto: origem} ("cru" ou "coleta")."""
    res = desembrulhar(resultado) or {}
    hoje, fim = res.get("hoje"), res.get("fim")
    rooms = dict(res.get("rooms") or {})
    origem = {}
    for q in QUARTOS:
        cal_p, ov_p = os.path.join(pasta, f"cal_{q}.json"), os.path.join(pasta, f"ov_{q}.json")
        r = dict(rooms.get(q) or {})
        if os.path.exists(cal_p):
            dias, refreshed = dias_do_calendario(ler_json(cal_p))
            origem[q] = "cru"
        else:
            dias, refreshed = list(r.get("days") or []), r.get("last_refreshed_at")
            origem[q] = "coleta" if dias else "faltando"
        regras = regras_cruas(ler_json(ov_p)) if os.path.exists(ov_p) else list(r.get("overrides") or [])
        longo = []
        inv_q = (inventario or {}).get(q) or {}
        for x in dias:
            y = {k: x.get(k) for k in CAMPOS_DIA if k in x}
            # o Beds24 é a fonte das reservas (SKILL.md, rotina leve): onde o inventário cobre a noite, a ocupação sai
            # dele, e a venda que o PriceLabs ainda não viu já entra no motor sem gastar recálculo para medir
            iv = inv_q.get(x["date"][:10])
            if q != "Afrodite" and isinstance(iv, dict) and iv.get("numAvail") is not None:
                y["multi_unit_occupancy"] = f"{max(0, UNIDADES[q] - int(iv['numAvail']))}/{UNIDADES[q]}"
            if q == "Afrodite" and not y.get("multi_unit_occupancy"):
                v = vendida_afrodite(inventario, x["date"][:10])
                if v is not None:
                    y["num_bookings"] = v
                elif "num_bookings" not in y:
                    y["num_bookings"] = "1" if str(x.get("booking_status", "")).startswith("Booked") else "0"
            longo.append(y)
        gravar_json(os.path.join(pasta, f"rc_{q}.json"),
                    {"success": True, "data": {"last_refreshed_at": refreshed, "pricing_array": longo}})
        if not os.path.exists(ov_p):
            gravar_json(ov_p, {"success": True, "data": {"overrides": regras}})
        curto = [x for x in longo if (not hoje or x["date"][:10] >= hoje) and (not fim or x["date"][:10] <= fim)]
        rooms[q] = {**{k: v for k, v in r.items() if k not in ("days", "overrides")},
                    "listing_id": r.get("listing_id"), "last_refreshed_at": refreshed or r.get("last_refreshed_at"),
                    "days": curto, "overrides": regras, "units": UNIDADES[q]}
    out = {**{k: v for k, v in res.items() if k != "rooms"}, "rooms": rooms,
           "faltando": [q for q in QUARTOS if origem.get(q) == "faltando"]}
    gravar_json(os.path.join(pasta, "coleta.json"), out)
    return origem


# ---------------------------------------------------------------- passos
def rodar(passos: list, nome: str, cmd: list[str], saida: str | None = None, timeout: int = 600) -> subprocess.CompletedProcess | None:
    """Roda um script da pasta scripts, guarda a saída e registra o passo (ok, código, últimas linhas)."""
    try:
        p = subprocess.run([sys.executable] + cmd, cwd=AQUI, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        passos.append({"passo": nome, "ok": False, "codigo": None, "fim": "tempo esgotado"})
        return None
    if saida:
        with open(saida, "w", encoding="utf-8") as f:
            f.write(p.stdout)
            if p.stderr.strip():
                f.write("\n" + p.stderr)
    fim = (p.stdout.strip().splitlines() or p.stderr.strip().splitlines() or [""])[-1][:200]
    passos.append({"passo": nome, "ok": p.returncode == 0, "codigo": p.returncode, "fim": fim})
    return p


def noites_com_movimento(movimento: list[dict], hoje: dt.date, dias: int = 60) -> dict[str, list[str]]:
    """{quarto: [noites]} das reservas novas, canceladas e alteradas, de D0 a D`dias` (sem a noite da saída)."""
    out: dict[str, set] = {}
    for e in movimento or []:
        q, ch, n = e.get("quarto"), e.get("chegada"), int(e.get("noites") or 0)
        if q not in UNIDADES or not ch or n <= 0:
            continue
        d0 = dt.date.fromisoformat(ch[:10])
        for i in range(n):
            d = d0 + dt.timedelta(days=i)
            if 0 <= (d - hoje).days <= dias:
                out.setdefault(q, set()).add(d.isoformat())
    return {q: sorted(v) for q, v in out.items()}


def faixas_de_noites(noites: dict[str, list[str]]) -> list[str]:
    """Argumentos --noites do pace.py: Q7=2026-12-20..2026-12-21, em faixas contínuas."""
    args = []
    for q, ds in noites.items():
        ds = sorted(dt.date.fromisoformat(x) for x in ds)
        ini = ant = ds[0]
        for d in ds[1:] + [None]:
            if d is not None and (d - ant).days == 1:
                ant = d
                continue
            args.append(f"{q}={ini.isoformat()}" + (f"..{ant.isoformat()}" if ant != ini else ""))
            if d is not None:
                ini = ant = d
    return args


def diferenca_inventario(antes: dict | None, agora: dict, de: str | None = None, ate: str | None = None) -> list[dict]:
    """Mudanças de numAvail por quarto e noite entre duas leituras do inventário do Beds24."""
    out = []
    for q in QUARTOS:
        a, b = (antes or {}).get(q) or {}, agora.get(q) or {}
        for s in sorted(set(a) & set(b)):
            if (de and s < de) or (ate and s > ate) or not isinstance(a[s], dict) or not isinstance(b[s], dict):
                continue
            if a[s].get("numAvail") != b[s].get("numAvail"):
                out.append({"quarto": q, "data": s, "livres_antes": a[s].get("numAvail"), "livres_agora": b[s].get("numAvail")})
    return out


def diferenca_bloqueio(antes: dict | None, agora: dict, de: str | None = None, ate: str | None = None) -> list[dict]:
    """Mudanças de bloqueio (`override`: chegada, saída ou noite fechada) entre duas leituras. A skill está sem escrita no
    Beds24 desde 24/12: toda mudança destas foi feita na tela (26/12: a abertura de 26/12 passou 5 rotinas sem aviso)."""
    out = []
    for q in QUARTOS:
        a, b = (antes or {}).get(q) or {}, agora.get(q) or {}
        for s in sorted(set(a) & set(b)):
            if (de and s < de) or (ate and s > ate) or not isinstance(a[s], dict) or not isinstance(b[s], dict):
                continue
            x, y = a[s].get("override") or "none", b[s].get("override") or "none"
            if x != y:
                out.append({"quarto": q, "data": s, "antes": x, "agora": y})
    return out


def ocupacao_natal(inv: dict) -> list[dict]:
    lin = []
    for s in NATAL:
        r = sum(UNIDADES[q] - (inv.get(q, {}).get(s) or {}).get("numAvail", UNIDADES[q])
                for q in QUARTOS if POUSADA[q] == "Recanto")
        v = sum(UNIDADES[q] - (inv.get(q, {}).get(s) or {}).get("numAvail", UNIDADES[q])
                for q in QUARTOS if POUSADA[q] == "Villa")
        lin.append({"noite": s, "recanto": r, "villa": v, "total": r + v})
    return lin


def suite_entrada(ordens: dict, inv: dict, hoje: dt.date) -> list[dict]:
    """Suíte de entrada (dono, 18/12: "Vamos começar janeiro nas suites de entrada mais agressivos ... Nos dias que
    atingirmos 30% da capacidade do hotel subimos para valores normais"). Para cada ordem de preço por data com o campo
    `entrada` ({quarto: {limiar, ...}}), compara o estado de cada noite futura da ordem (entrada; normal quando a noite
    está em `noites_fora[quarto]`) com a lotação da pousada no Beds24: vendidas >= limiar pede "normal"; abaixo, "entrada".
    Devolve só as noites que precisam trocar. Noite sem leitura completa da pousada fica de fora (nada a decidir)."""
    out = []
    for o in (ordens or {}).values():
        cfg = o.get("entrada")
        if o.get("tipo") != "preco_por_data" or not isinstance(cfg, dict):
            continue
        nf = o.get("noites_fora") or {}
        for q, c in cfg.items():
            pous = POUSADA.get(q)
            if not pous:
                continue
            irmaos = [x for x in QUARTOS if POUSADA[x] == pous]
            for s in o.get("noites") or []:
                if s < hoje.isoformat() or s in (o.get("pela_lista") or []):  # preço pela lista do dono (4k)
                    continue
                leit = [(inv.get(x) or {}).get(s) for x in irmaos]
                if not all(isinstance(v, dict) and v.get("numAvail") is not None for v in leit):
                    continue
                vend = sum(UNIDADES[x] - int(v["numAvail"]) for x, v in zip(irmaos, leit))
                fora = (nf.get(q) or []) if isinstance(nf, dict) else nf
                estado = "normal" if s in fora else "entrada"
                quer = "normal" if vend >= int(c["limiar"]) else "entrada"
                if estado != quer:
                    fds = dt.date.fromisoformat(s).weekday() in (4, 5)
                    out.append({"ordem": o["id"], "quarto": q, "data": s, "vendidas": vend,
                                "capacidade": sum(UNIDADES[x] for x in irmaos), "de": estado, "para": quer,
                                "preco_entrada": c.get("fds" if fds else "sem"),
                                "preco_normal": ((o.get("precos_normais") or {}).get(s) or {}).get(q)})
    return out


def suite_entrada_md(trocas: list[dict]) -> list[str]:
    if not trocas:
        return []
    L = ["## Suíte de entrada (30% da pousada)", ""]
    for t in trocas:
        alvo = t["preco_normal"] if t["para"] == "normal" else t["preco_entrada"]
        L.append(f"- {NOMES.get(t['quarto'], t['quarto'])} {t['data']}: pousada com {t['vendidas']} de {t['capacidade']} "
                 f"→ {t['para']} (R$ {alvo if alvo is not None else 'pelo motor (Regra G)'}; ordem {t['ordem']})")
    L += ["", "Grave piso = teto com `excecao: dono` e o `ordem_id`; para \"normal\", ponha a noite em `noites_fora` da "
          "ordem (a Mansão volta ao motor e à Regra G); para \"entrada\", tire-a de lá. Atualize `estado` na ordem.", ""]
    return L


def depois_da_lista(mov: list[dict], arq: str | None = None) -> list[dict]:
    """Movimento posterior ao inventário do último plano gravado da lista: a venda que ele já contou não sobe o preço de novo, e
    a que entrou entre a leitura e a gravação não se perde."""
    arq = arq or os.path.join(AQUI, "..", "dados", "lista_dono_plano_gravado.json")
    g = ler_json(arq) if os.path.exists(arq) else {}
    em = (g.get("lido_em") or g.get("gravado_em") or "")[:19]
    return [m for m in mov if max(m.get("reservada_em") or "", m.get("cancelada_em") or "", m.get("alterada_em") or "") > em]


def so_cancelamento(mov: list[dict], hoje: dt.date, dias: int = 720) -> dict[str, list[str]]:
    """Noites em que o quarto só teve cancelamento, sem reserva nova: ali o preço da lista não sobe."""
    saiu = noites_com_movimento([m for m in mov if m.get("tipo") == "cancelada"], hoje, dias)
    entrou = noites_com_movimento([m for m in mov if m.get("tipo") == "nova"], hoje, dias)
    out = {q: [d for d in v if d not in entrou.get(q, [])] for q, v in saiu.items()}
    return {q: v for q, v in out.items() if v}


def lista_dono_md(passos: list, P: str, hoje: dt.date, inv_p: str, noites: dict | None = None,
                  cancelou: dict | None = None) -> list[str]:
    """Preço pela lista de concorrentes do dono (23 e 24/12, regras.md 4k). Na completa, D1 a D60 todo dia e o calendário
    inteiro (até D720) em dia de revisão funda, às segundas; na leve, só o quarto e a noite com venda ou cancelamento depois
    da última gravação da lista, em qualquer distância, e as suítes de `reavalia_leve` (Recanto, domingo a quinta). Deixa `plano_lista.json` e as fatias prontos; quem grava é a sessão."""
    import lista_dono
    from comum import carregar_quartos
    par, h = carregar_quartos()["parametros"]["lista_dono"], hoje.isoformat()
    # a noite de hoje só entra com preço de véspera: a suíte que reabre recebe o degrau do dia (dono, 02/01/2027)
    vesp = {q for q in lista_dono.UNIDADES if lista_dono.vespera_da_noite(par, hoje, q, 0)}
    vale = {q: [d for d in v if d > h or d == h and q in vesp] for q, v in (noites or {}).items()}
    so = faixas_de_noites({q: v for q, v in vale.items() if v})
    reav = [k for k in range(69) if lista_dono.reavalia_da_noite(par, hoje + dt.timedelta(k), k)] if noites is not None else []
    if noites is not None and not so and not reav:
        return []
    alcance = max([(dt.date.fromisoformat(d) - hoje).days for v in vale.values() for d in v] + reav) if so or reav else \
        720 if lista_dono.fundo_do_dia(hoje) else 60
    ate = hoje + dt.timedelta(alcance)
    if alcance > 68:  # o inventário da rotina vai só até D68
        inv_p = f"{P}/inv_lista.json"
        rodar(passos, "Beds24: inventário longo da lista", ["beds24.py", "inventario", "--de", hoje.isoformat(), "--ate",
              ate.isoformat(), "--precos", "--json", inv_p], f"{P}/inv_lista.log")
    pl = f"{P}/plano_lista.json"
    rodar(passos, "lista do dono: plano", ["lista_dono.py", "plano", "--hoje", hoje.isoformat(), "--de",
          (hoje if vesp else hoje + dt.timedelta(1)).isoformat(), "--ate", ate.isoformat(), "--inventario", inv_p,
          "--saida", pl, "--hoje-so-vespera"] + (["--noites"] + so if so else []) + (["--reavalia"] if reav else [])
          + (["--cancelou"] + faixas_de_noites(cancelou) if cancelou else []), f"{P}/plano_lista.txt")
    L = ["## Preço pela lista do dono (regras.md 4k)", ""]
    if not passos[-1]["ok"]:
        return L + [f"- não calculado: {passos[-1]['fim']}", ""]
    if ler_json(pl).get("itens"):
        ms = f"{P}/mesclado.json"
        rodar(passos, "lista do dono: validação", ["validar_plano.py", pl, "--hoje", hoje.isoformat(), "--fatias",
              f"{P}/fatias_lista"] + (["--precos", ms, "--horas", "14", "--aceitar-velho"] if os.path.exists(ms) else []),
              f"{P}/validacao_lista.txt")
        L.append(f"Validação: {'OK para gravar' if passos[-1]['ok'] else 'NÃO GRAVE'} (`plano_lista.json`, `fatias_lista/`).")
    else:
        L.append("Nenhum preço a mudar.")
    return L + ["", "```", ler_texto(f"{P}/plano_lista.txt"), "```", ""]


def plano_vigor_md(inv: dict, hoje: dt.date) -> list[str]:
    """Plano de faturamento (dono, 21/12): agenda das ordens, pacotes do Réveillon, degraus dos fins de semana e fim de
    semana protegido de corte. A checagem nunca derruba a rotina; o erro vai ao resumo."""
    try:
        import plano_vigor
        from comum import carregar_quartos
        from ordens import carregar_ordens
        return plano_vigor.markdown(plano_vigor.resumo(carregar_ordens(), inv, hoje, plano_vigor.carregar_curva(),
                                                       plano_vigor.noites_feriado(carregar_quartos())))
    except Exception as e:
        return ["## Plano de faturamento (dono, 21/12)", "", f"- não conferido: {e}", ""]


def escopo_md(inv: dict, hoje: dt.date, saida: str | None = None) -> list[str]:
    """Escopo de lotação (dono, 22/12): nós contra o mercado, noites travadas e caras. Nunca derruba a rotina."""
    try:
        import escopo_lotacao
        r = escopo_lotacao.tudo(inv, hoje)
        if r is None:
            return ["## Escopo de lotação (dono, 22/12)", "", "- sem mercado medido: rode `escopo_lotacao.py mercado`", ""]
        if saida:
            gravar_json(saida, r)
        return r["markdown"]
    except Exception as e:
        return ["## Escopo de lotação (dono, 22/12)", "", f"- não conferido: {e}", ""]


def proteger_fds(itens: list[dict], inv: dict | None, hoje: dt.date) -> tuple[list[dict], list[dict]]:
    """Tira do plano do dia os cortes em sexta e sábado de D0 a D7 no ritmo da curva própria (dono, 21/12, regra 3)."""
    if not inv or not itens:
        return itens, []
    import plano_vigor
    from comum import carregar_quartos
    prot = plano_vigor.fds_protegido(plano_vigor.carregar_curva(), inv, hoje,
                                     plano_vigor.noites_feriado(carregar_quartos()))
    return plano_vigor.tirar_cortes_protegidos(itens, prot)


def eventos_md(mov: list[dict]) -> list[str]:
    L = []
    for e in mov or []:
        L.append(f"- {e.get('tipo')}: {NOMES.get(e.get('quarto'), e.get('quarto'))} {e.get('chegada')} "
                 f"({e.get('noites')} noite(s), {e.get('canal')})")
    return L or ["- nenhuma reserva nova, cancelada ou alterada"]


# ---------------------------------------------------------------- 2. preparar (rotina completa)
def preparar(a) -> int:
    P, hoje = os.path.abspath(a.pasta), dt.date.fromisoformat(a.hoje)
    passos: list[dict] = []
    rc = [f"{q}={P}/rc_{q}.json" for q in QUARTOS]
    ov = [f"{q}={P}/ov_{q}.json" for q in QUARTOS]
    d68, d60 = (hoje + dt.timedelta(days=68)).isoformat(), (hoje + dt.timedelta(days=60)).isoformat()
    inv_p, res_p, rod_p = f"{P}/inv_precos.json", f"{P}/reservas.json", f"{P}/rodada.json"
    if not a.sem_beds24:
        rodar(passos, "Beds24: inventário D0-D68", ["beds24.py", "inventario", "--de", a.hoje, "--ate", d68, "--precos",
                                                     "--json", inv_p], f"{P}/inv.log")
        rodar(passos, "Beds24: reservas D0-D60", ["beds24.py", "reservas", "--de", a.hoje, "--ate", d60, "--json", res_p],
              f"{P}/reservas.log")
        rodar(passos, "Beds24: rodada (movimento, vigia, abaixo)",
              ["beds24.py", "rodada", "--desde", a.desde, "--json", rod_p, "--inventario", inv_p], f"{P}/rodada.txt")
    inv = ler_json(inv_p) if os.path.exists(inv_p) else None
    if os.path.exists(f"{P}/mercado_bairro.json"):
        rodar(passos, "ocupação do mercado (PriceLabs, dados do bairro)",
              ["escopo_lotacao.py", "mercado", "--bruto", f"{P}/mercado_bairro.json", "--em", a.hoje], f"{P}/mercado.log")
    # a coleta montada de novo com o inventário (Afrodite pelo Beds24)
    if os.path.exists(f"{P}/coleta.json"):
        montar(P, ler_json(f"{P}/coleta.json"), inv)
        passos.append({"passo": "coleta montada (rc_, ov_)", "ok": True, "codigo": 0, "fim": ""})
    rodar(passos, "ocupação do calendário (PriceLabs)", ["ocupacao.py", f"{P}/coleta.json", "--noites", "14"],
          f"{P}/ocupacao.txt")
    if not a.sem_beds24:
        rodar(passos, "ocupação real (janelas do Beds24)", ["beds24.py", "janelas", "--hoje", a.hoje, "--reservas", res_p],
              f"{P}/janelas_b24.json")
        rodar(passos, "Beds24 × PriceLabs (overbooking e bloqueio)",
              ["beds24.py", "comparar", "--coleta", f"{P}/coleta.json", "--de", a.hoje, "--ate", d60, "--reservas", res_p],
              f"{P}/comparar.json")
    rodar(passos, "auditoria do calendário (estadia, chegada/saída, janelas)",
          ["calendario_12m.py", "auditar", "--hoje", a.hoje, *rc, "--inventario", inv_p, "--json", f"{P}/auditoria.json",
           "--plano-beds24", f"{P}/lote_b24_sab.json", "--janelas-json", f"{P}/janelas.json",
           "--lote-unico", f"{P}/lote_b24_unico.json"], f"{P}/auditoria.txt")
    rodada = ler_json(rod_p) if os.path.exists(rod_p) else {}
    mov = rodada.get("movimento") if isinstance(rodada, dict) else None
    noites = noites_com_movimento(mov or [], hoje)
    planos = []
    jan = ["--janelas", f"{P}/janelas.json"] if os.path.exists(f"{P}/janelas.json") else []
    if noites:
        p = rodar(passos, "motor de pace nas noites com movimento",
                  ["pace.py", "plano", "--hoje", a.hoje, *rc, "--dias", "60", "--regras", *ov, *jan,
                   "--noites", *faixas_de_noites(noites), "--saida", f"{P}/plano_pace_eventos.json"],
                  f"{P}/pace_eventos.txt")
        if p and p.returncode == 0 and os.path.exists(f"{P}/plano_pace_eventos.json"):
            planos.append(f"{P}/plano_pace_eventos.json")
    rodar(passos, "motor de pace, passada geral de 60 noites (só relatório)",
          ["pace.py", "plano", "--hoje", a.hoje, *rc, "--dias", "60", "--regras", *ov, *jan,
           "--saida", f"{P}/plano_pace_geral.json", "--sem-registro"], f"{P}/pace_geral.txt")
    hz = ["revisao_horizontes.py", "--hoje", a.hoje, *rc, "--regras", *ov, "--fundo", a.fundo,
          "--saida-json", f"{P}/horizontes.json", "--md", f"{P}/horizontes.md", "--plano", f"{P}/plano_alinhamento.json",
          "--painel", f"{P}/painel"]
    if inv is not None:
        hz += ["--inventario", inv_p]
    p = rodar(passos, "revisão por horizonte (7 a 720 dias)", hz, f"{P}/horizontes.log")
    if p and p.returncode == 0 and os.path.exists(f"{P}/plano_alinhamento.json"):
        planos.append(f"{P}/plano_alinhamento.json")
    if a.natal_scan and a.hoje <= FIM_NATAL:
        rodar(passos, "Natal: faixas da categoria", ["natal_categoria.py", "faixas", "--scan", a.natal_scan],
              f"{P}/natal.txt")
    # juntar e validar
    import reveillon_250k
    itens_planos = [ler_json(x) for x in planos]
    junto = reveillon_250k.juntar_planos(itens_planos) if itens_planos else {"hoje": a.hoje, "itens": []}
    junto["hoje"] = a.hoje
    junto["itens"], protegidos = proteger_fds(junto.get("itens") or [], inv, hoje)
    if protegidos:
        gravar_json(f"{P}/fds_protegidos.json", protegidos)
    gravar_json(f"{P}/plano_dia.json", junto)
    rodar(passos, "mescla do calendário para o validador",
          ["mesclar_recalculo.py", f"{P}/coleta.json", f"{P}/mesclado.json", *rc], f"{P}/mesclar.log")
    validacao = None
    if junto["itens"]:
        validacao = rodar(passos, "validação do plano do dia",
                          ["validar_plano.py", f"{P}/plano_dia.json", "--precos", f"{P}/mesclado.json", "--horas", "6",
                           "--fatias", f"{P}/fatias"], f"{P}/validar.txt")
    gravar_json(f"{P}/passos.json", passos)
    open(f"{P}/resumo.md", "w", encoding="utf-8").write(
        resumo_completo(P, hoje, passos, rodada, noites, junto, validacao, inv, a, protegidos))
    print(open(f"{P}/resumo.md", encoding="utf-8").read())
    return 0 if all(x["ok"] for x in passos) else 1


def ler_texto(caminho: str, ultimas: int | None = None) -> str:
    if not os.path.exists(caminho):
        return ""
    t = open(caminho, encoding="utf-8").read().strip()
    if ultimas:
        t = "\n".join(t.splitlines()[-ultimas:])
    return t


def resumo_completo(P, hoje, passos, rodada, noites, junto, validacao, inv, a, protegidos=()) -> str:
    L = [f"# Rotina completa — {hoje.isoformat()} (rotina.py preparar)", ""]
    L += ["## Passos", ""] + [f"- {'✅' if x['ok'] else '❌'} {x['passo']}" + ("" if x["ok"] else f" — {x['fim']}")
                              for x in passos] + [""]
    if isinstance(rodada, dict) and rodada:
        L += ["## Beds24 desde a rodada anterior", ""] + eventos_md(rodada.get("movimento"))
        vig = rodada.get("vigia") or rodada.get("alertas") or []
        vig = (vig.get("alertas") or []) if isinstance(vig, dict) else vig
        if vig:
            L += ["", f"Vigia: {len(vig)} alerta(s) de segurança (topo do relatório)."]
        if rodada.get("valores_nao_lidos"):
            L += ["", f"Valores não lidos em {rodada['valores_nao_lidos']} reserva(s): o acesso ao Beds24 não traz preço "
                      "(pendência beds24-token-sem-valores-1812); a comparação com o planejado vem do PriceLabs."]
        ab = rodada.get("abaixo") or []
        if ab:
            L += [f"Reservas abaixo do planejado: {len(ab)} (nomes só na tela: `reservas_abaixo.py --nomes`)."]
        L.append("")
    comp = ler_texto(f"{P}/comparar.json")
    if comp:
        L += ["## Beds24 × PriceLabs", "", "sem divergência" if comp.strip() in ("[]", "") else
              "divergências em `comparar.json` (overbooking vai ao topo do relatório)", ""]
    ocup = ler_texto(f"{P}/ocupacao.txt")
    if ocup:
        L += ["## Ocupação (calendário do PriceLabs)", "", ocup.split("Noites (")[0].strip(), ""]
    aud = ler_texto(f"{P}/auditoria.txt", 6)
    if aud:
        L += ["## Auditoria do calendário (lote do Beds24 fica com o dono)", "", "```", aud, "```", ""]
    L += ["## Motor de pace", ""]
    if noites:
        L.append("Noites com movimento: " + ", ".join(f"{NOMES[q]} {len(v)}" for q, v in noites.items()) + ".")
        pe = f"{P}/plano_pace_eventos.json"
        if os.path.exists(pe):
            for i in ler_json(pe).get("itens", []):
                L.append(f"- {NOMES.get(i['quarto'], i['quarto'])} {i['data']}: {i.get('preco_antes')} → "
                         f"{i.get('min_price')} ({(i.get('motivo') or '')[:90]})")
    else:
        L.append("Sem noites com movimento desde a rodada anterior.")
    geral = ler_texto(f"{P}/pace_geral.txt")
    if geral:
        L += ["", "Passada geral (só relatório): " + " ".join(geral.splitlines()[2:4]).strip()]
    L.append("")
    hz = ler_texto(f"{P}/horizontes.md")
    if hz:
        L += ["## Revisão por horizonte", "", hz.split("## Recomendações")[0].replace("# Revisão por horizonte", "###")
              .strip(), ""]
    if a.natal_scan and hoje.isoformat() <= FIM_NATAL:
        L += ["## Natal", ""]
        if inv:
            L += ["| Noite | Recanto (de 16) | Villa (de 15) | Total (de 31) |", "|---|---|---|---|"]
            L += [f"| {x['noite'][8:10]}/{x['noite'][5:7]} | {x['recanto']} | {x['villa']} | {x['total']} |"
                  for x in ocupacao_natal(inv)]
        L += ["", "```", ler_texto(f"{P}/natal.txt", 12), "```", ""]
    if inv:
        try:
            from ordens import carregar_ordens
            L += suite_entrada_md(suite_entrada(carregar_ordens(), inv, hoje))
        except Exception as e:  # a checagem nunca derruba a rotina; o erro vai ao resumo
            L += ["## Suíte de entrada (30% da pousada)", "", f"- não conferida: {e}", ""]
        L += plano_vigor_md(inv, hoje)
        L += lista_dono_md(passos, P, hoje, f"{P}/inv_precos.json")
        L += escopo_md(inv, hoje, f"{P}/escopo.json")
    if protegidos:
        L += ["Cortes retirados do plano do dia (fim de semana no ritmo da curva própria): "
              + ", ".join(f"{NOMES.get(i['quarto'], i['quarto'])} {i['data']}" for i in protegidos) + ".", ""]
    n = len(junto.get("itens") or [])
    L += ["## Plano do dia", "", f"{n} item(ns) (pace nas noites com movimento + alinhamento de 61 a 720 dias)."]
    if validacao is not None:
        L += ["", "```", ler_texto(f"{P}/validar.txt", 12), "```"]
    L += ["", "Antes de gravar: `get_user_logs` (mudança manual), uma chamada por vez, conferir a resposta, "
          "`pace.py registrar` com os itens de pace gravados, recálculo e `sync_now` só de D0-D7 (travas da cota).", ""]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- 3. leve
def leve(a) -> int:
    P, hoje = os.path.abspath(a.pasta), dt.date.fromisoformat(a.hoje)
    passos: list[dict] = []
    d68 = (hoje + dt.timedelta(days=68)).isoformat()
    inv_p, rod_p, ant_p = f"{P}/inv_precos.json", f"{P}/rodada.json", f"{P}/inv_anterior.json"
    if os.path.exists(inv_p):
        os.replace(inv_p, ant_p)
    rodar(passos, "Beds24: inventário D0-D68", ["beds24.py", "inventario", "--de", a.hoje, "--ate", d68, "--precos",
                                                 "--json", inv_p], f"{P}/inv.log")
    rodar(passos, "Beds24: rodada (movimento, vigia, abaixo)",
          ["beds24.py", "rodada", "--desde", a.desde, "--json", rod_p, "--inventario", inv_p], f"{P}/rodada.txt")
    inv = ler_json(inv_p) if os.path.exists(inv_p) else {}
    antes = ler_json(ant_p) if os.path.exists(ant_p) else None
    rodada = ler_json(rod_p) if os.path.exists(rod_p) else {}
    mov = rodada.get("movimento") if isinstance(rodada, dict) else []
    noites = noites_com_movimento(mov or [], hoje)
    dif = diferenca_inventario(antes, inv, a.hoje, d68) if antes else []
    L = [f"# Rotina leve — {hoje.isoformat()} (rotina.py leve)", ""]
    L += [f"- {'✅' if x['ok'] else '❌'} {x['passo']}" + ("" if x["ok"] else f" — {x['fim']}") for x in passos] + [""]
    L += ["## Beds24 desde a rodada anterior", ""] + eventos_md(mov) + [""]
    if dif:
        L += ["## Inventário mudou (inclusive troca de quarto ou data sem reserva nova)", ""]
        L += [f"- {NOMES[x['quarto']]} {x['data']}: livres {x['livres_antes']} → {x['livres_agora']}" for x in dif[:30]]
        L.append("")
    blo = diferenca_bloqueio(antes, inv, a.hoje, d68) if antes else []
    if blo:
        L += ["## 🔓 Bloqueio mudou no Beds24 (feito na tela: avisar o dono, não desfazer)", ""]
        L += [f"- {NOMES[x['quarto']]} {x['data']}: {x['antes']} → {x['agora']}" for x in blo[:30]]
        L.append("")
    if noites:
        L += ["## Pedem recálculo e passo de pace (cota: `cota_recalculo.py pode`)", "",
              "`--noites` " + " ".join(faixas_de_noites(noites)), ""]
    else:
        L += ["Sem movimento: nenhuma chamada ao PriceLabs nesta rodada (plano de redução de chamadas).", ""]
    if inv:
        try:
            from ordens import carregar_ordens
            L += suite_entrada_md(suite_entrada(carregar_ordens(), inv, hoje))
        except Exception as e:  # a checagem nunca derruba a rotina; o erro vai ao resumo
            L += ["## Suíte de entrada (30% da pousada)", "", f"- não conferida: {e}", ""]
        L += plano_vigor_md(inv, hoje)
        novos = depois_da_lista(mov or [])
        L += lista_dono_md(passos, P, hoje, inv_p, noites_com_movimento(novos, hoje, 720), so_cancelamento(novos, hoje))
        L += escopo_md(inv, hoje, f"{P}/escopo.json")
    if a.hoje <= FIM_NATAL and inv:
        L += ["## Natal", "", "| Noite | Recanto (de 16) | Villa (de 15) | Total (de 31) |", "|---|---|---|---|"]
        L += [f"| {x['noite'][8:10]}/{x['noite'][5:7]} | {x['recanto']} | {x['villa']} | {x['total']} |"
              for x in ocupacao_natal(inv)]
        L.append("")
    open(f"{P}/resumo_leve.md", "w", encoding="utf-8").write("\n".join(L) + "\n")
    gravar_json(f"{P}/passos_leve.json", passos)
    print("\n".join(L))
    return 0 if all(x["ok"] for x in passos) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("montar")
    m.add_argument("--pasta", required=True)
    m.add_argument("--resultado", required=True)
    m.add_argument("--inventario")
    p = sub.add_parser("preparar")
    p.add_argument("--pasta", required=True)
    p.add_argument("--hoje", required=True)
    p.add_argument("--desde", required=True)
    p.add_argument("--natal-scan")
    p.add_argument("--fundo", default="auto")
    p.add_argument("--sem-beds24", action="store_true", help="usa inv_precos.json, reservas.json e rodada.json da pasta")
    lv = sub.add_parser("leve")
    lv.add_argument("--pasta", required=True)
    lv.add_argument("--hoje", required=True)
    lv.add_argument("--desde", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "montar":
        os.makedirs(a.pasta, exist_ok=True)
        inv = ler_json(a.inventario) if a.inventario else None
        origem = montar(os.path.abspath(a.pasta), ler_json(a.resultado), inv)
        print(json.dumps(origem, ensure_ascii=False))
        return 0 if "faltando" not in origem.values() else 1
    if a.cmd == "preparar":
        return preparar(a)
    return leve(a)


if __name__ == "__main__":
    sys.exit(main())
