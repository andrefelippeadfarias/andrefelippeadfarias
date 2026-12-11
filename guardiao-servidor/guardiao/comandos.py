"""Comandos do dono: o que chega pelo Telegram ou pelo arquivo de pedidos vira texto de volta.

Lista fechada (`principal.COMANDOS`), uma função por comando, argumentos validados aqui (são
entrada de fora). Toda ação criada aqui tem origem `dono`, passa pela política e vai ao executor;
a única exceção é o `ensaio`, de alvo constante (IP de documentação). `atender` nunca levanta:
erro vira texto curto com o nome do comando e a classe do erro, nunca a mensagem.
"""
from __future__ import annotations

import collections
import hashlib
import hmac
import ipaddress
import json
import os
import re
from pathlib import Path

from guardiao import config as config_mod
from guardiao import higiene, modelos, politica, principal, tempo
from guardiao.acoes import firewall
from guardiao.alertas import telegram
from guardiao.cerebro import avaliacao
from guardiao.estado import Armazem, ErroDiario
from guardiao.painel import contrato
from guardiao.sistema import EfeitoNegado
from guardiao.vigia import linha_de_base

ENSAIO_IP = "192.0.2.123"
ENSAIO_DURACAO = "1min"
ARQUIVO_PROPOSTA = "linha-de-base.proposta.json"
ARQUIVO_BASE = "linha-de-base.json"
ARQUIVO_AVALIACAO = "avaliacao.json"
VERSAO_ARQUIVO = 1
MAX_MINUTOS = 60
_ID = re.compile(r"[a-z0-9-]{1,64}")

ARQUIVO_CHECKLIST = "checklist.json"
MAX_COPIAS_CONFIG = 10
MAX_RESUMO = 60
MAX_ITEM_LISTA = 80          # cada item de lista mostrado na confirmação
MAX_LINHAS_CONFIRMAR = 30    # acima disso a mudança não se confirma pelo painel
MAX_TEXTO_CONFIRMAR = 3000
GRANDE_DEMAIS = "mudança grande demais para confirmar pelo painel: mude em partes ou pela linha de comando"
ORIGENS_DE_CONFIRMACAO = ("telegram", "cli")

TEXTO_DIARIO = "o diário não grava: nada foi feito"
TEXTO_DESCONHECIDO = "comando desconhecido"


class Recusa(Exception):
    """Argumento ou situação recusada; a mensagem é nossa (nunca traz o valor recebido)."""


# -- argumentos -------------------------------------------------------------------------
def _argumento(argumentos, nome: str):
    if not isinstance(argumentos, dict) or nome not in argumentos:
        raise Recusa(f"falta o argumento '{nome}'")
    return argumentos[nome]


def _ip(argumentos) -> str:
    valor = _argumento(argumentos, "ip")
    ip = higiene.ip_canonico(valor) if isinstance(valor, str) else None
    if not ip:
        raise Recusa("IP inválido: mande um endereço só, como 203.0.113.9")
    return ip


def _minutos(argumentos) -> int:
    valor = _argumento(argumentos, "minutos")
    if isinstance(valor, str) and valor.isdigit() and len(valor) <= 3:
        valor = int(valor)
    if isinstance(valor, bool) or not isinstance(valor, int) or not 1 <= valor <= MAX_MINUTOS:
        raise Recusa(f"minutos inválidos: use um número inteiro de 1 a {MAX_MINUTOS}")
    return valor


def _id(argumentos) -> str:
    valor = _argumento(argumentos, "id")
    if not isinstance(valor, str) or not _ID.fullmatch(valor):
        raise Recusa("id inválido: só letras minúsculas, dígitos e '-', até 64")
    return valor


def _modo(argumentos) -> str:
    valor = _argumento(argumentos, "modo")
    if not isinstance(valor, str) or valor not in principal.MODOS_DO_DONO:
        raise Recusa("modo inválido: use " + " ou ".join(principal.MODOS_DO_DONO))
    return valor


# -- auxiliares ---------------------------------------------------------------------------
def _agora_iso(amb) -> str:
    return tempo.iso(amb.relogio())


