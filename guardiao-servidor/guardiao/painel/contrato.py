"""Contrato entre o vigia e o painel: nomes, limites, comandos e o conferidor do instantâneo.

É a tradução em código de docs/painel.md (seções 3 a 6). Quem publica o instantâneo confere
antes de gravar; quem lê confere antes de usar. Módulo puro: sem disco, rede nem relógio.
"""

from __future__ import annotations

import re

from guardiao import ia, modelos

VERSAO_INSTANTANEO = 1

# -- onde as coisas ficam ------------------------------------------------------------------
ENDERECO = "127.0.0.1"  # fixo de propósito: o painel nunca escuta fora do próprio servidor
PORTA_PADRAO = 8787
PORTA_DEMONSTRACAO = 8788
SENHA_DEMONSTRACAO = "demonstracao"  # só vale com --demonstracao, que não tem dado nem comando de verdade
CONTA_PADRAO = "guardiao-painel"
RECARREGAR = 75                  # código com que o laço pede ao comando `vigiar` para recarregar o config
PASTA_TROCA_PADRAO = "/run/guardiao-painel"
ARQUIVO_SENHA_PADRAO = "/var/lib/guardiao-painel/senha.json"
PASTA_SAIDA = "saida"            # o vigia grava, o painel lê
PASTA_PEDIDOS = "pedidos"        # o painel grava, o vigia lê
PASTA_RESPOSTAS = "respostas"    # dentro de saida/
ARQUIVO_INSTANTANEO = "instantaneo.json"
ARQUIVO_CONFIG = "config.json"
ORIGEM = "painel"                # origem dos pedidos no diário

# -- limites -------------------------------------------------------------------------------
KIBI = 1024
MAX_INSTANTANEO = 4 * KIBI * KIBI
MAX_PEDIDO = 300 * KIBI          # o config inteiro (até 256 KiB) cabe num pedido
MAX_CORPO_HTTP = 300 * KIBI
MAX_TEXTO = 8192                 # maior string aceita dentro do instantâneo
MAX_HOSTIL = 200                 # corte de um campo hostil antes de ir ao navegador
MAX_PROFUNDIDADE = 8
MAX_EVENTOS = 300
MAX_ACOES = 300
MAX_ITENS_PADRAO = 200
MAX_ITENS = {"processo": 400, "escuta": 300, "conexao_saida": 300}
MAX_ITENS_IA = 50                # cada lista do bloco "ia"
ALCANCES_IA = ("loopback", "privada", "publica", "todas")  # os valores de higiene.alcance
_FAMILIAS_IA = frozenset(familia for familia, _ in ia.FAMILIAS_DE_CHAVE)
MOTIVOS_DE_AGENTE = ("texto_invisivel", "endereco_de_api_trocado", "comando_de_rede", "pula_confirmacoes")
MAX_PONTOS_SERIE = 1440          # 24 h de minutos
PASSO_SERIE_S = 60
MAX_PEDIDOS_POR_CICLO = 20
MAX_PEDIDOS_HORA = 240
IDADE_MAX_PEDIDO_S = 120         # pedido mais velho que isto (ou do futuro) é descartado
MAX_RESPOSTAS = 200
VALIDADE_RESPOSTA_S = 3600
VALIDADE_CONFIRMACAO_S = 600
MAX_ERROS_DE_CODIGO = 3          # códigos errados que cancelam a pendência
INTERVALO_CONFIG_S = 120         # no máximo uma aplicação de config a cada tanto
MAX_AVISOS_POR_MINUTO = 1        # avisos de cada tipo que o vigia repassa ao Telegram
MAX_MENSAGEM_CONVERSA = 500
MAX_PEDIDO_EXPLICAR = 4 * KIBI   # pergunta do dono mais as linhas da resposta
MAX_EXPLICACAO = 600
PRAZO_EXPLICAR_S = 45

# -- pedidos -------------------------------------------------------------------------------
# Tudo o que afrouxa a proteção: o vigia guarda como pendência e só aplica com a confirmação de
# outro canal (o código pelo Telegram do dono, ou `guardiao painel-confirmar` no terminal de root).
COMANDOS_COM_CONFIRMACAO = ("config_aplicar", "aprovar_base", "parar", "modo", "soltar_tudo", "isolar",
                            "desbloquear", "desfazer")
