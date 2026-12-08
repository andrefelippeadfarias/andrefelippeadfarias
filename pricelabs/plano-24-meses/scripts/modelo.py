"""Modelo do plano de 24 meses, versão 3 (somente leitura dos arquivos; grava só na pasta de saída).

Uso: python3 -I modelo.py <pasta_pesquisa> <pasta_skill> <pasta_saida> <pasta_raw>
Gera <pasta_saida>/modelo_saida.json com noites tipadas, faixas, eventos e metas.

Mudanças da v2 (revisões de conformidade e de números de 08/12/2026):
- base de ocupação do mercado dom-qui e sex-sáb SEM as noites de feriado, véspera e evento (a mesma base do índice);
- elasticidade da ocupação ao preço fora do piso e limite do índice de RevPAR;
- cada noite de feriado/pacote pelo alvo do próprio evento;
- ocupação de feriado/evento = maior entre o nível do calendário e a do fds do mesmo mês;
- dez/26 e jan/27 ancorados na projeção multiplicativa + efeito explícito das ações, com teto;
- Balcony pela Regra G, Afrodite pela decisão 7 só até 28/02/2027, Carnaval com a terça,
  Natal e Réveillon de 2026 só pelas ordens, Natal/Réveillon 2027-28 com uma proposta por ano.

Mudanças da v3 (duas revisões independentes do plano v2, 08/12/2026):
- Afrodite sex-sáb de 01/03/2027 em diante: piso R$ 2.540 em todos os meses; teto = maior entre R$ 2.857 e 1,05 × teto da Panorâmica I;
- Balcony no feriado: piso de vitrine e teto/alvo a 90% da King Spa (só baixa pela Regra G);
- proteção da ordem de 08/12 marcada noite a noite (True / "parcial" / False);
- limite do índice de RevPAR = melhor mês de set-nov × efeito do Genius 1 pela mesma elasticidade (1,125^0,25 ≈ 1,03);
- jan/27 projetado com a diária da carteira sem 01-02/01;
- peso de cada quarto medido em set-nov por tipo de noite, sem convergência, e ocupações por quarto normalizadas;
- julho: o "fds do mês" é o sex-sáb de pico; fator de realização de 2028 igual ao de 2027 (venda direta só na folga);
- evento que não é feriado com piso do tipo do dia; sensibilidades de mercado (2027 e 2028) e da régua do dono.
"""
import json, sys, math, datetime as dt
from collections import defaultdict

PESQ, SKILL, OUT, RAW = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
cal = json.load(open(f"{PESQ}/calendario_2027_2028.json"))
merc = json.load(open(f"{PESQ}/mercado.json"))
desemp = json.load(open(f"{PESQ}/desempenho.json"))
quartos = json.load(open(f"{SKILL}/dados/quartos.json"))

DIAS = ['seg', 'ter', 'qua', 'qui', 'sex', 'sab', 'dom']
HOJE = dt.date(2026, 12, 8)
INI, FIM = dt.date(2026, 12, 8), dt.date(2028, 12, 31)
def D(s): return dt.date.fromisoformat(s)
def ceil10(x): return int(math.ceil(x / 10 - 1e-9) * 10)
def floor10(x): return int(math.floor(x / 10 + 1e-9) * 10)
def round10(x): return int(round(x / 10) * 10)

# ---------------------------------------------------------------- premissas
# fator público (preço sem login ÷ enviado): Recanto pela medição de hoje (lp_*.json de 08/12: 0,607-0,624, quase sempre 0,624);
# Villa 0,64 (medições de 23/11 e 08/12) — incoerente com a vitrine de fds 0,647 de quartos.json: item de medição da revisão de segunda.
FATOR_PUBLICO = {"Recanto": 0.62, "Villa": 0.64}
FATOR_PUBLICO_SKILL = {k: quartos["parametros"]["fator_publico"][k] for k in ("Recanto", "Villa")}   # 0,63/0,65 (quartos.json)
# fator de realização (receita registrada ÷ enviado), medido na carteira de dez/26-jan/27 (Recanto 0,53-0,58); usado na ponta de baixo
# v3: 2028 igual a 2027 — a venda direta maior fica só na folga (antes contava duas vezes: na meta de 2028 e na alavanca)
F_REAL = {2027: {"Recanto": 0.52, "Villa": 0.50}, 2028: {"Recanto": 0.52, "Villa": 0.50}}
CRESC_PRECO_2028 = 1.05
# Premissa (escrita na seção 2): mercado com a ocupação de 2026 e diária +5% ao ano = RevPAR do mercado +5% ao ano.
# Motivo: diária do mercado +9-11% em 12 meses e categoria R (quartos) +20-42%; o S12 inteiro teve RevPAR −2,8%/−3,8%
# (oferta +60-70%): sensibilidade na seção 9 com RevPAR estável e com −3% ao ano.
G_MERCADO = {2026: 1.0, 2027: 1.05, 2028: 1.05 * 1.05}   # preço do mercado contra 2026 (mesma inflação das âncoras)
G_CUR = dict(G_MERCADO)   # trocado só nas sensibilidades
UNID = {"Recanto": 16, "Villa": 15}

FORMA = {
    "sem": {25: 0.75, 50: 1.0, 75: 1.50, 90: 2.00},
    "fds": {25: 0.78, 50: 1.0, 75: 1.42, 90: 1.80},
    "fer": {25: 0.77, 50: 1.0, 75: 1.30, 90: 1.70},
    "pac": {25: 0.75, 50: 1.0, 75: 1.40, 90: 1.75},
}
def pct(tipo, p50, p):
    f = FORMA[tipo]; ks = sorted(f)
    if p <= ks[0]: return p50 * f[ks[0]]
    for a, b in zip(ks, ks[1:]):
        if a <= p <= b:
            return p50 * (f[a] + (f[b] - f[a]) * (p - a) / (b - a))
    return p50 * f[ks[-1]]

P50_SEM_BASE, P50_FDS_BASE = 650, 977
MSEM = {1: .97, 2: .98, 3: .93, 4: 1.00, 5: 1.06, 6: 1.28, 7: 1.46, 8: 1.08, 9: 1.08, 10: 1.10, 11: 1.07, 12: 1.07}
MFDS = {1: 1.09, 2: .99, 3: 1.00, 4: 1.06, 5: 1.13, 6: 1.39, 7: 1.48, 8: 1.12, 9: 1.10, 10: 1.09, 11: 1.08, 12: 1.08}
PICO_FDS = 1.15
# mediana pública do Réveillon medida na Booking (concorrentes.json: hidro × 1,252): R$ 1.919 em 2 noites e ~R$ 2.010 em 3 noites
P50_REVEILLON = {"2_noites": 1919, "3_noites": 2010}
P50_NATAL = 1482

PCT = {
    "Recanto": {2027: {"sem": (45, 75), "fds": (50, 90), "fer": (55, 90), "pac": (55, 90)},
                2028: {"sem": (45, 75), "fds": (50, 90), "fer": (60, 90), "pac": (60, 90)}},
    "Villa":   {2027: {"sem": (35, 65), "fds": (40, 75), "fer": (45, 75), "pac": (45, 75)},
                2028: {"sem": (35, 65), "fds": (40, 75), "fer": (50, 75), "pac": (50, 75)}},
}

def ancora_evento(nome, mes):
    n = nome.lower()
    tabela = [
        ("carnaval", 1394), ("corpus", 1759), ("namorados", 1600), ("9 de julho", 1750), ("festival", 1700),
        ("encerramento", 1600), ("independ", 1450), ("7 de setembro", 1450), ("aparecida", 1465), ("12 de outubro", 1465),
        ("finados", 1400), ("proclama", 1300), ("consci", 1350), ("tiradentes", 1250), ("1º de maio", 1400),
        ("dia do trabalho", 1400), ("páscoa", 1320), ("semana santa", 1320), ("aniversário de são paulo", 1150),
        ("cbq", 1250), ("quadril", 1250), ("l'étape", 1150), ("réveillon", 1500), ("reveillon", 1500), ("natal", P50_NATAL),
    ]
    for k, v in tabela:
        if k in n:
            if k == "tiradentes" and "isolado" in n: return 1000
            if k == "proclama" and "isolado" in n: return 1000
            return v
    return P50_FDS_BASE * MFDS[mes]

# ---------------------------------------------------------------- calendário (com as correções da v2)
periodos = cal["periodos"]
def periodo_da_noite(d):
    s = d.isoformat(); wd = DIAS[d.weekday()]
    for p in periodos:
        if p["inicio"] <= s <= p["fim"]:
            dd = p["dias"]
            if dd == "todos" or (dd == "dom-qui" and wd in ("dom", "seg", "ter", "qua", "qui")) or (dd == "sex-sab" and wd in ("sex", "sab")):
                return p
    return None

