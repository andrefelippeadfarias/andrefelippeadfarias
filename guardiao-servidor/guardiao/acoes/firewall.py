"""Ações de rede no `table inet guardiao` do nftables (Anexo A, corrigido por fatos-verificados §1 e §4).

Nada fora de `inet guardiao` é tocado; nada é persistido no sistema: a fonte da verdade é o
diário, e `recriar_tabela` remonta tudo com o tempo que resta. Todo script passa pelo
`validar_script` (gramática fechada de linhas) antes de chegar ao `nft -f -`.
"""
from __future__ import annotations

import ipaddress
import json
import re

from guardiao import higiene, politica, principal, tempo
from guardiao.acoes import vigentes as vig
from guardiao.coletores import rede_local
from guardiao.coletores.firewall import tabela_ausente
from guardiao.sistema import EfeitoNegado

MAX_SCRIPT = 1024 * 1024
LIDOS_DO_DIARIO = 20000  # o mesmo do executor: bloqueios de 7 dias sob ataque
TETO_S = tempo.TETO_S
# Prefixo mais largo aceito num conjunto de intervalos: nunca "o mundo inteiro".
PREFIXO_MINIMO = {4: 8, 6: 16}

# conjunto -> o que cabe nele: 4/6 (família de IP), "porta" ou "proto"
CONJUNTOS = {
    "admins4": 4, "admins6": 6, "essenciais4": 4, "essenciais6": 6, "portas_ssh": "porta",
    "banidos4": 4, "banidos6": 6, "saida4": 4, "saida6": 6, "portas_tcp": "porta", "portas_udp": "porta",
    "isolamento": "proto", "reputacao4": 4, "reputacao6": 6,
}
INTERVALOS = ("admins4", "admins6", "essenciais4", "essenciais6", "reputacao4", "reputacao6")
COM_PRAZO = ("banidos4", "banidos6", "saida4", "saida6", "portas_tcp", "portas_udp", "isolamento")

_TABELA = """table inet guardiao {
  set admins4 { type ipv4_addr; flags interval; }
  set admins6 { type ipv6_addr; flags interval; }
  set essenciais4 { type ipv4_addr; flags interval; }
  set essenciais6 { type ipv6_addr; flags interval; }
  set portas_ssh { type inet_service; }
  set banidos4 { type ipv4_addr; flags timeout; size 65536; }
  set banidos6 { type ipv6_addr; flags timeout; size 65536; }
  set saida4 { type ipv4_addr; flags timeout; size 4096; }
  set saida6 { type ipv6_addr; flags timeout; size 4096; }
  set portas_tcp { type inet_service; flags timeout; size 256; }
  set portas_udp { type inet_service; flags timeout; size 256; }
  set isolamento { type nf_proto; flags timeout; }
  set reputacao4 { type ipv4_addr; flags interval; }
  set reputacao6 { type ipv6_addr; flags interval; }
  chain entrada { type filter hook prerouting priority -150; policy accept;
    iif lo accept
    fib daddr type local tcp dport 11434 counter drop
    ip saddr @admins4 accept
    ip6 saddr @admins6 accept
    ip daddr @saida4 counter drop
    ip6 daddr @saida6 counter drop
    ct direction reply accept
    ip saddr @reputacao4 counter drop
    ip6 saddr @reputacao6 counter drop
    ip saddr @banidos4 counter drop
    ip6 saddr & ffff:ffff:ffff:ffff:: @banidos6 counter drop
    fib daddr type local tcp dport @portas_ssh accept
    fib daddr type local tcp dport @portas_tcp counter drop
    fib daddr type local udp dport @portas_udp counter drop
    meta nfproto @isolamento meta l4proto != ipv6-icmp counter drop
  }
  chain saida { type filter hook output priority 0; policy accept;
    oif lo tcp dport 11434 meta skuid != @UIDS@ counter reject with tcp reset
    oif lo accept
    ip daddr @admins4 accept
    ip6 daddr @admins6 accept
    ip daddr @saida4 counter drop
    ip6 daddr @saida6 counter drop
    meta nfproto @isolamento ct direction original ip daddr @essenciais4 accept
    meta nfproto @isolamento ct direction original ip6 daddr @essenciais6 accept
    meta nfproto @isolamento ct direction original meta l4proto != ipv6-icmp counter drop
  }
}"""

