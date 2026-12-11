"""Contratos de dados do guardião (Anexo C do projeto).

Tudo o que passa de um módulo a outro é um destes tipos. Eles são imutáveis e
se conferem na construção: um objeto que existe está dentro do contrato. Texto
controlado por terceiros fica separado em campos marcados como hostis, que
nunca entram no diário (`sem_hostis`).

Os catálogos (`guardiao/catalogo/*.json`) são a fonte da verdade dos tipos de
fato, dos detectores, das ações e das perguntas; este módulo os carrega e
confere fatos, eventos e ações contra eles.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import MISSING, dataclass, fields
from functools import lru_cache
from pathlib import Path

from . import higiene, tempo

GRAVIDADES = ("info", "baixa", "media", "alta", "critica")
VEREDITOS = ("passou", "falhou", "nao_se_aplica", "erro")
MODOS = ("parado", "observar", "contencao", "proteger")
ORIGENS = ("regra", "regra+cerebro", "dono")
ORIGENS_DE_DECISAO = ("regra", "regra+cerebro")
ORIGENS_DE_RESPOSTA = ("modelo", "cache")
# Valores do campo `registro` de uma linha do diário.
REGISTROS = ("intencao", "feito", "falhou", "incerto", "divergente", "desfeito", "expirado", "reaplicado",
             "negado", "faria", "disjuntor", "retomada", "modo", "base_aprovada", "config", "painel")
TIPOS_DE_PASSO = ("regra", "pergunta")
# Ação que não se desfaz só é aceita quando a regra, sozinha, já deu esta gravidade.
GRAVIDADE_IRREVERSIVEL = "alta"
CATALOGOS = {"fatos": ("tipos", "tipo"), "detectores": ("detectores", "id"), "acoes": ("acoes", "tipo"),
             "perguntas": ("perguntas", "id"), "verificacoes": ("verificacoes", "id")}
TIPOS_DE_CAMPO = ("str", "int", "float", "bool", "lista_str", "lista_int", "dict")
FORMATOS = ("caminho", "instante", "ip", "duracao", "modo", "sha256")

LIMITE_HOSTIL = 8192    # caracteres de um campo hostil
LIMITE_CHAVE = higiene.TAMANHO_MAX_CAMINHO + 112  # uma chave pode conter um caminho codificado

_E_TIPO = re.compile(r"[a-z][a-z0-9_]{1,39}")
_E_CHAVE = re.compile(r"[\x21-\x7e]+")
_E_HEX16 = re.compile(r"[0-9a-f]{16}")
_E_ID_EVENTO = re.compile(r"ev-[0-9a-f]{12}")
_E_ID_ACAO = re.compile(r"ac-[0-9a-f]{12}")
_E_DETECTOR = re.compile(r"D[A-Z]{2}-[0-9]{2}")
_E_VERIFICACAO = re.compile(r"[A-Z]{2,3}-[0-9]{2}")  # FW-01, SSH-01
_E_PERGUNTA = re.compile(r"P-[0-9]{2}")
_E_LETRA = re.compile(r"[A-Z]")
_E_EVENTO_OPCIONAL = re.compile(r"(ev-[0-9a-f]{12})?")
_E_AVISO = re.compile(r"[a-z0-9_.-]{0,80}")
_E_REGRA = re.compile(r"[a-z][a-z0-9_]{1,59}")
_E_MODO = re.compile(r"[0-7]{4}")
_E_SHA256 = re.compile(r"[0-9a-f]{64}")

_TEXTO = {"tipo": "str", "minimo": 1, "maximo": 255}
# `detalhe` distingue dois achados sobre a mesma coisa (duas chaves novas do mesmo usuário): entra na impressão.
_DETALHE = {"tipo": "str", "minimo": 1, "maximo": 255, "obrigatorio": False}
# Forma exata de `Evento.entidade` por tipo (além da chave "tipo"). O alvo das ações usa os mesmos campos.
ENTIDADES = {
    "ip": {"ip": {"tipo": "str", "formato": "ip"}},
    "processo": {"pid": {"tipo": "int", "minimo": 1}, "inicio": {"tipo": "int", "minimo": 0}, "boot_id": _TEXTO},
    "arquivo": {"caminho": {"tipo": "str", "formato": "caminho"}, "detalhe": _DETALHE},
    "usuario": {"nome": _TEXTO, "detalhe": _DETALHE},
    "porta": {"proto": {"tipo": "str", "valores": ["tcp", "udp"]},
              "porta": {"tipo": "int", "minimo": 1, "maximo": 65535}},
    "servico": {"nome": _TEXTO, "detalhe": _DETALHE},
    "conteiner": {"id": _TEXTO, "detalhe": _DETALHE},
    "sistema": {"item": _TEXTO, "detalhe": _DETALHE},
}


class ContratoInvalido(ValueError):
    """Dado fora do contrato. A mensagem diz onde e por quê, sem repetir texto hostil."""


# -- valores somente leitura ---------------------------------------------------
def _recusar(*_args, **_kwargs):
    raise TypeError("contrato é somente leitura: copie com para_dict() antes de alterar")


class Mapa(dict):
    """dict somente leitura. Compara, itera e vira JSON como um dict comum."""

    __slots__ = ()
    __setitem__ = __delitem__ = __ior__ = clear = pop = popitem = setdefault = update = _recusar

    def __copy__(self):
        return dict(self)

    def __deepcopy__(self, memo):
        return descongelar(self)


class Lista(list):
    """list somente leitura. Compara, itera e vira JSON como uma list comum."""

    __slots__ = ()
    __setitem__ = __delitem__ = __iadd__ = __imul__ = _recusar
    append = extend = insert = remove = pop = clear = sort = reverse = _recusar

    def __copy__(self):
        return list(self)

    def __deepcopy__(self, memo):
        return descongelar(self)


def congelar(valor, onde: str = "valor"):
    """Cópia somente leitura de um valor JSON (dict vira Mapa, list e tuple viram Lista).

    Recusa o que não é JSON: chave que não é texto, número não finito, objeto qualquer.
    """
    if valor is None or isinstance(valor, (str, bool, int)):
        return valor
    if isinstance(valor, float):
        if not math.isfinite(valor):
            raise ContratoInvalido(f"{onde}: número não finito")
        return valor
    if isinstance(valor, dict):
        if not all(isinstance(k, str) for k in valor):
            raise ContratoInvalido(f"{onde}: chave de objeto deve ser texto")
        return Mapa((k, congelar(v, f"{onde}.{k}")) for k, v in valor.items())
    if isinstance(valor, (list, tuple)):
        return Lista(congelar(v, f"{onde}[{i}]") for i, v in enumerate(valor))
    raise ContratoInvalido(f"{onde}: tipo {type(valor).__name__} não é JSON")


def descongelar(valor):
    """Cópia comum (dict e list alteráveis) de um valor congelado."""
    if isinstance(valor, dict):
        return {k: descongelar(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [descongelar(v) for v in valor]
    return valor


def canonico(valor) -> str:
    """JSON canônico: chaves ordenadas, sem espaços. Base das impressões e dos ids."""
    return json.dumps(descongelar(valor), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def json_estrito(texto: str):
    """Lê JSON recusando chave repetida, NaN e infinito (que o `json` aceitaria calado)."""
    def pares(itens):
        objeto = {}
        for chave, valor in itens:
            if chave in objeto:
                raise ContratoInvalido(f"chave repetida no JSON: {higiene.limpar(chave, 60)}")
            objeto[chave] = valor
        return objeto

    def constante(nome):
        raise ContratoInvalido(f"número inválido no JSON: {nome}")

    def real(texto_do_numero):
        numero = float(texto_do_numero)
        if not math.isfinite(numero):
            raise ContratoInvalido("número fora da faixa no JSON")
        return numero

    try:
        return json.loads(texto, object_pairs_hook=pares, parse_constant=constante, parse_float=real)
    except ContratoInvalido:
        raise
    except (TypeError, ValueError, RecursionError) as e:
        raise ContratoInvalido(f"JSON inválido: {e}") from None


# -- gravidade -----------------------------------------------------------------
def indice(gravidade: str) -> int:
    """Posição da gravidade na escala (info = 0, critica = 4)."""
    if not isinstance(gravidade, str) or gravidade not in GRAVIDADES:
        raise ContratoInvalido(f"gravidade desconhecida: {higiene.limpar(gravidade, 30)!r}")
    return GRAVIDADES.index(gravidade)


def maior(*gravidades: str) -> str:
    """A mais grave das gravidades dadas."""
    if not gravidades:
        raise ContratoInvalido("maior() precisa de ao menos uma gravidade")
    return GRAVIDADES[max(indice(g) for g in gravidades)]


def agravar(regra: str, llm: str | None) -> str:
    """Gravidade final: min(max(regra, llm), regra + 1).

    O modelo sobe a gravidade em no máximo um degrau e nunca desce o que a regra deu.
    `llm=None` (sem opinião) devolve a da regra.
    """
    r = indice(regra)
    if llm is None:
        return regra
    return GRAVIDADES[min(max(r, indice(llm)), r + 1, len(GRAVIDADES) - 1)]


# -- impressões e ids ------------------------------------------------------------
def _resumo_sha(*partes) -> str:
    return hashlib.sha256(canonico(list(partes)).encode("utf-8")).hexdigest()


def impressao(detector: str, entidade) -> str:
    """16 hex que identificam "este detector sobre esta entidade". Serve para não repetir evento."""
    return _resumo_sha(detector, entidade)[:16]


def chave_de(*partes) -> str:
    """16 hex derivados do conteúdo: chave de fato sem nome natural (linha de cron, regra de sudo, entrada de log)."""
    return _resumo_sha(*partes)[:16]


def id_evento(detector: str, impressao_: str, quando: str) -> str:
    return "ev-" + _resumo_sha(detector, impressao_, quando)[:12]


def id_acao(tipo: str, alvo, evento: str, quando: str) -> str:
    """Id determinístico: a mesma ação sobre o mesmo alvo, pelo mesmo evento e instante, tem o mesmo id."""
    return "ac-" + _resumo_sha(tipo, alvo, evento, quando)[:12]


# -- conferências de apoio -------------------------------------------------------
def _texto(onde: str, valor, padrao=None, minimo: int = 1, maximo: int = higiene.LIMITE_SEGURO) -> None:
    if not isinstance(valor, str):
        raise ContratoInvalido(f"{onde}: esperado texto, veio {type(valor).__name__}")
    if not minimo <= len(valor) <= maximo:
        raise ContratoInvalido(f"{onde}: tamanho fora de {minimo} a {maximo}")
    if padrao is not None and not padrao.fullmatch(valor):
        raise ContratoInvalido(f"{onde}: formato inválido")
    if padrao is None and not higiene.texto_seguro(valor, maximo):
        raise ContratoInvalido(f"{onde}: texto com caractere de controle ou invisível")


def _instante(onde: str, valor) -> None:
    if not tempo.valido(valor):
        raise ContratoInvalido(f"{onde}: instante deve ser AAAA-MM-DDTHH:MM:SSZ")


def _enum(onde: str, valor, valores) -> None:
    if not isinstance(valor, str) or valor not in valores:
        raise ContratoInvalido(f"{onde}: esperado um de {', '.join(valores)}")


def _tupla(onde: str, valor) -> tuple:
    if not isinstance(valor, (list, tuple)):
        raise ContratoInvalido(f"{onde}: esperada lista")
    return tuple(valor)


def _objeto(onde: str, valor) -> Mapa:
    if not isinstance(valor, dict):
        raise ContratoInvalido(f"{onde}: esperado objeto")
    return congelar(valor, onde)


def _tudo_seguro(onde: str, valor) -> None:
    """Todo texto dentro de um valor não hostil tem de poder ir ao diário e à tela como está."""
    if isinstance(valor, str):
        if not higiene.texto_seguro(valor, LIMITE_CHAVE):
            raise ContratoInvalido(f"{onde}: texto com caractere de controle ou invisível, ou longo demais "
                                   "(limpe com higiene.limpar ou marque o campo como hostil)")
    elif isinstance(valor, dict):
        for k, v in valor.items():
            _tudo_seguro(f"{onde}.{higiene.limpar(k, 40)}", k)
            _tudo_seguro(f"{onde}.{k}", v)
    elif isinstance(valor, list):
        for i, v in enumerate(valor):
            _tudo_seguro(f"{onde}[{i}]", v)


def _problema_de_campo(valor, espec, hostil: bool = False) -> str | None:
    """Confere um valor contra a especificação de campo dos catálogos. Devolve o problema ou None."""
    if valor is None:
        return None if espec.get("nulo") else "não pode ser nulo"
    tipo = espec["tipo"]
    itens = [valor]
    if tipo in ("lista_str", "lista_int"):
        if not isinstance(valor, list):
            return "esperada lista"
        itens, tipo = list(valor), tipo[6:]
    for item in itens:
        if tipo == "str":
            if not isinstance(item, str):
                return "esperado texto"
            if hostil:
                if len(item) > LIMITE_HOSTIL:
                    return f"texto hostil com mais de {LIMITE_HOSTIL} caracteres"
                continue
            problema = _problema_de_texto(item, espec)
            if problema:
                return problema
        elif tipo == "int":
            if isinstance(item, bool) or not isinstance(item, int):
                return "esperado inteiro"
            if "minimo" in espec and item < espec["minimo"] or "maximo" in espec and item > espec["maximo"]:
                return f"fora da faixa {espec.get('minimo', '')}..{espec.get('maximo', '')}"
        elif tipo == "float":
            if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item):
                return "esperado número"
        elif tipo == "bool":
            if not isinstance(item, bool):
                return "esperado verdadeiro ou falso"
        elif tipo == "dict":
            if not isinstance(item, dict):
                return "esperado objeto"
        else:
            return f"tipo de campo desconhecido no catálogo: {tipo}"
    return None


def _problema_de_texto(item: str, espec) -> str | None:
    formato = espec.get("formato")
    if formato == "caminho":
        return None if higiene.e_caminho(item) else "esperado caminho absoluto codificado (higiene.caminho_seguro)"
    if formato == "instante":
        return None if tempo.valido(item) else "esperado instante AAAA-MM-DDTHH:MM:SSZ"
    if formato == "ip":
        return None if higiene.ip_canonico(item) == item else "esperado IP na forma canônica (higiene.ip_canonico)"
    if formato == "duracao":
        return None if tempo.duracao_valida(item) else "esperada duração da lista fixa (tempo.DURACOES)"
    if formato == "modo":
        return None if _E_MODO.fullmatch(item) else "esperadas permissões em 4 dígitos octais, ex.: 0644"
    if formato == "sha256":
        return None if _E_SHA256.fullmatch(item) else "esperada soma sha256 em 64 hex minúsculos"
    if "valores" in espec and item not in espec["valores"]:
        return f"esperado um de {', '.join(espec['valores'])}"
    if len(item) < espec.get("minimo", 1):  # texto vazio só onde o catálogo diz `minimo: 0`; sem valor é nulo
        return "texto vazio ou curto demais"
    if not higiene.texto_seguro(item, espec.get("maximo", higiene.LIMITE_SEGURO)):
        return "texto longo demais ou com caractere de controle ou invisível"
    return None


def _problemas_de_campos(valores, espec_dos_campos, hostis=()) -> list[str]:
    """Confere um objeto plano contra os campos do catálogo: nomes, obrigatórios, tipos."""
    problemas = [f"campo desconhecido: {higiene.limpar(n, 40)}" for n in valores if n not in espec_dos_campos]
    for nome, espec in espec_dos_campos.items():
        if nome not in valores:
            if espec.get("obrigatorio", True):
                problemas.append(f"falta o campo {nome}")
            continue
        problema = _problema_de_campo(valores[nome], espec, nome in hostis)
        if problema:
            problemas.append(f"{nome}: {problema}")
    return problemas


class _Contrato:
    """Base dos contratos: ida e volta para dict, com conferência estrita das chaves."""

    def para_dict(self) -> dict:
        return {f.name: _para_json(getattr(self, f.name)) for f in fields(self)}

    @classmethod
    def de_dict(cls, dados):
        if not isinstance(dados, dict):
            raise ContratoInvalido(f"{cls.__name__}: esperado objeto")
        nomes = {f.name: f.default is MISSING for f in fields(cls)}
        faltam = sorted(n for n, obrigatorio in nomes.items() if obrigatorio and n not in dados)
        sobram = sorted(higiene.limpar(n, 40) for n in dados if n not in nomes)
        if faltam or sobram:
            raise ContratoInvalido(f"{cls.__name__}: faltam {faltam}; desconhecidas {sobram}")
        return cls(**dados)


def _para_json(valor):
    if isinstance(valor, _Contrato):
        return valor.para_dict()
    if isinstance(valor, dict):
        return {k: _para_json(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_para_json(v) for v in valor]
    return valor


def _fixar(objeto, **valores) -> None:
    for nome, valor in valores.items():
        object.__setattr__(objeto, nome, valor)


# -- fato e fotografia -----------------------------------------------------------
@dataclass(frozen=True, repr=False)
class Fato(_Contrato):
    """Uma observação estruturada do servidor, feita por um coletor ou adaptador.

    `chave` identifica o item dentro do tipo (é o que a linha de base compara).
    `hostil` lista os campos de `dados` escritos por terceiros.
    """

    tipo: str
    chave: str
    dados: dict
    quando: str
    fonte: str
    hostil: tuple = ()

    def __post_init__(self):
        _texto("Fato.tipo", self.tipo, _E_TIPO)
        _texto("Fato.chave", self.chave, _E_CHAVE, maximo=LIMITE_CHAVE)
        _instante("Fato.quando", self.quando)
        _texto("Fato.fonte", self.fonte, _E_TIPO)
        dados = _objeto("Fato.dados", self.dados)
        hostil = tuple(sorted(set(_tupla("Fato.hostil", self.hostil))))
        for nome in hostil:
            if not isinstance(nome, str) or nome not in dados:
                raise ContratoInvalido("Fato.hostil: cada nome deve ser um campo presente em dados")
            valor = dados[nome]
            textos = valor if isinstance(valor, list) else [valor]
            if not all(t is None or isinstance(t, str) and len(t) <= LIMITE_HOSTIL for t in textos):
                raise ContratoInvalido(f"Fato.dados.{nome}: campo hostil deve ser texto (ou lista de textos) "
                                       f"de até {LIMITE_HOSTIL} caracteres")
        for nome, valor in dados.items():
            _tudo_seguro("Fato.dados", nome)
            if nome not in hostil:
                _tudo_seguro(f"Fato.dados.{nome}", valor)
        _fixar(self, dados=dados, hostil=hostil)

    @property
    def ref(self) -> str:
        """Referência curta ao fato (`tipo:chave`), usada em `Evento.fatos`."""
        return f"{self.tipo}:{self.chave}"

    def sem_hostis(self) -> Fato:
        """O mesmo fato sem os campos hostis: a única forma que pode ir ao diário."""
        dados = {k: v for k, v in self.dados.items() if k not in self.hostil}
        return Fato(self.tipo, self.chave, dados, self.quando, self.fonte, ())

    def __repr__(self) -> str:  # nunca imprime campo hostil
        return f"Fato({self.tipo}:{self.chave}, {self.quando}, hostil={list(self.hostil)})"


@dataclass(frozen=True, repr=False)
class Fotografia(_Contrato):
    """O que os coletores viram num instante.

    `fatos[tipo]` presente (mesmo vazio) quer dizer "coletado neste ciclo"; tipo
    ausente quer dizer "não coletado" (não era a vez dele, a ferramenta não existe
    ou o coletor falhou; neste caso `erros[tipo]` diz o motivo).
    """

    quando: str
    boot_id: str
    fatos: dict
    erros: dict

    def __post_init__(self):
        _instante("Fotografia.quando", self.quando)
        _texto("Fotografia.boot_id", self.boot_id)
        if not isinstance(self.fatos, dict) or not isinstance(self.erros, dict):
            raise ContratoInvalido("Fotografia: fatos e erros devem ser objetos")
        fatos = {}
        for tipo, lista in self.fatos.items():
            _texto("Fotografia.fatos", tipo, _E_TIPO)
            itens = tuple(Fato.de_dict(f) if isinstance(f, dict) else f for f in _tupla(f"Fotografia.fatos.{tipo}", lista))
            if not all(isinstance(f, Fato) and f.tipo == tipo for f in itens):
                raise ContratoInvalido(f"Fotografia.fatos.{tipo}: só fatos do tipo {tipo}")
            if len({f.chave for f in itens}) != len(itens):
                raise ContratoInvalido(f"Fotografia.fatos.{tipo}: chave repetida")
            fatos[tipo] = itens
        for tipo, motivo in self.erros.items():
            _texto("Fotografia.erros", tipo, _E_TIPO)
            _texto(f"Fotografia.erros.{tipo}", motivo, maximo=500)
        _fixar(self, fatos=Mapa(fatos), erros=Mapa(self.erros))

    def de(self, tipo: str) -> tuple:
        """Fatos do tipo, ou tupla vazia."""
        return self.fatos.get(tipo, ())

    def um(self, tipo: str, chave: str | None = None) -> Fato | None:
        """O fato com esta chave; sem chave, o único fato do tipo. None se não houver."""
        itens = self.de(tipo)
        if chave is None:
            return itens[0] if len(itens) == 1 else None
        return next((f for f in itens if f.chave == chave), None)

    def coletado(self, tipo: str) -> bool:
        return tipo in self.fatos

    def sem_hostis(self) -> Fotografia:
        fatos = {t: [f.sem_hostis() for f in itens] for t, itens in self.fatos.items()}
        return Fotografia(self.quando, self.boot_id, fatos, dict(self.erros))

    def __repr__(self) -> str:
        return f"Fotografia({self.quando}, {sum(len(v) for v in self.fatos.values())} fatos, {len(self.erros)} erros)"


# -- resultado do checklist ------------------------------------------------------
@dataclass(frozen=True)
class Resultado(_Contrato):
    """Veredito de uma verificação do checklist. Só texto seguro: nada de campo hostil aqui."""

    id: str
    veredito: str
    gravidade: str
    encontrado: str
    esperado: str
    detalhe: str = ""

    def __post_init__(self):
        _texto("Resultado.id", self.id, _E_VERIFICACAO)
        _enum("Resultado.veredito", self.veredito, VEREDITOS)
        _enum("Resultado.gravidade", self.gravidade, GRAVIDADES)
        for nome in ("encontrado", "esperado", "detalhe"):
            _texto(f"Resultado.{nome}", getattr(self, nome), minimo=0)


# -- evento ----------------------------------------------------------------------
def _conferir_entidade(entidade) -> Mapa:
    entidade = _objeto("entidade", entidade)
    tipo = entidade.get("tipo")
    if not isinstance(tipo, str) or tipo not in ENTIDADES:
        raise ContratoInvalido(f"entidade.tipo: esperado um de {', '.join(ENTIDADES)}")
    problemas = _problemas_de_campos({k: v for k, v in entidade.items() if k != "tipo"}, ENTIDADES[tipo])
    if problemas:
        raise ContratoInvalido(f"entidade do tipo {tipo}: " + "; ".join(problemas))
    return entidade


@dataclass(frozen=True, repr=False)
class Evento(_Contrato):
    """Algo que um detector achou. `resumo` é seguro; `hostil` é texto do invasor e nunca vai ao diário."""

    id: str
    detector: str
    quando: str
    gravidade: str
    entidade: dict
    resumo: dict
    hostil: dict
    impressao: str
    fatos: tuple

    def __post_init__(self):
        _texto("Evento.detector", self.detector, _E_DETECTOR)
        catalogado = do_catalogo("detectores", self.detector)
        _instante("Evento.quando", self.quando)
        _enum("Evento.gravidade", self.gravidade, GRAVIDADES)
        entidade = _conferir_entidade(self.entidade)
        if entidade["tipo"] not in (catalogado["entidade"], *catalogado["outras_entidades"]):
            raise ContratoInvalido(f"Evento.entidade: o detector {self.detector} não usa entidade {entidade['tipo']}")
        resumo = _objeto("Evento.resumo", self.resumo)
        _tudo_seguro("Evento.resumo", resumo)
        hostil = _objeto("Evento.hostil", self.hostil)
        for nome, texto in hostil.items():
            _texto("Evento.hostil", nome, _E_TIPO)
            if not isinstance(texto, str) or len(texto) > LIMITE_HOSTIL:
                raise ContratoInvalido(f"Evento.hostil.{nome}: esperado texto de até {LIMITE_HOSTIL} caracteres")
        fatos = _tupla("Evento.fatos", self.fatos)
        for ref in fatos:
            _texto("Evento.fatos", ref, maximo=LIMITE_CHAVE + 41)
        if self.impressao != impressao(self.detector, entidade):
            raise ContratoInvalido("Evento.impressao: não confere com impressao(detector, entidade)")
        if self.id != id_evento(self.detector, self.impressao, self.quando):
            raise ContratoInvalido("Evento.id: não confere com id_evento(detector, impressao, quando)")
        _fixar(self, entidade=entidade, resumo=resumo, hostil=hostil, fatos=fatos)

    def sem_hostis(self) -> Evento:
        """O mesmo evento sem o texto do invasor: a única forma que pode ir ao diário."""
        return Evento(self.id, self.detector, self.quando, self.gravidade, self.entidade, self.resumo, {},
                      self.impressao, self.fatos)

    def __repr__(self) -> str:  # nunca imprime texto hostil
        return f"Evento({self.id}, {self.detector}, {self.gravidade}, {canonico(self.entidade)})"


def novo_evento(detector: str, quando: str, gravidade: str, entidade: dict, resumo: dict | None = None,
                hostil: dict | None = None, fatos=()) -> Evento:
    """Monta um Evento calculando a impressão e o id. É o caminho normal dos detectores."""
    if not isinstance(detector, str) or not isinstance(quando, str):
        raise ContratoInvalido("novo_evento: detector e quando devem ser texto")
    marca = impressao(detector, _conferir_entidade(entidade))
    return Evento(id_evento(detector, marca, quando), detector, quando, gravidade, entidade, resumo or {},
                  hostil or {}, marca, fatos)


# -- ação, decisão, parecer ------------------------------------------------------
@dataclass(frozen=True)
class Acao(_Contrato):
    """Uma ação do catálogo fechado, já com alvo e parâmetros conferidos contra `catalogo/acoes.json`.

    Uma ação só existe se o tipo é do catálogo, o alvo e os parâmetros têm a forma
    exata e a origem é permitida para o tipo (isolar o servidor, só o dono).
    """

    id: str
    tipo: str
    alvo: dict
    parametros: dict
    evento: str
    origem: str

    def __post_init__(self):
        _texto("Acao.id", self.id, _E_ID_ACAO)
        _texto("Acao.tipo", self.tipo, _E_TIPO)
        catalogada = do_catalogo("acoes", self.tipo)
        alvo, parametros = _objeto("Acao.alvo", self.alvo), _objeto("Acao.parametros", self.parametros)
        problemas = [f"alvo: {p}" for p in _problemas_de_campos(alvo, catalogada["alvo"])]
        problemas += [f"parametros: {p}" for p in _problemas_de_campos(parametros, catalogada["parametros"])]
        if problemas:
            raise ContratoInvalido(f"Acao {self.tipo}: " + "; ".join(problemas))
        _enum("Acao.origem", self.origem, ORIGENS)
        if self.origem not in catalogada["origens"]:
            raise ContratoInvalido(f"Acao {self.tipo}: origem {self.origem} não é permitida para este tipo")
        _texto("Acao.evento", self.evento, _E_EVENTO_OPCIONAL, minimo=0)
        if self.origem != "dono" and not self.evento:
            raise ContratoInvalido("Acao.evento: ação automática precisa do id do evento que a causou")
        _fixar(self, alvo=alvo, parametros=parametros)


def nova_acao(tipo: str, alvo: dict, parametros: dict | None, evento: str, origem: str, quando: str) -> Acao:
    """Monta uma Acao calculando o id. `quando` é o instante do evento (ou do comando do dono)."""
    _instante("nova_acao.quando", quando)
    return Acao(id_acao(tipo, _objeto("Acao.alvo", alvo), evento, quando), tipo, alvo, parametros or {}, evento, origem)


def montar_alvo(evento: Evento, tipo: str) -> dict:
    """Alvo da ação `tipo` pedida pelo detector do evento, montado pela regra `alvos` do catálogo.

    Cada campo do alvo vem de "entidade.<campo>" ou de "resumo.<campo>" do evento. Recusa
    (ContratoInvalido) ação que o detector não pede ou campo ausente no evento; a forma final
    ainda é conferida por Acao.
    """
    if not isinstance(evento, Evento):
        raise ContratoInvalido("montar_alvo: esperado um Evento")
    catalogado = do_catalogo("detectores", evento.detector)
    if tipo not in catalogado["acoes"]:
        raise ContratoInvalido(f"montar_alvo: o detector {evento.detector} não pede a ação "
                               f"{higiene.limpar(tipo, 40)!r}")
    regra = catalogado["alvos"].get(tipo, {})
    alvo = {}
    for campo, origem in regra.items():
        lugar, _, nome = origem.partition(".")
        fonte = evento.entidade if lugar == "entidade" else evento.resumo
        if nome not in fonte or nome == "tipo":
            raise ContratoInvalido(f"montar_alvo: {evento.detector}/{tipo} precisa de {origem} no evento")
        alvo[campo] = descongelar(fonte[nome])
    return alvo


def _conferir_passo(passo) -> Mapa:
    passo = _objeto("Decisao.passos", passo)
    obrigatorias, opcionais = {"nome", "tipo", "resultado"}, {"pergunta", "letra"}
    if not obrigatorias <= set(passo) <= obrigatorias | opcionais:
        raise ContratoInvalido("Decisao.passos: chaves esperadas nome, tipo, resultado (e pergunta, letra)")
    _texto("Decisao.passos.nome", passo["nome"], maximo=80)
    _enum("Decisao.passos.tipo", passo["tipo"], TIPOS_DE_PASSO)
    _texto("Decisao.passos.resultado", passo["resultado"], maximo=200)
    if (passo["tipo"] == "pergunta") != ("pergunta" in passo):
        raise ContratoInvalido("Decisao.passos: `pergunta` acompanha os passos do tipo pergunta, e só eles")
    if "pergunta" in passo:
        _texto("Decisao.passos.pergunta", passo["pergunta"], _E_PERGUNTA)
    if passo.get("letra") is not None:
        _texto("Decisao.passos.letra", passo["letra"], _E_LETRA)
    return passo


@dataclass(frozen=True)
class Decisao(_Contrato):
    """O que o roteiro decidiu para um evento.

    A própria construção garante o princípio central: a gravidade final é a da
    regra ou um degrau acima, e só sobe quando o cérebro participou.
    `aviso` é o identificador do modelo de mensagem do alerta ("" = sem alerta).
    """

    evento: str
    gravidade_regra: str
    gravidade_final: str
    passos: tuple
    acoes: tuple
    aviso: str
    origem: str

    def __post_init__(self):
        _texto("Decisao.evento", self.evento, _E_ID_EVENTO)
        _enum("Decisao.origem", self.origem, ORIGENS_DE_DECISAO)
        degraus = indice(self.gravidade_final) - indice(self.gravidade_regra)
        if degraus not in (0, 1) or (degraus and self.origem == "regra"):
            raise ContratoInvalido("Decisao: a gravidade final é a da regra ou um degrau acima, "
                                   "e só sobe com origem regra+cerebro")
        passos = tuple(_conferir_passo(p) for p in _tupla("Decisao.passos", self.passos))
        acoes = tuple(Acao.de_dict(a) if isinstance(a, dict) else a for a in _tupla("Decisao.acoes", self.acoes))
        for acao in acoes:
            if not isinstance(acao, Acao) or acao.evento != self.evento or acao.origem == "dono":
                raise ContratoInvalido("Decisao.acoes: só ações automáticas deste mesmo evento")
            if self.origem == "regra" and acao.origem != "regra":
                raise ContratoInvalido("Decisao.acoes: decisão só de regra não carrega ação do cérebro")
        _texto("Decisao.aviso", self.aviso, _E_AVISO, minimo=0)
        _fixar(self, passos=passos, acoes=acoes)


@dataclass(frozen=True)
class Parecer(_Contrato):
    """Resposta da política para uma ação: pode ou não, e qual regra decidiu."""

    permitida: bool
    regra: str
    acao: Acao

    def __post_init__(self):
        if not isinstance(self.permitida, bool):
            raise ContratoInvalido("Parecer.permitida: esperado verdadeiro ou falso")
        _texto("Parecer.regra", self.regra, _E_REGRA)
        if isinstance(self.acao, dict):
            _fixar(self, acao=Acao.de_dict(self.acao))
        if not isinstance(self.acao, Acao):
            raise ContratoInvalido("Parecer.acao: esperada uma Acao")


# -- resposta do cérebro ---------------------------------------------------------
@dataclass(frozen=True)
class Resposta(_Contrato):
    """Resposta de uma pergunta fechada. `leituras` guarda cada letra lida; `letra` é a que vale.

    Com duas leituras diferentes vale a mais branda, que é sempre uma das duas.
    """

    pergunta: str
    letra: str
    leituras: tuple
    modelo: str
    origem: str
    duracao_ms: int

    def __post_init__(self):
        _texto("Resposta.pergunta", self.pergunta, _E_PERGUNTA)
        letras = [r["letra"] for r in do_catalogo("perguntas", self.pergunta)["respostas"]]
        leituras = _tupla("Resposta.leituras", self.leituras)
        if not 1 <= len(leituras) <= 2 or any(x not in letras for x in (self.letra, *leituras)):
            raise ContratoInvalido(f"Resposta: uma ou duas leituras, com letras de {self.pergunta}")
        if self.letra not in leituras:
            raise ContratoInvalido("Resposta.letra: tem de ser uma das leituras")
        _texto("Resposta.modelo", self.modelo, maximo=120)
        _enum("Resposta.origem", self.origem, ORIGENS_DE_RESPOSTA)
        if isinstance(self.duracao_ms, bool) or not isinstance(self.duracao_ms, int) or self.duracao_ms < 0:
            raise ContratoInvalido("Resposta.duracao_ms: esperado inteiro, zero ou mais")
        _fixar(self, leituras=leituras)


def para_diario(objeto) -> dict:
    """dict pronto para o diário: sem campos hostis quando o tipo os tem."""
    if not isinstance(objeto, _Contrato):
        raise ContratoInvalido("para_diario: esperado um contrato de dados")
    return (objeto.sem_hostis() if hasattr(objeto, "sem_hostis") else objeto).para_dict()


# -- catálogos -------------------------------------------------------------------
_PASTA = Path(__file__).resolve().parent / "catalogo"


@lru_cache(maxsize=None)
def catalogo(nome: str) -> Mapa:
    """Catálogo inteiro (`fatos`, `detectores`, `acoes`, `perguntas` ou `verificacoes`), somente leitura."""
    if nome not in CATALOGOS:
        raise ContratoInvalido(f"catálogo desconhecido: {higiene.limpar(nome, 30)!r}")
    try:
        texto = (_PASTA / f"{nome}.json").read_text(encoding="utf-8")
    except OSError as e:
        raise ContratoInvalido(f"catálogo {nome} ilegível: {e.strerror or 'erro'}") from None
    return congelar(json_estrito(texto), nome)


@lru_cache(maxsize=None)
def _indice(nome: str) -> Mapa:
    lista, chave = CATALOGOS[nome] if nome in CATALOGOS else (None, None)
    itens = catalogo(nome)[lista]
    return Mapa((item[chave], item) for item in itens)


def ids_do_catalogo(nome: str) -> tuple:
    """Ids (ou tipos) do catálogo, na ordem do arquivo."""
    return tuple(_indice(nome))


def do_catalogo(nome: str, id_: str) -> Mapa:
    """Um item do catálogo pelo id (tipo de fato, id de detector, tipo de ação, id de pergunta)."""
    item = _indice(nome).get(id_) if isinstance(id_, str) else None
    if item is None:
        raise ContratoInvalido(f"{higiene.limpar(id_, 40)!r} não existe no catálogo {nome}")
    return item


def tipo_de_fato(tipo: str) -> Mapa:
    return do_catalogo("fatos", tipo)


def tipos_do_coletor(coletor: str) -> tuple:
    """Tipos de fato que um coletor (ou adaptador) produz."""
    return tuple(t for t, item in _indice("fatos").items() if item["coletor"] == coletor)


def tipos_da_cadencia(cadencia: str) -> tuple:
    """Tipos de fato de uma cadência do vigia (`rapida`, `media`, `lenta`, `diaria`, `noturna`)."""
    return tuple(t for t, item in _indice("fatos").items() if item["cadencia"] == cadencia)


def problemas_do_fato(fato: Fato) -> list[str]:
    """O que no fato foge de `catalogo/fatos.json`; lista vazia se está tudo certo."""
    if not isinstance(fato, Fato):
        return ["não é um Fato"]
    catalogado = _indice("fatos").get(fato.tipo)
    if catalogado is None:
        return [f"tipo {fato.tipo} não existe no catálogo de fatos"]
    problemas = []
    if fato.fonte != catalogado["coletor"]:
        problemas.append(f"fonte {fato.fonte}: o tipo {fato.tipo} é produzido por {catalogado['coletor']}")
    hostis = catalogado["hostis"]
    problemas += _problemas_de_campos(fato.dados, catalogado["campos"], hostis)
    esperados = tuple(sorted(n for n in hostis if n in fato.dados))
    if fato.hostil != esperados:
        problemas.append(f"hostil deve ser {list(esperados)} (campos hostis do catálogo presentes em dados)")
    if catalogado["unico"] and fato.chave != catalogado["chave"]:
        problemas.append(f"tipo de fato único: a chave é sempre {catalogado['chave']}")
    if catalogado.get("chaves_fechadas") and fato.chave not in catalogado["chaves_fixas"]:
        problemas.append("chave fora da lista fixa do catálogo")
    return problemas


def validar_fato(fato: Fato) -> None:
    """Levanta ContratoInvalido, com todos os problemas, se o fato foge do catálogo."""
    problemas = problemas_do_fato(fato)
    if problemas:
        raise ContratoInvalido(f"fato {getattr(fato, 'ref', '?')} fora do catálogo: " + "; ".join(problemas))


def novo_fato(tipo: str, chave: str, dados: dict, quando: str) -> Fato:
    """Monta um Fato pelo catálogo: preenche `fonte` e `hostil` e confere tudo.

    É o caminho normal dos coletores: quem usa `novo_fato` não esquece de marcar campo hostil.
    """
    catalogado = tipo_de_fato(tipo)
    if not isinstance(dados, dict):
        raise ContratoInvalido("novo_fato: dados deve ser objeto")
    fato = Fato(tipo, chave, dados, quando, catalogado["coletor"], tuple(n for n in catalogado["hostis"] if n in dados))
    validar_fato(fato)
    return fato


def validar_fotografia(foto: Fotografia) -> None:
    """Confere todos os fatos e os tipos citados em `erros` contra o catálogo."""
    problemas = [f"erros cita tipo desconhecido: {t}" for t in foto.erros if t not in _indice("fatos")]
    for itens in foto.fatos.values():
        for fato in itens:
            problemas += [f"{fato.ref}: {p}" for p in problemas_do_fato(fato)]
    if problemas:
        raise ContratoInvalido("fotografia fora do catálogo: " + "; ".join(problemas[:20]))
