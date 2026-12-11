"""Regras de arquitetura, conferidas por AST em todo .py de guardiao/ (inclusive os que vierem depois).

`violacoes(fonte, nome)` devolve a lista de problemas de um módulo; `nome` é o caminho
relativo a guardiao/ (ex.: 'sistema.py'), que decide as exceções. Os testes da classe
`TestDetector` provam, com trechos em memória, que cada regra acusa a violação.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

PACOTE = Path(__file__).resolve().parent.parent / "guardiao"

# módulo importado -> arquivos onde pode aparecer
IMPORTS_RESTRITOS = {
    "subprocess": {"sistema.py"},
    "socket": {"rede.py", "sistema.py", "painel/servidor.py"},  # sistema.py: sd_notify; painel: o servidor HTTP
    "urllib": {"rede.py"},
    "http": {"rede.py", "painel/servidor.py"},
    "ssl": {"rede.py"},
}
SINAIS = {("os", "kill"), ("os", "killpg"), ("os", "pidfd_open"), ("signal", "pidfd_send_signal")}
ONDE_SINAIS = {"sistema.py"}
PROIBIDOS_IMPORT = {"pickle", "marshal", "shelve", "tomllib"}
PROIBIDAS_CHAMADAS = {"eval", "exec", "compile", "__import__"}
PROIBIDOS_ATRIBUTOS = {("os", "system"), ("os", "popen"), ("importlib", "import_module")}
RELOGIO = {("datetime", "now"), ("datetime", "utcnow"), ("datetime", "today"), ("time", "time"),
           ("time", "sleep"), ("uuid", "uuid1"), ("uuid", "uuid4"), ("os", "urandom")}
# painel/servidor.py é o "principal" do processo do painel: cria relógio e sorteio e os entrega aos outros.
ONDE_RELOGIO = {"principal.py", "tempo.py", "painel/servidor.py"}
# O Sistema real por trás de Leitor/Efeitos: ninguém fora daqui o alcança (A1).
ATRIBUTOS_DO_SISTEMA = {"_sistema", "executar"}
ONDE_SISTEMA = {"sistema.py", "principal.py"}
# Novidades que não existem no Python 3.10.
NOVOS = {("datetime", "UTC"), ("hashlib", "file_digest"), ("itertools", "batched"), ("typing", "Self"),
         ("typing", "override"), ("enum", "StrEnum"), ("typing", "Never"), ("typing", "LiteralString")}
NOMES_NOVOS = {"ExceptionGroup", "BaseExceptionGroup"}


def _raiz(nome: str) -> str:
    return nome.split(".")[0]


def _nome_pontuado(no) -> str | None:
    """'os.kill' para Attribute(Name('os'), 'kill'); None se não for nome simples."""
    partes = []
    while isinstance(no, ast.Attribute):
        partes.append(no.attr)
        no = no.value
    if isinstance(no, ast.Name):
        partes.append(no.id)
        return ".".join(reversed(partes))
    return None


def violacoes(fonte: str, nome: str) -> list:
    """Problemas de arquitetura de um módulo de guardiao/."""
    problemas = []
    try:
        arvore = ast.parse(fonte, filename=nome, feature_version=(3, 10))
    except SyntaxError as e:
        return [f"{nome}: não compila em Python 3.10 ({e.msg}, linha {e.lineno})"]
    arquivo = nome.split("/")[-1] if nome.count("/") == 0 else nome  # exceções valem só na raiz do pacote

    # 'from __future__ import annotations' logo depois da docstring
    corpo = arvore.body
    if corpo and isinstance(corpo[0], ast.Expr) and isinstance(getattr(corpo[0], "value", None), ast.Constant) \
            and isinstance(corpo[0].value.value, str):
        corpo = corpo[1:]
    primeiro = corpo[0] if corpo else None
    if not (isinstance(primeiro, ast.ImportFrom) and primeiro.module == "__future__"
            and any(a.name == "annotations" for a in primeiro.names)):
        problemas.append(f"{nome}: falta 'from __future__ import annotations' no começo")

    # apelidos: 'from os import kill as k' -> k vale 'os.kill'; 'import time as t' -> t vale 'time'
    apelidos = {}
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for a in no.names:
                modulo = a.name
                apelidos[a.asname or _raiz(modulo)] = a.name if a.asname else _raiz(modulo)
                problemas += _import(modulo, nome, arquivo)
        elif isinstance(no, ast.ImportFrom):
            modulo = no.module or ""
            if no.level:  # import relativo do próprio pacote
                continue
            problemas += _import(modulo, nome, arquivo)
            for a in no.names:
                apelidos[a.asname or a.name] = f"{modulo}.{a.name}"
                problemas += _par(modulo.split(".")[-1], a.name, nome, arquivo)
                if modulo == "random" or modulo == "secrets":
                    if arquivo not in ONDE_RELOGIO:
                        problemas.append(f"{nome}: {modulo}.{a.name} fora de principal.py e tempo.py")

    for no in ast.walk(arvore):
        if isinstance(no, ast.Name) and no.id in NOMES_NOVOS:
            problemas.append(f"{nome}: {no.id} não existe no Python 3.10")
        if isinstance(no, ast.Call):
            if isinstance(no.func, ast.Name) and no.func.id in PROIBIDAS_CHAMADAS:
                problemas.append(f"{nome}: chamada proibida {no.func.id}()")
            for kw in no.keywords:
                if kw.arg == "shell" and not (isinstance(kw.value, ast.Constant) and kw.value.value is False):
                    problemas.append(f"{nome}: shell= diferente de False")
        if isinstance(no, ast.Attribute) and no.attr in ATRIBUTOS_DO_SISTEMA and arquivo not in ONDE_SISTEMA:
            problemas.append(f"{nome}: .{no.attr} contorna Leitor/Efeitos; só em {sorted(ONDE_SISTEMA)}")
        if isinstance(no, ast.Attribute):
            pontuado = _nome_pontuado(no)
            if pontuado is None:
                continue
            cabeca, _, resto = pontuado.partition(".")
            real = apelidos.get(cabeca, cabeca)
            completo = f"{real}.{resto}" if resto else real
            partes = completo.split(".")
            if len(partes) >= 2:
                problemas += _par(partes[-2], partes[-1], nome, arquivo)
                if partes[0] in ("random", "secrets") and len(partes) == 2 and arquivo not in ONDE_RELOGIO \
                        and partes[1][:1].islower():
                    problemas.append(f"{nome}: {completo} fora de principal.py e tempo.py")
    return sorted(set(problemas))


def _import(modulo: str, nome: str, arquivo: str) -> list:
    raiz = _raiz(modulo)
    problemas = []
    if raiz in PROIBIDOS_IMPORT:
        problemas.append(f"{nome}: import proibido de {modulo}")
    if raiz in IMPORTS_RESTRITOS and arquivo not in IMPORTS_RESTRITOS[raiz]:
        problemas.append(f"{nome}: {modulo} só pode ser importado em {sorted(IMPORTS_RESTRITOS[raiz])}")
    if raiz == "importlib":
        problemas.append(f"{nome}: importlib proibido")
    return problemas


def _par(modulo: str, atributo: str, nome: str, arquivo: str) -> list:
    """Regras de um par (módulo, atributo), venha de 'a.b' ou de 'from a import b'."""
    par = (modulo, atributo)
    problemas = []
    if par in SINAIS and arquivo not in ONDE_SINAIS:
        problemas.append(f"{nome}: {modulo}.{atributo} só em sistema.py")
    if par in PROIBIDOS_ATRIBUTOS:
        problemas.append(f"{nome}: {modulo}.{atributo} proibido")
    if par in RELOGIO and arquivo not in ONDE_RELOGIO:
        problemas.append(f"{nome}: {modulo}.{atributo} fora de principal.py e tempo.py")
    if par in NOVOS:
        problemas.append(f"{nome}: {modulo}.{atributo} não existe no Python 3.10")
    return problemas


def modulos() -> list:
    return sorted(PACOTE.rglob("*.py"))


# ---------------------------------------------------------------------------
# Testes: a trava contra processo, sinal e rede reais (C3)
# ---------------------------------------------------------------------------

TESTES = Path(__file__).resolve().parent
# Prefixos de nome (já sem apelido) que tocam a máquina ou a rede de verdade.
TOQUES_REAIS = ("subprocess.", "socket.", "urllib.request.urlopen", "http.client.", "http.server.", "os.kill",
                "os.killpg", "os.posix_spawn", "os.pidfd_open", "signal.pidfd_send_signal", "os.fork", "os.exec",
                "os.spawn", "os.system", "os.popen", "Sistema", "guardiao.sistema.Sistema", "TransporteUrllib",
                "guardiao.rede.TransporteUrllib", "notificar_systemd", "guardiao.sistema.notificar_systemd")
TRAVAS = {"barrar_real", "ligar_trava"}
BASES_TRAVADAS = {"Base"}  # tests.base.Base liga a trava no setUp


def classes_sem_trava(fonte: str, nome: str) -> list:
    """Classes de teste que tocam processo, sinal ou rede real sem trava nem `REAL = True`.

    Uma classe está travada se declara `REAL = True`, herda de `Base`, ou herda (no mesmo
    módulo) de classe cujo `setUp` chama `barrar_real` ou `ligar_trava`. Classe destravada só
    é aceita se não chamar nenhum nome de TOQUES_REAIS (citar o nome sem chamar, para
    comparar identidade ou ler docstring, é permitido).
    """
    arvore = ast.parse(fonte, filename=nome)
    apelidos = {}
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for a in no.names:
                apelidos[a.asname or _raiz(a.name)] = a.name if a.asname else _raiz(a.name)
        elif isinstance(no, ast.ImportFrom) and no.module:
            for a in no.names:
                apelidos[a.asname or a.name] = f"{no.module}.{a.name}"
    classes = {c.name: c for c in arvore.body if isinstance(c, ast.ClassDef)}

    def real(c) -> bool:
        return any(isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "REAL" for t in n.targets)
                   and isinstance(n.value, ast.Constant) and n.value.value is True for n in c.body)

    def travada(c, vistos=()) -> bool:
        if c.name in vistos:
            return False
        for f in c.body:
            if isinstance(f, ast.FunctionDef) and f.name == "setUp":
                if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in TRAVAS
                       for n in ast.walk(f)):
                    return True
        for b in c.bases:
            base = _nome_pontuado(b) or ""
            if base.split(".")[-1] in BASES_TRAVADAS and apelidos.get(base, "").startswith("tests.base"):
                return True
            if base in classes and travada(classes[base], vistos + (c.name,)):
                return True
        return False

    def toques(c) -> list:
        achados = []
        for n in ast.walk(c):
            if isinstance(n, ast.Call):  # chamar (ou instanciar) é o que toca; citar para comparar não
                pontuado = _nome_pontuado(n.func)
                if pontuado is None:
                    continue
                cabeca, _, resto = pontuado.partition(".")
                completo = apelidos.get(cabeca, cabeca) + ("." + resto if resto else "")
                if any(completo == t.rstrip(".") or completo.startswith(t) for t in TOQUES_REAIS):
                    achados.append(completo)
        return achados

    problemas = []
    for c in classes.values():
        e_teste = any(isinstance(f, ast.FunctionDef) and f.name.startswith("test") for f in c.body)
        if not e_teste or real(c) or travada(c):
            continue
        achados = toques(c)
        if achados:
            problemas.append(f"{nome}: {c.name} usa {sorted(set(achados))[0]} sem trava (herde de Base, chame "
                             "barrar_real no setUp ou declare REAL = True)")
    return problemas


class TestTravaNosTestes(unittest.TestCase):
    def test_todo_teste_que_toca_o_real_esta_travado(self):
        for caminho in sorted(TESTES.glob("test_*.py")):
            with self.subTest(caminho.name):
                self.assertEqual(classes_sem_trava(caminho.read_text(encoding="utf-8"), caminho.name), [])

    def test_detector_acusa(self):
        ruim = ("import subprocess\nimport unittest\nclass TestX(unittest.TestCase):\n"
                "    def test_a(self):\n        subprocess.run(['true'])\n")
        self.assertTrue(classes_sem_trava(ruim, "x.py"))
        self.assertTrue(classes_sem_trava(ruim.replace("import subprocess", "from subprocess import run as r")
                                          .replace("subprocess.run", "r"), "x.py"))
        self.assertTrue(classes_sem_trava("import os, unittest\nclass T(unittest.TestCase):\n"
                                          "    def test_a(self):\n        os.kill(1, 9)\n", "x.py"))
        self.assertEqual(classes_sem_trava(ruim.replace("(unittest.TestCase):", "(unittest.TestCase):\n"
                                                        "    REAL = True"), "x.py"), [])
        self.assertEqual(classes_sem_trava("from tests.base import Base\nimport subprocess\nclass T(Base):\n"
                                           "    def test_a(self):\n        subprocess.run([])\n", "x.py"), [])
        travada = ("import subprocess, unittest\nfrom tests.simulador_sistema import barrar_real\n"
                   "class B(unittest.TestCase):\n    def setUp(self):\n        barrar_real(self)\n"
                   "class T(B):\n    def test_a(self):\n        subprocess.run([])\n")
        self.assertEqual(classes_sem_trava(travada, "x.py"), [])


class TestCodigoAtual(unittest.TestCase):
    def test_ha_modulos(self):
        nomes = {str(p.relative_to(PACOTE)) for p in modulos()}
        self.assertTrue({"sistema.py", "rede.py", "estado.py", "principal.py", "tempo.py"} <= nomes)

    def test_todo_modulo_respeita_as_regras(self):
        for caminho in modulos():
            nome = str(caminho.relative_to(PACOTE))
            with self.subTest(nome):
                self.assertEqual(violacoes(caminho.read_text(encoding="utf-8"), nome), [])

    def test_todo_modulo_importa(self):
        import importlib  # só nos testes; em guardiao/ é proibido
        for caminho in modulos():
            partes = caminho.relative_to(PACOTE.parent).with_suffix("").parts
            nome = ".".join(partes[:-1] if partes[-1] == "__init__" else partes)
            with self.subTest(nome):
                self.assertIsNotNone(importlib.import_module(nome))


FUT = '"""Doc."""\nfrom __future__ import annotations\n'


class TestDetector(unittest.TestCase):
    """Cada regra acusa a violação num trecho em memória."""

    def acusa(self, trecho, nome="outro.py", contem=""):
        problemas = violacoes(FUT + trecho, nome)
        self.assertTrue(problemas, f"não acusou: {trecho!r}")
        if contem:
            self.assertTrue(any(contem in p for p in problemas), problemas)

    def passa(self, trecho, nome="outro.py"):
        self.assertEqual(violacoes(FUT + trecho, nome), [])

    def test_sistema_escondido(self):
        """A1: o Sistema real atrás de Efeitos/Leitor não é alcançável fora de sistema.py e principal.py."""
        self.acusa("def f(e):\n    return e._sistema\n", contem="_sistema")
        self.acusa("def f(e, c):\n    return e._sistema.executar(c, {}, None)\n", contem="executar")
        self.acusa("def f(s, c):\n    return s.executar(c, {}, None)\n", "checklist/x.py", contem="executar")
        self.passa("def f(s, c):\n    return s._sistema.executar(c, {}, None)\n", "sistema.py")

    def test_limpo(self):
        self.passa("import os\nx = os.path.join('a', 'b')\n")

    def test_subprocess(self):
        self.acusa("import subprocess\n", contem="subprocess")
        self.acusa("from subprocess import run\n", contem="subprocess")
        self.passa("import subprocess\n", "sistema.py")
        self.acusa("import subprocess\n", "acoes/sistema.py")  # exceção só na raiz do pacote

    def test_rede(self):
        for trecho in ("import urllib.request\n", "from urllib import request\n", "import http.client\n",
                       "import ssl\n", "import socket\n", "from http import client\n"):
            self.acusa(trecho)
            self.passa(trecho, "rede.py")
        self.passa("import socket\n", "sistema.py")
        self.acusa("import ssl\n", "sistema.py")

    def test_sinais(self):
        self.acusa("import os\nos.kill(1, 9)\n", contem="os.kill")
        self.acusa("import os\nos.killpg(1, 9)\n", contem="os.killpg")
        self.acusa("import os\nos.pidfd_open(1)\n", contem="pidfd_open")
        self.acusa("import signal\nsignal.pidfd_send_signal(3, 9)\n", contem="pidfd_send_signal")
        self.acusa("from os import kill\n", contem="os.kill")
        self.acusa("import os as o\no.kill(1, 9)\n", contem="os.kill")
        self.passa("import os\nos.kill(1, 9)\n", "sistema.py")

    def test_proibidos(self):
        self.acusa("import subprocess\nsubprocess.run('x', shell=True)\n", "sistema.py", "shell")
        self.acusa("f(shell=x)\n", contem="shell")
        self.passa("f(shell=False)\n")
        self.acusa("eval('1')\n", contem="eval")
        self.acusa("exec('1')\n", contem="exec")
        self.acusa("compile('1', 'a', 'exec')\n", contem="compile")
        self.acusa("__import__('os')\n", contem="__import__")
        self.acusa("import importlib\nimportlib.import_module('os')\n", contem="import")
        self.acusa("from importlib import import_module\n", contem="import")
        self.acusa("import pickle\n", contem="pickle")
        self.acusa("import marshal\n", contem="marshal")
        self.acusa("import shelve\n", contem="shelve")
        self.acusa("import os\nos.system('x')\n", "principal.py", "os.system")
        self.acusa("import os\nos.popen('x')\n", "sistema.py", "os.popen")

    def test_relogio_e_aleatorio(self):
        casos = ("from datetime import datetime\ndatetime.now()\n", "import datetime\ndatetime.datetime.utcnow()\n",
                 "from datetime import date\nimport datetime\ndatetime.datetime.today()\n",
                 "import time\ntime.time()\n", "import time\ntime.sleep(1)\n", "from time import sleep\n",
                 "import random\nrandom.random()\n", "import random\nrandom.choice([1])\n",
                 "from random import randint\n", "import uuid\nuuid.uuid4()\n", "import uuid\nuuid.uuid1()\n",
                 "import os\nos.urandom(4)\n", "import secrets\nsecrets.token_hex()\n",
                 "from secrets import token_bytes\n")
        for trecho in casos:
            with self.subTest(trecho):
                self.acusa(trecho)
                self.passa(trecho, "principal.py")
                self.passa(trecho, "tempo.py")
        self.passa("import random\nr = random.Random(1)\n")  # classe injetável é permitida

    def test_future(self):
        problemas = violacoes('"""Doc."""\nimport os\n', "outro.py")
        self.assertTrue(any("__future__" in p for p in problemas))
        self.assertTrue(violacoes("import os\nfrom __future__ import annotations\n", "outro.py"))
        self.assertEqual(violacoes("from __future__ import annotations\n", "outro.py"), [])
        self.assertTrue(violacoes("", "outro.py"))

    def test_compila_em_310(self):
        self.acusa("type X = int\n", contem="3.10")
        self.acusa("def f[T](x: T) -> T:\n    return x\n", contem="3.10")
        self.acusa("try:\n    pass\nexcept* ValueError:\n    pass\n", contem="3.10")

    def test_novidades(self):
        for trecho in ("import datetime\nx = datetime.UTC\n", "from datetime import UTC\n",
                       "import hashlib\nhashlib.file_digest(f, 'sha256')\n", "from itertools import batched\n",
                       "raise ExceptionGroup('x', [])\n", "from typing import Self\n", "import typing\ntyping.override\n",
                       "from enum import StrEnum\n", "from typing import Never\n", "from typing import LiteralString\n",
                       "import tomllib\n"):
            with self.subTest(trecho):
                self.acusa(trecho, "principal.py")


if __name__ == "__main__":
    unittest.main()
