"""Ponto único de saída para a rede, com lista fechada de rotas.

Quem chama diz o NOME da rota, nunca uma URL: o endereço é montado aqui, a
partir de constantes. Fora da lista nada sai. Redirecionamento é erro (levaria
o token para outro lugar), toda resposta tem teto de bytes e todo pedido tem
tempo limite. Só HTTPS, exceto o Ollama, que fala HTTP em loopback, é conferido
por `ipaddress` a cada chamada e nunca passa por proxy.

Os segredos (token do Telegram, identificador do batimento) entram por
parâmetro, vão só no caminho da URL e não aparecem em nenhuma exceção: o erro
é construído depois que o código que conhece o segredo já terminou.
"""

from __future__ import annotations

import ipaddress
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from dataclasses import dataclass
from types import MappingProxyType
from typing import Callable, Mapping, Optional

TELEGRAM = "https://api.telegram.org"
BATIMENTO = "https://hc-ping.com"
SPAMHAUS = "https://www.spamhaus.org"
OLLAMA_PADRAO = "http://127.0.0.1:11434"
AGENTE = "guardiao-servidor/1.0"
REDIGIDO = "[redigido]"
TIPOS = ("tempo", "http", "conexao", "rota", "tamanho", "redirecionamento")
KIBI, MEBI = 1024, 1024 * 1024

_BASES = MappingProxyType({"telegram": TELEGRAM, "batimento": BATIMENTO, "spamhaus": SPAMHAUS})
# Forma de cada segredo: o que foge dela não entra na URL (e não é repetido no erro).
_SEGREDOS = MappingProxyType({
    "telegram": re.compile(r"[0-9]{5,20}:[A-Za-z0-9_-]{20,64}"),
    "batimento": re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}"),
})
_LOOPBACK4 = ipaddress.ip_network("127.0.0.0/8")
_LOOPBACK6 = ipaddress.ip_address("::1")


@dataclass(frozen=True)
class Rota:
    nome: str
    servico: str      # ollama, telegram, batimento ou spamhaus
    metodo: str
    caminho: str      # fixo; `{segredo}` marca onde entra o token ou o identificador
    tempo_s: float
    max_bytes: int


def _tabela(*rotas: Rota) -> Mapping[str, Rota]:
    return MappingProxyType({r.nome: r for r in rotas})


ROTAS: Mapping[str, Rota] = _tabela(
    # -----------------------------------------------------------------------
    # OLLAMA (HTTP em loopback, sem proxy)
    # -----------------------------------------------------------------------
    Rota("ollama_gerar", "ollama", "POST", "/api/generate", 120.0, 256 * KIBI),
    Rota("ollama_versao", "ollama", "GET", "/api/version", 5.0, 16 * KIBI),
    Rota("ollama_modelos", "ollama", "GET", "/api/tags", 10.0, MEBI),
    Rota("ollama_carregados", "ollama", "GET", "/api/ps", 10.0, MEBI),
    Rota("ollama_mostrar", "ollama", "POST", "/api/show", 15.0, 4 * MEBI),

    # -----------------------------------------------------------------------
    # TELEGRAM (o token vai no caminho da URL)
    # telegram_atualizacoes aguenta a espera longa do getUpdates (até 30 s).
    # -----------------------------------------------------------------------
    Rota("telegram_enviar", "telegram", "POST", "/bot{segredo}/sendMessage", 20.0, 256 * KIBI),
    Rota("telegram_atualizacoes", "telegram", "POST", "/bot{segredo}/getUpdates", 45.0, 2 * MEBI),
    Rota("telegram_eu", "telegram", "GET", "/bot{segredo}/getMe", 15.0, 64 * KIBI),

    # -----------------------------------------------------------------------
    # BATIMENTO (healthchecks.io)
    # -----------------------------------------------------------------------
    Rota("batimento_ok", "batimento", "GET", "/{segredo}", 10.0, 16 * KIBI),
    Rota("batimento_falha", "batimento", "GET", "/{segredo}/fail", 10.0, 16 * KIBI),

    # -----------------------------------------------------------------------
    # SPAMHAUS (lista DROP)
    # -----------------------------------------------------------------------
    Rota("spamhaus_v4", "spamhaus", "GET", "/drop/drop_v4.json", 30.0, 8 * MEBI),
    Rota("spamhaus_v6", "spamhaus", "GET", "/drop/drop_v6.json", 30.0, 8 * MEBI),
)


