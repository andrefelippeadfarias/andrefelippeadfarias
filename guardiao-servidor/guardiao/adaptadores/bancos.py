"""Adaptador dos bancos: Redis (PING sem senha), regras do PostgreSQL e contas do MySQL/MariaDB.

- Redis: `PONG` = responde sem senha (ruim); `NOAUTH Authentication required.` em stdout com
  código 0 = exige senha (bom); falha de conexão = não há Redis ali. A leitura `redis_ping` é
  fixa em 127.0.0.1 e recebe a porta: cada porta de `bancos.redis_portas` é consultada e vira um
  fato `redis` (chave `127.0.0.1/<porta>`). No resumo vale a pior situação entre as portas
  (ok > erro > ausente).
- PostgreSQL: `pg_hba_file_rules` com `netmask` (o `address` vem sem máscara: `0.0.0.0` com
  `0.0.0.0` é o mundo inteiro); roda como a conta `postgres`, porque como root dá código 2.
- MySQL: `user, host, plugin` e o booleano `authentication_string = ''` (o hash nunca é lido);
  conta por socket (`unix_socket`, `auth_socket`) não conta como sem senha.
Banco ausente é normal: o tipo sai coletado e vazio.
"""
from __future__ import annotations

import ipaddress

from guardiao import higiene, modelos
from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import ErroSistema

TIPOS = ("bancos", "redis", "pg_hba_regra", "mysql_conta")
ENDERECO_REDIS = "127.0.0.1"
MAX_PORTAS_REDIS = 64
USUARIO_PG = "postgres"
MAX_LINHAS = 5000
_ERROS = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError)
_SOCKET = ("unix_socket", "auth_socket")
_SEM_CONEXAO = ("Could not connect", "Connection refused")
_PG_PARADO = ("No such file or directory", "Connection refused", "Is the server running")
_MY_PARADO = ("ERROR 2002", "ERROR 2003", "Can't connect")
_LOOPBACK = (ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("::1/128"))


# -- analisadores (puros) -------------------------------------------------------
def _analisar_ping(texto: str):
    """Saída do PING -> exige senha (True/False), ou None se a resposta não é do Redis."""
    primeira = (texto or "").strip().splitlines()[:1]
    if primeira == ["PONG"]:
        return False
    if primeira and primeira[0].startswith("NOAUTH"):
        return True
    return None


def _de_rede(tipo: str, endereco, mascara) -> bool:
    if not tipo.startswith("host") or endereco is None:
        return False
    if endereco == "samehost":
        return False
    if "%" in endereco or "%" in str(mascara or ""):
        return True  # zona IPv6 é texto livre: trata como o que não se entende (vale para a rede)
    try:
        prefixo = ""
        if mascara:
            bits = int(ipaddress.ip_address(mascara))
            prefixo = "/" + str(bin(bits).count("1"))
        rede = ipaddress.ip_network(endereco + prefixo, strict=False)
    except ValueError:
        return True  # samenet, all, nome de máquina: vale para a rede
    return not any(rede.version == lo.version and rede.subnet_of(lo) for lo in _LOOPBACK)


def _analisar_hba(texto: str) -> list:
    """`psql -XAt` (type|database|user_name|address|netmask|auth_method|error) -> regras válidas.

    Linha com erro (a regra não vale) ou fora do formato fica de fora.
    """
    regras = []
    for linha in (texto or "").splitlines()[:MAX_LINHAS]:
        partes = linha.split("|")
        if len(partes) < 7:
            continue
        tipo, banco, usuario, endereco, mascara, metodo = (p.strip() for p in partes[:6])
        erro = "|".join(partes[6:]).strip()
        # banco e usuário com '|' no nome deslocam as colunas: a linha é recusada
        if len(partes) > 7 or erro or not tipo or not metodo:
            continue
        endereco, mascara = endereco or None, mascara or None
        regras.append({
            "tipo": higiene.limpar(tipo, 40),
            "banco": higiene.limpar(banco, 500) or "?",
            "usuario": higiene.limpar(usuario, 500) or "?",
            "endereco": higiene.limpar(endereco, 500) if endereco else None,
            "mascara": higiene.limpar(mascara, 500) if mascara else None,
            "metodo": higiene.limpar(metodo, 40),
            "confia": metodo == "trust",
            "de_rede": _de_rede(tipo, endereco, mascara),
        })
    return regras


