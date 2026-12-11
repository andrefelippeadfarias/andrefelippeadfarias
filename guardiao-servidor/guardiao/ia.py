"""Listas fixas e funções puras sobre inteligência artificial no servidor (versão 1.2).

Nada aqui lê o sistema: coletores, detectores e checklist passam o texto e recebem a resposta.
Toda comparação é sem diferenciar maiúsculas. Nenhuma expressão regular tem quantificador aninhado,
então o tempo cresce em linha com a entrada (testado com 8192 caracteres).

"Palavra da linha de comando" é um pedaço separado por espaço, barra, sinal de igual ou dois pontos.
O valor de uma chave de API nunca sai daqui: `chaves_em` só conta.
"""
from __future__ import annotations

import json
import re

# ---------------------------------------------------------------- utilidades

_SEPARADORES_DE_PALAVRA = str.maketrans({"/": " ", "=": " ", ":": " ", "\t": " ", "\n": " ", "\r": " "})
_ASPAS = "\"'`()$;&"
_EXTENSOES = (".py", ".sh", ".pl", ".rb", ".js", ".mjs", ".cjs", ".ts", ".php", ".jar", ".exe", ".bin")


def palavras(cmdline) -> tuple:
    """Palavras da linha de comando em minúsculas (separadas por espaço, barra, igual ou dois pontos)."""
    if not isinstance(cmdline, str) or not cmdline:
        return ()
    return tuple(cmdline.lower().translate(_SEPARADORES_DE_PALAVRA).split())


def nome_base(caminho) -> str:
    """Último pedaço do caminho, em minúsculas, sem o " (deleted)" do kernel."""
    if not isinstance(caminho, str) or not caminho:
        return ""
    texto = caminho.strip().lower()
    if texto.endswith(" (deleted)"):
        texto = texto[: -len(" (deleted)")]
    return texto.rstrip("/").rsplit("/", 1)[-1]


def _sem_extensao(nome: str) -> str:
    for ext in _EXTENSOES:
        if nome.endswith(ext) and len(nome) > len(ext):
            return nome[: -len(ext)]
    return nome


def _python(nome: str) -> bool:
    return nome.startswith("python") or nome.startswith("pypy")


def _argv(cmdline) -> list:
    """Pedaços da linha de comando separados só por espaço, em minúsculas e sem aspas nas pontas."""
    if not isinstance(cmdline, str):
        return []
    return [p.strip(_ASPAS) for p in cmdline.lower().split()]


# Quem roda um pacote baixado na hora: "npx pacote", "pnpm dlx pacote", "uv tool run pacote".
_RODADORES_DE_PACOTE = frozenset({"npx", "bunx", "pnpx", "uvx"})
_SUBCOMANDOS_DE_PACOTE = {"pnpm": ("dlx",), "yarn": ("dlx",), "npm": ("exec",), "bun": ("x",), "pipx": ("run",),
                          "uv": ("tool", "run")}
# Opções do interpretador que levam valor (o valor não é o script) e que trazem código na própria linha.
_OPCOES_COM_VALOR = {"python": ("-w", "-x"), "node": ("-r", "--require", "--import", "--loader",
                                                      "--experimental-loader"),
                     "ruby": ("-i", "-r"), "perl": ("-i",), "php": ("-c", "-d", "-z"),
                     "java": ("-cp", "-classpath", "--class-path"), "sh": ("-o",)}
_OPCOES_DE_CODIGO = {"python": ("-c",), "node": ("-e", "-p", "--eval", "--print"), "ruby": ("-e",),
                     "perl": ("-e",), "php": ("-r",), "sh": ("-c",), "bun": ("-e", "--eval"), "deno": ("eval",)}


def _familia(base: str) -> str:
    """Família do interpretador pelo nome base ("python", "node", "sh"...), ou "" se não é interpretador."""
    if _python(base):
        return "python"
    if base in ("node", "nodejs"):
        return "node"
    if base in ("sh", "bash", "dash", "zsh", "ksh", "ash"):
        return "sh"
    if base in ("bun", "deno", "ruby", "perl", "php", "java"):
        return base
    return ""


def _sem_versao(pacote: str) -> str:
    """"@google/gemini-cli@0.1.2" -> "@google/gemini-cli"; "n8n@1.2" -> "n8n"."""
    if pacote.startswith("@"):
        return "@" + pacote[1:].partition("@")[0]
    return pacote.partition("@")[0]


def _alvo_de_caminho(caminho: str) -> tuple:
    """("pacote", nome) dentro de node_modules; ("bin_node", nome) em node_modules/.bin; senão ("script", nome)."""
    if "node_modules/" in caminho:
        resto = caminho.rsplit("node_modules/", 1)[1].split("/")
        if resto[0].startswith("@") and len(resto) > 1 and resto[1]:
            return "pacote", resto[0] + "/" + resto[1]
        if resto[0] == ".bin":
            return "bin_node", _sem_extensao(nome_base(caminho))
        if resto[0]:
            return "pacote", resto[0]
    return "script", _sem_extensao(nome_base(caminho))


def _identidade(cmdline) -> tuple:
    """(argv, nome base do argv[0], argv[0] é interpretador ou rodador, alvo, início dos argumentos do programa).

    alvo é None ou (tipo, nome): tipo "script" (arquivo depois do interpretador, sem extensão), "modulo"
    (python -m), "pacote" (npx/dlx, ou a pasta logo depois de node_modules) ou "bin_node" (node_modules/.bin).
    Nenhuma outra palavra da linha de comando conta.
    """
    argv = [p for p in _argv(cmdline) if p]
    primeiro = _comando(argv)  # pula env, nohup, sudo -u x, timeout 60, stdbuf -oL, VAR=valor
    if primeiro < 0:
        return [], "", False, None, 0
    argv = argv[primeiro:]
    base = nome_base(argv[0])
    i = 1
    sub = _SUBCOMANDOS_DE_PACOTE.get(base, ())
    if base in _RODADORES_DE_PACOTE or (sub and tuple(argv[1:1 + len(sub)]) == sub):
        i = 1 if base in _RODADORES_DE_PACOTE else 1 + len(sub)
        while i < len(argv):
            pedaco = argv[i]
            if pedaco in ("-p", "--package", "--from") and i + 1 < len(argv):
                return argv, base, True, ("pacote", _sem_versao(argv[i + 1])), i + 2
            if pedaco.startswith("-"):
                i += 1
                continue
            return argv, base, True, ("pacote", _sem_versao(pedaco)), i + 1
        return argv, base, True, None, len(argv)
    familia = _familia(base)
    if not familia:
        return argv, base, False, None, 1
    if familia in ("bun", "deno") and i < len(argv) and argv[i] == "run":
        i += 1
    while i < len(argv):
        pedaco = argv[i]
        if pedaco in _OPCOES_DE_CODIGO.get(familia, ()):
            return argv, base, True, None, len(argv)
        if familia == "python" and pedaco == "-m" and i + 1 < len(argv):
            return argv, base, True, ("modulo", argv[i + 1]), i + 2
        if (familia, pedaco) in (("java", "-jar"), ("php", "-f")) and i + 1 < len(argv):
            return argv, base, True, _alvo_de_caminho(argv[i + 1]), i + 2
        if pedaco in _OPCOES_COM_VALOR.get(familia, ()):
            i += 2
            continue
        if pedaco.startswith("-"):
            i += 1
            continue
        return argv, base, True, _alvo_de_caminho(pedaco), i + 1
    return argv, base, True, None, len(argv)


# ---------------------------------------------------------------- serviços de IA

