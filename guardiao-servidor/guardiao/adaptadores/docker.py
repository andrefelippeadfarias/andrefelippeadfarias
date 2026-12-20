"""Adaptador do Docker: `docker ps -q` e um `docker inspect <id>` por contêiner em execução.

Sem amostra real (não havia Docker na captura): o formato segue a documentação do
`docker inspect` e as amostras feitas à mão levam `nao-verificada` no nome. Nome e imagem são
escolhidos por quem cria o contêiner: saem limpos por `higiene.limpar`. A porta publicada sai
como `<proto>/<ip do host>/<porta>`, com IP vazio virando `0.0.0.0` (o mundo inteiro).
O `docker.sock` e o `dockerd` em TCP são lidos do disco, sem comando.
"""
from __future__ import annotations

import json
import re

from guardiao import higiene, tempo
from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import ErroSistema

TIPOS = ("docker", "conteiner")
MAX_CONTEINERES = 500
MAX_ITENS = 100
SOQUETES = ("/run/docker.sock", "/var/run/docker.sock")
CONFIGS_TCP = ("/etc/docker/daemon.json", "/usr/lib/systemd/system/docker.service",
               "/lib/systemd/system/docker.service",
               "/etc/systemd/system/docker.service.d/override.conf")
_ERROS = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError)
_ID = re.compile(r"[0-9a-f]{12,64}")
_ID_COMPLETO = re.compile(r"[0-9a-f]{64}")
_CRIADO = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.\d+)?Z")
_TCP = re.compile(r"tcp://")
# mensagens do cliente com o serviço parado: a antiga (até o Docker 27) e a nova (28 em diante)
_PARADO = ("Cannot connect to the Docker daemon", "Is the docker daemon running",
           "failed to connect to the docker API", "if the daemon is running")


# -- analisadores (puros) -------------------------------------------------------
def _analisar_ids(texto: str) -> list:
    """`docker ps -q` -> ids; linha fora do formato levanta ValueError."""
    ids = []
    for linha in (texto or "").split():
        if not _ID.fullmatch(linha):
            raise ValueError("id de contêiner fora do formato")
        if linha not in ids:
            ids.append(linha)
    return ids


def _lista(valor) -> list:
    if not isinstance(valor, list):
        return []
    return [t for t in (higiene.limpar(v, 200) for v in valor[:MAX_ITENS] if isinstance(v, str)) if t]


def _publicadas(ligacoes) -> list:
    saida = []
    for porta_proto, alvos in (ligacoes or {}).items():
        proto = str(porta_proto).rpartition("/")[2].lower() or "tcp"
        if proto not in ("tcp", "udp", "sctp"):
            continue
        for alvo in alvos or []:
            ip = (alvo or {}).get("HostIp") or "0.0.0.0"
            ip = higiene.ip_canonico(ip)
            porta = str((alvo or {}).get("HostPort") or "")
            if ip is None or not porta.isdigit() or not 0 < int(porta) < 65536:
                continue
            item = f"{proto}/{ip}/{int(porta)}"
            if item not in saida:
                saida.append(item)
    return sorted(saida)[:MAX_ITENS]


def _montagens(mounts) -> tuple:
    saida, sock = [], False
    for m in (mounts or [])[:MAX_ITENS]:
        if not isinstance(m, dict):
            continue
        origem, destino = str(m.get("Source") or ""), str(m.get("Destination") or "")
        if origem.endswith("/docker.sock") or destino.endswith("/docker.sock"):
            sock = True
        modo = "rw" if m.get("RW", True) else "ro"
        saida.append(f"{higiene.codificar(origem) or '-'}:{higiene.codificar(destino) or '-'}:{modo}")
    return saida, sock


def _criado(texto):
    casou = _CRIADO.fullmatch(str(texto or ""))
    instante = casou.group(1) + "Z" if casou else None
    return instante if instante and tempo.valido(instante) else None