def _salvar_estado(amb, secao: str, campo: str, valor) -> None:
    est, _ = amb.estado()
    sec = est.get(secao) if isinstance(est.get(secao), dict) else {}
    est[secao] = dict(sec, **{campo: valor})
    amb.armazem.salvar(est)


def _base_aprovada(amb):
    dados, _ = Armazem(amb.pasta_dados, lambda: {"versao": linha_de_base.VERSAO}, nome=ARQUIVO_BASE).carregar()
    return linha_de_base.fatos_aprovados(dados)


def _resultado(amb, resultado: str) -> str:
    if resultado == "faria":
        modo = principal.modo_efetivo(amb)
        if modo == "observar":
            return "apenas registrado: o guardião está em modo observar"
        return f"apenas registrado: o modo {modo} não deixa mexer no servidor"
    return {
        "feito": "feito",
        "desfeito": "desfeito",
        "falhou": "falhou (veja o diário)",
        "incerto": "incerto: não deu para conferir se valeu",
        "divergente": "divergente: o servidor não ficou como devia",
    }.get(resultado, "resultado inesperado")


def _agir(amb, executor, tipo: str, alvo: dict, parametros: dict, evento: str, foto, memoria) -> tuple:
    """Monta a ação do dono, passa pela política e aplica ou nega. Devolve (resultado, texto)."""
    acao = modelos.nova_acao(tipo, alvo, parametros, evento, "dono", _agora_iso(amb))
    vigia = (memoria or {}).get("vigia") if isinstance(memoria, dict) else None
    situacao = politica.montar_situacao(amb.cfg, principal.modo_efetivo(amb), amb.relogio(), foto, _base_aprovada(amb),
                                        vigia, executor.feitas_na_hora(), executor.evidencias(), os.getpid(),
                                        executor.liberados())
    parecer = politica.avaliar(acao, situacao)
    if not parecer.permitida:
        executor.negar(acao, parecer)
        return "negado", f"a trava negou ({parecer.regra})"
    resultado = executor.aplicar(acao)
    return resultado, _resultado(amb, resultado)


# -- comandos ---------------------------------------------------------------------------
def _parar(amb, executor, argumentos, origem, foto, memoria) -> str:
    antes = principal.modo_efetivo(amb)
    try:
        amb.diario.registrar("modo", antes={"modo": antes}, depois={"modo": "parado"},
                             motivo=f"comando do dono ({origem})")
        aviso = ""
    except ErroDiario:
        aviso = " (o diário não gravou)"  # parar é a saída de emergência: para mesmo assim
    if not amb.arquivo_parar.exists():
        amb.arquivo_parar.touch(mode=0o600)
    return "parado: nada mais é feito até 'retomar'" + aviso


def _retomar(amb, executor, argumentos, origem, foto, memoria) -> str:
    principal.retomar(amb, f"comando do dono ({origem})")
    return f"retomado: modo {principal.modo_efetivo(amb)}"


def _mudar_modo(amb, executor, argumentos, origem, foto, memoria) -> str:
    novo = _modo(argumentos)
    try:
        principal.mudar_modo(amb, novo, f"comando do dono ({origem})")
    except principal.ModoRecusado as e:
        if e.faltas:
            return "proteger recusado. Falta:\n" + "\n".join(f"- {f}" for f in e.faltas)
        return "modo recusado"
    return f"modo {novo} guardado; vale agora: {principal.modo_efetivo(amb)}"


def _desfazer(amb, executor, argumentos, origem, foto, memoria) -> str:
    resultado = executor.desfazer(_id(argumentos), em_qualquer_modo=True)
    if resultado == "falhou":
        return "desfazer: falhou (a ação não está valendo ou não tem volta; veja o diário)"
    return "desfazer: " + _resultado(amb, resultado)


def _desbloquear(amb, executor, argumentos, origem, foto, memoria) -> str:
    ip = _ip(argumentos)
    _, texto = _agir(amb, executor, "desbloquear_ip", {"ip": ip}, {}, "", foto, memoria)
    return "desbloquear: " + texto


