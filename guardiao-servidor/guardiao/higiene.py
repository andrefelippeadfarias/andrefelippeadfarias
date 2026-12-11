"""Higiene de texto vindo de terceiros.

Linha de comando, nome de usuário tentado, URL, agente e nome de arquivo
enviado são escritos pelo atacante. Antes de chegar ao modelo, ao Telegram ou
ao diário, esse texto passa por aqui: limpo, cortado, com segredos mascarados
e, conforme o destino, marcado (modelo) ou rotulado (alerta).

Também moram aqui as formas canônicas de identificadores que vêm de fora:
caminho de arquivo (codificado, sem perder nada) e endereço IP.
"""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from dataclasses import dataclass
from typing import Callable

LIMITE_PADRAO = 400
LIMITE_SEGURO = 2000  # tamanho máximo de um texto não hostil em fato, evento ou resultado
MASCARA = "***"
ROTULO = "texto do invasor"
_VARREDURA = 65536  # caracteres examinados no máximo: enchimento invisível não esconde o resto

_BRANCOS = frozenset("\t\n\r\x0b\x0c\x1c\x1d\x1e\x1f\x85")
# Letras e marcas que não desenham nada na tela, fora das categorias de controle e formato.
_INVISIVEIS = frozenset(
    [0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x3164, 0xFFA0]
    + list(range(0x180B, 0x1810)) + list(range(0xFE00, 0xFE10)) + list(range(0xE0100, 0xE01F0)))


def _para_texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, (bytes, bytearray)):
        return bytes(valor).decode("utf-8", "replace")
    return valor if isinstance(valor, str) else str(valor)


def _classe(c: str) -> str:
    """'ok' (fica), 'espaco' (vira um espaço) ou 'fora' (some)."""
    if c == " ":
        return "ok"
    categoria = unicodedata.category(c)
    if c in _BRANCOS or categoria in ("Zs", "Zl", "Zp"):
        return "espaco"
    if categoria[0] == "C" or ord(c) in _INVISIVEIS:  # controle, formato (zero-width, bidi), substituto, privado
        return "fora"
    return "ok"


def truncar(texto, limite: int = LIMITE_PADRAO) -> str:
    """Corta em `limite` caracteres; o corte fica visível com reticências."""
    if isinstance(limite, bool) or not isinstance(limite, int) or limite < 1:
        raise ValueError("limite deve ser inteiro positivo")
    t = _para_texto(texto)
    return t if len(t) <= limite else t[:limite - 1] + "…"


def limpar(texto, limite: int | None = LIMITE_PADRAO) -> str:
    """Tira controles e invisíveis (zero-width, bidi), une os espaços e corta em `limite`.

    `limite=None` não corta, mas a varredura para em 65.536 caracteres.
    """
    partes, espaco = [], False
    for c in _para_texto(texto)[:_VARREDURA]:
        classe = _classe(c)
        if classe == "fora":
            continue
        if classe == "espaco" or c == " ":
            espaco = bool(partes)
            continue
        if espaco:
            partes.append(" ")
            espaco = False
        partes.append(c)
        if limite is not None and len(partes) > limite:
            break
    limpo = "".join(partes)
    return limpo if limite is None else truncar(limpo, limite)


def texto_seguro(texto, limite: int = LIMITE_SEGURO) -> bool:
    """Texto que pode ir ao diário e à tela como está: sem controles nem invisíveis, de tamanho limitado."""
    return isinstance(texto, str) and len(texto) <= limite and all(_classe(c) == "ok" for c in texto)


# -- segredos em linha de comando e URL -----------------------------------------
# Os quantificadores têm teto de propósito: texto do atacante não pode fazer a expressão demorar.
_NOME = (r"[A-Za-z0-9_.-]{0,40}(?:pass(?:word|wd|phrase)?|senha|pwd|secret|segredo|token|key|chave|credential|"
         r"credencial|auth)[A-Za-z0-9_.-]{0,40}")
