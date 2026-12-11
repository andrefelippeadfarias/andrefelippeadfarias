"""Coletor de serviços: unidades do systemd, nota de exposição, proteções do sistema e AppArmor.

Leituras: `systemctl_unidades`, `systemctl_arquivos`, `systemctl_mostrar` (uma por unidade de
serviço), `systemd_seguranca_texto` (a nota geral só sai no texto; o `--json` traz só os itens)
e `aa_status`. Sem systemd as leituras do systemctl falham: os tipos que dependem delas saem com erro.
"""
from __future__ import annotations

import json
import re

from guardiao import higiene
from guardiao.coletores.comum import Coleta, motivo

TIPOS = ("servico", "servico_exposicao", "protecao", "apparmor")

MAX_UNIDADES = 500
_ERROS = (OSError, ValueError, KeyError, IndexError)
_E_SERVICO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_@:.-]{0,239}\.service")
_E_NOTA = re.compile(r"Overall exposure level for (\S+): ([0-9]+(?:\.[0-9]+)?) ([A-Z]+)")
_CLASSES = frozenset(("OK", "MEDIUM", "EXPOSED", "UNSAFE"))
_HABILITADA = frozenset(("enabled", "enabled-runtime", "static", "alias", "indirect", "generated", "linked",
                         "linked-runtime"))
_DESABILITADA = frozenset(("disabled", "masked", "masked-runtime"))

# Proteção -> unidades conferidas, na ordem de preferência (vale a primeira instalada).
PROTECOES = {
    "apparmor": ("apparmor.service",),
    "auditd": ("auditd.service",),
    "crowdsec": ("crowdsec.service",),
    "crowdsec_bloqueador": ("crowdsec-firewall-bouncer.service",),
    "fail2ban": ("fail2ban.service",),
    "unattended_upgrades": ("unattended-upgrades.service",),
    "journald": ("systemd-journald.service",),
    "cron": ("cron.service", "cronie.service", "crond.service"),
    "logrotate": ("logrotate.timer", "logrotate.service"),
    "sincronia_relogio": ("systemd-timesyncd.service", "chrony.service", "chronyd.service", "ntpsec.service",
                          "ntp.service"),
}


# ---------------------------------------------------------------------------
# Analisadores (funções puras)
# ---------------------------------------------------------------------------

def _analisar_unidades(texto: str) -> dict:
    """`systemctl list-units --plain --no-legend` -> {unidade: (carga, ativo, sub)}. Linha estranha é pulada."""
    unidades = {}
    for linha in texto.splitlines():
        partes = linha.split()
        if partes and partes[0] in ("●", "*"):
            partes = partes[1:]
        if len(partes) < 4 or "." not in partes[0]:
            continue
        unidades[partes[0]] = (partes[1], partes[2], partes[3])
    return unidades


def _analisar_arquivos(texto: str) -> dict:
    """`systemctl list-unit-files --no-legend` -> {unidade: estado}."""
    arquivos = {}
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) >= 2 and "." in partes[0]:
            arquivos[partes[0]] = partes[1]
    return arquivos


def _analisar_mostrar(texto: str) -> dict:
    """`systemctl show` -> {Propriedade: valor}."""
    valores = {}
    for linha in texto.splitlines():
        nome, igual, valor = linha.partition("=")
        if igual:
            valores[nome] = valor
    if "LoadState" not in valores:
        raise ValueError("propriedades da unidade ausentes")
    return valores


def _analisar_nota(texto: str) -> tuple:
    """Texto do `systemd-analyze security <unidade>` -> (nota, classificação)."""
    m = _E_NOTA.search(texto)
    if not m or m.group(3) not in _CLASSES:
        raise ValueError("nota de exposição ausente")
    nota = float(m.group(2))
    if not 0.0 <= nota <= 10.0:
        raise ValueError("nota fora da faixa")
    return nota, m.group(3)


def _analisar_aa(texto: str) -> dict:
    """`aa-status --json` -> contagens de perfis e processos."""
    dados = json.loads(texto)
    if not isinstance(dados, dict) or not isinstance(dados.get("profiles", {}), dict) \
            or not isinstance(dados.get("processes", {}), dict):
        raise ValueError("JSON do aa-status fora do formato")
    perfis = list(dados.get("profiles", {}).values())
    estados = [p.get("status") if isinstance(p, dict) else None
               for lista in dados.get("processes", {}).values() if isinstance(lista, list) for p in lista]
    return {
        "perfis_impostos": sum(1 for p in perfis if p == "enforce"),
        "perfis_reclamar": sum(1 for p in perfis if p == "complain"),
        "processos_confinados": sum(1 for e in estados if e in ("enforce", "complain", "kill")),
        "processos_sem_perfil": sum(1 for e in estados if e == "unconfined"),
    }


def _habilitada(estado):
    if estado in _HABILITADA:
        return True
    if estado in _DESABILITADA:
        return False
    return None


