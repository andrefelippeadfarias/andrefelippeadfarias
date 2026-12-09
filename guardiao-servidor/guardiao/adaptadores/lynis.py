"""Adaptador do Lynis: roda a auditoria e lê o relatório `chave=valor` que ela grava.

O relatório vai para `PASTA_DADOS/lynis-report.dat` (caminho fixo na leitura `lynis_auditoria`).
Execução concorrente sai com código 1 e não gera relatório: vira erro dos dois tipos, para não
ler o relatório velho como se fosse novo. `report_datetime_end` vem em hora local sem fuso:
converte-se com `fuso_utc` do config, como no borg. Chave do achado: (classe, teste, texto) e,
quando há, o detalhe: o SSH-7408 repete o mesmo texto com um detalhe por opção do sshd.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from guardiao import higiene, modelos, tempo
from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import PASTA_DADOS, ErroSistema

TIPOS = ("lynis", "lynis_achado")
RELATORIO = f"{PASTA_DADOS}/lynis-report.dat"
MAX_RELATORIO = 4 * 1024 * 1024
MAX_ACHADOS = 2000
_ERROS = (OSError, ValueError, KeyError, IndexError, ErroSistema)
_CLASSES = {"warning[]": "aviso", "suggestion[]": "sugestao"}
_TESTE = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")
_VAZIO = {"versao": None, "executado_em": None, "indice": None, "avisos": None, "sugestoes": None, "testes": None}


# -- analisador (puro) ------------------------------------------------------------
def _inteiro(valor, minimo=0, maximo=None):
    try:
        n = int(str(valor).strip())
    except (TypeError, ValueError):
        return None
    if n < minimo or (maximo is not None and n > maximo):
        return None
    return n


def _opcional(texto: str):
    t = higiene.limpar(texto, 500)
    return None if t in ("", "-") else t


def _relatorio(texto: str) -> dict:
    """Relatório do Lynis -> {"valores": {chave: valor}, "achados": [{classe, teste, texto, detalhe}]}.

    Valores repetidos: vale o último. Achado sem id de teste ou sem texto é ignorado.
    """
    valores: dict = {}
    achados: list = []
    for linha in texto.splitlines():
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        if chave in _CLASSES:
            partes = valor.split("|")
            teste = partes[0].strip()
            descricao = higiene.limpar(partes[1], 500) if len(partes) > 1 else ""
            if not _TESTE.match(teste) or not descricao:
                continue
            achados.append({"classe": _CLASSES[chave], "teste": teste, "texto": descricao,
                            "detalhe": _opcional(partes[2]) if len(partes) > 2 else None})
        elif not chave.endswith("[]"):
            valores[chave] = valor
    return {"valores": valores, "achados": achados}


def _instante_local(texto, fuso_utc: int):
    """`2026-12-09 01:12:38` (hora local sem fuso) -> texto ISO em UTC; None se não casa."""
    try:
        local = datetime.strptime(str(texto).strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return tempo.iso(local.replace(tzinfo=timezone(timedelta(hours=fuso_utc))))


def _resumo(rel: dict, fuso_utc: int) -> dict:
    v = rel["valores"]
    classes = [a["classe"] for a in rel["achados"]]
    versao = v.get("lynis_version", "").strip()
    return {
        "versao": higiene.limpar(versao, 40) if versao else None,
        "executado_em": _instante_local(v.get("report_datetime_end", ""), fuso_utc),
        "indice": _inteiro(v.get("hardening_index"), 0, 100),
        "avisos": classes.count("aviso"),
        "sugestoes": classes.count("sugestao"),
        "testes": _inteiro(v.get("lynis_tests_done")),
    }


# -- coleta ---------------------------------------------------------------------
def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer(*TIPOS):
        return c
    if not bool((cfg.get("adaptadores") or {}).get("lynis", True)):
        if c.quer("lynis"):
            c.fato("lynis", "lynis", {"estado": "desligado", **_VAZIO})
        return c
    try:
        s = leitor.rodar("lynis_auditoria")
        if s.ausente:
            if c.quer("lynis"):
                c.fato("lynis", "lynis", {"estado": "ausente", **_VAZIO})
            return c
        if motivo(s):
            c.erro_em(TIPOS, motivo(s))
            return c
        rel = _relatorio(leitor.ler_texto(RELATORIO, MAX_RELATORIO))
    except _ERROS:
        c.erro_em(TIPOS, "relatório do lynis ilegível")
        return c
    if "lynis_version" not in rel["valores"] and "hardening_index" not in rel["valores"]:
        c.erro_em(TIPOS, "relatório do lynis vazio ou malformado")
        return c
    if c.quer("lynis"):
        try:
            c.fato("lynis", "lynis", {"estado": "ok", **_resumo(rel, int(cfg.get("fuso_utc", 0)))})
        except _ERROS:
            c.erro("lynis", "relatório do lynis malformado")
    if c.quer("lynis_achado"):
        vistos = set()
        for a in rel["achados"]:
            partes = (a["classe"], a["teste"], a["texto"]) + ((a["detalhe"],) if a["detalhe"] else ())
            chave = modelos.chave_de(*partes)
            if chave in vistos:
                continue
            vistos.add(chave)
            if len(vistos) > MAX_ACHADOS:
                c.erro("lynis_achado", "achados demais no relatório")
                break
            c.fato("lynis_achado", chave, a)
    return c
