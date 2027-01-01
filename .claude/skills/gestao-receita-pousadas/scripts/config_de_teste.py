"""Config e ordens fixas para os testes (revisão de 16/11, Réveillon, 4ª verificação; noites de 19 a 23/11 fixas).

A operação do Réveillon 2026/27 (ordem dono-2026-11-16-reveillon-250k) muda o quartos.json real: o `aplicar-config` põe o
portão do 01→03 e as exceções das noites soltas em `regra_h_beds24.*_por_quarto`, e o `registrar` passa o `max` dos 6
quartos da lista a R$ 6.000. Os testes partem da config de ANTES dessas mudanças, para não ficarem vermelhos numa
operação prevista: em memória (`carregar`) e, nos testes de linha de comando, num arquivo temporário que substitui o
quartos.json de `comum` e do `reveillon_250k` (`quartos_em_arquivo`). Não é teste (o unittest só coleta test_*.py).

As noites de 19 a 23/11/2026 (Consciência Negra) estão em plena operação: em 16/11 o dono liberou a quinta 19/11 (o
quartos.json real passou o feriado a 20/11) e mandou lotar as duas pousadas, com ordens novas por data e `noites_fora` nas
ordens que elas substituem (inclusive as mudanças manuais de 15/11, que congelavam 19 a 22/11). Os testes conferem regras
nessas noites com o estado de ANTES, numa cópia fixa que não depende do que a operação ainda vai mudar:
  - feriado (`neutra`): a entrada inteira de FERIADOS_FIXOS no lugar de toda entrada do arquivo que encosta no período
    dela (casada pelo período, não pelo nome; o ano seguinte não é tocado);
  - ordens (`carregar_ordens` / `ordens_fixas`): sem as ordens por data (TIPOS_POR_DATA) que cobrem a janela e entraram
    no arquivo a partir do corte (CORTE_ORDENS, a ordem de lotar), e com as `noites_fora` da janela como estavam no
    corte (NOITES_FORA_FIXAS), seja qual for o motivo; fora da janela, as ordens ficam como no arquivo. As regras do dono
    (tipo `regra`, `restricao`, `acompanhamento`) ficam como no arquivo: são lógica aplicada por script, que os testes
    conferem como está.
"""

from __future__ import annotations

import contextlib
import copy
import json
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import comum
import ordens as _ordens
from comum import carregar_quartos

# chaves que a operação do Réveillon grava em parametros.regra_h_beds24 (portão e exceções, por quarto)
CHAVES_OPERACAO = ("override_por_data_por_quarto", "estadia_minima_por_data_por_quarto",
                   "override_por_data_por_quarto_motivo")

# bases fixas dos testes: as de 07/12/2026, antes da troca pela tela do dono em 08/12 (nota_base_2026_12_08) e da P10 de
# 10/12 (Panorâmica II R$ 940 -> R$ 995). Os cenários dos testes foram escritos com estas bases (preço = base x (1 + %/100));
# com a base real, todo percentual esperado muda. A referência semanal (limite de 15% por semana do anúncio) volta junto.
BASES_FIXAS = {"Q7": 1173, "Double": 1480, "Afrodite": 2000, "Q2": 1590, "VK7": 1480, "Balcony": 1270, "VK2": 1270}

# feriados fixos dos testes: a entrada inteira, como no quartos.json antes de 16/11 (Consciência Negra de 19 a 21/11)
FERIADOS_FIXOS = (
    {"nome": "Consciência Negra", "inicio": "2026-11-19", "fim": "2026-11-21", "piso_real": None,
     "nota": "Piso real R$ 800 (não o padrão de R$ 1.000): decidido em 10/10 com o mercado a 23% a 36 dias e o Recanto já "
             "acima da mediana com hidro; rever na rotina completa de 20/10 (D-30)."},
)

