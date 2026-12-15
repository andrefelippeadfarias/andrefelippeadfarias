"""Testes do checklist BKP (backup)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import bkp
from tests.base import Base

CATEGORIA = "BKP"


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    CONFIG = {"backup": {"idade_max_h": 26}}

    def v(self, id_, foto):
        r = bkp.VERIFICACOES[id_](foto, self.cfg, None)
        self.assertEqual(r.id, id_)
        return r

    def backup(self, **c):
        return self.fato("backup", **{"estado": "ok", "ferramenta": "restic", "remoto": True, "idade_h": 5, **c})


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(bkp.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(bkp.CORRECOES), ids_da_categoria())
        for id_, c in bkp.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)

    def test_nao_coletado_e_erro(self):
        for id_ in bkp.VERIFICACOES:
            r = self.v(id_, self.fotografia())
            self.assertEqual(r.veredito, "erro", id_)
            self.assertIn("não coletado", r.detalhe)

    def test_coletado_sem_fato_e_erro(self):
        for id_ in bkp.VERIFICACOES:
            self.assertEqual(self.v(id_, self.fotografia(vazios=("backup",))).veredito, "erro", id_)

    def test_sem_campo_hostil(self):
        self.assertEqual(list(modelos.tipo_de_fato("backup")["hostis"]), [])

    def test_dado_estranho_e_erro(self):
        foto = self.fotografia(self.backup())
        object.__setattr__(foto.fatos["backup"][0], "dados", {})
        for id_ in bkp.VERIFICACOES:
            self.assertEqual(self.v(id_, foto).veredito, "erro", id_)
        object.__setattr__(foto.fatos["backup"][0], "dados",
                           {"estado": "ok", "ferramenta": "restic", "idade_h": "5"})
        self.assertEqual(self.v("BKP-02", foto).veredito, "erro")


class TestBkp01(Ajuda):
    def test_passou(self):
        r = self.v("BKP-01", self.fotografia(self.backup()))
        self.assertEqual((r.veredito, r.encontrado), ("passou", "restic ok, repositório remoto"))

    def test_falhou(self):
        casos = [{"estado": "ausente", "ferramenta": "nenhuma"}, {"estado": "desligado"},
                 {"estado": "erro"}, {"remoto": False}, {"ferramenta": "nenhuma"}]
        for c in casos:
            self.assertEqual(self.v("BKP-01", self.fotografia(self.backup(**c))).veredito, "falhou", c)

    def test_remoto_desconhecido_e_erro(self):
        self.assertEqual(self.v("BKP-01", self.fotografia(self.backup(remoto=None))).veredito, "erro")


class TestBkp02(Ajuda):
    def test_passou(self):
        r = self.v("BKP-02", self.fotografia(self.backup(idade_h=26)))
        self.assertEqual((r.veredito, r.encontrado), ("passou", "26 horas"))

    def test_falhou(self):
        self.assertEqual(self.v("BKP-02", self.fotografia(self.backup(idade_h=27))).veredito, "falhou")
        r = self.v("BKP-02", self.fotografia(self.backup(idade_h=None)))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "nenhum backup feito"))

    def test_nao_se_aplica(self):
        for c in ({"estado": "ausente", "ferramenta": "nenhuma"}, {"estado": "desligado"}):
            self.assertEqual(self.v("BKP-02", self.fotografia(self.backup(**c))).veredito, "nao_se_aplica")

    def test_consulta_com_erro(self):
        self.assertEqual(self.v("BKP-02", self.fotografia(self.backup(estado="erro"))).veredito, "erro")
