"""Detectores do grupo DAU (auditd): isca lida, usuário web executou shell, arquivo sensível alterado.

Os fatos do auditd trazem pid e exe; o cruzamento com o fato `processo` (mesmo pid, mesmo exe quando
os dois têm) dá `inicio` e o `boot_id` da fotografia para a entidade de processo. Processo que já
morreu vira entidade `arquivo` (a isca, DAU-01) ou `usuario` (DAU-02), sem ação de processo:
o catálogo só aceita essas como outras entidades. `comm` e `comando` são do invasor: só
decidem, nunca vão ao resumo; vão em `hostil`.
"""
from __future__ import annotations

import json
import posixpath

from guardiao import higiene, modelos, tempo
from guardiao.vigia.detectores import aceitos

_MAX_REFS = 20
PASTAS_TEMPORARIAS = ("/tmp/", "/var/tmp/", "/dev/shm/", "/run/user/", "/run/shm/")
SHELLS = frozenset({"sh", "bash", "dash", "zsh", "ksh", "mksh", "csh", "tcsh", "fish", "ash", "busybox"})
FERRAMENTAS_DE_REDE = frozenset({"nc", "ncat", "netcat", "nc.openbsd", "nc.traditional", "socat", "curl", "wget",
                                 "telnet", "nmap", "ssh"})
_SEM_DONO = 4294967295  # auid "unset": o auditd também pode entregar None


def _nome(dados: dict) -> str:
    """Nome do programa pelo exe; sem exe, pelo comm (só para decidir, nunca para exibir)."""
    if dados.get("exe"):
        return posixpath.basename(dados["exe"]).lower()
    return (dados.get("comm") or "").lower()


def _ferramenta(dados: dict) -> bool:
    nome = _nome(dados)
    return (nome in SHELLS or nome in FERRAMENTAS_DE_REDE
            or aceitos.interpretador_suspeito(nome, dados.get("comando")))


def _uso_normal(dados: dict, comandos_aceitos) -> bool:
    """Sessão de login ou cron (auid com dono), serviço do systemd (ppid 1) ou programa aceito por `sh -c`."""
    auid = dados.get("auid")
    if isinstance(auid, int) and not isinstance(auid, bool) and auid != _SEM_DONO:
        return True
    if dados.get("ppid") == 1:
        return True
    return _nome(dados) in SHELLS and aceitos.comando_aceito(dados.get("comando"), comandos_aceitos)


def _processo_vivo(foto, dados: dict):
    """Fato `processo` do mesmo pid (e mesmo exe, quando os dois têm), ou None."""
    pid = dados.get("pid")
    if pid is None or not foto.coletado("processo"):
        return None
    for p in sorted(foto.de("processo"), key=lambda x: x.chave):
        if p.dados["pid"] != pid:
            continue
        if dados.get("exe") and p.dados.get("exe") and p.dados["exe"] != dados["exe"]:
            continue
        return p
    return None


def _sinais(dados: dict, vivo, web: bool) -> list:
    achados = []
    exe = dados.get("exe") or ""
    if exe.startswith(PASTAS_TEMPORARIAS):
        achados.append("pasta_temporaria")
    if vivo is not None and vivo.dados["exe_apagado"]:
        achados.append("apagado")
    if vivo is not None and vivo.dados["exe_em_memoria"]:
        achados.append("memoria")
    if web:
        achados.append("pai_web")
    return achados


def _resumo_auditd(dados: dict) -> dict:
    resumo = {"sucesso": dados["sucesso"]}
    for campo in ("exe", "uid", "auid", "pid"):
        if dados.get(campo) is not None:
            resumo[campo] = dados[campo]
    if dados.get("usuario"):
        resumo["usuario"] = higiene.limpar(dados["usuario"], 64)
    return resumo


def _hostil(fatos, campos) -> dict:
    saida = {}
    for campo, destino in campos:
        vistos = []
        for f in fatos:
            valor = f.dados.get(campo)
            if isinstance(valor, str) and valor and valor not in vistos:
                vistos.append(valor)
        if vistos:
            saida[destino] = "\n".join(vistos[:20])[:modelos.LIMITE_HOSTIL]
    return saida


