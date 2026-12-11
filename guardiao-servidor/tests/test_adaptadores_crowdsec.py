from __future__ import annotations

import json

from guardiao.adaptadores import crowdsec
from tests.base import Base

R = "reais/crowdsec/"
M = "adaptadores/crowdsec/"


class TestAnalisadores(Base):
    def test_duracao(self):
        self.assertEqual(crowdsec._segundos("1h59m59.579842079s"), 7199)
        self.assertEqual(crowdsec._segundos("29m59.5s"), 1799)
        self.assertEqual(crowdsec._segundos("4h"), 14400)
        self.assertEqual(crowdsec._segundos("1500ms"), 1)
        self.assertEqual(crowdsec._segundos("-3s"), 0)
        for ruim in ("", "1x", "h", None, 5, "1h 2m"):
            self.assertIsNone(crowdsec._segundos(ruim))

    def test_decisoes_reais(self):
        ds = crowdsec._analisar_decisoes(self.amostra(R + "decisions-list.json").decode())
        por_id = {d["id"]: d for d in ds}
        self.assertEqual(sorted(por_id), [1, 2, 3, 4])
        self.assertEqual(por_id[2]["escopo"], "rede")
        self.assertEqual(por_id[2]["valor"], "198.51.100.0/24")
        self.assertEqual(por_id[3]["valor"], "2001:db8::66")
        self.assertEqual(por_id[3]["tipo"], "captcha")
        self.assertEqual(por_id[4]["restante_s"], 7199)
        self.assertEqual(por_id[1]["origem"], "cscli")

    def test_vazio_e_null(self):
        self.assertEqual(crowdsec._analisar_decisoes(self.amostra(R + "decisions-list-vazio.json").decode()), [])
        self.assertEqual(crowdsec._analisar_decisoes(""), [])
        for ruim in ('{"a": 1}', "[1]", '[{"decisions": [3]}]', "[{"):
            with self.assertRaises(ValueError):
                crowdsec._analisar_decisoes(ruim)

    def test_forma_plana(self):
        ds = crowdsec._analisar_decisoes(self.amostra(M + "decisions-plana.json").decode())
        self.assertEqual([d["id"] for d in ds], [10, 11, 12, 13])
        self.assertEqual(ds[0]["valor"], "203.0.113.5")
        self.assertEqual(ds[1]["restante_s"], 0)
        self.assertEqual((ds[2]["escopo"], ds[2]["valor"]), ("outro", "XX"))
        self.assertIsNone(ds[3]["valor"])

    def test_bloqueadores(self):
        nomes, ativo = crowdsec._analisar_bloqueadores(self.amostra(R + "bouncers-list.json").decode(), self.agora)
        self.assertEqual((nomes, ativo), (["bloqueador-de-teste"], False))
        nomes, ativo = crowdsec._analisar_bloqueadores(self.amostra(M + "bouncers-ativo.json").decode(), self.agora)
        self.assertEqual((nomes, ativo), (["cs-firewall-bouncer", "velho"], True))
        self.assertEqual(crowdsec._analisar_bloqueadores("[]", self.agora), ([], False))
        with self.assertRaises(ValueError):
            crowdsec._analisar_bloqueadores('["x"]', self.agora)


class TestColeta(Base):
    def programar_real(self):
        self.sim.programar("cscli_decisoes", self.amostra(R + "decisions-list.json").decode())
        self.sim.programar("cscli_alertas", self.amostra(R + "alerts-list.json").decode())
        self.sim.programar("cscli_bloqueadores", self.amostra(M + "bouncers-ativo.json").decode())

    def estado(self, c):
        return [f.dados for f in c.fatos if f.tipo == "crowdsec"][0]

    def test_saida_real(self):
        self.programar_real()
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        self.assertEqual(c.coletados, crowdsec.TIPOS)
        d = self.estado(c)
        self.assertEqual((d["estado"], d["decisoes"], d["alertas_1h"]), ("ok", 4, 4))
        self.assertEqual((d["bloqueadores"], d["bloqueador_ativo"]), (["cs-firewall-bouncer", "velho"], True))
        chaves = sorted(f.chave for f in c.fatos if f.tipo == "crowdsec_decisao")
        self.assertEqual(chaves, ["1", "2", "3", "4"])
        self.assertNotIn("segredo-que-nao-pode-vazar", repr(c.fatos))

    def test_forma_plana_descarta_ip_invalido(self):
        self.sim.programar("cscli_decisoes", self.amostra(M + "decisions-plana.json").decode())
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora, tipos=("crowdsec_decisao",))
        self.assertEqual(c.descartados, {"crowdsec_decisao": 1})
        self.assertEqual(len(c.fatos), 3)
        self.assertEqual(self.sim.comandos("cscli_alertas"), [])

    def test_vazio_real(self):
        self.sim.programar("cscli_decisoes", self.amostra(R + "decisions-list-vazio.json").decode())
        self.sim.programar("cscli_alertas", self.amostra(R + "alerts-list-vazio.json").decode())
        self.sim.programar("cscli_bloqueadores", self.amostra(R + "bouncers-list-vazio.json").decode())
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        d = self.estado(c)
        self.assertEqual((d["decisoes"], d["alertas_1h"], d["bloqueadores"], d["bloqueador_ativo"]), (0, 0, [], False))
        self.assertEqual((c.erros, c.descartados), ({}, {}))

    def test_saida_vazia(self):
        self.sim.programar("cscli_decisoes", "")
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["decisoes"], 0)
        self.assertIsNone(self.estado(c)["alertas_1h"])  # alertas sem resposta: ausente

    def test_ausente(self):
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["estado"], "ausente")
        self.assertEqual(c.coletados, crowdsec.TIPOS)
        self.assertEqual(len(c.fatos), 1)

    def test_api_parada_real(self):
        self.sim.programar("cscli_decisoes", self.amostra(R + "decisions-list-api-parada.json").decode(), codigo=1,
                           erro=self.amostra(R + "decisions-list-api-parada.json.stderr").decode())
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["estado"], "desligado")
        self.assertEqual(c.erros, {"crowdsec_decisao": "CrowdSec parado"})
        self.assertEqual(self.sim.comandos("cscli_alertas"), [])

    def test_codigo_de_erro(self):
        self.sim.programar("cscli_decisoes", "lixo do invasor", codigo=2, erro="lixo do invasor")
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["estado"], "erro")
        self.assertIsNone(self.estado(c)["decisoes"])
        self.assertNotIn("invasor", repr(c.erros))

    def test_malformada_e_truncada(self):
        self.sim.programar("cscli_decisoes", '[{"decisions": [')
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["estado"], "erro")
        self.assertIn("crowdsec_decisao", c.erros)

    def test_excesso(self):
        self.programar_real()
        with self._limite(1):
            c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(c.erros, {"crowdsec_decisao": "decisões demais"})

    def _limite(self, n):
        from unittest import mock
        return mock.patch.object(crowdsec, "MAX_DECISOES", n)

    def test_alertas_e_bloqueadores_ruins_nao_derrubam(self):
        self.sim.programar("cscli_decisoes", "null")
        self.sim.programar("cscli_alertas", "{quebrado")
        self.sim.programar("cscli_bloqueadores", "[1]")
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        d = self.estado(c)
        self.assertEqual((d["estado"], d["alertas_1h"], d["bloqueador_ativo"]), ("ok", None, None))

    def test_pedido_parcial(self):
        self.programar_real()
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora, tipos=("maquina",))
        self.assertEqual(c.fatos, [])
        self.assertEqual(self.sim.comandos("cscli_decisoes"), [])

    def test_leitor_falha(self):
        from unittest import mock
        with mock.patch.object(self.amb.leitor, "rodar", side_effect=OSError("x")):
            c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(set(c.erros), set(crowdsec.TIPOS))


