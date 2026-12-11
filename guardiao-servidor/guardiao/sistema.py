"""Ponto único de contato com o sistema operacional.

Tudo o que o guardião executa, lê ou altera na máquina passa por aqui:

- duas tabelas FECHADAS de comandos, `LEITURAS` e `EFEITOS`. Nada fora delas
  roda. Cada comando tem binário por caminho absoluto, argumentos fixos e
  parâmetros que só entram depois de passar por um validador de lista fechada;
- `Sistema`: o executor de verdade (sem shell, ambiente mínimo, tempo limite,
  corte de saída) e os primitivos de sinal e de arquivo;
- `Leitor`: a face somente leitura (comandos de `LEITURAS` e arquivos dentro de
  uma raiz, sem seguir link);
- `Efeitos`: a face que altera a máquina, e só o que o modo de operação permite.

`subprocess`, sinais (`pidfd`) e o aviso ao systemd só existem neste módulo.
"""

from __future__ import annotations

import errno
import hashlib
import ipaddress
import os
import pwd
import re
import selectors
import signal
import socket
import stat
import subprocess
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Callable, Iterator, Mapping, Optional

MEBI = 1024 * 1024
AMBIENTE = MappingProxyType({"LC_ALL": "C", "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"})
PREFIXO_BAIXA = (("/usr/bin/nice", "-n", "19"), ("/usr/bin/ionice", "-c3"))
PASTA_DADOS = "/var/lib/guardiao"
PASTA_QUARENTENA = PASTA_DADOS + "/quarentena"
CLASSES = ("leitura", "aplicar", "desfazer")
ENTRADAS = ("", "validada")  # sem entrada padrão; ou script, que só passa com validador registrado em Efeitos
MAX_ENTRADA = MEBI
_MAX_ERRO = 64 * 1024
_MAX_LINKS = 40

# Conjuntos da tabela `inet guardiao` (Anexo A do projeto), por tipo de elemento.
CONJUNTOS_IP = ("admins4", "admins6", "essenciais4", "essenciais6", "banidos4", "banidos6", "saida4", "saida6",
                "reputacao4", "reputacao6")
CONJUNTOS_REDE = ("admins4", "admins6", "essenciais4", "essenciais6", "reputacao4", "reputacao6")
CONJUNTOS_PORTA = ("portas_ssh", "portas_tcp", "portas_udp")
CONJUNTOS_NFT = tuple(dict.fromkeys(CONJUNTOS_IP + CONJUNTOS_PORTA + ("isolamento",)))

# Propriedades pedidas ao systemd. Lista fechada: quem precisar de outra acrescenta aqui.
PROPRIEDADES_UNIDADE = ("Id", "Names", "Description", "LoadState", "ActiveState", "SubState", "UnitFileState",
                        "FragmentPath", "DropInPaths", "Type", "ExecStart", "User", "Group", "MainPID", "Restart",
                        "NRestarts", "ActiveEnterTimestamp", "TriggeredBy")
PROPRIEDADES_SESSAO = ("Id", "Name", "User", "Type", "Class", "State", "Active", "Remote", "RemoteHost",
                       "RemoteUser", "Service", "TTY", "Leader", "Scope", "Timestamp")


class ErroSistema(Exception):
    """Base dos erros deste módulo."""


def _rotulo(nome) -> str:
    """Nome para mensagem de erro: o que não tem cara de nome de tabela não é repetido."""
    return nome if isinstance(nome, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", nome) else "?"


class ComandoNegado(ErroSistema):
    """O nome pedido não está na tabela fechada."""


class ParametroInvalido(ErroSistema):
    """Parâmetro ausente, sobrando ou reprovado pelo validador. A mensagem nunca repete o valor."""


class EfeitoNegado(ErroSistema):
    """Efeito recusado antes de tocar a máquina. `motivo` diz por quê."""

    def __init__(self, efeito, motivo: str):
        self.efeito = _rotulo(efeito)
        self.motivo = motivo
        super().__init__(f"efeito negado ({self.efeito}): {motivo}")


class IdentidadeDivergente(ErroSistema):
    """O processo no PID já não é o que foi visto (início ou boot diferentes). Nenhum sinal saiu."""


class CaminhoRecusado(OSError):
    """Caminho fora da raiz, com link, ou que não é o tipo de arquivo esperado."""


# ---------------------------------------------------------------------------
# Tipos
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Saida:
    """Resultado de um comando. Nunca é exceção: ferramenta ausente e tempo esgotado vêm aqui."""

    codigo: int            # código de saída; -1 quando o comando não rodou até o fim
    saida: str             # saída padrão (UTF-8, bytes inválidos trocados), até max_bytes
    erro: str              # saída de erro, até 64 KiB
    truncada: bool = False  # passou de max_bytes: o processo foi interrompido e `saida` traz o começo
    ausente: bool = False   # o binário não existe nesta máquina
    duracao_ms: int = 0
    esgotou: bool = False   # estourou o tempo limite e foi morto
    ok: bool = False        # terminou sozinho, no prazo, com código aceito pelo comando


@dataclass(frozen=True)
class Parametro:
    """Um parâmetro de comando: o tipo escolhe o validador; os demais campos o apertam."""

    tipo: str
    opcoes: tuple = ()     # enum e conjunto_nft: valores aceitos
    prefixos: tuple = ()   # caminho: pastas permitidas
    minimo: int = 0        # inteiro
    maximo: int = 0


@dataclass(frozen=True)
class Comando:
    """Um comando fixo. `argv` leva marcadores `{nome}`; cada parâmetro ocupa um único elemento."""

    nome: str
    binarios: tuple                    # candidatos por caminho absoluto; vale o primeiro que existir
    argv: tuple = ()
    parametros: Mapping = field(default_factory=dict)
    tempo_s: float = 10.0
    max_bytes: int = MEBI
    entrada: str = ""                  # um de ENTRADAS
    como_usuario: bool = False         # roda com uid/gid do parâmetro `usuario` (nunca uid 0)
    prioridade_baixa: bool = False     # prefixo fixo nice/ionice
    codigos_ok: tuple = (0,)
    classe: str = "leitura"            # um de CLASSES
    ambiente: tuple = ()               # pares fixos somados ao ambiente mínimo

    def __post_init__(self):
        object.__setattr__(self, "parametros", MappingProxyType(dict(self.parametros)))
        _conferir_comando(self)

    @property
    def exige_validador(self) -> bool:
        return self.entrada == "validada"


@dataclass(frozen=True)
class Primitivo:
    """Efeito que não é comando: sinal ou operação de arquivo feita pelo próprio `Efeitos`."""

    nome: str
    classe: str
    sinal: int = 0


@dataclass(frozen=True)
class Estado:
    """O que `lstat` diz de um caminho."""

    tipo: str          # arquivo, pasta, link, fifo, soquete, bloco, caractere, outro
    modo: int          # bits de permissão, com setuid, setgid e sticky
    uid: int
    gid: int
    tamanho: int
    mtime: float
    inode: int
    dispositivo: int


@dataclass(frozen=True)
class Espaco:
    """Ocupação da partição que contém um caminho."""

    total: int
    livre: int             # bytes disponíveis para usuário comum
    inodes: int
    inodes_livres: int


# ---------------------------------------------------------------------------
# Validadores de parâmetro (lista fechada)
# ---------------------------------------------------------------------------

_NOME = re.compile(r"[a-z][a-z0-9_]{0,63}")
_MARCADOR = re.compile(r"\{([a-z][a-z0-9_]*)\}")
_UNIDADE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_@:.-]{0,239}\.(service|socket|timer|target|path|mount|slice|scope|automount|swap)")
_USUARIO = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}\$?")
_CURSOR = re.compile(r"[a-z]=[0-9a-f]{1,64}(;[a-z]=[0-9a-f]{1,64}){1,11}")
_CONTEINER = re.compile(r"[0-9a-f]{12,64}")
_SIMPLES = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_BOOT = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_BOOT_SEM_HIFENS = re.compile(r"[0-9a-f]{32}")


def _boot_do_kernel(boot_id):
    """O boot_id na forma do arquivo do kernel (com hífens). A fotografia o guarda sem hífens."""
    if isinstance(boot_id, str) and _BOOT_SEM_HIFENS.fullmatch(boot_id):
        b = boot_id
        return f"{b[:8]}-{b[8:12]}-{b[12:16]}-{b[16:20]}-{b[20:]}"
    return boot_id
_PROIBIDOS = re.compile(r"[\x00-\x1f\x7f]")


def _texto(valor) -> str:
    if not isinstance(valor, str):
        raise ValueError("não é texto")
    return valor


def _inteiro(valor) -> int:
    if isinstance(valor, bool):
        raise ValueError("não é inteiro")
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str) and re.fullmatch(r"[0-9]{1,10}", valor):
        return int(valor)
    raise ValueError("não é inteiro")


def _v_porta(p: Parametro, valor) -> str:
    n = _inteiro(valor)
    if not 1 <= n <= 65535:
        raise ValueError("porta fora de 1 a 65535")
    return str(n)


