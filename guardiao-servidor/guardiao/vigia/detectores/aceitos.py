"""Regras puras que separam o uso normal do servidor web do uso suspeito (DAU-02 e DPR-06).

O texto da linha de comando é escrito pelo invasor: tudo aqui casa por inteiro (`re.fullmatch`),
nunca por busca parcial.
"""
from __future__ import annotations

import re

_MAX_COMANDO = 400
_ARG = r"[A-Za-z0-9@%+=:,._/-]+"
PASTAS_TEMPORARIAS = ("/tmp/", "/var/tmp/", "/dev/shm/", "/run/user/", "/run/shm/")
INTERPRETADORES = frozenset({"python", "perl", "ruby", "php"})
_CODIGO_NA_LINHA = {"python": ("-c",), "perl": ("-e", "-E"), "ruby": ("-e", "-E"), "php": ("-r",)}


def comando_aceito(comando, aceitos) -> bool:
    """`sh -c PROG ARG...` em que PROG é exatamente um programa aceito e os argumentos são simples."""
    if not isinstance(comando, str):
        return False
    texto = comando.strip()
    if not texto or len(texto) > _MAX_COMANDO:
        return False
    for prog in aceitos or ():
        if not isinstance(prog, str) or not prog:
            continue
        padrao = r"(?:/bin/|/usr/bin/)?(?:sh|dash|bash) -c " + re.escape(prog) + r"(?: " + _ARG + r")*"
        if re.fullmatch(padrao, texto):
            return True
    return False


def interpretador_suspeito(nome: str, comando) -> bool:
    """Interpretador com código na própria linha ou rodando arquivo de pasta temporária."""
    base = (nome or "").rstrip("0123456789.")
    if base not in INTERPRETADORES or not isinstance(comando, str) or not comando:
        return False
    opcoes = _CODIGO_NA_LINHA[base]
    for pedaco in comando.split():
        if pedaco.startswith(opcoes) or pedaco.startswith(PASTAS_TEMPORARIAS):
            return True
    return False
