"""Ações sobre processos e sessões: congelar, descongelar, encerrar e encerrar sessão.

Sequência fixa: intenção no diário, efeito pelo `Efeitos` do modo, conferência pelo `Leitor`,
registro do resultado. `EfeitoNegado` vira `faria`. Nada controlado pelo processo (nome,
linha de comando) entra no diário: só pid, início, estado e motivos escritos aqui.
"""

from __future__ import annotations

from guardiao import principal
from guardiao.acoes import motivos
from guardiao.sistema import EfeitoNegado, ErroSistema, IdentidadeDivergente, inicio_do_stat

PASSO_S = 0.5
ESPERA_TERM_S = 5.0
ESPERA_KILL_S = 2.0
TENTATIVAS_CONFERENCIA = 5
PASSO_CONFERENCIA_S = 0.1
SUMIU = "sumiu"
PARADOS = ("T", "t")
TERMINADOS = ("Z", "X", "x")
JA_TERMINOU = "o processo já terminou"


def _registrar(amb, registro: str, acao, motivo: str = "", **campos) -> str:
    amb.diario.registrar(registro, acao=acao.para_dict(), motivo=motivo, **campos)
    return registro


def _falha(e: BaseException) -> str:
    return f"falha ao enviar o sinal ({type(e).__name__})"


def estado_do_processo(amb, pid: int, inicio: int):
    """Letra de estado de /proc/<pid>/stat; `SUMIU` se não existe, terminou ou o pid é de outro; None se ilegível."""
    try:
        texto = amb.leitor.ler_texto(f"/proc/{pid}/stat", 4096)
    except FileNotFoundError:
        return SUMIU
    except OSError:
        return None
    try:
        letra = texto.rsplit(")", 1)[1].split()[0]
        atual = inicio_do_stat(texto)
    except (IndexError, ValueError):
        return None
    if atual != inicio or letra in TERMINADOS:
        return SUMIU
    return letra


def _conferir(amb, pid: int, inicio: int, condicao):
    """Lê o estado até `condicao` valer (poucas vezes, com pausas curtas). Devolve o último estado lido."""
    estado = None
    for vez in range(TENTATIVAS_CONFERENCIA):
        if vez:
            amb.dormir(PASSO_CONFERENCIA_S)
        estado = estado_do_processo(amb, pid, inicio)
        if estado is not None and condicao(estado):
            return estado
    return estado


def _sinal(amb, acao, efeito: str, em_qualquer_modo: bool = False):
    """Envia o sinal. Devolve None se saiu, ou o nome do erro: faria, divergente, terminado, falha."""
    alvo = acao.alvo
    try:
        principal.efeitos_do_modo(amb, em_qualquer_modo=em_qualquer_modo).sinalizar(alvo["pid"], alvo["inicio"], efeito, alvo["boot_id"])
    except EfeitoNegado as e:
        return "faria", e.motivo[:200]
    except IdentidadeDivergente:
        return "divergente", "o pid agora é de outro processo; nenhum sinal enviado"
    except ProcessLookupError:
        return "terminado", motivos.marcar(JA_TERMINOU)
    except (ErroSistema, OSError, ValueError) as e:
        return "falha", _falha(e)
    return None


def congelar(amb, acao) -> str:
    """SIGSTOP no processo de identidade conferida; conferência: estado 'T' em /proc/<pid>/stat."""
    _registrar(amb, "intencao", acao)
    erro = _sinal(amb, acao, "sinal_parar")
    if erro is not None:
        tipo, motivo = erro
        return _registrar(amb, {"faria": "faria", "divergente": "divergente"}.get(tipo, "falhou"), acao, motivo)
    estado = _conferir(amb, acao.alvo["pid"], acao.alvo["inicio"], lambda e: e in PARADOS)
    if estado in PARADOS:
        return _registrar(amb, "feito", acao, depois={"estado": "parado"})
    if estado == SUMIU:
        return _registrar(amb, "incerto", acao, "o processo sumiu depois do sinal", depois={"estado": SUMIU})
    return _registrar(amb, "incerto", acao, "não deu para confirmar que o processo parou")


def descongelar(amb, acao, em_qualquer_modo: bool = False) -> str:
    """SIGCONT (classe desfazer: vale em contenção; pedido do dono, em qualquer modo); confere estado != 'T'."""
    _registrar(amb, "intencao", acao, "desfazer")
    erro = _sinal(amb, acao, "sinal_continuar", em_qualquer_modo or acao.origem == "dono")
    if erro is not None:
        tipo, motivo = erro
        if tipo == "terminado":
            return _registrar(amb, "desfeito", acao, JA_TERMINOU, depois={"estado": "ja_terminado"})
        return _registrar(amb, {"faria": "faria", "divergente": "divergente"}.get(tipo, "falhou"), acao, motivo)
    estado = _conferir(amb, acao.alvo["pid"], acao.alvo["inicio"], lambda e: e not in PARADOS)
    if estado is None:
        return _registrar(amb, "incerto", acao, "não deu para ler o processo de volta")
    if estado in PARADOS:
        return _registrar(amb, "divergente", acao, "o processo continua parado", depois={"estado": estado})
    return _registrar(amb, "desfeito", acao, depois={"estado": "terminado" if estado == SUMIU else "vivo"})


