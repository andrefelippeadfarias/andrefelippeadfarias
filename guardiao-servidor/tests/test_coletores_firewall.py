from __future__ import annotations

from guardiao import modelos
from guardiao.coletores import firewall
from tests.base import Base

R = "reais/"
UFW = R + "ufw/"
NFT = R + "nftables/"


class _Base(Base):
    def coletar(self, **kw):
        return firewall.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def txt(self, nome):
        return self.amostra(nome).decode()

    def validos(self, c):
        for f in c.fatos:
            modelos.validar_fato(f)
        self.assertEqual(c.descartados, {})


class TestFirewall(_Base):
    def test_ufw_ativo_com_nft(self):
        self.sim.programar("ufw_estado", self.txt(UFW + "status-verbose-ativo.txt"))
        self.sim.programar("nft_tudo", self.txt(UFW + "nft-list-ruleset-com-ufw-e-guardiao.json"))
        self.sim.arquivo("/etc/default/ufw", "# x\nIPV6=yes\nDEFAULT_INPUT_POLICY=\"DROP\"\n")
        c = self.coletar(tipos=("firewall", "ufw_regra"))
        self.validos(c)
        f = self.por(c, "firewall")["firewall"]
        self.assertEqual(f, {"ufw_instalado": True, "ufw_ativo": True, "ufw_entrada": "deny", "ufw_saida": "allow",
                             "ufw_registro": True, "ufw_ipv6": True, "nft_disponivel": True,
                             "tabelas": ["ip filter", "ip6 filter", "inet guardiao"], "entrada_padrao": "descarta"})
        self.assertEqual(self.sim.comandos("iptables_regras"), [])
        r = list(self.por(c, "ufw_regra").values())
        self.assertEqual(len(r), 8)
        por_para = {x["para"]: x for x in r}
        self.assertEqual(por_para["80,443/tcp"]["portas"], ["80", "443"])
        self.assertEqual(por_para["2222/tcp"]["acao"], "limit")
        self.assertEqual((por_para["Anywhere"]["portas"], por_para["Anywhere"]["de"],
                          por_para["Anywhere"]["qualquer_origem"]), ([], "203.0.113.0/24", False))
        self.assertEqual(por_para["6379/tcp on lo"]["interface"], "lo")
        self.assertEqual(por_para["6379/tcp on lo"]["de"], "Anywhere")
        self.assertEqual((por_para["60000:61000/udp"]["portas"], por_para["60000:61000/udp"]["proto"]),
                         (["60000:61000"], "udp"))
        self.assertEqual((por_para["25/tcp"]["direcao"], por_para["25/tcp"]["acao"]), ("out", "reject"))

    def test_ufw_inativo_iptables_aceita(self):
        self.sim.programar("ufw_estado", self.txt(UFW + "status-verbose-inativo.txt"))
        self.sim.programar("nft_tudo", self.txt(NFT + "antes-list-ruleset.json"))
        self.sim.programar("iptables_regras", self.txt(UFW + "iptables-S-inativo.txt"))
        c = self.coletar()
        f = self.por(c, "firewall")["firewall"]
        self.assertEqual((f["ufw_ativo"], f["ufw_entrada"], f["ufw_registro"], f["ufw_ipv6"]), (False, None, None, None))
        self.assertEqual((f["tabelas"], f["entrada_padrao"]), ([], "aceita"))
        self.assertEqual(self.por(c, "ufw_regra"), {})
        self.assertIn("ufw_regra", c.coletados)

    def test_nada_instalado(self):
        c = self.coletar()
        self.validos(c)
        f = self.por(c, "firewall")["firewall"]
        self.assertEqual((f["ufw_instalado"], f["ufw_ativo"], f["nft_disponivel"], f["entrada_padrao"]),
                         (False, None, False, "desconhecida"))
        t = self.por(c, "tabela_guardiao")["tabela_guardiao"]
        self.assertFalse(t["presente"])
        self.assertEqual(c.erros, {})

    def test_iptables_drop_e_lixo(self):
        self.sim.programar("ufw_estado", self.txt(UFW + "status-verbose-ativo-sem-regras.txt"))
        self.sim.programar("nft_tudo", "", codigo=1)
        self.sim.programar("iptables_regras", self.txt(UFW + "iptables-S-ativo.txt"))
        f = self.por(self.coletar(tipos=("firewall",)), "firewall")["firewall"]
        self.assertEqual((f["nft_disponivel"], f["entrada_padrao"], f["ufw_ipv6"]), (False, "descarta", None))
        self.assertEqual(firewall._analisar_iptables("-P INPUT QUEUE\n"), "desconhecida")
        self.assertEqual(firewall._analisar_iptables(""), "desconhecida")

    def test_ipv6_no_e_sem_linha(self):
        self.sim.programar("ufw_estado", self.txt(UFW + "status-verbose-ativo-sem-regras.txt"))
        self.sim.arquivo("/etc/default/ufw", "IPV6=no\n")
        self.assertFalse(self.por(self.coletar(tipos=("firewall",)), "firewall")["firewall"]["ufw_ipv6"])
        self.sim.arquivo("/etc/default/ufw", "# nada\n")
        self.assertIsNone(self.por(self.coletar(tipos=("firewall",)), "firewall")["firewall"]["ufw_ipv6"])

    def test_nft_aceita(self):
        texto = '{"nftables": [{"table": {"family": "inet", "name": "f"}}, {"chain": {"family": "inet", "name": "i",' \
                ' "hook": "input", "policy": "accept"}}, "lixo"]}'
        self.assertEqual(firewall._analisar_ruleset(texto)["entrada"], "aceita")

    def test_falhas_do_ufw(self):
        for prog, esperado in ((dict(codigo=1, erro="ERROR: You need to be root"), "código de saída 1"),
                               (dict(esgotou=True), "tempo esgotado")):
            with self.subTest(prog=prog):
                self.sim.programar("ufw_estado", **prog)
                c = self.coletar(tipos=("firewall", "ufw_regra"))
                self.assertEqual(c.erros, {"firewall": esperado, "ufw_regra": esperado})

    def test_ufw_saida_vazia_ou_malformada(self):
        for texto in ("", "lixo\n"):
            with self.subTest(texto=texto):
                self.sim.programar("ufw_estado", texto)
                c = self.coletar(tipos=("ufw_regra",))
                self.assertEqual(c.erros, {"ufw_regra": "saída do ufw fora do formato"})

    def test_nft_truncado_ou_json_ruim(self):
        self.sim.programar("ufw_estado", self.txt(UFW + "status-verbose-inativo.txt"))
        self.sim.programar("nft_tudo", esgotou=True)
        self.assertEqual(self.coletar(tipos=("firewall",)).erros, {"firewall": "tempo esgotado"})
        for texto in ('{"nftables": {}}', "{", '{"nftables": [{"table": {}}]}'):
            with self.subTest(texto=texto):
                self.sim.programar("nft_tudo", texto)
                self.assertIn("firewall", self.coletar(tipos=("firewall",)).erros)

    def test_tabelas_demais(self):
        orig = firewall.MAX_TABELAS
        firewall.MAX_TABELAS = 1
        self.addCleanup(setattr, firewall, "MAX_TABELAS", orig)
        self.sim.programar("nft_tudo", self.txt(UFW + "nft-list-ruleset-com-ufw-e-guardiao.json"))
        self.assertIn("firewall", self.coletar(tipos=("firewall",)).erros)

    def test_pedido_parcial(self):
        self.sim.programar("ufw_estado", self.txt(UFW + "status-verbose-ativo.txt"))
        self.coletar(tipos=("ufw_regra",))
        self.assertEqual([len(self.sim.comandos(n)) for n in ("ufw_estado", "nft_tudo", "nft_guardiao")], [1, 0, 0])
        self.coletar(tipos=("tabela_guardiao",))
        self.assertEqual([len(self.sim.comandos(n)) for n in ("ufw_estado", "nft_tudo", "nft_guardiao")], [1, 0, 1])