class TestPermitidos(Base):
    def programar(self, saida="", **kw):
        self.sim.programar("cscli_decisoes", "null")
        self.sim.programar("cscli_permitidos", saida, **kw)

    def permitidos(self):
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        d = [f.dados for f in c.fatos if f.tipo == "crowdsec"][0]
        self.assertEqual(d["estado"], "ok")
        return d["permitidos"]

    def test_analisador_amostra(self):
        texto = self.amostra(M + "allowlists-list-nao-verificada.json").decode()
        self.assertEqual(crowdsec._analisar_permitidos(texto), ["203.0.113.7", "198.51.100.0/24", "2001:db8::1"])

    def test_analisador_formas(self):
        a = crowdsec._analisar_permitidos
        self.assertEqual(a(""), [])
        self.assertEqual(a("null"), [])
        self.assertEqual(a('{"allowlists": null}'), [])
        self.assertEqual(a('{"allowlists": [{"items": ["10.0.0.1", "10.0.0.0/8", "10.1.2.3/8", 5, [1]]}]}'),
                         ["10.0.0.1", "10.0.0.0/8"])
        self.assertEqual(a('[{"name": "vazia", "items": null}]'), [])
        for ruim in ('"x"', '[1]', '{"allowlists": 3}', "{quebrado"):
            with self.assertRaises(ValueError):
                a(ruim)

    def test_limite(self):
        itens = [{"value": f"10.0.{i // 256}.{i % 256}"} for i in range(600)]
        self.assertEqual(len(crowdsec._analisar_permitidos(json.dumps([{"items": itens}]))), crowdsec.MAX_PERMITIDOS)

    def test_coleta(self):
        self.programar(self.amostra(M + "allowlists-list-nao-verificada.json").decode())
        self.assertEqual(self.permitidos(), ["203.0.113.7", "198.51.100.0/24", "2001:db8::1"])

    def test_versao_antiga_e_falhas(self):
        for kw in ({"codigo": 1, "erro": "unknown command"}, {"ausente": True}, {"esgotou": True, "codigo": -1}):
            self.programar("", **kw)
            self.assertIsNone(self.permitidos())
        self.programar("Error: unknown command \"allowlists\" for \"cscli\"")
        self.assertIsNone(self.permitidos())

    def test_vazio(self):
        self.programar("[]")
        self.assertEqual(self.permitidos(), [])


class TestDesligado(Base):
    CONFIG = {"adaptadores": {"crowdsec": False}}

    def test_desligado(self):
        c = crowdsec.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual([f.dados["estado"] for f in c.fatos], ["desligado"])
        self.assertEqual(c.coletados, crowdsec.TIPOS)
        self.assertEqual(self.sim.comandos("cscli_decisoes"), [])


class TestZona(Base):
    def test_range_com_zona_descartada(self):
        """HOS-01: rede com zona (`%texto`) não vira valor de fato."""
        texto = json.dumps([{"decisions": [
            {"id": 7, "scope": "Range", "value": "2001:db8::%;flush ruleset $(id)/64", "type": "ban",
             "origin": "cscli", "scenario": "x", "duration": "1h"},
            {"id": 8, "scope": "Ip", "value": "fe80::1%$(id)", "type": "ban", "origin": "cscli",
             "scenario": "x", "duration": "1h"}]}])
        ds = crowdsec._analisar_decisoes(texto)
        self.assertTrue(all(d["valor"] is None for d in ds), ds)
        self.assertNotIn("$(id)", json.dumps(ds))