# janela fixa das ordens (19 a 23/11/2026) e o corte: o registro da ordem de lotar (16/11 17:25 BRT); as ordens por data
# que entraram a partir dele e cobrem a janela ficam fora da cópia dos testes
JANELA = tuple((date(2026, 11, 19) + timedelta(days=i)).isoformat() for i in range(5))
CORTE_ORDENS = datetime(2026, 11, 16, 20, 25, tzinfo=timezone.utc)
TIPOS_POR_DATA = ("preco_por_data", "piso_por_data", "alvo_por_data", "manual")
# `noites_fora` dentro da janela no corte (ordens_dono.json de 0e44f8f); todas as outras ordens cobriam a janela inteira
NOITES_FORA_FIXAS = {
    "dono-2026-11-01-villa-base-mercado": {q: ["2026-11-22", "2026-11-23"] for q in ("VK7", "VK2", "Balcony")},
    "dono-2026-11-03-recanto-semana-hidro-1122": {q: ["2026-11-22"] for q in ("Q7", "Q2", "Double")},
    "dono-2026-11-03-recanto-semana-hidro-1123": {q: ["2026-11-23"] for q in ("Q7", "Q2", "Double")},
}


def _sobrepoe(p: dict, f: dict) -> bool:
    """A entrada de feriado `p` encosta no período de `f` (algum dia em comum)."""
    try:
        return comum.data(p["inicio"]) <= comum.data(f["fim"]) and comum.data(p.get("fim") or p["inicio"]) >= \
            comum.data(f["inicio"])
    except (KeyError, TypeError, ValueError):
        return False


def feriados_fixos(feriados: list) -> list:
    """Os feriados com as entradas de FERIADOS_FIXOS no lugar das que encostam no período delas (por período, não por
    nome: renomear, encurtar ou apagar a entrada real não muda o teste; a do ano seguinte, de mesmo nome, fica), em
    ordem de início. Devolve uma lista nova."""
    out = list(feriados or [])
    for f in FERIADOS_FIXOS:
        out = [p for p in out if not _sobrepoe(p, f)]
        pos = next((i for i, p in enumerate(out) if str(p.get("inicio", "")) > f["inicio"]), len(out))
        out.insert(pos, copy.deepcopy(f))
    return out


# 22/12: o dono liberou 1 diária em 23 e 24/12/2026 (ordem dono-2026-12-22-natal-uma-diaria). Os testes conferem a lógica
# do pacote de Natal com a regra de 30/11: mínima 2 e 24/12 com entrada aberta e saída fechada.
NATAL_30_11 = {"chegadas": ["2026-12-23", "2026-12-24", "2026-12-25"], "saidas": ["2026-12-25", "2026-12-26", "2026-12-27"],
               "estadias": [["2026-12-23", "2026-12-25"], ["2026-12-23", "2026-12-26"], ["2026-12-24", "2026-12-26"],
                            ["2026-12-25", "2026-12-27"], ["2026-12-22", "2026-12-25"], ["2026-12-24", "2026-12-27"]]}


def _natal_com_minimo_2(cfg: dict, rh: dict) -> None:
    """Volta 23 e 24/12/2026 à regra de 30/11 na cópia dos testes. Muda `cfg` e `rh`."""
    if "2026-12-24" in (rh.get("estadia_minima_por_data") or {}):
        rh["estadia_minima_por_data"].update({"2026-12-23": 2, "2026-12-24": 2})
        rh["override_por_data"]["2026-12-24"] = "noCheckOut"
    for f in cfg.get("feriados") or []:
        if f.get("inicio") == "2026-12-23" and f.get("pacote"):
            f["estadia_minima"] = 2
            f["pacote"] = copy.deepcopy(NATAL_30_11)


