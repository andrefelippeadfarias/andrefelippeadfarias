"""Detectores do grupo DIA (ataques com IA), versão 1.2.

Funções puras `detectar_<id>(foto, cfg, agora, ctx)`. Linha de comando e `comm` são do processo
(hostis): só servem para casar com as listas fixas de `guardiao/ia.py`; nunca vão ao resumo nem à
entidade. O resumo leva só nomes das nossas listas, números e booleanos (e campos não hostis dos fatos).
"""
from __future__ import annotations

import ipaddress
import json

from guardiao import higiene, ia, modelos, tempo
from guardiao.vigia import correlacao
from guardiao.vigia.detectores import dpr

_MAX_REFS = 20
AGRAVANTES = ("conta_de_site", "pasta_temporaria", "binario_apagado")
_UNIDADES_DE_PESSOA = ("session-", "user@")


# ---------------------------------------------------------------- auxiliares (DIA-01 a DIA-12)

def _evento(id_, agora, entidade, resumo, hostil=None, fatos=(), gravidade=None):
    item = modelos.do_catalogo("detectores", id_)
    return modelos.novo_evento(id_, tempo.iso(agora), gravidade or item["gravidade"], entidade, resumo,
                               hostil or {}, fatos=tuple(f.ref for f in fatos)[:_MAX_REFS])


def _ordenar(eventos) -> list:
    return sorted(eventos, key=lambda e: (json.dumps(modelos.descongelar(e.entidade), sort_keys=True), e.id))


def _processos_por_pid(foto) -> dict:
    """{pid: fato processo}; vazio se `processo` não foi coletado."""
    if not foto.coletado("processo"):
        return {}
    return {p.dados["pid"]: p for p in foto.de("processo")}


def _evento_de_processo(id_, p, resumo, gravidade, agora, foto, fatos=()):
    """Evento com entidade de processo completa (alvo de coletar/congelar) e a linha de comando em `hostil`."""
    d = p.dados
    entidade = {"tipo": "processo", "pid": d["pid"], "inicio": d["inicio"], "boot_id": foto.boot_id}
    cmdline = d.get("cmdline")
    hostil = {"cmdline": cmdline[:modelos.LIMITE_HOSTIL]} if isinstance(cmdline, str) and cmdline else {}
    return _evento(id_, agora, entidade, resumo, hostil, (p, *fatos), gravidade)


def _dados(p) -> dict:
    return p.dados if isinstance(p, modelos.Fato) else (p or {})


def _agravantes(p, cfg) -> list:
    """Sinais que sobem a gravidade para alta: conta de site, executável em pasta temporária, binário apagado."""
    d = _dados(p)
    exe = d.get("exe") or ""
    achados = set()
    if d.get("usuario") and d["usuario"] in set(cfg["web"]["usuarios_web"]):
        achados.add("conta_de_site")
    if exe.startswith(dpr.PASTAS_TEMPORARIAS):
        achados.add("pasta_temporaria")
    if d.get("exe_em_memoria") or (d.get("exe_apagado") and not exe.startswith(dpr.PASTAS_DE_PACOTE)):
        achados.add("binario_apagado")
    return [s for s in AGRAVANTES if s in achados]


def _texto_seguro(valor, limite=255):
    return higiene.limpar(valor, limite) if isinstance(valor, str) and valor else None


# ---------------------------------------------------------------- DIA-01 a DIA-06

def _mais_aberto(achado: dict, endereco, alcance) -> None:
    """A mesma porta em mais de um endereço: vale o mais aberto (o público ganha do de rede interna)."""
    if alcance in higiene.ALCANCES_PUBLICOS and achado["alcance"] not in higiene.ALCANCES_PUBLICOS:
        achado["endereco"], achado["alcance"] = endereco, alcance


