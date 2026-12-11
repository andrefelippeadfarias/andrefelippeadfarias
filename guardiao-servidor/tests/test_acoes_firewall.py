"""Testes de guardiao/acoes/firewall.py no simulador (o nft de verdade fica em test_acoes_firewall_real)."""
from __future__ import annotations

import json
import re
from datetime import timedelta

from guardiao import config, modelos, principal, tempo
from guardiao.acoes import firewall as fw
from guardiao.sistema import Saida
from tests.base import Base

AMOSTRA = "reais/nftables/entrada-anexo-a.txt"


class NftFalso:
    """Um nft de brinquedo: guarda os elementos, aplica script tudo-ou-nada e responde `get element`."""

    def __init__(self, sim):
        self.elementos: dict = {}     # (conjunto, elemento) -> timeout_s
        self.tabela = True
        self.scripts: list = []
        self.recusar = False
        for nome in ("nft_aplicar", "nft_desfazer"):
            sim.programar(nome, funcao=self.aplicar)
        sim.programar("nft_elemento_ip", funcao=lambda a, _e: self.get(a["conjunto"], a["ip"]))
        sim.programar("nft_elemento_porta", funcao=lambda a, _e: self.get(a["conjunto"], str(a["porta"])))
        sim.programar("nft_elemento_protocolo", funcao=lambda a, _e: self.get("isolamento", a["protocolo"]))
        sim.programar("nft_guardiao", funcao=self.listar)
        sim.programar("cscli_remover_decisao", "")

    def get(self, conjunto, elemento):
        if (conjunto, elemento) in self.elementos:
            return Saida(0, f"elements = {{ {elemento} }}\n", "", ok=True)
        return Saida(1, "", "Error: No such file or directory\n", ok=True)

    def listar(self, _a, _e):
        if not self.tabela:
            return Saida(1, "", "Error: No such file or directory\n")
        conjuntos: dict = {}
        for (c, e) in self.elementos:
            conjuntos.setdefault(c, []).append(e)
        itens = [{"metainfo": {}}, {"table": {"family": "inet", "name": "guardiao"}}]
        itens += [{"set": {"name": c, "elem": e}} for c, e in conjuntos.items()]
        itens.append({"set": {"name": "admins6"}})
        return Saida(0, json.dumps({"nftables": itens}), "", ok=True)

    def aplicar(self, _a, entrada):
        texto = entrada.decode()
        self.scripts.append(texto)
        if self.recusar:
            return Saida(1, "", "Error: syntax error, unexpected junk\n")
        if not self.tabela and not texto.startswith("add table inet guardiao"):
            return Saida(1, "", "Error: No such file or directory\n")
        novo, tabela = dict(self.elementos), self.tabela
        for linha in texto.splitlines():
            if linha == "add table inet guardiao":
                novo, tabela = {}, True
                continue
            m = re.fullmatch(r"(add|delete) element inet guardiao (\w+) \{ (\S+)(?: timeout (\d+)s)? \}", linha)
            if m:
                chave = (m.group(2), m.group(3))
                if m.group(1) == "add":
                    novo[chave] = int(m.group(4) or 0)
                elif chave in novo:
                    del novo[chave]
                else:
                    return Saida(1, "", "Error: Could not process rule: No such file or directory\n")
            m = re.fullmatch(r"flush set inet guardiao (\w+)", linha)
            if m:
                novo = {k: v for k, v in novo.items() if k[0] != m.group(1)}
        self.elementos, self.tabela = novo, tabela
        return Saida(0, "", "", ok=True)