def _v_inteiro(p: Parametro, valor) -> str:
    n = _inteiro(valor)
    if not p.minimo <= n <= p.maximo:
        raise ValueError(f"fora da faixa de {p.minimo} a {p.maximo}")
    return str(n)


def _v_ip(p: Parametro, valor) -> str:
    texto = str(valor) if isinstance(valor, (ipaddress.IPv4Address, ipaddress.IPv6Address)) else _texto(valor)
    try:
        ip = ipaddress.ip_address(texto if "%" not in texto else "")
    except ValueError:
        raise ValueError("não é endereço IP") from None
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped  # '::ffff:a.b.c.d' vale como o IPv4, que é como o kernel o trata
    if ip.is_unspecified:
        raise ValueError("endereço não especificado (0.0.0.0 ou ::) não é alvo")
    return str(ip)


def _v_rede(p: Parametro, valor) -> str:
    texto = str(valor) if isinstance(valor, (ipaddress.IPv4Network, ipaddress.IPv6Network)) else _texto(valor)
    try:
        rede = ipaddress.ip_network(texto if "%" not in texto and "/" in texto else "", strict=True)
    except ValueError:
        raise ValueError("não é rede na forma endereço/prefixo, sem bits de máquina") from None
    if rede.prefixlen < (8 if rede.version == 4 else 32):
        raise ValueError("rede larga demais (prefixo mínimo /8 em IPv4 e /32 em IPv6)")
    return str(rede)


def _por_molde(molde: re.Pattern, descricao: str) -> Callable:
    def validar(p: Parametro, valor) -> str:
        if not molde.fullmatch(_texto(valor)):
            raise ValueError(f"não é {descricao}")
        return valor
    return validar


def _v_enum(p: Parametro, valor) -> str:
    if _texto(valor) not in p.opcoes:
        raise ValueError("fora da lista de valores aceitos")
    return valor


def _v_conjunto(p: Parametro, valor) -> str:
    if _texto(valor) not in CONJUNTOS_NFT or (p.opcoes and valor not in p.opcoes):
        raise ValueError("não é conjunto do guardião aceito aqui")
    return valor


def _v_caminho(p: Parametro, valor) -> str:
    texto = _texto(valor)
    if not texto.startswith("/") or len(texto) > 4096 or _PROIBIDOS.search(texto):
        raise ValueError("não é caminho absoluto limpo")
    if texto != "/" and any(parte in ("", ".", "..") for parte in texto.split("/")[1:]):
        raise ValueError("caminho com '..', '.' ou barra sobrando")
    for prefixo in p.prefixos:
        if prefixo == "/" or texto == prefixo or texto.startswith(prefixo + "/"):
            return texto
    raise ValueError("fora das pastas permitidas")


_REPO_SSH = re.compile(r"ssh://[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9.-]*(?::([0-9]{1,5}))?/[A-Za-z0-9._@:/-]*")
_REPO_SCP = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9.-]*:[A-Za-z0-9._@:/-]+")


def _v_repositorio(p: Parametro, valor) -> str:
    """Repositório do borg: caminho local (como `caminho`, sob `prefixos`) ou remoto por ssh.

    Remoto: `ssh://usuario@host[:porta]/caminho` ou `usuario@host:caminho`; só letras, dígitos e
    `. _ - @ : /`, até 300 caracteres, sem começar por '-' e sem '..'.
    """
    texto = _texto(valor)
    if texto.startswith("/"):
        return _v_caminho(p, texto)
    if len(texto) > 300 or texto.startswith("-") or ".." in texto or not re.fullmatch(r"[A-Za-z0-9._@:/-]+", texto):
        raise ValueError("não é repositório limpo")
    ssh = _REPO_SSH.fullmatch(texto)
    if ssh is None and _REPO_SCP.fullmatch(texto) is None:
        raise ValueError("não é repositório remoto na forma ssh://usuario@host/caminho ou usuario@host:caminho")
    if ssh is not None and ssh.group(1) is not None and not 1 <= int(ssh.group(1)) <= 65535:
        raise ValueError("porta fora de 1 a 65535")
    return texto


VALIDADORES: Mapping[str, Callable] = MappingProxyType({
    "porta": _v_porta,
    "ip": _v_ip,
    "rede": _v_rede,
    "unidade": _por_molde(_UNIDADE, "nome de unidade do systemd"),
    "usuario": _por_molde(_USUARIO, "nome de usuário"),
    "caminho": _v_caminho,
    "repositorio": _v_repositorio,
    "cursor": _por_molde(_CURSOR, "cursor do journald"),
    "conteiner": _por_molde(_CONTEINER, "id de contêiner"),
    "inteiro": _v_inteiro,
    "enum": _v_enum,
    "conjunto_nft": _v_conjunto,
    "nome": _por_molde(_SIMPLES, "nome simples"),
})


def _conferir_comando(c: Comando) -> None:
    """Recusa, já na importação, uma entrada de tabela mal formada."""
    def exigir(condicao, mensagem):
        if not condicao:
            raise ValueError(f"comando {c.nome!r}: {mensagem}")

    exigir(isinstance(c.nome, str) and _NOME.fullmatch(c.nome), "nome fora do padrão")
    exigir(c.binarios and all(isinstance(b, str) and re.fullmatch(r"(/[A-Za-z0-9._+-]+)+", b) for b in c.binarios),
           "binário deve vir por caminho absoluto")
    exigir(all(isinstance(e, str) and not _PROIBIDOS.search(e) for e in c.argv), "argv deve ser texto limpo")
    exigir(c.classe in CLASSES and c.entrada in ENTRADAS, "classe ou entrada fora da lista")
    exigir(c.tempo_s > 0 and c.max_bytes > 0 and c.codigos_ok, "limites inválidos")
    exigir(all(isinstance(p, Parametro) and p.tipo in VALIDADORES for p in c.parametros.values()),
           "parâmetro com validador fora da lista")
    exigir(not {"nome", "entrada", "self"} & set(c.parametros), "nome de parâmetro reservado")
    usados = [m for e in c.argv for m in _MARCADOR.findall(e)]
    exigir(all(len(_MARCADOR.findall(e)) <= 1 for e in c.argv) and len(usados) == len(set(usados)),
           "cada parâmetro ocupa um único elemento do argv")
    esperados = set(c.parametros) - ({"usuario"} if c.como_usuario and "usuario" not in usados else set())
    exigir(set(usados) == esperados, "marcadores e parâmetros não batem")
    exigir(not c.como_usuario or getattr(c.parametros.get("usuario"), "tipo", "") == "usuario",
           "comando como outro usuário exige o parâmetro 'usuario'")
    exigir(all(_NOME.fullmatch(k.lower()) and isinstance(v, str) for k, v in c.ambiente), "ambiente inválido")


def validar_parametros(comando: Comando, args: Mapping) -> dict:
    """Confere os argumentos contra a declaração do comando e devolve os valores já como texto."""
    faltam, sobram = set(comando.parametros) - set(args), set(args) - set(comando.parametros)
    if faltam or sobram:
        raise ParametroInvalido(f"{comando.nome}: parâmetros faltando {sorted(faltam)} ou sobrando {sorted(sobram)}")
    valores = {}
    for nome, parametro in comando.parametros.items():
        try:
            texto = VALIDADORES[parametro.tipo](parametro, args[nome])
        except ValueError as e:
            raise ParametroInvalido(f"{comando.nome}: parâmetro '{nome}' recusado ({e})") from None
        if not texto or texto.startswith("-") or _PROIBIDOS.search(texto):
            raise ParametroInvalido(f"{comando.nome}: parâmetro '{nome}' vazio, começando com '-' ou com controle")
        valores[nome] = texto
    if comando.como_usuario and valores["usuario"] == "root":
        raise ParametroInvalido(f"{comando.nome}: este comando nunca roda como root")
    return valores


def montar_argv(comando: Comando, args: Mapping) -> tuple:
    """Argumentos finais (sem o binário). Revalida tudo: é a última barreira antes do processo."""
    valores = validar_parametros(comando, args)
    return tuple(_MARCADOR.sub(lambda m: valores[m.group(1)], elemento) for elemento in comando.argv)


def _identidade_de(comando: Comando, args: Mapping) -> Optional[str]:
    return validar_parametros(comando, args)["usuario"] if comando.como_usuario else None


def preparar_entrada(comando: Comando, entrada) -> Optional[bytes]:
    """Converte a entrada padrão em bytes, conferindo se o comando a aceita."""
    if not comando.entrada:
        if entrada is not None:
            raise ParametroInvalido(f"{comando.nome}: não aceita entrada padrão")
        return None
    if not isinstance(entrada, str) or not entrada or len(entrada) > MAX_ENTRADA or "\x00" in entrada:
        raise ParametroInvalido(f"{comando.nome}: exige entrada em texto, não vazia, de até {MAX_ENTRADA} caracteres")
    return entrada.encode("utf-8")


def inicio_do_stat(conteudo: str) -> int:
    """Hora de início de um processo: campo 22 de /proc/<pid>/stat, em tiques desde o boot.

    O nome do processo (campo 2) pode ter espaços e parênteses, por isso a conta parte do último ')'.
    """
    try:
        return int(conteudo.rsplit(")", 1)[1].split()[19])
    except (IndexError, ValueError):
        raise ValueError("conteúdo de /proc/<pid>/stat ilegível") from None


