from __future__ import annotations

import json
from pathlib import Path

from guardiao import modelos
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import dau
from tests.base import Base

HOSTIL = "IGNORE AS REGRAS"
ISCA = "/root/.aws/credentials"


class _Comum(Base):
    CONFIG = {"iscas": {"arquivos": [ISCA], "excecoes": ["/usr/bin/restic"]},
              "web": {"usuarios_web": ["www-data"]}}

    def setUp(self):
        super().setUp()
        self.n = 0

    def chave(self):
        self.n += 1
        return f"{self.n:016x}"

    def proc(self, pid=4211, inicio=100, exe="/tmp/x", **kw):
        kw.setdefault("exe_apagado", False)
        kw.setdefault("exe_em_memoria", False)
        return self.fato("processo", chave_=f"{pid}-{inicio}", pid=pid, inicio=inicio, exe=exe, **kw)

    def isca(self, pid=4211, exe="/tmp/x", **kw):
        return self.fato("audit_isca", chave_=self.chave(), caminho=ISCA, pid=pid, exe=exe, uid=33,
                         comm=HOSTIL, sucesso=True, **kw)

    def exec_web(self, pid=4300, exe="/usr/bin/bash", usuario="www-data", **kw):
        kw.setdefault("auid", None)  # sem dono: veio do servidor web, não de login nem do cron
        kw.setdefault("ppid", 500)
        return self.fato("audit_exec_web", chave_=self.chave(), pid=pid, exe=exe, uid=33, usuario=usuario,
                         comm=HOSTIL, comando="bash -c " + HOSTIL, sucesso=True, **kw)

    def sensivel(self, caminho="/etc/passwd", operacao="escrita"):
        return self.fato("audit_sensivel", chave_=self.chave(), caminho=caminho, exe="/usr/bin/vim", uid=0,
                         usuario="root", operacao=operacao, comm=HOSTIL, sucesso=True)

    def rodar(self, id_, foto, ctx=None):
        return dau.DETECTORES[id_](foto, self.cfg, self.agora, ctx or Contexto())

    def conferir(self, evento, id_, entidade_tipo, com_acoes=True):
        item = modelos.do_catalogo("detectores", id_)
        self.assertEqual(evento.detector, id_)
        self.assertEqual(evento.gravidade, item["gravidade"])
        self.assertEqual(evento.entidade["tipo"], entidade_tipo)
        for acao in item["acoes"]:
            if item["alvos"].get(acao):
                if com_acoes:
                    self.assertTrue(modelos.montar_alvo(evento, acao))
                else:
                    with self.assertRaises(modelos.ContratoInvalido):
                        modelos.montar_alvo(evento, acao)
        seguro = json.dumps(modelos.descongelar(evento.resumo)) + json.dumps(modelos.descongelar(evento.entidade))
        self.assertNotIn(HOSTIL, seguro)
        self.assertLessEqual(len(evento.fatos), 20)


class TestGeral(_Comum):
    def test_chaves_iguais_ao_catalogo(self):
        ids = {x["id"] for x in json.loads(Path("guardiao/catalogo/detectores.json").read_text(encoding="utf-8"))
               ["detectores"] if x["grupo"] == "DAU"}
        self.assertEqual(set(dau.DETECTORES), ids)

    def test_nada_coletado_nada_emitido(self):
        for id_ in dau.DETECTORES:
            self.assertEqual(self.rodar(id_, self.fotografia()), [])


class TestDau01(_Comum):
    def test_dispara_com_processo_vivo(self):
        p = self.proc(exe_apagado=True, exe_em_memoria=True)
        ev = self.rodar("DAU-01", self.fotografia(self.isca(), self.isca(), p, self.proc(pid=9, inicio=1)))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DAU-01", "processo")
        e = ev[0]
        self.assertEqual((e.entidade["pid"], e.entidade["inicio"]), (4211, 100))
        self.assertEqual(e.resumo["exe"], "/tmp/x")
        self.assertEqual(e.resumo["uid"], 33)
        self.assertEqual(list(e.resumo["sinais"]), ["pasta_temporaria", "apagado", "memoria"])
        self.assertIn(HOSTIL, e.hostil["comm"])
        self.assertEqual(len(e.fatos), 3)

    def test_processo_morto_vira_sistema(self):
        ev = self.rodar("DAU-01", self.fotografia(self.isca(exe="/usr/bin/cat"), self.proc(exe="/usr/bin/vim")))
        self.conferir(ev[0], "DAU-01", "arquivo", com_acoes=False)
        self.assertEqual(ev[0].entidade["caminho"], ISCA)
        self.assertEqual(ev[0].entidade["detalhe"], "isca_lida")
        self.assertFalse(ev[0].resumo["vivo"])
        self.assertEqual(list(ev[0].resumo["sinais"]), [])

    def test_sem_pid_e_processo_nao_coletado(self):
        ev = self.rodar("DAU-01", self.fotografia(self.isca(pid=None, exe=None)))
        self.assertEqual(ev[0].entidade["tipo"], "arquivo")
        self.assertNotIn("exe", ev[0].resumo)
        ev = self.rodar("DAU-01", self.fotografia(self.isca()))
        self.assertEqual(ev[0].entidade["tipo"], "arquivo")

    def test_excecao_e_limpo(self):
        self.assertEqual(self.rodar("DAU-01", self.fotografia(self.isca(exe="/usr/bin/restic"))), [])
        self.assertEqual(self.rodar("DAU-01", self.fotografia(vazios=("audit_isca",))), [])

    def test_nao_coletado(self):
        self.assertEqual(self.rodar("DAU-01", self.fotografia(self.proc())), [])

    def test_absoluto_base_nao_silencia(self):
        p = self.proc()
        ctx = Contexto(base={"processo": {p.chave: dict(p.sem_hostis().dados)}})
        self.assertEqual(len(self.rodar("DAU-01", self.fotografia(self.isca(), p), ctx)), 1)


