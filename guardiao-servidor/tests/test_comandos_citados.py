"""Todo "sudo guardiao ..." citado ao dono (correções, catálogo e documentação) é um comando válido."""
from __future__ import annotations

import contextlib
import glob
import importlib
import io
import json
import pkgutil
import re
import shlex

import guardiao.checklist
from guardiao import cli
from tests.base import Base

_CITACAO = re.compile(r"sudo guardiao\b([^\n]*)")
_CORTES = (" (", "&&", ";", "|", "`", '"', "'", "”", "’", ", ", ")", "<", "*")
# Marcadores de exemplo trocados por valores válidos.
_MARCADORES = {"IP": "192.0.2.1", "SEU-IP": "192.0.2.1", "SEU_IP": "192.0.2.1", "ID": "ac-0123456789ab",
               "MIN": "10", "MINUTOS": "10", "N": "10", "PASTA": "/tmp/amostras"}


def _correcoes():
    for info in pkgutil.iter_modules(guardiao.checklist.__path__):
        mod = importlib.import_module(f"guardiao.checklist.{info.name}")
        for id_, c in getattr(mod, "CORRECOES", {}).items():
            for texto in [*c.get("passos", ()), c.get("aviso", "")]:
                yield f"guardiao/checklist/{info.name}.py ({id_})", texto


def _strings(dado):
    if isinstance(dado, str):
        yield dado
    elif isinstance(dado, dict):
        for v in dado.values():
            yield from _strings(v)
    elif isinstance(dado, list):
        for v in dado:
            yield from _strings(v)


def _catalogo():
    for caminho in sorted(glob.glob("guardiao/catalogo/*.json")):
        with open(caminho, encoding="utf-8") as f:
            for texto in _strings(json.load(f)):
                yield caminho, texto


def _documentos():
    for caminho in ["README.md", *sorted(glob.glob("docs/*.md")), "instalacao/LEIA.md"]:
        with open(caminho, encoding="utf-8") as f:
            for n, linha in enumerate(f, 1):
                yield f"{caminho}:{n}", linha


def _trechos(textos):
    for origem, texto in textos:
        for m in _CITACAO.finditer(texto):
            resto = m.group(1)
            for corte in _CORTES:
                resto = resto.split(corte, 1)[0]
            resto = resto.strip().rstrip(".:")
            yield origem, resto


def _pular(resto: str) -> bool:
    """Prosa: só o nome do programa, ou reticências no lugar do comando."""
    return not resto or resto.startswith("...") or resto.startswith("…") or not resto[0].isalpha()


def _argumentos(resto: str) -> list:
    return [_MARCADORES.get(p, p) for p in shlex.split(resto)]


def _invalido(args) -> bool:
    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        try:
            cli._parser().parse_args(args)
        except SystemExit:
            return True
    return False


class TestComandosCitados(Base):
    def conferir(self, textos):
        falhas, vistos = [], 0
        for origem, resto in _trechos(textos):
            if _pular(resto):
                continue
            vistos += 1
            try:
                args = _argumentos(resto)
            except ValueError:
                falhas.append(f"{origem}: sudo guardiao {resto}")
                continue
            if _invalido(args):
                falhas.append(f"{origem}: sudo guardiao {resto}")
        self.assertEqual(falhas, [], "comandos citados que o guardião não aceita:\n" + "\n".join(falhas))
        return vistos

    def test_correcoes(self):
        self.assertGreater(self.conferir(_correcoes()), 0)

    def test_catalogo(self):
        self.conferir(_catalogo())

    def test_documentacao(self):
        self.assertGreater(self.conferir(_documentos()), 0)

    def test_ensaio_nas_correcoes_tem_confirmar(self):
        sem = [f"{o}: sudo guardiao {r}" for o, r in _trechos(_correcoes())
               if r.split()[:1] == ["ensaio"] and "--confirmar" not in r.split()]
        self.assertEqual(sem, [])

    def test_detecta_comando_errado(self):
        self.assertTrue(_invalido(_argumentos("comando-que-nao-existe")))
        self.assertFalse(_invalido(_argumentos("desbloquear IP")))