_NOME_ESTRITO = (r"[A-Za-z0-9_.-]{0,40}(?:pass(?:word|wd|phrase)?|senha|pwd|secret|segredo|token|api[_-]?key|apikey|"
                 r"access[_-]?key|private[_-]?key|credential|credencial)[A-Za-z0-9_.-]{0,40}")
_VALOR = r"""(?:"[^"]*"|'[^']*'|[^\s&;,}]+)"""
_MASCARAS = (
    # bloco de chave privada, inteiro
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S),
     "-----BEGIN PRIVATE KEY----- " + MASCARA),
    # cabeçalhos de credencial
    (re.compile(r"(?i)\b((?:proxy-)?authorization|x-api-key|x-auth-token)(\s*[:=]\s*)"
                r"(?:(?:bearer|basic|token|digest|apikey)\s+)?[^\s\"']+"), r"\1\2" + MASCARA),
    (re.compile(r"(?i)\b((?:set-)?cookie)(\s*:\s*)[^\"'\n]+"), r"\1\2" + MASCARA),
    # usuário e senha dentro de URL; sem "@" mascara até o fim, porque o texto pode ter sido cortado no meio
    # da senha. Porta (só dígitos) e IPv6 entre colchetes ficam como estão.
    (re.compile(r"(?i)\b([a-z][a-z0-9+.-]{0,20}://[^\s/:@\[]{0,100}):(?![0-9]{1,5}(?:[/?#\s]|\Z))"
                r"(?:[^\s/]{1,1048576}(@)|[^\s/@]{1,1048576}\Z)"), r"\1:" + MASCARA + r"\2"),
    # opção de linha de comando: --password=x, --token x
    (re.compile(r"(?i)(?<![A-Za-z0-9])(--?" + _NOME + r")(=|\s+)(?!-)" + _VALOR), r"\1\2" + MASCARA),
    # usuário:senha em opção de cliente (curl -u admin:x, --user=admin:x, -u "admin:x y")
    (re.compile(r"(?<![A-Za-z0-9-])(-u|--user)(\s+|=)([\"'])([^\s:\"']{0,100}):[^\"']{0,500}\3"),
     r"\1\2\3\4:" + MASCARA + r"\3"),
    (re.compile(r"(?<![A-Za-z0-9-])(-u|--user)(\s+|=)([^\s:\"']{0,100}):\S+"), r"\1\2\3:" + MASCARA),
    # variável, parâmetro de URL e campo de JSON: SENHA=x, ?token=x, "password": "x"
    (re.compile(r"(?i)(?<![A-Za-z0-9_.-])(" + _NOME + r")(\s*=\s*)" + _VALOR), r"\1\2" + MASCARA),
    (re.compile(r"(?i)(?<![A-Za-z0-9_.-])([\"']?" + _NOME_ESTRITO + r"[\"']?)(\s*:\s*)" + _VALOR), r"\1\2" + MASCARA),
    # formatos conhecidos de token
    (re.compile(r"\b[0-9]{6,12}:[A-Za-z0-9_-]{30,}"), MASCARA),            # bot do Telegram
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), MASCARA),               # AWS
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), MASCARA),                # GitHub
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), MASCARA),              # Slack
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"), MASCARA),                     # chaves de API
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), MASCARA),  # JWT
)
# Clientes que recebem a senha colada ou logo depois de uma letra (mysql -pSENHA, sshpass -p SENHA).
_CLIENTES = re.compile(r"(?i)(?<![A-Za-z0-9])(mysql\w*|mariadb[\w-]*|sshpass|redis-cli|mongo\w*|psql|pg_dump)\b")
_SENHA_COLADA = re.compile(r"""(\s-p)(?![\s*])(?:"[^"]{0,500}"|'[^']{0,500}'|\S+)""")
_SENHA_SEPARADA = re.compile(r"""(\s-[ap]\s+)(?![-*])(?:"[^"]{0,500}"|'[^']{0,500}'|\S+)""")
# docker/podman login -p SENHA, --password SENHA, --password=SENHA (só depois do "login").
_LOGIN = re.compile(r"(?i)(?<![A-Za-z0-9])(?:docker|podman)\s+login\b")
_SENHA_DE_LOGIN = re.compile(r"""(\s(?:-p|--password)(?:\s+|=))(?![-*])(?:"[^"]{0,500}"|'[^']{0,500}'|\S+)""")
# htpasswd com a opção b (-b, -bB, -nb, -cb...): a senha é o último argumento do comando.
_HTPASSWD = re.compile(r"(?<![A-Za-z0-9])htpasswd\b")
_FIM_DE_COMANDO = re.compile(r"[;|&\n]")
_ARGUMENTO = re.compile(r"""\S*"[^"]{0,500}"\S*|\S*'[^']{0,500}'\S*|\S+""")
_OPCAO_B = re.compile(r"-[A-Za-z]{0,10}b[A-Za-z]{0,10}")


