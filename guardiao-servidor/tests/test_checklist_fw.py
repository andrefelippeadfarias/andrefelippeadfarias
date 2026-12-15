"""Testes do checklist FW (firewall)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import fw
from tests.base import Base

CATEGORIA = "FW"
TIPOS = ("firewall", "ufw_regra", "ssh_servico", "guardiao", "conteiner", "docker")
ATIVO = dict(ufw_instalado=True, ufw_ativo=True, ufw_entrada="deny", ufw_registro=True, ufw_ipv6=True,
             nft_disponivel=True, entrada_padrao="descarta")


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    def fwf(self, **c):
        return self.fotografia(self.fato("firewall", **{**ATIVO, **c}))

    def v(self, id_, foto, base=None):
        r = fw.VERIFICACOES[id_](foto, self.cfg, base)
        self.assertEqual(r.id, id_)
        return r.veredito

    def regra(self, n, **c):
        dados = dict(para="22/tcp", acao="allow", direcao="in", de="Anywhere", qualquer_origem=True,
                     portas=["22"], proto="tcp")
        dados.update(c)
        return self.fato("ufw_regra", chave_=f"{n:016x}", **dados)


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(fw.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(fw.CORRECOES), ids_da_categoria())
        for id_, c in fw.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
        for id_ in ("FW-01", "FW-02", "FW-03", "FW-04", "FW-05"):
            self.assertTrue(fw.CORRECOES[id_]["aviso"].strip(), id_)

    def test_nao_coletado_e_erro(self):
        for id_, f in fw.VERIFICACOES.items():
            for foto in (self.fotografia(), self.fotografia(vazios=("firewall",))):
                r = f(foto, self.cfg, {})
                self.assertEqual((r.id, r.veredito), (id_, "erro"), id_)

    def test_tipos_sem_campo_hostil(self):
        for tipo in TIPOS:
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [])


class TestItens(Ajuda):
    def test_fw_01(self):
        self.assertEqual(self.v("FW-01", self.fwf()), "passou")
        self.assertEqual(self.v("FW-01", self.fwf(ufw_instalado=False, ufw_ativo=None)), "passou")
        self.assertEqual(self.v("FW-01", self.fwf(ufw_ativo=False, entrada_padrao="aceita")), "falhou")
        self.assertEqual(self.v("FW-01", self.fwf(ufw_instalado=False, ufw_ativo=None,
                                                  entrada_padrao="aceita")), "falhou")
        self.assertEqual(self.v("FW-01", self.fwf(ufw_ativo=None, entrada_padrao="desconhecida")), "erro")

    def test_fw_02(self):
        self.assertEqual(self.v("FW-02", self.fwf(entrada_padrao="aceita")), "passou")
        self.assertEqual(self.v("FW-02", self.fwf(ufw_ativo=False, ufw_entrada=None)), "passou")
        self.assertEqual(self.v("FW-02", self.fwf(ufw_entrada="allow", entrada_padrao="aceita")), "falhou")
        self.assertEqual(self.v("FW-02", self.fwf(ufw_entrada=None, entrada_padrao="desconhecida")), "erro")

    def test_fw_03_06(self):
        for id_, campo in (("FW-03", "ufw_ipv6"), ("FW-06", "ufw_registro")):
            self.assertEqual(self.v(id_, self.fwf()), "passou")
            self.assertEqual(self.v(id_, self.fwf(**{campo: False})), "falhou")
            self.assertEqual(self.v(id_, self.fwf(**{campo: None})), "erro")
            self.assertEqual(self.v(id_, self.fwf(ufw_ativo=False)), "nao_se_aplica")

    def test_fw_04(self):
        foto = lambda *r: self.fotografia(*r, vazios=("ufw_regra",))  # noqa: E731
        self.assertEqual(self.v("FW-04", foto(self.regra(1, acao="limit"))), "passou")
        self.assertEqual(self.v("FW-04", foto(self.regra(1, de="203.0.113.7", qualquer_origem=False))), "passou")
        self.assertEqual(self.v("FW-04", foto(self.regra(1))), "falhou")
        self.assertEqual(self.v("FW-04", foto(self.regra(1, portas=["20:30"]))), "falhou")
        self.assertEqual(self.v("FW-04", foto(self.regra(1, portas=[], para="Anywhere"))), "falhou")
        self.assertEqual(self.v("FW-04", foto(self.regra(1, portas=["80"], para="80/tcp"))), "nao_se_aplica")
        self.assertEqual(self.v("FW-04", foto()), "nao_se_aplica")
        servico = self.fato("ssh_servico", portas=[2222])
        self.assertEqual(self.v("FW-04", foto(self.regra(1), servico)), "nao_se_aplica")
        estranho = foto(self.regra(1, portas=["abc"]))
        self.assertEqual(fw.verificar_fw_04(estranho, self.cfg, None).detalhe, "dado fora do esperado")

    def test_fw_05(self):
        foto = lambda *r: self.fotografia(*r, vazios=("ufw_regra",))  # noqa: E731
        self.assertEqual(self.v("FW-05", foto(self.regra(1))), "passou")
        self.assertEqual(self.v("FW-05", foto()), "passou")
        self.assertEqual(self.v("FW-05", foto(self.regra(1), self.regra(2, portas=[], para="Anywhere"))), "falhou")

    def test_fw_07(self):
        self.assertEqual(self.v("FW-07", self.fwf()), "passou")
        self.assertEqual(self.v("FW-07", self.fwf(nft_disponivel=False)), "falhou")
        g = self.fato("guardiao", firewall_capaz=False)
        self.assertEqual(self.v("FW-07", self.fotografia(self.fato("firewall", **ATIVO), g)), "falhou")
        g = self.fato("guardiao", firewall_capaz=True)
        self.assertEqual(self.v("FW-07", self.fotografia(self.fato("firewall", **ATIVO), g)), "passou")

    def test_fw_08(self):
        def cont(n, *portas):
            return self.fato("conteiner", chave_=f"{n:012x}", id=f"{n:064x}", publicadas=list(portas))
        base = {"conteiner": {"a": {"publicadas": ["tcp/0.0.0.0/80"]}}}
        ok = self.fotografia(cont(1, "tcp/0.0.0.0/80", "tcp/127.0.0.1/5432"))
        self.assertEqual(self.v("FW-08", ok, base), "passou")
        r = fw.verificar_fw_08(self.fotografia(cont(1, "tcp/0.0.0.0/80", "tcp/0.0.0.0/6379")), self.cfg, base)
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "tcp/0.0.0.0/6379 (1 no total)"))
        self.assertEqual(self.v("FW-08", self.fotografia(cont(1, "tcp/::/8080")), {}), "falhou")
        r = fw.verificar_fw_08(ok, self.cfg, None)
        self.assertEqual((r.veredito, r.detalhe), ("erro", "sem linha de base aprovada"))
        sem_docker = self.fotografia(self.fato("docker", estado="ausente"), vazios=("conteiner",))
        self.assertEqual(self.v("FW-08", sem_docker), "nao_se_aplica")
        com_docker = self.fotografia(self.fato("docker", estado="ok"), vazios=("conteiner",))
        self.assertEqual(self.v("FW-08", com_docker, base), "passou")

    def test_firewall_coletado_sem_fato(self):
        for id_ in ("FW-01", "FW-07"):
            r = fw.VERIFICACOES[id_](self.fotografia(vazios=("firewall",)), self.cfg, None)
            self.assertEqual(r.detalhe, "fato não encontrado")
        estranho = self.fwf()
        object.__setattr__(estranho.um("firewall"), "dados", {})
        self.assertEqual(fw.verificar_fw_01(estranho, self.cfg, None).detalhe, "dado fora do esperado")


class TestSitesNoFirewall(Ajuda):
    """JOR-01: ligar o firewall só com o SSH liberado derruba os sites."""

    def test_libera_80_e_443_antes_de_fechar(self):
        fechar = ("default deny incoming", "ufw enable", "ufw reload")
        for id_ in ("FW-01", "FW-02", "FW-03"):
            passos = fw.CORRECOES[id_]["passos"]
            web = [i for i, p in enumerate(passos) if "80/tcp" in p and "443/tcp" in p]
            fim = [i for i, p in enumerate(passos) if any(x in p for x in fechar)]
            self.assertTrue(web and fim, id_)
            self.assertLess(web[0], min(fim), id_)

    def test_aviso_fala_do_site(self):
        self.assertIn("site", fw.AVISO_FW)

    def escutas(self, *portas):
        return [self.fato("escuta", chave_=f"tcp/0.0.0.0/{p}", proto="tcp", endereco="0.0.0.0", porta=p,
                          alcance="todas") for p in portas]

    def test_detalhe_lista_portas_publicas(self):
        foto = self.fotografia(self.fato("firewall", **{**ATIVO, "ufw_ativo": False, "entrada_padrao": "aceita"}),
                               *self.escutas(8080, 443, 22, 80),
                               self.fato("escuta", chave_="tcp/127.0.0.1/5432", proto="tcp",
                                         endereco="127.0.0.1", porta=5432, alcance="loopback"))
        r = fw.VERIFICACOES["FW-01"](foto, self.cfg, None)
        self.assertEqual(r.veredito, "falhou")
        for p in ("22/tcp", "80/tcp", "443/tcp", "8080/tcp"):
            self.assertIn(p, r.detalhe)
        self.assertNotIn("5432", r.detalhe)
        self.assertLess(r.detalhe.index("80/tcp"), r.detalhe.index("8080/tcp"))

    def test_detalhe_corta_em_12(self):
        foto = self.fotografia(self.fato("firewall", **{**ATIVO, "ufw_ativo": False, "entrada_padrao": "aceita"}),
                               *self.escutas(*range(1000, 1015)))
        r = fw.VERIFICACOES["FW-01"](foto, self.cfg, None)
        self.assertIn("e mais 3", r.detalhe)
        self.assertNotIn("1012/tcp", r.detalhe)

    def test_sem_escuta_detalhe_vazio(self):
        foto = self.fotografia(self.fato("firewall", **{**ATIVO, "ufw_ativo": False, "entrada_padrao": "aceita"}))
        self.assertEqual(fw.VERIFICACOES["FW-01"](foto, self.cfg, None).detalhe, "")
