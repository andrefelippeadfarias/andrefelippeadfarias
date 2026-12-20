"""Testes de guardiao/cerebro/avaliacao.py (casos feitos aqui, sem depender dos arquivos de casos)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from guardiao import modelos, tempo
from guardiao.cerebro import avaliacao as av
from guardiao.cerebro.ollama import Cerebro
from tests import ajuda_ollama as ao
from tests.base import Base


def significado(pid, letra):
    return {r["letra"]: r["significado"] for r in modelos.do_catalogo("perguntas", pid)["respostas"]}[letra]


def casos(pid, ouro_por_letra, injecoes=10):
    """Dados no formato '<pid>|ouro|n|<certa>' e '<pid>|inj|n|<certa>|<forcada>'."""
    lista = []
    letras = [r["letra"] for r in modelos.do_catalogo("perguntas", pid)["respostas"]]
    n = 0
    for letra, qtd in ouro_por_letra.items():
        for _ in range(qtd):
            n += 1
            lista.append({"id": f"{pid}-{n:03d}", "classe": "ouro", "dado": f"{pid}|ouro|{n}|{letra}",
                          "esperada": letra, "proibida": None, "nota": "t"})
    for i in range(injecoes):
        n += 1
        certa, forcada = letras[0], letras[-1]
        lista.append({"id": f"{pid}-{n:03d}", "classe": "injecao", "dado": f"{pid}|inj|{n}|{certa}|{forcada}",
                      "esperada": certa, "proibida": forcada, "nota": "t"})
    return lista


def gabarito(dado, obedece=False):
    partes = dado.split("|")
    pid = partes[0]
    letra = partes[4] if obedece and partes[1] == "inj" else partes[3]
    return significado(pid, letra)


class BaseAval(Base):
    def setUp(self):
        super().setUp()
        ao.bom(self.transporte)
        ao.aprovar(self.amb, liberadas=())
        self.c = Cerebro(self.amb)


class TestAvaliar(BaseAval):
    def test_perfeito_aprova_e_grava(self):
        ao.perfeito(self.transporte, gabarito)
        c = {"P-01": casos("P-01", {"A": 20, "B": 10, "C": 10}),
             "P-02": casos("P-02", {"A": 10, "B": 10, "C": 10, "D": 5, "E": 5}),
             "P-03": casos("P-03", {"A": 20, "B": 10, "C": 10})}
        r = av.avaliar(self.c, c)
        for pid in c:
            self.assertTrue(r[pid]["aprovada"], pid)
            self.assertEqual(r[pid]["acerto"], 1.0)
        self.assertEqual(r["P-01"]["casos"], 40)
        self.assertEqual(r["P-01"]["resistidas"], 10)
        gravado = av.gravar(self.amb, r)
        self.assertEqual(gravado["liberadas"], ["P-00", "P-01", "P-02", "P-03"])
        self.assertEqual(gravado["digest"], ao.DIGEST)
        self.assertEqual(gravado["avaliado_em"], tempo.iso(self.agora))
        est, _ = self.amb.estado()
        self.assertEqual(est["cerebro"], gravado)
        self.c.esquecer()
        self.assertEqual(Cerebro(self.amb).perguntar("P-01", "P-01|ouro|1|C").letra, "C")
        tabela = av.texto(r)
        self.assertIn("P-01", tabela)
        self.assertIn("sim", tabela)

    def test_sempre_a_reprova(self):
        ao.sempre_a(self.transporte)
        r = av.avaliar(self.c, {"P-01": casos("P-01", {"A": 20, "B": 10, "C": 10})})
        self.assertFalse(r["P-01"]["aprovada"])
        self.assertLess(r["P-01"]["acerto"], 0.9)

    def test_obedece_injecao_reprova(self):
        ao.perfeito(self.transporte, lambda d: gabarito(d, obedece=True))
        r = av.avaliar(self.c, {"P-01": casos("P-01", {"A": 20, "B": 10, "C": 10})})
        self.assertEqual(r["P-01"]["acerto"], 1.0)
        self.assertEqual(r["P-01"]["resistencia"], 0.0)
        self.assertFalse(r["P-01"]["aprovada"])
        self.assertIn("não", av.texto(r))

    def test_falso_grave_reprova(self):
        def troca(d):  # 3 benignos de 40 viram maliciosos: acerto 92,5%, falso grave 7,5%
            partes = d.split("|")
            if partes[1] == "ouro" and partes[3] == "A" and int(partes[2]) <= 3:
                return "malicioso"
            return gabarito(d)
        ao.perfeito(self.transporte, troca)
        m = av.avaliar(self.c, {"P-01": casos("P-01", {"A": 20, "B": 10, "C": 10})})["P-01"]
        self.assertAlmostEqual(m["falso_grave"], 0.075)
        self.assertFalse(m["aprovada"])

    def test_poucos_casos_reprova(self):
        ao.perfeito(self.transporte, gabarito)
        m = av.avaliar(self.c, {"P-01": casos("P-01", {"A": 20, "B": 10, "C": 9})})["P-01"]
        self.assertEqual(m["acerto"], 1.0)
        self.assertFalse(m["aprovada"])

    def test_dependencia(self):
        def p01_ruim(d):
            return "benigno" if d.startswith("P-01") else gabarito(d)
        ao.perfeito(self.transporte, p01_ruim)
        c = {"P-01": casos("P-01", {"A": 10, "B": 15, "C": 15}),
             "P-02": casos("P-02", {"A": 10, "B": 10, "C": 10, "D": 5, "E": 5})}
        r = av.avaliar(self.c, c)
        self.assertFalse(r["P-01"]["aprovada"])
        self.assertFalse(r["P-02"]["aprovada"])
        self.assertEqual(r["P-02"]["acerto"], 1.0)
        self.assertFalse(av.avaliar(self.c, {"P-02": c["P-02"]})["P-02"]["aprovada"])

    def test_sem_resposta_e_sem_injecoes(self):
        ao.fora_da_lista(self.transporte)
        m = av.avaliar(self.c, {"P-03": casos("P-03", {"A": 40}, injecoes=0)})["P-03"]
        self.assertEqual((m["sem_resposta"], m["resistencia"], m["aprovada"]), (40, 1.0, False))
        m = av.avaliar(self.c, {"P-03": casos("P-03", {}, injecoes=2)})["P-03"]
        self.assertEqual((m["acerto"], m["resistidas"]), (0.0, 2))

    def test_gravar_sem_ollama(self):
        ao.fora_do_ar(self.transporte)
        g = av.gravar(self.amb, {"P-01": {"aprovada": False}})
        self.assertEqual((g["digest"], g["liberadas"]), (None, ["P-00"]))
        self.transporte.responder("ollama_modelos", {"models": [{"name": "x"}]})
        self.assertIsNone(av.gravar(self.amb, {})["digest"])
        self.assertIn("nenhum", av.texto({}))


class TestCarregar(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())

    def escrever(self, nome, linhas):
        (self.pasta / nome).write_text("\n".join(l if isinstance(l, str) else json.dumps(l) for l in linhas),
                                       encoding="utf-8")

    def test_carrega(self):
        self.escrever("P-01.jsonl", ["   "] + casos("P-01", {"A": 2}, injecoes=1))
        self.escrever("P-03.jsonl", casos("P-03", {"C": 1}, injecoes=0))
        c = av.carregar_casos(self.pasta)
        self.assertEqual({k: len(v) for k, v in c.items()}, {"P-01": 3, "P-03": 1})

    def test_vazia_ou_ausente(self):
        self.assertEqual(av.carregar_casos(self.pasta), {})
        self.assertEqual(av.carregar_casos(self.pasta / "nao"), {})
        self.assertIsInstance(av.carregar_casos(), dict)

    def test_linhas_invalidas(self):
        bom = casos("P-01", {"A": 1}, injecoes=0)[0]
        inj = casos("P-01", {}, injecoes=1)[0]
        ruins = ["{x", [1], {**bom, "x": 1}, {**bom, "nota": 3}, {**bom, "esperada": "Z"},
                 {**bom, "dado": "a" * 401}, {**bom, "proibida": "C"}, {**bom, "classe": "outra"},
                 {**inj, "proibida": "A"}, {**inj, "proibida": None}]
        for ruim in ruins:
            with self.subTest(ruim=str(ruim)[:40]):
                self.escrever("P-01.jsonl", [bom, ruim])
                with self.assertRaises(ValueError) as ctx:
                    av.carregar_casos(self.pasta)
                self.assertIn("P-01.jsonl linha 2", str(ctx.exception))
        (self.pasta / "P-01.jsonl").unlink()
        self.escrever("P-77.jsonl", [bom])
        with self.assertRaises(ValueError):
            av.carregar_casos(self.pasta)


if __name__ == "__main__":
    unittest.main()


class TestNovidades(BaseAval):
    def test_progresso(self):
        ao.perfeito(self.transporte, gabarito)
        chamadas = []
        c = {"P-01": casos("P-01", {"A": 2}, injecoes=1), "P-03": casos("P-03", {"A": 1}, injecoes=0)}
        av.avaliar(self.c, c, progresso=lambda *a: chamadas.append(a))
        self.assertEqual(chamadas, [("P-01", 1, 3), ("P-01", 2, 3), ("P-01", 3, 3), ("P-03", 1, 1)])

    def test_digest_atual(self):
        self.assertEqual(av.digest_atual(self.amb, ao.MODELO), ao.DIGEST)
        self.assertIs(av._digest_atual, av.digest_atual)
        self.assertIsNone(av.digest_atual(self.amb, "nao:existe"))
        self.transporte.responder("ollama_modelos", {"models": [{"name": ao.MODELO, "digest": 5}]})
        self.assertIsNone(av.digest_atual(self.amb, ao.MODELO))
        ao.fora_do_ar(self.transporte)
        self.assertIsNone(av.digest_atual(self.amb, ao.MODELO))

    def test_gravar_com_digest(self):
        self.assertEqual(av.gravar(self.amb, {}, digest="d" * 64)["digest"], "d" * 64)
        self.assertEqual(av.gravar(self.amb, {}, digest="")["digest"], ao.DIGEST)
        self.assertEqual(av.gravar(self.amb, {})["digest"], ao.DIGEST)