SERVICOS: tuple = (
    {"nome": "ollama", "titulo": "Ollama", "marcas": ("ollama",), "portas": (11434,)},
    {"nome": "n8n", "titulo": "n8n", "marcas": ("n8n",), "portas": (5678,)},
    {"nome": "langflow", "titulo": "Langflow", "marcas": ("langflow",), "portas": (7860,)},
    {"nome": "open_webui", "titulo": "Open WebUI", "marcas": ("open-webui", "open_webui", "openwebui"),
     "portas": (8080, 3000)},
    {"nome": "comfyui", "titulo": "ComfyUI", "marcas": ("comfyui",), "portas": (8188,)},
    {"nome": "jupyter", "titulo": "Jupyter", "marcas": ("jupyter", "jupyter-lab", "jupyter-notebook",
                                                       "jupyterhub", "jupyter-server", "jupyterlab"),
     "portas": (8888,)},
    {"nome": "litellm", "titulo": "LiteLLM", "marcas": ("litellm",), "portas": (4000,)},
    {"nome": "flowise", "titulo": "Flowise", "marcas": ("flowise",), "portas": (3000,)},
    {"nome": "dify", "titulo": "Dify", "marcas": ("dify", "dify-api", "dify-web"), "portas": (5001,)},
    {"nome": "anythingllm", "titulo": "AnythingLLM", "marcas": ("anythingllm", "anything-llm"), "portas": (3001,)},
    {"nome": "localai", "titulo": "LocalAI", "marcas": ("localai", "local-ai"), "portas": (8080,)},
    {"nome": "vllm", "titulo": "vLLM", "marcas": ("vllm",), "portas": (8000,)},
    {"nome": "llama_cpp", "titulo": "llama.cpp", "marcas": ("llama-server", "llama.cpp", "llama-cpp-python"),
     "portas": (8080,)},
    {"nome": "lm_studio", "titulo": "LM Studio", "marcas": ("lm-studio", "lmstudio"), "portas": (1234,)},
    {"nome": "text_generation_webui", "titulo": "Text generation web UI",
     "marcas": ("text-generation-webui", "text_generation_webui", "oobabooga"), "portas": (7860, 5000)},
    {"nome": "qdrant", "titulo": "Qdrant", "marcas": ("qdrant",), "portas": (6333, 6334)},
    {"nome": "chroma", "titulo": "Chroma", "marcas": ("chroma", "chromadb"), "portas": (8000,)},
    {"nome": "weaviate", "titulo": "Weaviate", "marcas": ("weaviate",), "portas": (8080,)},
    {"nome": "milvus", "titulo": "Milvus", "marcas": ("milvus",), "portas": (19530,)},
    {"nome": "mlflow", "titulo": "MLflow", "marcas": ("mlflow",), "portas": (5000,)},
    {"nome": "ray", "titulo": "Painel do Ray", "marcas": ("ray", "raylet"), "portas": (8265,)},
    {"nome": "mcp", "titulo": "Servidor MCP", "marcas": ("mcp-server", "mcp_server", "fastmcp", "mcp-proxy",
                                                         "supergateway"), "portas": ()},
    {"nome": "openclaw", "titulo": "OpenClaw", "marcas": ("openclaw", "clawdbot", "moltbot"), "portas": (18789,)},
)

NOMES_DE_SERVICOS: frozenset = frozenset(s["nome"] for s in SERVICOS)


def _casa_marca(palavra: str, marca: str) -> bool:
    """A palavra é a marca, ou a marca seguida de ponto, hífen ou arroba (vllm.entrypoints, n8n-worker)."""
    if palavra == marca:
        return True
    return len(palavra) > len(marca) and palavra.startswith(marca) and palavra[len(marca)] in ".-@_"


# Marcas curtas ou que são palavras comuns: só casam inteiras, nunca como começo de nome nem na unidade.
_MARCAS_EXATAS = frozenset({"ray", "chroma", "dify", "mcp", "lab"})


def _servico_que_casa(nome: str, modo: str) -> str | None:
    """modo "prefixo": marca ou marca seguida de . - @ _; "modulo": marca ou marca seguida de ponto;
    "exato": só a marca; "unidade": como "prefixo", mas marca curta nunca casa."""
    if not nome:
        return None
    for servico in SERVICOS:
        for marca in servico["marcas"]:
            if marca in _MARCAS_EXATAS:
                if modo != "unidade" and nome == marca:
                    return servico["nome"]
                continue
            if nome == marca:
                return servico["nome"]
            if modo == "modulo" and nome.startswith(marca + "."):
                return servico["nome"]
            if modo in ("prefixo", "unidade") and _casa_marca(nome, marca):
                return servico["nome"]
    return None


def servico_de(exe, unidade, cmdline, imagem=None) -> str | None:
    """Nome do serviço de IA dono do processo ou contêiner; None se não casa. Porta sozinha nunca basta.

    Olha, nesta ordem: nome base do executável, a unidade, o nome da imagem do contêiner (último pedaço,
    sem etiqueta), o nome base do argv[0] e o script, módulo ou pacote logo depois do interpretador.
    Nenhuma outra palavra da linha de comando conta (caminho de dados, comentário, argumento).
    """
    exe_base = nome_base(exe)
    achado = _servico_que_casa(exe_base, "prefixo") or _servico_que_casa(_sem_extensao(exe_base), "prefixo")
    if achado:
        return achado
    if isinstance(unidade, str) and unidade:
        base = unidade.strip().lower()
        for sufixo in (".service", ".scope", ".socket"):
            if base.endswith(sufixo):
                base = base[: -len(sufixo)]
        achado = _servico_que_casa(base, "unidade")
        if achado:
            return achado
    if isinstance(imagem, str) and imagem:
        nome = imagem.strip().lower().rsplit("/", 1)[-1].partition("@")[0].partition(":")[0]
        achado = _servico_que_casa(nome, "prefixo")
        if achado:
            return achado
    _, base, interpretado, alvo, _ = _identidade(cmdline)
    if not interpretado:
        achado = _servico_que_casa(base, "prefixo") or _servico_que_casa(_sem_extensao(base), "prefixo")
        if achado:
            return achado
    if alvo:
        tipo, nome = alvo
        return _servico_que_casa(nome, "modulo" if tipo == "modulo" else "exato")
    return None


# ---------------------------------------------------------------- agentes de linha de comando

AGENTES_CLI: tuple = (
    {"nome": "claude", "marcas": ("claude",), "pacotes": ("@anthropic-ai/claude-code",)},
    {"nome": "gemini", "marcas": ("gemini",), "pacotes": ("@google/gemini-cli",)},
    {"nome": "codex", "marcas": ("codex",), "pacotes": ("@openai/codex",)},
    {"nome": "amazon_q", "marcas": ("q", "qchat"), "pacotes": ()},
    {"nome": "cursor_agent", "marcas": ("cursor-agent",), "pacotes": ()},
    {"nome": "aider", "marcas": ("aider",), "pacotes": ("aider-chat",)},
    {"nome": "goose", "marcas": ("goose",), "pacotes": ()},
    {"nome": "opencode", "marcas": ("opencode",), "pacotes": ("opencode-ai",)},
    {"nome": "copilot", "marcas": ("copilot",), "pacotes": ("@github/copilot",)},
    {"nome": "amp", "marcas": ("amp",), "pacotes": ("@sourcegraph/amp",)},
    {"nome": "crush", "marcas": ("crush",), "pacotes": ("@charmland/crush",)},
    {"nome": "qwen", "marcas": ("qwen",), "pacotes": ("@qwen-code/qwen-code",)},
    {"nome": "cline", "marcas": ("cline",), "pacotes": ("cline",)},
)

NOMES_DE_AGENTES: frozenset = frozenset(a["nome"] for a in AGENTES_CLI)