class Comum(Base):
    CONFIG = {"administradores": {"ips": ["198.51.100.0/24"]}, "telegram": {"id_dono": 1},
              "ollama": {"uid": 998}}

    def proteger(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = tempo.iso(self.agora)
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")

    def acao(self, tipo, alvo, parametros=None, origem="dono"):
        evento = "" if origem == "dono" else "ev-0123456789ab"
        return modelos.nova_acao(tipo, alvo, parametros, evento, origem, tempo.iso(self.agora))

    def registros(self):
        return [r["registro"] for r in self.diario() if r["registro"] not in ("modo",)]

    def ultimo(self):
        return self.diario()[-1]


class TestParteePura(Comum):
    def test_tabela_igual_a_amostra_real(self):
        with open("config.exemplo.json", encoding="utf-8") as arq:
            cfg = config.validar(json.load(arq))
        sem_reputacao = "\n".join(l for l in fw.tabela(cfg).split("\n") if "reputacao" not in l)
        self.assertEqual(sem_reputacao, self.amostra(AMOSTRA).decode().rstrip("\n"))
        # reputação: descarte depois dos administradores e das respostas, antes dos banidos
        linhas = fw.tabela(cfg).split("\n")
        self.assertLess(linhas.index("    ct direction reply accept"), linhas.index("    ip saddr @reputacao4 counter drop"))
        self.assertLess(linhas.index("    ip6 saddr @reputacao6 counter drop"), linhas.index("    ip saddr @banidos4 counter drop"))

    def test_tabela_sem_uid_do_ollama(self):
        cfg = config.validar({"dados": {"pasta": self.dados}})
        self.assertIn("meta skuid != 0 counter reject", fw.tabela(cfg))
        self.assertIn("meta skuid != { 0, 998 }", fw.tabela(self.cfg))

    def test_tabela_com_uids_extras(self):
        def cfg(ollama):
            return config.validar({"dados": {"pasta": self.dados}, "ollama": ollama})
        um = cfg({"uid": 998, "uids_extras": [1000]})
        self.assertIn("    oif lo tcp dport 11434 meta skuid != { 0, 998, 1000 } counter reject with tcp reset", fw.tabela(um))
        # ordem crescente e sem repetição, mesmo com o uid do Ollama repetido nas extras
        self.assertIn("meta skuid != { 0, 5, 998, 1000, 65533 } counter",
                      fw.tabela(cfg({"uid": 998, "uids_extras": [65533, 1000, 998, 5]})))
        self.assertIn("meta skuid != { 0, 1000 } counter", fw.tabela(cfg({"uids_extras": [1000]})))
        cheio = cfg({"uid": 1, "uids_extras": list(range(2000, 2016))})
        self.assertIn("{ 0, 1, " + ", ".join(str(u) for u in range(2000, 2016)) + " }", fw.tabela(cheio))
        # valores fora da regra que escapem ao validador do config não entram
        self.assertIn("meta skuid != 0 counter",
                      fw.tabela({"ollama": {"uid": True, "uids_extras": [0, -1, 65534, "7", 2.0, None]}}))
        self.assertIn("meta skuid != 0 counter", fw.tabela({"ollama": {"uids_extras": "1000"}}))
        # o script da tabela com extras passa no validador do mesmo cfg e em nenhum outro
        script = fw.script_da_tabela(um, [], [], [], {}, self.agora)
        self.assertTrue(fw.validar_script(script, um))
        self.assertFalse(fw.validar_script(script, self.cfg))
        self.assertFalse(fw.validar_script(script, cfg({"uid": 998, "uids_extras": [1001]})))
        linha = "meta skuid != { 0, 998, 1000 }"
        for troca in ("meta skuid != { 0, 1000, 998 }", "meta skuid != { 0, 998, 1000, 1000 }", "meta skuid != { }",
                      "meta skuid != { 0, 998, 65534 }", "meta skuid != { 0, 998, root }", "meta skuid != 0",
                      "meta skuid != { 0, 998, 1000, 70000 }", "meta skuid != { 0,998,1000 }"):
            self.assertIs(fw.validar_script(script.replace(linha, troca), um), False, troca)

    def test_script_da_tabela(self):
        vigente = [{"acao": self.acao("bloquear_ip", {"ip": "2001:db8:1:2::5"}, {"duracao": "1h"}).para_dict(),
                    "expira_em": tempo.iso(self.agora + timedelta(seconds=1800))},
                   {"acao": self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"}).para_dict(),
                    "expira_em": tempo.iso(self.agora - timedelta(seconds=5))},
                   {"acao": self.acao("fechar_porta", {"proto": "udp", "porta": 5353}, {"duracao": "24h"}).para_dict(),
                    "expira_em": tempo.iso(self.agora + timedelta(seconds=99))},
                   {"acao": self.acao("isolar_servidor", {}, {"minutos": 5}).para_dict(),
                    "expira_em": tempo.iso(self.agora + timedelta(seconds=60))},
                   {"acao": {"tipo": "congelar_processo"}, "expira_em": None},
                   {"quebrado": True}]
        s = fw.script_da_tabela(self.cfg, ["198.51.100.0/24", "198.51.100.7", "2001:db8:a::/48", "lixo", "0.0.0.0/0"],
                                ["1.1.1.1", "2606:4700::1111"], vigente,
                                {"v4": ["192.0.2.0/24", "192.0.2.0/25", "x"], "v6": ["2001:db8:dead::/48"]}, self.agora)
        linhas = s.splitlines()
        self.assertEqual(linhas[:2], ["add table inet guardiao", "delete table inet guardiao"])
        self.assertNotIn("flush ruleset", s)
        for esperado in ("add element inet guardiao admins4 { 198.51.100.0/24 }",
                         "add element inet guardiao admins6 { 2001:db8:a::/48 }",
                         "add element inet guardiao essenciais4 { 1.1.1.1 }",
                         "add element inet guardiao essenciais6 { 2606:4700::1111 }",
                         "add element inet guardiao portas_ssh { 22 }",
                         "add element inet guardiao reputacao4 { 192.0.2.0/24 }",
                         "add element inet guardiao reputacao6 { 2001:db8:dead::/48 }",
                         "add element inet guardiao banidos6 { 2001:db8:1:2:: timeout 1800s }",
                         "add element inet guardiao portas_udp { 5353 timeout 99s }",
                         "add element inet guardiao isolamento { ipv4 timeout 60s }",
                         "add element inet guardiao isolamento { ipv6 timeout 60s }"):
            self.assertIn(esperado, linhas)
        self.assertNotIn("198.51.100.7", s)  # já coberto pela /24
        self.assertNotIn("203.0.113.9", s)   # vencido
        self.assertNotIn("0.0.0.0", s)
        self.assertEqual(sum(1 for l in linhas if l.startswith("add element inet guardiao reputacao4")), 1)
        self.assertTrue(fw.validar_script(s, self.cfg))
        self.assertTrue(fw.validadores(self.cfg)["nft_aplicar"](s))
        self.assertFalse(fw.validar_script(s))  # sem cfg, a transação da tabela não passa
        # reputação malformada é ignorada
        self.assertTrue(fw.validar_script(fw.script_da_tabela(self.cfg, [], [], [], {"v4": "x"}, self.agora), self.cfg))
        self.assertTrue(fw.validar_script(fw.script_da_tabela(self.cfg, [], [], None, None, self.agora), self.cfg))

    def test_linhas_de_elemento(self):
        self.assertEqual(fw.linha_bloqueio("banidos4", "203.0.113.7", "3600s"),
                         "add element inet guardiao banidos4 { 203.0.113.7 timeout 3600s }")
        self.assertEqual(fw.linha_remocao("portas_tcp", "8080"), "delete element inet guardiao portas_tcp { 8080 }")
        self.assertEqual(fw.elemento_ip("banidos", "2001:db8:1:2:aaaa::5"), ("banidos6", "2001:db8:1:2::"))
        self.assertEqual(fw.elemento_ip("saida", "2001:db8:1:2:aaaa::5"), ("saida6", "2001:db8:1:2:aaaa::5"))
        self.assertEqual(fw.elemento_ip("banidos", "203.0.113.7"), ("banidos4", "203.0.113.7"))
        for ruim in (("banidos4", "2001:db8::1", "60s"), ("banidos4", "203.0.113.7", None),
                     ("admins4", "203.0.113.7", "60s"), ("banidos4", "203.0.113.7", "1h"),
                     ("banidos4", "203.0.113.7", "0s"), ("banidos4", "203.0.113.7", "604801s"),
                     ("banidos6", "2001:db8:1:2::5", "60s"), ("nada", "1", "60s"), ("portas_tcp", "080", "60s"),
                     ("portas_tcp", "0", "60s"), ("isolamento", "ipv5", "60s"), ("banidos4", 7, "60s")):
            with self.assertRaises(ValueError, msg=str(ruim)):
                fw.linha_bloqueio(*ruim)
        with self.assertRaises(ValueError):
            fw.linha_remocao("banidos4", "999.1.2.3")
        with self.assertRaises(ValueError):
            fw._elementos_da_acao({"tipo": "alertar"})

    def test_validador_aceita(self):
        boas = ["add element inet guardiao banidos4 { 203.0.113.7 timeout 3600s }",
                "add element inet guardiao banidos6 { 2001:db8:1:2:: timeout 604800s }",
                "delete element inet guardiao saida6 { 2001:db8:1:2::5 }",
                "add element inet guardiao portas_udp { 65535 timeout 1s }",
                "add element inet guardiao isolamento { ipv6 timeout 60s }",
                "add element inet guardiao reputacao4 { 192.0.2.0/24 }",
                "add element inet guardiao admins6 { 2001:db8:a::/48 }",
                "flush set inet guardiao isolamento"]
        for linha in boas:
            self.assertIs(fw.validar_script(linha + "\n"), True, linha)
        self.assertTrue(fw.validar_script("\n".join(boas)))
        self.assertTrue(fw.VALIDADORES["nft_desfazer"](boas[0]))

    def test_validador_recusa_linhas_hostis(self):
        tabela = fw.script_da_tabela(self.cfg, [], [], [], {}, self.agora)
        hostis = [
            "flush ruleset", "delete table ip filter", "delete table inet guardiao",
            "add element inet guardiao banidos4 { 0.0.0.0/0 }",
            "add element inet guardiao banidos4 { 0.0.0.0/0 timeout 60s }",
            "add element inet guardiao reputacao4 { 0.0.0.0/0 }",
            "add element inet guardiao admins6 { ::/0 }",
            "add element inet guardiao reputacao4 { 192.0.2.7/24 }",
            "add element inet guardiao banidos4 { 2001:db8::1 timeout 60s }",
            "add element inet guardiao banidos6 { 203.0.113.7 timeout 60s }",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 999d }",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 604801s }",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 0s }",
            "add element inet guardiao banidos4 { 203.0.113.7 }",
            "add element inet guardiao banidos4 { 0.0.0.0 timeout 60s }",
            "add element inet guardiao banidos4 { 999.1.2.3 timeout 60s }",
            "add element inet guardiao banidos4 { 203.0.113.07 timeout 60s }",
            "add element inet guardiao banidos6 { 2001:DB8:1:2:: timeout 60s }",
            "add element inet guardiao banidos6 { 2001:db8:1:2::5 timeout 60s }",
            "add element inet guardiao admins4 { 203.0.113.7 timeout 60s }",
            "delete element inet guardiao banidos4 { 203.0.113.7 timeout 60s }",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s }\nflush ruleset",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s }; flush ruleset",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s, 198.51.100.1 timeout 60s }",
            "add element inet outra banidos4 { 203.0.113.7 timeout 60s }",
            "add element ip filter banidos4 { 203.0.113.7 timeout 60s }",
            "add element inet guardiao inventado { 203.0.113.7 timeout 60s }",
            "add element inet guardiao portas_tcp { 0 timeout 60s }",
            "add element inet guardiao portas_tcp { 65536 timeout 60s }",
            "add element inet guardiao isolamento { arp timeout 60s }",
            "flush set inet guardiao admins4", "flush set inet guardiao reputacao4", "flush table inet guardiao",
            "include \"/etc/nftables.conf\"", "define x = 1", "# comentário; flush ruleset",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s } # flush ruleset",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s }\r",
            "add element inet guardiao banidos4 {\t203.0.113.7 timeout 60s }",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s }\x00",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s }\x1b[2J",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s }é",
            "add element inet guardiao banidos4 {  203.0.113.7 timeout 60s }",
            " add element inet guardiao banidos4 { 203.0.113.7 timeout 60s }",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s }\n\nflush set inet guardiao saida4",
            "add table inet guardiao", "add table ip filter", "table inet guardiao {",
            "list ruleset", "", "\n", "add chain inet guardiao x", "add rule inet guardiao entrada accept",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s }\n" * 20000,
            # a transação com a tabela alterada
            tabela.replace("counter drop", "accept", 1),
            tabela.replace("{ 0, 998 }", "{ 0, 998, 1000 }"),
            tabela.replace("priority -150; policy accept;", "priority -150; policy drop;"),
            tabela.replace("delete table inet guardiao\n", ""),
            tabela.replace("\n}\n", "\n}\nflush ruleset\n", 1),
            tabela.replace("\n}\n", "\n", 1),
            tabela + tabela,
            tabela + "include \"/x\"\n",
            "add element inet guardiao banidos4 { 203.0.113.7 timeout 60s }\n" + tabela,
        ]
        for linha in hostis:
            self.assertIs(fw.validar_script(linha, self.cfg), False, repr(linha[:120]))
            self.assertIs(fw.validar_script(linha), False, repr(linha[:120]))
        for coisa in (None, 7, b"flush ruleset", ["x"], "x" * (fw.MAX_SCRIPT + 1)):
            self.assertIs(fw.validar_script(coisa, self.cfg), False)
        # outro cfg (outro uid do Ollama): a tabela deste não vale lá
        outro = config.validar({"dados": {"pasta": self.dados}, "ollama": {"uid": 1000}})
        self.assertFalse(fw.validar_script(tabela, outro))
        self.assertTrue(fw.validar_script(tabela, self.cfg))
        # cfg quebrado: o validador não levanta
        self.assertIs(fw.validar_script(tabela, {"ollama": None}), False)


