"""Adaptador do ssh-audit: algoritmos que ele manda remover no nível crítico (nota `fail`).

Roda `ssh-audit -j` contra 127.0.0.1 na primeira porta de `ssh.portas`. Código 3 é sucesso com
achados. Porta fechada sai com código 1 e texto colorido, não JSON: erro do tipo. As notas
`warn` (ex.: hmac-sha2-256 numa instalação padrão) ficam de fora, como diz o catálogo. O JSON
não traz a versão do próprio ssh-audit: `versao` sai nulo.
"""
from __future__ import annotations

import json

from guardiao import higiene
from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import ErroSistema

TIPOS = ("ssh_audit",)
MAX_ITENS = 64
_ERROS = (OSError, ValueError, KeyError, IndexError, TypeError, ErroSistema)
_GRUPOS = (("kex", "fracos_kex"), ("key", "fracos_chave"), ("enc", "fracos_cifra"), ("mac", "fracos_mac"))
_VAZIO = {"versao": None, "programa": None, "fracos_kex": [], "fracos_chave": [], "fracos_cifra": [],
          "fracos_mac": [], "cves": []}


# -- analisador (puro) ------------------------------------------------------------
def _nomes(itens, campo: str, filtro=None) -> list:
    nomes: list = []
    for item in itens if isinstance(itens, list) else []:
        if not isinstance(item, dict) or (filtro and not filtro(item)):
            continue
        nome = higiene.limpar(str(item.get(campo, "")), 100)
        if nome and nome not in nomes:
            nomes.append(nome)
    return nomes[:MAX_ITENS]


def _critico(item: dict) -> bool:
    notas = item.get("notes")
    return isinstance(notas, dict) and bool(notas.get("fail"))


def _analisar(texto: str) -> dict:
    """JSON do `ssh-audit -j` -> campos do fato (sem estado e porta). ValueError se não é o JSON esperado."""
    dados = json.loads(texto)
    if not isinstance(dados, dict) or not isinstance(dados.get("banner"), dict):
        raise ValueError("não é relatório do ssh-audit")
    programa = higiene.limpar(str(dados["banner"].get("software") or ""), 100)
    saida = {"versao": None, "programa": programa or None, "cves": _nomes(dados.get("cves"), "name")}
    for grupo, campo in _GRUPOS:
        saida[campo] = _nomes(dados.get(grupo), "algorithm", _critico)
    return saida


# -- coleta ---------------------------------------------------------------------
def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer("ssh_audit"):
        return c
    try:
        porta = int(((cfg.get("ssh") or {}).get("portas") or [22])[0])
    except _ERROS:
        porta = 22
    if not bool((cfg.get("adaptadores") or {}).get("ssh_audit", True)):
        c.fato("ssh_audit", "ssh_audit", {"estado": "desligado", "porta": porta, **_VAZIO})
        return c
    try:
        s = leitor.rodar("ssh_audit", porta=str(porta))
        if s.ausente:
            c.fato("ssh_audit", "ssh_audit", {"estado": "ausente", "porta": porta, **_VAZIO})
            return c
        if motivo(s):
            c.erro("ssh_audit", motivo(s))
            return c
        campos = _analisar(s.saida)
    except _ERROS:
        c.erro("ssh_audit", "saída do ssh-audit ilegível")
        return c
    c.fato("ssh_audit", "ssh_audit", {"estado": "ok", "porta": porta, **campos})
    return c