def _soltar_tudo(amb, executor, argumentos, origem, foto, memoria) -> str:
    _, texto = _agir(amb, executor, "soltar_tudo", {}, {}, "", foto, memoria)
    return "soltar tudo: " + texto


def _isolar(amb, executor, argumentos, origem, foto, memoria) -> str:
    minutos = _minutos(argumentos)
    _, texto = _agir(amb, executor, "isolar_servidor", {}, {"minutos": minutos}, "", foto, memoria)
    return f"isolar por {minutos} min: " + texto


def _encerrar(amb, executor, argumentos, origem, foto, memoria) -> str:
    ident = _id(argumentos)
    item = next((i for i in executor.ativas() if i["acao"].get("id") == ident
                 and i["acao"].get("tipo") == "congelar_processo"), None)
    if item is None:
        return "encerrar: esse id não é de um processo congelado que está valendo"
    alvo = modelos.descongelar(item["acao"]["alvo"])
    evento = item["acao"].get("evento") or ""
    chave = (alvo.get("pid"), alvo.get("inicio"), alvo.get("boot_id"))
    if chave not in executor.evidencias():
        # a política só deixa encerrar com evidência guardada: guarda antes
        resultado, texto = _agir(amb, executor, "coletar_evidencias", dict(alvo), {}, evento, foto, memoria)
        if resultado != "feito":
            return "encerrar: as evidências não foram guardadas, nada foi encerrado: " + texto
    _, texto = _agir(amb, executor, "encerrar_processo", dict(alvo), {}, evento, foto, memoria)
    return "encerrar: " + texto


def _contagem(base) -> dict:
    return {tipo: len(itens) for tipo, itens in sorted(base["fatos"].items())}


def _aprovar_base(amb, executor, argumentos, origem, foto, memoria) -> str:
    propostas = Armazem(amb.pasta_dados, lambda: {"versao": linha_de_base.VERSAO}, nome=ARQUIVO_PROPOSTA)
    if not propostas.arquivo.exists():
        return "não há proposta de linha de base: rode 'guardiao linha-de-base criar' antes"
    proposta, origem_arq = propostas.carregar()
    if origem_arq != "ok" or not linha_de_base.integra(proposta):
        return "aprovar base: recusado, a proposta está adulterada ou malformada; crie outra"
    agora = amb.relogio()
    base = linha_de_base.aprovar(proposta, agora)
    amb.diario.registrar("base_aprovada", depois={"fatos": _contagem(base), "impressao": base["impressao"]},
                         motivo=f"comando do dono ({origem})")
    Armazem(amb.pasta_dados, lambda: {"versao": linha_de_base.VERSAO}, nome=ARQUIVO_BASE).salvar(base)
    _salvar_estado(amb, "linha_de_base", "aprovada_em", base["aprovada_em"])
    for arquivo in (propostas.arquivo, propostas.copia):
        if arquivo.exists():
            arquivo.unlink()
    total = sum(_contagem(base).values())
    return f"linha de base aprovada: {total} fatos de {len(base['fatos'])} tipos"


def _testar_alerta(amb, executor, argumentos, origem, foto, memoria) -> str:
    ok, motivo = telegram.testar(amb)
    if not ok:
        return "teste do Telegram falhou: " + motivo
    _salvar_estado(amb, "telegram", "testado_em", _agora_iso(amb))
    return "teste do Telegram certo: " + motivo