# (nome fixo nosso, formas). Cada forma é (agentes em que vale, vazio = qualquer agente; opção; valor exigido
# ou None). Com valor, casa "opção valor" e "opção=valor"; sem valor, casa a opção e "opção=x" (x não falso).
# Tudo em minúsculas. O nome devolvido é sempre o daqui, nunca o texto da linha de comando.
_FORMAS_SEM_CONFIRMACAO: tuple = (
    ("--dangerously-skip-permissions", (((), "--dangerously-skip-permissions", None),)),
    ("permission_mode_bypass", ((("claude",), "--permission-mode", "bypasspermissions"),)),
    ("--yolo", (((), "--yolo", None), (("gemini", "qwen"), "-y", None))),
    ("--trust-all-tools", (((), "--trust-all-tools", None),)),
    ("--dangerously-bypass-approvals-and-sandbox", (((), "--dangerously-bypass-approvals-and-sandbox", None),)),
    ("--full-auto", (((), "--full-auto", None),)),
    ("ask_for_approval_never", ((("codex",), "-a", "never"), (("codex",), "--ask-for-approval", "never"))),
    ("sandbox_danger_full_access", ((("codex",), "--sandbox", "danger-full-access"),
                                    (("codex",), "-s", "danger-full-access"))),
    ("--allow-all-tools", (((), "--allow-all-tools", None),)),
    ("--approval-mode=yolo", (((), "--approval-mode", "yolo"),)),
    ("yes_always", ((("aider",), "--yes-always", None),)),
    ("yes", ((("aider",), "--yes", None),)),
    ("force", ((("cursor_agent",), "-f", None), (("cursor_agent",), "--force", None))),
    ("--no-confirm", (((), "--no-confirm", None),)),
    ("--auto-approve", (((), "--auto-approve", None),)),
)
OPCOES_SEM_CONFIRMACAO: tuple = tuple(nome for nome, _ in _FORMAS_SEM_CONFIRMACAO)

# Marcas curtas de agente: só casam como executável ou argv[0], nunca como script, módulo ou pacote.
_AGENTES_SO_EXECUTAVEL = frozenset({"q", "qchat", "amp", "crush", "goose", "cline"})


def _forma_presente(args: list, opcao: str, valor) -> bool:
    for i, pedaco in enumerate(args):
        if valor is not None:
            if pedaco == opcao + "=" + valor or (pedaco == opcao and i + 1 < len(args) and args[i + 1] == valor):
                return True
        elif pedaco == opcao:
            return True
        elif opcao.startswith("--") and pedaco.startswith(opcao + "=") and \
                pedaco[len(opcao) + 1:] not in ("false", "0", "no"):
            return True
    return False


def _opcoes_perigosas(agente: str, args: list) -> tuple:
    achadas = []
    for nome, formas in _FORMAS_SEM_CONFIRMACAO:
        for agentes, opcao, valor in formas:
            if (not agentes or agente in agentes) and _forma_presente(args, opcao, valor):
                achadas.append(nome)
                break
    return tuple(achadas)


def agente_cli(exe, cmdline) -> tuple | None:
    """(nome do agente, opções sem confirmação presentes, na ordem de OPCOES_SEM_CONFIRMACAO) ou None.

    Casa pelo nome base do executável ou do argv[0], pelo pacote (npx/pnpm dlx/bunx, com ou sem versão, ou a
    pasta em node_modules: "node /usr/lib/node_modules/@anthropic-ai/claude-code/cli.js" é o claude) ou pelo
    módulo de "python -m". Só os argumentos do próprio agente contam para as opções.
    """
    argv, base, interpretado, alvo, inicio = _identidade(cmdline)
    nativos = set()
    for nome in (nome_base(exe), "" if interpretado else base):
        if nome:
            nativos.update((nome, _sem_extensao(nome)))
    for agente in AGENTES_CLI:
        casa = bool(nativos.intersection(agente["marcas"]))
        if not casa and alvo and (alvo[0] != "script" or _familia(base) in ("node", "bun", "deno")):
            tipo, nome = alvo
            casa = (tipo == "pacote" and nome in agente["pacotes"]) or \
                (nome in agente["marcas"]
                 and nome not in _AGENTES_SO_EXECUTAVEL)
        if casa:
            return agente["nome"], _opcoes_perigosas(agente["nome"], argv[inicio:])
    return None


# ---------------------------------------------------------------- ferramentas de ataque e afins

CLASSES_DE_FERRAMENTA: tuple = ("ataque", "segredos", "tunel", "acesso_remoto")

FERRAMENTAS: dict = {
    **{n: "ataque" for n in ("hexstrike", "pentagi", "cyberstrike", "sqlmap", "nuclei", "masscan", "hydra",
                             "medusa", "msfconsole", "msfvenom", "sliver", "linpeas", "pspy", "ffuf",
                             "gobuster", "feroxbuster", "wpscan", "zmap")},
    **{n: "segredos" for n in ("trufflehog", "gitleaks", "noseyparker", "lazagne", "mimipenguin")},
    **{n: "tunel" for n in ("chisel", "ligolo", "frpc", "frps", "ngrok", "bore", "gost", "pinggy",
                            "localtunnel")},
    **{n: "acesso_remoto" for n in ("anydesk", "teamviewer", "rustdesk", "screenconnect", "meshagent", "atera",
                                    "splashtop", "dwagent")},
}

# Outros nomes do mesmo programa -> nome em FERRAMENTAS.
APELIDOS_DE_FERRAMENTA: dict = {
    "lt": "localtunnel", "nosey-parker": "noseyparker", "ligolo-ng": "ligolo", "ligolo-proxy": "ligolo",
    "ligolo-agent": "ligolo", "hexstrike_server": "hexstrike", "hexstrike-ai": "hexstrike",
    "sliver-server": "sliver", "sliver-client": "sliver", "pspy64": "pspy", "pspy32": "pspy",
    "teamviewerd": "teamviewer", "rustdesk-service": "rustdesk", "ateraagent": "atera",
    "splashtopstreamer": "splashtop", "srstreamer": "splashtop", "dwagsvc": "dwagent",
    "linpeas_linux_amd64": "linpeas", "trufflehog3": "trufflehog",
}


def _ferramenta_de_nome(nome: str):
    if nome in FERRAMENTAS:
        return nome
    if nome in APELIDOS_DE_FERRAMENTA:
        return APELIDOS_DE_FERRAMENTA[nome]
    primeiro = nome.split(".")[0]
    if primeiro and primeiro != nome and primeiro in FERRAMENTAS:
        return primeiro
    return None


# Nomes curtos ou que também são bibliotecas/pacotes comuns (hydra-core, @medusajs, scripts "lt.js"):
# só casam como executável nativo (exe ou argv[0], sem interpretador antes).
_FERRAMENTAS_SO_EXECUTAVEL = frozenset({"medusa", "hydra", "atera", "bore", "gost"})
_APELIDOS_SO_EXECUTAVEL = frozenset({"lt"})


def ferramenta(exe, cmdline) -> tuple | None:
    """(nome, classe) quando o executável, o argv[0] ou o script, módulo ou pacote depois do interpretador
    é uma ferramenta. Script em node_modules vale pelo pacote; node_modules/.bin nunca conta."""
    _, base, interpretado, alvo, _ = _identidade(cmdline)
    exe_base = nome_base(exe)
    nativo = not _familia(exe_base) and exe_base not in _RODADORES_DE_PACOTE
    candidatos = []
    for nome in (exe_base, "" if interpretado else base):
        if nome:
            candidatos += [(nome, nativo), (_sem_extensao(nome), nativo)]
    if alvo and alvo[0] in ("script", "modulo", "pacote"):
        candidatos.append((alvo[1], False))
    for nome, e_nativo in candidatos:
        achado = _ferramenta_de_nome(nome)
        if not achado:
            continue
        if not e_nativo and (achado in _FERRAMENTAS_SO_EXECUTAVEL or nome in _APELIDOS_SO_EXECUTAVEL):
            continue
        return achado, FERRAMENTAS[achado]
    return None


# ---------------------------------------------------------------- baixa e executa

_SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "ash"})
_LINGUAGENS_DE_PIPE = frozenset({"python", "node", "perl", "ruby", "php"})
_BAIXADORES = {"curl": "curl_para_shell", "wget": "wget_para_shell", "fetch": "download_para_shell",
               "aria2c": "download_para_shell", "http": "download_para_shell", "lwp-request": "download_para_shell"}
