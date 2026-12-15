from __future__ import annotations

import json
from pathlib import Path

from guardiao import modelos
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import ddo
from tests.base import Base


class _Comum(Base):
    CONFIG = {"docker": {"privilegiados_permitidos": ["cadvisor"], "sock_permitido": ["portainer"]}}

    def setUp(self):
        super().setUp()
        self.n = 0

    def ct(self, nome="app", **kw):
        self.n += 1
        id_ = f"{self.n:012x}" + "a" * 52
        d = {"privilegiado": False, "capacidades": [], "modo_pid": "", "docker_sock": False, "montagens": [],
             "publicadas": [], "imagem": "nginx:latest"}
        d.update(kw)
        return self.fato("conteiner", chave_=id_[:12], id=id_, nome="/" + nome, **d)

    def base_de(self, *fatos):
        base = {"conteiner": {}}
        for f in fatos:
            base["conteiner"][f.chave] = modelos.descongelar(f.dados)
        return Contexto(base=base)

    def rodar(self, id_, foto, ctx=None):
        return ddo.DETECTORES[id_](foto, self.cfg, self.agora, ctx if ctx is not None else self.base_de())

    def conferir(self, evento, id_, entidade_tipo):
        item = modelos.do_catalogo("detectores", id_)
        self.assertEqual(evento.detector, id_)
        self.assertEqual(evento.gravidade, item["gravidade"])
        self.assertEqual(evento.entidade["tipo"], entidade_tipo)
        for acao in item["acoes"]:
            if item["alvos"].get(acao):
                self.assertTrue(modelos.montar_alvo(evento, acao))
        self.assertEqual(dict(evento.hostil), {})
        self.assertLessEqual(len(evento.fatos), 20)


class TestGeral(_Comum):
    def test_chaves_iguais_ao_catalogo(self):
        ids = {x["id"] for x in json.loads(Path("guardiao/catalogo/detectores.json").read_text(encoding="utf-8"))
               ["detectores"] if x["grupo"] == "DDO"}
        self.assertEqual(set(ddo.DETECTORES), ids)

    def test_nao_coletado_e_sem_base(self):
        perigoso = self.ct(privilegiado=True, docker_sock=True, publicadas=["tcp/0.0.0.0/8080"])
        for id_ in ddo.DETECTORES:
            self.assertEqual(self.rodar(id_, self.fotografia()), [])
            self.assertEqual(self.rodar(id_, self.fotografia(perigoso), Contexto()), [])
            self.assertEqual(self.rodar(id_, self.fotografia(perigoso), Contexto(base={"escuta": {}})), [])


class TestDdo01(_Comum):
    def test_dispara(self):
        a = self.ct("a", privilegiado=True)
        b = self.ct("b", capacidades=["sys_admin"], modo_pid="host")
        ev = self.rodar("DDO-01", self.fotografia(b, a, self.ct("limpo")))
        self.assertEqual(len(ev), 2)
        for e in ev:
            self.conferir(e, "DDO-01", "conteiner")
        por = {e.resumo["conteiner"]: e for e in ev}
        self.assertEqual(list(por["a"].resumo["motivos"]), ["privilegiado"])
        self.assertEqual(list(por["b"].resumo["motivos"]), ["capacidades", "pid_do_host"])

    def test_na_base_nao_dispara_nem_recriado(self):
        a = self.ct("a", privilegiado=True)
        recriado = self.ct("a", privilegiado=True)
        self.assertEqual(self.rodar("DDO-01", self.fotografia(a), self.base_de(a)), [])
        self.assertEqual(self.rodar("DDO-01", self.fotografia(recriado), self.base_de(a)), [])

    def test_ficou_privilegiado_dispara(self):
        antes = self.ct("a")
        agora_ = self.fato("conteiner", chave_=antes.chave, **{**modelos.descongelar(antes.dados), "privilegiado": True})
        self.assertEqual(len(self.rodar("DDO-01", self.fotografia(agora_), self.base_de(antes))), 1)

    def test_permitido_no_config(self):
        self.assertEqual(self.rodar("DDO-01", self.fotografia(self.ct("cadvisor", privilegiado=True))), [])

    def test_limpo(self):
        self.assertEqual(self.rodar("DDO-01", self.fotografia(vazios=("conteiner",))), [])


class TestDdo02(_Comum):
    def sock(self, nome="ci"):
        return self.ct(nome, docker_sock=True, montagens=["/var/run/docker.sock:/var/run/docker.sock:rw",
                                                          "/srv:/srv:ro"])

    def test_dispara(self):
        ev = self.rodar("DDO-02", self.fotografia(self.sock(), self.ct()))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DDO-02", "conteiner")
        self.assertEqual(len(ev[0].resumo["montagens"]), 1)
        self.assertEqual(ev[0].entidade["detalhe"], "ci")

    def test_na_base_nao_dispara(self):
        s = self.sock()
        self.assertEqual(self.rodar("DDO-02", self.fotografia(s), self.base_de(s)), [])
        self.assertEqual(self.rodar("DDO-02", self.fotografia(self.sock()), self.base_de(s)), [])

    def test_permitido_e_limpo(self):
        self.assertEqual(self.rodar("DDO-02", self.fotografia(self.sock("portainer"))), [])
        self.assertEqual(self.rodar("DDO-02", self.fotografia(vazios=("conteiner",))), [])


class TestDdo03(_Comum):
    def test_dispara(self):
        a = self.ct("a", publicadas=["tcp/0.0.0.0/8080", "tcp/127.0.0.1/9000", "udp/93.184.216.34/53",
                                     "lixo", "tcp/x/1", "tcp/0.0.0.0/99999"])
        b = self.ct("b", publicadas=["tcp//8080"])
        ev = self.rodar("DDO-03", self.fotografia(b, a))
        self.assertEqual(len(ev), 2)
        for e in ev:
            self.conferir(e, "DDO-03", "porta")
        self.assertEqual([(e.entidade["proto"], e.entidade["porta"]) for e in ev], [("udp", 53), ("tcp", 8080)])
        self.assertEqual(list(ev[1].resumo["conteineres"]), ["a", "b"])
        self.assertEqual(ev[1].resumo["porta"], 8080)

    def test_na_base_nao_dispara(self):
        velho = self.ct("a", publicadas=["tcp/0.0.0.0/80", "lixo"])
        novo = self.ct("z", publicadas=["tcp/0.0.0.0/80", "tcp/0.0.0.0/443"])
        ev = self.rodar("DDO-03", self.fotografia(novo), self.base_de(velho))
        self.assertEqual([e.entidade["porta"] for e in ev], [443])

    def test_limpo(self):
        self.assertEqual(self.rodar("DDO-03", self.fotografia(self.ct(publicadas=["tcp/127.0.0.1/5432"]))), [])
        self.assertEqual(self.rodar("DDO-03", self.fotografia(vazios=("conteiner",))), [])


class TestZonaIPv6(Base):
    def test_zona_nao_vira_ip(self):
        self.assertFalse(ddo._para_o_mundo("2600::1%$(id)"))
        self.assertFalse(ddo._para_o_mundo("fe80::1%$(id)"))
        self.assertFalse(ddo._para_o_mundo("2001:db8::%x;y/64"))
        self.assertTrue(ddo._para_o_mundo("2600::1"))
