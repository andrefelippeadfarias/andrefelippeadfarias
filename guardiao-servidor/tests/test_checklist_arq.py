"""Testes do checklist ARQ (arquivos sensíveis)."""
from __future__ import annotations

import json

from guardiao import modelos, tempo
from guardiao.checklist import arq
from tests.base import Base

CATEGORIA = "ARQ"
TIPOS = ("arquivo_critico", "chave_servidor", "chave_autorizada", "usuario", "montagem", "suid",
         "pacote_alterado")


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    def v(self, id_, foto, base=None):
        r = arq.VERIFICACOES[id_](foto, self.cfg, base)
        self.assertEqual(r.id, id_)
        return r.veredito

    def crit(self, caminho, papel="contas", **c):
        tipo = c.pop("tipo", "arquivo")
        dados = dict(caminho=caminho, existe=True, papel=papel, modo="0644", uid=0, gid=0)
        dados.update(c)
        f = self.fato("arquivo_critico", chave_=caminho, **dados)
        return modelos.novo_fato("arquivo_critico", caminho, {**modelos.descongelar(f.dados), "tipo": tipo},
                                 tempo.iso(self.agora))


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(arq.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(arq.CORRECOES), ids_da_categoria())
        for id_, c in arq.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
            self.assertIn("aviso", c)
        for id_ in ("ARQ-01", "ARQ-02", "ARQ-03", "ARQ-04", "ARQ-06"):
            self.assertTrue(arq.CORRECOES[id_]["aviso"].strip(), id_)

    def test_nao_coletado_e_erro(self):
        for id_, f in arq.VERIFICACOES.items():
            r = f(self.fotografia(), self.cfg, None)
            self.assertEqual((r.id, r.veredito), (id_, "erro"), id_)

    def test_tipos_sem_campo_hostil(self):
        for tipo in TIPOS:
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [])

    def test_modo(self):
        self.assertEqual(arq.modo("0640"), 0o640)
        with self.assertRaises(TypeError):
            arq.modo(None)


class TestCriticos(Ajuda):
    def test_arq_01(self):
        ok = self.fotografia(self.crit("/etc/passwd"), self.crit("/etc/group"))
        self.assertEqual(self.v("ARQ-01", ok), "passou")
        self.assertEqual(self.v("ARQ-01", self.fotografia(self.crit("/etc/passwd", modo="0666"))), "falhou")
        self.assertEqual(self.v("ARQ-01", self.fotografia(self.crit("/etc/passwd", uid=1000))), "falhou")
        self.assertEqual(self.v("ARQ-01", self.fotografia(self.crit("/etc/passwd", modo=None))), "erro")
        self.assertEqual(self.v("ARQ-01", self.fotografia(self.crit("/etc/hosts"))), "erro")
        self.assertEqual(self.v("ARQ-01", self.fotografia(vazios=("arquivo_critico",))), "erro")
        self.assertEqual(self.v("ARQ-01", self.fotografia(self.crit("/etc/passwd", existe=False, modo=None))),
                         "nao_se_aplica")

    def test_arq_02(self):
        self.assertEqual(self.v("ARQ-02", self.fotografia(self.crit("/etc/shadow", modo="0640", gid=42))), "passou")
        self.assertEqual(self.v("ARQ-02", self.fotografia(self.crit("/etc/shadow", modo="0644"))), "falhou")
        self.assertEqual(self.v("ARQ-02", self.fotografia(vazios=("arquivo_critico",))), "erro")

    def test_arq_03(self):
        ok = self.fotografia(self.crit("/etc/sudoers", "sudo", modo="0440"),
                             self.crit("/etc/sudoers.d", "sudo", tipo="pasta", modo="0750"))
        self.assertEqual(self.v("ARQ-03", ok), "passou")
        self.assertEqual(self.v("ARQ-03", self.fotografia(self.crit("/etc/sudoers", "sudo", modo="0640"))), "falhou")
        self.assertEqual(self.v("ARQ-03", self.fotografia(self.crit("/etc/sudoers", "sudo", modo="0440",
                                                                    gid=5))), "falhou")
        self.assertEqual(self.v("ARQ-03", self.fotografia(self.crit("/etc/sudoers", "sudo", modo="0440",
                                                                    gid=None))), "erro")

    def test_arq_04(self):
        self.assertEqual(self.v("ARQ-04", self.fotografia(self.crit("/etc/ssh/sshd_config", "ssh"))), "passou")
        self.assertEqual(self.v("ARQ-04", self.fotografia(self.crit("/etc/ssh/sshd_config.d", "ssh", tipo="pasta",
                                                                    modo="0777"))), "falhou")
        self.assertEqual(self.v("ARQ-04", self.fotografia(vazios=("arquivo_critico",))), "erro")