class RedeErro(Exception):
    """Falha de rede com tipo fechado (um de `TIPOS`). Nunca carrega URL, cabeçalho nem segredo."""

    def __init__(self, tipo: str, mensagem: str, rota: str = "", status: Optional[int] = None, detalhe: str = ""):
        super().__init__(f"{rota or 'rede'}: {mensagem}")
        self.tipo = tipo
        self.rota = rota
        self.status = status
        self.detalhe = detalhe


@dataclass(frozen=True)
class Resposta:
    status: int
    corpo: bytes
    cabecalhos: Mapping[str, str]

    @property
    def dados(self):
        """O corpo como JSON, ou None se não for JSON válido."""
        try:
            return json.loads(self.corpo.decode("utf-8"))
        except ValueError:  # inclui JSON e UTF-8 inválidos
            return None


def base_ollama(url) -> str:
    """Confere que a URL do Ollama é `http://<IP de loopback>[:porta]` e a devolve remontada.

    A conferência é por `ipaddress`, nunca por texto: `localhost`, `127.0.0.1.exemplo.com`,
    `usuario@`, caminho, consulta e IPv6 mapeado são recusados, e também porta privilegiada
    (abaixo de 1024, como a 22 do SSH). A URL usada é a remontada.
    """
    partes = ip = porta = None
    if isinstance(url, str) and re.fullmatch(r"[\x21-\x7e]{1,200}", url) and not any(c in url for c in "@?#\\"):
        try:
            partes = urllib.parse.urlsplit(url)
            porta = partes.port
            if "%" in (partes.hostname or ""):
                raise ValueError("zona IPv6 é texto livre")
            ip = ipaddress.ip_address(partes.hostname or "")
        except ValueError:
            ip = None
    loopback = ip is not None and (ip in _LOOPBACK4 if ip.version == 4 else ip == _LOOPBACK6)
    if not loopback or partes.scheme != "http" or partes.path not in ("", "/") or (porta is not None and porta < 1024):
        raise RedeErro("rota", "a URL do Ollama tem de ser http://<IP de loopback>:<porta de 1024 a 65535>, "
                       "sem mais nada", "ollama")
    return f"http://{ip if ip.version == 4 else f'[{ip}]'}:{porta or 11434}"


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    """Redirecionamento levaria o token para outro endereço: o 3xx volta como resposta e vira erro."""

    def redirect_request(self, *args, **kwargs):
        return None


def _abridor(usar_proxy: bool) -> urllib.request.OpenerDirector:
    """Montado a cada chamada: o proxy do ambiente vale para fora; para o Ollama, lista vazia."""
    tratadores = [_SemRedirecionar()]
    if not usar_proxy:
        tratadores.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*tratadores)


def transporte_urllib(metodo: str, url: str, cabecalhos: Mapping[str, str], corpo: Optional[bytes], tempo_s: float,
                      max_bytes: int, usar_proxy: bool, relogio: Callable[[], float] = time.monotonic) -> tuple:
    """Transporte de verdade. Devolve (status, cabeçalhos, corpo com no máximo max_bytes + 1 bytes).

    Levanta `TimeoutError` quando o prazo total estoura; qualquer outra exceção é falha de conexão.
    """
    prazo = relogio() + tempo_s
    pedido = urllib.request.Request(url, data=corpo, method=metodo, headers=dict(cabecalhos))
    try:
        resposta = _abridor(usar_proxy).open(pedido, timeout=tempo_s)
    except urllib.error.HTTPError as e:
        resposta = e
    with resposta:
        ler = getattr(resposta, "read1", resposta.read)
        partes, total = [], 0
        while total <= max_bytes:
            if relogio() > prazo:
                raise TimeoutError("prazo total esgotado")
            bloco = ler(min(65536, max_bytes + 1 - total))
            if not bloco:
                break
            partes.append(bloco)
            total += len(bloco)
        return resposta.status, {k.lower(): v for k, v in resposta.headers.items()}, b"".join(partes)


def _redigir(texto: str, segredo: Optional[str]) -> str:
    return texto.replace(segredo, REDIGIDO) if segredo else texto


def _detalhe(corpo: bytes, segredo: Optional[str]) -> str:
    """Descrição curta do erro devolvido pelo serviço (ex.: `description` do Telegram), sem segredo."""
    try:
        dados = json.loads(corpo.decode("utf-8"))
    except ValueError:
        return ""
    texto = dados.get("description") or dados.get("error") if isinstance(dados, dict) else None
    return _redigir(texto, segredo)[:160] if isinstance(texto, str) else ""