class TestRegrasUfw(_Base):
    def test_v6_perfis_interface(self):
        self.sim.programar("ufw_estado", self.txt("coletores/firewall/status-verbose-v6.txt"))
        c = self.coletar(tipos=("ufw_regra",))
        self.assertEqual(c.descartados, {"ufw_regra": 1})  # "Perfil Estranho": porta desconhecida
        r = {x["para"]: x for x in self.por(c, "ufw_regra").values()}
        self.assertEqual(len(r), 9)
        self.assertEqual((r["OpenSSH"]["portas"], r["OpenSSH"]["proto"], r["OpenSSH"]["ipv6"]), (["22"], "tcp", False))
        self.assertTrue(r["OpenSSH (v6)"]["ipv6"])
        self.assertEqual(r["Nginx Full"]["portas"], ["80", "443"])
        self.assertEqual((r["Anywhere on eth0"]["interface"], r["Anywhere on eth0"]["portas"]), ("eth0", []))
        self.assertEqual((r["22"]["proto"], r["22 (v6)"]["acao"]), ("qualquer", "limit"))
        self.assertEqual(r["192.0.2.5 3306/tcp"]["portas"], ["3306"])
        self.assertEqual((r["Anywhere (v6)"]["de"], r["Anywhere (v6)"]["ipv6"]), ("2001:db8::/32", True))
        self.assertEqual(r["8080/tcp"]["direcao"], "fwd")
        f = self.por(self.coletar(tipos=("firewall",)), "firewall")["firewall"]
        self.assertEqual((f["ufw_entrada"], f["ufw_saida"], f["ufw_registro"]), ("reject", "deny", False))

    def test_linha_sem_acao(self):
        self.assertIsNone(firewall._analisar_regra("qualquer coisa"))

    def test_regras_demais(self):
        orig = firewall.MAX_REGRAS_UFW
        firewall.MAX_REGRAS_UFW = 2
        self.addCleanup(setattr, firewall, "MAX_REGRAS_UFW", orig)
        self.sim.programar("ufw_estado", self.txt(UFW + "status-verbose-ativo.txt"))
        self.assertIn("ufw_regra", self.coletar(tipos=("ufw_regra",)).erros)