def detectar_dia_01(foto, cfg, agora, ctx) -> list:
    """Serviço de IA ou de automação escutando fora do loopback (processo ou porta publicada de contêiner)."""
    if not foto.coletado("escuta") and not foto.coletado("conteiner"):
        return []
    processos = _processos_por_pid(foto)
    grupos: dict = {}  # (proto, porta) -> dados do primeiro achado
    if foto.coletado("escuta"):
        for f in sorted(foto.de("escuta"), key=lambda x: x.chave):
            d = f.dados
            if d["alcance"] == "loopback":
                continue
            p = processos.get(d["pid"]) if d["pid"] is not None else None
            cmdline = p.dados.get("cmdline") if p is not None else None
            servico = ia.servico_de(d.get("exe"), d.get("unidade"), cmdline, None)
            if servico is None or ia.servico_aceito(servico, cfg):
                continue
            achado = grupos.setdefault((d["proto"], d["porta"]), {
                "servico": servico, "endereco": d["endereco"], "alcance": d["alcance"], "origem": "processo",
                "unidade": d.get("unidade"), "fatos": []})
            _mais_aberto(achado, d["endereco"], d["alcance"])
            achado["fatos"].append(f)
            if p is not None and p not in achado["fatos"]:
                achado["fatos"].append(p)
    if foto.coletado("conteiner"):
        for c in sorted(foto.de("conteiner"), key=lambda x: x.chave):
            servico = ia.servico_de(None, None, None, c.dados["imagem"])
            if servico is None or ia.servico_aceito(servico, cfg):
                continue
            for publicada in c.dados["publicadas"]:
                proto, _, resto = publicada.partition("/")
                endereco, _, porta = resto.rpartition("/")
                try:
                    alcance, porta = higiene.alcance(endereco or "0.0.0.0"), int(porta)
                except ValueError:
                    continue
                if alcance == "loopback":
                    continue
                achado = grupos.setdefault((proto, porta), {
                    "servico": servico, "endereco": endereco or "0.0.0.0", "alcance": alcance,
                    "origem": "conteiner", "unidade": None, "fatos": []})
                _mais_aberto(achado, endereco or "0.0.0.0", alcance)
                if c not in achado["fatos"]:
                    achado["fatos"].append(c)
    eventos = []
    titulos = {s["nome"]: s["titulo"] for s in ia.SERVICOS}
    for (proto, porta), a in grupos.items():
        resumo = {"servico": a["servico"], "titulo": titulos.get(a["servico"], a["servico"]),
                  "endereco": a["endereco"], "alcance": a["alcance"], "origem": a["origem"]}
        if _texto_seguro(a["unidade"]):
            resumo["unidade"] = _texto_seguro(a["unidade"])
        # Só em rede interna (por exemplo a dos contêineres): média. Em endereço público: a do catálogo
        # (alta), e crítica para o Ollama, que não tem senha.
        if a["alcance"] not in higiene.ALCANCES_PUBLICOS:
            gravidade = "media"
        else:
            gravidade = "critica" if a["servico"] == "ollama" else None
        eventos.append(_evento("DIA-01", agora, {"tipo": "porta", "proto": proto, "porta": porta}, resumo, {},
                               a["fatos"], gravidade))
    return _ordenar(eventos)


def detectar_dia_02(foto, cfg, agora, ctx) -> list:
    """Programa que não é aceito conversando com a IA local (Ollama)."""
    if not foto.coletado("cliente_ia"):
        return []
    processos = _processos_por_pid(foto)
    usuario_do_uid = {}
    for p in processos.values():
        if p.dados.get("uid") is not None and p.dados.get("usuario"):
            usuario_do_uid.setdefault(p.dados["uid"], p.dados["usuario"])
    eventos = []
    for f in foto.de("cliente_ia"):
        d = f.dados
        if ia.cliente_aceito(d.get("exe"), d.get("unidade"), cfg):
            continue
        p = processos.get(d["pid"])
        if p is not None and p.dados["inicio"] != d["inicio"]:
            p = None
        juntos = {**(p.dados if p is not None else {}), "exe": d.get("exe") or (p.dados.get("exe") if p else None)}
        if not juntos.get("usuario") and d.get("uid") is not None:
            juntos["usuario"] = usuario_do_uid.get(d["uid"])
        sinais = _agravantes(juntos, cfg)
        resumo = {"conexoes": d["conexoes"], "sinais": sinais}
        for campo, valor in (("exe", juntos.get("exe")), ("usuario", juntos.get("usuario")),
                             ("unidade", d.get("unidade"))):
            if _texto_seguro(valor):
                resumo[campo] = _texto_seguro(valor)
        gravidade = "alta" if sinais else None
        if p is not None:
            eventos.append(_evento_de_processo("DIA-02", p, resumo, gravidade, agora, foto, (f,)))
        else:
            entidade = {"tipo": "processo", "pid": d["pid"], "inicio": d["inicio"], "boot_id": foto.boot_id}
            eventos.append(_evento("DIA-02", agora, entidade, resumo, {}, (f,), gravidade))
    return _ordenar(eventos)


