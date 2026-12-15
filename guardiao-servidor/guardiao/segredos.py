"""Segredos do guardião (token do Telegram, endereço do aviso de queda).

O segredo vive em arquivo do root com modo 0600 e, na memória, dentro de um
objeto que não se deixa imprimir. O valor nunca aparece em exceção, repr, log
ou diário: quem precisa dele chama `revelar()` no último instante.
"""

from __future__ import annotations

import os
import stat
from typing import Iterable

MASCARA = "***"
TAMANHO_MAX = 4096


class SegredoInvalido(Exception):
    """Arquivo de segredo ausente, com dono ou permissão errados, ou com conteúdo inválido.

    A mensagem cita o caminho e o motivo; nunca o conteúdo.
    """


class Segredo:
    """Guarda um valor sem deixá-lo vazar por `repr`, `str`, formatação ou serialização."""

    __slots__ = ("_revelar",)

    def __init__(self, valor: str):
        if not isinstance(valor, str) or not valor:
            raise SegredoInvalido("segredo vazio ou de tipo errado")
        object.__setattr__(self, "_revelar", lambda: valor)

    def revelar(self) -> str:
        """O valor de verdade. Use só no ponto em que ele sai para o destino certo."""
        return self._revelar()

    def __setattr__(self, nome, valor):
        raise AttributeError("Segredo é imutável")

    def __repr__(self) -> str:
        return f"Segredo({MASCARA})"

    __str__ = __repr__

    def __format__(self, especificacao: str) -> str:
        return repr(self)

    def __reduce__(self):
        raise TypeError("Segredo não pode ser serializado")


def ler_segredo(caminho, uid_dono: int = 0, tamanho_max: int = TAMANHO_MAX) -> Segredo:
    """Lê um segredo de arquivo, recusando qualquer coisa fora do combinado.

    Só arquivo regular, do dono esperado (root), sem nenhuma permissão além de 0600,
    aberto sem seguir link. O conteúdo é uma linha de ASCII visível, sem espaços.
    `uid_dono` existe para o teste, que não roda como root.
    """
    caminho = os.fspath(caminho)
    try:
        fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as e:
        raise SegredoInvalido(f"não foi possível abrir {caminho}: {e.strerror or 'erro'}") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise SegredoInvalido(f"{caminho} não é arquivo regular")
        if info.st_uid != uid_dono:
            raise SegredoInvalido(f"{caminho} pertence ao uid {info.st_uid}; o dono deve ser o uid {uid_dono}")
        if stat.S_IMODE(info.st_mode) & 0o177:
            raise SegredoInvalido(f"{caminho} tem modo {stat.S_IMODE(info.st_mode):04o}; use 0600 ou mais fechado")
        if not 0 < info.st_size <= tamanho_max:
            raise SegredoInvalido(f"{caminho} está vazio ou passa de {tamanho_max} bytes")
        bruto = os.read(fd, tamanho_max + 1)
    except OSError as e:
        raise SegredoInvalido(f"não foi possível ler {caminho}: {e.strerror or 'erro'}") from None
    finally:
        os.close(fd)
    try:
        valor = bruto.decode("ascii").strip()
    except UnicodeDecodeError:
        raise SegredoInvalido(f"{caminho} tem caracteres fora do ASCII") from None
    if not valor or not valor.isprintable() or any(c.isspace() for c in valor):
        raise SegredoInvalido(f"{caminho} deve ter uma única linha, sem espaços nem controles")
    return Segredo(valor)


def redigir(texto, segredos: Iterable) -> str:
    """Troca por `***` cada segredo que aparecer em `texto` (mensagem de erro, URL, linha de log).

    Aceita `Segredo` ou texto. Os mais longos primeiro, para um não deixar sobra do outro.
    """
    limpo = texto if isinstance(texto, str) else str(texto)
    valores = {s.revelar() if isinstance(s, Segredo) else str(s) for s in segredos if s}
    for valor in sorted(valores, key=len, reverse=True):
        if valor:
            limpo = limpo.replace(valor, MASCARA)
    return limpo
