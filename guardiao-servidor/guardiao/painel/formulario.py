"""Formulários de configuração do painel: descrição dos campos e conferência das mudanças.

Os rótulos e as ajudas vêm de dados/formulario.json; tipos, faixas e opções vêm de `config.ESPEC`.
Módulo puro: lê só o próprio JSON, sem rede nem relógio. Nada aqui aplica o config: `conferir`
monta o candidato que vai no pedido `config_aplicar`, e o vigia valida de novo antes de gravar.
"""

from __future__ import annotations

import copy
import hashlib
import math
import re
from pathlib import Path

from guardiao import config, higiene, modelos
from guardiao.painel import contrato

ARQUIVO = Path(__file__).resolve().parent / "dados" / "formulario.json"
MAX_MUDANCAS = 200
MAX_ROTULO = 60
MAX_PROBLEMA = 300
SECAO_OUTROS = {"id": "outros", "titulo": "Outros", "descricao": "Configurações ainda sem texto próprio na tela."}
EXEMPLOS = {
    "caminho": "/var/www/site",
    "caminho_ou_vazio": "/etc/guardiao/segredos/backup",
    "nome": "www-data",
    "unidade": "nginx.service",
    "modelo": "qwen3:4b",
    "repositorio": "/mnt/backup/restic",
    "programa": "/usr/sbin/sendmail",
    "url_loopback": "http://127.0.0.1:11434",
    "ip": "203.0.113.10",
    "rede": "203.0.113.0/24",
    "rede_cdn": "173.245.48.0/20",
    "host": "painel.exemplo.com.br",
    "programa_ou_unidade": "n8n.service",
    "servico_ia": "n8n",
    "ferramenta_ia": "ngrok",
}
_E_CAMINHO = re.compile(r"^([A-Za-z0-9_.]+)(\[[0-9]+\])?")
_cache: dict = {}


# -- os textos da tela ---------------------------------------------------------------------
def conferir_textos(dados) -> list:
    """Problemas de forma do formulario.json (lista vazia se está bom)."""
    if not isinstance(dados, dict) or set(dados) != {"versao", "secoes"} or dados["versao"] != 1:
        return ["esperado {versao: 1, secoes: [...]}"]
    if not isinstance(dados["secoes"], list) or not dados["secoes"]:
        return ["secoes: esperada lista não vazia"]
    problemas, vistas, ids = [], set(), set()
    for i, secao in enumerate(dados["secoes"]):
        if not isinstance(secao, dict) or set(secao) != {"id", "titulo", "descricao", "chaves"}:
            problemas.append(f"secoes[{i}]: esperado id, titulo, descricao e chaves")
            continue
        if not all(isinstance(secao[k], str) and secao[k].strip() for k in ("id", "titulo", "descricao")):
            problemas.append(f"secoes[{i}]: id, titulo e descricao devem ser textos não vazios")
        if secao["id"] in ids:
            problemas.append(f"secoes[{i}]: id repetido")
        ids.add(secao["id"])
        if not isinstance(secao["chaves"], dict) or not secao["chaves"]:
            problemas.append(f"secoes[{i}].chaves: esperado objeto não vazio")
            continue
        for caminho, textos in secao["chaves"].items():
            if caminho in vistas:
                problemas.append(f"{caminho}: aparece em mais de uma seção")
            vistas.add(caminho)
            if not isinstance(textos, dict) or set(textos) != {"rotulo", "ajuda"}:
                problemas.append(f"{caminho}: esperado rotulo e ajuda")
                continue
            rotulo, ajuda = textos["rotulo"], textos["ajuda"]
            if not isinstance(rotulo, str) or not rotulo.strip() or len(rotulo) > MAX_ROTULO:
                problemas.append(f"{caminho}: rótulo vazio ou com mais de {MAX_ROTULO} caracteres")
            if not isinstance(ajuda, str) or not ajuda.strip():
                problemas.append(f"{caminho}: ajuda vazia")
    return problemas


