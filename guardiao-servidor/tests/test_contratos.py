"""Contratos: schemas, validador do config, coerência dos catálogos e exemplos de fato.

Os testes de schema usam `jsonschema` quando está instalado (só no desenvolvimento); sem ele,
usam `MiniValidador`, que cobre só o subconjunto de JSON Schema que os nossos schemas usam e
recusa palavra-chave fora dele. Assim os testes de schema nunca pulam.
"""

from __future__ import annotations

import copy
import json
import re
import unittest
from collections import Counter
from pathlib import Path

from guardiao import config, modelos, tempo

RAIZ = Path(__file__).resolve().parent.parent
QUANDO = "2026-12-09T12:00:00Z"

try:
    from jsonschema import Draft202012Validator
except ImportError:  # servidor: só biblioteca padrão
    Draft202012Validator = None


class _Erro:
    def __init__(self, message):
        self.message = message


class MiniValidador:
    """Validador mínimo, só biblioteca padrão, para o subconjunto de JSON Schema 2020-12 usado em schemas/."""

    CHAVES = {"$schema", "$id", "$defs", "title", "description", "default", "type", "properties", "required",
              "additionalProperties", "pattern", "minimum", "maximum", "enum", "const", "minLength", "maxLength",
              "if", "then", "else", "items", "uniqueItems", "minItems", "maxItems", "not", "anyOf", "allOf",
              "oneOf", "propertyNames", "$ref"}
    TIPOS = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}

    def __init__(self, esquema):
        self.raiz = esquema

    @classmethod
    def check_schema(cls, esquema):
        if isinstance(esquema, bool):
            return
        if not isinstance(esquema, dict):
            raise ValueError("schema deve ser objeto")
        fora = set(esquema) - cls.CHAVES
        if fora:
            raise ValueError(f"palavra-chave fora do subconjunto do MiniValidador: {sorted(fora)}")
        for chave in ("properties", "$defs"):
            for sub in esquema.get(chave, {}).values():
                cls.check_schema(sub)
        for chave in ("additionalProperties", "if", "then", "else", "items", "not", "propertyNames"):
            if chave in esquema:
                cls.check_schema(esquema[chave])
        for chave in ("anyOf", "allOf", "oneOf"):
            for sub in esquema.get(chave, []):
                cls.check_schema(sub)

    def _tipo_ok(self, valor, tipo):
        if isinstance(tipo, list):
            return any(self._tipo_ok(valor, t) for t in tipo)
        if tipo == "integer":
            return isinstance(valor, int) and not isinstance(valor, bool) or isinstance(valor, float) and valor.is_integer()
        if tipo == "number":
            return isinstance(valor, (int, float)) and not isinstance(valor, bool)
        if tipo in ("object", "array", "string", "null"):
            return isinstance(valor, self.TIPOS[tipo])
        if tipo == "boolean":
            return isinstance(valor, bool)
        raise ValueError(f"tipo desconhecido: {tipo}")

    @staticmethod
    def _igual(a, b):
        return type(a) is type(b) and a == b if isinstance(a, bool) or isinstance(b, bool) else a == b

    def _erros(self, valor, s, onde):
        if s is True or s == {}:
            return
        if s is False:
            yield _Erro(f"{onde}: nada é permitido aqui")
            return
        if "$ref" in s:
            ref = s["$ref"]
            assert ref.startswith("#/$defs/"), ref
            yield from self._erros(valor, self.raiz["$defs"][ref[len("#/$defs/"):]], onde)
        if "type" in s and not self._tipo_ok(valor, s["type"]):
            yield _Erro(f"{onde}: tipo errado (esperado {s['type']})")
            return
        if "enum" in s and not any(self._igual(valor, e) for e in s["enum"]):
            yield _Erro(f"{onde}: fora de {s['enum']}")
        if "const" in s and not self._igual(valor, s["const"]):
            yield _Erro(f"{onde}: esperado {s['const']!r}")
        if isinstance(valor, str):
            if "minLength" in s and len(valor) < s["minLength"]:
                yield _Erro(f"{onde}: curto demais")
            if "maxLength" in s and len(valor) > s["maxLength"]:
                yield _Erro(f"{onde}: longo demais")
            if "pattern" in s and not re.search(s["pattern"], valor):
                yield _Erro(f"{onde}: não casa com {s['pattern']}")
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            if "minimum" in s and valor < s["minimum"]:
                yield _Erro(f"{onde}: menor que {s['minimum']}")
            if "maximum" in s and valor > s["maximum"]:
                yield _Erro(f"{onde}: maior que {s['maximum']}")
        if isinstance(valor, list):
            if "minItems" in s and len(valor) < s["minItems"]:
                yield _Erro(f"{onde}: itens de menos")
            if "maxItems" in s and len(valor) > s["maxItems"]:
                yield _Erro(f"{onde}: itens demais")
            if s.get("uniqueItems"):
                vistos = [json.dumps(v, sort_keys=True) for v in valor]
                if len(set(vistos)) != len(vistos):
                    yield _Erro(f"{onde}: itens repetidos")
            if "items" in s:
                for i, item in enumerate(valor):
                    yield from self._erros(item, s["items"], f"{onde}[{i}]")
        if isinstance(valor, dict):
            for chave in s.get("required", []):
                if chave not in valor:
                    yield _Erro(f"{onde}: falta {chave!r}")
            props = s.get("properties", {})
            for chave, sub in valor.items():
                if "propertyNames" in s:
                    yield from self._erros(chave, s["propertyNames"], f"{onde}.<{chave}>")
                if chave in props:
                    yield from self._erros(sub, props[chave], f"{onde}.{chave}")
                elif "additionalProperties" in s:
                    yield from self._erros(sub, s["additionalProperties"], f"{onde}.{chave}")
        for sub in s.get("allOf", []):
            yield from self._erros(valor, sub, onde)
        if "anyOf" in s and not any(self._vale(valor, sub) for sub in s["anyOf"]):
            yield _Erro(f"{onde}: nenhuma alternativa de anyOf vale")
        if "oneOf" in s and sum(self._vale(valor, sub) for sub in s["oneOf"]) != 1:
            yield _Erro(f"{onde}: oneOf exige exatamente uma alternativa")
        if "not" in s and self._vale(valor, s["not"]):
            yield _Erro(f"{onde}: casa com o que `not` proíbe")
        if "if" in s:
            ramo = s.get("then") if self._vale(valor, s["if"]) else s.get("else")
            if ramo is not None:
                yield from self._erros(valor, ramo, onde)

    def _vale(self, valor, s):
        return next(iter(self._erros(valor, s, "")), None) is None

    def iter_errors(self, valor):
        return list(self._erros(valor, self.raiz, "$"))

    def is_valid(self, valor):
        return not self.iter_errors(valor)

    def validate(self, valor):
        erros = self.iter_errors(valor)
        if erros:
            raise ValueError(erros[0].message)


