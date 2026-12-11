from __future__ import annotations

import json
from pathlib import Path

from guardiao import modelos
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import dpo
from tests.base import Base


class _Comum(Base):
    def escuta(self, porta=8080, endereco="0.0.0.0", alcance="todas", proto="tcp", **kw):
        return self.fato("escuta", chave_=f"{proto}/{endereco}/{porta}", proto=proto, endereco=endereco,
                         porta=porta, alcance=alcance, **kw)

    def base(self, *fatos):
        return Contexto(base={"escuta": {f.chave: dict(f.dados) for f in fatos}})

    def rodar(self, id_, foto, ctx=None):
        return dpo.DETECTORES[id_](foto, self.cfg, self.agora, ctx or Contexto())

    def conferir(self, evento, id_):
        item = modelos.do_catalogo("detectores", id_)
        self.assertEqual(evento.detector, id_)
        self.assertEqual(evento.gravidade, item["gravidade"])
        self.assertEqual(evento.entidade["tipo"], "porta")
        for acao in item["acoes"]:
            if item["alvos"].get(acao):
                self.assertTrue(modelos.montar_alvo(evento, acao))


class TestGeral(_Comum):
    def test_chaves_iguais_ao_catalogo(self):
        dados = json.loads(Path("guardiao/catalogo/detectores.json").read_text(encoding="utf-8"))
        self.assertEqual(set(dpo.DETECTORES), {x["id"] for x in dados["detectores"] if x["grupo"] == "DPO"})

    def test_sem_campo_hostil(self):
        self.assertEqual(modelos.tipo_de_fato("escuta")["hostis"], [])


class TestDpo01(_Comum):
    def test_dispara_porta_nova(self):
        foto = self.fotografia(self.escuta(8080, exe="/usr/bin/nc", unidade="x.service", pid=10),
                               self.escuta(8080, endereco="::"), self.escuta(22))
        ev = self.rodar("DPO-01", foto, self.base(self.escuta(80)))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DPO-01")
        self.assertEqual((ev[0].entidade["proto"], ev[0].entidade["porta"]), ("tcp", 8080))
        self.assertEqual(ev[0].resumo["enderecos"], ["0.0.0.0", "::"])
        self.assertEqual(ev[0].resumo["exe"], "/usr/bin/nc")
        self.assertEqual(modelos.montar_alvo(ev[0], "fechar_porta"), {"proto": "tcp", "porta": 8080})

    def test_na_base_nao_dispara(self):
        foto = self.fotografia(self.escuta(80, endereco="::"))
        self.assertEqual(self.rodar("DPO-01", foto, self.base(self.escuta(80))), [])

    def test_local_e_ssh_nao_disparam(self):
        foto = self.fotografia(self.escuta(9000, endereco="127.0.0.1", alcance="loopback"), self.escuta(22))
        self.assertEqual(self.rodar("DPO-01", foto, self.base()), [])

    def test_sem_base_e_nao_coletado(self):
        self.assertEqual(self.rodar("DPO-01", self.fotografia(self.escuta())), [])
        self.assertEqual(self.rodar("DPO-01", self.fotografia(), self.base()), [])

    def test_ordem_estavel(self):
        a, b = self.escuta(9001), self.escuta(9000, proto="udp")
        ev1 = self.rodar("DPO-01", self.fotografia(a, b), self.base())
        ev2 = self.rodar("DPO-01", self.fotografia(b, a), self.base())
        self.assertEqual([e.id for e in ev1], [e.id for e in ev2])
        self.assertEqual(len(ev1), 2)


class TestDpo02(_Comum):
    def test_dispara_local_virou_publico(self):
        antes = self.escuta(6379, endereco="127.0.0.1", alcance="loopback")
        ev = self.rodar("DPO-02", self.fotografia(self.escuta(6379)), self.base(antes))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DPO-02")
        self.assertEqual(ev[0].resumo["alcance_antes"], ["loopback"])

    def test_ja_publico_ou_novo_nao_dispara(self):
        foto = self.fotografia(self.escuta(80), self.escuta(81))
        self.assertEqual(self.rodar("DPO-02", foto, self.base(self.escuta(80, endereco="::"))), [])

    def test_continua_local_nao_dispara(self):
        antes = self.escuta(6379, endereco="127.0.0.1", alcance="loopback")
        self.assertEqual(self.rodar("DPO-02", self.fotografia(antes), self.base(antes)), [])

    def test_sem_base_e_nao_coletado(self):
        self.assertEqual(self.rodar("DPO-02", self.fotografia(self.escuta())), [])
        antes = self.escuta(6379, endereco="127.0.0.1", alcance="loopback")
        self.assertEqual(self.rodar("DPO-02", self.fotografia(vazios=("usuario",)), self.base(antes)), [])
