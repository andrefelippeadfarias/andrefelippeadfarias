from __future__ import annotations

from unittest import mock

from guardiao import modelos
from guardiao.coletores import contas
from tests.base import Base

PASTA = "coletores/contas/"


class TestContas(Base):
    def _arquivos(self, shadow=True):
        for nome in ("passwd", "group", "sudoers"):
            self.sim.arquivo(f"/etc/{nome}", self.amostra(PASTA + nome))
        if shadow:
            self.sim.arquivo("/etc/shadow", self.amostra(PASTA + "shadow"), modo=0o640)
        self.sim.arquivo("/etc/sudoers.d/90-andre", self.amostra(PASTA + "sudoers.d-90-andre"), modo=0o440)
        self.sim.arquivo("/etc/sudoers.d/README", "andre2 ALL=(ALL) ALL\n")
        self.sim.arquivo("/etc/sudoers.d/x.dpkg-old", "andre4 ALL=(ALL) ALL\n")
        self.sim.arquivo("/etc/sudoers.d/copia~", "andre3 ALL=(ALL) ALL\n")
        self.sim.pasta("/home/andre", 0o750)

    def coletar(self, **kw):
        return contas.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def _por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def test_tudo(self):
        self._arquivos()
        self.sim.arquivo("/etc/login.defs", "# x\nUID_MIN\t\t\t 1000\n")
        c = self.coletar()
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        u = self._por(c, "usuario")
        self.assertEqual(set(u), {"root", "daemon", "andre", "deploy", "nobody", "semhome"})
        self.assertEqual((u["root"]["senha_estado"], u["root"]["de_sistema"]), ("travada", True))
        self.assertEqual((u["andre"]["senha_estado"], u["andre"]["senha_algoritmo"], u["andre"]["senha_dias"]),
                         ("definida", "yescrypt", 20796 - 20400))
        self.assertEqual(u["andre"]["home_modo"], "0750")
        self.assertFalse(u["andre"]["de_sistema"])
        self.assertTrue(u["andre"]["shell_de_login"])
        self.assertFalse(u["daemon"]["shell_de_login"])
        self.assertEqual(u["deploy"]["senha_estado"], "vazia")
        self.assertIsNone(u["deploy"]["home_modo"])
        self.assertEqual(u["nobody"]["senha_estado"], "desconhecido")
        self.assertTrue(u["nobody"]["de_sistema"])
        self.assertIsNone(u["semhome"]["home"])
        self.assertEqual((u["semhome"]["shell"], u["semhome"]["shell_de_login"]), ("/bin/sh", True))
        texto = repr([f.dados for f in c.fatos])
        self.assertNotIn("NAO-E-UM-HASH", texto)
        g = self._por(c, "grupo_privilegiado")
        self.assertEqual(set(g), {"root", "adm", "sudo", "docker"})
        self.assertEqual(g["sudo"]["membros"], ["andre", "semhome"])
        self.assertEqual(g["root"]["membros"], ["root"])
        self.assertEqual(g["docker"]["membros"], [])
        s = sorted(self._por(c, "sudo_regra").values(), key=lambda d: (d["arquivo"], d["linha"]))
        self.assertEqual([(d["quem"], d["linha"]) for d in s], [("root", 6), ("%sudo", 7), ("deploy", 8), ("andre", 1), ("andre2", 1)])
        deploy = s[2]
        self.assertEqual((deploy["como"], deploy["nopasswd"], deploy["tudo"]), ("root", True, False))
        self.assertIn("reload nginx", deploy["comandos"])
        self.assertEqual((s[3]["nopasswd"], s[3]["tudo"]), (True, True))
        self.assertEqual((s[0]["nopasswd"], s[0]["tudo"], s[0]["como"]), (False, True, "ALL:ALL"))
        self.assertEqual(len(self.sim.comandos("who")), 0)

    def test_sem_shadow_nem_login_defs(self):
        self._arquivos(shadow=False)
        c = self.coletar(tipos=("usuario",))
        u = self._por(c, "usuario")
        self.assertEqual({d["senha_estado"] for d in u.values()}, {"desconhecido"})
        self.assertEqual(c.coletados, ("usuario",))

    def test_uid_min_do_login_defs(self):
        self._arquivos()
        self.sim.arquivo("/etc/login.defs", "UID_MIN 1001\n")
        self.assertTrue(self._por(self.coletar(), "usuario")["andre"]["de_sistema"])
        self.sim.arquivo("/etc/login.defs", "UID_MIN abc\n")
        self.assertFalse(self._por(self.coletar(), "usuario")["andre"]["de_sistema"])

    def test_arquivos_ausentes(self):
        c = self.coletar()
        self.assertEqual(set(c.erros), set(contas.TIPOS))
        self.assertEqual(c.fatos, [])

    def test_vazios(self):
        for nome in ("passwd", "group", "sudoers"):
            self.sim.arquivo(f"/etc/{nome}", "")
        c = self.coletar()
        self.assertEqual((c.fatos, c.erros), ([], {}))
        self.assertEqual(c.coletados, contas.TIPOS)

    def test_sudoers_d_demais(self):
        self._arquivos()
        with mock.patch.object(contas, "MAX_SUDOERS_D", 1):
            c = self.coletar(tipos=("sudo_regra",))
        self.assertEqual(c.erros, {"sudo_regra": "falha ao ler o sudoers"})

    def test_sudoers_malformado_e_truncado(self):
        self.sim.arquivo("/etc/sudoers", "x = (sem fim\nso =\nfulano ALL=(ALL) NOPASSWD:\nbeltrano ALL=/bin/ls \\")
        c = self.coletar(tipos=("sudo_regra",))
        s = list(self._por(c, "sudo_regra").values())
        self.assertEqual([(d["quem"], d["comandos"], d["como"]) for d in s], [("beltrano", "/bin/ls", None)])

    def test_regra_repetida_nao_duplica(self):
        self.sim.arquivo("/etc/sudoers", "a ALL=ALL\na ALL=ALL\n")
        self.assertEqual(len(self.coletar(tipos=("sudo_regra",)).fatos), 1)

    def test_shadow_estranho(self):
        senhas = contas._analisar_shadow("a:$6$x:abc\nb:$1$x:\nc:abcdefghijklm:1\nd:$9$x:1\ncurta\n")
        self.assertEqual(senhas["a"], ("definida", "sha512", None))
        self.assertEqual(senhas["b"], ("definida", "md5", None))
        self.assertEqual(senhas["c"][1], "des")
        self.assertEqual(senhas["d"][1], "outro")
        self.assertNotIn("curta", senhas)

    def test_pedido_parcial(self):
        self._arquivos()
        c = self.coletar(tipos=("grupo_privilegiado",))
        self.assertEqual(c.coletados, ("grupo_privilegiado",))
        self.assertEqual({f.tipo for f in c.fatos}, {"grupo_privilegiado"})
        for f in c.fatos:
            modelos.validar_fato(f)
