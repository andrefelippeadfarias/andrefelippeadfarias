"""Testes do servidor HTTP do painel, com socket de verdade em 127.0.0.1 (porta 0)."""

from __future__ import annotations

import gzip
import http.client
import json
import os
import random
import shutil
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from guardiao.painel import contrato, servidor, vitais
from guardiao.painel.demonstracao import FonteDemonstracao
from guardiao.painel.servidor import criar_servidor
from guardiao import tempo

SEGURANCA = ("Content-Security-Policy", "X-Content-Type-Options", "Referrer-Policy", "X-Frame-Options",
             "Cross-Origin-Opener-Policy")


class FonteQueQuebra:
    def instantaneo(self):
        raise RuntimeError("/etc/segredo")

    def config(self):
        return None

    def deixar(self, comando, argumentos):
        raise RuntimeError("x")

    def respostas(self, ids):
        return []


class BaseServidor(unittest.TestCase):
    REAL = True
    TIMEOUT = 2.0
    PRAZO_CABECALHOS = contrato.PRAZO_CABECALHOS_S
    PRAZO_CORPO = contrato.PRAZO_CORPO_S
    FONTE = None

    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp(prefix="painel-estatico-"))
        self.addCleanup(shutil.rmtree, self.pasta, True)
        (self.pasta / "index.html").write_text("<!DOCTYPE html><title>Painel do Guardião</title>", encoding="utf-8")
        (self.pasta / "js").mkdir()
        (self.pasta / "js" / "app.js").write_text("console.log(1);", encoding="utf-8")
        (self.pasta / "x.py").write_text("print(1)", encoding="utf-8")
        fora = Path(tempfile.mkdtemp(prefix="painel-fora-"))
        self.addCleanup(shutil.rmtree, fora, True)
        (fora / "segredo.js").write_text("segredo", encoding="utf-8")
        os.symlink(fora / "segredo.js", self.pasta / "link.js")
        self.linhas: list = []
        fonte = self.FONTE() if self.FONTE else FonteDemonstracao(tempo.agora, random.Random(1).randbytes, semente=3)
        self.srv, self.api, self.historico = criar_servidor(fonte=fonte, porta=0, estatico=self.pasta,
                                                            demonstracao=True, com_threads=False,
                                                            timeout_s=self.TIMEOUT, registrar=self.linhas.append,
                                                            prazo_cabecalhos_s=self.PRAZO_CABECALHOS,
                                                            prazo_corpo_s=self.PRAZO_CORPO)
        self.porta = self.srv.server_address[1]
        self.host = f"127.0.0.1:{self.porta}"
        t = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()
        self.addCleanup(t.join, 5)
        self.addCleanup(self.srv.encerrar)

    def pedir(self, metodo, caminho, corpo=None, cabecalhos=None):
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=5)
        self.addCleanup(c.close)
        cab = {"Host": self.host}
        if metodo == "POST":
            cab["Origin"] = "http://" + self.host
        cab.update(cabecalhos or {})
        if isinstance(corpo, dict):
            corpo = json.dumps(corpo).encode("utf-8")
        c.request(metodo, caminho, body=corpo, headers=cab)
        r = c.getresponse()
        return r, r.read()

    def cru(self, dados: bytes, ler=True) -> bytes:
        s = socket.create_connection(("127.0.0.1", self.porta), timeout=5)
        self.addCleanup(s.close)
        s.sendall(dados)
        if not ler:
            return b""
        partes = []
        while True:
            try:
                bloco = s.recv(65536)
            except (ConnectionResetError, socket.timeout):
                break
            if not bloco:
                break
            partes.append(bloco)
        return b"".join(partes)

    def status_cru(self, dados: bytes) -> int:
        resposta = self.cru(dados)
        return int(resposta.split(b" ", 2)[1])

    def assertSeguro(self, r):
        for nome in SEGURANCA:
            self.assertIsNotNone(r.getheader(nome), nome)
        self.assertEqual(r.getheader("Server"), "guardiao-painel")
        self.assertEqual(r.getheader("Connection"), "close")


