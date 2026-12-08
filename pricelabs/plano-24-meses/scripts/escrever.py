"""Grava plano_24_meses.json e plano_24_meses.md (versão 3) a partir do modelo_saida.json (somente leitura do repositório).

Uso: python3 -I escrever.py <pasta_pesquisa> <pasta_skill> <pasta_saida>
"""
import json, sys, datetime as dt
from collections import defaultdict

PESQ, SKILL, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
mod = json.load(open(f"{OUT}/modelo_saida.json"))
cal = json.load(open(f"{PESQ}/calendario_2027_2028.json"))
hist = json.load(open(f"{SKILL}/dados/historico_proprio.json"))
mf = json.load(open(f"{SKILL}/dados/metas_faturamento.json"))
saz = json.load(open(f"{SKILL}/dados/sazonalidade.json"))
qj = json.load(open(f"{SKILL}/dados/quartos.json"))
desemp = json.load(open(f"{PESQ}/desempenho.json"))

MESES_PT = {"01": "jan", "02": "fev", "03": "mar", "04": "abr", "05": "mai", "06": "jun", "07": "jul",
            "08": "ago", "09": "set", "10": "out", "11": "nov", "12": "dez"}
def mlabel(m): return f"{MESES_PT[m[5:]]}/{m[2:4]}"
def n_(v): return f"{int(round(v)):,}".replace(",", ".")
def brl(v): return "R$ " + n_(v)
def mil(v): return f"{v/1000:,.0f}".replace(",", ".")
def mi(v): return f"{v/1e6:.2f}".replace(".", ",")
def pctf(v): return f"{v*100:.0f}%"
def dec(v, k=2): return f"{v:.{k}f}".replace(".", ",")
def dmy(s): return f"{s[8:10]}/{s[5:7]}/{s[2:4]}"
def dm(s): return f"{s[8:10]}/{s[5:7]}"
def per(a, b): return dmy(a) if a == b else f"{dm(a)} a {dmy(b)}"

ALTA = ("12", "01", "06", "07", "08")
MINIMO = {"alta": {"Recanto": 350000, "Villa": 300000}, "baixa": {"Recanto": 220000, "Villa": 150000}}
def minimo(m, p): return MINIMO["alta" if m[5:] in ALTA else "baixa"][p]

ref = defaultdict(dict)
for k, v in hist["estadias_2024"]["mensal"].items():
    p, m = k.split(" "); ref[(p, m[5:])]["2024"] = v["receita"]
for k, v in hist["estadias_2026_t1"]["mensal"].items():
    p, m = k.split(" "); ref[(p, m[5:])]["2026"] = v["receita"]
for m in ("2026-09", "2026-10", "2026-11"):
    for p in ("Recanto", "Villa"):
        ref[(p, m[5:])]["2026"] = desemp["mensal_detalhado"][m]["pousada"][p]["receita"]
realista = {}
for m, v in mf["por_pousada"].items():
    for p in ("recanto", "villa"):
        if p in v: realista[(p.capitalize(), m)] = v[p]["realista"]

pr = mod["premissas"]; FP = pr["fator_publico"]; FPS = pr["fator_publico_skill"]; FRS = pr["fator_real_skill"]
FVS, FVF = pr["fator_vitrine_semana"], pr["fator_vitrine_fds"]
PISOS = mod["pisos"]
ALV = mod["alavancas"]; RD = mod["regua_dono"]; SENS = mod["sensibilidade"]; RPV = mod["revpar"]
def mil1(v): return f"{v/1000:.1f}".replace(".", ",")
def pct_min(rec, mn):
    """% do mínimo; abaixo do mínimo nunca aparece como 100% (arredonda para baixo, com uma casa)."""
    v = rec / mn * 100
    if rec < mn and round(v) >= 100: return f"{int(v * 10) / 10:.1f}%".replace(".", ",")
    return f"{v:.0f}%"

# ------------------------------------------------------------------ metas
metas_out = []
for x in mod["metas"]:
    m, p = x["mes"], x["pousada"]; mn = minimo(m, p)
    item = {"mes": m, "pousada": p, "temporada_do_dono": "alta" if m[5:] in ALTA else "baixa", "minimo_dono": mn,
            "ocupacao_alvo": x["meta"]["ocupacao"], "adr_recebida_alvo": x["meta"]["adr_recebida"],
            "adr_enviada_alvo": x["meta"]["adr_enviada"], "receita_alvo": x["meta"]["receita"],
            "meta_sobre_minimo": round(x["meta"]["receita"] / mn, 3),
            "indice_revpar": x["meta"].get("indice_revpar"), "indice_revpar_antes_do_limite": x["meta"].get("indice_revpar_antes_do_limite"),
            "indice_ocupacao": x["meta"].get("indice_ocupacao"), "indice_diaria": x["meta"].get("indice_diaria"),
            "corte_pelo_limite_revpar": x["meta"].get("corte_pelo_limite"), "fator_elasticidade": x["meta"].get("fator_elasticidade"),
            "base": x["base"], "folga": x["folga"], "ocupacao_por_tipo_meta": x["meta"].get("ocupacao_por_tipo"),
            "noites_por_tipo": x["noites_por_tipo"],
            "referencias": {"2024": ref[(p, m[5:])].get("2024"), "2026": ref[(p, m[5:])].get("2026") if m <= "2027-12" else None,
                             "realista_metas_faturamento": realista.get((p, m))}}
    if x.get("ancora_ritmo"): item["ancora_ritmo"] = x["ancora_ritmo"]
    if x.get("nota"): item["nota"] = x["nota"]
    metas_out.append(item)

def tot(ano, p, campo):
    return sum((mm["receita_alvo"] if campo == "meta" else mm[campo]["receita"]) for mm in metas_out if mm["mes"][:4] == ano and mm["pousada"] == p)
def totmin(ano, p): return sum(mm["minimo_dono"] for mm in metas_out if mm["mes"][:4] == ano and mm["pousada"] == p)
anual = {}
for ano in ("2027", "2028"):
    for p in ("Recanto", "Villa"):
        anual[f"{ano}_{p}"] = {"base": tot(ano, p, "base"), "meta": tot(ano, p, "meta"), "folga": tot(ano, p, "folga"), "minimo_dono": totmin(ano, p)}
    anual[f"{ano}_total"] = {k: anual[f"{ano}_Recanto"][k] + anual[f"{ano}_Villa"][k] for k in ("base", "meta", "folga", "minimo_dono")}
for k, v in anual.items():
    for c in ("base", "meta", "folga"):
        v[f"{c}_sobre_minimo"] = round(v[c] / v["minimo_dono"], 3)
V2 = {"2027_total": 4810400, "2028_total": 5326900}
V1 = {"2027_total": 5266600, "2028_total": 5810000, "2027_Recanto": 2979200, "2027_Villa": 2287400}

# ------------------------------------------------------------------ feriados e períodos de 2027-28 (substituições + validação nos arquivos reais)
fer_v2 = mod["feriados_v2"]
SUBST_QJ = {  # entradas de quartos.json que a proposta substitui
    "Natal 2027": ("Natal", "2027-12-24", "2027-12-25"),
    "Réveillon 2027/28 (véspera 29/12)": ("Réveillon", "2027-12-29", "2027-12-31"),
    "Réveillon 2027/28": ("Réveillon", "2027-12-29", "2027-12-31"),
}
feriados_2028 = []
for f in fer_v2:
    if f["fim"] < "2027-12-23": continue
    g = {k: v for k, v in f.items() if k not in ("evidencia",)}
    if f["nome"] in SUBST_QJ:
        a = SUBST_QJ[f["nome"]]
        g["acao"] = "substitui"; g["substitui_em_quartos_json"] = {"nome": a[0], "inicio": a[1], "fim": a[2]}
    else:
        g["acao"] = "acrescenta"
    g.setdefault("fonte", "calendario_2027_2028.json (pesquisa de 08/12/2026), com as correções da v2")
    feriados_2028.append(g)

# sazonalidade.json: períodos de dez/2027 que mudam + períodos de 2028
def P(inicio, fim, dias, nome, nivel, est, **kw):
    d = {"inicio": inicio, "fim": fim, "dias": dias, "nome": nome, "nivel": nivel, "estadia_minima": est}
    d.update(kw); return d
subst_saz = [
    {"acao": "encurta", "atual": {"inicio": "2027-12-18", "fim": "2027-12-23"}, "novo": {"inicio": "2027-12-18", "fim": "2027-12-22"},
     "motivo": "23/12 passa ao pacote de Natal 2027"},
    {"acao": "substitui", "atual": {"inicio": "2027-12-24", "fim": "2027-12-25"},
     "por": [P("2027-12-23", "2027-12-25", "todos", "Natal 2027 (sáb 25/12) – noites qui 23 a sáb 25/12 (proposta, seção 8)", "alta", 2,
               estadia_nota="chegada 23/12 com mínimo 3 e 24/12 com mínimo 2 (estadia por data); sábado 25/12 fechado; máxima 4")]},
    {"acao": "substitui", "atual": {"inicio": "2027-12-29", "fim": "2027-12-31"},
     "por": [P("2027-12-29", "2027-12-29", "todos", "Réveillon 2027/28 – quarta 29/12 (véspera; só 29→02)", "alta", 2,
               estadia_nota="saídas de 30/12, 31/12 e 01/01 fechadas: na prática só 29→02"),
             P("2027-12-30", "2028-01-01", "todos", "Réveillon 2027/2028 (sex 31/12; 1/1 sáb) – noites qui 30/12 a sáb 1/1", "muito alta", 3,
               estadia_nota="pacote 30→02; extensões 29→02 e 30→03; máxima 4")]},
]
periodos_2028 = []
for p in cal["periodos"]:
    if p["inicio"] < "2028-01-02": continue
    g = {k: p[k] for k in ("inicio", "fim", "dias", "nome", "nivel", "faixa_alvo", "estadia_minima", "antecedencia_dias", "confianca") if k in p}
    if p["inicio"] == "2028-02-29":
        g["estadia_minima"] = 3; g["nota_v2"] = "Terça do Carnaval fica no feriado (como 2027, estadia 3); reduzir só com o dono."
    if p["inicio"] == "2028-07-09" and p["dias"] == "dom-qui":
        a = dict(g); a["fim"] = "2028-07-23"; a["estadia_minima"] = 1
        a["nome"] = "Pico de julho 2028 (9 a 23/7, 15 dias), dias de semana: dom a qui"
        a["nota_v2"] = "Estadia 2 só nos 15 dias de férias confirmados (provável 09-23/07) depois do calendário escolar de 2028 e do ok do dono (D-10); até lá vale a estadia pelo dia de chegada."
        b = dict(g); b["inicio"] = "2028-07-24"; b["nivel"] = "média"; b["faixa_alvo"] = "médio"; b["estadia_minima"] = 1
        b["nome"] = "Julho 2028 depois do pico estimado (24 a 29/7), dias de semana: dom a qui"
        b["nota_v2"] = "Pico limitado a 15 dias até sair o calendário escolar (D-10); nível do pós-pico."
        periodos_2028 += [a, b]; continue
    if p["inicio"] in ("2028-11-14", "2028-11-15"):
        g["estadia_minima"] = 2
        g["nota_v2"] = "Estadia 2, igual ao feriado da Proclamação 2028, até o dono decidir a D-5 (reduzir estadia de feriado é só com ele)."
    if p["inicio"] == "2028-12-22" and p["fim"] == "2028-12-24":
        g["fim"] = "2028-12-25"; g["nome"] = "Natal 2028 (seg 25/12) – noites sex 22 a seg 25/12 (proposta, seção 8)"
        g["estadia_nota"] = "estadia por data: 22/12 com 3, 24 e 25/12 com 2; sábado 23/12 fechado; saída de 24/12 fechada; máxima 4"
        g["nota_v2"] = "25/12 entra no pacote de Natal, com nível e preço de Natal (D-4)."
    if p["inicio"] == "2028-12-25" and p["fim"] == "2028-12-28":
        g["inicio"] = "2028-12-26"; g["nome"] = "Entre Natal e Réveillon 2028 (ter 26 a qui 28/12)"
        g["nota_v2"] = "25/12 passou ao período do Natal 2028."
    if p["inicio"] == "2028-07-09" and p["dias"] == "sex-sab":
        a = dict(g); a["fim"] = "2028-07-23"; a["nome"] = "Pico de julho 2028 (9 a 23/7, 15 dias), sextas e sábados"
        b = dict(g); b["inicio"] = "2028-07-24"; b["nivel"] = "alta"; b["nome"] = "Julho 2028 depois do pico estimado (24 a 29/7), sextas e sábados"
        b["nota_v2"] = "Pico limitado a 15 dias até sair o calendário escolar."
        periodos_2028 += [a, b]; continue
    periodos_2028.append(g)

def cobre(dias, d):
    f = d.weekday() in (4, 5)
    return dias == "todos" or (dias == "sex-sab" and f) or (dias == "dom-qui" and not f)
def valida_periodos():
    atuais = list(saz["periodos"])
    novos = []
    for s in subst_saz:
        alvo = [p for p in atuais if p["inicio"] == s["atual"]["inicio"] and p["fim"] == s["atual"]["fim"]]
        assert len(alvo) == 1, s
        atuais.remove(alvo[0])
        if s["acao"] == "encurta":
            novos.append({**alvo[0], **s["novo"]})
        else:
            novos += s["por"]
    juntos = atuais + novos + periodos_2028
    falhas = []; d = dt.date(2027, 12, 1)
    while d <= dt.date(2028, 12, 31):
        c = [p for p in juntos if p["inicio"] <= d.isoformat() <= p["fim"] and cobre(p["dias"], d)]
        if len(c) != 1: falhas.append((d.isoformat(), len(c)))
        d += dt.timedelta(days=1)
    return {"noites_conferidas": 397, "falhas": falhas,
            "como": "sazonalidade.json real − períodos substituídos + substituições + periodos_2028; cada noite de 01/12/2027 a 31/12/2028 coberta por 1 período do seu tipo (dom-qui/sex-sáb/todos)"}
def valida_feriados():
    atuais = [f for f in qj["feriados"]]
    for f in feriados_2028:
        if f["acao"] == "substitui":
            s = f["substitui_em_quartos_json"]
            atuais = [x for x in atuais if not (x["nome"] == s["nome"] and x["inicio"] == s["inicio"] and x["fim"] == s["fim"])]
    juntos = atuais + [f for f in feriados_2028]
    falhas = []; d = dt.date(2026, 12, 8)
    while d <= dt.date(2028, 12, 31):
        c = [f["nome"] for f in juntos if f["inicio"] <= d.isoformat() <= f["fim"]]
        if len(c) > 1: falhas.append((d.isoformat(), c))
        d += dt.timedelta(days=1)
    return {"falhas": falhas, "como": "quartos.json real − entradas substituídas + feriados_2028; nenhuma noite em dois feriados"}
VAL_P = valida_periodos(); VAL_F = valida_feriados()

