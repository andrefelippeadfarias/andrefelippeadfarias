"""O servidor HTTP do painel: socket, threads e relógio (docs/painel.md, seção 6).

É o único módulo do painel que fala com a rede e lê a hora. As rotas ficam em `api.py`;
aqui só se interpreta o HTTP, com limites apertados, e se servem os arquivos da tela.
Escuta sempre em 127.0.0.1. Cada conexão atende um pedido e fecha.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import secrets
import signal
import socket
import stat
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import guardiao
from guardiao import higiene, tempo
from guardiao.painel import autenticacao, contrato, vitais
from guardiao.painel.api import Api, Pedido
from guardiao.painel.demonstracao import FonteDemonstracao
from guardiao.painel.troca import FonteReal

VERSAO = guardiao.__version__
PASTA_ESTATICA = Path(__file__).resolve().parent / "estatico"
LIMITE_CABECALHOS = 16 * 1024
MAX_ARQUIVO = 2 * 1024 * 1024
MAX_PROC = 256 * 1024
MAX_CONEXOES = 32
TEMPO_SOCKET_S = 15.0
MINIMO_GZIP = 1024
INTERVALO_VITAIS_S = 1.0
INTERVALO_VIGIA_S = 5.0
ESPERA_CONFIG_S = 60
NOME_COOKIE = "guardiao_sessao"
_E_COOKIE = re.compile(r"[0-9a-f]{64}")
_E_ESTATICO = re.compile(r"[a-z0-9_./-]+")
TIPOS = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
    ".ico": "image/x-icon", ".json": "application/json; charset=utf-8", ".woff2": "font/woff2",
}
CABECALHOS_SEGURANCA = (
    ("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                                "connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'self'; "
                                "frame-ancestors 'none'"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Frame-Options", "DENY"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
)
_RAZOES = {200: "OK", 304: "Not Modified", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden",
           404: "Not Found", 405: "Method Not Allowed", 408: "Request Timeout", 409: "Conflict", 411: "Length Required",
           413: "Payload Too Large", 421: "Misdirected Request", 423: "Locked", 429: "Too Many Requests",
           431: "Request Header Fields Too Large", 500: "Internal Server Error", 503: "Service Unavailable"}
_ERRO_POR_STATUS = {400: "pedido_invalido", 404: "nao_encontrado", 405: "metodo", 408: "pedido_invalido",
                    411: "sem_tamanho", 413: "grande_demais", 414: "cabecalho_grande", 431: "cabecalho_grande",
                    503: "cheio"}
_MENSAGEM_POR_ERRO = {
    "pedido_invalido": "O pedido veio num formato que o painel não entende.",
    "nao_encontrado": "Não achei o que foi pedido.",
    "metodo": "Método não aceito.",
    "sem_tamanho": "Pedido sem o tamanho do corpo.",
    "grande_demais": "Pedido grande demais.",
    "cabecalho_grande": "Cabeçalhos grandes demais.",
    "cheio": "Conexões demais ao mesmo tempo. Tente de novo.",
    "devagar": "O pedido demorou demais para chegar.",
    "host": "Endereço do painel fora da lista.",
    "erro_interno": "Algo deu errado no painel. Tente de novo.",
}


def _corpo_erro(erro: str, mensagem: str | None = None) -> bytes:
    return _json({"erro": erro, "mensagem": mensagem or _MENSAGEM_POR_ERRO.get(erro, "")})


def _json(dados) -> bytes:
    return json.dumps(dados, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def montar_resposta(status: int, corpo: bytes, tipo: str = "application/json; charset=utf-8",
                    extras=(), api: bool = True) -> bytes:
    """A resposta HTTP inteira em bytes, com os cabeçalhos de segurança."""
    linhas = [f"HTTP/1.0 {status} {_RAZOES.get(status, 'Erro')}", "Server: guardiao-painel", "Connection: close"]
    linhas.extend(f"{nome}: {valor}" for nome, valor in CABECALHOS_SEGURANCA)
    linhas.append("Cache-Control: no-store" if api else "Cache-Control: no-cache")
    if status != 304:
        linhas.append(f"Content-Type: {tipo}")
        linhas.append(f"Content-Length: {len(corpo)}")
    linhas.extend(f"{nome}: {valor}" for nome, valor in extras)
    cabeca = ("\r\n".join(linhas) + "\r\n\r\n").encode("latin-1")
    return cabeca + (b"" if status == 304 else corpo)


def ler_cookie(cabecalho) -> str | None:
    """O valor de guardiao_sessao, só se tiver a forma exata (64 hexadecimais)."""
    if not isinstance(cabecalho, str) or len(cabecalho) > 8192:
        return None
    for parte in cabecalho.split(";"):
        nome, igual, valor = parte.strip().partition("=")
        if igual and nome == NOME_COOKIE:
            valor = valor.strip()
            return valor if _E_COOKIE.fullmatch(valor) else None
    return None


def ler_consulta(texto: str) -> dict:
    """Consulta simples `a=1&b=2`, sem decodificar nada (as rotas só usam números e nomes fixos)."""
    saida = {}
    for parte in texto.split("&")[:20]:
        nome, _, valor = parte.partition("=")
        if nome and nome not in saida:
            saida[nome] = valor
    return saida


def arquivo_estatico(pasta: Path, caminho_cru: str):
    """(bytes, tipo) do arquivo pedido, ou None. Confere o caminho CRU, antes de qualquer decodificação."""
    if caminho_cru == "/":
        nome = "index.html"
    elif caminho_cru.startswith("/estatico/"):
        nome = caminho_cru[len("/estatico/"):]
    else:
        return None
    if ("%" in caminho_cru or "\\" in caminho_cru or ".." in caminho_cru or "//" in caminho_cru
            or not _E_ESTATICO.fullmatch(nome) or nome.startswith("/")):
        return None
    tipo = TIPOS.get(os.path.splitext(nome)[1])
    if tipo is None:
        return None
    try:
        raiz = pasta.resolve(strict=True)
        alvo = (raiz / nome).resolve(strict=True)
        alvo.relative_to(raiz)
        fd = os.open(alvo, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except (OSError, ValueError, RuntimeError):
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_ARQUIVO:
            return None
        partes, total = [], 0
        while total <= MAX_ARQUIVO:
            bloco = os.read(fd, 65536)
            if not bloco:
                break
            partes.append(bloco)
            total += len(bloco)
        if total > MAX_ARQUIVO:
            return None
        return b"".join(partes), tipo
    except OSError:
        return None
    finally:
        os.close(fd)


class _Limitado:
    """Leitor da linha de pedido e dos cabeçalhos com um orçamento total de bytes."""

    def __init__(self, original, limite: int):
        self.original = original
        self.restante = limite
        self.estourou = False

    def readline(self, tamanho: int = -1) -> bytes:
        if self.estourou:
            return b"\r\n"
        pedir = self.restante + 1 if tamanho is None or tamanho < 0 else min(tamanho, self.restante + 1)
        linha = self.original.readline(pedir)
        self.restante -= len(linha)
        if self.restante < 0:
            self.estourou = True
            return b"\r\n"
        return linha

    def __getattr__(self, nome):
        return getattr(self.original, nome)


class _Devagar(Exception):
    """O prazo total do pedido estourou."""


class _Cronometrado:
    """Leitor em volta do rfile com prazo TOTAL (medido com time.monotonic), não só por leitura.

    Antes de cada leitura do socket calcula o que resta do prazo e ajusta o timeout para
    min(prazo sem dados, resto). Lê no máximo um bloco do socket por vez (read1), então quem
    manda um byte a cada pouco não estica o prazo. Estourado: levanta _Devagar.
    """

    def __init__(self, original, conexao, sem_dados_s: float, prazo_s: float):
        self.original = original
        self.conexao = conexao
        self.sem_dados_s = sem_dados_s
        self.buffer = b""
        self.novo_prazo(prazo_s)

    def novo_prazo(self, prazo_s: float) -> None:
        self.fim = time.monotonic() + prazo_s

    def _encher(self) -> bool:
        """Lê mais um bloco. False no fim da conexão."""
        resto = self.fim - time.monotonic()
        if resto <= 0:
            raise _Devagar()
        try:
            self.conexao.settimeout(max(0.001, min(self.sem_dados_s, resto)))
            bloco = self.original.read1(65536)
        except (TimeoutError, socket.timeout):
            if time.monotonic() >= self.fim:
                raise _Devagar() from None
            raise
        if not bloco:
            return False
        self.buffer += bloco
        return True

    def readline(self, tamanho: int = -1) -> bytes:
        limite = None if tamanho is None or tamanho < 0 else tamanho
        while True:
            fim_linha = self.buffer.find(b"\n")
            if fim_linha >= 0 and (limite is None or fim_linha < limite):
                corte = fim_linha + 1
                break
            if limite is not None and len(self.buffer) >= limite:
                corte = limite
                break
            if not self._encher():
                corte = len(self.buffer) if limite is None else min(limite, len(self.buffer))
                break
        linha, self.buffer = self.buffer[:corte], self.buffer[corte:]
        return linha

    def read(self, tamanho: int = -1) -> bytes:
        if tamanho is None or tamanho < 0:
            while self._encher():
                pass
            tamanho = len(self.buffer)
        while len(self.buffer) < tamanho and self._encher():
            pass
        dados, self.buffer = self.buffer[:tamanho], self.buffer[tamanho:]
        return dados

    def __getattr__(self, nome):
        return getattr(self.original, nome)


class Manipulador(BaseHTTPRequestHandler):
    """Um pedido por conexão. Respostas montadas inteiras, sempre com os cabeçalhos de segurança."""

    protocol_version = "HTTP/1.0"
    server_version = "guardiao-painel"
    sys_version = ""
    timeout = TEMPO_SOCKET_S
    prazo_cabecalhos_s = contrato.PRAZO_CABECALHOS_S
    prazo_corpo_s = contrato.PRAZO_CORPO_S

    def version_string(self) -> str:
        return "guardiao-painel"

    # -- registro --------------------------------------------------------------------------
    def log_message(self, format, *args) -> None:  # noqa: A002 - nome da biblioteca
        """Só método, caminho sem consulta e código. Nunca o texto do pedido inteiro."""
        metodo = higiene.limpar(getattr(self, "command", None) or "-", 10)
        caminho = higiene.limpar((getattr(self, "path", None) or "-").split("?", 1)[0], 200)
        registrar = getattr(self.server, "registrar", None)
        linha = f"{metodo} {caminho} {getattr(self, '_status', '-')}"
        if registrar is not None:
            registrar(linha)

    def log_request(self, code="-", size="-") -> None:
        pass

    def log_error(self, format, *args) -> None:  # noqa: A002
        pass

    # -- envio -----------------------------------------------------------------------------
    def _enviar(self, status: int, corpo: bytes, tipo: str = "application/json; charset=utf-8", extras=(),
                api: bool = True) -> None:
        self._status = status
        self.close_connection = True
        try:
            self.wfile.write(montar_resposta(status, corpo, tipo, extras, api))
            self.wfile.flush()
        except OSError:
            pass
        self.log_message("")

    def _enviar_erro(self, status: int, erro: str | None = None, mensagem: str | None = None) -> None:
        erro = erro or _ERRO_POR_STATUS.get(status, "erro_interno")
        self._enviar(status, _corpo_erro(erro, mensagem))

    def send_error(self, code, message=None, explain=None) -> None:
        """Erros vindos de parse_request: JSON curto, sem eco do pedido."""
        if code == 414:
            code = 431
        self._enviar_erro(code if code in _RAZOES else 400)

    # -- o pedido --------------------------------------------------------------------------
    def handle_one_request(self) -> None:
        self.close_connection = True
        cronometrado = _Cronometrado(self.rfile, self.connection, self.timeout, self.prazo_cabecalhos_s)
        self.rfile = cronometrado
        original = self.rfile
        limitado = _Limitado(original, LIMITE_CABECALHOS)
        try:
            self.rfile = limitado
            try:
                self.raw_requestline = self.rfile.readline(LIMITE_CABECALHOS + 1)
                if not self.raw_requestline:
                    return
                if limitado.estourou:
                    self.command, self.path = "-", "-"
                    self._enviar_erro(431)
                    return
                ok = self.parse_request()
            finally:
                self.rfile = original
            if limitado.estourou:
                self._enviar_erro(431)
                return
            if not ok:
                return
            if self.command not in ("GET", "POST"):
                self._enviar_erro(405)
                return
            cronometrado.novo_prazo(self.prazo_corpo_s)
            self._atender()
        except _Devagar:
            if not hasattr(self, "command") or self.command is None:
                self.command, self.path = "-", "-"
            self._enviar_erro(408, "devagar")
        except (TimeoutError, socket.timeout, ConnectionError):
            self.close_connection = True
        except Exception:  # noqa: BLE001 - nunca devolve traceback
            self._enviar_erro(500, "erro_interno")

    # métodos que o painel não aceita (handle_one_request já barra; ficam por clareza)
    def _metodo_nao_permitido(self) -> None:
        self._enviar_erro(405)

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = do_TRACE = do_CONNECT = _metodo_nao_permitido

    def _atender(self) -> None:
        cru = self.path
        caminho, _, consulta = cru.partition("?")
        if caminho == "/api" or caminho.startswith("/api/"):
            self._atender_api(caminho, consulta)
            return
        if caminho != "/" and not caminho.startswith("/estatico/"):
            self._enviar_erro(404)
            return
        if self.command != "GET":
            self._enviar_erro(405)
            return
        if not self.server.api.host_valido(self.headers.get("Host")):
            self._enviar(421, _corpo_erro("host"))
            return
        achado = arquivo_estatico(self.server.estatico, caminho)
        if achado is None:
            self._enviar(404, _corpo_erro("nao_encontrado"), api=False)
            return
        self._enviar(200, achado[0], achado[1], api=False)

    def _ler_corpo(self):
        """O corpo do POST, ou None se já respondeu com erro."""
        if self.headers.get("Transfer-Encoding") is not None:
            self._enviar_erro(400)
            return None
        tamanho = self.headers.get("Content-Length")
        if tamanho is None:
            self._enviar_erro(411)
            return None
        tamanho = tamanho.strip()
        if not tamanho.isdigit() or not tamanho.isascii() or len(tamanho) > 12:
            self._enviar_erro(400)
            return None
        n = int(tamanho)
        if n > contrato.MAX_CORPO_HTTP:
            self._enviar_erro(413)
            return None
        corpo = self.rfile.read(n) if n else b""
        if len(corpo) != n:
            self._enviar_erro(400)
            return None
        return corpo

    def _atender_api(self, caminho: str, consulta: str) -> None:
        corpo = b""
        if self.command == "POST":
            corpo = self._ler_corpo()
            if corpo is None:
                return
        cabecalhos = {}
        for nome, valor in self.headers.items():
            chave = nome.lower()
            if chave not in cabecalhos:
                cabecalhos[chave] = valor
        api = self.server.api
        pedido = Pedido(metodo=self.command, caminho=caminho, consulta=ler_consulta(consulta),
                        cabecalhos=cabecalhos, corpo=corpo, cookie=ler_cookie(self.headers.get("Cookie")))
        resposta = api.tratar(pedido)
        extras = []
        if resposta.etag:
            extras.append(("ETag", resposta.etag))
        if resposta.cookie is not None:
            if resposta.cookie == "":
                valor = f"{NOME_COOKIE}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"
            elif _E_COOKIE.fullmatch(resposta.cookie):
                valor = f"{NOME_COOKIE}={resposta.cookie}; HttpOnly; SameSite=Strict; Path=/"
            else:
                valor = None
            if valor is not None:
                extras.append(("Set-Cookie", valor + ("; Secure" if api.https else "")))
        if resposta.nao_mudou:
            self._enviar(304, b"", extras=extras)
            return
        corpo_saida = _json(resposta.dados)
        aceita = [p.split(";")[0].strip().lower() for p in (self.headers.get("Accept-Encoding") or "").split(",")]
        if len(corpo_saida) > MINIMO_GZIP and "gzip" in aceita:
            corpo_saida = gzip.compress(corpo_saida, mtime=0)
            extras += [("Content-Encoding", "gzip"), ("Vary", "Accept-Encoding")]
        self._enviar(resposta.status, corpo_saida, extras=extras)


class Servidor(ThreadingHTTPServer):
    """ThreadingHTTPServer com teto de conexões e threads de fundo."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, endereco, manipulador, *, api, estatico, max_conexoes: int = MAX_CONEXOES,
                 registrar=None):
        self.api = api
        self.estatico = Path(estatico)
        self.registrar = registrar
        self._vagas = threading.BoundedSemaphore(max_conexoes)
        self.parar = threading.Event()
        self.threads: list = []
        self._servindo = threading.Event()
        super().__init__(endereco, manipulador)

    def serve_forever(self, poll_interval: float = 0.5) -> None:
        self._servindo.set()
        super().serve_forever(poll_interval)

    def process_request(self, request, client_address) -> None:
        if not self._vagas.acquire(blocking=False):
            try:
                request.settimeout(1.0)
                request.sendall(montar_resposta(503, _corpo_erro("cheio")))
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._vagas.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._vagas.release()

    def encerrar(self) -> None:
        """Para as threads de fundo e o servidor. Pode ser chamado de outra thread."""
        self.parar.set()
        if self._servindo.is_set():
            self.shutdown()
        self.server_close()
        for t in self.threads:
            t.join(timeout=2)


