"""Testes do checklist PER (persistência)."""
from __future__ import annotations

import json

from guardiao import modelos, tempo
from guardiao.checklist import per
from tests.base import Base

CATEGORIA = "PER"
MARCA = "MARCA_HOSTIL_ZZ9"


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    def r(self, id_, foto, base=None):
        r = per.VERIFICACOES[id_](foto, self.cfg, base)
        self.assertEqual(r.id, id_)
        return r

    def v(self, id_, foto, base=None):
        return self.r(id_, foto, base).veredito

    def ag(self, n=1, comando="/usr/bin/backup.sh", **c):
        dados = dict(origem="cron_d", arquivo="/etc/cron.d/backup", usuario="root", comando=comando)
        dados.update(c)
        return self.fato("agendamento", chave_=f"{n:016x}", **dados)

    def un(self, nome="x.service", **c):
        dados = dict(nome=nome, caminho=f"/etc/systemd/system/{nome}", origem="etc", habilitada=True,
                     exec_start="/usr/bin/x", modo="0644", uid=0)
        dados.update(c)
        return self.fato("unidade_systemd", chave_=nome, **dados)

    def ini(self, caminho, **c):
        dados = dict(caminho=caminho, tamanho=0, executavel=False)
        dados.update(c)
        return self.fato("arquivo_inicializacao", chave_=caminho, **dados)

    def crit(self, caminho, tipo_="arquivo", **c):
        dados = dict(caminho=caminho, existe=True, papel="agendamento", modo="0644", uid=0, gid=0)
        dados.update(c)
        f = self.fato("arquivo_critico", chave_=caminho, **dados)
        return modelos.novo_fato("arquivo_critico", caminho, {**modelos.descongelar(f.dados), "tipo": tipo_},
                                 tempo.iso(self.agora))


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(per.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(per.CORRECOES), ids_da_categoria())
        for id_, c in per.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
            self.assertIn("aviso", c)

    def test_nao_coletado_e_erro(self):
        for id_, f in per.VERIFICACOES.items():
            r = f(self.fotografia(), self.cfg, None)
            self.assertEqual((r.id, r.veredito), (id_, "erro"), id_)

    def test_hostil_nao_vaza(self):
        foto = self.fotografia(self.ag(comando=f"/tmp/{MARCA} -x"),
                               self.un(exec_start=f"/dev/shm/{MARCA}"))
        self.assertIn("comando", modelos.tipo_de_fato("agendamento")["hostis"])
        self.assertIn("exec_start", modelos.tipo_de_fato("unidade_systemd")["hostis"])
        for id_ in ("PER-02", "PER-04"):
            r = self.r(id_, foto)
            self.assertEqual(r.veredito, "falhou", id_)
            for texto in (r.encontrado, r.esperado, r.detalhe):
                self.assertNotIn(MARCA, texto, id_)

    def test_pasta_temporaria(self):
        for sim in ("/tmp/x", "cd /tmp && ./a", "bash -c '/dev/shm/a'", "/var/tmp/.k;", "x=/tmp/y", "/tmp"):
            self.assertTrue(per.tem_pasta_temporaria(sim), sim)
        for nao in ("/usr/bin/tmpwatch", "/home/a/tmp/x", "/srv/tmpfiles", None, ""):
            self.assertFalse(per.tem_pasta_temporaria(nao), nao)


class TestItens(Ajuda):
    def test_per_01(self):
        ok = self.fotografia(self.crit("/etc/crontab"), self.crit("/etc/cron.d", "pasta", modo="0755"),
                             self.crit("/var/spool/cron/crontabs", "pasta", modo="1730", gid=105))
        self.assertEqual(self.v("PER-01", ok), "passou")
        self.assertEqual(self.v("PER-01", self.fotografia(self.crit("/etc/crontab", modo="0666"))), "falhou")
        self.assertEqual(self.v("PER-01", self.fotografia(self.crit("/var/spool/cron/crontabs", "pasta",
                                                                    modo="1733"))), "falhou")
        self.assertEqual(self.v("PER-01", self.fotografia(vazios=("arquivo_critico",))), "erro")

    def test_per_02(self):
        self.assertEqual(self.v("PER-02", self.fotografia(self.ag())), "passou")
        self.assertEqual(self.v("PER-02", self.fotografia(self.ag(origem="cron_periodico", comando=None))), "passou")
        self.assertEqual(self.v("PER-02", self.fotografia(vazios=("agendamento",))), "passou")
        self.assertEqual(self.v("PER-02", self.fotografia(self.ag(), self.ag(2, "curl x|sh; /tmp/a"))), "falhou")
        self.assertEqual(self.v("PER-02", self.fotografia()), "erro")

    def test_per_03(self):
        self.assertEqual(self.v("PER-03", self.fotografia(self.un())), "passou")
        self.assertEqual(self.v("PER-03", self.fotografia(self.un(modo=None, uid=None))), "passou")
        self.assertEqual(self.v("PER-03", self.fotografia(self.un(modo="0666"))), "falhou")
        self.assertEqual(self.v("PER-03", self.fotografia(self.un(uid=1000))), "falhou")
        self.assertEqual(self.v("PER-03", self.fotografia(vazios=("unidade_systemd",))), "nao_se_aplica")

    def test_per_04(self):
        self.assertEqual(self.v("PER-04", self.fotografia(self.un())), "passou")
        self.assertEqual(self.v("PER-04", self.fotografia(self.un(habilitada=False, exec_start="/tmp/a"))), "passou")
        self.assertEqual(self.v("PER-04", self.fotografia(self.un(exec_start="/var/tmp/a"))), "falhou")
        self.assertEqual(self.v("PER-04", self.fotografia()), "erro")

    def test_per_05(self):
        c = "/etc/ld.so.preload"
        self.assertEqual(self.v("PER-05", self.fotografia(vazios=("arquivo_inicializacao",))), "passou")
        self.assertEqual(self.v("PER-05", self.fotografia(self.ini(c))), "passou")
        self.assertEqual(self.v("PER-05", self.fotografia(self.ini(c, tamanho=20))), "falhou")
        self.assertEqual(self.v("PER-05", self.fotografia()), "erro")

    def test_per_06(self):
        c = "/etc/rc.local"
        self.assertEqual(self.v("PER-06", self.fotografia(vazios=("arquivo_inicializacao",))), "passou")
        self.assertEqual(self.v("PER-06", self.fotografia(self.ini(c, tamanho=30))), "passou")
        self.assertEqual(self.v("PER-06", self.fotografia(self.ini(c, tamanho=30, executavel=True))), "falhou")
        self.assertEqual(self.v("PER-06", self.fotografia()), "erro")
