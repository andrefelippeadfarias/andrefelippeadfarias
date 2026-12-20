"""Testes do checklist KER (sysctl do kernel)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import ker
from tests.base import Base

CATEGORIA = "KER"

# id: (chaves, valor bom, valor ruim)
TABELA = {
    "KER-01": (("kernel.randomize_va_space",), "2", "0"),
    "KER-02": (("kernel.kptr_restrict",), "1", "0"),
    "KER-03": (("kernel.dmesg_restrict",), "1", "0"),
    "KER-04": (("kernel.yama.ptrace_scope",), "1", "0"),
    "KER-05": (("kernel.unprivileged_bpf_disabled",), "2", "0"),
    "KER-06": (("fs.protected_symlinks", "fs.protected_hardlinks"), "1", "0"),
    "KER-07": (("fs.suid_dumpable",), "0", "2"),
    "KER-08": (("net.ipv4.tcp_syncookies",), "1", "0"),
    "KER-09": (("net.ipv4.conf.all.rp_filter", "net.ipv4.conf.default.rp_filter"), "1", "0"),
    "KER-10": (("net.ipv4.conf.all.accept_redirects", "net.ipv4.conf.default.accept_redirects",
                "net.ipv6.conf.all.accept_redirects", "net.ipv6.conf.default.accept_redirects"), "0", "1"),
    "KER-11": (("net.ipv4.conf.all.send_redirects", "net.ipv4.conf.default.send_redirects"), "0", "1"),
    "KER-12": (("net.ipv4.conf.all.accept_source_route", "net.ipv6.conf.all.accept_source_route"), "0", "1"),
    "KER-13": (("net.ipv4.ip_forward", "net.ipv6.conf.all.forwarding"), "0", "1"),
}


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    def v(self, id_, foto, base=None):
        r = ker.VERIFICACOES[id_](foto, self.cfg, base)
        self.assertEqual(r.id, id_)
        return r

    def sc(self, chave, valor):
        inteiro = int(valor) if valor.lstrip("-").isdigit() else None
        return self.fato("sysctl", chave_=chave, nome=chave, valor=valor, inteiro=inteiro)

    def docker(self, **c):
        return self.fato("docker", chave_="docker", **{"estado": "ausente", "conteineres": None, **c})


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(ker.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(ker.CORRECOES), ids_da_categoria())
        self.assertEqual(set(TABELA), ids_da_categoria())
        for id_, c in ker.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
            self.assertIn("sudo sysctl --system", c["passos"])
        self.assertTrue(ker.CORRECOES["KER-13"]["aviso"])

    def test_sem_campo_hostil(self):
        self.assertEqual(list(modelos.tipo_de_fato("sysctl")["hostis"]), [])
        self.assertEqual(list(modelos.tipo_de_fato("docker")["hostis"]), [])

    def test_tabela(self):
        for id_, (chaves, bom, ruim) in TABELA.items():
            extra = (self.docker(),) if id_ == "KER-13" else ()
            with self.subTest(id_):
                self.assertEqual(self.v(id_, self.fotografia()).veredito, "erro")
                bons = [self.sc(c, bom) for c in chaves]
                self.assertEqual(self.v(id_, self.fotografia(*bons, *extra)).veredito, "passou")
                ruins = [self.sc(c, ruim) for c in chaves]
                r = self.v(id_, self.fotografia(*ruins, *extra))
                self.assertEqual(r.veredito, "falhou")
                self.assertIn(ruim, r.encontrado)
                # só uma chave ruim já reprova
                misto = [self.sc(chaves[0], ruim)] + bons[1:]
                self.assertEqual(self.v(id_, self.fotografia(*misto, *extra)).veredito, "falhou")
                self.assertEqual(self.v(id_, self.fotografia(vazios=("sysctl",), *extra)).veredito,
                                 "nao_se_aplica")

    def test_parcial_ausente(self):
        foto = self.fotografia(self.sc("fs.protected_symlinks", "1"))
        r = self.v("KER-06", foto)
        self.assertEqual((r.veredito, r.encontrado), ("passou", "fs.protected_symlinks=1"))

    def test_valor_nao_inteiro(self):
        self.assertEqual(self.v("KER-01", self.fotografia(self.sc("kernel.randomize_va_space", "x"))).veredito,
                         "falhou")


class TestKer13(Ajuda):
    def test_docker_ligado(self):
        ruim = [self.sc("net.ipv4.ip_forward", "1")]
        r = self.v("KER-13", self.fotografia(*ruim, self.docker(estado="ok")))
        self.assertEqual(r.veredito, "nao_se_aplica")
        self.assertIn("Docker", r.detalhe)
        r = self.v("KER-13", self.fotografia(*ruim, self.docker(estado="desligado", conteineres=2)))
        self.assertEqual(r.veredito, "nao_se_aplica")

    def test_docker_nao_coletado(self):
        self.assertEqual(self.v("KER-13", self.fotografia(self.sc("net.ipv4.ip_forward", "1"))).veredito, "erro")
        self.assertEqual(self.v("KER-13", self.fotografia(self.sc("net.ipv4.ip_forward", "0"))).veredito, "passou")

    def test_docker_coletado_sem_fato(self):
        foto = self.fotografia(self.sc("net.ipv4.ip_forward", "1"), vazios=("docker",))
        self.assertEqual(self.v("KER-13", foto).veredito, "falhou")