class TestArquivos(BaseServidor):
    REAL = True
    def test_raiz_e_js(self):
        r, corpo = self.pedir("GET", "/")
        self.assertEqual(r.status, 200)
        self.assertIn("Painel do Guardião", corpo.decode("utf-8"))
        self.assertEqual(r.getheader("Content-Type"), "text/html; charset=utf-8")
        self.assertEqual(r.getheader("Cache-Control"), "no-cache")
        self.assertSeguro(r)
        r, corpo = self.pedir("GET", "/estatico/js/app.js?v=1")
        self.assertEqual((r.status, corpo), (200, b"console.log(1);"))
        self.assertEqual(r.getheader("Content-Type"), "text/javascript; charset=utf-8")
        self.assertTrue(any(l.startswith("GET /estatico/js/app.js 200") for l in self.linhas), self.linhas)

    def test_travessia(self):
        for caminho in ("/estatico/../segredo", "/estatico/%2e%2e/x", "/estatico/..%2fx", "/estatico//etc/passwd",
                        "/estatico/a\\b", "/estatico/x.py", "/estatico/", "/estatico/js", "/estatico/link.js",
                        "/estatico/JS/app.js", "/estatico/nada.js", "/outro", "/index.html"):
            with self.subTest(caminho=caminho):
                resposta = self.cru(f"GET {caminho} HTTP/1.0\r\nHost: {self.host}\r\n\r\n".encode())
                self.assertTrue(resposta.startswith(b"HTTP/1.0 404"), resposta[:80])
                self.assertNotIn(b"segredo", resposta.split(b"\r\n\r\n", 1)[1])
                self.assertIn(b"Content-Security-Policy", resposta)

    def test_host_errado_e_post_em_arquivo(self):
        r, _ = self.pedir("GET", "/", cabecalhos={"Host": "evil.com"})
        self.assertEqual(r.status, 421)
        self.assertSeguro(r)
        r, _ = self.pedir("POST", "/", b"")
        self.assertEqual(r.status, 405)


