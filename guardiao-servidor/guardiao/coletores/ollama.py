"""Coletor do Ollama local: o servidor (instalação, processo, escuta, variáveis) e os modelos.

Sem comando: a parte local vem de /proc e dos arquivos da unidade pelo `Leitor`; a API, pela
`Rede` recebida (rotas `ollama_versao`, `ollama_modelos`, `ollama_carregados`). Ollama fora do
ar não é erro do tipo `ollama`: sai com `responde` falso.
"""
from __future__ import annotations

import re
import shlex

from guardiao import higiene, modelos, tempo
from guardiao.coletores.comum import Coleta
from guardiao.rede import RedeErro

TIPOS = ("ollama", "ollama_modelo")

UNIDADE = "ollama.service"
ARQUIVOS_UNIDADE = ("/etc/systemd/system/ollama.service", "/usr/lib/systemd/system/ollama.service",
                    "/lib/systemd/system/ollama.service")
PASTA_DROPINS = "/etc/systemd/system/ollama.service.d"
EXECUTAVEIS = ("/usr/local/bin/ollama", "/usr/bin/ollama")
MAX_ARQUIVO = 64 * 1024
MAX_EXE = 2 * 1024 ** 3
MAX_PROCESSOS = 4096
MAX_FDS = 4096
MAX_MODELOS = 200
MAX_VARIAVEIS = 50
MAX_ENDERECOS = 20
_ERROS = (OSError, ValueError, KeyError, IndexError)
_ORDEM_ALCANCE = ("loopback", "privada", "publica", "todas")
_E_VARIAVEL = re.compile(r"OLLAMA_[A-Z0-9_]{1,60}")
_E_DIGEST = re.compile(r"(?:sha256[:-])?([0-9a-f]{64})")


# ---------------------------------------------------------------------------
# Analisadores (funções puras)
# ---------------------------------------------------------------------------

def _analisar_ambiente(texto: str) -> dict:
    """Linhas `Environment=` de uma unidade -> {OLLAMA_X: valor}. `Environment=` vazio zera o que veio antes."""
    variaveis: dict = {}
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha.startswith("Environment="):
            continue
        resto = linha[len("Environment="):]
        if not resto:
            variaveis.clear()
            continue
        try:
            atribuicoes = shlex.split(resto)
        except ValueError:
            continue
        for item in atribuicoes:
            nome, igual, valor = item.partition("=")
            if igual and _E_VARIAVEL.fullmatch(nome):
                variaveis[nome] = higiene.limpar(valor, 200)
    return variaveis


def _analisar_net_tcp(texto: str, v6: bool) -> dict:
    """/proc/net/tcp ou tcp6 -> {inode: (ip canônico, porta)} das escutas (estado 0A)."""
    escutas = {}
    for linha in texto.splitlines()[1:]:
        partes = linha.split()
        if len(partes) < 10 or partes[3] != "0A":
            continue
        endereco, _, porta = partes[1].partition(":")
        escutas[int(partes[9])] = (_ip_de_hex(endereco, v6), int(porta, 16))
    return escutas


def _ip_de_hex(texto: str, v6: bool) -> str:
    """Endereço do /proc/net (palavras de 32 bits em ordem do host, little-endian) -> IP canônico."""
    bruto = bytes.fromhex(texto)
    if len(bruto) != (16 if v6 else 4):
        raise ValueError("endereço de tamanho errado")
    ordenado = b"".join(bruto[i:i + 4][::-1] for i in range(0, len(bruto), 4))
    if v6:
        grupos = [ordenado[i:i + 2].hex() for i in range(0, 16, 2)]
        ip = higiene.ip_canonico(":".join(grupos))
    else:
        ip = higiene.ip_canonico(".".join(str(b) for b in ordenado))
    if ip is None:
        raise ValueError("endereço inválido")
    return ip


def _analisar_uid(texto: str) -> int:
    for linha in texto.splitlines():
        if linha.startswith("Uid:"):
            return int(linha.split()[1])
    raise ValueError("status sem Uid")


