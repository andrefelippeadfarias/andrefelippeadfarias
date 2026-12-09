"""Coletor de pacotes: resumo de atualizações, versão dos pacotes que interessam e arquivos alterados.

Leituras: `apt_atualizaveis` (simulação do `apt-get upgrade`; aceita também o formato do
`apt list --upgradable`), `dpkg_pacotes`, `dpkg_verificar` e `needrestart`. O resto vem de
arquivos pelo `Leitor` (20auto-upgrades, carimbo do apt update, /run/reboot-required).
"""
from __future__ import annotations

import re

from guardiao import higiene, tempo
from guardiao.coletores.comum import Coleta, motivo

TIPOS = ("pacotes", "pacote", "pacote_alterado")

MAX_LISTA = 50          # lista_seguranca e servicos_pendentes
MAX_ALTERADOS = 5000    # acima disso a lista não é confiável: erro do tipo
MAX_ARQUIVO = 64 * 1024
_ERROS = (OSError, ValueError, KeyError, IndexError)

# Pacotes cuja presença e versão interessam ao checklist e à detecção de versão.
INTERESSE = (
    "openssh-server", "sudo", "openssl", "libssl3", "libssl3t64", "apparmor", "auditd", "fail2ban",
    "crowdsec", "crowdsec-firewall-bouncer-nftables", "crowdsec-firewall-bouncer-iptables", "ufw",
    "nftables", "iptables", "unattended-upgrades", "needrestart", "logrotate", "cron", "systemd-timesyncd",
    "chrony", "ntp", "nginx", "apache2", "php-fpm", "mariadb-server", "mysql-server", "postgresql",
    "redis-server", "docker-ce", "docker.io", "lynis", "yara", "wp-cli", "borgbackup", "restic",
)

AUTO_UPGRADES = ("/etc/apt/apt.conf.d/20auto-upgrades", "/etc/apt/apt.conf.d/10periodic")
CARIMBOS_APT = ("/var/lib/apt/periodic/update-success-stamp", "/var/lib/apt/lists")
REINICIO = ("/run/reboot-required", "/var/run/reboot-required")

_E_INST = re.compile(r"^Inst (\S+) (?:\[[^\]]*\] )?\((\S+) ([^\[)]*)")
_E_LISTA = re.compile(r"^([^/\s]+)/(\S+) (\S+)")
_E_RESUMO = re.compile(r"^\d+ upgraded,")
_E_VERIFICAR = re.compile(r"^([?.0-9A-Za-z]{9}) ([c ]) (/.*)$")
_E_PERIODIC = re.compile(r'^\s*APT::Periodic::([A-Za-z-]+)\s+"([^"]*)"\s*;')


# ---------------------------------------------------------------------------
# Analisadores (funções puras)
# ---------------------------------------------------------------------------

def _analisar_apt(texto: str) -> tuple:
    """Saída do `apt-get -s upgrade` (linhas Inst) ou do `apt list --upgradable` -> (todos, seguranca).

    Origem com "-security" marca atualização de segurança. Texto sem nenhuma das marcas
    conhecidas é ValueError: não dá para dizer "zero pendentes" de uma saída que não se entende.
    """
    todos, seguranca, reconhecida = [], [], False
    for linha in texto.splitlines():
        if linha.startswith("Listing...") or _E_RESUMO.match(linha):
            reconhecida = True
            continue
        m = _E_INST.match(linha)
        if m:
            nome, origem = m.group(1), m.group(3)
        else:
            m = _E_LISTA.match(linha) if "[upgradable from:" in linha else None
            if not m:
                continue
            nome, origem = m.group(1), m.group(2)
        reconhecida = True
        if nome not in todos:
            todos.append(nome)
            if "-security" in origem.lower():
                seguranca.append(nome)
    if not reconhecida:
        raise ValueError("saída do apt não reconhecida")
    return todos, seguranca


def _analisar_dpkg(texto: str) -> dict:
    """`dpkg-query -W -f=pacote TAB versão TAB arquitetura TAB status` -> {nome: (instalado, versao)}."""
    pacotes = {}
    for linha in texto.splitlines():
        partes = linha.split("\t")
        if len(partes) < 4 or not partes[0] or " " in partes[0]:
            continue
        nome = partes[0].split(":")[0]
        instalado = partes[3].strip().startswith("ii")
        versao = partes[1].strip() or None
        if nome not in pacotes or instalado:
            pacotes[nome] = (instalado, versao if instalado else None)
    if not pacotes:
        raise ValueError("lista de pacotes vazia")
    return pacotes


def _analisar_verificar(texto: str) -> list:
    """`dpkg --verify` -> [(marcas, caminho)] dos arquivos alterados, sem os de configuração.

    "missing" fica de fora: em servidor com path-exclude do dpkg (docs, man) são milhares e
    não dizem nada sobre adulteração.
    """
    alterados = []
    for linha in texto.splitlines():
        m = _E_VERIFICAR.match(linha)
        if not m or m.group(2) == "c" or linha.startswith("missing"):
            continue
        alterados.append((m.group(1), m.group(3)))
    return alterados