# ------------------------------------------------------------------ estadias e pacotes
estadias = {
    "regra_geral": {"fonte": "estadia pelo dia de chegada (dono 04/11, ordem dono-2026-11-04-estadia-dia-chegada) e Regra H (dono 02/11)",
                    "por_dia_de_chegada": {"dom": 1, "seg": 2, "ter": 1, "qua": 2, "qui": 1, "sex": 2, "sab": "2 e fechado para entrada e saída"},
                    "noite_orfa": 1, "orfa_em_feriado": "sim, fora de pacote (dono 05/11)", "ultima_hora_libera": False},
    "temporada": [
        {"periodo": "pico de julho 2027", "de": "2027-07-11", "ate": "2027-07-25", "estadia": 2, "nota": "todos os dias (ordem do dono de 01/11)"},
        {"periodo": "pico de julho 2028 (proposta)", "de": "2028-07-09", "ate": "2028-07-23", "estadia": 2,
         "nota": "só depois de sair o calendário escolar de 2028 e do ok do dono; no máximo 15 dias, como 2027; até lá, estadia pelo dia de chegada"},
        {"periodo": "CBQ 2027 (congresso)", "de": "2027-09-15", "ate": "2027-09-18", "estadia": 2},
    ],
    "feriados": [{"nome": f["nome"], "inicio": f["inicio"], "fim": f["fim"], "estadia_minima": f.get("estadia_minima"), "piso_real": f.get("piso_real"),
                  "estadia_minima_por_data": (f.get("regra_h_por_data") or {}).get("estadia_minima_por_data"),
                  "nota_v2": f.get("nota_v2")} for f in fer_v2],
    "pendencias": [
        "7 de Setembro e 12 de Outubro de 2027 estão com 3 noites no Beds24 contra 2 nas regras (Finados fica em 3): decisão do dono.",
        "Tiradentes 2027 (quarta isolada) já está com estadia 1 pelo calendário de sazonalidade; Proclamação 2028 fica com 2 (feriado e calendário) até o dono decidir (D-5).",
        "Aniversário de SP 2027: ordem vigente dono-2026-11-02-aniv-sp-gatilho; em 01/01/2027, com menos de 20% vendido em 22-24/01 na pousada, o domingo 24/01 sai do feriado (piso de domingo comum e estadia 1).",
        "Terça do Carnaval (09/02/2027 e 29/02/2028) fica no feriado; tirar só com o dono (D-6).",
    ],
}
pacotes = [
    {"pacote": "Natal 2026", "situacao": "vigente", "ordens": ["dono-2026-11-30-natal-flexivel", "dono-2026-11-30-natal-recanto-dois-passos", "dono-2026-11-30-aplique-tudo"],
     "estadias": "23→25, 23→26, 24→26 e 25→27 (mínimo 2); colaterais aprovados 22→25 e 24→27; máxima 3 em 23-24/12; 24/12 com entrada aberta e saída fechada",
     "preco": "Recanto em dois passos: 09/12 (menos de 8 de 16 vendidas): Moinhos 2.450, Panorâmicas 2.900, Afrodite 3.335; 16/12 ao piso de R$ 800 líquidos: Moinhos e Panorâmica II 1.905, Panorâmica I 2.000, Afrodite 2.300. Só desce."},
    {"pacote": "Ano Novo 2026/27", "situacao": "vigente", "ordens": ["dono-2026-11-03-festas-pacotes", "dono-2026-11-30-reveillon-29-01", "dono-2026-11-16-reveillon-250k"],
     "estadias": "véspera 29/12: mínima 1, máxima 3 (29→30, 28→30, 29→01, 27→30); 30-31/12: mínima 2 (30→01 e 30→03); 01-02/01: mínima 3 até o portão do 01→03 abrir e 2 depois; máxima 4",
     "preco": "alvos da ordem 250k (Moinhos 4.974, Panorâmica II 4.977, Panorâmica I 4.988, Afrodite 6.700, King Spa 7 4.988, King Spa 2 4.991, Balcony 4.483), escada +3%/+2% por pacote, descida de 5% em D7/D5/D3/D1 abaixo da linha; máximo do anúncio R$ 6.000 nos 6 quartos; Afrodite com preço até R$ 8.000 (máximo do anúncio dela segue R$ 10.000)"},
    {"pacote": "Natal 2027", "situacao": "proposta ao dono (D-4)", "noites": "23, 24 e 25/12/2027",
     "estadias": "23→26, 24→26, 24→27 e 23→27; chegada 23/12 com mínimo 3; 24 e 25/12 com mínimo 2; saída de sexta 24/12 fechada (como em 2026); sábado 25/12 fechado para entrada e saída (Regra H); máxima 4. Ainda vendem e pedem o seu ok, uma a uma: 22→26 e 24→28",
     "por_que": "é o formato flexível que você aprovou em 30/11, ajustado ao sábado; 23/12 entra no feriado porque faz parte do pacote (24-25/12 já estão protegidas pela ordem de 08/12; 23/12 só pela proposta)"},
    {"pacote": "Ano Novo 2027/28", "situacao": "proposta ao dono (D-4)", "noites": "30/12/2027, 31/12 e 01/01/2028 (véspera 29/12)",
     "estadias": "pacote 30→02 (3 noites); extensões 29→02 e 30→03; chegada 30/12 com mínimo 3; saídas de 30/12, 31/12 e 01/01 fechadas (29/12 só com saída em 02/01); 31/12 e sábado 01/01 sem entrada; máxima 4; nenhuma estadia fora disso vende",
     "por_que": "30→01 terminaria no sábado 01/01 (fechado pela Regra H); o pacote base passa a 3 noites"},
    {"pacote": "Natal 2028", "situacao": "proposta ao dono (D-4)", "noites": "22, 23, 24 e 25/12/2028",
     "estadias": "22→25, 22→26, 24→26 e 25→27; chegada 22/12 com mínimo 3; 24 e 25/12 com mínimo 2; sábado 23/12 fechado; saída de domingo 24/12 fechada (22→24 e 21→24 não vendem); máxima 4. Ainda vendem e pedem o seu ok, uma a uma: 21→25, 24→27, 24→28, 25→28 e 25→29",
     "por_que": "23/12/2028 é sábado; 22→25 cobre o sábado por dentro; 25/12 entra com preço de Natal"},
    {"pacote": "Ano Novo 2028/29", "situacao": "proposta ao dono (D-4)", "noites": "29, 30 e 31/12/2028",
     "estadias": "pacote 29→01 (3 noites); extensão 29→02; chegada 29/12 com mínimo 3; sábado 30/12 fechado; domingo 31/12 sem entrada e sem saída (28→31 não vende); máxima 4. Ainda vende e pede o seu ok: 28→01",
     "por_que": "30/12/2028 é sábado; o pacote começa na sexta 29/12"},
]

# ------------------------------------------------------------------ recomendações (PriceLabs: dono decide)
rec_pricelabs = [
    {"prioridade": 1, "item": "Regras por data que caíram com a base de hoje", "hoje": "FEITO hoje (ordem dono-2026-12-08-nova-base, 'Cair, mas proteger picos')",
     "proposta": "nada a fazer: 1.772 noites regravadas (feriados de quartos.json e julho de 2027 de volta ao valor em reais de antes; pisos; coerência do Recanto; Regra G). Conferir na rotina.", "quem": "feito (skill, com a sua ordem)"},
    {"prioridade": 1, "item": "Balcony flutuando", "hoje": "FEITO hoje (ordem dono-2026-12-08-balcony-flutua)",
     "proposta": "nada a fazer: saiu do preço fixo para a faixa 85,5% a 90% da King Spa livre mais barata em 248 noites (09/12/2026 a 28/12/2027); D0, feriados e Réveillon seguem fixos a 90%. Exceções que seguem as próprias ordens: a Balcony de 11/12 (R$ 1.689) e de 15/12 (R$ 927), da ordem dono-2026-12-05-lotar-10-dias, e o Réveillon (ordem 250k). Depois de 2027, qual regra vale no feriado é a D-13.", "quem": "feito (skill, com a sua ordem)"},
    {"prioridade": 1, "item": "Piso de fim de semana do anúncio", "hoje": "150% da base (Moinhos R$ 1.431, Panorâmica I R$ 1.551, Panorâmica II R$ 1.410: abaixo do seu piso de R$ 1.778)",
     "proposta": "a partir de 01/03/2027: percent_min 64 em Moinhos, Panorâmica I e Panorâmica II (R$ 1.779) e 57 em King Spa 7 e King Spa 2 (R$ 1.317); Balcony como está. Afrodite sem percent_min: o piso de fim de semana dela fica nas regras por data (R$ 2.540 enviados = R$ 1.600 na vitrine pelo fator da skill, 0,63; o motor grava a até 60 dias, dentro dos 95 da regra de 27/10) e o teto nunca fica abaixo de 5% sobre o da Panorâmica I, igual às faixas da seção 3. Até 28/02 vale o padrão de R$ 1.000 das regras por data (plano de 09/11).",
     "quem": "dono (recomendação; a skill não grava)", "como_desfazer": "min_weekend_price 50 percent_base"},
    {"prioridade": 1, "item": "Afrodite", "hoje": "última hora aggressive (−37%) + ajuste por ocupação em degraus (−35%) + booking recency; estadia desligada",
     "proposta": "última hora none, ajuste por ocupação Recommended (ou sem ajuste), booking recency none, estadia religada. Ela é a mais cara do Recanto e fica fora da Regra I.", "quem": "dono (recomendação)"},
    {"prioridade": 1, "item": "Estadia mínima nos anúncios", "hoje": "1 noite no fim de semana em Moinhos, Panorâmica II e Balcony; órfã 2 em Moinhos e Balcony; grupo em Recommended (sobe sozinho)",
     "proposta": "regra própria por dia da semana igual à estadia pelo dia de chegada (seg 2, ter 1, qua 2, qui 1, sex 2, sáb 2, dom 1), no grupo e nos 4 anúncios com personalização própria. Órfã de 1 noite no PriceLabs SÓ com a opção de não sobrescrever a regra por data (pedir ao suporte: 'Do not overwrite date override') ou com janelas que deixem de fora as noites de pacote: hoje a órfã do PriceLabs passa por cima da estadia por data e pode soltar 1 noite dentro de Natal e Réveillon. Noites de pacote seguras pela estadia mínima e máxima no Beds24, auditadas no calendario_12m.",
     "quem": "dono (recomendação)"},
    {"prioridade": 2, "item": "Base do Recanto (proposta única)", "hoje": "Moinhos 954 < Panorâmica I 1.034, mas Panorâmica II 940 (abaixo da Moinhos); far out 11% contra 20%; sazonalidade conservative contra aggressive",
     "proposta": "manter Moinhos 954 e Panorâmica I 1.034 como você pôs hoje; Panorâmica II de 940 para 995 (+5,9%, um passo só, dentro do limite de 15% por semana), para ficar entre as duas; mesmo far out e sazonalidade da Moinhos. Base abaixo do mínimo do anúncio é escolha sua de hoje: o mínimo segura o meio de semana.",
     "quem": "dono (a skill só mexe em base com ordem expressa e em passos de até 15% por semana)"},
    {"prioridade": 2, "item": "Balcony: conjunto de personalização", "hoje": "voltou ao conjunto aggressive de antes de 09/11", "proposta": "confirmar se foi de propósito; se não, voltar ao conjunto do grupo (ordem de 09/11)", "quem": "dono"},
    {"prioridade": 2, "item": "Conjunto de concorrentes do fator de demanda", "hoje": "PriceLabs Default em Moinhos, Panorâmica II, Afrodite e Balcony", "proposta": "custom ('Selected in Hotel Data tab'), igual ao grupo", "quem": "dono (recomendação)"},
    {"prioridade": 2, "item": "Fatores de conversão (medição)", "hoje": f"skill: fator público {dec(FPS['Recanto'])}/{dec(FPS['Villa'])}; fator_real {dec(FRS['Recanto'])}/{dec(FRS['Villa'])} (era do Genius 3); vitrine Genius 1 {dec(FVS['Recanto'],3)}/{dec(FVF['Recanto'],3)} (Recanto) e {dec(FVS['Villa'],3)}/{dec(FVF['Villa'],3)} (Villa)",
     "proposta": f"revisão de segunda: (1) Recanto público {dec(FP['Recanto'])} pela medição de hoje (0,607-0,624); a skill segue com {dec(FPS['Recanto'])} (e o piso de fim de semana da Afrodite, R$ 2.540, sai dele) até a medição; Villa: o plano usa {dec(FP['Villa'])} (medições de 23/11 e 08/12) e a skill {dec(FPS['Villa'])}; (2) Villa: medir no mesmo quarto e na mesma data o preço sem login e o Genius 1 — hoje o público {dec(FP['Villa'])} daria vitrine {dec(FP['Villa']*0.9,3)}, abaixo da vitrine de fds {dec(FVF['Villa'],3)} de quartos.json, o que não fecha; nenhum fator novo antes da medição; (3) fator_real com o Genius 1 (deve subir para ~0,47/0,44 e baixar o piso de feriado enviado sem mudar os R$ 1.000 no bolso).",
     "quem": "skill mede; mudança de piso que sair da medição vai ao dono"},
    {"prioridade": 2, "item": "Piso de feriado da Villa", "hoje": "R$ 1.000 no bolso = R$ 2.564 enviados (fator_real 0,39) = ~R$ 1.640 públicos, acima do Recanto (R$ 1.476) e da mediana dos hotéis com hidro em vários feriadões",
     "proposta": "reavaliar DEPOIS da medição do fator_real com o Genius 1 (com ~0,44 o mesmo R$ 1.000 vira ~R$ 2.278 enviados, ~R$ 1.458 públicos, perto da mediana com hidro no 12/10). Só então decidir se os feriadões médios da Villa vão a R$ 800 no bolso.", "quem": "dono"},
    {"prioridade": 3, "item": "Percentil-alvo do motor por temporada (D-14)", "hoje": "motor no ritmo p65 (Recanto) e p50 (Villa) o ano todo. Por cima dele, a sua régua de 04/11 (regras.md 4e): feriados, Natal, Réveillon e fim de semana de inverno na F5 (p90) com descida gradual a 7 dias; dia de semana na F2 (p50); fins de semana de dezembro na F3 (p65). Até 28/02/2027 vale o plano de 09/11 (feriados abrem na mediana e sobem até o p75). De 01/03/2027 em diante, sem nova ordem, volta a régua de 04/11",
     "proposta": f"trocar a régua de 04/11 pela do plano, de 01/03/2027 em diante: Recanto dom-qui p45 (teto p75), sex-sáb p50 (p90), feriado p55-p60 (p90); Villa um degrau abaixo (p35 / p40 / p45-p50). Muda uma escolha sua. Efeito na meta, pelo modelo: com a sua régua, mar-dez/2027 fica {pctf(RD['por_ano']['2027_total']['diferenca_pct'])} acima ({brl(RD['por_ano']['2027_total']['diferenca'])}) e 2028 {pctf(RD['por_ano']['2028_total']['diferenca_pct'])} acima ({brl(RD['por_ano']['2028_total']['diferenca'])}), mas com mais risco: o modelo não tem a descida gradual e a elasticidade é incerta (seção 9). Subir 5 pontos por trimestre quando ocupação e diária baterem 2 meses seguidos",
     "quem": "dono decide (sem o ok, de 01/03/2027 vale a régua de 04/11)"},
    {"prioridade": 3, "item": "Perfis e datas de 2028", "hoje": "nenhum perfil salvo; regras por data até 31/12/2027",
     "proposta": "depois do seu ok à seção 8: cadastrar feriados_2028 em quartos.json e periodos_2028 em sazonalidade.json (com as substituições de dez/2027 marcadas); perfis de sazonalidade e de estadia no PriceLabs só com o seu ok", "quem": "dono (ok) + skill (cadastro)"},
    {"prioridade": 3, "item": "Máximo do anúncio", "hoje": "R$ 5.000 (Afrodite R$ 10.000); a ordem do Réveillon (250k) prevê máximo do anúncio de R$ 6.000 nos 6 quartos, com a Afrodite com preço até R$ 8.000 (máximo do anúncio dela segue R$ 10.000), até 02/01/2027",
     "proposta": "voltar a R$ 5.000 depois de 02/01/2027; para o Réveillon 2027/28 o teto planejado cabe no máximo atual. Rever em out/2027.", "quem": "dono"},
    {"prioridade": 3, "item": "Manter como está", "hoje": "grupo com sazonalidade e demanda Recommended, ajuste por ocupação Market Driven, última hora none (a skill faz por data), far out Recommended; dia da semana, descontos semanal e mensal e pessoa extra desligados",
     "proposta": "manter; não seguir as recomendações automáticas de última hora para Panorâmica I, King Spa 7 e King Spa 2; conferir o motivo antes de abrir as 4 datas bloqueadas", "quem": "dono (confirmar)"},
    {"prioridade": 3, "item": "Market Research do PriceLabs", "hoje": "403 (recurso não habilitado)", "proposta": "pedir ao suporte (grátis em beta)", "quem": "dono"},
]