# Validador dos testes de schema: o de referência quando existe; senão o mínimo. Nunca pula.
Validador = Draft202012Validator or MiniValidador

# Contagem por categoria do Anexo D do projeto.
ANEXO_D = {"ATU": 6, "SSH": 10, "FW": 8, "POR": 6, "CON": 9, "ARQ": 9, "KER": 13, "LOG": 6, "INT": 3, "PER": 6,
           "WEB": 3, "DOC": 2, "TLS": 3, "BKP": 2, "GUA": 14, "IA": 6}

AMOSTRA_POR_FORMATO = {"caminho": "/etc/exemplo", "instante": QUANDO, "ip": "203.0.113.7", "duracao": "1h",
                       "modo": "0644", "sha256": "a" * 64}


def ler_json(caminho):
    return json.loads((RAIZ / caminho).read_text(encoding="utf-8"))


def schema(nome):
    return ler_json(f"schemas/{nome}.schema.json")


def exemplo_config():
    return ler_json("config.exemplo.json")


# -- exemplos construídos pelas dataclasses ---------------------------------------
def acao_exemplo():
    ev = evento_exemplo()
    return modelos.nova_acao("bloquear_ip", {"ip": "203.0.113.7"}, {"duracao": "1h"}, ev.id, "regra", QUANDO)


def evento_exemplo():
    return modelos.novo_evento("DAC-01", QUANDO, "media", {"tipo": "ip", "ip": "203.0.113.7"},
                               {"falhas": 8}, {"usuario": "root"}, ("ssh_falha:0123456789abcdef",))


def decisao_exemplo():
    ev = evento_exemplo()
    return modelos.Decisao(ev.id, "media", "media", [{"nome": "limiar", "tipo": "regra", "resultado": "8 falhas"}],
                           [acao_exemplo()], "", "regra")


def resultado_exemplo():
    return modelos.Resultado("SSH-01", "passou", "alta", "prohibit-password", "no ou prohibit-password")


def valor_exemplo(espec):
    """Um valor válido para uma especificação de campo dos catálogos."""
    tipo = espec["tipo"]
    if tipo in ("lista_str", "lista_int"):
        return [valor_exemplo({**espec, "tipo": tipo[6:]})]
    if tipo == "str":
        if "formato" in espec:
            return AMOSTRA_POR_FORMATO[espec["formato"]]
        if "valores" in espec:
            return espec["valores"][0]
        return "x" * max(1, espec.get("minimo", 1))
    if tipo == "int":
        return espec.get("minimo", 0)
    if tipo == "float":
        return 1.5
    if tipo == "bool":
        return True
    return {}


def chave_exemplo(tipo_item):
    if tipo_item["unico"]:
        return tipo_item["chave"]
    if tipo_item.get("chaves_fechadas"):
        return tipo_item["chaves_fixas"][0]
    return "exemplo-1"


def fato_exemplo(tipo_item, sem=None):
    dados = {n: valor_exemplo(e) for n, e in tipo_item["campos"].items() if n != sem}
    hostil = tuple(n for n in tipo_item["hostis"] if n in dados)
    return modelos.Fato(tipo_item["tipo"], chave_exemplo(tipo_item), dados, QUANDO, tipo_item["coletor"], hostil)


