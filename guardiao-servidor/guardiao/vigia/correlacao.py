"""Memória do vigia entre ciclos: monta o Contexto dos detectores e tira os eventos repetidos.

`memoria_vigia` é um dict JSON simples que quem chama persiste, com as chaves
`anterior`, `historico`, `ips_admin`, `boot_id` e `emitidos`. Só entra nele texto seguro
(fatos sem campos hostis, impressões, instantes ISO).
"""
from __future__ import annotations

from guardiao import modelos, tempo
from guardiao.vigia.contexto import Contexto

SILENCIO_S = 3600
SILENCIO_CRITICO_S = 900
MAX_HISTORICO = 5000
FOLGA_S = 60


def _preparar(memoria_vigia: dict) -> dict:
    if not isinstance(memoria_vigia.get("anterior"), dict):
        memoria_vigia["anterior"] = {}
    if not isinstance(memoria_vigia.get("historico"), list):
        memoria_vigia["historico"] = []
    if not isinstance(memoria_vigia.get("ips_admin"), dict):
        memoria_vigia["ips_admin"] = {}
    if not isinstance(memoria_vigia.get("boot_id"), str):
        memoria_vigia["boot_id"] = ""
    if not isinstance(memoria_vigia.get("emitidos"), dict):
        memoria_vigia["emitidos"] = {}
    return memoria_vigia


def _idade(quando, agora):
    """Segundos desde `quando`; None se o instante não é legível."""
    instante = tempo.ler(quando)
    return None if instante is None else tempo.idade(instante, agora)


def _ips_validos(ips_admin: dict, cfg, agora) -> dict:
    limite = cfg["administradores"]["validade_aprendido_dias"] * 86400
    saida = {}
    for ip, quando in ips_admin.items():
        idade = _idade(quando, agora)
        if isinstance(ip, str) and idade is not None and idade <= limite:
            saida[ip] = quando
    return saida


def _janela(cfg) -> int:
    return max(cfg["ssh"]["janela_s"], cfg["web"]["janela_s"]) + FOLGA_S


def montar_contexto(base, memoria_vigia, cfg, agora) -> Contexto:
    """Contexto de leitura para os detectores deste ciclo. `base` vem de linha_de_base.fatos_aprovados."""
    memoria = memoria_vigia if isinstance(memoria_vigia, dict) else {}
    anterior = memoria.get("anterior") if isinstance(memoria.get("anterior"), dict) else {}
    historico = []
    for item in memoria.get("historico") or ():
        try:
            historico.append(modelos.Fato(item["tipo"], item["chave"], item["dados"], item["quando"],
                                          item["fonte"], ()))
        except (KeyError, TypeError, modelos.ContratoInvalido):
            continue  # registro estragado na memória não derruba o vigia
    historico.sort(key=lambda f: f.quando)
    ips = memoria.get("ips_admin") if isinstance(memoria.get("ips_admin"), dict) else {}
    boot_id = memoria.get("boot_id") if isinstance(memoria.get("boot_id"), str) else ""
    return Contexto(base=base, anterior=anterior, historico=tuple(historico),
                    memoria={"ips_admin": _ips_validos(ips, cfg, agora), "boot_id": boot_id})


def avancar(memoria_vigia: dict, foto, cfg, agora) -> None:
    """Guarda o estado deste ciclo, acrescenta os eventos ao histórico e aprende IPs de administrador."""
    mem = _preparar(memoria_vigia)
    for tipo, fatos in foto.fatos.items():
        natureza = modelos.tipo_de_fato(tipo)["natureza"]
        if natureza == "estado":
            mem["anterior"][tipo] = {f.chave: modelos.descongelar(f.sem_hostis().dados) for f in fatos}
    vistos = {(h.get("tipo"), h.get("chave")) for h in mem["historico"] if isinstance(h, dict)}
    for tipo in sorted(foto.fatos):
        if modelos.tipo_de_fato(tipo)["natureza"] != "evento":
            continue
        for f in foto.de(tipo):
            if (tipo, f.chave) in vistos:
                continue
            vistos.add((tipo, f.chave))
            limpo = f.sem_hostis()
            mem["historico"].append({"tipo": tipo, "chave": f.chave, "dados": modelos.descongelar(limpo.dados),
                                     "quando": f.quando, "fonte": f.fonte})
    janela = _janela(cfg)
    guardados = []
    for h in mem["historico"]:
        idade = _idade(h.get("quando"), agora) if isinstance(h, dict) else None
        if idade is not None and idade <= janela:
            guardados.append(h)
    guardados.sort(key=lambda h: h["quando"])
    mem["historico"] = guardados[-MAX_HISTORICO:]
    adm = cfg["administradores"]
    if adm["aprender_por_chave"]:
        for f in foto.de("ssh_entrada"):
            if f.dados.get("metodo") == "chave" and f.dados.get("usuario") in adm["usuarios"]:
                ip = f.dados.get("ip")
                atual = tempo.ler(mem["ips_admin"].get(ip))
                if atual is None or tempo.ler(f.quando) > atual:
                    mem["ips_admin"][ip] = f.quando
    mem["ips_admin"] = _ips_validos(mem["ips_admin"], cfg, agora)
    mem["boot_id"] = foto.boot_id


def filtrar(eventos, memoria_vigia: dict, cfg, agora) -> list:
    """Tira o evento já emitido dentro do silêncio (a não ser que a gravidade tenha subido) e registra os que passam."""
    mem = _preparar(memoria_vigia)
    emitidos = mem["emitidos"]
    for marca in list(emitidos):
        reg = emitidos[marca]
        idade = _idade(reg.get("quando"), agora) if isinstance(reg, dict) else None
        if idade is None or idade >= SILENCIO_S:
            del emitidos[marca]
    saida = []
    agora_iso = tempo.iso(agora)
    for e in eventos:
        ordem = modelos.GRAVIDADES.index(e.gravidade)
        reg = emitidos.get(e.impressao)
        if reg is not None:
            silencio = SILENCIO_CRITICO_S if e.gravidade == "critica" else SILENCIO_S
            anterior = reg.get("gravidade")
            subiu = anterior not in modelos.GRAVIDADES or ordem > modelos.GRAVIDADES.index(anterior)
            if not subiu and _idade(reg["quando"], agora) < silencio:
                continue
        emitidos[e.impressao] = {"quando": agora_iso, "gravidade": e.gravidade}
        saida.append(e)
    return saida
