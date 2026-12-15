"""Testes da senha e das sessões do painel (guardiao/painel/autenticacao.py)."""

from __future__ import annotations

import json
import os
import random
import shutil
import stat
import tempfile
import unittest

from guardiao.painel import autenticacao as au

N_RAPIDO = 2 ** 14
SENHA = "cavalo-bateria-grampo"


def sorteio_fixo(semente=7):
    gerador = random.Random(semente)
    return lambda n: bytes(gerador.getrandbits(8) for _ in range(n))


class Relogio:
    def __init__(self, agora=1000.0):
        self.agora = agora

    def __call__(self):
        return self.agora


class TestRegistro(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registro = au.criar_registro(SENHA, sorteio_fixo(), n=N_RAPIDO)

    def test_forma_e_conferencia(self):
        r = self.registro
        self.assertEqual(set(r), {"versao", "algoritmo", "n", "r", "p", "sal", "resumo"})
        self.assertEqual((r["versao"], r["algoritmo"], r["n"], r["r"], r["p"]), (1, "scrypt", N_RAPIDO, 8, 1))
        self.assertEqual((len(r["sal"]), len(r["resumo"])), (32, 64))
        self.assertTrue(au.registro_valido(r))
        self.assertTrue(au.conferir_senha(r, SENHA))
        self.assertFalse(au.conferir_senha(r, SENHA + "x"))
        self.assertFalse(au.conferir_senha(r, None))
        self.assertFalse(au.conferir_senha(r, "a" * 257))

    def test_producao(self):
        r = au.criar_registro("senha de producao 1", sorteio_fixo(3))
        self.assertEqual(r["n"], 32768)
        self.assertTrue(au.conferir_senha(r, "senha de producao 1"))

    def test_unicode(self):
        senha = "açaí é bom 🌴 ñ"
        r = au.criar_registro(senha, sorteio_fixo(), n=N_RAPIDO)
        self.assertTrue(au.conferir_senha(r, senha))
        self.assertFalse(au.conferir_senha(r, "acai e bom 🌴 n"))
        self.assertFalse(au.conferir_senha(r, "\ud800" * 12))

    def test_adulterado(self):
        trocas = {"versao": [2, "1", True, None], "algoritmo": ["pbkdf2", None], "n": [2 ** 15 + 1, 2 ** 13, 2 ** 18,
                  "32768", True], "r": [4, "8"], "p": [2, True], "sal": ["zz" * 16, "ab", 5, "AB" * 16],
                  "resumo": ["0" * 63, "g" * 64, None]}
        for campo, valores in trocas.items():
            for valor in valores:
                r = dict(self.registro, **{campo: valor})
                self.assertFalse(au.registro_valido(r), (campo, valor))
                self.assertFalse(au.conferir_senha(r, SENHA))
        self.assertFalse(au.registro_valido(dict(self.registro, extra=1)))
        self.assertFalse(au.registro_valido([]))
        r = dict(self.registro, resumo="0" * 64)
        self.assertFalse(au.conferir_senha(r, SENHA))

    def test_fraca(self):
        for senha in ("curta", " " * 20, "", "x" * 257, None):
            with self.assertRaises(au.SenhaFraca):
                au.criar_registro(senha, sorteio_fixo(), n=N_RAPIDO)
        with self.assertRaises(ValueError):
            au.criar_registro(SENHA, sorteio_fixo(), n=1000)
        with self.assertRaises(ValueError):
            au.criar_registro(SENHA, lambda n: b"x", n=N_RAPIDO)


class TestArquivo(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="painel-aut-", dir="/tmp/claude-0/s/134226392302/scratchpad/painel-c1")
        self.addCleanup(shutil.rmtree, self.pasta)
        self.caminho = os.path.join(self.pasta, "senha.json")
        self.registro = au.criar_registro(SENHA, sorteio_fixo(), n=N_RAPIDO)

    def test_ida_e_volta(self):
        au.gravar_registro(self.caminho, self.registro)
        info = os.stat(self.caminho)
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o640)
        self.assertEqual(info.st_gid, os.stat(self.pasta).st_gid)
        self.assertEqual(au.ler_registro(self.caminho), self.registro)
        self.assertEqual(sorted(os.listdir(self.pasta)), ["senha.json"])
        au.gravar_registro(self.caminho, self.registro)  # regrava por cima
        self.assertEqual(au.ler_registro(self.caminho), self.registro)

    def test_gravar_recusa(self):
        with self.assertRaises(ValueError):
            au.gravar_registro(self.caminho, {"versao": 1})
        with self.assertRaises(OSError):
            au.gravar_registro(os.path.join(self.pasta, "nao", "senha.json"), self.registro)

    def test_resto_temporario_e_apagado(self):
        with open(os.path.join(self.pasta, ".senha.json.tmp"), "w") as f:
            f.write("velho")
        au.gravar_registro(self.caminho, self.registro)
        self.assertEqual(os.listdir(self.pasta), ["senha.json"])

    def test_link_nao_e_lido(self):
        real = os.path.join(self.pasta, "real.json")
        au.gravar_registro(real, self.registro)
        os.symlink(real, self.caminho)
        self.assertIsNone(au.ler_registro(self.caminho))

    def test_ruins(self):
        casos = {"grande": json.dumps(dict(self.registro, x="a" * 5000)), "json": "{nao", "forma": "[1]",
                 "bytes": b"\xff\xfe".decode("latin-1")}
        for nome, texto in casos.items():
            with open(self.caminho, "w", encoding="latin-1") as f:
                f.write(texto)
            self.assertIsNone(au.ler_registro(self.caminho), nome)
        self.assertIsNone(au.ler_registro(os.path.join(self.pasta, "falta.json")))
        self.assertIsNone(au.ler_registro(self.pasta))
        self.assertIsNone(au.ler_registro(None))


