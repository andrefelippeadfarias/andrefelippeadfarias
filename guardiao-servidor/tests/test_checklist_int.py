"""Testes do checklist INT (proteções de intrusão)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import int as int_
from tests.base import Base

CATEGORIA = "INT"


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    def v(self, id_, foto, base=None):
        r = int_.VERIFICACOES[id_](foto, self.cfg, base)
        self.assertEqual(r.id, id_)
        return r.veredito

    def prot(self, nome, ativa=True):
        return self.fato("protecao", chave_=nome, nome=nome, instalada=True, ativa=ativa)

    def gd(self, modo="observar"):
        return self.fato("guardiao", chave_="guardiao", modo=modo)


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(int_.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(int_.CORRECOES), ids_da_categoria())
        for id_, c in int_.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
        self.assertTrue(int_.CORRECOES["INT-01"]["aviso"])

    def test_nao_coletado_e_erro(self):
        for id_, f in int_.VERIFICACOES.items():
            r = f(self.fotografia(), self.cfg, None)
            self.assertEqual((r.id, r.veredito), (id_, "erro"), id_)

    def test_tipos_sem_campo_hostil(self):
        for tipo in ("protecao", "guardiao", "auditd", "apparmor"):
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [])


class TestItens(Ajuda):
    def test_int_01(self):
        self.assertEqual(self.v("INT-01", self.fotografia(self.prot("fail2ban"))), "passou")
        self.assertEqual(self.v("INT-01", self.fotografia(self.prot("crowdsec"), self.prot("crowdsec_bloqueador"))),
                         "passou")
        self.assertEqual(self.v("INT-01", self.fotografia(self.prot("fail2ban", False), self.gd("proteger"))),
                         "passou")
        self.assertEqual(self.v("INT-01", self.fotografia(self.prot("crowdsec"), self.gd())), "falhou")
        self.assertEqual(self.v("INT-01", self.fotografia(self.prot("fail2ban", False), self.gd())), "falhou")
        self.assertEqual(self.v("INT-01", self.fotografia(self.prot("fail2ban", False), vazios=("guardiao",))),
                         "falhou")
        self.assertEqual(self.v("INT-01", self.fotografia(self.prot("fail2ban", False))), "erro")
        self.assertEqual(self.v("INT-01", self.fotografia(self.gd("proteger"))), "erro")

    def aud(self, **c):
        dados = dict(estado="ok", regras=10, regras_guardiao=3,
                     chaves=["guardiao_isca", "guardiao_sensivel", "guardiao_exec_web"])
        dados.update(c)
        return self.fotografia(self.fato("auditd", chave_="auditd", **dados))

    def test_int_02(self):
        self.assertEqual(self.v("INT-02", self.aud()), "passou")
        self.assertEqual(self.v("INT-02", self.aud(estado="ausente", regras_guardiao=None)), "falhou")
        self.assertEqual(self.v("INT-02", self.aud(estado="desligado")), "falhou")
        self.assertEqual(self.v("INT-02", self.aud(regras_guardiao=0, chaves=[])), "falhou")
        self.assertEqual(self.v("INT-02", self.aud(chaves=["guardiao_isca"])), "falhou")
        self.assertEqual(self.v("INT-02", self.aud(estado="erro")), "erro")
        self.assertEqual(self.v("INT-02", self.aud(regras_guardiao=None)), "erro")
        self.assertEqual(self.v("INT-02", self.fotografia(vazios=("auditd",))), "erro")

    def aa(self, **c):
        dados = dict(disponivel=True, ativo=True, perfis_impostos=30)
        dados.update(c)
        return self.fotografia(self.fato("apparmor", chave_="apparmor", **dados))

    def test_int_03(self):
        self.assertEqual(self.v("INT-03", self.aa()), "passou")
        self.assertEqual(self.v("INT-03", self.aa(disponivel=False, ativo=False)), "falhou")
        self.assertEqual(self.v("INT-03", self.aa(ativo=False)), "falhou")
        self.assertEqual(self.v("INT-03", self.aa(perfis_impostos=0)), "falhou")
        self.assertEqual(self.v("INT-03", self.fotografia(vazios=("apparmor",))), "erro")
