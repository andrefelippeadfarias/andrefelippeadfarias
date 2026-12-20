from __future__ import annotations

from guardiao import higiene, modelos
from guardiao.adaptadores import wpcli
from tests.base import Base

R = "reais/wp-cli/"
M = "adaptadores/wpcli/"
SITE = "/var/www/loja"
SITE2 = "/var/www/blog"


class TestAnalisadores(Base):
    def test_texto_sem_nada_a_relatar_e_vazio(self):
        self.assertEqual(wpcli._analisar_somas_plugins(self.amostra(R + "plugin-verify-checksums-sem-rede.json").decode()), [])
        self.assertEqual(wpcli._analisar_nucleo(self.amostra(M + "core-verify-ok-nao-verificada.txt").decode()), [])
        self.assertEqual(wpcli._analisar_nucleo(""), [])

    def test_nucleo(self):
        achados = wpcli._analisar_nucleo(self.amostra(M + "core-verify-alterado-nao-verificada.json").decode())
        self.assertEqual(achados, [("wp-includes/version.php", "alterado"), ("wp-content/x.php", "estranho"),
                                   ("wp-login.php", "alterado"), ("nome com espaco.php", "estranho")])
        self.assertEqual(wpcli._analisar_nucleo('[{"file":"a.php","message":"outra coisa"}]'), [])

    def test_plugins(self):
        achados = wpcli._analisar_somas_plugins(self.amostra(M + "plugin-verify-alterado-nao-verificada.json").decode())
        self.assertEqual(achados, [("akismet", "akismet.php", "alterado"), ("akismet", "shell.php", "estranho")])

    def test_pulados(self):
        sem_soma, sem_rede = wpcli._analisar_pulados(self.amostra(R + "plugin-verify-checksums-sem-rede.json.stderr").decode())
        self.assertEqual((sem_soma, sem_rede), (set(), {"akismet", "plugin-pago-teste"}))
        sem_soma, _ = wpcli._analisar_pulados(self.amostra(M + "plugin-verify-alterado-nao-verificada.json.stderr").decode())
        self.assertEqual(sem_soma, {"plugin-pago-teste"})

    def test_lista_real(self):
        ps = wpcli._analisar_lista(self.amostra(R + "plugin-list.json").decode())
        self.assertEqual(ps[0], {"nome": "akismet", "versao": "5.3.1", "atualizacao": None, "estado": "active"})
        self.assertEqual(len(ps), 2)
        self.assertEqual(wpcli._analisar_lista('[{"name":""},{"name":"x\\u0000y","update_version":"2.0"}]'),
                         [{"nome": "xy", "versao": None, "atualizacao": "2.0", "estado": "desconhecido"}])

    def test_malformado(self):
        for ruim in ("[{", "[1]", '["a"]'):
            with self.assertRaises(ValueError):
                wpcli._analisar_lista(ruim)
        self.assertEqual(wpcli._json_lista('{"file":"a"}'), [{"file": "a"}])

    def test_relativo(self):
        for ruim in (None, "", "/etc/passwd", "../a", "a/../b", "a//b", "a\x00"):
            self.assertIsNone(wpcli._relativo(ruim))