class TestLimites(BaseServidor):
    REAL = True
    TIMEOUT = 0.5

    def test_metodos(self):
        for metodo in ("PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "FOO"):
            self.assertEqual(self.status_cru(f"{metodo} / HTTP/1.0\r\nHost: {self.host}\r\n\r\n".encode()), 405)
        r, _ = self.pedir("HEAD", "/")
        self.assertEqual(r.status, 405)

    def test_post_sem_tamanho_grande_e_transfer_encoding(self):
        base = f"POST /api/entrar HTTP/1.0\r\nHost: {self.host}\r\nOrigin: http://{self.host}\r\n"
        self.assertEqual(self.status_cru((base + "\r\n").encode()), 411)
        self.assertEqual(self.status_cru((base + "Content-Length: 999999999\r\n\r\n").encode()), 413)
        self.assertEqual(self.status_cru((base + f"Content-Length: {contrato.MAX_CORPO_HTTP + 1}\r\n\r\n").encode()),
                         413)
        self.assertEqual(self.status_cru((base + "Transfer-Encoding: chunked\r\n\r\n").encode()), 400)
        self.assertEqual(self.status_cru((base + "Content-Length: -1\r\n\r\n").encode()), 400)
        # corpo menor que o anunciado: o servidor espera até o prazo do socket e fecha sem responder
        self.assertEqual(self.cru((base + "Content-Length: 10\r\n\r\nabc").encode()), b"")

    def test_cabecalho_grande(self):
        resposta = self.cru(f"GET / HTTP/1.0\r\nHost: {self.host}\r\nX-A: {'a' * 20480}\r\n\r\n".encode())
        self.assertTrue(resposta.startswith(b"HTTP/1.0 431"), resposta[:60])
        self.assertIn(b"cabecalho_grande", resposta)
        resposta = self.cru(b"GET /" + b"a" * 20000 + b" HTTP/1.0\r\n\r\n")
        self.assertTrue(resposta.startswith(b"HTTP/1.0 431"), resposta[:60])

    def test_linha_quebrada(self):
        self.assertEqual(self.status_cru(b"lixo\r\n\r\n"), 400)

    def test_conexao_lenta_e_fechada(self):
        s = socket.create_connection(("127.0.0.1", self.porta), timeout=5)
        self.addCleanup(s.close)
        inicio = time.monotonic()
        self.assertEqual(s.recv(100), b"")
        self.assertLess(time.monotonic() - inicio, 4)

    def test_cheio(self):
        self.srv._vagas = threading.BoundedSemaphore(1)
        lenta = socket.create_connection(("127.0.0.1", self.porta), timeout=5)
        self.addCleanup(lenta.close)
        time.sleep(0.1)
        resposta = self.cru(f"GET / HTTP/1.0\r\nHost: {self.host}\r\n\r\n".encode())
        self.assertTrue(resposta.startswith(b"HTTP/1.0 503"), resposta[:60])
        self.assertIn(b'"cheio"', resposta)


class TestDevagar(BaseServidor):
    """Prazo total por pedido (W-02): quem manda um byte de cada vez não segura a vaga."""

    REAL = True
    TIMEOUT = 0.5
    PRAZO_CABECALHOS = 1.0
    PRAZO_CORPO = 1.0

    def _gotejar(self, inicio: bytes, gota: bytes, intervalo=0.2, limite=4.0) -> tuple:
        s = socket.create_connection(("127.0.0.1", self.porta), timeout=5)
        self.addCleanup(s.close)
        s.sendall(inicio)
        comeco = time.monotonic()
        s.settimeout(intervalo)
        recebido = b""
        while time.monotonic() - comeco < limite:
            try:
                s.sendall(gota)
            except OSError:
                break
            try:
                bloco = s.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            if not bloco:
                break
            recebido += bloco
        return time.monotonic() - comeco, recebido

    def test_cabecalhos_gota_a_gota(self):
        duracao, recebido = self._gotejar(f"GET / HTTP/1.0\r\nHost: {self.host}\r\nX-A: ".encode(), b"a")
        self.assertLess(duracao, 2.0)
        self.assertTrue(recebido == b"" or recebido.startswith(b"HTTP/1.0 408"), recebido[:60])

    def test_corpo_gota_a_gota(self):
        inicio = (f"POST /api/entrar HTTP/1.0\r\nHost: {self.host}\r\nOrigin: http://{self.host}\r\n"
                  f"Content-Length: 60000\r\n\r\n").encode()
        duracao, recebido = self._gotejar(inicio, b"a")
        self.assertLess(duracao, 2.0)
        self.assertTrue(recebido == b"" or recebido.startswith(b"HTTP/1.0 408"), recebido[:60])
        if recebido:
            self.assertIn(b'"devagar"', recebido)

    def test_pedido_rapido_continua(self):
        r, corpo = self.pedir("GET", "/api/sessao")
        self.assertEqual(r.status, 200)
        r, _ = self.pedir("POST", "/api/entrar", {"senha": "errada-errada-x"})
        self.assertEqual(r.status, 401)


class TestDevagarVagas(BaseServidor):
    """33 conexões lentas (mais que as 32 vagas): o prazo total devolve as vagas."""

    REAL = True
    TIMEOUT = 3.0  # prazo sem dados bem maior que o intervalo das gotas: só o prazo total as derruba
    PRAZO_CABECALHOS = 1.0
    PRAZO_CORPO = 1.0

    def test_33_lentas_liberam_as_vagas(self):
        lentas = []
        for _ in range(33):
            s = socket.create_connection(("127.0.0.1", self.porta), timeout=5)
            self.addCleanup(s.close)
            s.sendall(b"GET / HTTP/1.0\r\n")
            lentas.append(s)
        parar = threading.Event()

        def gotejar():  # mais rápido que o prazo sem dados, e sem parar enquanto o teste corre
            while not parar.is_set():
                for s in lentas:
                    try:
                        s.sendall(b"X")
                    except OSError:
                        pass
                parar.wait(0.2)

        t = threading.Thread(target=gotejar, daemon=True)
        t.start()
        self.addCleanup(t.join, 2)
        self.addCleanup(parar.set)
        time.sleep(2.0)
        r, _ = self.pedir("GET", "/")
        self.assertEqual(r.status, 200)


class TestErroInterno(BaseServidor):
    REAL = True
    FONTE = FonteQueQuebra

    def test_500_com_cabecalhos(self):
        r, corpo = self.pedir("POST", "/api/entrar", {"senha": contrato.SENHA_DEMONSTRACAO})
        cookie = r.getheader("Set-Cookie").split(";")[0]
        r, corpo = self.pedir("GET", "/api/instantaneo", cabecalhos={"Cookie": cookie})
        self.assertEqual(r.status, 500)
        self.assertSeguro(r)
        self.assertEqual(r.getheader("Cache-Control"), "no-store")
        self.assertEqual(json.loads(corpo)["erro"], "erro_interno")
        self.assertNotIn(b"segredo", corpo)


class TestFluxo(BaseServidor):
    REAL = True
    def test_fluxo_completo_em_demonstracao(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")
        r, corpo = self.pedir("GET", "/api/sessao")
        self.assertEqual(r.status, 200)
        self.assertSeguro(r)
        self.assertEqual(r.getheader("Cache-Control"), "no-store")
        self.assertTrue(json.loads(corpo)["demonstracao"])

        r, corpo = self.pedir("POST", "/api/entrar", {"senha": contrato.SENHA_DEMONSTRACAO})
        self.assertEqual(r.status, 200, corpo)
        biscoito = r.getheader("Set-Cookie")
        self.assertIn("HttpOnly", biscoito)
        self.assertIn("SameSite=Strict", biscoito)
        self.assertIn("Path=/", biscoito)
        self.assertNotIn("Secure", biscoito)
        cookie = biscoito.split(";")[0]
        csrf = json.loads(corpo)["csrf"]
        cab = {"Cookie": "outro=1; " + cookie, "X-Guardiao-CSRF": csrf}

        r, corpo = self.pedir("GET", "/api/instantaneo", cabecalhos=dict(cab, **{"Accept-Encoding": "gzip"}))
        self.assertEqual(r.status, 200)
        self.assertEqual(r.getheader("Content-Encoding"), "gzip")
        d = json.loads(gzip.decompress(corpo))
        self.assertEqual(contrato.conferir_instantaneo(d), [])
        etag = r.getheader("ETag")
        r, corpo = self.pedir("GET", "/api/instantaneo", cabecalhos=dict(cab, **{"If-None-Match": etag}))
        self.assertIn(r.status, (200, 304))
        if r.status == 304:
            self.assertEqual(corpo, b"")

        self.historico.acrescentar(vitais.ponto(None, None, 1797000000, 1, 1.0))
        r, corpo = self.pedir("GET", "/api/pulso?seq=0", cabecalhos=cab)
        self.assertEqual(r.status, 200)
        self.assertEqual(json.loads(corpo)["vitais"][0]["seq"], 1)

        r, corpo = self.pedir("POST", "/api/comando", {"comando": "retomar", "argumentos": {}}, cabecalhos=cab)
        self.assertEqual(r.status, 200, corpo)
        self.assertRegex(json.loads(corpo)["id"], "^[0-9a-f]{32}$")

        r, corpo = self.pedir("POST", "/api/sair", b"", cabecalhos=cab)
        self.assertEqual(r.status, 200)
        self.assertIn("Max-Age=0", r.getheader("Set-Cookie"))
        r, _ = self.pedir("GET", "/api/pulso?seq=0", cabecalhos=cab)
        self.assertEqual(r.status, 401)

    def test_cookie_secure_com_https(self):
        self.api.configurar({"https": True})
        r, _ = self.pedir("POST", "/api/entrar", {"senha": contrato.SENHA_DEMONSTRACAO})
        self.assertIn("; Secure", r.getheader("Set-Cookie"))

    def test_404_api(self):
        r, corpo = self.pedir("GET", "/api/nada")
        self.assertEqual(r.status, 404)
        self.assertSeguro(r)


class TestPecas(unittest.TestCase):
    def test_ler_cookie(self):
        bom = "a" * 64
        self.assertEqual(servidor.ler_cookie(f"x=1; guardiao_sessao={bom}"), bom)
        for ruim in (None, "guardiao_sessao=ABC", "guardiao_sessao=" + "a" * 65, "x=1", "a" * 9000):
            self.assertIsNone(servidor.ler_cookie(ruim))

    def test_ler_proc(self):
        self.assertIsNone(servidor.ler_proc("/etc/passwd"))
        self.assertIsNone(servidor.ler_proc("/proc/nao-existe"))
        self.assertIsNone(servidor.ler_proc(None))
        texto = servidor.ler_proc("/proc/loadavg")
        self.assertTrue(texto is None or isinstance(texto, str))

    def test_laco_vitais_nao_morre(self):
        historico = vitais.Historico()
        parar = threading.Event()
        chamadas = []

        def ler(caminho):
            chamadas.append(caminho)
            if len(chamadas) > 12:
                parar.set()
            raise OSError("x")

        servidor.laco_vitais(historico, parar, ler=ler, intervalo_s=0.01)
        self.assertGreaterEqual(len(historico.janela("15min")["pontos"]), 2)

        class Quebrado:
            def acrescentar(self, _):
                parar.set()
                raise RuntimeError("x")

        parar.clear()
        servidor.laco_vitais(Quebrado(), parar, ler=lambda c: None, intervalo_s=0.01)

    def test_vigiar(self):
        pasta = Path(tempfile.mkdtemp(prefix="painel-senha-"))
        self.addCleanup(shutil.rmtree, pasta, True)
        senha = pasta / "senha.json"
        senha.write_text("{}", encoding="utf-8")

        class Sess:
            derrubadas = 0

            def derrubar_todas(self):
                Sess.derrubadas += 1

        class ApiFalsa:
            cfgs: list = []

            def configurar(self, c):
                self.cfgs.append(c)

        class Fonte:
            publicado = {"config": {"painel": {"sessao_min": 10}}, "config_sha": "a"}

            def config(self):
                return self.publicado

        estado, api, fonte = {}, ApiFalsa(), Fonte()
        servidor.vigiar_uma_vez(estado, api=api, sessoes=Sess(), fonte=fonte, arquivo_senha=senha)
        servidor.vigiar_uma_vez(estado, api=api, sessoes=Sess(), fonte=fonte, arquivo_senha=senha)
        self.assertEqual((Sess.derrubadas, api.cfgs), (0, [{"sessao_min": 10}]))
        senha.write_text("{ }", encoding="utf-8")
        fonte.publicado = {"config": {"painel": {"sessao_min": 20}}, "config_sha": "b"}
        servidor.vigiar_uma_vez(estado, api=api, sessoes=Sess(), fonte=fonte, arquivo_senha=senha)
        self.assertEqual(Sess.derrubadas, 1)
        self.assertEqual(api.cfgs[-1], {"sessao_min": 20})

        parar = threading.Event()
        parar.set()
        servidor.laco_vigilancia(parar, api=api, sessoes=Sess(), fonte=fonte, arquivo_senha=None)

    def test_montar_resposta(self):
        bruto = servidor.montar_resposta(304, b"xx")
        self.assertNotIn(b"Content-Length", bruto)
        self.assertTrue(bruto.endswith(b"\r\n\r\n"))


class TestPrincipal(unittest.TestCase):
    REAL = True

    def test_sobe_e_encerra(self):
        subiu = []
        codigo = []
        t = threading.Thread(target=lambda: codigo.append(servidor.principal(
            ["--demonstracao", "--porta", "0"], ao_subir=subiu.append)), daemon=True)
        t.start()
        fim = time.monotonic() + 10
        while not subiu and time.monotonic() < fim:
            time.sleep(0.02)
        self.assertTrue(subiu)
        srv = subiu[0]
        self.assertEqual(srv.server_address[0], "127.0.0.1")
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
        c.request("GET", "/api/sessao", headers={"Host": f"127.0.0.1:{srv.server_address[1]}"})
        self.assertEqual(c.getresponse().status, 200)
        c.close()
        srv.shutdown()
        t.join(10)
        self.assertEqual(codigo, [0])

    def test_porta_invalida(self):
        self.assertEqual(servidor.principal(["--demonstracao", "--porta", "70000"]), 2)

    def test_porta_publicada(self):
        class Fonte:
            def __init__(self, valores):
                self.valores = list(valores)

            def config(self):
                return self.valores.pop(0) if self.valores else None

        avisos = []
        self.assertEqual(servidor._porta_publicada(Fonte([{"config": {"painel": {"porta": 9001}}}]), 5,
                                                   avisos.append), 9001)
        self.assertEqual(servidor._porta_publicada(Fonte([{"config": {}}]), 5, avisos.append),
                         contrato.PORTA_PADRAO)
        self.assertEqual(servidor._porta_publicada(Fonte([]), 0, avisos.append), contrato.PORTA_PADRAO)
        self.assertEqual(avisos, [])
        self.assertEqual(servidor._porta_publicada(Fonte([None, {"config": {"painel": {"porta": 9002}}}]), 5,
                                                   avisos.append), 9002)
        self.assertEqual(avisos, ["aguardando o Guardião publicar o config"])


if __name__ == "__main__":
    unittest.main()