_ELEMENTO = re.compile(r"(add|delete) element inet guardiao ([a-z0-9_]{1,20}) \{ ([0-9A-Za-z:./]{1,64})"
                       r"(?: timeout ([1-9][0-9]{0,5})s)? \}")
_FLUSH = re.compile(r"flush set inet guardiao ([a-z0-9_]{1,20})")
UID_MAX = 65533
_ABERTURA = ("add table inet guardiao", "delete table inet guardiao")


# -- a tabela -----------------------------------------------------------------------------
def tabela(cfg) -> str:
    """O texto constante da tabela para este config (sem elementos)."""
    return _TABELA.replace("@UIDS@", _conjunto_uids(cfg["ollama"]))


def _uid_ok(uid) -> bool:
    return isinstance(uid, int) and not isinstance(uid, bool) and 1 <= uid <= UID_MAX


def _conjunto_uids(ollama) -> str:
    """root, a conta do Ollama e as extras, crescente e sem repetição: "0" ou "{ 0, 998, 1000 }"."""
    extras = ollama.get("uids_extras") or ()
    candidatos = [ollama.get("uid"), *(extras if isinstance(extras, (list, tuple)) else ())]
    uids = sorted({0, *(u for u in candidatos if _uid_ok(u))})
    return "0" if len(uids) == 1 else "{ " + ", ".join(str(u) for u in uids) + " }"


def _canonico(conjunto: str, elemento: str):
    """Elemento na forma canônica que o validador aceita para o conjunto, ou None."""
    tipo = CONJUNTOS.get(conjunto)
    if not isinstance(elemento, str) or tipo is None or "%" in elemento:
        return None  # zona IPv6 (`%texto`) nunca entra no nft
    if tipo == "proto":
        return elemento if elemento in ("ipv4", "ipv6") else None
    if tipo == "porta":
        return elemento if elemento.isdigit() and str(int(elemento)) == elemento and 1 <= int(elemento) <= 65535 \
            else None
    try:
        if "/" in elemento:
            if conjunto not in INTERVALOS:
                return None
            rede = ipaddress.ip_network(elemento, strict=True)
            if rede.version != tipo or rede.prefixlen < PREFIXO_MINIMO[tipo]:
                return None
            return str(rede) if rede.prefixlen < rede.max_prefixlen else str(rede.network_address)
        ip = ipaddress.ip_address(elemento)
    except ValueError:
        return None
    if ip.version != tipo or ip.is_unspecified:
        return None
    if conjunto == "banidos6" and ipaddress.ip_network(f"{ip}/64", strict=False).network_address != ip:
        return None  # a regra mascara a origem no /64: só o endereço de rede casa
    return str(ip)


def linha_bloqueio(conjunto: str, elemento: str, duracao_nft: str | None = None) -> str:
    """`add element` de um elemento (com `timeout Ns` nos conjuntos com prazo)."""
    if _canonico(conjunto, elemento) != elemento:
        raise ValueError("elemento fora do conjunto")
    if (conjunto in COM_PRAZO) != (duracao_nft is not None):
        raise ValueError("prazo obrigatório só nos conjuntos com prazo")
    prazo = ""
    if duracao_nft is not None:
        n = duracao_nft[:-1] if isinstance(duracao_nft, str) and duracao_nft.endswith("s") else ""
        if not (n.isdigit() and str(int(n)) == n and 1 <= int(n) <= TETO_S):
            raise ValueError("prazo fora de 1 a 604800 segundos")
        prazo = f" timeout {n}s"
    return f"add element inet guardiao {conjunto} {{ {elemento}{prazo} }}"


