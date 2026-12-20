"""Detectores do grupo DDO (Docker): contêiner privilegiado, docker.sock montado e porta publicada nova.

Os três comparam com a linha de base: sem base aprovada para `conteiner`, não emitem. Contêiner
recriado ganha id novo; por isso um contêiner conta como "já aprovado" também quando a base tem
outro com o mesmo nome e o mesmo risco.
"""
from __future__ import annotations

import ipaddress
import json

from guardiao import higiene, modelos, tempo

_MAX_REFS = 20
CAPACIDADES_PERIGOSAS = frozenset({"ALL", "SYS_ADMIN", "CAP_SYS_ADMIN", "SYS_MODULE", "CAP_SYS_MODULE",
                                   "SYS_PTRACE", "CAP_SYS_PTRACE"})


def _evento(id_, agora, entidade, resumo, fatos=()):
    item = modelos.do_catalogo("detectores", id_)
    refs = tuple(dict.fromkeys(f.ref for f in fatos))[-_MAX_REFS:]
    return modelos.novo_evento(id_, tempo.iso(agora), item["gravidade"], entidade, resumo, {}, fatos=refs)


def _ordenar(eventos) -> list:
    return sorted(eventos, key=lambda e: (json.dumps(modelos.descongelar(e.entidade), sort_keys=True), e.id))


def _nome(dados) -> str:
    return higiene.limpar(str(dados.get("nome") or "").lstrip("/"), 255)


def _privilegios(dados) -> list:
    motivos = []
    if dados.get("privilegiado"):
        motivos.append("privilegiado")
    if CAPACIDADES_PERIGOSAS & {str(c).upper() for c in dados.get("capacidades") or ()}:
        motivos.append("capacidades")
    if dados.get("modo_pid") == "host":
        motivos.append("pid_do_host")
    return motivos


def _base_tem(ctx, f, teste) -> bool:
    """O contêiner (pela chave ou pelo nome) já estava na base com o mesmo risco."""
    aprovado = ctx.na_base("conteiner", f.chave)
    if aprovado is not None and teste(aprovado):
        return True
    nome = _nome(f.dados)
    return any(_nome(d) == nome and teste(d) for d in ctx.base["conteiner"].values())


def _resumo(dados) -> dict:
    return {"conteiner": _nome(dados), "id": dados["id"], "imagem": higiene.limpar(dados["imagem"], 500)}


def _entidade(dados) -> dict:
    entidade = {"tipo": "conteiner", "id": dados["id"]}
    nome = _nome(dados)
    if nome:
        entidade["detalhe"] = nome
    return entidade


def _pronto(foto, ctx) -> bool:
    return foto.coletado("conteiner") and ctx.tem_base("conteiner")


def detectar_ddo_01(foto, cfg, agora, ctx) -> list:
    """Contêiner privilegiado (ou com capacidade perigosa, ou PID do host) fora da base e do config."""
    if not _pronto(foto, ctx):
        return []
    permitidos = set(cfg["docker"]["privilegiados_permitidos"])
    eventos = []
    for f in foto.de("conteiner"):
        motivos = _privilegios(f.dados)
        if not motivos or _nome(f.dados) in permitidos or _base_tem(ctx, f, _privilegios):
            continue
        resumo = {**_resumo(f.dados), "motivos": motivos,
                  "capacidades": sorted(higiene.limpar(str(c), 40) for c in f.dados["capacidades"])}
        eventos.append(_evento("DDO-01", agora, _entidade(f.dados), resumo, (f,)))
    return _ordenar(eventos)


def detectar_ddo_02(foto, cfg, agora, ctx) -> list:
    """Contêiner com /var/run/docker.sock montado, fora da base e do config."""
    if not _pronto(foto, ctx):
        return []
    permitidos = set(cfg["docker"]["sock_permitido"])
    eventos = []
    for f in foto.de("conteiner"):
        if not f.dados["docker_sock"] or _nome(f.dados) in permitidos:
            continue
        if _base_tem(ctx, f, lambda d: bool(d.get("docker_sock"))):
            continue
        montagens = [higiene.limpar(m, 255) for m in f.dados["montagens"] if "docker.sock" in m]
        eventos.append(_evento("DDO-02", agora, _entidade(f.dados), {**_resumo(f.dados), "montagens": montagens},
                               (f,)))
    return _ordenar(eventos)


def _publicada(texto):
    """'<proto>/<ip>/<porta>' -> (proto, ip, porta), ou None se a forma não confere."""
    partes = str(texto).split("/")
    if len(partes) != 3 or partes[0] not in ("tcp", "udp") or not partes[2].isdigit():
        return None
    porta = int(partes[2])
    if not 1 <= porta <= 65535:
        return None
    return partes[0], partes[1] or "0.0.0.0", porta


def _para_o_mundo(ip: str) -> bool:
    if "%" in ip:
        return False  # zona IPv6 é texto livre: não vira IP
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return endereco.is_unspecified or endereco.is_global


def detectar_ddo_03(foto, cfg, agora, ctx) -> list:
    """Porta publicada para o mundo que nenhum contêiner da base publicava."""
    if not _pronto(foto, ctx):
        return []
    na_base = set()
    for d in ctx.base["conteiner"].values():
        for texto in d.get("publicadas") or ():
            p = _publicada(texto)
            if p is not None:
                na_base.add((p[0], p[2]))
    grupos: dict = {}
    for f in sorted(foto.de("conteiner"), key=lambda x: x.chave):
        for texto in f.dados["publicadas"]:
            p = _publicada(texto)
            if p is None or not _para_o_mundo(p[1]) or (p[0], p[2]) in na_base:
                continue
            grupos.setdefault((p[0], p[2]), []).append((f, p[1]))
    eventos = []
    for (proto, porta), itens in grupos.items():
        f, ip = itens[0]
        resumo = {**_resumo(f.dados), "proto": proto, "porta": porta, "ip_host": ip,
                  "conteineres": sorted({_nome(x.dados) for x, _ in itens})}
        eventos.append(_evento("DDO-03", agora, {"tipo": "porta", "proto": proto, "porta": porta}, resumo,
                               [x for x, _ in itens]))
    return _ordenar(eventos)


DETECTORES = {"DDO-01": detectar_ddo_01, "DDO-02": detectar_ddo_02, "DDO-03": detectar_ddo_03}
