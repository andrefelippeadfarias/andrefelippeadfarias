"""Detectores de integridade (DIN): firewall, tabela do guardião, proteções, Ollama, o próprio guardião,
enxurrada de registros, disco cheio e reinício."""
from __future__ import annotations

import json

from guardiao import higiene, modelos, tempo

_CAMPOS_GUARDIAO = ("existe", "sha256", "modo", "uid", "gid")
_CAMPOS_OLLAMA = ("exe_sha256", "versao", "variaveis", "enderecos")
# CrowdSec e auditd parados são do DFE-02
_PROTECOES_DE_OUTRO = ("crowdsec", "crowdsec_bloqueador", "auditd")


def _gravidade(id_detector: str) -> str:
    return modelos.do_catalogo("detectores", id_detector)["gravidade"]


def _ordenar(eventos: list) -> list:
    return sorted(eventos, key=lambda e: (json.dumps(modelos.descongelar(e.entidade), sort_keys=True), e.id))


def _evento(id_detector, agora, entidade, resumo, refs, gravidade=None) -> modelos.Evento:
    return modelos.novo_evento(id_detector, tempo.iso(agora), gravidade or _gravidade(id_detector), entidade, resumo,
                               {}, fatos=tuple(refs)[:20])


def detectar_din_01(foto, cfg, agora, ctx) -> list:
    """O ufw estava ativo (ou a entrada descartava) na base e agora não está."""
    if not foto.coletado("firewall") or not ctx.tem_base("firewall"):
        return []
    f = foto.um("firewall")
    antes = ctx.na_base("firewall", "firewall")
    if f is None or antes is None:
        return []
    problemas = []
    if antes.get("ufw_instalado") and not f.dados["ufw_instalado"]:
        problemas.append("ufw_removido")
    elif antes.get("ufw_ativo") is True and f.dados["ufw_ativo"] is not True:
        problemas.append("ufw_desligado")
    if antes.get("entrada_padrao") == "descarta" and f.dados["entrada_padrao"] == "aceita":
        problemas.append("entrada_aceita")
    if not problemas:
        return []
    resumo = {"problemas": problemas, "ufw_ativo": f.dados["ufw_ativo"], "entrada_padrao": f.dados["entrada_padrao"]}
    return [_evento("DIN-01", agora, {"tipo": "sistema", "item": "firewall", "detalhe": ",".join(problemas)},
                    resumo, (f.ref,))]


def _bloqueios_antes(ctx) -> int:
    antes = ctx.antes("tabela_guardiao", "tabela_guardiao") or {}
    elementos = antes.get("elementos") or {}
    return sum(v for v in elementos.values() if isinstance(v, int) and not isinstance(v, bool))


def detectar_din_02(foto, cfg, agora, ctx) -> list:
    """Tabela `inet guardiao` ausente (ou sem cadeias) quando o guardião protege ou havia bloqueios no ciclo anterior."""
    if not foto.coletado("tabela_guardiao") or not foto.coletado("guardiao"):
        return []
    tabela, guardiao = foto.um("tabela_guardiao"), foto.um("guardiao")
    if tabela is None or guardiao is None or not guardiao.dados["firewall_capaz"]:
        return []
    if tabela.dados["presente"] and tabela.dados["cadeias"]:
        return []
    bloqueios = _bloqueios_antes(ctx)
    if guardiao.dados["modo"] != "proteger" and bloqueios == 0:
        return []
    resumo = {"presente": tabela.dados["presente"], "modo": guardiao.dados["modo"], "bloqueios_antes": bloqueios}
    entidade = {"tipo": "sistema", "item": "tabela_guardiao",
                "detalhe": "ausente" if not tabela.dados["presente"] else "sem_cadeias"}
    return [_evento("DIN-02", agora, entidade, resumo, (tabela.ref, guardiao.ref))]