def linha_remocao(conjunto: str, elemento: str) -> str:
    if _canonico(conjunto, elemento) != elemento:
        raise ValueError("elemento fora do conjunto")
    return f"delete element inet guardiao {conjunto} {{ {elemento} }}"


def elemento_ip(base: str, ip: str) -> tuple:
    """(conjunto, elemento) para bloquear `ip` em `banidos` ou `saida`. Entrada IPv6: o /64."""
    endereco = ipaddress.ip_address(ip)
    if endereco.version == 6 and base == "banidos":
        endereco = ipaddress.ip_network(f"{endereco}/64", strict=False).network_address
    return f"{base}{endereco.version}", str(endereco)


def _redes(textos, versao: int) -> list:
    """Redes válidas da família, juntas sem sobreposição (o nft recusa intervalos que se cruzam)."""
    redes = []
    for texto in textos or ():
        if "%" in str(texto):
            continue  # zona IPv6: o texto depois do `%` é livre
        try:
            rede = ipaddress.ip_network(str(texto).strip(), strict=False)
        except ValueError:
            continue
        if rede.version == versao and rede.prefixlen >= PREFIXO_MINIMO[versao] \
                and not (rede.prefixlen == rede.max_prefixlen and rede.network_address.is_unspecified):
            redes.append(rede)
    return [str(r) if r.prefixlen < r.max_prefixlen else str(r.network_address)
            for r in ipaddress.collapse_addresses(redes)]


def _elementos_da_acao(acao: dict) -> list:
    """[(conjunto, elemento)] que a ação de rede ocupa."""
    tipo, alvo = acao.get("tipo"), acao.get("alvo") or {}
    if tipo == "bloquear_ip":
        return [elemento_ip("banidos", alvo["ip"])]
    if tipo == "bloquear_saida":
        return [elemento_ip("saida", alvo["ip"])]
    if tipo == "fechar_porta":
        return [(f"portas_{alvo['proto']}", str(int(alvo["porta"])))]
    if tipo == "isolar_servidor":
        return [("isolamento", "ipv4"), ("isolamento", "ipv6")]
    raise ValueError("não é ação de rede")


def teto_isolamento_s(cfg, segundos: int) -> int:
    """Segundos de isolamento permitidos: no máximo 1 hora e no máximo `isolamento.max_min` do config."""
    teto = int((cfg.get("isolamento") or {}).get("max_min") or 60)
    return min(segundos, teto * 60, 3600)


def _limite_s(cfg, acao: dict):
    """Maior tempo que a ação pode ter no kernel (prazo original e tetos), None se não tem prazo."""
    prazo = vig.prazo_s(acao)
    if prazo is None:
        return None
    if acao.get("tipo") == "isolar_servidor":
        prazo = teto_isolamento_s(cfg, prazo)
    return min(prazo, TETO_S)


def script_da_tabela(cfg, admins, essenciais, vigentes_de_rede, reputacao, agora) -> str:
    """A transação de partida: `add table; delete table; table {…}` e os elementos com o tempo restante."""
    linhas = list(_ABERTURA) + [tabela(cfg)]
    for versao in (4, 6):
        linhas += [linha_bloqueio(f"admins{versao}", e) for e in _redes(admins, versao)]
        linhas += [linha_bloqueio(f"essenciais{versao}", e) for e in _redes(essenciais, versao)]
    linhas += [linha_bloqueio("portas_ssh", str(p)) for p in sorted(set(cfg["ssh"]["portas"]))]
    reputacao = reputacao if isinstance(reputacao, dict) else {}
    for versao in (4, 6):
        lista = reputacao.get(f"v{versao}")
        linhas += [linha_bloqueio(f"reputacao{versao}", e)
                   for e in _redes(lista if isinstance(lista, list) else [], versao)]
    prazos: dict = {}
    for item in vigentes_de_rede or ():
        try:
            limite = _limite_s(cfg, item["acao"])
            if limite is None:
                continue
            restam = min(tempo.epoch(item["expira_em"]) - tempo.epoch(agora), limite)
            for par in _elementos_da_acao(item["acao"]):
                if _canonico(*par) == par[1]:
                    prazos[par] = max(prazos.get(par, 0), min(restam, TETO_S))
        except (KeyError, TypeError, ValueError):
            continue
    linhas += [linha_bloqueio(c, e, tempo.nft_restante(s)) for (c, e), s in prazos.items() if s > 0]
    return "\n".join(linhas) + "\n"