# -- threads de fundo -------------------------------------------------------------------------
def ler_proc(caminho: str):
    """Texto de um arquivo de /proc (até 256 KiB). Qualquer problema: None."""
    if not isinstance(caminho, str) or not caminho.startswith("/proc/"):
        return None
    try:
        with open(caminho, "rb") as arquivo:
            return arquivo.read(MAX_PROC).decode("utf-8", "replace")
    except (OSError, ValueError):
        return None


def laco_vitais(historico, parar: threading.Event, ler=ler_proc, intervalo_s: float = INTERVALO_VITAIS_S) -> None:
    """Lê /proc a cada segundo e guarda o ponto. Nunca morre por exceção."""
    anterior, antes, seq = None, None, 0
    while not parar.is_set():
        inicio = time.monotonic()
        try:
            bruto = vitais.ler_bruto(ler)
            seq += 1
            passo = (inicio - antes) if antes is not None else intervalo_s
            historico.acrescentar(vitais.ponto(anterior, bruto, int(time.time()), seq, passo))
            anterior, antes = bruto, inicio
        except Exception:  # noqa: BLE001 - a thread não pode morrer
            pass
        parar.wait(max(0.0, intervalo_s - (time.monotonic() - inicio)))


def _marca_arquivo(caminho):
    try:
        info = os.stat(caminho)
    except (OSError, TypeError, ValueError):
        return None
    return info.st_mtime_ns, info.st_size