# Atendidos no ciclo, sem confirmação.
COMANDOS_DIRETOS = ("retomar", "encerrar", "testar_alerta", "propor_base", "rodar_checklist", "cancelar_pendencia")
# Só o próprio servidor do painel deixa estes pedidos; a rota /api/comando os recusa.
COMANDOS_INTERNOS = ("aviso_painel", "explicar")
COMANDOS_DO_PAINEL = COMANDOS_COM_CONFIRMACAO + COMANDOS_DIRETOS + COMANDOS_INTERNOS
# Comandos que não existiam antes do painel: o vigia só os aceita com a origem "painel".
COMANDOS_SO_DO_PAINEL = ("propor_base", "rodar_checklist", "config_aplicar", "cancelar_pendencia", "aviso_painel",
                         "explicar")
# Confirmação e cancelamento da pendência: só do Telegram do dono e da linha de comando.
COMANDOS_DE_CONFIRMACAO = ("confirmar", "cancelar")
TIPOS_DE_AVISO = ("entrada", "trava")
CAMPOS_PEDIDO = ("id", "comando", "argumentos", "quando")
CAMPOS_RESPOSTA = ("id", "comando", "quando", "estado", "texto")
ESTADOS_DE_RESPOSTA = ("atendido", "recusado", "aguardando_confirmacao", "expirado")
E_ID_PEDIDO = re.compile(r"[0-9a-f]{32}")
E_NOME_PEDIDO = re.compile(r"[0-9a-f]{32}\.json")
E_CODIGO = re.compile(r"[0-9]{6}")
# Chaves do config que o painel nunca muda: só a linha de comando ou o editor de texto do dono.
# `telegram.id_dono` está aqui porque é para ele que vão os códigos de confirmação: quem o trocasse
# passaria a confirmar sozinho tudo o que o painel pede. `ollama.url` e `ollama.uid` definem com quem o
# cérebro fala e quem a regra de firewall deixa falar com ele.
SOMENTE_CLI = ("dados.pasta", "telegram.id_dono", "telegram.arquivo_token", "backup.arquivo_senha",
               "batimento.arquivo_url", "ollama.url", "ollama.uid", "ollama.uids_extras",
               "painel.ligado", "painel.porta", "painel.conta", "painel.pasta_troca", "painel.arquivo_senha")
# Tetos contra incômodo: quantas vezes por hora um painel (talvez invadido) faz o vigia falar com o dono.
MAX_PENDENCIAS_HORA = 6          # pendências criadas por hora (cada uma manda um código ao Telegram)
INTERVALO_TESTE_ALERTA_S = 600   # testar_alerta vindo do painel: no máximo um a cada tanto
PRAZO_CABECALHOS_S = 10          # tempo total para receber a linha do pedido e os cabeçalhos
PRAZO_CORPO_S = 10               # tempo total para receber o corpo de um POST (os corpos são pequenos)

# -- séries por minuto ---------------------------------------------------------------------
SERIES = ("ssh_falhas", "ssh_entradas", "eventos", "eventos_graves", "acoes", "bloqueios", "web_erros",
          "perguntas_cerebro")

# -- o instantâneo -------------------------------------------------------------------------
_E_INSTANTE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_E_SHA = re.compile(r"[0-9a-f]{64}")
_E_TIPO = re.compile(r"[a-z][a-z0-9_]{1,39}")
_CONTROLE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