feriados = []
for f in cal["feriados"]:
    g = dict(f)
    n = g["nome"]
    if n == "Carnaval 2027":
        g["fim"] = "2027-02-09"; g["nota_v2"] = "Terça 09/02 fica no feriado, como em quartos.json (05-09/02) e sazonalidade.json; tirar só com o dono."
    elif n == "Carnaval 2028":
        g["fim"] = "2028-02-29"; g["nota_v2"] = "Terça 29/02 no feriado, como no Carnaval 2027; tirar só com o dono."
    elif n == "Natal 2027":
        g["inicio"] = "2027-12-23"; g["estadia_minima"] = 2
        g["nota_v2"] = ("Proposta (seção 8, D-4): estadias 23→26, 24→26, 24→27 e 23→27; chegada 23/12 com mínimo 3, 24 e 25/12 com mínimo 2; "
                        "saída de sexta 24/12 fechada (como em 2026: senão 21→24 vende a noite de 23/12); sábado 25/12 fechado para entrada e saída (Regra H); "
                        "máxima 4. Estadias que ainda vendem e pedem o seu ok uma a uma: 22→26 e 24→28. Substitui o 'Natal' de 24-25/12/2027 de quartos.json; "
                        "24-25/12 estão protegidas pela ordem de 08/12 e 23/12 entra só pela proposta.")
        g["regra_h_por_data"] = {"override_por_data": {"2027-12-24": "noCheckOut", "2027-12-25": "noCheckInOrCheckOut"},
                                 "estadia_minima_por_data": {"2027-12-23": 3, "2027-12-24": 2, "2027-12-25": 2},
                                 "estadia_maxima_por_data": {"2027-12-23": 4, "2027-12-24": 4, "2027-12-25": 4},
                                 "colaterais_para_ok_do_dono": ["22→26", "24→28"],
                                 "barradas": {"21→24 e 22→24": "saída 24/12 fechada", "23→24 e 23→25": "mínimo 3 em 23/12 e sábado fechado",
                                              "22→27, 21→26 e 23→28": "máxima 4 (stayThrough)"}}
    elif n.startswith("Réveillon 2027/28 (véspera"):
        g["nota_v2"] = "Proposta (seção 8): entrada em 29/12 só para 29→02 (saídas de 30/12, 31/12 e 01/01 fechadas). Substitui, com a linha seguinte, o 'Réveillon' de 29-31/12/2027 de quartos.json. 29/12 está protegida pela ordem de 08/12."
        g["regra_h_por_data"] = {"estadia_minima_por_data": {"2027-12-29": 2}, "estadia_maxima_por_data": {"2027-12-29": 4},
                                 "nota": "as saídas de 30/12, 31/12 e 01/01 estão na linha do Réveillon 2027/28"}
    elif n == "Réveillon 2027/28":
        g["nota_v2"] = ("Proposta (seção 8): pacote 30→02 (3 noites), extensões 29→02 e 30→03; 31/12 e sábado 01/01 sem entrada; saída só em 02 ou 03/01; máxima 4. "
                        "30-31/12 protegidas pela ordem de 08/12; 01/01/2028 fica fora dela (a ordem vai até 31/12/2027).")
        g["regra_h_por_data"] = {"override_por_data": {"2027-12-30": "noCheckOut", "2027-12-31": "noCheckInOrCheckOut", "2028-01-01": "noCheckInOrCheckOut"},
                                 "estadia_minima_por_data": {"2027-12-30": 3, "2027-12-31": 3, "2028-01-01": 3},
                                 "estadia_maxima_por_data": {"2027-12-30": 4, "2027-12-31": 4, "2028-01-01": 4, "2028-01-02": 4},
                                 "colaterais_para_ok_do_dono": [],
                                 "barradas": {"29→30, 29→31, 29→01, 27→30": "saídas de 30/12, 31/12 e 01/01 fechadas", "28→02, 29→03": "máxima 4"}}
    elif n == "Natal 2028":
        g["fim"] = "2028-12-25"; g["estadia_minima"] = 2
        g["nota_v2"] = ("Proposta (seção 8, D-4): estadias 22→25, 22→26, 24→26 e 25→27; chegada 22/12 com mínimo 3, 24 e 25/12 com mínimo 2; sábado 23/12 fechado; "
                        "saída de domingo 24/12 fechada (senão 21→24 e 22→24 vendem 22 e 23/12 fora do pacote); máxima 4. A noite de 25/12 entra no pacote, "
                        "com preço e nível de Natal. Estadias que ainda vendem e pedem o seu ok uma a uma: 21→25, 24→27, 24→28, 25→28 e 25→29.")
        g["estadia_minima_por_data"] = {"2028-12-22": 3, "2028-12-24": 2, "2028-12-25": 2}
        g["pacote"] = {"chegadas": ["2028-12-22", "2028-12-24", "2028-12-25"], "saidas": ["2028-12-25", "2028-12-26", "2028-12-27"],
                       "estadias": [["2028-12-22", "2028-12-25"], ["2028-12-22", "2028-12-26"], ["2028-12-24", "2028-12-26"], ["2028-12-25", "2028-12-27"]]}
        g["regra_h_por_data"] = {"override_por_data": {"2028-12-23": "noCheckInOrCheckOut", "2028-12-24": "noCheckOut"},
                                 "estadia_minima_por_data": {"2028-12-22": 3, "2028-12-24": 2, "2028-12-25": 2},
                                 "estadia_maxima_por_data": {"2028-12-22": 4, "2028-12-23": 4, "2028-12-24": 4, "2028-12-25": 4},
                                 "colaterais_para_ok_do_dono": ["21→25", "24→27", "24→28", "25→28", "25→29"],
                                 "barradas": {"21→24 e 22→24": "saída 24/12 fechada", "24→25 e 25→26": "mínimo 2", "22→27, 21→26": "máxima 4"}}
    elif n == "Réveillon 2028/29":
        g["nota_v2"] = ("Proposta (seção 8, D-4): pacote 29→01 (3 noites) e extensão 29→02; chegada 29/12 com mínimo 3; sábado 30/12 fechado; "
                        "domingo 31/12 sem entrada e sem saída (senão 28→31 vende 29 e 30/12 fora do pacote); máxima 4; 01/01/2029 sem entrada quando o horizonte "
                        "passar de 2028. Estadia que ainda vende e pede o seu ok: 28→01.")
        g["regra_h_por_data"] = {"override_por_data": {"2028-12-30": "noCheckInOrCheckOut", "2028-12-31": "noCheckInOrCheckOut"},
                                 "estadia_minima_por_data": {"2028-12-29": 3, "2028-12-30": 3, "2028-12-31": 3},
                                 "estadia_maxima_por_data": {"2028-12-29": 4, "2028-12-30": 4, "2028-12-31": 4},
                                 "colaterais_para_ok_do_dono": ["28→01"],
                                 "barradas": {"28→31, 29→31": "saída 31/12 fechada", "27→01, 28→02": "máxima 4"}}
    elif n.startswith("Proclamação da República 2028"):
        g["estadia_minima"] = 2
        g["nota_v2"] = "Estadia 2 até o dono decidir (D-5). Hoje o calendário pedia 1; reduzir estadia de feriado é só com o dono."
    feriados.append(g)
fer_2026 = [f for f in quartos["feriados"] if f["inicio"] >= "2026-12-01" and f["inicio"] < "2027-01-03"]

PACOTES = {
    "Natal 2026 (ordens de 30/11)": ["2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26"],
    "Réveillon 2026/27 (ordens 250k e 29→01)": ["2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02"],
    "Natal 2027 (proposta 23→26 / 24→26 / 24→27 / 23→27)": ["2027-12-23", "2027-12-24", "2027-12-25"],
    "Réveillon 2027/28 (proposta 30→02, extensões 29→02 e 30→03)": ["2027-12-30", "2027-12-31", "2028-01-01"],
    "Natal 2028 (proposta 22→25 / 22→26 / 24→26 / 25→27)": ["2028-12-22", "2028-12-23", "2028-12-24", "2028-12-25"],
    "Réveillon 2028/29 (proposta 29→01, extensão 29→02)": ["2028-12-29", "2028-12-30", "2028-12-31"],
}
PELA_ORDEM = {"Natal 2026 (ordens de 30/11)", "Réveillon 2026/27 (ordens 250k e 29→01)"}
noite_pacote = {n: k for k, v in PACOTES.items() for n in v}

def feriado_da_noite(s):
    for f in feriados:
        if f["inicio"] <= s <= f["fim"]:
            return f
    return None

# feriados de quartos.json até 31/12/2027 (protegidos pela ordem dono-2026-12-08-nova-base)
FER_QJSON = [(f["inicio"], f["fim"], f["nome"]) for f in quartos["feriados"] if f["fim"] >= "2026-12-08"]
def protegido_0812(s):
    if s > "2027-12-31": return False
    if "2027-07-01" <= s <= "2027-07-31": return True
    return any(a <= s <= b for a, b, _ in FER_QJSON)
def prot_grupo(nn):
    """True = todas as noites do grupo protegidas; 'parcial' = parte delas; False = nenhuma (v3: noite a noite)."""
    v = [x["protegido_ordem_0812"] for x in nn]
    return True if all(v) else ("parcial" if any(v) else False)

noites = []
d = INI
while d <= FIM:
    s = d.isoformat(); wd = DIAS[d.weekday()]
    p = periodo_da_noite(d)
    nivel = p["nivel"] if p else "média"
    # pico de julho 2028 limitado a 15 dias (09-23/07) até o calendário escolar sair
    if "2028-07-24" <= s <= "2028-07-29" and nivel == "muito alta": nivel = "alta"
    if "2028-07-24" <= s <= "2028-07-29" and wd not in ("sex", "sab"): nivel = "média"   # v3: dom-qui depois do pico (D-10)
    # v3: 25/12/2028 entra no pacote de Natal com nível de Natal (proposta D-4); o calendário a deixava 'média'
    if s == "2028-12-25": nivel = "alta"; p = dict(p or {}); p["nome"] = "Natal 2028 – noites sex 22 a seg 25/12 (proposta)"
    f = feriado_da_noite(s)
    if s in noite_pacote:
        tipo, evento = "pac", noite_pacote[s]
    elif f:
        tipo, evento = "fer", f["nome"]
    elif p and p["dias"] == "todos" and nivel in ("alta", "muito alta"):
        tipo, evento = "fer", p["nome"]
    elif wd in ("sex", "sab"):
        tipo, evento = "fds", (p["nome"] if p and nivel == "muito alta" else None)
    else:
        tipo, evento = "sem", None
    if tipo == "fer" and f is None:
        piso_real = None
    elif tipo == "fer":
        piso_real = f.get("piso_real") or 800
    else:
        piso_real = 1000 if tipo == "pac" else None
    noites.append({"data": s, "mes": s[:7], "dia": wd, "tipo": tipo, "nivel": nivel, "evento": evento,
                   "periodo": p["nome"] if p else None, "piso_real": piso_real,
                   "pela_ordem": evento in PELA_ORDEM, "protegido_ordem_0812": protegido_0812(s)})
    d += dt.timedelta(days=1)