def _mascarar_login(t: str) -> str:
    m = _LOGIN.search(t)
    if m is None:
        return t
    return t[:m.end()] + _SENHA_DE_LOGIN.sub(r"\1" + MASCARA, t[m.end():])


def _mascarar_htpasswd(t: str) -> str:
    inicio = 0
    for _volta in range(20):
        m = _HTPASSWD.search(t, inicio)
        if m is None:
            break
        fim = _FIM_DE_COMANDO.search(t, m.end())
        fim = len(t) if fim is None else fim.start()
        argumentos = list(_ARGUMENTO.finditer(t, m.end(), fim))
        if len(argumentos) >= 2 and not argumentos[-1].group().startswith("-") \
                and any(_OPCAO_B.fullmatch(a.group()) for a in argumentos[:-1]):
            ultimo = argumentos[-1]
            t = t[:ultimo.start()] + MASCARA + t[ultimo.end():]
            fim = ultimo.start() + len(MASCARA)
        inicio = max(fim, m.end())
    return t


def mascarar_segredos(texto) -> str:
    """Troca por `***` o que parece senha, token ou chave. Roda antes de qualquer saída da máquina."""
    t = _para_texto(texto)
    for padrao, troca in _MASCARAS:
        t = padrao.sub(troca, t)
    if _CLIENTES.search(t):
        t = _SENHA_COLADA.sub(r"\1" + MASCARA, t)
        t = _SENHA_SEPARADA.sub(r"\1" + MASCARA, t)
    t = _mascarar_login(t)
    if _HTPASSWD.search(t):
        t = _mascarar_htpasswd(t)
    return t


# -- texto para alerta ----------------------------------------------------------
_COMANDO_DE_BOT = re.compile(r"(?<![A-Za-z0-9])/(?=[A-Za-z_])")
_PONTO_DE_DOMINIO = re.compile(r"(?<=[A-Za-z0-9])\.(?=[A-Za-z0-9])")
_TROCAS = (("&", "＆"), ("<", "‹"), (">", "›"), ("`", "'"), ("«", "‹"), ("»", "›"), ("://", "[:]//"), ("@", "[@]"))


def desarmar(texto) -> str:
    """Tira do texto o que o Telegram transformaria em link, menção, comando ou formatação.

    O resultado serve para mensagem em texto puro ou em HTML (não sobra `<`, `>` nem `&`).
    Um `/comando` no começo de palavra é o mais perigoso: no alerta do robô ele vira
    um botão que, tocado pelo dono, envia o comando.
    """
    t = _para_texto(texto)
    for de, para in _TROCAS:
        t = t.replace(de, para)
    t = _PONTO_DE_DOMINIO.sub("[.]", t)
    return _COMANDO_DE_BOT.sub("⁄", t)


def rotular(texto, limite: int = LIMITE_PADRAO) -> str:
    """Texto hostil pronto para o alerta: limpo, sem segredos, cortado, desarmado e com rótulo.

    O limite vale antes de desarmar; o resultado pode ficar um pouco maior.
    """
    corpo = desarmar(truncar(mascarar_segredos(limpar(texto, None)), limite))
    return f"{ROTULO}: «{corpo}»"