rec_canais = [
    {"tema": "Venda direta no preço de tabela", "meta": "site/API + WhatsApp: 4% da receita hoje → 10% em jun/27 → 18% em dez/27 → 25% em dez/28",
     "acoes": "motor de reservas do Beds24 no site das duas pousadas com o preço do PriceLabs e Pix/link de pagamento; botão Reservar no Instagram e no Google; WhatsApp Business com respostas rápidas (meta de 5 minutos); lançamento da recepção sempre pela tabela",
     "por_que": "Booking tem 66% da receita e 77% da carteira; cada R$ 1 que vai para o direto deixa de pagar 15-18% de comissão"},
    {"tema": "Base de hóspedes e pré-venda", "meta": "e-mail e WhatsApp de 100% dos check-ins; pré-venda dos picos para a base 15 dias antes da campanha pública",
     "acoes": "data especial do casal no check-in; oferta 45 dias antes; benefício (late checkout, fondue, café no quarto) e não desconto; vale-presente de Natal (nov-dez) e de Namorados (mai-jun)",
     "por_que": "só 6% das reservas chegam com mais de 30 dias: a base é o único jeito de vender cedo sem baixar preço"},
    {"tema": "Antecedência", "meta": "noites vendidas com 30+ dias: 7% → 12% em 2027 → 18% em 2028",
     "acoes": "abrir os picos com preço no alvo a 95 dias (o limite das regras por data: antes disso só o piso de feriado e a estadia do pacote) e campanha direta antes; pacotes de 3-4 noites no Carnaval e no Réveillon",
     "por_que": "os concorrentes não mexem no preço de 2027 há 2 semanas (razão 1,00): dá para posicionar cedo sem ficar sozinho"},
    {"tema": "Meio de semana (o ponto fraco)", "meta": f"dom-qui da meta: Recanto {pctf(ALV['2027_Recanto']['ocupacao_dom_qui_meta'])} e Villa {pctf(ALV['2027_Villa']['ocupacao_dom_qui_meta'])} em 2027 (set-nov: 41-52% e 40-57%); a alavanca é +10 pontos acima disso",
     "acoes": "lista fechada 'Meio de semana na serra' (como a de 05/12), workation de 4-5 noites, 50+ com passeios, fondue/detox no vale de fev-mar e ago-nov; Google Hotel Center (links grátis) e anúncio pago só nos dias úteis do vale",
     "por_que": f"cada 10 pontos no meio de semana valem ~R$ {mil1(ALV['2027_Recanto']['meio_de_semana_mais_10_pontos'])} mil/mês no Recanto e ~R$ {mil1(ALV['2027_Villa']['meio_de_semana_mais_10_pontos'])} mil/mês na Villa (diária da meta)"},
    {"tema": "Balcony", "meta": f"manter os ~{pctf(ALV['2027_Villa']['Balcony']['ocupacao_meta'])} da meta de 2027 (set-nov: {pctf(ALV['2027_Villa']['Balcony']['set_nov_2026']['ocupacao'])} a R$ {ALV['2027_Villa']['Balcony']['set_nov_2026']['adr']}); cada 10 pontos acima ≈ R$ {mil1(ALV['2027_Villa']['Balcony']['mais_10_pontos_por_mes'])} mil/mês",
     "acoes": "Regra G já flutuando (85,5-90% da King Spa livre, desde hoje) e a regra dos 80% como exceção (preço do quarto sem banheira quando a Villa enche); anúncio próprio com fotos e texto de quarto sem banheira; Airbnb com repasse corrigido",
     "por_que": f"6 das 15 unidades da Villa venderam 25% em set-nov; a meta já pede ~{pctf(ALV['2027_Villa']['Balcony']['ocupacao_meta'])} a R$ {ALV['2027_Villa']['Balcony']['diaria_recebida_meta']} recebidos"},
    {"tema": "Booking (nota e página)", "meta": "nota Recanto 8,4 → 8,8 e Villa 8,3 → 8,6; acompanhar o cancelamento (32%)",
     "acoes": "hidromassagem marcada na página da Villa; resposta a 100% das avaliações em 48 h; fotos de inverno",
     "por_que": "nota acima de 9 põe a Villa no filtro que o hóspede usa. Tarifa não reembolsável e política de cancelamento ficam fora daqui: é desconto/oferta da Booking, proibido para a skill (seção 8, D-9)"},
    {"tema": "Airbnb e Expedia", "meta": "preço final no Airbnb nas suítes com banheira de pelo menos R$ 500 de domingo a quinta e R$ 850 de sexta e sábado (Balcony fora)",
     "acoes": "Smart Pricing desligado; corrigir o repasse da Villa (fator_canal 0,31: R$ 1.314 enviados viram ~R$ 407) ANTES de contar o Airbnb na meta; Expedia segue de apoio (1%)",
     "por_que": "é a mesma régua dos seus pisos, que valem 'nas plataformas'"},
]

campanhas = [
    ("Carnaval 2027", "05-09/02/2027", "já (dez/2026)", "15/12/2026", "pico: preço no alvo já"),
    ("Páscoa 2027", "25-27/03/2027", "10/01/2027", "25/01/2027", "D-60"),
    ("Tiradentes 2027", "20-21/04/2027", "05/03/2027", "20/03/2027", "D-30"),
    ("Corpus Christi 2027", "26-29/05/2027", "10/02/2027", "26/02/2027", "D-90"),
    ("Namorados 2027", "11-12/06/2027", "01/04/2027", "12/04/2027 (vale-presente de 01/05 a 12/06)", "D-60"),
    ("Festival, 9 de Julho e pico de julho 2027", "02-31/07/2027", "15/03/2027", "01/04/2027", "D-90"),
    ("7 de Setembro 2027", "03-06/09/2027", "20/06/2027", "05/07/2027", "D-60"),
    ("CBQ 2027 (congresso)", "15-18/09/2027", "contato com a organização em jun/2027", "15/07/2027", "D-60"),
    ("12 de Outubro 2027", "08-11/10/2027", "25/07/2027", "08/08/2027", "D-60"),
    ("Finados 2027", "29/10-01/11/2027", "15/08/2027", "29/08/2027", "D-60"),
    ("Proclamação 2027", "12-14/11/2027", "28/08/2027", "12/09/2027", "D-60"),
    ("Natal 2027", "23-25/12/2027 (após o seu ok)", "01/09/2027", "23/09/2027 (vale-presente de 01/11 a 24/12)", "D-90"),
    ("Réveillon 2027/28", "29/12/2027-01/01/2028 (após o seu ok)", "15/08/2027", "01/09/2027", "D-95 (até lá, só o piso de feriado e a estadia do pacote)"),
    ("Carnaval 2028", "25-29/02/2028", "10/11/2027", "25/11/2027", "D-90"),
    ("Páscoa, Tiradentes e 1º de Maio 2028", "13-15/04, 20-22/04 e 28-30/04/2028", "25/01/2028", "10/02/2028", "D-60"),
    ("Namorados e Corpus Christi 2028", "09-10/06 e 14-17/06/2028", "01/03/2028", "15/03/2028", "D-90"),
    ("Festival e pico de julho 2028", "30/06-30/07/2028", "15/03/2028", "01/04/2028", "D-90"),
    ("7 de Setembro 2028", "06-09/09/2028", "20/06/2028", "06/07/2028", "D-60"),
    ("12 de Outubro 2028", "11-14/10/2028", "25/07/2028", "11/08/2028", "D-60"),
    ("Finados e Consciência Negra 2028", "01-04/11 e 17-19/11/2028", "15/08/2028", "01/09/2028", "D-60"),
    ("Natal 2028", "22-25/12/2028 (após o seu ok)", "01/09/2028", "22/09/2028", "D-90"),
    ("Réveillon 2028/29", "29-31/12/2028 (após o seu ok)", "15/08/2028", "01/09/2028", "D-95 (até lá, só o piso de feriado e a estadia do pacote)"),
]

gatilhos = {
    "janelas_rolantes": {"fonte": "quartos.json → metas (sem mudança)", "7_dias": 0.70, "15_dias": 0.50, "30_dias": 0.35, "45_dias": 0.25, "60_dias": 0.15,
                         "leitura": "por pousada e só suítes com banheira; noite atrás da meta da janela desce um passo (motor de pace), noite à frente sobe"},
    "indice_contra_mercado": {"o_que": "nossa ocupação já vendida ÷ ocupação do mercado já vendida na mesma data (PriceLabs), por mês futuro; ler junto com a nossa curva de antecedência (vendemos mais tarde que o mercado)",
                              "verde": ">= 1,30", "amarelo": "1,00 a 1,29", "vermelho": "< 1,00",
                              "acoes": {"verde": "motor pode subir (noites à frente); manter campanhas", "amarelo": "segurar preço; reforçar venda direta", "vermelho": "2 rotinas seguidas: um passo para baixo até o percentil-alvo menos 5 (nunca abaixo do piso); campanha direta do mês; relatório ao dono"},
                              "hoje": "jan/27: Recanto 0,69 (vermelho), Villa 0,87 (vermelho); fev/27: Recanto 0,48, Villa 0,73",
                              "01_01_2027": "rotina completa de 01/01/2027: gatilho do Aniversário de SP (ordem dono-2026-11-02-aniv-sp-gatilho): com menos de 20% vendido em 22-24/01 na pousada, o domingo 24/01 sai do feriado (piso de domingo comum e estadia 1)"},
    "feriados_e_picos": {"o_que": "% das unidades vendidas no período do feriado",
                         "curva": {"Réveillon, Corpus, julho": {"D90": 0.10, "D60": 0.25, "D30": 0.45, "D14": 0.65, "D7": 0.80},
                                   "feriadões": {"D60": 0.12, "D30": 0.30, "D14": 0.50, "D7": 0.68, "D3": 0.82},
                                   "Natal e feriados fracos": {"D30": 0.15, "D14": 0.30, "D7": 0.45, "D3": 0.60}},
                         "acoes": "15 pontos acima: +5% a +7% por passo até o teto; 15 pontos abaixo: −5% por passo até o piso; abaixo de 50% a 7 dias: sugerir ao dono liberar 1 noite (abaixo da estadia pelo dia de chegada só com ordem dele), nunca gravar sozinho"},
    "faturamento_do_mes": {"o_que": "livro do mês (realizado + carteira, regra de 19/10) contra a meta do plano",
                           "dia_1": 0.40, "dia_15": 0.65, "D7_do_fim": 0.80,
                           "acoes": "abaixo no dia 1: modo volume na pousada (regras.md 4c) e campanha direta; abaixo no dia 15: revisar pisos de feriado do mês e Balcony; acima com a trava de lotação ok: modo preço"},
}
revisao = {
    "mensal": "primeira segunda do mês: fechar o mês contra base/meta/folga; recalibrar índice de ocupação, elasticidade e fator de realização; refazer a varredura da Booking dos 60-90 dias seguintes; atualizar este plano",
    "trimestral": {"quando": "primeira segunda de janeiro, abril, julho e outubro",
                   "calendario": [
                       {"trimestre": "1T27 (jan)", "foco": "fechar dez/26 e recalibrar a elasticidade (e) com o mês inteiro; Carnaval e vale de fev-mar; venda direta no ar; Corpus e julho abertos no alvo"},
                       {"trimestre": "2T27 (abr)", "foco": "julho: ritmo contra 2026; calendário escolar (Lei 15.565/2026); Festival confirmado; agosto (o risco do inverno)"},
                       {"trimestre": "3T27 (jul)", "foco": "fechar o inverno; 7/9, CBQ e 12/10; Réveillon 2027/28 com piso de feriado e estadia do pacote (preço no alvo só a D-95, em 26/09); feriados de 2028 cadastrados depois do seu ok"},
                       {"trimestre": "4T27 (out)", "foco": "balanço de 2027; metas de 2028; Natal e Réveillon; Carnaval 2028 (25-29/02) no alvo"},
                       {"trimestre": "1T28 (jan)", "foco": "três feriadões de abril; Corpus em junho (D-90 em 15/03)"},
                       {"trimestre": "2T28 (abr)", "foco": "julho de 2028: pico de até 15 dias pelo calendário escolar; agosto"},
                       {"trimestre": "3T28 (jul)", "foco": "7/9, 12/10, Finados e Consciência às quintas/sextas; eleições (29-30/09 e 27-28/10 fracos)"},
                       {"trimestre": "4T28 (out)", "foco": "balanço de 2 anos; plano 2029-2030; Natal e Réveillon de 2028 pela proposta aprovada"},
                   ]},
}

