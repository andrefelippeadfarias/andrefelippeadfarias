"""Testes de guardiao/painel/instantaneo.py: o instantâneo que o vigia publica para o painel."""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from unittest import mock

from guardiao import comandos, modelos, roteiros, tempo
from guardiao.estado import Armazem
from guardiao.painel import contrato, instantaneo
from guardiao.painel.instantaneo import AnelDeEventos
from guardiao.painel.series import Series
from guardiao.vigia import linha_de_base
from tests.test_laco import BaseLaco

SENHA = "segredo123"
CMD_HOSTIL = f"/tmp/x --password={SENHA} <script>alert(1)</script>\x07fim"
MEDIDAS = {"ciclo": {"numero": 7, "inicio": "2026-12-09T12:00:00Z", "duracao_ms": 41, "cadencias": ["rapida"],
                     "falhas": {}},
           "proprio": {"pid": 812, "rss_kb": 61240, "cpu_s": 3.5}}
PENDENCIAS = [{"tipo": "desbloquear", "id_pedido": "0123456789abcdef0123456789abcdef",
               "criada_em": "2026-12-09T11:59:30Z", "expira_em": "2026-12-09T12:09:30Z",
               "mudancas": ["Desbloquear o IP 192.0.2.200"]}]


class TestInstantaneo(BaseLaco):
    def montar(self, anel=None, series=None, pendencias=()):
        return instantaneo.montar(self.g, sequencia=3, partida_em="2026-12-09T11:00:00Z",
                                  anel=anel or AnelDeEventos(), series=series or Series(),
                                  pendencias=list(pendencias), medidas=MEDIDAS, agora=self.agora)

    def evento(self, quando=None, hostil=None):
        return modelos.novo_evento("DPR-01", quando or tempo.iso(self.agora), "alta",
                                   {"tipo": "processo", "pid": 4242, "inicio": 5242, "boot_id": "b" * 32},
                                   {"caminho": "/tmp/x"}, hostil if hostil is not None else {"cmdline": CMD_HOSTIL})

    def povoar(self):
        processos = [self.processo(pid=100 + n) for n in range(449)]
        hostil = self.processo(pid=9999, cmdline=CMD_HOSTIL)
        hostil = modelos.Fato(hostil.tipo, hostil.chave, dict(modelos.descongelar(hostil.dados), cpu_pct=88.0),
                              hostil.quando, hostil.fonte, hostil.hostil)
        fatos = {"maquina": [self.fato("maquina")], "escuta": [self.fato("escuta")],
                 "processo": processos + [hostil],
                 "ollama": [self.fato("ollama", variaveis={"OLLAMA_HOST": "0.0.0.0", "OLLAMA_KEY": SENHA})],
                 "ssh_falha": self.falhas_ssh(n=2)}
        self.g.retrato.juntar(fatos, {"lynis": "ferramenta ausente\x1b[31m"})
        return hostil

    def test_completo(self):
        self.povoar()
        anel = AnelDeEventos()
        ev = self.evento()
        decisao = roteiros.decidir(ev, self.cfg, self.agora)
        anel.registrar(ev, decisao)
        # um evento antigo, gravado no diário antes de um reinício
        velho = self.evento(quando=tempo.iso(self.agora - timedelta(hours=2)), hostil={})
        self.g.eventos.registrar("evento", depois=modelos.para_diario(velho))
        self.g.eventos.registrar("decisao", depois=modelos.para_diario(roteiros.decidir(velho, self.cfg, self.agora)))
        self.g.eventos.registrar("evento", depois=modelos.para_diario(ev))  # já está no anel: não sobrescreve
        anel.carregar_do_diario(self.g.eventos.ultimos(100))
        # checklist e base aprovada
        Armazem(self.amb.pasta_dados, lambda: {"versao": 1}, nome="checklist.json").salvar(
            {"versao": 1, "quando": tempo.iso(self.agora), "resultados": [
                {"id": "SSH-01", "veredito": "falhou", "gravidade": "alta", "encontrado": "yes", "esperado": "no",
                 "detalhe": ""}, {"id": "lixo"}]})
        Armazem(self.amb.pasta_dados, lambda: {"versao": 1}, nome="noturna.json").salvar(
            {"versao": 1, "quando": tempo.iso(self.agora), "erros": {"lynis": "ausente"}})
        foto = modelos.Fotografia(tempo.iso(self.agora), "desconhecido", self.g.retrato.tipos_de_estado(), {})
        base = linha_de_base.aprovar(linha_de_base.criar(foto, self.agora), self.agora)
        Armazem(self.amb.pasta_dados, lambda: {"versao": 1}, nome=comandos.ARQUIVO_BASE).salvar(base)
        est, _ = self.amb.estado()
        est["linha_de_base"]["aprovada_em"] = base["aprovada_em"]
        self.amb.armazem.salvar(est)
        self.g.retrato.juntar({"escuta": [self.fato("escuta"), self.fato("escuta", chave_="tcp/0.0.0.0/8080")]}, {})
        (self.amb.pasta_dados / comandos.ARQUIVO_PROPOSTA).write_text("{}")
        self.amb.diario.registrar("modo", motivo="comando do dono")
        series = Series()
        series.somar("eventos", 2, self.agora)

        inst = self.montar(anel, series, PENDENCIAS)
        texto = json.dumps(inst, ensure_ascii=False)
        self.assertEqual(contrato.conferir_instantaneo(inst), [])
        self.assertLessEqual(len(texto.encode("utf-8")), contrato.MAX_INSTANTANEO)
        self.assertNotIn(SENHA, texto)
        self.assertNotIn("\x07", texto)
        self.assertNotIn("\x1b", texto)

        processo = inst["fatos"]["processo"]
        self.assertEqual(processo["total"], 450)
        self.assertEqual(len(processo["itens"]), 400)
        primeiro = processo["itens"][0]  # o que mais usa processador vem primeiro
        self.assertEqual(primeiro["dados"]["pid"], 9999)
        self.assertIn("cmdline", primeiro["hostis"])
        self.assertIn("***", primeiro["dados"]["cmdline"])
        self.assertIn("<script>", primeiro["dados"]["cmdline"])  # texto, não código: quem escapa é a tela
        self.assertNotIn("ssh_falha", inst["fatos"])  # natureza evento fica de fora
        self.assertEqual(inst["fatos"]["ollama"]["itens"][0]["dados"]["variaveis"],
                         {"OLLAMA_HOST": "(omitido)", "OLLAMA_KEY": "(omitido)"})
        self.assertEqual(inst["fatos"]["escuta"]["total"], 2)
        self.assertEqual(inst["erros_de_coleta"], {"lynis": "ferramenta ausente[31m"})

        eventos = inst["eventos"]
        self.assertEqual([e["id"] for e in eventos], [ev.id, velho.id])
        self.assertFalse(eventos[0]["do_diario"])
        self.assertIn("***", eventos[0]["hostil"]["cmdline"])
        self.assertEqual(eventos[0]["decisao"]["gravidade_final"], decisao.gravidade_final)
        self.assertTrue(eventos[1]["do_diario"])
        self.assertEqual(eventos[1]["hostil"], {})
        self.assertIsNotNone(eventos[1]["decisao"])
        self.assertEqual(inst["contagens"]["eventos_24h"]["alta"], 2)
        self.assertEqual(set(inst["contagens"]["eventos_24h"]), set(modelos.GRAVIDADES))
        self.assertEqual(inst["contagens"]["acoes_24h"]["modo"], 1)

        self.assertEqual(inst["acoes"][0]["registro"], "modo")
        self.assertEqual(inst["acoes"][0]["titulo"], "Modo mudado")
        self.assertIsNone(inst["acoes"][0]["tipo"])
        self.assertEqual(inst["checklist"]["resumo"], {"passou": 0, "falhou": 1, "nao_se_aplica": 0, "erro": 0})
        self.assertEqual(len(inst["checklist"]["resultados"]), 1)
        self.assertEqual(inst["noturna"], {"quando": tempo.iso(self.agora), "erros": {"lynis": "ausente"}})
        self.assertEqual(inst["base"]["aprovada_em"], base["aprovada_em"])
        self.assertEqual(inst["base"]["contagem"], {"escuta": 1, "ollama": 1})
        self.assertEqual(inst["base"]["diferencas"], {"total": 1, "por_tipo": {"escuta": 1}})
        self.assertTrue(inst["guardiao"]["linha_de_base"]["ha_proposta"])
        self.assertTrue(inst["guardiao"]["telegram"]["configurado"])
        self.assertEqual(inst["series"]["dados"]["eventos"], [2])
        self.assertEqual(inst["pendencias"], PENDENCIAS)
        sha = hashlib.sha256(modelos.canonico(modelos.descongelar(self.cfg)).encode("utf-8")).hexdigest()
        self.assertEqual(inst["config_sha"], sha)

    def test_laco_recem_criado(self):
        inst = self.montar()
        self.assertEqual(contrato.conferir_instantaneo(inst), [])
        self.assertEqual(inst["fatos"], {})
        self.assertEqual(inst["eventos"], [])
        self.assertEqual(inst["checklist"], {"quando": None, "resumo": {v: 0 for v in modelos.VEREDITOS},
                                             "resultados": []})
        self.assertEqual(inst["base"], {"aprovada_em": None, "contagem": {}, "diferencas": None})
        self.assertEqual(inst["noturna"], {"quando": None, "erros": {}})
        self.assertEqual(inst["guardiao"]["modo"], "observar")
        self.assertFalse(inst["guardiao"]["linha_de_base"]["ha_proposta"])

    def test_cerebro_com_defeito_e_acoes_valendo(self):
        self.cerebro.disponivel = mock.Mock(side_effect=RuntimeError("x"))
        self.cerebro.estatisticas = lambda: {"perguntas": 3, "taxa": 0.5, "falso": True}
        acao = {"id": "ac-0123456789ab", "tipo": "bloquear_ip", "alvo": {"ip": "203.0.113.9"},
                "parametros": {"duracao": "1h"}, "evento": "", "origem": "dono"}
        self.amb.diario.registrar("feito", acao=acao, motivo="pedido do dono")
        inst = self.montar()
        self.assertEqual(contrato.conferir_instantaneo(inst), [])
        self.assertFalse(inst["cerebro"]["disponivel"])
        self.assertEqual(inst["cerebro"]["motivo"], "erro")
        self.assertEqual(inst["cerebro"]["contas"], {"perguntas": 3})
        self.assertEqual(inst["contagens"]["valendo"], 1)
        self.assertEqual(inst["contagens"]["bloqueios"], 1)
        valendo = inst["valendo"][0]
        self.assertEqual((valendo["tipo"], valendo["desde"], valendo["evento"]),
                         ("bloquear_ip", tempo.iso(self.agora), None))
        self.assertEqual(valendo["expira_em"], tempo.iso(self.agora + timedelta(hours=1)))
        self.assertEqual(inst["acoes"][0]["titulo"], modelos.do_catalogo("acoes", "bloquear_ip")["titulo"])
        self.assertEqual(inst["acoes"][0]["alvo"], {"ip": "203.0.113.9"})
        self.assertIsNone(inst["acoes"][0]["evento"])

    def test_fora_do_contrato_levanta(self):
        with mock.patch.object(instantaneo.contrato, "conferir_instantaneo", return_value=["a", "b", "c", "d"]):
            with self.assertRaises(ValueError) as erro:
                self.montar()
        self.assertIn("a; b; c", str(erro.exception))
        self.assertNotIn("d", str(erro.exception).split("c")[-1])
        with mock.patch.object(instantaneo.contrato, "MAX_INSTANTANEO", 10):
            with self.assertRaises(ValueError):
                self.montar()

    def test_base_e_arquivos_estragados(self):
        Armazem(self.amb.pasta_dados, lambda: {"versao": 1}, nome="checklist.json").salvar(
            {"versao": 1, "quando": "ontem", "resultados": "nada"})
        Armazem(self.amb.pasta_dados, lambda: {"versao": 1}, nome="noturna.json").salvar(
            {"versao": 1, "quando": None, "erros": []})
        foto = self.g.retrato.fotografia(self.agora, "desconhecido")
        base = linha_de_base.aprovar(linha_de_base.criar(foto, self.agora), self.agora)
        Armazem(self.amb.pasta_dados, lambda: {"versao": 1}, nome=comandos.ARQUIVO_BASE).salvar(base)
        with mock.patch.object(linha_de_base, "diferencas", side_effect=RuntimeError("x")):
            inst = self.montar()
        self.assertEqual(contrato.conferir_instantaneo(inst), [])
        self.assertEqual(inst["checklist"]["quando"], None)
        self.assertEqual(inst["checklist"]["resultados"], [])
        self.assertEqual(inst["noturna"], {"quando": None, "erros": {}})
        self.assertEqual(inst["base"]["contagem"], {})
        self.assertIsNone(inst["base"]["diferencas"])
        with mock.patch.object(instantaneo, "_carregar", side_effect=OSError("x")):
            inst = self.montar()
        self.assertEqual(inst["base"]["contagem"], {})
        self.assertIsNone(inst["checklist"]["quando"])


