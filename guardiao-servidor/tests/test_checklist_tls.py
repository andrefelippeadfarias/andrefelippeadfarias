"""Testes do checklist TLS (certificados)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import tls
from tests.base import Base

CATEGORIA = "TLS"
CERT = "/etc/letsencrypt/live/exemplo.com.br/fullchain.pem"


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    CONFIG = {"arquivos": {"certificados": [CERT], "aviso_certificado_dias": 14}}

    def v(self, id_, foto):
        r = tls.VERIFICACOES[id_](foto, self.cfg, None)
        self.assertEqual(r.id, id_)
        return r

    def cert(self, dias=60, chave_modo="0600", chave="/etc/letsencrypt/live/exemplo.com.br/privkey.pem"):
        return self.fato("certificado", chave_=CERT, caminho=CERT, dias_restantes=dias, chave_modo=chave_modo,
                         chave_caminho=chave)


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(tls.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(tls.CORRECOES), ids_da_categoria())
        for id_, c in tls.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)

    def test_nao_coletado_e_erro(self):
        for id_ in tls.VERIFICACOES:
            r = self.v(id_, self.fotografia())
            self.assertEqual(r.veredito, "erro", id_)
            self.assertIn("não coletado", r.detalhe)

    def test_configurado_sem_fato_e_erro(self):
        for id_ in tls.VERIFICACOES:
            self.assertEqual(self.v(id_, self.fotografia(vazios=("certificado",))).veredito, "erro", id_)

    def test_sem_campo_hostil(self):
        self.assertEqual(list(modelos.tipo_de_fato("certificado")["hostis"]), [])

    def test_dado_estranho_e_erro(self):
        foto = self.fotografia(self.cert())
        object.__setattr__(foto.fatos["certificado"][0], "dados", {})
        for id_ in tls.VERIFICACOES:
            self.assertEqual(self.v(id_, foto).veredito, "erro", id_)


class TestSemCertificado(Base):
    def test_nao_se_aplica(self):
        for id_, f in tls.VERIFICACOES.items():
            r = f(self.fotografia(vazios=("certificado",)), self.cfg, None)
            self.assertEqual(r.veredito, "nao_se_aplica", id_)


class TestValidade(Ajuda):
    def test_tls_01(self):
        self.assertEqual(self.v("TLS-01", self.fotografia(self.cert(0))).veredito, "passou")
        r = self.v("TLS-01", self.fotografia(self.cert(-3)))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("-3 dias", r.encontrado)

    def test_tls_02(self):
        self.assertEqual(self.v("TLS-02", self.fotografia(self.cert(14))).veredito, "passou")
        self.assertEqual(self.v("TLS-02", self.fotografia(self.cert(13))).veredito, "falhou")
        self.assertEqual(self.v("TLS-02", self.fotografia(self.cert(-1))).veredito, "falhou")


class TestChave(Ajuda):
    def test_tls_03(self):
        self.assertEqual(self.v("TLS-03", self.fotografia(self.cert(chave_modo="0600"))).veredito, "passou")
        self.assertEqual(self.v("TLS-03", self.fotografia(self.cert(chave_modo="0640"))).veredito, "passou")
        for modo in ("0644", "0660", "0604"):
            r = self.v("TLS-03", self.fotografia(self.cert(chave_modo=modo)))
            self.assertEqual(r.veredito, "falhou", modo)
            self.assertIn(modo, r.encontrado)

    def test_chave_desconhecida_e_erro(self):
        r = self.v("TLS-03", self.fotografia(self.cert(chave_modo=None, chave=None)))
        self.assertEqual(r.veredito, "erro")