def neutra(cfg: dict) -> dict:
    """A config sem o que a operação do Réveillon muda: sem os `*_por_quarto` do portão e das exceções e com o `max`
    dos quartos da lista do máximo do anúncio no teto de fora (R$ 5.000, o de antes do `registrar`); com os feriados
    fixos dos testes (feriados_fixos: Consciência Negra de 19 a 21/11); e com as bases de 07/12 (BASES_FIXAS), também
    na referência semanal. Muda e devolve `cfg` (com por_curto e por_id
    refeitos, quando ela os tinha)."""
    rh = (cfg.get("parametros") or {}).get("regra_h_beds24") or {}
    for k in CHAVES_OPERACAO:
        rh.pop(k, None)
    # 23/12: o dono mandou manter 26/12 fechado (dono-2026-12-23-26-12-fechado); os testes do mecanismo de sábado de
    # festa aberto partem do estado de 02/11. O fechado tem teste próprio (test_calendario_sabado.TestFestaFechada)
    for sab in ("2027-01-09", "2027-01-16"):  # fins de semana soltos pelo Ritmo e pela ordem do Recanto (01/01/2027)
        for chave in ("sabados_excecao", "sabados_excecao_por_quarto"):
            (rh.get(chave) or {}).pop(sab, None)
    if "2026-12-26" in (rh.get("sabados_excecao") or {}):
        rh["sabados_excecao"]["2026-12-26"] = "none"
        rh.pop("sabados_excecao_por_quarto", None)
    lim = (cfg.get("parametros") or {}).get("maximo_anuncio_por_noite") or {}
    if lim.get("teto_fora") is not None:
        for q in cfg.get("quartos") or []:
            if q.get("curto") in (lim.get("quartos") or []):
                q["max"] = int(lim["teto_fora"])
    cfg["feriados"] = feriados_fixos(cfg.get("feriados"))
    _natal_com_minimo_2(cfg, rh)
    # 31/12: 1 noite de domingo a quinta em janeiro (dono-2026-12-31-ritmo-janeiro) é operação; os testes conferem a regra geral
    ((cfg.get("parametros") or {}).get("estadia_por_dia_chegada") or {}).pop("por_periodo", None)
    # 18/12: exceções ao limite de segurança da operação (as que citam `ordem_id`, como a da suíte de entrada de
    # janeiro) não entram nos testes, que conferem a lógica com o limite normal; as antigas, sem ordem_id, ficam
    ls = cfg.get("limites_seguranca") or {}
    if isinstance(ls.get("excecoes_dono"), list):
        ls["excecoes_dono"] = [e for e in ls["excecoes_dono"] if not e.get("ordem_id")]
    for q in cfg.get("quartos") or []:
        if q.get("curto") in BASES_FIXAS:
            q["base"] = BASES_FIXAS[q["curto"]]
    ref = ((cfg.get("referencia_semanal") or {}).get("valores") or {})
    for k, b in BASES_FIXAS.items():
        if isinstance(ref.get(k), dict):
            ref[k]["base"] = b
    if "por_curto" in cfg:
        cfg["por_curto"] = {q["curto"]: q for q in cfg["quartos"]}
        cfg["por_id"] = {q["id"]: q for q in cfg["quartos"]}
    return cfg


def carregar() -> dict:
    """carregar_quartos() do arquivo real, neutralizada."""
    return neutra(carregar_quartos())


def bruta() -> dict:
    """A config neutra como está no arquivo (sem por_curto e por_id)."""
    c = carregar()
    return {k: v for k, v in copy.deepcopy(c).items() if k not in ("por_curto", "por_id")}


def registrada_em(o: dict) -> datetime:
    """Quando a ordem entrou no arquivo: `criada_em`; sem ela, o fim do dia (BRT) de `data` (o `ordens.py manual` não
    grava a hora); sem as duas, o futuro."""
    t = o.get("criada_em")
    if t:
        try:
            m = datetime.fromisoformat(str(t).strip().replace("Z", "+00:00"))
            return m if m.tzinfo else m.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    try:
        d = date.fromisoformat(str(o.get("data"))[:10])
    except ValueError:
        return datetime.max.replace(tzinfo=timezone.utc)
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(days=1, hours=3)


def cobre_janela(o: dict) -> bool:
    """O período da ordem (e as `noites`, quando ela as lista) tem alguma noite da JANELA."""
    if not (str(o.get("de") or "") <= JANELA[-1] and str(o.get("ate") or "9999") >= JANELA[0]):
        return False
    return not o.get("noites") or any(n in JANELA for n in o["noites"])