class TestAnel(BaseLaco):
    def evento(self, n, hostil=None):
        quando = tempo.iso(self.agora + timedelta(seconds=n))
        return modelos.novo_evento("DAC-01", quando, "media", {"tipo": "ip", "ip": f"203.0.113.{n % 250 + 1}"},
                                   {}, hostil or {})

    def test_teto_atualizacao_e_ordem(self):
        anel = AnelDeEventos(maximo=3)
        eventos = [self.evento(n) for n in range(5)]
        for ev in eventos:
            anel.registrar(ev)
        self.assertEqual([e["id"] for e in anel.lista()], [eventos[4].id, eventos[3].id, eventos[2].id])
        decisao = roteiros.decidir(eventos[4], self.cfg, self.agora)
        anel.registrar(eventos[4], decisao)
        anel.registrar(eventos[4])  # sem decisão nova: mantém a anterior
        self.assertEqual(anel.lista()[0]["decisao"]["origem"], decisao.origem)
        anel.registrar("não é evento")
        self.assertEqual(len(anel.lista()), 3)

    def test_diario_estragado_e_detector_sumido(self):
        anel = AnelDeEventos()
        bom = modelos.para_diario(self.evento(1))
        sumido = dict(bom, id="ev-00000000000a", detector="DZZ-99")
        registros = [None, {"registro": "evento"}, {"registro": "evento", "depois": {"id": 1}},
                     {"registro": "evento", "depois": dict(bom, quando="ontem")},
                     {"registro": "decisao", "depois": {"evento": "ev-ffffffffffff"}},
                     {"registro": "evento", "depois": sumido},
                     {"registro": "decisao", "depois": {"evento": sumido["id"], "gravidade_final": "nada"}}]
        anel.carregar_do_diario(registros)
        lista = anel.lista()
        self.assertEqual(len(lista), 1)
        self.assertEqual(lista[0]["titulo"], "detector desconhecido")
        self.assertIsNone(lista[0]["decisao"])

    def test_texto_hostil(self):
        texto = instantaneo.texto_hostil("a" * 500 + "\x00")
        self.assertLessEqual(len(texto), contrato.MAX_HOSTIL)
        self.assertEqual(instantaneo.texto_hostil(12), "12")
        self.assertIn("***", instantaneo.texto_hostil(f"mysql -p{SENHA}"))

    def test_limpo(self):
        self.assertEqual(instantaneo._limpo({"a": [1.5, float("nan"), (1,), object.__name__, {"b": {"c": 1}}]}, 2),
                         {"a": [1.5, None, '[1]', "object", '{"b":{"c":1}}']})
        self.assertIsInstance(instantaneo._limpo(object()), str)


if __name__ == "__main__":
    import unittest
    unittest.main()