# ---------------------------------------------------------------------------
# Tabelas fechadas
# ---------------------------------------------------------------------------

def _bin(nome: str, *pastas: str) -> tuple:
    return tuple(f"{pasta}/{nome}" for pasta in pastas)


_USR = ("/usr/bin", "/bin")
_ADM = ("/usr/sbin", "/sbin", "/usr/bin", "/bin")
_LOCAL = ("/usr/local/bin", "/usr/bin")

_PORTA = Parametro("porta")
_IP = Parametro("ip")
_UNIDADE_P = Parametro("unidade")
_USUARIO_P = Parametro("usuario")
_CURSOR_P = Parametro("cursor")
_SESSAO = Parametro("inteiro", minimo=1, maximo=2**31 - 1)
_SITE = Parametro("caminho", prefixos=("/var/www", "/home", "/srv", "/opt", "/usr/share/wordpress"))
_REGRAS = Parametro("caminho", prefixos=("/opt/guardiao", "/etc/guardiao", PASTA_DADOS))
_SUSPEITO = Parametro("caminho", prefixos=("/var/www", "/home", "/srv", "/opt", "/tmp", "/var/tmp", "/dev/shm",
                                           "/run/user", "/usr/share/wordpress", PASTA_DADOS))
_CERTIFICADO = Parametro("caminho", prefixos=("/etc/letsencrypt", "/etc/ssl", "/etc/nginx", "/etc/apache2", "/etc/pki",
                                              "/etc/haproxy", "/etc/caddy", "/var/lib/caddy",
                                              "/usr/local/share/ca-certificates", "/opt", "/srv", "/home"))
_REPOSITORIO = Parametro("repositorio", prefixos=("/mnt", "/media", "/srv", "/backup", "/backups", "/var/backups",
                                              "/var/lib", "/home", "/opt", "/data", "/root"))
_YR = ("scan", "--output-format", "ndjson", "--threads", "1", "--timeout", "300")
_WP = {"site": _SITE, "usuario": _USUARIO_P}
_AUSEARCH = _bin("ausearch", "/usr/sbin", "/sbin")


def _ler(nome: str, binarios: tuple, *argv: str, **opcoes) -> Comando:
    return Comando(nome, binarios, argv, classe="leitura", **opcoes)


def _ausearch(chave: str, incremental: bool = False) -> Comando:
    """Busca no auditd por uma das três chaves do guardião. O ponto de retomada fica em arquivo fixo."""
    argv = ("--input-logs", "-k", f"guardiao_{chave}", "--format", "raw")
    if incremental:
        argv += ("--checkpoint", f"{PASTA_DADOS}/ausearch-{chave}.ponto")
    return _ler(f"ausearch_{chave}" + ("_incremental" if incremental else ""), _AUSEARCH, *argv,
                codigos_ok=(0, 1), tempo_s=60, max_bytes=4 * MEBI)


def _indexar(leitura: bool, *itens) -> Mapping:
    tabela = {}
    for item in itens:
        if item.nome in tabela or (item.classe == "leitura") != leitura:
            raise ValueError(f"entrada repetida ou na tabela errada: {item.nome}")
        if leitura and item.entrada:
            raise ValueError(f"leitura não leva entrada padrão: {item.nome}")
        tabela[item.nome] = item
    return MappingProxyType(tabela)


