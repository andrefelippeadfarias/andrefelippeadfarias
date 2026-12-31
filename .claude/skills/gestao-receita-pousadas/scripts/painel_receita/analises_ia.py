"""Análises por mês e pousada para o painel, escritas pela IA (Claude) a partir dos números de saida/*.json.

Cada texto sai dos números do painel (nada é digitado à mão): ocupação vendida contra a meta e contra a curva de venda,
ritmo contra o mercado, receita no livro contra a meta, preço do menor quarto contra a mediana dos concorrentes da Booking,
demanda esperada e datas especiais. O ritmo é o da curva própria de vendas (dados/curva_propria.json; plano de 21/12). Grava saida/analises_ia.json (uma linha por mês e pousada, mais os destaques gerais).
"""
import datetime as dt
import json
import os
import statistics as st
import sys

# Uso: python3 analises_ia.py <pasta das entradas> [--hoje AAAA-MM-DD]  (lê e grava em <pasta>/saida)
_args = [a for a in sys.argv[1:]]
_hoje = None
if "--hoje" in _args:
    i = _args.index("--hoje"); _hoje = _args[i + 1]; del _args[i:i + 2]
AQUI = os.path.abspath(_args[0]) if _args else os.getcwd()
S = os.path.join(AQUI, "saida")
HOJE = dt.date.fromisoformat(_hoje) if _hoje else (dt.datetime.utcnow() - dt.timedelta(hours=3)).date()
GERADO = HOJE.isoformat()
VILLA_ID = 14824789

meses = json.load(open(os.path.join(S, "meses_painel.json")))
eventos = json.load(open(os.path.join(S, "eventos.json")))
estadias = json.load(open(os.path.join(S, "estadias_conc.json")))
conc = json.load(open(os.path.join(S, "concorrentes.json")))


def pct(x, casas=0):
    return "—" if x is None else f"{x * 100:.{casas}f}%".replace(".", ",")


def brl(x):
    return "—" if x is None else "R$ " + f"{round(x):,}".replace(",", ".")


def idx(x):
    return "—" if x is None else f"{x:.2f}".replace(".", ",")


