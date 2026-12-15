"""Testes do checklist LOG (registros, relógio e disco)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import log
from tests.base import Base

CATEGORIA = "LOG"
TIPOS = ("journal_estado", "relogio", "arquivo_log", "protecao", "disco", "sshd_opcao")


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    def v(self, id_, foto, base=None, cfg=None):
        r = log.VERIFICACOES[id_](foto, cfg or self.cfg, base)
        self.assertEqual(r.id, id_)
        return r.veredito

    def disco(self, montagem, uso):
        return self.fato("disco", chave_=montagem, montagem=montagem, uso_pct=uso)


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(log.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(log.CORRECOES), ids_da_categoria())
        for id_, c in log.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
        self.assertTrue(log.CORRECOES["LOG-06"]["aviso"])

    def test_nao_coletado_e_erro(self):
        for id_, f in log.VERIFICACOES.items():
            r = f(self.fotografia(), self.cfg, None)
            self.assertEqual((r.id, r.veredito), (id_, "erro"), id_)

    def test_tipos_sem_campo_hostil(self):
        for tipo in TIPOS:
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [])


class TestItens(Ajuda):
    def test_log_01(self):
        f = lambda p: self.fotografia(self.fato("journal_estado", chave_="journal_estado", persistente=p))  # noqa: E731
        self.assertEqual(self.v("LOG-01", f(True)), "passou")
        self.assertEqual(self.v("LOG-01", f(False)), "falhou")
        self.assertEqual(self.v("LOG-01", f(None)), "erro")

    def test_log_02(self):
        def f(**c):
            return self.fotografia(self.fato("relogio", chave_="relogio", **c))
        self.assertEqual(self.v("LOG-02", f(sincronizado=True, servico="chrony.service")), "passou")
        self.assertEqual(self.v("LOG-02", f(sincronizado=True, servico=None)), "passou")
        self.assertEqual(self.v("LOG-02", f(sincronizado=False, ntp_ligado=False)), "falhou")
        self.assertEqual(self.v("LOG-02", f(sincronizado=False, ntp_ligado=True, servico=None)), "falhou")
        self.assertEqual(self.v("LOG-02", self.fotografia(vazios=("relogio",))), "erro")

    def test_log_03(self):
        def f(modo):
            return self.fotografia(self.fato("arquivo_log", chave_="/var/log/auth.log",
                                             caminho="/var/log/auth.log", modo=modo))
        self.assertEqual(self.v("LOG-03", f("0640")), "passou")
        self.assertEqual(self.v("LOG-03", f("0644")), "falhou")
        self.assertEqual(self.v("LOG-03", self.fotografia(vazios=("arquivo_log",))), "nao_se_aplica")

    def test_log_04(self):
        def f(**c):
            return self.fotografia(self.fato("protecao", chave_="logrotate", nome="logrotate", **c))
        self.assertEqual(self.v("LOG-04", f(instalada=True, ativa=True)), "passou")
        self.assertEqual(self.v("LOG-04", f(instalada=True, ativa=False)), "falhou")
        self.assertEqual(self.v("LOG-04", f(instalada=False, ativa=False)), "falhou")
        self.assertEqual(self.v("LOG-04", self.fotografia(vazios=("protecao",))), "erro")

    def test_log_05(self):
        self.assertEqual(self.v("LOG-05", self.fotografia(self.disco("/", 50))), "passou")
        self.assertEqual(self.v("LOG-05", self.fotografia(self.disco("/", 95))), "falhou")
        # a partição mais específica vence
        foto = self.fotografia(self.disco("/", 50), self.disco("/var", 97), self.disco("/var/lib", 10))
        self.assertEqual(self.v("LOG-05", foto), "falhou")
        self.assertEqual(self.v("LOG-05", self.fotografia(self.disco("/var/log", 90))), "passou")
        self.assertEqual(self.v("LOG-05", self.fotografia(self.disco("/srv", 10))), "erro")
        self.assertEqual(self.v("LOG-05", self.fotografia(vazios=("disco",))), "erro")
        cfg = {**modelos.descongelar(self.cfg), "disco": {"uso_max_pct": 40}} if not isinstance(self.cfg, dict) \
            else {**self.cfg, "disco": {"uso_max_pct": 40}}
        self.assertEqual(self.v("LOG-05", self.fotografia(self.disco("/", 50)), cfg=cfg), "falhou")
        self.assertEqual(self.v("LOG-05", self.fotografia(self.disco("/", 50)), cfg={"x": 1}), "erro")

    def test_log_06(self):
        def f(valor):
            return self.fotografia(self.fato("sshd_opcao", chave_="loglevel", nome="loglevel", valor=valor,
                                             valores=[valor]))
        self.assertEqual(self.v("LOG-06", f("INFO")), "passou")
        self.assertEqual(self.v("LOG-06", f("VERBOSE")), "passou")
        self.assertEqual(self.v("LOG-06", f("QUIET")), "falhou")
        self.assertEqual(self.v("LOG-06", self.fotografia(vazios=("sshd_opcao",))), "erro")
