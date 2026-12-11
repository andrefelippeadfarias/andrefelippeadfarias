"""Adaptador da lista Spamhaus DROP (`drop_v4.json` e `drop_v6.json`, uma linha JSON por rede).

Baixa no máximo uma vez a cada `reputacao.idade_max_h` e guarda as redes validadas em
`memoria` (`v4`, `v6`, `baixado_em`), que `acoes/firewall.py` lê para montar os conjuntos
`reputacao4` e `reputacao6`. Lista envenenada não pode bloquear o dono nem derrubar o site:
lista que toque rede de infraestrutura (privada, loopback, metadados, Telegram, NAT64, 6to4,
CDN conhecida ou de `web.cdn_redes`) é recusada inteira; linha larga demais ou que toque
administrador ou destino essencial é pulada. Download vazio, pequeno demais, recusado ou com
erro mantém a lista antiga.
"""
from __future__ import annotations

import ipaddress
import json

from guardiao import higiene, politica, tempo
from guardiao.coletores.comum import Coleta
from guardiao.rede import RedeErro

TIPOS = ("reputacao",)
MIN_REDES = 10
MAX_REDES = 100000
REPETIR_FALHA_S = 3600
_MAIS_LARGO = {4: 10, 6: 24}
_PROIBIDAS = tuple(ipaddress.ip_network(r) for r in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
    "192.168.0.0/16", "::/128", "::1/128", "fc00::/7", "fe80::/10"))

# Faixas públicas da Cloudflare. Lista fixa: envelhece; outras CDNs entram por web.cdn_redes.
CDN_CONHECIDAS = tuple(ipaddress.ip_network(r) for r in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
    "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
    "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32",
    "2a06:98c0::/29", "2c0f:f248::/32"))
_TRADUCAO = tuple(ipaddress.ip_network(r) for r in ("64:ff9b::/96", "2002::/16"))  # NAT64 e 6to4
_INFRA = _PROIBIDAS + politica.TELEGRAM + politica.METADADOS + _TRADUCAO + CDN_CONHECIDAS


# -- analisador (puro) ----------------------------------------------------------
def _redes(itens) -> tuple:
    """Textos de IP ou prefixo -> redes; item inválido é ignorado."""
    redes = []
    for item in itens or ():
        canon = higiene.rede_canonica(item, estrita=False)
        if canon:
            redes.append(ipaddress.ip_network(canon))
    return tuple(redes)


def _protegidas(admins) -> tuple:
    return _redes(admins)


def _protegidas_do_config(cfg) -> tuple:
    """Administradores e destinos essenciais (gateway, dns, extras) do config."""
    essenciais = cfg.get("essenciais") or {}
    itens = list((cfg.get("administradores") or {}).get("ips") or ())
    for chave in ("gateway", "dns", "extras"):
        itens += list(essenciais.get(chave) or ())
    return _redes(itens)


def _infra(cfg) -> tuple:
    """Redes que nenhuma lista de reputação pode tocar: as fixas e as de `web.cdn_redes`."""
    return _INFRA + _redes((cfg.get("web") or {}).get("cdn_redes"))


def _toca(rede, redes) -> bool:
    return any(rede.version == r.version and rede.overlaps(r) for r in redes)


def _rede_da_linha(texto: str):
    """Rede canônica da linha; prefixo largo que cobre os IPv4 mapeados (ex.: `::/0`) volta cru,
    para ainda ser conferido contra a infraestrutura. Texto inválido -> None."""
    canon = higiene.rede_canonica(texto)
    if canon is not None:
        return ipaddress.ip_network(canon)
    if "%" in texto:
        return None  # zona IPv6: o texto depois do `%` é livre
    try:
        return ipaddress.ip_network(texto)
    except ValueError:
        return None


def _analisar_lista(texto: str, versao: int, protegidas=(), infra=_INFRA) -> list:
    """NDJSON da Spamhaus -> redes canônicas ordenadas da `versao` pedida (4 ou 6).

    Linha sem `cidr` (metadados), malformada ou de outra versão é ignorada. Para cada linha
    válida, nesta ordem: se toca rede de `infra`, a lista inteira é recusada (ValueError) —
    lista de verdade nunca traz rede privada, Telegram ou CDN; se é mais larga que
    `_MAIS_LARGO`, é pulada; se toca rede de `protegidas` (administradores e essenciais), é
    pulada; senão entra.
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
        rede = _rede_da_linha(item["cidr"])
        if rede is None:
            continue
        if rede.version != versao:
            continue
        if _toca(rede, infra):
            raise ValueError("lista toca rede de infraestrutura")
        if rede.prefixlen < _MAIS_LARGO[versao] or _toca(rede, protegidas):
            continue
        redes.add(rede)
    return [str(r) for r in sorted(redes)]


# -- coleta ---------------------------------------------------------------------
def _baixar(rede, rota: str, versao: int, protegidas, infra=_INFRA) -> list:
    """Baixa e valida; levanta ValueError com motivo curto quando a lista não serve."""
    resposta = rede.pedir(rota)
    texto = resposta.corpo.decode("utf-8", errors="replace")
    try:
        redes = _analisar_lista(texto, versao, protegidas, infra)
    except ValueError as e:
        raise ValueError(f"{rota}: {e}") from None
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
            protegidas, infra = _protegidas_do_config(cfg), _infra(cfg)
            try:
                v4 = _baixar(rede, "spamhaus_v4", 4, protegidas, infra)
                v6 = _baixar(rede, "spamhaus_v6", 6, protegidas, infra)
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