class TestAcoesObservar(Comum):
    def test_observar_so_registra(self):
        nft = NftFalso(self.sim)
        nft.elementos[("banidos4", "203.0.113.9")] = 60
        # automáticas (origem "regra"): nada em observar, nem desfazer; isolar é só do dono e
        # aplicar continua "faria" (o desfazer do dono vale em qualquer modo: teste abaixo)
        acoes = [self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"}, origem="regra"),
                 self.acao("bloquear_saida", {"ip": "203.0.113.9"}, {"duracao": "1h"}, origem="regra"),
                 self.acao("fechar_porta", {"proto": "tcp", "porta": 8080}, {"duracao": "24h"}, origem="regra"),
                 self.acao("desbloquear_ip", {"ip": "203.0.113.9"}, origem="regra"),
                 self.acao("recriar_tabela", {}, origem="regra")]
        for a in acoes:
            executar, desfazer = fw.ACOES[a.tipo]
            self.assertEqual(executar(self.amb, a), "faria", a.tipo)
            if desfazer:
                self.assertEqual(desfazer(self.amb, a), "faria", a.tipo)
        self.assertEqual(fw.isolar_servidor(self.amb, self.acao("isolar_servidor", {}, {"minutos": 5})), "faria")
        self.assertEqual(set(self.registros()), {"intencao", "faria"})
        self.afirmar_zero_efeitos()

    def test_observar_desfazer_do_dono_vale(self):
        # JOR-04: desfazer pedido pelo dono (origem "dono" ou em_qualquer_modo) tira o bloqueio em observar
        nft = NftFalso(self.sim)
        nft.elementos[("banidos4", "203.0.113.9")] = 60
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"}, origem="regra")
        self.assertEqual(fw.desfazer_elementos(self.amb, a), "faria")
        self.assertEqual(fw.desfazer_elementos(self.amb, a, em_qualquer_modo=True), "desfeito")
        self.assertEqual(nft.elementos, {})
        nft.elementos[("banidos4", "203.0.113.9")] = 60
        self.assertEqual(fw.desbloquear_ip(self.amb, self.acao("desbloquear_ip", {"ip": "203.0.113.9"})), "feito")
        nft.elementos[("banidos4", "203.0.113.9")] = 60
        self.assertEqual(fw.soltar_tudo(self.amb, self.acao("soltar_tudo", {})), "feito")
        self.assertEqual(nft.elementos, {})

    def test_observar_automatico_sem_efeito(self):
        nft = NftFalso(self.sim)
        nft.elementos[("banidos4", "203.0.113.9")] = 60
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"}, origem="regra")
        self.amb.arquivo_parar.touch()
        self.assertEqual(fw.desfazer_elementos(self.amb, a), "faria")
        self.assertEqual(fw.desbloquear_ip(self.amb, self.acao("desbloquear_ip", {"ip": "203.0.113.9"},
                                                               origem="regra")), "faria")
        self.assertEqual(set(self.registros()), {"intencao", "faria"})
        self.afirmar_zero_efeitos()
        self.assertEqual(nft.scripts, [])