def detectar_dia_03(foto, cfg, agora, ctx) -> list:
    """Com base aprovada: modelo do Ollama novo, sumido ou com impressão digital trocada (fora o do guardião)."""
    if not foto.coletado("ollama_modelo") or not ctx.tem_base("ollama_modelo"):
        return []
    proprio = cfg["ollama"]["modelo"]
    eventos = []

    def emitir(nome, mudanca, fatos=()):
        entidade = {"tipo": "sistema", "item": "ollama_modelo", "detalhe": higiene.limpar(nome, 255)}
        eventos.append(_evento("DIA-03", agora, entidade, {"modelo": higiene.limpar(nome, 255), "mudanca": mudanca},
                               {}, fatos))

    atuais = {f.chave for f in foto.de("ollama_modelo")}
    for f in ctx.novos(foto, "ollama_modelo"):
        if f.chave != proprio:
            emitir(f.chave, "novo", (f,))
    for f, _antes in ctx.mudados(foto, "ollama_modelo", ("digest",)):
        if f.chave != proprio:
            emitir(f.chave, "trocado", (f,))
    for nome in ctx.base["ollama_modelo"]:
        if nome not in atuais and nome != proprio:
            emitir(nome, "sumiu")
    return _ordenar(eventos)


def detectar_dia_04(foto, cfg, agora, ctx) -> list:
    """Agente de IA de linha de comando rodando com opção que pula as confirmações."""
    if not foto.coletado("processo"):
        return []
    aceitos = set(cfg.get("ia", {}).get("agentes_aceitos", ()))
    eventos = []
    for p in foto.de("processo"):
        d = p.dados
        if d["thread_de_kernel"]:
            continue
        achado = ia.agente_cli(d.get("exe"), d.get("cmdline"))
        if not achado or not achado[1]:
            continue
        if (d.get("unidade") and d["unidade"] in aceitos) or (d.get("usuario") and d["usuario"] in aceitos):
            continue
        unidade = d.get("unidade") or ""
        interativo = d["fd0"] == "terminal" or unidade.startswith(_UNIDADES_DE_PESSOA)
        resumo = {"agente": achado[0], "opcoes": list(achado[1]), "interativo": interativo}
        for campo in ("usuario", "unidade"):
            if _texto_seguro(d.get(campo)):
                resumo[campo] = _texto_seguro(d[campo])
        eventos.append(_evento_de_processo("DIA-04", p, resumo, None if interativo else "alta", agora, foto))
    return _ordenar(eventos)


def detectar_dia_05(foto, cfg, agora, ctx) -> list:
    """Arquivo de agente de IA com texto invisível, endereço de API trocado, comando de rede que roda sozinho,
    ordem de pular confirmações; com base aprovada, também o que manda rodar programa e é novo ou mudou."""
    if not foto.coletado("arquivo_agente"):
        return []
    com_base = ctx.tem_base("arquivo_agente")
    eventos = []
    for f in foto.de("arquivo_agente"):
        d = f.dados
        motivos = []
        if d["invisiveis"] > 0:
            motivos.append("texto_invisivel")
        if d["url_base_fora"]:
            motivos.append("endereco_de_api_trocado")
        if d["comando_de_rede"] and d["executa"]:
            motivos.append("comando_de_rede")
        grave = bool(motivos)
        if d["pula_confirmacoes"]:
            motivos.append("pula_confirmacoes")
        if com_base and d["executa"]:
            antes = ctx.na_base("arquivo_agente", f.chave)
            if antes is None:
                motivos.append("novo")
            elif antes.get("sha256") != d.get("sha256"):
                motivos.append("alterado")
        if not motivos:
            continue
        resumo = {"classe": d["classe"], "motivos": motivos, "invisiveis": d["invisiveis"], "em_site": d["em_site"]}
        eventos.append(_evento("DIA-05", agora, {"tipo": "arquivo", "caminho": d["caminho"]}, resumo, {}, (f,),
                               "alta" if grave else None))
    return _ordenar(eventos)