class TestTabelaGuardiao(_Base):
    def test_com_elementos(self):
        self.sim.programar("nft_guardiao", self.txt(NFT + "list-table.json"))
        c = self.coletar(tipos=("tabela_guardiao", "nft_elemento"))
        self.validos(c)
        t = self.por(c, "tabela_guardiao")["tabela_guardiao"]
        self.assertTrue(t["presente"])
        self.assertEqual(t["cadeias"], ["entrada", "saida"])
        self.assertEqual(len(t["conjuntos"]), 12)
        self.assertEqual(t["regras"], 22)
        self.assertEqual((t["elementos"]["admins4"], t["elementos"]["banidos4"], t["elementos"]["isolamento"]), (3, 3, 0))
        e = self.por(c, "nft_elemento")
        self.assertEqual(e["banidos4/203.0.113.7"], {"conjunto": "banidos4", "elemento": "203.0.113.7",
                                                     "prazo_s": 3600, "restante_s": 3597})
        self.assertEqual(e["portas_tcp/6379"]["prazo_s"], 86400)
        self.assertIn("banidos6/2001:db8:ffff:1::", e)
        self.assertFalse(any(k.startswith("admins4/") for k in e))
        self.assertEqual(len(e), 10)

    def test_vazia(self):
        self.sim.programar("nft_guardiao", self.txt(NFT + "vazia-list-table.json"))
        c = self.coletar(tipos=("tabela_guardiao", "nft_elemento"))
        self.validos(c)
        self.assertTrue(self.por(c, "tabela_guardiao")["tabela_guardiao"]["presente"])
        self.assertEqual(self.por(c, "nft_elemento"), {})
        self.assertEqual(c.coletados, ("tabela_guardiao", "nft_elemento"))

    def test_ausente_codigo_1(self):
        self.sim.programar("nft_guardiao", "", codigo=1, erro=self.txt(NFT + "antes-list-table-ausente.json.stderr"))
        c = self.coletar(tipos=("tabela_guardiao", "nft_elemento"))
        self.assertEqual(self.por(c, "tabela_guardiao")["tabela_guardiao"],
                         {"presente": False, "cadeias": [], "conjuntos": [], "regras": 0, "elementos": {}})
        self.assertEqual(c.erros, {})

    def test_erros(self):
        for prog, esperado in ((dict(codigo=2), "código de saída 2"), (dict(esgotou=True), "tempo esgotado")):
            with self.subTest(prog=prog):
                self.sim.programar("nft_guardiao", **prog)
                c = self.coletar(tipos=("nft_elemento",))
                self.assertEqual(c.erros, {"nft_elemento": esperado})

    def test_json_malformado(self):
        for texto in ("{", '{"nftables": [{"set": {"name": "banidos4", "elem": [{"elem": {"val": 1.5}}]}}]}',
                      '{"nftables": [{"set": {"name": "banidos4", "elem": [{"elem": {"val": "1.2.3.4", "timeout": -1}}]}}]}'):
            with self.subTest(texto=texto):
                self.sim.programar("nft_guardiao", texto)
                c = self.coletar()
                self.assertEqual(set(c.erros), {"tabela_guardiao", "nft_elemento"})

    def test_formas_de_elemento(self):
        texto = ('{"nftables": [{"set": {"name": "banidos4", "elem": ["192.0.2.1", '
                 '{"prefix": {"addr": "198.51.100.0", "len": 24}}, {"range": ["192.0.2.10", "192.0.2.20"]}, '
                 '{"elem": {"val": {"prefix": {"addr": "203.0.113.0", "len": 25}}, "timeout": 60}}]}}]}')
        el = firewall._analisar_tabela(texto)["elementos"]["banidos4"]
        self.assertEqual(el, [("192.0.2.1", None, None), ("198.51.100.0/24", None, None),
                              ("192.0.2.10-192.0.2.20", None, None), ("203.0.113.0/25", 60, None)])

    def test_elementos_demais(self):
        orig = firewall.MAX_ELEMENTOS
        firewall.MAX_ELEMENTOS = 2
        self.addCleanup(setattr, firewall, "MAX_ELEMENTOS", orig)
        self.sim.programar("nft_guardiao", self.txt(NFT + "list-table.json"))
        self.assertIn("tabela_guardiao", self.coletar(tipos=("tabela_guardiao",)).erros)

    def test_tabela_ausente(self):
        """Critério único da tabela ausente, usado pelo coletor e pelas ações de firewall."""
        from guardiao.sistema import Saida
        self.assertTrue(firewall.tabela_ausente(Saida(1, "", "No such file or directory")))
        self.assertTrue(firewall.tabela_ausente(Saida(1, "  \n", "")))
        self.assertTrue(firewall.tabela_ausente(Saida(-1, "", "", ausente=True)))
        self.assertFalse(firewall.tabela_ausente(Saida(0, '{"nftables": []}', "", ok=True)))
        self.assertFalse(firewall.tabela_ausente(Saida(-1, "", "", esgotou=True)))
        self.assertFalse(firewall.tabela_ausente(Saida(1, "", "", esgotou=True)))
        self.assertFalse(firewall.tabela_ausente(Saida(1, "", "", truncada=True)))
        self.assertFalse(firewall.tabela_ausente(Saida(1, "algo", "")))
        self.assertFalse(firewall.tabela_ausente(Saida(2, "", "")))