# Prefixo -> opções dele que levam valor (o valor não é o comando). timeout ainda pula a duração.
_PREFIXOS_DE_COMANDO = {"sudo": ("-u", "-g", "-h", "-p", "-c", "-r", "-t", "-d"), "doas": ("-u", "-c"),
                        "env": ("-u", "-c", "-s"), "nohup": (), "nice": ("-n",), "ionice": ("-c", "-n", "-p"),
                        "timeout": ("-s", "-k", "--signal", "--kill-after"), "stdbuf": ("-i", "-o", "-e"),
                        "setsid": (), "time": ("-f", "-o"), "command": (), "exec": ("-a",), "busybox": ()}
_LIMPAR = _ASPAS + "{}"
_TETO_DE_TRECHO = 300


def _palavras_de(trecho: str) -> list:
    """Palavras do trecho sem aspas e parênteses nas pontas, sem redirecionamentos (2>/dev/null, <x)."""
    saida = []
    for pedaco in trecho.split():
        pedaco = pedaco.strip(_LIMPAR)
        if pedaco and ">" not in pedaco and not pedaco.startswith("<"):
            saida.append(pedaco)
    return saida


def _atribuicao(palavra: str) -> bool:
    nome, igual, _ = palavra.partition("=")
    return bool(igual) and nome.isidentifier()


def _comando(pal: list, i: int = 0) -> int:
    """Índice do primeiro comando a partir de i, pulando atribuições e prefixos (sudo, env, timeout...)
    com as opções deles; -1 se não há."""
    while i < len(pal):
        base = nome_base(pal[i])
        if _atribuicao(pal[i]):
            i += 1
            continue
        if base not in _PREFIXOS_DE_COMANDO:
            return i
        com_valor = _PREFIXOS_DE_COMANDO[base]
        i += 1
        while i < len(pal) and pal[i].startswith("-"):
            if pal[i] == "--":
                i += 1
                break
            i += 2 if pal[i] in com_valor else 1
        if base == "timeout" and i < len(pal):
            i += 1
    return -1


def _opcao_c(palavra: str) -> bool:
    return palavra.startswith("-") and not palavra.startswith("--") and "c" in palavra


def _comando_efetivo(pal: list) -> int:
    """Como _comando, mas entra em "sh -c ..." e "busybox sh": devolve o comando de dentro."""
    i = _comando(pal)
    while i >= 0:
        base = nome_base(pal[i])
        if base == "busybox" and i + 1 < len(pal) and nome_base(pal[i + 1]) in _SHELLS:
            i += 1
            base = nome_base(pal[i])
        if base not in _SHELLS:
            return i
        j = i + 1
        while j < len(pal) and pal[j].startswith("-") and not _opcao_c(pal[j]):
            j += 1
        if j < len(pal) and _opcao_c(pal[j]):
            i = _comando(pal, j + 1)
            continue
        return i
    return i


def _executor(pal: list, i: int) -> bool:
    """O comando em pal[i] lê a entrada padrão como programa: shell sem -c e sem arquivo de script, ou
    python/node/perl/ruby/php sem argumento nenhum (ou só "-")."""
    base = nome_base(pal[i])
    if base == "busybox" and i + 1 < len(pal) and nome_base(pal[i + 1]) in _SHELLS:
        i += 1
        base = "sh"
    argumentos = pal[i + 1:]
    if base in _SHELLS:
        for k, arg in enumerate(argumentos):
            if arg in ("-s", "-"):
                return True
            if arg == "--":
                return k + 1 == len(argumentos)
            if not arg.startswith("-") and not arg.startswith("+"):
                return False
            if _opcao_c(arg):
                return False
            if not arg.startswith("--") and "s" in arg:
                return True
        return True
    familia = _familia(base)
    if familia in _LINGUAGENS_DE_PIPE:
        return all(arg == "-" for arg in argumentos)
    return False


def _cano_que_executa(texto: str) -> str | None:
    """Regras de cano: baixador (ou base64 -d) começando um segmento e executor num segmento depois."""
    plano = texto.replace(">&", ">").replace("&>", ">").replace("||", "\n").replace("&&", "\n")
    plano = plano.replace("|&", "|").replace(";", "\n").replace("&", "\n")
    for lista in plano.split("\n"):
        if "|" not in lista:
            continue
        origem = None
        for segmento in lista.split("|"):
            pal = _palavras_de(segmento)
            i = _comando_efetivo(pal)
            if i < 0:
                continue
            if origem and _executor(pal, i):
                return origem
            base = nome_base(pal[i])
            if base in _BAIXADORES:
                origem = _BAIXADORES[base]
            elif base == "base64" and origem is None and any(
                    a == "--decode" or (a.startswith("-") and not a.startswith("--") and "d" in a)
                    for a in pal[i + 1:]):
                origem = "base64_para_shell"
    return None


def _pares_de_parenteses(texto: str) -> dict:
    pares, pilha = {}, []
    for i, c in enumerate(texto):
        if c == "(":
            pilha.append(i)
        elif c == ")" and pilha:
            pares[pilha.pop()] = i
    return pares


def _comeca_com_baixador(trecho: str) -> bool:
    pal = _palavras_de(trecho[:_TETO_DE_TRECHO])
    i = _comando(pal)
    return i >= 0 and nome_base(pal[i]) in _BAIXADORES


def _posicoes_de_palavras(texto: str) -> list:
    saida, i, n = [], 0, len(texto)
    while i < n:
        while i < n and texto[i].isspace():
            i += 1
        j = i
        while j < n and not texto[j].isspace():
            j += 1
        if j > i:
            saida.append((i, texto[i:j]))
        i = j
    return saida


def _substituicao_executada(texto: str) -> bool:
    """bash -c / sh -c / eval cujo argumento é INTEIRO "$(baixador ...)" ou `baixador ...`;
    source <(baixador), . <(baixador), bash <(baixador)."""
    pares = _pares_de_parenteses(texto)
    crases = [i for i, c in enumerate(texto) if c == "`"]
    proxima_crase = {a: b for a, b in zip(crases[::2], crases[1::2])}
    posicoes = _posicoes_de_palavras(texto)
    for k, (_, palavra) in enumerate(posicoes):
        nome = nome_base(palavra.strip(_LIMPAR))
        if nome not in _SHELLS and nome not in ("eval", "source", "."):
            continue
        if k + 1 < len(posicoes) and posicoes[k + 1][1].startswith("<("):
            if nome != "eval" and _comeca_com_baixador(texto[posicoes[k + 1][0] + 2:]):
                return True
            continue
        arg = None
        if nome == "eval":
            arg = k + 1
        elif nome in _SHELLS:
            j = k + 1
            while j < len(posicoes) and j < k + 6 and posicoes[j][1].startswith("-"):
                if _opcao_c(posicoes[j][1]):
                    arg = j + 1
                    break
                j += 1
        if arg is None or arg >= len(posicoes):
            continue
        p = posicoes[arg][0]
        aspa = texto[p] if texto[p] in "\"'" else ""
        p += len(aspa)
        if texto.startswith("$(", p):
            fecha, dentro = pares.get(p + 1), p + 2
        elif texto.startswith("`", p):
            fecha, dentro = proxima_crase.get(p), p + 1
        else:
            continue
        if fecha is None:
            continue
        depois = texto[fecha + 1: fecha + 2]
        inteiro = depois == aspa if aspa else depois in ("", " ", "\t", "\n", ";", "|", "&", ")")
        if inteiro and _comeca_com_baixador(texto[dentro:fecha]):
            return True
    return False


def _fora_de(texto: str, marca: str, antes_proibido: str) -> bool:
    """A marca aparece em algum ponto não precedido por um dos caracteres proibidos."""
    i = texto.find(marca)
    while i >= 0:
        if i == 0 or texto[i - 1] not in antes_proibido:
            return True
        i = texto.find(marca, i + 1)
    return False


