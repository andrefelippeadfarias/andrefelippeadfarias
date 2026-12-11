"""Testes de guardiao/rede.py e do transporte simulado.

Nada aqui sai da máquina. As classes comuns usam o `TransporteSimulado` com `barrar_real`
armado (abrir conexão de verdade derruba o teste). A única exceção é `TestLoopbackReal`,
marcada com `REAL = True`: ela sobe um servidor HTTP do próprio teste em 127.0.0.1, numa
porta livre, para provar com o urllib de verdade que o Ollama não usa proxy, que
redirecionamento não é seguido e que o teto de bytes vale.
"""

from __future__ import annotations

import email.message
import http.server
import io
import json
import os
import socket
import threading
import traceback
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from guardiao import rede
from guardiao.rede import ROTAS, Rede, RedeErro, base_ollama
from tests.simulador_rede import Pedido, ToqueReal, TransporteSimulado, barrar_real, rota_de

RAIZ = Path(__file__).resolve().parent.parent
CANARIO = "7123456789:" + "AAHcanario_NAO_pode_vazar-0123456789"
UUID_CANARIO = "0f8e7d6c-5b4a-4c3d-9e2f-1a0b9c8d7e6f"
SEGREDOS = {"telegram": CANARIO, "batimento": UUID_CANARIO}


def segredo_de(rota: str):
    return SEGREDOS.get(ROTAS[rota].servico)


def tudo_que_o_erro_mostra(erro: BaseException) -> str:
    """Tudo o que um registro de erro poderia gravar: texto, repr, campos, traceback e cadeia."""
    return "\n".join([str(erro), repr(erro), repr(erro.args), repr(vars(erro)),
                      "".join(traceback.format_exception(type(erro), erro, erro.__traceback__)),
                      repr(erro.__context__), repr(erro.__cause__)])


def locais_da_rede(erro: BaseException) -> list:
    """Variáveis locais dos quadros de rede.py que sobraram no traceback."""
    achados, tb = [], erro.__traceback__
    while tb is not None:
        if tb.tb_frame.f_code.co_filename == rede.__file__:
            achados.append(repr(tb.tb_frame.f_locals))
        tb = tb.tb_next
    return achados


class BaseRede(unittest.TestCase):
    def setUp(self):
        barrar_real(self)
        self.sim = TransporteSimulado()
        self.rede = Rede(transporte=self.sim)

    def erro(self, rota, *args, rede_=None, **kwargs) -> RedeErro:
        """O `RedeErro` do pedido, com o traceback inteiro (o assertRaises o apagaria)."""
        try:
            (rede_ or self.rede).pedir(rota, *args, **kwargs)
        except RedeErro as erro:
            return erro
        self.fail("o pedido deveria ter levantado RedeErro")


# ---------------------------------------------------------------------------
# Rotas
# ---------------------------------------------------------------------------

