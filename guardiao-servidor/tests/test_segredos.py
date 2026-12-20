"""Segredos: leitura de arquivo fechado e valor que nunca aparece em repr, erro, formatação ou serialização."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import unittest
from pathlib import Path

from guardiao import segredos
from guardiao.segredos import Segredo, SegredoInvalido

CANARIO = "123456789:CANARIO-NUNCA-PODE-APARECER_abcdefghij"


class TestSegredo(unittest.TestCase):
    def test_revela_so_quando_pedem(self):
        s = Segredo(CANARIO)
        self.assertEqual(s.revelar(), CANARIO)

    def test_nao_vaza_por_nenhuma_saida(self):
        s = Segredo(CANARIO)
        saidas = [repr(s), str(s), f"{s}", f"{s!r}", f"{s:>80}", "%s" % s, "%r" % (s,), "{}".format(s), repr([s]),
                  repr({"token": s}), str(Exception(s)), repr(ValueError("falhou", s)), repr(vars(s) if hasattr(s, "__dict__") else s)]
        for saida in saidas:
            self.assertNotIn("CANARIO", saida)
            self.assertIn("***", saida)

    def test_nao_serializa(self):
        s = Segredo(CANARIO)
        for serializar in (s.__reduce__, lambda: s.__reduce_ex__(4), lambda: copy.copy(s), lambda: copy.deepcopy(s)):
            with self.assertRaises(TypeError):
                serializar()
        with self.assertRaises(TypeError):
            json.dumps({"token": s})
        self.assertEqual(json.dumps({"token": s}, default=str), '{"token": "Segredo(***)"}')

    def test_imutavel_e_sem_atributo_com_o_valor(self):
        s = Segredo(CANARIO)
        with self.assertRaises(AttributeError):
            s.valor = "outro"
        with self.assertRaises(AttributeError):
            s._revelar = lambda: "outro"
        self.assertFalse(hasattr(s, "__dict__"))
        self.assertEqual(s.revelar(), CANARIO)

    def test_recusa_vazio_e_tipo_errado(self):
        for ruim in ("", None, 5, b"abc", ["x"]):
            with self.assertRaises(SegredoInvalido):
                Segredo(ruim)


class TestLerSegredo(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.uid = os.getuid()

    def arquivo(self, conteudo=CANARIO + "\n", modo=0o600, nome="telegram") -> Path:
        caminho = self.pasta / nome
        caminho.write_bytes(conteudo.encode() if isinstance(conteudo, str) else conteudo)
        os.chmod(caminho, modo)
        return caminho

    def ler(self, caminho, **k) -> Segredo:
        return segredos.ler_segredo(caminho, uid_dono=self.uid, **k)

    def recusa(self, caminho, trecho, **k):
        with self.assertRaises(SegredoInvalido) as erro:
            self.ler(caminho, **k)
        self.assertIn(trecho, str(erro.exception))
        self.assertNotIn("CANARIO", str(erro.exception))
        self.assertIsNone(erro.exception.__cause__)
        return erro.exception

    def test_le_e_tira_a_quebra_de_linha(self):
        self.assertEqual(self.ler(self.arquivo()).revelar(), CANARIO)
        self.assertEqual(self.ler(str(self.arquivo("  abc123  \n"))).revelar(), "abc123")
        self.assertEqual(self.ler(self.arquivo(modo=0o400)).revelar(), CANARIO)

    def test_dono_padrao_e_o_root(self):
        caminho = self.arquivo()
        if self.uid == 0:
            self.assertEqual(segredos.ler_segredo(caminho).revelar(), CANARIO)
        else:
            with self.assertRaises(SegredoInvalido):
                segredos.ler_segredo(caminho)

    def test_permissao_aberta_e_recusada(self):
        for modo in (0o640, 0o604, 0o644, 0o660, 0o700, 0o601, 0o610, 0o666, 0o777):
            self.recusa(self.arquivo(modo=modo), "0600")

    def test_dono_errado(self):
        with self.assertRaises(SegredoInvalido) as erro:
            segredos.ler_segredo(self.arquivo(), uid_dono=self.uid + 1)
        self.assertIn("dono", str(erro.exception))
        self.assertNotIn("CANARIO", str(erro.exception))

    def test_link_nao_e_seguido(self):
        alvo = self.arquivo()
        link = self.pasta / "link"
        os.symlink(alvo, link)
        self.recusa(link, "não foi possível abrir")

    def test_so_arquivo_regular(self):
        self.recusa(self.pasta, "não é arquivo regular")
        fifo = self.pasta / "fifo"
        os.mkfifo(fifo, 0o600)
        self.recusa(fifo, "não é arquivo regular")

    def test_ausente(self):
        erro = self.recusa(self.pasta / "nao_existe", "não foi possível abrir")
        self.assertIn("nao_existe", str(erro))

    def test_vazio_ou_grande_demais(self):
        self.recusa(self.arquivo(""), "vazio")
        self.recusa(self.arquivo("\n\n"), "única linha")
        self.recusa(self.arquivo("a" * 5000), "passa de")
        self.recusa(self.arquivo("a" * 20), "passa de", tamanho_max=10)

    def test_conteudo_invalido_nao_aparece_no_erro(self):
        for conteudo in (b"CANARIO\xff\xfe", "CANARIO com espaco", "CANARIO\nsegunda", "CANARIO\x07", "CANARIO\tx"):
            self.recusa(self.arquivo(conteudo), "telegram")

    def test_erro_de_leitura_nao_vaza(self):
        from unittest import mock
        caminho = self.arquivo()
        with mock.patch("os.read", side_effect=OSError(5, "erro de entrada e saída")):
            self.recusa(caminho, "não foi possível ler")


class TestRedigir(unittest.TestCase):
    def test_troca_segredo_por_mascara(self):
        s = Segredo(CANARIO)
        url = f"https://api.telegram.org/bot{CANARIO}/sendMessage falhou: 401"
        self.assertEqual(segredos.redigir(url, [s]), "https://api.telegram.org/bot***/sendMessage falhou: 401")
        self.assertEqual(segredos.redigir(url, [CANARIO]), segredos.redigir(url, [s]))
        self.assertEqual(segredos.redigir(f"{CANARIO} e {CANARIO}", [s]), "*** e ***")

    def test_mais_longo_primeiro(self):
        self.assertEqual(segredos.redigir("chave abcdef aqui", ["abc", "abcdef"]), "chave *** aqui")
        self.assertEqual(segredos.redigir("chave abcdef aqui", [Segredo("abcdef"), Segredo("abc")]), "chave *** aqui")

    def test_entradas_vazias_e_outros_tipos(self):
        self.assertEqual(segredos.redigir("nada a esconder", []), "nada a esconder")
        self.assertEqual(segredos.redigir("texto", [None, ""]), "texto")
        self.assertEqual(segredos.redigir(ValueError(f"token {CANARIO}"), [Segredo(CANARIO)]), "token ***")
        self.assertEqual(segredos.redigir("porta 8080", [8080]), "porta ***")
        self.assertEqual(segredos.redigir("a", iter([Segredo("a")])), "***")


if __name__ == "__main__":
    unittest.main()