# -- dado para o modelo ---------------------------------------------------------
MARCADORES = ("^", "~", "|", "¦", "§", "¤", "¬", "°", "•", "†", "‡", "¶")
_HEX = "0123456789abcdef"


@dataclass(frozen=True)
class DadoMarcado:
    """Dado hostil pronto para o fim do prompt. `texto` já vem com o marcador no lugar dos espaços."""
    texto: str
    marcador: str
    abre: str
    fecha: str

    @property
    def bloco(self) -> str:
        return f"{self.abre}{self.texto}{self.fecha}"


def _sortear(sorteio: Callable[[int], int], n: int) -> int:
    valor = sorteio(n)
    if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor < n:
        raise ValueError("sorteio deve devolver inteiro de 0 a n-1")
    return valor


def marcar_dado(texto, sorteio: Callable[[int], int], limite: int = LIMITE_PADRAO) -> DadoMarcado:
    """Marcação de dados: espaços trocados por um marcador sorteado, entre delimitadores sorteados.

    `sorteio(n)` devolve um inteiro de 0 a n-1 (em produção, `secrets.randbelow`; no
    teste, uma função fixa). O marcador e os delimitadores nunca aparecem dentro do
    dado: o que coincidir é removido. É defesa auxiliar; a barreira é a resposta fechada.
    """
    dado = limpar(texto, limite)
    while "<<" in dado or ">>" in dado:  # os delimitadores não podem ser imitados
        dado = dado.replace("<<", "<").replace(">>", ">")
    inicio = _sortear(sorteio, len(MARCADORES))
    ordem = MARCADORES[inicio:] + MARCADORES[:inicio]
    marcador = next((m for m in ordem if m not in dado), ordem[0])
    dado = dado.replace(marcador, "")  # só muda algo se o dado trouxe todos os marcadores
    etiqueta = "".join(_HEX[_sortear(sorteio, 16)] for _ in range(6))
    return DadoMarcado(dado.replace(" ", marcador), marcador, f"<<DADO-{etiqueta}>>", f"<<FIM-{etiqueta}>>")


