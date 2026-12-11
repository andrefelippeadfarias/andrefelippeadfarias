"""Regras puras que separam o uso normal do servidor web do uso suspeito (DAU-02 e DPR-06).

O texto da linha de comando é escrito pelo invasor: tudo aqui casa por inteiro (`re.fullmatch`),
nunca por busca parcial.

Decisao de desenho: interpretador rodando arquivo comum fora das pastas temporarias e de upload
(por exemplo `python3 /var/www/html/x.py`) e `python3 -m modulo` NAO contam como suspeitos aqui,
porque contar derrubaria os sistemas proprios do dono. Quem cobre o resto: arquivo estranho no site
e pego pelos detectores de arquivo (executavel em pasta de upload, conferencia do WordPress pelo
wp-cli, regras de webshell do YARA-X); processo com conexao para fora ou shell em socket e pego
pelos detectores de processo.

O caminho é comparado depois de normalizado (`//tmp/x`, `.../wp-content/./uploads/x` e `..` contam),
também quando vem colado à opção (`php -f/tmp/x`, `perl -I/tmp/lib`) ou depois de `=`
(`php --file=/tmp/x.php`). Caminho relativo (`php ../../tmp/x`, `php x.php` com a pasta de trabalho
em /tmp) é resolvido pela pasta de trabalho do processo; sem ela, só conta o `..` que sobe até uma
pasta temporária. Entram como caminho o argumento com "/", o colado a opção e o primeiro argumento
solto (o script); os demais argumentos soltos (`queue:work`, `runserver`) não. No php, `-d` com diretiva que carrega código (`auto_prepend_file`,
`auto_append_file`, `allow_url_include`, `include_path`, `extension`, `zend_extension`), separada ou
colada (`-dauto_prepend_file=...`), é suspeita qualquer que seja o caminho.
"""
from __future__ import annotations

import posixpath
import re

from guardiao import higiene

_MAX_COMANDO = 400
_ARG = r"[A-Za-z0-9@%+=:,._/-]+"
PASTAS_TEMPORARIAS = ("/tmp/", "/var/tmp/", "/dev/shm/", "/run/user/", "/run/shm/")
# Codigo pela entrada padrao com nome de arquivo: /dev/stdin, /dev/fd/63 (de `<(curl x)`), /proc/self/fd/0.
CAMINHOS_ESPECIAIS = ("/dev/stdin", "/dev/fd/", "/proc/")
INTERPRETADORES = frozenset({"python", "perl", "ruby", "php"})
_CODIGO_NA_LINHA = {"python": ("-c",), "perl": ("-e", "-E"), "ruby": ("-e", "-E"), "php": ("-r", "-B", "-R", "-E", "-F", "-a")}


_DIRETIVAS_DE_CODIGO = ("auto_prepend_file", "auto_append_file", "allow_url_include", "include_path",
                        "extension", "zend_extension")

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


def _normal(caminho: str) -> str:
    """Caminho absoluto normalizado (o normpath preserva "//" no começo, por isso o lstrip)."""
    if caminho.startswith("/"):
        return posixpath.normpath("/" + caminho.lstrip("/"))
    return caminho


def _candidatos(arg: str) -> list:
    """Textos de um argumento a comparar com as pastas: ele, o que vem colado à opção e o que vem após "="."""
    textos = [arg]
    if arg.startswith("-") and not arg.startswith("--") and len(arg) > 2:
        textos.append(arg[2:])
    if "=" in arg:
        textos.append(arg.split("=", 1)[1])
    return [_normal(t) for t in textos]


def _diretiva_de_codigo(args, i: int) -> bool:
    """`-d NOME=...` ou `-dNOME=...` do php com NOME que carrega código."""
    a = args[i]
    if a == "-d":
        valor = args[i + 1] if i + 1 < len(args) else ""
    elif a.startswith("-d"):
        valor = a[2:]
    else:
        return False
    return valor.split("=", 1)[0].strip() in _DIRETIVAS_DE_CODIGO


def _caminho_suspeito(arg: str, pastas) -> bool:
    for t in _candidatos(arg):
        if t.startswith(pastas) or t + "/" in pastas:
            return True
    return False


def pasta_real(seguro):
    """Pasta de trabalho na forma codificada -> caminho de verdade, ou None se não der."""
    try:
        return higiene.caminho_real(seguro)
    except ValueError:
        return None


_TEMPORARIAS_RELATIVAS = tuple(p.lstrip("/") for p in PASTAS_TEMPORARIAS)


def _relativo_suspeito(texto: str, pastas, pasta_atual) -> bool:
    """Caminho relativo: junto à pasta de trabalho; sem ela, só `..` que sobe até uma pasta temporária."""
    if isinstance(pasta_atual, str) and pasta_atual.startswith("/"):
        t = _normal(posixpath.join(pasta_atual, texto))
        return t.startswith(pastas) or t + "/" in pastas
    if ".." not in texto.split("/"):
        return False
    resto = posixpath.normpath(texto)
    while resto.startswith("../"):
        resto = resto[3:]
    return resto.startswith(_TEMPORARIAS_RELATIVAS)


def _relativos(args) -> list:
    """Textos relativos a resolver: com "/", colados a opção, ou o primeiro argumento solto (o script)."""
    textos, achou_script = [], False
    for a in args:
        cands = _candidatos(a)
        primeiro = not a.startswith("-") and "=" not in a and not achou_script
        achou_script = achou_script or primeiro
        for j, t in enumerate(cands):
            if t and not t.startswith(("/", "-")) and ("/" in t or j > 0 or primeiro):
                textos.append(t)
    return textos


def interpretador_suspeito(nome: str, comando, pastas_extras=(), pasta_atual=None) -> bool:
    """Interpretador com código na linha, pela entrada padrão, ou rodando arquivo de pasta temporária ou de upload.

    `pasta_atual` é a pasta de trabalho do processo (caminho de verdade) ou None; com ela os caminhos
    relativos são resolvidos (`php x.php` em /tmp conta)."""
    base = (nome or "").rstrip("0123456789.")
    if base not in INTERPRETADORES or not isinstance(comando, str) or not comando:
        return False
    opcoes = _CODIGO_NA_LINHA[base]
    letras = tuple(o[1] for o in opcoes)
    pastas = PASTAS_TEMPORARIAS + CAMINHOS_ESPECIAIS + tuple(_normal(p).rstrip("/") + "/" for p in pastas_extras or ()
                                        if isinstance(p, str) and p.strip("/"))
    args = comando.split()[1:]
    if not args:
        return True
    for i, a in enumerate(args):
        if a == "-" or _arg_de_codigo(a, opcoes, letras) or _caminho_suspeito(a, pastas):
            return True
        if base == "php" and _diretiva_de_codigo(args, i):
            return True
    return any(_relativo_suspeito(t, pastas, pasta_atual) for t in _relativos(args))