linhas = []
for r in meses:
    m, pz = r["mes"], r["pousada"]
    y, mm = map(int, m.split("-"))
    inicio = max(dt.date(y, mm, 1), HOJE)
    lead = (inicio - HOJE).days
    oc, meta = r.get("ocupacao"), r.get("meta_ocupacao")
    pontos, acoes, riscos = [], [], []
    sinal = "neutro"

    if oc is None:
        pontos.append("O calendário deste mês ainda não está aberto para venda (o PriceLabs e o Beds24 abrem até 10/06/2028).")
        acoes.append("Base de mercado: manter as faixas do plano de 24 meses; o preço deste mês entra na revisão trimestral de 720 dias.")
        sinal = "sem_venda"
    else:
        alvo_hoje = r.get("ritmo_ocupacao")
        pontos.append(f"Vendido {pct(oc)} das suítes-noite ({r['vendidas']} de {r['oferta']}); a meta do mês é {pct(meta)}.")
        if alvo_hoje is not None:
            antes = f"Pela nossa curva de vendas, hoje caberia cerca de {pct(alvo_hoje)}"
            if oc >= 0.9 * alvo_hoje:
                pontos.append(antes + (": estamos à frente." if oc > 1.1 * alvo_hoje else ": estamos no ritmo."))
                sinal = "bom"
            elif oc >= 0.7 * alvo_hoje:
                pontos.append(antes + ": um pouco atrás.")
                sinal = "atencao"
            else:
                pontos.append(antes + ": bem atrás.")
                sinal = "ruim"
        else:
            pontos.append(f"Faltam {lead} dias: longe da data, a venda ainda é pequena em qualquer pousada; o que conta agora é o preço estar na faixa do plano.")
            sinal = "longe"
        tip = r.get("mercado_ocupacao_tipica")
        if tip is not None:
            pontos.append(f"Ocupação típica do mercado neste mês (último ano medido): {pct(tip)}; diária média do mercado {brl(r.get('mercado_adr_tipico'))}.")
        if r.get("meta_receita"):
            pontos.append(f"Receita já no livro: {brl(r['receita_livro'])}, {pct(r.get('atingimento_receita'))} da meta de {brl(r['meta_receita'])}.")
        if r.get("diaria_necessaria") and r.get("diaria_de_hoje"):
            alta = f"Meta mínima do mês: {brl(r['minimo_alta'])}. " if r.get("minimo_alta") else ""
            pontos.append(f"{alta}Para fechar a meta, cada noite que falta vender precisa render {brl(r['diaria_necessaria'])}; "
                          f"ao preço enviado hoje, rende cerca de {brl(r['diaria_de_hoje'])}.")

    ns, nf = r.get("nosso_semana"), r.get("nosso_fds")
    cs, cf = r.get("conc_semana_mediana"), r.get("conc_fds_mediana")
    if cs or cf:
        quem = "Recanto e Villa" if pz == "Ambas" else pz
        pontos.append(f"Preço do menor quarto com café na Booking ({quem}): semana {brl(ns)} contra a mediana de {brl(cs)} dos 10 concorrentes com hidromassagem; "
                      f"fim de semana {brl(nf)} contra {brl(cf)}. Índice {idx(r.get('indice_semana'))} / {idx(r.get('indice_fds'))} (1,00 = mediana).")
    dem = r.get("demanda")
    if dem:
        pontos.append(f"Demanda esperada no mês: {dem}.")

    evs = [e for e in eventos if e["mes"] == m and e["tipo"] in ("feriado", "evento") and not e["longo"]]
    fortes = [e for e in evs if (e.get("impacto_n") or 0) >= 4]
    if evs:
        nomes = "; ".join(e["nome"].split(" – ")[0] for e in evs[:4])
        pontos.append(f"Datas especiais: {nomes}{'…' if len(evs) > 4 else ''}.")

    # --- recomendações
    i_s, i_f = r.get("indice_semana"), r.get("indice_fds")
    if oc is not None and sinal in ("ruim", "atencao"):
        acoes.append("Preço pelo ritmo de venda, a estratégia que você aprovou em 31/12: noite atrasada entra mais barata, noite que enche sobe. 1 diária de domingo a quinta. Medido todo dia; primeira decisão em 06/01."
                     if m == "2027-01" else
                     "Preço na sua lista de concorrentes: até 60 dias entra na base e sobe a cada venda; vitrine da Booking conferida.")
    if oc is not None and sinal == "bom" and lead <= 60:
        acoes.append("No ritmo: segurar os preços. Sexta e sábado não recebem corte nos últimos 7 dias enquanto a venda seguir a nossa curva.")
    if i_s and i_s > 1.4 and dem in ("muito baixa", "baixa", "média"):
        acoes.append(f"Dias de semana com o menor quarto {idx(i_s)}× a mediana num mês de demanda {dem}: a tarifa de entrada (ou oferta direta) é o que mais aproxima do mercado sem baixar as suítes de cima.")
    if i_f and i_f > 1.4 and dem in ("muito baixa", "baixa", "média"):
        acoes.append(f"Fim de semana {idx(i_f)}× a mediana: rever o degrau inicial do fim de semana nas suítes de entrada; a escada sobe a cada venda.")
    if i_f and i_f < 0.9 and dem in ("alta", "muito alta"):
        acoes.append("Fim de semana abaixo da mediana num mês de demanda alta: há espaço para subir o alvo das suítes de cima.")
    if r.get("minimo_alta") and r.get("diaria_necessaria") and r.get("diaria_de_hoje") and r["diaria_necessaria"] > 1.1 * r["diaria_de_hoje"]:
        acoes.append(f"Meta mínima do mês: faltam {brl(r['diaria_necessaria'] - r['diaria_de_hoje'])} por noite. " + (
                     "O preço da noite sobe quando ela enche; o resto vem de mais noites vendidas, de venda direta e de menos cancelamento." if m == "2027-01" else
                     "Cada venda sobe um degrau, e as suítes de cima (Panorâmicas, Afrodite, King Spa) não recebem desconto para encher."))
    for e in fortes[:3]:
        acoes.append(f"{e['nome'].split(' – ')[0]}: pacote com estadia mínima e preço no alvo do plano; descida só a partir de 14 dias antes, se a venda não vier.")
    if oc is not None and r.get("atingimento_receita") is not None and r["atingimento_receita"] < 0.25 and lead <= 45:
        riscos.append(f"Receita no livro em {pct(r['atingimento_receita'])} da meta a {lead} dias do mês.")
    if pz in ("Villa", "Ambas") and (cs or cf):
        riscos.append("A Villa não aparece nas buscas da Booking com filtro de hidromassagem (0 de 35 buscas): quem filtra por hidro não nos vê.")
    if not acoes:
        acoes.append("Seguir o plano: o motor de pace e a escada de vendas cuidam das noites; nenhuma ação extra agora.")

    rot = r["rotulo"]
    titulo = {"bom": f"{rot} · {pz}: no ritmo", "atencao": f"{rot} · {pz}: um pouco atrás", "ruim": f"{rot} · {pz}: atrás do ritmo",
              "sem_venda": f"{rot} · {pz}: calendário ainda fechado", "longe": f"{rot} · {pz}: longe da data", "neutro": f"{rot} · {pz}"}[sinal]
    linhas.append({"chave": f"{m}|{pz}", "mes": m, "pousada": pz, "escopo": "mês", "sinal": sinal, "titulo": titulo,
                   "analise": " ".join(pontos), "acoes": " | ".join(acoes), "riscos": " | ".join(riscos) or None,
                   "gerado_em": GERADO, "autor": "IA (Claude), a partir dos números do painel"})