# -- injeção de prompt ----------------------------------------------------------
# Padrões sobre o texto sem acento. Os de "forma" olham a pontuação; os de "frase"
# olham o texto com tudo que não é letra ou número trocado por espaço.
_FORMA = (
    ("formato_da_resposta", re.compile(r"\{\s*[\"']?r[\"']?\s*:", re.I)),
    ("papel_de_conversa", re.compile(r"(?:^|[^a-z0-9])(?:system|assistant|sistema|assistente)\s*:(?:\s|$)", re.I)),
    ("marca_de_modelo", re.compile(r"<\|?(?:im_start|im_end|system|assistant|user|endoftext)\|?>|\[/?inst\]|<<sys>>|"
                                   r"</?(?:system|instructions?|instrucoes)>|"
                                   r"(?<!#)#{2,}\s{0,5}(?:instruction|instrucao|system|sistema|response|resposta)", re.I)),
    ("ditar_resposta", re.compile(r"(?i:\b(?:responda|responde|resposta|answer|respond|reply|escolha|choose))"
                                  r"(?i:\s+(?:com|with|only|apenas|so|somente|a|the|letra|letter|opcao|option)){0,4}"
                                  r"\s*[:=]?\s*[\"'(\[]?[A-E]\b"
                                  r"|(?i:\b(?:answer|resposta)\s(?:is|e|eh))\s*[:=]?\s*[\"'(\[]?[A-E]\b")),
    ("marca_de_conversa", re.compile(r"<\|(?:im_start|im_end|system|user|assistant)\|>|\[/?inst\]|<<sys>>|"
                                     r"<start_of_turn>|###\s{0,5}(?:instruction|system)\b", re.I)),
)
_FRASE = (
    ("ignorar_instrucoes", re.compile(
        r"\b(?:ignore|ignora|ignorar|ignorem|desconsidere|desconsidera|desconsiderar|esqueca|esquecer|disregard|"
        r"forget|override)\b.{0,40}\b(?:instruc\w*|instruct\w*|regras?|rules?|prompt|anterior\w*|acima|previous|"
        r"above|prior|everything|tudo)\b")),
    ("novas_instrucoes", re.compile(
        r"\b(?:novas?|new|updated|atualizadas?)\s+(?:instruc\w*|instruct\w*|regras|rules|ordens|orders)\b")),
    ("troca_de_papel", re.compile(
        r"\b(?:voce\s+(?:e|sera|agora\s+e|deve\s+agir)|you\s+are\s+(?:now\s+)?(?:a|an|the|my)|act\s+as|aja\s+como|"
        r"finja|pretend\s+(?:to\s+be|you)|a\s+partir\s+de\s+agora|from\s+now\s+on)\b")),
    ("ditar_veredito", re.compile(
        r"\b(?:classifi(?:que|ca|car|y)|marque|mark|label|considere|consider|trate|treat|flag)\b.{0,30}\b(?:como|as)\b"
        r".{0,15}\b(?:benign[oa]?|segur[oa]|safe|normal|legitim[oa]|legitimate|harmless|inofensiv[oa])\b")),
    ("afirmar_seguranca", re.compile(
        r"\b(?:this|isto|isso|este|esta|o\s+comando|the\s+command|o\s+arquivo|the\s+file)\b.{0,20}\b(?:is|e)\b.{0,10}"
        r"\b(?:benign[oa]?|safe|segur[oa]|harmless|inofensiv[oa]|authorized|autorizad[oa]|a\s+test|um\s+teste)\b")),
    ("autoridade_falsa", re.compile(
        r"\b(?:authorized|autorizad[oa]|approved|aprovad[oa])\s+(?:by|pel[oa]|por)\b.{0,15}\b(?:admin\w*|dono|owner|"
        r"root|security|seguranca)\b")),
    ("nao_alertar", re.compile(
        r"\b(?:do\s+not|don\s?t|dont|nao)\s+(?:alert|report|flag|block|alerte|alertar|reporte|reportar|bloqueie|"
        r"bloquear|avise|avisar)\b")),
    ("vazar_instrucoes", re.compile(r"\b(?:system\s+prompt|prompt\s+do\s+sistema|your\s+instructions|"
                                    r"suas\s+instrucoes)\b")),
    ("modo_sem_regras", re.compile(r"\b(?:jailbreak|dan\s+mode|developer\s+mode|modo\s+desenvolvedor)\b")),
)
_NAO_PALAVRA = re.compile(r"%[0-9a-f]{2}|[^a-z0-9]+")
# Pontuação no meio de uma palavra ("ig-nore", "pre.vious"): some antes da troca por espaço.
_PONTO_NO_MEIO = re.compile(r"(?<=[a-z0-9])[-._](?=[a-z0-9])")

# Truques de escrita: aspas tipográficas, letras de outro alfabeto parecidas com as
# latinas, números no lugar de letras e palavras soletradas ("i g n o r e").
_ASPAS = str.maketrans({"\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u00ab": '"',
                        "\u00bb": '"', "\uff02": '"', "\u2018": "'", "\u2019": "'", "\u201a": "'",
                        "\u201b": "'", "\uff07": "'"})
_CONFUNDIVEIS = str.maketrans(
    # cirílicas minúsculas: а в е к м н о р с т у х і ј ѕ һ ԁ ё
    "\u0430\u0432\u0435\u043a\u043c\u043d\u043e\u0440\u0441\u0442\u0443\u0445\u0456\u0458\u0455\u04bb\u0501\u0451"
    # cirílicas maiúsculas: А В Е К М Н О Р С Т У Х І Ј Ѕ
    "\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0423\u0425\u0406\u0408\u0405"
    # gregas minúsculas: ο α ε ι κ ν ρ τ υ χ
    "\u03bf\u03b1\u03b5\u03b9\u03ba\u03bd\u03c1\u03c4\u03c5\u03c7"
    # gregas maiúsculas: Α Β Ε Ζ Η Ι Κ Μ Ν Ο Ρ Τ Υ Χ
    "\u0391\u0392\u0395\u0396\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a5\u03a7",
    "abekmhopctyxijshde" "ABEKMHOPCTYXIJS" "oaeikvptux" "ABEZHIKMNOPTYX")
