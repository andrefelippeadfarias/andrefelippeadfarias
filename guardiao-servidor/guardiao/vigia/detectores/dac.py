"""Detectores do grupo DAC (acesso): força bruta no SSH, entradas suspeitas, sudo e sessões.

Funções puras `detectar_<id>(foto, cfg, agora, ctx)`. O nome de usuário tentado numa falha
do SSH é texto do invasor: só vai para `Evento.hostil`.
"""
from __future__ import annotations

import ipaddress

from guardiao import modelos, tempo

LIMIAR_SUDO = 3  # recusas do sudo, da mesma conta, dentro da janela do SSH
_RECUSAS_SUDO = ("senha_errada", "nao_autorizado")
_MAX_REFS = 20
_MAX_HOSTIS = 20


def _recentes(fatos, agora, janela_s: int) -> list:
    """Fatos com `quando` dentro de [agora - janela, agora]."""
    saida = []
    for f in fatos:
        idade = tempo.idade(tempo.ler(f.quando), agora)
        if 0 <= idade <= janela_s:
            saida.append(f)
    return saida


def _por_ip(fatos) -> dict:
    grupos: dict = {}
    for f in fatos:
        grupos.setdefault(f.dados["ip"], []).append(f)
    return grupos


def _rajada(fatos, janela_s: int, limiar: int):
    """Maior rajada (tempo.rajadas) dos fatos, ou None."""
    grupos = tempo.rajadas([f.quando for f in fatos], janela_s, limiar)
    return max(grupos, key=lambda r: r.quantidade) if grupos else None


def _juntar(fatos, campo: str) -> dict:
    """{campo: textos distintos do invasor, um por linha}; vazio se não há nenhum."""
    vistos = []
    for f in fatos:
        valor = f.dados.get(campo)
        if isinstance(valor, str) and valor and valor not in vistos:
            vistos.append(valor)
    texto = "\n".join(vistos[:_MAX_HOSTIS])[:modelos.LIMITE_HOSTIL]
    return {campo: texto} if texto else {}


def _evento(id_, agora, entidade, resumo, hostil=None, fatos=()):
    item = modelos.do_catalogo("detectores", id_)
    return modelos.novo_evento(id_, tempo.iso(agora), item["gravidade"], entidade, resumo, hostil or {},
                               fatos=tuple(f.ref for f in fatos)[-_MAX_REFS:])


def _ordenar(eventos) -> list:
    return sorted(eventos, key=lambda e: modelos.canonico(modelos.descongelar(e.entidade)))


def _rajadas_por_ip(foto, cfg, agora, ctx) -> dict:
    """{ip: (rajada, falhas_recentes)} dos IPs com força bruta na janela."""
    janela, limiar = cfg["ssh"]["janela_s"], cfg["ssh"]["limiar_falhas"]
    saida = {}
    for ip, fatos in _por_ip(_recentes(ctx.eventos(foto, "ssh_falha"), agora, janela)).items():
        r = _rajada(fatos, janela, limiar)
        if r is not None:
            saida[ip] = (r, fatos)
    return saida