def diario_exemplo():
    return {"seq": 1, "ts": QUANDO, "ciclo": 0, "registro": "feito", "acao": acao_exemplo().para_dict(),
            "antes": None, "depois": {"presente": True}, "motivo": "força bruta", "anterior": "0" * 64}


def base_exemplo():
    fato = modelos.novo_fato("sysctl", "net.ipv4.ip_forward", {"nome": "net.ipv4.ip_forward", "valor": "0", "inteiro": 0},
                             QUANDO) if "net.ipv4.ip_forward" in _chaves_sysctl() else None
    fatos = {"sysctl": {fato.chave: fato.sem_hostis().dados}} if fato else {}
    return {"versao": 1, "criada_em": QUANDO, "aprovada_em": None, "boot_id": "b" * 32, "fatos": fatos,
            "impressao": "c" * 64}


def _chaves_sysctl():
    return modelos.tipo_de_fato("sysctl").get("chaves_fixas", [])


def alterado(dados, caminho, valor):
    """Cópia de `dados` com `caminho` (tupla de chaves) trocado por `valor`; valor None+... apaga."""
    novo = copy.deepcopy(dados)
    alvo = novo
    for chave in caminho[:-1]:
        alvo = alvo[chave]
    if valor is _APAGAR:
        del alvo[caminho[-1]]
    else:
        alvo[caminho[-1]] = valor
    return novo


_APAGAR = object()


# -- a) exemplos contra os schemas -------------------------------------------------
class TestSchemas(unittest.TestCase):
    """Regressão do achado C4: estes testes não pulam mais sem jsonschema (usam MiniValidador)."""

    VALIDADOR = Validador

    def validador(self, nome):
        s = schema(nome)
        MiniValidador.check_schema(s)  # o subconjunto coberto continua valendo para todo schema
        self.VALIDADOR.check_schema(s)
        return self.VALIDADOR(s)

    def confere(self, nome, valido, invalidos):
        v = self.validador(nome)
        erros = [e.message for e in v.iter_errors(valido)]
        self.assertEqual(erros, [], nome)
        self.assertGreaterEqual(len(invalidos), 2)
        for rotulo, ruim in invalidos:
            self.assertFalse(v.is_valid(ruim), f"{nome}: {rotulo} deveria ser recusado")

    def test_todos_os_schemas_tem_teste(self):
        nomes = sorted(p.name.split(".")[0] for p in (RAIZ / "schemas").glob("*.schema.json"))
        self.assertEqual(nomes, ["acao", "config", "decisao", "diario", "evento", "fato", "linha-de-base",
                                 "pergunta", "resultado"])

    def test_acao(self):
        a = acao_exemplo().para_dict()
        self.confere("acao", a, [("tipo fora do catálogo", {**a, "tipo": "apagar_tudo"}),
                                 ("id malformado", {**a, "id": "ac-xyz"}),
                                 ("origem desconhecida", {**a, "origem": "llm"}),
                                 ("parâmetro errado", {**a, "parametros": {"duracao": "1ano"}})])

    def test_toda_acao_do_catalogo_tem_forma_no_schema(self):
        tipos = schema("acao")["properties"]["tipo"]["enum"]
        self.assertEqual(sorted(tipos), sorted(modelos.ids_do_catalogo("acoes")))

    def test_config(self):
        c = exemplo_config()
        self.confere("config", c, [("fuso fora da faixa", alterado(c, ("fuso_utc",), 15)),
                                   ("chave desconhecida", {**c, "extra": 1}),
                                   ("url do ollama fora de loopback", alterado(c, ("ollama", "url"), "http://10.0.0.1:11434"))])
        self.validador("config").validate({})

    def test_decisao(self):
        d = decisao_exemplo().para_dict()
        passo_ruim = [{"nome": "p", "tipo": "pergunta", "resultado": "A"}]
        self.confere("decisao", d, [("origem desconhecida", {**d, "origem": "cerebro"}),
                                    ("pergunta sem id", {**d, "passos": passo_ruim}),
                                    ("evento malformado", {**d, "evento": "ev-1"})])

    def test_diario(self):
        r = diario_exemplo()
        self.confere("diario", r, [("registro desconhecido", {**r, "registro": "apagado"}),
                                   ("anterior malformado", {**r, "anterior": "xyz"}),
                                   ("falta motivo", alterado(r, ("motivo",), _APAGAR))])

    def test_evento(self):
        e = evento_exemplo().para_dict()
        self.confere("evento", e, [("detector fora do catálogo", {**e, "detector": "DZZ-99"}),
                                   ("gravidade desconhecida", {**e, "gravidade": "grave"})])
        self.validador("evento").validate(evento_exemplo().sem_hostis().para_dict())

    def test_fato(self):
        f = modelos.novo_fato("backup", "backup", fato_exemplo(modelos.tipo_de_fato("backup")).dados, QUANDO).para_dict()
        self.confere("fato", f, [("tipo desconhecido", {**f, "tipo": "inventado"}),
                                 ("instante malformado", {**f, "quando": "09/12/2026"}),
                                 ("falta dados", alterado(f, ("dados",), _APAGAR))])

    def test_fato_schema_lista_todos_os_tipos(self):
        self.assertEqual(sorted(schema("fato")["properties"]["tipo"]["enum"]), sorted(modelos.ids_do_catalogo("fatos")))

    def test_linha_de_base(self):
        b = base_exemplo()
        self.confere("linha-de-base", b, [("versão errada", {**b, "versao": 2}),
                                          ("impressão malformada", {**b, "impressao": "z"}),
                                          ("tipo desconhecido", {**b, "fatos": {"inventado": {}}})])

    def test_perguntas_do_catalogo(self):
        for p in modelos.catalogo("perguntas")["perguntas"]:
            p = modelos.descongelar(p)
            self.confere("pergunta", p, [("letra inválida", alterado(p, ("respostas", 0, "letra"), "Z")),
                                         ("sem respostas", alterado(p, ("respostas",), _APAGAR))])

    def test_resultado(self):
        r = resultado_exemplo().para_dict()
        self.confere("resultado", r, [("veredito desconhecido", {**r, "veredito": "ok"}),
                                      ("id malformado", {**r, "id": "ssh1"})])