def _fixar_noites_fora(o: dict) -> None:
    """`noites_fora` da ordem com as noites da JANELA como no corte (NOITES_FORA_FIXAS) e as de fora dela como no
    arquivo; sem noite nenhuma, sai a chave (e o motivo). Muda `o`."""
    nf = o.get("noites_fora")
    fixo = NOITES_FORA_FIXAS.get(o.get("id")) or {}
    if not nf and not fixo:
        return
    if isinstance(nf, list) and not fixo:
        resto = [n for n in nf if n not in JANELA]
    else:
        if isinstance(nf, list):   # lista (todos os quartos da ordem) numa ordem com noites fixas por quarto
            nf = {q: list(nf) for q in o.get("quartos") or []}
        nf = nf or {}
        resto = {}
        for q in list(nf) + [q for q in fixo if q not in nf]:
            ns = [n for n in nf.get(q) or [] if n not in JANELA]
            if q in fixo:
                ns = sorted(set(ns) | set(fixo[q]))
            if ns:
                resto[q] = ns
    if resto:
        o["noites_fora"] = resto
    else:
        o.pop("noites_fora", None)
        o.pop("noites_fora_motivo", None)


# 11/12: retrato das ordens dos testes antes de 05/12/2026 19:00 BRT. Os cenários do test_aplique_tudo (escritos até
# 01/12) quebraram em 05/12 com a ordem de lotar (a Balcony de 14/12 saiu do motor) e as outras suítes, em 08 e 10/12,
# com as ordens novas. As ordens registradas a partir deste corte (05/12 lotar 10 dias e três sins; 07/12 Moinhos da
# semana; 08/12 fim de semana do Recanto, base nova e Balcony flutua; 10/12 plano e degraus de janeiro) ficam fora da
# cópia dos testes, e o passo do Natal do Recanto aplicado depois do corte volta a "não aplicado". Nenhum teste cita essas
# ordens; as reais não mudam.
CORTE_DEZ = datetime(2026, 12, 5, 22, 0, tzinfo=timezone.utc)
ORDEM_NATAL = "dono-2026-11-30-natal-recanto-dois-passos"