class TestAcoesProteger(Comum):
    def setUp(self):
        super().setUp()
        self.proteger()
        self.nft = NftFalso(self.sim)

    def test_bloquear_e_desfazer_ipv4(self):
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        self.assertEqual(fw.bloquear_ip(self.amb, a), "feito")
        self.assertEqual(self.nft.elementos, {("banidos4", "203.0.113.9"): 3600})
        # primeira tentativa (delete+add) caiu porque não havia elemento; a segunda é só o add
        self.assertEqual(self.nft.scripts, [
            "delete element inet guardiao banidos4 { 203.0.113.9 }\n"
            "add element inet guardiao banidos4 { 203.0.113.9 timeout 3600s }\n",
            "add element inet guardiao banidos4 { 203.0.113.9 timeout 3600s }\n"])
        self.assertEqual(self.registros(), ["intencao", "feito"])
        self.assertEqual(self.ultimo()["depois"], {"elementos": ["banidos4 203.0.113.9"], "timeout_s": 3600})
        # escalada: agora a transação passa de primeira e troca o prazo
        b = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "24h"})
        self.assertEqual(fw.bloquear_ip(self.amb, b), "feito")
        self.assertEqual(len(self.nft.scripts), 3)
        self.assertEqual(self.nft.elementos, {("banidos4", "203.0.113.9"): 86400})
        self.assertEqual(fw.desfazer_elementos(self.amb, b), "desfeito")
        self.assertEqual(self.nft.elementos, {})
        self.assertEqual(self.sim.comandos("nft_desfazer")[-1].entrada,
                         b"delete element inet guardiao banidos4 { 203.0.113.9 }\n")
        # ausente já conta como desfeito
        self.assertEqual(fw.desfazer_elementos(self.amb, b), "desfeito")

    def test_ipv6_vira_64(self):
        a = self.acao("bloquear_ip", {"ip": "2001:db8:1:2:aaaa:bbbb:cccc:dddd"}, {"duracao": "1h"})
        self.assertEqual(fw.bloquear_ip(self.amb, a), "feito")
        self.assertEqual(list(self.nft.elementos), [("banidos6", "2001:db8:1:2::")])
        self.assertEqual(self.sim.comandos("nft_elemento_ip")[-1].args["ip"], "2001:db8:1:2::")
        s = self.acao("bloquear_saida", {"ip": "2001:db8:bad::1"}, {"duracao": "24h"})
        self.assertEqual(fw.bloquear_saida(self.amb, s), "feito")
        self.assertIn(("saida6", "2001:db8:bad::1"), self.nft.elementos)

    def test_porta_e_isolamento(self):
        p = self.acao("fechar_porta", {"proto": "udp", "porta": 5353}, {"duracao": "24h"})
        self.assertEqual(fw.fechar_porta(self.amb, p), "feito")
        self.assertEqual(self.nft.elementos, {("portas_udp", "5353"): 86400})
        self.assertEqual(self.sim.comandos("nft_elemento_porta")[-1].args, {"conjunto": "portas_udp", "porta": "5353"})
        i = self.acao("isolar_servidor", {}, {"minutos": 60})
        self.assertEqual(fw.isolar_servidor(self.amb, i), "feito")
        self.assertEqual(self.nft.elementos[("isolamento", "ipv4")], 3600)
        self.assertEqual(self.nft.elementos[("isolamento", "ipv6")], 3600)
        self.assertEqual(fw.desfazer_elementos(self.amb, i), "desfeito")
        self.assertNotIn(("isolamento", "ipv4"), self.nft.elementos)


    def test_desbloquear(self):
        self.nft.elementos[("banidos4", "203.0.113.9")] = 60
        self.nft.elementos[("saida4", "203.0.113.9")] = 60
        d = self.acao("desbloquear_ip", {"ip": "203.0.113.9"})
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "feito")
        self.assertEqual(self.nft.elementos, {})
        self.assertEqual(self.ultimo()["depois"]["crowdsec"], "ok")
        self.assertEqual(self.sim.comandos("cscli_remover_decisao")[-1].args, {"ip": "203.0.113.9"})
        # nada bloqueado e sem CrowdSec: ainda feito, sem script do nft
        self.sim.programar("cscli_remover_decisao", ausente=True)
        antes = len(self.nft.scripts)
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "feito")
        self.assertEqual(len(self.nft.scripts), antes)
        self.assertEqual(self.ultimo()["depois"], {"removidos": [], "crowdsec": "ausente"})
        self.sim.programar("cscli_remover_decisao", codigo=2)
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "feito")
        self.assertEqual(self.ultimo()["depois"]["crowdsec"], "código 2")

    def test_desbloquear_ipv6_pelo_64(self):
        self.nft.elementos[("banidos6", "2001:db8:1:2::")] = 60
        d = self.acao("desbloquear_ip", {"ip": "2001:db8:1:2::77"})
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "feito")
        self.assertEqual(self.nft.elementos, {})

    def test_desbloquear_falhas(self):
        self.nft.elementos[("banidos4", "203.0.113.9")] = 60
        d = self.acao("desbloquear_ip", {"ip": "203.0.113.9"})
        self.nft.recusar = True
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "nft recusou o script (código 1)")
        self.nft.recusar = False
        self.sim.programar("nft_desfazer", "")  # diz que aplicou e não aplicou
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "divergente")
        self.sim.programar("nft_elemento_ip", esgotou=True)
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "incerto")
        self.sim.programar("nft_elemento_ip", esgotou=True, vezes=1)
        self.sim.programar("nft_elemento_ip", funcao=lambda a, _e: self.nft.get(a["conjunto"], a["ip"]))
        # a segunda conferência (depois do efeito) é a que falha
        self.sim.programar("nft_elemento_ip", funcao=lambda a, _e: self.nft.get(a["conjunto"], a["ip"]), vezes=2)
        self.sim.programar("nft_elemento_ip", esgotou=True, vezes=1)
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "incerto")

    def test_desbloquear_em_contencao(self):
        principal.acionar_disjuntor(self.amb, "teste")
        self.nft.elementos[("banidos4", "203.0.113.9")] = 60
        a = self.acao("bloquear_ip", {"ip": "198.51.100.200"}, {"duracao": "1h"})
        self.assertEqual(fw.bloquear_ip(self.amb, a), "faria")
        d = self.acao("desbloquear_ip", {"ip": "203.0.113.9"})
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "feito")
        self.assertEqual(self.nft.elementos, {})
        self.assertEqual(fw.soltar_tudo(self.amb, self.acao("soltar_tudo", {})), "feito")
        self.assertEqual(fw.recriar_tabela(self.amb, self.acao("recriar_tabela", {})), "faria")

    def test_divergente_incerto_falhou(self):
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        self.sim.programar("nft_aplicar", "")  # o nft diz que aplicou, mas nada muda
        self.assertEqual(fw.bloquear_ip(self.amb, a), "divergente")
        self.sim.programar("nft_elemento_ip", esgotou=True)
        self.assertEqual(fw.bloquear_ip(self.amb, a), "incerto")
        self.sim.programar("nft_aplicar", codigo=1, erro="Error: 203.0.113.9 <script>")
        self.assertEqual(fw.bloquear_ip(self.amb, a), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "nft recusou o script (código 1)")
        self.sim.programar("nft_aplicar", ausente=True)
        self.assertEqual(fw.bloquear_ip(self.amb, a), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "nft ausente")
        self.sim.programar("nft_aplicar", esgotou=True)
        self.assertEqual(fw.bloquear_ip(self.amb, a), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "nft esgotou o tempo")
        self.assertEqual(len(self.sim.comandos("nft_aplicar")), 1 + 1 + 2 + 1 + 1)
        for r in self.diario():
            self.assertNotIn("<script>", json.dumps(r))

    def test_desfazer_falhas(self):
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        self.nft.elementos[("banidos4", "203.0.113.9")] = 60
        self.sim.programar("nft_desfazer", ausente=True)
        self.assertEqual(fw.desfazer_elementos(self.amb, a), "falhou")
        self.sim.programar("nft_desfazer", codigo=1)
        self.assertEqual(fw.desfazer_elementos(self.amb, a), "falhou")
        self.sim.programar("nft_desfazer", "")
        self.assertEqual(fw.desfazer_elementos(self.amb, a), "divergente")
        self.sim.programar("nft_elemento_ip", esgotou=True)
        self.assertEqual(fw.desfazer_elementos(self.amb, a), "incerto")

    def test_soltar_tudo(self):
        self.nft.elementos.update({("banidos4", "203.0.113.9"): 60, ("portas_tcp", "8080"): 60,
                                   ("isolamento", "ipv4"): 60, ("admins4", "198.51.100.0/24"): 0})
        s = self.acao("soltar_tudo", {})
        self.assertEqual(fw.soltar_tudo(self.amb, s), "feito")
        self.assertEqual(self.nft.elementos, {("admins4", "198.51.100.0/24"): 0})
        script = self.sim.comandos("nft_desfazer")[-1].entrada.decode()
        self.assertEqual(script.splitlines(), [f"flush set inet guardiao {c}" for c in fw.COM_PRAZO])
        self.nft.elementos[("banidos4", "203.0.113.9")] = 60
        self.sim.programar("nft_desfazer", "")
        self.assertEqual(fw.soltar_tudo(self.amb, s), "divergente")
        self.sim.programar("nft_guardiao", "não é json")
        self.assertEqual(fw.soltar_tudo(self.amb, s), "incerto")
        self.sim.programar("nft_guardiao", codigo=1)
        self.assertEqual(fw.soltar_tudo(self.amb, s), "incerto")
        self.sim.programar("nft_guardiao", funcao=self.nft.listar)  # tabela presente de novo
        self.sim.programar("nft_desfazer", codigo=1)
        self.assertEqual(fw.soltar_tudo(self.amb, s), "falhou")

    def test_soltar_tudo_com_tabela_ausente(self):
        # JOR-02: o dono apagou a tabela na mão; soltar-tudo tem de dar "feito" e a tabela
        # recriada depois não pode trazer o bloqueio antigo de volta.
        from guardiao.acoes.executor import Executor
        executor = Executor(self.amb)
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        self.assertEqual(executor.aplicar(a), "feito")
        self.nft.tabela, self.nft.elementos = False, {}
        s = self.acao("soltar_tudo", {})
        self.assertEqual(fw.soltar_tudo(self.amb, s), "feito")
        self.assertEqual(self.ultimo()["motivo"], "tabela ausente: nada a esvaziar")
        self.assertEqual(self.ultimo()["depois"], {"esvaziados": []})
        self.assertEqual(executor.ativas(), [])
        self.assertEqual(executor.reaplicar("ev-0123456789ab"), "feito")
        self.assertTrue(self.nft.tabela)
        self.assertNotIn("203.0.113.9", self.nft.scripts[-1])
        self.assertNotIn(("banidos4", "203.0.113.9"), self.nft.elementos)

    def test_soltar_tudo_tabela_presente_e_falha(self):
        self.sim.programar("nft_desfazer", codigo=1)
        self.assertEqual(fw.soltar_tudo(self.amb, self.acao("soltar_tudo", {})), "falhou")

    def test_desbloquear_e_desfazer_com_tabela_ausente(self):
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        self.assertEqual(fw.bloquear_ip(self.amb, a), "feito")
        self.nft.tabela, self.nft.elementos = False, {}
        d = self.acao("desbloquear_ip", {"ip": "203.0.113.9"})
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "feito")
        self.assertEqual(fw.desfazer_elementos(self.amb, a), "desfeito")
        # o nft diz que o elemento existe, mas a remoção cai porque a tabela sumiu no meio
        self.sim.programar("nft_elemento_ip", "elements = { 203.0.113.9 }", vezes=2)
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "feito")
        self.sim.programar("nft_elemento_ip", codigo=3)  # leitura do elemento sem resposta clara
        self.assertEqual(fw.desfazer_elementos(self.amb, a), "desfeito")
        self.assertEqual(self.ultimo()["motivo"], "tabela ausente: nada a remover")

    def test_recriar_com_bloqueio_vigente(self):
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        self.assertEqual(fw.bloquear_ip(self.amb, a), "feito")
        self.amb.memorias.salvar({"versao": 1,
                                  "vigia": {"ips_admin": {"192.0.2.50": tempo.iso(self.agora)}},
                                  "reputacao": {"v4": ["192.0.2.128/25"], "v6": [],
                                                "baixado_em": tempo.iso(self.agora)}})
        self.avancar(600)
        self.nft.tabela, self.nft.elementos = False, {}
        r = self.acao("recriar_tabela", {})
        self.assertEqual(fw.recriar_tabela(self.amb, r), "feito")
        self.assertEqual(self.nft.elementos[("banidos4", "203.0.113.9")], 3000)
        self.assertIn(("admins4", "192.0.2.50"), self.nft.elementos)
        self.assertIn(("admins4", "198.51.100.0/24"), self.nft.elementos)
        self.assertIn(("reputacao4", "192.0.2.128/25"), self.nft.elementos)
        self.assertIn(("portas_ssh", "22"), self.nft.elementos)
        self.assertEqual(self.ultimo()["depois"], {"bloqueios": 1})
        self.sim.programar("nft_guardiao", codigo=1)
        self.assertEqual(fw.recriar_tabela(self.amb, r), "divergente")
        self.sim.programar("nft_guardiao", esgotou=True)
        self.assertEqual(fw.recriar_tabela(self.amb, r), "incerto")
        self.sim.programar("nft_aplicar", codigo=1)
        self.assertEqual(fw.recriar_tabela(self.amb, r), "falhou")

    def test_recriar_com_relogio_atrasado_nao_estica_prazo(self):
        self.proteger()
        self.nft = NftFalso(self.sim)
        casos = ((self.acao("isolar_servidor", {}, {"minutos": 30}), ("isolamento", "ipv4"), 1800),
                 (self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"}), ("banidos4", "203.0.113.9"), 3600),
                 (self.acao("fechar_porta", {"porta": 8080, "proto": "tcp"}, {"duracao": "24h"}),
                  ("portas_tcp", "8080"), 86400))
        for acao, _par, _prazo in casos:
            self.amb.diario.registrar("feito", acao=acao.para_dict())
        self.agora = self.agora - timedelta(days=3)   # reinício com o relógio atrasado
        self.nft.tabela, self.nft.elementos = False, {}
        self.assertEqual(fw.recriar_tabela(self.amb, self.acao("recriar_tabela", {})), "feito")
        for _acao, par, prazo in casos:
            self.assertIn(par, self.nft.elementos)
            self.assertLessEqual(self.nft.elementos[par], prazo)

    def test_script_com_expira_adulterado_nao_passa_do_prazo(self):
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"}).para_dict()
        i = self.acao("isolar_servidor", {}, {"minutos": 30}).para_dict()
        sem = self.acao("bloquear_ip", {"ip": "203.0.113.10"}, {"duracao": "1h"}).para_dict()
        sem["parametros"] = {}
        ruim = self.acao("bloquear_ip", {"ip": "203.0.113.11"}, {"duracao": "1h"}).para_dict()
        ruim["parametros"] = {"duracao": "9x"}
        longe = tempo.iso(self.agora + timedelta(days=300))
        itens = [{"acao": x, "expira_em": longe} for x in (a, i, sem, ruim)]
        s = fw.script_da_tabela(self.amb.cfg, [], [], itens, {}, self.agora)
        self.assertIn("add element inet guardiao banidos4 { 203.0.113.9 timeout 3600s }", s)
        self.assertIn("add element inet guardiao isolamento { ipv4 timeout 1800s }", s)
        self.assertNotIn("203.0.113.10", s)
        self.assertNotIn("203.0.113.11", s)

    def test_isolamento_mantem_telegram_e_dns(self):
        self.proteger()
        self.nft = NftFalso(self.sim)
        self.sim.arquivo("/etc/resolv.conf", "nameserver 10.0.0.2\nnameserver 127.0.0.53\n")
        self.assertEqual(fw.recriar_tabela(self.amb, self.acao("recriar_tabela", {})), "feito")
        script = self.nft.scripts[-1]
        self.assertIn(("essenciais4", "149.154.160.0/20"), self.nft.elementos)
        self.assertIn(("essenciais4", "10.0.0.2"), self.nft.elementos)
        self.assertNotIn("127.0.0.53", script)
        self.assertIn(("essenciais6", "2001:67c:4e8::/48"), self.nft.elementos)
        self.assertIn(("essenciais6", "2001:b28:f23c::/46"), self.nft.elementos)
        self.assertTrue(fw.validar_script(script, self.amb.cfg))

    def test_essenciais_com_leitor_falhando(self):
        self.proteger()
        self.nft = NftFalso(self.sim)
        original = fw.rede_local.coletar
        fw.rede_local.coletar = lambda *a, **k: 1 / 0
        try:
            self.assertEqual(fw.recriar_tabela(self.amb, self.acao("recriar_tabela", {})), "feito")
        finally:
            fw.rede_local.coletar = original
        self.assertIn(("essenciais4", "149.154.160.0/20"), self.nft.elementos)

    def test_essenciais_gateway_da_rota(self):
        self.sim.programar("ip_rotas", saida=json.dumps([{"dst": "default", "gateway": "192.168.1.1",
                                                          "dev": "eth0", "metric": 100}]))
        self.sim.arquivo("/etc/resolv.conf", "nameserver 9.9.9.9\nnameserver 9.9.9.9\n")
        self.assertEqual(fw._essenciais(self.amb, self.agora)[-2:], ["192.168.1.1", "9.9.9.9"])

    def test_validador_barra_script_estranho_no_efeito(self):
        # se o script fugir da gramática, o Efeitos recusa antes do nft: vira 'faria'
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        original = fw.linha_bloqueio
        fw.linha_bloqueio = lambda c, e, d=None: original(c, e, d) + "; flush ruleset"
        try:
            self.assertEqual(fw.bloquear_ip(self.amb, a), "faria")
        finally:
            fw.linha_bloqueio = original
        self.assertEqual(self.sim.comandos("nft_aplicar"), [])


class TestIsolarTeto(Comum):
    CONFIG = {**Comum.CONFIG, "isolamento": {"max_min": 10}}

    def test_isolar_respeita_teto_do_config(self):
        self.proteger()
        self.nft = NftFalso(self.sim)
        i = self.acao("isolar_servidor", {}, {"minutos": 60})
        self.assertEqual(fw.isolar_servidor(self.amb, i), "feito")
        self.assertEqual(self.nft.elementos[("isolamento", "ipv4")], 600)


class TestSemTelegram(Comum):
    CONFIG = {**Comum.CONFIG, "telegram": {"id_dono": None}}

    def test_telegram_desligado_fica_de_fora(self):
        texto = "\n".join(fw._essenciais(self.amb, self.agora))
        self.assertNotIn("149.154.160.0/20", texto)


class TestTabelaAusenteUnica(Base):
    def test_acoes_usam_o_criterio_do_coletor(self):
        """A condição 'tabela ausente' tem um dono só: o coletor. As ações não guardam cópia."""
        from guardiao.acoes import firewall as acoes_fw
        from guardiao.coletores import firewall as coletor_fw
        self.assertIs(acoes_fw.tabela_ausente, coletor_fw.tabela_ausente)
        self.assertFalse(hasattr(acoes_fw, "_tabela_ausente"))


class TestZona(Base):
    def test_canonico_recusa_zona(self):
        """HOS-01: elemento com `%` nunca é canônico."""
        for conj, el in (("banidos6", "2001:db8::%$(id)"), ("banidos6", "2001:db8::%eth0"),
                         ("saida6", "fe80::1%eth0"), ("essenciais6", "2001:db8::%x/64")):
            self.assertIsNone(fw._canonico(conj, el), el)
            with self.assertRaises(ValueError):
                fw.linha_bloqueio(conj, el, "60s" if conj in fw.COM_PRAZO else None)

    def test_redes_ignoram_zona(self):
        self.assertEqual(fw._redes(["2001:db8::%x/64", "198.51.100.0/24"], 6), [])