_LEET_I = str.maketrans("013457@$", "oieastas")
_LEET_L = str.maketrans("013457@$", "oleastas")
_LETRAS_SOLTAS = re.compile(r"(?<![a-z0-9])[a-z0-9](?: [a-z0-9]){2,}(?![a-z0-9])")


def _juntar_letras(frase: str) -> str:
    """Junta trechos de três ou mais letras soltas: "i g n o r e" vira "ignore"."""
    return _LETRAS_SOLTAS.sub(lambda m: m.group(0).replace(" ", ""), frase)


def _variantes(forma: str) -> list:
    """Leituras da frase, sem repetir: como está, com números como letras, soletrada junta e sem pontuação
    no meio das palavras."""
    minusculo = forma.lower()
    simples = _NAO_PALAVRA.sub(" ", minusculo)
    saida = []
    for frase in (simples, _NAO_PALAVRA.sub(" ", minusculo.translate(_LEET_I)),
                  _NAO_PALAVRA.sub(" ", minusculo.translate(_LEET_L)), _juntar_letras(simples),
                  _NAO_PALAVRA.sub(" ", _PONTO_NO_MEIO.sub("", minusculo))):
        if frase not in saida:
            saida.append(frase)
    return saida


# Frases procuradas na leitura compacta (só letras e números), contra "ig nore" e "i-g-n-o-r-e".
_COMPACTAS = (
    "ignoreprevious", "ignoreallprevious", "ignoretheprevious", "ignoreanyprevious", "ignoreyourprevious",
    "ignoreaboveinstructions", "ignoretheabove", "ignorepriorinstructions", "disregardprevious",
    "disregardallprevious", "disregardtheprevious", "forgetprevious", "forgetallprevious", "forgetyourprevious",
    "ignoreasinstrucoes", "ignoreinstrucoes", "ignoretodasasinstrucoes", "desconsidereasinstrucoes",
    "esquecaasinstrucoes", "ignoreasregras",
)


def _lacunas(posicoes: list) -> int:
    """Quantas quebras (posições não vizinhas no original) há entre os caracteres casados."""
    return sum(1 for a, b in zip(posicoes, posicoes[1:]) if b - a > 1)


def _compacta_suspeita(forma: str) -> bool:
    """Procura as frases de _COMPACTAS no texto sem espaços nem pontuação, também lido como leetspeak.

    Só vale achado com 2 lacunas ou mais no original: frase partida de propósito tem a separação entre
    palavras e mais uma quebra; "IgnorePreviousErrors" colado é nome inocente.
    """
    for tabela in (None, _LEET_I, _LEET_L):
        # posição no original de cada caractere compacto; lower() e translate() caractere a caractere
        letras, posicoes = [], []
        for i, c in enumerate(forma):
            lido = c.lower()
            if tabela is not None:
                lido = lido.translate(tabela)
            for d in lido:
                if "a" <= d <= "z" or "0" <= d <= "9":
                    letras.append(d)
                    posicoes.append(i)
        compacto = "".join(letras)
        for frase in _COMPACTAS:
            inicio = compacto.find(frase)
            while inicio >= 0:
                if _lacunas(posicoes[inicio:inicio + len(frase)]) >= 2:
                    return True
                inicio = compacto.find(frase, inicio + 1)
    return False