# ---------------------------------------------------------------------------
# Coleta
# ---------------------------------------------------------------------------

def _leitura(leitor, cache: dict, nome: str, analisador):
    if nome not in cache:
        s = leitor.rodar(nome)
        cache[nome] = (motivo(s), None) if motivo(s) else ("", analisador(s.saida))
    falha, dados = cache[nome]
    if falha:
        raise _Falha(falha)
    return dados


class _Falha(ValueError):
    """Motivo já curto e seguro (de `comum.motivo`)."""


def _servicos_carregados(unidades: dict) -> list:
    nomes = [n for n, (carga, _a, _s) in unidades.items() if carga == "loaded" and _E_SERVICO.fullmatch(n)]
    if len(nomes) > MAX_UNIDADES:
        raise _Falha("unidades demais para listar")
    return sorted(nomes)


def _coletar_servicos(c, leitor, cache) -> None:
    unidades = _leitura(leitor, cache, "systemctl_unidades", _analisar_unidades)
    arquivos = _leitura(leitor, cache, "systemctl_arquivos", _analisar_arquivos)
    for nome in _servicos_carregados(unidades):
        s = leitor.rodar("systemctl_mostrar", unidade=nome)
        if motivo(s):
            raise _Falha(motivo(s))
        props = _analisar_mostrar(s.saida)
        pid = int(props.get("MainPID") or 0)
        carga, ativo, sub = unidades[nome]
        c.fato("servico", nome, {
            "nome": nome,
            "carga": higiene.limpar(carga, 40),
            "estado": higiene.limpar(ativo, 40),
            "sub": higiene.limpar(sub, 40),
            "habilitada": _habilitada(arquivos.get(nome)),
            "falhou": ativo == "failed",
            "pid": pid if pid > 0 else None,
            "usuario": higiene.limpar(props.get("User", ""), 64) or None,
        })


def _coletar_exposicao(c, leitor, cache) -> None:
    unidades = _leitura(leitor, cache, "systemctl_unidades", _analisar_unidades)
    for nome in _servicos_carregados(unidades):
        if unidades[nome][1:] != ("active", "running"):
            continue
        s = leitor.rodar("systemd_seguranca_texto", unidade=nome)
        if motivo(s):
            raise _Falha(motivo(s))
        nota, classe = _analisar_nota(s.saida)
        c.fato("servico_exposicao", nome, {"nome": nome, "nota": nota, "classificacao": classe})


def _coletar_protecoes(c, leitor, cache) -> None:
    unidades = _leitura(leitor, cache, "systemctl_unidades", _analisar_unidades)
    arquivos = _leitura(leitor, cache, "systemctl_arquivos", _analisar_arquivos)
    for protecao, candidatas in PROTECOES.items():
        instaladas = [u for u in candidatas if u in arquivos or unidades.get(u, ("not-found",))[0] == "loaded"]
        ativas = [u for u in instaladas if unidades.get(u, ("", ""))[1] == "active"]
        unidade = (ativas or instaladas or [None])[0]
        c.fato("protecao", protecao, {
            "nome": protecao,
            "instalada": bool(instaladas),
            "ativa": bool(ativas),
            "habilitada": _habilitada(arquivos.get(unidade)) if unidade else None,
            "unidade": unidade,
        })


def _coletar_apparmor(c, leitor) -> None:
    s = leitor.rodar("aa_status")
    vazio = {"perfis_impostos": 0, "perfis_reclamar": 0, "processos_confinados": 0, "processos_sem_perfil": 0}
    if s.ausente or (s.ok and s.codigo == 1 and not s.saida.strip()):
        # Ferramenta ausente, ou "apparmor not present." (código 1): não é erro, é AppArmor desligado.
        c.fato("apparmor", "apparmor", {"disponivel": not s.ausente, "ativo": False, **vazio})
        return
    if motivo(s):
        c.erro("apparmor", motivo(s))
        return
    if s.codigo != 0:
        # Código 2: AppArmor presente sem política carregada; o JSON, quando vem, ainda vale.
        contagens = _analisar_aa(s.saida) if s.saida.strip() else vazio
        c.fato("apparmor", "apparmor", {"disponivel": True, "ativo": False, **contagens})
        return
    c.fato("apparmor", "apparmor", {"disponivel": True, "ativo": True, **_analisar_aa(s.saida)})


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    cache: dict = {}
    for tipo, funcao in (("servico", _coletar_servicos), ("servico_exposicao", _coletar_exposicao),
                         ("protecao", _coletar_protecoes)):
        if c.quer(tipo):
            try:
                funcao(c, leitor, cache)
            except _Falha as e:
                c.erro(tipo, str(e))
            except _ERROS:
                c.erro(tipo, "leitura indisponível")
    if c.quer("apparmor"):
        try:
            _coletar_apparmor(c, leitor)
        except _ERROS:
            c.erro("apparmor", "leitura indisponível")
    return c