# -- o validador ------------------------------------------------------------------------
def _linha_ok(linha: str) -> bool:
    achou = _ELEMENTO.fullmatch(linha)
    if achou:
        verbo, conjunto, elemento, prazo = achou.groups()
        if conjunto not in CONJUNTOS or _canonico(conjunto, elemento) != elemento:
            return False
        if verbo == "delete":
            return prazo is None
        if conjunto in COM_PRAZO:
            return prazo is not None and 1 <= int(prazo) <= TETO_S
        return prazo is None
    flush = _FLUSH.fullmatch(linha)
    return bool(flush) and flush.group(1) in COM_PRAZO


def validar_script(texto, cfg=None) -> bool:
    """Gramática fechada. Sem `cfg`, a transação da tabela é recusada (só linhas de elemento)."""
    try:
        if not isinstance(texto, str) or not texto or len(texto.encode("utf-8")) > MAX_SCRIPT:
            return False
        if any((ord(c) < 32 and c != "\n") or ord(c) > 126 for c in texto):
            return False
        linhas = texto[:-1].split("\n") if texto.endswith("\n") else texto.split("\n")
        inicio = 0
        if linhas[:2] == list(_ABERTURA):
            if cfg is None or "}" not in linhas:
                return False
            fim = linhas.index("}")
            if "\n".join(linhas[2:fim + 1]) != tabela(cfg):
                return False
            inicio = fim + 1
        return all(_linha_ok(linha) for linha in linhas[inicio:])
    except Exception:  # noqa: BLE001 - validador nunca levanta: dúvida é recusa
        return False


def validador_para(cfg):
    """Validador com a tabela-modelo deste config."""
    def validar(texto) -> bool:
        return validar_script(texto, cfg)
    return validar


def validadores(cfg) -> dict:
    v = validador_para(cfg)
    return {"nft_aplicar": v, "nft_desfazer": v}


VALIDADORES = {"nft_aplicar": validar_script, "nft_desfazer": validar_script}


# -- execução ---------------------------------------------------------------------------
def _registrar(amb, registro: str, acao, motivo: str = "", depois=None) -> str:
    amb.diario.registrar(registro, acao=acao.para_dict(), motivo=motivo, depois=depois)
    return registro


def _falha_do_nft(saida) -> str:
    """Motivo curto e seguro: nunca a saída do nft, só o código."""
    if saida.ausente:
        return "nft ausente"
    if saida.esgotou:
        return "nft esgotou o tempo"
    return f"nft recusou o script (código {saida.codigo})"


def _leitura(conjunto: str, elemento: str) -> tuple:
    if conjunto == "isolamento":
        return "nft_elemento_protocolo", {"protocolo": elemento}
    if CONJUNTOS[conjunto] == "porta":
        return "nft_elemento_porta", {"conjunto": conjunto, "porta": int(elemento)}
    return "nft_elemento_ip", {"conjunto": conjunto, "ip": elemento}


def _presenca(amb, pares) -> dict | None:
    """{par: presente} lido pelo Leitor; None se alguma leitura não deu resposta clara."""
    achados = {}
    for conjunto, elemento in pares:
        nome, args = _leitura(conjunto, elemento)
        s = amb.leitor.rodar(nome, **args)
        if not s.ok or s.codigo not in (0, 1):
            return None
        achados[(conjunto, elemento)] = s.codigo == 0
    return achados


