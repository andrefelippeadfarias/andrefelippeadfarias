"""O que está valendo agora, lido só do diário.

`vigentes(registros, agora)` é função pura sobre os registros (`amb.diario.ultimos(n)`): para
cada ação vale o último registro de resultado; é vigente se esse último é `feito` ou
`reaplicado` e o prazo, contado do primeiro `feito`, ainda não venceu. Um `soltar_tudo` feito
encerra as ações de rede anteriores; um `desbloquear_ip` feito encerra os bloqueios anteriores
daquele IP (em IPv6, do mesmo /64 quando o bloqueio é de entrada).
"""
from __future__ import annotations

import ipaddress

from guardiao import tempo

RESULTADOS = ("feito", "reaplicado", "desfeito", "expirado", "falhou", "divergente", "incerto")
ATIVOS = ("feito", "reaplicado")
DE_REDE = ("bloquear_ip", "bloquear_saida", "fechar_porta", "isolar_servidor")
# Sem volta e sem prazo: o efeito acontece uma vez e acaba.
NUNCA_VIGENTES = ("encerrar_processo", "encerrar_sessao", "alertar", "coletar_evidencias", "recriar_tabela",
                  "desbloquear_ip", "soltar_tudo")


def _ip(texto):
    if isinstance(texto, str) and "%" in texto:
        return None  # zona IPv6 é texto livre: não vira IP
    try:
        return ipaddress.ip_address(texto)
    except (TypeError, ValueError):
        return None


def _mesmo_ip(tipo: str, bloqueado, solto) -> bool:
    """O desbloqueio de `solto` alcança o bloqueio de `bloqueado`? Entrada IPv6 é pelo /64."""
    a, b = _ip(bloqueado), _ip(solto)
    if a is None or b is None or a.version != b.version:
        return False
    if tipo == "bloquear_ip" and a.version == 6:
        return ipaddress.ip_network(f"{a}/64", strict=False) == ipaddress.ip_network(f"{b}/64", strict=False)
    return a == b


def prazo_s(acao: dict):
    """Segundos de prazo da ação (`duracao` ou `minutos`), None se não tem; ValueError se inválido."""
    parametros = acao.get("parametros") or {}
    if not isinstance(parametros, dict):
        raise ValueError("parâmetros malformados")
    if "duracao" in parametros:
        return tempo.segundos(parametros["duracao"])
    if "minutos" in parametros:
        minutos = parametros["minutos"]
        if isinstance(minutos, bool) or not isinstance(minutos, int) or minutos < 1:
            raise ValueError("minutos inválidos")
        return minutos * 60
    return None


def vigentes(registros, agora) -> list:
    """Ações valendo em `agora`: `[{"acao", "feito_em", "expira_em", "restam_s"}]`, na ordem do primeiro feito.

    `restam_s` nunca passa do prazo da ação. Se `agora` é anterior ao primeiro `feito` (o relógio
    andou para trás, por exemplo depois de um reinício com o relógio atrasado), conta-se o prazo
    inteiro a partir de `agora`: `restam_s = prazo` e `expira_em = agora + prazo`.
    """
    ultimo: dict = {}
    primeiro_feito: dict = {}
    ultimo_ativo: dict = {}   # instante do último feito/reaplicado de cada ação
    acoes: dict = {}
    ordem: list = []
    soltas: list = []          # instantes de soltar_tudo feitos
    desbloqueios: list = []    # (instante, ip)
    for reg in registros or ():
        if not isinstance(reg, dict) or reg.get("registro") not in RESULTADOS:
            continue
        acao, ts = reg.get("acao"), tempo.ler(reg.get("ts"))
        if not isinstance(acao, dict) or ts is None or not isinstance(acao.get("id"), str) \
                or not isinstance(acao.get("tipo"), str):
            continue
        ident, tipo, registro = acao["id"], acao["tipo"], reg["registro"]
        if registro == "feito" and tipo == "soltar_tudo":
            soltas.append(ts)
        if registro == "feito" and tipo == "desbloquear_ip":
            desbloqueios.append((ts, (acao.get("alvo") or {}).get("ip") if isinstance(acao.get("alvo"), dict)
                                 else None))
        if tipo in NUNCA_VIGENTES:
            continue
        if ident not in acoes:
            ordem.append(ident)
        acoes[ident] = acao
        ultimo[ident] = registro
        if registro in ATIVOS:
            primeiro_feito.setdefault(ident, ts)
            ultimo_ativo[ident] = ts
    agora_ = tempo.ler(agora) if isinstance(agora, str) else agora
    itens = []
    for ident in ordem:
        if ultimo[ident] not in ATIVOS:
            continue
        acao, desde, ativo = acoes[ident], primeiro_feito[ident], ultimo_ativo[ident]
        tipo = acao["tipo"]
        if tipo in DE_REDE and any(s >= ativo for s in soltas):
            continue
        if tipo in ("bloquear_ip", "bloquear_saida"):
            ip = (acao.get("alvo") or {}).get("ip") if isinstance(acao.get("alvo"), dict) else None
            if any(t >= ativo and _mesmo_ip(tipo, ip, solto) for t, solto in desbloqueios):
                continue
        try:
            prazo = prazo_s(acao)
        except ValueError:
            continue
        if prazo is None:
            itens.append({"acao": acao, "feito_em": tempo.iso(desde), "expira_em": None, "restam_s": None})
            continue
        inicio = agora_ if agora_ < desde else desde   # relógio atrasado: o prazo recomeça de agora
        restam = min(tempo.restante(inicio, prazo, agora_), prazo)
        if restam > 0:
            itens.append({"acao": acao, "feito_em": tempo.iso(desde),
                          "expira_em": tempo.iso(tempo.expira(inicio, prazo)), "restam_s": restam})
    return itens


def de_rede(itens) -> list:
    """Só os itens de `vigentes` que vivem no firewall."""
    return [i for i in itens or () if isinstance(i, dict) and isinstance(i.get("acao"), dict)
            and i["acao"].get("tipo") in DE_REDE]