def _tempo_esgotado(e: BaseException) -> bool:
    return isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError)


class Rede:
    """Cliente das rotas de `ROTAS`. Sem novas tentativas: quem chama decide se repete."""

    def __init__(self, transporte: Optional[Callable] = None, ollama_url: str = OLLAMA_PADRAO):
        self._transporte = transporte or transporte_urllib
        self._ollama_url = ollama_url
        self.chamadas = deque(maxlen=200)  # (rota, status ou tipo do erro), para auditoria; sem segredo

    def pedir(self, rota: str, corpo=None, segredo: Optional[str] = None, tempo_s: Optional[float] = None) -> Resposta:
        """Faz o pedido da rota. `corpo` vira JSON; `tempo_s` só pode encurtar o prazo da rota.

        Levanta `RedeErro`. O erro nasce em `_tentar` (que devolve, não levanta) e o segredo é
        apagado deste quadro antes do `raise`: nem a exceção nem o traceback o alcançam.
        """
        resultado = self._tentar(rota, corpo, segredo, tempo_s)
        del segredo
        nome = rota if isinstance(rota, str) and rota in ROTAS else "?"
        if isinstance(resultado, RedeErro):
            self.chamadas.append((nome, resultado.tipo))
            raise resultado
        self.chamadas.append((nome, resultado.status))
        return resultado

    def _url(self, rota: Rota, segredo: Optional[str]):
        """URL completa da rota, ou o `RedeErro` que explica a recusa."""
        molde = _SEGREDOS.get(rota.servico)
        if (molde is None) != (segredo is None):
            return RedeErro("rota", "segredo faltando ou sobrando para esta rota", rota.nome)
        if rota.servico == "ollama":
            try:
                return base_ollama(self._ollama_url) + rota.caminho
            except RedeErro as e:
                return e
        if molde is not None and not (isinstance(segredo, str) and molde.fullmatch(segredo)):
            return RedeErro("rota", "segredo fora do formato esperado", rota.nome)
        return _BASES[rota.servico] + rota.caminho.replace("{segredo}", segredo or "")

    def _tentar(self, nome, corpo, segredo: Optional[str], tempo_s: Optional[float]):
        """Devolve `Resposta` ou `RedeErro`; nunca levanta."""
        rota = ROTAS.get(nome) if isinstance(nome, str) else None
        if rota is None:
            return RedeErro("rota", "rota fora da lista; nada saiu")
        url = self._url(rota, segredo)
        if isinstance(url, RedeErro):
            return url
        cabecalhos = {"Accept": "application/json", "User-Agent": AGENTE}
        bruto = None
        if corpo is not None:
            if rota.metodo == "GET":
                return RedeErro("rota", "pedido GET não leva corpo", rota.nome)
            try:
                bruto = json.dumps(corpo, allow_nan=False).encode("utf-8")
            except (TypeError, ValueError):
                return RedeErro("rota", "corpo não é JSON", rota.nome)
            cabecalhos["Content-Type"] = "application/json"
        prazo = rota.tempo_s if tempo_s is None else max(0.1, min(float(tempo_s), rota.tempo_s))
        try:
            status, cab, conteudo = self._transporte(rota.metodo, url, cabecalhos, bruto, prazo, rota.max_bytes,
                                                     rota.servico != "ollama")
            status, conteudo = int(status), bytes(conteudo)
        except Exception as e:  # noqa: BLE001 - a exceção original pode citar a URL: só o nome da classe passa
            if _tempo_esgotado(e):
                return RedeErro("tempo", f"sem resposta em {prazo:g} s", rota.nome)
            return RedeErro("conexao", f"sem conexão ({type(e).__name__})", rota.nome)
        if len(conteudo) > rota.max_bytes:
            return RedeErro("tamanho", f"resposta maior que {rota.max_bytes} bytes", rota.nome, status)
        if 300 <= status < 400:
            return RedeErro("redirecionamento", f"redirecionamento recusado (HTTP {status})", rota.nome, status)
        if not 200 <= status < 300:
            return RedeErro("http", f"HTTP {status}", rota.nome, status, _detalhe(conteudo, segredo))
        if segredo:
            conteudo = conteudo.replace(segredo.encode("utf-8"), REDIGIDO.encode("utf-8"))
        return Resposta(status, conteudo, {str(k).lower(): _redigir(str(v), segredo) for k, v in dict(cab).items()})
