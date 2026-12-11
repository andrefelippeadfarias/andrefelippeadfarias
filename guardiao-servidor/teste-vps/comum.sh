#!/usr/bin/env bash
# Funções comuns dos scripts de teste do Guardião num VPS.
# Não rode este arquivo sozinho: os outros scripts da pasta o carregam com "source".
#
# Regras que valem para todos os scripts desta pasta:
#   - só leem o servidor, a não ser onde o roteiro (docs/teste-vps.md) diz o contrário;
#   - gravam tudo em /root/guardiao-teste (ou na pasta da variável GUARDIAO_TESTE);
#   - nunca leem /etc/guardiao/segredos nem mostram valor de variável de ambiente de outro programa.

set -u
umask 077
export LC_ALL=C.UTF-8 LANG=C.UTF-8
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

TESTE_VPS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACOTE="$(dirname "$TESTE_VPS")"
GT="${GUARDIAO_TESTE:-/root/guardiao-teste}"
SAIDAS="$GT/saidas"
DESTINO="$SAIDAS"
LIMITE="${LIMITE:-60}"
# O comando do Guardião. A variável GT_GUARDIAO só existe para testar estes scripts fora de um servidor.
GUARDIAO_CMD="${GT_GUARDIAO:-guardiao}"

agora() { date '+%Y-%m-%d %H:%M:%S %z'; }
tem() { command -v "$1" >/dev/null 2>&1; }
titulo() { printf '\n== %s ==\n' "$1"; }
aviso() { printf 'AVISO: %s\n' "$1" >&2; }

exigir_root() {
    if [ "$(id -u)" -ne 0 ]; then
        echo "ERRO: rode como root: sudo bash $0" >&2
        exit 2
    fi
}

# preparar SUBPASTA: cria $SAIDAS/SUBPASTA (só o root lê) e passa a gravar nela.
preparar() {
    if ! mkdir -p "$SAIDAS/$1"; then
        echo "ERRO: não consegui criar $SAIDAS/$1" >&2
        exit 2
    fi
    chmod 700 "$GT" "$SAIDAS" "$SAIDAS/$1"
    DESTINO="$SAIDAS/$1"
}

# fim_do_registro ID "descrição" CÓDIGO ARQUIVO: a linha da tela do registrar e do registrar_sh.
# Código 124 quer dizer que o comando passou do limite de tempo ($LIMITE segundos).
fim_do_registro() {
    if [ "$3" -eq 124 ]; then
        printf '# passou do limite de %s s\n' "$LIMITE" >> "$4"
        printf '[%s] %s -> código 124 (passou do limite de %s s)\n' "$1" "$2" "$LIMITE"
    else
        printf '[%s] %s -> código %s\n' "$1" "$2" "$3"
    fi
}

# registrar ID "descrição" comando [argumentos...]
# Roda o comando com limite de tempo ($LIMITE segundos, padrão 60), sem entrada, e grava
# saída e erro em $DESTINO/ID.txt, com hora e código. Na tela sai uma linha só.
# Para outro limite numa chamada: LIMITE=900 registrar ...
registrar() {
    local id="$1" descricao="$2"
    shift 2
    local arquivo="$DESTINO/$id.txt" codigo
    printf '# [%s] %s\n# comando: %s\n# início: %s\n' "$id" "$descricao" "$*" "$(agora)" > "$arquivo"
    if ! tem "$1"; then
        printf '# ausente: o comando %s não existe neste servidor\n# código: 127\n' "$1" >> "$arquivo"
        printf '[%s] %s -> ausente (%s não existe)\n' "$id" "$descricao" "$1"
        return 127
    fi
    timeout -k 5 "$LIMITE" "$@" >> "$arquivo" 2>&1 < /dev/null
    codigo=$?
    printf '# código: %s\n# fim: %s\n' "$codigo" "$(agora)" >> "$arquivo"
    fim_do_registro "$id" "$descricao" "$codigo" "$arquivo"
    return "$codigo"
}