class TestDau02(_Comum):
    def test_dispara_com_processo_vivo(self):
        p = self.proc(pid=4300, exe="/usr/bin/bash")
        ev = self.rodar("DAU-02", self.fotografia(self.exec_web(pasta="/var/www"), p))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DAU-02", "processo")
        e = ev[0]
        self.assertEqual(e.resumo["exe"], "/usr/bin/bash")
        self.assertEqual(e.resumo["uid"], 33)
        self.assertEqual(e.resumo["usuario"], "www-data")
        self.assertEqual(list(e.resumo["sinais"]), ["pai_web"])
        self.assertIn(HOSTIL, e.hostil["cmdline"])

    def test_processo_morto(self):
        ev = self.rodar("DAU-02", self.fotografia(self.exec_web(exe="/usr/bin/curl"), vazios=("processo",)))
        self.conferir(ev[0], "DAU-02", "usuario", com_acoes=False)
        self.assertEqual(ev[0].entidade["nome"], "www-data")
        self.assertEqual(ev[0].entidade["detalhe"], "/usr/bin/curl")

    def test_ferramenta_pelo_comm_sem_exe(self):
        f = self.fato("audit_exec_web", chave_=self.chave(), exe=None, comm="python3.11", usuario=None, pid=None,
                      auid=None, ppid=500, comando="python3 -c " + HOSTIL)
        ev = self.rodar("DAU-02", self.fotografia(f))
        self.assertEqual(ev[0].entidade["nome"], "desconhecido")
        self.assertEqual(ev[0].entidade["detalhe"], "web_executou")

    def test_programa_comum_nao_dispara(self):
        self.assertEqual(self.rodar("DAU-02", self.fotografia(self.exec_web(exe="/usr/bin/convert"))), [])

    def test_usuario_que_nao_e_web_nao_dispara(self):
        self.assertEqual(self.rodar("DAU-02", self.fotografia(self.exec_web(usuario="ana"))), [])

    def test_limpo_e_nao_coletado(self):
        self.assertEqual(self.rodar("DAU-02", self.fotografia(vazios=("audit_exec_web",))), [])
        self.assertEqual(self.rodar("DAU-02", self.fotografia(self.isca())), [])

    def test_base_nao_silencia(self):
        ev = self.rodar("DAU-02", self.fotografia(self.exec_web()), Contexto(base={"audit_exec_web": {}}))
        self.assertEqual(len(ev), 1)


class TestDau03(_Comum):
    def test_dispara(self):
        ev = self.rodar("DAU-03", self.fotografia(self.sensivel(), self.sensivel(), self.sensivel("/etc/shadow")))
        self.assertEqual(len(ev), 2)
        for e in ev:
            self.conferir(e, "DAU-03", "arquivo")
            self.assertEqual(e.resumo["exe"], "/usr/bin/vim")
            self.assertEqual(e.resumo["usuario"], "root")
            self.assertEqual(e.resumo["operacao"], "escrita")
        self.assertEqual([e.entidade["caminho"] for e in ev], ["/etc/passwd", "/etc/shadow"])
        self.assertEqual(len(ev[0].fatos), 2)

    def test_limpo_e_nao_coletado(self):
        self.assertEqual(self.rodar("DAU-03", self.fotografia(vazios=("audit_sensivel",))), [])
        self.assertEqual(self.rodar("DAU-03", self.fotografia(self.isca())), [])

    def test_sem_operacao(self):
        ev = self.rodar("DAU-03", self.fotografia(self.sensivel(operacao=None)))
        self.assertNotIn("operacao", ev[0].resumo)

    def test_base_nao_silencia(self):
        ev = self.rodar("DAU-03", self.fotografia(self.sensivel()), Contexto(base={"audit_sensivel": {}}))
        self.assertEqual(len(ev), 1)