def vigiar_uma_vez(estado: dict, *, api, sessoes, fonte, arquivo_senha) -> None:
    """Uma rodada da vigilância: senha trocada derruba as sessões; config novo reconfigura a api."""
    if arquivo_senha is not None:
        marca = _marca_arquivo(arquivo_senha)
        if "senha" in estado and marca != estado["senha"]:
            sessoes.derrubar_todas()
        estado["senha"] = marca
    publicado = fonte.config()
    if isinstance(publicado, dict) and isinstance(publicado.get("config"), dict):
        sha = publicado.get("config_sha")
        if sha != estado.get("config_sha"):
            estado["config_sha"] = sha
            api.configurar(publicado["config"].get("painel") or {})


def laco_vigilancia(parar: threading.Event, intervalo_s: float = INTERVALO_VIGIA_S, **kwargs) -> None:
    estado: dict = {}
    while not parar.is_set():
        try:
            vigiar_uma_vez(estado, **kwargs)
        except Exception:  # noqa: BLE001 - a thread não pode morrer
            pass
        parar.wait(intervalo_s)


# -- montagem ---------------------------------------------------------------------------------
def _escrever_stderr(linha: str) -> None:
    try:
        sys.stderr.write(linha + "\n")
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


def criar_servidor(*, fonte, porta: int, estatico=PASTA_ESTATICA, ler_senha=None, arquivo_senha=None,
                   demonstracao: bool = False, com_threads: bool = True, timeout_s: float = TEMPO_SOCKET_S,
                   max_conexoes: int = MAX_CONEXOES, registrar=_escrever_stderr, painel_cfg=None,
                   prazo_cabecalhos_s: float = contrato.PRAZO_CABECALHOS_S,
                   prazo_corpo_s: float = contrato.PRAZO_CORPO_S):
    """Monta (servidor, api, historico). Escuta sempre em contrato.ENDERECO."""
    historico = vitais.Historico()
    sessoes = autenticacao.Sessoes(time.monotonic, secrets.token_bytes, inatividade_s=30 * 60)
    porteiro = autenticacao.Porteiro(time.monotonic)
    if ler_senha is None:
        ler_senha = (lambda: autenticacao.ler_registro(arquivo_senha)) if arquivo_senha else (lambda: None)
    api = Api(fonte=fonte, sessoes=sessoes, porteiro=porteiro, historico=historico, ler_senha=ler_senha,
              agora_iso=lambda: tempo.iso(tempo.agora()), versao=VERSAO, porta=porta, demonstracao=demonstracao,
              relogio_s=time.monotonic)
    manipulador = type("ManipuladorDoPainel", (Manipulador,), {
        "timeout": timeout_s, "prazo_cabecalhos_s": prazo_cabecalhos_s, "prazo_corpo_s": prazo_corpo_s})
    servidor = Servidor((contrato.ENDERECO, porta), manipulador, api=api, estatico=estatico,
                        max_conexoes=max_conexoes, registrar=registrar)
    api.porta = servidor.server_address[1]
    if painel_cfg is not None:
        api.configurar(painel_cfg)
    else:
        try:
            publicado = fonte.config()
            if isinstance(publicado, dict) and isinstance(publicado.get("config"), dict):
                api.configurar(publicado["config"].get("painel") or {})
        except Exception:  # noqa: BLE001 - sem config, valem os padrões
            pass
    if com_threads:
        servidor.threads = [
            threading.Thread(target=laco_vitais, args=(historico, servidor.parar), daemon=True,
                             name="painel-vitais"),
            threading.Thread(target=laco_vigilancia, args=(servidor.parar,), daemon=True, name="painel-vigia",
                             kwargs={"api": api, "sessoes": sessoes, "fonte": fonte,
                                     "arquivo_senha": None if demonstracao else arquivo_senha}),
        ]
        for t in servidor.threads:
            t.start()
    return servidor, api, historico