# v3: evento que não é feriado (piso_real None) com noites de dom-qui e de sex-sáb vira dois grupos,
# para cada noite levar o piso do próprio tipo do dia (dom-qui R$ 500 / sex-sáb R$ 850 no Genius 1), não o do fds em todas.
_ev_dias = defaultdict(set)
for n in noites:
    if n["tipo"] == "fer" and n["piso_real"] is None:
        _ev_dias[n["evento"]].add(n["dia"] in ("sex", "sab"))
EVENTOS_DIVIDIDOS = sorted(e for e, v in _ev_dias.items() if len(v) == 2)
for n in noites:
    if n["evento"] in EVENTOS_DIVIDIDOS:
        n["evento"] = n["evento"] + (" [sex-sáb]" if n["dia"] in ("sex", "sab") else " [dom-qui]")

# ---------------------------------------------------------------- pisos (os que a skill aplica hoje por quartos.json)
LIM = quartos["limites_seguranca"]; par = quartos["parametros"]
Q = {q["curto"]: q for q in quartos["quartos"]}
POUSADA = {k: v["pousada"] for k, v in Q.items()}
fv_sem = par["fator_vitrine_semana"]; fv_fds = par["fator_vitrine_fds"]
PISO_SEM = {pz: round(LIM["piso_vitrine_semana_suites"] / fv_sem[pz]) for pz in ("Recanto", "Villa")}
PISO_FDS = {pz: round(LIM["piso_vitrine_fds_suites"] / fv_fds[pz]) for pz in ("Recanto", "Villa")}
PADRAO = LIM["padrao_qualidade_diaria"]
AFRO_FDS_PUB = par["afrodite_fds_publico"]                     # [1600, 1800] na vitrine (dono 27/10)
AFRO_FDS_ENV = [round(v / FATOR_PUBLICO_SKILL["Recanto"]) for v in AFRO_FDS_PUB]   # ÷ fator público da skill (0,63)
AFRO_HORIZONTE = (HOJE + dt.timedelta(days=par["afrodite_fds_horizonte_dias"])).isoformat()
REGRA_G = (0.855, 0.90)

def piso_feriado(quarto, piso_real):
    if quarto == "Balcony":
        return round((piso_real or 800) / Q["Balcony"]["fator_vitrine"])   # piso de vitrine: 1.887 / 1.509
    return round(piso_real / Q[quarto]["fator_real"])

def piso_base(quarto, tipo, mes, piso_real, evento_fds):
    q = Q[quarto]; pz = POUSADA[quarto]
    base = max(q["min"], round(LIM["fracao_min_referencia"] * q["min_referencia"]))
    plano_nov_fev = "2026-12" <= mes <= "2027-02"
    if tipo == "sem":
        return max(base, PISO_SEM[pz])
    if tipo == "fds":
        return max(base, PADRAO if plano_nov_fev else PISO_FDS[pz])
    if piso_real is None:
        return max(base, (PADRAO if plano_nov_fev else PISO_FDS[pz]) if evento_fds else PISO_SEM[pz])
    return max(base, PADRAO, piso_feriado(quarto, piso_real))

# ---------------------------------------------------------------- faixas
MULT = {"Q7": 1.00, "Q2": 1.03, "Double": 1.06}
QUARTOS = ["Q7", "Double", "Q2", "Afrodite", "VK7", "VK2", "Balcony"]

def pct_plano(pz, ano_pct, tipo, mes, evento):
    pa, pt = PCT[pz][ano_pct][tipo]
    if evento and "Natal" in evento:
        pa -= 10   # Natal de 2025 fechou em 53-62%: alvo um degrau abaixo
    return pa, pt

def pct_regua_dono(pz, ano_pct, tipo, mes, evento):
    """Régua do dono de 04/11 (regras.md 4e), que volta a valer de 01/03/2027 sem nova ordem: feriados, Natal, Réveillon e
    inverno de fim de semana na F5 (p90); dia de semana na F2 (p50); fins de semana de dezembro na F3 (p65); os outros fins de
    semana não têm faixa na régua (motor pela âncora geral; aqui p50). Topo da escada em p90. Sem a descida gradual."""
    mn = int(mes[5:])
    if tipo == "sem": return 50, 90
    if tipo == "fds":
        if mn == 12: return 65, 90
        if mn in (6, 7): return 90, 90
        return 50, 90
    return 90, 90

PCT_FN = pct_plano

def faixas_noite(tipo, ano_pct, mes, p50_pub, piso_real, evento=None, evento_fds=False, data_ini=None):
    """Faixa dos 7 quartos para um tipo de noite (mês) ou um evento."""
    out = {}
    for pz in ("Recanto", "Villa"):
        fp = FATOR_PUBLICO[pz]
        pa, pt = PCT_FN(pz, ano_pct, tipo, mes, evento)
        ref_a, ref_t = pct(tipo, p50_pub, pa) / fp, pct(tipo, p50_pub, pt) / fp
        qs = ["Q7", "Q2", "Double"] if pz == "Recanto" else ["VK7", "VK2"]
        for qn in qs:
            k = MULT.get(qn, 1.0)
            a, t = ref_a * k, ref_t * k
            pz_piso = piso_base(qn, tipo, mes, piso_real, evento_fds)
            alvo = max(round10(a), pz_piso)
            teto = max(floor10(min(t, Q[qn]["max"])), alvo)
            out[qn] = {"piso": pz_piso, "alvo": alvo, "teto": teto, "alvo_mercado_enviado": int(round(a)),
                       "presa_no_piso": a < pz_piso, "percentil_alvo": pa, "percentil_teto": pt,
                       "alvo_publico": int(round(alvo * fp)), "piso_publico": int(round(pz_piso * fp))}
    # Afrodite: +20% dom-qui; sex-sáb ×1,15 (decisão 7) só até 28/02/2027, depois regra de 27/10; feriado/pacote ×1,15
    db = out["Double"]; afmin = Q["Afrodite"]["min"]
    if tipo == "sem":
        m_a = 1.20; regra = "Panorâmica I × 1,20 (dono 27/10, mínimo 20%)"
    elif tipo in ("fds",) and mes <= "2027-02":
        m_a = 1.15; regra = "Panorâmica I × 1,15 (decisão 7 do plano de 09/11, até 28/02/2027)"
    elif tipo == "fds":
        m_a = 1.05; regra = "regra de 27/10: R$ 1.600-1.800 na vitrine até 95 dias; nunca menos de 5% sobre a Panorâmica I"
    else:
        m_a = 1.15; regra = "feriado no topo (dono 27/10); nunca menos de 5% sobre a mais cara"
    a_piso = max(afmin, int(math.ceil(db["piso"] * (1.20 if tipo == "sem" else 1.05))))
    a_alvo = ceil10(db["alvo"] * m_a)
    a_teto = ceil10(db["teto"] * m_a)
    if tipo == "fds" and mes >= "2027-03":
        # v3: o motor só grava D0-D60, sempre dentro dos 95 dias da regra de 27/10: piso R$ 2.540 em TODOS os meses;
        # teto R$ 2.857, mas a ordem vence a faixa: nunca abaixo de 5% sobre o teto da Panorâmica I (a mais cara das outras)
        a_piso = max(a_piso, AFRO_FDS_ENV[0])
        a_alvo = max(a_alvo, ceil10(AFRO_FDS_ENV[0]))
        a_teto = max(AFRO_FDS_ENV[1], ceil10(db["teto"] * 1.05))
        a_alvo = min(a_alvo, a_teto)
        regra += f" (piso R$ {AFRO_FDS_ENV[0]} e teto R$ {AFRO_FDS_ENV[1]} enviados quando a noite entra na janela do motor; teto nunca abaixo de 1,05 × teto da Panorâmica I)"
    a_alvo = max(a_alvo, a_piso); a_teto = min(max(a_teto, a_alvo), Q["Afrodite"]["max"])
    am = db["alvo_mercado_enviado"] * m_a
    out["Afrodite"] = {"piso": a_piso, "alvo": a_alvo, "teto": a_teto, "alvo_mercado_enviado": int(round(am)),
                       "presa_no_piso": am < a_piso, "regra": regra,
                       "alvo_publico": int(round(a_alvo * FATOR_PUBLICO["Recanto"])), "piso_publico": int(round(a_piso * FATOR_PUBLICO["Recanto"]))}
    # Balcony: Regra G (85,5% a 90% da King Spa livre mais barata), nunca abaixo de R$ 690; feriado com piso de vitrine
    vk = out["VK7"]; lo, hi = REGRA_G
    if tipo in ("fer", "pac") and piso_real is not None:
        # v3: no feriado a Balcony segue o piso de vitrine e a Regra G só a baixa (regras.md 4b e 4d); alvo e teto a 90%
        # da King Spa, como a execução da ordem dono-2026-12-08-balcony-flutua (feriados fixos a 90%)
        b_piso = max(Q["Balcony"]["min"], piso_feriado("Balcony", piso_real))
        b_teto = max(floor10(hi * vk["teto"]), b_piso)
        b_alvo = max(min(floor10(hi * vk["alvo"]), b_teto), b_piso)
        bm = vk["alvo_mercado_enviado"] * hi
        b_regra = "Feriado: piso de vitrine (R$ 800 ou 1.000 na vitrine); alvo e teto a 90% da King Spa livre mais barata; a Regra G só baixa"
    else:
        b_piso = max(Q["Balcony"]["min"], int(math.ceil(lo * vk["piso"])))
        b_alvo = min(max(round10(0.88 * vk["alvo"]), ceil10(lo * vk["alvo"])), floor10(hi * vk["alvo"]))
        b_alvo = max(b_alvo, b_piso)
        b_teto = max(floor10(hi * vk["teto"]), b_alvo)
        bm = vk["alvo_mercado_enviado"] * 0.88
        b_regra = "Regra G: 85,5% a 90% da King Spa livre mais barata; mínimo R$ 690; regra dos 80% como exceção"
    out["Balcony"] = {"piso": b_piso, "alvo": b_alvo, "teto": b_teto, "alvo_mercado_enviado": int(round(bm)),
                      "presa_no_piso": bm < b_piso, "regra": b_regra,
                      "alvo_publico": int(round(b_alvo * FATOR_PUBLICO["Villa"])), "piso_publico": int(round(b_piso * FATOR_PUBLICO["Villa"]))}
    return out

