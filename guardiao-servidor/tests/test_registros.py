"""Registros fechados: checklist, detectores, ações e as leituras declaradas por produtor."""
from __future__ import annotations

import ast
import unittest
from pathlib import Path
from unittest import mock

from guardiao import checklist, modelos, tempo, vigia
from guardiao.acoes import executor
from guardiao.checklist import registro
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import DETECTORES
from tests.base import Base
from tests.test_contratos import LEITURAS_DO_COLETOR, SEM_COMANDO

RAIZ = Path(__file__).resolve().parent.parent / "guardiao"


class TestChecklist(Base):
    def test_ids_iguais_ao_catalogo(self):
        ids = set(modelos.ids_do_catalogo("verificacoes"))
        self.assertEqual(set(checklist.VERIFICACOES), ids)
        self.assertEqual(set(checklist.CORRECOES), ids)
        self.assertEqual(registro.conferir(checklist.VERIFICACOES, checklist.CORRECOES), [])

    def test_correcoes_com_motivo_e_passos(self):
        for id_, dado in checklist.CORRECOES.items():
            with self.subTest(id_):
                self.assertTrue(str(dado.get("motivo", "")).strip())
                self.assertGreaterEqual(len(dado.get("passos", ())), 1)

    def _nunca_passou(self, base):
        resultados = checklist.verificar(self.fotografia(), base, self.cfg)
        self.assertEqual([r.id for r in resultados], list(modelos.ids_do_catalogo("verificacoes")))
        aprovados = [r.id for r in resultados if r.veredito == "passou"]
        self.assertEqual(aprovados, [], "aprovou sem ter visto o dado")

    def test_fotografia_vazia_sem_base_nunca_passa(self):
        self._nunca_passou(None)

    def test_fotografia_vazia_base_vazia_nunca_passa(self):
        self._nunca_passou({})

    def test_id_repetido_e_erro(self):
        from guardiao.checklist import _juntar, arq, atu
        with mock.patch.object(atu, "VERIFICACOES", {next(iter(arq.VERIFICACOES)): None}):
            with self.assertRaises(RuntimeError):
                _juntar("VERIFICACOES")


class TestDetectores(Base):
    def test_ids_iguais_ao_catalogo(self):
        self.assertEqual(set(DETECTORES), set(modelos.ids_do_catalogo("detectores")))

    def test_fotografia_vazia_nada_emite(self):
        for ctx in (Contexto(), Contexto(base={})):
            eventos, falhas = vigia.detectar(self.fotografia(), self.cfg, self.agora, ctx)
            self.assertEqual((eventos, falhas), ([], {}))

    def test_detector_que_levanta_nao_derruba_os_outros(self):
        chamados = []

        def quebra(*_a):
            raise KeyError("x")

        def anota(id_):
            def detectar(foto, cfg, agora, ctx):
                chamados.append(id_)
                return []
            return detectar

        ids = sorted(DETECTORES)
        trocas = {id_: anota(id_) for id_ in ids}
        trocas[ids[0]] = quebra
        with mock.patch.dict(DETECTORES, trocas):
            eventos, falhas = vigia.detectar(self.fotografia(), self.cfg, self.agora, Contexto())
        self.assertEqual(falhas, {ids[0]: "KeyError"})
        self.assertEqual(chamados, ids[1:])
        self.assertEqual(eventos, [])

    def test_retorno_invalido_descartado(self):
        ids = sorted(DETECTORES)
        evento = modelos.novo_evento(ids[0], tempo.iso(self.agora), "alta", {"tipo": "ip", "ip": "203.0.113.9"})
        trocas = {id_: (lambda *a: []) for id_ in ids}
        trocas[ids[0]] = lambda *a: [evento, "lixo"]
        trocas[ids[1]] = lambda *a: None
        with mock.patch.dict(DETECTORES, trocas):
            eventos, falhas = vigia.detectar(self.fotografia(), self.cfg, self.agora, Contexto())
        self.assertEqual(eventos, [evento])
        self.assertEqual(falhas, {ids[0]: vigia.RETORNO_INVALIDO, ids[1]: vigia.RETORNO_INVALIDO})

    def test_id_repetido_e_erro(self):
        from guardiao.vigia.detectores import _juntar, dac, dar
        with mock.patch.object(dar, "DETECTORES", {next(iter(dac.DETECTORES)): None}):
            with self.assertRaises(RuntimeError):
                _juntar()


class TestAcoes(Base):
    def test_tipos_iguais_ao_catalogo(self):
        self.assertEqual(set(executor.juntar()), set(modelos.ids_do_catalogo("acoes")))


def _rodar_literais(caminho: Path) -> set:
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    nomes = set()
    for no in ast.walk(arvore):
        if (isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute) and no.func.attr == "rodar"
                and no.args and isinstance(no.args[0], ast.Constant) and isinstance(no.args[0].value, str)):
            nomes.add(no.args[0].value)
    return nomes


class TestLeiturasPorProdutor(Base):
    def test_leituras_declaradas(self):
        for pasta in ("coletores", "adaptadores"):
            for caminho in sorted((RAIZ / pasta).glob("*.py")):
                nome = caminho.stem
                if nome in ("__init__", "comum"):
                    continue
                with self.subTest(produtor=nome):
                    usadas = _rodar_literais(caminho)
                    if nome in SEM_COMANDO:
                        self.assertEqual(usadas, set())
                    else:
                        self.assertIn(nome, LEITURAS_DO_COLETOR)
                        self.assertEqual(usadas - set(LEITURAS_DO_COLETOR[nome]), set())


if __name__ == "__main__":
    unittest.main()
