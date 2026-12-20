from __future__ import annotations

import json

from guardiao.adaptadores import reputacao
from tests.base import Base

M = "adaptadores/reputacao/"
ADMINS = ["203.0.113.7", "198.51.100.0/24", "2001:db8:1234::/48"]
BOA_V4 = [f"{n}.0.0.0/16" for n in range(31, 43)]
BOA_V6 = [f"2a0{n % 10}:{n:x}00::/32" for n in range(10, 22)]
VENENO_V4 = ("104.16.0.0/13", "173.245.48.0/20", "149.154.160.0/20", "10.0.0.0/8", "169.254.169.254/32", "0.0.0.0/0")
VENENO_V6 = ("64:ff9b::/96", "2002::/16", "2606:4700::/32", "::/0")


def ndjson(redes) -> str:
    return "".join(json.dumps({"cidr": r}) + "\n" for r in redes)


def limpa(texto: str) -> str:
    """Tira da amostra as linhas envenenadas que hoje recusam a lista inteira (testadas à parte)."""
    fora = ('"0.0.0.0/0"', '"10.0.0.0/16"', '"::/0"', '"fc00::/8"', '"2a00::/12"')
    return "\n".join(l for l in texto.splitlines() if not any(f in l for f in fora)) + "\n"


class TestAnalisador(Base):
    def test_v4_filtra_envenenadas(self):
        prot = reputacao._protegidas(ADMINS + ["lixo"])
        redes = reputacao._analisar_lista(limpa(self.amostra(M + "drop_v4.json").decode()), 4, prot)
        self.assertEqual(len(redes), 12)
        self.assertEqual(redes[0], "31.0.0.0/16")
        for pulada in ("5.0.0.0/7", "198.51.100.0/24", "203.0.113.0/24"):
            self.assertNotIn(pulada, redes)

    def test_amostra_com_rede_privada_e_recusada_inteira(self):
        # Regra nova (REDE-01): rede privada ou rota padrão na lista é sinal de adulteração.
        for nome, versao in (("drop_v4.json", 4), ("drop_v6.json", 6)):
            with self.subTest(nome), self.assertRaisesRegex(ValueError, "infraestrutura"):
                reputacao._analisar_lista(self.amostra(M + nome).decode(), versao, reputacao._protegidas(ADMINS))

    def test_v6(self):
        prot = reputacao._protegidas(ADMINS)
        redes = reputacao._analisar_lista(limpa(self.amostra(M + "drop_v6.json").decode()), 6, prot)
        self.assertEqual(len(redes), 12)
        self.assertTrue(all(":" in r for r in redes))

    def test_lista_com_cdn_telegram_nat64_e_recusada(self):
        for versao, boa, venenos in ((4, BOA_V4, VENENO_V4), (6, BOA_V6, VENENO_V6)):
            self.assertEqual(len(reputacao._analisar_lista(ndjson(boa), versao)), 12)
            for veneno in venenos:
                with self.subTest(veneno), self.assertRaisesRegex(ValueError, "infraestrutura"):
                    reputacao._analisar_lista(ndjson(boa + [veneno]), versao)

    def test_cdn_do_config_recusa(self):
        infra = reputacao._infra({"web": {"cdn_redes": ["151.101.0.0/16", "lixo"]}})
        texto = ndjson(BOA_V4 + ["151.101.64.0/18"])
        with self.assertRaisesRegex(ValueError, "infraestrutura"):
            reputacao._analisar_lista(texto, 4, (), infra)
        self.assertEqual(len(reputacao._analisar_lista("\n  \n" + texto, 4, (), reputacao._infra({}))), 13)

    def test_larga_demais_e_pulada(self):
        self.assertEqual(reputacao._analisar_lista(ndjson(BOA_V4 + ["44.0.0.0/9", "45.0.0.0/10"]), 4),
                         sorted(BOA_V4 + ["45.0.0.0/10"], key=lambda r: int(r.split(".")[0])))
        redes = reputacao._analisar_lista(ndjson(BOA_V6 + ["2c00::/20", "2c10::/24"]), 6)
        self.assertNotIn("2c00::/20", redes)
        self.assertIn("2c10::/24", redes)

    def test_admin_e_essencial_sao_pulados(self):
        cfg = {"administradores": {"ips": ["44.1.2.3"]},
               "essenciais": {"gateway": ["45.0.0.1"], "dns": ["46.0.0.53", "lixo"], "extras": ["47.0.0.0/24"]}}
        texto = ndjson(BOA_V4 + ["44.1.0.0/16", "45.0.0.0/16", "46.0.0.0/16", "47.0.0.0/16", "48.0.0.0/16"])
        redes = reputacao._analisar_lista(texto, 4, reputacao._protegidas_do_config(cfg))
        self.assertEqual(redes[-1], "48.0.0.0/16")
        self.assertEqual(len(redes), 13)

    def test_admin_dentro_de_rede_listada(self):
        texto = '{"cidr": "203.0.0.0/16"}\n{"cidr": "203.1.0.0/16"}\n'
        self.assertEqual(reputacao._analisar_lista(texto, 4, reputacao._protegidas(ADMINS)), ["203.1.0.0/16"])
        self.assertEqual(reputacao._analisar_lista("", 4), [])


