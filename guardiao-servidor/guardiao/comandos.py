"""Comandos do dono: o que chega pelo Telegram ou pelo arquivo de pedidos vira texto de volta.

Lista fechada (`principal.COMANDOS`), uma função por comando, argumentos validados aqui (são
entrada de fora). Toda ação criada aqui tem origem `dono`, passa pela política e vai ao executor;
a única exceção é o `ensaio`, de alvo constante (IP de documentação). `atender` nunca levanta:
erro vira texto curto com o nome do comando e a classe do erro, nunca a mensagem.
"""
from __future__ import annotations

import os
import re

from guardiao import higiene, modelos, politica, principal, tempo
from guardiao.acoes import firewall
from guardiao.alertas import telegram
from guardiao.cerebro import avaliacao
from guardiao.estado import Armazem, ErroDiario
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
}


def atender(amb, executor, comando, argumentos, origem, foto=None, memoria=None) -> str:
    """Atende um comando do dono e devolve o texto da resposta. Nunca levanta."""
    if not isinstance(comando, str) or comando not in principal.COMANDOS or comando not in COMANDOS:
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


__all__ = ["atender", "COMANDOS", "ENSAIO_IP", "ENSAIO_DURACAO", "TEXTO_DIARIO", "TEXTO_DESCONHECIDO"]
