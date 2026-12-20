from __future__ import annotations

from guardiao import modelos
from guardiao.adaptadores import bancos
from tests.base import Base

R = "reais/"
M = "adaptadores/bancos/"


class TestAnalisadores(Base):
    def test_ping_real(self):
        self.assertIs(bancos._analisar_ping(self.amostra(R + "redis/ping-sem-senha.txt").decode()), False)
        self.assertIs(bancos._analisar_ping(self.amostra(R + "redis/ping-com-requirepass.txt").decode()), True)
        self.assertIs(bancos._analisar_ping(self.amostra(R + "redis/ping-com-senha-errada.txt").decode()), True)
        self.assertIsNone(bancos._analisar_ping(self.amostra(R + "redis/ping-nao-e-redis.txt").decode()))
        self.assertIsNone(bancos._analisar_ping("HTTP/1.1 400"))

    def test_hba(self):
        regras = bancos._analisar_hba(self.amostra(M + "psql-hba-sete-colunas-derivada.txt").decode())
        self.assertEqual(len(regras), 13)  # a de hostssl inválida e as duas com erro ficam de fora
        mundo = [r for r in regras if r["endereco"] == "0.0.0.0"][0]
        self.assertEqual((mundo["mascara"], mundo["confia"], mundo["de_rede"]), ("0.0.0.0", True, True))
        local = regras[0]
        self.assertEqual((local["tipo"], local["endereco"], local["mascara"], local["de_rede"]), ("local", None, None, False))
        por_end = {r["endereco"]: r for r in regras if r["endereco"]}
        self.assertFalse(por_end["127.0.0.1"]["de_rede"])
        self.assertFalse(por_end["::1"]["de_rede"])
        self.assertTrue(por_end["2001:db8::"]["de_rede"] and por_end["2001:db8::"]["confia"])
        self.assertTrue(por_end["samenet"]["de_rede"])
        self.assertEqual(por_end["192.0.2.99"]["usuario"], '{"usuario, com virgula"}')

    def test_hba_seis_colunas_e_lixo(self):
        self.assertEqual(bancos._analisar_hba(self.amostra(R + "postgresql/pg_hba_file_rules.txt").decode()), [])
        self.assertEqual(bancos._analisar_hba("a|b|c|d|e|f|g|h\n|||||trust|\n"), [])
        self.assertFalse(bancos._de_rede("host", "samehost", None))
        self.assertFalse(bancos._de_rede("host", None, None))

    def test_contas_reais(self):
        contas = bancos._analisar_contas(self.amostra(R + "mariadb/mysql-user-senha-vazia.txt").decode())
        por = {(c["usuario"], c["host"]): c for c in contas}
        self.assertEqual(len(contas), 8)
        self.assertTrue(por[("sem_senha", "%")]["sem_senha"] and por[("sem_senha", "%")]["qualquer_host"])
        self.assertFalse(por[("via_socket", "localhost")]["sem_senha"])
        self.assertFalse(por[("root", "localhost")]["sem_senha"])
        self.assertTrue(por[("", "localhost")]["sem_senha"])
        self.assertEqual(por[("app loja", "192.0.2.%")]["plugin"], "mysql_native_password")
        # consulta antiga, sem o booleano: nada é inventado
        self.assertEqual(bancos._analisar_contas(self.amostra(R + "mariadb/mysql-user.txt").decode()), [])
        self.assertEqual(bancos._analisar_contas("u\th\tNULL\tNULL\n")[0]["plugin"], None)