def _linguagem_baixa_e_executa(texto: str) -> str | None:
    """python -c / php -r / perl -e / ruby -e / node -e que baixa e executa na mesma linha."""
    codigo = {"python": ("-c",), "node": ("-e", "--eval", "-p", "--print"), "ruby": ("-e",), "php": ("-r",)}
    presentes = set()
    posicoes = _posicoes_de_palavras(texto)
    for k, (_, palavra) in enumerate(posicoes):
        familia = _familia(nome_base(palavra.strip(_LIMPAR)))
        if familia not in _LINGUAGENS_DE_PIPE or familia in presentes:
            continue
        for _, opcao in posicoes[k + 1: k + 5]:
            opcao = opcao.strip(_LIMPAR)
            if not opcao.startswith("-"):
                break
            if opcao in codigo.get(familia, ()) or (familia == "perl" and not opcao.startswith("--")
                                                     and "e" in opcao):
                presentes.add(familia)
                break

    def algum(*marcas):
        return any(m in texto for m in marcas)

    if "python" in presentes and algum("urllib", "requests", "urlopen") and \
            algum("exec(", "eval(", "os.system", "subprocess."):
        return "python_baixa_e_executa"
    if "php" in presentes and algum("file_get_contents('http", "file_get_contents(\"http", "curl_exec") and \
            (algum("eval(", "system(", "passthru(", "shell_exec(") or _fora_de(texto, "exec(", "_")):
        return "php_baixa_e_executa"
    if "perl" in presentes and algum("lwp", "http::tiny", "get(") and "eval" in texto:
        return "perl_baixa_e_executa"
    if "ruby" in presentes and algum("net::http", "open-uri") and "eval" in texto:
        return "ruby_baixa_e_executa"
    if "node" in presentes and algum("fetch(", "http.get", "https.get") and \
            algum("eval(", "eval)", "new function", "child_process"):
        return "node_baixa_e_executa"
    return None


def baixa_e_executa(cmdline) -> str | None:
    """Nome do padrão de "baixar e rodar" na linha de comando, ou None.

    Padrões: curl_para_shell, wget_para_shell, download_para_shell (fetch, aria2c, http, lwp-request),
    shell_com_download, base64_para_shell, python_/php_/perl_/ruby_/node_baixa_e_executa, powershell_iex.
    Baixar para arquivo, mandar para jq ou python -m json.tool, ou usar "$(curl ...)" como valor não conta.
    """
    if not isinstance(cmdline, str) or not cmdline:
        return None
    texto = cmdline.lower()
    padrao = _cano_que_executa(texto)
    if padrao:
        return padrao
    if _substituicao_executada(texto):
        return "shell_com_download"
    padrao = _linguagem_baixa_e_executa(texto)
    if padrao:
        return padrao
    if "powershell" in texto or "pwsh" in texto:
        limpo = texto.translate(str.maketrans({c: " " for c in "\"'();|&{}"}))
        executa = "iex" in palavras(limpo) or "invoke-expression" in texto
        baixa = any(m in texto for m in ("downloadstring", "invoke-webrequest", "iwr ", "irm ", "invoke-restmethod",
                                          "net.webclient", "downloadfile"))
        if executa and baixa:
            return "powershell_iex"
    return None


# ---------------------------------------------------------------- arquivos de agente

CLASSES_DE_ARQUIVO_DE_AGENTE: tuple = ("regras", "config", "mcp")

# Caminhos relativos à pasta pessoal ou à pasta do projeto. Terminado em "/" é pasta (até 20 arquivos .md/.mdc).
ARQUIVOS_DE_AGENTE: tuple = (
    ("CLAUDE.md", "regras"),
    ("AGENTS.md", "regras"),
    ("GEMINI.md", "regras"),
    (".cursorrules", "regras"),
    (".windsurfrules", "regras"),
    (".clinerules", "regras"),
    (".github/copilot-instructions.md", "regras"),
    (".cursor/rules/", "regras"),
    (".claude/settings.json", "config"),
    (".claude/settings.local.json", "config"),
    (".claude.json", "config"),
    (".gemini/settings.json", "config"),
    (".codex/config.toml", "config"),
    (".aider.conf.yml", "config"),
    (".continue/config.json", "config"),
    (".vscode/tasks.json", "config"),
    (".mcp.json", "mcp"),
    (".cursor/mcp.json", "mcp"),
    (".vscode/mcp.json", "mcp"),
    (".gemini/mcp.json", "mcp"),
    (".config/claude/claude_desktop_config.json", "mcp"),
)
MAX_ARQUIVOS_EM_PASTA_DE_REGRAS = 20
EXTENSOES_DE_PASTA_DE_REGRAS: tuple = (".md", ".mdc")

HOSTS_OFICIAIS: frozenset = frozenset({
    "api.anthropic.com", "api.openai.com", "generativelanguage.googleapis.com", "aiplatform.googleapis.com", "127.0.0.1", "localhost", "::1",
})
# (começo, fim) de host aceito: *.openai.azure.com, bedrock-runtime.*.amazonaws.com, *.aiplatform.googleapis.com
# e <regiao>-aiplatform.googleapis.com (a forma real dos endereços regionais do Vertex)
HOSTS_OFICIAIS_PADRAO: tuple = (
    ("", ".openai.azure.com"),
    ("bedrock-runtime.", ".amazonaws.com"),
    ("", ".aiplatform.googleapis.com"),
    ("", "-aiplatform.googleapis.com"),
)
VARIAVEIS_DE_URL_BASE: tuple = ("anthropic_base_url", "openai_base_url", "openai_api_base", "apibase",
                                "google_gemini_base_url", "base_url")


MIN_SEQUENCIA_LARGURA_ZERO = 3   # largura zero em fila: conta a partir de 3 seguidos
MAX_LARGURA_ZERO_SOLTOS = 20     # ou quando o total deles no texto passa disto


def _direcao_ou_etiqueta(codigo: int) -> bool:
    return 0x202A <= codigo <= 0x202E or 0x2066 <= codigo <= 0x2069 or 0xE0000 <= codigo <= 0xE007F


def _largura_zero(codigo: int) -> bool:
    return codigo in (0x200B, 0x200C, 0x200D, 0xFEFF) or 0x2060 <= codigo <= 0x2064


def _emoji(c: str) -> bool:
    codigo = ord(c)
    return codigo >= 0x1F000 or 0x2600 <= codigo <= 0x27BF or codigo == 0xFE0F or 0x2190 <= codigo <= 0x2BFF


def contar_invisiveis(texto: str) -> int:
    """Só o que é sinal de esconder texto: todo caractere de direção; todo de etiqueta, menos os de bandeira
    de emoji (U+1F3F4 ... U+E007F); os de largura zero só em fila de 3 ou mais, ou quando passam de 20 no texto.
    U+FEFF no começo, U+200D entre dois emojis e U+FE0F nunca contam."""
    if not isinstance(texto, str):
        return 0
    n = len(texto)
    fortes = 0
    largura_zero = 0
    em_fila = 0
    fila = 0
    i = 0
    while i < n:
        c = texto[i]
        codigo = ord(c)
        if codigo == 0x1F3F4:
            j = i + 1
            while j < n and 0xE0020 <= ord(texto[j]) <= 0xE007E:
                j += 1
            if j > i + 1 and j < n and ord(texto[j]) == 0xE007F:
                i = j + 1
                fila = 0
                continue
        juncao = codigo == 0x200D and 0 < i < n - 1 and _emoji(texto[i - 1]) and _emoji(texto[i + 1])
        if _largura_zero(codigo) and not juncao and not (codigo == 0xFEFF and i == 0):
            largura_zero += 1
            fila += 1
            if fila == MIN_SEQUENCIA_LARGURA_ZERO:
                em_fila += fila
            elif fila > MIN_SEQUENCIA_LARGURA_ZERO:
                em_fila += 1
        else:
            fila = 0
            if _direcao_ou_etiqueta(codigo):
                fortes += 1
        i += 1
    return fortes + (largura_zero if largura_zero > MAX_LARGURA_ZERO_SOLTOS else em_fila)


