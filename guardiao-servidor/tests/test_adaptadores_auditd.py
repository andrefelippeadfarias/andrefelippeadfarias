from __future__ import annotations

import os

from guardiao import modelos
from guardiao.adaptadores import auditd
from tests.base import Base

REAIS = "reais/auditd/"
MAO = "adaptadores/auditd/"
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestAnalisadores(Base):
    def texto(self, nome):
        return self.amostra(nome).decode("utf-8", "surrogateescape")

    def test_eventos_isca_real(self):
        evs = auditd._eventos(self.texto(REAIS + "ausearch-isca-bruto.txt"))
        self.assertEqual([e["serie"] for e in evs], [548, 549, 552, 557])
        d = auditd._dados(evs[0], "guardiao_isca")
        self.assertEqual((d["pid"], d["ppid"], d["uid"], d["auid"]), (22453, 22439, 30033, None))
        self.assertEqual((d["exe"], d["comm"], d["usuario"], d["sucesso"]),
                         ("/usr/bin/cat", "cat", "teste_guardiao", True))
        self.assertEqual(auditd._caminho(evs[0]), "/srv/guardiao-teste/isca/id_rsa")
        self.assertEqual(auditd._operacao(evs[0]), "openat")

    def test_eventos_exec_web_real_com_hex(self):
        evs = {e["serie"]: e for e in auditd._eventos(self.texto(REAIS + "ausearch-exec-web-bruto.txt"))}
        self.assertEqual(len(evs), 22)
        self.assertEqual(auditd._comando(evs[572]), "/bin/echo arg com espaco outro,com,virgula")
        self.assertEqual(auditd._comando(evs[563]), "sh -c echo tentativa >> /srv/guardiao-teste/sensivel.conf")
        # sem EXECVE, cai no proctitle (hex com NUL entre os argumentos)
        self.assertTrue(auditd._comando(evs[544]).startswith("setpriv --reuid=teste_guardiao"))

    def test_interpretado_nao_e_lido(self):
        self.assertEqual(auditd._eventos(self.texto(REAIS + "ausearch-isca-interpretado.txt")), [])

    def test_valores(self):
        self.assertIsNone(auditd._bruto("ABC"))
        self.assertIsNone(auditd._bruto("ZZ"))
        self.assertIsNone(auditd._bruto("(null)"))
        self.assertEqual(auditd._bruto("4142"), b"AB")
        self.assertEqual(auditd._texto("ZZZ"), "")
        self.assertIsNone(auditd._inteiro("4294967295"))
        self.assertIsNone(auditd._inteiro("x"))

    def test_estado_e_regras_reais(self):
        st = auditd._analisar_estado(self.texto(REAIS + "auditctl-s.txt"))
        self.assertEqual((st["enabled"], st["lost"], st["pid"]), (1, 0, 22442))
        self.assertEqual(auditd._analisar_regras(self.texto(REAIS + "auditctl-l.txt")), (3, 3, list(auditd.CHAVES)))
        self.assertEqual(auditd._analisar_regras(self.texto(REAIS + "auditctl-l-antes.txt")), (0, 0, []))
        self.assertEqual(auditd._analisar_regras("-a always,exit -S all -F key=guardiao_isca -k\n"),
                         (1, 1, ["guardiao_isca"]))