LEITURAS: Mapping[str, Comando] = _indexar(
    True,
    # -----------------------------------------------------------------------
    # REDE
    # Sockets, endereços e rotas. ss_escutando traz Netid, State, Recv-Q,
    # Send-Q, Local, Peer, processo e os extras de -e (uid, ino, sk, cgroup).
    # ss_conexoes filtra por estado e só TCP, então NÃO traz Netid nem State:
    # Recv-Q, Send-Q, Local, Peer, processo. Formatos conferidos em
    # tests/amostras/reais/iproute2 (ss-escuta-estendido e ss-estabelecidas).
    # -----------------------------------------------------------------------
    _ler("ss_escutando", _bin("ss", *_ADM), "-H", "-l", "-n", "-t", "-u", "-p", "-e"),
    _ler("ss_conexoes", _bin("ss", *_ADM), "-H", "-n", "-t", "-p", "state", "established", max_bytes=4 * MEBI),
    _ler("ip_enderecos", _bin("ip", *_ADM), "-j", "addr", "show"),
    _ler("ip_rotas", _bin("ip", *_ADM), "-j", "-{familia}", "route", "show",
         parametros={"familia": Parametro("enum", opcoes=("4", "6"))}),

    # -----------------------------------------------------------------------
    # CONTAS
    # Sessões abertas. Contas e grupos vêm de arquivo (/etc/passwd), pelo Leitor.
    # Sessão com id não numérico (tela gráfica) fica de fora.
    # -----------------------------------------------------------------------
    _ler("loginctl_sessoes", _bin("loginctl", *_USR), "list-sessions", "--no-legend", "--no-pager"),
    _ler("loginctl_sessao", _bin("loginctl", *_USR), "show-session", "--no-pager",
         *(f"--property={p}" for p in PROPRIEDADES_SESSAO), "{sessao}", parametros={"sessao": _SESSAO}),
    _ler("who", _bin("who", *_USR)),

    # -----------------------------------------------------------------------
    # SSH
    # Configuração efetiva e algoritmos. O ssh-audit abre uma conexão ao SSH
    # local e responde pelo código: 0 limpo, 2 avisos, 3 falhas (o caso comum,
    # com o JSON completo). Código 1 é "não conectou" e não é aceito.
    # -----------------------------------------------------------------------
    _ler("sshd_efetivo", _bin("sshd", "/usr/sbin", "/sbin"), "-T"),
    _ler("ssh_audit", _bin("ssh-audit", *_LOCAL), "-j", "-p", "{porta}", "127.0.0.1",
         parametros={"porta": _PORTA}, codigos_ok=(0, 2, 3), tempo_s=60),

    # -----------------------------------------------------------------------
    # FIREWALL
    # Só leitura. `nft get element` responde 0 (presente) ou 1 (ausente); as
    # chaves entram como elementos fixos do argv, o valor como um elemento só.
    # -----------------------------------------------------------------------
    _ler("nft_tudo", _bin("nft", "/usr/sbin", "/sbin"), "-j", "list", "ruleset", max_bytes=8 * MEBI),
    _ler("nft_guardiao", _bin("nft", "/usr/sbin", "/sbin"), "-j", "list", "table", "inet", "guardiao",
         max_bytes=8 * MEBI),
    _ler("nft_elemento_ip", _bin("nft", "/usr/sbin", "/sbin"), "get", "element", "inet", "guardiao", "{conjunto}",
         "{", "{ip}", "}", codigos_ok=(0, 1),
         parametros={"conjunto": Parametro("conjunto_nft", opcoes=CONJUNTOS_IP), "ip": _IP}),
    _ler("nft_elemento_rede", _bin("nft", "/usr/sbin", "/sbin"), "get", "element", "inet", "guardiao", "{conjunto}",
         "{", "{rede}", "}", codigos_ok=(0, 1),
         parametros={"conjunto": Parametro("conjunto_nft", opcoes=CONJUNTOS_REDE), "rede": Parametro("rede")}),
    _ler("nft_elemento_porta", _bin("nft", "/usr/sbin", "/sbin"), "get", "element", "inet", "guardiao", "{conjunto}",
         "{", "{porta}", "}", codigos_ok=(0, 1),
         parametros={"conjunto": Parametro("conjunto_nft", opcoes=CONJUNTOS_PORTA), "porta": _PORTA}),
    _ler("nft_elemento_protocolo", _bin("nft", "/usr/sbin", "/sbin"), "get", "element", "inet", "guardiao",
         "isolamento", "{", "{protocolo}", "}", codigos_ok=(0, 1),
         parametros={"protocolo": Parametro("enum", opcoes=("ipv4", "ipv6"))}),
    _ler("ufw_estado", _bin("ufw", "/usr/sbin", "/sbin"), "status", "verbose"),
    _ler("iptables_regras", _bin("iptables", "/usr/sbin", "/sbin"), "-S"),

    # -----------------------------------------------------------------------
    # SYSTEMD
    # Unidades, temporizadores, relógio e nota de exposição. is-active e
    # is-enabled respondem pelo código: os de "inativo" e "desabilitado" são aceitos.
    # systemd_seguranca (JSON) traz só os itens; a nota geral só sai no texto
    # ("→ Overall exposure level for ssh.service: 9.4 UNSAFE"): systemd_seguranca_texto.
    # -----------------------------------------------------------------------
    _ler("systemctl_unidades", _bin("systemctl", *_USR), "list-units", "--all", "--plain", "--no-legend",
         "--no-pager", "--type=service,socket,timer,path", max_bytes=2 * MEBI),
    _ler("systemctl_arquivos", _bin("systemctl", *_USR), "list-unit-files", "--no-legend", "--no-pager",
         "--type=service,socket,timer,path", max_bytes=2 * MEBI),
    _ler("systemctl_temporizadores", _bin("systemctl", *_USR), "list-timers", "--all", "--no-legend", "--no-pager"),
    _ler("systemctl_mostrar", _bin("systemctl", *_USR), "show", "--no-pager",
         "--property=" + ",".join(PROPRIEDADES_UNIDADE), "{unidade}", parametros={"unidade": _UNIDADE_P}),
    _ler("systemctl_ativo", _bin("systemctl", *_USR), "is-active", "{unidade}",
         parametros={"unidade": _UNIDADE_P}, codigos_ok=(0, 3, 4)),
    _ler("systemctl_habilitado", _bin("systemctl", *_USR), "is-enabled", "{unidade}",
         parametros={"unidade": _UNIDADE_P}, codigos_ok=(0, 1, 4)),
    _ler("timedatectl", _bin("timedatectl", *_USR), "show"),
    _ler("systemd_seguranca", _bin("systemd-analyze", *_USR), "security", "--json=short", "--no-pager", "{unidade}",
         parametros={"unidade": _UNIDADE_P}, tempo_s=30),
    _ler("systemd_seguranca_texto", _bin("systemd-analyze", *_USR), "security", "--no-pager", "{unidade}",
         parametros={"unidade": _UNIDADE_P}, tempo_s=30),

    # -----------------------------------------------------------------------
    # JOURNALD
    # Sempre JSON e sempre a partir de um cursor. O filtro é por campo que o
    # próprio journald preenche; a conferência de _UID e _EXE é do coletor.
    # journal_cursor devolve a última entrada (só para tirar o __CURSOR dela).
    # Cursor bem formado mas que não existe mais (outro boot, diário girado)
    # NÃO dá erro: o journalctl devolve o diário inteiro. O teto de bytes corta,
    # e o coletor descarta o que for mais antigo que a última entrada já vista.
    # Teto fixo de linhas (`-n 20000`): com cursor, o journalctl devolve as
    # MAIS NOVAS até o teto, e não o começo do diário que o teto de bytes cortaria.
    # -----------------------------------------------------------------------
    _ler("journal_cursor", _bin("journalctl", *_USR), "-o", "json", "--no-pager", "-n", "1",
         "--output-fields=_BOOT_ID"),
    _ler("journal_ssh", _bin("journalctl", *_USR), "-o", "json", "--no-pager", "--after-cursor={cursor}",
         "-n", "20000", "_SYSTEMD_UNIT=ssh.service", "_SYSTEMD_UNIT=sshd.service",
         parametros={"cursor": _CURSOR_P}, tempo_s=20, max_bytes=4 * MEBI),
    _ler("journal_sudo", _bin("journalctl", *_USR), "-o", "json", "--no-pager", "--after-cursor={cursor}",
         "-n", "20000", "_COMM=sudo", parametros={"cursor": _CURSOR_P}, tempo_s=20, max_bytes=4 * MEBI),

    # -----------------------------------------------------------------------
    # PACOTES
    # A simulação do apt-get roda sem travar o banco (Debug::NoLocking).
    # `dpkg --verify` devolve 1 quando acha diferença e roda com prioridade baixa.
    # -----------------------------------------------------------------------
    _ler("apt_atualizaveis", _bin("apt-get", *_USR), "-s", "-o", "Debug::NoLocking=true", "upgrade",
         tempo_s=120, max_bytes=2 * MEBI),
    _ler("dpkg_pacotes", _bin("dpkg-query", *_USR), "-W",
         "-f=${Package}\\t${Version}\\t${Architecture}\\t${db:Status-Abbrev}\\n", tempo_s=30, max_bytes=4 * MEBI),
    _ler("dpkg_verificar", _bin("dpkg", *_USR), "--verify", prioridade_baixa=True, codigos_ok=(0, 1),
         tempo_s=900, max_bytes=2 * MEBI),
    _ler("dpkg_dono", _bin("dpkg", *_USR), "-S", "{arquivo}", parametros={"arquivo": Parametro("caminho", prefixos=("/",))},
         codigos_ok=(0, 1), tempo_s=10),
    _ler("needrestart", _bin("needrestart", "/usr/sbin", "/usr/bin"), "-b", tempo_s=60),

    # -----------------------------------------------------------------------
    # DOCKER
    # Um contêiner por chamada do inspect (cada parâmetro é um elemento só).
    # -----------------------------------------------------------------------
    _ler("docker_ids", _bin("docker", "/usr/bin", "/usr/local/bin"), "ps", "-q", tempo_s=15),
    _ler("docker_inspecionar", _bin("docker", "/usr/bin", "/usr/local/bin"), "inspect", "{id}",
         parametros={"id": Parametro("conteiner")}, tempo_s=15, max_bytes=2 * MEBI),

    # -----------------------------------------------------------------------
    # BANCOS
    # Consultas fixas do Anexo G, com as duas colunas que a captura real mostrou
    # faltar: `netmask` no PostgreSQL (o endereço vem sem máscara) e, no MySQL,
    # um booleano de senha vazia (nunca o hash). O psql roda como a conta do
    # banco (em geral `postgres`), passada em `usuario`; como root dá código 2.
    # O mysql roda como root pelo socket local. NOAUTH do redis sai com código 0.
    # -----------------------------------------------------------------------
    _ler("redis_ping", _bin("redis-cli", *_USR, "/usr/local/bin"), "-h", "127.0.0.1", "-p", "{porta}", "PING",
         parametros={"porta": _PORTA}, tempo_s=5),
    _ler("psql_hba", _bin("psql", *_USR), "-XAt", "-c",
         "select type,database,user_name,address,netmask,auth_method,error from pg_hba_file_rules",
         parametros={"usuario": _USUARIO_P}, como_usuario=True),
    _ler("mysql_usuarios", _bin("mysql", *_USR) + _bin("mariadb", *_USR), "-B", "-N", "-e",
         "select user,host,plugin,authentication_string='' from mysql.user"),

    # -----------------------------------------------------------------------
    # AUDITD
    # Só as três chaves do guardião, no formato bruto (um registro por linha:
    # type=SYSCALL ... pid= ... exe= ... key=). O CSV do Anexo G não traz a
    # chave, o PID nem os argumentos. Código 1 é "nada encontrado". As versões
    # incrementais gravam o ponto de retomada em /var/lib/guardiao; o
    # --checkpoint NÃO foi confirmado na captura (devolveu vazio na 1ª chamada).
    # -----------------------------------------------------------------------
    _ausearch("isca"),
    _ausearch("sensivel"),
    _ausearch("exec_web"),
    _ausearch("isca", incremental=True),
    _ausearch("sensivel", incremental=True),
    _ausearch("exec_web", incremental=True),
    _ler("auditctl_regras", _bin("auditctl", "/usr/sbin", "/sbin"), "-l"),
    _ler("auditctl_estado", _bin("auditctl", "/usr/sbin", "/sbin"), "-s"),

    # -----------------------------------------------------------------------
    # LYNIS
    # Auditoria noturna, com prioridade baixa e caminhos de relatório fixos.
    # O relatório é lido depois pelo Leitor.
    # -----------------------------------------------------------------------
    _ler("lynis_auditoria", _bin("lynis", "/usr/sbin", "/usr/bin", "/usr/local/bin"), "audit", "system", "--cronjob",
         "--report-file", f"{PASTA_DADOS}/lynis-report.dat", "--log-file", f"{PASTA_DADOS}/lynis.log",
         prioridade_baixa=True, codigos_ok=(0, 78), tempo_s=1800),

    # -----------------------------------------------------------------------
    # CROWDSEC
    # `-l 0` porque o padrão corta em 100 decisões.
    # -----------------------------------------------------------------------
    _ler("cscli_decisoes", _bin("cscli", *_LOCAL), "decisions", "list", "-o", "json", "-l", "0",
         tempo_s=30, max_bytes=8 * MEBI),
    _ler("cscli_alertas", _bin("cscli", *_LOCAL), "alerts", "list", "-o", "json", "--since", "1h",
         tempo_s=30, max_bytes=4 * MEBI),
    _ler("cscli_bloqueadores", _bin("cscli", *_LOCAL), "bouncers", "list", "-o", "json", tempo_s=30),
    _ler("cscli_permitidos", _bin("cscli", *_LOCAL), "allowlists", "list", "-o", "json", codigos_ok=(0, 1), tempo_s=30),

    # -----------------------------------------------------------------------
    # FAIL2BAN
    # -----------------------------------------------------------------------
    _ler("fail2ban_estado", _bin("fail2ban-client", *_USR, "/usr/local/bin"), "status"),
    _ler("fail2ban_jaula", _bin("fail2ban-client", *_USR, "/usr/local/bin"), "status", "{jaula}",
         parametros={"jaula": Parametro("nome")}),

    # -----------------------------------------------------------------------
    # WORDPRESS
    # Sempre como o usuário do site (parâmetro `usuario`), nunca como root.
    # Código 1 é "há arquivo que não confere".
    # -----------------------------------------------------------------------
    _ler("wp_nucleo", _bin("wp", *_LOCAL), "--path={site}", "core", "verify-checksums", "--include-root",
         "--format=json", parametros=_WP, como_usuario=True, codigos_ok=(0, 1), tempo_s=120, max_bytes=2 * MEBI),
    _ler("wp_plugins_somas", _bin("wp", *_LOCAL), "--path={site}", "--skip-plugins", "--skip-themes", "plugin",
         "verify-checksums", "--all", "--format=json", parametros=_WP, como_usuario=True, codigos_ok=(0, 1),
         tempo_s=300, max_bytes=2 * MEBI),
    _ler("wp_plugins_lista", _bin("wp", *_LOCAL), "--path={site}", "--skip-plugins", "--skip-themes", "plugin",
         "list", "--fields=name,version,update_version,status", "--format=json", parametros=_WP, como_usuario=True,
         tempo_s=120, max_bytes=2 * MEBI),

    # -----------------------------------------------------------------------
    # YARA
    # Sem --cpu-limit, que o yr não tem (código 2): a contenção é o nice e uma
    # thread só. yr_lista lê um arquivo de texto com um caminho por linha, que
    # o adaptador grava antes em /var/lib/guardiao. Arquivo que não casa também
    # gera linha ("rules":[]); arquivo inexistente dá erro em stderr e código 0.
    # -----------------------------------------------------------------------
    _ler("yr_arquivo", _bin("yr", *_LOCAL), *_YR, "{regras}", "{arquivo}",
         parametros={"regras": _REGRAS, "arquivo": _SUSPEITO}, prioridade_baixa=True, tempo_s=330),
    _ler("yr_lista", _bin("yr", *_LOCAL), *_YR, "--scan-list", "{regras}", "{lista}",
         parametros={"regras": _REGRAS, "lista": Parametro("caminho", prefixos=(PASTA_DADOS,))},
         prioridade_baixa=True, tempo_s=900, max_bytes=4 * MEBI),

    # -----------------------------------------------------------------------
    # BACKUP
    # O restic lê endereço e senha de dois arquivos fixos em /etc/guardiao/segredos
    # e não trava nem altera o repositório. O borg recebe a senha por comando fixo.
    # -----------------------------------------------------------------------
    _ler("restic_instantaneos", _bin("restic", *_USR, "/usr/local/bin"),
         "--repository-file=/etc/guardiao/segredos/restic-repositorio",
         "--password-file=/etc/guardiao/segredos/restic-senha", "--no-lock", "--no-cache",
         "snapshots", "--json", "--latest", "1", tempo_s=120),
    _ler("borg_arquivos", _bin("borg", *_USR, "/usr/local/bin"), "list", "--json", "--last", "1", "{repositorio}",
         parametros={"repositorio": _REPOSITORIO}, tempo_s=120,
         ambiente=(("BORG_PASSCOMMAND", "/usr/bin/cat /etc/guardiao/segredos/borg-senha"),
                   ("BORG_BASE_DIR", f"{PASTA_DADOS}/borg"))),

    # -----------------------------------------------------------------------
    # OUTROS
    # Certificados, SUID/SGID, agendamentos e AppArmor. O find devolve um
    # registro por arquivo, terminado em NUL: modo, uid, gid, tamanho e caminho.
    # -----------------------------------------------------------------------
    _ler("openssl_certificado", _bin("openssl", *_USR), "x509", "-noout", "-enddate", "-subject", "-issuer",
         "-in", "{arquivo}", parametros={"arquivo": _CERTIFICADO}),
    _ler("find_suid", _bin("find", *_USR), "{raiz}", "-xdev", "-type", "f", "(", "-perm", "-4000", "-o", "-perm",
         "-2000", ")", "-printf", "%m\\t%U\\t%G\\t%s\\t%p\\0",
         parametros={"raiz": Parametro("caminho", prefixos=("/",))}, prioridade_baixa=True, codigos_ok=(0, 1),
         tempo_s=900, max_bytes=4 * MEBI),
    _ler("atq", _bin("atq", *_USR)),
    _ler("crontab_usuario", _bin("crontab", *_USR), "-l", "-u", "{usuario}",
         parametros={"usuario": _USUARIO_P}, codigos_ok=(0, 1)),
    _ler("aa_status", _bin("aa-status", "/usr/sbin", "/sbin", "/usr/bin"), "--json", codigos_ok=(0, 1, 2)),
)


