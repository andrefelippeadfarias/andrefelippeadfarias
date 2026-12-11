"""Detectores do grupo DCH (chaves e SSH): chave autorizada nova e configuração efetiva do SSH mudada."""
from __future__ import annotations

from guardiao import modelos, tempo

# opções cujo valor "yes" libera login por senha
_SENHA = ("passwordauthentication", "permitemptypasswords", "kbdinteractiveauthentication",
          "challengeresponseauthentication")


def _ordenar(eventos) -> list:
    return sorted(eventos, key=lambda e: (e.entidade.get("nome", ""), e.entidade.get("detalhe", "")))


def detectar_dch_01(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("chave_autorizada"):
        return []
    item = modelos.do_catalogo("detectores", "DCH-01")
    eventos = []
    for f in ctx.novos(foto, "chave_autorizada"):
        d = f.dados
        resumo = {"usuario": d["usuario"], "impressao": d["impressao"], "tipo_chave": d["tipo"],
                  "arquivo": d["arquivo"], "opcoes": list(d["opcoes"])}
        eventos.append(modelos.novo_evento("DCH-01", tempo.iso(agora), item["gravidade"],
                                           {"tipo": "usuario", "nome": d["usuario"], "detalhe": d["impressao"]},
                                           resumo, {}, fatos=(f.ref,)))
    return _ordenar(eventos)


def _enfraquece(nome: str, antes, depois) -> bool:
    if nome in _SENHA:
        return depois == "yes" and antes != "yes"
    if nome == "permitrootlogin":
        return depois == "yes" and antes != "yes" or antes == "no" and depois not in (None, "no")
    return False


def _mudancas_sshd(foto, ctx) -> list:
    """[(nome, antes, depois, fato ou None)] das opções novas, mudadas ou sumidas."""
    if not (foto.coletado("sshd_opcao") and ctx.tem_base("sshd_opcao")):
        return []
    saida = []
    for f in ctx.novos(foto, "sshd_opcao"):
        saida.append((f.chave, None, f.dados["valor"], f))
    for f, antes in ctx.mudados(foto, "sshd_opcao", ("valor", "valores")):
        saida.append((f.chave, antes.get("valor"), f.dados["valor"], f))
    presentes = {f.chave for f in foto.de("sshd_opcao")}
    for chave, antes in ctx.base["sshd_opcao"].items():
        if chave not in presentes:
            saida.append((chave, antes.get("valor"), None, None))
    return saida


def detectar_dch_02(foto, cfg, agora, ctx) -> list:
    item = modelos.do_catalogo("detectores", "DCH-02")
    quando = tempo.iso(agora)
    eventos = []
    for nome, antes, depois, f in _mudancas_sshd(foto, ctx):
        grave = "alta" if _enfraquece(nome, antes, depois) else item["gravidade"]
        resumo = {"opcao": nome, "antes": antes, "depois": depois, "enfraquece": grave == "alta"}
        eventos.append(modelos.novo_evento("DCH-02", quando, grave, {"tipo": "servico", "nome": "ssh",
                                           "detalhe": nome}, resumo, {}, fatos=(f.ref,) if f else ()))
    if foto.coletado("ssh_servico") and ctx.tem_base("ssh_servico"):
        atual = foto.um("ssh_servico")
        aprovado = ctx.na_base("ssh_servico", "ssh_servico")
        if atual is not None and aprovado is not None and sorted(atual.dados["portas"]) != sorted(aprovado.get("portas") or []):
            resumo = {"opcao": "portas", "portas_antes": sorted(aprovado.get("portas") or []),
                      "portas": sorted(atual.dados["portas"]), "enfraquece": False}
            eventos.append(modelos.novo_evento("DCH-02", quando, item["gravidade"],
                                               {"tipo": "servico", "nome": "ssh", "detalhe": "portas"},
                                               resumo, {}, fatos=(atual.ref,)))
    return _ordenar(eventos)


DETECTORES = {
    "DCH-01": detectar_dch_01,
    "DCH-02": detectar_dch_02,
}