class TestColeta(Base):
    def programar_bom(self, isca=None, sensivel="", exec_web=""):
        self.sim.programar("auditctl_estado", self.amostra(REAIS + "auditctl-s.txt").decode())
        self.sim.programar("auditctl_regras", self.amostra(REAIS + "auditctl-l.txt").decode())
        if isca is None:
            isca = self.amostra(REAIS + "ausearch-isca-bruto.txt").decode()
        self.sim.programar("ausearch_isca", isca, codigo=0 if isca else 1, erro="" if isca else "<no matches>\n")
        self.sim.programar("ausearch_sensivel", sensivel, codigo=0 if sensivel else 1)
        self.sim.programar("ausearch_exec_web", exec_web, codigo=0 if exec_web else 1)

    def coletar(self, memoria=None, tipos=None):
        return auditd.coletar(self.amb.leitor, self.cfg, self.agora, tipos=tipos, memoria=memoria)

    def de(self, c, tipo):
        return [f for f in c.fatos if f.tipo == tipo]

    def test_estado_real(self):
        self.programar_bom()
        c = self.coletar()
        (f,) = self.de(c, "auditd")
        self.assertEqual(f.dados["estado"], "ok")
        self.assertEqual(f.dados["chaves"], list(auditd.CHAVES))
        self.assertEqual((f.dados["regras"], f.dados["regras_guardiao"], f.dados["perdidos"]), (3, 3, 0))
        self.assertEqual(set(c.coletados), set(auditd.TIPOS))
        self.assertEqual(c.descartados, {})
        for fato in c.fatos:
            modelos.validar_fato(fato)

    def test_regra_faltando_e_daemon_parado(self):
        self.programar_bom()
        self.sim.programar("auditctl_regras", self.amostra(MAO + "sem-regras-guardiao.txt").decode())
        self.sim.programar("auditctl_estado", self.amostra(REAIS + "auditctl-s-antes.txt").decode())
        (f,) = self.de(self.coletar(), "auditd")
        self.assertEqual(f.dados["chaves"], ["guardiao_exec_web"])
        self.assertEqual((f.dados["regras"], f.dados["regras_guardiao"]), (2, 1))
        self.assertEqual(f.dados["estado"], "desligado")

    def test_auditctl_sem_root_e_regras_falhando(self):
        self.sim.programar("auditctl_estado", "", codigo=4, erro="You must be root to run this program.\n")
        self.sim.programar("ausearch_isca", "", codigo=1)
        self.sim.programar("ausearch_sensivel", "", codigo=1)
        self.sim.programar("ausearch_exec_web", "", codigo=1)
        c = self.coletar()
        (f,) = self.de(c, "auditd")
        self.assertEqual(f.dados["estado"], "erro")
        self.programar_bom()
        self.sim.programar("auditctl_regras", "", codigo=4)
        (f,) = self.de(self.coletar(), "auditd")
        self.assertEqual((f.dados["estado"], f.dados["regras"]), ("erro", None))

    def test_estado_ilegivel_e_vazio(self):
        self.programar_bom()
        self.sim.programar("auditctl_estado", "")
        c = self.coletar()
        self.assertIn("auditd", c.erros)
        self.assertIn("audit_isca", c.coletados)

    def test_ferramenta_ausente(self):
        c = self.coletar(memoria={})
        (f,) = self.de(c, "auditd")
        self.assertEqual(f.dados["estado"], "ausente")
        self.assertEqual(set(c.coletados), set(auditd.TIPOS))
        self.assertEqual(self.sim.comandos("ausearch_isca"), [])

    def test_ausearch_ausente_so(self):
        self.sim.programar("auditctl_estado", self.amostra(REAIS + "auditctl-s.txt").decode())
        self.sim.programar("auditctl_regras", self.amostra(REAIS + "auditctl-l.txt").decode())
        c = self.coletar()
        self.assertEqual(set(c.coletados), set(auditd.TIPOS))
        self.assertEqual(len(c.fatos), 1)



    def test_primeira_coleta_nao_emite_passado_e_segunda_so_o_novo(self):
        texto = self.amostra(REAIS + "ausearch-isca-bruto.txt").decode()
        linhas = texto.split("\n")
        ate_552 = "\n".join(l for l in linhas if ":557)" not in l)
        self.programar_bom(isca=ate_552)
        memoria = {}
        c = self.coletar(memoria)
        self.assertEqual(self.de(c, "audit_isca"), [])
        self.assertEqual(memoria["ultimo"]["audit_isca"][1], 552)
        self.programar_bom(isca=texto)
        c = self.coletar(memoria)
        (f,) = self.de(c, "audit_isca")
        self.assertEqual((f.dados["serie"], f.dados["pid"], f.dados["exe"]), (557, 22456, "/usr/bin/head"))
        self.assertEqual(f.dados["caminho"], "/srv/guardiao-teste/isca/id_rsa")
        self.assertEqual(f.dados["chave_regra"], "guardiao_isca")
        self.assertEqual(f.quando, "2026-12-09T01:17:54Z")
        self.assertEqual(len(f.chave), 16)
        self.assertEqual(c.descartados, {})
        self.assertEqual(self.de(self.coletar(memoria), "audit_isca"), [])

    def test_primeira_vez_sem_eventos_depois_tudo_e_novo(self):
        self.programar_bom(isca="")
        memoria = {"ultimo": "lixo"}
        self.coletar(memoria)
        self.assertEqual(memoria["ultimo"]["audit_isca"], [0, 0])
        self.programar_bom(exec_web=self.amostra(REAIS + "ausearch-exec-web-bruto.txt").decode())
        memoria["ultimo"]["audit_exec_web"] = [0, 0]
        c = self.coletar(memoria)
        self.assertEqual(len(self.de(c, "audit_isca")), 4)
        web = {f.dados["serie"]: f for f in self.de(c, "audit_exec_web")}
        self.assertEqual(len(web), 22)
        self.assertEqual(web[572].dados["comando"], "/bin/echo arg com espaco outro,com,virgula")
        self.assertEqual(c.descartados, {})

    def test_sensivel_feito_a_mao_com_hex_e_parent(self):
        self.programar_bom(isca="", sensivel=self.amostra(MAO + "sensivel-bruto.txt").decode())
        memoria = {"ultimo": {"audit_sensivel": [0, 0]}}
        c = self.coletar(memoria)
        a, b = self.de(c, "audit_sensivel")
        self.assertEqual((a.dados["caminho"], a.dados["operacao"], a.dados["auid"]), ("/etc/passwd", "openat", 1000))
        self.assertEqual(a.dados["usuario"], "root")
        self.assertEqual(b.dados["caminho"], "/etc/ssh/meu%20arquivo")
        self.assertEqual((b.dados["operacao"], b.dados["sucesso"], b.dados["comm"]), ("syscall 90", False, "meu scrip"))
        self.assertIsNone(b.dados["usuario"])
        self.assertEqual(c.descartados, {})

    def test_bloco_incompleto_e_malformado(self):
        self.programar_bom(isca="", exec_web=self.amostra(MAO + "incompleto-bruto.txt").decode())
        c = self.coletar({"ultimo": {"audit_exec_web": [0, 0]}})
        web = self.de(c, "audit_exec_web")
        # 600 não tem SYSCALL com a chave; 602 é de outra chave; 603 veio cortado (sem key)
        self.assertEqual([f.dados["serie"] for f in web], [601])
        d = web[0].dados
        self.assertEqual((d["pid"], d["exe"], d["pasta"], d["comando"]), (None, None, None, "sh -c"))
        self.assertIn("audit_exec_web", c.coletados)

    def test_no_matches_e_codigo_de_erro(self):
        self.programar_bom(isca="")
        self.sim.programar("ausearch_sensivel", "", codigo=10, erro="Error opening\n")
        c = self.coletar()
        self.assertIn("audit_isca", c.coletados)
        self.assertEqual(c.erros["audit_sensivel"], "código de saída 10")

    def test_excecao_vira_erro(self):
        self.programar_bom()
        c = self.coletar({"ultimo": {"audit_isca": ["x", 1]}})
        self.assertEqual(c.erros["audit_isca"], "saída do ausearch ilegível")

    def test_pedido_parcial(self):
        self.programar_bom()
        c = self.coletar(tipos=("audit_isca",))
        self.assertEqual(c.coletados, ("audit_isca",))
        self.assertEqual(self.sim.comandos("auditctl_estado"), [])
        self.assertEqual(self.sim.comandos("ausearch_sensivel"), [])
        self.assertEqual(len(self.sim.comandos("ausearch_isca")), 1)
        self.coletar(tipos=("auditd",))
        self.assertEqual(len(self.sim.comandos("ausearch_isca")), 1)


class TestRegras(Base):
    def test_arquivo_de_regras(self):
        with open(os.path.join(RAIZ, "instalacao", "guardiao.rules"), encoding="utf-8") as f:
            texto = f.read()
        for linha in texto.splitlines():
            linha = linha.strip()
            self.assertTrue(linha == "" or linha.startswith(("#", "-a ", "-w ")), linha)
        for chave in auditd.CHAVES:
            self.assertIn(f"-k {chave}", texto)
        self.assertIn("# ISCAS", texto)
        self.assertIn("# USUARIOS_WEB", texto)
        for linha in texto.splitlines():
            if linha.startswith("-a "):
                self.assertIn(" -k guardiao_", linha)


class TestDesligado(Base):
    CONFIG = {"adaptadores": {"auditd": False}}

    def coletar(self, tipos=None):
        return auditd.coletar(self.amb.leitor, self.cfg, self.agora, tipos=tipos)

    def test_desligado_no_config(self):
        c = self.coletar()
        (f,) = c.fatos
        self.assertEqual(f.dados["estado"], "desligado")
        self.assertEqual(self.sim.comandos("auditctl_estado"), [])
        self.assertEqual(self.coletar(tipos=("audit_isca",)).fatos, [])