def _registrar_avaliacao(amb, executor, argumentos, origem, foto, memoria) -> str:
    arquivo = Armazem(amb.pasta_dados, lambda: {"versao": VERSAO_ARQUIVO}, nome=ARQUIVO_AVALIACAO)
    if not arquivo.arquivo.exists():
        return "não há avaliação para registrar: rode 'guardiao avaliar-modelo' antes"
    dados, origem_arq = arquivo.carregar()
    resultado = dados.get("resultado")
    modelo, digest = dados.get("modelo"), dados.get("digest")
    if origem_arq != "ok" or not isinstance(resultado, dict) or not resultado \
            or not all(isinstance(m, dict) and isinstance(m.get("aprovada"), bool) for m in resultado.values()) \
            or not isinstance(modelo, str) or not modelo or not isinstance(digest, str) or not digest:
        return "registrar avaliação: recusado, o arquivo da avaliação está malformado"

    def apagar():
        for caminho in (arquivo.arquivo, arquivo.copia):
            if caminho.exists():
                caminho.unlink()
    if modelo != amb.cfg["ollama"]["modelo"]:
        apagar()
        return ("registrar avaliação: recusado, o modelo do config mudou depois da avaliação; "
                "rode 'guardiao avaliar-modelo' de novo")
    atual = avaliacao.digest_atual(amb, modelo)
    if atual is None:
        return "registrar avaliação: não consegui conferir o modelo no Ollama; tente de novo"
    if atual != digest:
        apagar()
        return ("registrar avaliação: recusado, o modelo instalado não é mais o que foi avaliado; "
                "rode 'guardiao avaliar-modelo' de novo")
    cerebro = avaliacao.gravar(amb, resultado, digest=digest)
    apagar()
    return "avaliação registrada: perguntas liberadas " + ", ".join(cerebro["liberadas"])


def _propor_base(amb, executor, argumentos, origem, foto, memoria) -> str:
    if foto is None:
        raise Recusa("ainda não há fotografia do servidor; tente de novo em alguns minutos")
    faltam = [t for t in linha_de_base._tipos_da_base() if t not in foto.fatos and t not in foto.erros]
    if faltam:
        raise Recusa(f"ainda não coletei tudo (faltam: {', '.join(faltam)}); tente de novo em alguns minutos")
    base = linha_de_base.criar(foto, amb.relogio())
    Armazem(amb.pasta_dados, lambda: {"versao": linha_de_base.VERSAO}, nome=ARQUIVO_PROPOSTA).salvar(base)
    total = sum(len(itens) for itens in base["fatos"].values())
    return (f"proposta de linha de base gravada: {total} fatos de {len(base['fatos'])} tipos; "
            "revise e peça a aprovação")


def _rodar_checklist(amb, executor, argumentos, origem, foto, memoria) -> str:
    if foto is None:
        raise Recusa("ainda não há fotografia do servidor; tente de novo em alguns minutos")
    from guardiao import checklist
    resultados = checklist.verificar(foto, _base_aprovada(amb), amb.cfg)
    Armazem(amb.pasta_dados, lambda: {"versao": VERSAO_ARQUIVO}, nome=ARQUIVO_CHECKLIST).salvar(
        {"versao": VERSAO_ARQUIVO, "quando": _agora_iso(amb), "resultados": [r.para_dict() for r in resultados]})
    falharam = sum(1 for r in resultados if r.veredito == "falhou")
    return f"checklist: {falharam} falharam de {len(resultados)}"


# -- config pelo painel -------------------------------------------------------------------
def sha_do_config(cfg) -> str:
    """SHA-256 da forma canônica do config (o mesmo cálculo do instantâneo)."""
    return hashlib.sha256(modelos.canonico(modelos.descongelar(cfg)).encode("utf-8")).hexdigest()


def _folha(dados, caminho: str):
    for parte in caminho.split("."):
        if not isinstance(dados, dict) or parte not in dados:
            return None
        dados = dados[parte]
    return dados


def _resumir(valor) -> str:
    try:
        texto = json.dumps(valor, ensure_ascii=False, sort_keys=True, default=str)
    except (TypeError, ValueError):
        texto = "?"
    return higiene.limpar(texto, MAX_RESUMO)


def _e_lista_de_redes(caminho: str) -> bool:
    espec = config_mod.chaves().get(caminho) or {}
    item = espec.get("item") if espec.get("tipo") == "lista" else None
    return isinstance(item, dict) and item.get("tipo") == "texto" and item.get("forma") in ("rede", "rede_cdn")