def _esperar_fim(amb, pid: int, inicio: int, segundos: float) -> bool:
    for _ in range(int(round(segundos / PASSO_S))):
        amb.dormir(PASSO_S)
        if estado_do_processo(amb, pid, inicio) == SUMIU:
            return True
    return False


def encerrar(amb, acao) -> str:
    """SIGTERM, espera até 5 s; se continua, SIGKILL e nova conferência. Não tem desfazer."""
    _registrar(amb, "intencao", acao)
    pid, inicio = acao.alvo["pid"], acao.alvo["inicio"]
    erro = _sinal(amb, acao, "sinal_encerrar")
    if erro is not None:
        tipo, motivo = erro
        if tipo == "terminado":
            return _registrar(amb, "feito", acao, JA_TERMINOU, depois={"estado": "ja_terminado"})
        return _registrar(amb, {"faria": "faria", "divergente": "divergente"}.get(tipo, "falhou"), acao, motivo)
    if _esperar_fim(amb, pid, inicio, ESPERA_TERM_S):
        return _registrar(amb, "feito", acao, depois={"estado": "terminado", "sinal": "sinal_encerrar"})
    erro = _sinal(amb, acao, "sinal_matar")
    if erro is not None:
        tipo, motivo = erro
        if tipo in ("terminado", "divergente"):  # morreu entre a espera e o SIGKILL (pid talvez reaproveitado)
            return _registrar(amb, "feito", acao, JA_TERMINOU if tipo == "terminado" else motivo,
                              depois={"estado": "terminado", "sinal": "sinal_encerrar"})
        return _registrar(amb, "falhou", acao, motivo)
    if _esperar_fim(amb, pid, inicio, ESPERA_KILL_S):
        return _registrar(amb, "feito", acao, depois={"estado": "terminado", "sinal": "sinal_matar"})
    return _registrar(amb, "incerto", acao, "o processo não sumiu depois do SIGKILL")


def _sessao_encerrada(amb, sessao: int):
    """True se a sessão não existe mais (ou está fechando); False se segue ativa; None se não deu para ver."""
    saida = amb.leitor.rodar("loginctl_sessao", sessao=sessao)
    if saida.ausente or saida.esgotou or saida.truncada:
        return None
    if not saida.ok:
        return True  # loginctl show-session de sessão inexistente sai com código 1
    return "State=closing" in saida.saida.splitlines()


def encerrar_sessao(amb, acao) -> str:
    """`loginctl terminate-session`; conferência: a sessão não existe mais."""
    _registrar(amb, "intencao", acao)
    texto = acao.alvo["sessao"]
    if not (texto.isascii() and texto.isdigit()) or int(texto) < 1:
        return _registrar(amb, "falhou", acao, motivos.marcar("id de sessão fora do formato numérico"))
    sessao = int(texto)
    try:
        saida = principal.efeitos_do_modo(amb).rodar("loginctl_encerrar_sessao", sessao=sessao)
    except EfeitoNegado as e:
        return _registrar(amb, "faria", acao, e.motivo[:200])
    except (ErroSistema, OSError, ValueError) as e:
        return _registrar(amb, "falhou", acao, f"falha ao encerrar a sessão ({type(e).__name__})")
    if saida.ausente:
        return _registrar(amb, "falhou", acao, "loginctl ausente")
    if not saida.ok:
        if _sessao_encerrada(amb, sessao) is True:
            return _registrar(amb, "falhou", acao, motivos.marcar("a sessão já tinha terminado"))
        return _registrar(amb, "falhou", acao, f"loginctl recusou (código {saida.codigo})")
    resultado = None
    for vez in range(TENTATIVAS_CONFERENCIA):
        if vez:
            amb.dormir(PASSO_S)
        resultado = _sessao_encerrada(amb, sessao)
        if resultado:
            return _registrar(amb, "feito", acao, depois={"estado": "encerrada"})
    if resultado is None:
        return _registrar(amb, "incerto", acao, "não deu para conferir a sessão")
    return _registrar(amb, "incerto", acao, "a sessão continua ativa")


ACOES = {
    "congelar_processo": (congelar, descongelar),
    "encerrar_processo": (encerrar, None),
    "encerrar_sessao": (encerrar_sessao, None),
}