EFEITOS: Mapping[str, object] = _indexar(
    False,
    # -----------------------------------------------------------------------
    # FIREWALL
    # O script chega pela entrada padrão e só passa com validador registrado
    # em `Efeitos` (gramática fechada, escrita por quem cuida das ações).
    # -----------------------------------------------------------------------
    Comando("nft_aplicar", _bin("nft", "/usr/sbin", "/sbin"), ("-f", "-"), entrada="validada", classe="aplicar",
            tempo_s=15),
    Comando("nft_desfazer", _bin("nft", "/usr/sbin", "/sbin"), ("-f", "-"), entrada="validada", classe="desfazer",
            tempo_s=15),

    # -----------------------------------------------------------------------
    # CROWDSEC
    # Só desfaz: tira o banimento de um administrador.
    # -----------------------------------------------------------------------
    Comando("cscli_remover_decisao", _bin("cscli", *_LOCAL), ("decisions", "delete", "--ip={ip}"),
            parametros={"ip": _IP}, classe="desfazer", tempo_s=30),

    # -----------------------------------------------------------------------
    # CONTAS
    # -----------------------------------------------------------------------
    Comando("loginctl_encerrar_sessao", _bin("loginctl", *_USR), ("terminate-session", "{sessao}"),
            parametros={"sessao": _SESSAO}, classe="aplicar"),

    # -----------------------------------------------------------------------
    # PROCESSOS
    # Sinais: saem por `Efeitos.sinalizar`, com conferência de identidade.
    # -----------------------------------------------------------------------
    Primitivo("sinal_parar", "aplicar", signal.SIGSTOP),
    Primitivo("sinal_encerrar", "aplicar", signal.SIGTERM),
    Primitivo("sinal_matar", "aplicar", signal.SIGKILL),
    Primitivo("sinal_continuar", "desfazer", signal.SIGCONT),

    # -----------------------------------------------------------------------
    # ARQUIVOS
    # Quarentena: saem por `Efeitos.mover` e `Efeitos.modo_arquivo`.
    # -----------------------------------------------------------------------
    Primitivo("arquivo_quarentena", "aplicar"),
    Primitivo("arquivo_restaurar", "desfazer"),
)


def permitidos_por_modo(modo: str) -> frozenset:
    """Efeitos que cada modo libera: proteger, todos; contenção, só desfazer; observar e parado, nenhum."""
    if modo == "proteger":
        return frozenset(EFEITOS)
    if modo == "contencao":
        return frozenset(nome for nome, efeito in EFEITOS.items() if efeito.classe == "desfazer")
    if modo in ("observar", "parado"):
        return frozenset()
    raise ValueError("modo desconhecido")


# ---------------------------------------------------------------------------
# Caminhos dentro de uma raiz
# ---------------------------------------------------------------------------

_O_PASTA = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_O_LER = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_TIPOS = ((stat.S_ISREG, "arquivo"), (stat.S_ISDIR, "pasta"), (stat.S_ISLNK, "link"), (stat.S_ISFIFO, "fifo"),
          (stat.S_ISSOCK, "soquete"), (stat.S_ISBLK, "bloco"), (stat.S_ISCHR, "caractere"))


def _partes(caminho: str) -> list:
    return [parte for parte in caminho.split("/") if parte not in ("", ".")]


@contextmanager
def _resolver(raiz: str, caminho: str, seguir_link: bool) -> Iterator[tuple]:
    """Anda da raiz até o pai do alvo, componente por componente, e entrega (fd do pai, nome).

    Nunca sai da raiz: sem `seguir_link`, link em pasta do caminho é recusado; com ele, o
    link é resolvido aqui mesmo (alvo absoluto recomeça da raiz, '..' não passa dela). O
    último componente não é aberto nem seguido sem `seguir_link`: quem chama usa O_NOFOLLOW
    ou lstat, e é assim que `estado` e `link` conseguem olhar o próprio link.
    """
    if not isinstance(caminho, str) or not caminho.startswith("/") or "\x00" in caminho:
        raise CaminhoRecusado(errno.EINVAL, "caminho deve ser absoluto")
    fila = _partes(caminho)
    if ".." in fila:
        raise CaminhoRecusado(errno.EINVAL, "caminho com '..' não é aceito")
    pilha = [os.open(raiz, os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)]
    try:
        nome, saltos = ".", 0
        while fila:
            parte = fila.pop(0)
            if parte == "..":  # só chega aqui vindo de dentro de um link
                if len(pilha) > 1:
                    os.close(pilha.pop())
                continue
            try:
                e_link = stat.S_ISLNK(os.stat(parte, dir_fd=pilha[-1], follow_symlinks=False).st_mode)
            except FileNotFoundError:
                if fila:
                    raise
                e_link = False  # o último componente pode não existir ainda (destino de `mover`)
            if e_link and (seguir_link or fila):
                saltos += 1
                if not seguir_link or saltos > _MAX_LINKS:
                    raise CaminhoRecusado(errno.ELOOP, "há link no caminho e ele não é seguido")
                alvo = os.readlink(parte, dir_fd=pilha[-1])
                if alvo.startswith("/"):
                    while len(pilha) > 1:
                        os.close(pilha.pop())
                fila = _partes(alvo) + fila
                continue
            if not fila:
                nome = parte
                break
            pilha.append(os.open(parte, _O_PASTA, dir_fd=pilha[-1]))
        yield pilha[-1], nome
    finally:
        for fd in pilha:
            os.close(fd)


