from __future__ import annotations

from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import Saida
from tests.base import Base

TIPOS = ("sshd_opcao", "ssh_servico")
BOM = {"nome": "port", "valor": "22", "valores": ["22"]}


class TestColeta(Base):
    def test_fato_valido_entra(self):
        c = Coleta(TIPOS, None, self.agora)
        f = c.fato("sshd_opcao", "port", BOM)
        self.assertEqual((f.tipo, f.chave, f.quando), ("sshd_opcao", "port", c.quando))
        self.assertEqual(c.fatos, [f])
        self.assertEqual(c.coletados, TIPOS)
        self.assertEqual((c.erros, c.descartados), ({}, {}))

    def test_fato_fora_do_contrato_e_descartado_sem_cegar_o_tipo(self):
        c = Coleta(TIPOS, None, self.agora)
        self.assertIsNone(c.fato("sshd_opcao", "port", {"nome": "port"}))
        c.fato("sshd_opcao", "port", BOM)
        self.assertEqual(c.descartados, {"sshd_opcao": 1})
        self.assertEqual(len(c.fatos), 1)
        self.assertIn("sshd_opcao", c.coletados)

    def test_erro_tira_o_tipo_e_os_fatos_dele(self):
        c = Coleta(TIPOS, None, self.agora)
        c.fato("sshd_opcao", "port", BOM)
        c.erro("sshd_opcao", "sshd -T falhou\x00\n" + "x" * 500)
        c.erro("sshd_opcao", "segundo motivo")
        self.assertEqual(c.fatos, [])
        self.assertEqual(c.coletados, ("ssh_servico",))
        self.assertTrue(c.erros["sshd_opcao"].startswith("sshd -T falhou"))
        self.assertLessEqual(len(c.erros["sshd_opcao"]), 200)
        self.assertNotIn("\x00", c.erros["sshd_opcao"])

    def test_erro_em_varios(self):
        c = Coleta(TIPOS, None, self.agora)
        c.erro_em(TIPOS, "ferramenta ausente")
        self.assertEqual(c.coletados, ())
        self.assertEqual(set(c.erros), set(TIPOS))

    def test_pedidos_filtram(self):
        c = Coleta(TIPOS, ("ssh_servico", "maquina"), self.agora)
        self.assertTrue(c.quer("ssh_servico"))
        self.assertFalse(c.quer("sshd_opcao"))
        self.assertTrue(c.quer("sshd_opcao", "ssh_servico"))
        self.assertEqual(c.coletados, ("ssh_servico",))

    def test_tipo_de_outro_modulo_e_erro_de_programa(self):
        c = Coleta(TIPOS, None, self.agora)
        with self.assertRaises(ValueError):
            c.fato("maquina", "maquina", {})
        with self.assertRaises(ValueError):
            c.erro("maquina", "x")

    def test_quando_proprio(self):
        c = Coleta(TIPOS, None, self.agora)
        f = c.fato("sshd_opcao", "port", BOM, quando="2026-01-01T00:00:00Z")
        self.assertEqual(f.quando, "2026-01-01T00:00:00Z")


class TestMotivo(Base):
    def test_ordem(self):
        self.assertEqual(motivo(Saida(0, "x", "", ok=True)), "")
        self.assertEqual(motivo(Saida(-1, "", "", ausente=True)), "ferramenta ausente")
        self.assertEqual(motivo(Saida(-1, "", "", esgotou=True, truncada=True)), "tempo esgotado")
        self.assertEqual(motivo(Saida(0, "comeco", "", truncada=True, ok=True)), "saída truncada")
        self.assertEqual(motivo(Saida(2, "texto do invasor", "")), "código de saída 2")