def _item_de_lista(item, redes: bool) -> str:
    """Um item de lista como o dono vê: texto limpo, objeto em JSON canônico, rede larga com o tamanho."""
    if isinstance(item, str):
        texto = higiene.limpar(item, MAX_ITEM_LISTA)
        if redes:
            try:
                rede = ipaddress.ip_network(item, strict=False)
            except ValueError:
                rede = None
            if rede is not None and rede.num_addresses > 1:
                texto += f" ({rede.num_addresses:,} endereços)".replace(",", ".")
        return texto
    try:
        bruto = json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    except (TypeError, ValueError):
        bruto = "?"
    return higiene.limpar(bruto, MAX_ITEM_LISTA)


def _chave_de_item(item) -> str:
    try:
        return json.dumps(item, ensure_ascii=False, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return repr(item)


def _linhas_de_lista(caminho: str, antes, depois) -> list:
    """Diferença item a item ("entra" e "sai"); nunca resume em "N itens"."""
    antes = list(antes) if isinstance(antes, (list, tuple)) else []
    depois = list(depois) if isinstance(depois, (list, tuple)) else []
    redes = _e_lista_de_redes(caminho)
    sobra_antes = collections.Counter(_chave_de_item(i) for i in antes)
    sobra_depois = collections.Counter(_chave_de_item(i) for i in depois)
    comuns = sobra_antes & sobra_depois
    saem, entram = [], []
    for origem, destino in ((antes, saem), (depois, entram)):
        ja = collections.Counter()
        for item in origem:
            chave = _chave_de_item(item)
            ja[chave] += 1
            if ja[chave] > comuns[chave]:
                destino.append(item)
    linhas = [f"{caminho}: sai {_item_de_lista(i, redes)}" for i in saem]
    linhas += [f"{caminho}: entra {_item_de_lista(i, redes)}" for i in entram]
    return linhas or [f"{caminho}: os mesmos itens em outra ordem"]


def _linhas_da_mudanca(caminho: str, antes, depois) -> list:
    if isinstance(antes, (list, tuple)) or isinstance(depois, (list, tuple)):
        return _linhas_de_lista(caminho, antes, depois)
    return [f"{caminho}: {_resumir(antes)} -> {_resumir(depois)}"]


def conferir_config(amb, config_novo, base_sha) -> tuple:
    """Confere o config pedido pelo painel sem gravar nada. (ok, texto, linhas de antes e depois)."""
    ok, texto, _novo, linhas = _conferir(amb, config_novo, base_sha)
    return ok, texto, linhas


def _conferir(amb, config_novo, base_sha) -> tuple:
    arquivo = amb.arquivo_config
    if arquivo is None or not Path(arquivo).is_file():
        return False, "não sei de onde veio o config em vigor; mude pela linha de comando", None, []
    if not isinstance(base_sha, str) or not hmac_igual(base_sha, sha_do_config(amb.cfg)):
        return False, "o config mudou depois que você abriu o formulário; confira de novo", None, []
    if not isinstance(config_novo, dict):
        return False, "config inválido: esperado um objeto", None, []
    try:
        novo = config_mod.validar(config_novo)
    except config_mod.ConfigInvalida as e:
        problemas = "; ".join(higiene.limpar(str(p), 200) for p in list(e.problemas)[:3])
        return False, "config inválido: " + problemas, None, []
    antes, depois = modelos.descongelar(amb.cfg), modelos.descongelar(novo)
    mudaram = [c for c in sorted(config_mod.chaves()) if _folha(antes, c) != _folha(depois, c)]
    proibidas = [c for c in mudaram if c in contrato.SOMENTE_CLI]
    if proibidas:
        return False, "estas chaves só mudam pela linha de comando: " + ", ".join(proibidas), None, []
    if not mudaram:
        return False, "nada mudou no config", None, []
    linhas = [linha for c in mudaram for linha in _linhas_da_mudanca(c, _folha(antes, c), _folha(depois, c))]
    if len(linhas) > MAX_LINHAS_CONFIRMAR or sum(len(x) + 1 for x in linhas) > MAX_TEXTO_CONFIRMAR:
        return False, GRANDE_DEMAIS, None, []
    return True, f"{len(mudaram)} mudanças conferidas", depois, linhas


def hmac_igual(a: str, b: str) -> bool:
    """Comparação de textos em tempo constante (texto fora do ASCII nunca confere)."""
    try:
        return hmac.compare_digest(a.encode("ascii"), b.encode("ascii"))
    except UnicodeEncodeError:
        return False


def _gravar_atomico(caminho: Path, bruto: bytes) -> None:
    temporario = caminho.with_name(f".{caminho.name}.{os.getpid()}.novo")
    try:
        os.unlink(temporario)
    except FileNotFoundError:
        pass
    fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        try:
            os.fchmod(fd, 0o600)
            dados = bruto
            while dados:
                dados = dados[os.write(fd, dados):]
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporario, caminho)
    except BaseException:
        try:
            os.unlink(temporario)
        except OSError:
            pass
        raise