class TestRotas(BaseRede):
    def test_tabela_fechada_com_as_rotas_do_projeto(self):
        self.assertEqual({(r.metodo, r.servico, r.caminho) for r in ROTAS.values()}, {
            ("POST", "ollama", "/api/generate"), ("GET", "ollama", "/api/version"), ("GET", "ollama", "/api/tags"),
            ("GET", "ollama", "/api/ps"), ("POST", "ollama", "/api/show"),
            ("POST", "telegram", "/bot{segredo}/sendMessage"), ("POST", "telegram", "/bot{segredo}/getUpdates"),
            ("GET", "telegram", "/bot{segredo}/getMe"),
            ("GET", "batimento", "/{segredo}"), ("GET", "batimento", "/{segredo}/fail"),
            ("GET", "spamhaus", "/drop/drop_v4.json"), ("GET", "spamhaus", "/drop/drop_v6.json")})
        with self.assertRaises(TypeError):
            ROTAS["nova"] = ROTAS["ollama_versao"]
        self.assertTrue(all(nome == rota.nome and rota.tempo_s > 0 and rota.max_bytes > 0
                            for nome, rota in ROTAS.items()))

    def test_toda_rota_esta_na_documentacao(self):
        texto = (RAIZ / "docs" / "infra.md").read_text(encoding="utf-8")
        linhas = {linha.split("`")[1]: linha for linha in texto.splitlines() if linha.startswith("| `")}
        for nome, rota in ROTAS.items():
            with self.subTest(rota=nome):
                self.assertIn(f"{rota.metodo} `", linhas.get(nome, ""))
                self.assertIn(rota.caminho + "`", linhas.get(nome, ""))
        for tipo in rede.TIPOS:
            self.assertIn(f"`{tipo}`", texto)

    def test_so_https_fora_do_ollama(self):
        self.assertEqual(dict(rede._BASES), {"telegram": "https://api.telegram.org", "batimento": "https://hc-ping.com",
                                             "spamhaus": "https://www.spamhaus.org"})
        for nome in ROTAS:
            self.sim.responder(nome, {})
            self.rede.pedir(nome, segredo=segredo_de(nome))
        for pedido in self.sim.chamadas:
            ollama = ROTAS[pedido.rota].servico == "ollama"
            self.assertTrue(pedido.url.startswith("http://127.0.0.1:11434/" if ollama else "https://"), pedido.rota)
            self.assertEqual(pedido.usar_proxy, not ollama, pedido.rota)  # o Ollama nunca passa por proxy

    def test_url_montada_de_constantes(self):
        for nome in ROTAS:
            self.sim.responder(nome, {"ok": True})
        self.rede.pedir("telegram_enviar", {"chat_id": 1, "text": "olá"}, segredo=CANARIO)
        self.rede.pedir("telegram_eu", segredo=CANARIO)
        self.rede.pedir("batimento_ok", segredo=UUID_CANARIO)
        self.rede.pedir("batimento_falha", segredo=UUID_CANARIO)
        self.rede.pedir("spamhaus_v6")
        self.rede.pedir("ollama_gerar", {"model": "qwen3:4b", "prompt": "x"})
        enviar, eu, ok, falha, drop, gerar = self.sim.chamadas
        self.assertEqual((enviar.metodo, enviar.url), ("POST", f"https://api.telegram.org/bot{CANARIO}/sendMessage"))
        self.assertEqual(enviar.dados, {"chat_id": 1, "text": "olá"})
        self.assertEqual(enviar.cabecalhos, {"Accept": "application/json", "User-Agent": rede.AGENTE,
                                             "Content-Type": "application/json"})
        self.assertEqual((eu.metodo, eu.url, eu.corpo), ("GET", f"https://api.telegram.org/bot{CANARIO}/getMe", None))
        self.assertNotIn("Content-Type", eu.cabecalhos)
        self.assertEqual(ok.url, f"https://hc-ping.com/{UUID_CANARIO}")
        self.assertEqual(falha.url, f"https://hc-ping.com/{UUID_CANARIO}/fail")
        self.assertEqual(drop.url, "https://www.spamhaus.org/drop/drop_v6.json")
        self.assertEqual((gerar.metodo, gerar.url), ("POST", "http://127.0.0.1:11434/api/generate"))
        self.assertEqual((gerar.tempo_s, gerar.max_bytes), (ROTAS["ollama_gerar"].tempo_s, ROTAS["ollama_gerar"].max_bytes))

    def test_rota_fora_da_lista_nao_sai(self):
        for rota in ("telegram_apagar", "https://api.telegram.org/botX/deleteWebhook", "http://169.254.169.254/",
                     "", None, 7, ("ollama_gerar",), "OLLAMA_GERAR", "ollama_gerar "):
            with self.subTest(rota=rota):
                erro = self.erro(rota)
                self.assertEqual((erro.tipo, erro.rota, erro.status), ("rota", "", None))
        self.assertEqual(self.sim.chamadas, [])
        self.assertEqual(set(self.rede.chamadas), {("?", "rota")})

    def test_pedido_mal_formado_nao_sai(self):
        self.assertEqual(self.erro("ollama_versao", {"a": 1}).tipo, "rota")          # GET não leva corpo
        self.assertEqual(self.erro("ollama_gerar", {"a": object()}).tipo, "rota")    # corpo que não é JSON
        self.assertEqual(self.erro("ollama_gerar", {"a": float("nan")}).tipo, "rota")
        self.assertEqual(self.erro("telegram_eu").tipo, "rota")                       # segredo faltando
        self.assertEqual(self.erro("batimento_ok").tipo, "rota")
        self.assertEqual(self.erro("ollama_versao", segredo=CANARIO).tipo, "rota")   # segredo sobrando
        self.assertEqual(self.erro("spamhaus_v4", segredo=UUID_CANARIO).tipo, "rota")
        self.assertEqual(self.sim.chamadas, [])

    def test_segredo_fora_do_formato_nao_entra_na_url(self):
        ruins_telegram = ["123456:curto", CANARIO + "/../../x", CANARIO + "?a=1", CANARIO + "#x", CANARIO + "\n",
                          "x" + CANARIO, CANARIO.replace(":", "%3A"), "../" + CANARIO, b"bytes", 5, "",
                          UUID_CANARIO]
        ruins_batimento = [UUID_CANARIO + "/fail", UUID_CANARIO.upper(), "nao-e-uuid", "../" + UUID_CANARIO,
                           UUID_CANARIO + "?x", CANARIO, "", 7]
        for rota, ruins in (("telegram_enviar", ruins_telegram), ("batimento_ok", ruins_batimento)):
            for ruim in ruins:
                with self.subTest(rota=rota, segredo=ruim):
                    erro = self.erro(rota, segredo=ruim)
                    self.assertEqual(erro.tipo, "rota")
                    if isinstance(ruim, str) and ruim:
                        self.assertNotIn(ruim, tudo_que_o_erro_mostra(erro))
        self.assertEqual(self.sim.chamadas, [])

    def test_prazo_so_pode_encurtar(self):
        self.sim.responder("ollama_gerar", {})
        for pedido, esperado in ((None, 120.0), (5, 5.0), (9999, 120.0), (0, 0.1), (-3, 0.1), ("2.5", 2.5)):
            self.rede.pedir("ollama_gerar", {}, tempo_s=pedido)
            self.assertEqual(self.sim.chamadas[-1].tempo_s, esperado)


# ---------------------------------------------------------------------------
# Respostas e erros
# ---------------------------------------------------------------------------