def textos() -> dict:
    """O formulario.json lido e conferido uma vez. Erro de forma levanta ValueError."""
    if "textos" not in _cache:
        try:
            dados = modelos.json_estrito(ARQUIVO.read_text(encoding="utf-8"))
        except (OSError, modelos.ContratoInvalido) as e:
            raise ValueError(f"textos do formulário ilegíveis: {higiene.limpar(str(e), 120)}") from None
        problemas = conferir_textos(dados)
        if problemas:
            raise ValueError("textos do formulário inválidos: " + "; ".join(problemas[:5]))
        _cache["textos"] = dados
    return _cache["textos"]


def _rotulos() -> dict:
    """caminho -> rótulo, para todas as folhas do ESPEC (o caminho, quando o JSON não tem)."""
    saida = {caminho: caminho for caminho in config.chaves()}
    for secao in textos()["secoes"]:
        for caminho, t in secao["chaves"].items():
            if caminho in saida:
                saida[caminho] = t["rotulo"]
    return saida


# -- descrição dos campos ------------------------------------------------------------------
def _item(espec: dict) -> dict:
    """Descrição de um item de lista (uma folha int ou texto)."""
    saida = {"tipo": espec["tipo"], "minimo": espec.get("minimo"), "maximo": espec.get("maximo"),
             "forma": espec.get("forma"), "descricao": espec.get("descricao", "")}
    if espec["tipo"] == "texto" and espec.get("forma") in EXEMPLOS:
        saida["exemplo"] = EXEMPLOS[espec["forma"]]
    return saida


def _campo(caminho: str, espec: dict, rotulo: str, ajuda: str) -> dict:
    tipo = espec["tipo"]
    campo = {"caminho": caminho, "rotulo": rotulo, "ajuda": ajuda, "tipo": tipo, "minimo": None, "maximo": None,
             "opcoes": None, "item": None, "somente_cli": caminho in contrato.SOMENTE_CLI}
    if tipo == "int":
        campo.update(minimo=espec["minimo"], maximo=espec["maximo"], nulo=bool(espec.get("nulo")))
    elif tipo == "enum":
        campo["opcoes"] = list(espec["valores"])
    elif tipo == "texto":
        campo["forma"] = espec["forma"]
        if espec["forma"] in EXEMPLOS:
            campo["exemplo"] = EXEMPLOS[espec["forma"]]
    elif tipo == "lista":
        campo.update(minimo=espec["minimo"], maximo=espec["maximo"])
        if "tipo" in espec["item"]:
            campo["item"] = _item(espec["item"])
        else:
            campo["tipo"] = "lista_objeto"
            campo["item"] = {chave: _item(sub) for chave, sub in espec["item"].items()}
    return campo


def descrever() -> dict:
    """As seções do formulário no formato do catálogo (docs/painel.md, seção 12)."""
    folhas = config.chaves()
    secoes, usadas = [], set()
    for secao in textos()["secoes"]:
        campos = []
        for caminho, t in secao["chaves"].items():
            if caminho in folhas and caminho not in usadas:
                usadas.add(caminho)
                campos.append(_campo(caminho, folhas[caminho], t["rotulo"], t["ajuda"]))
        if campos:
            secoes.append({"id": secao["id"], "titulo": secao["titulo"], "descricao": secao["descricao"],
                           "campos": campos})
    sobra = [_campo(c, e, c, e.get("descricao") or c) for c, e in folhas.items() if c not in usadas]
    if sobra:
        secoes.append(dict(SECAO_OUTROS, campos=sobra))
    return {"secoes": secoes}


# -- valores e conferência -----------------------------------------------------------------
def valor(config_dados: dict, caminho: str):
    """O valor da folha `caminho` (`ssh.limiar_falhas`). KeyError se não existe."""
    atual = config_dados
    for parte in caminho.split("."):
        if not isinstance(atual, dict):
            raise KeyError(caminho)
        atual = atual[parte]
    return atual


def _por(dados: dict, caminho: str, novo) -> None:
    partes = caminho.split(".")
    for parte in partes[:-1]:
        dados = dados.setdefault(parte, {})
    dados[partes[-1]] = novo