# -- b) validador à mão x schema do config -----------------------------------------
def folhas_do_schema(no, caminho=()):
    """(caminho, folha) de cada folha do schema; `[]` no caminho marca item de lista."""
    if no.get("type") == "object" and "properties" in no:
        for chave, sub in no["properties"].items():
            yield from folhas_do_schema(sub, caminho + (chave,))
    elif no.get("type") == "array" and isinstance(no.get("items"), dict) and "properties" not in no["items"]:
        yield caminho + ("[]",), no["items"]
    else:
        yield caminho, no


_DUR = list(tempo.DURACOES)


def base_para(caminho):
    """config.exemplo.json ajustado para que as regras cruzadas não interfiram no campo testado."""
    c = exemplo_config()
    c["vigia"].update({"rapida_s": 10, "media_s": 120, "lenta_s": 3600})
    ordem = ("primeiro", "segundo", "teto")
    if caminho[0] == "bloqueio":
        i = ordem.index(caminho[1])
        for j, chave in enumerate(ordem):
            if j != i:
                c["bloqueio"][chave] = _DUR[0] if j < i else _DUR[-1]
    return c


def com_valor(caminho, valor):
    c = base_para(caminho)
    if caminho[-1] == "[]":
        return alterado(c, caminho[:-1], [valor])
    return alterado(c, caminho, valor)


class TestMiniValidador(TestSchemas):
    """Roda TODOS os testes de schema com o MiniValidador, mesmo onde jsonschema existe (achado C4)."""

    VALIDADOR = MiniValidador

    def test_recusa_palavra_chave_fora_do_subconjunto(self):
        with self.assertRaises(ValueError):
            MiniValidador.check_schema({"type": "string", "format": "email"})
        with self.assertRaises(ValueError):
            MiniValidador.check_schema({"properties": {"x": {"patternProperties": {}}}})

    def test_palavras_basicas(self):
        v = MiniValidador({"type": "object", "required": ["a"], "additionalProperties": False,
                           "properties": {"a": {"type": "integer", "minimum": 1}, "b": {"enum": [True]}}})
        self.assertTrue(v.is_valid({"a": 1, "b": True}))
        for ruim in ({}, {"a": 0}, {"a": True}, {"a": 1, "b": 1}, {"a": 1, "c": 2}, []):
            self.assertFalse(v.is_valid(ruim), ruim)