def _alcance(enderecos) -> str | None:
    alcances = [higiene.alcance(ip) for ip in enderecos]
    return max(alcances, key=_ORDEM_ALCANCE.index) if alcances else None


def versao_tupla(texto) -> tuple:
    """'0.31.2' -> (0, 31, 2). Sufixo depois de '-' ou '+' é ignorado; texto estranho é ValueError."""
    if not isinstance(texto, str):
        raise ValueError("versão não é texto")
    base = re.split(r"[-+]", texto.strip().lstrip("v"), maxsplit=1)[0]
    partes = base.split(".")
    if not partes or not all(p.isdigit() for p in partes):
        raise ValueError("versão fora do formato")
    return tuple(int(p) for p in partes)


def versao_suficiente(versao) -> bool:
    """A versão alcança a mínima de `catalogo/perguntas.json` (mecanica.versao_minima_ollama)?"""
    minima = modelos.catalogo("perguntas")["mecanica"]["versao_minima_ollama"]
    try:
        return versao_tupla(versao) >= versao_tupla(minima)
    except ValueError:
        return False


def digest_aprovado(cfg, digest) -> bool:
    """O digest do modelo é o aprovado em `ollama.digest` do config? Digest vazio no config nunca aprova."""
    aprovado = _digest(cfg["ollama"].get("digest") or "")
    return aprovado is not None and aprovado == _digest(digest or "")


def _digest(texto) -> str | None:
    m = _E_DIGEST.fullmatch(texto.strip().lower()) if isinstance(texto, str) else None
    return m.group(1) if m else None


def _analisar_modelos(dados) -> list:
    """Corpo de /api/tags -> [(nome, digest, tamanho, modificado_em)]. Item fora do formato vira None no digest."""
    if not isinstance(dados, dict) or not isinstance(dados.get("models"), list):
        raise ValueError("resposta de modelos fora do formato")
    saida = []
    for item in dados["models"]:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        tamanho = item.get("size")
        quando = tempo.ler(item.get("modified_at"))
        saida.append((higiene.limpar(item["name"], 200), _digest(item.get("digest")),
                      tamanho if isinstance(tamanho, int) and not isinstance(tamanho, bool) else -1,
                      tempo.iso(quando) if quando else None))
    return saida


def _analisar_carregados(dados) -> set:
    """Corpo de /api/ps -> nomes na memória."""
    if not isinstance(dados, dict) or not isinstance(dados.get("models"), list):
        raise ValueError("resposta de carregados fora do formato")
    return {higiene.limpar(m["name"], 200) for m in dados["models"]
            if isinstance(m, dict) and isinstance(m.get("name"), str)}


# ---------------------------------------------------------------------------
# Coleta local
# ---------------------------------------------------------------------------

def _variaveis(leitor) -> tuple:
    """(unidade ou None, {OLLAMA_X: valor}) da unidade e dos drop-ins, na ordem do systemd."""
    texto, unidade = "", None
    for caminho in ARQUIVOS_UNIDADE:
        try:
            texto = leitor.ler_texto(caminho, MAX_ARQUIVO)
        except OSError:
            continue
        unidade = UNIDADE
        break
    try:
        nomes = [n for n in leitor.listar(PASTA_DROPINS, 256) if n.endswith(".conf")]
    except OSError:
        nomes = []
    for nome in nomes:
        try:
            texto += "\n" + leitor.ler_texto(PASTA_DROPINS + "/" + nome, MAX_ARQUIVO)
        except OSError:
            continue
    variaveis = _analisar_ambiente(texto)
    return unidade, dict(sorted(variaveis.items())[:MAX_VARIAVEIS])


def _processo(leitor):
    """pid do primeiro processo com comm 'ollama', ou None."""
    for nome in leitor.listar("/proc", MAX_PROCESSOS):
        if not nome.isdigit():
            continue
        try:
            if leitor.ler_texto(f"/proc/{nome}/comm", 64).strip() == "ollama":
                return int(nome)
        except OSError:
            continue
    return None


