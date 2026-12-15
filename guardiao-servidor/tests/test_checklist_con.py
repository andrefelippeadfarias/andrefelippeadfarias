"""Testes do checklist CON (contas)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import con
from tests.base import Base

CATEGORIA = "CON"
TIPOS = ("usuario", "sudo_regra", "grupo_privilegiado")


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    CONFIG = {"administradores": {"usuarios": ["admin"]}}

    def v(self, id_, foto):
        r = con.VERIFICACOES[id_](foto, self.cfg, None)
        self.assertEqual(r.id, id_)
        return r

    def us(self, nome, **c):
        dados = dict(nome=nome, uid=1000, gid=1000, shell="/bin/bash", home=f"/home/{nome}", home_modo="0750",
                     shell_de_login=True, de_sistema=False, senha_estado="definida", senha_algoritmo="yescrypt")
        dados.update(c)
        return self.fato("usuario", chave_=nome, **dados)

    def root(self, **c):
        return self.us("root", **{"uid": 0, "gid": 0, "home": "/root", "home_modo": "0700", "de_sistema": True,
                                  **c})

    def servico(self, nome, uid, **c):
        return self.us(nome, **{"uid": uid, "gid": uid, "shell": "/usr/sbin/nologin", "home": None,
                                "home_modo": None, "shell_de_login": False, "de_sistema": True,
                                "senha_estado": "travada", "senha_algoritmo": None, **c})

    def grupo(self, nome, *membros):
        return self.fato("grupo_privilegiado", chave_=nome, nome=nome, membros=list(membros))


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(con.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(con.CORRECOES), ids_da_categoria())
        for id_, c in con.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
        for id_ in ("CON-01", "CON-02", "CON-03", "CON-05", "CON-06"):
            self.assertTrue(con.CORRECOES[id_]["aviso"].strip(), id_)

    def test_nao_coletado_e_erro(self):
        for id_ in con.VERIFICACOES:
            r = self.v(id_, self.fotografia())
            self.assertEqual(r.veredito, "erro", id_)
            self.assertIn("não coletado", r.detalhe)

    def test_usuario_coletado_vazio_e_erro(self):
        for id_ in ("CON-01", "CON-02", "CON-03", "CON-04", "CON-08", "CON-09"):
            self.assertEqual(self.v(id_, self.fotografia(vazios=("usuario",))).veredito, "erro", id_)

    def test_tipos_sem_campo_hostil(self):
        for tipo in TIPOS:
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [])

    def test_dado_estranho(self):
        foto = self.fotografia(self.root())
        object.__setattr__(foto.um("usuario", "root"), "dados", {})
        self.assertEqual(self.v("CON-01", foto).detalhe, "dado fora do esperado")


class TestUsuarios(Ajuda):
    def test_con_01(self):
        self.assertEqual(self.v("CON-01", self.fotografia(self.root(), self.us("admin"))).veredito, "passou")
        r = self.v("CON-01", self.fotografia(self.root(), self.us("toor", uid=0)))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "toor (1 no total)"))

    def test_con_02(self):
        self.assertEqual(self.v("CON-02", self.fotografia(self.root(), self.servico("daemon", 1))).veredito,
                         "passou")
        self.assertEqual(self.v("CON-02", self.fotografia(self.root(), self.us("x", senha_estado="vazia",
                                                                                senha_algoritmo=None))).veredito,
                         "falhou")
        self.assertEqual(self.v("CON-02", self.fotografia(self.root(senha_estado="desconhecido",
                                                                    senha_algoritmo=None))).veredito, "erro")

    def test_con_03(self):
        self.assertEqual(self.v("CON-03", self.fotografia(self.root(), self.servico("www-data", 33),
                                                          self.us("admin"))).veredito, "passou")
        r = self.v("CON-03", self.fotografia(self.root(), self.servico("www-data", 33, shell="/bin/bash",
                                                                         shell_de_login=True)))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "www-data (1 no total)"))

    def test_con_04(self):
        self.assertEqual(self.v("CON-04", self.fotografia(self.us("a"), self.us("b", senha_algoritmo="sha512")))
                         .veredito, "passou")
        r = self.v("CON-04", self.fotografia(self.us("a", senha_algoritmo="md5")))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "a (md5) (1 no total)"))
        self.assertEqual(self.v("CON-04", self.fotografia(self.servico("daemon", 1))).veredito, "nao_se_aplica")
        self.assertEqual(self.v("CON-04", self.fotografia(self.us("a", senha_estado="desconhecido",
                                                                  senha_algoritmo=None))).veredito, "erro")
        self.assertEqual(self.v("CON-04", self.fotografia(self.us("a", senha_algoritmo=None))).veredito, "erro")

    def test_con_08(self):
        self.assertEqual(self.v("CON-08", self.fotografia(self.us("a"), self.us("b", home_modo="0700"))).veredito,
                         "passou")
        r = self.v("CON-08", self.fotografia(self.us("a", home_modo="0755")))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "a (0755) (1 no total)"))
        self.assertEqual(self.v("CON-08", self.fotografia(self.root(home_modo="0777"))).veredito, "nao_se_aplica")

    def test_con_09(self):
        self.assertEqual(self.v("CON-09", self.fotografia(self.root(), self.us("a"))).veredito, "passou")
        r = self.v("CON-09", self.fotografia(self.us("a"), self.us("b")))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "1000: a/b (1 no total)"))


class TestSudoGrupos(Ajuda):
    def regra(self, n, **c):
        return self.fato("sudo_regra", chave_=f"{n:016x}", **c)

    def test_con_05(self):
        foto = lambda *r: self.fotografia(*r, vazios=("sudo_regra",))  # noqa: E731
        self.assertEqual(self.v("CON-05", foto(self.regra(1, nopasswd=False, tudo=True),
                                               self.regra(2, nopasswd=True, tudo=False))).veredito, "passou")
        self.assertEqual(self.v("CON-05", foto()).veredito, "passou")
        self.assertEqual(self.v("CON-05", foto(self.regra(1, quem="ubuntu", nopasswd=True, tudo=True))).veredito,
                         "falhou")

    def test_con_06(self):
        foto = lambda *g: self.fotografia(*g, vazios=("grupo_privilegiado",))  # noqa: E731
        self.assertEqual(self.v("CON-06", foto(self.grupo("sudo", "admin"), self.grupo("root", "root"),
                                               self.grupo("adm", "syslog"))).veredito, "passou")
        r = self.v("CON-06", foto(self.grupo("sudo", "admin", "eve"), self.grupo("docker", "deploy")))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "deploy em docker, eve em sudo (2 no total)"))

    def test_con_06_sem_admins_no_config(self):
        foto = self.fotografia(self.grupo("sudo", "admin"))
        r = con.verificar_con_06(foto, {"administradores": {"usuarios": []}}, None)
        self.assertEqual((r.veredito, r.detalhe), ("erro", con.SEM_ADMINS))
        r = con.verificar_con_06(foto, {}, None)
        self.assertEqual((r.veredito, r.detalhe), ("erro", "dado fora do esperado"))

    def test_con_07(self):
        foto = lambda *g: self.fotografia(*g, vazios=("grupo_privilegiado",))  # noqa: E731
        self.assertEqual(self.v("CON-07", foto(self.grupo("disk"), self.grupo("shadow"),
                                               self.grupo("sudo", "admin"))).veredito, "passou")
        r = self.v("CON-07", foto(self.grupo("disk", "eve")))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "disk: eve (1 no total)"))
