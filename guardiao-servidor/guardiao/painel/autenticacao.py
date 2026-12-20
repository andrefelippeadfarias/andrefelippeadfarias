"""Senha e sessões do painel.

Módulo puro: relógio e sorteio chegam por parâmetro. A senha fica num arquivo
`senha.json` com o resumo scrypt (seção 6 de docs/painel.md). As sessões vivem só
em memória, guardadas pelo SHA-256 do cookie, nunca pelo segredo cru.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import stat
import threading

TAMANHO_MINIMO = 12
TAMANHO_MAXIMO = 256
N_PADRAO = 32768
R_PADRAO = 8
P_PADRAO = 1
BYTES_SAL = 16
BYTES_RESUMO = 32
MEMORIA_MAXIMA = 64 * 1024 * 1024
LIMITE_ARQUIVO = 4096
_CHAVES = {"versao", "algoritmo", "n", "r", "p", "sal", "resumo"}
_HEX_SAL = re.compile(r"[0-9a-f]{%d}" % (BYTES_SAL * 2))
_HEX_RESUMO = re.compile(r"[0-9a-f]{%d}" % (BYTES_RESUMO * 2))
_HEX_COOKIE = re.compile(r"[0-9a-f]{64}")
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)

INTERVALOS = (1, 2, 4, 8, 16, 30)
ZERAR_APOS_S = 900


class SenhaFraca(ValueError):
    """Senha que não serve para o painel."""


def _inteiro(valor) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _resumir(senha: str, sal: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(senha.encode("utf-8"), salt=sal, n=n, r=r, p=p, maxmem=MEMORIA_MAXIMA,
                          dklen=BYTES_RESUMO)


def criar_registro(senha: str, sorteio, n: int = N_PADRAO) -> dict:
    """Monta o registro da senha. Levanta `SenhaFraca` se a senha não serve."""
    if not isinstance(senha, str) or not senha.strip():
        raise SenhaFraca(f"A senha precisa de pelo menos {TAMANHO_MINIMO} caracteres.")
    if len(senha) < TAMANHO_MINIMO:
        raise SenhaFraca(f"A senha precisa de pelo menos {TAMANHO_MINIMO} caracteres.")
    if len(senha) > TAMANHO_MAXIMO:
        raise SenhaFraca(f"A senha pode ter no máximo {TAMANHO_MAXIMO} caracteres.")
    if not _n_valido(n):
        raise ValueError("n fora dos limites")
    sal = bytes(sorteio(BYTES_SAL))
    if len(sal) != BYTES_SAL:
        raise ValueError("sorteio devolveu tamanho errado")
    resumo = _resumir(senha, sal, n, R_PADRAO, P_PADRAO)
    return {"versao": 1, "algoritmo": "scrypt", "n": n, "r": R_PADRAO, "p": P_PADRAO,
            "sal": sal.hex(), "resumo": resumo.hex()}


def _n_valido(n) -> bool:
    return _inteiro(n) and 2 ** 14 <= n <= 2 ** 17 and (n & (n - 1)) == 0


def registro_valido(registro) -> bool:
    """Confere a forma exata do registro."""
    if not isinstance(registro, dict) or set(registro) != _CHAVES:
        return False
    return (_inteiro(registro["versao"]) and registro["versao"] == 1
            and registro["algoritmo"] == "scrypt"
            and _n_valido(registro["n"])
            and _inteiro(registro["r"]) and registro["r"] == R_PADRAO
            and _inteiro(registro["p"]) and registro["p"] == P_PADRAO
            and isinstance(registro["sal"], str) and _HEX_SAL.fullmatch(registro["sal"]) is not None
            and isinstance(registro["resumo"], str) and _HEX_RESUMO.fullmatch(registro["resumo"]) is not None)


def conferir_senha(registro, senha) -> bool:
    """True se a senha confere com o registro. Comparação em tempo constante."""
    if not registro_valido(registro) or not isinstance(senha, str) or len(senha) > TAMANHO_MAXIMO:
        return False
    try:
        calculado = _resumir(senha, bytes.fromhex(registro["sal"]), registro["n"], registro["r"], registro["p"])
    except (ValueError, MemoryError, UnicodeError):
        return False
    return hmac.compare_digest(calculado, bytes.fromhex(registro["resumo"]))


def ler_registro(caminho) -> dict | None:
    """Lê `senha.json` (sem seguir link, até 4 KiB). Qualquer problema: None."""
    try:
        fd = os.open(caminho, os.O_RDONLY | _O_NOFOLLOW | _O_CLOEXEC)
    except (OSError, TypeError, ValueError):
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > LIMITE_ARQUIVO:
            return None
        dados = os.read(fd, LIMITE_ARQUIVO + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    if len(dados) > LIMITE_ARQUIVO:
        return None
    try:
        registro = json.loads(dados.decode("utf-8"))
    except (ValueError, UnicodeError):
        return None
    return registro if registro_valido(registro) else None


def gravar_registro(caminho, registro) -> None:
    """Grava o registro de forma atômica: temporário na mesma pasta, 0640, grupo da pasta, rename."""
    if not registro_valido(registro):
        raise ValueError("registro inválido")
    caminho = os.fspath(caminho)
    pasta = os.path.dirname(os.path.abspath(caminho))
    info_pasta = os.stat(pasta)
    if not stat.S_ISDIR(info_pasta.st_mode):
        raise NotADirectoryError("a pasta da senha não existe")
    temporario = os.path.join(pasta, "." + os.path.basename(caminho) + ".tmp")
    dados = (json.dumps(registro, sort_keys=True) + "\n").encode("utf-8")
    try:
        os.unlink(temporario)  # resto de gravação que falhou antes
    except FileNotFoundError:
        pass
    fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW | _O_CLOEXEC, 0o600)
    try:
        try:
            os.fchmod(fd, 0o640)
            if os.fstat(fd).st_gid != info_pasta.st_gid:
                os.fchown(fd, -1, info_pasta.st_gid)
            vista = memoryview(dados)
            while vista:
                vista = vista[os.write(fd, vista):]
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
    try:
        fd_pasta = os.open(pasta, os.O_RDONLY | _O_CLOEXEC)
    except OSError:
        return
    try:
        os.fsync(fd_pasta)
    except OSError:
        pass
    finally:
        os.close(fd_pasta)


def definir_senha_interativo(caminho, entrada, saida, sorteio) -> int:
    """Pede a senha duas vezes e grava. Devolve 0 se gravou, 1 se não. A senha nunca vai para `saida`."""
    senha = entrada("Nova senha do painel: ")
    repeticao = entrada("Repita a senha: ")
    if not isinstance(senha, str) or not isinstance(repeticao, str) or not hmac.compare_digest(
            senha.encode("utf-8", "surrogatepass"), repeticao.encode("utf-8", "surrogatepass")):
        saida("As duas senhas são diferentes. Nada foi gravado.")
        return 1
    try:
        registro = criar_registro(senha, sorteio)
    except SenhaFraca:
        saida(f"Senha fraca: use de {TAMANHO_MINIMO} a {TAMANHO_MAXIMO} caracteres, não só espaços. "
              "Nada foi gravado.")
        return 1
    gravar_registro(caminho, registro)
    saida("Senha do painel gravada.")
    return 0


class Porteiro:
    """Atraso crescente entre tentativas de entrada (uma contagem só)."""

    def __init__(self, relogio):
        self._relogio = relogio
        self._trava = threading.Lock()
        self._erros = 0
        self._ultimo_erro = None
        self._liberado_em = 0.0

    def _zerar_se_velho(self, agora: float) -> None:
        if self._ultimo_erro is not None and agora - self._ultimo_erro >= ZERAR_APOS_S:
            self._erros, self._ultimo_erro, self._liberado_em = 0, None, 0.0

    def espera(self) -> float:
        """Segundos que faltam para poder tentar (0 se já pode)."""
        with self._trava:
            agora = self._relogio()
            self._zerar_se_velho(agora)
            return max(0.0, self._liberado_em - agora)

    def errou(self) -> int:
        """Conta mais um erro seguido, arma o intervalo e devolve os erros seguidos."""
        with self._trava:
            agora = self._relogio()
            self._zerar_se_velho(agora)
            self._erros += 1
            self._ultimo_erro = agora
            self._liberado_em = agora + INTERVALOS[min(self._erros, len(INTERVALOS)) - 1]
            return self._erros

    def acertou(self) -> None:
        """Zera a contagem."""
        with self._trava:
            self._erros, self._ultimo_erro, self._liberado_em = 0, None, 0.0


def _resumo_cookie(cookie) -> str | None:
    if not isinstance(cookie, str) or _HEX_COOKIE.fullmatch(cookie) is None:
        return None
    return hashlib.sha256(cookie.encode("ascii")).hexdigest()


class Sessoes:
    """Sessões em memória, guardadas pelo SHA-256 do cookie."""

    def __init__(self, relogio, sorteio, inatividade_s: int, teto_s: int = 12 * 3600, maximo: int = 5,
                 por_segundo: int = 20):
        self._relogio = relogio
        self._sorteio = sorteio
        self._inatividade_s = inatividade_s
        self._teto_s = teto_s
        self._maximo = maximo
        self._por_segundo = por_segundo
        self._trava = threading.Lock()
        self._sessoes = {}  # resumo do cookie -> dict da sessão

    def _achar(self, cookie):
        """Resumo e sessão válidos (já descarta as vencidas), ou (None, None). Chamar com a trava."""
        resumo = _resumo_cookie(cookie)
        if resumo is None:
            return None, None
        achado = None
        for chave in list(self._sessoes):
            if hmac.compare_digest(chave, resumo):
                achado = chave
        if achado is None:
            return None, None
        sessao = self._sessoes[achado]
        agora = self._relogio()
        if agora >= sessao["vence_inatividade"] or agora >= sessao["criada"] + self._teto_s:
            del self._sessoes[achado]
            return None, None
        return achado, sessao

    def ajustar_inatividade(self, segundos: int) -> None:
        """Muda o prazo sem uso (vale para as próximas renovações; as sessões abertas seguem até renovar)."""
        if isinstance(segundos, int) and not isinstance(segundos, bool) and segundos > 0:
            with self._trava:
                self._inatividade_s = segundos

    def abrir(self) -> tuple:
        """Abre uma sessão e devolve (cookie, csrf). No máximo, derruba a mais antiga."""
        cookie = bytes(self._sorteio(32)).hex()
        csrf = bytes(self._sorteio(32)).hex()
        if _HEX_COOKIE.fullmatch(cookie) is None or _HEX_COOKIE.fullmatch(csrf) is None:
            raise ValueError("sorteio devolveu tamanho errado")
        with self._trava:
            agora = self._relogio()
            while len(self._sessoes) >= self._maximo:
                mais_antiga = min(self._sessoes, key=lambda c: self._sessoes[c]["criada"])
                del self._sessoes[mais_antiga]
            self._sessoes[_resumo_cookie(cookie)] = {"csrf": csrf, "criada": agora,
                                                     "vence_inatividade": agora + self._inatividade_s,
                                                     "pedidos": set(), "batidas": []}
        return cookie, csrf

    def validar(self, cookie, renovar: bool):
        """A sessão (dict com `csrf` e `pedidos`) ou None. `renovar` empurra o prazo de inatividade."""
        with self._trava:
            _, sessao = self._achar(cookie)
            if sessao is not None and renovar:
                sessao["vence_inatividade"] = self._relogio() + self._inatividade_s
            return sessao

    def restante(self, cookie) -> int:
        """Segundos até a sessão vencer (0 se inválida)."""
        with self._trava:
            _, sessao = self._achar(cookie)
            if sessao is None:
                return 0
            fim = min(sessao["vence_inatividade"], sessao["criada"] + self._teto_s)
            return max(0, int(fim - self._relogio()))

    def csrf_confere(self, cookie, csrf) -> bool:
        """True se o csrf é o da sessão. Comparação em tempo constante."""
        if not isinstance(csrf, str) or _HEX_COOKIE.fullmatch(csrf) is None:
            return False
        with self._trava:
            _, sessao = self._achar(cookie)
            return sessao is not None and hmac.compare_digest(sessao["csrf"], csrf)

    def permitir(self, cookie) -> bool:
        """Limite de pedidos por segundo da sessão (janela deslizante de 1 s)."""
        with self._trava:
            _, sessao = self._achar(cookie)
            if sessao is None:
                return False
            agora = self._relogio()
            batidas = [b for b in sessao["batidas"] if agora - b < 1.0]
            if len(batidas) >= self._por_segundo:
                sessao["batidas"] = batidas
                return False
            batidas.append(agora)
            sessao["batidas"] = batidas
            return True

    def fechar(self, cookie) -> None:
        """Fecha a sessão (sem erro se já não existe)."""
        with self._trava:
            chave, _ = self._achar(cookie)
            if chave is not None:
                del self._sessoes[chave]

    def derrubar_todas(self) -> int:
        """Fecha todas as sessões e devolve quantas eram."""
        with self._trava:
            total = len(self._sessoes)
            self._sessoes.clear()
            return total

    def quantas(self) -> int:
        """Quantas sessões estão abertas e valendo."""
        with self._trava:
            agora = self._relogio()
            for chave in [c for c, s in self._sessoes.items()
                          if agora >= s["vence_inatividade"] or agora >= s["criada"] + self._teto_s]:
                del self._sessoes[chave]
            return len(self._sessoes)