def meta_de(m, p): return next(mm["receita_alvo"] for mm in metas_out if mm["mes"] == m and mm["pousada"] == p)
pf = PISOS
decisoes_dono = [
    {"id": "D-1", "tema": "Metas mínimas de agosto e janeiro", "fato": f"Agosto: mercado de 36% (igual a setembro); meta do plano {brl(meta_de('2027-08','Recanto'))} no Recanto e {brl(meta_de('2027-08','Villa'))} na Villa contra R$ 350/300 mil. Janeiro: meta {brl(meta_de('2027-01','Recanto'))} / {brl(meta_de('2027-01','Villa'))} pelo ritmo; em 2024, o melhor ano do Recanto, janeiro fez R$ 257 mil e agosto R$ 372 mil (com 90% de ocupação, quando o mercado era menor).",
     "proposta": "agosto na temporada baixa (R$ 220/150 mil) e janeiro com mínimo de R$ 250/200 mil; ou manter e aceitar o vermelho nesses meses."},
    {"id": "D-2", "tema": "Piso de sexta e sábado nos meses de vale (mar-abr, ago-nov)", "fato": f"R$ 850 no Genius 1 = R$ {n_(pf['fds']['Recanto'])} enviados no Recanto = ~R$ {n_(pf['fds']['Recanto']*FP['Recanto'])} públicos, perto do p55-p60 das suítes comparáveis em fim de semana comum (mediana R$ 977). Até 28/02 vale o padrão de R$ 1.000 (plano de 09/11).",
     "proposta": "manter o piso (é o que este plano usa) ou estender a decisão 2 do plano de 09/11 aos fins de semana de vale, com o padrão de R$ 1.000 e o preço pela régua."},
    {"id": "D-3", "tema": "Sábado fechado nos feriados (Regra H)", "fato": "O Recanto some das buscas de 2 noites com entrada ou saída no sábado (Carnaval sáb-seg, Corpus qui-sáb, 12/10 sáb-ter); 63% a 87% dos concorrentes com hidro também somem e vendem 3-4 noites.",
     "proposta": "manter a Regra H, também no Natal e no Réveillon de 2027 e 2028 (as propostas da D-4 já respeitam o sábado fechado); exceção só no Carnaval (entrada no sábado com 3 noites), se você quiser."},
    {"id": "D-4", "tema": "Natal e Réveillon de 2027 e 2028 (uma proposta por ano)", "fato": "25/12/2027, 01/01/2028, 23/12/2028 e 30/12/2028 caem no sábado (fechado para entrada e saída).",
     "proposta": "Natal 2027: 23→26, 24→26, 24→27 e 23→27 (23/12 com mínimo 3, 24 e 25/12 com 2, máxima 4; saída de sexta 24/12 fechada, como em 2026; sábado 25/12 fechado). Réveillon 2027/28: 30→02 (3 noites), extensões 29→02 e 30→03 (saídas de 30/12, 31/12 e 01/01 fechadas; máxima 4). Natal 2028: 22→25, 22→26, 24→26 e 25→27 (22/12 com mínimo 3, 24 e 25/12 com 2; saída de domingo 24/12 fechada; 25/12 com preço de Natal). Réveillon 2028/29: 29→01 (3 noites) e 29→02 (domingo 31/12 sem entrada e sem saída). Com essas travas, estas estadias ainda vendem e pedem o seu ok, uma a uma: 22→26 e 24→28 (2027); 21→25, 24→27, 24→28, 25→28 e 25→29 (2028); 28→01 (Réveillon 2028/29). Se não aprovar, a máxima por data fecha cada uma. Dados para cadastrar em `feriados_2028` → `regra_h_por_data` (formato de `quartos.json` → `regra_h_beds24`). Nada é cadastrado antes do seu ok."},
    {"id": "D-5", "tema": "Feriados isolados na quarta", "fato": f"Tiradentes 2027 (21/04) e Proclamação 2028 (15/11): mercado baixo/médio; piso de feriado de R$ 800 no bolso = R$ {n_(pf['feriado_800']['Q7'])} enviados no Recanto, ~3 vezes o mercado de dia de semana. Hoje: Tiradentes 2027 já está com estadia 1 pelo calendário; Proclamação 2028 fica com 2 até você decidir.",
     "proposta": "tratar como noite comum: terça com estadia 1 e quarta com 2 (estadia pelo dia de chegada), piso de R$ 500 no Genius 1 — ou seja, tirar o feriado de quartos.json."},
    {"id": "D-6", "tema": "Terça do Carnaval", "fato": "No Carnaval de 2026 a terça ficou em 46,7%. A terça 09/02/2027 está no feriado em quartos.json (piso de R$ 1.000 no bolso) e a 29/02/2028 entra igual neste plano.",
     "proposta": "manter as duas terças no feriado (nunca abaixo de R$ 800 no bolso: R$ 1.905 no Recanto e R$ 2.051 nas King Spa). Tirar a noite do feriado só com a sua ordem."},
    {"id": "D-7", "tema": "Afrodite depois de 28/02/2027", "fato": "A decisão 7 do plano de 09/11 (15% acima da Panorâmica I) vale até 28/02/2027. Depois volta a regra de 27/10: fim de semana fora de feriado de R$ 1.600 a R$ 1.800 na vitrine, só até 95 dias à frente, e nunca menos de 5% acima da mais cara.",
     "proposta": "este plano usa a regra de 27/10 a partir de 01/03/2027: em sexta e sábado, piso e alvo de no mínimo R$ 2.540 enviados (R$ 1.600 na vitrine) e teto de R$ 2.857 (R$ 1.800), mas nunca abaixo de 5% sobre o teto da Panorâmica I (ex.: mar/27, R$ 3.150). O motor aplica isso quando a noite entra na janela dele (até 60 dias), sempre dentro dos 95 dias da regra. Se você quiser manter os 15% acima da Panorâmica I depois de fevereiro, diga. Em nenhum caso o plano usa percent_min na Afrodite (seção 5)."},
    {"id": "D-8", "tema": "Configuração feita hoje na tela", "fato": "Balcony voltou ao conjunto aggressive; Panorâmica II com base de R$ 940, abaixo da Moinhos (R$ 954); base abaixo do mínimo do anúncio em 4 quartos.",
     "proposta": "confirmar a Balcony; Panorâmica II a R$ 995 (seção 5). A base abaixo do mínimo pode ficar: o mínimo segura."},
    {"id": "D-9", "tema": "Tarifa não reembolsável e política de cancelamento", "fato": "Cancelamento de 32%; concorrentes com hidro usam não reembolsável 10% abaixo. É desconto de OTA/oferta da Booking: PROIBIDO para a skill (regras.md seção 1; limites_seguranca.proibido). Fica fora das ações e da meta deste plano.",
     "proposta": "só você decide, na extranet. Antes, medir de novo o fator de vitrine: 10% a mais de desconto em cima do Genius 1 exigiria subir os pisos enviados (~R$ 1.085 → 1.205 e R$ 1.778 → 1.975 no Recanto) para manter os seus R$ 500/850."},
    {"id": "D-10", "tema": "Pico de julho de 2028", "fato": "O calendário escolar de 2028 ainda não saiu. Em 2027 o pico com 2 noites todos os dias (11-25/07) veio da sua ordem de 01/11.",
     "proposta": "estadia 2 todos os dias só nos 15 dias de férias confirmados (provável 09-23/07/2028); até lá, estadia pelo dia de chegada."},
    {"id": "D-11", "tema": "Estadia de 7/9 e 12/10 de 2027", "fato": "Beds24 com 3 noites contra 2 nas regras.", "proposta": "2 noites (regra) ou manter 3."},
    {"id": "D-12", "tema": "Market Research do PriceLabs", "fato": "Recurso não habilitado (403).", "proposta": "pedir ao suporte (grátis em beta)."},
    {"id": "D-13", "tema": "Balcony nos feriados depois de 2027", "fato": "Há duas versões. A regra (regras.md 4b e 4d): no feriado a Balcony segue o piso de vitrine (R$ 1.509 com R$ 800; R$ 1.887 com R$ 1.000) e a Regra G só a baixa, nunca a sobe. A execução de hoje da ordem dono-2026-12-08-balcony-flutua: D0, feriados e Réveillon fixos a 90% da King Spa livre mais barata (preço protegido) até 28/12/2027.",
     "proposta": "o plano usa piso de vitrine e alvo e teto a 90% da King Spa, o que cabe nas duas. Para 2028: manter o fixo a 90% nos feriados ou voltar a deixar a Balcony flutuar entre o piso de vitrine e os 90%."},
    {"id": "D-14", "tema": "Percentil-alvo de 01/03/2027 em diante", "fato": f"Sem nova ordem, volta a sua régua de 04/11: feriados, Natal, Réveillon e fim de semana de inverno na F5 (p90) com descida gradual; dia de semana na F2 (p50); fins de semana de dezembro na F3 (p65). O plano propõe percentis mais baixos no alvo (Recanto p45 dom-qui, p50 sex-sáb, p55-p60 feriado; Villa um degrau abaixo), com o mesmo teto (p90/p75). Ex.: Moinhos, out/27 dom-qui: régua R$ {n_(RD['exemplos_moinhos']['2027-10 sem']['regua_dono'][1])}, plano R$ {n_(RD['exemplos_moinhos']['2027-10 sem']['plano'][1])}; fins de semana de julho: régua R$ {n_(RD['exemplos_moinhos']['2027-07 fds_pico']['regua_dono'][1])}, plano R$ {n_(RD['exemplos_moinhos']['2027-07 fds_pico']['plano'][1])}.",
     "proposta": f"pelo modelo, a sua régua dá mais receita: mar-dez/2027 {brl(RD['por_ano']['2027_total']['regua_dono'])} contra {brl(RD['por_ano']['2027_total']['plano'])} ({pctf(RD['por_ano']['2027_total']['diferenca_pct'])}); 2028 {brl(RD['por_ano']['2028_total']['regua_dono'])} contra {brl(RD['por_ano']['2028_total']['plano'])} ({pctf(RD['por_ano']['2028_total']['diferenca_pct'])}). A diferença quase toda é da Villa; no Recanto o limite do RevPAR segura. O plano prefere o alvo mais baixo porque vendemos por ocupação e o e da elasticidade não está medido (0,66 a 2,70 sem corrigir). Escolha: (a) manter a sua régua (é o que vale sem resposta); (b) régua do plano; (c) régua do plano no dia de semana e a sua nos feriados e picos. A meta deste plano usa a régua do plano; com (a), a revisão de 04/01 refaz a meta."},
]

sens = mod["sensibilidade"]
BM = mod["base_mercado"]
POUCAS = sorted({k.split(" ")[1] for k, v in BM.items() if v["fds_noites_limpas"] <= 4})
POUCAS_TXT = ", ".join(MESES_PT[m[5:]] + "/" + m[2:4] + " (" + str(BM["Recanto " + m]["fds_noites_limpas"]) + " noites)" for m in POUCAS)
RP = mod["revpar"]
riscos = [
    f"Fatores não fecham entre si. Os pisos enviados são os que a skill aplica hoje por quartos.json: semana R$ 500 ÷ vitrine {dec(FVS['Recanto'],3)}/{dec(FVS['Villa'],3)}, fim de semana R$ 850 ÷ {dec(FVF['Recanto'],3)}/{dec(FVF['Villa'],3)} e feriado em reais no bolso ÷ fator_real {dec(FRS['Recanto'])}/{dec(FRS['Villa'])} (ainda do Genius 3). A receita usa o fator de realização medido na carteira de dez/26-jan/27 ({dec(pr['f_real']['2027']['Recanto'])} no Recanto e {dec(pr['f_real']['2027']['Villa'])} na Villa em 2027). Com o Genius 1, o fator_real deveria subir para ~0,47/0,44; então os pisos de feriado enviados (R$ {n_(pf['feriado_1000']['Q7'])} e R$ {n_(pf['feriado_1000']['VK7'])}) estão ~12% acima do necessário para os R$ 1.000 no bolso. A medição fica para a revisão de segunda; o plano não troca fator sem medição.",
    f"Villa: o fator público {dec(FP['Villa'])} daria vitrine Genius 1 de {dec(FP['Villa']*0.9,3)}, abaixo da vitrine de fds {dec(FVF['Villa'],3)} de quartos.json. Um dos dois está errado: se for o público, os alvos da Villa estão altos; se for a vitrine, o piso de fds da Villa (R$ {n_(pf['fds']['Villa'])}) está baixo. Medir os dois no mesmo quarto e na mesma data na revisão de segunda.",
    f"Mercado crescendo em oferta e a premissa de preço do mercado: as noites disponíveis da amostra do Airbnb subiram 60-70% em 12 meses e a ocupação do mercado caiu 5-7 pontos. No conjunto S12 (a base do plano), o RevPAR do mercado caiu 2,8% no Recanto e 3,8% na Villa em 12 meses. O plano supõe a ocupação de 2026 e a diária do mercado +5% ao ano (RevPAR do mercado +5% ao ano), porque a diária subiu 9-11% e a categoria de quartos cresceu 20-42%. Sensibilidade (meta de 2027 / 2028): ocupação do mercado −3 pontos: −{pctf(sens['menos_3_pontos']['2027']['queda_pct'])} / −{pctf(sens['menos_3_pontos']['2028']['queda_pct'])}; −5 pontos: −{pctf(sens['menos_5_pontos']['2027']['queda_pct'])} / −{pctf(sens['menos_5_pontos']['2028']['queda_pct'])}; RevPAR do mercado estável: −{pctf(sens['revpar_estavel']['2027']['queda_pct'])} / −{pctf(sens['revpar_estavel']['2028']['queda_pct'])}; tendência do S12 (−3% ao ano): −{pctf(sens['revpar_menos_3_ao_ano']['2027']['queda_pct'])} ({brl(sens['revpar_menos_3_ao_ano']['2027']['meta'])}) / −{pctf(sens['revpar_menos_3_ao_ano']['2028']['queda_pct'])} ({brl(sens['revpar_menos_3_ao_ano']['2028']['meta'])}); ocupação −3 pontos e diária sem os +5%: −{pctf(sens['menos_3_pontos_e_revpar_estavel']['2027']['queda_pct'])} / −{pctf(sens['menos_3_pontos_e_revpar_estavel']['2028']['queda_pct'])}.",
    f"Elasticidade incerta: o ritmo depois de 03/12 não fecha o valor de e. Sem corrigir a antecedência, ele vai de {dec(min(v['e_bruto'] for v in mod['elasticidade']['calibracao'].values()))} a {dec(max(v['e_bruto'] for v in mod['elasticidade']['calibracao'].values()))}; corrigindo pela nossa curva de set-nov, fica perto de 0. Além disso, a diária da carteira de dez-jan está puxada pelos pacotes de Natal e Réveillon, então o e sem correção mede também a mistura de noites caras. A meta usa 0,75; a base 1,0 e a folga 0,5. Na revisão de 04/01, calibrar só com noites comuns.",
    f"Base de fim de semana curta: depois de tirar feriados, vésperas e eventos, alguns meses ficam com poucas sextas e sábados limpos na base do mercado: {POUCAS_TXT} (meses de 2026 que servem de base para os mesmos meses de 2027 e 2028). O índice de fim de semana de set-nov sai de {mod['indice_ocupacao_set_nov']['medido_na_base_limpa']['Recanto']['fds']['noites']} noites. Os fins de semana de eleição de 2026 (02-03/10 e 23-24/10) voltaram à base nesta versão, porque não se repetem como evento em 2027; a L'Étape (25-26/09) segue fora porque volta como evento.",
    "Ocupação dos feriados presos no piso: nas noites de feriado em que o piso de R$ 1.000 no bolso fica acima do que o mercado pede (ex.: King Spa a R$ 2.564 enviados), o modelo tira parte da venda pela elasticidade. Por isso, em alguns meses a ocupação de feriado da meta fica abaixo da do fim de semana do mesmo mês. Isso diminui quando o fator_real for medido com o Genius 1 (o piso enviado cai sem mudar os R$ 1.000 no bolso).",
    "Ritmo de curto prazo fraco: dez/26 Recanto 30% (Natal 12,5% e Réveillon 28,7% contra 43% e 45% do mercado) e jan/27 com índice 0,69. As metas de dez/26 e jan/27 partem da projeção pelo ritmo, com o efeito das ações limitado à projeção com o índice de set-nov.",
    "Pisos do dono acima do mercado em vale: boa parte do meio de semana e dos fins de semana de vale do Recanto e a maioria dos feriados da Villa ficam presos no piso (lista na seção 3, marcados com * nas tabelas). A elasticidade já tira parte da venda dessas noites.",
    "Exceções por data abaixo dos pisos (07/12, 08/12 e fim de semana 11-12/12) baixam a diária média do plano; cada uma deve ter prazo curto e voltar ao piso.",
    "Dez/2027 a dez/2028 sem dado futuro do PriceLabs (só até 02/12/2027) e sem concorrência medida: as faixas de 2028 são as de 2027 × 1,05 e precisam da varredura de cada trimestre.",
    "Calendário incerto: férias de julho de 2027 (Lei 15.565/2026) e de 2028, datas do Festival de Inverno, Oktoberfest e congressos de 2028.",
    f"Dados próprios curtos: PriceLabs só desde 27/08/2026; sem 2025; o índice de ocupação vem de 3 meses (set-nov), {mod['indice_ocupacao_set_nov']['medido_na_base_limpa']['Recanto']['sem']['noites']} noites de semana e {mod['indice_ocupacao_set_nov']['medido_na_base_limpa']['Recanto']['fds']['noites']} de fim de semana na base limpa.",
]

mudancas_v2 = [
    "Base de mercado dom-qui e sex-sáb sem as noites de feriado, véspera e evento de 2025-26 (série diária do PriceLabs das duas pousadas); índice de set-nov medido de novo na mesma base.",
    "Elasticidade fora do piso (e = 0,75 na meta, 1,0 na base, 0,5 na folga) e limite do índice de RevPAR (Recanto 1,45; Villa 1,34; folga +10%), mostrado mês a mês.",
    "Cada noite de feriado e pacote pelo alvo do próprio evento; Natal e Réveillon em linhas separadas.",
    "Ocupação de feriado/evento = maior entre o nível do calendário e a do fim de semana do mesmo mês.",
    "Dez/26 e jan/27 ancorados na projeção multiplicativa pelo ritmo + 1/3 da distância até a projeção com o índice (efeito das ações), com teto.",
    "Fator público do Recanto 0,62 (medição de hoje); pisos enviados = os de quartos.json; divergência dos fatores na seção 9.",
    "Balcony pela Regra G (piso = maior entre R$ 690 e 85,5% da King Spa; teto ≤ 90%); Afrodite com a decisão 7 só até 28/02/2027 e arredondada para cima.",
    "Carnaval com a terça (09/02/2027 e 29/02/2028); Proclamação 2028 com estadia 2; D-5 reescrita.",
    "Natal 2026 e Réveillon 2026/27 só pelas ordens vigentes; Natal e Réveillon de 2027 e 2028 com uma proposta por ano.",
    "Órfã do PriceLabs só com 'não sobrescrever regra por data'; tarifa não reembolsável fora das ações e da meta; meta do Airbnb em preço final.",
    "Uma proposta só de base (Panorâmica II a R$ 995); toda mudança de personalização, base e mínimo vai ao dono.",
    "Pico de julho 2028 limitado a 15 dias; feriados de 2027 e julho de 2027 marcados como protegidos pela ordem de 08/12; datas de 2028 com substituições validadas contra os arquivos reais.",
    "Mediana pública do Réveillon pela medição (R$ 1.919 em 2 noites, R$ 2.010 em 3).",
]

