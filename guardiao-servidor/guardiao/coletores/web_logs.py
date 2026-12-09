"""Coletor dos logs de acesso do nginx e do Apache (formato combined), lidos aos pedaços.

URL e agente são escritos pelo visitante: vão só nos campos hostis de `web_ip`. O IP é sempre o
primeiro campo da linha (o par TCP); cabeçalho nenhum (X-Forwarded-For e afins) é usado.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from guardiao import higiene, tempo
from guardiao.coletores.comum import Coleta

TIPOS = ("web_ip", "web_log")

MAX_BYTES = 4 * 1024 * 1024   # por arquivo e por ciclo
MAX_IPS = 500                 # fatos web_ip por ciclo (os de mais pedidos)
MINIMO_PEDIDOS = 1            # pedidos de um IP no ciclo para virar fato
MAX_CAMINHOS = 4096           # caminhos distintos contados por IP
MAX_HOSTIL = 400

_MESES = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                                      "Dec"), start=1)}
_ASPAS = r'"((?:[^"\\]|\\.){0,16384})"'
_LINHA = re.compile(r"(?P<ip>\S{1,64}) \S{1,512} \S{1,512} \[(?P<t>[^\]]{1,40})\] " + _ASPAS
                    + r" (?P<st>\d{3}) (?:\d{1,20}|-)(?: " + _ASPAS + " " + _ASPAS + ")?")
_INSTANTE = re.compile(r"(\d{2})/([A-Z][a-z]{2})/(\d{4}):(\d{2}):(\d{2}):(\d{2}) ([+-])(\d{2})(\d{2})")
_PEDIDO = re.compile(r"(?P<metodo>[A-Z]{1,16}) (?P<alvo>\S{1,8192})(?: .{0,8192})?")


def _instante(texto: str):
    m = _INSTANTE.fullmatch(texto)
    if not m or m.group(2) not in _MESES:
        return None
    dia, _, ano, hora, minuto, segundo, sinal, fh, fm = m.groups()
    desvio = timedelta(hours=int(fh), minutes=int(fm))
    try:
        fuso = timezone(desvio if sinal == "+" else -desvio)
        return datetime(int(ano), _MESES[m.group(2)], int(dia), int(hora), int(minuto), int(segundo), tzinfo=fuso)
    except ValueError:
        return None


def _analisar_linha(linha: str):
    """Uma linha combined -> dict (ip, quando, status, metodo, caminho, agente) ou None se inválida."""
    m = _LINHA.match(linha)
    if not m:
        return None
    ip = higiene.ip_canonico(m.group("ip"))
    quando = _instante(m.group("t"))
    if ip is None or quando is None:
        return None
    pedido = _PEDIDO.fullmatch(m.group(3))
    metodo = pedido.group("metodo") if pedido else None
    caminho = pedido.group("alvo").split("?", 1)[0] if pedido else None
    agente = m.group(6)
    return {"ip": ip, "quando": quando, "status": int(m.group("st")), "metodo": metodo, "caminho": caminho,
            "agente": agente if agente not in (None, "-") else None}


def _linhas_completas(dados: bytes):
    """Bytes lidos -> (linhas completas, bytes consumidos). A linha pela metade fica para depois."""
    fim = dados.rfind(b"\n")
    if fim < 0:
        return [], 0
    usados = dados[:fim + 1]
    return [b.decode("utf-8", "replace") for b in usados.split(b"\n")[:-1]], fim + 1


class _PorIp:
    def __init__(self):
        self.total = self.s2xx = self.s3xx = self.s4xx = self.s5xx = 0
        self.negados = self.nao_encontrados = self.wp_login = self.xmlrpc = self.posts = 0
        self.caminhos: set = set()
        self.erros: dict = {}
        self.agente = None
        self.inicio = self.fim = None

    def somar(self, p: dict) -> None:
        self.total += 1
        st = p["status"]
        classe = st // 100
        if 2 <= classe <= 5:
            nome = f"s{classe}xx"
            setattr(self, nome, getattr(self, nome) + 1)
        self.negados += st in (401, 403)
        self.nao_encontrados += st == 404
        caminho = p["caminho"]
        if caminho is not None:
            fim = caminho.rsplit("/", 1)[-1].lower()
            self.wp_login += fim == "wp-login.php"
            self.xmlrpc += fim == "xmlrpc.php"
            if len(self.caminhos) < MAX_CAMINHOS:
                self.caminhos.add(caminho)
            if st >= 400 and (caminho in self.erros or len(self.erros) < MAX_CAMINHOS):
                self.erros[caminho] = self.erros.get(caminho, 0) + 1
        self.posts += p["metodo"] == "POST"
        if p["agente"] is not None:
            self.agente = p["agente"]
        q = p["quando"]
        self.inicio = q if self.inicio is None or q < self.inicio else self.inicio
        self.fim = q if self.fim is None or q > self.fim else self.fim

    def dados(self, ip: str) -> dict:
        caminho = max(sorted(self.erros), key=lambda k: self.erros[k]) if self.erros else None
        return {
            "ip": ip, "janela_s": max(1, int((self.fim - self.inicio).total_seconds())),
            "inicio": tempo.iso(self.inicio), "fim": tempo.iso(self.fim), "total": self.total,
            "s2xx": self.s2xx, "s3xx": self.s3xx, "s4xx": self.s4xx, "s5xx": self.s5xx,
            "negados": self.negados, "nao_encontrados": self.nao_encontrados, "wp_login": self.wp_login,
            "xmlrpc": self.xmlrpc, "posts": self.posts, "caminhos_distintos": len(self.caminhos),
            "caminho": None if caminho is None else higiene.limpar(caminho, MAX_HOSTIL),
            "agente": None if self.agente is None else higiene.limpar(self.agente, MAX_HOSTIL)}


def _teto(cfg) -> int:
    try:
        return max(1, int(cfg["registros"]["max_linhas_ciclo"]))
    except (KeyError, TypeError, ValueError):
        return 5000


def _ler_arquivo(leitor, caminho: str, guardado, orcamento: int, por_ip: dict):
    """Lê o que é novo em um log. Devolve (dados do web_log, posição nova, linhas usadas)."""
    est = leitor.estado(caminho)
    if est.tipo != "arquivo":
        raise OSError("não é arquivo regular")
    rotacionou = False
    if not isinstance(guardado, dict) or not isinstance(guardado.get("deslocamento"), int):
        inicio = est.tamanho  # primeira vez: o passado não é lido
    elif guardado.get("inode") != est.inode or est.tamanho < guardado["deslocamento"]:
        inicio, rotacionou = 0, True
    else:
        inicio = guardado["deslocamento"]
    linhas, invalidas, descartadas, usadas, posicao = 0, 0, 0, 0, inicio
    if est.tamanho > inicio:
        bruto = leitor.ler(caminho, MAX_BYTES, inicio=inicio)
        textos, consumidos = _linhas_completas(bruto)
        if not consumidos and len(bruto) >= MAX_BYTES:  # linha gigante sem fim: pula o pedaço
            consumidos, descartadas = len(bruto), 1
        posicao = inicio + consumidos
        for texto in textos:
            linhas += 1
            if usadas >= orcamento:
                descartadas += 1
                continue
            usadas += 1
            p = _analisar_linha(texto)
            if p is None:
                invalidas += 1
                continue
            por_ip.setdefault(p["ip"], _PorIp()).somar(p)
    dados = {"caminho": higiene.caminho_seguro(caminho), "inode": est.inode, "tamanho": est.tamanho,
             "posicao": posicao, "linhas": linhas, "invalidas": invalidas, "descartadas": descartadas,
             "rotacionou": rotacionou}
    return dados, {"inode": est.inode, "deslocamento": posicao}, usadas


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer(*TIPOS):
        return c
    mem = memoria if memoria is not None else {}
    try:
        logs = [str(x) for x in cfg["web"]["logs"]]
    except (KeyError, TypeError):
        logs = []
    guardados = mem.get("arquivos") if isinstance(mem.get("arquivos"), dict) else {}
    novos, por_ip, orcamento, ausentes = {}, {}, _teto(cfg), 0
    for caminho in logs:
        try:
            dados, posicao, usadas = _ler_arquivo(leitor, caminho, guardados.get(caminho), orcamento, por_ip)
        except (OSError, ValueError, KeyError, IndexError):
            ausentes += 1
            if caminho in guardados:  # se voltar com outro inode, é rotação: lê do começo
                novos[caminho] = guardados[caminho]
            continue
        orcamento = max(0, orcamento - usadas)
        novos[caminho] = posicao
        if c.quer("web_log"):
            c.fato("web_log", dados["caminho"], dados)
    mem["arquivos"] = novos
    if ausentes and c.quer("web_log"):
        c.erro("web_log", f"{ausentes} log(s) ilegível(is) ou ausente(s)")
    if c.quer("web_ip"):
        ordem = sorted(por_ip.items(), key=lambda kv: (-kv[1].total, kv[0]))
        for ip, soma in ordem[:MAX_IPS]:
            if soma.total < MINIMO_PEDIDOS:
                continue
            dados = soma.dados(ip)
            c.fato("web_ip", f"{ip}/{tempo.epoch(soma.fim)}", dados, dados["fim"])
    return c