def _juntar(id_, agora, grupos: dict) -> list:
    """Um evento por entidade; `grupos` é {entidade canônica: (entidade, resumo, hostil_campos, fatos)}."""
    gravidade = modelos.do_catalogo("detectores", id_)["gravidade"]
    eventos = []
    for entidade, resumo, campos, fatos in grupos.values():
        hostil = _hostil([f for f in fatos if f.tipo != "processo"], campos)
        refs = tuple(dict.fromkeys(f.ref for f in fatos))[-_MAX_REFS:]
        eventos.append(modelos.novo_evento(id_, tempo.iso(agora), gravidade, entidade, resumo, hostil, fatos=refs))
    return sorted(eventos, key=lambda e: (json.dumps(modelos.descongelar(e.entidade), sort_keys=True), e.id))


def _acumular(grupos: dict, entidade: dict, resumo: dict, campos, fatos) -> None:
    marca = json.dumps(entidade, sort_keys=True)
    if marca in grupos:
        grupos[marca][3].extend(fatos)
    else:
        grupos[marca] = (entidade, resumo, campos, list(fatos))


def _entidade_processo(foto, vivo) -> dict:
    return {"tipo": "processo", "pid": vivo.dados["pid"], "inicio": vivo.dados["inicio"], "boot_id": foto.boot_id}


def detectar_dau_01(foto, cfg, agora, ctx) -> list:
    """Isca lida por um programa que não está nas exceções do config."""
    if not foto.coletado("audit_isca"):
        return []
    excecoes = {higiene.caminho_seguro(x) for x in cfg.get("iscas", {}).get("excecoes", ())}
    grupos: dict = {}
    for f in foto.de("audit_isca"):
        d = f.dados
        if d.get("exe") and d["exe"] in excecoes:
            continue
        vivo = _processo_vivo(foto, d)
        resumo = {**_resumo_auditd(d), "caminho": d["caminho"], "sinais": _sinais(d, vivo, False),
                  "vivo": vivo is not None}
        if vivo is not None:
            entidade = _entidade_processo(foto, vivo)
            fatos = (f, vivo)
        else:
            entidade = {"tipo": "arquivo", "caminho": d["caminho"], "detalhe": "isca_lida"}
            fatos = (f,)
        _acumular(grupos, entidade, resumo, (("comm", "comm"),), fatos)
    return _juntar("DAU-01", agora, grupos)


def detectar_dau_02(foto, cfg, agora, ctx) -> list:
    """Usuário web executou shell ou ferramenta de rede."""
    if not foto.coletado("audit_exec_web"):
        return []
    usuarios_web = set(cfg["web"]["usuarios_web"])
    comandos_aceitos = tuple(cfg["web"].get("comandos_aceitos", ()))
    grupos: dict = {}
    for f in foto.de("audit_exec_web"):
        d = f.dados
        if d.get("usuario") and d["usuario"] not in usuarios_web:
            continue
        if _uso_normal(d, comandos_aceitos):
            continue
        if not _ferramenta(d):
            continue
        vivo = _processo_vivo(foto, d)
        resumo = {**_resumo_auditd(d), "sinais": _sinais(d, vivo, True), "vivo": vivo is not None}
        if d.get("pasta"):
            resumo["pasta"] = d["pasta"]
        if vivo is not None:
            entidade = _entidade_processo(foto, vivo)
            fatos = (f, vivo)
        else:
            entidade = {"tipo": "usuario", "nome": higiene.limpar(d.get("usuario") or "desconhecido", 64),
                        "detalhe": (d.get("exe") or "web_executou")[:255]}
            fatos = (f,)
        # `comando` é a linha completa: é o que P-01 julga, como `cmdline` dos processos
        _acumular(grupos, entidade, resumo, (("comando", "cmdline"), ("comm", "comm")), fatos)
    return _juntar("DAU-02", agora, grupos)


def detectar_dau_03(foto, cfg, agora, ctx) -> list:
    """Arquivo sensível alterado: diz quem e com qual programa."""
    if not foto.coletado("audit_sensivel"):
        return []
    grupos: dict = {}
    for f in foto.de("audit_sensivel"):
        d = f.dados
        resumo = _resumo_auditd(d)
        if d.get("operacao"):
            resumo["operacao"] = higiene.limpar(d["operacao"], 80)
        _acumular(grupos, {"tipo": "arquivo", "caminho": d["caminho"]}, resumo, (("comm", "comm"),), (f,))
    return _juntar("DAU-03", agora, grupos)


DETECTORES = {"DAU-01": detectar_dau_01, "DAU-02": detectar_dau_02, "DAU-03": detectar_dau_03}
