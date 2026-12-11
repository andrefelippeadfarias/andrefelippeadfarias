"""Detectores do grupo DCO (contas): conta nova, outro UID 0, privilégio novo, conta de serviço com shell."""
from __future__ import annotations

from guardiao import modelos, tempo

_COM_SENHA = ("definida", "vazia")


def _evento(id_, agora, nome, resumo, fatos, detalhe=None):
    item = modelos.do_catalogo("detectores", id_)
    entidade = {"tipo": "usuario", "nome": nome}
    if detalhe:
        entidade["detalhe"] = detalhe
    return modelos.novo_evento(id_, tempo.iso(agora), item["gravidade"], entidade, resumo, {},
                               fatos=tuple(f.ref for f in fatos)[:20])


def _ordenar(eventos) -> list:
    return sorted(eventos, key=lambda e: (e.entidade["nome"], e.entidade.get("detalhe", "")))


def _resumo_conta(d) -> dict:
    return {"usuario": d["nome"], "uid": d["uid"], "shell": d["shell"], "shell_de_login": d["shell_de_login"],
            "de_sistema": d["de_sistema"], "senha_estado": d["senha_estado"]}


def detectar_dco_01(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("usuario"):
        return []
    return _ordenar(_evento("DCO-01", agora, f.dados["nome"], _resumo_conta(f.dados), (f,))
                    for f in ctx.novos(foto, "usuario"))


def detectar_dco_02(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("usuario"):
        return []
    return _ordenar(_evento("DCO-02", agora, f.dados["nome"], _resumo_conta(f.dados), (f,))
                    for f in foto.de("usuario") if f.dados["uid"] == 0 and f.dados["nome"] != "root")


def _membros_novos(foto, agora, ctx) -> list:
    if not (foto.coletado("grupo_privilegiado") and ctx.tem_base("grupo_privilegiado")):
        return []
    eventos = []
    for f in foto.de("grupo_privilegiado"):
        antes = ctx.na_base("grupo_privilegiado", f.chave) or {}
        aprovados = set(antes.get("membros") or ())
        for membro in f.dados["membros"]:
            if membro not in aprovados:
                eventos.append(_evento("DCO-03", agora, membro, {"usuario": membro, "grupo": f.dados["nome"],
                                                              "origem": "grupo"}, (f,), f.dados["nome"]))
    return eventos


def _regras_novas(foto, agora, ctx) -> list:
    if not foto.coletado("sudo_regra"):
        return []
    eventos = []
    for f in ctx.novos(foto, "sudo_regra"):
        d = f.dados
        eventos.append(_evento("DCO-03", agora, d["quem"],
                               {"usuario": d["quem"], "arquivo": d["arquivo"], "linha": d["linha"],
                                "nopasswd": d["nopasswd"], "tudo": d["tudo"], "origem": "sudoers"},
                               (f,), f.chave))
    return eventos


def detectar_dco_03(foto, cfg, agora, ctx) -> list:
    return _ordenar((*_membros_novos(foto, agora, ctx), *_regras_novas(foto, agora, ctx)))


def detectar_dco_04(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("usuario"):
        return []
    eventos = []
    for f, antes in ctx.mudados(foto, "usuario", ("shell_de_login", "senha_estado")):
        d = f.dados
        if d["uid"] == 0 or not d["de_sistema"]:
            continue
        ganhou_shell = d["shell_de_login"] and not antes.get("shell_de_login")
        ganhou_senha = d["senha_estado"] in _COM_SENHA and antes.get("senha_estado") not in _COM_SENHA
        if ganhou_shell or ganhou_senha:
            resumo = dict(_resumo_conta(d), ganhou_shell=bool(ganhou_shell), ganhou_senha=bool(ganhou_senha))
            eventos.append(_evento("DCO-04", agora, d["nome"], resumo, (f,)))
    return _ordenar(eventos)


DETECTORES = {
    "DCO-01": detectar_dco_01,
    "DCO-02": detectar_dco_02,
    "DCO-03": detectar_dco_03,
    "DCO-04": detectar_dco_04,
}