def _natal_antes_do_corte(o: dict) -> None:
    """Tira de `o` (cópia) o registro `aplicado` dos passos aplicados a partir de CORTE_DEZ. Muda `o`."""
    for p in o.get("passos") or []:
        ap = p.get("aplicado") or {}
        try:
            em = datetime.fromisoformat(str(ap.get("em")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if (em if em.tzinfo else em.replace(tzinfo=timezone.utc)) >= CORTE_DEZ:
            p.pop("aplicado", None)


# 10/12: a P1 da análise de janeiro (ordem dono-2026-12-10-plano-janeiro) mudou a ordem do Réveillon (alvo público do fim
# de semana 01-02/01 do Recanto, pisos do período, travas do validador e linhas de descida do bloco fds) e registrou o
# "antes" em `alteracoes`. Os cenários do test_reveillon_250k foram escritos com a ordem de antes: a cópia dos testes
# volta a ela. A ordem real não muda.
ORDEM_REVEILLON = "dono-2026-11-16-reveillon-250k"


def _reveillon_antes_da_p1(o: dict) -> None:
    """Desfaz em `o` (cópia) as alterações registradas em `alteracoes` pela ordem do plano de janeiro (P1) e, desde
    12/12, pela do Réveillon só nos últimos 10 dias (descida desligada: `max_degraus` volta ao de antes). Desde 21/12,
    as `noites_fora` (as 4 noites do Recanto passaram à ordem dono-2026-12-21-reveillon-recanto) também saem. Muda `o`."""
    o.pop("noites_fora", None)
    for alt in reversed(o.get("alteracoes") or []):
        if alt.get("ordem") == "dono-2026-12-12-reveillon-ultimos-10-dias":
            if "max_degraus" in (alt.get("antes") or {}):
                o.setdefault("descida", {})["max_degraus"] = alt["antes"]["max_degraus"]
            continue
        if alt.get("ordem") != "dono-2026-12-10-plano-janeiro":
            continue
        a = alt.get("antes") or {}
        if a.get("fds_publico"):
            o.setdefault("alvos", {}).setdefault("fds_publico", {}).update(a["fds_publico"])
        if a.get("pisos"):
            o.setdefault("pisos_periodo", {}).setdefault("fds_publico", {}).update(a["pisos"])
        if a.get("restricoes_piso_periodo_fds_publico"):
            (o.setdefault("restricoes", {}).setdefault("piso_periodo", {}).setdefault("fds_publico", {})
             .update(a["restricoes_piso_periodo_fds_publico"]))
        if a.get("linhas_fds"):
            o.setdefault("descida", {}).setdefault("linhas", {})["fds"] = [list(x) for x in a["linhas_fds"]]


def ordens_fixas(ordens: dict) -> dict:
    """As ordens ({id: ordem}) com as noites de 19 a 23/11 como estavam no corte: sem as ordens por data
    (TIPOS_POR_DATA) que cobrem a janela e entraram no arquivo a partir de CORTE_ORDENS (qualquer id) e com as
    `noites_fora` da janela de NOITES_FORA_FIXAS (qualquer motivo). Desde 11/12, também sem as ordens registradas a
    partir de CORTE_DEZ (05/12 19:00 BRT), com a do Réveillon antes da P1 e a do Natal sem os passos aplicados depois. Assim as mudanças manuais de 15/11 voltam a congelar
    19 a 22/11 e as ordens por data substituídas voltam a valer. Devolve uma cópia (não muda `ordens`)."""
    out = {}
    for k, o in ordens.items():
        if o.get("tipo") in TIPOS_POR_DATA and cobre_janela(o) and registrada_em(o) >= CORTE_ORDENS:
            continue
        if registrada_em(o) >= CORTE_DEZ:
            continue
        o = copy.deepcopy(o)
        _fixar_noites_fora(o)
        if k == ORDEM_REVEILLON:
            _reveillon_antes_da_p1(o)
        if k == ORDEM_NATAL:
            _natal_antes_do_corte(o)
        out[k] = o
    return out


def carregar_ordens(caminho: Path | str | None = None) -> dict:
    """ordens.carregar_ordens() do arquivo real (ou de `caminho`), com a janela de 19 a 23/11 fixa (ordens_fixas)."""
    return ordens_fixas(_ordens.carregar_ordens(caminho))


@contextlib.contextmanager
def quartos_em_arquivo(cfg_bruta: dict | None = None):
    """Um quartos.json temporário (a config neutra, ou `cfg_bruta`) no lugar do real em `comum` e no `reveillon_250k`
    (quando importado): os comandos de linha de comando leem e gravam nele. Devolve o caminho."""
    import sys
    with tempfile.TemporaryDirectory() as d:
        arq = Path(d) / "quartos.json"
        arq.write_text(json.dumps(cfg_bruta if cfg_bruta is not None else bruta(), ensure_ascii=False, indent=1),
                       encoding="utf-8")
        with contextlib.ExitStack() as pilha:
            pilha.enter_context(mock.patch.object(comum, "ARQ_QUARTOS", arq))
            mod = sys.modules.get("reveillon_250k")
            if mod is not None:
                pilha.enter_context(mock.patch.object(mod, "ARQ_QUARTOS", arq))
            yield arq


@contextlib.contextmanager
def ordens_em_arquivo(ordens: dict | None = None):
    """Um ordens_dono.json temporário (as ordens fixas dos testes, ou `ordens`) no lugar do real em `ordens` e no `pace`
    (quando importado; o --ordens dele tem por padrão o ARQ_ORDENS do módulo): os comandos de linha de comando (pace.py,
    validar_plano.py) leem as ordens dele. Devolve o caminho."""
    import sys
    with tempfile.TemporaryDirectory() as d:
        arq = Path(d) / "ordens_dono.json"
        lst = list((ordens if ordens is not None else carregar_ordens()).values())
        arq.write_text(json.dumps({"ordens": lst}, ensure_ascii=False, indent=1), encoding="utf-8")
        with contextlib.ExitStack() as pilha:
            pilha.enter_context(mock.patch.object(_ordens, "ARQ_ORDENS", arq))
            for nome in ("pace", "validar_plano", "calendario_12m"):
                mod = sys.modules.get(nome)
                if mod is not None and hasattr(mod, "ARQ_ORDENS"):
                    pilha.enter_context(mock.patch.object(mod, "ARQ_ORDENS", arq))
            yield arq

