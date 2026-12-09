"""Adaptador da lista Spamhaus DROP (`drop_v4.json` e `drop_v6.json`, uma linha JSON por rede).

Baixa no máximo uma vez a cada `reputacao.idade_max_h` e guarda as redes validadas em
`memoria` (`v4`, `v6`, `baixado_em`), que `acoes/firewall.py` lê para montar os conjuntos
`reputacao4` e `reputacao6`. Lista envenenada não pode bloquear o dono: rede larga demais ou
que toque loopback, rede privada ou IP de administrador é recusada. Download vazio, pequeno
demais ou com erro mantém a lista antiga.
"""
from __future__ import annotations

import ipaddress
import json

from guardiao import higiene, tempo
from guardiao.coletores.comum import Coleta
from guardiao.rede import RedeErro

TIPOS = ("reputacao",)
MIN_REDES = 10
MAX_REDES = 100000
REPETIR_FALHA_S = 3600
_MAIS_LARGO = {4: 8, 6: 16}
_PROIBIDAS = tuple(ipaddress.ip_network(r) for r in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
    "192.168.0.0/16", "::/128", "::1/128", "fc00::/7", "fe80::/10"))


# -- analisador (puro) ----------------------------------------------------------
def _protegidas(admins) -> tuple:
    redes = list(_PROIBIDAS)
    for a in admins or ():
        canon = higiene.rede_canonica(a, estrita=False)
        if canon:
            redes.append(ipaddress.ip_network(canon))
    return tuple(redes)


def _analisar_lista(texto: str, versao: int, protegidas=_PROIBIDAS) -> list:
    """NDJSON da Spamhaus -> redes canônicas ordenadas da `versao` pedida (4 ou 6).

    Linha sem `cidr` (metadados), malformada, de outra versão, larga demais ou que toque rede
    protegida é ignorada.
    """
    redes = set()
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha:
            continue
        try:
            item = json.loads(linha)
        except ValueError:
            continue
        if not isinstance(item, dict) or not isinstance(item.get("cidr"), str):
            continue
        canon = higiene.rede_canonica(item["cidr"])
        if canon is None:
            continue
        rede = ipaddress.ip_network(canon)
        if rede.version != versao or rede.prefixlen < _MAIS_LARGO[versao]:
            continue
        if any(rede.version == p.version and rede.overlaps(p) for p in protegidas):
            continue
        redes.add(rede)
    return [str(r) for r in sorted(redes)]


# -- coleta ---------------------------------------------------------------------
def _baixar(rede, rota: str, versao: int, protegidas) -> list:
    """Baixa e valida; levanta ValueError com motivo curto quando a lista não serve."""
    resposta = rede.pedir(rota)
    texto = resposta.corpo.decode("utf-8", errors="replace")
    redes = _analisar_lista(texto, versao, protegidas)
    if len(redes) < MIN_REDES:
        raise ValueError(f"{rota}: lista vazia ou pequena demais")
    if len(redes) > MAX_REDES:
        raise ValueError(f"{rota}: lista grande demais")
    return redes


def _vencida(instante, agora, limite_s: int) -> bool:
    lido = tempo.ler(instante) if isinstance(instante, str) else None
    return lido is None or tempo.idade(lido, agora) >= limite_s


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer("reputacao"):
        return c
    vazio = {"atualizada_em": None, "idade_h": None, "redes_v4": None, "redes_v6": None, "carregada": None}
    if not bool((cfg.get("adaptadores") or {}).get("reputacao", False)):
        c.fato("reputacao", "reputacao", {"estado": "desligado", **vazio})
        return c
    if rede is None:
        c.erro("reputacao", "rede indisponível")
        return c
    memoria = {} if memoria is None else memoria
    estado = "ok"
    try:
        idade_max_s = int((cfg.get("reputacao") or {}).get("idade_max_h", 72)) * 3600
        if _vencida(memoria.get("baixado_em"), agora, idade_max_s) and \
                _vencida(memoria.get("tentado_em"), agora, REPETIR_FALHA_S):
            memoria["tentado_em"] = tempo.iso(agora)
            protegidas = _protegidas((cfg.get("administradores") or {}).get("ips"))
            try:
                v4 = _baixar(rede, "spamhaus_v4", 4, protegidas)
                v6 = _baixar(rede, "spamhaus_v6", 6, protegidas)
            except RedeErro as e:
                estado = "erro"
                memoria["motivo"] = f"falha de rede: {e.tipo}"
            except ValueError as e:
                estado = "erro"
                memoria["motivo"] = higiene.limpar(str(e), 200)
            else:
                memoria.update({"v4": v4, "v6": v6, "baixado_em": tempo.iso(agora)})
                memoria.pop("motivo", None)
        elif memoria.get("motivo"):
            estado = "erro"
        baixado = tempo.ler(memoria.get("baixado_em")) if isinstance(memoria.get("baixado_em"), str) else None
        v4, v6 = memoria.get("v4"), memoria.get("v6")
        dados = {
            "estado": estado if baixado is not None else "erro",
            "atualizada_em": tempo.iso(baixado) if baixado else None,
            "idade_h": tempo.idade(baixado, agora) // 3600 if baixado else None,
            "redes_v4": len(v4) if isinstance(v4, list) else None,
            "redes_v6": len(v6) if isinstance(v6, list) else None,
            "carregada": None,
        }
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        c.erro("reputacao", "lista de reputação ilegível")
        return c
    c.fato("reputacao", "reputacao", dados)
    return c
