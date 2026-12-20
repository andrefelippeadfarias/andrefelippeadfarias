from __future__ import annotations

import hashlib
import json

from guardiao import modelos
from guardiao.coletores import ollama
from tests.base import Base

A = "coletores/ollama/"
DIGEST = "2bfd38a7daaf4b5f43b2b0a5b9f5d3d1a1d6b7c3e9f0a1b2c3d4e5f6a7b8c9d0"
TCP = ("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
       "   0: 0100007F:2CAA 00000000:0000 0A 00000000:00000000 00:00000000 00000000   998        0 555 1 0\n"
       "   1: 0100007F:2CAA 0100007F:9000 01 00000000:00000000 00:00000000 00000000   998        0 556 1 0\n"
       "   2: 0100007F:0016 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 777 1 0\n"
       "curta\n")
TCP6 = ("  sl  local_address                         remote_address                        st tx rx tr tm uid t inode\n"
        "   0: 00000000000000000000000000000000:2CAB 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000   998        0 557 1 0\n")


class TestAnalisadores(Base):
    def test_ambiente(self):
        texto = (self.amostra(A + "ollama.service").decode() + self.amostra(A + "override.conf").decode())
        self.assertEqual(ollama._analisar_ambiente(texto),
                         {"OLLAMA_HOST": "0.0.0.0", "OLLAMA_KEEP_ALIVE": "5m", "OLLAMA_ORIGINS": "*"})
        self.assertEqual(ollama._analisar_ambiente('Environment="OLLAMA_A=1"\nEnvironment=\n'), {})

    def test_net_tcp_real(self):
        t = ollama._analisar_net_tcp(self.amostra("reais/proc/net-tcp.txt").decode(), False)
        self.assertEqual(t[1040], ("127.0.0.1", 0x8467))
        self.assertEqual(t[9822], ("0.0.0.0", 0x46A1))
        self.assertNotIn(11964, t)
        self.assertEqual(ollama._analisar_net_tcp(TCP6, True), {557: ("::", 0x2CAB)})
        self.assertEqual(ollama._ip_de_hex("00000000000000000000000001000000", True), "::1")
        with self.assertRaises(ValueError):
            ollama._ip_de_hex("0100", False)

    def test_uid_alcance(self):
        self.assertEqual(ollama._analisar_uid(self.amostra("reais/proc/processo-python-comum/status.txt").decode()),
                         0)
        with self.assertRaises(ValueError):
            ollama._analisar_uid("Name: x\n")
        self.assertEqual(ollama._alcance(["127.0.0.1", "10.0.0.2"]), "privada")
        self.assertEqual(ollama._alcance(["::", "127.0.0.1"]), "todas")
        self.assertIsNone(ollama._alcance([]))

    def test_versao(self):
        self.assertEqual(ollama.versao_tupla("0.31.2"), (0, 31, 2))
        self.assertEqual(ollama.versao_tupla("v0.5.10-rc1"), (0, 5, 10))
        for ruim in ("", "abc", None, "1..2"):
            with self.assertRaises(ValueError):
                ollama.versao_tupla(ruim)
        self.assertTrue(ollama.versao_suficiente("0.31.2"))
        self.assertTrue(ollama.versao_suficiente("1.0.0"))
        self.assertFalse(ollama.versao_suficiente("0.5.0"))
        self.assertFalse(ollama.versao_suficiente("lixo"))

    def test_digest_aprovado(self):
        self.assertFalse(ollama.digest_aprovado(self.cfg, DIGEST))  # config sem digest não aprova nada
        cfg = self.montar_config({"ollama": {"digest": DIGEST}})
        self.assertTrue(ollama.digest_aprovado(cfg, DIGEST))
        self.assertFalse(ollama.digest_aprovado(cfg, "0" * 64))
        self.assertFalse(ollama.digest_aprovado(cfg, None))

    def test_modelos(self):
        lista = ollama._analisar_modelos(json.loads(self.amostra(A + "tags.json")))
        self.assertEqual(lista[0], ("qwen3:4b", DIGEST, 2497293931, "2026-11-30T13:15:42Z"))
        self.assertIsNone(lista[1][3])
        self.assertIsNone(lista[2][1])
        self.assertEqual(len(lista), 3)
        self.assertEqual(ollama._analisar_carregados(json.loads(self.amostra(A + "ps.json"))), {"qwen3:4b"})
        for ruim in (None, [], {"models": {}}):
            with self.assertRaises(ValueError):
                ollama._analisar_modelos(ruim)
            with self.assertRaises(ValueError):
                ollama._analisar_carregados(ruim)