class TestInterativo(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="painel-int-", dir="/tmp/claude-0/s/134226392302/scratchpad/painel-c1")
        self.addCleanup(shutil.rmtree, self.pasta)
        self.caminho = os.path.join(self.pasta, "senha.json")
        self.saida = []

    def rodar(self, respostas):
        fila = list(respostas)
        pedidos = []

        def entrada(texto):
            pedidos.append(texto)
            return fila.pop(0)
        codigo = au.definir_senha_interativo(self.caminho, entrada, self.saida.append, sorteio_fixo())
        self.assertEqual(len(pedidos), 2)
        return codigo

    def test_diferentes(self):
        self.assertEqual(self.rodar([SENHA, SENHA + "!"]), 1)
        self.assertIn("diferentes", self.saida[-1])
        self.assertFalse(os.path.exists(self.caminho))

    def test_fraca(self):
        self.assertEqual(self.rodar(["curtinha", "curtinha"]), 1)
        self.assertIn("12", self.saida[-1])
        self.assertFalse(os.path.exists(self.caminho))

    def test_gravou(self):
        self.assertEqual(self.rodar([SENHA, SENHA]), 0)
        self.assertEqual(self.saida, ["Senha do painel gravada."])
        self.assertTrue(au.conferir_senha(au.ler_registro(self.caminho), SENHA))

    def test_senha_nunca_na_saida(self):
        for respostas in ([SENHA, SENHA], [SENHA, "outra senha longa"], ["curtinha", "curtinha"]):
            self.rodar(respostas)
        texto = "\n".join(self.saida)
        for segredo in (SENHA, "outra senha longa", "curtinha"):
            self.assertNotIn(segredo, texto)


class TestPorteiro(unittest.TestCase):
    def test_sequencia(self):
        rel = Relogio()
        p = au.Porteiro(rel)
        self.assertEqual(p.espera(), 0)
        esperas = []
        for i in range(7):
            self.assertEqual(p.errou(), i + 1)
            esperas.append(p.espera())
            rel.agora += esperas[-1]
            self.assertEqual(p.espera(), 0)
        self.assertEqual(esperas, [1, 2, 4, 8, 16, 30, 30])

    def test_zera(self):
        rel = Relogio()
        p = au.Porteiro(rel)
        p.errou()
        p.errou()
        p.acertou()
        self.assertEqual(p.espera(), 0)
        self.assertEqual(p.errou(), 1)
        rel.agora += 899
        self.assertEqual(p.errou(), 2)
        rel.agora += 900
        self.assertEqual(p.espera(), 0)
        self.assertEqual(p.errou(), 1)
        self.assertEqual(p.espera(), 1)