class TestColeta(Base):
    CONFIG = {"web": {"sites_wordpress": [{"caminho": SITE, "usuario": "loja"},
                                          {"caminho": SITE2, "usuario": "blog"}]}}

    def programar_bom(self, site=SITE):
        a = {"site": site}
        self.sim.programar("wp_nucleo", self.amostra(M + "core-verify-alterado-nao-verificada.json").decode(),
                           codigo=1, args=a)
        self.sim.programar("wp_plugins_somas", self.amostra(M + "plugin-verify-alterado-nao-verificada.json").decode(),
                           codigo=1, erro=self.amostra(M + "plugin-verify-alterado-nao-verificada.json.stderr").decode(),
                           args=a)
        lista = ('[{"name":"akismet","version":"5.3.1","update_version":"5.4","status":"active"},'
                 '{"name":"plugin-pago-teste","version":"1.2.3","update_version":"","status":"inactive"},'
                 '{"name":"hello","version":"1.0","update_version":null,"status":"inactive"},'
                 '{"name":"cache","version":null,"update_version":null,"status":"dropin"}]')
        self.sim.programar("wp_plugins_lista", lista, args=a)

    def coletar(self, **kw):
        c = wpcli.coletar(self.amb.leitor, self.cfg, self.agora, **kw)
        self.assertEqual(c.descartados, {})
        return c

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def test_dois_sites_um_com_erro(self):
        self.programar_bom()
        self.sim.programar("wp_nucleo", "", codigo=1, erro=self.amostra(R + "core-verify-checksums-sem-rede.json.stderr").decode(),
                           args={"site": SITE2})
        self.sim.programar("wp_plugins_somas", "", codigo=1, args={"site": SITE2})
        self.sim.programar("wp_plugins_lista", self.amostra(R + "plugin-list.json").decode(), args={"site": SITE2})
        c = self.coletar()
        self.assertEqual(c.erros, {})
        sites = self.por(c, "wp_site")
        loja = sites[SITE]
        self.assertEqual((loja["verificado"], loja["nucleo_ok"], loja["alterados"], loja["estranhos"]), (True, False, 3, 3))
        self.assertEqual((loja["plugins"], loja["plugins_desatualizados"], loja["plugins_alterados"],
                          loja["plugins_sem_soma"], loja["usuario"]), (4, 1, 1, 1, "loja"))
        blog = sites[SITE2]
        self.assertFalse(blog["verificado"])
        self.assertEqual(blog["erro"], "núcleo não conferido")
        self.assertIsNone(blog["nucleo_ok"])
        arqs = self.por(c, "wp_arquivo")
        self.assertIn(SITE + "/wp-content/plugins/akismet/shell.php", arqs)
        self.assertEqual(arqs[SITE + "/wp-includes/version.php"]["origem"], "nucleo")
        self.assertIn(higiene.caminho_seguro(SITE + "/nome com espaco.php"), arqs)
        self.assertFalse(any(".." in k for k in arqs))
        self.assertEqual(arqs[SITE + "/wp-content/plugins/akismet/akismet.php"]["plugin"], "akismet")
        plugins = self.por(c, "wp_plugin")
        h = modelos.chave_de(SITE)
        self.assertEqual(plugins[h + "/akismet"]["soma"], "alterado")
        self.assertEqual(plugins[h + "/akismet"]["atualizacao"], "5.4")
        self.assertEqual(plugins[h + "/plugin-pago-teste"]["soma"], "sem_soma")
        self.assertEqual(plugins[h + "/hello"]["soma"], "ok")
        self.assertEqual(plugins[h + "/cache"]["soma"], "nao_verificado")
        h2 = modelos.chave_de(SITE2)
        self.assertEqual(plugins[h2 + "/akismet"]["soma"], "nao_verificado")
        self.assertEqual(self.por(c, "wpcli")["wpcli"], {"estado": "ok", "versao": None, "sites": 1})
        for cmd in self.sim.comandos("wp_nucleo"):
            self.assertNotEqual(cmd.args.get("usuario"), "root")

    def test_sem_rede_real_e_tudo_nao_verificado(self):
        for s in (SITE, SITE2):
            self.sim.programar("wp_nucleo", self.amostra(M + "core-verify-ok-nao-verificada.txt").decode(), args={"site": s})
            self.sim.programar("wp_plugins_somas", self.amostra(R + "plugin-verify-checksums-sem-rede.json").decode(),
                               erro=self.amostra(R + "plugin-verify-checksums-sem-rede.json.stderr").decode(), args={"site": s})
            self.sim.programar("wp_plugins_lista", self.amostra(R + "plugin-list.json").decode(), args={"site": s})
        c = self.coletar()
        self.assertTrue(all(d["soma"] == "nao_verificado" for d in self.por(c, "wp_plugin").values()))
        self.assertTrue(self.por(c, "wp_site")[SITE]["nucleo_ok"])
        self.assertEqual(self.por(c, "wp_arquivo"), {})
        self.assertEqual(self.por(c, "wpcli")["wpcli"]["sites"], 2)

    def test_ausente(self):
        c = self.coletar()
        self.assertEqual(self.por(c, "wpcli")["wpcli"]["estado"], "ausente")
        self.assertEqual(set(c.coletados), set(wpcli.TIPOS))
        self.assertEqual(len(self.sim.comandos("wp_nucleo")), 1)

    def test_tudo_falha(self):
        self.sim.programar("wp_nucleo", "", codigo=1, erro=self.amostra(R + "core-verify-checksums-sem-wordpress.json.stderr").decode())
        self.sim.programar("wp_plugins_somas", "", codigo=1)
        self.sim.programar("wp_plugins_lista", "", codigo=1)
        c = self.coletar()
        self.assertEqual(self.por(c, "wpcli")["wpcli"], {"estado": "erro", "versao": None, "sites": 0})
        self.assertEqual(self.por(c, "wp_site")[SITE]["erro"], "núcleo não conferido")

    def test_malformado_e_truncado(self):
        self.sim.programar("wp_nucleo", "[{", codigo=0)
        self.sim.programar("wp_plugins_somas", "[1]", codigo=0)
        self.sim.programar("wp_plugins_lista", "[{", codigo=0)
        c = self.coletar()
        site = self.por(c, "wp_site")[SITE]
        self.assertEqual(site["erro"], "núcleo: saída malformada")
        self.assertEqual(site["plugins"], 0)
        self.sim.programar("wp_nucleo", "[", codigo=0, esgotou=True)
        c = self.coletar(tipos=("wp_site",))
        self.assertEqual(self.por(c, "wp_site")[SITE]["erro"], "tempo esgotado")

    def test_vazio(self):
        for nome in ("wp_nucleo", "wp_plugins_somas", "wp_plugins_lista"):
            self.sim.programar(nome, "")
        c = self.coletar()
        site = self.por(c, "wp_site")[SITE]
        self.assertTrue(site["verificado"])
        self.assertEqual(site["plugins"], 0)

    def test_pedido_parcial(self):
        self.programar_bom()
        self.programar_bom(SITE2)
        c = self.coletar(tipos=("wp_plugin",))
        self.assertEqual({f.tipo for f in c.fatos}, {"wp_plugin"})
        self.assertEqual(c.coletados, ("wp_plugin",))
        c = self.coletar(tipos=("crowdsec",))
        self.assertEqual(c.fatos, [])
        self.assertEqual(len(self.sim.comandos("wp_nucleo")), 2)