def sha(config_dados: dict) -> str:
    """SHA-256 hexadecimal do JSON canônico do config."""
    return hashlib.sha256(modelos.canonico(config_dados).encode("utf-8")).hexdigest()


def _problema_rotulado(texto: str, rotulos: dict) -> str:
    """Limpa o problema do validador e põe o rótulo do campo quando acha o caminho no começo."""
    limpo = higiene.limpar(texto, MAX_PROBLEMA)
    achado = _E_CAMINHO.match(limpo)
    if achado and achado.group(1) in rotulos and rotulos[achado.group(1)] != achado.group(1):
        return higiene.limpar(f"{rotulos[achado.group(1)]}: {limpo}", MAX_PROBLEMA)
    return limpo


def _resposta(ok, problemas, diferencas, candidato, base) -> dict:
    return {"ok": ok, "problemas": problemas, "diferencas": diferencas, "candidato": candidato, "base_sha": base}


def _tem_nao_finito(valor, fundo: int = 0) -> bool:
    """Verdadeiro se houver float não finito (inf, nan) dentro do valor, ou aninhamento absurdo."""
    if fundo > 32:
        return True
    if isinstance(valor, float):
        return not math.isfinite(valor)
    if isinstance(valor, dict):
        return any(_tem_nao_finito(v, fundo + 1) for v in valor.values())
    if isinstance(valor, (list, tuple)):
        return any(_tem_nao_finito(v, fundo + 1) for v in valor)
    return False


def conferir(config_atual: dict, mudancas) -> dict:
    """Confere mudanças de config sem aplicar nada. Devolve ok, problemas, diferenças e o candidato."""
    base = sha(config_atual)
    if not isinstance(mudancas, dict):
        return _resposta(False, ["As mudanças devem vir como uma lista de campos e valores."], [], None, base)
    if len(mudancas) > MAX_MUDANCAS:
        return _resposta(False, [f"Mudanças demais de uma vez: no máximo {MAX_MUDANCAS} campos."], [], None, base)
    folhas, rotulos = config.chaves(), _rotulos()
    problemas = []
    for caminho in mudancas:
        nome = higiene.limpar(caminho, 80)
        if not isinstance(caminho, str) or caminho not in folhas:
            problemas.append(f"{nome}: campo desconhecido.")
        elif caminho in contrato.SOMENTE_CLI:
            problemas.append(f"{rotulos[caminho]} ({nome}): só pela linha de comando.")
        elif _tem_nao_finito(mudancas[caminho]):
            problemas.append(f"{rotulos[caminho]} ({nome}): número inválido (precisa ser finito).")
    if problemas:
        return _resposta(False, problemas, [], None, base)
    trabalho = modelos.descongelar(config_atual)  # cópia nova; as folhas são imutáveis
    for caminho, novo in mudancas.items():
        _por(trabalho, caminho, copy.deepcopy(novo))
    try:
        candidato = modelos.descongelar(config.validar(trabalho))
    except config.ConfigInvalida as e:
        problemas = [_problema_rotulado(p, rotulos) for p in e.problemas]
        candidato = None
    fonte = candidato if candidato is not None else trabalho
    diferencas = []
    for caminho in mudancas:
        try:
            antes = valor(config_atual, caminho)
        except KeyError:
            antes = None
        depois = valor(fonte, caminho)
        if modelos.canonico(antes) != modelos.canonico(depois):
            diferencas.append({"caminho": caminho, "rotulo": rotulos[caminho], "antes": modelos.descongelar(antes),
                               "depois": depois if candidato is not None else None})
    if not diferencas:
        problemas.append("Nada mudou: os valores novos são iguais aos atuais.")
    if candidato is not None and len(modelos.canonico(candidato).encode("utf-8")) > contrato.MAX_PEDIDO:
        problemas.append("O config novo ficou grande demais para enviar ao Guardião.")
    if problemas:
        return _resposta(False, problemas, diferencas, None, base)
    return _resposta(True, [], diferencas, candidato, base)