class TestConfigContraSchema(unittest.TestCase):
    def setUp(self):
        self.folhas = list(folhas_do_schema(schema("config")))

    def aceita(self, cfg):
        try:
            config.validar(cfg)
            return True
        except config.ConfigInvalida:
            return False

    def test_exemplo_e_vazio_valem(self):
        config.validar(exemplo_config())
        config.validar({})

    def test_schema_e_espec_tem_as_mesmas_chaves(self):
        do_schema = {".".join(c[:-1] if c[-1] == "[]" else c) for c, _ in self.folhas}
        self.assertEqual(do_schema, set(config.chaves()))

    def test_padroes_iguais(self):
        espec = config.chaves()
        for caminho, folha in self.folhas:
            nome = ".".join(caminho[:-1] if caminho[-1] == "[]" else caminho)
            if caminho[-1] == "[]":
                continue
            with self.subTest(nome):
                padrao = espec[nome]["padrao"]
                self.assertEqual(folha.get("default"), list(padrao) if isinstance(padrao, tuple) else padrao)

    def test_faixas_numericas(self):
        testadas = 0
        for caminho, folha in self.folhas:
            if "minimum" not in folha and "maximum" not in folha:
                continue
            nome = ".".join(caminho)
            for limite, passo in (("minimum", -1), ("maximum", 1)):
                if limite not in folha:
                    continue
                valor = folha[limite]
                with self.subTest(nome, limite=limite):
                    self.assertTrue(self.aceita(com_valor(caminho, valor)), f"{nome}={valor} devia valer")
                    self.assertFalse(self.aceita(com_valor(caminho, valor + passo)), f"{nome}={valor + passo} não devia valer")
                    v = Validador(schema("config"))
                    self.assertTrue(v.is_valid(com_valor(caminho, valor)))
                    self.assertFalse(v.is_valid(com_valor(caminho, valor + passo)))
                    testadas += 1
        self.assertGreaterEqual(testadas, 80)

    def test_enums(self):
        testados = 0
        for caminho, folha in self.folhas:
            if "enum" not in folha:
                continue
            nome = ".".join(caminho)
            for valor in folha["enum"]:
                with self.subTest(nome, valor=valor):
                    self.assertTrue(self.aceita(com_valor(caminho, valor)), f"{nome}={valor} devia valer")
            with self.subTest(nome, valor="fora"):
                self.assertFalse(self.aceita(com_valor(caminho, "fora_da_lista")))
                self.assertFalse(Validador(schema("config")).is_valid(com_valor(caminho, "fora_da_lista")))
            self.assertEqual(tuple(folha["enum"]), config.chaves()[nome]["valores"])
            testados += 1
        self.assertGreaterEqual(testados, 5)

    def test_primeiro_bloqueio_nao_passa_de_24h(self):
        enum = dict(self.folhas)[("bloqueio", "primeiro")]["enum"]
        self.assertNotIn("2d", enum)
        self.assertFalse(self.aceita(com_valor(("bloqueio", "primeiro"), "7d")))

    def test_padroes_de_texto_iguais(self):
        for caminho, folha in self.folhas:
            if "pattern" not in folha:
                continue
            nome = ".".join(c for c in caminho if c != "[]")
            espec = config.chaves()[nome]
            forma = (espec["item"] if espec["tipo"] == "lista" else espec)["forma"]
            with self.subTest(nome):
                self.assertEqual(folha["pattern"], config.PADROES[forma])