# Formas: "str", "int", "num", "bool", "instante", "lista", "dict"; o sufixo "?" aceita null.
_FORMA = {
    "": {"versao": "int", "gerado_em": "instante", "sequencia": "int", "guardiao": "dict", "cerebro": "dict",
         "contagens": "dict", "eventos": "lista", "acoes": "lista", "valendo": "lista", "fatos": "dict",
         "erros_de_coleta": "dict", "series": "dict", "checklist": "dict", "base": "dict", "noturna": "dict",
         "config": "dict", "config_sha": "str", "pendencias": "lista"},
    "guardiao": {"versao": "str", "modo": "str", "modo_guardado": "str", "parado": "bool",
                 "falta_para_proteger": "lista", "disjuntor": "dict", "linha_de_base": "dict", "telegram": "dict",
                 "ensaio_feito_em": "instante?", "partida_em": "instante", "ciclo": "dict", "proprio": "dict"},
    "guardiao.disjuntor": {"aberto": "bool", "desde": "instante?", "motivo": "str"},
    "guardiao.linha_de_base": {"aprovada_em": "instante?", "ha_proposta": "bool"},
    "guardiao.telegram": {"configurado": "bool", "testado_em": "instante?"},
    "guardiao.ciclo": {"numero": "int", "inicio": "instante", "duracao_ms": "int", "cadencias": "lista",
                       "falhas": "dict"},
    "guardiao.proprio": {"pid": "int", "rss_kb": "int?", "cpu_s": "num?"},
    "cerebro": {"ligado": "bool", "disponivel": "bool", "motivo": "str", "modelo": "str", "avaliado_em": "instante?",
                "liberadas": "lista", "fila": "int", "usado_na_hora": "int", "orcamento_hora": "int",
                "contas": "dict"},
    "contagens": {"eventos_24h": "dict", "acoes_24h": "dict", "valendo": "int", "bloqueios": "int",
                  "aguardando_cerebro": "int"},
    "series": {"passo_s": "int", "fim": "instante", "dados": "dict"},
    "checklist": {"quando": "instante?", "resumo": "dict", "resultados": "lista"},
    "base": {"aprovada_em": "instante?", "contagem": "dict", "diferencas": "dict?"},
    "noturna": {"quando": "instante?", "erros": "dict"},
}
_ITEM = {
    "eventos": {"id": "str", "detector": "str", "titulo": "str", "quando": "instante", "gravidade": "str",
                "entidade": "dict", "resumo": "dict", "hostil": "dict", "do_diario": "bool", "decisao": "dict?"},
    "acoes": {"seq": "int", "ts": "instante", "registro": "str", "tipo": "str?", "titulo": "str", "alvo": "dict",
              "id": "str?", "motivo": "str", "origem": "str?", "evento": "str?"},
    "valendo": {"id": "str", "tipo": "str", "titulo": "str", "alvo": "dict", "desde": "instante",
                "expira_em": "instante?", "evento": "str?"},
    "pendencias": {"tipo": "str", "id_pedido": "str", "criada_em": "instante", "expira_em": "instante",
                   "mudancas": "lista"},
    "checklist.resultados": {"id": "str", "veredito": "str", "gravidade": "str", "encontrado": "str",
                             "esperado": "str", "detalhe": "str"},
    "fatos.itens": {"chave": "str", "dados": "dict", "hostis": "lista"},
}
# O bloco "ia" (versão 1.2) é opcional: um instantâneo antigo, sem ele, continua válido.
_IA = {"servicos": "lista", "clientes": "lista", "modelos": "lista", "agentes": "lista", "agentes_total": "int",
       "chaves": "lista", "iscas": "int", "quando": "instante?"}
_ITEM_IA = {
    "servicos": {"servico": "str", "titulo": "str", "proto": "str", "porta": "int", "endereco": "str",
                 "alcance": "str", "publico": "bool", "aceito": "bool"},
    "clientes": {"exe": "str?", "unidade": "str?", "uid": "int?", "conexoes": "int", "aceito": "bool"},
    "modelos": {"nome": "str", "tamanho": "int?", "carregado": "bool?"},
    "agentes": {"caminho": "str", "classe": "str", "motivos": "lista"},
    "chaves": {"caminho": "str", "familias": "lista", "exposta_na_web": "bool", "legivel_por_outros": "bool"},
}
_DECISAO = {"gravidade_final": "str", "origem": "str", "acoes": "lista", "aviso": "str"}
_FATOS = {"quando": "instante?", "total": "int", "itens": "lista"}
_TETO_LISTA = {"eventos": MAX_EVENTOS, "acoes": MAX_ACOES}


def _e_int(valor) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _forma_ok(valor, forma: str) -> bool:
    if forma.endswith("?"):
        if valor is None:
            return True
        forma = forma[:-1]
    if forma == "str":
        return isinstance(valor, str)
    if forma == "int":
        return _e_int(valor)
    if forma == "num":
        return (_e_int(valor) or isinstance(valor, float)) and valor == valor and abs(valor) != float("inf")
    if forma == "bool":
        return isinstance(valor, bool)
    if forma == "instante":
        return isinstance(valor, str) and _E_INSTANTE.fullmatch(valor) is not None
    if forma == "lista":
        return isinstance(valor, list)
    return forma == "dict" and isinstance(valor, dict)


def _conferir_chaves(objeto, espec: dict, onde: str, problemas: list) -> bool:
    """Chaves exatas e formas certas. Devolve False se `objeto` nem é um objeto."""
    if not isinstance(objeto, dict):
        problemas.append(f"{onde or 'instantaneo'}: esperado objeto")
        return False
    nome = onde or "instantaneo"
    for chave in sorted(set(espec) - set(objeto)):
        problemas.append(f"{nome}: falta a chave {chave}")
    for chave in sorted(set(objeto) - set(espec)):
        problemas.append(f"{nome}: chave fora do contrato: {str(chave)[:40]}")
    for chave, forma in espec.items():
        if chave in objeto and not _forma_ok(objeto[chave], forma):
            problemas.append(f"{nome}.{chave}: esperado {forma}")
    return True


