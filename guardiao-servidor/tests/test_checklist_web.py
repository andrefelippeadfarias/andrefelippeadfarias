"""Testes do checklist WEB (uploads, arquivos sensíveis, wp-config.php)."""
from __future__ import annotations

import json

from guardiao.checklist import web
from tests.base import Base

CATEGORIA = "WEB"
MARCA = "MARCA-HOSTIL-<?php system($_GET[1]);?>"
SITE = "/var/www/exemplo.com.br"
UPLOADS = SITE + "/wp-content/uploads"


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    CONFIG = {"web": {"pastas_upload": [UPLOADS], "sites_wordpress": [{"caminho": SITE, "usuario": "www-data"}]}}

    def v(self, id_, foto):
        r = web.VERIFICACOES[id_](foto, self.cfg, None)
        self.assertEqual(r.id, id_)
        return r

    def upload(self, nome="x.php", classe="php"):
        return self.fato("upload_suspeito", chave_=UPLOADS + "/2024/" + classe, pasta=UPLOADS,
                         caminho=UPLOADS + "/2024/a.php", nome=nome, classe=classe)

    def wp(self, **c):
        dados = {"site": SITE, "caminho": SITE + "/wp-config.php", "modo": "0640", "legivel_por_outros": False,
                 "edicao_desligada": True, "depuracao_ligada": False, **c}
        return self.fato("wp_config", chave_=SITE + "/wp-config.php", **dados)


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(web.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(web.CORRECOES), ids_da_categoria())
        for id_, c in web.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
            self.assertIn("aviso", c)

    def test_nao_coletado_e_erro(self):
        for id_ in web.VERIFICACOES:
            r = self.v(id_, self.fotografia())
            self.assertEqual(r.veredito, "erro", id_)
            self.assertIn("não coletado", r.detalhe)

    def test_hostil_nao_vaza(self):
        r = self.v("WEB-01", self.fotografia(self.upload(nome=MARCA)))
        self.assertEqual(r.veredito, "falhou")
        for texto in (r.encontrado, r.esperado, r.detalhe):
            self.assertNotIn("MARCA", texto)
            self.assertNotIn("a.php", texto)


class TestWeb01(Ajuda):
    def test_passou(self):
        self.assertEqual(self.v("WEB-01", self.fotografia(vazios=("upload_suspeito",))).veredito, "passou")

    def test_falhou(self):
        r = self.v("WEB-01", self.fotografia(self.upload(), self.upload("b.sh", "script")))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn(f"php em {UPLOADS}", r.encontrado)
        self.assertIn("2 no total", r.encontrado)


class TestWeb01SemPastas(Base):
    def test_nao_se_aplica(self):
        r = web.verificar_web_01(self.fotografia(vazios=("upload_suspeito",)), self.cfg, None)
        self.assertEqual(r.veredito, "nao_se_aplica")


class TestWeb02(Ajuda):
    def exp(self, classe, legivel):
        return self.fato("web_exposto", chave_=f"{SITE}/{classe}", site=SITE, caminho=f"{SITE}/{classe}",
                         classe=classe, legivel_por_outros=legivel)

    def test_passou(self):
        self.assertEqual(self.v("WEB-02", self.fotografia(vazios=("web_exposto",))).veredito, "passou")

    def test_falhou(self):
        r = self.v("WEB-02", self.fotografia(self.exp("env", True), self.exp("git", False)))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("legível por todos", r.encontrado)


class TestWeb03(Ajuda):
    def test_passou(self):
        r = self.v("WEB-03", self.fotografia(self.wp()))
        self.assertEqual((r.veredito, r.encontrado), ("passou", "1 conferidos"))

    def test_falhou(self):
        casos = [{"modo": "0644", "legivel_por_outros": True}, {"modo": "0604"}, {"edicao_desligada": False},
                 {"depuracao_ligada": True}]
        for c in casos:
            self.assertEqual(self.v("WEB-03", self.fotografia(self.wp(**c))).veredito, "falhou", c)

    def test_constante_ilegivel_e_erro(self):
        r = self.v("WEB-03", self.fotografia(self.wp(edicao_desligada=None)))
        self.assertEqual(r.veredito, "erro")

    def test_site_sem_fato_e_erro(self):
        r = self.v("WEB-03", self.fotografia(vazios=("wp_config",)))
        self.assertEqual(r.veredito, "erro")
        self.assertIn("não encontrado", r.detalhe)

    def test_modo_estranho_e_erro(self):
        foto = self.fotografia(self.wp())
        object.__setattr__(foto.fatos["wp_config"][0], "dados", {"site": SITE})
        self.assertEqual(self.v("WEB-03", foto).veredito, "erro")


class TestWeb03SemSites(Base):
    def test_nao_se_aplica(self):
        r = web.verificar_web_03(self.fotografia(vazios=("wp_config",)), self.cfg, None)
        self.assertEqual(r.veredito, "nao_se_aplica")
