"""Adaptador do wp-cli: conferência das somas do núcleo e dos plugins de cada site WordPress.

Roda como a conta do site (`web.sites_wordpress[].usuario`), nunca como root: o próprio
`sistema` recusa `usuario=root`. Sem nada a relatar, `verify-checksums --format=json`
imprime TEXTO (`Success: ...`), não JSON: vale lista vazia. Plugin cujas somas não existem
(pago ou fora do repositório) vira `sem_soma`, nunca alarme; sem acesso à rede (`cURL error`
no aviso) vira `nao_verificado`. Erro de um site não derruba os outros: fica em `wp_site.erro`.
"""
from __future__ import annotations

import json
import re

from guardiao import higiene, modelos
from guardiao.coletores.comum import Coleta, motivo
from guardiao.sistema import ErroSistema

TIPOS = ("wpcli", "wp_site", "wp_arquivo", "wp_plugin")
MAX_SITES = 50
MAX_ARQUIVOS = 5000   # por site
MAX_PLUGINS = 1000    # por site
MAX_AMOSTRAS = 50     # por site
AMOSTRA = 1500        # caracteres
EXT_CODIGO = (".php", ".phtml", ".phar", ".php5", ".php7", ".inc")
_ERROS = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError)
_PULADO = re.compile(r"of plugin ([A-Za-z0-9_.-]{1,200}), skipping")
_SEM_REDE = re.compile(r"plugin-checksums/([A-Za-z0-9_.-]{1,200})/[^\s']*'?:? cURL error")
_PLUGIN = re.compile(r"[A-Za-z0-9_.-]{1,200}")
_ALTERADO_NUCLEO = ("doesn't verify", "does not verify", "doesn't exist", "does not exist", "missing")


def amostra(leitor, caminho: str):
    """Primeiros AMOSTRA caracteres do arquivo, sem seguir link; None se vazio ou ilegível.

    Texto do invasor: só para o cérebro julgar (P-03), nunca para diário nem memória.
    """
    try:
        cabeca = leitor.ler(caminho, AMOSTRA)
    except (OSError, ValueError):
        return None
    texto = bytes(cabeca).decode("utf-8", errors="replace")[:AMOSTRA]
    return texto[:modelos.LIMITE_HOSTIL] or None


# -- analisadores (puros) -------------------------------------------------------
def _json_lista(texto: str) -> list:
    """Saída de `--format=json`: texto sem JSON (`Success: ...`) e vazio viram []."""
    t = (texto or "").strip()
    if not t.startswith(("[", "{")):
        return []
    dados = json.loads(t)
    if isinstance(dados, dict):
        dados = [dados]
    if not isinstance(dados, list) or not all(isinstance(d, dict) for d in dados):
        raise ValueError("esperada lista de objetos")
    return dados


def _relativo(texto) -> str | None:
    """Caminho relativo vindo do wp-cli, só se ficar dentro do site (sem '..', sem raiz)."""
    if not isinstance(texto, str) or not texto or texto.startswith("/") or "\x00" in texto:
        return None
    partes = texto.split("/")
    if any(p in ("", ".", "..") for p in partes):
        return None
    return texto


def _analisar_nucleo(texto: str) -> list:
    """`core verify-checksums` -> [(relativo, classe)]; entrada fora do site é ignorada."""
    saida = []
    for item in _json_lista(texto):
        rel = _relativo(item.get("file"))
        if rel is None:
            continue
        msg = str(item.get("message", "")).lower()
        classe = "estranho" if "should not exist" in msg else "alterado"
        if classe == "alterado" and not any(m in msg for m in _ALTERADO_NUCLEO):
            continue
        saida.append((rel, classe))
    return saida


def _analisar_somas_plugins(texto: str) -> list:
    """`plugin verify-checksums` -> [(plugin, relativo, classe)]."""
    saida = []
    for item in _json_lista(texto):
        plugin = item.get("plugin_name")
        rel = _relativo(item.get("file"))
        if not isinstance(plugin, str) or not _PLUGIN.fullmatch(plugin) or plugin in (".", "..") or rel is None:
            continue
        msg = str(item.get("message", "")).lower()
        saida.append((plugin, rel, "estranho" if "added" in msg else "alterado"))
    return saida


def _analisar_pulados(erro: str) -> tuple:
    """Avisos do stderr -> (sem soma, não verificados por falta de rede), como conjuntos de nomes."""
    pulados = set(_PULADO.findall(erro or ""))
    sem_rede = set(_SEM_REDE.findall(erro or ""))
    return pulados - sem_rede, sem_rede


def _analisar_lista(texto: str) -> list:
    """`plugin list --format=json` -> [{nome, versao, atualizacao, estado}] já limpos."""
    saida = []
    for item in _json_lista(texto):
        nome = higiene.limpar(item.get("name") or "", 200)
        if not nome:
            continue
        versao = higiene.limpar(item.get("version") or "", 100) or None
        atual = higiene.limpar(item.get("update_version") or "", 100) or None
        estado = higiene.limpar(item.get("status") or "", 40) or "desconhecido"
        saida.append({"nome": nome, "versao": versao, "atualizacao": atual, "estado": estado})
    return saida


# -- coleta ---------------------------------------------------------------------
def _sites(cfg) -> list:
    sites = ((cfg.get("web") or {}).get("sites_wordpress") or [])[:MAX_SITES]
    return [s for s in sites if isinstance(s, dict)]


def _rodar(leitor, nome, site_real, usuario):
    try:
        return leitor.rodar(nome, site=site_real, usuario=usuario), ""
    except ErroSistema:
        return None, "site ou usuário recusado"
    except _ERROS:
        return None, "leitura falhou"


