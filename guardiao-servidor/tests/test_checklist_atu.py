"""Testes do checklist ATU (atualizações)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import atu
from tests.base import Base

CATEGORIA = "ATU"


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class TestGeral(Base):
    def test_costura(self):
        self.assertEqual(set(atu.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(atu.CORRECOES), ids_da_categoria())
        for id_, c in atu.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
            self.assertIn("aviso", c)

    def test_id_certo_em_toda_foto(self):
        fotos = [self.fotografia(), self.fotografia(vazios=("pacotes", "maquina")),
                 self.fotografia(self.fato("pacotes"), self.fato("maquina"))]
        for id_, f in atu.VERIFICACOES.items():
            for foto in fotos:
                r = f(foto, self.cfg, None)
                self.assertIsInstance(r, modelos.Resultado)
                self.assertEqual(r.id, id_)

    def test_tipos_sem_campo_hostil(self):
        for tipo in ("pacotes", "maquina"):
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [])


class TestItens(Base):
    def _pac(self, **campos):
        return self.fotografia(self.fato("pacotes", **campos))

    def _v(self, id_, foto):
        return atu.VERIFICACOES[id_](foto, self.cfg, None)

    def test_nao_coletado_e_erro(self):
        for id_ in atu.VERIFICACOES:
            r = self._v(id_, self.fotografia())
            self.assertEqual(r.veredito, "erro", id_)
            self.assertIn("não coletado", r.detalhe)
            self.assertEqual(self._v(id_, self.fotografia(vazios=("pacotes", "maquina"))).veredito, "erro", id_)

    def test_atu_01(self):
        self.assertEqual(self._v("ATU-01", self._pac(pendentes_seguranca=0)).veredito, "passou")
        r = self._v("ATU-01", self._pac(pendentes_seguranca=2, lista_seguranca=["openssl", "libc6"]))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("openssl", r.encontrado)
        r = self._v("ATU-01", self._pac(pendentes_seguranca=3, lista_seguranca=[]))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "3"))

    def test_atu_02(self):
        ok = self._pac(automaticas_instaladas=True, automaticas_ligadas=True)
        self.assertEqual(self._v("ATU-02", ok).veredito, "passou")
        self.assertEqual(self._v("ATU-02", self._pac(automaticas_instaladas=False)).veredito, "falhou")
        r = self._v("ATU-02", self._pac(automaticas_instaladas=True, automaticas_ligadas=False))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "instalado, mas desligado"))

    def test_atu_03(self):
        self.assertEqual(self._v("ATU-03", self._pac(idade_lista_h=168)).veredito, "passou")
        self.assertEqual(self._v("ATU-03", self._pac(idade_lista_h=200)).veredito, "falhou")
        self.assertEqual(self._v("ATU-03", self._pac(idade_lista_h=None)).veredito, "erro")

    def test_atu_04(self):
        v = lambda **c: self._v("ATU-04", self._pac(**c)).veredito  # noqa: E731
        self.assertEqual(v(kernel_pendente=False, reinicio_pendente=False), "passou")
        self.assertEqual(v(kernel_pendente=None, reinicio_pendente=False), "passou")
        self.assertEqual(v(kernel_pendente=True, reinicio_pendente=False), "falhou")
        self.assertEqual(v(kernel_pendente=None, reinicio_pendente=True), "falhou")
        self.assertEqual(v(kernel_pendente=False, reinicio_pendente=True), "falhou")

    def test_atu_05(self):
        v = lambda **c: self._v("ATU-05", self._pac(**c))  # noqa: E731
        self.assertEqual(v(needrestart=True, servicos_pendentes=[]).veredito, "passou")
        r = v(needrestart=True, servicos_pendentes=["nginx.service"])
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("nginx.service", r.encontrado)
        self.assertEqual(v(needrestart=False, servicos_pendentes=[]).veredito, "nao_se_aplica")

    def test_atu_06(self):
        def v(distro, versao):
            return self._v("ATU-06", self.fotografia(self.fato("maquina", distro_id=distro, distro_versao=versao)))
        self.assertEqual(v("ubuntu", "24.04").veredito, "passou")
        self.assertEqual(v("debian", "12").veredito, "passou")
        r = v("ubuntu", "20.04")
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("20.04", r.encontrado)
        self.assertEqual(v("ubuntu", "25.10").veredito, "falhou")
        self.assertEqual(v("arch", "rolling").veredito, "erro")

    def test_varios_fatos_unicos_ausentes(self):
        # tipo coletado mas sem fato: erro, nunca passou
        for id_ in ("ATU-04", "ATU-05"):
            r = self._v(id_, self.fotografia(vazios=("pacotes",)))
            self.assertEqual((r.veredito, r.detalhe), ("erro", "fato não encontrado"))

    def test_servicos_fora_do_contrato(self):
        foto = self._pac(needrestart=True)
        object.__setattr__(foto.um("pacotes"), "dados", {"needrestart": True, "servicos_pendentes": "x",
                                                        "kernel_pendente": "talvez", "reinicio_pendente": False})
        self.assertEqual(self._v("ATU-05", foto).detalhe, "dado fora do esperado")
        self.assertEqual(self._v("ATU-04", foto).detalhe, "dado fora do esperado")