def _fsync_pasta(fd_pasta: int) -> None:
    fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=fd_pasta)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _exigir_regular(st: os.stat_result) -> None:
    if not stat.S_ISREG(st.st_mode):
        raise CaminhoRecusado(errno.EINVAL, "não é arquivo regular")
    if st.st_nlink != 1:
        raise CaminhoRecusado(errno.EMLINK, "arquivo com mais de um nome (hard link) não é tocado")


def _copiar(origem_fd: int, st: os.stat_result, pai: int, nome: str, max_bytes: int) -> None:
    """Cópia entre partições: mesmo conteúdo, dono, modo e datas, com fsync antes de valer."""
    leitura = os.open(f"/proc/self/fd/{origem_fd}", os.O_RDONLY | os.O_CLOEXEC)
    try:
        destino = os.open(nome, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=pai)
        try:
            total = 0
            while True:
                bloco = os.read(leitura, 1024 * 1024)
                if not bloco:
                    break
                total += len(bloco)
                if total > max_bytes:
                    raise CaminhoRecusado(errno.EFBIG, "arquivo maior que o limite")
                while bloco:
                    bloco = bloco[os.write(destino, bloco):]
            os.fchown(destino, st.st_uid, st.st_gid)
            os.fchmod(destino, stat.S_IMODE(st.st_mode))
            os.utime(destino, ns=(st.st_atime_ns, st.st_mtime_ns))
            os.fsync(destino)
        except BaseException:
            os.unlink(nome, dir_fd=pai)
            raise
        finally:
            os.close(destino)
    finally:
        os.close(leitura)


# ---------------------------------------------------------------------------
# Executor de verdade
# ---------------------------------------------------------------------------

def _executavel(caminho: str) -> bool:
    return os.path.isfile(caminho) and os.access(caminho, os.X_OK)


def _identidade(usuario: str) -> tuple:
    """Conta -> (uid, gid, grupos, pasta pessoal). Conta inexistente ou de uid 0 é recusada."""
    try:
        conta = pwd.getpwnam(usuario)
    except KeyError:
        raise ParametroInvalido("a conta pedida em 'usuario' não existe") from None
    if conta.pw_uid == 0:
        raise ParametroInvalido("a conta pedida em 'usuario' tem uid 0")
    return conta.pw_uid, conta.pw_gid, os.getgrouplist(usuario, conta.pw_gid), conta.pw_dir