def p50_tipo(tipo, ano, mes_n, evento=None, pico=False):
    g = CRESC_PRECO_2028 if ano == 2028 else 1.0
    if tipo == "sem": return P50_SEM_BASE * MSEM[mes_n] * g
    if tipo == "fds": return P50_FDS_BASE * MFDS[mes_n] * g * (PICO_FDS if pico else 1.0)
    if tipo == "pac":
        base = P50_REVEILLON["3_noites"] if "Réveillon" in (evento or "") else P50_NATAL
        return base * g
    return ancora_evento(evento or "", mes_n) * g

meses = sorted({n["mes"] for n in noites})
eventos_info = {}
for n in noites:
    if n["tipo"] in ("fer", "pac"):
        eventos_info.setdefault(n["evento"], []).append(n)

def ano_evento(ev):
    return int(eventos_info[ev][0]["data"][:4])

def info_evento(ev):
    nn = eventos_info[ev]
    ano = ano_evento(ev); mn = int(nn[0]["data"][5:7]); ano_pct = 2027 if ano <= 2027 else 2028
    tipo = nn[0]["tipo"]
    p50 = p50_tipo(tipo, ano, mn, ev); pr = nn[0]["piso_real"]
    efds = sum(1 for x in nn if x["dia"] in ("sex", "sab")) * 2 >= len(nn)
    return tipo, ano, mn, ano_pct, p50, pr, efds

def montar_faixas():
    faixas = []
    FX_EVENTO = {}
    for ev in eventos_info:
        if ev in PELA_ORDEM: continue
        tipo, ano, mn, ano_pct, p50, pr, efds = info_evento(ev)
        FX_EVENTO[ev] = (faixas_noite(tipo, ano_pct, eventos_info[ev][0]["mes"], p50, pr, ev, efds), p50)

    for m in meses:
        ano = int(m[:4]); mn = int(m[5:]); ano_pct = 2027 if ano <= 2027 else 2028
        ns = [n for n in noites if n["mes"] == m]
        for tipo in ("sem", "fds"):
            nt = [n for n in ns if n["tipo"] == tipo and not (tipo == "fds" and n["nivel"] == "muito alta")]
            if nt:
                p50 = p50_tipo(tipo, ano, mn); fx = faixas_noite(tipo, ano_pct, m, p50, None)
                for qn in QUARTOS:
                    faixas.append({**fx[qn], "mes": m, "tipo": tipo, "quarto": qn, "pousada": POUSADA[qn], "noites": len(nt),
                                   "evento_referencia": None, "p50_publico": int(round(p50)),
                                   "protegido_ordem_0812": prot_grupo(nt)})
        nt = [n for n in ns if n["tipo"] == "fds" and n["nivel"] == "muito alta"]
        if nt:
            p50 = p50_tipo("fds", ano, mn, pico=True); fx = faixas_noite("fds", ano_pct, m, p50, None)
            for qn in QUARTOS:
                faixas.append({**fx[qn], "mes": m, "tipo": "fds_pico", "quarto": qn, "pousada": POUSADA[qn], "noites": len(nt),
                               "evento_referencia": nt[0]["evento"], "p50_publico": int(round(p50)),
                               "protegido_ordem_0812": prot_grupo(nt)})
        for tipo in ("fer", "pac"):
            evs = []
            for n in ns:
                if n["tipo"] == tipo and n["evento"] not in evs: evs.append(n["evento"])
            for ev in evs:
                nt = [n for n in ns if n["evento"] == ev]
                if ev in PELA_ORDEM:
                    for qn in QUARTOS:
                        faixas.append({"mes": m, "tipo": tipo, "quarto": qn, "pousada": POUSADA[qn], "noites": len(nt),
                                       "evento_referencia": ev, "pela_ordem": True, "piso": None, "alvo": None, "teto": None,
                                       "presa_no_piso": False, "protegido_ordem_0812": True,
                                       "nota": "Sem faixa própria: vale a ordem do dono (seção 3, Natal e Réveillon de 2026)."})
                    continue
                fx, p50 = FX_EVENTO[ev]
                for qn in QUARTOS:
                    faixas.append({**fx[qn], "mes": m, "tipo": tipo, "quarto": qn, "pousada": POUSADA[qn], "noites": len(nt),
                                   "evento_referencia": ev, "p50_publico": int(round(p50)),
                                   "protegido_ordem_0812": prot_grupo(nt)})


    return faixas, FX_EVENTO

faixas, FX_EVENTO = montar_faixas()
def indexar(fxs):
    idx = {(f["mes"], f["tipo"], f["quarto"], f.get("evento_referencia")): f for f in fxs}
    pico = {}
    for f in fxs:
        if f["tipo"] == "fds_pico": pico.setdefault((f["mes"], f["quarto"]), f)
    return idx, pico
FX_IDX, FX_PICO = indexar(faixas)
FX_BASE = (FX_IDX, FX_PICO)
def fx_noite(n, qn, base=False):
    idx, pico = FX_BASE if base else (FX_IDX, FX_PICO)
    t = n["tipo"]
    if t in ("fer", "pac"):
        return idx[(n["mes"], t, qn, n["evento"])]
    if t == "fds" and n["nivel"] == "muito alta":
        return idx.get((n["mes"], "fds_pico", qn, n["evento"])) or pico[(n["mes"], qn)]
    return idx[(n["mes"], t, qn, None)]

# ---------------------------------------------------------------- eventos (tabela própria)
DESCR_ORDEM = {
    "Natal 2026 (ordens de 30/11)":
        "Ordens dono-2026-11-30-natal-flexivel e dono-2026-11-30-natal-recanto-dois-passos. Estadias 23→25, 23→26, 24→26 e 25→27 "
        "(mínimo 2), mais as aprovadas 22→25 e 24→27; máxima 3 em 23-24/12; 24/12 com entrada aberta e saída fechada. "
        "Preço do Recanto em dois passos: amanhã, 09/12, se a noite tiver menos de 8 de 16 vendidas: Moinhos 2.450, Panorâmicas 2.900, "
        "Afrodite 3.335; em 16/12 (D7), noite com unidade livre ao piso de R$ 800 líquidos: Moinhos e Panorâmica II 1.905, Panorâmica I 2.000, "
        "Afrodite 2.300. Só desce, nunca sobe. Villa: piso de feriado e motor.",
    "Réveillon 2026/27 (ordens 250k e 29→01)":
        "Ordens dono-2026-11-03-festas-pacotes, dono-2026-11-30-reveillon-29-01 e dono-2026-11-16-reveillon-250k. Véspera 29/12: mínima 1, "
        "máxima 3 (vende 29→30, 28→30, 29→01 e 27→30). 30-31/12: mínima 2 (pacotes 30→01 e 30→03). 01-02/01: mínima 3 até o portão do 01→03 "
        "abrir e 2 depois. Alvos enviados de 30-31/12: Moinhos 4.974, Panorâmica II 4.977, Panorâmica I 4.988, Afrodite 6.700, King Spa 7 4.988, "
        "King Spa 2 4.991, Balcony 4.483; escada +3% (Réveillon) e +2% (01-02/01) por pacote vendido; descida de 5% em D7, D5, D3 e D1 só abaixo "
        "da linha; máximo do anúncio R$ 6.000 nos 6 quartos e Afrodite com preço até R$ 8.000 (o máximo do anúncio dela segue R$ 10.000); "
        "trava 'preço só pela ordem'.",
}
eventos = []
for ev, nn in eventos_info.items():
    item = {"evento": ev, "tipo": nn[0]["tipo"], "inicio": nn[0]["data"], "fim": nn[-1]["data"], "noites": [x["data"] for x in nn],
            "nivel": sorted({x["nivel"] for x in nn}), "piso_real": nn[0]["piso_real"],
            "protegido_ordem_0812": prot_grupo(nn)}
    if ev in PELA_ORDEM:
        item.update({"pela_ordem": True, "descricao_ordem": DESCR_ORDEM[ev], "faixas": None, "p50_publico": None})
    else:
        fx, p50 = FX_EVENTO[ev]
        item.update({"p50_publico": int(round(p50)),
                     "faixas": {qn: {k: fx[qn][k] for k in ("piso", "alvo", "teto", "presa_no_piso", "alvo_mercado_enviado")} for qn in QUARTOS}})
    eventos.append(item)

# ---------------------------------------------------------------- mercado: base sem feriados, véspera e evento
def serie_realizada(p):
    M = json.load(open(f"{RAW}/mercado_diario_{p.lower()}.json"))
    d0 = D(M["period"][0]); real = {}
    for i, v in enumerate(M["market_occupancy_ly"]):
        if v is not None: real[d0 + dt.timedelta(i) - dt.timedelta(364)] = v
    for i, v in enumerate(M["market_occupancy"]):
        dd = d0 + dt.timedelta(i)
        if dd < HOJE and v is not None: real[dd] = v
    return real