def _aplicar_elementos(amb, acao, pares, segundos: int) -> str:
    """Escalada (`delete`+`add`); se a transação cair (elemento ausente), só o `add`; depois confere."""
    amb.diario.registrar("intencao", acao=acao.para_dict())
    prazo = tempo.nft_restante(segundos)
    adicoes = [linha_bloqueio(c, e, prazo) for c, e in pares]
    escalada = "\n".join([linha_remocao(c, e) for c, e in pares] + adicoes) + "\n"
    try:
        efeitos = principal.efeitos_do_modo(amb, validadores(amb.cfg))
        s = efeitos.rodar("nft_aplicar", entrada=escalada)
        if not s.ok and not s.ausente and not s.esgotou:
            s = efeitos.rodar("nft_aplicar", entrada="\n".join(adicoes) + "\n")
    except EfeitoNegado as e:
        return _registrar(amb, "faria", acao, e.motivo[:200])
    if not s.ok:
        return _registrar(amb, "falhou", acao, _falha_do_nft(s))
    achados = _presenca(amb, pares)
    depois = {"elementos": [f"{c} {e}" for c, e in pares], "timeout_s": segundos}
    if achados is None:
        return _registrar(amb, "incerto", acao, "não deu para conferir no nft", depois)
    if not all(achados.values()):
        return _registrar(amb, "divergente", acao, "elemento ausente depois de aplicar", depois)
    return _registrar(amb, "feito", acao, "", depois)


def _remover_elementos(amb, acao, pares, efeito_final: str, em_qualquer_modo: bool = False) -> str:
    """Tira os elementos por `nft_desfazer`; ausente (ou tabela ausente) já conta como removido."""
    amb.diario.registrar("intencao", acao=acao.para_dict(), motivo="desfazer")
    script = "\n".join(linha_remocao(c, e) for c, e in pares) + "\n"
    livre = em_qualquer_modo or acao.origem == "dono"
    try:
        efeitos = principal.efeitos_do_modo(amb, validadores(amb.cfg), em_qualquer_modo=livre)
        s = efeitos.rodar("nft_desfazer", entrada=script)
    except EfeitoNegado as e:
        return _registrar(amb, "faria", acao, e.motivo[:200])
    if s.ausente or s.esgotou:
        return _registrar(amb, "falhou", acao, _falha_do_nft(s))
    if not s.ok and tabela_ausente(amb.leitor.rodar("nft_guardiao")):
        return _registrar(amb, efeito_final, acao, "tabela ausente: nada a remover",
                          {"elementos": [f"{c} {e}" for c, e in pares]})
    achados = _presenca(amb, pares)
    if achados is None:
        return _registrar(amb, "incerto", acao, "não deu para conferir no nft")
    if any(achados.values()):
        return _registrar(amb, "divergente" if s.ok else "falhou", acao,
                          "elemento ainda presente" if s.ok else _falha_do_nft(s))
    return _registrar(amb, efeito_final, acao, "", {"elementos": [f"{c} {e}" for c, e in pares]})


def _segundos_de(acao) -> int:
    return tempo.segundos(acao.parametros["duracao"])


def bloquear_ip(amb, acao) -> str:
    return _aplicar_elementos(amb, acao, [elemento_ip("banidos", acao.alvo["ip"])], _segundos_de(acao))


def bloquear_saida(amb, acao) -> str:
    return _aplicar_elementos(amb, acao, [elemento_ip("saida", acao.alvo["ip"])], _segundos_de(acao))


def fechar_porta(amb, acao) -> str:
    return _aplicar_elementos(amb, acao, _elementos_da_acao(acao.para_dict()), _segundos_de(acao))


def isolar_servidor(amb, acao) -> str:
    segundos = teto_isolamento_s(amb.cfg, int(acao.parametros["minutos"]) * 60)
    return _aplicar_elementos(amb, acao, _elementos_da_acao(acao.para_dict()), segundos)


def desfazer_elementos(amb, acao, em_qualquer_modo: bool = False) -> str:
    """Desfaz bloquear_ip, bloquear_saida, fechar_porta e isolar_servidor."""
    return _remover_elementos(amb, acao, _elementos_da_acao(acao.para_dict()), "desfeito", em_qualquer_modo)


