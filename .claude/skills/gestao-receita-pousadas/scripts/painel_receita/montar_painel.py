"""Monta os arquivos do painel de receita (Recanto dos Moinhos e Villa Dolce Amore), mês a mês por 24 meses.

Entradas (todas lidas do disco, sem rede):
- inv24.json: inventário do Beds24 (beds24.py inventario --precos), de hoje a hoje + 730: unidades livres e price1 por noite.
- res24.json: get_pms_reservations do PriceLabs (estadias de 12/2026 a 12/2028): valor das reservas (rental_revenue).
- comp_*.json: busca da Booking por coordenadas (3 km do Capivari, filtro hidromassagem, café incluído, 2 adultos).
- dados da skill: plano_24_meses.json (metas mensais), sazonalidade.json (níveis de demanda, eventos, mercado do PriceLabs),
  quartos.json (feriados com regra própria, fatores de vitrine), ancora_mercado.json (p25/p50 do mercado com hidro),
  concorrentes_hidro_vista.json (classe A: hidro no quarto confirmado).
Uso: python3 montar_painel.py <pasta das entradas> [--hoje AAAA-MM-DD]
Saídas em <pasta>/saida: dias.json, meses_painel.json, eventos.json, concorrentes.json, estadias_conc.json.
Depois rode analises_ia.py com a mesma pasta e envie os arquivos ao painel (references/ferramentas.md, "Painel de receita").
"""
import datetime as dt
import glob
import json
import math
import os
import statistics as st
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lista_dono as ld  # noqa: E402
import plano_vigor as pv  # noqa: E402

_args = [a for a in sys.argv[1:]]
_hoje = None
if "--hoje" in _args:
    i = _args.index("--hoje"); _hoje = _args[i + 1]; del _args[i:i + 2]
AQUI = os.path.abspath(_args[0]) if _args else os.getcwd()   # pasta com inv24.json, res24.json e comp_*.json
DADOS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "dados")
SAIDA = os.path.join(AQUI, "saida")
os.makedirs(SAIDA, exist_ok=True)

HOJE = dt.date.fromisoformat(_hoje) if _hoje else (dt.datetime.utcnow() - dt.timedelta(hours=3)).date()
FIM = HOJE + dt.timedelta(days=730)
FIM_PRECO = dt.date(2028, 6, 10)   # o calendário do PriceLabs vai até aqui; depois o Beds24 não tem preço
UNI = {"Q7": 7, "Double": 6, "Afrodite": 1, "Q2": 2, "VK7": 7, "Balcony": 6, "VK2": 2}
POU = {"Q7": "Recanto", "Double": "Recanto", "Afrodite": "Recanto", "Q2": "Recanto",
       "VK7": "Villa", "Balcony": "Villa", "VK2": "Villa"}
HIDRO = {"Recanto": ["Q7", "Q2", "Double", "Afrodite"], "Villa": ["VK7", "VK2"]}
ENTRADA = {"Recanto": "Q7", "Villa": "Balcony"}
LID = {"350362___722805": "Q7", "350362___722806": "Double", "350362___722807": "Afrodite", "350362___722808": "Q2",
       "350364___722813": "VK7", "350364___722814": "Balcony", "350364___722815": "VK2"}
NIVEL = {"muito baixa": 1, "baixa": 2, "média": 3, "alta": 4, "muito alta": 5}
NIVEL_TXT = {v: k for k, v in NIVEL.items()}
DOW = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
MESES_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
CENTRO = (-22.7288, -45.5797)
RECANTO_ID, VILLA_ID = 7562933, 14824789