def _escutas(leitor, pid: int) -> list:
    inodes = set()
    for fd in leitor.listar(f"/proc/{pid}/fd", MAX_FDS):
        try:
            alvo = leitor.link(f"/proc/{pid}/fd/{fd}")
        except OSError:
            continue
        if alvo.startswith("socket:[") and alvo.endswith("]"):
            inodes.add(int(alvo[8:-1]))
    tabela: dict = {}
    for caminho, v6 in (("/proc/net/tcp", False), ("/proc/net/tcp6", True)):
        try:
            tabela.update(_analisar_net_tcp(leitor.ler_texto(caminho, 4 * 1024 * 1024), v6))
        except OSError:
            continue
    return sorted({tabela[i] for i in inodes if i in tabela}, key=lambda x: (x[1], x[0]))


def _local(leitor) -> dict:
    unidade, variaveis = _variaveis(leitor)
    exes = [e for e in EXECUTAVEIS if leitor.existe(e)]
    pid = _processo(leitor)
    dados = {"ativo": pid is not None, "enderecos": [], "porta": None, "alcance": None, "uid": None,
             "unidade": unidade, "variaveis": variaveis, "exe": None, "exe_sha256": None}
    exe_real = exes[0] if exes else None
    if pid is not None:
        dados["uid"] = _analisar_uid(leitor.ler_texto(f"/proc/{pid}/status", 16384))
        try:
            alvo = leitor.link(f"/proc/{pid}/exe")
            exe_real = None if alvo.endswith(" (deleted)") or not alvo.startswith("/") else alvo
        except OSError:
            exe_real = None
        escutas = _escutas(leitor, pid)[:MAX_ENDERECOS]
        dados["enderecos"] = sorted({ip for ip, _ in escutas})
        dados["porta"] = escutas[0][1] if escutas else None
        dados["alcance"] = _alcance(dados["enderecos"])
    if exe_real:
        dados["exe"] = higiene.caminho_seguro(exe_real)
        try:
            dados["exe_sha256"] = leitor.resumo(exe_real, MAX_EXE)
        except OSError:
            dados["exe_sha256"] = None
    dados["instalado"] = bool(exes or unidade or pid is not None)
    return dados


# ---------------------------------------------------------------------------
# Coleta
# ---------------------------------------------------------------------------

def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer(*TIPOS):
        return c
    if rede is None:
        c.erro_em([t for t in TIPOS if c.quer(t)], "rede indisponível")
        return c
    try:
        local = _local(leitor)
    except _ERROS:
        c.erro_em([t for t in TIPOS if c.quer(t)], "leitura indisponível")
        return c
    versao, falha = None, None
    try:
        lida = rede.pedir("ollama_versao").dados
        versao = lida.get("version") if isinstance(lida, dict) else None
        versao = higiene.limpar(versao, 64) or None if isinstance(versao, str) else None
    except RedeErro as e:
        falha = e.tipo
    if c.quer("ollama"):
        c.fato("ollama", "ollama", {**local, "instalado": local["instalado"] or falha is None,
                                    "responde": falha is None, "versao": versao})
    if c.quer("ollama_modelo"):
        if falha is not None:
            if local["instalado"]:
                c.erro("ollama_modelo", f"ollama sem resposta ({falha})")
            return c  # não instalado: coletado e vazio
        try:
            _coletar_modelos(c, rede)
        except RedeErro as e:
            c.erro("ollama_modelo", f"ollama sem resposta ({e.tipo})")
        except _ERROS:
            c.erro("ollama_modelo", "resposta fora do formato")
    return c


def _coletar_modelos(c, rede) -> None:
    lista = _analisar_modelos(rede.pedir("ollama_modelos").dados)
    if len(lista) > MAX_MODELOS:
        raise ValueError("modelos demais")
    carregados = _analisar_carregados(rede.pedir("ollama_carregados").dados) if lista else set()
    for nome, digest, tamanho, quando in lista:
        c.fato("ollama_modelo", nome, {"nome": nome, "digest": digest, "tamanho": tamanho,
                                       "carregado": nome in carregados, "modificado_em": quando})