def desbloquear_ip(amb, acao, em_qualquer_modo: bool = False) -> str:
    """Tira o IP de banidos e saida (o que houver) e pede ao CrowdSec que solte também."""
    amb.diario.registrar("intencao", acao=acao.para_dict())
    ip = acao.alvo["ip"]
    pares = list(dict.fromkeys([elemento_ip("banidos", ip), elemento_ip("saida", ip)]))
    achados = _presenca(amb, pares)
    if achados is None:
        return _registrar(amb, "incerto", acao, "não deu para conferir no nft")
    presentes = [p for p, sim in achados.items() if sim]
    crowdsec = "ausente"
    try:
        efeitos = principal.efeitos_do_modo(amb, validadores(amb.cfg),
                                            em_qualquer_modo=em_qualquer_modo or acao.origem == "dono")
        if presentes:
            s = efeitos.rodar("nft_desfazer", entrada="\n".join(linha_remocao(c, e) for c, e in presentes) + "\n")
            if not s.ok and not s.ausente and not s.esgotou and tabela_ausente(amb.leitor.rodar("nft_guardiao")):
                presentes = []  # a tabela sumiu no meio: nada mais a tirar
            elif not s.ok:
                return _registrar(amb, "falhou", acao, _falha_do_nft(s))
        c = efeitos.rodar("cscli_remover_decisao", ip=ip)
        crowdsec = "ausente" if c.ausente else ("ok" if c.ok else f"código {c.codigo}")
    except EfeitoNegado as e:
        return _registrar(amb, "faria", acao, e.motivo[:200])
    depois = {"removidos": [f"{c} {e}" for c, e in presentes], "crowdsec": crowdsec}
    achados = _presenca(amb, pares)
    if achados is None:
        return _registrar(amb, "incerto", acao, "não deu para conferir no nft", depois)
    if any(achados.values()):
        return _registrar(amb, "divergente", acao, "IP ainda bloqueado", depois)
    return _registrar(amb, "feito", acao, "", depois)


def _conjuntos_com_elementos(texto: str) -> set:
    """Nomes dos conjuntos com elementos no JSON de `nft -j list table`."""
    dados = json.loads(texto)
    cheios = set()
    for item in dados["nftables"]:
        conjunto = item.get("set") if isinstance(item, dict) else None
        if isinstance(conjunto, dict) and conjunto.get("elem"):
            cheios.add(conjunto.get("name"))
    return cheios


def soltar_tudo(amb, acao, em_qualquer_modo: bool = False) -> str:
    """Esvazia todos os conjuntos com prazo (`flush set`), por efeito de desfazer.

    Tabela ausente (o dono apagou na mão) conta como 'feito': esse registro faz o diário parar
    de contar os bloqueios antigos, e a tabela recriada depois não os traz de volta.
    """
    amb.diario.registrar("intencao", acao=acao.para_dict())
    script = "\n".join(f"flush set inet guardiao {c}" for c in COM_PRAZO) + "\n"
    try:
        s = principal.efeitos_do_modo(amb, validadores(amb.cfg),
                                      em_qualquer_modo=em_qualquer_modo or acao.origem == "dono"
                                      ).rodar("nft_desfazer", entrada=script)
    except EfeitoNegado as e:
        return _registrar(amb, "faria", acao, e.motivo[:200])
    if not s.ok and not s.ausente and not s.esgotou and tabela_ausente(amb.leitor.rodar("nft_guardiao")):
        return _registrar(amb, "feito", acao, "tabela ausente: nada a esvaziar", {"esvaziados": []})
    if not s.ok:
        return _registrar(amb, "falhou", acao, _falha_do_nft(s))
    lido = amb.leitor.rodar("nft_guardiao")
    if not lido.ok:
        return _registrar(amb, "incerto", acao, "não deu para listar a tabela")
    try:
        cheios = _conjuntos_com_elementos(lido.saida) & set(COM_PRAZO)
    except (ValueError, KeyError, TypeError, AttributeError):
        return _registrar(amb, "incerto", acao, "listagem da tabela ilegível")
    if cheios:
        return _registrar(amb, "divergente", acao, "conjunto com prazo ainda tem elementos",
                          {"cheios": sorted(cheios)})
    return _registrar(amb, "feito", acao, "", {"esvaziados": list(COM_PRAZO)})