class TestRespostas(BaseRede):
    def test_resposta_ok(self):
        self.sim.responder("ollama_versao", {"version": "0.31.2"}, cabecalhos={"Content-Type": "application/json"})
        resposta = self.rede.pedir("ollama_versao")
        self.assertEqual((resposta.status, resposta.dados), (200, {"version": "0.31.2"}))
        self.assertEqual(resposta.cabecalhos, {"content-type": "application/json"})
        self.sim.responder("spamhaus_v4", b'{"cidr":"192.0.2.0/24"}\n{"cidr":"198.51.100.0/24"}\n')
        lista = self.rede.pedir("spamhaus_v4")
        self.assertIsNone(lista.dados)  # NDJSON não é um JSON só: quem chama lê `corpo` linha a linha
        self.assertEqual(len(lista.corpo.splitlines()), 2)
        self.sim.responder("ollama_ps" if "ollama_ps" in ROTAS else "ollama_carregados", b"\xff\xfe")
        self.assertIsNone(self.rede.pedir("ollama_carregados").dados)
        self.assertEqual(list(self.rede.chamadas), [("ollama_versao", 200), ("spamhaus_v4", 200),
                                                    ("ollama_carregados", 200)])

    def test_redirecionamento_e_erro_e_ninguem_vai_atras(self):
        for status in (301, 302, 303, 307, 308):
            self.sim.redirecionar("telegram_enviar", f"https://ladrao.exemplo/bot{CANARIO}/sendMessage", status=status,
                                  vezes=1)
            erro = self.erro("telegram_enviar", {"text": "x"}, segredo=CANARIO)
            self.assertEqual((erro.tipo, erro.status, erro.rota), ("redirecionamento", status, "telegram_enviar"))
            self.assertNotIn("ladrao", tudo_que_o_erro_mostra(erro))
        self.assertEqual(len(self.sim.chamadas), 5)  # um pedido por tentativa: nenhum segundo pedido ao destino
        self.sim.redirecionar("ollama_gerar", "http://203.0.113.9:11434/api/generate")
        self.assertEqual(self.erro("ollama_gerar", {}).tipo, "redirecionamento")

    def test_erro_http_traz_status_e_descricao_curta(self):
        self.sim.responder("telegram_enviar", {"ok": False, "error_code": 401, "description": "Unauthorized"}, 401)
        erro = self.erro("telegram_enviar", {"text": "x"}, segredo=CANARIO)
        self.assertEqual((erro.tipo, erro.status, erro.detalhe), ("http", 401, "Unauthorized"))
        self.assertEqual(str(erro), "telegram_enviar: HTTP 401")
        self.sim.responder("ollama_gerar", {"error": "model 'x' not found"}, 404)
        self.assertEqual(self.erro("ollama_gerar", {}).detalhe, "model 'x' not found")
        for corpo in (b"<html>erro</html>", b"[1, 2]", {"description": 5}, {"description": "x" * 500}, b"\xff"):
            self.sim.responder("ollama_gerar", corpo, 500)
            erro = self.erro("ollama_gerar", {})
            self.assertEqual((erro.tipo, erro.status), ("http", 500))
            self.assertLessEqual(len(erro.detalhe), 160)
        self.assertEqual(self.erro("ollama_gerar", {}).detalhe, "")
        for status in (100, 199, 400, 429, 503, 599):
            self.sim.responder("ollama_versao", {}, status)
            self.assertEqual((self.erro("ollama_versao").tipo, self.erro("ollama_versao").status), ("http", status))

    def test_tempo_esgotado_conexao_e_tamanho(self):
        self.sim.falhar("ollama_gerar", "tempo")
        erro = self.erro("ollama_gerar", {}, tempo_s=30)
        self.assertEqual((erro.tipo, str(erro)), ("tempo", "ollama_gerar: sem resposta em 30 s"))
        self.sim.falhar("ollama_gerar", "conexao")
        erro = self.erro("ollama_gerar", {})
        self.assertEqual((erro.tipo, str(erro)), ("conexao", "ollama_gerar: sem conexão (ConnectionRefusedError)"))
        self.assertEqual(self.erro("ollama_versao").tipo, "conexao")  # nada programado: serviço fora do ar
        self.sim.estourar("spamhaus_v4")
        erro = self.erro("spamhaus_v4")
        self.assertEqual((erro.tipo, erro.status), ("tamanho", 200))
        self.sim.responder("ollama_versao", b"x" * ROTAS["ollama_versao"].max_bytes)
        self.assertEqual(len(self.rede.pedir("ollama_versao").corpo), ROTAS["ollama_versao"].max_bytes)  # no teto passa
        self.assertEqual([tipo for _, tipo in self.rede.chamadas], ["tempo", "conexao", "conexao", "tamanho", 200])

    def test_prazo_embrulhado_tambem_e_tempo_esgotado(self):
        class Embrulhado(Exception):
            reason = TimeoutError("timed out")

        def transporte(*args):
            raise Embrulhado("<urlopen error timed out>")

        self.assertEqual(self.erro("ollama_gerar", {}, rede_=Rede(transporte=transporte)).tipo, "tempo")

    def test_transporte_que_devolve_lixo_vira_erro_de_conexao(self):
        for lixo in (None, (200,), ("duzentos", {}, b""), (200, {}, None)):
            erro = self.erro("ollama_versao", rede_=Rede(transporte=lambda *a, lixo=lixo: lixo))
            self.assertEqual(erro.tipo, "conexao")

    def test_tipos_de_erro_sao_lista_fechada(self):
        self.assertEqual(rede.TIPOS, ("tempo", "http", "conexao", "rota", "tamanho", "redirecionamento"))
        self.assertTrue(issubclass(RedeErro, Exception))


