"""Memória do vigia entre ciclos: monta o Contexto dos detectores e tira os eventos repetidos.

`memoria_vigia` é um dict JSON simples que quem chama persiste, com as chaves
`anterior`, `historico`, `ips_admin`, `boot_id`, `emitidos` e `lenta`. Só entra nele texto seguro
(fatos sem campos hostis, impressões, instantes ISO, IPs na forma canônica).
"""
from __future__ import annotations

from guardiao import higiene, modelos, tempo
from guardiao.vigia.contexto import Contexto

SILENCIO_S = 3600
SILENCIO_CRITICO_S = 900
MAX_HISTORICO = 5000
FOLGA_S = 60
RECENTES_S = 3600          # eventos emitidos que o DIA-10 enxerga
LENTA_MAX_IPS = 2048       # por alvo e por hora; os seguintes são ignorados
LENTA_MAX_HORAS = 24       # horas guardadas da pulverização lenta (DIA-09)
LENTA_ALVOS = ("ssh", "wp")
_MAX_TENTATIVAS = 10 ** 6
# situações que duram dias: o mesmo evento só volta depois deste silêncio (segundos)
SILENCIO_POR_DETECTOR = {"DIA-01": 6 * 3600, "DIA-03": 24 * 3600, "DIA-05": 24 * 3600, "DIA-06": 24 * 3600,
                         "DIA-08": 24 * 3600, "DIA-09": 24 * 3600}


def conta_na_lenta(fato) -> bool:
    """Falha de SSH que entra na conta da pulverização lenta (DIA-09): senha errada em conta que existe e não é root.

    O campo `usuario` é hostil: só é lido para comparar, nunca guardado.
    """
    dados = fato.dados
    return (dados.get("classe") == "senha_errada" and dados.get("usuario_existe") is True
            and dados.get("usuario") != "root")


def senha_desligada(foto, ctx=None) -> bool:
    """True só quando se sabe que o sshd recusa entrada por senha (passwordauthentication no)."""
    if foto.coletado("sshd_opcao"):
        for f in foto.de("sshd_opcao"):
            if f.chave == "passwordauthentication":
                return f.dados.get("valor") == "no"
        return False
    antes = ctx.antes("sshd_opcao", "passwordauthentication") if ctx is not None else None
    return isinstance(antes, dict) and antes.get("valor") == "no"


def _silencio(detector, gravidade) -> int:
    if isinstance(detector, str) and detector in SILENCIO_POR_DETECTOR:
        return SILENCIO_POR_DETECTOR[detector]
    return SILENCIO_CRITICO_S if gravidade == "critica" else SILENCIO_S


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
    memoria_vigia["lenta"] = _lenta_limpa(memoria_vigia.get("lenta"))
    return memoria_vigia


def _hora_de(chave):
    """Início da hora "AAAA-MM-DDTHH" (UTC), ou None se a chave não é uma hora válida."""
    if not isinstance(chave, str) or len(chave) != 13:
        return None
    texto = chave + ":00:00Z"
    return tempo.ler(texto) if tempo.valido(texto) else None


def _lenta_limpa(lenta) -> dict:
    """Cópia só com horas válidas, IPs canônicos e contagens inteiras positivas; lixo vira vazio."""
    saida = {}
    if not isinstance(lenta, dict):
        return saida
    for hora in sorted(lenta)[-LENTA_MAX_HORAS * 2:]:
        alvos = lenta[hora]
        if _hora_de(hora) is None or not isinstance(alvos, dict):
            continue
        limpo = {}
        for alvo in LENTA_ALVOS:
            ips = alvos.get(alvo)
            contagem = {}
            if isinstance(ips, dict):
                for ip, n in ips.items():
                    if len(contagem) >= LENTA_MAX_IPS:
                        break
                    if (higiene.ip_canonico(ip) == ip and isinstance(n, int) and not isinstance(n, bool)
                            and 0 < n <= _MAX_TENTATIVAS):
                        contagem[ip] = n
            limpo[alvo] = contagem
        saida[hora] = limpo
    return saida


