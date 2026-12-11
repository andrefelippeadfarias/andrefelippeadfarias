"""A conversa do painel: escolhe a intenção da pergunta e monta a resposta com os dados do Guardião.

É código, não IA (docs/painel.md, seção 7). Módulo puro: recebe o instantâneo, o resumo dos sinais
vitais e o instante de agora, e devolve o dicionário "resposta" da seção 12. Todo texto que vem do
instantâneo passa por `higiene.limpar`; colunas com texto do invasor vão marcadas em `colunas_hostis`.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import timedelta, timezone
from pathlib import Path

from guardiao import higiene, modelos, tempo
from guardiao.painel import contrato

ARQUIVO = Path(__file__).resolve().parent / "dados" / "conversa.json"
MINIMO = 0.3            # pontuação abaixo disto: nada casou
EMPATE = 0.85           # segunda colocada a menos de 15% da primeira: dúvida
MAX_OPCOES = 3
MAX_LINHAS_TABELA = 15
MAX_LINHA = 300
MAX_CELULA = 200
MAX_LINHAS_EXPLICAR = 20
PESO_PALAVRAS = 0.3

SEM_DADOS_TITULO = "Sem dados do Guardião"
SEM_DADOS_LINHA = "O Guardião ainda não publicou nada. Confira se o serviço está rodando."
NAO_ENTENDI = "Não entendi"
NAO_ENTENDI_LINHA = "Posso responder sobre o que o Guardião está vendo neste servidor."
VAZIA = "Escreva uma pergunta."
DUVIDA = "Você quis dizer:"
AVISO_CONFIRMACAO = "O Guardião vai pedir a confirmação pelo Telegram (ou por sudo guardiao painel-confirmar)."

_E_ID = re.compile(r"[a-z][a-z0-9_]{1,39}")
_E_ACAO = re.compile(r"ac-[0-9a-f]{12}")
_E_IP = re.compile(r"[0-9A-Fa-f.:\[\]]{2,47}")
_E_NUMERO = re.compile(r"(?<![0-9.:])[0-9]{1,6}(?![0-9.:])")
_E_VERIFICACAO = re.compile(r"(?<![A-Za-z])([A-Za-z]{2,3})[- ]?([0-9]{2})(?![0-9])")
_E_PALAVRA = re.compile(r"[a-z0-9]+")
_DESBLOQUEAR = re.compile(r"/desbloquear\s+(\S{1,60})")
_ISOLAR = re.compile(r"/isolar\s+(\S{1,10})")
_COM_ID = re.compile(r"/(liberar|encerrar)\s+(\S{1,40})")
_LEITURA = {"/status": "tudo_bem", "/ajuda": "ajuda", "/relatorio": "aconteceu_hoje"}
_SIMPLES = {"/pausar": "parar", "/retomar": "retomar", "/soltar_tudo": "soltar_tudo"}

_VAZIAS = frozenset(
    "o a os as de do da dos das que esta estao e um uma uns umas no na nos nas em para pra pro pros com meu "
    "minha meus minhas eu voce vc isso esse essa esses essas aqui ai ja me se tem ter foi foram sao ser "
    "ele ela algum alguma alguns qual quais ao aos la mais por favor ou the".split())
_TROCAS = {"porque": "por", "pq": "por", "ta": "esta", "to": "estou", "tao": "estao", "vc": "voce"}
_VAZIAS = _VAZIAS - {"por"}

_GRAVIDADE_TEXTO = {"info": "informação", "baixa": "baixa", "media": "média", "alta": "alta", "critica": "crítica"}
_MODO_TEXTO = {"observar": "observar (vê e avisa, não mexe em nada)",
               "proteger": "proteger (age sozinho contra ameaças)",
               "contencao": "contenção (só ações leves e reversíveis)",
               "parado": "parado (não vigia)"}
_REGISTRO_TEXTO = {"faria": "faria (modo observar)", "feito": "feito", "negado": "negado", "falhou": "falhou",
                   "desfeito": "desfeito", "expirado": "expirou"}
_SERVICOS_WEB = ("nginx", "apache2", "httpd", "caddy", "php-fpm", "lighttpd")
_PASTAS_SUSPEITAS = ("/tmp/", "/var/tmp/", "/dev/shm/", "/run/user/")
_PORTAS_BANCO = {3306: "MySQL/MariaDB", 5432: "PostgreSQL", 6379: "Redis", 27017: "MongoDB"}

_cache: dict = {}


# -- catálogo ------------------------------------------------------------------------------
def _texto_ok(valor) -> bool:
    return isinstance(valor, str) and bool(valor.strip()) and len(valor) <= MAX_LINHA


def _lista_de_textos(valor, minimo: int) -> bool:
    return isinstance(valor, list) and len(valor) >= minimo and all(_texto_ok(v) for v in valor)


def conferir(dados) -> list:
    """Problemas de forma do catálogo da conversa. Lista vazia: está certo."""
    problemas = []
    if not isinstance(dados, dict) or set(dados) != {"versao", "intencoes", "glossario", "iniciais"}:
        return ["catálogo: esperadas as chaves versao, intencoes, glossario e iniciais"]
    if dados["versao"] != 1:
        problemas.append("versao: esperado 1")
    vistos = set()
    intencoes = dados["intencoes"] if isinstance(dados["intencoes"], list) else []
    if not intencoes:
        problemas.append("intencoes: lista vazia")
    for n, item in enumerate(intencoes):
        if not isinstance(item, dict) or set(item) != {"id", "grupo", "titulo", "exemplos", "palavras", "sugestoes"}:
            problemas.append(f"intencoes[{n}]: chaves erradas")
            continue
        if not isinstance(item["id"], str) or not _E_ID.fullmatch(item["id"]) or item["id"] in vistos:
            problemas.append(f"intencoes[{n}].id: inválido ou repetido")
        vistos.add(item["id"])
        if not _texto_ok(item["grupo"]) or not _texto_ok(item["titulo"]):
            problemas.append(f"intencoes[{n}]: grupo ou título inválido")
        if not _lista_de_textos(item["exemplos"], 6):
            problemas.append(f"intencoes[{n}].exemplos: esperadas ao menos 6 frases")
        if not _lista_de_textos(item["palavras"], 1):
            problemas.append(f"intencoes[{n}].palavras: esperada ao menos 1")
        if not _lista_de_textos(item["sugestoes"], 1) or len(item["sugestoes"]) > 3:
            problemas.append(f"intencoes[{n}].sugestoes: esperadas de 1 a 3")
    glossario = dados["glossario"] if isinstance(dados["glossario"], list) else None
    if glossario is None:
        problemas.append("glossario: esperada lista")
    for n, item in enumerate(glossario or []):
        if not isinstance(item, dict) or set(item) != {"id", "termos", "titulo", "texto"} \
                or not isinstance(item["id"], str) or not _E_ID.fullmatch(item["id"]) \
                or not _lista_de_textos(item["termos"], 1) or not _texto_ok(item["titulo"]) \
                or not _lista_de_textos(item["texto"], 1):
            problemas.append(f"glossario[{n}]: forma inválida")
    if not _lista_de_textos(dados["iniciais"], 1):
        problemas.append("iniciais: esperada lista de frases")
    return problemas


def catalogo() -> dict:
    """O catálogo da conversa, lido e conferido uma vez. Erro de forma levanta ValueError."""
    if "catalogo" not in _cache:
        try:
            dados = modelos.json_estrito(ARQUIVO.read_text(encoding="utf-8"))
        except (OSError, modelos.ContratoInvalido) as e:
            raise ValueError(f"catálogo da conversa ilegível: {higiene.limpar(str(e), 120)}") from None
        problemas = conferir(dados)
        if problemas:
            raise ValueError("catálogo da conversa inválido: " + "; ".join(problemas[:5]))
        _cache["catalogo"] = dados
        _cache["por_id"] = {i["id"]: i for i in dados["intencoes"]}
        _cache["vocab"] = {i["id"]: ([_conjunto(e) for e in i["exemplos"]], _conjunto(" ".join(i["palavras"])))
                           for i in dados["intencoes"]}
        _cache["termos"] = sorted(((normalizar(t), g) for g in dados["glossario"] for t in g["termos"]),
                                  key=lambda par: -len(par[0]))
    return _cache["catalogo"]


def sugestoes_iniciais() -> list:
    return list(catalogo()["iniciais"])


# -- texto ---------------------------------------------------------------------------------
def normalizar(texto: str) -> list:
    """Palavras em minúsculas, sem acento e sem pontuação. Corta a mensagem antes de tudo."""
    texto = texto if isinstance(texto, str) else ""
    texto = texto[:contrato.MAX_MENSAGEM_CONVERSA].lower()
    texto = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return _E_PALAVRA.findall(texto)


def _raiz(palavra: str) -> str:
    palavra = _TROCAS.get(palavra, palavra)
    return palavra[:-1] if len(palavra) > 3 and palavra.endswith("s") else palavra


def _conjunto(texto: str) -> frozenset:
    return frozenset(_raiz(p) for p in normalizar(texto)
                     if len(p) > 1 and not p.isdigit() and _TROCAS.get(p, p) not in _VAZIAS
                     and not any(c.isdigit() for c in p))


def _pontos(mensagem: frozenset, exemplos: list, palavras: frozenset) -> float:
    melhor = 0.0
    for exemplo in exemplos:
        uniao = mensagem | exemplo
        if uniao:
            melhor = max(melhor, len(mensagem & exemplo) / len(uniao))
    return melhor + PESO_PALAVRAS * len(mensagem & palavras) / len(mensagem)


def escolher(mensagem: str) -> tuple:
    """(id da intenção ou None, ids empatados). Pontua por palavras em comum com exemplos e palavras."""
    catalogo()
    conjunto = _conjunto(mensagem)
    if not conjunto:
        return None, []
    notas = sorted(((_pontos(conjunto, ex, pal), id_) for id_, (ex, pal) in _cache["vocab"].items()),
                   key=lambda par: -par[0])
    primeira = notas[0][0]
    if primeira < MINIMO:
        return None, []
    empatadas = [id_ for nota, id_ in notas if nota >= EMPATE * primeira]
    if len(empatadas) > 1:
        return None, empatadas[:MAX_OPCOES]
    return notas[0][1], []


def _limpo(valor, limite: int = MAX_LINHA) -> str:
    return higiene.limpar("" if valor is None else valor, limite)


_ALCANCE_DONO = {"loopback": "só no servidor", "privada": "rede interna", "publica": "de fora", "todas": "de fora"}


def _alcance(valor) -> str:
    """Alcance de uma escuta em português simples, para o dono."""
    if isinstance(valor, str) and valor in _ALCANCE_DONO:
        return _ALCANCE_DONO[valor]
    return _limpo(valor, 20) or "?"


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _ha(segundos: int) -> str:
    if segundos < 60:
        return "há " + _plural(segundos, "segundo", "segundos")
    if segundos < 3600:
        return "há " + _plural(segundos // 60, "minuto", "minutos")
    if segundos < 86400:
        return "há " + _plural(segundos // 3600, "hora", "horas")
    return "há " + _plural(segundos // 86400, "dia", "dias")


# -- contexto de uma resposta --------------------------------------------------------------
class _Ctx:
    """O que uma função de resposta recebe além do instantâneo: a mensagem, o agora e o fuso."""

    def __init__(self, mensagem: str, agora_iso: str, inst):
        self.mensagem = mensagem
        self.agora = agora_iso if tempo.valido(agora_iso) else None
        fuso = 0
        if isinstance(inst, dict) and isinstance(inst.get("config"), dict):
            valor = inst["config"].get("fuso_utc", 0)
            if isinstance(valor, int) and not isinstance(valor, bool) and -12 <= valor <= 14:
                fuso = valor
        self.fuso = fuso

    def data(self, iso) -> str:
        lido = tempo.ler(iso) if isinstance(iso, str) else None
        if lido is None:
            return "?"
        return lido.astimezone(timezone(timedelta(hours=self.fuso))).strftime("%d/%m %H:%M")

    def idade(self, iso):
        if self.agora is None or not isinstance(iso, str) or tempo.ler(iso) is None:
            return None
        return tempo.idade(iso, self.agora)

    def ha(self, iso) -> str:
        segundos = self.idade(iso)
        return "" if segundos is None else _ha(segundos)

    def nas_24h(self, iso) -> bool:
        segundos = self.idade(iso)
        return segundos is not None and segundos <= 86400


def _resposta(intencao, titulo, linhas, tabela=None, acao=None, opcoes=None, sugestoes=None) -> dict:
    if sugestoes is None:
        item = _cache.get("por_id", {}).get(intencao)
        sugestoes = item["sugestoes"] if item else []
    return {"intencao": intencao, "titulo": _limpo(titulo), "linhas": [_limpo(x) for x in linhas],
            "tabela": tabela, "acao_proposta": acao, "opcoes": [_limpo(x) for x in (opcoes or [])],
            "sugestoes": [_limpo(x) for x in sugestoes]}


def _tabela(colunas: list, registros: list, hostis: tuple = ()) -> tuple:
    """(tabela ou None, linha "e mais N" ou None). Cada célula é limpa e cortada."""
    if not registros:
        return None, None
    linhas = [[_limpo(c, MAX_CELULA) for c in r] for r in registros[:MAX_LINHAS_TABELA]]
    extra = len(registros) - MAX_LINHAS_TABELA
    tabela = {"colunas": list(colunas), "linhas": linhas, "colunas_hostis": sorted(hostis)}
    return tabela, (f"e mais {extra}" if extra > 0 else None)


def _com_tabela(intencao, titulo, linhas, colunas, registros, hostis=(), vazio=None) -> dict:
    tabela, extra = _tabela(colunas, registros, hostis)
    if tabela is None and vazio:
        linhas = linhas + [vazio]
    if extra:
        linhas = linhas + [extra]
    return _resposta(intencao, titulo, linhas, tabela)


def _d(valor) -> dict:
    return valor if isinstance(valor, dict) else {}


def _l(valor) -> list:
    return valor if isinstance(valor, list) else []


def _int(valor, padrao: int = 0) -> int:
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else padrao


def _num(valor):
    return valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) else None


def _itens(inst, tipo: str) -> list:
    """Os `dados` dos itens de um tipo de fato, sempre dicionários."""
    bloco = _d(_d(inst.get("fatos")).get(tipo))
    return [_d(i.get("dados")) for i in _l(bloco.get("itens")) if isinstance(i, dict)]


def _total(inst, tipo: str) -> int:
    bloco = _d(_d(inst.get("fatos")).get(tipo))
    return _int(bloco.get("total"), len(_l(bloco.get("itens"))))


def _tem_fato(inst, tipo: str) -> bool:
    return tipo in _d(inst.get("fatos"))


def _base(caminho) -> str:
    texto = caminho if isinstance(caminho, str) else ""
    return texto.rsplit("/", 1)[-1] or texto


def _alvo(alvo) -> str:
    alvo = _d(alvo)
    partes = [f"{k} {v}" for k, v in alvo.items() if isinstance(v, (str, int)) and not isinstance(v, bool)]
    return ", ".join(partes[:3]) or "-"


def _eventos(inst) -> list:
    return [e for e in _l(inst.get("eventos")) if isinstance(e, dict)]


def _evento(inst, id_) -> dict | None:
    for e in _eventos(inst):
        if isinstance(id_, str) and e.get("id") == id_:
            return e
    return None


def _graves_24h(inst) -> int:
    contagem = _d(_d(inst.get("contagens")).get("eventos_24h"))
    return _int(contagem.get("alta")) + _int(contagem.get("critica"))


def _soma_serie(inst, nome: str) -> int:
    dados = _l(_d(_d(inst.get("series")).get("dados")).get(nome))
    return sum(p for p in dados if isinstance(p, int) and not isinstance(p, bool) and p > 0)


def _linhas_eventos(ctx, eventos) -> list:
    return [[ctx.data(e.get("quando")), _GRAVIDADE_TEXTO.get(e.get("gravidade"), _limpo(e.get("gravidade"))),
             e.get("titulo"), _alvo(e.get("entidade"))] for e in eventos]


_COLUNAS_EVENTOS = ["Quando", "Gravidade", "O quê", "Onde"]


# -- argumentos das ações ------------------------------------------------------------------
def _ip_da_mensagem(mensagem: str):
    """(ip canônico ou None, se havia algo com cara de IP)."""
    candidatos = [c for c in _E_IP.findall(mensagem) if "." in c.strip(".") or ":" in c]
    for c in candidatos:
        ip = higiene.ip_canonico(c.strip(".:"))
        if ip is not None:
            return ip, True
    return None, bool(candidatos)


def _acao(comando: str, argumentos: dict, texto: str) -> dict:
    if comando not in contrato.COMANDOS_COM_CONFIRMACAO and comando not in contrato.COMANDOS_DIRETOS:
        raise ValueError("comando fora da lista da tela")
    if comando in contrato.COMANDOS_COM_CONFIRMACAO:
        texto = f"{texto} {AVISO_CONFIRMACAO}"
    return {"comando": comando, "argumentos": dict(argumentos), "texto": _limpo(texto)}


def _proposta(intencao, titulo, linhas, comando, argumentos, texto) -> dict:
    return _resposta(intencao, titulo, linhas, acao=_acao(comando, argumentos, texto))


def _acao_desbloquear(ip_texto) -> dict:
    ip = higiene.ip_canonico(ip_texto) if isinstance(ip_texto, str) else None
    if ip is None:
        return _resposta("desbloquear_ip", "Desbloquear um IP",
                         ["Não reconheci o IP. Escreva assim: desbloquear 203.0.113.9 (IPv4 ou IPv6)."])
    return _proposta("desbloquear_ip", "Desbloquear um IP", [f"Pedido para desbloquear o IP {ip}."],
                     "desbloquear", {"ip": ip}, f"O Guardião vai soltar o IP {ip}.")


def _acao_isolar(minutos_texto) -> dict:
    minutos = int(minutos_texto) if isinstance(minutos_texto, str) and minutos_texto.isdigit() \
        and len(minutos_texto) <= 4 else None
    if minutos is None or not 1 <= minutos <= 60:
        return _resposta("isolar", "Isolar o servidor",
                         ["Diga por quantos minutos, de 1 a 60. Exemplo: isolar por 10 minutos."])
    texto = (f"O Guardião vai cortar a rede do servidor por {_plural(minutos, 'minuto', 'minutos')}, "
             "mantendo o SSH.")
    return _proposta("isolar", "Isolar o servidor", [f"Pedido para isolar o servidor por {minutos} min."],
                     "isolar", {"minutos": minutos}, texto)


def _acao_com_id(nome: str, id_texto) -> dict:
    desfazer = nome == "liberar"
    intencao = "desfazer_acao" if desfazer else "encerrar_acao"
    titulo = "Desfazer uma ação" if desfazer else "Encerrar um processo congelado"
    if not isinstance(id_texto, str) or not _E_ACAO.fullmatch(id_texto):
        return _resposta(intencao, titulo, ["Diga o número da ação, no formato ac- e 12 letras ou números "
                                            "(de 0 a 9 e de a a f). Exemplo: ac-0123456789ab."])
    if desfazer:
        return _proposta(intencao, titulo, [f"Pedido para desfazer a ação {id_texto}."], "desfazer",
                         {"id": id_texto}, f"O Guardião vai desfazer a ação {id_texto}.")
    return _proposta(intencao, titulo, [f"Pedido para encerrar o processo da ação {id_texto}."], "encerrar",
                     {"id": id_texto}, f"O Guardião vai encerrar o processo congelado pela ação {id_texto}.")


def _comando(mensagem: str):
    """Resposta para um comando exato ou falado, ou None se a mensagem não é comando."""
    texto = mensagem.strip()
    if texto.startswith("/"):
        bruto = texto.split()[0].lower()
        if bruto in _LEITURA:
            return ("intencao", _LEITURA[bruto])
        if bruto in _SIMPLES:
            return ("intencao", _SIMPLES[bruto])
        casou = _DESBLOQUEAR.fullmatch(texto)
        if casou or bruto == "/desbloquear":
            return ("pronta", _acao_desbloquear(casou.group(1) if casou else None))
        casou = _ISOLAR.fullmatch(texto)
        if casou or bruto == "/isolar":
            return ("pronta", _acao_isolar(casou.group(1) if casou else None))
        casou = _COM_ID.fullmatch(texto)
        if casou or bruto in ("/liberar", "/encerrar"):
            nome = casou.group(1) if casou else bruto[1:]
            return ("pronta", _acao_com_id(nome, casou.group(2) if casou else None))
        return None
    palavras = normalizar(texto)
    if not palavras:
        return None
    primeira = palavras[0]
    if primeira.startswith("desbloque") or primeira in ("desbanir", "desbane"):
        ip, _ = _ip_da_mensagem(texto)
        return ("pronta", _acao_desbloquear(ip))
    if primeira.startswith("isol"):
        numero = _E_NUMERO.search(texto)
        if numero:
            return ("pronta", _acao_isolar(numero.group(0)))
    return None


# -- glossário -----------------------------------------------------------------------------
_PERGUNTAS_GLOSSARIO = (("o", "que", "e"), ("que", "e"), ("oque", "e"), ("o", "que", "significa"),
                        ("que", "significa"), ("significa"), ("o", "que", "quer", "dizer"))


def _glossario(mensagem: str):
    palavras = normalizar(mensagem)
    resto = None
    for inicio in _PERGUNTAS_GLOSSARIO:
        inicio = inicio if isinstance(inicio, tuple) else (inicio,)
        if tuple(palavras[:len(inicio)]) == inicio:
            resto = palavras[len(inicio):]
            break
    if not resto:
        return None
    junto = " " + " ".join(resto) + " "
    for termo, item in _cache["termos"]:
        if termo and " " + " ".join(termo) + " " in junto:
            return _resposta("glossario", item["titulo"], list(item["texto"]),
                             sugestoes=["O que você sabe fazer?", "Está tudo bem?"])
    return None


# -- respostas: Estado ---------------------------------------------------------------------
def _r_tudo_bem(inst, vitais, ctx) -> dict:
    g = _d(inst.get("guardiao"))
    linhas, atencao = [], []
    modo = g.get("modo")
    linhas.append(f"Modo: {_MODO_TEXTO.get(modo, _limpo(modo))}.")
    if g.get("parado") is True:
        atencao.append("o Guardião está parado")
    disj = _d(g.get("disjuntor"))
    if disj.get("aberto") is True:
        linhas.append(f"Disjuntor aberto desde {ctx.data(disj.get('desde'))}: {_limpo(disj.get('motivo'))}.")
        atencao.append("o disjuntor está aberto")
    else:
        linhas.append("Disjuntor fechado.")
    graves = _graves_24h(inst)
    linhas.append(f"{_plural(graves, 'evento grave', 'eventos graves')} nas últimas 24 horas.")
    if graves:
        atencao.append(_plural(graves, "evento grave", "eventos graves"))
    valendo = len(_l(inst.get("valendo")))
    linhas.append(f"{_plural(valendo, 'ação', 'ações')} em vigor.")
    ciclo = _d(g.get("ciclo"))
    idade = ctx.idade(ciclo.get("inicio"))
    if idade is not None:
        linhas.append(f"Último ciclo {_ha(idade)}.")
        if idade > 120:
            atencao.append("o último ciclo foi há muito tempo")
    falhas = _d(ciclo.get("falhas"))
    if falhas:
        linhas.append("Falhas no último ciclo: " + ", ".join(_limpo(k, 60) for k in list(falhas)[:5]) + ".")
    erros = _d(inst.get("erros_de_coleta"))
    if erros:
        linhas.append(f"{_plural(len(erros), 'coleta com erro', 'coletas com erro')}: "
                      + ", ".join(f"{_limpo(k, 40)} ({_limpo(v, 60)})" for k, v in list(erros.items())[:5]) + ".")
    falta = [_limpo(x, 80) for x in _l(g.get("falta_para_proteger"))]
    if falta and modo != "proteger":
        linhas.append("Falta para proteger: " + ", ".join(falta) + ".")
    if atencao:
        linhas.append("Atenção: " + "; ".join(atencao) + ".")
    else:
        linhas.append("Nada grave nas últimas 24 horas.")
    return _resposta("tudo_bem", "Está tudo bem?", linhas)


def _r_modo_atual(inst, vitais, ctx) -> dict:
    g = _d(inst.get("guardiao"))
    linhas = [f"O Guardião está no modo {_MODO_TEXTO.get(g.get('modo'), _limpo(g.get('modo')))}."]
    if g.get("modo_guardado") and g.get("modo_guardado") != g.get("modo"):
        linhas.append(f"O modo escolhido no config é {_limpo(g.get('modo_guardado'))}; o modo em uso mudou "
                      "por segurança.")
    return _resposta("modo_atual", "Modo do Guardião", linhas)


def _r_falta_proteger(inst, vitais, ctx) -> dict:
    g = _d(inst.get("guardiao"))
    falta = [_limpo(x, 120) for x in _l(g.get("falta_para_proteger"))]
    if not falta:
        linhas = ["Não falta nada: o Guardião já pode ficar no modo proteger."]
    else:
        linhas = ["Para o modo proteger, ainda falta:"] + [f"- {x}" for x in falta]
    return _resposta("falta_proteger", "O que falta para proteger", linhas)


def _r_guardiao_funcionando(inst, vitais, ctx) -> dict:
    g = _d(inst.get("guardiao"))
    ciclo = _d(g.get("ciclo"))
    linhas = []
    idade = ctx.idade(ciclo.get("inicio"))
    if g.get("parado") is True:
        linhas.append("O Guardião está parado: não está vigiando.")
    elif idade is not None and idade > 120:
        linhas.append(f"Atenção: o último ciclo foi {_ha(idade)}. O vigia pode ter travado.")
    else:
        linhas.append("Sim, o Guardião está funcionando.")
    if idade is not None:
        linhas.append(f"Último ciclo (número {_int(ciclo.get('numero'))}) {_ha(idade)}, "
                      f"em {_int(ciclo.get('duracao_ms'))} ms.")
    if g.get("partida_em"):
        linhas.append(f"Ligado desde {ctx.data(g.get('partida_em'))}.")
    proprio = _d(g.get("proprio"))
    if _num(proprio.get("rss_kb")) is not None:
        linhas.append(f"Usa {_int(proprio.get('rss_kb')) // 1024} MB de memória.")
    tg = _d(g.get("telegram"))
    linhas.append("Telegram configurado." if tg.get("configurado") is True else "Telegram não configurado.")
    return _resposta("guardiao_funcionando", "O Guardião está funcionando?", linhas)


def _r_ia_funcionando(inst, vitais, ctx) -> dict:
    c = _d(inst.get("cerebro"))
    if c.get("ligado") is not True:
        linhas = ["A IA local está desligada no config. O Guardião funciona sem ela, só com as regras."]
    elif c.get("disponivel") is True:
        linhas = [f"Sim, a IA local está disponível (modelo {_limpo(c.get('modelo'), 60)}).",
                  f"Usou {_int(c.get('usado_na_hora'))} de {_int(c.get('orcamento_hora'))} perguntas nesta hora; "
                  f"{_plural(_int(c.get('fila')), 'pergunta', 'perguntas')} na fila."]
    else:
        linhas = [f"A IA local está ligada, mas fora do ar: {_limpo(c.get('motivo'), 120) or 'sem motivo'}."]
    return _resposta("ia_funcionando", "A IA local está funcionando?", linhas)


_MOTIVOS_AGENTE = {"texto_invisivel": "texto invisível", "endereco_de_api_trocado": "endereço de API trocado",
                   "comando_de_rede": "comando de rede", "pula_confirmacoes": "pula confirmações"}


def _r_ia_no_servidor(inst, vitais, ctx) -> dict:
    ia = inst.get("ia")
    if not isinstance(ia, dict):
        return _resposta("ia_no_servidor", "IA no servidor",
                         ["O Guardião ainda não publicou o quadro de IA. Ele aparece depois da próxima coleta."])
    servicos = [s for s in _l(ia.get("servicos")) if isinstance(s, dict)]
    clientes = [c for c in _l(ia.get("clientes")) if isinstance(c, dict)]
    chaves = [c for c in _l(ia.get("chaves")) if isinstance(c, dict)
              and (c.get("exposta_na_web") is True or c.get("legivel_por_outros") is True)]
    agentes = [a for a in _l(ia.get("agentes")) if isinstance(a, dict)]
    expostos = [s for s in servicos if s.get("publico") is True and s.get("aceito") is not True]
    estranhos = [c for c in clientes if c.get("aceito") is not True]
    linhas = [f"{_plural(len(expostos), 'serviço de IA aberto', 'serviços de IA abertos')} para fora sem você ter aceitado."
              if expostos else "Nenhum serviço de IA exposto.",
              f"{_plural(len(clientes), 'programa usa', 'programas usam')} a IA local agora; "
              f"{_plural(len(estranhos), 'desconhecido', 'desconhecidos')}.",
              f"{_plural(len(chaves), 'chave de IA exposta', 'chaves de IA expostas')} e "
              f"{_plural(_int(ia.get('agentes_total')), 'arquivo de agente', 'arquivos de agente')} com problema.",
              f"{_plural(_int(ia.get('iscas')), 'isca de IA vigiada', 'iscas de IA vigiadas')}.",
              "Veja o quadro IA no servidor na tela Ao vivo."]
    registros = [[_limpo(s.get("titulo") or s.get("servico"), 60), f"porta {_int(s.get('porta'))}",
                  "exposto" if s in expostos else ("aceito" if s.get("aceito") is True else "só no servidor")]
                 for s in servicos]
    registros += [[_base(c.get("exe")) or _limpo(c.get("unidade"), 60) or "?", "usa a IA local",
                   "desconhecido" if c in estranhos else "conhecido"] for c in estranhos]
    registros += [[_limpo(c.get("caminho"), MAX_CELULA), "chave de IA",
                   "exposta na web" if c.get("exposta_na_web") is True else "legível por outros"] for c in chaves]
    registros += [[_limpo(a.get("caminho"), MAX_CELULA), "arquivo de agente",
                   ", ".join(_MOTIVOS_AGENTE.get(m, "problema") for m in _l(a.get("motivos")))] for a in agentes]
    return _com_tabela("ia_no_servidor", "IA no servidor", linhas, ["O quê", "Tipo", "Situação"], registros)


# -- respostas: Acontecimentos -------------------------------------------------------------
def _r_aconteceu_hoje(inst, vitais, ctx) -> dict:
    contagem = _d(_d(inst.get("contagens")).get("eventos_24h"))
    total = sum(_int(v) for v in contagem.values())
    partes = [f"{_int(contagem.get(g))} de gravidade {_GRAVIDADE_TEXTO[g]}" for g in reversed(modelos.GRAVIDADES)
              if _int(contagem.get(g))]
    linhas = [f"{_plural(total, 'evento', 'eventos')} nas últimas 24 horas" + (": " + ", ".join(partes) if partes
                                                                                else "") + "."]
    acoes = _d(_d(inst.get("contagens")).get("acoes_24h"))
    if any(_int(v) for v in acoes.values()):
        linhas.append("Ações: " + ", ".join(f"{_int(v)} {_REGISTRO_TEXTO.get(k, _limpo(k, 30))}"
                                            for k, v in acoes.items() if _int(v)) + ".")
    eventos = [e for e in _eventos(inst) if ctx.nas_24h(e.get("quando"))]
    return _com_tabela("aconteceu_hoje", "O que aconteceu hoje", linhas, _COLUNAS_EVENTOS,
                       _linhas_eventos(ctx, eventos))


def _r_tentativas_invasao(inst, vitais, ctx) -> dict:
    falhas = _soma_serie(inst, "ssh_falhas")
    web = _soma_serie(inst, "web_erros")
    bloqueios = _soma_serie(inst, "bloqueios")
    linhas = [f"{_plural(falhas, 'tentativa', 'tentativas')} de login com falha no SSH nas últimas 24 horas.",
              f"{_plural(web, 'erro', 'erros')} em sites e {_plural(bloqueios, 'bloqueio', 'bloqueios')} no mesmo "
              "período."]
    ataques = [e for e in _eventos(inst) if ctx.nas_24h(e.get("quando")) and e.get("gravidade") in modelos.GRAVIDADES
               and modelos.indice(e["gravidade"]) >= modelos.indice("media")]
    if not ataques and not falhas:
        linhas.append("Nenhuma tentativa de invasão percebida nas últimas 24 horas.")
    return _com_tabela("tentativas_invasao", "Tentativas de invasão", linhas, _COLUNAS_EVENTOS,
                       _linhas_eventos(ctx, ataques))


def _r_eventos_graves(inst, vitais, ctx) -> dict:
    graves = [e for e in _eventos(inst) if e.get("gravidade") in ("alta", "critica")]
    linhas = [f"{_plural(_graves_24h(inst), 'evento grave', 'eventos graves')} nas últimas 24 horas."]
    return _com_tabela("eventos_graves", "Eventos graves", linhas, _COLUNAS_EVENTOS, _linhas_eventos(ctx, graves),
                       vazio="Nenhum evento grave guardado.")


def _r_ultimo_evento(inst, vitais, ctx) -> dict:
    eventos = _eventos(inst)
    if not eventos:
        return _resposta("ultimo_evento", "Último evento", ["Nenhum evento registrado."])
    e = eventos[0]
    linhas = [f"{_limpo(e.get('titulo'))} ({_GRAVIDADE_TEXTO.get(e.get('gravidade'), '?')}), "
              f"{ctx.data(e.get('quando'))} {ctx.ha(e.get('quando'))}.".replace("  ", " "),
              f"Onde: {_alvo(e.get('entidade'))}."]
    decisao = _d(e.get("decisao"))
    if decisao:
        linhas.append("Resposta prevista: " + (", ".join(_limpo(a, 40) for a in _l(decisao.get("acoes"))) or "nenhuma")
                      + ".")
    return _resposta("ultimo_evento", "Último evento", linhas)


def _r_o_que_fez(inst, vitais, ctx) -> dict:
    acoes = [a for a in _l(inst.get("acoes")) if isinstance(a, dict)]
    registros = [[ctx.data(a.get("ts")), _REGISTRO_TEXTO.get(a.get("registro"), _limpo(a.get("registro"))),
                  a.get("titulo"), _alvo(a.get("alvo")), a.get("motivo")] for a in acoes]
    linhas = [f"{_plural(len(acoes), 'registro', 'registros')} de ações recentes."]
    if any(a.get("registro") == "faria" for a in acoes):
        linhas.append("\"faria\" quer dizer que, no modo observar, o Guardião só anotou o que teria feito.")
    return _com_tabela("o_que_fez", "O que o Guardião fez", linhas, ["Quando", "Registro", "Ação", "Alvo", "Motivo"],
                       registros, vazio="Nenhuma ação registrada.")


# -- respostas: Bloqueios ------------------------------------------------------------------
def _bloqueios(inst) -> list:
    return [v for v in _l(inst.get("valendo")) if isinstance(v, dict) and "ip" in _d(v.get("alvo"))]


def _r_ips_bloqueados(inst, vitais, ctx) -> dict:
    valendo = _bloqueios(inst)
    registros = [[_d(v.get("alvo")).get("ip"), ctx.data(v.get("desde")),
                  ctx.data(v.get("expira_em")) if v.get("expira_em") else "sem prazo"] for v in valendo]
    linhas = [f"{_plural(len(valendo), 'IP bloqueado', 'IPs bloqueados')} pelo Guardião agora."]
    return _com_tabela("ips_bloqueados", "IPs bloqueados", linhas, ["IP", "Desde", "Até"], registros)


def _r_por_que_bloqueou(inst, vitais, ctx) -> dict:
    titulo = "Por que o IP foi bloqueado"
    ip, _ = _ip_da_mensagem(ctx.mensagem)
    if ip is None:
        return _resposta("por_que_bloqueou", titulo,
                         ["Diga o IP. Exemplo: por que o IP 203.0.113.9 foi bloqueado?"])
    achados = [v for v in _l(inst.get("valendo")) + _l(inst.get("acoes"))
               if isinstance(v, dict) and higiene.ip_canonico(_d(v.get("alvo")).get("ip")) == ip]
    if not achados:
        return _resposta("por_que_bloqueou", titulo, [f"Não há registro do IP {ip} nas últimas ações."])
    for item in achados:
        evento = _evento(inst, item.get("evento"))
        if evento:
            detector = evento.get("detector")
            try:
                nome = modelos.do_catalogo("detectores", detector)["titulo"]
            except modelos.ContratoInvalido:
                nome = evento.get("titulo")
            resumo = _d(evento.get("resumo"))
            detalhe = ", ".join(f"{_limpo(k, 30)}: {_limpo(v, 60)}" for k, v in list(resumo.items())[:4]
                                if isinstance(v, (str, int, float)) and not isinstance(v, bool))
            linhas = [f"O IP {ip} foi pego por: {_limpo(nome)} ({_limpo(detector, 10)}).",
                      f"Quando: {ctx.data(evento.get('quando'))}."]
            if detalhe:
                linhas.append(f"Detalhes: {detalhe}.")
            return _resposta("por_que_bloqueou", titulo, linhas)
    item = achados[0]
    quando = item.get("desde") or item.get("ts")
    linhas = [f"Há registro do IP {ip} ({_limpo(item.get('titulo'))}, {ctx.data(quando)}), mas sem evento ligado."]
    if item.get("motivo"):
        linhas.append(f"Motivo anotado: {_limpo(item.get('motivo'))}.")
    else:
        linhas.append("Pode ter sido um pedido do dono ou um bloqueio de antes do último reinício.")
    return _resposta("por_que_bloqueou", titulo, linhas)


def _r_desbloquear_ip(inst, vitais, ctx) -> dict:
    ip, _ = _ip_da_mensagem(ctx.mensagem)
    return _acao_desbloquear(ip)


def _r_em_vigor(inst, vitais, ctx) -> dict:
    valendo = [v for v in _l(inst.get("valendo")) if isinstance(v, dict)]
    registros = [[v.get("titulo"), _alvo(v.get("alvo")), ctx.data(v.get("desde")),
                  ctx.data(v.get("expira_em")) if v.get("expira_em") else "sem prazo", v.get("id")] for v in valendo]
    linhas = [f"{_plural(len(valendo), 'ação', 'ações')} em vigor."]
    return _com_tabela("em_vigor", "Ações em vigor", linhas, ["Ação", "Alvo", "Desde", "Até", "Número"], registros)


# -- respostas: Rede -----------------------------------------------------------------------
def _linhas_escuta(itens) -> list:
    return [[str(_int(e.get("porta"))), _limpo(e.get("proto"), 10), _base(e.get("exe")) or "?",
             _alcance(e.get("alcance"))] for e in itens]


def _r_portas_abertas(inst, vitais, ctx) -> dict:
    itens = _itens(inst, "escuta")
    publicas = [e for e in itens if e.get("alcance") in higiene.ALCANCES_PUBLICOS]
    linhas = [f"Há {_plural(_total(inst, 'escuta'), 'porta', 'portas')} em escuta; "
              f"{len(publicas)} aceitam conexão de fora."]
    return _com_tabela("portas_abertas", "Portas em escuta", linhas, ["Porta", "Protocolo", "Programa", "Alcance"],
                       _linhas_escuta(itens))


def _r_portas_publicas(inst, vitais, ctx) -> dict:
    publicas = [e for e in _itens(inst, "escuta") if e.get("alcance") in higiene.ALCANCES_PUBLICOS]
    linhas = [f"{_plural(len(publicas), 'porta aceita', 'portas aceitam')} conexão de fora."]
    return _com_tabela("portas_publicas", "Portas abertas para fora", linhas,
                       ["Porta", "Protocolo", "Programa", "Alcance"], _linhas_escuta(publicas))


def _r_conexoes_saida(inst, vitais, ctx) -> dict:
    itens = _itens(inst, "conexao_saida")
    registros = [[_base(c.get("exe")), c.get("ip_remoto"), str(_int(c.get("porta_remota"))),
                  str(_int(c.get("conexoes")))] for c in itens]
    linhas = [f"{_plural(_total(inst, 'conexao_saida'), 'destino', 'destinos')} de conexões de saída."]
    return _com_tabela("conexoes_saida", "Conexões de saída", linhas, ["Programa", "Destino", "Porta", "Conexões"],
                       registros)


def _r_firewall(inst, vitais, ctx) -> dict:
    fw = (_itens(inst, "firewall") or [{}])[0]
    tabela = (_itens(inst, "tabela_guardiao") or [{}])[0]
    if not fw and not tabela:
        return _resposta("firewall", "Firewall", ["O Guardião ainda não leu o firewall."])
    linhas = []
    if fw.get("ufw_ativo") is True:
        linhas.append(f"O UFW está ativo: entrada {_limpo(fw.get('ufw_entrada'), 20)}, "
                      f"saída {_limpo(fw.get('ufw_saida'), 20)}.")
    elif fw.get("ufw_instalado") is True:
        linhas.append("O UFW está instalado, mas desligado.")
    else:
        linhas.append("O UFW não está instalado.")
    if fw.get("entrada_padrao"):
        linhas.append(f"Política de entrada no nftables: {_limpo(fw.get('entrada_padrao'), 20)}.")
    if tabela.get("presente") is True:
        linhas.append(f"A tabela do Guardião está presente, com {_int(tabela.get('regras'))} regras.")
    elif tabela:
        linhas.append("Atenção: a tabela do Guardião não está no firewall.")
    return _resposta("firewall", "Firewall", linhas)


# -- respostas: Acessos --------------------------------------------------------------------
def _linhas_sessoes(ctx, itens) -> list:
    return [[s.get("usuario"), s.get("ip_origem") or "local", ctx.data(s.get("desde")), s.get("terminal")]
            for s in itens]


_COLUNAS_SESSOES = ["Usuário", "Origem", "Desde", "Terminal"]


def _r_quem_entrou(inst, vitais, ctx) -> dict:
    entradas = _soma_serie(inst, "ssh_entradas")
    itens = _itens(inst, "sessao")
    linhas = [f"{_plural(entradas, 'entrada', 'entradas')} pelo SSH nas últimas 24 horas.",
              f"{_plural(len(itens), 'sessão aberta', 'sessões abertas')} agora."]
    return _com_tabela("quem_entrou", "Quem entrou no servidor", linhas, _COLUNAS_SESSOES,
                       _linhas_sessoes(ctx, itens), hostis=(3,))


def _r_logins_falhos(inst, vitais, ctx) -> dict:
    falhas = _soma_serie(inst, "ssh_falhas")
    eventos = [e for e in _eventos(inst) if str(e.get("detector", "")).startswith("DAC")]
    registros = [[ctx.data(e.get("quando")), _d(e.get("entidade")).get("ip") or _alvo(e.get("entidade")),
                  str(_d(e.get("resumo")).get("falhas", "?")), _d(e.get("hostil")).get("usuario", "")]
                 for e in eventos]
    linhas = [f"{_plural(falhas, 'tentativa', 'tentativas')} de login com falha nas últimas 24 horas."]
    return _com_tabela("logins_falhos", "Tentativas de login com falha", linhas,
                       ["Quando", "IP", "Falhas", "Usuário tentado"], registros, hostis=(3,))


def _r_sessoes_abertas(inst, vitais, ctx) -> dict:
    itens = _itens(inst, "sessao")
    linhas = [f"{_plural(len(itens), 'sessão aberta', 'sessões abertas')}."]
    return _com_tabela("sessoes_abertas", "Sessões abertas", linhas, _COLUNAS_SESSOES, _linhas_sessoes(ctx, itens),
                       hostis=(3,))


def _r_chaves_ssh(inst, vitais, ctx) -> dict:
    itens = _itens(inst, "chave_autorizada")
    registros = [[c.get("usuario"), c.get("tipo"), c.get("impressao"), c.get("arquivo")] for c in itens]
    linhas = [f"{_plural(_total(inst, 'chave_autorizada'), 'chave autorizada', 'chaves autorizadas')} a entrar "
              "pelo SSH."]
    return _com_tabela("chaves_ssh", "Chaves SSH autorizadas", linhas, ["Usuário", "Tipo", "Impressão", "Arquivo"],
                       registros)


def _r_usuarios(inst, vitais, ctx) -> dict:
    if not _tem_fato(inst, "usuario"):
        return _resposta("usuarios", "Usuários do servidor", ["O Guardião não tem a lista de contas agora."])
    itens = _itens(inst, "usuario")
    login = [u for u in itens if u.get("shell_de_login") is True]
    registros = [[u.get("nome"), str(_int(u.get("uid"))), u.get("shell"),
                  "sistema" if u.get("de_sistema") is True else "pessoa"] for u in login]
    linhas = [f"{_plural(_total(inst, 'usuario'), 'conta', 'contas')} no servidor; "
              f"{len(login)} podem entrar com terminal."]
    return _com_tabela("usuarios", "Usuários do servidor", linhas, ["Conta", "UID", "Shell", "Tipo"], registros)


# -- respostas: Processos ------------------------------------------------------------------
def _suspeito(p: dict) -> bool:
    exe = p.get("exe") if isinstance(p.get("exe"), str) else ""
    return (exe.startswith(_PASTAS_SUSPEITAS) or p.get("exe_apagado") is True or p.get("exe_em_memoria") is True
            or p.get("exe_confere") is False)


def _linhas_processos(itens) -> list:
    return [[str(_int(p.get("pid"))), _base(p.get("exe")) or "?", p.get("usuario"),
             f"{_num(p.get('cpu_pct')) or 0:.1f}%", p.get("cmdline")] for p in itens]


_COLUNAS_PROCESSOS = ["PID", "Programa", "Usuário", "Processador", "Linha de comando"]


def _r_processos_suspeitos(inst, vitais, ctx) -> dict:
    itens = [p for p in _itens(inst, "processo") if _suspeito(p)]
    linhas = [f"{_plural(len(itens), 'processo suspeito', 'processos suspeitos')} (programa em pasta temporária, "
              "apagado ou só na memória)."]
    if not itens:
        linhas = ["Nenhum processo com cara de suspeito agora."]
    return _com_tabela("processos_suspeitos", "Processos suspeitos", linhas, _COLUNAS_PROCESSOS,
                       _linhas_processos(itens), hostis=(4,))


def _r_congelados(inst, vitais, ctx) -> dict:
    valendo = [v for v in _l(inst.get("valendo")) if isinstance(v, dict) and "congelar" in str(v.get("tipo"))]
    registros = [[_alvo(v.get("alvo")), ctx.data(v.get("desde")),
                  ctx.data(v.get("expira_em")) if v.get("expira_em") else "sem prazo", v.get("id")] for v in valendo]
    linhas = [f"{_plural(len(valendo), 'processo congelado', 'processos congelados')}."]
    return _com_tabela("congelados", "Processos congelados", linhas, ["Processo", "Desde", "Até", "Número"],
                       registros)


def _r_servidor_lento(inst, vitais, ctx) -> dict:
    linhas = []
    v = _d(vitais)
    if not vitais or not _int(v.get("pontos")):
        linhas.append("Os sinais vitais ainda não chegaram; olho só os processos.")
    else:
        if _num(v.get("cpu_1min")) is not None:
            linhas.append(f"Processador: {_num(v.get('cpu_1min')):.0f}% em média no último minuto.")
        if _num(v.get("mem_usada_pct")) is not None:
            linhas.append(f"Memória: {_num(v.get('mem_usada_pct')):.0f}% em uso.")
        carga = [x for x in _l(v.get("carga")) if _num(x) is not None]
        if carga:
            linhas.append("Carga: " + ", ".join(f"{x:.2f}" for x in carga[:3]) + " (1, 5 e 15 minutos).")
        swap = _num(v.get("swap_usada_kb"))
        if swap:
            linhas.append(f"Swap em uso: {int(swap) // 1024} MB (memória faltando deixa tudo lento).")
        if (_num(v.get("cpu_1min")) or 0) < 50 and (_num(v.get("mem_usada_pct")) or 0) < 85:
            linhas.append("Processador e memória estão folgados agora.")
    processos = sorted(_itens(inst, "processo"), key=lambda p: -(_num(p.get("cpu_pct")) or 0))[:5]
    return _com_tabela("servidor_lento", "Por que o servidor está lento", linhas, _COLUNAS_PROCESSOS,
                       _linhas_processos(processos), hostis=(4,))


# -- respostas: Persistência ---------------------------------------------------------------
def _r_agendamentos(inst, vitais, ctx) -> dict:
    itens = _itens(inst, "agendamento")
    registros = [[a.get("origem"), a.get("usuario"), a.get("horario"), a.get("comando")] for a in itens]
    linhas = [f"{_plural(_total(inst, 'agendamento'), 'agendamento', 'agendamentos')} no servidor."]
    por_tipo = _d(_d(_d(inst.get("base")).get("diferencas")).get("por_tipo"))
    if _int(por_tipo.get("agendamento")):
        linhas.append(f"{_int(por_tipo.get('agendamento'))} diferente(s) da linha de base.")
    return _com_tabela("agendamentos", "Agendamentos", linhas, ["Origem", "Usuário", "Horário", "Comando"],
                       registros, hostis=(3,))


def _r_mudancas_base(inst, vitais, ctx) -> dict:
    base = _d(inst.get("base"))
    if not base.get("aprovada_em"):
        return _resposta("mudancas_base", "Mudanças em relação à linha de base",
                         ["Ainda não há linha de base aprovada. Peça uma proposta e aprove."])
    dif = base.get("diferencas")
    linhas = [f"Linha de base aprovada em {ctx.data(base.get('aprovada_em'))}."]
    if not isinstance(dif, dict) or not _int(dif.get("total")):
        linhas.append("Nada mudou em relação à linha de base.")
        return _resposta("mudancas_base", "Mudanças em relação à linha de base", linhas)
    linhas.append(f"{_plural(_int(dif.get('total')), 'diferença', 'diferenças')}.")
    registros = [[k, str(_int(v))] for k, v in _d(dif.get("por_tipo")).items()]
    return _com_tabela("mudancas_base", "Mudanças em relação à linha de base", linhas, ["Tipo", "Diferenças"],
                       registros)


# -- respostas: Sites e serviços -----------------------------------------------------------
def _r_site_no_ar(inst, vitais, ctx) -> dict:
    web = [e for e in _itens(inst, "escuta") if _int(e.get("porta")) in (80, 443)]
    publicas = [e for e in web if e.get("alcance") in higiene.ALCANCES_PUBLICOS]
    linhas = ["O Guardião vê o servidor por dentro; ele não testa o site de fora."]
    portas = sorted({_int(e.get("porta")) for e in publicas})
    if portas:
        linhas.append(("Escutando para fora na porta " if len(portas) == 1 else "Escutando para fora nas portas ")
                      + " e ".join(str(p) for p in portas) + ".")
    else:
        linhas.append("Nada escuta para fora nas portas 80 e 443.")
    registros = []
    for s in _itens(inst, "servico"):
        nome = s.get("nome") if isinstance(s.get("nome"), str) else ""
        if nome.split(".")[0].startswith(_SERVICOS_WEB):
            registros.append(["serviço", nome, _limpo(s.get("estado"), 20) + (" (falhou)" if s.get("falhou") is True
                                                                              else "")])
    for c in _itens(inst, "conteiner"):
        registros.append(["contêiner", c.get("nome"), "rodando" if c.get("rodando") is True else "parado"])
    for e in web:
        registros.append(["porta", f"{_int(e.get('porta'))} ({_base(e.get('exe'))})", _alcance(e.get("alcance"))])
    if any(r[0] == "serviço" and "falhou" in r[2] for r in registros) or not portas:
        linhas.append("Atenção: confira o site de fora, por um navegador.")
    return _com_tabela("site_no_ar", "O site está no ar?", linhas, ["Tipo", "Nome", "Estado"], registros)


def _r_conteineres(inst, vitais, ctx) -> dict:
    docker = (_itens(inst, "docker") or [{}])[0]
    itens = _itens(inst, "conteiner")
    linhas = []
    if docker:
        linhas.append(f"Docker {_limpo(docker.get('estado'), 20)}, com "
                      f"{_plural(_int(docker.get('conteineres')), 'contêiner', 'contêineres')}.")
    registros = [[c.get("nome"), c.get("imagem"), "rodando" if c.get("rodando") is True else "parado",
                  ", ".join(_limpo(p, 60) for p in _l(c.get("publicadas"))[:3]) or "-",
                  "sim" if c.get("privilegiado") is True else "não"] for c in itens]
    return _com_tabela("conteineres", "Contêineres", linhas, ["Nome", "Imagem", "Estado", "Portas", "Privilegiado"],
                       registros, vazio="Nenhum contêiner visto.")


def _r_bancos(inst, vitais, ctx) -> dict:
    registros = []
    for e in _itens(inst, "escuta"):
        porta = _int(e.get("porta"))
        if porta in _PORTAS_BANCO:
            fora = e.get("alcance") in higiene.ALCANCES_PUBLICOS
            registros.append([_PORTAS_BANCO[porta], str(porta), _alcance(e.get("alcance")),
                              "exposto" if fora else "só local"])
    linhas = [f"{_plural(len(registros), 'banco de dados escutando', 'bancos de dados escutando')}."]
    if any(r[3] == "exposto" for r in registros):
        linhas.append("Atenção: há banco de dados aceitando conexão de fora.")
    for r in _itens(inst, "redis"):
        if r.get("exige_senha") is False:
            linhas.append("Atenção: o Redis não exige senha.")
    sem_senha = [m for m in _itens(inst, "mysql_conta") if m.get("sem_senha") is True]
    if sem_senha:
        linhas.append(f"Atenção: {_plural(len(sem_senha), 'conta', 'contas')} do MySQL sem senha.")
    return _com_tabela("bancos", "Bancos de dados", linhas, ["Banco", "Porta", "Alcance", "Situação"], registros)


def _r_certificados(inst, vitais, ctx) -> dict:
    itens = sorted(_itens(inst, "certificado"), key=lambda c: _int(c.get("dias_restantes"), 99999))
    registros = [[c.get("sujeito"), ctx.data(c.get("fim")), str(_int(c.get("dias_restantes"))),
                  "sim" if c.get("autoassinado") is True else "não"] for c in itens]
    linhas = [f"{_plural(len(itens), 'certificado', 'certificados')} encontrado(s)."]
    vencendo = [c for c in itens if _int(c.get("dias_restantes"), 99999) < 15]
    if vencendo:
        linhas.append(f"Atenção: {_plural(len(vencendo), 'certificado vence', 'certificados vencem')} em menos de "
                      "15 dias.")
    return _com_tabela("certificados", "Certificados", linhas, ["Nome", "Vence em", "Dias", "Autoassinado"],
                       registros)


# -- respostas: Manutenção -----------------------------------------------------------------
def _r_atualizacoes(inst, vitais, ctx) -> dict:
    p = (_itens(inst, "pacotes") or [{}])[0]
    if not p:
        return _resposta("atualizacoes", "Atualizações pendentes", ["O Guardião ainda não olhou os pacotes."])
    linhas = [f"{_plural(_int(p.get('pendentes')), 'atualização pendente', 'atualizações pendentes')}, "
              f"{_int(p.get('pendentes_seguranca'))} de segurança."]
    lista = [_limpo(x, 40) for x in _l(p.get("lista_seguranca"))[:10]]
    if lista:
        linhas.append("De segurança: " + ", ".join(lista) + ".")
    linhas.append("Atualizações automáticas ligadas." if p.get("automaticas_ligadas") is True
                  else "Atualizações automáticas desligadas.")
    if p.get("reinicio_pendente") is True:
        linhas.append("O servidor precisa reiniciar para terminar uma atualização.")
    return _resposta("atualizacoes", "Atualizações pendentes", linhas)


def _r_backup(inst, vitais, ctx) -> dict:
    b = (_itens(inst, "backup") or [{}])[0]
    if not b:
        return _resposta("backup", "Backup", ["O Guardião não encontrou informação de backup."])
    linhas = []
    if b.get("ultimo"):
        linhas.append(f"Última cópia em {ctx.data(b.get('ultimo'))} ({ctx.ha(b.get('ultimo')) or '?'}), "
                      f"com {_limpo(b.get('ferramenta'), 30) or 'ferramenta desconhecida'}.")
    else:
        linhas.append("Nenhuma cópia encontrada.")
    linhas.append(f"Situação: {_limpo(b.get('estado'), 30)}; {_plural(_int(b.get('copias')), 'cópia', 'cópias')}; "
                  + ("guardadas fora do servidor." if b.get("remoto") is True else "guardadas só neste servidor."))
    if _int(b.get("idade_h")) > 36:
        linhas.append("Atenção: o backup está atrasado.")
    return _resposta("backup", "Backup", linhas)


def _r_disco(inst, vitais, ctx) -> dict:
    itens = _itens(inst, "disco")
    registros = [[d.get("montagem"), f"{_int(d.get('uso_pct'))}%", f"{_int(d.get('livre_kb')) // 1048576} GB",
                  f"{_int(d.get('inodes_uso_pct'))}%"] for d in itens]
    cheios = [d for d in itens if _int(d.get("uso_pct")) >= 90 or _int(d.get("inodes_uso_pct")) >= 90]
    linhas = ["Atenção: " + _plural(len(cheios), "disco quase cheio", "discos quase cheios") + "."] if cheios \
        else ["Nenhum disco passa de 90% de uso."]
    return _com_tabela("disco", "Espaço em disco", linhas, ["Montagem", "Uso", "Livre", "Inodes"], registros)


def _titulo_verificacao(id_) -> str:
    try:
        return modelos.do_catalogo("verificacoes", id_)["titulo"]
    except modelos.ContratoInvalido:
        return _limpo(id_, 20)


def _r_o_que_corrigir(inst, vitais, ctx) -> dict:
    resultados = [r for r in _l(_d(inst.get("checklist")).get("resultados"))
                  if isinstance(r, dict) and r.get("veredito") == "falhou"]
    resultados.sort(key=lambda r: -(modelos.indice(r["gravidade"]) if r.get("gravidade") in modelos.GRAVIDADES
                                    else 0))
    registros = [[r.get("id"), _GRAVIDADE_TEXTO.get(r.get("gravidade"), "?"), _titulo_verificacao(r.get("id")),
                  r.get("encontrado")] for r in resultados[:10]]
    if not resultados:
        linhas = ["Nenhuma verificação falhou no último checklist."]
    else:
        linhas = [f"{_plural(len(resultados), 'verificação falhou', 'verificações falharam')}, da mais grave para "
                  "a mais leve."]
        if len(resultados) > 10:
            linhas.append(f"e mais {len(resultados) - 10}")
    return _com_tabela("o_que_corrigir", "O que corrigir", linhas, ["Item", "Gravidade", "O quê", "Encontrado"],
                       registros)


def _r_como_corrigir(inst, vitais, ctx) -> dict:
    from guardiao.checklist import CORRECOES
    from guardiao.checklist.registro import correcao

    conhecidos = set(modelos.ids_do_catalogo("verificacoes"))
    id_ = None
    for letras, numero in _E_VERIFICACAO.findall(ctx.mensagem):
        candidato = f"{letras.upper()}-{numero}"
        if candidato in conhecidos:
            id_ = candidato
            break
    if id_ is None:
        return _resposta("como_corrigir", "Como corrigir uma verificação",
                         ["Diga qual item, por exemplo: como corrigir SSH-01?",
                          "A lista do que falhou sai em: o que eu preciso corrigir?"])
    c = correcao(id_, CORRECOES)
    linhas = [f"{id_}: {c['titulo']}.", c["motivo"]]
    linhas += [f"{n}. {p}" for n, p in enumerate(c["passos"], 1)]
    if c["aviso"]:
        linhas.append(f"Cuidado: {c['aviso']}")
    return _resposta("como_corrigir", "Como corrigir uma verificação", [x for x in linhas if x])


# -- respostas: Ações ----------------------------------------------------------------------
def _r_parar(inst, vitais, ctx) -> dict:
    return _proposta("parar", "Parar o Guardião", ["Parar faz o Guardião deixar de vigiar até você retomar."],
                     "parar", {}, "O Guardião vai parar de vigiar e de agir.")


def _r_retomar(inst, vitais, ctx) -> dict:
    return _proposta("retomar", "Retomar o Guardião", ["Retomar faz o Guardião voltar a vigiar."], "retomar", {},
                     "O Guardião vai voltar a vigiar no próximo ciclo.")


def _r_mudar_modo(inst, vitais, ctx) -> dict:
    palavras = set(normalizar(ctx.mensagem))
    escolhidos = [m for m in ("observar", "proteger") if m in palavras or m[:-1] + "ndo" in palavras]
    if len(escolhidos) != 1:
        return _resposta("mudar_modo", "Mudar o modo",
                         ["Diga qual modo: observar (só avisa) ou proteger (age sozinho).",
                          "Exemplo: mudar para o modo proteger."])
    modo = escolhidos[0]
    return _proposta("mudar_modo", "Mudar o modo", [f"Pedido para mudar para o modo {modo}."], "modo",
                     {"modo": modo}, f"O Guardião vai passar para o modo {_MODO_TEXTO[modo]}.")


def _r_soltar_tudo(inst, vitais, ctx) -> dict:
    return _proposta("soltar_tudo", "Soltar tudo", ["Soltar tudo remove todos os bloqueios do Guardião de uma vez."],
                     "soltar_tudo", {}, "O Guardião vai remover todos os bloqueios dele.")


def _r_isolar(inst, vitais, ctx) -> dict:
    numero = _E_NUMERO.search(ctx.mensagem)
    return _acao_isolar(numero.group(0) if numero else None)


def _r_testar_alerta(inst, vitais, ctx) -> dict:
    return _proposta("testar_alerta", "Testar o alerta", ["Vou pedir uma mensagem de teste pelo Telegram."],
                     "testar_alerta", {}, "O Guardião vai mandar uma mensagem de teste ao seu Telegram.")


def _r_rodar_checklist(inst, vitais, ctx) -> dict:
    return _proposta("rodar_checklist", "Rodar o checklist", ["O checklist confere a configuração do servidor."],
                     "rodar_checklist", {}, "O Guardião vai rodar o checklist no próximo ciclo.")


def _r_propor_base(inst, vitais, ctx) -> dict:
    return _proposta("propor_base", "Propor a linha de base",
                     ["A proposta é uma foto do servidor de agora, para você conferir e aprovar."],
                     "propor_base", {}, "O Guardião vai montar uma proposta de linha de base.")


def _r_aprovar_base(inst, vitais, ctx) -> dict:
    return _proposta("aprovar_base", "Aprovar a linha de base",
                     ["Aprovar diz ao Guardião que o servidor de agora é o normal."],
                     "aprovar_base", {}, "O Guardião vai aprovar a proposta de linha de base.")


def _r_desfazer_acao(inst, vitais, ctx) -> dict:
    casou = _E_ACAO.search(ctx.mensagem)
    return _acao_com_id("liberar", casou.group(0) if casou else None)


def _r_encerrar_acao(inst, vitais, ctx) -> dict:
    casou = _E_ACAO.search(ctx.mensagem)
    return _acao_com_id("encerrar", casou.group(0) if casou else None)


# -- respostas: Ajuda ----------------------------------------------------------------------
def _r_ajuda(inst, vitais, ctx) -> dict:
    grupos: dict = {}
    for item in catalogo()["intencoes"]:
        grupos.setdefault(item["grupo"], item["exemplos"][0])
    linhas = ["Respondo com o que o Guardião está vendo neste servidor. Exemplos:"]
    linhas += [f"{g}: {ex}" for g, ex in grupos.items()]
    linhas.append("Também explico termos: o que é linha de base, disjuntor, quarentena, ensaio.")
    return _resposta("ajuda", "O que eu sei responder", linhas)


RESPOSTAS = {nome[3:]: funcao for nome, funcao in dict(globals()).items()
             if nome.startswith("_r_") and callable(funcao)}
# Respostas que não precisam do instantâneo.
SEM_INSTANTANEO = frozenset({"parar", "retomar", "mudar_modo", "soltar_tudo", "isolar", "testar_alerta",
                             "rodar_checklist", "propor_base", "aprovar_base", "desfazer_acao", "encerrar_acao",
                             "desbloquear_ip", "ajuda", "como_corrigir"})


def _por_intencao(id_, mensagem, instantaneo, vitais, agora_iso) -> dict:
    if not isinstance(instantaneo, dict) and id_ not in SEM_INSTANTANEO:
        return _resposta(id_, SEM_DADOS_TITULO, [SEM_DADOS_LINHA])
    ctx = _Ctx(mensagem, agora_iso, instantaneo)
    return RESPOSTAS[id_](_d(instantaneo), vitais if isinstance(vitais, dict) else None, ctx)


def responder(mensagem, instantaneo, vitais, agora_iso: str) -> dict:
    """A resposta da seção 12: intenção, título, linhas, tabela, ação proposta, opções e sugestões."""
    catalogo()
    mensagem = higiene.limpar(mensagem if isinstance(mensagem, str) else "", contrato.MAX_MENSAGEM_CONVERSA)
    if not mensagem.strip():
        return _resposta(None, VAZIA, [], sugestoes=sugestoes_iniciais())
    comando = _comando(mensagem)
    if comando is not None:
        tipo, valor = comando
        if tipo == "pronta":
            return valor
        return _por_intencao(valor, mensagem, instantaneo, vitais, agora_iso)
    glossario = _glossario(mensagem)
    if glossario is not None:
        return glossario
    id_, opcoes = escolher(mensagem)
    if id_ is not None:
        return _por_intencao(id_, mensagem, instantaneo, vitais, agora_iso)
    if opcoes:
        frases = [_cache["por_id"][o]["exemplos"][0] for o in opcoes]
        return _resposta(None, DUVIDA, [], opcoes=frases, sugestoes=[])
    return _resposta(None, NAO_ENTENDI, [NAO_ENTENDI_LINHA], sugestoes=sugestoes_iniciais())


def pedido_de_explicacao(mensagem, resposta) -> dict | None:
    """Pergunta e linhas para a IA local explicar, sem colunas hostis. None quando não vale a pena."""
    if not isinstance(resposta, dict):
        return None
    intencao = resposta.get("intencao")
    if intencao in (None, "glossario", "ajuda") or resposta.get("acao_proposta") is not None \
            or resposta.get("titulo") == SEM_DADOS_TITULO:
        return None
    linhas = [_limpo(x) for x in _l(resposta.get("linhas"))]
    tabela = resposta.get("tabela")
    if isinstance(tabela, dict):
        hostis = set(_l(tabela.get("colunas_hostis")))
        for registro in _l(tabela.get("linhas")):
            partes = [_limpo(c, MAX_CELULA) for n, c in enumerate(_l(registro)) if n not in hostis]
            linhas.append(" | ".join(p for p in partes if p))
    linhas = [x[:MAX_LINHA] for x in linhas if x][:MAX_LINHAS_EXPLICAR]
    if not linhas:
        return None
    pedido = {"pergunta": _limpo(mensagem, contrato.MAX_MENSAGEM_CONVERSA), "linhas": linhas}
    while len(json.dumps(pedido, ensure_ascii=False).encode("utf-8")) > contrato.MAX_PEDIDO_EXPLICAR \
            and len(pedido["linhas"]) > 1:
        pedido["linhas"].pop()
    return pedido


__all__ = ["catalogo", "conferir", "normalizar", "escolher", "responder", "pedido_de_explicacao",
           "sugestoes_iniciais", "RESPOSTAS"]