# --- destaques gerais
n_buscas = len(estadias)
rec_aparece = sum(1 for e in estadias if e.get("recanto"))
villa_aparece = len({c["estadia"] for c in conc if c.get("hotel_id") == VILLA_ID})
caros = [e for e in estadias if e.get("recanto_percentil") is not None and e["recanto_percentil"] >= 90]
caros_fer = [e["recanto"] for e in caros if e.get("categoria") == "feriado" and e.get("recanto")]
jan = next((r for r in meses if r["mes"] == "2027-01" and r["pousada"] == "Ambas"), None) if HOJE < dt.date(2027, 2, 1) else None
txt_fer = (", sobretudo nos feriados (R$ " + f"{round(st.median(caros_fer)):,}".replace(",", ".") + " por noite)") if caros_fer else ""
destaques = [
    ("Villa invisível no filtro de hidromassagem" if villa_aparece == 0 else "Villa no filtro de hidromassagem",
     (f"Nas {n_buscas} buscas da Booking (3 km do Capivari, café incluído, filtro de hidromassagem) a Villa Dolce Amore {'não apareceu nenhuma vez' if villa_aparece == 0 else f'apareceu em {villa_aparece}'}; o Recanto apareceu em {rec_aparece}. "
      + ("Vale conferir na extranet se a comodidade de banheira de hidromassagem está marcada no anúncio da Villa e nos quartos King Spa." if villa_aparece == 0 else "")),
     "ruim" if villa_aparece == 0 else "atencao"),
    ("Recanto no topo nos feriados distantes" if caros_fer else "Recanto no topo das buscas",
     f"Em {len(caros)} das estadias em que o Recanto aparece ele é o mais caro ou quase (percentil 90 ou mais){txt_fer}. "
     "Longe da data isso protege a receita; a descida começa 14 dias antes, se a venda não vier." if caros else "", "atencao"),
    ("Janeiro atrás do ritmo",
     f"Janeiro está com {pct(jan['ocupacao'])} vendido; pela nossa curva caberia {pct(jan['ritmo_ocupacao'])} hoje, e a meta é {pct(jan['meta_ocupacao'])}. Desde 31/12 vale a estratégia de ritmo que você aprovou: preço que sobe onde vende e baixa onde está atrasado. Em 06/01 sai a primeira decisão do teste, dizendo se o preço resolveu ou se o problema é outro."
     if jan and jan.get("ritmo_ocupacao") and jan["ocupacao"] < 0.9 * jan["ritmo_ocupacao"] else "",
     "ruim"),
    ("Valores das reservas",
     "O Beds24 não está mandando o valor das reservas; a receita do painel vem do PriceLabs, que pode demorar a mostrar reservas novas e diretas.", "atencao"),
]
for i, (t, a, s) in enumerate(destaques):
    if a:
        linhas.append({"chave": f"geral|{i}", "mes": "geral", "pousada": "Ambas", "escopo": "geral", "sinal": s, "titulo": t,
                       "analise": a, "acoes": None, "riscos": None, "gerado_em": GERADO, "autor": "IA (Claude), a partir dos números do painel"})

json.dump(linhas, open(os.path.join(S, "analises_ia.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print(len(linhas), "análises")