def ler(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def dias(a, b):
    d = a
    while d <= b:
        yield d
        d += dt.timedelta(days=1)


def mes_de(d):
    return d.strftime("%Y-%m")


def rotulo_mes(m):
    y, mm = m.split("-")
    return f"{MESES_PT[int(mm) - 1]}/{y[2:]}"


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


inv = ler(os.path.join(AQUI, "inv24.json"))
res = ler(os.path.join(AQUI, "res24.json"))["data"]["data"]
plano = ler(os.path.join(DADOS, "plano_24_meses.json"))
saz = ler(os.path.join(DADOS, "sazonalidade.json"))
quartos = ler(os.path.join(DADOS, "quartos.json"))
ancora = ler(os.path.join(DADOS, "ancora_mercado.json"))
cadastro = ler(os.path.join(DADOS, "concorrentes_hidro_vista.json"))
curva = ler(os.path.join(DADOS, "curva_propria.json"))   # curva própria e alvo por tipo de noite (dono, 21/12)
PAR_LISTA = quartos["parametros"]["lista_dono"]


def publico(q, s):
    """O que o hóspede vê na Booking: price1 do Beds24 × fator medido da suíte na noite (lista_dono.fator_tela)."""
    return float(inv[q][s]["price1"]) * ld.fator_tela(PAR_LISTA, q, s)


# ---------------------------------------------------------------- feriados de 2028 (calendário oficial; Páscoa 16/04/2028)
FER_2028 = [
    ("2028-01-21", "2028-01-23", "Aniversário de São Paulo 2028 (ter 25/1) – fim de semana antes; ponte na segunda 24 possível", "feriado", "municipal (capital paulista)"),
    ("2028-02-25", "2028-02-29", "Carnaval 2028 (seg 28/2 e ter 29/2; Cinzas qua 1/3)", "feriado", "nacional (ponto facultativo)"),
    ("2028-04-13", "2028-04-15", "Semana Santa / Páscoa 2028 (Sexta Santa 14/4, Páscoa 16/4)", "feriado", "nacional"),
    ("2028-04-20", "2028-04-22", "Tiradentes 2028 (sex 21/4) – feriadão qui-sáb", "feriado", "nacional"),
    ("2028-04-28", "2028-04-30", "Aniversário de Campos do Jordão (sáb 29/4) + Dia do Trabalho (seg 1/5) – feriadão", "feriado", "nacional + municipal"),
    ("2028-05-12", "2028-05-13", "Dia das Mães 2028 (dom 14/5) – noites sex-sáb", "evento", "nacional (data comercial)"),
    ("2028-06-09", "2028-06-10", "Dia dos Namorados 2028 (seg 12/6) – noites sex-sáb", "evento", "nacional (data comercial)"),
    ("2028-06-14", "2028-06-17", "Corpus Christi 2028 (qui 15/6) – abertura do inverno, ponte qua-sáb", "feriado", "nacional (ponto facultativo)"),
    ("2028-06-14", "2028-08-31", "Temporada de inverno 2028 (Corpus Christi a agosto; julho mais forte) – estimado", "temporada", "regional"),
    ("2028-07-01", "2028-07-31", "Férias escolares de julho 2028 – estimado pelo padrão de 2027", "ferias", "estadual SP"),
    ("2028-07-01", "2028-07-30", "Festival Internacional de Inverno de Campos do Jordão 2028 – estimado", "evento", "municipal"),
    ("2028-07-07", "2028-07-08", "Revolução Constitucionalista 9 de Julho 2028 (dom) – noites sex-sáb", "feriado", "estadual SP"),
    ("2028-08-11", "2028-08-12", "Dia dos Pais 2028 (dom 13/8) – noites sex-sáb", "evento", "nacional (data comercial)"),
    ("2028-09-06", "2028-09-09", "Independência 7 de Setembro 2028 (qui) – ponte qua-sáb", "feriado", "nacional"),
    ("2028-09-29", "2028-09-30", "Padroeira de Campos do Jordão – Santa Teresinha (dom 1/10/2028)", "feriado", "municipal"),
    ("2028-10-11", "2028-10-14", "Nossa Senhora Aparecida 2028 (qui 12/10) – ponte qua-sáb", "feriado", "nacional"),
    ("2028-10-20", "2028-10-22", "Oktoberfest de Campos do Jordão 2028 – estimado", "evento", "municipal"),
    ("2028-11-01", "2028-11-04", "Finados 2028 (qui 2/11) – ponte qua-sáb", "feriado", "nacional"),
    ("2028-11-14", "2028-11-15", "Proclamação da República 2028 (qua 15/11) – feriado no meio da semana", "feriado", "nacional"),
    ("2028-11-17", "2028-11-19", "Consciência Negra 2028 (seg 20/11) – feriadão sex-dom", "feriado", "nacional"),
    ("2028-11-01", "2028-12-17", "Natal de Campos do Jordão 2028 (FLMA) – estimado", "temporada", "municipal"),
    ("2028-12-15", "2028-12-17", "Férias escolares de verão 2028/29 – começo estimado", "ferias", "estadual SP"),
]


def abrangencia(nome, tipo):
    n = nome.lower()
    if "são bento" in n or "santo antônio do pinhal" in n:
        return "municipal (vizinho)"
    if "campos do jordão" in n and tipo == "feriado":
        return "municipal"
    if "aniversário de são paulo" in n:
        return "municipal (capital paulista)"
    if "9 de julho" in n or "constitucionalista" in n or "férias escolares" in n:
        return "estadual SP"
    if tipo == "feriado":
        return "nacional"
    if tipo == "temporada":
        return "regional"
    if tipo == "ferias":
        return "estadual SP"
    return "local / regional"


eventos_src = []
for x in saz["datas"]:
    eventos_src.append((x["inicio"], x["fim"], x["nome"], x.get("tipo") or "evento", abrangencia(x["nome"], x.get("tipo"))))
for a, b, n, t, ab in FER_2028:
    eventos_src.append((a, b, n, t, ab))

# ---------------------------------------------------------------- por noite
periodos = saz["periodos"]


def demanda(d):
    s = d.isoformat()
    cands = [p for p in periodos if p["inicio"] <= s <= p["fim"]]
    if not cands:
        return None, None
    p = min(cands, key=lambda p: (dt.date.fromisoformat(p["fim"]) - dt.date.fromisoformat(p["inicio"])).days)
    return p.get("nivel"), p.get("nome")


feriados_regra = [(f["inicio"], f["fim"], f["nome"]) for f in quartos.get("feriados") or []]


def tipo_noite(d):
    s = d.isoformat()
    for a, b, n in feriados_regra:
        if a <= s <= b:
            return "feriado"
    for a, b, n, t, ab in FER_2028:
        if t == "feriado" and a <= s <= b:
            return "feriado"
    return "fim de semana" if d.weekday() in (4, 5) else "semana"


def tipo_plano(d):
    """Tipo da noite no plano de 21/12: feriado conta como fim de semana."""
    if tipo_noite(d) != "semana":
        return "fds"
    return "dom" if d.weekday() == 6 else "sem"


def alvo_mes(m, pz):
    """Receita e ocupação do mês cheio pela lotação e diária alvo de cada tipo de noite (plano de 21/12)."""
    y, mm = map(int, m.split("-"))
    fim = dt.date(y + (mm == 12), mm % 12 + 1, 1) - dt.timedelta(days=1)
    ds = list(dias(dt.date(y, mm, 1), fim))
    a = [curva["alvo_por_tipo"][pz][tipo_plano(d)] for d in ds]
    u = curva["unidades"][pz]
    return sum(x["ocupacao"] * x["diaria"] * u for x in a), sum(x["ocupacao"] for x in a) / len(a)


def livre_valor(ds, pz):
    """Valor que as suítes livres renderiam ao preço enviado de hoje (price1 × fator do canal Booking: com os descontos, antes da comissão)."""
    tot = 0.0
    for r in ds:
        d = dt.date.fromisoformat(r["data"])
        for q in UNI:
            x = (inv.get(q) or {}).get(r["data"]) or {}
            if POU[q] == pz and d <= FIM_PRECO and x.get("price1") and x.get("numAvail"):
                tot += max(0, int(x["numAvail"])) * float(x["price1"]) * quartos["parametros"]["fator_canal"][pz]["booking"]
    return round(tot)


def diarias(b):
    """Quanto cada noite que falta vender precisa render para fechar a meta com a lotação da meta, e quanto rende hoje."""
    faltam = (b["alvo_noites"] or 0) - (b["vendidas"] or 0)
    b["diaria_necessaria"] = (round((b["meta_receita"] - b["receita_livro"]) / faltam)
                              if b.get("oferta") and faltam >= 1 and b["meta_receita"] > b["receita_livro"] else None)
    b["diaria_de_hoje"] = round(b["livre_valor"] / b["livre_noites"]) if b.get("livre_noites") and b["livre_valor"] else None
    b["alvo_noites"] = round(b["alvo_noites"] or 0)


def ritmo(ds, pz):
    """Quanto a nossa curva espera vendido hoje nas noites do mês; None quando a maior parte do mês passa do alcance."""
    c = curva["curvas"][pz]
    v = []
    for d in ds:
        t = c[tipo_plano(d)]
        lead = (d - HOJE).days
        if lead < len(t):
            v.append(t[lead])
    if len(v) < 0.5 * len(ds):
        return None
    v += [0.0] * (len(ds) - len(v))   # noites além do alcance: a curva ali já é quase zero
    return round(sum(v) / len(v), 4)


anc = ancora.get("noites") or {}
linhas_dia = []
for d in dias(HOJE, FIM):
    s = d.isoformat()
    niv, nome_p = demanda(d)
    evs = [n for a, b, n, t, ab in eventos_src if a <= s <= b and t in ("feriado", "evento")]
    row = {"data": s, "mes": mes_de(d), "dia": d.day, "dow": DOW[d.weekday()], "tipo": tipo_noite(d),
           "demanda": niv, "demanda_n": NIVEL.get(niv), "periodo": nome_p, "eventos": " · ".join(evs) if evs else None,
           "n_eventos": len(evs)}
    for pz in ("Recanto", "Villa"):
        k = "rec" if pz == "Recanto" else "villa"
        vend = ofer = 0
        for q, p in POU.items():
            if p != pz:
                continue
            x = (inv.get(q) or {}).get(s) or {}
            if x.get("numAvail") is None or d > FIM_PRECO:   # calendário ainda fechado no Beds24
                continue
            ofer += UNI[q]
            vend += UNI[q] - int(x["numAvail"])
        row[f"{k}_vendidas"] = vend if ofer else None
        row[f"{k}_oferta"] = ofer or None
        row[f"{k}_ocupacao"] = round(vend / ofer, 4) if ofer else None
        num = den = pub = 0
        for q in HIDRO[pz]:
            x = (inv.get(q) or {}).get(s) or {}
            if d <= FIM_PRECO and x.get("price1"):
                num += float(x["price1"]) * UNI[q]
                pub += publico(q, s) * UNI[q]
                den += UNI[q]
        row[f"{k}_preco_hidro"] = round(num / den) if den else None
        row[f"{k}_publico_hidro"] = round(pub / den) if den else None
        xe = (inv.get(ENTRADA[pz]) or {}).get(s) or {}
        row[f"{k}_preco_entrada"] = round(float(xe["price1"])) if d <= FIM_PRECO and xe.get("price1") else None
        row[f"{k}_menor_publico"] = round(publico(ENTRADA[pz], s)) if row[f"{k}_preco_entrada"] else None
    a = anc.get(s) or {}
    row["mercado_p25"] = a.get("p25")
    row["mercado_p50"] = a.get("p50")
    linhas_dia.append(row)

# ---------------------------------------------------------------- receita no livro (PriceLabs), por noite de estadia
rec_mes = defaultdict(float)
nts_mes = defaultdict(int)
for r in res:
    if r.get("booking_status") != "booked" or r.get("sem_valor"):   # nova só no Beds24, valor ainda não importado
        continue
    q = LID.get(r["listing_id"])
    if not q:
        continue
    n = int(r.get("no_of_days") or 0)
    if n <= 0:
        continue
    v = r.get("rental_revenue")
    v = float(v) if v not in (None, "") else 0.0
    if not v:
        v = float(r.get("total_cost") or 0)
    if v > 20000 * n:   # lançamento claramente errado (ex.: R$ 35.030 numa noite): fica de fora
        continue
    ci = dt.date.fromisoformat(r["check_in"])
    for i in range(n):
        d = ci + dt.timedelta(days=i)
        if HOJE <= d <= FIM:
            rec_mes[(mes_de(d), POU[q])] += v / n
            nts_mes[(mes_de(d), POU[q])] += 1

# ---------------------------------------------------------------- concorrentes (Booking)
classe_a = {h["id"]: h for h in cadastro.get("classe_a") or []}
por_dia_pre = {r["data"]: r for r in linhas_dia}
conc = []
estadias = []
for f in sorted(glob.glob(os.path.join(AQUI, "comp_*.json"))):
    j = ler(f)
    for e in j.get("estadias") or []:
        a, b = dt.date.fromisoformat(e["checkin"]), dt.date.fromisoformat(e["checkout"])
        n = (b - a).days
        tp = e.get("tipo") or ""
        cat = "feriado" if tp.startswith("feriado") else ("fim de semana" if "fim de semana" in tp else "semana")
        eid = f"{e['checkin']}_{e['checkout']}"
        precos = []
        for h in e.get("hoteis") or []:
            pt = h.get("preco_total")
            pn = round(float(pt) / n, 2) if pt else None
            nosso = "Recanto" if h.get("id") == RECANTO_ID else ("Villa" if h.get("id") == VILLA_ID else None)
            dist = round(km(CENTRO, (h["lat"], h["lon"])), 2) if h.get("lat") is not None and h.get("lon") is not None else None
            conc.append({"chave": f"{eid}_{h.get('id')}", "estadia": eid, "checkin": e["checkin"], "checkout": e["checkout"],
                         "mes": mes_de(a), "noites": n, "categoria": cat, "ocasiao": tp, "hotel_id": h.get("id"),
                         "hotel": h.get("nome"), "preco_total": pt, "preco_noite": pn, "nota": h.get("nota"),
                         "avaliacoes": h.get("avaliacoes"), "estrelas": h.get("estrelas"), "distancia_km": dist,
                         "nosso": nosso, "hidro_no_quarto": "confirmado" if h.get("id") in classe_a else "na propriedade"})
            if pn and not nosso:
                precos.append(pn)
        precos.sort()
        q = st.quantiles(precos, n=4) if len(precos) >= 4 else [None, None, None]
        rec = next((c for c in conc if c["estadia"] == eid and c["nosso"] == "Recanto"), None)
        noites_est = [por_dia_pre.get((a + dt.timedelta(days=i)).isoformat()) for i in range(n)]
        noites_est = [x for x in noites_est if x]
        def nosso_medio(k):
            v = [x[k] for x in noites_est if x.get(k)]
            return round(sum(v) / len(v)) if v else None
        rec_est = nosso_medio("rec_menor_publico")
        villa_est = nosso_medio("villa_menor_publico")
        estadias.append({"estadia": eid, "checkin": e["checkin"], "mes": mes_de(a), "categoria": cat, "ocasiao": tp, "noites": n,
                         "n": len(precos), "p25": q[0] and round(q[0]), "mediana": round(st.median(precos)) if precos else None,
                         "p75": q[2] and round(q[2]), "min": round(min(precos)) if precos else None,
                         "max": round(max(precos)) if precos else None,
                         "recanto": rec["preco_noite"] if rec else None,
                         "recanto_comparado": (rec["preco_noite"] if rec and rec["preco_noite"] else rec_est),
                         "recanto_fonte": "busca da Booking" if rec and rec["preco_noite"] else ("Moinhos × fator público" if rec_est else None),
                         "villa_comparado": villa_est, "villa_fonte": "Mansão × fator público" if villa_est else None,
                         "recanto_percentil": (round(100 * sum(1 for p in precos if p < rec["preco_noite"]) / len(precos))
                                               if rec and rec["preco_noite"] and precos else None),
                         "capturado_em": j.get("capturado_em")})

# ---------------------------------------------------------------- mês a mês
metas = {(m["mes"], m["pousada"]): m for m in plano["metas_mensais"]}
# ocupação típica do mercado por mês do calendário: a final do último ano medido (PriceLabs, "ano passado")
tipico = defaultdict(dict)
for m in sorted(saz.get("mercado_mensal") or [], key=lambda x: x["mes"]):
    pz = "Recanto" if "Recanto" in m["pousada"] else "Villa"
    if m.get("ocupacao_mercado_ano_passado") is not None:
        tipico[m["mes"][5:]][pz] = {"occ": round(m["ocupacao_mercado_ano_passado"] / 100, 4), "adr": m.get("adr_mercado")}
merc = {}
for m in saz.get("mercado_mensal") or []:
    pz = "Recanto" if "Recanto" in m["pousada"] else "Villa"
    merc[(m["mes"], pz)] = m
por_mes_dia = defaultdict(list)
for r in linhas_dia:
    por_mes_dia[r["mes"]].append(r)
meses = sorted(por_mes_dia)
est_mes = defaultdict(list)
for e in estadias:
    est_mes[e["mes"]].append(e)


def media(v):
    v = [x for x in v if x is not None]
    return round(sum(v) / len(v)) if v else None


linhas_mes = []
for m in meses:
    ds = por_mes_dia[m]
    evs_mes = sorted({n for a, b, n, t, ab in eventos_src if t in ("feriado", "evento") and a[:7] <= m <= b[:7]})
    fer_mes = sorted({n for a, b, n, t, ab in eventos_src if t == "feriado" and a[:7] <= m <= b[:7]})
    dem = [r["demanda_n"] for r in ds if r["demanda_n"]]
    dem_media = round(sum(dem) / len(dem), 2) if dem else None
    es = est_mes.get(m, [])
    sem = next((e for e in es if e["categoria"] == "semana"), None)
    fds = next((e for e in es if e["categoria"] == "fim de semana"), None)
    blocos = {}
    for pz in ("Recanto", "Villa"):
        k = "rec" if pz == "Recanto" else "villa"
        ofer = sum(r[f"{k}_oferta"] or 0 for r in ds)
        vend = sum(r[f"{k}_vendidas"] or 0 for r in ds)
        mt = metas.get((m, pz)) or {}
        base = mt.get("base") or {}
        mk = merc.get((m, pz)) or {}
        receita = rec_mes.get((m, pz), 0.0)
        rec_alvo, occ_alvo = alvo_mes(m, pz)
        # meta em vigor: a maior entre o plano de 21/12 (por tipo de noite) e o plano de 24 meses (altas temporadas)
        # e o mínimo que o dono fixou: de janeiro de 2027 em diante, R$ 250 mil no Recanto e R$ 200 mil na Villa com 60% de
        # lotação (28/12); antes disso, só na alta temporada (21/12: R$ 300 mil e R$ 250 mil)
        alta = int(m[5:]) in curva["minimo_alta"]["meses"]
        mm_ = curva.get("minimo_mes") or {}
        novo = bool(mm_) and m >= mm_["de"]
        proprio = (mm_.get("por_mes") or {}).get(m) if novo else None   # mês com meta própria do dono (janeiro de 2027: 31/12)
        minimo = pv.minimo_do_mes(curva, pz, m) if novo else curva["minimo_alta"][pz] if alta else None
        rec_mes_meta = round(minimo if proprio else max(rec_alvo, mt.get("receita_alvo") or 0, minimo or 0))
        occ_meta = mm_["ocupacao"] if novo and rec_mes_meta == minimo else max(occ_alvo, mt.get("ocupacao_alvo") or 0)
        rec_mes_base = round(max(rec_alvo * curva["base_mes"] / curva["meta_mes"], base.get("receita") or 0))
        pub_sem = media([r[f"{k}_publico_hidro"] for r in ds if r["tipo"] == "semana"])
        pub_fds = media([r[f"{k}_publico_hidro"] for r in ds if r["tipo"] == "fim de semana"])
        ofer_mes_cheio = sum(UNI[q] for q in UNI if POU[q] == pz) * len(ds)
        blocos[pz] = {
            "mes": m, "rotulo": rotulo_mes(m), "pousada": pz, "chave": f"{m}|{pz}", "dias": len(ds),
            "oferta": ofer, "vendidas": vend, "ocupacao": round(vend / ofer, 4) if ofer else None,
            "meta_ocupacao": round(occ_meta, 4), "base_ocupacao": base.get("ocupacao"),
            "ritmo_ocupacao": ritmo([dt.date.fromisoformat(r["data"]) for r in ds], pz), "gap_ritmo": None,
            "receita_livro": round(receita), "noites_livro": nts_mes.get((m, pz), 0),
            "meta_receita": None,
            "alta": alta, "minimo_alta": minimo, "livre_valor": livre_valor(ds, pz), "livre_noites": ofer - vend,
            "meta_receita_mes": rec_mes_meta, "base_receita_mes": rec_mes_base,
            "adr_meta_enviada": mt.get("adr_enviada_alvo"), "adr_meta_recebida": mt.get("adr_recebida_alvo"),
            "temporada": mt.get("temporada_do_dono"),
            "preco_hidro": media([r[f"{k}_preco_hidro"] for r in ds]),
            "publico_hidro": media([r[f"{k}_publico_hidro"] for r in ds]),
            "publico_semana": pub_sem, "publico_fds": pub_fds,
            "preco_entrada": media([r[f"{k}_preco_entrada"] for r in ds]),
            "mercado_ocupacao": (mk.get("ocupacao_mercado_media") / 100) if mk.get("ocupacao_mercado_media") is not None else None,
            "mercado_ocupacao_ano_passado": (mk.get("ocupacao_mercado_ano_passado") / 100) if mk.get("ocupacao_mercado_ano_passado") is not None else None,
            "mercado_adr": mk.get("adr_mercado"),
            "conc_semana_mediana": sem["mediana"] if sem else None, "conc_semana_p25": sem["p25"] if sem else None,
            "conc_fds_mediana": fds["mediana"] if fds else None, "conc_fds_p25": fds["p25"] if fds else None,
            "conc_fds_p75": fds["p75"] if fds else None,
            "nosso_semana": (sem["recanto_comparado"] if pz == "Recanto" else sem["villa_comparado"]) if sem else None,
            "nosso_fds": (fds["recanto_comparado"] if pz == "Recanto" else fds["villa_comparado"]) if fds else None,
            "indice_semana": None, "indice_fds": None,
            "mercado_ocupacao_tipica": tipico.get(m[5:], {}).get(pz, {}).get("occ"),
            "mercado_adr_tipico": tipico.get(m[5:], {}).get(pz, {}).get("adr"),
            "demanda_media": dem_media, "demanda": NIVEL_TXT.get(round(dem_media)) if dem_media else None,
            "n_eventos": len(evs_mes), "n_feriados": len(fer_mes), "eventos": " · ".join(evs_mes) if evs_mes else None,
        }
    # meta proporcional aos dias do mês dentro do painel (dez/26 e dez/28 são parciais)
    for pz, b in blocos.items():
        b["indice_semana"] = round(b["nosso_semana"] / b["conc_semana_mediana"], 3) if b["nosso_semana"] and b["conc_semana_mediana"] else None
        b["indice_fds"] = round(b["nosso_fds"] / b["conc_fds_mediana"], 3) if b["nosso_fds"] and b["conc_fds_mediana"] else None
        y, mm = map(int, m.split("-"))
        dias_mes = (dt.date(y + (mm == 12), mm % 12 + 1, 1) - dt.date(y, mm, 1)).days
        b["meta_receita"] = round(b["meta_receita_mes"] * b["dias"] / dias_mes)
        if b["ritmo_ocupacao"] is not None and b["ocupacao"] is not None:
            b["gap_ritmo"] = round(b["ocupacao"] - b["ritmo_ocupacao"], 4)
        b["atingimento_receita"] = round(b["receita_livro"] / b["meta_receita"], 4) if b["meta_receita"] else None
        b["alvo_noites"] = b["meta_ocupacao"] * b["oferta"]
        diarias(b)
        b["gap_ocupacao"] = round(b["ocupacao"] - b["meta_ocupacao"], 4) if b["ocupacao"] is not None and b["meta_ocupacao"] is not None else None
        linhas_mes.append(b)
    r_, v_ = blocos["Recanto"], blocos["Villa"]
    tot = {"mes": m, "rotulo": rotulo_mes(m), "pousada": "Ambas", "chave": f"{m}|Ambas", "dias": r_["dias"]}
    for k in ("oferta", "vendidas", "receita_livro", "noites_livro", "meta_receita", "meta_receita_mes", "base_receita_mes",
              "alvo_noites", "livre_valor", "livre_noites"):
        tot[k] = (r_[k] or 0) + (v_[k] or 0) if (r_[k] is not None or v_[k] is not None) else None
    tot["ocupacao"] = round(tot["vendidas"] / tot["oferta"], 4) if tot["oferta"] else None
    mo = [(b["meta_ocupacao"], 16 if b["pousada"] == "Recanto" else 15) for b in (r_, v_) if b["meta_ocupacao"] is not None]
    tot["meta_ocupacao"] = round(sum(a * o for a, o in mo) / sum(o for a, o in mo), 4) if mo else None
    rt = [(b["ritmo_ocupacao"], 16 if b["pousada"] == "Recanto" else 15) for b in (r_, v_) if b["ritmo_ocupacao"] is not None]
    tot["ritmo_ocupacao"] = round(sum(a * o for a, o in rt) / sum(o for a, o in rt), 4) if rt else None
    tot["gap_ritmo"] = round(tot["ocupacao"] - tot["ritmo_ocupacao"], 4) if tot["ocupacao"] is not None and rt else None
    tot["gap_ocupacao"] = round(tot["ocupacao"] - tot["meta_ocupacao"], 4) if tot["ocupacao"] is not None and tot["meta_ocupacao"] is not None else None
    tot["alta"] = r_["alta"]
    tot["minimo_alta"] = r_["minimo_alta"] + v_["minimo_alta"] if r_["minimo_alta"] else None
    diarias(tot)
    tot["atingimento_receita"] = round(tot["receita_livro"] / tot["meta_receita"], 4) if tot.get("meta_receita") else None
    for k in ("preco_hidro", "publico_hidro", "publico_semana", "publico_fds", "preco_entrada", "adr_meta_enviada"):
        vals = [b[k] for b in (r_, v_) if b[k] is not None]
        tot[k] = round(sum(vals) / len(vals)) if vals else None
    for k in ("mercado_ocupacao", "mercado_ocupacao_ano_passado"):
        vals = [b[k] for b in (r_, v_) if b[k] is not None]
        tot[k] = round(sum(vals) / len(vals), 4) if vals else None
    vals = [b["mercado_adr"] for b in (r_, v_) if b["mercado_adr"] is not None]
    tot["mercado_adr"] = round(sum(vals) / len(vals)) if vals else None
    for k in ("conc_semana_mediana", "conc_semana_p25", "conc_fds_mediana", "conc_fds_p25", "conc_fds_p75",
              "demanda_media", "demanda", "n_eventos", "n_feriados", "eventos", "temporada"):
        tot[k] = r_[k]
    for k in ("indice_semana", "indice_fds", "mercado_ocupacao_tipica", "mercado_adr_tipico", "nosso_semana", "nosso_fds"):
        vals = [b[k] for b in (r_, v_) if b[k] is not None]
        tot[k] = round(sum(vals) / len(vals), 3 if k.startswith(("indice", "mercado_oc")) else None) if vals else None
    linhas_mes.append(tot)

# ---------------------------------------------------------------- datas especiais
por_dia = {r["data"]: r for r in linhas_dia}
ev_linhas = []
for a, b, n, t, ab in sorted(eventos_src):
    if b < HOJE.isoformat():
        continue
    ns = [por_dia[d.isoformat()] for d in dias(dt.date.fromisoformat(a), dt.date.fromisoformat(b)) if d.isoformat() in por_dia]
    dem = [r["demanda_n"] for r in ns if r["demanda_n"]]
    est = next((e for e in estadias if e["categoria"] == "feriado" and e["checkin"] <= b and e["checkin"] >= a[:8] + "01"
                and abs((dt.date.fromisoformat(e["checkin"]) - dt.date.fromisoformat(a)).days) <= 3), None)
    longo = (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days > 10
    def oc(k):
        v = [r[k] for r in ns if r[k] is not None]
        return round(sum(v) / len(v), 4) if v else None
    ev_linhas.append({
        "chave": f"{a}_{n[:40]}", "inicio": a, "fim": b, "mes": a[:7], "nome": n, "tipo": t, "abrangencia": ab,
        "longo": longo, "noites": len(ns), "estimado": "estimad" in n.lower(),
        "impacto_n": max(dem) if dem else None, "impacto": NIVEL_TXT.get(max(dem)) if dem else None,
        "rec_ocupacao": oc("rec_ocupacao"), "villa_ocupacao": oc("villa_ocupacao"),
        "rec_publico": media([r["rec_publico_hidro"] for r in ns]), "villa_publico": media([r["villa_publico_hidro"] for r in ns]),
        "conc_mediana": est["mediana"] if est else None, "conc_p25": est["p25"] if est else None,
        "conc_p75": est["p75"] if est else None, "recanto_booking": est["recanto"] if est else None,
    })

json.dump(linhas_dia, open(os.path.join(SAIDA, "dias.json"), "w"), ensure_ascii=False, separators=(",", ":"))
json.dump(linhas_mes, open(os.path.join(SAIDA, "meses_painel.json"), "w"), ensure_ascii=False, separators=(",", ":"))
json.dump(ev_linhas, open(os.path.join(SAIDA, "eventos.json"), "w"), ensure_ascii=False, separators=(",", ":"))
json.dump(conc, open(os.path.join(SAIDA, "concorrentes.json"), "w"), ensure_ascii=False, separators=(",", ":"))
json.dump(estadias, open(os.path.join(SAIDA, "estadias_conc.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print(len(linhas_dia), "dias;", len(linhas_mes), "linhas de mês;", len(ev_linhas), "datas;", len(conc), "preços de concorrentes;",
      len(estadias), "estadias")