def _analisar_needrestart(texto: str) -> dict:
    """`needrestart -b` -> {"ksta": int | None, "servicos": [...]}. Sem root só sai a versão."""
    ksta, servicos = None, []
    for linha in texto.splitlines():
        nome, _, valor = linha.partition(":")
        valor = valor.strip()
        if nome == "NEEDRESTART-KSTA" and valor.isdigit():
            ksta = int(valor)
        elif nome == "NEEDRESTART-SVC" and valor and valor not in servicos:
            servicos.append(valor)
    return {"ksta": ksta, "servicos": servicos}


def _analisar_periodic(texto: str) -> dict:
    """Linhas `APT::Periodic::X "v";` -> {X: v}."""
    valores = {}
    for linha in texto.splitlines():
        m = _E_PERIODIC.match(linha)
        if m:
            valores[m.group(1)] = m.group(2)
    return valores


# ---------------------------------------------------------------------------
# Coleta
# ---------------------------------------------------------------------------

def _automaticas_ligadas(leitor) -> bool:
    valores: dict = {}
    for caminho in AUTO_UPGRADES:
        try:
            valores.update(_analisar_periodic(leitor.ler_texto(caminho, MAX_ARQUIVO)))
        except OSError:
            continue
    return all(valores.get(chave, "0").strip() not in ("", "0")
               for chave in ("Update-Package-Lists", "Unattended-Upgrade"))


def _idade_lista_h(leitor, agora):
    for caminho in CARIMBOS_APT:
        try:
            mtime = leitor.estado(caminho).mtime
        except OSError:
            continue
        return max(0, int((tempo.epoch(agora) - int(mtime)) // 3600))
    return None


def _needrestart(leitor) -> tuple:
    """(respondeu, kernel_pendente, servicos). Ferramenta ausente ou sem root: (False, None, [])."""
    s = leitor.rodar("needrestart")
    if motivo(s):
        return False, None, []
    dados = _analisar_needrestart(s.saida)
    if dados["ksta"] is None:
        return False, None, []
    kernel = True if dados["ksta"] in (2, 3) else (False if dados["ksta"] == 1 else None)
    servicos = [higiene.limpar(x, 200) for x in dados["servicos"][:MAX_LISTA]]
    return True, kernel, servicos


def _dpkg(leitor, cache: dict) -> dict:
    if "dpkg" not in cache:
        s = leitor.rodar("dpkg_pacotes")
        m = motivo(s)
        if m:
            raise ValueError(m)
        cache["dpkg"] = _analisar_dpkg(s.saida)
    return cache["dpkg"]


def _coletar_pacotes(c, leitor, agora, cache) -> None:
    s = leitor.rodar("apt_atualizaveis")
    if motivo(s):
        c.erro("pacotes", motivo(s))
        return
    todos, seguranca = _analisar_apt(s.saida)
    instalado = _dpkg(leitor, cache).get("unattended-upgrades", (False, None))[0]
    respondeu, kernel, servicos = _needrestart(leitor)
    c.fato("pacotes", "pacotes", {
        "pendentes": len(todos),
        "pendentes_seguranca": len(seguranca),
        "lista_seguranca": [higiene.limpar(n, 200) for n in seguranca[:MAX_LISTA]],
        "automaticas_instaladas": bool(instalado),
        "automaticas_ligadas": _automaticas_ligadas(leitor),
        "idade_lista_h": _idade_lista_h(leitor, agora),
        "reinicio_pendente": any(leitor.existe(x) for x in REINICIO),
        "needrestart": respondeu,
        "kernel_pendente": kernel,
        "servicos_pendentes": servicos,
    })


def _coletar_pacote(c, leitor, cache) -> None:
    pacotes = _dpkg(leitor, cache)
    for nome in INTERESSE:
        instalado, versao = pacotes.get(nome, (False, None))
        c.fato("pacote", nome, {"nome": nome, "instalado": instalado,
                                "versao": higiene.limpar(versao, 200) if versao else None})


def _coletar_alterados(c, leitor) -> None:
    s = leitor.rodar("dpkg_verificar")
    if motivo(s):
        c.erro("pacote_alterado", motivo(s))
        return
    alterados = _analisar_verificar(s.saida)
    if len(alterados) > MAX_ALTERADOS:
        c.erro("pacote_alterado", "arquivos alterados demais para listar")
        return
    for marcas, caminho in alterados:
        seguro = higiene.caminho_seguro(caminho)
        c.fato("pacote_alterado", seguro, {"caminho": seguro, "pacote": None, "marcas": marcas,
                                           "soma_difere": marcas[2] == "5"})


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    cache: dict = {}
    if c.quer("pacotes"):
        try:
            _coletar_pacotes(c, leitor, agora, cache)
        except _ERROS as e:
            c.erro("pacotes", _motivo_de(e))
    if c.quer("pacote"):
        try:
            _coletar_pacote(c, leitor, cache)
        except _ERROS as e:
            c.erro("pacote", _motivo_de(e))
    if c.quer("pacote_alterado"):
        try:
            _coletar_alterados(c, leitor)
        except _ERROS:
            c.erro("pacote_alterado", "leitura indisponível")
    return c


def _motivo_de(e) -> str:
    """ValueError levantado aqui traz um motivo nosso (de `motivo` ou do analisador); o resto é genérico."""
    texto = str(e) if isinstance(e, ValueError) else ""
    conhecidos = ("ferramenta ausente", "tempo esgotado", "saída truncada", "código de saída",
                  "saída do apt não reconhecida", "lista de pacotes vazia")
    return texto if texto.startswith(conhecidos) else "leitura indisponível"