mudancas_v3 = [
    "Afrodite, sex-sáb de 01/03/2027 em diante: piso de R$ 2.540 enviados (R$ 1.600 na vitrine) em todos os meses, não só até 95 dias de hoje, porque o motor só grava até 60 dias à frente, sempre dentro da regra de 27/10. Teto = maior entre R$ 2.857 e 1,05 × o teto da Panorâmica I (ex.: mar/27 R$ 3.150): ela nunca fica mais barata que a Panorâmica I.",
    "Balcony no feriado: piso de vitrine (R$ 1.509 / 1.887) e alvo e teto a 90% da King Spa livre mais barata, como a execução de hoje da ordem balcony-flutua (feriados fixos a 90%). A Regra G só baixa a Balcony no feriado. Qual versão vale depois de 2027: D-13.",
    "Proteção da ordem de 08/12 marcada noite a noite: † quando todas as noites estão protegidas e † parcial quando só parte (ex.: Natal 2027: 24-25/12 protegidas; 23/12 entra só pela proposta).",
    "Natal 2028 nos dados de cadastro: estadia por data (22/12: 3; 24 e 25/12: 2), pacote com 22→25, 22→26, 24→26 e 25→27 e saídas 25, 26 e 27/12; 25/12 no período do Natal (nível alta, estadia 2); 'Entre Natal e Réveillon' de 26 a 28/12.",
    "Saídas fechadas nos pacotes: 24/12/2027 e 24/12/2028 sem saída; 31/12/2028 sem entrada e sem saída; 30/12, 31/12 e 01/01 sem saída no Réveillon 2027/28; máxima por data. As estadias que ainda vendem fora do pacote vão ao dono uma a uma (D-4).",
    "Percentil-alvo: a régua do dono de 04/11 aparece lado a lado com a do plano (seção 5 e D-14), com o efeito na meta. Sem o ok dele, de 01/03/2027 vale a régua de 04/11.",
    "Picos: preço no alvo a D-95 (antes, D-120), o limite das regras por data.",
    "Limite do índice de RevPAR: melhor mês de set-nov × 1,03 (o Genius 1 pela mesma elasticidade, não × 1,125). Base com a média de set-nov × 1,03, para não ficar igual à meta. Nos meses L, a meta = limite × RevPAR do mercado.",
    "Premissa do mercado escrita (ocupação de 2026 e diária +5% ao ano) e sensibilidade de preço e ocupação para 2027 e 2028.",
    "Jan/27: as noites ainda a vender usam a diária da carteira sem 01-02/01 (Réveillon a preço de pacote).",
    "Peso de cada quarto medido em set-nov por tipo de noite (sem convergência para 1) e ocupações por quarto ajustadas para somar a ocupação da pousada. Tabela de alavancas refeita a partir da meta.",
    "Fator de realização de 2028 igual ao de 2027: a venda direta fica só na folga (antes contava duas vezes).",
    "Julho: o 'fim de semana do mês' para os feriados é o sex-sáb de pico.",
    "Evento que não é feriado (CBQ): cada noite com o piso do seu tipo de dia (dom-qui R$ 1.085 / 839; sex-sáb R$ 1.778 / 1.314).",
    "Proclamação 2028 com estadia 2 também no calendário; pico de julho 2028 de dom a qui só de 09 a 23/07 (24-29/07 no nível do pós-pico).",
    "Fins de semana de eleição de 2026 (02-03/10 e 23-24/10) de volta à base e ao índice; seção 9 com os meses de base curta.",
    "Textos: Aniversário de SP com o gatilho de 01/01; fatores públicos (Villa 0,64 no plano, 0,65 na skill; piso da Afrodite pelo 0,63 da skill); máximo do anúncio da Afrodite (R$ 10.000; preço até R$ 8.000 no Réveillon); exceções de 11 e 15/12 da Balcony; calibração de e de 0,66 a 2,70; índice de dezembro 0,76 e de janeiro 0,69; % do mínimo sem arredondar para 100% quando a meta fica abaixo.",
]

