from __future__ import annotations

from guardiao.adaptadores import reputacao
from tests.base import Base

M = "adaptadores/reputacao/"
ADMINS = ["203.0.113.7", "198.51.100.0/24", "2001:db8:1234::/48"]


class TestAnalisador(Base):
    def test_v4_filtra_envenenadas(self):
        prot = reputacao._protegidas(ADMINS + ["lixo"])
        redes = reputacao._analisar_lista(self.amostra(M + "drop_v4.json").decode(), 4, prot)
        self.assertEqual(len(redes), 12)
        self.assertEqual(redes[0], "31.0.0.0/16")
        for proibida in ("10.0.0.0/16", "5.0.0.0/7", "198.51.100.0/24", "203.0.113.0/24", "0.0.0.0/0"):
            self.assertNotIn(proibida, redes)

    def test_v6(self):
        prot = reputacao._protegidas(ADMINS)
        redes = reputacao._analisar_lista(self.amostra(M + "drop_v6.json").decode(), 6, prot)
        self.assertEqual(len(redes), 12)
        self.assertTrue(all(":" in r for r in redes))

    def test_admin_dentro_de_rede_listada(self):
        texto = '{"cidr": "203.0.0.0/16"}\n{"cidr": "203.1.0.0/16"}\n'
        self.assertEqual(reputacao._analisar_lista(texto, 4, reputacao._protegidas(ADMINS)), ["203.1.0.0/16"])
        self.assertEqual(reputacao._analisar_lista("", 4), [])


class TestColeta(Base):
    CONFIG = {"adaptadores": {"reputacao": True}, "administradores": {"ips": ADMINS},
              "reputacao": {"idade_max_h": 24}}

    def responder(self):
        self.transporte.responder("spamhaus_v4", self.amostra(M + "drop_v4.json"))
        self.transporte.responder("spamhaus_v6", self.amostra(M + "drop_v6.json").decode())

    def coletar(self, memoria):
        c = reputacao.coletar(self.amb.leitor, self.cfg, self.agora, memoria=memoria, rede=self.amb.rede)
        self.assertEqual(c.descartados, {})
        return c

    def fato_rep(self, c):
        return c.fatos[0].dados

    def test_baixa_e_guarda(self):
        self.responder()
        mem = {}
        c = self.coletar(mem)
        d = self.fato_rep(c)
        self.assertEqual((d["estado"], d["redes_v4"], d["redes_v6"], d["idade_h"]), ("ok", 12, 12, 0))
        self.assertEqual(mem["v4"], sorted(mem["v4"], key=lambda r: tuple(map(int, r.split("/")[0].split(".")))))
        self.assertEqual(mem["baixado_em"], d["atualizada_em"])
        self.assertEqual(c.coletados, ("reputacao",))
        # dentro do prazo não baixa de novo
        self.avancar(5 * 3600)
        d = self.fato_rep(self.coletar(mem))
        self.assertEqual((d["estado"], d["idade_h"]), ("ok", 5))
        self.assertEqual(len(self.transporte.pedidos("spamhaus_v4")), 1)
        # vencido: baixa de novo
        self.avancar(20 * 3600)
        self.coletar(mem)
        self.assertEqual(len(self.transporte.pedidos("spamhaus_v4")), 2)

    def test_falha_de_rede_mantem_lista_antiga(self):
        self.responder()
        mem = {}
        self.coletar(mem)
        antiga = list(mem["v4"])
        self.avancar(30 * 3600)
        self.transporte.falhar("spamhaus_v4", "tempo")
        d = self.fato_rep(self.coletar(mem))
        self.assertEqual((d["estado"], d["redes_v4"], d["idade_h"]), ("erro", 12, 30))
        self.assertEqual(mem["v4"], antiga)
        self.assertEqual(mem["motivo"], "falha de rede: tempo")
        # não insiste a cada ciclo
        self.avancar(60)
        self.assertEqual(self.fato_rep(self.coletar(mem))["estado"], "erro")
        self.assertEqual(len(self.transporte.pedidos("spamhaus_v4")), 2)

    def test_resposta_vazia_ou_pequena_mantem(self):
        for corpo in (b"", b'{"cidr": "31.0.0.0/16"}\n', b"\xff\xfe lixo"):
            self.transporte.responder("spamhaus_v4", corpo)
            self.transporte.responder("spamhaus_v6", self.amostra(M + "drop_v6.json"))
            mem = {"v4": ["31.0.0.0/16"], "v6": [], "baixado_em": "2026-12-01T00:00:00Z"}
            d = self.fato_rep(self.coletar(mem))
            self.assertEqual((d["estado"], d["redes_v4"], d["redes_v6"]), ("erro", 1, 0))
            self.assertEqual(mem["v4"], ["31.0.0.0/16"])
            self.assertIn("pequena", mem["motivo"])

    def test_http_erro_sem_lista(self):
        self.transporte.responder("spamhaus_v4", b"", status=503)
        d = self.fato_rep(self.coletar({}))
        self.assertEqual((d["estado"], d["redes_v4"], d["atualizada_em"]), ("erro", None, None))

    def test_sem_rede(self):
        c = reputacao.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(c.erros, {"reputacao": "rede indisponível"})

    def test_memoria_estragada(self):
        self.responder()
        mem = {"baixado_em": 5, "tentado_em": "lixo", "v4": "x"}
        d = self.fato_rep(self.coletar(mem))
        self.assertEqual((d["estado"], d["redes_v4"]), ("ok", 12))

    def test_pedido_parcial(self):
        self.responder()
        c = reputacao.coletar(self.amb.leitor, self.cfg, self.agora, tipos=("crowdsec",), rede=self.amb.rede)
        self.assertEqual(c.fatos, [])
        self.assertEqual(self.transporte.pedidos("spamhaus_v4"), [])

    def test_config_ruim(self):
        cfg = dict(self.cfg, reputacao={"idade_max_h": "x"})
        c = reputacao.coletar(self.amb.leitor, cfg, self.agora, memoria={}, rede=self.amb.rede)
        self.assertEqual(c.erros, {"reputacao": "lista de reputação ilegível"})


class TestDesligado(Base):
    CONFIG = {"adaptadores": {"reputacao": False}}

    def test_desligado(self):
        c = reputacao.coletar(self.amb.leitor, self.cfg, self.agora, rede=self.amb.rede)
        self.assertEqual(c.fatos[0].dados["estado"], "desligado")
        self.assertEqual(self.transporte.pedidos("spamhaus_v4"), [])