# registrar_sh ID "descrição" 'linha de shell'
# Igual ao registrar, para quando é preciso pipe ou mais de um comando.
registrar_sh() {
    local id="$1" descricao="$2" linha="$3"
    local arquivo="$DESTINO/$id.txt" codigo
    printf '# [%s] %s\n# comando: %s\n# início: %s\n' "$id" "$descricao" "$linha" "$(agora)" > "$arquivo"
    timeout -k 5 "$LIMITE" bash -c "$linha" >> "$arquivo" 2>&1 < /dev/null
    codigo=$?
    printf '# código: %s\n# fim: %s\n' "$codigo" "$(agora)" >> "$arquivo"
    fim_do_registro "$id" "$descricao" "$codigo" "$arquivo"
    return "$codigo"
}

# modo_do_guardiao: imprime o modo que o Guardião diz estar (observar, proteger, contencao, parado)
# ou nada, se o comando não existir ou falhar.
modo_do_guardiao() {
    tem "$GUARDIAO_CMD" || return 0
    timeout -k 5 60 "$GUARDIAO_CMD" status 2>/dev/null < /dev/null | sed -n 's/^Modo: //p' | head -n 1
}

# foto_firewall PREFIXO: grava o firewall inteiro, sem contadores, em
# PREFIXO-nft.txt, PREFIXO-iptables.txt, PREFIXO-ip6tables.txt e PREFIXO-ufw.txt. Só lê.
foto_firewall() {
    local p="$1" ferramenta
    if tem nft; then
        timeout -k 5 60 nft -s list ruleset > "$p-nft.txt" 2>&1
    else
        echo "nft ausente" > "$p-nft.txt"
    fi
    for ferramenta in iptables ip6tables; do
        if tem "$ferramenta-save"; then
            timeout -k 5 60 "$ferramenta-save" 2>&1 | grep -v '^#' | sed -E 's/\[[0-9]+:[0-9]+\]//' > "$p-$ferramenta.txt"
        else
            echo "$ferramenta-save ausente" > "$p-$ferramenta.txt"
        fi
    done
    if tem ufw; then
        timeout -k 5 60 ufw status verbose > "$p-ufw.txt" 2>&1
    else
        echo "ufw ausente" > "$p-ufw.txt"
    fi
}

# sem_tabela_guardiao ENTRADA SAIDA: copia a listagem do nftables sem o bloco "table inet guardiao".
sem_tabela_guardiao() {
    /usr/bin/python3 -I - "$1" "$2" <<'PY'
import sys

entrada, saida = sys.argv[1:3]
fora, dentro = [], False
for linha in open(entrada, encoding="utf-8", errors="replace"):
    if not dentro and linha.startswith("table inet guardiao {"):
        dentro = True
        continue
    if dentro:
        if linha.startswith("}"):
            dentro = False
        continue
    fora.append(linha)
with open(saida, "w", encoding="utf-8") as arquivo:
    arquivo.write("".join(fora))
PY
}

# copiar_mascarado ORIGEM DESTINO: copia um arquivo de texto trocando por *** a senha de
# qualquer endereço no formato protocolo://usuario:senha@servidor.
copiar_mascarado() {
    /usr/bin/python3 -I - "$1" "$2" <<'PY'
import re
import sys

origem, destino = sys.argv[1:3]
texto = open(origem, encoding="utf-8", errors="replace").read()
texto = re.sub(r'(://[^/\s:@"]+):[^@\s"/]+@', r"\1:***@", texto)
with open(destino, "w", encoding="utf-8") as arquivo:
    arquivo.write(texto)
PY
}