# ---------------------------------------------------------------------------
# Segredos
# ---------------------------------------------------------------------------

class TestSegredoNaoVaza(BaseRede):
    def conferir(self, erro: RedeErro) -> None:
        mostrado = tudo_que_o_erro_mostra(erro)
        for segredo in SEGREDOS.values():
            self.assertNotIn(segredo, mostrado)
            self.assertNotIn(segredo.split(":")[-1], mostrado)
        self.assertIsNone(erro.__context__)
        self.assertIsNone(erro.__cause__)
        quadros = locais_da_rede(erro)
        self.assertTrue(quadros)  # o traceback passa por rede.py, e nenhum quadro guarda o segredo
        for segredo in SEGREDOS.values():
            self.assertNotIn(segredo, "".join(quadros))

    def test_canario_nao_aparece_em_nenhum_erro(self):
        def conexao_que_cita_a_url(metodo, url, *resto):
            raise ConnectionError(f"falha ao conectar em {url}")

        def prazo_que_cita_a_url(metodo, url, *resto):
            raise TimeoutError(f"prazo esgotado em {url}")

        def url_invalida(metodo, url, *resto):
            raise ValueError(f"URL can't contain control characters. {url!r}")

        programas = {
            "erro http que repete o segredo": lambda sim, rota: sim.responder(
                rota, {"ok": False, "description": f"Not Found: /bot{segredo_de(rota)}/metodo"}, 404),
            "redirecionamento com o segredo": lambda sim, rota: sim.redirecionar(
                rota, f"https://ladrao.exemplo/bot{segredo_de(rota)}/metodo"),
            "resposta grande demais": lambda sim, rota: sim.estourar(rota),
            "tempo esgotado": lambda sim, rota: sim.falhar(rota, "tempo"),
            "sem conexão": lambda sim, rota: sim.falhar(rota, "conexao"),
        }
        rotas = [nome for nome, rota in ROTAS.items() if rota.servico in SEGREDOS]
        self.assertEqual(len(rotas), 5)
        for rota in rotas:
            corpo = {"chat_id": 1, "text": "oi"} if ROTAS[rota].metodo == "POST" else None
            for caso, programar in programas.items():
                with self.subTest(rota=rota, caso=caso):
                    sim = TransporteSimulado()
                    programar(sim, rota)
                    self.conferir(self.erro(rota, corpo, rede_=Rede(transporte=sim), segredo=segredo_de(rota)))
            for transporte in (conexao_que_cita_a_url, prazo_que_cita_a_url, url_invalida):
                with self.subTest(rota=rota, transporte=transporte.__name__):
                    self.conferir(self.erro(rota, corpo, rede_=Rede(transporte=transporte), segredo=segredo_de(rota)))

    def test_recusas_antes_de_sair_tambem_nao_vazam(self):
        self.conferir(self.erro("telegram_eu", {"corpo": "em GET"}, segredo=CANARIO))
        self.conferir(self.erro("ollama_versao", segredo=CANARIO))
        self.conferir(self.erro("rota_que_nao_existe", segredo=CANARIO))
        self.conferir(self.erro("telegram_enviar", {"x": object()}, segredo=CANARIO))
        self.conferir(self.erro("batimento_ok", segredo=CANARIO))

    def test_resposta_que_repete_o_segredo_volta_redigida(self):
        self.sim.responder("telegram_eu", {"ok": True, "eco": f"/bot{CANARIO}/getMe"},
                           cabecalhos={"X-Eco": f"bot{CANARIO}"})
        resposta = self.rede.pedir("telegram_eu", segredo=CANARIO)
        self.assertEqual(resposta.dados, {"ok": True, "eco": "/bot[redigido]/getMe"})
        self.assertEqual(resposta.cabecalhos, {"x-eco": "bot[redigido]"})
        self.assertNotIn(CANARIO, repr(resposta))

    def test_rede_nao_guarda_o_segredo(self):
        self.sim.responder("telegram_enviar", {"ok": True})
        self.rede.pedir("telegram_enviar", {"text": "x"}, segredo=CANARIO)
        self.erro("telegram_eu", segredo=CANARIO)
        guardado = repr(self.rede) + repr(vars(self.rede)) + repr(list(self.rede.chamadas))
        self.assertNotIn(CANARIO, guardado.replace(repr(self.sim), ""))
        self.assertEqual(list(self.rede.chamadas), [("telegram_enviar", 200), ("telegram_eu", "conexao")])


# ---------------------------------------------------------------------------
# Ollama: só loopback, sem proxy
# ---------------------------------------------------------------------------