# -- c) coerência dos catálogos ----------------------------------------------------
class TestCatalogos(unittest.TestCase):
    def test_ids_unicos(self):
        for nome, (lista, chave) in modelos.CATALOGOS.items():
            ids = [item[chave] for item in modelos.catalogo(nome)[lista]]
            with self.subTest(nome):
                self.assertEqual(len(ids), len(set(ids)))
                self.assertTrue(ids)

    def campo_existe(self, fato, campo):
        self.assertIn(fato, modelos.ids_do_catalogo("fatos"))
        self.assertIn(campo, modelos.tipo_de_fato(fato)["campos"], f"{fato}.{campo}")

    def test_verificacoes_citam_fatos_e_campos_existentes(self):
        for v in modelos.catalogo("verificacoes")["verificacoes"]:
            with self.subTest(v["id"]):
                self.assertRegex(v["id"], r"^[A-Z]{2,3}-[0-9]{2}$")
                self.assertTrue(v["id"].startswith(v["categoria"] + "-"))
                self.assertIn(v["gravidade"], modelos.GRAVIDADES)
                if v["campo"] is not None:
                    self.campo_existe(v["fato"], v["campo"])
                else:
                    self.assertIn(v["fato"], modelos.ids_do_catalogo("fatos"))
                for ref in v["tambem"]:
                    partes = re.fullmatch(r"([a-z][a-z0-9_]*)(?:\[(.+)\])?(?:\.([a-z][a-z0-9_]*))?", ref)
                    self.assertIsNotNone(partes, ref)
                    fato, campo = partes.group(1), partes.group(3)
                    if campo:
                        self.campo_existe(fato, campo)
                    else:
                        self.assertIn(fato, modelos.ids_do_catalogo("fatos"))
                for chave in v["config"]:
                    self.assertIn(chave, config.chaves())

    def test_contagem_por_categoria(self):
        cat = modelos.catalogo("verificacoes")
        contagem = Counter(v["categoria"] for v in cat["verificacoes"])
        self.assertEqual(dict(contagem), ANEXO_D)
        self.assertEqual({k: c["quantidade"] for k, c in cat["categorias"].items()}, ANEXO_D)
        self.assertEqual(sum(contagem.values()), 106)

    def test_detectores(self):
        cat = modelos.catalogo("detectores")
        contagem = Counter(d["grupo"] for d in cat["detectores"])
        self.assertEqual(dict(contagem), {g: c["quantidade"] for g, c in cat["grupos"].items()})
        for d in cat["detectores"]:
            with self.subTest(d["id"]):
                self.assertRegex(d["id"], r"^D[A-Z]{2}-[0-9]{2}$")
                self.assertTrue(d["id"].startswith(d["grupo"] + "-"))
                self.assertIn(d["gravidade"], modelos.GRAVIDADES)
                self.assertIn(d["entidade"], modelos.ENTIDADES)
                for outra in d["outras_entidades"]:
                    self.assertIn(outra, modelos.ENTIDADES)
                for lido in d["fatos"]:
                    for campo in lido["campos"]:
                        self.campo_existe(lido["fato"], campo)
                for acao in d["acoes"]:
                    self.assertIn(acao, modelos.ids_do_catalogo("acoes"))
                self.alvos_montaveis(d)
                if d["pergunta"] is not None:
                    self.assertIn(d["pergunta"], modelos.ids_do_catalogo("perguntas"))
                for chave in d["config"]:
                    self.assertIn(chave, config.chaves())

    def alvos_montaveis(self, d):
        """Toda ação com alvo tem regra em `alvos`, e cada origem existe (achado C1 da fundação)."""
        self.assertEqual(set(d["alvos"]) - set(d["acoes"]), set())
        lidos = {c for lido in d["fatos"] for c in lido["campos"]}
        for acao in d["acoes"]:
            campos = modelos.do_catalogo("acoes", acao)["alvo"]
            regra = d["alvos"].get(acao, {})
            self.assertEqual(set(regra), set(campos), f"{d['id']}/{acao}: alvo não montável")
            for campo, origem in regra.items():
                lugar, _, nome = origem.partition(".")
                self.assertIn(lugar, ("entidade", "resumo"), origem)
                if lugar == "entidade":
                    self.assertIn(nome, modelos.ENTIDADES[d["entidade"]], f"{d['id']}/{acao}: {origem}")
                else:
                    self.assertIn(nome, lidos | {"sessao"}, f"{d['id']}/{acao}: {origem} não vem de fato lido")

    def test_alvo_montavel_recusa_regra_ausente(self):
        d = copy.deepcopy(modelos.descongelar(modelos.do_catalogo("detectores", "DPR-01")))
        del d["alvos"]["bloquear_saida"]
        with self.assertRaises(AssertionError):
            self.alvos_montaveis(d)

    def test_hostis_existem_nos_campos(self):
        for t in modelos.catalogo("fatos")["tipos"]:
            with self.subTest(t["tipo"]):
                self.assertTrue(set(t["hostis"]) <= set(t["campos"]))
                for nome in t["hostis"]:
                    self.assertIn(t["campos"][nome]["tipo"], ("str", "lista_str"))

    def test_campos_dos_fatos_bem_formados(self):
        cat = modelos.catalogo("fatos")
        produtores = set(cat["coletores"]) | set(cat["adaptadores"]) | set(cat["outros_produtores"])
        for t in cat["tipos"]:
            with self.subTest(t["tipo"]):
                self.assertIn(t["coletor"], produtores)
                self.assertIn(t["cadencia"], cat["cadencias"])
                self.assertIn(t["natureza"], cat["naturezas"])
                for espec in t["campos"].values():
                    self.assertIn(espec["tipo"], modelos.TIPOS_DE_CAMPO)
                    if "formato" in espec:
                        self.assertIn(espec["formato"], modelos.FORMATOS)

    def test_acoes(self):
        for a in modelos.catalogo("acoes")["acoes"]:
            with self.subTest(a["tipo"]):
                self.assertIsInstance(a["alvo"], dict)  # vazio nas ações sobre o servidor inteiro
                self.assertIn("reversivel", a)
                self.assertIsInstance(a["parametros"], dict)
                self.assertTrue(a["origens"])
                self.assertTrue(set(a["origens"]) <= set(modelos.ORIGENS))
                for espec in (*a["alvo"].values(), *a["parametros"].values()):
                    self.assertIn(espec["tipo"], modelos.TIPOS_DE_CAMPO)
                if a["reversivel"]:
                    self.assertIsInstance(a["desfaz"], str)
        so_dono = [a["tipo"] for a in modelos.catalogo("acoes")["acoes"] if a["origens"] == ["dono"]]
        self.assertEqual(sorted(so_dono), ["isolar_servidor", "soltar_tudo"])

    def test_perguntas(self):
        for p in modelos.catalogo("perguntas")["perguntas"]:
            with self.subTest(p["id"]):
                letras = [r["letra"] for r in p["respostas"]]
                self.assertEqual(len(letras), len(set(letras)))
                self.assertTrue(set(p["brandura"]) <= set(letras))
                for r in p["respostas"]:
                    self.assertTrue(r["gravidade"] is None or r["gravidade"] in modelos.GRAVIDADES)
        self.assertEqual(modelos.ids_do_catalogo("perguntas"), ("P-00", "P-01", "P-02", "P-03"))

    def test_fatos_verificados(self):
        """Campos exigidos por docs/fatos-verificados.md."""
        campos = {t: set(modelos.tipo_de_fato(t)["campos"]) for t in modelos.ids_do_catalogo("fatos")}
        self.assertTrue({"plugin", "sem_senha"} <= campos["mysql_conta"])
        self.assertNotIn("authentication_string", campos["mysql_conta"])
        self.assertTrue({"endereco", "mascara"} <= campos["pg_hba_regra"])
        for tipo in ("audit_isca", "audit_exec_web", "audit_sensivel"):
            self.assertTrue({"pid", "exe", "uid", "auid", "chave_regra"} <= campos[tipo], tipo)
        self.assertIn("caminho", campos["audit_isca"])
        self.assertIn("caminho", campos["audit_sensivel"])
        self.assertIn("comando", modelos.tipo_de_fato("audit_exec_web")["hostis"])
        self.assertTrue({"exe", "exe_apagado", "exe_em_memoria"} <= campos["processo"])
        self.assertIn("usuario", modelos.tipo_de_fato("ssh_falha")["hostis"])
        self.assertTrue({"ip", "porta", "metodo"} <= campos["ssh_falha"])
        self.assertTrue({"ip", "porta", "metodo", "impressao_chave"} <= campos["ssh_entrada"])
        self.assertEqual(modelos.tipo_de_fato("backup")["campos"]["ultimo"]["formato"], "instante")
        self.assertIn("idade_h", campos["backup"])
        self.assertEqual(modelos.tipo_de_fato("servico_exposicao")["campos"]["nota"]["tipo"], "float")


