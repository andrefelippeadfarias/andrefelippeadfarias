"""Listas fixas e funções puras sobre inteligência artificial no servidor (versão 1.2).

Nada aqui lê o sistema: coletores, detectores e checklist passam o texto e recebem a resposta.
Toda comparação é sem diferenciar maiúsculas. Nenhuma expressão regular tem quantificador aninhado,
então o tempo cresce em linha com a entrada (testado com 8192 caracteres).

"Palavra da linha de comando" é um pedaço separado por espaço, barra, sinal de igual ou dois pontos.
O valor de uma chave de API nunca sai daqui: `chaves_em` só conta.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- utilidades

_SEPARADORES_DE_PALAVRA = str.maketrans({"/": " ", "=": " ", ":": " ", "\t": " ", "\n": " ", "\r": " "})
_ASPAS = "\"'`()$;&"
_INTERPRETADORES = frozenset({"node", "nodejs", "bun", "deno", "npx", "bunx", "pnpx", "python", "python2",
                              "python3", "pypy", "pypy3", "ruby", "perl", "sh", "bash", "uv", "uvx", "pipx"})
_EXTENSOES = (".py", ".sh", ".pl", ".rb", ".js", ".mjs", ".cjs", ".exe", ".bin")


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


def _script(exe, cmdline):
    """(nome base do script sem extensão, pacote do node_modules ou None) depois de um interpretador; ou None."""
    argv = _argv(cmdline)
    if not argv:
        return None
    inicio = 0
    if nome_base(exe) not in _INTERPRETADORES and not _python(nome_base(exe)):
        if nome_base(argv[0]) not in _INTERPRETADORES and not _python(nome_base(argv[0])):
            return None
    i = inicio + 1
    while i < len(argv):
        pedaco = argv[i]
        if pedaco == "-m" and i + 1 < len(argv):
            return argv[i + 1].split(".")[0], None
        if pedaco in ("run", "exec", "x", "tool") and i == 1:
            i += 1
            continue
        if pedaco.startswith("-") or not pedaco:
            i += 1
            continue
        return _sem_extensao(nome_base(pedaco)), _pacote(pedaco)
    return None


def _pacote(caminho: str):
    """Nome do pacote dentro de node_modules (com escopo @x/y), ou o próprio texto se ele é um nome de pacote."""
    if "node_modules/" in caminho:
        resto = caminho.rsplit("node_modules/", 1)[1].split("/")
        if resto and resto[0].startswith("@") and len(resto) > 1:
            return resto[0] + "/" + resto[1]
        return resto[0] if resto else None
    if caminho.startswith("@") and caminho.count("/") == 1:
        return caminho.split("@latest")[0]
    return None


def _nomes_candidatos(exe, cmdline) -> list:
    """Nomes base que identificam o programa: do executável, do argv[0] e do script depois do interpretador."""
    nomes = []
    for nome in (nome_base(exe), nome_base(_argv(cmdline)[0]) if _argv(cmdline) else ""):
        if nome and nome not in nomes:
            nomes.append(nome)
            semext = _sem_extensao(nome)
            if semext not in nomes:
                nomes.append(semext)
    script = _script(exe, cmdline)
    if script:
        for nome in script:
            if nome and nome not in nomes:
                nomes.append(nome)
    return nomes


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


def _servico_que_casa(candidatos) -> str | None:
    for servico in SERVICOS:
        for marca in servico["marcas"]:
            for palavra in candidatos:
                if _casa_marca(palavra, marca):
                    return servico["nome"]
    return None


def servico_de(exe, unidade, cmdline, imagem=None) -> str | None:
    """Nome do serviço de IA dono do processo ou contêiner; None se não casa. Porta sozinha nunca basta.

    Olha, nesta ordem: nome base do executável, a unidade, o nome da imagem do contêiner e cada
    palavra da linha de comando.
    """
    exe_base = nome_base(exe)
    if exe_base:
        achado = _servico_que_casa((exe_base,))
        if achado:
            return achado
    if isinstance(unidade, str) and unidade:
        base = unidade.lower()
        for sufixo in (".service", ".scope", ".socket"):
            if base.endswith(sufixo):
                base = base[: -len(sufixo)]
        achado = _servico_que_casa((base,))
        if achado:
            return achado
    if isinstance(imagem, str) and imagem:
        achado = _servico_que_casa(palavras(imagem))
        if achado:
            return achado
    return _servico_que_casa(palavras(cmdline))


# ---------------------------------------------------------------- agentes de linha de comando

AGENTES_CLI: tuple = (
    {"nome": "claude", "marcas": ("claude",), "pacotes": ("@anthropic-ai/claude-code",)},
    {"nome": "gemini", "marcas": ("gemini",), "pacotes": ("@google/gemini-cli",)},
    {"nome": "codex", "marcas": ("codex",), "pacotes": ("@openai/codex",)},
    {"nome": "amazon_q", "marcas": ("q", "qchat"), "pacotes": ()},
    {"nome": "cursor_agent", "marcas": ("cursor-agent",), "pacotes": ()},
    {"nome": "aider", "marcas": ("aider",), "pacotes": ()},
    {"nome": "goose", "marcas": ("goose",), "pacotes": ()},
    {"nome": "opencode", "marcas": ("opencode",), "pacotes": ("opencode-ai",)},
    {"nome": "copilot", "marcas": ("copilot",), "pacotes": ("@github/copilot",)},
    {"nome": "amp", "marcas": ("amp",), "pacotes": ("@sourcegraph/amp",)},
    {"nome": "crush", "marcas": ("crush",), "pacotes": ("@charmland/crush",)},
    {"nome": "qwen", "marcas": ("qwen",), "pacotes": ("@qwen-code/qwen-code",)},
    {"nome": "cline", "marcas": ("cline",), "pacotes": ("cline",)},
)

NOMES_DE_AGENTES: frozenset = frozenset(a["nome"] for a in AGENTES_CLI)

# Cada opção é um nome fixo nosso. "a=b" também casa escrito em dois pedaços: "a b".
OPCOES_SEM_CONFIRMACAO: tuple = (
    "--dangerously-skip-permissions",
    "--yolo",
    "--trust-all-tools",
    "--dangerously-bypass-approvals-and-sandbox",
    "--full-auto",
    "--allow-all-tools",
    "--approval-mode=yolo",
    "--no-confirm",
    "--auto-approve",
)


def _opcoes_perigosas(cmdline) -> tuple:
    argv = _argv(cmdline)
    achadas = []
    for opcao in OPCOES_SEM_CONFIRMACAO:
        chave, _, valor = opcao.partition("=")
        for i, pedaco in enumerate(argv):
            if pedaco == opcao:
                achadas.append(opcao)
                break
            if valor:
                if pedaco == chave and i + 1 < len(argv) and argv[i + 1] == valor:
                    achadas.append(opcao)
                    break
            elif pedaco.startswith(opcao + "=") and pedaco[len(opcao) + 1:] not in ("false", "0", "no"):
                achadas.append(opcao)
                break
    return tuple(achadas)


def agente_cli(exe, cmdline) -> tuple | None:
    """(nome do agente, opções sem confirmação presentes, na ordem de OPCOES_SEM_CONFIRMACAO) ou None.

    Casa pelo nome base do executável, do argv[0] ou do primeiro script depois de um interpretador
    (node, python, bun, deno, npx), inclusive pelo pacote em node_modules
    ("node /usr/lib/node_modules/@anthropic-ai/claude-code/cli.js" é o claude).
    """
    nomes = _nomes_candidatos(exe, cmdline)
    script = _script(exe, cmdline)
    pacote = script[1] if script else None
    for agente in AGENTES_CLI:
        if any(n in agente["marcas"] for n in nomes) or (pacote and pacote in agente["pacotes"]):
            return agente["nome"], _opcoes_perigosas(cmdline)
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


def ferramenta(exe, cmdline) -> tuple | None:
    """(nome, classe) quando o executável, o argv[0] ou o script depois do interpretador é uma ferramenta."""
    for nome in _nomes_candidatos(exe, cmdline):
        achado = _ferramenta_de_nome(nome)
        if achado:
            return achado, FERRAMENTAS[achado]
    return None


# ---------------------------------------------------------------- baixa e executa

_SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "ash", "busybox", "fish"})
_EXECUTORES_DE_PIPE = _SHELLS | frozenset({"python", "python2", "python3", "perl", "ruby", "node", "php"})
_PREFIXOS_DE_COMANDO = frozenset({"sudo", "env", "exec", "nohup", "command", "doas", "time", "nice"})
_BAIXADORES = {"curl": "curl_para_shell", "wget": "wget_para_shell"}


def _primeiro_comando(trecho: str) -> str:
    """Nome base do comando que começa o trecho, pulando sudo/env e as opções deles."""
    for pedaco in trecho.split():
        pedaco = pedaco.strip(_ASPAS + "{}")
        if not pedaco or pedaco.startswith("-") or "=" in pedaco:
            continue
        base = nome_base(pedaco)
        if base in _PREFIXOS_DE_COMANDO:
            continue
        return base
    return ""


def _palavras_do_trecho(trecho: str) -> set:
    return {nome_base(p.strip(_ASPAS + "{}")) for p in trecho.split()}


def baixa_e_executa(cmdline) -> str | None:
    """Nome do padrão de "baixar e rodar" na linha de comando, ou None.

    Padrões: curl_para_shell, wget_para_shell, shell_com_download, base64_para_shell,
    python_baixa_e_executa, powershell_iex. Baixar para arquivo ou mandar para jq não conta.
    """
    if not isinstance(cmdline, str) or not cmdline:
        return None
    texto = cmdline.lower()
    for baixador in _BAIXADORES:
        for abre in ("$(", "`", "<("):
            if abre + baixador in texto or abre + " " + baixador in texto:
                if _palavras_do_trecho(texto) & _SHELLS or abre == "<(":
                    return "shell_com_download"
    trechos = texto.replace("||", " ; ").split("|")
    for i in range(len(trechos) - 1):
        destino = _primeiro_comando(trechos[i + 1])
        if destino not in _EXECUTORES_DE_PIPE:
            continue
        origem = _palavras_do_trecho(trechos[i])
        for baixador, padrao in _BAIXADORES.items():
            if baixador in origem:
                return padrao
        if "base64" in origem and ("-d" in trechos[i].split() or "--decode" in trechos[i] or "-di" in trechos[i]):
            return "base64_para_shell"
    if " -c" in texto and ("urllib" in texto or "requests" in texto or "http.client" in texto):
        if any(_python(p) for p in _palavras_do_trecho(texto)):
            if any(m in texto for m in ("exec(", "eval(", "os.system", "subprocess", "popen")):
                return "python_baixa_e_executa"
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


def _invisivel(codigo: int) -> bool:
    return (0x200B <= codigo <= 0x200F or 0x2060 <= codigo <= 0x2064 or 0x202A <= codigo <= 0x202E
            or 0x2066 <= codigo <= 0x2069 or 0xE0000 <= codigo <= 0xE007F)


def contar_invisiveis(texto: str) -> int:
    """Caracteres de largura zero, de direção e de etiqueta; U+FEFF só conta fora do começo."""
    if not isinstance(texto, str):
        return 0
    total = 0
    for i, c in enumerate(texto):
        codigo = ord(c)
        if _invisivel(codigo) or (codigo == 0xFEFF and i > 0):
            total += 1
    return total


_RE_COMANDO_DE_REDE = re.compile(
    r"(?:^|[^a-z0-9_-])(?:curl|wget)\s+[-\"'$h]"
    r"|(?:^|[^a-z0-9_-])n(?:c|cat)\s+[-0-9]"
    r"|(?:^|[^a-z0-9_-])(?:ba)?sh\s+-c\b"
    r"|powershell|/dev/tcp/|base64\s+(?:-d|--decode)"
)
_RE_AUTO_APROVA = re.compile(r"\"?auto_?approve\"?\s*[:=]\s*true")
_RE_POLITICA_NUNCA = re.compile(r"approval_policy\s*=\s*[\"']never[\"']")
_RE_YOLO = re.compile(r"(?:^|[^a-z0-9])yolo(?:[^a-z0-9]|$)")
_RE_COMANDO_QUE_RODA = re.compile(r"\"?command\"?\s*[:=]")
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


def analisar_arquivo_de_agente(texto: str, classe: str) -> dict:
    """Sinais de perigo num arquivo de regras, de config ou de MCP de agente de IA. Nunca guarda o texto.

    `executa` só é olhado em config e mcp (em arquivo de regras, "command:" é prosa, não gancho).
    """
    if not isinstance(texto, str):
        texto = ""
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
    ("openai", _FRONTEIRA + r"sk-(?:proj|svcacct)-[A-Za-z0-9_-]{20,}"),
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
            vistas.setdefault(familia, set()).add(valor)
    return {familia: len(valores) for familia, valores in sorted(vistas.items())}


# ---------------------------------------------------------------- sondagens na web

SONDAS_IA: tuple = (
    "/api/tags", "/api/generate", "/api/chat", "/api/ps", "/api/show", "/api/pull",
    "/v1/models", "/v1/chat/completions", "/v1/completions", "/v1/embeddings", "/api/v1/models",
    "/api/v1/validate/code", "/api/v1/auto_login", "/rest/settings", "/rest/login", "/webhook-test/",
    "/system_stats", "/prompt", "/queue", "/object_info", "/api/kernels", "/api/sessions", "/lab", "/mcp", "/sse",
    "/.well-known/mcp", "/.well-known/oauth-protected-resource", "/api/v1/chatflows", "/api/workspaces",
    "/collections", "/api/v1/heartbeat", "/v1/schema",
)
SONDAS_SEGREDO: tuple = (
    "/.env", "/.env.bak", "/.env.local", "/.env.production", "/.env.old", "/.env.save", "/.env.dev",
    "/.env.prod", "/.env.example", "/.env.backup",
    "/.git/config", "/.git/head", "/.aws/credentials", "/.ssh/id_rsa", "/id_rsa", "/.npmrc",
    "/.docker/config.json", "/.claude/", "/.claude.json", "/.cursor/mcp.json", "/.mcp.json", "/.vscode/sftp.json",
    "/config.json", "/credentials.json", "/secrets.json", "/wp-config.php.bak", "/wp-config.php~",
    "/wp-config.old", "/wp-config.txt", "/backup.sql", "/dump.sql", "/database.sql", "/phpinfo.php", "/info.php",
    "/.ds_store", "/server-status", "/actuator/env", "/debug/vars",
)


def _so_caminho(caminho) -> str:
    if not isinstance(caminho, str):
        return ""
    return caminho.split("?", 1)[0].split("#", 1)[0].lower()


def _casa_sonda(caminho: str, sonda: str) -> bool:
    if sonda.endswith("/"):
        return sonda in caminho or caminho == sonda[:-1] or caminho.endswith(sonda[:-1])
    return caminho == sonda or caminho.endswith(sonda)


def classe_de_sonda(caminho: str) -> str | None:
    """"segredo", "ia" ou None. Compara sem a consulta, em minúsculas, pelo caminho inteiro ou pelo final."""
    texto = _so_caminho(caminho)
    if not texto:
        return None
    if any(_casa_sonda(texto, s) for s in SONDAS_SEGREDO):
        return "segredo"
    if any(_casa_sonda(texto, s) for s in SONDAS_IA):
        return "ia"
    return None


_LETRAS_DE_SLUG = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_-")
_PASTA_DE_PLUGINS = "/wp-content/plugins/"


def plugin_de(caminho: str) -> str | None:
    """Slug de /wp-content/plugins/<slug>/..., com até 64 caracteres [a-z0-9_-]; senão None."""
    texto = _so_caminho(caminho)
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