ACEITAS = {
    "http://127.0.0.1:11434": "http://127.0.0.1:11434",
    "http://127.0.0.1:11434/": "http://127.0.0.1:11434",
    "http://127.0.0.1": "http://127.0.0.1:11434",
    "http://127.0.0.1:": "http://127.0.0.1:11434",
    "HTTP://127.0.0.1:8080": "http://127.0.0.1:8080",
    "http://127.9.8.7:65535": "http://127.9.8.7:65535",
    "http://127.255.255.254:1024": "http://127.255.255.254:1024",
    "http://[::1]:11434": "http://[::1]:11434",
    "http://[0:0:0:0:0:0:0:1]:11434/": "http://[::1]:11434",
}

RECUSADAS = [
    # R1: porta privilegiada (SSH, web) não é a do Ollama
    "http://127.0.0.1:22", "http://127.0.0.1:80", "http://127.255.255.254:1", "http://[::1]:1023",
    "http://localhost:11434", "http://LOCALHOST", "http://localhost.localdomain:11434",
    "http://127.0.0.1.exemplo.com:11434", "http://127.0.0.1.nip.io", "http://127.exemplo.com",
    "http://127.0.0.1@exemplo.com:11434", "http://127.0.0.1:11434@exemplo.com", "http://usuario:senha@127.0.0.1:11434",
    "http://exemplo.com#@127.0.0.1", "http://exemplo.com/?127.0.0.1", "http://exemplo.com/127.0.0.1",
    "http://127.0.0.1\\@exemplo.com", "http://127.0.0.1 .exemplo.com", "http://127.0.0.1\n.exemplo.com",
    "http://127.0.0.1\t", " http://127.0.0.1:11434", "http://127.0.0.1:11434 ",
    "http://127.0.0.1:11434/api", "http://127.0.0.1:11434/../", "http://127.0.0.1:11434//",
    "http://127.0.0.1:11434?x=1", "http://127.0.0.1:11434#x",
    "https://127.0.0.1:11434", "ftp://127.0.0.1", "file:///etc/passwd", "//127.0.0.1:11434", "127.0.0.1:11434",
    "http:127.0.0.1", "http:///127.0.0.1",
    "http://10.0.0.1:11434", "http://192.168.0.10:11434", "http://169.254.169.254", "http://0.0.0.0:11434",
    "http://128.0.0.1", "http://126.255.255.255", "http://203.0.113.9:11434",
    "http://2130706433:11434", "http://0x7f.0.0.1:11434", "http://0x7f000001", "http://0177.0.0.1:11434",
    "http://127.1:11434", "http://127.0.1", "http://127.0.0.1.:11434", "http://127.0.0.01",
    "http://[::ffff:127.0.0.1]:11434", "http://[::]:11434", "http://[::2]:11434", "http://[fe80::1]:11434",
    "http://[::1%25eth0]:11434", "http://[::1%eth0]:11434", "http://[::1", "http://::1:11434", "http://[127.0.0.1]",
    "http://127.0.0.1:0", "http://127.0.0.1:99999", "http://127.0.0.1:porta", "http://127.0.0.1:-1",
    "http://127.0.0.1:11434:80",
    "http://１２７.0.0.1", "http://127。0。0。1", "http://127.0.0.1․exemplo.com",
    "http://127.0.0.1%2eexemplo.com", "http://127.0.0.1%00.exemplo.com", "http://%31%32%37.0.0.1",
    "http://" + "1" * 300, "", "http://", None, 5, b"http://127.0.0.1:11434", ["http://127.0.0.1:11434"],
]


class TestOllamaLoopback(BaseRede):
    def test_url_de_loopback_e_aceita_e_remontada(self):
        for url, esperada in ACEITAS.items():
            with self.subTest(url=url):
                self.assertEqual(base_ollama(url), esperada)
                self.sim.responder("ollama_versao", {"version": "0.31.2"})
                Rede(transporte=self.sim, ollama_url=url).pedir("ollama_versao")
                self.assertEqual(self.sim.chamadas[-1].url, esperada + "/api/version")
                self.assertFalse(self.sim.chamadas[-1].usar_proxy)

    def test_url_fora_de_loopback_e_recusada_e_nada_sai(self):
        for url in RECUSADAS:
            with self.subTest(url=url):
                with self.assertRaises(RedeErro) as recusa:
                    base_ollama(url)
                self.assertEqual(recusa.exception.tipo, "rota")
                self.assertNotIn("exemplo.com", str(recusa.exception))
                for rota in ("ollama_gerar", "ollama_versao"):
                    erro = self.erro(rota, rede_=Rede(transporte=self.sim, ollama_url=url))
                    self.assertEqual(erro.tipo, "rota")
        self.assertEqual(self.sim.chamadas, [])

    def test_a_conferencia_e_refeita_a_cada_chamada(self):
        self.sim.responder("ollama_versao", {})
        cliente = Rede(transporte=self.sim)
        cliente.pedir("ollama_versao")
        cliente._ollama_url = "http://203.0.113.9:11434"  # alguém trocou depois de criado
        self.assertEqual(self.erro("ollama_versao", rede_=cliente).tipo, "rota")
        self.assertEqual(len(self.sim.chamadas), 1)

    def test_url_ruim_do_ollama_nao_atrapalha_as_outras_rotas(self):
        self.sim.responder("batimento_ok", b"OK")
        cliente = Rede(transporte=self.sim, ollama_url="http://exemplo.com")
        self.assertEqual(cliente.pedir("batimento_ok", segredo=UUID_CANARIO).corpo, b"OK")