class TestColetor(Base):
    def preparar_local(self, tcp=TCP):
        s = self.sim
        s.arquivo("/etc/systemd/system/ollama.service", self.amostra(A + "ollama.service"))
        s.arquivo("/etc/systemd/system/ollama.service.d/override.conf", self.amostra(A + "override.conf"))
        s.arquivo("/etc/systemd/system/ollama.service.d/leia-me.txt", "Environment=OLLAMA_X=1\n")
        s.pasta("/etc/systemd/system/ollama.service.d/pasta.conf")
        s.arquivo("/usr/local/bin/ollama", b"binario")
        s.arquivo("/proc/1/comm", "systemd\n")
        s.pasta("/proc/77")  # processo que sumiu no meio da leitura
        s.arquivo("/proc/1234/comm", "ollama\n")
        s.arquivo("/proc/1234/status", "Name:\tollama\nUid:\t998\t998\t998\t998\n")
        s.link("/proc/1234/exe", "/usr/local/bin/ollama")
        s.link("/proc/1234/fd/0", "/dev/null")
        s.link("/proc/1234/fd/3", "socket:[555]")
        s.link("/proc/1234/fd/4", "socket:[557]")
        s.link("/proc/1234/fd/5", "socket:[999]")
        s.arquivo("/proc/net/tcp", tcp)
        s.arquivo("/proc/net/tcp6", TCP6)
        s.arquivo("/proc/self", "")

    def preparar_rede(self):
        t = self.transporte
        t.responder("ollama_versao", {"version": "0.31.2"})
        t.responder("ollama_modelos", self.amostra(A + "tags.json"))
        t.responder("ollama_carregados", self.amostra(A + "ps.json"))

    def coletar(self, rede=True, **kw):
        return ollama.coletar(self.amb.leitor, self.cfg, self.agora, rede=self.amb.rede if rede else None, **kw)

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def test_tudo(self):
        self.preparar_local()
        self.preparar_rede()
        c = self.coletar()
        self.assertEqual(ollama.TIPOS, modelos.tipos_do_coletor("ollama"))
        self.assertEqual(c.erros, {})
        self.assertEqual(c.descartados, {"ollama_modelo": 1})  # o item de digest inválido da amostra
        o = self.por(c, "ollama")["ollama"]
        self.assertEqual((o["instalado"], o["ativo"], o["responde"], o["versao"]), (True, True, True, "0.31.2"))
        self.assertEqual((o["enderecos"], o["porta"], o["alcance"]), (["127.0.0.1", "::"], 11434, "todas"))
        self.assertEqual((o["uid"], o["unidade"], o["exe"]), (998, "ollama.service", "/usr/local/bin/ollama"))
        self.assertEqual(o["exe_sha256"], hashlib.sha256(b"binario").hexdigest())
        self.assertEqual(o["variaveis"]["OLLAMA_HOST"], "0.0.0.0")
        self.assertNotIn("OLLAMA_X", o["variaveis"])
        m = self.por(c, "ollama_modelo")
        self.assertEqual(sorted(m), ["llama3.2:1b", "qwen3:4b"])
        self.assertTrue(m["qwen3:4b"]["carregado"])
        self.assertFalse(m["llama3.2:1b"]["carregado"])

    def test_fora_do_ar(self):
        self.preparar_local()
        self.transporte.falhar("ollama_versao", "conexao")
        c = self.coletar()
        o = self.por(c, "ollama")["ollama"]
        self.assertEqual((o["responde"], o["versao"], o["instalado"]), (False, None, True))
        self.assertEqual(c.erros, {"ollama_modelo": "ollama sem resposta (conexao)"})
        self.assertEqual(self.transporte.pedidos("ollama_modelos"), [])

    def test_nao_instalado(self):
        self.sim.pasta("/proc")
        c = self.coletar()
        o = self.por(c, "ollama")["ollama"]
        self.assertEqual((o["instalado"], o["ativo"], o["responde"], o["unidade"], o["exe"]),
                         (False, False, False, None, None))
        self.assertEqual((c.erros, c.coletados), ({}, ollama.TIPOS))
        self.assertEqual(self.por(c, "ollama_modelo"), {})

    def test_sem_processo_usa_exe_do_disco_e_api_sem_instalacao_local(self):
        self.sim.arquivo("/usr/bin/ollama", b"x")
        self.sim.pasta("/proc")
        self.preparar_rede()
        self.transporte.responder("ollama_modelos", {"models": []})
        c = self.coletar()
        o = self.por(c, "ollama")["ollama"]
        self.assertEqual((o["ativo"], o["exe"], o["uid"], o["porta"]), (False, "/usr/bin/ollama", None, None))
        self.assertEqual(self.transporte.pedidos("ollama_carregados"), [])
        self.assertEqual(c.erros, {})

    def test_exe_apagado_e_sem_escuta(self):
        self.preparar_local(tcp="cabecalho\n")
        self.sim.caminho("/proc/1234/exe").unlink()
        self.sim.link("/proc/1234/exe", "/usr/local/bin/ollama (deleted)")
        self.sim.caminho("/proc/net/tcp6").unlink()
        self.preparar_rede()
        o = self.por(self.coletar(tipos=("ollama",)), "ollama")["ollama"]
        self.assertEqual((o["exe"], o["exe_sha256"], o["enderecos"], o["alcance"]), (None, None, [], None))

    def test_exe_ilegivel(self):
        self.preparar_local()
        self.sim.caminho("/proc/1234/exe").unlink()
        self.sim.caminho("/usr/local/bin/ollama").unlink()
        self.sim.pasta("/usr/local/bin/ollama")
        o = self.por(self.coletar(tipos=("ollama",)), "ollama")["ollama"]
        self.assertEqual((o["exe"], o["exe_sha256"]), (None, None))
        self.sim.link("/proc/1234/exe", "/usr/local/bin/ollama")
        o = self.por(self.coletar(tipos=("ollama",)), "ollama")["ollama"]
        self.assertEqual((o["exe"], o["exe_sha256"]), ("/usr/local/bin/ollama", None))

    def test_status_malformado(self):
        self.preparar_local()
        self.sim.arquivo("/proc/1234/status", "lixo\n")
        c = self.coletar()
        self.assertEqual(c.erros, {"ollama": "leitura indisponível", "ollama_modelo": "leitura indisponível"})

    def test_sem_rede(self):
        c = self.coletar(rede=False)
        self.assertEqual(self.transporte.pedidos("ollama_versao"), [])
        self.assertEqual(c.erros, {"ollama": "rede indisponível", "ollama_modelo": "rede indisponível"})
        c = self.coletar(rede=False, tipos=("ollama_modelo",))
        self.assertEqual(c.erros, {"ollama_modelo": "rede indisponível"})
        self.assertEqual(self.coletar(tipos=("outro",)).coletados, ())
        c = self.coletar()  # sem /proc legível: erro, não "não instalado"
        self.assertEqual(c.erros, {"ollama": "leitura indisponível", "ollama_modelo": "leitura indisponível"})

    def test_respostas_estranhas(self):
        self.preparar_local()
        self.transporte.responder("ollama_versao", "nao e json")
        self.transporte.responder("ollama_modelos", {"models": "x"})
        c = self.coletar()
        self.assertIsNone(self.por(c, "ollama")["ollama"]["versao"])
        self.assertEqual(c.erros, {"ollama_modelo": "resposta fora do formato"})
        self.transporte.responder("ollama_versao", {"version": 5})
        self.transporte.responder("ollama_modelos", self.amostra(A + "tags.json"))
        self.transporte.falhar("ollama_carregados", "tempo")
        c = self.coletar()
        self.assertIsNone(self.por(c, "ollama")["ollama"]["versao"])
        self.assertEqual(c.erros, {"ollama_modelo": "ollama sem resposta (tempo)"})
        self.transporte.responder("ollama_modelos",
                                  {"models": [{"name": f"m{i}", "digest": DIGEST, "size": 1}
                                              for i in range(ollama.MAX_MODELOS + 1)]})
        self.assertEqual(self.coletar().erros, {"ollama_modelo": "resposta fora do formato"})

    def test_pedido_parcial_nao_pede_a_mais(self):
        self.preparar_local()
        self.preparar_rede()
        c = self.coletar(tipos=("ollama",))
        self.assertEqual((c.coletados, c.descartados), (("ollama",), {}))
        self.assertEqual(self.transporte.pedidos("ollama_modelos"), [])
        self.assertEqual(self.transporte.pedidos("ollama_carregados"), [])
        self.assertEqual(self.transporte.pedidos("ollama_mostrar"), [])
