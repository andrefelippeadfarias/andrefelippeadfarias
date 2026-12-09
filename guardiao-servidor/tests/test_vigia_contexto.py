from __future__ import annotations

from guardiao.vigia.contexto import Contexto
from tests.base import Base


class TestContexto(Base):
    def test_sem_base_nada_e_novo(self):
        ctx = Contexto()
        foto = self.fotografia(self.fato("usuario", chave_="ana"))
        self.assertFalse(ctx.tem_base("usuario"))
        self.assertIsNone(ctx.na_base("usuario", "ana"))
        self.assertEqual(ctx.novos(foto, "usuario"), ())
        self.assertEqual(ctx.mudados(foto, "usuario", ("shell",)), ())

    def test_base_sem_o_tipo_nao_compara(self):
        ctx = Contexto(base={"escuta": {}})
        foto = self.fotografia(self.fato("usuario", chave_="ana"))
        self.assertFalse(ctx.tem_base("usuario"))
        self.assertEqual(ctx.novos(foto, "usuario"), ())

    def test_novos_e_mudados(self):
        ana = self.fato("usuario", chave_="ana", shell="/bin/bash")
        bia = self.fato("usuario", chave_="bia", shell="/bin/sh")
        ctx = Contexto(base={"usuario": {"ana": dict(ana.dados, shell="/usr/sbin/nologin")}})
        foto = self.fotografia(ana, bia)
        self.assertTrue(ctx.tem_base("usuario"))
        self.assertEqual(ctx.novos(foto, "usuario"), (bia,))
        self.assertEqual(ctx.na_base("usuario", "ana")["shell"], "/usr/sbin/nologin")
        mudados = ctx.mudados(foto, "usuario", ("shell",))
        self.assertEqual([(f.chave, antes["shell"]) for f, antes in mudados], [("ana", "/usr/sbin/nologin")])
        self.assertEqual(ctx.mudados(foto, "usuario", ("uid",)), ())

    def test_base_vazia_do_tipo_torna_tudo_novo(self):
        ctx = Contexto(base={"usuario": {}})
        ana = self.fato("usuario", chave_="ana")
        self.assertEqual(ctx.novos(self.fotografia(ana), "usuario"), (ana,))

    def test_antes(self):
        ctx = Contexto(anterior={"arquivo_log": {"x": {"tamanho": 10}}})
        self.assertEqual(ctx.antes("arquivo_log", "x"), {"tamanho": 10})
        self.assertIsNone(ctx.antes("arquivo_log", "y"))
        self.assertIsNone(ctx.antes("disco", "x"))

    def test_eventos_juntam_historico_e_fotografia_em_ordem(self):
        velho = self.fato("ssh_falha", chave_="a" * 16, ip="203.0.113.9")
        outro_tipo = self.fato("sudo_uso", chave_="c" * 16)
        self.avancar(30)
        novo = self.fato("ssh_falha", chave_="b" * 16, ip="203.0.113.9")
        repetido = self.fato("ssh_falha", chave_="a" * 16, ip="203.0.113.9")
        ctx = Contexto(historico=(velho, outro_tipo))
        foto = self.fotografia(novo, repetido)
        self.assertEqual([f.chave for f in ctx.eventos(foto, "ssh_falha")], ["a" * 16, "b" * 16])
        self.assertEqual(ctx.eventos(foto, "ssh_falha")[0], velho)
        self.assertEqual(ctx.eventos(self.fotografia(), "web_ip"), ())