SERIE = {p: serie_realizada(p) for p in ("Recanto", "Villa")}
EXCL = set()
EXCL_FAIXAS = [("2025-06-11", "2025-06-14"), ("2025-06-18", "2025-06-21"), ("2025-07-08", "2025-07-09"), ("2025-08-15", "2025-08-16"),
               ("2025-09-26", "2025-09-27"), ("2025-10-11", "2025-10-11"), ("2025-11-01", "2025-11-01"), ("2025-11-19", "2025-11-22"),
               ("2025-12-23", "2026-01-03"), ("2026-02-13", "2026-02-17"), ("2026-04-02", "2026-04-04"), ("2026-04-17", "2026-04-21"),
               ("2026-04-29", "2026-05-02"), ("2026-06-03", "2026-06-06"), ("2026-06-11", "2026-06-13"), ("2026-07-08", "2026-07-11"),
               ("2026-09-04", "2026-09-07"), ("2026-09-25", "2026-09-26"), ("2026-10-09", "2026-10-12"),
               ("2026-10-30", "2026-11-01"), ("2026-11-19", "2026-11-21")]
# v3: 02-03/10 e 23-24/10/2026 (fins de semana de eleição, sem evento em 2027) voltam à base e ao índice: a exclusão não era simétrica
# (eles não voltam como evento em 2027-28). 25-26/09 (L'Étape) segue fora porque volta como evento em 2027 e 2028.
EXCL_DEVOLVIDAS = [("2026-10-02", "2026-10-03"), ("2026-10-23", "2026-10-24")]
for a, b in EXCL_FAIXAS:
    x = D(a)
    while x <= D(b):
        EXCL.add(x); x += dt.timedelta(days=1)

def mes_fonte(mes):
    return "2025-12" if mes[5:] == "12" else f"2026-{mes[5:]}"

BASE_MERC = {}
for p in ("Recanto", "Villa"):
    for mm in ["2025-12"] + [f"2026-{i:02d}" for i in range(1, 12)]:
        dias = [x for x in SERIE[p] if x.strftime("%Y-%m") == mm]
        r = {}
        for tipo in ("sem", "fds"):
            sel = [x for x in dias if (x.weekday() in (4, 5)) == (tipo == "fds")]
            limpo = [SERIE[p][x] for x in sel if x not in EXCL]
            r[tipo] = round(sum(limpo) / len(limpo), 1)
            r[tipo + "_com_feriados"] = round(sum(SERIE[p][x] for x in sel) / len(sel), 1)
            r[tipo + "_noites_limpas"] = len(limpo)
        r["todas_com_feriados"] = round(sum(SERIE[p][x] for x in dias) / len(dias), 1)
        BASE_MERC[(p, mm)] = r

def mkt(p, mes, tipo, delta=0.0):
    return max(0.0, BASE_MERC[(p, mes_fonte(mes))][tipo] - delta) / 100

# índice de ocupação de set-nov medido de novo NA MESMA BASE (sem feriado, véspera e evento): nossa ocupação diária pelas reservas
QID = {"350362___722805": ("Q7", "Recanto"), "350362___722806": ("Double", "Recanto"), "350362___722807": ("Afrodite", "Recanto"),
       "350362___722808": ("Q2", "Recanto"), "350364___722813": ("VK7", "Villa"), "350364___722814": ("Balcony", "Villa"),
       "350364___722815": ("VK2", "Villa")}
def nossa_ocupacao_diaria():
    rs = json.load(open(f"{RAW}/pms_reservations_all.json"))
    por = defaultdict(list)
    for r in rs: por[r["reservation_id"].split("___")[0]].append(r)
    ativas = []
    for pref, lst in por.items():
        bk = [r for r in lst if r["booking_status"] == "booked"]
        if bk:
            bk.sort(key=lambda r: (r["booked_date"] or "", r["listing_id"])); ativas.append(bk[-1])
    cnt = defaultdict(int)
    for r in ativas:
        if r["listing_id"] not in QID: continue
        q, p = QID[r["listing_id"]]
        ci, co = D(r["check_in"]), D(r["check_out"])
        for i in range((co - ci).days + 1):   # mesma contagem de noites do desempenho.py
            cnt[(q, ci + dt.timedelta(days=i))] += 1
    occ = defaultdict(float); occ_q = {}
    for (q, dd), n in cnt.items():
        occ[(POUSADA[q], dd)] += min(n, UNQ_[q]); occ_q[(q, dd)] = min(n, UNQ_[q])
    return {k: v / UNID[k[0]] * 100 for k, v in occ.items()}, occ_q
UNQ_ = {k: v["unidades"] for k, v in Q.items()}
NOSSA, NOSSA_Q = nossa_ocupacao_diaria()
IDX_MEDIDO = {}
for p in ("Recanto", "Villa"):
    IDX_MEDIDO[p] = {}
    for tipo in ("sem", "fds"):
        nos = mer = 0.0; nn = 0
        x = dt.date(2026, 9, 1)
        while x <= dt.date(2026, 11, 30):
            if x not in EXCL and (x.weekday() in (4, 5)) == (tipo == "fds") and x in SERIE[p]:
                nos += NOSSA.get((p, x), 0.0); mer += SERIE[p][x]; nn += 1
            x += dt.timedelta(days=1)
        IDX_MEDIDO[p][tipo] = {"indice": round(nos / mer, 2), "nossa": round(nos / nn, 1), "mercado": round(mer / nn, 1), "noites": nn}
IDX = {p: {t: IDX_MEDIDO[p][t]["indice"] for t in ("sem", "fds")} for p in ("Recanto", "Villa")}
# v3 (só registro): índice de sex-sáb se os 3 fins de semana tirados sem ser feriado (25-26/09, 02-03/10, 23-24/10) ficassem na base
FDS_SEM_FERIADO = {D(a) + dt.timedelta(days=i) for a in ("2026-09-25",) for i in range(2)}   # v3: só a L'Étape segue fora
IDX_COM_3FDS = {}
for p in ("Recanto", "Villa"):
    nos = mer = 0.0; nn = 0; x = dt.date(2026, 9, 1)
    while x <= dt.date(2026, 11, 30):
        if (x not in EXCL or x in FDS_SEM_FERIADO) and x.weekday() in (4, 5) and x in SERIE[p]:
            nos += NOSSA.get((p, x), 0.0); mer += SERIE[p][x]; nn += 1
        x += dt.timedelta(days=1)
    IDX_COM_3FDS[p] = {"indice": round(nos / mer, 2), "noites": nn}
IDX_V1 = {"Recanto": {"sem": 1.45, "fds": 1.35}, "Villa": {"sem": 1.45, "fds": 1.30}}
CAP = {"sem": 0.85, "fds": 0.95}
OCC_FER = {"muito alta": 0.90, "alta": 0.76, "média": 0.58, "baixa": 0.45, "muito baixa": 0.35}
OCC_PAC = {"Réveillon": 0.90, "Natal": 0.65}
REL_V2 = {"Q7": 0.85, "Double": 1.15, "Q2": 0.95, "Afrodite": 1.15, "VK7": 1.25, "VK2": 1.35, "Balcony": 0.55}
UNQ = {k: v["unidades"] for k, v in Q.items()}
# v3: peso de cada quarto medido em set-nov/2026 por tipo de noite (ocupação do quarto ÷ ocupação da pousada nas mesmas noites),
# sem convergência para 1; dom-qui e sex-sáb na base limpa, 'fer' = noites de feriado, véspera e evento de set-nov
PESO = {}; OCC_Q_SN = {}
for pz in ("Recanto", "Villa"):
    qs_ = [q for q in Q if POUSADA[q] == pz]
    for tk in ("sem", "fds", "fer"):
        x = dt.date(2026, 9, 1); dias_ = []
        while x <= dt.date(2026, 11, 30):
            limpa = x not in EXCL
            if (tk == "fer" and not limpa) or (tk != "fer" and limpa and (x.weekday() in (4, 5)) == (tk == "fds")):
                dias_.append(x)
            x += dt.timedelta(days=1)
        occ_p = sum(NOSSA.get((pz, x), 0.0) for x in dias_) / len(dias_) / 100
        for q in qs_:
            oq = sum(NOSSA_Q.get((q, x), 0) for x in dias_) / (len(dias_) * UNQ_[q])
            PESO[(q, tk)] = round(oq / occ_p, 3); OCC_Q_SN[(q, tk)] = round(oq, 3)
        OCC_Q_SN[(pz, tk)] = round(occ_p, 3); OCC_Q_SN[(pz, tk, "noites")] = len(dias_)
def tipo_peso(n):
    return "sem" if n["tipo"] == "sem" else ("fds" if n["tipo"] == "fds" else "fer")
def ocup_quartos(o, qs, tk):
    """Ocupação por quarto: peso medido × s, com s tal que a soma das unidades vendidas bata com a da pousada (teto 97%)."""
    alvo = o * sum(UNQ[q] for q in qs)
    if alvo >= 0.97 * sum(UNQ[q] for q in qs) - 1e-9:
        return {q: 0.97 for q in qs}
    lo_, hi_ = 0.0, 50.0
    for _ in range(60):
        mid = (lo_ + hi_) / 2
        tot_ = sum(UNQ[q] * min(0.97, mid * o * PESO[(q, tk)]) for q in qs)
        if tot_ < alvo: lo_ = mid
        else: hi_ = mid
    return {q: min(0.97, hi_ * o * PESO[(q, tk)]) for q in qs}

# ---------------------------------------------------------------- elasticidade e limite do índice de RevPAR
md = desemp["mensal_detalhado"]
ADR_SN = {}
for p in ("Recanto", "Villa"):
    for tipo, chave in (("sem", "semana"), ("fds", "fim de semana")):
        rec = sum(md[m]["pousada"][p]["por_tipo_noite"][chave]["receita"] for m in ("2026-09", "2026-10", "2026-11"))
        dia = sum(md[m]["pousada"][p]["por_tipo_noite"][chave]["diarias"] for m in ("2026-09", "2026-10", "2026-11"))
        ADR_SN[(p, tipo)] = rec / dia