def _conferir_textos(valor, onde: str, problemas: list, nivel: int = 0) -> None:
    """Nenhuma string com caractere de controle ou grande demais; nada além de tipos de JSON."""
    if len(problemas) >= 50:
        return
    if nivel > MAX_PROFUNDIDADE:
        problemas.append(f"{onde}: aninhado demais")
    elif isinstance(valor, str):
        if len(valor) > MAX_TEXTO or _CONTROLE.search(valor):
            problemas.append(f"{onde}: texto grande demais ou com caractere de controle")
    elif isinstance(valor, dict):
        for chave, item in valor.items():
            if not isinstance(chave, str) or len(chave) > 255 or _CONTROLE.search(chave):
                problemas.append(f"{onde}: chave que não é texto limpo")
                continue
            _conferir_textos(item, f"{onde}.{chave[:40]}", problemas, nivel + 1)
    elif isinstance(valor, list):
        for n, item in enumerate(valor):
            _conferir_textos(item, f"{onde}[{n}]", problemas, nivel + 1)
    elif valor is None or isinstance(valor, bool) or _e_int(valor):
        return
    elif isinstance(valor, float):
        if valor != valor or abs(valor) == float("inf"):
            problemas.append(f"{onde}: número que o JSON não aceita")
    else:
        problemas.append(f"{onde}: tipo fora do JSON ({type(valor).__name__})")


def _conferir_lista(itens, espec: dict, onde: str, problemas: list) -> None:
    for n, item in enumerate(itens):
        if len(problemas) >= 50:
            return
        _conferir_chaves(item, espec, f"{onde}[{n}]", problemas)