def _porta_publicada(fonte, espera_s: float, avisar) -> int:
    """A porta do config publicado pelo vigia, esperando o arquivo aparecer."""
    fim = time.monotonic() + espera_s
    avisou = False
    while True:
        publicado = fonte.config()
        if isinstance(publicado, dict):
            painel = (publicado.get("config") or {}).get("painel") or {}
            porta = painel.get("porta") if isinstance(painel, dict) else None
            if isinstance(porta, int) and not isinstance(porta, bool) and 0 < porta < 65536:
                return porta
            return contrato.PORTA_PADRAO
        if time.monotonic() >= fim:
            return contrato.PORTA_PADRAO
        if not avisou:
            avisar("aguardando o Guardião publicar o config")
            avisou = True
        time.sleep(1.0)


def principal(argv, ao_subir=None) -> int:
    """Entrada de `python3 -m guardiao.painel`. `ao_subir(servidor)` serve aos testes."""
    leitor = argparse.ArgumentParser(prog="guardiao.painel", description="Painel do Guardião no navegador.")
    leitor.add_argument("--troca", default=contrato.PASTA_TROCA_PADRAO)
    leitor.add_argument("--senha", default=contrato.ARQUIVO_SENHA_PADRAO)
    leitor.add_argument("--porta", type=int, default=None)
    leitor.add_argument("--estatico", default=str(PASTA_ESTATICA))
    leitor.add_argument("--demonstracao", action="store_true")
    args = leitor.parse_args(argv)
    if args.porta is not None and not 0 <= args.porta < 65536:
        _escrever_stderr("Porta inválida.")
        return 2

    if args.demonstracao:
        fonte = FonteDemonstracao(tempo.agora, secrets.token_bytes)
        porta = contrato.PORTA_DEMONSTRACAO if args.porta is None else args.porta
        _escrever_stderr("MODO DE DEMONSTRAÇÃO: dados de mentira; senha: demonstracao")
        arquivo_senha = None
    else:
        fonte = FonteReal(args.troca, tempo.agora, secrets.token_bytes)
        porta = args.porta if args.porta is not None else _porta_publicada(fonte, ESPERA_CONFIG_S,
                                                                           _escrever_stderr)
        arquivo_senha = args.senha
    try:
        servidor, _, _ = criar_servidor(fonte=fonte, porta=porta, estatico=Path(args.estatico),
                                        arquivo_senha=arquivo_senha, demonstracao=args.demonstracao)
    except OSError as e:
        _escrever_stderr(f"Não consegui abrir a porta {porta}: {e.strerror or 'erro'}")
        return 1

    def ao_sinal(_numero, _quadro):
        threading.Thread(target=servidor.shutdown, daemon=True).start()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, ao_sinal)
        signal.signal(signal.SIGINT, ao_sinal)
    _escrever_stderr(f"Painel do Guardião em http://{contrato.ENDERECO}:{servidor.server_address[1]}")
    if ao_subir is not None:
        ao_subir(servidor)
    try:
        servidor.serve_forever(poll_interval=0.2)
    finally:
        servidor.parar.set()
        servidor.server_close()
    return 0


__all__ = ["principal", "criar_servidor", "Servidor", "Manipulador", "arquivo_estatico", "ler_cookie",
           "montar_resposta", "laco_vitais", "vigiar_uma_vez", "ler_proc"]