class TestColeta(Base):
    def coletar(self, **kw):
        c = bancos.coletar(self.amb.leitor, self.cfg, self.agora, **kw)
        self.assertEqual(c.descartados, {})
        return c

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def programar_bom(self):
        self.sim.programar("redis_ping", self.amostra(R + "redis/ping-sem-senha.txt").decode())
        self.sim.programar("psql_hba", self.amostra(M + "psql-hba-sete-colunas-derivada.txt").decode())
        self.sim.programar("mysql_usuarios", self.amostra(R + "mariadb/mysql-user-senha-vazia.txt").decode())

    def test_tudo(self):
        self.programar_bom()
        c = self.coletar()
        self.assertEqual(c.erros, {})
        self.assertEqual(self.por(c, "redis")["127.0.0.1/6379"]["exige_senha"], False)
        self.assertEqual(len(self.por(c, "pg_hba_regra")), 13)
        contas = self.por(c, "mysql_conta")
        self.assertTrue(contas[modelos.chave_de("sem_senha", "%")]["sem_senha"])
        self.assertEqual(self.por(c, "bancos")["bancos"], {"estado": "ok", "redis": "ok", "postgres": "ok", "mysql": "ok"})
        self.assertEqual(self.sim.comandos("psql_hba")[0].args["usuario"], "postgres")

    def test_redis_com_senha(self):
        self.sim.programar("redis_ping", self.amostra(R + "redis/ping-com-requirepass.txt").decode())
        c = self.coletar()
        self.assertTrue(self.por(c, "redis")["127.0.0.1/6379"]["exige_senha"])

    def test_tudo_ausente(self):
        c = self.coletar()
        self.assertEqual(self.por(c, "bancos")["bancos"],
                         {"estado": "ausente", "redis": "ausente", "postgres": "ausente", "mysql": "ausente"})
        self.assertEqual(set(c.coletados), set(bancos.TIPOS))

    def test_parados(self):
        self.sim.programar("redis_ping", "", codigo=1, erro=self.amostra(R + "redis/ping-porta-padrao-fechada.txt.stderr").decode())
        self.sim.programar("psql_hba", "", codigo=2, erro=self.amostra(R + "postgresql/psql-servidor-parado.txt.stderr").decode())
        self.sim.programar("mysql_usuarios", "", codigo=1, erro=self.amostra(R + "mariadb/mysql-servidor-parado.txt.stderr").decode())
        c = self.coletar()
        self.assertEqual(c.erros, {})
        self.assertEqual(self.por(c, "bancos")["bancos"],
                         {"estado": "desligado", "redis": "ausente", "postgres": "desligado", "mysql": "desligado"})

    def test_codigos_de_erro(self):
        self.sim.programar("redis_ping", "", codigo=1, erro=self.amostra(R + "redis/ping-nao-e-redis.txt.stderr").decode())
        self.sim.programar("psql_hba", "", codigo=2, erro=self.amostra(R + "postgresql/psql-como-root.txt.stderr").decode())
        self.sim.programar("mysql_usuarios", "", codigo=1, erro=self.amostra(R + "mariadb/mysql-sem-permissao.txt.stderr").decode())
        c = self.coletar()
        self.assertEqual(c.erros, {"pg_hba_regra": "código de saída 2", "mysql_conta": "código de saída 1"})
        self.assertEqual(self.por(c, "bancos")["bancos"]["estado"], "erro")
        self.assertEqual(self.por(c, "bancos")["bancos"]["redis"], "erro")

    def test_vazio_e_malformado(self):
        self.sim.programar("redis_ping", "")
        self.sim.programar("psql_hba", "lixo sem colunas\n")
        self.sim.programar("mysql_usuarios", "", esgotou=True, codigo=-1)
        c = self.coletar()
        self.assertEqual(self.por(c, "bancos")["bancos"]["redis"], "erro")
        self.assertEqual(self.por(c, "pg_hba_regra"), {})
        self.assertEqual(c.erros, {"mysql_conta": "tempo esgotado"})

    def test_pedido_parcial(self):
        self.programar_bom()
        c = self.coletar(tipos=("mysql_conta",))
        self.assertEqual(self.sim.comandos("redis_ping") + self.sim.comandos("psql_hba"), [])
        self.assertEqual({f.tipo for f in c.fatos}, {"mysql_conta"})
        self.assertEqual(self.coletar(tipos=("docker",)).fatos, [])
        self.assertEqual(len(self.sim.comandos()), 1)