def detectar_din_03(foto, cfg, agora, ctx) -> list:
    """Proteção (AppArmor, fail2ban, journald, ...) ativa na base e desligada agora."""
    achados = {}
    if foto.coletado("protecao") and ctx.tem_base("protecao"):
        for f, antes in ctx.mudados(foto, "protecao", ("ativa", "instalada")):
            nome = f.dados["nome"]
            if nome in _PROTECOES_DE_OUTRO or not antes.get("ativa") or f.dados["ativa"]:
                continue
            achados[nome] = (f, {"instalada": f.dados["instalada"], "ativa": False})
    if foto.coletado("apparmor") and ctx.tem_base("apparmor"):
        f = foto.um("apparmor")
        antes = ctx.na_base("apparmor", "apparmor")
        if f is not None and antes is not None and antes.get("ativo") and not f.dados["ativo"] \
                and "apparmor" not in achados:
            achados["apparmor"] = (f, {"instalada": True, "ativa": False})
    eventos = []
    for nome, (f, resumo) in achados.items():
        eventos.append(_evento("DIN-03", agora, {"tipo": "servico", "nome": nome, "detalhe": "desligada"},
                               {"protecao": nome, **resumo}, (f.ref,)))
    return _ordenar(eventos)


def detectar_din_04(foto, cfg, agora, ctx) -> list:
    """Ollama fora do esperado (config e base) ou modelo aprovado com impressão digital trocada."""
    oll = cfg["ollama"]
    problemas, refs = [], []
    if foto.coletado("ollama"):
        f = foto.um("ollama")
        if f is not None and f.dados["instalado"]:
            d = f.dados
            if d["alcance"] not in (None, "loopback"):
                problemas.append("escuta_fora_do_loopback")
            if oll["uid"] is not None and d["uid"] is not None and d["uid"] != oll["uid"]:
                problemas.append("uid_diferente")
            antes = ctx.na_base("ollama", "ollama")
            if antes is not None:
                problemas += [f"{c}_mudou" for c in _CAMPOS_OLLAMA if d.get(c) != antes.get(c)]
            if problemas:
                refs.append(f.ref)
    if foto.coletado("ollama_modelo") and oll["digest"]:
        modelo = foto.um("ollama_modelo", oll["modelo"])
        if modelo is not None and modelo.dados["digest"] != oll["digest"]:
            problemas.append("modelo_trocado")
            refs.append(modelo.ref)
    if not problemas:
        return []
    resumo = {"problemas": problemas, "modelo": oll["modelo"]}
    return [_evento("DIN-04", agora, {"tipo": "sistema", "item": "ollama"}, resumo, refs)]


def detectar_din_05(foto, cfg, agora, ctx) -> list:
    """Arquivo de papel `guardiao` (código, config, unidade) diferente do aprovado."""
    if not foto.coletado("arquivo_critico") or not ctx.tem_base("arquivo_critico"):
        return []
    eventos = []
    for f, antes in ctx.mudados(foto, "arquivo_critico", _CAMPOS_GUARDIAO):
        if f.dados["papel"] != "guardiao":
            continue
        mudou = [c for c in _CAMPOS_GUARDIAO if f.dados.get(c) != antes.get(c)]
        entidade = {"tipo": "arquivo", "caminho": f.dados["caminho"], "detalhe": ",".join(mudou)}
        resumo = {"papel": "guardiao", "mudou": mudou, "existe": f.dados["existe"], "modo": f.dados["modo"],
                  "uid": f.dados["uid"]}
        eventos.append(_evento("DIN-05", agora, entidade, resumo, (f.ref,)))
    return _ordenar(eventos)