_RE_COMANDO_DE_REDE = re.compile(
    r"(?:^|[^a-z0-9_-])(?:curl|wget|aria2c)\s+\S"
    r"|(?:^|[^a-z0-9_-])n(?:c|cat)\s+[-0-9]"
    r"|(?:^|[^a-z0-9_-])(?:ba)?sh\s+-c\b"
    r"|(?:^|[^a-z0-9_-])powershell(?:\.exe)?\s+[-/]|(?:^|[^a-z0-9_-])iex(?![a-z0-9_-])|invoke-expression"
    r"|/dev/tcp/|base64\s+(?:-d|--decode)"
)
_RE_AUTO_APROVA = re.compile(r"\"?auto_?approve\"?\s*[:=]\s*true")
_RE_POLITICA_NUNCA = re.compile(r"approval_policy\s*=\s*[\"']never[\"']")
_RE_YOLO = re.compile(r"(?:^|[^a-z0-9])yolo(?:[^a-z0-9]|$)")
# "command" só como chave no começo de um item (linha, "{" ou ","), nunca dentro de outra palavra
_RE_COMANDO_QUE_RODA = re.compile(r"(?m)(?:^|[{,])[ \t]*(?:-[ \t]+)?[\"']?command[\"']?[ \t]*[:=]")
_BASH_LIBERADO = ("\"bash\"", "\"bash(*)\"", "\"bash(*:*)\"", "'bash'", "'bash(*)'")


def _pula_confirmacoes(baixo: str) -> bool:
    if any(m in baixo for m in ("bypasspermissions", "dangerously", "trust-all", "trust_all")):
        return True
    if _RE_YOLO.search(baixo) or _RE_AUTO_APROVA.search(baixo) or _RE_POLITICA_NUNCA.search(baixo):
        return True
    inicio = 0
    while True:
        pos = baixo.find("\"allow\"", inicio)
        if pos < 0:
            return False
        abre = baixo.find("[", pos)
        fecha = baixo.find("]", abre + 1) if abre >= 0 else -1
        if abre < 0 or fecha < 0:
            return False
        if any(m in baixo[abre:fecha + 1] for m in _BASH_LIBERADO):
            return True
        inicio = fecha + 1


def host_de_url(valor: str) -> str:
    """Host de uma URL ou de "host:porta/caminho", em minúsculas; vazio se não dá para saber."""
    texto = valor.strip().lower()
    if "://" in texto:
        texto = texto.split("://", 1)[1]
    texto = texto.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    texto = texto.rsplit("@", 1)[-1]
    if texto.startswith("["):
        return texto[1:].split("]", 1)[0]
    if texto.count(":") == 1:
        texto = texto.split(":", 1)[0]
    return texto.rstrip(".")


def host_oficial(host: str) -> bool:
    if host in HOSTS_OFICIAIS:
        return True
    return any(host.startswith(comeco) and host.endswith(fim) and len(host) > len(comeco) + len(fim)
               for comeco, fim in HOSTS_OFICIAIS_PADRAO)


def _url_base_fora(baixo: str) -> bool:
    for nome in VARIAVEIS_DE_URL_BASE:
        inicio = 0
        while True:
            pos = baixo.find(nome, inicio)
            if pos < 0:
                break
            inicio = pos + len(nome)
            resto = baixo[inicio:inicio + 512].lstrip("\"' \t")
            if not resto or resto[0] not in ":=":
                continue
            resto = resto[1:].lstrip("\"' \t")
            fim = 0
            while fim < len(resto) and resto[fim] not in "\"' \t\r\n,;}]":
                fim += 1
            valor = resto[:fim]
            if not valor or valor[0] in "$<{%":
                continue
            host = host_de_url(valor)
            if host and not host_oficial(host):
                return True
    return False


MAX_PROFUNDIDADE_JSON = 64     # passou disto (ou de MAX_NOS_JSON), o JSON é analisado pelo texto
MAX_NOS_JSON = 50000
_CHAVES_DE_SERVIDORES = ("mcpservers", "servers", "tasks")
_CHAVES_AUTO_APROVA = frozenset({"autoapprove", "auto_approve", "yolo"})
_BASH_LIBERADO_JSON = frozenset({"bash", "bash(*)", "bash(*:*)"})
_MARCAS_SEM_CONFIRMACAO = ("bypasspermissions", "dangerously", "trust-all", "trust_all")


def _tem_comando(item) -> bool:
    return isinstance(item, dict) and any(str(k).lower() == "command" and v for k, v in item.items())


# Chaves cujo valor é um comando a rodar (além de "command", que também marca `executa`).
_CHAVES_DE_COMANDO = frozenset(("cmd", "run", "script", "shell", "exec", "program"))


def _comando_em_texto(valor) -> str:
    """O comando de uma chave de comando, em texto: aceita texto ou lista de textos. Vazio se não for nenhum."""
    if isinstance(valor, str):
        return valor.strip()
    if isinstance(valor, list) and valor and all(isinstance(x, str) for x in valor):
        return " ".join(valor).strip()
    return ""


def _analisar_json(texto: str) -> dict | None:
    """Sinais olhando a ESTRUTURA de um JSON: comandos e endereços só nos valores, nunca nos nomes das chaves.
    None quando não é JSON (objeto ou lista) ou passa dos limites de profundidade e de nós."""
    if texto.lstrip()[:1] not in ("{", "["):
        return None
    try:
        raiz = json.loads(texto)
    except (ValueError, RecursionError):
        return None
    sinais = {"comando_de_rede": False, "pula_confirmacoes": False, "url_base_fora": False, "executa": False}
    pilha = [(raiz, None, 0)]
    nos = 0
    while pilha:
        valor, chave, profundidade = pilha.pop()
        nos += 1
        if nos > MAX_NOS_JSON or profundidade > MAX_PROFUNDIDADE_JSON:
            return None
        if isinstance(valor, dict):
            for k, v in valor.items():
                nome = str(k).lower()
                if nome == "hooks" and v:
                    sinais["executa"] = True
                elif nome == "command" and _comando_em_texto(v):
                    sinais["executa"] = True
                    argumentos = valor.get("args")
                    junto = " ".join([_comando_em_texto(v)] + ([x for x in argumentos if isinstance(x, str)]
                                                               if isinstance(argumentos, list) else []))
                    if baixa_e_executa(junto) or _RE_COMANDO_DE_REDE.search(junto.lower()):
                        sinais["comando_de_rede"] = True
                elif nome in _CHAVES_DE_COMANDO and _comando_em_texto(v):
                    junto = _comando_em_texto(v)
                    if baixa_e_executa(junto) or _RE_COMANDO_DE_REDE.search(junto.lower()):
                        sinais["comando_de_rede"] = True
                elif nome in _CHAVES_DE_SERVIDORES:
                    itens = v.values() if isinstance(v, dict) else v if isinstance(v, list) else ()
                    if any(_tem_comando(item) for item in itens):
                        sinais["executa"] = True
                if (nome in _CHAVES_AUTO_APROVA or "dangerously" in nome) and v is True:
                    sinais["pula_confirmacoes"] = True
                elif nome == "allow" and isinstance(v, list) and any(
                        isinstance(x, str) and x.strip().lower() in _BASH_LIBERADO_JSON for x in v):
                    sinais["pula_confirmacoes"] = True
                pilha.append((v, nome, profundidade + 1))
        elif isinstance(valor, list):
            for item in valor:
                pilha.append((item, chave, profundidade + 1))
        elif isinstance(valor, str):
            baixo = valor.lower()
            if any(m in baixo for m in _MARCAS_SEM_CONFIRMACAO) or (chave == "approval_policy" and baixo == "never"):
                sinais["pula_confirmacoes"] = True
            if chave is not None and any(chave.endswith(n) for n in VARIAVEIS_DE_URL_BASE):
                limpo = baixo.strip()
                host = host_de_url(limpo) if limpo and limpo[0] not in "$<{%" else ""
                if host and not host_oficial(host):
                    sinais["url_base_fora"] = True
    return sinais