def _analisar_inspecao(texto: str) -> dict:
    """Saída de `docker inspect <id>` -> dados do fato `conteiner`. Forma inesperada levanta ValueError."""
    dados = json.loads(texto)
    if isinstance(dados, list):
        if len(dados) != 1:
            raise ValueError("esperado um contêiner")
        dados = dados[0]
    if not isinstance(dados, dict):
        raise ValueError("esperado objeto")
    ident = str(dados.get("Id") or "")
    if not _ID_COMPLETO.fullmatch(ident):
        raise ValueError("id fora do formato")
    hc = dados.get("HostConfig") or {}
    cfg = dados.get("Config") or {}
    estado = dados.get("State") or {}
    montagens, sock = _montagens(dados.get("Mounts"))
    nome = higiene.limpar(str(dados.get("Name") or "").lstrip("/"), 200) or ident[:12]
    return {
        "id": ident,
        "nome": nome,
        "imagem": higiene.limpar(str(cfg.get("Image") or dados.get("Image") or ""), 500) or "?",
        "rodando": estado.get("Running") is True,
        "privilegiado": hc.get("Privileged") is True,
        "capacidades": _lista(hc.get("CapAdd")),
        "modo_pid": higiene.limpar(str(hc.get("PidMode") or ""), 200),
        "modo_rede": higiene.limpar(str(hc.get("NetworkMode") or ""), 200),
        "montagens": montagens,
        "docker_sock": sock,
        "publicadas": _publicadas(hc.get("PortBindings")),
        "opcoes_seguranca": _lista(hc.get("SecurityOpt")),
        "usuario": higiene.limpar(str(cfg.get("User") or ""), 200),
        "somente_leitura": hc.get("ReadonlyRootfs") is True,
        "criado_em": _criado(dados.get("Created")),
    }


# -- coleta ---------------------------------------------------------------------
def _soquete(leitor) -> tuple:
    for caminho in SOQUETES:
        try:
            e = leitor.estado(caminho, seguir_link=True)
        except OSError:
            continue
        return f"{e.modo:04o}", e.gid
    return None, None


def _api_tcp(leitor):
    lido = False
    for caminho in CONFIGS_TCP:
        try:
            texto = leitor.ler_texto(caminho, 65536)
        except OSError:
            continue
        lido = True
        if _TCP.search(texto):
            return True
    return False if lido else None


def _estado(leitor, estado, conteineres):
    modo, gid = _soquete(leitor)
    return {"estado": estado, "versao": None, "conteineres": conteineres, "soquete_modo": modo,
            "soquete_gid": gid, "api_tcp": _api_tcp(leitor)}


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer(*TIPOS):
        return c
    if not bool((cfg.get("adaptadores") or {}).get("docker", True)):
        if c.quer("docker"):
            c.fato("docker", "docker", {"estado": "desligado", "versao": None, "conteineres": None,
                                        "soquete_modo": None, "soquete_gid": None, "api_tcp": None})
        return c
    try:
        s = leitor.rodar("docker_ids")
        if s.ausente:
            estado, ids = "ausente", []
        elif motivo(s):
            parado = s.codigo > 0 and any(p in s.erro for p in _PARADO)
            estado, ids = ("desligado", []) if parado else ("erro", None)
            if not parado:
                c.erro("conteiner", motivo(s))
        else:
            try:
                estado, ids = "ok", _analisar_ids(s.saida)[:MAX_CONTEINERES]
            except ValueError:
                estado, ids = "erro", None
                c.erro("conteiner", "lista de contêineres malformada")
        if c.quer("conteiner"):
            for ident in ids or []:
                try:
                    i = leitor.rodar("docker_inspecionar", id=ident)
                except ErroSistema:
                    c.erro("conteiner", "id recusado")
                    break
                if motivo(i):
                    if i.codigo > 0 and "No such" in i.erro:
                        continue  # parou entre o `ps` e o `inspect`
                    c.erro("conteiner", motivo(i))
                    break
                try:
                    dados = _analisar_inspecao(i.saida)
                except _ERROS:
                    c.erro("conteiner", "inspeção malformada")
                    break
                c.fato("conteiner", dados["id"][:12], dados)
        if c.quer("docker"):
            c.fato("docker", "docker", _estado(leitor, estado, None if ids is None else len(ids)))
    except _ERROS:
        c.erro_em(TIPOS, "falha ao consultar o Docker")
    return c
