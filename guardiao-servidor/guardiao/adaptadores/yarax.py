"""Adaptador do YARA-X (`yr scan --output-format ndjson`), sob demanda.

Os arquivos a examinar chegam em `memoria["pedidos"]` (caminhos seguros que a integração tira
de `upload_suspeito` e `wp_arquivo`); o adaptador os consome. Um pedido vai por `yr_arquivo`;
vários, por `yr_lista`, que lê a lista do arquivo cujo caminho a integração gravou com
`estado.gravar_lista` e pôs em `memoria["lista"]` (sem ele, um `yr_arquivo` por arquivo, até
`MAX_POR_CICLO`; o resto fica para o próximo ciclo). Pedido que falhou volta para a fila.

Saída: uma linha JSON por arquivo, `{"path":..., "rules":[{"identifier":...}]}`; arquivo que não
casa também gera linha, com `rules` vazio; arquivo inexistente dá erro no stderr com código 0.
Os achados ficam em `memoria["achados"]` para que a lista de estado continue completa entre as
varreduras: um arquivo varrido de novo troca os seus achados pelos novos. A `amostra` (texto do
invasor, para a P-03) nunca vai para a memória: é lida de novo do disco a cada emissão.
"""
from __future__ import annotations

import json

from guardiao import higiene, modelos, tempo
from guardiao.adaptadores.wpcli import amostra as ler_amostra
from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import ErroSistema

TIPOS = ("yarax", "yara_achado")
REGRAS = "/opt/guardiao/regras-yara"
MAX_PEDIDOS = 5000
MAX_POR_CICLO = 50
MAX_ACHADOS = 2000
MAX_MARCAS = 20
MAX_REGRAS = 10000
MAX_AMOSTRAS = 50     # por coleta
_ERROS = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError)


# -- analisador (puro) ----------------------------------------------------------
def _analisar(texto: str) -> tuple:
    """NDJSON do `yr scan` -> ({caminho seguro: [(regra, espaco, marcas)]}, linhas ruins).

    Todo arquivo varrido aparece no dicionário, mesmo sem regra casada.
    """
    varridos, ruins = {}, 0
    for linha in (texto or "").splitlines():
        if not linha.strip():
            continue
        try:
            item = json.loads(linha)
            caminho = higiene.caminho_seguro(item["path"])
            regras = item.get("rules") or []
            if not isinstance(regras, list):
                raise ValueError("rules")
        except (ValueError, KeyError, TypeError):
            ruins += 1
            continue
        achados = []
        for r in regras:
            if not isinstance(r, dict):
                continue
            nome = higiene.limpar(r.get("identifier") or "", 200)
            if not nome:
                continue
            espaco = higiene.limpar(r.get("namespace") or "", 200) or None
            marcas = r.get("tags") if isinstance(r.get("tags"), list) else []
            marcas = [m for m in (higiene.limpar(t, 100) for t in marcas[:MAX_MARCAS]) if m]
            achados.append((nome, espaco, marcas))
        varridos.setdefault(caminho, []).extend(achados)
    return varridos, ruins


# -- coleta ---------------------------------------------------------------------
def _pedidos(memoria) -> list:
    vistos = []
    for p in memoria.get("pedidos") or []:
        if higiene.e_caminho(p) and p not in vistos:
            vistos.append(p)
    return vistos[:MAX_PEDIDOS]


def _contar_regras(leitor):
    try:
        nomes = leitor.listar(REGRAS, MAX_REGRAS)
    except OSError:
        return None
    return sum(1 for n in nomes if n.endswith((".yar", ".yara")))


def _varrer(leitor, pedidos, lista):
    """Roda o yr. Devolve (saídas, feitos, motivo): `feitos` são os pedidos atendidos."""
    if len(pedidos) > 1 and isinstance(lista, str) and lista:
        s = leitor.rodar("yr_lista", regras=REGRAS, lista=lista)
        if motivo(s):
            return [], [], motivo(s), s.ausente
        return [s], pedidos, "", False
    saidas, feitos = [], []
    for p in pedidos[:MAX_POR_CICLO]:
        try:
            s = leitor.rodar("yr_arquivo", regras=REGRAS, arquivo=higiene.caminho_real(p))
        except ErroSistema:  # fora das pastas permitidas: o pedido é descartado
            feitos.append(p)
            continue
        if s.ausente or motivo(s):
            return saidas, feitos, motivo(s), s.ausente
        saidas.append(s)
        feitos.append(p)
    return saidas, feitos, "", False