class TestSessoes(unittest.TestCase):
    def setUp(self):
        self.rel = Relogio()
        self.s = au.Sessoes(self.rel, sorteio_fixo(), inatividade_s=1800)

    def test_abrir_validar(self):
        cookie, csrf = self.s.abrir()
        self.assertRegex(cookie, r"^[0-9a-f]{64}$")
        self.assertRegex(csrf, r"^[0-9a-f]{64}$")
        self.assertNotEqual(cookie, csrf)
        sessao = self.s.validar(cookie, renovar=False)
        self.assertEqual(sessao["csrf"], csrf)
        sessao["pedidos"].add("p1")
        self.assertIn("p1", self.s.validar(cookie, False)["pedidos"])
        self.assertEqual(self.s.restante(cookie), 1800)
        self.assertNotIn(cookie, repr(self.s._sessoes))

    def test_inatividade(self):
        c1, _ = self.s.abrir()
        c2, _ = self.s.abrir()
        self.rel.agora += 1000
        self.assertIsNotNone(self.s.validar(c1, renovar=True))
        self.assertIsNotNone(self.s.validar(c2, renovar=False))
        self.rel.agora += 900
        self.assertIsNotNone(self.s.validar(c1, False))
        self.assertIsNone(self.s.validar(c2, False))
        self.assertEqual(self.s.restante(c2), 0)
        self.assertEqual(self.s.quantas(), 1)

    def test_teto(self):
        c, _ = self.s.abrir()
        for _ in range(12 * 2):
            self.rel.agora += 1800 - 1
            self.assertIsNotNone(self.s.validar(c, renovar=True))
        self.assertLess(self.s.restante(c), 1800)
        self.rel.agora = 1000 + 12 * 3600
        self.assertIsNone(self.s.validar(c, True))

    def test_maximo(self):
        cookies = []
        for _ in range(5):
            cookies.append(self.s.abrir()[0])
            self.rel.agora += 1
        sexto = self.s.abrir()[0]
        self.assertEqual(self.s.quantas(), 5)
        self.assertIsNone(self.s.validar(cookies[0], False))
        for c in cookies[1:] + [sexto]:
            self.assertIsNotNone(self.s.validar(c, False))

    def test_csrf(self):
        c, csrf = self.s.abrir()
        self.assertTrue(self.s.csrf_confere(c, csrf))
        self.assertFalse(self.s.csrf_confere(c, "0" * 64))
        self.assertFalse(self.s.csrf_confere(c, None))
        self.assertFalse(self.s.csrf_confere("f" * 64, csrf))

    def test_limite(self):
        c, _ = self.s.abrir()
        self.assertEqual(sum(self.s.permitir(c) for _ in range(25)), 20)
        self.rel.agora += 0.5
        self.assertFalse(self.s.permitir(c))
        self.rel.agora += 0.6
        self.assertTrue(self.s.permitir(c))
        self.assertFalse(self.s.permitir("x"))

    def test_fechar_e_derrubar(self):
        c1, _ = self.s.abrir()
        c2, _ = self.s.abrir()
        self.s.fechar(c1)
        self.s.fechar(c1)
        self.assertIsNone(self.s.validar(c1, False))
        self.assertEqual(self.s.derrubar_todas(), 1)
        self.assertIsNone(self.s.validar(c2, False))
        self.assertEqual(self.s.quantas(), 0)

    def test_cookie_invalido(self):
        self.s.abrir()
        for ruim in (None, 123, "abc", "G" * 64, "a" * 65, b"a" * 64, ["a"]):
            self.assertIsNone(self.s.validar(ruim, True))
            self.assertEqual(self.s.restante(ruim), 0)
            self.assertFalse(self.s.permitir(ruim))
            self.assertFalse(self.s.csrf_confere(ruim, "0" * 64))
            self.s.fechar(ruim)
        self.assertEqual(self.s.quantas(), 1)

    def test_sorteio_ruim(self):
        s = au.Sessoes(self.rel, lambda n: b"x", inatividade_s=10)
        with self.assertRaises(ValueError):
            s.abrir()


if __name__ == "__main__":
    unittest.main()
