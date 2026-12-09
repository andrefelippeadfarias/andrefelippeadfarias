"""Testes do checklist SSH."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import ssh
from tests.base import Base

CATEGORIA = "SSH"
TIPOS = ("sshd_opcao", "escuta", "ssh_servico", "ssh_audit")


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    def op(self, nome, valor):
        return self.fato("sshd_opcao", chave_=nome, nome=nome, valor=valor, valores=[valor])

    def ops(self, **opcoes):
        return self.fotografia(*[self.op(n, v) for n, v in opcoes.items()], vazios=("sshd_opcao",))

    def v(self, id_, foto):
        r = ssh.VERIFICACOES[id_](foto, self.cfg, None)
        self.assertEqual(r.id, id_)
        return r.veredito

    def esc(self, porta, endereco="0.0.0.0", alcance="todas", proto="tcp"):
        return self.fato("escuta", chave_=f"{proto}/{endereco}/{porta}", proto=proto, endereco=endereco,
                         porta=porta, alcance=alcance)


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(ssh.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(ssh.CORRECOES), ids_da_categoria())
        for id_, c in ssh.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
            self.assertTrue(c["aviso"].strip(), id_)  # tudo de SSH pode trancar o dono para fora

    def test_nao_coletado_e_erro(self):
        for id_, f in ssh.VERIFICACOES.items():
            for foto in (self.fotografia(), self.fotografia(vazios=("ssh_audit", "sshd_opcao"))):
                r = f(foto, self.cfg, None)
                self.assertEqual((r.id, r.veredito), (id_, "erro"), id_)

    def test_tipos_sem_campo_hostil(self):
        for tipo in TIPOS:
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [])


class TestItens(Ajuda):
    def test_ssh_01(self):
        for valor in ("no", "prohibit-password", "without-password"):
            self.assertEqual(self.v("SSH-01", self.ops(permitrootlogin=valor)), "passou")
        self.assertEqual(self.v("SSH-01", self.ops(permitrootlogin="yes")), "falhou")

    def test_ssh_02(self):
        self.assertEqual(self.v("SSH-02", self.ops(passwordauthentication="no",
                                                   kbdinteractiveauthentication="no")), "passou")
        self.assertEqual(self.v("SSH-02", self.ops(passwordauthentication="no")), "passou")
        self.assertEqual(self.v("SSH-02", self.ops(passwordauthentication="yes",
                                                   kbdinteractiveauthentication="no")), "falhou")
        self.assertEqual(self.v("SSH-02", self.ops(passwordauthentication="no",
                                                   challengeresponseauthentication="yes")), "falhou")
        self.assertEqual(self.v("SSH-02", self.ops(kbdinteractiveauthentication="no")), "erro")

    def test_ssh_03_04(self):
        self.assertEqual(self.v("SSH-03", self.ops(permitemptypasswords="no")), "passou")
        self.assertEqual(self.v("SSH-03", self.ops(permitemptypasswords="yes")), "falhou")
        self.assertEqual(self.v("SSH-04", self.ops(pubkeyauthentication="yes")), "passou")
        self.assertEqual(self.v("SSH-04", self.ops(pubkeyauthentication="no")), "falhou")

    def test_ssh_05_06(self):
        self.assertEqual(self.v("SSH-05", self.ops(maxauthtries="4")), "passou")
        self.assertEqual(self.v("SSH-05", self.ops(maxauthtries="6")), "falhou")
        self.assertEqual(self.v("SSH-05", self.ops(maxauthtries="x")), "falhou")
        self.assertEqual(self.v("SSH-06", self.ops(logingracetime="60")), "passou")
        self.assertEqual(self.v("SSH-06", self.ops(logingracetime="120")), "falhou")
        self.assertEqual(self.v("SSH-06", self.ops(logingracetime="0")), "falhou")

    def test_ssh_07(self):
        ok = dict(x11forwarding="no", permittunnel="no", gatewayports="no")
        self.assertEqual(self.v("SSH-07", self.ops(**ok)), "passou")
        r = ssh.verificar_ssh_07(self.ops(**{**ok, "x11forwarding": "yes"}), self.cfg, None)
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "x11forwarding yes"))
        self.assertEqual(self.v("SSH-07", self.ops(x11forwarding="no")), "erro")

    def test_ssh_08(self):
        self.assertEqual(self.v("SSH-08", self.ops(allowusers="admin", port="22")), "passou")
        self.assertEqual(self.v("SSH-08", self.ops(allowgroups="sshusers")), "passou")
        self.assertEqual(self.v("SSH-08", self.ops(port="22")), "falhou")
        self.assertEqual(self.v("SSH-08", self.ops()), "erro")

    def test_ssh_09(self):
        mf = self.op("authenticationmethods", "publickey,keyboard-interactive")
        um = self.op("authenticationmethods", "any")
        local = self.esc(22, "127.0.0.1", "loopback")
        publica = self.esc(22)
        self.assertEqual(self.v("SSH-09", self.fotografia(local, vazios=("sshd_opcao",))), "passou")
        self.assertEqual(self.v("SSH-09", self.fotografia(publica, mf)), "passou")
        self.assertEqual(self.v("SSH-09", self.fotografia(publica, um)), "falhou")
        self.assertEqual(self.v("SSH-09", self.fotografia(publica, vazios=("sshd_opcao",))), "falhou")
        self.assertEqual(self.v("SSH-09", self.fotografia(publica)), "erro")
        self.assertEqual(self.v("SSH-09", self.fotografia(self.esc(22, proto="udp"))), "passou")
        # porta real do serviço vem do ssh_servico, não do config
        servico = self.fato("ssh_servico", portas=[2222])
        self.assertEqual(self.v("SSH-09", self.fotografia(publica, servico)), "passou")
        self.assertEqual(self.v("SSH-09", self.fotografia(self.esc(2222), servico, um)), "falhou")
        estranho = self.fotografia(publica, um)
        object.__setattr__(estranho.um("escuta"), "dados", {"proto": "tcp"})
        self.assertEqual(ssh.verificar_ssh_09(estranho, self.cfg, None).detalhe, "dado fora do esperado")

    def test_ssh_10(self):
        def foto(**c):
            return self.fotografia(self.fato("ssh_audit", **c))
        vazio = dict(fracos_kex=[], fracos_chave=[], fracos_cifra=[], fracos_mac=[])
        self.assertEqual(self.v("SSH-10", foto(estado="ok", **vazio)), "passou")
        r = ssh.verificar_ssh_10(foto(estado="ok", **{**vazio, "fracos_mac": ["hmac-sha1"]}), self.cfg, None)
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "mac hmac-sha1 (1 no total)"))
        self.assertEqual(self.v("SSH-10", foto(estado="ausente", **vazio)), "nao_se_aplica")
        self.assertEqual(self.v("SSH-10", foto(estado="desligado", **vazio)), "nao_se_aplica")
        self.assertEqual(self.v("SSH-10", foto(estado="erro", **vazio)), "erro")
        self.assertEqual(self.v("SSH-10", self.fotografia(vazios=("ssh_audit",))), "erro")