def _admins_e_reputacao(amb) -> tuple:
    """IPs de administrador (config + aprendidos pelo vigia) e a reputação, lidos de `memoria.json`."""
    memoria = amb.memoria()
    memoria = memoria if isinstance(memoria, dict) else {}
    vigia = memoria.get("vigia") if isinstance(memoria.get("vigia"), dict) else {}
    aprendidos = vigia.get("ips_admin") if isinstance(vigia.get("ips_admin"), dict) else {}
    reputacao = memoria.get("reputacao") if isinstance(memoria.get("reputacao"), dict) else {}
    return list(amb.cfg["administradores"]["ips"]) + list(aprendidos), reputacao


def _dns_e_gateway(amb, agora) -> list:
    """DNS e gateway que a máquina usa agora, só endereços públicos ou privados (loopback fica de fora)."""
    coleta = rede_local.coletar(amb.leitor, amb.cfg, agora, tipos=("dns", "rota_padrao"))
    enderecos = []
    for fato in coleta.fatos:
        if fato.tipo == "dns":
            enderecos += list(fato.dados.get("servidores") or ())
        elif fato.tipo == "rota_padrao":
            enderecos.append(fato.dados.get("gateway"))
    canonicos = [higiene.ip_canonico(e) for e in enderecos if isinstance(e, str)]
    return [e for e in canonicos if e and higiene.alcance(e) in ("publica", "privada")]


def _essenciais(amb, agora) -> list:
    """Destinos que o isolamento deixa passar: config, faixas do Telegram (se ligado), DNS e gateway."""
    lista = [ip for grupo in (amb.cfg.get("essenciais") or {}).values() if isinstance(grupo, list)
             for ip in grupo]
    if (amb.cfg.get("telegram") or {}).get("id_dono") is not None:
        lista += [str(r) for r in politica.TELEGRAM]
    try:
        lista += _dns_e_gateway(amb, agora)
    except Exception:  # noqa: BLE001 - recriar a tabela nunca falha por causa desta leitura
        pass
    return list(dict.fromkeys(lista))


def recriar_tabela(amb, acao) -> str:
    """Remonta a tabela inteira numa transação, com os bloqueios vigentes pelo tempo restante."""
    amb.diario.registrar("intencao", acao=acao.para_dict())
    agora = amb.relogio()
    admins, reputacao = _admins_e_reputacao(amb)
    essenciais = _essenciais(amb, agora)
    rede = vig.de_rede(vig.vigentes(amb.diario.ultimos(LIDOS_DO_DIARIO), agora))
    script = script_da_tabela(amb.cfg, admins, essenciais, rede, reputacao, agora)
    try:
        s = principal.efeitos_do_modo(amb, validadores(amb.cfg)).rodar("nft_aplicar", entrada=script)
    except EfeitoNegado as e:
        return _registrar(amb, "faria", acao, e.motivo[:200])
    if not s.ok:
        return _registrar(amb, "falhou", acao, _falha_do_nft(s))
    lido = amb.leitor.rodar("nft_guardiao")
    depois = {"bloqueios": len(rede)}
    if lido.ok:
        return _registrar(amb, "feito", acao, "", depois)
    if lido.codigo == 1:
        return _registrar(amb, "divergente", acao, "a tabela não aparece depois de carregar", depois)
    return _registrar(amb, "incerto", acao, "não deu para listar a tabela", depois)


ACOES = {
    "bloquear_ip": (bloquear_ip, desfazer_elementos),
    "bloquear_saida": (bloquear_saida, desfazer_elementos),
    "fechar_porta": (fechar_porta, desfazer_elementos),
    "isolar_servidor": (isolar_servidor, desfazer_elementos),
    "desbloquear_ip": (desbloquear_ip, None),
    "recriar_tabela": (recriar_tabela, None),
    "soltar_tudo": (soltar_tudo, None),
}