MSN = {"sem": sum(MSEM[i] for i in (9, 10, 11)) / 3, "fds": sum(MFDS[i] for i in (9, 10, 11)) / 3}
def nivel_preco_mercado(tipo, mes):
    mn = int(mes[5:]); ano = int(mes[:4])
    mult = (MSEM if tipo == "sem" else MFDS)[mn] / MSN[tipo]
    return mult * G_CUR[ano]

# índice de RevPAR medido (nossa ocupação × diária recebida ÷ ocupação × diária do mercado S12, mês inteiro)
HM = {p: merc[p.lower()]["historico_mensal"] for p in ("Recanto", "Villa")}
RP_MEDIDO = {}
for p in ("Recanto", "Villa"):
    for m in ("2026-09", "2026-10", "2026-11"):
        x = md[m]["pousada"][p]; s = HM[p][m]["S12"]
        RP_MEDIDO[(p, m)] = round(x["ocupacao"] * x["adr"] / (s["ocupacao"] / 100 * s["adr"]), 2)
RP_MAX_MEDIDO = {p: max(RP_MEDIDO[(p, m)] for m in ("2026-09", "2026-10", "2026-11")) for p in ("Recanto", "Villa")}
GENIUS1 = 0.90 / 0.80   # o hóspede da Booking passa a pagar 12,5% a mais pelo mesmo enviado
# v3: o efeito do Genius 1 no RevPAR passa pela mesma elasticidade da meta (e = 0,75): 1,125^(1−0,75) ≈ 1,03.
# O resto (1,125 ÷ 1,03 ≈ 1,09) fica como alavanca explícita na folga (+10% no limite).
GENIUS1_EF = GENIUS1 ** (1 - 0.75)
CAP_RP = {p: round(RP_MAX_MEDIDO[p] * GENIUS1_EF, 2) for p in ("Recanto", "Villa")}
RP_MEDIA_SN = {p: round(sum(RP_MEDIDO[(p, m)] for m in ("2026-09", "2026-10", "2026-11")) / 3, 2) for p in ("Recanto", "Villa")}
# v3: a base usa a MÉDIA de set-nov × o mesmo efeito do Genius 1 (antes a base batia no mesmo limite da meta e ficava igual a ela)
CAP_RP_BASE = {p: round(RP_MEDIA_SN[p] * GENIUS1_EF, 2) for p in ("Recanto", "Villa")}

def mercado_revpar(p, mes, delta=0.0):
    s = HM[p][mes_fonte(mes)]["S12"]
    occ = max(0.0, s["ocupacao"] - delta) / 100
    return occ * s["adr"] * G_CUR[int(mes[:4])], occ, s["adr"] * G_CUR[int(mes[:4])]

# calibração de e pelo ritmo depois de 03/12 (Genius 1 e pisos novos)
proj = desemp["projecao_ritmo_mercado_dez_mar"]
ant = desemp["antecedencia"]["curva_noites_set_nov_2026_pct_vendido_com_antecedencia"]
CURVA = {0: 1.0, 3: ant[">=3d"], 7: ant[">=7d"], 14: ant[">=14d"], 21: ant[">=21d"], 30: ant[">=30d"], 45: ant[">=45d"], 60: ant[">=60d"], 90: 0.0}
def parte_vendida(lead):
    ks = sorted(CURVA)
    for a, b in zip(ks, ks[1:]):
        if a <= lead <= b: return CURVA[a] + (CURVA[b] - CURVA[a]) * (lead - a) / (b - a)
    return 0.0
CALIB = {}
for p in ("Recanto", "Villa"):
    adr_sn_mes = sum(md[m]["pousada"][p]["receita"] for m in ("2026-09", "2026-10", "2026-11")) / \
                 sum(md[m]["pousada"][p]["diarias"] for m in ("2026-09", "2026-10", "2026-11"))
    idx_sn = proj[p]["indice_ocupacao_set_nov"]
    for mes, leads in (("2026-12", range(1, 25)), ("2027-01", range(25, 56))):
        x = proj[p][mes]
        idx_otb = x["nossa_carteira_ocup"] / x["mercado_carteira_ocup"]
        r_occ = idx_otb / idx_sn
        nivel = (MSEM[int(mes[5:])] * 5 + MFDS[int(mes[5:])] * 2) / (MSN["sem"] * 5 + MSN["fds"] * 2)
        r_adr = (x["adr_da_carteira"] / adr_sn_mes) / nivel
        e_bruto = -math.log(r_occ) / math.log(r_adr)
        nossa_parte = sum(parte_vendida(l) for l in leads) / len(leads)
        merc_parte = x["mercado_mesma_data_ano_passado"] / x["mercado_final_ano_passado"]
        esperado = idx_sn * nossa_parte / merc_parte
        r_aj = idx_otb / esperado
        e_aj = -math.log(r_aj) / math.log(r_adr) if r_aj < 1 else 0.0
        CALIB[(p, mes)] = {"indice_carteira": round(idx_otb, 2), "indice_set_nov": idx_sn, "razao_diaria": round(r_adr, 2),
                           "e_bruto": round(e_bruto, 2), "nossa_parte_ja_vendida_set_nov": round(nossa_parte, 2),
                           "parte_do_mercado_ja_vendida_ano_passado": round(merc_parte, 2),
                           "indice_esperado_sem_mudanca": round(esperado, 2), "e_corrigido_pela_antecedencia": round(e_aj, 2)}
E_CEN = {"base": 1.0, "meta": 0.75, "folga": 0.5}
CENARIOS = {"base": (0.85, 0.97), "meta": (1.0, 1.0), "folga": (1.10, 1.05)}
CAP_RP_CEN = {"base": 1.0, "meta": 1.0, "folga": 1.10}

def calcula_metas(delta=0.0, so_anos=None, el_evento=False):
    """el_evento: só nas sensibilidades com outra régua — nas noites de feriado, pacote e pico, a ocupação cai pela mesma
    elasticidade quando o alvo fica acima do alvo do plano (fx_noite(base=True))."""
    metas = []
    for m in meses:
        ano = int(m[:4])
        if so_anos and str(ano) not in so_anos: continue
        fr = F_REAL[2027 if ano <= 2027 else 2028]
        ns = [n for n in noites if n["mes"] == m]
        for pz in ("Recanto", "Villa"):
            qs = [q for q in QUARTOS if POUSADA[q] == pz]
            res = {}
            # diária planejada por tipo (sem/fds), para a elasticidade: pesos medidos por quarto (v3)
            adr_tipo = {}
            for t in ("sem", "fds"):
                nt = [n for n in ns if n["tipo"] == t and n["nivel"] != "muito alta"]
                if not nt: continue
                num = den = 0.0
                for qn in qs:
                    fx = fx_noite(nt[0], qn)
                    w = UNQ[qn] * PESO[(qn, t)]; num += w * fx["alvo"]; den += w
                adr_tipo[t] = num / den * fr[pz]
            tem_pico = any(n["tipo"] == "fds" and n["nivel"] == "muito alta" for n in ns)
            for cen, (k_occ, k_adr) in CENARIOS.items():
                e = E_CEN[cen]
                fat_el = {}; occ_el = {}
                for t, a in adr_tipo.items():
                    razao = (a * k_adr / nivel_preco_mercado(t, m)) / ADR_SN[(pz, t)]
                    fat_el[t] = min(1.0, razao ** (-e)) if razao > 1 else 1.0
                    occ_el[t] = min(CAP[t], IDX[pz][t] * mkt(pz, m, t, delta) * k_occ * fat_el[t])
                # v3: em julho todo sex-sáb é pico; o "fds do mês" é o sex-sáb de pico, não o dom-qui
                if "fds" in occ_el: o_fds_mes = occ_el["fds"]
                elif tem_pico: o_fds_mes = min(0.95, OCC_FER["muito alta"] * k_occ)
                else: o_fds_mes = occ_el.get("sem", 0.5)
                rec = vend = env_tot = 0.0; occ_t = defaultdict(lambda: [0.0, 0])
                por_q = defaultdict(lambda: [0.0, 0.0, 0]); por_t = defaultdict(lambda: [0.0, 0.0, 0])
                for n in ns:
                    t = n["tipo"]
                    if t in ("sem", "fds") and not (t == "fds" and n["nivel"] == "muito alta"):
                        o = occ_el[t]
                    elif t == "fds":
                        o = min(0.95, max(OCC_FER["muito alta"] * k_occ, o_fds_mes))
                    elif t == "fer":
                        o = min(0.95, max(OCC_FER[n["nivel"]] * k_occ, o_fds_mes))
                    else:
                        base = OCC_PAC["Réveillon"] if "Réveillon" in n["evento"] else OCC_PAC["Natal"]
                        o = min(0.95, max(base * k_occ, o_fds_mes))
                    if n["pela_ordem"]:
                        continue
                    tk = tipo_peso(n)
                    oqs = ocup_quartos(o, qs, tk)
                    evento_like = t in ("fer", "pac") or (t == "fds" and n["nivel"] == "muito alta")
                    for qn in qs:
                        fx = fx_noite(n, qn)
                        u = UNQ[qn] * oqs[qn]
                        preco = fx["alvo"] * k_adr
                        if t in ("fer", "pac") and fx["presa_no_piso"]:
                            u *= min(1.0, (fx["alvo_mercado_enviado"] / fx["piso"]) ** e)
                        if el_evento and evento_like:
                            fb = fx_noite(n, qn, base=True)
                            if fx["alvo"] > fb["alvo"]:
                                u *= (fx["alvo"] / fb["alvo"]) ** (-e)
                        vend += u; env_tot += u * preco; rec += u * preco * fr[pz]
                        kt = t if t != "fds" or n["nivel"] != "muito alta" else "fds"
                        occ_t[kt][0] += u; occ_t[kt][1] += UNQ[qn]
                        por_q[qn][0] += u; por_q[qn][1] += u * preco * fr[pz]; por_q[qn][2] += UNQ[qn]
                        por_t[kt][0] += u; por_t[kt][1] += u * preco * fr[pz]; por_t[kt][2] += UNQ[qn]
                n_cont = len([n for n in ns if not n["pela_ordem"]])
                disp = UNID[pz] * n_cont
                if disp == 0:
                    continue
                adr_r = rec / vend
                mrp, mocc, madr = mercado_revpar(pz, m, delta)
                rp_idx = (vend / disp) * adr_r / mrp
                cap = CAP_RP_BASE[pz] if cen == "base" else CAP_RP[pz] * CAP_RP_CEN[cen]
                k = min(1.0, cap / rp_idx)
                vend *= k; rec *= k; env_tot *= k
                res[cen] = {"ocupacao": round(vend / disp, 3), "adr_recebida": round(rec / vend), "adr_enviada": round(env_tot / vend),
                            "receita": int(round(rec / 100) * 100),
                            "ocupacao_por_tipo": {tt: round(v[0] * k / v[1], 3) for tt, v in occ_t.items()},
                            "por_quarto": {qn: {"ocupacao": round(v[0] * k / v[2], 3), "adr_recebida": round(v[1] / v[0]) if v[0] else None,
                                                "unidades_noite": v[2]} for qn, v in por_q.items()},
                            "por_tipo": {tt: {"vendidas": round(v[0] * k, 1), "receita": round(v[1] * k), "unidades_noite": v[2],
                                              "adr_recebida": round(v[1] / v[0]) if v[0] else None} for tt, v in por_t.items()},
                            "indice_revpar_antes_do_limite": round(rp_idx, 2), "indice_revpar": round(rp_idx * k, 2),
                            "limite_revpar": cap, "corte_pelo_limite": round(1 - k, 3),
                            "revpar_mercado": round(mrp, 1),
                            "indice_ocupacao": round((vend / disp) / mocc, 2), "indice_diaria": round(adr_r / madr, 2),
                            "fator_elasticidade": {tt: round(v, 3) for tt, v in fat_el.items()}, "e": e}
            cont = defaultdict(int)
            for n in ns: cont[n["tipo"]] += 1
            metas.append({"mes": m, "pousada": pz, "noites_por_tipo": dict(cont), **res})
    return metas