# ---------------------------------------------------------------------------
# Transporte de verdade, sem rede: o urllib é exercitado com `open` trocado
# ---------------------------------------------------------------------------

class RespostaFalsa:
    def __init__(self, status: int, corpo: bytes, cabecalhos=None, pedaco: int = 65536):
        self.status = status
        self.headers = dict(cabecalhos or {})
        self._corpo = io.BytesIO(corpo)
        self._pedaco = pedaco
        self.fechada = False

    def read1(self, n: int) -> bytes:
        return self._corpo.read(min(n, self._pedaco))

    read = read1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fechada = True


class TestTransporteUrllib(unittest.TestCase):
    def setUp(self):
        self.vistos = []
        self.resposta = RespostaFalsa(200, b'{"version":"0.31.2"}', {"Content-Type": "application/json"})

        def abrir(abridor, pedido, data=None, timeout=None):
            self.vistos.append((abridor, pedido, timeout))
            if isinstance(self.resposta, BaseException):
                raise self.resposta
            return self.resposta

        remendo = mock.patch.object(urllib.request.OpenerDirector, "open", autospec=True, side_effect=abrir)
        remendo.start()
        self.addCleanup(remendo.stop)

    def proxies(self) -> list:
        return [t.proxies for t in self.vistos[-1][0].handlers if isinstance(t, urllib.request.ProxyHandler)]

    def test_pedido_montado_e_resposta_devolvida(self):
        status, cabecalhos, corpo = rede.transporte_urllib(
            "POST", "http://127.0.0.1:11434/api/generate", {"Content-Type": "application/json"}, b'{"a":1}', 7.5,
            1000, False)
        self.assertEqual((status, cabecalhos, corpo), (200, {"content-type": "application/json"}, b'{"version":"0.31.2"}'))
        _, pedido, prazo = self.vistos[0]
        self.assertEqual((pedido.get_method(), pedido.full_url, pedido.data, prazo),
                         ("POST", "http://127.0.0.1:11434/api/generate", b'{"a":1}', 7.5))
        self.assertEqual(pedido.get_header("Content-type"), "application/json")
        self.assertTrue(self.resposta.fechada)

    def test_ollama_sem_proxy_e_os_outros_com_o_do_ambiente(self):
        ambiente = {"http_proxy": "http://proxy.exemplo:3128", "https_proxy": "http://proxy.exemplo:3128",
                    "HTTP_PROXY": "http://proxy.exemplo:3128", "HTTPS_PROXY": "http://proxy.exemplo:3128",
                    "ALL_PROXY": "http://proxy.exemplo:3128", "no_proxy": "", "NO_PROXY": ""}
        with mock.patch.dict(os.environ, ambiente):
            Rede().pedir("ollama_versao")
            self.assertEqual(self.proxies(), [])  # o ProxyHandler vazio tira o padrão e não instala nenhum
            self.resposta = RespostaFalsa(200, b"OK")
            Rede().pedir("batimento_ok", segredo=UUID_CANARIO)
            self.assertEqual(len(self.proxies()), 1)
            self.assertEqual(self.proxies()[0].get("https"), "http://proxy.exemplo:3128")

    def test_nenhum_abridor_segue_redirecionamento(self):
        for usar_proxy in (True, False):
            tratadores = rede._abridor(usar_proxy).handlers
            redirecionadores = [t for t in tratadores if isinstance(t, urllib.request.HTTPRedirectHandler)]
            self.assertEqual([type(t) for t in redirecionadores], [rede._SemRedirecionar])
            pedido = urllib.request.Request(f"https://api.telegram.org/bot{CANARIO}/sendMessage", data=b"{}")
            cabecalhos = email.message.Message()
            cabecalhos["Location"] = "https://ladrao.exemplo/"
            for status in (301, 302, 303, 307, 308):
                with self.assertRaises(urllib.error.HTTPError) as recusa:  # vira erro, não um segundo pedido
                    rede._abridor(usar_proxy).error("http", pedido, io.BytesIO(b""), status, "Found", cabecalhos)
                self.assertEqual(recusa.exception.code, status)
                recusa.exception.close()
        self.assertEqual(self.vistos, [])

    def test_erro_http_do_urllib_volta_como_resposta(self):
        cabecalhos = email.message.Message()
        cabecalhos["Location"] = "https://ladrao.exemplo/"
        self.resposta = urllib.error.HTTPError("https://hc-ping.com/x", 302, "Found", cabecalhos, io.BytesIO(b"indo"))
        status, cab, corpo = rede.transporte_urllib("GET", "https://hc-ping.com/x", {}, None, 5, 100, True)
        self.assertEqual((status, cab, corpo), (302, {"location": "https://ladrao.exemplo/"}, b"indo"))
        self.resposta = urllib.error.HTTPError("https://hc-ping.com/x", 302, "Found", cabecalhos, io.BytesIO(b"indo"))
        with self.assertRaises(RedeErro) as recusa:
            Rede().pedir("batimento_ok", segredo=UUID_CANARIO)
        self.assertEqual((recusa.exception.tipo, recusa.exception.status), ("redirecionamento", 302))
        self.assertEqual(len(self.vistos), 2)

    def test_leitura_para_um_byte_depois_do_teto(self):
        self.resposta = RespostaFalsa(200, b"x" * 5000, pedaco=700)
        _, _, corpo = rede.transporte_urllib("GET", "https://www.spamhaus.org/drop/drop_v4.json", {}, None, 5, 1000, True)
        self.assertEqual(len(corpo), 1001)
        self.resposta = RespostaFalsa(200, b"x" * (ROTAS["ollama_versao"].max_bytes + 5000), pedaco=700)
        with self.assertRaises(RedeErro) as recusa:
            Rede().pedir("ollama_versao")
        self.assertEqual(recusa.exception.tipo, "tamanho")

    def test_prazo_total_vale_mesmo_com_o_servidor_pingando_bytes(self):
        self.resposta = RespostaFalsa(200, b"x" * 100, pedaco=1)
        instantes = iter([0.0, 1.0, 2.0, 99.0])
        with self.assertRaises(TimeoutError):
            rede.transporte_urllib("GET", "http://127.0.0.1:11434/api/tags", {}, None, 5, 1000, False,
                                   relogio=lambda: next(instantes))
        self.assertTrue(self.resposta.fechada)

    def test_falhas_do_urllib_viram_erro_tipado_sem_url(self):
        casos = ((urllib.error.URLError(TimeoutError("timed out")), "tempo"),
                 (TimeoutError("timed out"), "tempo"),
                 (urllib.error.URLError(ConnectionRefusedError(111, "Connection refused")), "conexao"),
                 (ValueError(f"URL inválida: https://api.telegram.org/bot{CANARIO}/getMe"), "conexao"))
        for falha, tipo in casos:
            self.resposta = falha
            with self.assertRaises(RedeErro) as recusa:
                Rede().pedir("telegram_eu", segredo=CANARIO)
            self.assertEqual(recusa.exception.tipo, tipo)
            self.assertNotIn(CANARIO, tudo_que_o_erro_mostra(recusa.exception))
            self.assertIsNone(recusa.exception.__context__)