def _analisar_contas(texto: str) -> list:
    """`mysql -B -N` (user, host, plugin, authentication_string='') -> contas."""
    contas = []
    for linha in (texto or "").splitlines()[:MAX_LINHAS]:
        partes = linha.split("\t")
        if len(partes) != 4 or partes[3] not in ("0", "1", "NULL"):
            continue
        usuario, host, plugin, vazio = partes
        plugin = higiene.limpar(plugin, 100) if plugin not in ("", "NULL") else None
        contas.append({
            "usuario": higiene.limpar(usuario, 200),
            "host": higiene.limpar(host, 255) or "?",
            "plugin": plugin,
            "sem_senha": vazio == "1" and plugin not in _SOCKET,
            "qualquer_host": host == "%",
        })
    return contas


# -- coleta ---------------------------------------------------------------------
def _rodar(leitor, nome, **args):
    try:
        return leitor.rodar(nome, **args)
    except ErroSistema:
        return None


def _portas_redis(cfg) -> list:
    portas = []
    for p in (cfg.get("bancos") or {}).get("redis_portas") or []:
        if isinstance(p, int) and not isinstance(p, bool) and p not in portas:  # o config já validou
            portas.append(p)
    return portas[:MAX_PORTAS_REDIS]


def _redis_porta(leitor, c, porta):
    s = _rodar(leitor, "redis_ping", porta=porta)
    if s is None:
        c.erro("redis", "leitura recusada")
        return "erro"
    if s.ausente:
        return "ausente"
    if motivo(s):
        if s.codigo > 0 and any(p in s.erro for p in _SEM_CONEXAO):
            return "ausente"
        return "erro"
    senha = _analisar_ping(s.saida)
    if senha is None:
        return "erro"
    if c.quer("redis"):
        c.fato("redis", f"{ENDERECO_REDIS}/{porta}", {"endereco": ENDERECO_REDIS, "porta": porta,
                                                      "responde": True, "exige_senha": senha})
    return "ok"


def _redis(leitor, c, cfg):
    portas = _portas_redis(cfg)
    if not portas:
        return "desligado"
    estados = [_redis_porta(leitor, c, porta) for porta in portas]
    return next((e for e in ("ok", "erro") if e in estados), "ausente")


def _consultar(leitor, c, tipo, nome, analisar, parado, chave, **args):
    s = _rodar(leitor, nome, **args)
    if s is None:
        c.erro(tipo, "leitura recusada")
        return "erro"
    if s.ausente:
        return "ausente"
    if motivo(s):
        if s.codigo > 0 and any(p in s.erro for p in parado):
            return "desligado"
        c.erro(tipo, motivo(s))
        return "erro"
    if c.quer(tipo):
        for dados in analisar(s.saida):
            c.fato(tipo, chave(dados), dados)
    return "ok"


def _chave_hba(d):
    return modelos.chave_de(d["tipo"], d["banco"], d["usuario"], d["endereco"], d["mascara"], d["metodo"])


def _chave_conta(d):
    return modelos.chave_de(d["usuario"], d["host"])


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer(*TIPOS):
        return c
    ligado = bool((cfg.get("adaptadores") or {}).get("bancos", True))
    opcoes = cfg.get("bancos") or {}
    resumo = {"redis": "desligado", "postgres": "desligado", "mysql": "desligado"}
    if ligado:
        try:
            if c.quer("bancos", "redis"):
                resumo["redis"] = _redis(leitor, c, cfg)
            if c.quer("bancos", "pg_hba_regra") and opcoes.get("postgres", True):
                resumo["postgres"] = _consultar(leitor, c, "pg_hba_regra", "psql_hba", _analisar_hba, _PG_PARADO,
                                                _chave_hba, usuario=USUARIO_PG)
            if c.quer("bancos", "mysql_conta") and opcoes.get("mysql", True):
                resumo["mysql"] = _consultar(leitor, c, "mysql_conta", "mysql_usuarios", _analisar_contas, _MY_PARADO,
                                             _chave_conta)
        except _ERROS:
            c.erro_em(TIPOS, "falha ao consultar os bancos")
            return c
    if c.quer("bancos"):
        valores = set(resumo.values())
        estado = next((e for e in ("ok", "erro", "desligado") if e in valores), "ausente")
        c.fato("bancos", "bancos", {"estado": estado, **resumo})
    return c