# listar_conteineres: lista os contêineres que citam ou publicam o Ollama (CITA:) e os que podem alcançar o servidor (PODE:).
# Só nomes, nunca valores de variável.
listar_conteineres() {
    /usr/bin/python3 -I - <<'PY'
import json, subprocess, sys
def rodar(*argv, limite=60):
    return subprocess.run(list(argv), capture_output=True, text=True, timeout=limite).stdout
try:
    ids = rodar("docker", "ps", "-q", limite=20).split()
except Exception as erro:
    print("docker indisponível:", type(erro).__name__)
    sys.exit(0)
if not ids:
    print("nenhum contêiner rodando")
    sys.exit(0)
try:
    dados = json.loads(rodar("docker", "inspect", *ids) or "[]")
except Exception as erro:
    print("docker inspect falhou:", type(erro).__name__)
    sys.exit(0)
for c in dados:
    nome = (c.get("Name") or "").lstrip("/")
    cfg = c.get("Config") or {}
    host = c.get("HostConfig") or {}
    cita, pode = [], []
    for item in cfg.get("Env") or []:
        chave, _, valor = str(item).partition("=")
        if "ollama" in str(item).lower() or "11434" in valor:
            cita.append("variável " + chave)
    for parte in list(cfg.get("Cmd") or []) + list(cfg.get("Entrypoint") or []):
        if "ollama" in str(parte).lower() or "11434" in str(parte):
            cita.append("comando de entrada")
            break
    if "ollama" in str(cfg.get("Image") or "").lower():
        cita.append("imagem")
    portas = (host.get("PortBindings") or {})
    for destinos in portas.values():
        for destino in destinos or []:
            if str((destino or {}).get("HostPort") or "") == "11434":
                cita.append("publica a porta 11434")
    for extra in host.get("ExtraHosts") or []:
        if "host-gateway" in str(extra) or "host.docker.internal" in str(extra):
            pode.append("host-gateway")
    if host.get("NetworkMode") == "host":
        pode.append("rede do servidor")
    if cita:
        print("CITA: " + nome + " (" + ", ".join(sorted(set(cita))) + ")")
    if pode:
        print("PODE: " + nome + " (" + ", ".join(sorted(set(pode))) + ")")
print("fim da lista de contêineres")
PY
}

# porta_do_ollama ARQUIVO: a porta de ollama.url no config do Guardião (11434 se não der para ler).
porta_do_ollama() {
    local p
    p="$(/usr/bin/python3 -I -c '
import json, sys, urllib.parse
try:
    url = json.load(open(sys.argv[1], encoding="utf-8")).get("ollama", {}).get("url", "")
    p = urllib.parse.urlsplit(url).port or 11434
except Exception:
    p = 11434
print(p)
' "$1" 2>/dev/null)"
    echo "${p:-11434}"
}

# escuta_ollama PORTA: imprime "CLASSIFICAÇÃO|LISTA" de quem escuta em TCP na PORTA, pelo ss.
# CLASSIFICAÇÃO: "só local" (só 127.0.0.0/8 ou ::1), "rede interna" (algum endereço privado,
# nenhum público), "aberto" (0.0.0.0, ::, * ou endereço público) ou "nenhuma" (ninguém escuta).
escuta_ollama() {
    if ! tem ss; then
        echo "nenhuma|"
        return 0
    fi
    ss -H -tln 2>/dev/null | /usr/bin/python3 -I -c '
import ipaddress, sys
porta = sys.argv[1]
enderecos = []
for linha in sys.stdin:
    colunas = linha.split()
    if len(colunas) < 4:
        continue
    endereco, _, p = colunas[3].rpartition(":")
    if p == porta and endereco not in enderecos:
        enderecos.append(endereco)
classes = set()
for e in enderecos:
    h = e.strip("[]").split("%")[0]
    if h in ("*", "0.0.0.0", "::", ""):
        classes.add("aberto")
        continue
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        classes.add("aberto")
        continue
    if ip.is_loopback:
        classes.add("local")
    elif ip.is_private or ip.is_link_local:
        classes.add("interna")
    else:
        classes.add("aberto")
if not enderecos:
    classe = "nenhuma"
elif "aberto" in classes:
    classe = "aberto"
elif "interna" in classes:
    classe = "rede interna"
else:
    classe = "só local"
print(classe + "|" + ", ".join(e + ":" + porta for e in enderecos))
' "$1"
}
