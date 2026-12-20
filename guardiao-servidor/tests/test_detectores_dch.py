from __future__ import annotations

import json
from pathlib import Path

from guardiao import modelos
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import dch
from tests.base import Base

IMP = "SHA256:" + "A" * 43


class _Comum(Base):
    def chave(self, usuario="ana", impressao=IMP):
        base = self.fato("chave_autorizada", chave_=f"{usuario}/{impressao}", usuario=usuario, impressao=impressao,
                         arquivo=f"/home/{usuario}/.ssh/authorized_keys", opcoes=["from"])
        # o campo 'tipo' colide com o argumento de self.fato: monta direto
        return modelos.novo_fato("chave_autorizada", base.chave, dict(base.dados, tipo="ssh-ed25519"), base.quando)

    def opcao(self, nome, valor):
        return self.fato("sshd_opcao", chave_=nome, nome=nome, valor=valor, valores=[valor])

    def servico(self, portas=(22,)):
        return self.fato("ssh_servico", chave_="ssh_servico", portas=list(portas))

    def base(self, *fatos, vazios=()):
        b = {t: {} for t in vazios}
        for f in fatos:
            b.setdefault(f.tipo, {})[f.chave] = dict(f.dados)
        return Contexto(base=b)

    def rodar(self, id_, foto, ctx=None):
        return dch.DETECTORES[id_](foto, self.cfg, self.agora, ctx or Contexto())

    def conferir(self, evento, id_, entidade):
        item = modelos.do_catalogo("detectores", id_)
        self.assertEqual(evento.detector, id_)
        self.assertIn(evento.gravidade, ("media", "alta") if id_ == "DCH-02" else (item["gravidade"],))
        self.assertEqual(evento.entidade["tipo"], entidade)
        for acao in item["acoes"]:
            if item["alvos"].get(acao):
                self.assertTrue(modelos.montar_alvo(evento, acao))


class TestGeral(_Comum):
    def test_chaves_iguais_ao_catalogo(self):
        dados = json.loads(Path("guardiao/catalogo/detectores.json").read_text(encoding="utf-8"))
        self.assertEqual(set(dch.DETECTORES), {x["id"] for x in dados["detectores"] if x["grupo"] == "DCH"})

    def test_tipos_lidos_sem_hostis(self):
        for tipo in ("chave_autorizada", "sshd_opcao", "ssh_servico"):
            self.assertEqual(modelos.tipo_de_fato(tipo)["hostis"], [])


class TestDch01(_Comum):
    def test_dispara_chave_nova(self):
        nova = self.chave("bia", "SHA256:" + "B" * 43)
        ev = self.rodar("DCH-01", self.fotografia(self.chave(), nova), self.base(self.chave()))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DCH-01", "usuario")
        self.assertEqual(ev[0].entidade["detalhe"], nova.dados["impressao"])
        self.assertEqual(ev[0].resumo["opcoes"], ["from"])

    def test_sem_base_na_base_nao_coletado(self):
        self.assertEqual(self.rodar("DCH-01", self.fotografia(self.chave())), [])
        self.assertEqual(self.rodar("DCH-01", self.fotografia(self.chave()), self.base(self.chave())), [])
        self.assertEqual(self.rodar("DCH-01", self.fotografia(), self.base(self.chave())), [])


class TestDch02(_Comum):
    def test_enfraquece_e_alta(self):
        ctx = self.base(self.opcao("passwordauthentication", "no"), self.opcao("permitrootlogin", "no"))
        foto = self.fotografia(self.opcao("passwordauthentication", "yes"),
                               self.opcao("permitrootlogin", "prohibit-password"))
        ev = self.rodar("DCH-02", foto, ctx)
        self.assertEqual([(e.entidade["detalhe"], e.gravidade) for e in ev],
                         [("passwordauthentication", "alta"), ("permitrootlogin", "alta")])
        self.conferir(ev[0], "DCH-02", "servico")
        self.assertEqual(ev[0].resumo["antes"], "no")

    def test_mudanca_comum_nova_e_sumida(self):
        ctx = self.base(self.opcao("x11forwarding", "no"), self.opcao("maxauthtries", "3"))
        foto = self.fotografia(self.opcao("x11forwarding", "yes"), self.opcao("permitrootlogin", "no"))
        ev = self.rodar("DCH-02", foto, ctx)
        self.assertEqual([(e.entidade["detalhe"], e.gravidade) for e in ev],
                         [("maxauthtries", "media"), ("permitrootlogin", "media"), ("x11forwarding", "media")])

    def test_root_yes_e_alta(self):
        ev = self.rodar("DCH-02", self.fotografia(self.opcao("permitrootlogin", "yes")),
                        self.base(self.opcao("permitrootlogin", "prohibit-password")))
        self.assertEqual(ev[0].gravidade, "alta")

    def test_portas(self):
        ev = self.rodar("DCH-02", self.fotografia(self.servico((22, 2222))), self.base(self.servico()))
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0].resumo["portas"], [22, 2222])
        self.assertEqual(self.rodar("DCH-02", self.fotografia(self.servico()), self.base(self.servico())), [])
        self.assertEqual(self.rodar("DCH-02", self.fotografia(vazios=("ssh_servico",)),
                                    self.base(self.servico())), [])

    def test_sem_base_igual_e_nao_coletado(self):
        o = self.opcao("passwordauthentication", "yes")
        self.assertEqual(self.rodar("DCH-02", self.fotografia(o)), [])
        self.assertEqual(self.rodar("DCH-02", self.fotografia(o), self.base(o)), [])
        # tipo não coletado nunca vira "sumiu"
        self.assertEqual(self.rodar("DCH-02", self.fotografia(vazios=("usuario",)), self.base(o)), [])