class TestDuasPortas(Base):
    CONFIG = {"bancos": {"redis_portas": [6379, 6380], "postgres": False, "mysql": False}}

    def coletar(self, **kw):
        return bancos.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def test_uma_com_senha_outra_sem(self):
        self.sim.programar("redis_ping", self.amostra(R + "redis/ping-com-requirepass.txt").decode(), args={"porta": 6379})
        self.sim.programar("redis_ping", self.amostra(R + "redis/ping-sem-senha.txt").decode(), args={"porta": 6380})
        c = self.coletar()
        self.assertEqual(self.por(c, "redis"), {
            "127.0.0.1/6379": {"endereco": "127.0.0.1", "porta": 6379, "responde": True, "exige_senha": True},
            "127.0.0.1/6380": {"endereco": "127.0.0.1", "porta": 6380, "responde": True, "exige_senha": False}})
        self.assertEqual([x.args["porta"] for x in self.sim.comandos("redis_ping")], ["6379", "6380"])
        self.assertEqual(self.por(c, "bancos")["bancos"]["redis"], "ok")
        self.assertEqual(c.erros, {})

    def test_precedencia_entre_portas(self):
        fechada = self.amostra(R + "redis/ping-porta-padrao-fechada.txt.stderr").decode()
        self.sim.programar("redis_ping", "", codigo=1, erro=fechada, args={"porta": 6379})
        self.sim.programar("redis_ping", "lixo", args={"porta": 6380})
        c = self.coletar()
        self.assertEqual(self.por(c, "redis"), {})
        self.assertEqual(self.por(c, "bancos")["bancos"]["redis"], "erro")
        self.sim.programar("redis_ping", "", codigo=1, erro=fechada, args={"porta": 6380})
        self.assertEqual(self.por(self.coletar(), "bancos")["bancos"]["redis"], "ausente")
        self.sim.programar("redis_ping", self.amostra(R + "redis/ping-sem-senha.txt").decode(), args={"porta": 6380})
        c = self.coletar()
        self.assertEqual(list(self.por(c, "redis")), ["127.0.0.1/6380"])
        self.assertEqual(self.por(c, "bancos")["bancos"], {"estado": "ok", "redis": "ok", "postgres": "desligado",
                                                         "mysql": "desligado"})

    def test_leitura_recusada(self):
        from unittest import mock
        from guardiao.sistema import ErroSistema
        with mock.patch.object(self.amb.leitor, "rodar", side_effect=ErroSistema("x")):
            c = self.coletar()
        self.assertEqual(c.erros, {"redis": "leitura recusada"})
        self.assertEqual(self.por(c, "bancos")["bancos"]["redis"], "erro")


class TestDesligados(Base):
    CONFIG = {"bancos": {"redis_portas": [], "postgres": False, "mysql": False}}

    def test_config_desliga_cada_um(self):
        c = bancos.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(c.fatos[0].dados, {"estado": "desligado", "redis": "desligado", "postgres": "desligado",
                                            "mysql": "desligado"})
        self.assertEqual(self.sim.comandos(), [])


class TestAdaptadorDesligado(Base):
    CONFIG = {"adaptadores": {"bancos": False}}

    def test_desligado(self):
        c = bancos.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(c.fatos[0].dados["estado"], "desligado")
        self.assertEqual(self.sim.comandos(), [])


class TestZonaIPv6(Base):
    def test_zona_vale_para_a_rede(self):
        self.assertTrue(bancos._de_rede("host", "::1%$(id)", None))
        self.assertTrue(bancos._de_rede("host", "::1", "ffff:ffff::%x;y"))
        self.assertFalse(bancos._de_rede("host", "::1", None))
