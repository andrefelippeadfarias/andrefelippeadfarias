"""Monta o instantâneo que o vigia publica para o painel (docs/painel.md, seção 4).

`montar` lê só o que o vigia já tem: o retrato, o estado, os diários, a fila e o cérebro (o
`disponivel()` dele tem cache). Não chama rede nem comando do sistema. Toda string que sai passa
por `higiene.limpar`; texto do invasor passa antes por `higiene.mascarar_segredos` e é cortado em
`contrato.MAX_HOSTIL`. O resultado é conferido com `contrato.conferir_instantaneo`.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import timedelta

import guardiao
from guardiao import comandos, higiene, ia, modelos, principal, tempo
from guardiao.estado import Armazem
from guardiao.painel import contrato
from guardiao.vigia import linha_de_base

LIMITE = higiene.LIMITE_SEGURO  # textos não hostis: 2000 caracteres não cortam um caminho legítimo
LIMITE_CHAVE = 255
DIA_S = 86400
LIDOS_DIARIO = 2000
VERSAO_ARQUIVOS = 1
OMITIDO = "(omitido)"
DESCONHECIDO = "detector desconhecido"
BOOT_DESCONHECIDO = "desconhecido"
TITULOS_DE_REGISTRO = {
    "modo": "Modo mudado", "base_aprovada": "Linha de base aprovada", "disjuntor": "Disjuntor acionado",
    "retomada": "Guardião retomado", "config": "Configuração aplicada", "painel": "Painel",
}
REGISTROS_CONTADOS = ("faria", "feito", "negado", "falhou")


# -- texto -------------------------------------------------------------------------------
def texto_hostil(valor) -> str:
    """Texto do invasor pronto para o navegador: segredos mascarados, sem controles, até MAX_HOSTIL."""
    return higiene.limpar(higiene.mascarar_segredos(str(valor)), contrato.MAX_HOSTIL)


def _texto(valor, limite: int = LIMITE) -> str:
    return higiene.limpar("" if valor is None else valor, limite)


def _limpo(valor, resto: int = 4):
    """Cópia só com tipos de JSON e textos limpos. Aninhamento além de `resto` vira texto."""
    if isinstance(valor, str):
        return _texto(valor)
    if valor is None or isinstance(valor, bool) or isinstance(valor, int):
        return valor
    if isinstance(valor, float):
        return valor if math.isfinite(valor) else None
    if isinstance(valor, (dict, list, tuple)) and resto <= 0:
        try:
            return _texto(modelos.canonico(valor))
        except (TypeError, ValueError):
            return ""
    if isinstance(valor, dict):
        return {_texto(k, LIMITE_CHAVE): _limpo(v, resto - 1) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_limpo(v, resto - 1) for v in valor]
    return _texto(str(valor))


def _instante(valor):
    """O instante na forma canônica, ou None."""
    return valor if tempo.valido(valor) else None


def _int(valor, padrao=0):
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else padrao


def _secao(est, nome) -> dict:
    valor = est.get(nome) if isinstance(est, dict) else None
    return valor if isinstance(valor, dict) else {}


def _titulo_detector(detector) -> str:
    try:
        return modelos.do_catalogo("detectores", detector)["titulo"]
    except Exception:  # noqa: BLE001 - detector que não existe mais
        return DESCONHECIDO


def _titulo_acao(tipo):
    try:
        return modelos.do_catalogo("acoes", tipo)["titulo"]
    except Exception:  # noqa: BLE001 - tipo fora do catálogo
        return None


# -- o anel de eventos -------------------------------------------------------------------
def _decisao(decisao) -> dict | None:
    """{gravidade_final, origem, acoes (tipos), aviso} de uma Decisao ou do dict do diário."""
    if decisao is None:
        return None
    d = modelos.descongelar(decisao.para_dict()) if isinstance(decisao, modelos.Decisao) else decisao
    if not isinstance(d, dict) or d.get("gravidade_final") not in modelos.GRAVIDADES:
        return None
    acoes = d.get("acoes") if isinstance(d.get("acoes"), list) else []
    tipos = [a.get("tipo") for a in acoes if isinstance(a, dict) and isinstance(a.get("tipo"), str)]
    return {"gravidade_final": d["gravidade_final"], "origem": _texto(d.get("origem")),
            "acoes": [_texto(t) for t in tipos], "aviso": _texto(d.get("aviso"))}


class AnelDeEventos:
    """Os eventos deste período de execução, com o texto do invasor, e os do diário depois de um reinício."""

    def __init__(self, maximo: int = contrato.MAX_EVENTOS):
        self.maximo = max(1, int(maximo))
        self._itens: dict = {}   # id -> item (dict) na ordem de chegada

    def _guardar(self, ident, item) -> None:
        self._itens.pop(ident, None)
        self._itens[ident] = item
        while len(self._itens) > self.maximo:
            mais_velho = min(self._itens, key=lambda i: self._itens[i]["quando"])
            del self._itens[mais_velho]

    def registrar(self, evento, decisao=None) -> None:
        """Guarda (ou atualiza) um modelos.Evento, com a decisão quando houver."""
        if not isinstance(evento, modelos.Evento):
            return
        anterior = self._itens.get(evento.id)
        resumo = _decisao(decisao)
        if resumo is None and anterior is not None:
            resumo = anterior["decisao"]
        self._guardar(evento.id, {
            "id": evento.id, "detector": evento.detector, "quando": evento.quando, "gravidade": evento.gravidade,
            "entidade": modelos.descongelar(evento.entidade), "resumo": modelos.descongelar(evento.resumo),
            "hostil": {str(k): str(v) for k, v in evento.hostil.items()}, "do_diario": False, "decisao": resumo})

    def carregar_do_diario(self, registros) -> None:
        """Eventos e decisões do diário de eventos (sem texto do invasor). Não sobrescreve o que já há."""
        novos: dict = {}
        for reg in registros or ():
            if not isinstance(reg, dict) or not isinstance(reg.get("depois"), dict):
                continue
            d = reg["depois"]
            if reg.get("registro") == "evento":
                ident = d.get("id")
                if not isinstance(ident, str) or ident in self._itens or not tempo.valido(d.get("quando")) \
                        or d.get("gravidade") not in modelos.GRAVIDADES or not isinstance(d.get("detector"), str):
                    continue
                novos[ident] = {
                    "id": ident, "detector": d["detector"], "quando": d["quando"], "gravidade": d["gravidade"],
                    "entidade": d.get("entidade") if isinstance(d.get("entidade"), dict) else {},
                    "resumo": d.get("resumo") if isinstance(d.get("resumo"), dict) else {},
                    "hostil": {}, "do_diario": True, "decisao": novos.get(ident, {}).get("decisao")}
            elif reg.get("registro") == "decisao" and d.get("evento") in novos:
                resumo = _decisao(d)
                if resumo is not None:
                    novos[d["evento"]]["decisao"] = resumo
        for ident, item in novos.items():
            self._guardar(ident, item)

    def itens(self) -> list:
        """Os itens crus, do mais novo para o mais velho (com o texto do invasor sem tratar)."""
        ordem = list(self._itens.values())
        posicao = {id(item): n for n, item in enumerate(ordem)}
        return sorted(ordem, key=lambda i: (i["quando"], posicao[id(i)]), reverse=True)

    def lista(self) -> list:
        """Os eventos no formato do contrato, do mais novo para o mais velho."""
        saida = []
        for item in self.itens():
            decisao = item["decisao"]
            saida.append({
                "id": _texto(item["id"]), "detector": _texto(item["detector"]),
                "titulo": _texto(_titulo_detector(item["detector"])), "quando": item["quando"],
                "gravidade": item["gravidade"], "entidade": _limpo(item["entidade"]),
                "resumo": _limpo(item["resumo"]),
                "hostil": {_texto(k, LIMITE_CHAVE): texto_hostil(v) for k, v in item["hostil"].items()},
                "do_diario": item["do_diario"], "decisao": dict(decisao, acoes=list(decisao["acoes"]))
                if decisao else None})
        return saida


# -- partes do instantâneo -----------------------------------------------------------------
def _item_de_fato(fato) -> dict:
    dados = modelos.descongelar(fato.dados)
    hostis = [nome for nome in fato.hostil if nome in dados]
    saida = {}
    for nome, valor in dados.items():
        chave = _texto(nome, LIMITE_CHAVE)
        if nome in hostis:
            saida[chave] = [None if v is None else texto_hostil(v) for v in valor] if isinstance(valor, list) \
                else (None if valor is None else texto_hostil(valor))
        else:
            saida[chave] = _limpo(valor, 3)
    if fato.tipo == "ollama" and isinstance(dados.get("variaveis"), dict):
        saida["variaveis"] = {_texto(n, LIMITE_CHAVE): OMITIDO for n in dados["variaveis"]}
    return {"chave": _texto(fato.chave), "dados": saida, "hostis": [_texto(n, LIMITE_CHAVE) for n in hostis]}


def _fatos(retrato) -> dict:
    saida = {}
    for tipo, fatos in sorted(retrato.tipos_de_estado().items()):
        try:
            if modelos.tipo_de_fato(tipo)["natureza"] != "estado":
                continue
        except Exception:  # noqa: BLE001 - tipo fora do catálogo
            continue
        fatos = list(fatos)
        if tipo == "processo":
            def chave(f):
                cpu = f.dados.get("cpu_pct")
                numero = isinstance(cpu, (int, float)) and not isinstance(cpu, bool)
                return (0, -cpu) if numero else (1, 0)
            fatos.sort(key=chave)
        quandos = [f.quando for f in fatos if tempo.valido(f.quando)]
        teto = contrato.MAX_ITENS.get(tipo, contrato.MAX_ITENS_PADRAO)
        saida[tipo] = {"quando": max(quandos) if quandos else None, "total": len(fatos),
                       "itens": [_item_de_fato(f) for f in fatos[:teto]]}
    return saida


def _carregar(amb, nome: str, versao=VERSAO_ARQUIVOS):
    """Conteúdo de um arquivo da pasta de dados, ou None se não existe ou não serve."""
    arm = Armazem(amb.pasta_dados, lambda: {"versao": versao}, nome=nome)
    if not arm.arquivo.exists() and not arm.copia.exists():
        return None
    dados, origem = arm.carregar()
    return dados if origem in ("ok", "bak") and isinstance(dados, dict) else None


def _checklist(amb) -> dict:
    resumo = {v: 0 for v in modelos.VEREDITOS}
    try:
        dados = _carregar(amb, "checklist.json")
    except Exception:  # noqa: BLE001 - arquivo ilegível: como se não houvesse
        dados = None
    if dados is None:
        return {"quando": None, "resumo": resumo, "resultados": []}
    resultados = []
    for item in dados.get("resultados") if isinstance(dados.get("resultados"), list) else []:
        try:
            r = modelos.Resultado.de_dict(item)
        except Exception:  # noqa: BLE001 - item estragado é ignorado
            continue
        resumo[r.veredito] += 1
        resultados.append({"id": _texto(r.id), "veredito": r.veredito, "gravidade": r.gravidade,
                           "encontrado": _texto(r.encontrado), "esperado": _texto(r.esperado),
                           "detalhe": _texto(r.detalhe)})
    return {"quando": _instante(dados.get("quando")), "resumo": resumo, "resultados": resultados}


def _noturna(amb) -> dict:
    try:
        dados = _carregar(amb, "noturna.json")
    except Exception:  # noqa: BLE001
        dados = None
    if dados is None:
        return {"quando": None, "erros": {}}
    erros = dados.get("erros") if isinstance(dados.get("erros"), dict) else {}
    return {"quando": _instante(dados.get("quando")),
            "erros": {_texto(k, LIMITE_CHAVE): _texto(v) for k, v in erros.items() if isinstance(k, str)}}


def _base(g, est, agora) -> dict:
    aprovada_em = _instante(_secao(est, "linha_de_base").get("aprovada_em"))
    contagem, diferencas = {}, None
    try:
        base = _carregar(g.amb, comandos.ARQUIVO_BASE, linha_de_base.VERSAO)
        aprovados = linha_de_base.fatos_aprovados(base)
    except Exception:  # noqa: BLE001 - base ilegível: sem base
        base, aprovados = None, None
    if aprovados is not None:
        contagem = {_texto(t, LIMITE_CHAVE): len(itens) for t, itens in sorted(aprovados.items())}
        try:
            # Só os tipos de estado (os da base) e os erros já limpos: um motivo com controle não estraga a conta.
            erros = {t: _texto(m) for t, m in g.retrato.erros().items()}
            foto = modelos.Fotografia(tempo.iso(agora), BOOT_DESCONHECIDO, g.retrato.tipos_de_estado(), erros)
            dif = linha_de_base.diferencas(base, foto)
            por_tipo: dict = {}
            for lista in (dif["novos"], dif["sumidos"], dif["mudados"]):
                for item in lista:
                    tipo = _texto(item[0], LIMITE_CHAVE)
                    por_tipo[tipo] = por_tipo.get(tipo, 0) + 1
            diferencas = {"total": sum(por_tipo.values()), "por_tipo": dict(sorted(por_tipo.items()))}
        except Exception:  # noqa: BLE001 - sem diferenças é melhor que sem instantâneo
            diferencas = None
    return {"aprovada_em": aprovada_em, "contagem": contagem, "diferencas": diferencas}


def _acao_do_registro(reg) -> dict:
    acao = reg.get("acao") if isinstance(reg.get("acao"), dict) else None
    registro = reg.get("registro")
    tipo = acao.get("tipo") if acao and isinstance(acao.get("tipo"), str) else None
    titulo = _titulo_acao(tipo) if tipo else None
    if titulo is None:
        titulo = TITULOS_DE_REGISTRO.get(registro, registro)
    alvo = acao.get("alvo") if acao and isinstance(acao.get("alvo"), dict) else {}
    opcional = (lambda v: _texto(v) if isinstance(v, str) and v else None)
    return {"seq": _int(reg.get("seq")), "ts": reg.get("ts"), "registro": _texto(registro),
            "tipo": _texto(tipo) if tipo else None, "titulo": _texto(titulo), "alvo": _limpo(alvo),
            "id": opcional(acao.get("id")) if acao else None, "motivo": _texto(reg.get("motivo")),
            "origem": opcional(acao.get("origem")) if acao else None,
            "evento": opcional(acao.get("evento")) if acao else None}


def _valendo(ativas) -> list:
    saida = []
    for item in ativas:
        acao = item.get("acao") if isinstance(item, dict) else None
        if not isinstance(acao, dict) or not tempo.valido(item.get("feito_em")):
            continue
        tipo = acao.get("tipo")
        evento = acao.get("evento")
        saida.append({"id": _texto(acao.get("id")), "tipo": _texto(tipo),
                      "titulo": _texto(_titulo_acao(tipo) or tipo),
                      "alvo": _limpo(acao.get("alvo") if isinstance(acao.get("alvo"), dict) else {}),
                      "desde": item["feito_em"], "expira_em": _instante(item.get("expira_em")),
                      "evento": _texto(evento) if isinstance(evento, str) and evento else None})
    return saida


def _cerebro(g, est) -> dict:
    cfg = g.cfg["ollama"]
    try:
        disponivel, motivo = g.cerebro.disponivel()
        disponivel, motivo = bool(disponivel), _texto(motivo)
    except Exception:  # noqa: BLE001 - cérebro com defeito: indisponível
        disponivel, motivo = False, "erro"
    secao = _secao(est, "cerebro")
    liberadas = secao.get("liberadas") if isinstance(secao.get("liberadas"), list) else []
    try:
        contas = {_texto(k, LIMITE_CHAVE): v for k, v in dict(g.cerebro.estatisticas()).items()
                  if isinstance(v, int) and not isinstance(v, bool)}
    except Exception:  # noqa: BLE001
        contas = {}
    return {"ligado": bool(cfg["ligado"]), "disponivel": disponivel, "motivo": motivo,
            "modelo": _texto(cfg["modelo"]), "avaliado_em": _instante(secao.get("avaliado_em")),
            "liberadas": [_texto(x) for x in liberadas if isinstance(x, str)],
            "fila": _int(g.fila.tamanho()), "usado_na_hora": _int(g.fila.usado_na_hora()),
            "orcamento_hora": _int(cfg["orcamento_hora"]), "contas": contas}


def _guardiao(g, est, partida_em, medidas) -> dict:
    disjuntor = _secao(est, "disjuntor")
    guardado = est.get("modo") if isinstance(est, dict) else None
    ciclo = dict(medidas.get("ciclo") or {})
    proprio = dict(medidas.get("proprio") or {})
    return {
        "versao": _texto(guardiao.__version__), "modo": principal.modo_efetivo(g.amb),
        "modo_guardado": guardado if guardado in ("observar", "proteger") else "observar",
        "parado": g.amb.arquivo_parar.exists(),
        "falta_para_proteger": [_texto(f) for f in principal.falta_para_proteger(g.amb, est)],
        "disjuntor": {"aberto": bool(disjuntor.get("aberto")), "desde": _instante(disjuntor.get("desde")),
                      "motivo": _texto(disjuntor.get("motivo"))},
        "linha_de_base": {"aprovada_em": _instante(_secao(est, "linha_de_base").get("aprovada_em")),
                          "ha_proposta": (g.amb.pasta_dados / comandos.ARQUIVO_PROPOSTA).exists()},
        "telegram": {"configurado": g.cfg["telegram"]["id_dono"] is not None,
                     "testado_em": _instante(_secao(est, "telegram").get("testado_em"))},
        "ensaio_feito_em": _instante(_secao(est, "ensaio").get("feito_em")),
        "partida_em": partida_em,
        "ciclo": {"numero": _int(ciclo.get("numero")), "inicio": ciclo.get("inicio"),
                  "duracao_ms": _int(ciclo.get("duracao_ms")),
                  "cadencias": [_texto(c) for c in ciclo.get("cadencias") or ()],
                  "falhas": {_texto(k, LIMITE_CHAVE): _texto(v) for k, v in dict(ciclo.get("falhas") or {}).items()}},
        "proprio": {"pid": _int(proprio.get("pid")), "rss_kb": _int(proprio.get("rss_kb"), None),
                    "cpu_s": _limpo(proprio.get("cpu_s"))},
    }


# -- IA no servidor ------------------------------------------------------------------------
TIPOS_DE_IA = ("escuta", "cliente_ia", "ollama_modelo", "arquivo_agente", "chave_ia")
MOTIVOS_DE_AGENTE = contrato.MOTIVOS_DE_AGENTE


def _int_ou_nulo(valor):
    return valor if _e_inteiro(valor) else None


def _e_inteiro(valor) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _texto_ou_nulo(valor):
    return _texto(valor) if isinstance(valor, str) and valor else None


def _motivos_de_agente(dados: dict) -> list:
    """Os nomes fixos dos problemas de um arquivo de agente (as regras absolutas do DIA-05)."""
    motivos = []
    if _int(dados.get("invisiveis")) > 0:
        motivos.append("texto_invisivel")
    if dados.get("url_base_fora") is True:
        motivos.append("endereco_de_api_trocado")
    if dados.get("comando_de_rede") is True and dados.get("executa") is True:
        motivos.append("comando_de_rede")
    if dados.get("pula_confirmacoes") is True:
        motivos.append("pula_confirmacoes")
    return motivos


def bloco_ia(por_tipo: dict, cfg) -> dict:
    """O bloco "ia" do instantâneo, só com texto seguro (nomes fixos, caminhos e números).

    `por_tipo`: tipo de fato -> {"quando": instante ou None, "itens": [dados, ...]}. Tipo ausente é tipo não
    coletado e vira lista vazia. A linha de comando dos processos só serve para reconhecer o serviço; nunca sai.
    Usado também pela demonstração, com os fatos de mentira dela.
    """
    def itens(tipo):
        bloco = por_tipo.get(tipo) if isinstance(por_tipo, dict) else None
        lista = bloco.get("itens") if isinstance(bloco, dict) else None
        return [d for d in lista if isinstance(d, dict)] if isinstance(lista, list) else []

    cmdlines = {}
    for p in itens("processo"):
        if _e_inteiro(p.get("pid")) and isinstance(p.get("cmdline"), str):
            cmdlines[p["pid"]] = p["cmdline"]
    teto = contrato.MAX_ITENS_IA
    servicos = []
    for e in itens("escuta"):
        nome = ia.servico_de(e.get("exe"), e.get("unidade"), cmdlines.get(e.get("pid")), None)
        if nome is None:
            continue
        titulo = next((s["titulo"] for s in ia.SERVICOS if s["nome"] == nome), nome)
        servicos.append({"servico": _texto(nome), "titulo": _texto(titulo), "proto": _texto(e.get("proto")),
                         "porta": _int(e.get("porta")), "endereco": _texto(e.get("endereco")),
                         "alcance": _texto(e.get("alcance")), "publico": e.get("alcance") != "loopback",
                         "aceito": ia.servico_aceito(nome, cfg)})
    servicos.sort(key=lambda s: (not (s["publico"] and not s["aceito"]), not s["publico"], s["porta"], s["proto"]))
    clientes = [{"exe": _texto_ou_nulo(c.get("exe")), "unidade": _texto_ou_nulo(c.get("unidade")),
                 "uid": _int_ou_nulo(c.get("uid")), "conexoes": _int(c.get("conexoes")),
                 "aceito": ia.cliente_aceito(c.get("exe"), c.get("unidade"), cfg)} for c in itens("cliente_ia")]
    clientes.sort(key=lambda c: (c["aceito"], -c["conexoes"]))
    modelos_ = [{"nome": _texto(m.get("nome")), "tamanho": _int_ou_nulo(m.get("tamanho")),
                 "carregado": m.get("carregado") if isinstance(m.get("carregado"), bool) else None}
                for m in itens("ollama_modelo")]
    modelos_.sort(key=lambda m: (m["carregado"] is not True, m["nome"]))
    agentes = []
    for a in itens("arquivo_agente"):
        motivos = _motivos_de_agente(a)
        if motivos:
            agentes.append({"caminho": _texto(a.get("caminho")), "classe": _texto(a.get("classe")),
                            "motivos": motivos})
    agentes.sort(key=lambda a: a["caminho"])
    chaves = [{"caminho": _texto(c.get("caminho")),
               "familias": [_texto(f) for f in c.get("familias") or () if isinstance(f, str)],
               "exposta_na_web": c.get("exposta_na_web") is True,
               "legivel_por_outros": c.get("legivel_por_outros") is True} for c in itens("chave_ia")]
    chaves.sort(key=lambda c: (not c["exposta_na_web"], not c["legivel_por_outros"], c["caminho"]))
    iscas_cfg = cfg.get("iscas") if isinstance(cfg, dict) else None
    arquivos = iscas_cfg.get("arquivos") if isinstance(iscas_cfg, dict) else None
    iscas = sum(1 for c in arquivos or () if isinstance(c, str) and ia.e_isca_de_ia(c))
    quandos = [por_tipo[t].get("quando") for t in TIPOS_DE_IA
               if isinstance(por_tipo.get(t), dict) and tempo.valido(por_tipo[t].get("quando"))]
    return {"servicos": servicos[:teto], "clientes": clientes[:teto], "modelos": modelos_[:teto],
            "agentes": agentes[:teto], "agentes_total": len(agentes), "chaves": chaves[:teto], "iscas": iscas,
            "quando": max(quandos) if quandos else None}


def _ia(retrato, cfg) -> dict:
    por_tipo = {}
    for tipo, fatos in retrato.tipos_de_estado().items():
        if tipo in TIPOS_DE_IA or tipo == "processo":
            fatos = list(fatos)
            quandos = [f.quando for f in fatos if tempo.valido(f.quando)]
            por_tipo[tipo] = {"quando": max(quandos) if quandos else None,
                              "itens": [modelos.descongelar(f.dados) for f in fatos]}
    return bloco_ia(por_tipo, cfg)


def _nas_24h(ts, limite) -> bool:
    instante = tempo.ler(ts) if isinstance(ts, str) else None
    return instante is not None and instante >= limite


# -- montar --------------------------------------------------------------------------------
def montar(g, *, sequencia: int, partida_em: str, anel, series, pendencias: list, medidas: dict, agora) -> dict:
    """O instantâneo completo. Levanta ValueError se o resultado não confere com o contrato."""
    est, _origem = g.amb.estado()
    est = est if isinstance(est, dict) else {}
    limite = agora - timedelta(seconds=DIA_S)
    registros = list(g.amb.diario.ultimos(LIDOS_DIARIO))
    ativas = g.executor.ativas()

    eventos = anel.lista()
    eventos_24h = {gr: 0 for gr in modelos.GRAVIDADES}
    for item in anel.itens():
        if _nas_24h(item["quando"], limite):
            eventos_24h[item["gravidade"]] += 1
    acoes_24h = {r: 0 for r in REGISTROS_CONTADOS}
    for reg in registros:
        if isinstance(reg, dict) and isinstance(reg.get("registro"), str) and _nas_24h(reg.get("ts"), limite):
            nome = _texto(reg["registro"], LIMITE_CHAVE)
            acoes_24h[nome] = acoes_24h.get(nome, 0) + 1

    acoes = [_acao_do_registro(r) for r in reversed(registros[-contrato.MAX_ACOES:])
             if isinstance(r, dict) and tempo.valido(r.get("ts"))]
    config = modelos.descongelar(g.cfg)
    resultado = {
        "versao": contrato.VERSAO_INSTANTANEO,
        "gerado_em": tempo.iso(agora),
        "sequencia": sequencia,
        "guardiao": _guardiao(g, est, partida_em, medidas),
        "cerebro": _cerebro(g, est),
        "contagens": {"eventos_24h": eventos_24h, "acoes_24h": acoes_24h, "valendo": len(ativas),
                      "bloqueios": sum(1 for i in ativas if isinstance(i.get("acao"), dict)
                                       and i["acao"].get("tipo") in ("bloquear_ip", "bloquear_saida")),
                      "aguardando_cerebro": len(g.aguardando)},
        "eventos": eventos[:contrato.MAX_EVENTOS],
        "acoes": acoes,
        "valendo": _valendo(ativas),
        "fatos": _fatos(g.retrato),
        "erros_de_coleta": {_texto(k, LIMITE_CHAVE): _texto(v) for k, v in g.retrato.erros().items()},
        "series": series.exportar(agora),
        "checklist": _checklist(g.amb),
        "base": _base(g, est, agora),
        "noturna": _noturna(g.amb),
        "config": config,
        "config_sha": hashlib.sha256(modelos.canonico(config).encode("utf-8")).hexdigest(),
        "pendencias": list(pendencias),
        "ia": _ia(g.retrato, config),
    }
    problemas = contrato.conferir_instantaneo(resultado)
    if problemas:
        raise ValueError(_texto("instantâneo fora do contrato: " + "; ".join(problemas[:3])))
    tamanho = len(json.dumps(resultado, ensure_ascii=False).encode("utf-8"))
    if tamanho > contrato.MAX_INSTANTANEO:
        raise ValueError(f"instantâneo grande demais: {tamanho} bytes")
    return resultado


__all__ = ["AnelDeEventos", "texto_hostil", "bloco_ia", "montar"]