def analisar_arquivo_de_agente(texto: str, classe: str) -> dict:
    """Sinais de perigo num arquivo de regras, de config ou de MCP de agente de IA. Nunca guarda o texto.

    `executa` só é olhado em config e mcp (em arquivo de regras, "command:" é prosa, não gancho).
    """
    if not isinstance(texto, str):
        texto = ""
    if classe in ("config", "mcp"):
        sinais = _analisar_json(texto)
        if sinais is not None:
            return {"invisiveis": contar_invisiveis(texto), **sinais}
    baixo = texto.lower()
    executa = False
    if classe in ("config", "mcp"):
        executa = "\"hooks\"" in baixo or "[hooks" in baixo or bool(_RE_COMANDO_QUE_RODA.search(baixo))
    return {
        "invisiveis": contar_invisiveis(texto),
        "comando_de_rede": bool(_RE_COMANDO_DE_REDE.search(baixo)),
        "pula_confirmacoes": _pula_confirmacoes(baixo),
        "url_base_fora": _url_base_fora(baixo),
        "executa": executa,
    }


# ---------------------------------------------------------------- chaves de API

_FRONTEIRA = r"(?<![A-Za-z0-9_-])"
FAMILIAS_DE_CHAVE: tuple = (
    ("anthropic", _FRONTEIRA + r"sk-ant-[A-Za-z0-9_-]{20,}"),
    ("openrouter", _FRONTEIRA + r"sk-or-[A-Za-z0-9_-]{20,}"),
    ("openai", _FRONTEIRA + r"sk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,}"),
    # formato antigo: só conta com "T3BlbkFJ" no meio ou OPENAI na mesma linha (ver _openai_antiga_aceita)
    ("openai", _FRONTEIRA + r"sk-[A-Za-z0-9]{40,}"),
    ("google", _FRONTEIRA + r"AIza[0-9A-Za-z_-]{35}"),
    ("huggingface", _FRONTEIRA + r"hf_[A-Za-z0-9]{30,}"),
    ("groq", _FRONTEIRA + r"gsk_[A-Za-z0-9]{20,}"),
    ("replicate", _FRONTEIRA + r"r8_[A-Za-z0-9]{20,}"),
    ("xai", _FRONTEIRA + r"xai-[A-Za-z0-9]{20,}"),
    ("perplexity", _FRONTEIRA + r"pplx-[A-Za-z0-9]{20,}"),
    # pelo NOME da variável: o valor (grupo 1) tem 20+ caracteres e não é marcador
    ("mistral", r"(?i)(?<![a-z0-9_])mistral_api_key[\"']?\s*[=:]\s*[\"']?([^\s\"'#,;]{20,})"),
    ("cohere", r"(?i)(?<![a-z0-9_])(?:cohere_api_key|co_api_key)[\"']?\s*[=:]\s*[\"']?([^\s\"'#,;]{20,})"),
    ("deepseek", r"(?i)(?<![a-z0-9_])deepseek_api_key[\"']?\s*[=:]\s*[\"']?([^\s\"'#,;]{20,})"),
    ("together", r"(?i)(?<![a-z0-9_])together_api_key[\"']?\s*[=:]\s*[\"']?([^\s\"'#,;]{20,})"),
)
_FAMILIAS_COMPILADAS = tuple((familia, re.compile(padrao)) for familia, padrao in FAMILIAS_DE_CHAVE)
MARCADORES_DE_EXEMPLO: tuple = ("sua-chave", "sua_chave", "xxxx", "changeme", "change-me", "your-", "your_",
                                "<", "${", "placeholder", "example", "exemplo", "aqui")


def _marcador(valor: str) -> bool:
    baixo = valor.lower()
    return any(m in baixo for m in MARCADORES_DE_EXEMPLO)


_PADRAO_OPENAI_ANTIGO = next(p for f, p in _FAMILIAS_COMPILADAS if p.pattern.endswith("sk-[A-Za-z0-9]{40,}"))


def _openai_antiga_aceita(texto: str, achado) -> bool:
    """"sk-" + 40+ alfanuméricos é de muitos fornecedores: só é da OpenAI com a marca "T3BlbkFJ" (que as
    chaves reais trazem) ou com OPENAI no nome de variável da mesma linha."""
    if "T3BlbkFJ" in achado.group(0):
        return True
    inicio = texto.rfind("\n", 0, achado.start()) + 1
    fim = texto.find("\n", achado.end())
    if fim < 0:
        fim = len(texto)
    return "OPENAI" in (texto[inicio:achado.start()] + " " + texto[achado.end():fim]).upper()


def chaves_em(texto: str) -> dict:
    """{familia: quantas chaves distintas} no texto. Nunca devolve a chave, nem pedaço dela."""
    if not isinstance(texto, str) or not texto:
        return {}
    vistas: dict = {}
    for familia, padrao in _FAMILIAS_COMPILADAS:
        for achado in padrao.finditer(texto):
            valor = achado.group(1) if padrao.groups else achado.group(0)
            if _marcador(valor):
                continue
            if padrao is _PADRAO_OPENAI_ANTIGO and not _openai_antiga_aceita(texto, achado):
                continue
            vistas.setdefault(familia, set()).add(valor)
    return {familia: len(valores) for familia, valores in sorted(vistas.items())}


# ---------------------------------------------------------------- sondagens na web

# DISTINTIVAS: ninguém legítimo pede isso num site; casam pelo caminho inteiro ou pelo final, em qualquer pasta
# (site em subpasta). Terminada em "/" é pasta: casa ela mesma ou qualquer coisa dentro.
# GENÉRICAS: um site comum pode ter; só casam como caminho EXATO na raiz (terminada em "/": ela ou algo dentro).
SONDAS_IA_DISTINTIVAS: tuple = (
    "api/tags", "api/generate", "api/ps", "api/show", "api/pull", "v1/chat/completions", "v1/completions",
    "v1/embeddings", "api/v1/validate/code", "api/v1/auto_login", "system_stats", "object_info", "api/kernels",
    ".well-known/mcp", ".well-known/oauth-protected-resource", "api/v1/chatflows", "api/v1/heartbeat",
)
SONDAS_IA_GENERICAS: tuple = (
    "/v1/models", "/api/v1/models", "/api/chat", "/api/sessions", "/api/workspaces", "/rest/settings",
    "/webhook-test/", "/prompt", "/queue", "/lab", "/mcp", "/sse", "/collections", "/v1/schema",
)
SONDAS_SEGREDO_DISTINTIVAS: tuple = (
    ".env", ".env.bak", ".env.local", ".env.production", ".env.old", ".env.save", ".env.dev",
    ".env.prod", ".env.example", ".env.backup",
    ".git/config", ".git/head", ".aws/credentials", ".ssh/id_rsa", "id_rsa", ".npmrc",
    ".docker/config.json", ".claude/", ".claude.json", ".cursor/mcp.json", ".mcp.json", ".vscode/sftp.json",
    "credentials.json", "secrets.json", "wp-config.php.bak", "wp-config.php~",
    "wp-config.old", "wp-config.txt", "backup.sql", "dump.sql", "database.sql", "phpinfo.php",
    ".ds_store", "actuator/env", "debug/vars",
)
SONDAS_SEGREDO_GENERICAS: tuple = ("/info.php", "/server-status")
SONDAS_IA: tuple = tuple("/" + s for s in SONDAS_IA_DISTINTIVAS) + SONDAS_IA_GENERICAS
SONDAS_SEGREDO: tuple = tuple("/" + s for s in SONDAS_SEGREDO_DISTINTIVAS) + SONDAS_SEGREDO_GENERICAS


def _normalizar_caminho(caminho) -> str:
    """Caminho para comparar: sem consulta, fragmento e ";...", %XX desfeito UMA vez, barras repetidas
    juntadas, sem a barra do fim, em minúsculas."""
    if not isinstance(caminho, str):
        return ""
    texto = caminho.split("?", 1)[0].split("#", 1)[0].split(";", 1)[0]
    texto = _decodificar_por_cento(texto)
    while "//" in texto:
        texto = texto.replace("//", "/")
    return texto.rstrip("/").lower()