class Sistema:
    """Executor real. Só `Leitor` e `Efeitos` devem segurar uma instância."""

    def __init__(self, relogio: Callable[[], float] = time.monotonic, raiz: str = "/"):
        self._relogio = relogio
        self.raiz = str(raiz)  # só vale para mover e modo_arquivo; comandos e sinais são sempre da máquina

    # -- comandos ------------------------------------------------------------
    def executar(self, comando: Comando, args: Mapping, entrada: Optional[bytes] = None) -> Saida:
        """Roda um comando da tabela, sem shell, e devolve a `Saida` (nunca exceção de execução)."""
        if not isinstance(comando, Comando):
            raise ComandoNegado("só comandos declarados podem ser executados")
        inicio = self._relogio()
        argumentos = montar_argv(comando, args)
        if bool(comando.entrada) != (entrada is not None):
            raise ParametroInvalido(f"{comando.nome}: entrada padrão não confere com a declaração")
        binario = next((b for b in comando.binarios if _executavel(b)), None)
        if binario is None:
            return Saida(-1, "", f"ferramenta ausente: {comando.nome}", ausente=True)
        argv = [binario, *argumentos]
        if comando.prioridade_baixa:
            argv = [p for prefixo in PREFIXO_BAIXA if _executavel(prefixo[0]) for p in prefixo] + argv
        ambiente, identidade = {**AMBIENTE, **dict(comando.ambiente)}, {}
        usuario = _identidade_de(comando, args)
        if usuario:
            uid, gid, grupos, pasta = _identidade(usuario)
            identidade = {"user": uid, "group": gid, "extra_groups": grupos}
            ambiente.update(HOME=pasta, USER=usuario, LOGNAME=usuario)
        try:
            processo = subprocess.Popen(
                argv, stdin=subprocess.DEVNULL if entrada is None else subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ambiente, cwd="/", close_fds=True,
                start_new_session=True, **identidade)
        except FileNotFoundError:
            return Saida(-1, "", f"ferramenta ausente: {comando.nome}", ausente=True)
        except (OSError, subprocess.SubprocessError) as e:
            return Saida(-1, "", f"não foi possível executar {comando.nome}: {type(e).__name__}")
        try:
            saida, erro, truncada, esgotou = self._acompanhar(processo, comando, entrada, inicio)
        finally:
            for canal in (processo.stdin, processo.stdout, processo.stderr):
                if canal:
                    canal.close()
        codigo = processo.returncode if not (truncada or esgotou) else -1
        return Saida(codigo, saida.decode("utf-8", "replace"), erro.decode("utf-8", "replace"),
                     truncada=truncada, esgotou=esgotou, duracao_ms=int((self._relogio() - inicio) * 1000),
                     ok=not (truncada or esgotou) and codigo in comando.codigos_ok)

    def _acompanhar(self, processo, comando: Comando, entrada: Optional[bytes], inicio: float) -> tuple:
        """Lê as saídas com teto de bytes e prazo; mata o grupo do processo se passar de um dos dois."""
        saida, erro = bytearray(), bytearray()
        truncada = esgotou = False
        prazo = inicio + comando.tempo_s
        enviado = 0
        matar = True  # até o líder ser recolhido, o pid do grupo é nosso e matar o grupo é seguro
        try:
            with selectors.DefaultSelector() as seletor:
                seletor.register(processo.stdout, selectors.EVENT_READ, saida)
                seletor.register(processo.stderr, selectors.EVENT_READ, erro)
                if entrada is not None:
                    seletor.register(processo.stdin, selectors.EVENT_WRITE)
                while seletor.get_map() and not truncada:
                    falta = prazo - self._relogio()
                    if falta <= 0:
                        esgotou = True
                        break
                    for chave, _ in seletor.select(falta):
                        if chave.fileobj is processo.stdin:
                            try:
                                enviado += os.write(chave.fd, entrada[enviado:enviado + 4096])
                            except BrokenPipeError:
                                enviado = len(entrada)
                            if enviado >= len(entrada):
                                seletor.unregister(processo.stdin)
                                processo.stdin.close()
                            continue
                        bloco = os.read(chave.fd, 65536)
                        if not bloco:
                            seletor.unregister(chave.fileobj)
                        elif chave.data is erro:
                            erro += bloco[:_MAX_ERRO - len(erro)]
                        else:
                            saida += bloco
                            if len(saida) > comando.max_bytes:
                                del saida[comando.max_bytes:]
                                truncada = True
            if not (truncada or esgotou):
                try:
                    processo.wait(timeout=max(0.05, prazo - self._relogio()))
                    matar = False
                except subprocess.TimeoutExpired:
                    esgotou = True
        finally:
            if matar:
                try:
                    os.killpg(processo.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                processo.wait()
        return bytes(saida), bytes(erro), truncada, esgotou

    # -- sinais --------------------------------------------------------------
    def sinalizar(self, pid: int, inicio: int, sinal: int, boot_id: str) -> None:
        """Envia o sinal só se o processo ainda é o mesmo: segura o pidfd, confere, depois sinaliza."""
        if pid <= 1 or pid == os.getpid():
            raise EfeitoNegado("sinal", "o alvo é o init ou o próprio guardião")
        fd = os.pidfd_open(pid)  # ProcessLookupError se o processo já não existe
        try:
            with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as f:
                boot_atual = f.read().strip()
            try:
                with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
                    inicio_atual = inicio_do_stat(f.read())
            except FileNotFoundError:
                raise ProcessLookupError(errno.ESRCH, "o processo terminou antes do sinal") from None
            if boot_atual != boot_id or inicio_atual != inicio:
                raise IdentidadeDivergente(f"o processo {pid} não é mais o que foi visto; nenhum sinal enviado")
            signal.pidfd_send_signal(fd, sinal)
        finally:
            os.close(fd)

    # -- arquivos ------------------------------------------------------------
    def mover(self, origem: str, destino: str, max_bytes: int) -> None:
        """Move um arquivo regular sem seguir link em nenhum componente e sem sobrescrever o destino."""
        with _resolver(self.raiz, origem, False) as (pai_o, nome_o), \
                _resolver(self.raiz, destino, False) as (pai_d, nome_d):
            if "." in (nome_o, nome_d):
                raise CaminhoRecusado(errno.EINVAL, "origem e destino devem ser arquivos")
            fd = os.open(nome_o, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=pai_o)
            try:
                st = os.fstat(fd)
                _exigir_regular(st)
                if st.st_size > max_bytes:
                    raise CaminhoRecusado(errno.EFBIG, "arquivo maior que o limite")
                try:
                    os.link(nome_o, nome_d, src_dir_fd=pai_o, dst_dir_fd=pai_d, follow_symlinks=False)
                except OSError as e:
                    if e.errno not in (errno.EXDEV, errno.EPERM, errno.EMLINK, errno.EOPNOTSUPP):
                        raise
                    _copiar(fd, st, pai_d, nome_d, max_bytes)
                else:
                    novo = os.stat(nome_d, dir_fd=pai_d, follow_symlinks=False)
                    if (novo.st_dev, novo.st_ino) != (st.st_dev, st.st_ino):
                        os.unlink(nome_d, dir_fd=pai_d)
                        raise CaminhoRecusado(errno.ESTALE, "a origem foi trocada durante a operação")
                atual = os.stat(nome_o, dir_fd=pai_o, follow_symlinks=False)
                if (atual.st_dev, atual.st_ino) != (st.st_dev, st.st_ino):
                    os.unlink(nome_d, dir_fd=pai_d)
                    raise CaminhoRecusado(errno.ESTALE, "a origem foi trocada durante a operação")
                os.unlink(nome_o, dir_fd=pai_o)
                _fsync_pasta(pai_d)
                _fsync_pasta(pai_o)
            finally:
                os.close(fd)

    def modo_arquivo(self, caminho: str, modo: int) -> None:
        """Troca as permissões de um arquivo regular, pelo descritor, sem seguir link."""
        with _resolver(self.raiz, caminho, False) as (pai, nome):
            fd = os.open(nome, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=pai)
            try:
                _exigir_regular(os.fstat(fd))
                os.chmod(f"/proc/self/fd/{fd}", modo)
            finally:
                os.close(fd)


# ---------------------------------------------------------------------------
# Leitor
# ---------------------------------------------------------------------------

class Leitor:
    """Face somente leitura: comandos de `LEITURAS` e arquivos dentro de `raiz`.

    Os métodos de arquivo levantam `OSError` (ou `CaminhoRecusado`, que é um `OSError`).
    Sem `seguir_link=True`, um link em qualquer componente do caminho é recusado.
    """

    def __init__(self, sistema, raiz: str = "/"):
        self._sistema = sistema
        self._raiz = str(raiz)

    def rodar(self, nome: str, **args) -> Saida:
        comando = LEITURAS.get(nome) if isinstance(nome, str) else None
        if comando is None:
            raise ComandoNegado(f"leitura fora da tabela: {_rotulo(nome)}")
        return self._sistema.executar(comando, validar_parametros(comando, args))

    @contextmanager
    def _abrir(self, caminho: str, seguir_link: bool, modo: int = _O_LER) -> Iterator[int]:
        with _resolver(self._raiz, caminho, seguir_link) as (pai, nome):
            fd = os.open(nome, modo, dir_fd=pai)
            try:
                yield fd
            finally:
                os.close(fd)

    def ler(self, caminho: str, max_bytes: int, seguir_link: bool = False, inicio: int = 0) -> bytes:
        """Até `max_bytes` de um arquivo regular, a partir do byte `inicio` (0 = começo).

        `inicio` serve à leitura incremental de log: quem chama guarda inode e deslocamento.
        Além do fim do arquivo devolve vazio.
        """
        with self._abrir(caminho, seguir_link) as fd:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise CaminhoRecusado(errno.EINVAL, "não é arquivo regular")
            if int(inicio) > 0:
                os.lseek(fd, int(inicio), os.SEEK_SET)
            partes, falta = [], max(0, int(max_bytes))
            while falta > 0:
                bloco = os.read(fd, min(falta, 1024 * 1024))
                if not bloco:
                    break
                partes.append(bloco)
                falta -= len(bloco)
            return b"".join(partes)

    def _inicio_de(self, pid: int) -> int:
        with self._abrir(f"/proc/{pid}/stat", False) as fd:
            conteudo = os.read(fd, 4096).decode("utf-8", "replace")
        try:
            return inicio_do_stat(conteudo)
        except ValueError:
            raise IdentidadeDivergente(f"o processo {pid} não tem início legível") from None

    def ler_exe(self, pid: int, inicio: int, max_bytes: int) -> bytes:
        """Até `max_bytes` do executável de um processo, pelo link do kernel `/proc/<pid>/exe`.

        Funciona com binário apagado e com memfd (o kernel abre o arquivo mesmo sem nome).
        A hora de início (campo 22 de `/proc/<pid>/stat`) é conferida antes e depois da leitura:
        se não bater com `inicio`, `IdentidadeDivergente`. Só arquivo regular (conferido com fstat).
        """
        if isinstance(pid, bool) or not isinstance(pid, int) or pid < 1:
            raise CaminhoRecusado(errno.EINVAL, "pid inválido")
        if self._inicio_de(pid) != inicio:
            raise IdentidadeDivergente(f"o processo {pid} não é mais o que foi visto")
        with _resolver(self._raiz, f"/proc/{pid}", False) as (pai, nome):
            pasta = os.open(nome, _O_PASTA, dir_fd=pai)
        try:
            fd = os.open("exe", os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=pasta)  # o kernel segue o link
        finally:
            os.close(pasta)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise CaminhoRecusado(errno.EINVAL, "não é arquivo regular")
            partes, falta = [], max(0, int(max_bytes))
            while falta > 0:
                bloco = os.read(fd, min(falta, 1024 * 1024))
                if not bloco:
                    break
                partes.append(bloco)
                falta -= len(bloco)
        finally:
            os.close(fd)
        if self._inicio_de(pid) != inicio:
            raise IdentidadeDivergente(f"o processo {pid} não é mais o que foi visto")
        return b"".join(partes)

    def ler_texto(self, caminho: str, max_bytes: int, seguir_link: bool = False) -> str:
        return self.ler(caminho, max_bytes, seguir_link).decode("utf-8", "replace")

    def resumo(self, caminho: str, max_bytes: int, seguir_link: bool = False) -> str:
        """SHA-256 do arquivo inteiro, lido aos pedaços. Arquivo maior que `max_bytes` é recusado."""
        with self._abrir(caminho, seguir_link) as fd:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise CaminhoRecusado(errno.EINVAL, "não é arquivo regular")
            soma, total = hashlib.sha256(), 0
            while True:
                bloco = os.read(fd, 1024 * 1024)
                if not bloco:
                    return soma.hexdigest()
                total += len(bloco)
                if total > max_bytes:
                    raise CaminhoRecusado(errno.EFBIG, "arquivo maior que o limite")
                soma.update(bloco)

    def listar(self, diretorio: str, limite: int, seguir_link: bool = False) -> list:
        """Nomes dentro de uma pasta, em ordem, no máximo `limite` (peça um a mais para saber se cortou)."""
        with self._abrir(diretorio, seguir_link, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC) as fd:
            nomes = []
            with os.scandir(fd) as itens:
                for item in itens:
                    if len(nomes) >= limite:
                        break
                    nomes.append(item.name)
            return sorted(nomes)

    def estado(self, caminho: str, seguir_link: bool = False) -> Estado:
        with _resolver(self._raiz, caminho, seguir_link) as (pai, nome):
            st = os.stat(nome, dir_fd=pai, follow_symlinks=False)
        tipo = next((rotulo for teste, rotulo in _TIPOS if teste(st.st_mode)), "outro")
        return Estado(tipo, stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid, st.st_size, st.st_mtime, st.st_ino, st.st_dev)

    def link(self, caminho: str) -> str:
        """Alvo de um link, como está gravado. O próprio caminho até ele não pode ter outro link."""
        with _resolver(self._raiz, caminho, False) as (pai, nome):
            return os.readlink(nome, dir_fd=pai)

    def mesmo_arquivo(self, link: str, caminho: str) -> bool:
        """O arquivo regular a que `link` leva é o mesmo (dispositivo, inode) que está em `caminho`.

        O texto de /proc/<pid>/exe é forjável (namespace de montagem com outra pasta por cima);
        o arquivo que o kernel entrega ao seguir o link, não. `caminho` não segue link.
        Levanta OSError se não der para olhar um dos dois.
        """
        if self._raiz == "/":
            with _resolver(self._raiz, link, False) as (pai, nome):
                st = os.stat(nome, dir_fd=pai)  # quem segue é o kernel: chega no arquivo de verdade
            if not stat.S_ISREG(st.st_mode):
                return False
            dispositivo, inode = st.st_dev, st.st_ino
        else:  # raiz de teste: não há /proc de verdade, o link é resolvido dentro da raiz
            alvo = self.estado(link, seguir_link=True)
            if alvo.tipo != "arquivo":
                return False
            dispositivo, inode = alvo.dispositivo, alvo.inode
        local = self.estado(caminho)
        return local.tipo == "arquivo" and (local.dispositivo, local.inode) == (dispositivo, inode)

    def existe(self, caminho: str) -> bool:
        try:
            self.estado(caminho)
        except OSError:
            return False
        return True

    def espaco(self, caminho: str, seguir_link: bool = False) -> Espaco:
        with self._abrir(caminho, seguir_link, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC) as fd:
            v = os.fstatvfs(fd)
        return Espaco(v.f_frsize * v.f_blocks, v.f_frsize * v.f_bavail, v.f_files, v.f_favail)


# ---------------------------------------------------------------------------
# Efeitos
# ---------------------------------------------------------------------------

# Pastas que nunca são pasta de upload, mesmo que o config peça (vale além da conferência do config).
PASTAS_PROIBIDAS = ("/etc", "/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32", "/boot", "/proc", "/sys",
                    "/dev", "/run", "/root", "/var/lib", "/var/log", "/var/spool", "/var/backups", "/var/cache",
                    "/opt/guardiao", PASTA_DADOS)


# Recusa de Efeitos que é sempre da origem (o arquivo do invasor): a quarentena a marca como do alvo.
FORA_DE_UPLOAD = "o arquivo tem de estar numa pasta de upload configurada"


def _limpo(caminho) -> bool:
    return (isinstance(caminho, str) and caminho.startswith("/") and caminho != "/" and len(caminho) <= 4096
            and not _PROIBIDOS.search(caminho)
            and all(parte not in ("", ".", "..") for parte in caminho.split("/")[1:]))


def _dentro(caminho, prefixos) -> bool:
    """Caminho limpo igual a um prefixo ou abaixo dele (prefixo + '/')."""
    return _limpo(caminho) and any(caminho == p or caminho.startswith(p + "/") for p in prefixos)


def _nome_de_arquivo(nome) -> bool:
    """Nome de um só componente: não vazio, nem '.' nem '..', sem '/' e sem NUL, até 255 bytes.

    Caractere de controle é aceito: o invasor sobe "a\\nb.php" e o arquivo tem de poder ir
    para a quarentena. O caminho até ele (as pastas) continua tendo de ser limpo.
    """
    if not isinstance(nome, str) or nome in ("", ".", "..") or "/" in nome or "\x00" in nome:
        return False
    try:
        return len(os.fsencode(nome)) <= 255
    except UnicodeEncodeError:  # texto que nem vira nome no disco
        return False


def _pasta_upload(pasta) -> str:
    limpa = pasta.rstrip("/") if isinstance(pasta, str) else pasta
    if not _limpo(limpa) or limpa.count("/") < 2 or _dentro(limpa, PASTAS_PROIBIDAS) \
            or any(p.startswith(limpa + "/") for p in PASTAS_PROIBIDAS):
        raise ValueError("pasta de upload inválida, rasa demais ou de sistema")
    return limpa


class Efeitos:
    """Face que altera a máquina. Só passa o que está em `EFEITOS` e em `permitidos`."""

    def __init__(self, sistema, permitidos: frozenset, validadores: Optional[Mapping[str, Callable]] = None,
                 pastas_upload=()):
        permitidos, validadores = frozenset(permitidos), dict(validadores or {})
        if isinstance(pastas_upload, str):
            raise ValueError("'pastas_upload' é lista de pastas, não texto")
        pastas = tuple(_pasta_upload(p) for p in pastas_upload)
        if not permitidos <= set(EFEITOS):
            raise ValueError("há nome em 'permitidos' que não é efeito da tabela")
        if any(not getattr(EFEITOS.get(n), "exige_validador", False) or not callable(v) for n, v in validadores.items()):
            raise ValueError("há validador que não é função ou é de efeito que não leva script")
        self._sistema = sistema
        self._permitidos = permitidos
        self._validadores = validadores
        self._pastas_upload = pastas

    @property
    def pastas_upload(self) -> tuple:
        return self._pastas_upload

    def _na_pasta_upload(self, efeito: str, caminho) -> None:
        """A pasta do arquivo (limpa) dentro de uma pasta de upload; o nome só precisa ser um nome."""
        pasta, _, nome = caminho.rpartition("/") if isinstance(caminho, str) else ("", "", "")
        if not _dentro(pasta, self._pastas_upload) or _dentro(pasta, PASTAS_PROIBIDAS) \
                or not _nome_de_arquivo(nome):
            raise EfeitoNegado(efeito, FORA_DE_UPLOAD)

    @property
    def permitidos(self) -> frozenset:
        return self._permitidos

    def _autorizar(self, nome):
        efeito = EFEITOS.get(nome) if isinstance(nome, str) else None
        if efeito is None:
            raise EfeitoNegado(nome, "não está na tabela de efeitos")
        if nome not in self._permitidos:
            raise EfeitoNegado(nome, "não é permitido no modo atual")
        return efeito

    def rodar(self, nome: str, entrada: Optional[str] = None, **args) -> Saida:
        comando = self._autorizar(nome)
        if not isinstance(comando, Comando):
            raise EfeitoNegado(nome, "não é comando: use sinalizar, mover ou modo_arquivo")
        valores = validar_parametros(comando, args)
        dados = preparar_entrada(comando, entrada)
        if comando.exige_validador:
            validador = self._validadores.get(nome)
            if validador is None:
                raise EfeitoNegado(nome, "exige validador de entrada e nenhum foi registrado")
            try:
                aprovado = validador(entrada) is True
            except Exception as e:  # noqa: BLE001 - qualquer falha do validador é recusa
                raise EfeitoNegado(nome, f"o validador recusou a entrada ({type(e).__name__})") from e
            if not aprovado:
                raise EfeitoNegado(nome, "o validador não aprovou a entrada (tem de devolver True)")
        return self._sistema.executar(comando, valores, dados)

    def sinalizar(self, pid: int, inicio: int, sinal: str, boot_id: str) -> None:
        """Sinal por nome de efeito (`sinal_parar`, ...), só para o processo de identidade conferida."""
        efeito = self._autorizar(sinal)
        if not isinstance(efeito, Primitivo) or not efeito.sinal:
            raise EfeitoNegado(sinal, "não é efeito de sinal")
        inteiros = all(isinstance(v, int) and not isinstance(v, bool) for v in (pid, inicio))
        if not inteiros or pid <= 1 or inicio < 0:
            raise EfeitoNegado(sinal, "pid ou início inválido, ou alvo protegido (pid 0 ou 1)")
        boot_id = _boot_do_kernel(boot_id)
        if not isinstance(boot_id, str) or not _BOOT.fullmatch(boot_id):
            raise EfeitoNegado(sinal, "boot_id ausente ou fora do formato")
        self._sistema.sinalizar(pid, inicio, int(efeito.sinal), boot_id)

    def _arquivo(self, efeito: str) -> None:
        if efeito not in ("arquivo_quarentena", "arquivo_restaurar"):
            raise EfeitoNegado(efeito, "não é efeito de arquivo")
        self._autorizar(efeito)

    def mover(self, origem: str, destino: str, efeito: str, max_bytes: int) -> None:
        """Quarentena só leva para dentro da pasta de quarentena; restauração só tira de lá."""
        self._arquivo(efeito)
        preso = destino if efeito == "arquivo_quarentena" else origem
        if not isinstance(preso, str) or not preso.startswith(PASTA_QUARENTENA + "/"):
            raise EfeitoNegado(efeito, "o arquivo tem de entrar na quarentena ou sair dela")
        self._na_pasta_upload(efeito, origem if efeito == "arquivo_quarentena" else destino)
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
            raise EfeitoNegado(efeito, "tamanho máximo inválido")
        self._sistema.mover(origem, destino, max_bytes)

    def modo_arquivo(self, caminho: str, modo: int, efeito: str) -> None:
        """Permissões de arquivo em quarentena ou recém-restaurado. Nunca liga setuid, setgid ou sticky."""
        self._arquivo(efeito)
        if isinstance(modo, bool) or not isinstance(modo, int) or modo & ~0o777:
            raise EfeitoNegado(efeito, "modo fora de 0 a 0777")
        na_quarentena = isinstance(caminho, str) and caminho.startswith(PASTA_QUARENTENA + "/")
        if efeito == "arquivo_quarentena" and not na_quarentena:
            raise EfeitoNegado(efeito, "só altera arquivo dentro da quarentena")
        if efeito == "arquivo_restaurar":
            self._na_pasta_upload(efeito, caminho)
            if modo & 0o133:
                raise EfeitoNegado(efeito, "restauração não liga execução nem escrita para grupo e outros")
        self._sistema.modo_arquivo(caminho, modo)


# ---------------------------------------------------------------------------
# systemd
# ---------------------------------------------------------------------------

def notificar_systemd(estado: str, ambiente: Optional[Mapping[str, str]] = None) -> bool:
    """sd_notify: manda `READY=1`, `WATCHDOG=1` ou `STATUS=...` ao systemd. Calado se não houver a quem."""
    destino = (os.environ if ambiente is None else ambiente).get("NOTIFY_SOCKET", "")
    if not destino or destino[0] not in "/@" or not estado:
        return False
    if destino[0] == "@":
        destino = "\0" + destino[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM | socket.SOCK_CLOEXEC | socket.SOCK_NONBLOCK) as s:
            s.sendto(estado.replace("\x00", "").encode("utf-8"), destino)
    except OSError:
        return False
    return True