def conferir_instantaneo(d) -> list:
    """Problemas do instantâneo, em texto curto. Lista vazia: pode publicar e pode mostrar."""
    problemas: list = []
    forma = dict(_FORMA[""], ia="dict") if isinstance(d, dict) and "ia" in d else _FORMA[""]
    if not _conferir_chaves(d, forma, "", problemas):
        return problemas
    if problemas:
        return problemas[:50]
    if d["versao"] != VERSAO_INSTANTANEO:
        problemas.append(f"versao: esperado {VERSAO_INSTANTANEO}")
    if d["sequencia"] < 0:
        problemas.append("sequencia: esperado zero ou mais")
    if not _E_SHA.fullmatch(d["config_sha"]):
        problemas.append("config_sha: esperado SHA-256 em hexadecimal")
    for caminho, espec in _FORMA.items():
        if not caminho:
            continue
        objeto = d
        for parte in caminho.split("."):
            objeto = objeto.get(parte) if isinstance(objeto, dict) else None
        if objeto is None and caminho.count(".") == 1 and caminho.split(".")[0] in d:
            continue  # o pai já foi acusado
        _conferir_chaves(objeto, espec, caminho, problemas)
    if problemas:
        return problemas[:50]

    g = d["guardiao"]
    if g["modo"] not in modelos.MODOS:
        problemas.append("guardiao.modo: fora da lista de modos")
    if g["modo_guardado"] not in ("observar", "proteger"):
        problemas.append("guardiao.modo_guardado: esperado observar ou proteger")
    for nome, teto in _TETO_LISTA.items():
        if len(d[nome]) > teto:
            problemas.append(f"{nome}: mais de {teto} itens")
    for nome in ("eventos", "acoes", "valendo", "pendencias"):
        _conferir_lista(d[nome], _ITEM[nome], nome, problemas)
    for n, evento in enumerate(d["eventos"]):
        if not isinstance(evento, dict):
            continue
        if evento.get("gravidade") not in modelos.GRAVIDADES:
            problemas.append(f"eventos[{n}].gravidade: fora da lista")
        if isinstance(evento.get("decisao"), dict):
            _conferir_chaves(evento["decisao"], _DECISAO, f"eventos[{n}].decisao", problemas)
        if isinstance(evento.get("hostil"), dict) and not all(
                isinstance(v, str) and len(v) <= MAX_HOSTIL for v in evento["hostil"].values()):
            problemas.append(f"eventos[{n}].hostil: cada campo deve ser texto de até {MAX_HOSTIL} caracteres")
    for n, acao in enumerate(d["acoes"]):
        if isinstance(acao, dict) and acao.get("registro") not in modelos.REGISTROS:
            problemas.append(f"acoes[{n}].registro: fora da lista de registros")

    for tipo, bloco in d["fatos"].items():
        onde = f"fatos.{str(tipo)[:40]}"
        if not isinstance(tipo, str) or not _E_TIPO.fullmatch(tipo):
            problemas.append(f"{onde}: nome de tipo inválido")
            continue
        if not _conferir_chaves(bloco, _FATOS, onde, problemas) or not isinstance(bloco.get("itens"), list):
            continue
        teto = MAX_ITENS.get(tipo, MAX_ITENS_PADRAO)
        if len(bloco["itens"]) > teto:
            problemas.append(f"{onde}.itens: mais de {teto} itens")
        if _e_int(bloco.get("total")) and bloco["total"] < len(bloco["itens"]):
            problemas.append(f"{onde}.total: menor que a quantidade de itens")
        _conferir_lista(bloco["itens"], _ITEM["fatos.itens"], f"{onde}.itens", problemas)
        for n, item in enumerate(bloco["itens"]):
            if not isinstance(item, dict) or not isinstance(item.get("dados"), dict) \
                    or not isinstance(item.get("hostis"), list):
                continue
            for campo in item["hostis"]:
                valor = item["dados"].get(campo) if isinstance(campo, str) else None
                textos = valor if isinstance(valor, list) else [valor]
                if not isinstance(campo, str) or campo not in item["dados"] or not all(
                        t is None or isinstance(t, str) and len(t) <= MAX_HOSTIL for t in textos):
                    problemas.append(f"{onde}.itens[{n}].hostis: campo ausente ou texto acima de {MAX_HOSTIL}")
                    break

    series = d["series"]
    if series["passo_s"] != PASSO_SERIE_S:
        problemas.append(f"series.passo_s: esperado {PASSO_SERIE_S}")
    tamanhos = set()
    for nome, pontos in series["dados"].items():
        if nome not in SERIES:
            problemas.append(f"series.dados: série fora do contrato: {str(nome)[:40]}")
        elif not isinstance(pontos, list) or len(pontos) > MAX_PONTOS_SERIE \
                or not all(_e_int(p) and p >= 0 for p in pontos):
            problemas.append(f"series.dados.{nome}: esperada lista de até {MAX_PONTOS_SERIE} inteiros")
        else:
            tamanhos.add(len(pontos))
    for nome in SERIES:
        if nome not in series["dados"]:
            problemas.append(f"series.dados: falta a série {nome}")
    if len(tamanhos) > 1:
        problemas.append("series.dados: as séries devem ter o mesmo tamanho")

    _conferir_lista(d["checklist"]["resultados"], _ITEM["checklist.resultados"], "checklist.resultados", problemas)
    for n, resultado in enumerate(d["checklist"]["resultados"]):
        if isinstance(resultado, dict) and resultado.get("veredito") not in modelos.VEREDITOS:
            problemas.append(f"checklist.resultados[{n}].veredito: fora da lista")
    for n, pendencia in enumerate(d["pendencias"]):
        if isinstance(pendencia, dict) and isinstance(pendencia.get("id_pedido"), str) \
                and not E_ID_PEDIDO.fullmatch(pendencia["id_pedido"]):
            problemas.append(f"pendencias[{n}].id_pedido: esperado 32 hexadecimais")
    if "ia" in d:
        _conferir_ia(d["ia"], problemas)
    if not problemas:
        _conferir_textos(d, "instantaneo", problemas)
    return problemas[:50]