def detectar_dia_06(foto, cfg, agora, ctx) -> list:
    """Arquivo com chave de API de IA que o site entrega (alta) ou que qualquer conta lê (media)."""
    if not foto.coletado("chave_ia"):
        return []
    eventos = []
    for f in foto.de("chave_ia"):
        d = f.dados
        if not (d["exposta_na_web"] or d["legivel_por_outros"]):
            continue
        resumo = {"familias": list(d["familias"]), "quantas": d["quantas"], "exposta_na_web": d["exposta_na_web"],
                  "legivel_por_outros": d["legivel_por_outros"], "modo": d["modo"]}
        eventos.append(_evento("DIA-06", agora, {"tipo": "arquivo", "caminho": d["caminho"]}, resumo, {}, (f,),
                               "alta" if d["exposta_na_web"] else None))
    return _ordenar(eventos)


# ---------------------------------------------------------------- DIA-07 a DIA-12

_CAMPOS_DE_SONDA = ("sondas_ia", "sondas_segredo", "plugins_sondados", "enumeracao_wp")
_MAX_HOSTIS = 20
_IGNORADOS_NA_RAJADA = frozenset({"DIA-08", "DIA-09", "DIA-10"})


def _secao_ia(cfg) -> dict:
    secao = cfg.get("ia") if isinstance(cfg, dict) else None
    return secao if isinstance(secao, dict) else {}


def _cfg_ia(cfg, chave: str, padrao: int) -> int:
    valor = _secao_ia(cfg).get(chave, padrao)
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else padrao


def _juntar(fatos, campo: str) -> dict:
    """{campo: textos distintos do invasor, um por linha} (como no DWE-02); vazio se não há nenhum."""
    vistos = []
    for f in fatos:
        valor = f.dados.get(campo)
        if isinstance(valor, str) and valor and valor not in vistos:
            vistos.append(valor)
    texto = "\n".join(vistos[:_MAX_HOSTIS])[:modelos.LIMITE_HOSTIL]
    return {campo: texto} if texto else {}


def _na_janela(fatos, agora, janela_s: int) -> list:
    saida = []
    for f in fatos:
        fim = tempo.ler(f.dados.get("fim"))
        if fim is not None and tempo.idade(fim, agora) <= janela_s:
            saida.append(f)
    return saida


def _num(f, campo: str) -> int:
    valor = f.dados.get(campo, 0)
    return valor if isinstance(valor, int) and not isinstance(valor, bool) and valor > 0 else 0


def detectar_dia_07(foto, cfg, agora, ctx) -> list:
    """IP sondando serviços de IA, arquivos de segredo, plugins do WordPress ou contas (somado na janela web)."""
    if not foto.coletado("web_ip"):
        return []
    janela = cfg["web"]["janela_s"]
    limiar_sondas = _cfg_ia(cfg, "limiar_sondas", 5)
    limiar_plugins = _cfg_ia(cfg, "limiar_plugins", 15)
    grupos: dict = {}
    for f in _na_janela(ctx.eventos(foto, "web_ip"), agora, janela):
        grupos.setdefault(f.dados["ip"], []).append(f)
    eventos = []
    for ip, fatos in grupos.items():
        soma = {c: sum(_num(f, c) for f in fatos) for c in _CAMPOS_DE_SONDA}
        if not (soma["sondas_ia"] + soma["sondas_segredo"] >= limiar_sondas
                or soma["plugins_sondados"] >= limiar_plugins or soma["enumeracao_wp"] >= limiar_sondas):
            continue
        resumo = {"ip": ip, **soma, "total": sum(_num(f, "total") for f in fatos), "janela_s": janela,
                  "bloqueio_automatico": bool(cfg["web"]["bloqueio_automatico"])}
        hostil = {**_juntar(fatos, "caminho"), **_juntar(fatos, "agente")}
        eventos.append(_evento("DIA-07", agora, {"tipo": "ip", "ip": ip}, resumo, hostil, fatos[-_MAX_REFS:]))
    return _ordenar(eventos)