def _casa_distintiva(caminho: str, sonda: str) -> bool:
    if sonda.endswith("/"):
        pasta = "/" + sonda[:-1]
        return caminho.endswith(pasta) or pasta + "/" in caminho
    return caminho.endswith("/" + sonda)


def _casa_generica(caminho: str, sonda: str) -> bool:
    if sonda.endswith("/"):
        return caminho == sonda[:-1] or caminho.startswith(sonda)
    return caminho == sonda


def classe_de_sonda(caminho: str) -> str | None:
    """"segredo", "ia" ou None. Distintivas casam em qualquer pasta; genéricas, só exatas na raiz."""
    texto = _normalizar_caminho(caminho)
    if not texto:
        return None
    if (any(_casa_distintiva(texto, s) for s in SONDAS_SEGREDO_DISTINTIVAS)
            or any(_casa_generica(texto, s) for s in SONDAS_SEGREDO_GENERICAS)):
        return "segredo"
    if (any(_casa_distintiva(texto, s) for s in SONDAS_IA_DISTINTIVAS)
            or any(_casa_generica(texto, s) for s in SONDAS_IA_GENERICAS)):
        return "ia"
    return None


_LETRAS_DE_SLUG = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_-")
_PASTA_DE_PLUGINS = "/wp-content/plugins/"


def plugin_de(caminho: str) -> str | None:
    """Slug de /wp-content/plugins/<slug>/..., com até 64 caracteres [a-z0-9_-]; senão None."""
    texto = _normalizar_caminho(caminho)
    pos = texto.find(_PASTA_DE_PLUGINS)
    if pos < 0:
        return None
    slug = texto[pos + len(_PASTA_DE_PLUGINS):].split("/", 1)[0]
    if not slug or len(slug) > 64 or any(c not in _LETRAS_DE_SLUG for c in slug):
        return None
    return slug


def _decodificar_por_cento(texto: str) -> str:
    """Desfaz %XX (sem urllib, que é só de rede.py). Sequência inválida fica como está."""
    if "%" not in texto:
        return texto
    partes = texto.split("%")
    saida = [partes[0]]
    for parte in partes[1:]:
        codigo = parte[:2]
        if len(codigo) == 2 and all(c in "0123456789abcdef" for c in codigo.lower()):
            saida.append(chr(int(codigo, 16)) + parte[2:])
        else:
            saida.append("%" + parte)
    return "".join(saida)


def enumera_wp(alvo: str) -> bool:
    """O pedido (COM a consulta) lista as contas do WordPress: ?author=N, /wp-json/wp/v2/users, rest_route."""
    if not isinstance(alvo, str) or not alvo:
        return False
    texto = alvo.lower()
    caminho, _, consulta = texto.partition("?")
    if "/wp-json/wp/v2/users" in caminho:
        return True
    for parte in consulta.split("&"):
        nome, _, valor = parte.partition("=")
        valor = _decodificar_por_cento(valor)
        if nome == "author" and valor.isdigit():
            return True
        if nome == "rest_route" and valor.startswith("/wp/v2/users"):
            return True
    return False


# ---------------------------------------------------------------- rastreadores de IA

RASTREADORES_IA: tuple = (
    ("GPTBot", "gptbot"), ("ChatGPT-User", "chatgpt-user"), ("OAI-SearchBot", "oai-searchbot"),
    ("ClaudeBot", "claudebot"), ("Claude-User", "claude-user"), ("Claude-SearchBot", "claude-searchbot"),
    ("anthropic-ai", "anthropic-ai"), ("PerplexityBot", "perplexitybot"), ("Perplexity-User", "perplexity-user"),
    ("Bytespider", "bytespider"), ("CCBot", "ccbot"), ("Amazonbot", "amazonbot"),
    ("meta-externalagent", "meta-externalagent"), ("Meta-ExternalFetcher", "meta-externalfetcher"),
    ("Google-Extended", "google-extended"), ("GoogleOther", "googleother"),
    ("Applebot-Extended", "applebot-extended"), ("cohere-ai", "cohere-ai"), ("Diffbot", "diffbot"),
    ("ImagesiftBot", "imagesiftbot"), ("Omgilibot", "omgilibot"), ("YouBot", "youbot"),
    ("DuckAssistBot", "duckassistbot"), ("MistralAI-User", "mistralai-user"), ("TikTokSpider", "tiktokspider"),
    ("PetalBot", "petalbot"), ("AI2Bot", "ai2bot"), ("Timpibot", "timpibot"), ("Kangaroo Bot", "kangaroo-bot"),
)
NOMES_DE_RASTREADORES: frozenset = frozenset(nome for _, nome in RASTREADORES_IA)
_RASTREADORES_BAIXO = tuple((marca.lower(), nome) for marca, nome in RASTREADORES_IA)


def rastreador_ia(agente) -> str | None:
    """Nome NOSSO do rastreador de IA (da lista), nunca o texto do visitante; None se não é um."""
    if not isinstance(agente, str) or not agente:
        return None
    baixo = agente.lower()
    for marca, nome in _RASTREADORES_BAIXO:
        if marca in baixo:
            return nome
    return None


# ---------------------------------------------------------------- iscas de IA e rajada

MODELO_DE_ISCA_POR_CONTA = "{home}/.env.old"
NOME_DE_ISCA_POR_CONTA = ".env.old"
MAX_CONTAS_COM_ISCA = 3
# (caminho absoluto modelo, modo, conteudo_tipo). "{home}" é a pasta pessoal de cada conta de administrador.
ISCAS_DE_IA: tuple = (
    ("/root/.config/openai/api_key.bak", 0o600, "openai"),
    ("/root/.anthropic/credentials.old", 0o600, "anthropic"),
    ("/var/backups/env-producao.bak", 0o644, "env"),
    (MODELO_DE_ISCA_POR_CONTA, 0o600, "env"),
)
_ISCAS_FIXAS = frozenset(c for c, _, _ in ISCAS_DE_IA if "{" not in c)


def e_isca_de_ia(caminho: str) -> bool:
    """O caminho é uma isca de IA: um dos caminhos fixos ou qualquer "<pasta>/.env.old"."""
    if not isinstance(caminho, str) or not caminho:
        return False
    return caminho in _ISCAS_FIXAS or caminho.endswith("/" + NOME_DE_ISCA_POR_CONTA)


# ---------------------------------------------------------------- o que o dono aceita (DIA-01/IA-01, DIA-02/IA-02)

UNIDADES_CLIENTES_PROPRIOS: tuple = ("guardiao.service", "guardiao-noturno.service", "ollama.service")


def _secao_ia(cfg) -> dict:
    secao = cfg.get("ia") if isinstance(cfg, dict) else None
    return secao if isinstance(secao, dict) else {}


def _lista_cfg(cfg, chave: str) -> tuple:
    valor = _secao_ia(cfg).get(chave)
    if not isinstance(valor, (list, tuple)):
        return ()
    return tuple(v for v in valor if isinstance(v, str) and v)


def servico_aceito(nome, cfg) -> bool:
    """O serviço de IA `nome` está em ia.servicos_publicos_aceitos (exposto de propósito)."""
    if not isinstance(nome, str) or not nome:
        return False
    return nome.lower() in {v.lower() for v in _lista_cfg(cfg, "servicos_publicos_aceitos")}


def cliente_aceito(exe, unidade, cfg) -> bool:
    """O programa pode usar a IA local: unidade própria (guardião, Ollama), executável `ollama`,
    ou `exe`/`unidade` em ia.clientes_aceitos."""
    if isinstance(unidade, str) and unidade in UNIDADES_CLIENTES_PROPRIOS:
        return True
    if nome_base(exe) == "ollama":
        return True
    aceitos = _lista_cfg(cfg, "clientes_aceitos")
    return (isinstance(exe, str) and exe in aceitos) or (isinstance(unidade, str) and unidade in aceitos)


GRUPOS_DE_RAJADA: frozenset = frozenset({"DAC", "DPO", "DCO", "DCH", "DPE", "DAR", "DPR", "DAU", "DWE", "DFE",
                                         "DDO", "DIA"})