def detectar_dac_01(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("ssh_falha"):
        return []
    janela = cfg["ssh"]["janela_s"]
    eventos = []
    for ip, (r, fatos) in _rajadas_por_ip(foto, cfg, agora, ctx).items():
        eventos.append(_evento("DAC-01", agora, {"tipo": "ip", "ip": ip},
                               {"falhas": r.quantidade, "janela_s": janela, "ip": ip},
                               _juntar(fatos, "usuario"), fatos))
    return _ordenar(eventos)


def detectar_dac_02(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("ssh_falha"):
        return []
    janela = cfg["ssh"]["janela_s"]
    fatos = _recentes(ctx.eventos(foto, "ssh_falha"), agora, janela)
    ips = sorted(_por_ip(fatos))
    if len(ips) < cfg["ssh"]["limiar_distribuida"]:
        return []
    return [_evento("DAC-02", agora, {"tipo": "sistema", "item": "ssh_forca_bruta_distribuida"},
                    {"ips": len(ips), "falhas": len(fatos), "janela_s": janela},
                    _juntar(fatos, "usuario"), fatos)]


def detectar_dac_03(foto, cfg, agora, ctx) -> list:
    if not (foto.coletado("ssh_entrada") and foto.coletado("ssh_falha")):
        return []
    janela = cfg["ssh"]["janela_s"]
    rajadas = _rajadas_por_ip(foto, cfg, agora, ctx)
    eventos = {}
    for entrada in _recentes(ctx.eventos(foto, "ssh_entrada"), agora, janela):
        ip = entrada.dados["ip"]
        if ip not in rajadas:
            continue
        r, fatos = rajadas[ip]
        antes = tempo.ler(entrada.quando)
        if r.inicio > antes:  # a entrada tem de vir depois do começo da rajada
            continue
        eventos[ip] = _evento("DAC-03", agora, {"tipo": "ip", "ip": ip},
                              {"falhas": r.quantidade, "janela_s": janela, "ip": ip,
                               "usuario": entrada.dados["usuario"], "metodo": entrada.dados["metodo"]},
                              _juntar(fatos, "usuario"), (*fatos, entrada))
    return _ordenar(eventos.values())


def _ip_admin(ip: str, redes, aprendidos) -> bool:
    if ip in aprendidos:
        return True
    if "%" in ip:
        return False  # zona IPv6 é texto livre: não vira IP
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for rede in redes:
        if "%" in str(rede):
            continue  # rede não tem zona
        try:
            if endereco in ipaddress.ip_network(rede, strict=False):
                return True
        except ValueError:
            continue
    return False


def detectar_dac_04(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("ssh_entrada"):
        return []
    adm = cfg["administradores"]
    redes = tuple(adm["ips"])
    aprendidos = dict(ctx.memoria.get("ips_admin") or {})
    if not redes and not aprendidos:
        return []  # nada conhecido: todo IP seria "novo"
    usuarios = set(adm["usuarios"])
    eventos = {}
    for f in foto.de("ssh_entrada"):
        ip, usuario = f.dados["ip"], f.dados["usuario"]
        if usuario in usuarios and not _ip_admin(ip, redes, aprendidos):
            eventos[ip] = _evento("DAC-04", agora, {"tipo": "ip", "ip": ip},
                                  {"ip": ip, "usuario": usuario, "metodo": f.dados["metodo"]}, fatos=(f,))
    return _ordenar(eventos.values())


def detectar_dac_05(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("ssh_entrada"):
        return []
    eventos = {}
    for f in foto.de("ssh_entrada"):
        if f.dados["usuario"] == "root" and f.dados["metodo"] == "senha":
            ip = f.dados["ip"]
            eventos[ip] = _evento("DAC-05", agora, {"tipo": "ip", "ip": ip},
                                  {"ip": ip, "usuario": "root", "metodo": "senha"}, fatos=(f,))
    return _ordenar(eventos.values())


def detectar_dac_06(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("sudo_uso"):
        return []
    janela = cfg["ssh"]["janela_s"]
    grupos: dict = {}
    for f in _recentes(ctx.eventos(foto, "sudo_uso"), agora, janela):
        if not f.dados["sucesso"] and f.dados["classe"] in _RECUSAS_SUDO:
            grupos.setdefault(f.dados["usuario"], []).append(f)
    eventos = []
    for usuario, fatos in grupos.items():
        r = _rajada(fatos, janela, LIMIAR_SUDO)
        if r is None:
            continue
        eventos.append(_evento("DAC-06", agora, {"tipo": "usuario", "nome": usuario},
                               {"usuario": usuario, "recusas": r.quantidade, "janela_s": janela},
                               _juntar(fatos, "comando"), fatos))
    return _ordenar(eventos)


def _conta_de_servico(nome: str, conta, usuarios_web) -> bool:
    if nome in usuarios_web:
        return True
    if conta is None:
        return False
    return conta.dados["uid"] != 0 and (conta.dados["de_sistema"] or not conta.dados["shell_de_login"])


def detectar_dac_07(foto, cfg, agora, ctx) -> list:
    if not foto.coletado("sessao"):
        return []
    usuarios_web = set(cfg["web"]["usuarios_web"])
    if not foto.coletado("usuario") and not usuarios_web:
        return []
    eventos = []
    for s in foto.de("sessao"):
        d = s.dados
        if not d["remota"] or d["uid"] == 0 or d["usuario"] == "root":
            continue  # sessão de root nunca é tratada como conta de serviço
        conta = foto.um("usuario", d["usuario"])
        if not _conta_de_servico(d["usuario"], conta, usuarios_web):
            continue
        resumo = {"sessao": d["id"], "usuario": d["usuario"], "uid": d["uid"]}
        if d["ip_origem"]:
            resumo["ip_origem"] = d["ip_origem"]
        if d["servico"]:
            resumo["servico"] = d["servico"]
        refs = (s,) if conta is None else (s, conta)
        eventos.append(_evento("DAC-07", agora, {"tipo": "usuario", "nome": d["usuario"], "detalhe": d["id"]},
                               resumo, fatos=refs))
    return _ordenar(eventos)


DETECTORES = {
    "DAC-01": detectar_dac_01,
    "DAC-02": detectar_dac_02,
    "DAC-03": detectar_dac_03,
    "DAC-04": detectar_dac_04,
    "DAC-05": detectar_dac_05,
    "DAC-06": detectar_dac_06,
    "DAC-07": detectar_dac_07,
}