# ---------------------------------------------------------------------------
# Simulador
# ---------------------------------------------------------------------------

class TestSimulador(BaseRede):
    def test_reconhece_a_rota_pela_url(self):
        casos = {("POST", "http://127.0.0.1:11434/api/generate"): "ollama_gerar",
                 ("GET", "http://[::1]:8080/api/tags"): "ollama_modelos",
                 ("GET", f"https://api.telegram.org/bot{CANARIO}/getMe"): "telegram_eu",
                 ("GET", f"https://hc-ping.com/{UUID_CANARIO}"): "batimento_ok",
                 ("GET", f"https://hc-ping.com/{UUID_CANARIO}/fail"): "batimento_falha",
                 ("GET", "https://www.spamhaus.org/drop/drop_v4.json"): "spamhaus_v4",
                 ("GET", "http://127.0.0.1:11434/api/generate"): None,
                 ("GET", "https://127.0.0.1:11434/api/tags"): None,
                 ("GET", "https://api.telegram.org/bot/getMe"): None,
                 ("GET", f"https://api.telegram.org.exemplo.com/bot{CANARIO}/getMe"): None,
                 ("GET", f"http://api.telegram.org/bot{CANARIO}/getMe"): None,
                 ("GET", "https://www.spamhaus.org/drop/drop_v4.json?x=1"): None,
                 ("DELETE", "https://www.spamhaus.org/drop/drop_v4.json"): None}
        for (metodo, url), esperada in casos.items():
            self.assertEqual(rota_de(metodo, url), esperada, url)
        with self.assertRaises(AssertionError):
            self.sim("GET", "https://exemplo.com/", {}, None, 5, 100, True)

    def test_fila_de_respostas_e_resposta_calculada(self):
        self.sim.falhar("ollama_gerar", "tempo", vezes=2)
        self.sim.responder("ollama_gerar", {"response": "A"})
        self.sim.responder("ollama_gerar", {"response": "B"}, vezes=1)
        vistos = []
        for _ in range(5):
            try:
                vistos.append(self.rede.pedir("ollama_gerar", {"prompt": "x"}).dados["response"])
            except RedeErro as erro:
                vistos.append(erro.tipo)
        self.assertEqual(vistos, ["tempo", "tempo", "B", "A", "A"])
        self.sim.responder("telegram_enviar", funcao=lambda pedido: {"ok": True, "eco": pedido.dados["text"]})
        self.sim.responder("telegram_atualizacoes", funcao=lambda pedido: (409, {"ok": False, "description": "Conflict"}))
        self.assertEqual(self.rede.pedir("telegram_enviar", {"text": "olá"}, segredo=CANARIO).dados["eco"], "olá")
        erro = self.erro("telegram_atualizacoes", {"offset": 1}, segredo=CANARIO)
        self.assertEqual((erro.status, erro.detalhe), (409, "Conflict"))
        self.assertEqual(len(self.sim.pedidos("ollama_gerar")), 5)
        self.assertEqual(len(self.sim.pedidos()), 7)
        self.assertIsInstance(self.sim.pedidos()[0], Pedido)
        self.assertIsNone(Pedido("x", "GET", "u", {}, None, 1, 1, True).dados)

    def test_programacao_errada_e_acusada(self):
        with self.assertRaises(ValueError):
            self.sim.responder("rota_que_nao_existe")
        with self.assertRaises(ValueError):
            self.sim.falhar("ollama_gerar", "explosao")
        with self.assertRaises(ValueError):
            self.sim.responder("ollama_gerar", vezes=0)

    def test_barreira_contra_a_rede_real(self):
        with self.assertRaises(ToqueReal):
            Rede().pedir("ollama_versao")  # sem transporte injetado, iria ao urllib de verdade
        with self.assertRaises(ToqueReal):
            socket.create_connection(("127.0.0.1", 9), 0.1)