def _somar_lenta(lenta: dict, alvo: str, quando, ip) -> None:
    instante = tempo.ler(quando)
    ip = higiene.ip_canonico(ip)
    if instante is None or ip is None:
        return
    hora = tempo.iso(instante)[:13]
    contagem = lenta.setdefault(hora, {a: {} for a in LENTA_ALVOS})[alvo]
    if ip in contagem:
        contagem[ip] = min(contagem[ip] + 1, _MAX_TENTATIVAS)
    elif len(contagem) < LENTA_MAX_IPS:
        contagem[ip] = 1


def _recentes(emitidos, agora) -> tuple:
    """Eventos emitidos há no máximo RECENTES_S, do mais antigo ao mais novo. Registro sem detector é ignorado."""
    saida = []
    for reg in (emitidos.values() if isinstance(emitidos, dict) else ()):
        if not isinstance(reg, dict):
            continue
        detector, quando, gravidade = reg.get("detector"), reg.get("quando"), reg.get("gravidade")
        if not isinstance(detector, str) or not detector or gravidade not in modelos.GRAVIDADES:
            continue
        idade = _idade(quando, agora)
        if idade is not None and idade <= RECENTES_S:
            saida.append({"detector": detector, "quando": quando, "gravidade": gravidade})
    saida.sort(key=lambda r: (r["quando"], r["detector"]))
    return tuple(saida)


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
                    memoria={"ips_admin": _ips_validos(ips, cfg, agora), "boot_id": boot_id,
                             "recentes": _recentes(memoria.get("emitidos"), agora),
                             "lenta": _lenta_limpa(memoria.get("lenta"))})


def avancar(memoria_vigia: dict, foto, cfg, agora) -> None:
    """Guarda o estado deste ciclo, acrescenta os eventos ao histórico e aprende IPs de administrador."""
    mem = _preparar(memoria_vigia)
    for tipo, fatos in foto.fatos.items():
        natureza = modelos.tipo_de_fato(tipo)["natureza"]
        if natureza == "estado":
            mem["anterior"][tipo] = {f.chave: modelos.descongelar(f.sem_hostis().dados) for f in fatos}
    vistos = {(h.get("tipo"), h.get("chave")) for h in mem["historico"] if isinstance(h, dict)}
    pula_ssh = senha_desligada(foto, Contexto(base={}, anterior=mem["anterior"], historico=(), memoria={}))
    for tipo in sorted(foto.fatos):
        if modelos.tipo_de_fato(tipo)["natureza"] != "evento":
            continue
        for f in foto.de(tipo):
            if (tipo, f.chave) in vistos:
                continue
            vistos.add((tipo, f.chave))
            if tipo == "ssh_falha" and not pula_ssh and conta_na_lenta(f):
                _somar_lenta(mem["lenta"], "ssh", f.quando, f.dados.get("ip"))
            elif tipo == "web_total":
                for ip in f.dados.get("wp_login_ips") or ():
                    _somar_lenta(mem["lenta"], "wp", f.quando, ip)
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
    for hora in list(mem["lenta"]):
        inicio = _hora_de(hora)
        if inicio is None or tempo.idade(inicio, agora) > LENTA_MAX_HORAS * 3600:
            del mem["lenta"][hora]


def filtrar(eventos, memoria_vigia: dict, cfg, agora) -> list:
    """Tira o evento já emitido dentro do silêncio (a não ser que a gravidade tenha subido) e registra os que passam."""
    mem = _preparar(memoria_vigia)
    emitidos = mem["emitidos"]
    for marca in list(emitidos):
        reg = emitidos[marca]
        idade = _idade(reg.get("quando"), agora) if isinstance(reg, dict) else None
        limite = _silencio(reg.get("detector"), None) if isinstance(reg, dict) else SILENCIO_S
        if idade is None or idade >= limite:
            del emitidos[marca]
    saida = []
    agora_iso = tempo.iso(agora)
    for e in eventos:
        ordem = modelos.GRAVIDADES.index(e.gravidade)
        reg = emitidos.get(e.impressao)
        if reg is not None:
            silencio = _silencio(reg.get("detector"), e.gravidade)
            anterior = reg.get("gravidade")
            subiu = anterior not in modelos.GRAVIDADES or ordem > modelos.GRAVIDADES.index(anterior)
            if not subiu and _idade(reg["quando"], agora) < silencio:
                continue
        emitidos[e.impressao] = {"quando": agora_iso, "gravidade": e.gravidade, "detector": e.detector}
        saida.append(e)
    return saida