class TestOutros(Ajuda):
    def chs(self, **c):
        dados = dict(caminho="/etc/ssh/ssh_host_ed25519_key", modo="0600", uid=0, gid=0)
        dados.update(c)
        return self.fato("chave_servidor", chave_=dados["caminho"], **dados)

    def test_arq_05(self):
        self.assertEqual(self.v("ARQ-05", self.fotografia(self.chs())), "passou")
        self.assertEqual(self.v("ARQ-05", self.fotografia(self.chs(modo="0644"))), "falhou")
        self.assertEqual(self.v("ARQ-05", self.fotografia(self.chs(uid=1000))), "falhou")
        self.assertEqual(self.v("ARQ-05", self.fotografia(vazios=("chave_servidor",))), "nao_se_aplica")

    def chave(self, n=1, **c):
        dados = dict(usuario="ana", arquivo="/home/ana/.ssh/authorized_keys", impressao="SHA256:" + "a" * 43,
                     modo="0600", dono_uid=1000)
        dados.update(c)
        return self.fato("chave_autorizada", chave_=f"{dados['usuario']}/{n}", **dados)

    def usr(self):
        return self.fato("usuario", chave_="ana", nome="ana", uid=1000)

    def test_arq_06(self):
        self.assertEqual(self.v("ARQ-06", self.fotografia(self.chave(), self.usr())), "passou")
        self.assertEqual(self.v("ARQ-06", self.fotografia(self.chave(dono_uid=0), self.usr())), "passou")
        self.assertEqual(self.v("ARQ-06", self.fotografia(self.chave(dono_uid=1001), self.usr())), "falhou")
        ruim = self.fotografia(self.chave(1, modo="0666"), self.chave(2, modo="0666"), self.usr())
        self.assertEqual(self.v("ARQ-06", ruim), "falhou")
        self.assertEqual(self.v("ARQ-06", self.fotografia(self.chave())), "erro")
        self.assertEqual(self.v("ARQ-06", self.fotografia(self.usr(), vazios=("chave_autorizada",))),
                         "nao_se_aplica")
        self.assertEqual(self.v("ARQ-06", self.fotografia(self.chave(modo="0777"), self.usr())), "falhou")

    def mnt(self, caminho="/tmp", **c):
        dados = dict(caminho=caminho, nosuid=True, nodev=True)
        dados.update(c)
        return self.fato("montagem", chave_=caminho, **dados)

    def test_arq_07(self):
        self.assertEqual(self.v("ARQ-07", self.fotografia(self.mnt(), self.mnt("/dev/shm"))), "passou")
        self.assertEqual(self.v("ARQ-07", self.fotografia(self.mnt(), self.mnt("/dev/shm", nodev=False))), "falhou")
        self.assertEqual(self.v("ARQ-07", self.fotografia(vazios=("montagem",))), "erro")

    def sd(self, caminho="/usr/bin/sudo", **c):
        return self.fato("suid", chave_=caminho, caminho=caminho, **{"de_pacote": True, **c})

    def test_arq_08(self):
        self.assertEqual(self.v("ARQ-08", self.fotografia(self.sd())), "passou")
        self.assertEqual(self.v("ARQ-08", self.fotografia(vazios=("suid",))), "passou")
        self.assertEqual(self.v("ARQ-08", self.fotografia(self.sd(), self.sd("/tmp/x", de_pacote=False))), "falhou")
        self.assertEqual(self.v("ARQ-08", self.fotografia(self.sd(de_pacote=None))), "erro")

    def test_arq_09(self):
        alt = self.fato("pacote_alterado", chave_="/usr/bin/ls", caminho="/usr/bin/ls", soma_difere=True)
        sem = self.fato("pacote_alterado", chave_="/usr/bin/ls", caminho="/usr/bin/ls", soma_difere=False)
        self.assertEqual(self.v("ARQ-09", self.fotografia(vazios=("pacote_alterado",))), "passou")
        self.assertEqual(self.v("ARQ-09", self.fotografia(sem)), "passou")
        self.assertEqual(self.v("ARQ-09", self.fotografia(alt)), "falhou")
        self.assertEqual(self.v("ARQ-09", self.fotografia()), "erro")