def _guardar_copia(arquivo: Path, agora) -> None:
    """config.json.antes-<instante>, 0600; ficam só as MAX_COPIAS_CONFIG mais novas."""
    marca = tempo.iso(agora).replace("-", "").replace(":", "")
    _gravar_atomico(arquivo.with_name(f"{arquivo.name}.antes-{marca}"), arquivo.read_bytes())
    copias = sorted(c for c in arquivo.parent.glob(arquivo.name + ".antes-*") if c.is_file() and not c.is_symlink())
    for velha in copias[:-MAX_COPIAS_CONFIG]:
        try:
            velha.unlink()
        except OSError:
            pass


def aplicar_config(amb, config_novo, base_sha) -> tuple:
    """Grava o config pedido pelo painel (já confirmado). (ok, texto, caminhos que mudaram)."""
    ok, texto, depois, linhas = _conferir(amb, config_novo, base_sha)
    if not ok:
        return False, texto, []
    caminhos = [linha.split(": ", 1)[0] for linha in linhas]
    arquivo = Path(amb.arquivo_config)
    bruto = (json.dumps(depois, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    try:
        _guardar_copia(arquivo, amb.relogio())
        amb.diario.registrar("config", depois={"caminhos": caminhos}, motivo="painel")
        _gravar_atomico(arquivo, bruto)
    except ErroDiario:
        return False, TEXTO_DIARIO, []
    except OSError as e:
        return False, f"não consegui gravar o config ({type(e).__name__})", []
    return True, f"config gravado: {len(caminhos)} mudanças; o guardião recarrega agora", caminhos


# -- ensaio -----------------------------------------------------------------------------
def _presente(amb, conjunto: str, elemento: str):
    s = amb.leitor.rodar("nft_elemento_ip", conjunto=conjunto, ip=elemento)
    if not s.ok or s.codigo not in (0, 1):
        return None
    return s.codigo == 0


def _ensaio(amb, executor, argumentos, origem, foto, memoria) -> str:
    modo = principal.modo_efetivo(amb)
    if modo in ("parado", "contencao"):
        return f"ensaio recusado: o guardião está em modo {modo}"
    efeitos = principal.efeitos_de_ensaio(amb, firewall.validadores(amb.cfg))
    acao = modelos.nova_acao("bloquear_ip", {"ip": ENSAIO_IP}, {"duracao": ENSAIO_DURACAO}, "", "dono",
                             _agora_iso(amb))
    conjunto, elemento = firewall.elemento_ip("banidos", ENSAIO_IP)
    linhas = []

    def falhar(passo: str) -> str:
        amb.diario.registrar("falhou", acao=acao.para_dict(), motivo=passo)
        linhas.append(f"falhou: {passo}")
        try:
            efeitos.rodar("nft_desfazer", entrada=firewall.linha_remocao(conjunto, elemento) + "\n")
        except EfeitoNegado:
            pass
        linhas.append("o ensaio NÃO foi marcado")
        return "\n".join(linhas)

    lida = amb.leitor.rodar("nft_guardiao")
    if not lida.ok:
        if lida.codigo != 1:
            return "ensaio: não deu para ler a tabela do firewall; nada foi feito"
        script = firewall.script_da_tabela(amb.cfg, list(amb.cfg["administradores"]["ips"]),
                                           [ip for lista in (amb.cfg.get("essenciais") or {}).values()
                                            if isinstance(lista, list) for ip in lista], [], {}, amb.relogio())
        try:
            s = efeitos.rodar("nft_aplicar", entrada=script)
        except EfeitoNegado:
            return "ensaio: a criação da tabela foi negada; nada foi feito"
        if not s.ok:
            return "ensaio: não deu para criar a tabela do firewall; nada foi feito"
        linhas.append("tabela do firewall criada")
    else:
        linhas.append("tabela do firewall presente")
    amb.diario.registrar("intencao", acao=acao.para_dict(), motivo="ensaio")
    segundos = tempo.segundos(ENSAIO_DURACAO)
    try:
        s = efeitos.rodar("nft_aplicar", entrada=firewall.linha_bloqueio(conjunto, elemento,
                                                                         tempo.nft_restante(segundos)) + "\n")
    except EfeitoNegado:
        return falhar("bloqueio negado")
    if not s.ok:
        return falhar("o nft recusou o bloqueio")
    if _presente(amb, conjunto, elemento) is not True:
        return falhar("o bloqueio não apareceu no firewall")
    amb.diario.registrar("feito", acao=acao.para_dict(), motivo="ensaio",
                         depois={"elementos": [f"{conjunto} {elemento}"], "timeout_s": segundos})
    linhas.append(f"bloqueio de {ENSAIO_IP} aplicado e conferido")
    try:
        s = efeitos.rodar("nft_desfazer", entrada=firewall.linha_remocao(conjunto, elemento) + "\n")
    except EfeitoNegado:
        return falhar("remoção negada")
    if not s.ok or _presente(amb, conjunto, elemento) is not False:
        return falhar("o bloqueio não saiu do firewall")
    amb.diario.registrar("desfeito", acao=acao.para_dict(), motivo="ensaio",
                         depois={"elementos": [f"{conjunto} {elemento}"]})
    linhas.append("bloqueio removido e conferido")
    _salvar_estado(amb, "ensaio", "feito_em", _agora_iso(amb))
    linhas.append("ensaio marcado como feito")
    return "\n".join(linhas)


COMANDOS = {
    "parar": _parar,
    "retomar": _retomar,
    "modo": _mudar_modo,
    "desfazer": _desfazer,
    "desbloquear": _desbloquear,
    "soltar_tudo": _soltar_tudo,
    "isolar": _isolar,
    "encerrar": _encerrar,
    "aprovar_base": _aprovar_base,
    "testar_alerta": _testar_alerta,
    "ensaio": _ensaio,
    "registrar_avaliacao": _registrar_avaliacao,
    "propor_base": _propor_base,
    "rodar_checklist": _rodar_checklist,
}


def atender(amb, executor, comando, argumentos, origem, foto=None, memoria=None) -> str:
    """Atende um comando do dono e devolve o texto da resposta. Nunca levanta."""
    if not isinstance(comando, str) or comando not in COMANDOS:
        return TEXTO_DESCONHECIDO
    if comando in contrato.COMANDOS_SO_DO_PAINEL:
        if origem != contrato.ORIGEM:
            return TEXTO_DESCONHECIDO
    elif comando not in principal.COMANDOS:
        return TEXTO_DESCONHECIDO
    if comando in contrato.COMANDOS_DE_CONFIRMACAO and origem not in ORIGENS_DE_CONFIRMACAO:
        return TEXTO_DESCONHECIDO
    origem = origem if isinstance(origem, str) and re.fullmatch(r"[a-z_]{1,20}", origem) else "desconhecida"
    try:
        return COMANDOS[comando](amb, executor, argumentos, origem, foto, memoria)
    except Recusa as e:
        return f"{comando}: {e}"
    except ErroDiario:
        return TEXTO_DIARIO
    except Exception as e:  # noqa: BLE001 - a mensagem pode trazer dado de fora: só a classe
        return f"{comando}: erro interno ({type(e).__name__})"


__all__ = ["atender", "aplicar_config", "conferir_config", "sha_do_config", "hmac_igual", "COMANDOS", "ENSAIO_IP",
           "ENSAIO_DURACAO", "TEXTO_DIARIO", "TEXTO_DESCONHECIDO"]