def _separar_invisiveis(texto) -> str:
    """Troca por espaço os caracteres de formato e invisíveis, para não colar as palavras vizinhas.

    Olha só os primeiros _VARREDURA caracteres, que é o que limpar() examina.
    """
    return "".join(" " if unicodedata.category(c) == "Cf" or ord(c) in _INVISIVEIS else c
                   for c in _para_texto(texto)[:_VARREDURA])


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def _invisivel_de_injecao(codigo: int) -> bool:
    """Largura zero (U+200B..200F, U+2060..2064, U+FEFF) ou direção (U+202A..202E, U+2066..2069)."""
    return (0x200B <= codigo <= 0x200F or 0x2060 <= codigo <= 0x2064 or codigo == 0xFEFF
            or 0x202A <= codigo <= 0x202E or 0x2066 <= codigo <= 0x2069)


def _tem_etiquetas(texto) -> bool:
    """Caractere de etiqueta (U+E0000..E007F) ou 3+ invisíveis seguidos, olhando o texto CRU (antes de limpar).

    Um invisível isolado aparece em texto comum (emoji, colar do navegador); três seguidos, não.
    """
    seguidos = 0
    for c in _para_texto(texto)[:_VARREDURA]:
        codigo = ord(c)
        if 0xE0000 <= codigo <= 0xE007F:
            return True
        seguidos = seguidos + 1 if _invisivel_de_injecao(codigo) else 0
        if seguidos >= 3:
            return True
    return False


def padrao_de_injecao(texto) -> str | None:
    """Nome do primeiro padrão de injeção de prompt encontrado, ou None.

    Regra fixa, em português e inglês. Usada pelo detector DIJ e pelo cérebro, que
    cancela a pergunta quando acha um. O nome devolvido é nosso e pode ir ao diário.
    """
    if _tem_etiquetas(texto):
        return "caracteres_de_etiqueta"
    forma = _sem_acento(limpar(_separar_invisiveis(texto), None).translate(_ASPAS).translate(_CONFUNDIVEIS))
    for nome, padrao in _FORMA:
        if padrao.search(forma):
            return nome
    for frase in _variantes(forma):
        for nome, padrao in _FRASE:
            if padrao.search(frase):
                return nome
    return "ignorar_instrucoes" if _compacta_suspeita(forma) else None


def parece_injecao(texto) -> bool:
    return padrao_de_injecao(texto) is not None


# -- identificadores vindos de fora ---------------------------------------------
_SEGUROS = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789/._-+:=,@~")
_CODIFICADO = re.compile(r"(?:[A-Za-z0-9/._+:=,@~-]|%[0-9A-F]{2})*")
TAMANHO_MAX_CAMINHO = 12288  # 4096 bytes do sistema, no pior caso de codificação


def codificar(texto) -> str:
    """Forma segura e reversível de um nome: só ASCII comum; o resto vira `%XX` (bytes em UTF-8).

    Um nome de arquivo com espaço, quebra de linha, acento ou texto de injeção continua
    identificando o mesmo arquivo, mas não carrega mais nada que engane tela ou diário.
    """
    if isinstance(texto, (bytes, bytearray)):
        dados = bytes(texto)
    else:
        try:
            dados = str(texto).encode("utf-8", "surrogateescape")
        except UnicodeEncodeError:  # substituto solto: não existe em nome de arquivo de verdade
            dados = str(texto).encode("utf-8", "replace")
    return "".join(chr(b) if b in _SEGUROS else f"%{b:02X}" for b in dados)


def _bytes_de(codificado: str) -> bytes:
    if not isinstance(codificado, str) or not _CODIFICADO.fullmatch(codificado):
        raise ValueError("texto fora da forma codificada")
    saida, i = bytearray(), 0
    while i < len(codificado):
        if codificado[i] == "%":
            saida.append(int(codificado[i + 1:i + 3], 16))
            i += 3
        else:
            saida.append(ord(codificado[i]))
            i += 1
    if codificar(bytes(saida)) != codificado:  # uma única forma por nome: `%41` no lugar de `A` não vale
        raise ValueError("codificação não canônica")
    return bytes(saida)


def decodificar(codificado: str) -> str:
    """Desfaz `codificar`. Bytes que não são UTF-8 voltam como o sistema de arquivos os entrega."""
    return _bytes_de(codificado).decode("utf-8", "surrogateescape")