plano_json = {
    "versao": "2026-12-08 v3", "gerado_em": "2026-12-08 (BRT)", "modo": "somente leitura; nada gravado no PriceLabs, Beds24 ou repositório",
    "fontes": ["pesquisa/mercado.json", "pesquisa/desempenho.json", "pesquisa/calendario_2027_2028.json", "pesquisa/concorrentes.json", "pesquisa/configuracao.json",
               "raw/mercado_diario_recanto.json", "raw/mercado_diario_villa.json", "raw/pms_reservations_all.json",
               "references/regras.md", "dados/quartos.json", "dados/ordens_dono.json", "dados/sazonalidade.json", "dados/metas_faturamento.json", "dados/historico_proprio.json"],
    "precedencia": "regras.md, estrategia.md, quartos.json, ordens_dono.json e sazonalidade.json vencem este plano onde divergirem",
    "fatos_de_hoje": [
        "Bases novas pela tela (16:03-16:27): Moinhos 954, Panorâmica I 1.034, Afrodite 1.680, Panorâmica II 940, King Spa 7 945, Balcony 582, King Spa 2 901.",
        "Ordem dono-2026-12-08-nova-base ('Cair, mas proteger picos'): 1.772 noites regravadas — FEITO.",
        "Ordem dono-2026-12-08-balcony-flutua: Balcony na faixa 85,5-90% em 248 noites (09/12/2026-28/12/2027); D0, feriados e Réveillon fixos a 90% — FEITO.",
        "O dono refez a configuração do PriceLabs e pediu 'dá uma olhadinha em tudo': as mudanças de personalização, base e mínimo são recomendações para ele aprovar.",
        "Ordem dono-2026-12-08-recanto-fds-concorrentes (11-12/12, degraus pela lotação) vigente.",
    ],
    "mudancas_v3": mudancas_v3,
    "mudancas_v2": mudancas_v2,
    "premissas": mod["premissas"],
    "metodo_metas": {
        "base_mercado": mod["base_mercado"], "excluidas_da_base": mod["excluidas_da_base"],
        "indice_ocupacao_set_nov": mod["indice_ocupacao_set_nov"],
        "elasticidade": mod["elasticidade"], "revpar": mod["revpar"], "sensibilidade": mod["sensibilidade"], "regua_dono_04_11": mod["regua_dono"],
        "premissa_mercado": "mercado com a ocupação do mesmo mês de 2026 e diária +5% ao ano = RevPAR do mercado +5% ao ano (motivo: diária do mercado +9-11% em 12 meses e categoria de quartos +20-42%); o S12 inteiro teve RevPAR −2,8% (Recanto) e −3,8% (Villa) em 12 meses: ver sensibilidade",
        "peso_quarto_set_nov": mod["peso_quarto_set_nov"], "alavancas": mod["alavancas"], "carteira_jan_27": mod["carteira_jan_27"],
        "formula": "ocupação dom-qui/sex-sáb = índice de set-nov (base limpa) × ocupação do mercado do mesmo mês de 2026 sem feriados × (índice de diária do plano ÷ índice de diária de set-nov)^(−e), teto 85%/95%; feriado/evento = maior entre o nível do calendário e o fds do mês; receita = Σ unidades vendidas × alvo do quarto (do próprio evento) × fator de realização; o mês é cortado se o índice de RevPAR passar do limite (nos meses cortados, receita = limite × RevPAR do mercado); ocupação por quarto = peso medido em set-nov × fator comum, somando a ocupação da pousada (teto 97%)",
    },
    "pisos_enviados": {"fonte": "os que a skill aplica hoje por quartos.json (fator_vitrine_semana/fds, fator_real, fator_vitrine da Balcony)",
                       "Recanto": {"dom_qui": pf["sem"]["Recanto"], "sex_sab_mar27_em_diante": pf["fds"]["Recanto"], "sex_sab_dez26_fev27": "padrão R$ 1.000 (mínimo do anúncio R$ 1.085)",
                                   "feriado_R$1000_no_bolso": pf["feriado_1000"]["Q7"], "feriado_R$800_no_bolso": pf["feriado_800"]["Q7"], "Afrodite_minimo": 1500,
                                   "Afrodite_fds_mar27_95_dias": {"piso": pf["afrodite_fds_enviado"][0], "teto": pf["afrodite_fds_enviado"][1], "regra": "R$ 1.600-1.800 na vitrine ÷ fator público da skill, 0,63 (quartos.json), até a medição de 14/12; vale em todos os meses de 01/03/2027 em diante, porque o motor só grava até 60 dias à frente; teto nunca abaixo de 1,05 × teto da Panorâmica I"}},
                       "Villa": {"dom_qui": pf["sem"]["Villa"], "sex_sab_mar27_em_diante": pf["fds"]["Villa"], "sex_sab_dez26_fev27": "padrão R$ 1.000",
                                 "feriado_R$1000_no_bolso": pf["feriado_1000"]["VK7"], "feriado_R$800_no_bolso": pf["feriado_800"]["VK7"]},
                       "Balcony": {"regra_g": "piso = maior entre R$ 690 e 85,5% da King Spa livre mais barata; teto 90%; arredondamentos para dentro da faixa",
                                   "minimo": 690, "dom_qui": int(-(-0.855 * pf["sem"]["Villa"] // 1)), "sex_sab_dez26_fev27": 855, "sex_sab_mar27_em_diante": int(-(-0.855 * pf["fds"]["Villa"] // 1)),
                                   "feriado_vitrine_R$1000": pf["feriado_1000"]["Balcony"], "feriado_vitrine_R$800": pf["feriado_800"]["Balcony"],
                                   "excecao": "regra dos 80%: com 8 ou 9 das 9 suítes com banheira vendidas, mercado do quarto sem banheira, nunca acima da Regra G nem abaixo de R$ 630 ou do piso de feriado"},
                       "limite_seguranca_70pct": {"Q7": 560, "Double": 630, "Q2": 595, "Afrodite": 1050, "VK7": 700, "VK2": 630, "Balcony": 630}},
    "relacoes_entre_quartos": {"Q7": "referência do Recanto (Moinhos)", "Q2": "Moinhos × 1,03 (entre Moinhos e Panorâmica I)",
                               "Double": "Moinhos × 1,06",
                               "Afrodite": "Panorâmica I × 1,20 de dom a qui (arredondado para cima); sex-sáb × 1,15 até 28/02/2027 (decisão 7); de 01/03/2027, regra de 27/10: piso R$ 2.540 enviados (R$ 1.600 na vitrine) em todos os meses e teto = maior entre R$ 2.857 e 1,05 × teto da Panorâmica I (a regra dos 5% vence a faixa); feriado e pacote × 1,15",
                               "VK7": "referência da Villa", "VK2": "= King Spa 7",
                               "Balcony": "Regra G fora de feriado: piso = maior entre R$ 690 e 85,5% da King Spa livre mais barata; alvo ~88%; teto 90%. Feriado e pacote: piso de vitrine (R$ 1.509 / 1.887; a Regra G só baixa) e alvo e teto a 90% da King Spa livre mais barata (hoje fixos a 90% pela ordem dono-2026-12-08-balcony-flutua até 28/12/2027; depois, D-13). Exceções: 11 e 15/12/2026 pela ordem dono-2026-12-05-lotar-10-dias e Réveillon 2026/27 pela ordem 250k. Regra dos 80% como exceção"},
    "anual": anual,
    "metas_mensais": metas_out,
    "faixas": mod["faixas"],
    "eventos": mod["eventos"],
    "periodos_2028": periodos_2028,
    "substituicoes_sazonalidade_dez_2027": subst_saz,
    "feriados_2028": feriados_2028,
    "validacao_cadastro": {"periodos": VAL_P, "feriados": VAL_F},
    "datas_2028": [d for d in cal["datas"] if d["inicio"] >= "2027-12-24"],
    "mudancas_calendario_2027": cal["mudancas_2027_contra_calendario_vigente"],
    "estadias": estadias,
    "pacotes": pacotes,
    "recomendacoes": {"pricelabs": rec_pricelabs, "canais_marketing": rec_canais,
                      "campanhas": [{"evento": a, "noites": b, "pre_venda_base": c, "campanha_publica": d_, "preco_no_alvo": e} for a, b, c, d_, e in campanhas],
                      "decisoes_do_dono": decisoes_dono},
    "gatilhos": gatilhos, "revisao": revisao, "riscos": riscos,
}
json.dump(plano_json, open(f"{OUT}/plano_24_meses.json", "w"), ensure_ascii=False, indent=1)

# ================================================================== MD
L = []
a = anual
def pm(k, c="meta"): return a[k][c] / a[k]["minimo_dono"] * 100
def lista_meses(p, cond, anos=("2027",)):
    return ", ".join(mlabel(mm["mes"]) for mm in metas_out if mm["pousada"] == p and mm["mes"][:4] in anos and cond(mm)) or "nenhum"
abaixo = lambda mm: mm["receita_alvo"] < mm["minimo_dono"]
cobre_folga = lambda mm: mm["receita_alvo"] < mm["minimo_dono"] <= mm["folga"]["receita"]
nao_cobre = lambda mm: mm["folga"]["receita"] < mm["minimo_dono"]
mt = {(mm["mes"], mm["pousada"]): mm for mm in metas_out}

L.append("# Plano de 24 meses: Recanto dos Moinhos e Villa Dolce Amore (dez/2026 a dez/2028)\n")
L.append("Versão 3, de 08/12/2026 (refeita depois das duas revisões independentes da versão 2). Feito só com leitura; nada foi gravado no PriceLabs, no Beds24 ou na Booking. Onde este plano divergir de `regras.md`, `quartos.json`, `ordens_dono.json` ou `sazonalidade.json`, valem eles. Dados em `plano_24_meses.json`.\n")
L.append("## Resumo em 1 minuto\n")
L.append(f"1. **Meta de 2027: {brl(a['2027_total']['meta'])}** ({pm('2027_total'):.0f}% da soma dos seus mínimos). **2028: {brl(a['2028_total']['meta'])}** ({pm('2028_total'):.0f}%). Se tudo andar (folga): {mi(a['2027_total']['folga'])} e {mi(a['2028_total']['folga'])} milhões; se só o preço mudar (base): {mi(a['2027_total']['base'])} e {mi(a['2028_total']['base'])} milhões.")
L.append(f"2. A meta caiu da versão 1 (R$ 5,27 milhões em 2027) e da versão 2 ({brl(V2['2027_total'])} em 2027 e {brl(V2['2028_total'])} em 2028). Na versão 3, o teto de quanto dá para ganhar acima do mercado ficou mais realista: o melhor mês de set-nov × 1,03, e não × 1,125. No Recanto esse teto decide a meta em quase todos os meses (marca L).")
L.append(f"3. **Meses de 2027 abaixo do seu mínimo:** Recanto {lista_meses('Recanto', abaixo)}; Villa {lista_meses('Villa', abaixo)}.")
L.append("4. **Agora estamos atrás:** dezembro e janeiro vendem abaixo do mercado. Amanhã (09/12) entra o 1º passo do Natal do Recanto, se a noite tiver menos de 8 de 16 vendidas; o fim de semana 11-12/12 segue em degraus pela lotação.")
L.append("5. **Já feito hoje:** a troca de base ficou protegida (1.772 noites; feriados e julho de 2027 de volta ao valor de antes) e a Balcony passou a flutuar entre 85,5% e 90% da King Spa (248 noites).")
L.append("6. **PriceLabs:** depois da sua configuração de hoje, a seção 5 traz recomendações para você aprovar (piso de fim de semana, Afrodite, estadia, Panorâmica II). Nada foi mexido.")
L.append("7. **Só você decide (seção 8):** Natal e Réveillon de 2027 e 2028 (com as estadias que ainda vendem fora do pacote, uma a uma), a Afrodite depois de fevereiro, a régua de preço de 01/03/2027 em diante (D-14: sem o seu ok, vale a sua régua de 04/11), a Balcony nos feriados depois de 2027 (D-13), os feriados de quarta e a terça do Carnaval.\n")

qsn = desemp["quartos_realizado_set_nov_2026"]
def qo(q): return f"{int(qsn[q]['ocupacao']*100 + 0.5)}%"
L.append("## 1. Ponto de partida (08/12/2026)\n")
L.append("| Indicador | Recanto | Villa | Leitura |")
L.append("|---|---|---|---|")
L.append("| Receita set / out / nov 2026 | R$ 179 / 146 / 170 mil | R$ 139 / 130 / 148 mil | 66-81% e 87-99% dos seus mínimos de baixa |")
L.append(f"| Ocupação set-nov contra o mercado (sem feriados) | dom-qui {dec(mod['indice_ocupacao_set_nov']['medido_na_base_limpa']['Recanto']['sem']['indice'])}, sex-sáb {dec(mod['indice_ocupacao_set_nov']['medido_na_base_limpa']['Recanto']['fds']['indice'])} vez o mercado | {dec(mod['indice_ocupacao_set_nov']['medido_na_base_limpa']['Villa']['sem']['indice'])} e {dec(mod['indice_ocupacao_set_nov']['medido_na_base_limpa']['Villa']['fds']['indice'])} | vendemos por ocupação |")
L.append("| Diária recebida set-nov | R$ 560-637 | R$ 499-639 | não vendemos por preço |")
rpm = mod["revpar"]["medido_set_nov"]
L.append(f"| Índice de RevPAR set-nov (ocupação × diária contra o mercado) | {dec(min(v for k,v in rpm.items() if k.startswith('Recanto')))}-{dec(max(v for k,v in rpm.items() if k.startswith('Recanto')))} | {dec(min(v for k,v in rpm.items() if k.startswith('Villa')))}-{dec(max(v for k,v in rpm.items() if k.startswith('Villa')))} | o que o mercado nos deixa ganhar hoje |")
L.append("| Meio de semana set-nov | 41-52%, R$ 426-498 | 40-57%, R$ 384-520 | o ponto fraco |")
L.append("| Dezembro (1-7 realizado + carteira) | R$ 114,7 mil, 30% | R$ 126,6 mil, 41% | Natal e Réveillon abaixo do mercado |")
L.append("| Antecedência | mediana 2 dias; 45% com até 1 dia; 6% com mais de 30 | | o hóspede decide em cima da hora |")
L.append("| Canais (ago-dez) | Booking 66%, direto à mão 17%, Airbnb 13%, site 4% | | cancelamento 32% |")
L.append("| Mercado (12 meses) | ocupação 38,9% (era 43,6%), diária +9,2% | 44,1% (era 50,7%), +10,8% | oferta +60-70%: o mercado troca ocupação por preço |")
L.append(f"| Quartos (set-nov) | Panorâmica I {qo('Double')} a R$ {qsn['Double']['adr']}; Afrodite {qo('Afrodite')}; Moinhos {qo('Q7')} | King Spa 2 {qo('VK2')}; King Spa 7 {qo('VK7')}; Balcony {qo('Balcony')} | Moinhos e Balcony puxam para baixo |\n")
L.append("**O que já vale hoje (08/12):**")
L.append("- Bases novas pela tela: Moinhos 954, Panorâmica I 1.034, Afrodite 1.680, Panorâmica II 940, King Spa 7 945, Balcony 582, King Spa 2 901.")
L.append("- 'Cair, mas proteger picos' (ordem dono-2026-12-08-nova-base): **feito**. 1.772 noites regravadas: noites comuns no % de antes sobre a base nova, nunca abaixo dos pisos; feriados de quartos.json e julho de 2027 de volta ao valor em reais de antes; coerência do Recanto e Regra G.")
L.append("- Balcony flutua (ordem dono-2026-12-08-balcony-flutua): **feito**. Faixa de 85,5% a 90% da King Spa livre mais barata em 248 noites (09/12/2026 a 28/12/2027); D0, feriados e Réveillon fixos a 90%. Seguem as próprias ordens: 11/12 (R$ 1.689) e 15/12 (R$ 927), da ordem dono-2026-12-05-lotar-10-dias, e o Réveillon 2026/27 (ordem 250k).")
L.append("- Fim de semana 11-12/12 do Recanto (ordem dono-2026-12-08-recanto-fds-concorrentes): preço na base dos concorrentes, subindo em degraus pela lotação.")
L.append("- **Amanhã, 09/12:** 1º passo do Natal do Recanto (ordem dono-2026-11-30-natal-recanto-dois-passos): com menos de 8 de 16 vendidas na noite, Moinhos 2.450, Panorâmicas 2.900 e Afrodite 3.335; o 2º passo é em 16/12, ao piso de R$ 800 líquidos.\n")

# ---- 2. metas
el = mod["elasticidade"]; cal_e = el["calibracao"]; idxm = mod["indice_ocupacao_set_nov"]["medido_na_base_limpa"]
L.append("## 2. Metas por mês\n")
L.append("**Como foram feitas (em palavras simples).**")
L.append(f"- **Mercado de base:** a ocupação do mercado no mesmo mês de 2026 (dezembro: 2025), separada em dom-qui e sex-sáb, **sem as noites de feriado, véspera e evento**. Feriados e eventos de 2027-28 entram só pelo nível deles. Exemplo: fevereiro dom-qui do Recanto sai de 17,9%, não de 25,7% (o Carnaval de 2026 ficava dentro).")
L.append(f"- **Premissa do mercado:** a ocupação do mercado fica a de 2026 e a diária do mercado sobe 5% ao ano. Ou seja, o RevPAR do mercado (ocupação × diária) sobe 5% em 2027 e 10,25% em 2028 contra 2026. Por quê: a diária do mercado subiu 9-11% em 12 meses e a categoria de quartos cresceu 20-42%. Contra: no conjunto S12, o RevPAR caiu 2,8% (Recanto) e 3,8% (Villa) em 12 meses, com oferta +60-70%. Se essa queda seguir (−3% ao ano), a meta cai {pctf(SENS['revpar_menos_3_ao_ano']['2027']['queda_pct'])} em 2027 e {pctf(SENS['revpar_menos_3_ao_ano']['2028']['queda_pct'])} em 2028 (seção 9).")
L.append(f"- **Nosso índice:** medido de novo em set-nov **na mesma base**: Recanto {dec(idxm['Recanto']['sem']['indice'])} vez o mercado no meio de semana e {dec(idxm['Recanto']['fds']['indice'])} no fim de semana; Villa {dec(idxm['Villa']['sem']['indice'])} e {dec(idxm['Villa']['fds']['indice'])}.")
L.append(f"- **Preço mais alto vende menos:** fora dos feriados, a ocupação = índice × mercado × (índice de diária do plano ÷ índice de diária de set-nov)^(−e). Escolhi **e = 0,75 na meta** (1,0 na base e 0,5 na folga). Por quê: o ritmo depois de 03/12 não fecha o valor. Sem corrigir a antecedência, o e vai de {dec(cal_e['Villa 2026-12']['e_bruto'])} a {dec(cal_e['Recanto 2026-12']['e_bruto'])} (Recanto dez {dec(cal_e['Recanto 2026-12']['e_bruto'])} e jan {dec(cal_e['Recanto 2027-01']['e_bruto'])}; Villa dez {dec(cal_e['Villa 2026-12']['e_bruto'])} e jan {dec(cal_e['Villa 2027-01']['e_bruto'])}). Corrigindo pela nossa curva de antecedência (vendemos mais tarde que o mercado), a carteira está igual ou à frente do esperado e o e fica perto de 0. Atenção: a diária da carteira de dez-jan está puxada pelos pacotes de Natal e Réveillon, então o e sem correção mede também a mistura de noites caras. Fiquei no meio da faixa de 0,5 a 1,0 e refaço com dezembro fechado, só com noites comuns.")
L.append(f"- **Limite do índice de RevPAR (o teto da meta):** quanto ganhamos por quarto disponível contra o mercado. Medido em set-nov: Recanto {dec(RP['media_set_nov']['Recanto'])} na média e {dec(RP['melhor_mes_set_nov']['Recanto'])} no melhor mês; Villa {dec(RP['media_set_nov']['Villa'])} e {dec(RP['melhor_mes_set_nov']['Villa'])}. O Genius 1 faz o hóspede da Booking pagar 12,5% a mais pelo mesmo enviado, mas, pela mesma elasticidade da meta (0,75), isso vale só ~{dec(RP['efeito_genius1'])} no RevPAR. Limite da meta = melhor mês × {dec(RP['efeito_genius1'])}: Recanto {dec(RP['limite']['Recanto'])} e Villa {dec(RP['limite']['Villa'])}. Base = média × {dec(RP['efeito_genius1'])} ({dec(RP['limite_base']['Recanto'])} e {dec(RP['limite_base']['Villa'])}); folga = limite +10% (o resto do Genius 1 e as campanhas).")
L.append(f"- **Meses L:** quando o modelo passa do limite, a venda é cortada até ele. Nesses meses a meta é exatamente o limite × o RevPAR do mercado do mês (não o modelo). Isso acontece em {sum(1 for mm in metas_out if mm['pousada']=='Recanto' and mm['mes']>='2027-02' and (mm['corte_pelo_limite_revpar'] or 0) > 0)} dos 23 meses do Recanto (fev/27 a dez/28) e em {sum(1 for mm in metas_out if mm['pousada']=='Villa' and mm['mes']>='2027-02' and (mm['corte_pelo_limite_revpar'] or 0) > 0)} da Villa. Ou seja: no Recanto, a meta é 'ganhar do mercado como no melhor mês de set-nov', mais o Genius 1.")
L.append("- **Feriados e pacotes:** cada noite pelo alvo do próprio evento (Natal ≠ Réveillon; CBQ e L'Étape ≠ 7 de Setembro). Ocupação = maior entre o nível do calendário (muito alta 90%, alta 76%, média 58%; Réveillon 90%, Natal 65%) e a do fim de semana do mesmo mês (em julho, o sex-sáb de pico). Nas noites presas no piso de feriado (ex.: King Spa a R$ 2.564 enviados), a venda cai pela elasticidade e pode ficar abaixo da do fim de semana do mês; isso diminui com o fator_real medido no Genius 1.")
L.append("- **Quartos:** cada quarto vende com o peso medido em set-nov no mesmo tipo de noite (ex.: Balcony 0,25 da média da Villa no dom-qui e 0,64 no sex-sáb; King Spa 7 1,49 e 1,20), ajustado para que a soma bata com a ocupação da pousada.")
L.append(f"- **Diária recebida** = enviada × fator de realização (o que entra ÷ o que o PriceLabs manda). Medido na carteira de dez/26-jan/27: 0,53-0,58. O plano usa um pouco abaixo: Recanto {dec(pr['f_real']['2027']['Recanto'])} e Villa {dec(pr['f_real']['2027']['Villa'])}, igual em 2027 e 2028. A venda direta maior fica só na folga (não conta duas vezes). Os pisos usam outros fatores (seção 3 e seção 9).")
L.append(f"- **Dez/26 e jan/27:** base = projeção pelo ritmo do mercado (multiplicativa); meta = base + 1/3 da distância até a projeção com o índice de set-nov (efeito das ações: Natal em dois passos, fim de semana 11-12/12, lotar 10 dias, Réveillon 250k, campanha de janeiro); folga = base + 2/3; **teto** = a projeção com o índice de set-nov, que supõe o índice da carteira do Recanto voltando de {dec(cal_e['Recanto 2026-12']['indice_carteira'])} (dez) e {dec(cal_e['Recanto 2027-01']['indice_carteira'])} (jan) para {dec(mt[('2027-01','Recanto')]['ancora_ritmo']['indice_set_nov'])}. Em janeiro, as noites ainda a vender usam a diária da carteira sem 01-02/01 (Recanto R$ {mt[('2027-01','Recanto')]['ancora_ritmo']['diaria_das_noites_a_vender']['usada']} e Villa R$ {mt[('2027-01','Villa')]['ancora_ritmo']['diaria_das_noites_a_vender']['usada']}), porque 01-02/01 foram vendidas a preço de pacote.")
L.append("- **Base** = 85% da ocupação e 97% da diária; **folga** = +10% de ocupação e +5% de diária. Receita = ocupação × diária recebida × unidades × noites. Os totais anuais não incluem dez/26. Nos meses cortados pelo limite (`L`), a base pode mostrar ocupação igual ou maior que a da meta: ela cobra menos.\n")
for ano in ("2027", "2028"):
    for p in ("Recanto", "Villa"):
        L.append(f"### {p} {ano}{' (com o resto de dez/2026)' if ano == '2027' else ''}\n")
        L.append("| Mês | Ocupação meta (base–folga) | Diária recebida | Diária enviada | Receita meta | Base – folga | Seu mínimo | Meta ÷ mínimo | RevPAR (ocup. × diária) | Referência |")
        L.append("|---|---|---|---|---|---|---|---|---|---|")
        for mm in metas_out:
            if mm["pousada"] != p: continue
            if not (mm["mes"][:4] == ano or (ano == "2027" and mm["mes"] == "2026-12")): continue
            r = mm["referencias"]; refs = []
            if r.get("2024"): refs.append(f"2024: {mil(r['2024'])} mil")
            if r.get("2026") and mm["mes"][:4] in ("2026", "2027"): refs.append(f"2026: {mil(r['2026'])} mil")
            if r.get("realista_metas_faturamento"): refs.append(f"realista: {mil(r['realista_metas_faturamento'])} mil")
            if mm.get("indice_revpar") is not None:
                rp = f"{dec(mm['indice_revpar'])} ({dec(mm['indice_ocupacao'])} × {dec(mm['indice_diaria'])}){' L' if mm['corte_pelo_limite_revpar'] > 0 else ''}"
            else:
                rp = "pelo ritmo"
            L.append(f"| {mlabel(mm['mes'])} | {pctf(mm['ocupacao_alvo'])} ({pctf(mm['base']['ocupacao'])}–{pctf(mm['folga']['ocupacao'])}) | {brl(mm['adr_recebida_alvo'])} | {brl(mm['adr_enviada_alvo'])} | **{mil(mm['receita_alvo'])} mil** | {mil(mm['base']['receita'])} – {mil(mm['folga']['receita'])} mil | {mil(mm['minimo_dono'])} mil | {pct_min(mm['receita_alvo'], mm['minimo_dono'])} | {rp} | {'; '.join(refs) or '—'} |")
        k = f"{ano}_{p}"
        L.append(f"| **{ano}** | | | | **{mil(a[k]['meta'])} mil** | {mil(a[k]['base'])} – {mil(a[k]['folga'])} mil | {mil(a[k]['minimo_dono'])} mil | {pct_min(a[k]['meta'], a[k]['minimo_dono'])} | | |\n")
L.append("### Resumo anual\n")
L.append("| Ano | Pousada | Base | Meta | Folga | Seus mínimos | Meta ÷ mínimo | Folga ÷ mínimo |")
L.append("|---|---|---|---|---|---|---|---|")
for ano in ("2027", "2028"):
    for p in ("Recanto", "Villa", "total"):
        k = f"{ano}_{p}"
        L.append(f"| {ano} | {p if p != 'total' else '**Portfólio**'} | {brl(a[k]['base'])} | **{brl(a[k]['meta'])}** | {brl(a[k]['folga'])} | {brl(a[k]['minimo_dono'])} | {pct_min(a[k]['meta'], a[k]['minimo_dono'])} | {pct_min(a[k]['folga'], a[k]['minimo_dono'])} |")
L.append("")
L.append(f"Versão 1: meta de 2027 {brl(V1['2027_total'])} e de 2028 {brl(V1['2028_total'])}. Versão 2: {brl(V2['2027_total'])} e {brl(V2['2028_total'])}. Da versão 2 para a 3, a maior parte da queda é o limite do RevPAR (× 1,03 em vez de × 1,125); somam-se o fator de realização de 2028 igual ao de 2027, janeiro sem a diária dos pacotes e os pesos dos quartos medidos.\n")
L.append("### O caminho até o seu mínimo (e a folga)\n")
AR, AV = ALV['2027_Recanto'], ALV['2027_Villa']
L.append(f"A meta já pede, em média (fev-dez/2027): meio de semana do Recanto a {pctf(AR['ocupacao_dom_qui_meta'])} (R$ {AR['diaria_dom_qui_meta']} recebidos) e da Villa a {pctf(AV['ocupacao_dom_qui_meta'])} (R$ {AV['diaria_dom_qui_meta']}); Moinhos a {pctf(AR['Q7']['ocupacao_meta'])} (set-nov: {pctf(AR['Q7']['set_nov_2026']['ocupacao'])} a R$ {AR['Q7']['set_nov_2026']['adr']}); Balcony a {pctf(AV['Balcony']['ocupacao_meta'])} (set-nov: {pctf(AV['Balcony']['set_nov_2026']['ocupacao'])} a R$ {AV['Balcony']['set_nov_2026']['adr']}). As alavancas abaixo são o que vem **além** disso, cada uma medida sozinha com a diária da meta. A folga fica em média R$ {mil1(AR['folga_menos_meta_media_mes'])} mil/mês acima da meta no Recanto e R$ {mil1(AV['folga_menos_meta_media_mes'])} mil/mês na Villa.\n")
L.append("| Alavanca (além da meta) | Recanto | Villa | Como medir |")
L.append("|---|---|---|---|")
L.append(f"| Meio de semana +10 pontos acima da meta (pacotes, lista fechada, workation, Google) | ~R$ {mil1(AR['meio_de_semana_mais_10_pontos'])} mil/mês | ~R$ {mil1(AV['meio_de_semana_mais_10_pontos'])} mil/mês | ocupação dom-qui contra a tabela da meta |")
L.append(f"| Moinhos +10 pontos acima dos {pctf(AR['Q7']['ocupacao_meta'])} da meta (7 unidades) | ~R$ {mil1(AR['Q7']['mais_10_pontos_por_mes'])} mil/mês | — | ocupação do quarto |")
L.append(f"| Balcony +10 pontos acima dos {pctf(AV['Balcony']['ocupacao_meta'])} da meta (quarto sem banheira na Villa cheia) | — | ~R$ {mil1(AV['Balcony']['mais_10_pontos_por_mes'])} mil/mês | ocupação do quarto |")
L.append(f"| Venda direta: +5 pontos de participação no preço de tabela (+2,5% de diária; só na folga) | ~R$ {mil1(AR['venda_direta_mais_2_5pct_diaria'])} mil/mês | ~R$ {mil1(AV['venda_direta_mais_2_5pct_diaria'])} mil/mês | fator de realização |")
L.append("| Picos no alvo (já dentro da meta) | Carnaval, Corpus, julho, Réveillon | idem | percentil na busca da Booking |\n")
L.append("No Recanto, quase todos os meses estão no limite do RevPAR (L): ali as alavancas só viram receita se o índice de RevPAR passar do melhor mês de set-nov. É isso que a folga (+10% no limite) mede.\n")
L.append(f"Com as alavancas andando (coluna da folga), o mínimo fica coberto também em {lista_meses('Recanto', cobre_folga, ('2027','2028'))} no Recanto e em {lista_meses('Villa', cobre_folga, ('2027','2028'))} na Villa. Mesmo com a folga ficam abaixo: Recanto {lista_meses('Recanto', nao_cobre, ('2027','2028'))}; Villa {lista_meses('Villa', nao_cobre, ('2027','2028'))}. Ali a distância só fecha com mais preço nos fins de semana e feriados (a revisão trimestral sobe 5 pontos quando a ocupação bate) ou com o ajuste das metas de temporada (seção 8, D-1).\n")

# ---- 3. faixas
FX = mod["faixas"]
L.append("## 3. Faixas de preço por mês e tipo de noite\n")
L.append(f"**Como ler.** Valores em **preço enviado** (a tabela do PriceLabs, antes dos descontos da Booking). **Piso** = trava dura, o maior entre: o seu piso (R$ 500 dom-qui e R$ 850 sex-sáb no Genius 1), o mínimo do anúncio, o padrão de qualidade, o piso de feriado (R$ 800 ou R$ 1.000 no bolso) e, na Balcony, a **Regra G** (85,5% da King Spa livre mais barata, nunca abaixo de R$ 690). **Alvo** = o preço da noite no ritmo da curva. **Teto** = só para noite à frente da curva perto da data. O motor de pace decide noite a noite; estas faixas são o trilho dele. `*` = presa no piso (o mercado pediria menos que o seu piso).\n")
L.append(f"**Fatores.** Os pisos enviados são os que a skill aplica hoje por quartos.json: R$ 500 ÷ {dec(FVS['Recanto'],3)} = R$ {n_(pf['sem']['Recanto'])} (Recanto) e ÷ {dec(FVS['Villa'],3)} = R$ {n_(pf['sem']['Villa'])} (Villa); R$ 850 ÷ {dec(FVF['Recanto'],3)} = R$ {n_(pf['fds']['Recanto'])} e ÷ {dec(FVF['Villa'],3)} = R$ {n_(pf['fds']['Villa'])}; feriado R$ 1.000 no bolso ÷ fator_real {dec(FRS['Recanto'])} = R$ {n_(pf['feriado_1000']['Q7'])} e ÷ {dec(FRS['Villa'])} = R$ {n_(pf['feriado_1000']['VK7'])} (R$ 800: {n_(pf['feriado_800']['Q7'])} e {n_(pf['feriado_800']['VK7'])}). Os alvos vêm do preço público ÷ fator público: {dec(FP['Recanto'])} no Recanto (medição de hoje; a skill ainda usa {dec(FPS['Recanto'])}) e {dec(FP['Villa'])} na Villa (medições de 23/11 e 08/12; a skill usa {dec(FPS['Villa'])}). O piso de fim de semana da Afrodite (R$ {n_(pf['afrodite_fds_enviado'][0])}) segue o fator da skill ({dec(FPS['Recanto'])}) até a medição de 14/12. A receita usa o fator de realização (seção 2). Esses fatores não fecham entre si: ver seção 9.\n")
L.append(f"**Âncora.** Mediana pública das suítes comparáveis na Booking (menor quarto com café × 1,252, 2 adultos, sem login, nota 9+, até 3 km do Capivari), medida em 08/12 em 8 datas de 2027 e estendida aos meses pela sazonalidade do PriceLabs. Réveillon pela medição: R$ {n_(pr['p50_reveillon']['2_noites'])} em 2 noites e R$ {n_(pr['p50_reveillon']['3_noites'])} em 3 (a revisão a D-95 refaz quando o mercado abrir tarifa). 2028 = 2027 × 1,05.\n")
L.append("| Pousada | Ano | Dom-qui (alvo / teto) | Sex-sáb | Feriado e evento | Pacote |")
L.append("|---|---|---|---|---|---|")
for p in ("Recanto", "Villa"):
    for ano in ("2027", "2028"):
        pc = pr["pct"][p][ano]
        L.append(f"| {p} | {ano} | p{pc['sem'][0]} / p{pc['sem'][1]} | p{pc['fds'][0]} / p{pc['fds'][1]} | p{pc['fer'][0]} / p{pc['fer'][1]} | p{pc['pac'][0]} / p{pc['pac'][1]} |")
L.append("\nNatal: alvo 10 pontos abaixo (o mercado fechou o Natal de 2025 em 53-62%). Villa um degrau abaixo do Recanto (3 estrelas, nota 8,3; o Recanto tem hidro em todas as suítes).\n")
L.append("**Atenção: estes percentis são uma proposta (D-14).** De 01/03/2027 em diante, sem o seu ok, vale a sua régua de 04/11 (regras.md 4e): feriados, Natal, Réveillon e fim de semana de inverno na F5 (p90) com descida gradual; dia de semana na F2 (p50); fins de semana de dezembro na F3 (p65). Até 28/02/2027 vale o plano de 09/11 (feriados abrem na mediana e sobem até o p75). Comparação e efeito na meta: seção 5 e D-14.\n")
L.append("**Mediana pública das suítes comparáveis usada como âncora (R$ por noite, sem login):**\n")
L.append("| Mês | Dom-qui | Sex-sáb | Sex-sáb de pico |")
L.append("|---|---|---|---|")
meses_fx = sorted({f["mes"] for f in FX})
for m_ in meses_fx:
    g = {t: next((f.get("p50_publico") for f in FX if f["mes"] == m_ and f["tipo"] == t and f["quarto"] == "Q7"), None) for t in ("sem", "fds", "fds_pico")}
    L.append(f"| {mlabel(m_)} | {brl(g['sem']) if g['sem'] else '—'} | {brl(g['fds']) if g['fds'] else '—'} | {brl(g['fds_pico']) if g['fds_pico'] else '—'} |")
L.append("")

def nome_curto(ev):
    if "(véspera" in ev: return "véspera do " + ev.split(" (")[0]
    e = ev.split(" (")[0].split(" – ")[0]
    return e.replace("Revolução Constitucionalista, ", "").replace("Nossa Senhora Aparecida / Dia das Crianças", "12 de Outubro").replace("Independência, ", "").replace("XXII Congresso Brasileiro do Quadril", "CBQ")
def cel(f):
    if f.get("pela_ordem"): return f"pela ordem ({nome_curto(f['evento_referencia'])})"
    s = f"{n_(f['piso'])} / {n_(f['alvo'])} / {n_(f['teto'])}" + ("*" if f["presa_no_piso"] else "")
    if f["tipo"] in ("fer", "pac"): s += f" ({nome_curto(f['evento_referencia'])})"
    if f.get("protegido_ordem_0812") == "parcial": s += " † parcial"
    elif f.get("protegido_ordem_0812"): s += " †"
    return s
def tabela_faixas(quarto, titulo):
    L.append(f"### {titulo}\n")
    L.append("| Mês | Dom-qui piso / alvo / teto | Sex-sáb | Pico de sex-sáb | Feriado/evento | Pacote |")
    L.append("|---|---|---|---|---|---|")
    for m in meses_fx:
        fs = [f for f in FX if f["mes"] == m and f["quarto"] == quarto]
        sem = next((cel(f) for f in fs if f["tipo"] == "sem"), "—"); fds = next((cel(f) for f in fs if f["tipo"] == "fds"), "—")
        pico = next((cel(f) for f in fs if f["tipo"] == "fds_pico"), "—")
        fer = [cel(f) for f in fs if f["tipo"] == "fer"]; pac = [cel(f) for f in fs if f["tipo"] == "pac"]
        n = max(1, len(fer), len(pac))
        for i in range(n):
            if i == 0:
                L.append(f"| {mlabel(m)} | {sem} | {fds} | {pico} | {fer[i] if i < len(fer) else '—'} | {pac[i] if i < len(pac) else '—'} |")
            else:
                L.append(f"| {mlabel(m)} (cont.) | | | | {fer[i] if i < len(fer) else '—'} | {pac[i] if i < len(pac) else '—'} |")
    L.append("")
L.append("`†` = noites protegidas pela ordem de 08/12 (dono-2026-12-08-nova-base): feriados de quartos.json (do início ao fim) e todo julho de 2027 ficam no valor em reais de antes, até 31/12/2027. `† parcial` = só parte das noites do grupo. Ex.: Natal 2027: 24 e 25/12 estão em quartos.json e ficam protegidas; 23/12 entra só pela proposta da D-4. Réveillon 2027/28: 30 e 31/12 protegidas; 01/01/2028 fica fora (a ordem vai até 31/12/2027). Nessas noites a faixa do plano só entra com decisão sua ou depois da revisão trimestral.\n")
tabela_faixas("Q7", "Recanto: Suíte Moinhos (Queen 7), a referência do Recanto")
tabela_faixas("VK7", "Villa: King Spa 7, a referência da Villa")
L.append("### Os outros quartos\n")
L.append("| Quarto | Regra | Exemplo out/27 sex-sáb (piso / alvo / teto) |")
L.append("|---|---|---|")
def ex(q, m="2027-10", t="fds"):
    f = next(f for f in FX if f["mes"] == m and f["tipo"] == t and f["quarto"] == q)
    return f"{n_(f['piso'])} / {n_(f['alvo'])} / {n_(f['teto'])}"
L.append(f"| Panorâmica II (Queen 2) | Moinhos × 1,03; sempre entre a Moinhos e a Panorâmica I | {ex('Q2')} |")
L.append(f"| Panorâmica I (Double) | Moinhos × 1,06 | {ex('Double')} |")
L.append(f"| Afrodite | dom-qui: Panorâmica I × 1,20, arredondado para cima (nunca abaixo de 20%). Sex-sáb: × 1,15 só até 28/02/2027 (decisão 7); de 01/03/2027 em diante, regra de 27/10: piso de R$ {n_(pf['afrodite_fds_enviado'][0])} enviados (R$ 1.600 na vitrine) em todos os meses, porque o motor só grava até 60 dias à frente, sempre dentro dos 95 dias da regra; teto = maior entre R$ {n_(pf['afrodite_fds_enviado'][1])} (R$ 1.800) e 1,05 × o teto da Panorâmica I (a regra dos 5% vence a faixa; ex.: mar/27 {ex('Afrodite', '2027-03')}). Feriado e pacote: × 1,15. Mínimo R$ 1.500 | {ex('Afrodite')} |")
L.append(f"| King Spa 2 | igual à King Spa 7 | {ex('VK2')} |")
L.append(f"| Balcony | Regra G: piso = maior entre R$ 690 e 85,5% da King Spa livre mais barata (R$ {n_(plano_json['pisos_enviados']['Balcony']['dom_qui'])} dom-qui; R$ 855 sex-sáb até fev/27; R$ {n_(plano_json['pisos_enviados']['Balcony']['sex_sab_mar27_em_diante'])} sex-sáb de mar/27 em diante); alvo ~88%; teto 90%, arredondado para baixo. No feriado e no pacote: piso de vitrine (R$ {n_(pf['feriado_800']['Balcony'])} ou {n_(pf['feriado_1000']['Balcony'])}; a Regra G só baixa a Balcony, nunca sobe) e alvo e teto a 90% da King Spa livre mais barata. Hoje os feriados estão fixos a 90% pela ordem de 08/12 (preço protegido, até 28/12/2027); depois, D-13. Exceção: regra dos 80% (8 ou 9 das 9 suítes com banheira vendidas: mercado do quarto sem banheira, nunca acima da Regra G nem abaixo de R$ 630 ou do piso de feriado) | {ex('Balcony')} |\n")
L.append("Todos os 7 quartos, mês a mês, tipo a tipo e evento a evento, estão em `plano_24_meses.json` → `faixas`.\n")
def presos(q, t):
    return ", ".join(sorted({mlabel(f["mes"]) for f in FX if f["quarto"] == q and f["tipo"] == t and f.get("presa_no_piso") and f["mes"] >= "2027-01"}, key=lambda s: (s[4:], list(MESES_PT.values()).index(s[:3])))) or "nenhum mês"
L.append("**Leituras importantes:**")
L.append("- **Dez/26 a fev/27:** valem o plano de 09/11 (sex-sáb no padrão de R$ 1.000 e régua comparável), as ordens de 07 e 08/12 e as do Natal e do Réveillon. As faixas desses meses são só referência; a skill não muda nada que tenha ordem do dono.")
L.append("- **Feriados de 2027 e julho de 2027:** protegidos pela ordem de 08/12 (`†`). Valor em reais de antes; a faixa do plano entra só com decisão sua ou na revisão trimestral.")
L.append(f"- **Moinhos presa no piso** (o mercado pediria menos que o seu piso): dom-qui em {presos('Q7','sem')}; sex-sáb em {presos('Q7','fds')}.")
L.append(f"- **King Spa presa no piso** dom-qui em {presos('VK7','sem')}; nos feriados em {presos('VK7','fer')}.")
L.append(f"- **Villa nos feriados:** o piso de R$ 1.000 no bolso (R$ {n_(pf['feriado_1000']['VK7'])} enviados pelo fator_real {dec(FRS['Villa'])}, ~R$ {n_(pf['feriado_1000']['VK7']*FP['Villa'])} públicos) deixa a Villa mais cara que o Recanto nos feriadões. Reavaliar depois de medir o fator_real com o Genius 1 (seção 5).")
L.append("- **Picos sobem bastante:** no Carnaval, no Corpus Christi, nos fins de semana de julho e no Réveillon, o Recanto está hoje no p0-p15 dos hotéis com hidro (p19-p43 do conjunto nota 9+) e vai para o p50-p60 das suítes comparáveis.\n")

L.append("### Feriados, eventos e pacotes (piso / alvo / teto)\n")
L.append("| Evento | Noites | Estadia mín. | Mediana pública do mercado | Moinhos | Panorâmica I (alvo) | Afrodite (alvo) | King Spa 7 | Balcony (alvo) |")
L.append("|---|---|---|---|---|---|---|---|---|")
est_fer = {f["nome"]: f.get("estadia_minima") for f in fer_v2}
EST_PAC = {"Natal 2026": "2 (máx. 3 em 23-24/12)", "Réveillon 2026/27": "29/12: 1; 30-31/12: 2; 01-02/01: 3 até o portão, depois 2",
           "Natal 2027": "23/12: 3; 24 e 25/12: 2; máx. 4; saída 24/12 fechada; sáb 25/12 fechado", "Réveillon 2027/28": "30/12: 3; máx. 4; 31/12 e sáb 01/01 sem entrada; saídas de 30/12 a 01/01 fechadas",
           "Natal 2028": "22/12: 3; 24 e 25/12: 2; máx. 4; sáb 23/12 fechado; saída 24/12 fechada", "Réveillon 2028/29": "29/12: 3; máx. 4; sáb 30/12 fechado; dom 31/12 sem entrada e sem saída"}
def est_evento(e):
    nome = e["evento"]
    if nome.startswith("Réveillon 2027/28 (véspera"): return "só 29→02 (saídas de 30/12 a 01/01 fechadas)"
    for k, v in EST_PAC.items():
        if nome.startswith(k): return v
    if nome.startswith("Réveillon 2027/28 (véspera"): return "só 29→02"
    if nome in est_fer: return str(est_fer[nome])
    d = dt.date.fromisoformat(e["inicio"])
    for p in cal["periodos"]:
        if p["inicio"] <= e["inicio"] <= p["fim"] and cobre(p["dias"], d): return str(p["estadia_minima"])
    return "2"
for e in mod["eventos"]:
    nome_c = e["evento"] if len(e["evento"]) <= 70 else e["evento"][:68].rstrip() + "…"
    noites = per(e["inicio"], e["fim"])
    marca = " † parcial" if e.get("protegido_ordem_0812") == "parcial" else (" †" if e.get("protegido_ordem_0812") else "")
    if e.get("pela_ordem"):
        L.append(f"| {nome_c} | {noites} | {est_evento(e)} | — | pela ordem (abaixo) | — | — | pela ordem | — |")
        continue
    f = e["faixas"]
    def fq(q): return f"{n_(f[q]['piso'])} / {n_(f[q]['alvo'])} / {n_(f[q]['teto'])}{'*' if f[q]['presa_no_piso'] else ''}"
    L.append(f"| {nome_c}{marca} | {noites} | {est_evento(e)} | {brl(e['p50_publico'])} | {fq('Q7')} | {n_(f['Double']['alvo'])} | {n_(f['Afrodite']['alvo'])} | {fq('VK7')} | {n_(f['Balcony']['alvo'])} |")
L.append("")
for e in mod["eventos"]:
    if e.get("pela_ordem"):
        L.append(f"- **{e['evento']}:** {e['descricao_ordem']}")
L.append("")

# ---- 4. estadias
L.append("## 4. Estadia mínima, restrições, pacotes e datas de 2028\n")
L.append("**Regra geral (dono, 04/11 e 02/11), nos 7 quartos, nos dois anos:** estadia pelo dia de chegada: domingo, terça ou quinta = 1 noite; segunda, quarta ou sexta = 2; sábado = 2 e **fechado para entrada e saída**. Noite órfã (a seguinte esgotada no quarto) = 1, também em feriado, nunca em pacote. Última hora não libera estadia. Temporada acima do dia: pico de julho de 2027 com 2 todos os dias (11-25/07, ordem de 01/11) e CBQ (15-18/09/2027) com 2. Julho de 2028: 2 todos os dias só nos 15 dias de férias confirmados (D-10).\n")
L.append("| Feriado / período | Noites | Estadia | Piso no bolso | Observação |")
L.append("|---|---|---|---|---|")
OBS = {"Tiradentes 2027": "quarta isolada; já com estadia 1 pelo calendário; proposta D-5 (noite comum)",
       "Proclamação da República 2028": "quarta isolada; estadia 2 até você decidir (D-5)",
       "Independência, 7 de Setembro 2027": "Beds24 com 3 noites contra 2 na regra (D-11)",
       "Nossa Senhora Aparecida / Dia das Crianças 2027": "Beds24 com 3 noites contra 2 na regra (D-11)",
       "Finados 2027": "3 noites (dono); Beds24 já com 3",
       "Corpus Christi 2028": "quinta 15/6; abrir no alvo em 15/03/2028",
       "Aniversário de São Paulo 2027": "ordem vigente dono-2026-11-02-aniv-sp-gatilho: em 01/01/2027, com menos de 20% vendido em 22-24/01 na pousada, o domingo 24/01 sai do feriado (piso de domingo comum e estadia 1)"}
for f in fer_v2:
    n = f["nome"]; obs = f.get("nota_v2", "")
    for k, v in OBS.items():
        if n.startswith(k): obs = v
    if f["inicio"] <= "2027-12-31" and any(x["inicio"] <= f["inicio"] <= x["fim"] for x in qj["feriados"]) and not obs.startswith("Proposta"):
        obs = (obs.rstrip(".") + "; " if obs else "") + "protegido pela ordem de 08/12"
    L.append(f"| {n} | {per(f['inicio'], f['fim'])} | {f.get('estadia_minima')} | {brl(f.get('piso_real') or 800)} | {obs} |")
L.append("")
L.append("**Pacotes**\n")
L.append("| Pacote | Situação | Estadias | Preço / por quê |")
L.append("|---|---|---|---|")
for pk in pacotes:
    L.append(f"| {pk['pacote']} | {pk['situacao']}{' (' + ', '.join(pk['ordens']) + ')' if pk.get('ordens') else ''} | {pk['estadias']} | {pk.get('preco') or pk.get('por_que')} |")
L.append("")
L.append(f"**Datas de 2028 a cadastrar, depois do seu ok** (`plano_24_meses.json`: `feriados_2028` no formato de `quartos.json` → `feriados`; `periodos_2028` no formato de `sazonalidade.json` → `periodos`).\n")
L.append("- **Substituições, não acréscimos:** em `quartos.json`, o 'Natal' de 24-25/12/2027 sai e entra o Natal 2027 de 23-25/12; o 'Réveillon' de 29-31/12/2027 sai e entram a véspera 29/12 e o Réveillon 30/12-01/01. Em `sazonalidade.json`, o Pré-Natal 2027 termina em 22/12, o Natal 2027 passa a 23-25/12 e o 'Réveillon 2027/2028' de 29-31/12 vira 29/12 + 30/12-01/01 (lista em `substituicoes_sazonalidade_dez_2027`).")
L.append(f"- **Validação nos arquivos reais:** juntando `sazonalidade.json` de hoje com as substituições e os períodos de 2028, cada noite de 01/12/2027 a 31/12/2028 fica coberta por exatamente 1 período do seu tipo: {'ok' if not VAL_P['falhas'] else 'FALHA em ' + str(len(VAL_P['falhas'])) + ' noites'}. Juntando `quartos.json` com os feriados de 2028: nenhuma noite em dois feriados: {'ok' if not VAL_F['falhas'] else 'FALHA em ' + str(len(VAL_F['falhas'])) + ' noites'}.\n")
L.append("| Data | O que é | Nível | Estadia |")
L.append("|---|---|---|---|")
for x in cal["datas_chave_2028"]:
    est = x["estadia_minima"]; dias = x["dias_semana"]
    if x["nome"] == "Carnaval":
        dias = "sex 25/2 a ter 29/2 (Cinzas 1/3; a terça fica no feriado)"; est = "3"
    if x["nome"].startswith("Proclama"): est = "2 (até você decidir)"
    if x["nome"].startswith("Natal"): dias = "sex 22 a seg 25/12 (sáb 23 fechado)"; est = "22/12: 3; 24 e 25/12: 2"
    if x["nome"].startswith("Réveillon 2027"): est = "3 (30→02; 29→02 e 30→03; sáb 1/1 fechado)"
    if "Pico de julho" in x["nome"] or "Festival" in x["nome"]:
        est = "2 todos os dias só nos 15 dias de férias confirmados (provável 9-23/7); até lá, pelo dia de chegada"
        if "Pico de julho" in x["nome"]: dias = "dom 9 a dom 23/7 (15 dias, a confirmar)"
    L.append(f"| {dias} | {x['nome']} | {x['nivel']} | {est} |")
L.append("")
L.append("**Calendário de 2027 a atualizar em `sazonalidade.json`** (32 trechos mudam pelo mercado realizado; lista completa no JSON → `mudancas_calendario_2027`):")
L.append("- Sobem: dom-qui da 1ª quinzena de janeiro (baixa → média), Carnaval de sábado a segunda (alta → muito alta), sextas e sábados de 05 a 13/03 (baixa → média), sexta e sábado da 2ª quinzena de maio (média → alta), 7 de Setembro sábado e domingo (alta → muito alta), Mantiqueira Classic e Encontro da AASP em agosto (baixa → média), dom-qui do fim de novembro e da 1ª quinzena de dezembro (muito baixa → baixa).")
L.append("- Descem: as sextas de entrada dos feriadões (alta → média), a terça do Carnaval (só o nível; ela segue no feriado, com estadia 3), a noite de Tiradentes, dom-qui da 1ª quinzena de junho (média → baixa), a véspera do Corpus Christi, a sexta dos Namorados, a véspera do 9 de Julho, outubro inteiro de domingo a quinta e a Oktoberfest (alta → média; nunca passou de 52%), e o 29/12/2027.")
L.append("\n2028 tem 6 feriados nacionais às quintas ou sextas (Tiradentes, Corpus Christi, 7/9, 12/10, Finados e a sexta da Paixão): é um ano forte de feriadões. Eleições municipais esvaziam 29-30/09 e 27-28/10.\n")

# ---- 5. PriceLabs
L.append("## 5. PriceLabs: o que manter e o que mudar\n")
L.append("Você refez a configuração hoje e pediu para olhar tudo. Abaixo, **o que já foi feito** e **recomendações para você aprovar**. A skill não grava nenhuma mudança de personalização, base ou mínimo do anúncio sem o seu ok.\n")
L.append("| Prioridade | Item | Hoje | Proposta | Quem decide |")
L.append("|---|---|---|---|---|")
for r in rec_pricelabs:
    L.append(f"| {r['prioridade']} | {r['item']} | {r['hoje']} | {r['proposta']} | {r['quem']} |")
L.append("")

# ---- 6. canais
L.append("## 6. Canais e marketing (growth)\n")
L.append("| Tema | Meta | Ações | Por quê |")
L.append("|---|---|---|---|")
for r in rec_canais:
    L.append(f"| {r['tema']} | {r['meta']} | {r['acoes']} | {r['por_que']} |")
L.append("")
L.append("**Calendário de campanhas pela antecedência** (pré-venda para a base de hóspedes, depois campanha pública; preço no alvo a partir do marco):\n")
L.append("| Evento | Noites | Pré-venda para a base | Campanha pública | Preço no alvo |")
L.append("|---|---|---|---|---|")
for c in campanhas:
    L.append(f"| {c[0]} | {c[1]} | {c[2]} | {c[3]} | {c[4]} |")
L.append("")

# ---- 7. gatilhos
L.append("## 7. Acompanhamento: gatilhos de pace e revisões\n")
L.append("| Gatilho | Verde | Amarelo | Vermelho | O que acontece |")
L.append("|---|---|---|---|---|")
L.append("| Janelas rolantes (já na skill): 7 / 15 / 30 / 45 / 60 dias | na meta: 70 / 50 / 35 / 25 / 15% | até 20 pontos abaixo | 20 pontos ou mais abaixo | o motor desce um passo na noite atrás e sobe na noite à frente |")
L.append("| Índice contra o mercado por mês futuro (nossa ocupação vendida ÷ a do mercado na mesma data; ler com a nossa antecedência) | 1,30 ou mais | 1,00 a 1,29 | abaixo de 1,00 | vermelho em 2 rotinas: um passo para baixo até o percentil-alvo −5 (nunca abaixo do piso) e campanha direta do mês. Hoje: jan/27 Recanto 0,69 e Villa 0,87 |")
L.append("| Feriados e picos (Réveillon, Corpus, julho): % vendido | D90 10%, D60 25%, D30 45%, D14 65%, D7 80% | até 15 pontos abaixo | mais de 15 pontos abaixo | acima: +5% a +7% por passo até o teto; abaixo: −5% por passo até o piso |")
L.append("| Feriadões | D60 12%, D30 30%, D14 50%, D7 68%, D3 82% | idem | idem | abaixo de 50% a 7 dias: sugerir a você liberar 1 noite (abaixo da estadia pelo dia de chegada só com a sua ordem) |")
L.append("| Natal e feriados fracos | D30 15%, D14 30%, D7 45%, D3 60% | idem | idem | idem |")
L.append("| Faturamento do mês contra a meta do plano | dia 1: 40%; dia 15: 65%; 7 dias antes do fim: 80% | até 10 pontos abaixo | mais de 10 pontos abaixo | modo volume na pousada (regras.md 4c), revisão de pisos de feriado e da Balcony; acima com a trava de lotação ok: modo preço |\n")
L.append("**Revisão mensal** (primeira segunda): fechar o mês contra base, meta e folga; recalibrar índice de ocupação, elasticidade e fator de realização; varredura da Booking dos 60-90 dias seguintes; atualizar este plano.\n")
L.append("**Rotina completa de 01/01/2027:** gatilho do Aniversário de SP (ordem dono-2026-11-02-aniv-sp-gatilho): com menos de 20% vendido em 22-24/01 na pousada, o domingo 24/01 sai do feriado (piso de domingo comum e estadia 1).\n")
L.append("**Revisão de segunda (14/12):** medir o fator público e o Genius 1 da Villa no mesmo quarto e data; medir o fator_real com o Genius 1; confirmar o fator público de 0,62 do Recanto.\n")
L.append("**Revisão trimestral** (primeira segunda de janeiro, abril, julho e outubro): resultado do trimestre por pousada e tipo de noite; fatores; varredura da Booking dos 2 trimestres seguintes; calendário; percentis-alvo (+5 pontos onde ocupação e diária bateram 2 meses seguidos, −5 onde a base não bateu, nunca abaixo do piso); metas do trimestre seguinte; decisões do dono.\n")
L.append("| Trimestre | Foco |")
L.append("|---|---|")
for t in revisao["trimestral"]["calendario"]:
    L.append(f"| {t['trimestre']} | {t['foco']} |")
L.append("")

# ---- 8. decisões
L.append("## 8. O que só você decide\n")
L.append("| # | Tema | Fato | Proposta |")
L.append("|---|---|---|---|")
for d_ in decisoes_dono:
    L.append(f"| {d_['id']} | {d_['tema']} | {d_['fato']} | {d_['proposta']} |")
L.append("")

# ---- 9. riscos
L.append("## 9. Riscos e lacunas\n")
for r in riscos:
    L.append(f"- {r}")
L.append("")
L.append("## 10. O que mudou\n")
L.append("**Da versão 2 para a 3** (duas revisões independentes de 08/12):\n")
for r in mudancas_v3:
    L.append(f"- {r}")
L.append("\n**Da versão 1 para a 2:**\n")
for r in mudancas_v2:
    L.append(f"- {r}")
L.append("")
open(f"{OUT}/plano_24_meses.md", "w").write("\n".join(L) + "\n")
print("ok", len(L), "linhas", "valida periodos", len(VAL_P["falhas"]), "feriados", len(VAL_F["falhas"]))
print({k: (v["base"], v["meta"], v["folga"], v["minimo_dono"]) for k, v in anual.items()})
