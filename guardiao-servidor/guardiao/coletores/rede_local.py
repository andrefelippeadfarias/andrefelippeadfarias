"""Coletor da rede local: portas em escuta, conexões de saída, interfaces, rota padrão e DNS.

O nome de processo que o `ss` mostra é cortado e escolhido pelo próprio processo: aqui só
vale o pid, conferido em /proc/<pid>/exe.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re

from guardiao import higiene
from guardiao.coletores.comum import Coleta, motivo

TIPOS = ("escuta", "interface", "rota_padrao", "dns", "conexao_saida", "cliente_ia")

_ERROS = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError)
_PID = re.compile(r"\bpid=([0-9]{1,10})\b")
_UID = re.compile(r"\buid:([0-9]{1,10})\b")
_UNIDADE = re.compile(r"[A-Za-z0-9:_.@\\-]{1,200}\.(?:service|scope|socket|mount|timer|swap|slice)")
MAX_ENDERECOS = 256
MAX_DNS = 16
MAX_LINHAS = 100000
_STUBS = ("127.0.0.53", "127.0.0.54")
MAX_CLIENTES_IA = 200
PORTA_OLLAMA_PADRAO = 11434


# ---------------------------------------------------------------------------
# Analisadores (funções puras)
# ---------------------------------------------------------------------------

def _endereco_porta(texto: str) -> tuple:
    """'127.0.0.1:22', '[::]:22', '*:22', '127.0.0.53%lo:53' -> (ip canônico, porta)."""
    endereco, porta = texto.rsplit(":", 1)
    if endereco == "*":
        endereco = "::"
    ip = higiene.ip_canonico(endereco.split("%", 1)[0].strip("[]"))
    numero = int(porta)
    if ip is None or not 1 <= numero <= 65535:
        raise ValueError("endereço ou porta inválidos")
    return ip, numero


def _pid_e_uid(resto: str) -> tuple:
    pid = _PID.search(resto)
    uid = _UID.search(resto)
    if uid:
        uid_n = int(uid.group(1))
    else:
        uid_n = 0 if "ino:" in resto else None  # com -e o ss só mostra uid diferente de 0
    return (int(pid.group(1)) if pid and int(pid.group(1)) >= 1 else None), uid_n


def _analisar_ss_escuta(texto: str) -> list:
    """`ss -H -l -n -t -u -p -e` -> [{'proto','endereco','porta','pid','uid'}]. Linha estranha é pulada."""
    itens = []
    for linha in texto.splitlines()[:MAX_LINHAS]:
        partes = linha.split()
        if len(partes) < 5 or partes[0] not in ("tcp", "udp"):
            continue
        try:
            ip, porta = _endereco_porta(partes[4])
        except ValueError:
            continue
        pid, uid = _pid_e_uid(" ".join(partes[6:]))
        itens.append({"proto": partes[0], "endereco": ip, "porta": porta, "pid": pid, "uid": uid})
    return itens


def _analisar_ss_conexoes(texto: str, todos_pids: bool = False) -> list:
    """`ss -H -n -t -p state established` -> [{'local','porta_local','remoto','porta_remota','pid'}].

    Com `state established` as colunas de protocolo e estado não existem. Com `todos_pids`, cada item
    ganha 'pids': todos os pids da linha (um socket herdado aparece em vários processos).
    """
    itens = []
    for linha in texto.splitlines()[:MAX_LINHAS]:
        partes = linha.split()
        if partes and not partes[0].isdigit():
            partes = partes[2:]  # ss antigo que ainda imprime protocolo e estado
        if len(partes) < 4:
            continue
        try:
            local, porta_local = _endereco_porta(partes[2])
            remoto, porta_remota = _endereco_porta(partes[3])
        except ValueError:
            continue
        resto = " ".join(partes[4:])
        pid, _ = _pid_e_uid(resto)
        item = {"local": local, "porta_local": porta_local, "remoto": remoto, "porta_remota": porta_remota,
                "pid": pid}
        if todos_pids:
            item["pids"] = sorted({int(m.group(1)) for m in _PID.finditer(resto) if int(m.group(1)) >= 1})
        itens.append(item)
    return itens


def _analisar_ip_enderecos(texto: str) -> list:
    """`ip -j addr show` -> dados de fato `interface`, um por interface."""
    interfaces = []
    for item in json.loads(texto):
        nome = higiene.limpar(item["ifname"], 64)
        if not nome:
            continue
        enderecos, redes = [], []
        for info in item.get("addr_info") or []:
            ip = higiene.ip_canonico(str(info.get("local", "")))
            if ip is None:
                continue
            rede = higiene.rede_canonica(str(ipaddress.ip_interface(f"{ip}/{int(info.get('prefixlen', 128))}").network))
            if ip not in enderecos:
                enderecos.append(ip)
            if rede and rede not in redes:
                redes.append(rede)
        interfaces.append({
            "nome": nome,
            "ativa": item.get("operstate") in ("UP", "UNKNOWN"),
            "loopback": item.get("link_type") == "loopback" or "LOOPBACK" in (item.get("flags") or []),
            "enderecos": enderecos[:MAX_ENDERECOS],
            "redes": redes[:MAX_ENDERECOS],
        })
    return interfaces


def _analisar_ip_rotas(texto: str):
    """`ip -j route show` -> (gateway, interface) da rota padrão de menor métrica, ou None."""
    melhor = None
    for rota in json.loads(texto):
        if rota.get("dst") != "default" or not rota.get("gateway") or not rota.get("dev"):
            continue
        gateway = higiene.ip_canonico(str(rota["gateway"]))
        interface = higiene.limpar(rota["dev"], 64)
        metrica = int(rota.get("metric", 0))
        if gateway and interface and (melhor is None or metrica < melhor[0]):
            melhor = (metrica, gateway, interface)
    return None if melhor is None else melhor[1:]


def _analisar_resolv(texto: str) -> list:
    servidores = []
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) >= 2 and partes[0] == "nameserver":
            ip = higiene.ip_canonico(partes[1])
            if ip and ip not in servidores:
                servidores.append(ip)
    return servidores[:MAX_DNS]


def _unidade_de_cgroup(texto: str):
    """Conteúdo de /proc/<pid>/cgroup -> (caminho do cgroup v2 ou None, unidade do systemd ou None)."""
    caminho = None
    for linha in texto.splitlines():
        if linha.startswith("0::"):
            caminho = linha[3:]
            break
    if caminho is None:
        for linha in texto.splitlines():
            partes = linha.split(":", 2)
            if len(partes) == 3 and partes[1] == "name=systemd":
                caminho = partes[2]
    if not caminho:
        return None, None
    unidade = None
    for parte in reversed(caminho.split("/")):
        if _UNIDADE.fullmatch(parte) and not parte.endswith(".slice"):
            unidade = parte
            break
    return caminho, unidade


def _porta_da_url(url) -> int:
    """'http://127.0.0.1:11434' -> 11434; '[::1]:8080' -> 8080; sem porta ou estranha -> 11434."""
    if not isinstance(url, str):
        return PORTA_OLLAMA_PADRAO
    resto = url.split("://", 1)[-1].split("/", 1)[0].split("?", 1)[0]
    if resto.startswith("["):
        resto = resto[resto.find("]") + 1:] if "]" in resto else ""
    if ":" not in resto:
        return PORTA_OLLAMA_PADRAO
    texto = resto.rsplit(":", 1)[1]
    if texto.isdigit() and 1 <= int(texto) <= 65535:
        return int(texto)
    return PORTA_OLLAMA_PADRAO


def _uid_do_status(texto: str) -> int:
    for linha in texto.splitlines():
        if linha.startswith("Uid:"):
            return int(linha.split()[1])
    raise ValueError("status sem Uid")


def _inicio_do_stat(texto: str) -> int:
    """Campo 22 de /proc/<pid>/stat; o nome entre parênteses pode conter ')', então corta no último."""
    campos = texto[texto.rindex(")") + 2:].split()
    return int(campos[19])


# ---------------------------------------------------------------------------
# Coleta
# ---------------------------------------------------------------------------

def _dono(leitor, pid, cache: dict) -> dict:
    """inicio, exe e unidade de um pid; o que não der para ler fica nulo."""
    if pid is None:
        return {"inicio": None, "exe": None, "unidade": None}
    if pid in cache:
        return cache[pid]
    dono = {"inicio": None, "exe": None, "unidade": None}
    try:
        dono["inicio"] = _inicio_do_stat(leitor.ler_texto(f"/proc/{pid}/stat", 4096))
    except _ERROS:
        pass
    try:
        alvo = leitor.link(f"/proc/{pid}/exe")
        if alvo.startswith("/") and not alvo.startswith("/memfd:"):
            dono["exe"] = higiene.caminho_seguro(alvo[:-10] if alvo.endswith(" (deleted)") else alvo)
    except _ERROS:
        pass
    try:
        unidade = _unidade_de_cgroup(leitor.ler_texto(f"/proc/{pid}/cgroup", 65536))[1]
        dono["unidade"] = higiene.limpar(unidade, 200) if unidade else None
    except _ERROS:
        pass
    cache[pid] = dono
    return dono


def _escuta(c: Coleta, leitor, escutas: list, cache: dict) -> None:
    vistos = set()
    for item in escutas:
        chave = f"{item['proto']}/{item['endereco']}/{item['porta']}"
        if chave in vistos:
            continue
        vistos.add(chave)
        c.fato("escuta", chave, {**item, "alcance": higiene.alcance(item["endereco"]),
                                 **_dono(leitor, item["pid"], cache)})


def _conexao_saida(c: Coleta, leitor, escutas: list, cache: dict, s=None) -> None:
    if s is None:
        s = leitor.rodar("ss_conexoes")
    if motivo(s):
        c.erro("conexao_saida", motivo(s))
        return
    portas_escuta = {e["porta"] for e in escutas if e["proto"] == "tcp"}
    somas: dict = {}
    for con in _analisar_ss_conexoes(s.saida):
        if con["porta_local"] in portas_escuta or higiene.alcance(con["remoto"]) == "loopback":
            continue
        if con["pid"] is None:
            c.erro("conexao_saida", "dono da conexão não visível (falta root)")
            return
        chave = (con["pid"], con["remoto"], con["porta_remota"])
        somas[chave] = somas.get(chave, 0) + 1
    for (pid, remoto, porta), quantas in sorted(somas.items()):
        dono = _dono(leitor, pid, cache)
        c.fato("conexao_saida", f"{pid}/tcp/{remoto}/{porta}", {
            "pid": pid, "inicio": dono["inicio"], "exe": dono["exe"], "proto": "tcp", "ip_remoto": remoto,
            "porta_remota": porta, "alcance_remoto": higiene.alcance(remoto), "conexoes": quantas})


def _cliente_ia(c: Coleta, leitor, escutas: list, cache: dict, s, porta: int) -> None:
    """Processos ligados à IA local: porta remota igual à do Ollama e remoto que é desta máquina
    (loopback, o próprio endereço local da linha ou um endereço local visto nesta coleta).

    Fora: quem escuta na porta (o próprio servidor da IA) e o guardião. Soma por (pid, inicio).
    """
    if motivo(s):
        c.erro("cliente_ia", motivo(s))
        return
    servidores = {e["pid"] for e in escutas if e["proto"] == "tcp" and e["porta"] == porta and e["pid"]}
    proprio = os.getpid()
    somas: dict = {}
    conexoes = _analisar_ss_conexoes(s.saida, todos_pids=True)
    locais = {e["endereco"] for e in escutas} | {con["local"] for con in conexoes}
    locais -= {"0.0.0.0", "::"}
    for con in conexoes:
        if con["porta_remota"] != porta:
            continue
        remoto = con["remoto"]
        if higiene.alcance(remoto) != "loopback" and remoto != con["local"] and remoto not in locais:
            continue
        if not con["pids"]:
            c.erro("cliente_ia", "dono da conexão não visível (falta root)")
            return
        for pid in con["pids"]:
            if pid in servidores or pid == proprio:
                continue
            somas[pid] = somas.get(pid, 0) + 1
    contados: dict = {}
    uids: dict = {}
    for pid, quantas in sorted(somas.items()):
        dono = _dono(leitor, pid, cache)
        if dono["inicio"] is None:
            continue  # o processo já saiu
        chave = (pid, dono["inicio"])
        if chave not in contados:
            try:
                uids[chave] = _uid_do_status(leitor.ler_texto(f"/proc/{pid}/status", 65536))
            except _ERROS:
                uids[chave] = None
            contados[chave] = {"dono": dono, "conexoes": 0}
        contados[chave]["conexoes"] += quantas
    for (pid, inicio), item in sorted(contados.items())[:MAX_CLIENTES_IA]:
        dono = item["dono"]
        c.fato("cliente_ia", f"{pid}-{inicio}", {
            "pid": pid, "inicio": inicio, "exe": dono["exe"], "uid": uids[(pid, inicio)],
            "unidade": dono["unidade"], "porta": porta, "conexoes": item["conexoes"]})


def _interface(c: Coleta, leitor) -> None:
    s = leitor.rodar("ip_enderecos")
    if motivo(s):
        c.erro("interface", motivo(s))
        return
    try:
        interfaces = _analisar_ip_enderecos(s.saida)
    except _ERROS:
        c.erro("interface", "saída do ip malformada")
        return
    for dados in interfaces:
        c.fato("interface", dados["nome"], dados)


def _rota_padrao(c: Coleta, leitor) -> None:
    for familia, numero in (("ipv4", "4"), ("ipv6", "6")):
        s = leitor.rodar("ip_rotas", familia=numero)
        if motivo(s):
            c.erro("rota_padrao", motivo(s))
            return
        try:
            rota = _analisar_ip_rotas(s.saida)
        except _ERROS:
            c.erro("rota_padrao", "saída do ip malformada")
            return
        if rota:
            c.fato("rota_padrao", familia, {"familia": familia, "gateway": rota[0], "interface": rota[1]})


def _dns(c: Coleta, leitor) -> None:
    servidores = _analisar_resolv(leitor.ler_texto("/etc/resolv.conf", 65536, seguir_link=True))
    origem = "resolv_conf"
    if servidores and all(s in _STUBS for s in servidores):
        servidores = _analisar_resolv(leitor.ler_texto("/run/systemd/resolve/resolv.conf", 65536))
        origem = "systemd_resolved"
    c.fato("dns", "dns", {"servidores": servidores, "origem": origem})


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    cache: dict = {}
    if c.quer("escuta", "conexao_saida", "cliente_ia"):
        querem = [t for t in ("escuta", "conexao_saida", "cliente_ia") if c.quer(t)]
        s = leitor.rodar("ss_escutando")
        escutas = None
        if motivo(s):
            c.erro_em(querem, motivo(s))
        else:
            escutas = _analisar_ss_escuta(s.saida)
        if escutas is not None and c.quer("escuta"):
            try:
                _escuta(c, leitor, escutas, cache)
            except _ERROS:
                c.erro("escuta", "leitura indisponível")
        conexoes = None
        if escutas is not None and c.quer("conexao_saida", "cliente_ia"):
            conexoes = leitor.rodar("ss_conexoes")
        if escutas is not None and c.quer("conexao_saida"):
            try:
                _conexao_saida(c, leitor, escutas, cache, conexoes)
            except _ERROS:
                c.erro("conexao_saida", "leitura indisponível")
        if escutas is not None and c.quer("cliente_ia"):
            try:
                porta = _porta_da_url(((cfg or {}).get("ollama") or {}).get("url"))
                _cliente_ia(c, leitor, escutas, cache, conexoes, porta)
            except _ERROS:
                c.erro("cliente_ia", "leitura indisponível")
    for tipo, funcao in (("interface", _interface), ("rota_padrao", _rota_padrao), ("dns", _dns)):
        if c.quer(tipo):
            try:
                funcao(c, leitor)
            except _ERROS:
                c.erro(tipo, "leitura indisponível")
    return c