metas = calcula_metas()

# ---------------------------------------------------------------- dez/26 e jan/27: projeção pelo ritmo + efeito explícito das ações (com teto)
ACOES = {"2026-12": "Natal do Recanto em dois passos (09/12 e 16/12), fim de semana 11-12/12 em degraus pela lotação (ordem de 08/12), "
                    "lotar 10 dias e escada/descida do Réveillon 250k",
         "2027-01": "campanha direta de janeiro, Aniversário de SP (gatilho de 01/01), fim de semana 01→03/01 (portão da ordem 250k) e motor de pace"}
md_ = desemp["mensal_detalhado"]
# v3: carteira de janeiro sem 01-02/01 (noites do Réveillon vendidas a preço de pacote), pelas reservas (mesma contagem do desempenho)
def carteira_jan():
    rs = json.load(open(f"{RAW}/pms_reservations_all.json"))
    por = defaultdict(list)
    for r in rs: por[r["reservation_id"].split("___")[0]].append(r)
    acc = defaultdict(lambda: [0, 0.0])
    for lst in por.values():
        bk = [r for r in lst if r["booking_status"] == "booked"]
        if not bk: continue
        bk.sort(key=lambda r: (r["booked_date"] or "", r["listing_id"])); r = bk[-1]
        if r["listing_id"] not in QID: continue
        pz = QID[r["listing_id"]][1]
        ci, co = D(r["check_in"]), D(r["check_out"]); nn_ = (co - ci).days + 1
        v = float(r["rental_revenue"] or r["total_cost"] or 0) / nn_
        for i in range(nn_):
            dd = ci + dt.timedelta(days=i)
            if dd.strftime("%Y-%m") == "2027-01":
                k = "pacote_01_02" if dd.day <= 2 else "resto"
                acc[(pz, k)][0] += 1; acc[(pz, k)][1] += v
    out = {}
    for pz in ("Recanto", "Villa"):
        a, b = acc[(pz, "pacote_01_02")], acc[(pz, "resto")]
        out[pz] = {"diarias": a[0] + b[0], "receita": round(a[1] + b[1]), "pacote_01_02": {"diarias": a[0], "adr": round(a[1] / a[0]) if a[0] else None},
                   "resto": {"diarias": b[0], "adr": round(b[1] / b[0]) if b[0] else None}}
    return out
CART_JAN = carteira_jan()
for x in metas:
    pz = x["pousada"]
    if x["mes"] not in ("2026-12", "2027-01"): continue
    pr = proj[pz][x["mes"]]
    if x["mes"] == "2026-12":
        real = md_["2026-12"]["pousada"][pz]["realizado_ate_07_12"]
        disp = UNID[pz] * 31; livres = UNID[pz] * 24
        def occ_de(o_rest): return (real["diarias"] + o_rest / 100 * livres) / disp
    else:
        disp = UNID[pz] * 31
        def occ_de(o_rest): return o_rest / 100
    om, oa = pr["proj_ocup_multiplicativa"], pr["proj_ocup_aditiva_com_indice"]
    rm, ra = pr["proj_receita_mult_adr_carteira"], pr["proj_receita_aditiva_adr_carteira"]
    if x["mes"] == "2027-01":
        cj = CART_JAN[pz]
        def rec_jan(o_pct): return cj["receita"] + max(0.0, o_pct / 100 * disp - cj["diarias"]) * cj["resto"]["adr"]
        rm_v2, ra_v2 = rm, ra
        rm, ra = rec_jan(om), rec_jan(oa)
    novos = {}
    for cen, frac in (("base", 0.0), ("meta", 1 / 3), ("folga", 2 / 3)):
        o = occ_de(om + (oa - om) * frac); r = rm + (ra - rm) * frac
        vend = o * disp
        novos[cen] = {"ocupacao": round(o, 3), "adr_recebida": round(r / vend), "adr_enviada": round(r / vend / F_REAL[2027][pz]),
                      "receita": int(round(r, -2)), "ocupacao_por_tipo": None}
    for c in ("base", "meta", "folga"):
        x[c + "_modelo"] = x.get(c); x[c] = novos[c]
    ic = CALIB[(pz, x["mes"])]["indice_carteira"]; isn = proj[pz]["indice_ocupacao_set_nov"]
    x["ancora_ritmo"] = {"proj_multiplicativa": {"ocupacao": om, "receita": int(round(rm))}, "proj_aditiva_indice_set_nov": {"ocupacao": oa, "receita": int(round(ra))},
                         "teto": int(round(ra, -2)), "acoes": ACOES[x["mes"]], "indice_carteira_hoje": ic, "indice_set_nov": isn}
    if x["mes"] == "2027-01":
        x["ancora_ritmo"]["diaria_das_noites_a_vender"] = {"usada": cj["resto"]["adr"], "carteira_inteira_v2": pr["adr_da_carteira"],
                                                           "carteira": cj, "receita_v2": {"mult": rm_v2, "aditiva": ra_v2}}
    x["nota"] = ("Mês ancorado no ritmo: base = projeção multiplicativa pelo ritmo do mercado do ano passado; meta = base + 1/3 da distância "
                 "até a projeção com o índice de set-nov (efeito das ações: " + ACOES[x["mes"]] + "); folga = base + 2/3; teto = projeção "
                 f"com o índice de set-nov (premissa de que o índice da carteira volta de {ic:.2f} para {isn:.2f})".replace(".", ",") + "."
                 + (" Noites ainda a vender pela diária da carteira sem 01-02/01 (Réveillon a preço de pacote)." if x["mes"] == "2027-01" else ""))

# ---------------------------------------------------------------- sensibilidades (v3: 2027 e 2028; ocupação e preço do mercado; régua do dono)
ANCORADOS = {(x["mes"], x["pousada"]): x["meta"]["receita"] for x in metas if x["mes"] in ("2026-12", "2027-01")}
def total_meta(ms, ano, pz=None, desde=None):
    t = 0
    for x in ms:
        if x["mes"][:4] != ano or (pz and x["pousada"] != pz) or "meta" not in x: continue
        if desde and x["mes"] < desde: continue
        t += ANCORADOS.get((x["mes"], x["pousada"]), x["meta"]["receita"])
    return t
T0 = {a: total_meta(metas, a) for a in ("2027", "2028")}
def cenario_sens(rot, **kw):
    global G_CUR
    g = kw.pop("g", None); G_ant = G_CUR
    if g: G_CUR = g
    ms = calcula_metas(**kw)
    G_CUR = G_ant
    r = {"nome": rot}
    for a in ("2027", "2028"):
        t = total_meta(ms, a)
        r[a] = {"meta": t, "queda": T0[a] - t, "queda_pct": round((T0[a] - t) / T0[a], 3)}
    return r
sens = {"meta": T0,
        "menos_3_pontos": cenario_sens("ocupação do mercado 3 pontos abaixo de 2026", delta=3),
        "menos_5_pontos": cenario_sens("ocupação do mercado 5 pontos abaixo de 2026", delta=5),
        "revpar_estavel": cenario_sens("RevPAR do mercado estável (diária do mercado sem os +5% ao ano)", g={2026: 1.0, 2027: 1.0, 2028: 1.0}),
        "revpar_menos_3_ao_ano": cenario_sens("tendência do S12: RevPAR do mercado −3% ao ano", g={2026: 1.0, 2027: 0.97, 2028: 0.97 ** 2}),
        "menos_3_pontos_e_revpar_estavel": cenario_sens("ocupação −3 pontos e diária do mercado sem os +5%", delta=3, g={2026: 1.0, 2027: 1.0, 2028: 1.0})}
