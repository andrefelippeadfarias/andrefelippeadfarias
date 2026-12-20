from __future__ import annotations

import json
from pathlib import Path

from guardiao import modelos
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import dco
from tests.base import Base


class _Comum(Base):
    def conta(self, nome="ana", uid=1000, de_sistema=False, shell_de_login=True, senha_estado="definida"):
        return self.fato("usuario", chave_=nome, nome=nome, uid=uid, de_sistema=de_sistema,
                         shell_de_login=shell_de_login, senha_estado=senha_estado,
                         shell="/bin/bash" if shell_de_login else "/usr/sbin/nologin")

    def grupo(self, nome="sudo", membros=("ana",)):
        return self.fato("grupo_privilegiado", chave_=nome, nome=nome, membros=list(membros))

    def regra(self, quem="ana", chave="a" * 16):
        return self.fato("sudo_regra", chave_=chave, quem=quem, arquivo="/etc/sudoers.d/x", linha=1,
                         comandos="ALL", nopasswd=True, tudo=True)

    def base(self, *fatos, vazios=()):
        b = {t: {} for t in vazios}
        for f in fatos:
            b.setdefault(f.tipo, {})[f.chave] = dict(f.dados)
        return Contexto(base=b)

    def rodar(self, id_, foto, ctx=None):
        return dco.DETECTORES[id_](foto, self.cfg, self.agora, ctx or Contexto())

    def conferir(self, evento, id_):
        item = modelos.do_catalogo("detectores", id_)
        self.assertEqual(evento.detector, id_)
        self.assertEqual(evento.gravidade, item["gravidade"])
        self.assertEqual(evento.entidade["tipo"], "usuario")
        for acao in item["acoes"]:
            if item["alvos"].get(acao):
                self.assertTrue(modelos.montar_alvo(evento, acao))


class TestGeral(_Comum):
    def test_chaves_iguais_ao_catalogo(self):
        dados = json.loads(Path("guardiao/catalogo/detectores.json").read_text(encoding="utf-8"))
        self.assertEqual(set(dco.DETECTORES), {x["id"] for x in dados["detectores"] if x["grupo"] == "DCO"})

    def test_tipos_lidos_sem_hostis(self):
        for tipo in ("usuario", "grupo_privilegiado", "sudo_regra"):
            self.assertEqual(modelos.tipo_de_fato(tipo)["hostis"], [])

    def test_nao_coletado(self):
        ctx = self.base(vazios=("usuario", "grupo_privilegiado", "sudo_regra"))
        for id_ in dco.DETECTORES:
            self.assertEqual(self.rodar(id_, self.fotografia(), ctx), [])


class TestDco01(_Comum):
    def test_dispara_conta_nova(self):
        ev = self.rodar("DCO-01", self.fotografia(self.conta(), self.conta("bia", 1001)), self.base(self.conta()))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DCO-01")
        self.assertEqual(ev[0].entidade["nome"], "bia")
        self.assertEqual(ev[0].resumo["uid"], 1001)

    def test_sem_base_ou_limpo(self):
        self.assertEqual(self.rodar("DCO-01", self.fotografia(self.conta())), [])
        self.assertEqual(self.rodar("DCO-01", self.fotografia(self.conta()), self.base(self.conta())), [])


class TestDco02(_Comum):
    def test_dispara_mesmo_com_base(self):
        toor = self.conta("toor", 0)
        ev = self.rodar("DCO-02", self.fotografia(self.conta("root", 0, True), toor), self.base(toor))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DCO-02")
        self.assertEqual(ev[0].gravidade, "critica")
        self.assertEqual(ev[0].entidade["nome"], "toor")

    def test_limpo(self):
        self.assertEqual(self.rodar("DCO-02", self.fotografia(self.conta("root", 0, True), self.conta())), [])


class TestDco03(_Comum):
    def test_dispara_membro_novo(self):
        ctx = self.base(self.grupo(membros=("ana",)))
        ev = self.rodar("DCO-03", self.fotografia(self.grupo(membros=("ana", "bia")), self.grupo("docker", ("ana",))),
                        ctx)
        self.assertEqual([(e.entidade["nome"], e.entidade["detalhe"]) for e in ev], [("ana", "docker"), ("bia", "sudo")])
        self.conferir(ev[0], "DCO-03")

    def test_dispara_regra_nova(self):
        ctx = self.base(self.regra(), vazios=("sudo_regra",))
        ev = self.rodar("DCO-03", self.fotografia(self.regra(), self.regra("bia", "b" * 16)), ctx)
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0].entidade["nome"], "bia")
        self.assertEqual(ev[0].entidade["detalhe"], "b" * 16)
        self.assertTrue(ev[0].resumo["nopasswd"])

    def test_sem_base_e_na_base(self):
        foto = self.fotografia(self.grupo(), self.regra())
        self.assertEqual(self.rodar("DCO-03", foto), [])
        self.assertEqual(self.rodar("DCO-03", foto, self.base(self.grupo(), self.regra())), [])

    def test_so_um_tipo_coletado(self):
        ctx = self.base(vazios=("grupo_privilegiado", "sudo_regra"))
        ev = self.rodar("DCO-03", self.fotografia(self.regra()), ctx)
        self.assertEqual(len(ev), 1)


class TestDco04(_Comum):
    def test_dispara_shell_ou_senha(self):
        antes = [self.conta("www-data", 33, True, False, "travada"), self.conta("mail", 8, True, False, "travada")]
        agora = [self.conta("www-data", 33, True, True, "travada"), self.conta("mail", 8, True, False, "definida")]
        ev = self.rodar("DCO-04", self.fotografia(*agora), self.base(*antes))
        self.assertEqual([e.entidade["nome"] for e in ev], ["mail", "www-data"])
        self.conferir(ev[0], "DCO-04")
        self.assertTrue(ev[0].resumo["ganhou_senha"])
        self.assertTrue(ev[1].resumo["ganhou_shell"])

    def test_nao_dispara(self):
        antes = [self.conta("www-data", 33, True, True, "travada"), self.conta("root", 0, True, True, "travada"),
                 self.conta("ana", 1000, False, False, "travada"), self.conta("bin", 2, True, False, "travada")]
        agora = [self.conta("www-data", 33, True, False, "travada"), self.conta("root", 0, True, True, "definida"),
                 self.conta("ana", 1000, False, True, "definida"), self.conta("bin", 2, True, False, "desconhecido")]
        self.assertEqual(self.rodar("DCO-04", self.fotografia(*agora), self.base(*antes)), [])

    def test_sem_base_e_conta_nova(self):
        foto = self.fotografia(self.conta("www-data", 33, True, True))
        self.assertEqual(self.rodar("DCO-04", foto), [])
        self.assertEqual(self.rodar("DCO-04", foto, self.base(vazios=("usuario",))), [])