class TestDesligado(Base):
    CONFIG = {"adaptadores": {"wpcli": False}, "web": {"sites_wordpress": [{"caminho": SITE, "usuario": "loja"}]}}

    def test_desligado(self):
        c = wpcli.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(c.descartados, {})
        self.assertEqual([f.dados["estado"] for f in c.fatos], ["desligado"])
        self.assertEqual(self.sim.comandos(), [])
        self.assertEqual(wpcli.coletar(self.amb.leitor, self.cfg, self.agora, tipos=("wp_site",)).fatos, [])

    def test_sem_sites(self):
        c = wpcli.coletar(self.amb.leitor, {"web": {}}, self.agora)
        self.assertEqual(c.fatos[0].dados["estado"], "desligado")


class TestSitesRecusados(Base):
    CONFIG = {"web": {"sites_wordpress": [{"caminho": "/etc/x", "usuario": "loja"},
                                          {"caminho": SITE, "usuario": "root"}]}}

    def test_root_e_pasta_fora_sao_recusados(self):
        c = wpcli.coletar(self.amb.leitor, self.cfg, self.agora)
        sites = {f.chave: f.dados for f in c.fatos if f.tipo == "wp_site"}
        self.assertEqual(sites["/etc/x"]["erro"], "site ou usuário recusado")
        self.assertEqual(sites[SITE]["erro"], "site ou usuário recusado")
        self.assertEqual(self.sim.comandos(), [])
        self.assertEqual([f.dados["estado"] for f in c.fatos if f.tipo == "wpcli"], ["erro"])


class TestAmostra(TestColeta):
    def test_amostra_so_de_codigo_sem_link_e_com_teto(self):
        self.programar_bom()
        self.sim.programar("wp_nucleo", "[]", args={"site": SITE2})
        self.sim.programar("wp_plugins_somas", "[]", args={"site": SITE2})
        self.sim.programar("wp_plugins_lista", "[]", args={"site": SITE2})
        self.sim.arquivo(SITE + "/wp-content/plugins/akismet/shell.php", "<?php eval($_POST['x']); " + "a" * 3000)
        self.sim.arquivo("/etc/shadow", "segredo")
        self.sim.link(SITE + "/wp-includes/version.php", "/etc/shadow")
        c = self.coletar(tipos=("wp_arquivo",))
        for f in c.fatos:
            modelos.validar_fato(f)
        arqs = self.por(c, "wp_arquivo")
        shell = arqs[SITE + "/wp-content/plugins/akismet/shell.php"]["amostra"]
        self.assertTrue(shell.startswith("<?php eval("))
        self.assertEqual(len(shell), wpcli.AMOSTRA)
        self.assertIsNone(arqs[SITE + "/wp-includes/version.php"]["amostra"])  # link não é seguido
        for k, v in arqs.items():
            if not k.lower().endswith(wpcli.EXT_CODIGO):
                self.assertIsNone(v["amostra"])
        self.assertNotIn("segredo", repr(c.fatos))

    def test_teto_por_site(self):
        orig = wpcli.MAX_AMOSTRAS
        wpcli.MAX_AMOSTRAS = 0
        self.addCleanup(setattr, wpcli, "MAX_AMOSTRAS", orig)
        self.programar_bom()
        self.sim.arquivo(SITE + "/wp-content/plugins/akismet/shell.php", "<?php x")
        c = self.coletar(tipos=("wp_arquivo",))
        self.assertTrue(all(f.dados["amostra"] is None for f in c.fatos if f.tipo == "wp_arquivo"))

    def test_funcao_amostra(self):
        self.sim.arquivo("/var/www/vazio.php", b"")
        self.sim.arquivo("/var/www/ruim.php", b"<?php \xff")
        self.assertIsNone(wpcli.amostra(self.amb.leitor, "/var/www/vazio.php"))
        self.assertIsNone(wpcli.amostra(self.amb.leitor, "/var/www/nao-existe.php"))
        self.assertEqual(wpcli.amostra(self.amb.leitor, "/var/www/ruim.php"), "<?php �")
