"""Regras puras que separam o uso normal do servidor web do uso suspeito (DAU-02 e DPR-06).

O texto da linha de comando é escrito pelo invasor: tudo aqui casa por inteiro (`re.fullmatch`),
nunca por busca parcial.

Decisao de desenho: interpretador rodando arquivo comum fora das pastas temporarias e de upload
(por exemplo `python3 /var/www/html/x.py`) e `python3 -m modulo` NAO contam como suspeitos aqui,
porque contar derrubaria os sistemas proprios do dono. Quem cobre o resto: arquivo estranho no site
e pego pelos detectores de arquivo (executavel em pasta de upload, conferencia do WordPress pelo
wp-cli, regras de webshell do YARA-X); processo com conexao para fora ou shell em socket e pego
pelos detectores de processo.
"""
from __future__ import annotations

import re

_MAX_COMANDO = 400
_ARG = r"[A-Za-z0-9@%+=:,._/-]+"
PASTAS_TEMPORARIAS = ("/tmp/", "/var/tmp/", "/dev/shm/", "/run/user/", "/run/shm/")
# Codigo pela entrada padrao com nome de arquivo: /dev/stdin, /dev/fd/63 (de `<(curl x)`), /proc/self/fd/0.
CAMINHOS_ESPECIAIS = ("/dev/stdin", "/dev/fd/", "/proc/")
INTERPRETADORES = frozenset({"python", "perl", "ruby", "php"})
_CODIGO_NA_LINHA = {"python": ("-c",), "perl": ("-e", "-E"), "ruby": ("-e", "-E"), "php": ("-r", "-B", "-R", "-E", "-F", "-a")}


_PREFIXO = r"(?:/bin/|/usr/bin/)?(?:sh|dash|bash) -c "
_EMAIL = r"[A-Za-z0-9][A-Za-z0-9._%+-]{0,63}@[A-Za-z0-9.-]{1,190}"
_OPCOES_SENDMAIL = frozenset({"-t", "-i", "-ti", "-it", "-oi"})
SERVIDORES_WEB = ("php-fpm", "apache2", "nginx", "httpd", "lsphp", "php-cgi", "lighttpd", "caddy")


def servidor_web(nome) -> bool:
    """Servidor web pelo nome do executável ou da unidade (php8.3-fpm, php-fpm8.3, apache2, nginx...)."""
    nome = (nome or "").lower()
    if nome.startswith(SERVIDORES_WEB):
        return True
    return nome.startswith("php") and nome.endswith("-fpm")


def unidade_web(unidade) -> bool:
    """Unidade do systemd do servidor web (php8.3-fpm.service, nginx.service...)."""
    unidade = unidade or ""
    if not isinstance(unidade, str) or not unidade.endswith(".service"):
        return False
    return servidor_web(unidade[:-len(".service")])


def _email_ok(email: str) -> bool:
    return ".." not in email and bool(re.fullmatch(_EMAIL, email))


def _args_sendmail(args) -> bool:
    """Lista fechada: só -t, -i, -oi e -f com e-mail. -X, -C, -oQ, -b... gravam ou leem arquivos."""
    if any(not a for a in args):
        return False
    i = 0
    while i < len(args):
        a = args[i]
        if a in _OPCOES_SENDMAIL:
            i += 1
        elif a == "-f":
            if i + 1 >= len(args) or not _email_ok(args[i + 1]):
                return False
            i += 2
        elif a.startswith("-f") and _email_ok(a[2:]):
            i += 1
        else:
            return False
    return True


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
        casou = re.fullmatch(_PREFIXO + re.escape(prog) + r"((?: " + _ARG + r")*)", texto)
        if not casou:
            continue
        args = casou.group(1).split(" ")[1:]
        if prog.rsplit("/", 1)[-1] == "sendmail":
            if _args_sendmail(args):
                return True
        elif not any(".." in a for a in args):
            return True
    return False


def _arg_de_codigo(arg: str, opcoes, letras) -> bool:
    if arg.startswith("--"):
        return False
    if arg.startswith(opcoes):
        return True
    return bool(re.fullmatch(r"-[A-Za-z]{2,6}", arg)) and any(c in arg for c in letras)


def interpretador_suspeito(nome: str, comando, pastas_extras=()) -> bool:
    """Interpretador com código na linha, pela entrada padrão, ou rodando arquivo de pasta temporária ou de upload."""
    base = (nome or "").rstrip("0123456789.")
    if base not in INTERPRETADORES or not isinstance(comando, str) or not comando:
        return False
    opcoes = _CODIGO_NA_LINHA[base]
    letras = tuple(o[1] for o in opcoes)
    pastas = PASTAS_TEMPORARIAS + CAMINHOS_ESPECIAIS + tuple(p.rstrip("/") + "/" for p in pastas_extras or ()
                                        if isinstance(p, str) and p.strip("/"))
    args = comando.split()[1:]
    if not args:
        return True
    for a in args:
        if a == "-" or _arg_de_codigo(a, opcoes, letras) or a.startswith(pastas):
            return True
    return False
