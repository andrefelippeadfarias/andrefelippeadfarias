"""Detectores do grupo DPO (portas): porta pública nova e serviço local que virou público.

Compara por (proto, porta) com as escutas da linha de base aprovada, para que trocar
`0.0.0.0` por `::` na mesma porta não pareça porta nova. As portas do SSH nunca viram evento.
"""
from __future__ import annotations

from guardiao import higiene, modelos, tempo

_MAX_REFS = 20


def _publica(dados) -> bool:
    return dados.get("alcance") in higiene.ALCANCES_PUBLICOS


def _publicas_por_porta(foto, cfg) -> dict:
    """{(proto, porta): [fatos]} das escutas públicas fora das portas do SSH."""
    ssh = set(cfg["ssh"]["portas"])
    grupos: dict = {}
    for f in foto.de("escuta"):
        d = f.dados
        if _publica(d) and not (d["proto"] == "tcp" and d["porta"] in ssh):
            grupos.setdefault((d["proto"], d["porta"]), []).append(f)
    return grupos


def _na_base_por_porta(ctx) -> dict:
    """{(proto, porta): [dados aprovados]}."""
    grupos: dict = {}
    for dados in ctx.base["escuta"].values():
        grupos.setdefault((dados.get("proto"), dados.get("porta")), []).append(dados)
    return grupos


def _evento(id_, agora, proto, porta, fatos, extra=None):
    item = modelos.do_catalogo("detectores", id_)
    primeiro = sorted(fatos, key=lambda f: f.chave)[0].dados
    resumo = {"proto": proto, "porta": porta, "enderecos": sorted({f.dados["endereco"] for f in fatos}),
              "alcance": primeiro["alcance"]}
    for campo in ("exe", "unidade", "pid", "uid"):
        if primeiro.get(campo) is not None:
            resumo[campo] = primeiro[campo]
    resumo.update(extra or {})
    return modelos.novo_evento(id_, tempo.iso(agora), item["gravidade"], {"tipo": "porta", "proto": proto,
                               "porta": porta}, resumo, {}, fatos=tuple(f.ref for f in fatos)[:_MAX_REFS])


def _ordenar(eventos) -> list:
    return sorted(eventos, key=lambda e: (e.entidade["proto"], e.entidade["porta"]))


def detectar_dpo_01(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("escuta") or not ctx.tem_base("escuta"):
        return []
    aprovadas = _na_base_por_porta(ctx)
    return _ordenar(_evento("DPO-01", agora, proto, porta, fatos)
                    for (proto, porta), fatos in _publicas_por_porta(foto, cfg).items()
                    if (proto, porta) not in aprovadas)


def detectar_dpo_02(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("escuta") or not ctx.tem_base("escuta"):
        return []
    aprovadas = _na_base_por_porta(ctx)
    eventos = []
    for (proto, porta), fatos in _publicas_por_porta(foto, cfg).items():
        antes = aprovadas.get((proto, porta))
        if antes and not any(_publica(d) for d in antes):
            eventos.append(_evento("DPO-02", agora, proto, porta, fatos,
                                   {"alcance_antes": sorted({d.get("alcance") for d in antes if d.get("alcance")})}))
    return _ordenar(eventos)


DETECTORES = {
    "DPO-01": detectar_dpo_01,
    "DPO-02": detectar_dpo_02,
}