# -- d) um fato de exemplo por tipo ------------------------------------------------
class TestFatoPorTipo(unittest.TestCase):
    def test_exemplo_valido_em_todos_os_tipos(self):
        for t in modelos.catalogo("fatos")["tipos"]:
            with self.subTest(t["tipo"]):
                fato = fato_exemplo(t)
                modelos.validar_fato(fato)
                self.assertEqual(modelos.novo_fato(t["tipo"], fato.chave, dict(fato.dados), QUANDO), fato)

    def test_sem_campo_obrigatorio_e_recusado(self):
        for t in modelos.catalogo("fatos")["tipos"]:
            obrigatorios = [n for n, e in t["campos"].items() if e.get("obrigatorio", True)]
            for nome in obrigatorios[:1] + obrigatorios[-1:]:
                with self.subTest(t["tipo"], campo=nome):
                    with self.assertRaisesRegex(modelos.ContratoInvalido, re.escape(f"falta o campo {nome}")):
                        modelos.validar_fato(fato_exemplo(t, sem=nome))

    def test_campo_hostil_fica_fora_do_diario(self):
        for t in modelos.catalogo("fatos")["tipos"]:
            if t["hostis"]:
                fato = fato_exemplo(t)
                with self.subTest(t["tipo"]):
                    self.assertFalse(set(t["hostis"]) & set(modelos.para_diario(fato)["dados"]))


# -- e) coerência entre contratos (modelos, catálogos) e infraestrutura -------------
# Mapa explícito: coletor ou adaptador -> leituras de `sistema.LEITURAS` de que depende.
LEITURAS_DO_COLETOR = {
    "maquina": ("timedatectl",),
    "rede_local": ("ss_escutando", "ss_conexoes", "ip_enderecos", "ip_rotas"),
    "sessoes": ("loginctl_sessoes", "loginctl_sessao"),
    "contas": ("who",),
    "ssh": ("sshd_efetivo",),
    "agendamentos": ("atq", "crontab_usuario", "systemctl_temporizadores"),
    "arquivos": ("find_suid", "openssl_certificado", "dpkg_dono"),
    "firewall": ("nft_tudo", "nft_guardiao", "ufw_estado", "iptables_regras"),
    "pacotes": ("apt_atualizaveis", "dpkg_pacotes", "dpkg_verificar", "needrestart"),
    "servicos": ("systemctl_unidades", "systemctl_arquivos", "systemctl_mostrar", "systemd_seguranca",
                 "systemd_seguranca_texto", "aa_status"),
    "diario_sistema": ("journal_cursor", "journal_ssh", "journal_sudo"),
    "auditd": ("ausearch_isca", "ausearch_sensivel", "ausearch_exec_web", "auditctl_regras", "auditctl_estado"),
    "lynis": ("lynis_auditoria",),
    "crowdsec": ("cscli_decisoes", "cscli_alertas", "cscli_bloqueadores", "cscli_permitidos"),
    "fail2ban": ("fail2ban_estado", "fail2ban_jaula"),
    "wpcli": ("wp_nucleo", "wp_plugins_somas", "wp_plugins_lista"),
    "yarax": ("yr_arquivo", "yr_lista"),
    "ssh_audit": ("ssh_audit",),
    "backup": ("restic_instantaneos", "borg_arquivos"),
    "docker": ("docker_ids", "docker_inspecionar"),
    "bancos": ("redis_ping", "psql_hba", "mysql_usuarios"),
}
# Produtores que não dependem de comando: leem /proc e arquivos pelo Leitor, ou usam a Rede.
SEM_COMANDO = {"processos", "web_logs", "ollama", "reputacao", "batimento", "guardiao"}