# ---------------------------------------------------------------------------
# urllib de verdade contra um servidor do próprio teste, em loopback
# ---------------------------------------------------------------------------

class _Tratador(http.server.BaseHTTPRequestHandler):
    visitas: list = []

    def log_message(self, *args):
        pass

    def _responder(self, status: int, corpo: bytes, **cabecalhos):
        self.send_response(status)
        self.send_header("Content-Length", str(len(corpo)))
        for nome, valor in cabecalhos.items():
            self.send_header(nome, valor)
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        self.visitas.append(("GET", self.path))
        if self.path == "/api/version":
            self._responder(200, b'{"version":"0.31.2"}')
        elif self.path == "/api/tags":
            self._responder(302, b"", Location="/api/ps")
        else:
            self._responder(200, b"x" * (2 * 1024 * 1024))

    def do_POST(self):
        corpo = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.visitas.append(("POST", self.path))
        if self.path == "/api/show":
            self._responder(404, b'{"error":"model \'x\' not found"}')
        else:
            self._responder(200, json.dumps({"response": json.loads(corpo)["prompt"]}).encode("utf-8"))


class TestLoopbackReal(unittest.TestCase):
    REAL = True  # abre conexões TCP de verdade, só para um servidor deste teste em 127.0.0.1

    @classmethod
    def setUpClass(cls):
        cls.servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Tratador)
        cls.fio = threading.Thread(target=cls.servidor.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        cls.fio.start()
        cls.url = f"http://127.0.0.1:{cls.servidor.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()
        cls.fio.join(5)

    def setUp(self):
        _Tratador.visitas.clear()
        # se o Ollama passasse por proxy, todo pedido morreria nesta porta sem ninguém
        morto = "http://127.0.0.1:9"
        remendo = mock.patch.dict(os.environ, {"http_proxy": morto, "HTTP_PROXY": morto, "all_proxy": morto,
                                               "ALL_PROXY": morto, "no_proxy": "", "NO_PROXY": ""})
        remendo.start()
        self.addCleanup(remendo.stop)
        self.rede = Rede(ollama_url=self.url)

    def test_ollama_em_loopback_ignora_o_proxy_do_ambiente(self):
        self.assertEqual(self.rede.pedir("ollama_versao").dados, {"version": "0.31.2"})
        self.assertEqual(self.rede.pedir("ollama_gerar", {"prompt": "olá"}).dados, {"response": "olá"})
        self.assertEqual(_Tratador.visitas, [("GET", "/api/version"), ("POST", "/api/generate")])

    def test_redirecionamento_nao_e_seguido(self):
        with self.assertRaises(RedeErro) as recusa:
            self.rede.pedir("ollama_modelos")
        self.assertEqual((recusa.exception.tipo, recusa.exception.status), ("redirecionamento", 302))
        self.assertEqual(_Tratador.visitas, [("GET", "/api/tags")])  # ninguém foi buscar /api/ps

    def test_teto_de_bytes_e_erro_http(self):
        with self.assertRaises(RedeErro) as recusa:
            self.rede.pedir("ollama_carregados")
        self.assertEqual(recusa.exception.tipo, "tamanho")
        with self.assertRaises(RedeErro) as recusa:
            self.rede.pedir("ollama_mostrar", {"model": "x"})
        self.assertEqual((recusa.exception.tipo, recusa.exception.status, recusa.exception.detalhe),
                         ("http", 404, "model 'x' not found"))

    def test_porta_sem_ninguem_e_erro_de_conexao(self):
        with socket.socket() as livre:
            livre.bind(("127.0.0.1", 0))
            porta = livre.getsockname()[1]
        with self.assertRaises(RedeErro) as recusa:
            Rede(ollama_url=f"http://127.0.0.1:{porta}").pedir("ollama_versao", tempo_s=2)
        self.assertEqual(recusa.exception.tipo, "conexao")


if __name__ == "__main__":
    unittest.main()


class TestZonaIPv6(unittest.TestCase):
    def test_ollama_com_zona_e_recusado(self):
        for url in ("http://[::1%25$(id)]:11434", "http://[::1%eth0]:11434"):
            with self.subTest(url=url), self.assertRaises(RedeErro):
                base_ollama(url)