def detectar_dia_08(foto, cfg, agora, ctx) -> list:
    """Rastreadores de IA somam muitos pedidos e pelo menos 30% do total dos sites na janela web."""
    if not foto.coletado("web_total"):
        return []
    janela = cfg["web"]["janela_s"]
    fatos = _na_janela(ctx.eventos(foto, "web_total"), agora, janela)
    pedidos = sum(_num(f, "rastreadores_ia") for f in fatos)
    total = sum(_num(f, "total") for f in fatos)
    if pedidos < _cfg_ia(cfg, "rastreadores_limiar", 600) or total <= 0 or pedidos * 100 < total * 30:
        return []
    por_nome: dict = {}
    for f in fatos:
        nome = f.dados.get("rastreador")
        if nome in ia.NOMES_DE_RASTREADORES:
            por_nome[nome] = por_nome.get(nome, 0) + _num(f, "rastreadores_ia")
    rastreador = min(por_nome, key=lambda n: (-por_nome[n], n)) if por_nome else ""
    resumo = {"rastreador": rastreador or None, "pedidos": pedidos, "total": total,
              "fatia_pct": pedidos * 100 // total, "janela_s": janela}
    entidade = {"tipo": "sistema", "item": "rastreadores_ia", "detalhe": rastreador or "varios"}
    return [_evento("DIA-08", agora, entidade, resumo, {}, fatos[-_MAX_REFS:])]


def _ip_admin(ip: str, redes, aprendidos) -> bool:
    if ip in aprendidos:
        return True
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for rede in redes:
        try:
            if "%" not in str(rede) and endereco in ipaddress.ip_network(rede, strict=False):
                return True
        except ValueError:
            continue
    return False


def detectar_dia_09(foto, cfg, agora, ctx) -> list:
    """Muitos IPs, cada um com poucas tentativas de senha (SSH ou wp-login), nas últimas horas."""
    if not foto.coletado("ssh_falha") and not foto.coletado("web_total"):
        return []
    janela_h = _cfg_ia(cfg, "lenta_janela_h", 6)
    minimo_ips = _cfg_ia(cfg, "lenta_ips", 50)
    max_por_ip = _cfg_ia(cfg, "lenta_max_por_ip", 4)
    contagem = {"ssh": {}, "wp": {}}
    lenta = ctx.memoria.get("lenta")
    for hora, alvos in (lenta.items() if isinstance(lenta, dict) else ()):
        inicio = tempo.ler(f"{hora}:00:00Z") if isinstance(hora, str) else None
        if inicio is None or not isinstance(alvos, dict) or tempo.idade(inicio, agora) >= (janela_h + 1) * 3600:
            continue
        for alvo, ips in contagem.items():
            for ip, n in (alvos.get(alvo) or {}).items():
                if isinstance(n, int):
                    ips[ip] = ips.get(ip, 0) + n
    # a memória só recebe a fotografia depois da detecção: o que já está no histórico já foi somado nela
    ja_somados = {(h.tipo, h.chave) for h in ctx.historico}
    pula_ssh = correlacao.senha_desligada(foto, ctx)
    if pula_ssh:
        contagem["ssh"] = {}
    elif foto.coletado("ssh_falha"):
        for f in foto.de("ssh_falha"):
            ip = higiene.ip_canonico(f.dados.get("ip"))
            if ip and ("ssh_falha", f.chave) not in ja_somados and correlacao.conta_na_lenta(f):
                contagem["ssh"][ip] = contagem["ssh"].get(ip, 0) + 1
    if foto.coletado("web_total"):
        for f in foto.de("web_total"):
            if ("web_total", f.chave) in ja_somados:
                continue
            for ip in f.dados.get("wp_login_ips") or ():
                ip = higiene.ip_canonico(ip)
                if ip:
                    contagem["wp"][ip] = contagem["wp"].get(ip, 0) + 1
    redes = tuple(cfg["administradores"]["ips"])
    aprendidos = dict(ctx.memoria.get("ips_admin") or {})
    eventos = []
    for alvo, detalhe in (("ssh", "ssh"), ("wp", "wp_login")):
        poucos = {ip: n for ip, n in contagem[alvo].items()
                  if 1 <= n <= max_por_ip and not _ip_admin(ip, redes, aprendidos)}
        if len(poucos) < minimo_ips:
            continue
        resumo = {"alvo": detalhe, "ips": len(poucos), "tentativas": sum(poucos.values()), "janela_h": janela_h,
                  "max_por_ip": max_por_ip}
        eventos.append(_evento("DIA-09", agora, {"tipo": "sistema", "item": "pulverizacao", "detalhe": detalhe},
                               resumo))
    return _ordenar(eventos)


def detectar_dia_10(foto, cfg, agora, ctx) -> list:
    """Alertas graves de vários grupos diferentes em poucos minutos (eventos do ciclo anterior para trás)."""
    janela = _cfg_ia(cfg, "rajada_janela_s", 600)
    minimo = _cfg_ia(cfg, "rajada_grupos", 3)
    grupos, quantos = set(), 0
    for reg in ctx.memoria.get("recentes") or ():
        if not isinstance(reg, dict):
            continue
        detector = reg.get("detector")
        if not isinstance(detector, str) or detector in _IGNORADOS_NA_RAJADA:
            continue
        if reg.get("gravidade") not in ("alta", "critica") or detector[:3] not in ia.GRUPOS_DE_RAJADA:
            continue
        quando = tempo.ler(reg.get("quando"))
        if quando is None or tempo.idade(quando, agora) > janela:
            continue
        grupos.add(detector[:3])
        quantos += 1
    if len(grupos) < minimo:
        return []
    resumo = {"grupos": sorted(grupos), "eventos": quantos, "janela_s": janela}
    return [_evento("DIA-10", agora, {"tipo": "sistema", "item": "rajada", "detalhe": "graves"}, resumo)]


def detectar_dia_11(foto, cfg, agora, ctx) -> list:
    """Ferramenta de ataque, de caça a segredos, de túnel ou de acesso remoto rodando sem estar aceita."""
    if not foto.coletado("processo"):
        return []
    aceitas = {v.lower() for v in _secao_ia(cfg).get("ferramentas_aceitas", ()) if isinstance(v, str)}
    eventos = []
    for p in foto.de("processo"):
        d = p.dados
        if d["thread_de_kernel"]:
            continue
        achado = ia.ferramenta(d.get("exe"), d.get("cmdline"))
        if not achado or achado[0].lower() in aceitas:
            continue
        sinais = _agravantes(p, cfg)
        resumo = {"ferramenta": achado[0], "classe": achado[1], "sinais": sinais}
        for campo in ("usuario", "unidade"):
            if _texto_seguro(d.get(campo)):
                resumo[campo] = _texto_seguro(d[campo])
        eventos.append(_evento_de_processo("DIA-11", p, resumo, "alta" if sinais else None, agora, foto))
    return _ordenar(eventos)


def detectar_dia_12(foto, cfg, agora, ctx) -> list:
    """Linha de comando que baixa um programa da internet e já o entrega a um shell ou interpretador."""
    if not foto.coletado("processo"):
        return []
    analise = dpr._Analise(foto, cfg)
    usuarios_web = set(cfg["web"]["usuarios_web"])
    eventos = []
    for p in foto.de("processo"):
        d = p.dados
        if d["thread_de_kernel"]:
            continue
        padrao = ia.baixa_e_executa(d.get("cmdline"))
        if padrao is None:
            continue
        grave = (d.get("usuario") in usuarios_web) or analise.pai_web(d) or analise.unidade_web(d)
        resumo = {"padrao": padrao}
        for campo in ("usuario", "unidade"):
            if _texto_seguro(d.get(campo)):
                resumo[campo] = _texto_seguro(d[campo])
        eventos.append(_evento_de_processo("DIA-12", p, resumo, "alta" if grave else None, agora, foto))
    return _ordenar(eventos)


DETECTORES = {
    "DIA-01": detectar_dia_01,
    "DIA-02": detectar_dia_02,
    "DIA-03": detectar_dia_03,
    "DIA-04": detectar_dia_04,
    "DIA-05": detectar_dia_05,
    "DIA-06": detectar_dia_06,
    "DIA-07": detectar_dia_07,
    "DIA-08": detectar_dia_08,
    "DIA-09": detectar_dia_09,
    "DIA-10": detectar_dia_10,
    "DIA-11": detectar_dia_11,
    "DIA-12": detectar_dia_12,
}