# Tipo de ação -> efeitos de `sistema.EFEITOS` que o executor usa (vazio: só leitura, rede ou diário).
EFEITOS_DA_ACAO = {
    "bloquear_ip": ("nft_aplicar", "nft_desfazer"),
    "desbloquear_ip": ("nft_desfazer", "cscli_remover_decisao"),
    "fechar_porta": ("nft_aplicar", "nft_desfazer"),
    "bloquear_saida": ("nft_aplicar", "nft_desfazer"),
    "congelar_processo": ("sinal_parar", "sinal_continuar"),
    "encerrar_processo": ("sinal_encerrar", "sinal_matar"),
    "encerrar_sessao": ("loginctl_encerrar_sessao",),
    "quarentena_arquivo": ("arquivo_quarentena", "arquivo_restaurar"),
    "coletar_evidencias": (),
    "alertar": (),
    "recriar_tabela": ("nft_aplicar",),
    "isolar_servidor": ("nft_aplicar", "nft_desfazer"),
    "soltar_tudo": ("nft_desfazer",),
}


class TestCostura(unittest.TestCase):
    """As duas metades (contratos e infraestrutura) falam a mesma língua."""

    def test_registros_do_diario(self):
        import tempfile
        from datetime import datetime, timezone

        from guardiao import estado
        with tempfile.TemporaryDirectory() as pasta:
            diario = estado.Diario(pasta, modelos.REGISTROS, lambda: datetime(2026, 12, 9, tzinfo=timezone.utc))
            for registro in modelos.REGISTROS:
                self.assertEqual(diario.registrar(registro)["registro"], registro)
            with self.assertRaises(estado.ErroDiario):
                diario.registrar("inventado")
        self.assertEqual(set(modelos.REGISTROS), set(ler_json("schemas/diario.schema.json")["properties"]["registro"]["enum"]))

    def test_modos(self):
        from guardiao import sistema
        for modo in modelos.MODOS:
            self.assertLessEqual(sistema.permitidos_por_modo(modo), frozenset(sistema.EFEITOS))
        with self.assertRaises(ValueError):
            sistema.permitidos_por_modo("ativo")

    def test_coletores_tem_leituras(self):
        from guardiao import sistema
        cat = modelos.catalogo("fatos")
        produtores = set(cat["coletores"]) | set(cat["adaptadores"]) | set(cat["outros_produtores"])
        self.assertEqual(produtores, set(LEITURAS_DO_COLETOR) | SEM_COMANDO)
        self.assertFalse(set(LEITURAS_DO_COLETOR) & SEM_COMANDO)
        for coletor, nomes in LEITURAS_DO_COLETOR.items():
            self.assertTrue(nomes, coletor)
            for nome in nomes:
                with self.subTest(coletor=coletor, leitura=nome):
                    self.assertIn(nome, sistema.LEITURAS)

    def test_acoes_tem_efeitos(self):
        from guardiao import sistema
        self.assertEqual(set(EFEITOS_DA_ACAO), set(modelos.ids_do_catalogo("acoes")))
        usados = set()
        for tipo, efeitos in EFEITOS_DA_ACAO.items():
            for nome in efeitos:
                with self.subTest(acao=tipo, efeito=nome):
                    self.assertIn(nome, sistema.EFEITOS)
            usados |= set(efeitos)
        self.assertEqual(usados, set(sistema.EFEITOS))  # nenhum efeito sem ação
        # ação de classe desfazer só usa efeitos de classe desfazer: continua valendo em contenção
        for item in modelos.catalogo("acoes")["acoes"]:
            if item["classe"] == "desfazer":
                for nome in EFEITOS_DA_ACAO[item["tipo"]]:
                    self.assertEqual(sistema.EFEITOS[nome].classe, "desfazer", nome)


if __name__ == "__main__":
    unittest.main()


class TestAmostraHostil(unittest.TestCase):
    """Fase 3, P-03: o campo hostil opcional `amostra` em upload_suspeito, wp_arquivo e yara_achado."""

    TIPOS = ("upload_suspeito", "wp_arquivo", "yara_achado")

    def dados(self, tipo):
        from tests.base import valor_padrao
        campos = modelos.tipo_de_fato(tipo)["campos"]
        return {n: valor_padrao(e) for n, e in campos.items() if e.get("obrigatorio", True)}

    def test_sem_amostra_continua_valido(self):
        for tipo in self.TIPOS:
            with self.subTest(tipo=tipo):
                fato = modelos.novo_fato(tipo, "c", self.dados(tipo), "2026-12-09T12:00:00Z")
                self.assertNotIn("amostra", fato.hostil)

    def test_com_amostra_hostil(self):
        amostra = "<?php\n\teval($_POST['x']);\r\n?>\x00‮" + "a" * 1400
        for tipo in self.TIPOS:
            with self.subTest(tipo=tipo):
                catalogado = modelos.tipo_de_fato(tipo)
                self.assertIn("amostra", catalogado["hostis"])
                self.assertFalse(catalogado["campos"]["amostra"]["obrigatorio"])
                for valor in (amostra, None, ""):
                    fato = modelos.novo_fato(tipo, "c", {**self.dados(tipo), "amostra": valor}, "2026-12-09T12:00:00Z")
                    self.assertIn("amostra", fato.hostil)
                    self.assertNotIn("amostra", fato.sem_hostis().dados)
                with self.assertRaises(modelos.ContratoInvalido):
                    modelos.novo_fato(tipo, "c", {**self.dados(tipo), "amostra": 7}, "2026-12-09T12:00:00Z")