def _conferir_site(leitor, c, site_cfg) -> str:
    """Confere um site e grava os fatos. Devolve 'ausente', 'ok' ou 'erro'."""
    real = str(site_cfg.get("caminho") or "").rstrip("/") or "/"
    usuario = str(site_cfg.get("usuario") or "")
    try:
        site = higiene.caminho_seguro(real)
    except ValueError:
        return "erro"
    dados = {"caminho": site, "usuario": higiene.limpar(usuario, 40) or "?", "verificado": False, "erro": None,
             "versao": None, "nucleo_ok": None, "alterados": 0, "estranhos": 0, "plugins": 0,
             "plugins_desatualizados": 0, "plugins_alterados": 0, "plugins_sem_soma": 0}
    arquivos = {}
    problemas = []

    nucleo, prob = _rodar(leitor, "wp_nucleo", real, usuario)
    if nucleo is not None and nucleo.ausente:
        return "ausente"
    if nucleo is None or motivo(nucleo) or (nucleo.codigo != 0 and not nucleo.saida.strip().startswith("[")):
        problemas.append(prob or motivo(nucleo) or "núcleo não conferido")
    else:
        try:
            achados = _analisar_nucleo(nucleo.saida)
            for rel, classe in achados[:MAX_ARQUIVOS]:
                arquivos[higiene.caminho_seguro(real + "/" + rel)] = (classe, "nucleo", None, real + "/" + rel)
            dados["nucleo_ok"] = not achados
        except _ERROS:
            problemas.append("núcleo: saída malformada")

    somas_ok = False
    alterados_por_plugin, sem_soma, sem_rede = set(), set(), set()
    somas, prob = _rodar(leitor, "wp_plugins_somas", real, usuario)
    if somas is None or motivo(somas) or (somas.codigo != 0 and not somas.saida.strip().startswith("[")):
        problemas.append(prob or (motivo(somas) if somas is not None else "") or "plugins não conferidos")
    else:
        try:
            for plugin, rel, classe in _analisar_somas_plugins(somas.saida):
                alterados_por_plugin.add(plugin)
                if len(arquivos) < MAX_ARQUIVOS:
                    caminho = higiene.caminho_seguro(f"{real}/wp-content/plugins/{plugin}/{rel}")
                    arquivos.setdefault(caminho, (classe, "plugin", plugin,
                                                  f"{real}/wp-content/plugins/{plugin}/{rel}"))
            sem_soma, sem_rede = _analisar_pulados(somas.erro)
            somas_ok = True
        except _ERROS:
            problemas.append("plugins: saída malformada")

    lista, prob = _rodar(leitor, "wp_plugins_lista", real, usuario)
    plugins = None
    if lista is None or motivo(lista):
        problemas.append(prob or motivo(lista))
    else:
        try:
            plugins = _analisar_lista(lista.saida)[:MAX_PLUGINS]
        except _ERROS:
            problemas.append("lista de plugins malformada")

    amostras = 0
    for caminho, (classe, origem, plugin, bruto) in arquivos.items():
        dados["alterados" if classe == "alterado" else "estranhos"] += 1
        if c.quer("wp_arquivo"):
            texto = None
            if amostras < MAX_AMOSTRAS and bruto.lower().endswith(EXT_CODIGO):
                amostras += 1
                texto = amostra(leitor, bruto)
            c.fato("wp_arquivo", caminho, {"site": site, "caminho": caminho, "classe": classe, "origem": origem,
                                           "plugin": plugin, "amostra": texto})
    for p in plugins or []:
        if not somas_ok or p["nome"] in sem_rede:
            soma = "nao_verificado"
        elif p["nome"] in alterados_por_plugin:
            soma = "alterado"
        elif p["nome"] in sem_soma:
            soma = "sem_soma"
        elif p["estado"] in ("must-use", "dropin"):
            soma = "nao_verificado"
        else:
            soma = "ok"
        dados["plugins"] += 1
        dados["plugins_desatualizados"] += p["atualizacao"] is not None
        dados["plugins_alterados"] += soma == "alterado"
        dados["plugins_sem_soma"] += soma == "sem_soma"
        chave = modelos.chave_de(site) + "/" + higiene.codificar(p["nome"])
        if c.quer("wp_plugin"):
            c.fato("wp_plugin", chave, {"site": site, **p, "soma": soma})
    dados["verificado"] = not problemas
    dados["erro"] = higiene.limpar(problemas[0], 200) if problemas else None
    if c.quer("wp_site"):
        c.fato("wp_site", site, dados)
    return "erro" if problemas else "ok"


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer(*TIPOS):
        return c
    ligado = bool((cfg.get("adaptadores") or {}).get("wpcli", True))
    sites = _sites(cfg) if ligado else []
    if not sites:
        if c.quer("wpcli"):
            c.fato("wpcli", "wpcli", {"estado": "desligado", "versao": None, "sites": 0})
        return c
    resultados = []
    for site_cfg in sites:
        try:
            r = _conferir_site(leitor, c, site_cfg)
        except _ERROS:
            r = "erro"
        if r == "ausente":
            if c.quer("wpcli"):
                c.fato("wpcli", "wpcli", {"estado": "ausente", "versao": None, "sites": 0})
            return c
        resultados.append(r)
    estado = "ok" if "ok" in resultados else "erro"
    if c.quer("wpcli"):
        c.fato("wpcli", "wpcli", {"estado": estado, "versao": None, "sites": resultados.count("ok")})
    return c