class TestColeta(Base):
    CONFIG = {"adaptadores": {"reputacao": True}, "administradores": {"ips": ADMINS},
              "reputacao": {"idade_max_h": 24}}

    def responder(self):
        self.transporte.responder("spamhaus_v4", limpa(self.amostra(M + "drop_v4.json").decode()).encode())
        self.transporte.responder("spamhaus_v6", limpa(self.amostra(M + "drop_v6.json").decode()))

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
            self.transporte.responder("spamhaus_v6", limpa(self.amostra(M + "drop_v6.json").decode()))
            mem = {"v4": ["31.0.0.0/16"], "v6": [], "baixado_em": "2026-12-01T00:00:00Z"}
            d = self.fato_rep(self.coletar(mem))
            self.assertEqual((d["estado"], d["redes_v4"], d["redes_v6"]), ("erro", 1, 0))
            self.assertEqual(mem["v4"], ["31.0.0.0/16"])
            self.assertIn("pequena", mem["motivo"])

    def test_lista_envenenada_mantem_a_antiga(self):
        self.responder()
        mem = {}
        self.coletar(mem)
        antiga = (list(mem["v4"]), list(mem["v6"]))
        for rota, texto in (("spamhaus_v4", ndjson(BOA_V4 + ["104.16.0.0/13"])),
                            ("spamhaus_v6", ndjson(BOA_V6 + ["2606:4700::/32"]))):
            with self.subTest(rota):
                self.avancar(30 * 3600)
                self.responder()
                self.transporte.responder(rota, texto)
                d = self.fato_rep(self.coletar(mem))
                self.assertEqual((d["estado"], d["redes_v4"], d["redes_v6"]), ("erro", 12, 12))
                self.assertEqual((mem["v4"], mem["v6"]), antiga)
                self.assertEqual(mem["motivo"], f"{rota}: lista toca rede de infraestrutura")

    def test_cdn_redes_do_config_na_coleta(self):
        texto = ndjson(BOA_V4 + ["151.101.0.0/16"])
        for cdn, estado, n in ((["151.101.0.0/16"], "erro", None), ([], "ok", 13)):
            with self.subTest(cdn):
                self.responder()
                self.transporte.responder("spamhaus_v4", texto)
                cfg = dict(self.cfg, web={"cdn_redes": cdn})
                c = reputacao.coletar(self.amb.leitor, cfg, self.agora, memoria={}, rede=self.amb.rede)
                self.assertEqual((c.fatos[0].dados["estado"], c.fatos[0].dados["redes_v4"]), (estado, n))

    def test_lista_grande_demais(self):
        self.transporte.responder("spamhaus_v4", ndjson(f"{44 + i // 65536}.{i // 256 % 256}.{i % 256}.0/24" for i in range(100001)))
        mem = {}
        self.assertEqual(self.fato_rep(self.coletar(mem))["estado"], "erro")
        self.assertEqual(mem["motivo"], "spamhaus_v4: lista grande demais")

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


class TestRedeDaLinhaComZona(Base):
    def test_zona_recusada(self):
        """HOS-01: linha crua com zona IPv6 não vira rede, nem pela volta crua."""
        for ruim in ("2001:db8::%;flush ruleset $(id)/64", "::%x/0", "fe80::1%eth0"):
            self.assertIsNone(reputacao._rede_da_linha(ruim), ruim)
        self.assertEqual(str(reputacao._rede_da_linha("::/0")), "::/0")
