"""Testes do checklist POR (portas e bancos)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import por
from tests.base import Base

CATEGORIA = "POR"
TIPOS = ("escuta", "redis", "bancos", "pg_hba_regra", "mysql_conta")


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    def v(self, id_, foto):
        r = por.VERIFICACOES[id_](foto, self.cfg, None)
        self.assertEqual(r.id, id_)
        return r

    def esc(self, porta, alcance="todas", endereco="0.0.0.0", exe=None, proto="tcp"):
        return self.fato("escuta", chave_=f"{proto}/{endereco}/{porta}", proto=proto, endereco=endereco,
                         porta=porta, alcance=alcance, exe=exe)

    def escutas(self, *fatos):
        return self.fotografia(*fatos, vazios=("escuta",))


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(por.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(por.CORRECOES), ids_da_categoria())
        for id_, c in por.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)

    def test_nao_coletado_e_erro(self):
        for id_ in por.VERIFICACOES:
            self.assertEqual(self.v(id_, self.fotografia()).veredito, "erro", id_)
            self.assertIn("não coletado", self.v(id_, self.fotografia()).detalhe)

    def test_tipos_sem_campo_hostil(self):
        for tipo in TIPOS:
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [])


class TestPortas(Ajuda):
    def test_por_01(self):
        self.assertEqual(self.v("POR-01", self.escutas(self.esc(3306, "loopback", "127.0.0.1"))).veredito, "passou")
        self.assertEqual(self.v("POR-01", self.escutas(self.esc(5432, "privada", "10.0.0.5"))).veredito, "passou")
        self.assertEqual(self.v("POR-01", self.escutas()).veredito, "passou")
        r = self.v("POR-01", self.escutas(self.esc(3306)))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "tcp/0.0.0.0/3306 (1 no total)"))
        r = self.v("POR-01", self.escutas(self.esc(15432, exe="/usr/lib/postgresql/16/bin/postgres")))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("(postgres)", r.encontrado)

    def test_por_02(self):
        self.assertEqual(self.v("POR-02", self.escutas(self.esc(6379, "loopback", "127.0.0.1"))).veredito, "passou")
        self.assertEqual(self.v("POR-02", self.escutas(self.esc(6379, "publica", "203.0.113.5"))).veredito, "falhou")
        self.assertEqual(self.v("POR-02", self.escutas(self.esc(7000, exe="/usr/bin/memcached"))).veredito,
                         "falhou")

    def test_por_03(self):
        self.assertEqual(self.v("POR-03", self.escutas(self.esc(443))).veredito, "passou")
        self.assertEqual(self.v("POR-03", self.escutas(self.esc(23))).veredito, "falhou")
        self.assertEqual(self.v("POR-03", self.escutas(self.esc(161, proto="udp"))).veredito, "falhou")


class TestBancos(Ajuda):
    def bancos(self, **c):
        return self.fato("bancos", **{"estado": "ok", "redis": "ok", "postgres": "ok", "mysql": "ok", **c})

    def redis(self, n, responde=True, exige=True):
        return self.fato("redis", chave_=f"127.0.0.1/{6379 + n}", endereco="127.0.0.1", porta=6379 + n,
                         responde=responde, exige_senha=exige)

    def test_por_04(self):
        self.assertEqual(self.v("POR-04", self.fotografia(self.bancos(), self.redis(0))).veredito, "passou")
        self.assertEqual(self.v("POR-04", self.fotografia(self.redis(0), self.redis(1, responde=False,
                                                                                    exige=None))).veredito, "passou")
        r = self.v("POR-04", self.fotografia(self.redis(0, exige=False)))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "127.0.0.1/6379 (1 no total)"))
        self.assertEqual(self.v("POR-04", self.fotografia(self.redis(0, exige=None))).veredito, "erro")
        self.assertEqual(self.v("POR-04", self.fotografia(self.bancos(redis="ausente"))).veredito, "nao_se_aplica")
        self.assertEqual(self.v("POR-04", self.fotografia(vazios=("redis",))).veredito, "nao_se_aplica")
        self.assertEqual(self.v("POR-04", self.fotografia(self.bancos(redis="erro"), self.redis(0))).veredito, "erro")
        self.assertEqual(self.v("POR-04", self.fotografia(self.redis(0), vazios=("bancos",))).veredito, "passou")

    def test_por_05(self):
        def regra(n, **c):
            return self.fato("pg_hba_regra", chave_=f"{n:016x}", **c)
        self.assertEqual(self.v("POR-05", self.fotografia(regra(1, confia=True, de_rede=False),
                                                          regra(2, confia=False, de_rede=True))).veredito, "passou")
        self.assertEqual(self.v("POR-05", self.fotografia(regra(1, confia=True,
                                                                de_rede=True))).veredito, "falhou")
        self.assertEqual(self.v("POR-05", self.fotografia(self.bancos(postgres="desligado"))).veredito,
                         "nao_se_aplica")

    def test_por_06(self):
        def conta(n, **c):
            return self.fato("mysql_conta", chave_=f"{n:016x}", **c)
        self.assertEqual(self.v("POR-06", self.fotografia(conta(1, sem_senha=False))).veredito, "passou")
        r = self.v("POR-06", self.fotografia(conta(1, usuario="app", host="%", sem_senha=True),
                                             conta(2, usuario="", host="localhost", sem_senha=True)))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("app@%", r.encontrado)
        self.assertIn("conta anônima", r.encontrado)
        self.assertEqual(self.v("POR-06", self.fotografia(self.bancos(mysql="ausente"))).veredito, "nao_se_aplica")
        self.assertEqual(self.v("POR-06", self.fotografia(vazios=("bancos",))).veredito, "erro")