# régua do dono de 04/11 (vale de 01/03/2027 sem nova ordem): faixas com os percentis dele, mesma âncora e pisos
PCT_FN = pct_regua_dono
faixas_dono, FX_EVENTO_DONO = montar_faixas()
FX_IDX, FX_PICO = indexar(faixas_dono)
metas_dono = calcula_metas(el_evento=True)
FX_IDX, FX_PICO = FX_BASE
PCT_FN = pct_plano
REGUA_DONO = {"descricao": pct_regua_dono.__doc__.strip().replace("\n    ", " "),
              "elasticidade_nos_feriados": "nas noites de feriado, pacote e pico, a ocupação cai por (alvo da régua ÷ alvo do plano)^(−e) quando a régua pede mais",
              "por_ano": {}}
for a in ("2027", "2028"):
    desde = "2027-03" if a == "2027" else None
    for pz in ("Recanto", "Villa", None):
        k = f"{a}_{pz or 'total'}"
        pl = total_meta(metas, a, pz, desde); do = total_meta(metas_dono, a, pz, desde)
        REGUA_DONO["por_ano"][k] = {"plano": pl, "regua_dono": do, "diferenca": do - pl, "diferenca_pct": round((do - pl) / pl, 3),
                                    "periodo": "mar-dez/2027" if a == "2027" else "jan-dez/2028"}
REGUA_DONO["exemplos_moinhos"] = {}
for (m, t) in (("2027-10", "sem"), ("2027-10", "fds"), ("2027-07", "fds_pico"), ("2027-12", "fds")):
    fa = next(f for f in faixas if f["mes"] == m and f["tipo"] == t and f["quarto"] == "Q7")
    fd = next(f for f in faixas_dono if f["mes"] == m and f["tipo"] == t and f["quarto"] == "Q7")
    REGUA_DONO["exemplos_moinhos"][f"{m} {t}"] = {"plano": [fa["percentil_alvo"], fa["alvo"]], "regua_dono": [fd["percentil_alvo"], fd["alvo"]]}
fe = [f for f in faixas if f["mes"] == "2027-10" and f["tipo"] == "fer" and f["quarto"] == "Q7"][0]
fd = next(f for f in faixas_dono if f["mes"] == "2027-10" and f["tipo"] == "fer" and f["quarto"] == "Q7" and f["evento_referencia"] == fe["evento_referencia"])
REGUA_DONO["exemplos_moinhos"]["2027-10 " + fe["evento_referencia"]] = {"plano": [fe["percentil_alvo"], fe["alvo"]], "regua_dono": [fd["percentil_alvo"], fd["alvo"]]}

# alavancas além da meta, medidas pela própria meta (v3): valor por mês, média de 2027 (fev-dez, os meses do modelo) e de 2028
ALAVANCAS = {}
for a in ("2027", "2028"):
    ms = [x for x in metas if x["mes"][:4] == a and x["mes"] != "2027-01"]
    nm = len({x["mes"] for x in ms})
    for pz in ("Recanto", "Villa"):
        mp = [x["meta"] for x in ms if x["pousada"] == pz]
        sem_u = sum(y["por_tipo"]["sem"]["unidades_noite"] for y in mp if "sem" in y["por_tipo"])
        sem_rec = sum(y["por_tipo"]["sem"]["receita"] for y in mp if "sem" in y["por_tipo"])
        sem_v = sum(y["por_tipo"]["sem"]["vendidas"] for y in mp if "sem" in y["por_tipo"])
        r = {"meio_de_semana_mais_10_pontos": round(0.10 * sem_u * (sem_rec / sem_v) / nm, -2),
             "ocupacao_dom_qui_meta": round(sem_v / sem_u, 3), "diaria_dom_qui_meta": round(sem_rec / sem_v)}
        for q in ("Q7", "Balcony"):
            if POUSADA[q] != pz: continue
            u = sum(y["por_quarto"][q]["unidades_noite"] for y in mp)
            vend_q = sum(y["por_quarto"][q]["ocupacao"] * y["por_quarto"][q]["unidades_noite"] for y in mp)
            rec_q = sum(y["por_quarto"][q]["ocupacao"] * y["por_quarto"][q]["unidades_noite"] * y["por_quarto"][q]["adr_recebida"] for y in mp)
            r[q] = {"ocupacao_meta": round(vend_q / u, 3), "diaria_recebida_meta": round(rec_q / vend_q),
                    "mais_10_pontos_por_mes": round(0.10 * u * (rec_q / vend_q) / nm, -2),
                    "set_nov_2026": {"ocupacao": desemp["quartos_realizado_set_nov_2026"][q]["ocupacao"], "adr": desemp["quartos_realizado_set_nov_2026"][q]["adr"]}}
        rec_ano = sum(y["receita"] for y in mp)
        r["venda_direta_mais_2_5pct_diaria"] = round(0.025 * rec_ano / nm, -2)
        r["meta_media_mes"] = round(rec_ano / nm, -2)
        r["folga_menos_meta_media_mes"] = round(sum(x["folga"]["receita"] - x["meta"]["receita"] for x in ms if x["pousada"] == pz) / nm, -2)
        ALAVANCAS[f"{a}_{pz}"] = r

out = {"noites": noites, "faixas": faixas, "eventos": eventos, "metas": metas, "feriados_v2": feriados,
       "pisos": {"sem": PISO_SEM, "fds": PISO_FDS, "padrao": PADRAO,
                 "feriado_1000": {q: piso_feriado(q, 1000) for q in QUARTOS}, "feriado_800": {q: piso_feriado(q, 800) for q in QUARTOS},
                 "afrodite_fds_enviado": AFRO_FDS_ENV, "afrodite_horizonte": AFRO_HORIZONTE,
                 "base_mercado_noites": None},
       "base_mercado": {f"{p} {m}": v for (p, m), v in sorted(BASE_MERC.items())},
       "excluidas_da_base": EXCL_FAIXAS,
       "elasticidade": {"e_por_cenario": E_CEN, "calibracao": {f"{p} {m}": v for (p, m), v in CALIB.items()},
                        "adr_set_nov_por_tipo": {f"{p} {t}": round(v) for (p, t), v in ADR_SN.items()}},
       "revpar": {"medido_set_nov": {f"{p} {m}": v for (p, m), v in RP_MEDIDO.items()}, "melhor_mes_set_nov": RP_MAX_MEDIDO,
                  "media_set_nov": RP_MEDIA_SN, "efeito_genius1": round(GENIUS1_EF, 3),
                  "como": "limite da meta = melhor mês de set-nov × 1,125^(1−0,75) (efeito do Genius 1 pela mesma elasticidade da meta); base = média de set-nov × o mesmo efeito; folga = limite da meta +10% (o resto do Genius 1 e as campanhas). Nos meses cortados, a receita = limite × RevPAR do mercado do mês",
                  "limite": CAP_RP, "limite_base": CAP_RP_BASE, "limite_folga": {p: round(v * CAP_RP_CEN["folga"], 2) for p, v in CAP_RP.items()}},
       "sensibilidade": sens, "regua_dono": REGUA_DONO, "alavancas": ALAVANCAS,
       "eventos_divididos_por_dia": EVENTOS_DIVIDIDOS, "carteira_jan_27": CART_JAN,
       "peso_quarto_set_nov": {f"{q} {t}": v for (q, t), v in PESO.items()},
       "ocupacao_quarto_set_nov": {" ".join(map(str, k)): v for k, v in OCC_Q_SN.items()},
       "indice_ocupacao_set_nov": {"medido_na_base_limpa": IDX_MEDIDO, "v1": IDX_V1, "fds_com_a_letape_2026": IDX_COM_3FDS, "devolvidas_a_base_v3": EXCL_DEVOLVIDAS},
       "premissas": {"fator_publico": FATOR_PUBLICO, "fator_publico_skill": FATOR_PUBLICO_SKILL, "f_real": F_REAL,
                     "fator_real_skill": {"Recanto": Q["Q7"]["fator_real"], "Villa": Q["VK7"]["fator_real"]},
                     "fator_vitrine_semana": {k: fv_sem[k] for k in ("Recanto", "Villa")}, "fator_vitrine_fds": {k: fv_fds[k] for k in ("Recanto", "Villa")},
                     "cresc_preco_2028": CRESC_PRECO_2028, "g_mercado": G_MERCADO,
                     "msem": MSEM, "mfds": MFDS, "p50_sem_base": P50_SEM_BASE, "p50_fds_base": P50_FDS_BASE, "p50_reveillon": P50_REVEILLON,
                     "p50_natal": P50_NATAL, "pico_fds": PICO_FDS, "forma": FORMA, "pct": PCT, "idx": IDX, "cap": CAP, "occ_fer": OCC_FER,
                     "occ_pac": OCC_PAC, "rel_v2_substituido": REL_V2, "cenarios": CENARIOS, "e": E_CEN, "limite_revpar_cenario": CAP_RP_CEN}}
json.dump(out, open(f"{OUT}/modelo_saida.json", "w"), ensure_ascii=False, indent=1)
print("ok", len(noites), "noites", len(faixas), "faixas", len(eventos), "eventos", len(metas), "metas")
for k, v in sorted(CALIB.items()): print("calib", k, v)
print("RP medido", RP_MEDIDO, "cap", CAP_RP)
for (p, m), v in sorted(BASE_MERC.items()): print("base", p, m, v["sem"], v["sem_com_feriados"], v["fds"], v["fds_com_feriados"])
print("sens", json.dumps(sens, ensure_ascii=False))
print("regua", json.dumps(REGUA_DONO["por_ano"], ensure_ascii=False))
print("peso", {f"{q} {t}": v for (q, t), v in PESO.items()})
print("alav", json.dumps(ALAVANCAS, ensure_ascii=False))
print("divididos", EVENTOS_DIVIDIDOS)
print("IDX", IDX_MEDIDO)