def _guardar(memoria, achados):
    memoria["achados"] = {k: achados[k] for k in sorted(achados)[:MAX_ACHADOS]}


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    memoria = {} if memoria is None else memoria
    if not c.quer(*TIPOS):
        return c
    vazio = {"versao": None, "regras": None, "varridos": None, "executado_em": None}
    if not bool((cfg.get("adaptadores") or {}).get("yarax", True)):
        if c.quer("yarax"):
            c.fato("yarax", "yarax", {"estado": "desligado", **vazio})
        return c
    try:
        pedidos = _pedidos(memoria)
        guardados = memoria.get("achados") if isinstance(memoria.get("achados"), dict) else {}
        anterior = memoria.get("ultimo") if isinstance(memoria.get("ultimo"), dict) else {}
        regras = _contar_regras(leitor)
        estado = anterior.get("estado") or "desligado"
        dados = {**vazio, "regras": regras, "varridos": anterior.get("varridos"),
                 "executado_em": anterior.get("executado_em")}
        if pedidos and c.quer("yara_achado") and not regras:
            estado = "erro"
            c.erro("yara_achado", "regras do YARA ausentes")
        elif pedidos and c.quer("yara_achado"):
            try:
                saidas, feitos, mot, ausente = _varrer(leitor, pedidos, memoria.get("lista"))
            except ErroSistema:
                saidas, feitos, mot, ausente = [], [], "caminho recusado", False
            memoria.pop("lista", None)
            memoria["pedidos"] = [p for p in pedidos if p not in feitos]
            if ausente:
                estado = "ausente"
                memoria["pedidos"] = []
            elif mot and not saidas:
                estado = "erro"
                c.erro("yara_achado", mot)
            elif any(ruins and not lidos for lidos, ruins in [_analisar(s.saida) for s in saidas]):
                # saída ilegível não é "arquivo limpo": os pedidos voltam para a fila
                estado = "erro"
                memoria["pedidos"] = pedidos
                c.erro("yara_achado", "saída ilegível do yr")
            else:
                estado = "ok"
                varridos = 0
                for por_arquivo, _ in (_analisar(s.saida) for s in saidas):
                    varridos += len(por_arquivo)
                    for arquivo, lista in por_arquivo.items():
                        guardados = {k: v for k, v in guardados.items() if v.get("arquivo") != arquivo}
                        for regra, espaco, marcas in lista:
                            chave = modelos.chave_de(arquivo, regra)
                            guardados[chave] = {"arquivo": arquivo, "regra": regra, "espaco": espaco, "marcas": marcas}
                dados["varridos"], dados["executado_em"] = varridos, tempo.iso(agora)
                _guardar(memoria, guardados)
            memoria["ultimo"] = {"estado": estado, "varridos": dados["varridos"], "executado_em": dados["executado_em"]}
        if c.quer("yara_achado") and estado != "ausente":
            lidas = {}
            for chave, d in sorted(guardados.items()):
                arquivo = d.get("arquivo")
                if arquivo not in lidas and len(lidas) < MAX_AMOSTRAS and higiene.e_caminho(arquivo):
                    lidas[arquivo] = ler_amostra(leitor, higiene.caminho_real(arquivo))
                c.fato("yara_achado", chave, {k: v for k, v in d.items() if k != "amostra"} |
                       {"amostra": lidas.get(arquivo)})
        if c.quer("yarax"):
            c.fato("yarax", "yarax", {**dados, "estado": estado} if estado != "ausente" else {"estado": "ausente", **vazio})
    except _ERROS:
        c.erro_em(TIPOS, "falha ao varrer com o YARA")
    return c