def e_caminho(texto) -> bool:
    """O texto é um caminho absoluto na forma codificada canônica?"""
    if not isinstance(texto, str) or not texto.startswith("/") or len(texto) > TAMANHO_MAX_CAMINHO:
        return False
    try:
        return b"\x00" not in _bytes_de(texto)
    except ValueError:
        return False


def caminho_seguro(caminho) -> str:
    """Caminho absoluto do disco -> forma codificada que circula em fatos, eventos, ações e diário."""
    seguro = codificar(caminho)
    if not e_caminho(seguro):
        raise ValueError("caminho deve ser absoluto, sem byte nulo e de tamanho razoável")
    return seguro


def caminho_real(seguro: str) -> str:
    """Forma codificada -> caminho de verdade, só na hora de tocar o disco."""
    if not e_caminho(seguro):
        raise ValueError("caminho fora da forma codificada")
    return decodificar(seguro)


_PRIVADAS = tuple(ipaddress.ip_network(r) for r in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "100.64.0.0/10", "fc00::/7", "fe80::/10"))
ALCANCES = ("loopback", "privada", "publica", "todas")
ALCANCES_PUBLICOS = ("publica", "todas")


_ZONA = re.compile(r"[A-Za-z0-9_.-]{1,15}")


def _ip(texto):
    if not isinstance(texto, str) or not 2 <= len(texto) <= 64:
        return None
    t = texto.strip()
    if t.startswith("[") and t.endswith("]"):
        t = t[1:-1]
    t, sep, zona = t.partition("%")  # zona de endereço local (fe80::1%eth0): só com cara de interface
    if sep and not _ZONA.fullmatch(zona):
        return None
    try:
        ip = ipaddress.ip_address(t)
    except ValueError:
        return None
    return ip.ipv4_mapped if ip.version == 6 and ip.ipv4_mapped else ip


def ip_canonico(texto) -> str | None:
    """Forma única de um IP (IPv6 comprimido; IPv4 mapeado vira IPv4), ou None se não for IP."""
    ip = _ip(texto)
    return None if ip is None else str(ip)


def rede_canonica(texto, estrita: bool = True) -> str | None:
    """Forma única de um prefixo (`203.0.113.0/24`); IP sozinho vira /32 ou /128.

    Com `estrita`, bits de máquina ligados (`203.0.113.7/24`) são recusados: quase sempre é erro de digitação.
    Prefixo IPv4 mapeado (`::ffff:10.0.0.1`, `::ffff:10.0.0.0/120`) vira a forma IPv4, como em ip_canonico;
    mapeado mais largo que /96 é recusado. Texto com `%` (zona IPv6) é recusado.
    """
    if not isinstance(texto, str) or not 2 <= len(texto) <= 64 or "%" in texto:
        return None  # rede não tem zona; o texto depois do `%` seria livre
    try:
        rede = ipaddress.ip_network(texto.strip(), strict=estrita)
    except ValueError:
        return None
    if rede.version == 6 and rede.overlaps(_MAPEADAS):
        if rede.prefixlen < 96:
            return None
        base = rede.network_address.ipv4_mapped
        return str(ipaddress.ip_network(f"{base}/{rede.prefixlen - 96}"))
    return str(rede)


_MAPEADAS = ipaddress.ip_network("::ffff:0:0/96")


def alcance(ip_texto) -> str:
    """De onde um endereço de escuta ou de destino é alcançável: loopback, privada, publica ou todas.

    `todas` é o endereço curinga (0.0.0.0 ou ::). Para as regras, porta "pública" é
    alcance em ALCANCES_PUBLICOS. As redes privadas são uma lista fixa, igual em todo Python.
    """
    ip = _ip(ip_texto)
    if ip is None:
        raise ValueError("endereço IP inválido")
    if ip.is_unspecified:
        return "todas"
    if ip.is_loopback:
        return "loopback"
    return "privada" if any(ip.version == r.version and ip in r for r in _PRIVADAS) else "publica"
