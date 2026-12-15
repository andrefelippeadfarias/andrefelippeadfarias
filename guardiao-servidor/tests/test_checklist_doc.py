"""Testes do checklist DOC (API e grupo do Docker)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import doc
from tests.base import Base

CATEGORIA = "DOC"


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    CONFIG = {"administradores": {"usuarios": ["admin"]}}

    def v(self, id_, foto):
        r = doc.VERIFICACOES[id_](foto, self.cfg, None)
        self.assertEqual(r.id, id_)
        return r

    def docker(self, **c):
        return self.fato("docker", **{"estado": "ok", "api_tcp": False, "soquete_modo": "0660", **c})

    def grupo(self, *membros):
        return self.fato("grupo_privilegiado", chave_="docker", nome="docker", gid=999, membros=list(membros))


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(doc.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(doc.CORRECOES), ids_da_categoria())
        for id_, c in doc.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
        self.assertTrue(doc.CORRECOES["DOC-02"]["aviso"])

    def test_nao_coletado_e_erro(self):
        for id_ in doc.VERIFICACOES:
            r = self.v(id_, self.fotografia())
            self.assertEqual(r.veredito, "erro", id_)
            self.assertIn("não coletado", r.detalhe)

    def test_tipos_sem_campo_hostil(self):
        for tipo in ("docker", "grupo_privilegiado", "escuta"):
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [])


class TestDoc01(Ajuda):
    def test_passou(self):
        r = self.v("DOC-01", self.fotografia(self.docker()))
        self.assertEqual(r.veredito, "passou")

    def test_falhou(self):
        self.assertEqual(self.v("DOC-01", self.fotografia(self.docker(api_tcp=True))).veredito, "falhou")
        self.assertEqual(self.v("DOC-01", self.fotografia(self.docker(soquete_modo="0666"))).veredito, "falhou")
        esc = self.fato("escuta", chave_="tcp/0.0.0.0/2375", proto="tcp", endereco="0.0.0.0", porta=2375,
                        alcance="todas", exe="/usr/bin/dockerd")
        local = self.fato("escuta", chave_="tcp/127.0.0.1/2375", proto="tcp", endereco="127.0.0.1", porta=2375,
                          alcance="loopback", exe="/usr/bin/dockerd")
        r = self.v("DOC-01", self.fotografia(self.docker(), esc, local))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("tcp/0.0.0.0/2375", r.encontrado)
        self.assertNotIn("127.0.0.1", r.encontrado)

    def test_nao_se_aplica(self):
        for estado in ("ausente", "desligado"):
            r = self.v("DOC-01", self.fotografia(self.docker(estado=estado, api_tcp=None, soquete_modo=None)))
            self.assertEqual(r.veredito, "nao_se_aplica")

    def test_erro(self):
        self.assertEqual(self.v("DOC-01", self.fotografia(self.docker(estado="erro"))).veredito, "erro")
        self.assertEqual(self.v("DOC-01", self.fotografia(self.docker(api_tcp=None))).veredito, "erro")
        self.assertEqual(self.v("DOC-01", self.fotografia(vazios=("docker",))).veredito, "erro")
        foto = self.fotografia(self.docker())
        object.__setattr__(foto.fatos["docker"][0], "dados", {})
        self.assertEqual(self.v("DOC-01", foto).veredito, "erro")


class TestDoc02(Ajuda):
    def test_passou(self):
        self.assertEqual(self.v("DOC-02", self.fotografia(self.grupo("admin"), self.docker())).veredito, "passou")
        self.assertEqual(self.v("DOC-02", self.fotografia(self.grupo())).veredito, "passou")

    def test_falhou(self):
        r = self.v("DOC-02", self.fotografia(self.grupo("admin", "joao")))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "joao (1 fora da lista)"))

    def test_nao_se_aplica(self):
        r = self.v("DOC-02", self.fotografia(vazios=("grupo_privilegiado",)))
        self.assertEqual(r.veredito, "nao_se_aplica")
        r = self.v("DOC-02", self.fotografia(self.grupo("joao"), self.docker(estado="ausente")))
        self.assertEqual(r.veredito, "nao_se_aplica")

    def test_docker_com_erro_ainda_confere_o_grupo(self):
        r = self.v("DOC-02", self.fotografia(self.grupo("joao"), self.docker(estado="erro")))
        self.assertEqual(r.veredito, "falhou")