def _conferir_ia(bloco, problemas: list) -> None:
    if not _conferir_chaves(bloco, _IA, "ia", problemas):
        return
    for nome, espec in _ITEM_IA.items():
        itens = bloco.get(nome)
        if not isinstance(itens, list):
            continue
        if len(itens) > MAX_ITENS_IA:
            problemas.append(f"ia.{nome}: mais de {MAX_ITENS_IA} itens")
        _conferir_lista(itens, espec, f"ia.{nome}", problemas)
    for n, item in enumerate(bloco["agentes"] if isinstance(bloco.get("agentes"), list) else []):
        motivos = item.get("motivos") if isinstance(item, dict) else None
        if isinstance(motivos, list) and not all(m in MOTIVOS_DE_AGENTE for m in motivos):
            problemas.append(f"ia.agentes[{n}].motivos: fora da lista")
    for n, item in enumerate(bloco["servicos"] if isinstance(bloco.get("servicos"), list) else []):
        if not isinstance(item, dict):
            continue
        if isinstance(item.get("servico"), str) and item["servico"] not in ia.NOMES_DE_SERVICOS:
            problemas.append(f"ia.servicos[{n}].servico: fora da lista")
        if isinstance(item.get("alcance"), str) and item["alcance"] not in ALCANCES_IA:
            problemas.append(f"ia.servicos[{n}].alcance: fora da lista")
        if isinstance(item.get("proto"), str) and item["proto"] not in ("tcp", "udp"):
            problemas.append(f"ia.servicos[{n}].proto: fora da lista")
        if _e_int(item.get("porta")) and not 1 <= item["porta"] <= 65535:
            problemas.append(f"ia.servicos[{n}].porta: esperado de 1 a 65535")
    for n, item in enumerate(bloco["clientes"] if isinstance(bloco.get("clientes"), list) else []):
        if isinstance(item, dict) and _e_int(item.get("conexoes")) and item["conexoes"] < 1:
            problemas.append(f"ia.clientes[{n}].conexoes: esperado 1 ou mais")
    for n, item in enumerate(bloco["chaves"] if isinstance(bloco.get("chaves"), list) else []):
        familias = item.get("familias") if isinstance(item, dict) else None
        if isinstance(familias, list) and not all(isinstance(f, str) for f in familias):
            problemas.append(f"ia.chaves[{n}].familias: esperada lista de textos")
        elif isinstance(familias, list) and not all(f in _FAMILIAS_IA for f in familias):
            problemas.append(f"ia.chaves[{n}].familias: fora da lista")
    for nome in ("agentes_total", "iscas"):
        if _e_int(bloco.get(nome)) and bloco[nome] < 0:
            problemas.append(f"ia.{nome}: esperado zero ou mais")
    if _e_int(bloco.get("agentes_total")) and isinstance(bloco.get("agentes"), list) \
            and bloco["agentes_total"] < len(bloco["agentes"]):
        problemas.append("ia.agentes_total: menor que a quantidade de itens")


def pedido_valido(pedido) -> bool:
    """Um pedido do painel bem formado (docs/painel.md, seção 5). Não confere os argumentos de cada comando."""
    return (isinstance(pedido, dict) and set(pedido) == set(CAMPOS_PEDIDO)
            and isinstance(pedido["id"], str) and E_ID_PEDIDO.fullmatch(pedido["id"]) is not None
            and isinstance(pedido["comando"], str) and pedido["comando"] in COMANDOS_DO_PAINEL
            and isinstance(pedido["argumentos"], dict)
            and isinstance(pedido["quando"], str) and _E_INSTANTE.fullmatch(pedido["quando"]) is not None)


def resposta_valida(resposta) -> bool:
    """Uma resposta do vigia bem formada."""
    return (isinstance(resposta, dict) and set(resposta) == set(CAMPOS_RESPOSTA)
            and isinstance(resposta["id"], str) and E_ID_PEDIDO.fullmatch(resposta["id"]) is not None
            and isinstance(resposta["comando"], str) and resposta["comando"] in COMANDOS_DO_PAINEL
            and isinstance(resposta["quando"], str) and _E_INSTANTE.fullmatch(resposta["quando"]) is not None
            and resposta["estado"] in ESTADOS_DE_RESPOSTA
            and isinstance(resposta["texto"], str) and len(resposta["texto"]) <= MAX_TEXTO
            and _CONTROLE.search(resposta["texto"]) is None)


__all__ = ["VERSAO_INSTANTANEO", "ENDERECO", "PORTA_PADRAO", "PORTA_DEMONSTRACAO", "PASTA_TROCA_PADRAO",
           "ARQUIVO_SENHA_PADRAO", "CONTA_PADRAO", "RECARREGAR", "PASTA_SAIDA", "PASTA_PEDIDOS", "PASTA_RESPOSTAS",
           "ARQUIVO_INSTANTANEO", "ARQUIVO_CONFIG", "ORIGEM", "COMANDOS_DO_PAINEL", "COMANDOS_COM_CONFIRMACAO",
           "COMANDOS_DIRETOS", "COMANDOS_INTERNOS", "COMANDOS_SO_DO_PAINEL", "COMANDOS_DE_CONFIRMACAO",
           "TIPOS_DE_AVISO", "SOMENTE_CLI", "SERIES", "MAX_ITENS_IA", "MOTIVOS_DE_AGENTE", "conferir_instantaneo",
           "pedido_valido", "resposta_valida"]