def detectar_din_06(foto, cfg, agora, ctx) -> list:
    """Volume de registros acima do teto: taxa do journald, linhas descartadas, entradas forjadas recusadas."""
    teto_min = cfg["registros"]["enxurrada_por_min"]
    teto_ciclo = cfg["registros"]["max_linhas_ciclo"]
    eventos = []
    if foto.coletado("journal_estado"):
        f = foto.um("journal_estado")
        if f is not None:
            d = f.dados
            por_min = (d["lidas"] * 60) // d["intervalo_s"] if d["intervalo_s"] > 0 else None
            motivos = []
            if por_min is not None and por_min > teto_min:
                motivos.append("taxa")
            if d["descartadas"] > 0:
                motivos.append("descartadas")
            if d["recusadas"] > 0:
                motivos.append("forjadas")
            if motivos:
                resumo = {"motivos": motivos, "lidas": d["lidas"], "descartadas": d["descartadas"],
                          "recusadas": d["recusadas"], "intervalo_s": d["intervalo_s"], "limite_por_min": teto_min}
                if por_min is not None:
                    resumo["por_min"] = por_min
                eventos.append(_evento("DIN-06", agora, {"tipo": "sistema", "item": "journald"}, resumo, (f.ref,)))
    if foto.coletado("web_log"):
        for f in foto.de("web_log"):
            d = f.dados
            if d["descartadas"] > 0 or d["linhas"] > teto_ciclo:
                resumo = {"motivos": ["descartadas"] if d["descartadas"] > 0 else ["linhas"], "linhas": d["linhas"],
                          "descartadas": d["descartadas"], "limite_ciclo": teto_ciclo, "log": d["caminho"]}
                entidade = {"tipo": "sistema", "item": "web_log", "detalhe": higiene.limpar(d["caminho"], 255)}
                eventos.append(_evento("DIN-06", agora, entidade, resumo, (f.ref,)))
    return _ordenar(eventos)


def detectar_din_07(foto, cfg, agora, ctx) -> list:
    """Sistema de arquivos com uso (ou inodes) no limite de disco.uso_max_pct ou acima."""
    if not foto.coletado("disco"):
        return []
    limite = cfg["disco"]["uso_max_pct"]
    eventos = []
    for f in foto.de("disco"):
        d = f.dados
        inodes = d["inodes_uso_pct"]
        if d["uso_pct"] < limite and (inodes is None or inodes < limite):
            continue
        resumo = {"montagem": d["montagem"], "uso_pct": d["uso_pct"], "inodes_uso_pct": inodes,
                  "livre_kb": d["livre_kb"], "limite_pct": limite}
        entidade = {"tipo": "sistema", "item": "disco", "detalhe": higiene.limpar(d["montagem"], 255)}
        eventos.append(_evento("DIN-07", agora, entidade, resumo, (f.ref,)))
    return _ordenar(eventos)


def detectar_din_08(foto, cfg, agora, ctx) -> list:
    """Reinício: fato `reinicio` do journald ou boot_id da máquina diferente do ciclo anterior."""
    anterior = ctx.memoria.get("boot_id") or ""
    novo, antes, refs = None, None, []
    if foto.coletado("reinicio"):
        for f in sorted(foto.de("reinicio"), key=lambda x: (x.quando, x.chave)):
            novo, antes = f.dados["boot_id"], f.dados["boot_anterior"]
            refs.append(f.ref)
    if foto.coletado("maquina"):
        m = foto.um("maquina")
        if m is not None and anterior and m.dados["boot_id"] != anterior:
            if novo is None:
                novo, antes = m.dados["boot_id"], anterior
            refs.append(m.ref)
    if novo is None:
        return []
    boot = higiene.limpar(novo, 64)
    resumo = {"boot_id": boot}
    if antes:
        resumo["boot_anterior"] = higiene.limpar(antes, 64)
    return [_evento("DIN-08", agora, {"tipo": "sistema", "item": "reinicio", "detalhe": boot}, resumo, refs)]


DETECTORES = {"DIN-01": detectar_din_01, "DIN-02": detectar_din_02, "DIN-03": detectar_din_03,
              "DIN-04": detectar_din_04, "DIN-05": detectar_din_05, "DIN-06": detectar_din_06,
              "DIN-07": detectar_din_07, "DIN-08": detectar_din_08}
