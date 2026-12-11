#!/usr/bin/env bash
# Deixa o Ollama atendendo só dentro do servidor (127.0.0.1), na porta de hoje. Só isso.
# Sem --confirmar só mostra a situação e o que mudaria: não muda nada.
# Com --confirmar MUDA O SERVIDOR: grava /etc/systemd/system/ollama.service.d/zz-guardiao-local.conf
# (só OLLAMA_HOST), recarrega o systemd e REINICIA o Ollama (alguns segundos fora do ar).
# Não toca no firewall nem em contêiner. Não grava o ajuste completo do instalador.
# Com --desfazer --confirmar apaga só esse arquivo e reinicia o Ollama (volta como era).
# Grava em /root/guardiao-teste/saidas/ollama-local-AAAAMMDD-HHMMSS.
# Uso: sudo bash teste-vps/8c-ollama-local.sh [--confirmar] [--desfazer]
source "$(dirname "${BASH_SOURCE[0]}")/comum.sh"

# Se a conexão SSH cair, o script segue até o fim (a saída fica nos arquivos de saidas/).
trap '' HUP

ajuda() {
    sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

confirmar=0
desfazer=0
for opcao in "$@"; do
    case "$opcao" in
        --confirmar) confirmar=1 ;;
        --desfazer) desfazer=1 ;;
        --ajuda|-h) ajuda; exit 0 ;;
        *) ajuda; exit 2 ;;
    esac
done

exigir_root

# Substitutos SÓ PARA TESTE (vazios no servidor):
#   GT_BIN    pasta posta na frente do PATH, com systemctl, ss, journalctl e docker falsos;
#   GT_RAIZ   prefixo de /etc;
#   GT_ESPERA segundos de espera pela escuta depois de reiniciar (padrão 60).
if [ -n "${GT_BIN:-}" ]; then
    PATH="$GT_BIN:$PATH"
fi
R="${GT_RAIZ:-}"
ESPERA="${GT_ESPERA:-60}"
CONFIG="$R/etc/guardiao/config.json"
PASTA_AJUSTE="$R/etc/systemd/system/ollama.service.d"
AJUSTE="$PASTA_AJUSTE/zz-guardiao-local.conf"
COMPLETO="$PASTA_AJUSTE/guardiao.conf"
ESTE="teste-vps/8c-ollama-local.sh"

preparar "ollama-local-$(date +%Y%m%d-%H%M%S)"

# ---------------------------------------------------------------- a) situação (só leitura)
porta="$(porta_do_ollama "$CONFIG")"
echo "$porta" > "$DESTINO/porta.txt"

# conteudo_ajuste: o texto exato do ajuste só local (só o endereço, na porta de hoje).
conteudo_ajuste() {
    echo "# Guardião: o Ollama só atende dentro do próprio servidor (ninguém de fora alcança)."
    echo "# Gravado por teste-vps/8c-ollama-local.sh, com a confirmação do dono."
    echo "# Para desfazer: sudo bash teste-vps/8c-ollama-local.sh --desfazer --confirmar"
    echo "[Service]"
    echo "Environment=\"OLLAMA_HOST=127.0.0.1:$porta\""
}

if tem systemctl && systemctl list-unit-files --no-legend ollama.service 2>/dev/null | grep -q '^ollama\.service'; then
    servico=1
    echo "existe" > "$DESTINO/servico.txt"
else
    servico=0
    echo "não existe" > "$DESTINO/servico.txt"
fi

# ler_escuta ARQUIVO: grava a escuta em ARQUIVO e põe a classificação e a lista em $classe e $lista.
ler_escuta() {
    local linha
    linha="$(escuta_ollama "$porta")"
    echo "$linha" > "$1"
    classe="${linha%%|*}"
    lista="${linha#*|}"
    [ -n "$classe" ] || classe="nenhuma"
}
ler_escuta "$DESTINO/escuta-antes.txt"
classe_antes="$classe"
lista_antes="$lista"

# Ajustes: nomes dos arquivos da pasta e só o valor de OLLAMA_HOST (nenhuma outra variável).
{
    echo "# arquivos em $PASTA_AJUSTE:"
    ls -1A "$PASTA_AJUSTE" 2>/dev/null
    echo "# OLLAMA_HOST em systemctl cat ollama.service:"
    if tem systemctl; then
        timeout -k 5 60 systemctl cat ollama.service 2>/dev/null < /dev/null | awk '
            /^# \// {print; next}
            /^[[:space:]]*[#;]/ {next}
            {
                s = $0
                while (match(s, /OLLAMA_HOST=[^"[:space:]]*/)) {
                    print "  " substr(s, RSTART, RLENGTH)
                    s = substr(s, RSTART + RLENGTH)
                }
            }'
    fi
} > "$DESTINO/ajustes.txt"
ajustes="$(ls -1A "$PASTA_AJUSTE" 2>/dev/null | tr '\n' ' ' | sed 's/ $//')"

listar_conteineres > "$DESTINO/conteineres.txt" 2>&1
n_conteineres="$(grep -c '^CITA: ' "$DESTINO/conteineres.txt")"

# Quem usou: só IP, contagem, data do último pedido e caminho mais pedido (nunca o corpo).
resumo_uso="$( { timeout -k 5 120 journalctl -u ollama.service --since -7d --no-pager -o cat 2>/dev/null < /dev/null \
    | head -n 300000; } | /usr/bin/python3 -I -c '
import collections, ipaddress, json, re, subprocess, sys

padrao = re.compile(r"\[GIN\]\s+(\d{4}/\d{2}/\d{2}) - (\d{2}:\d{2}:\d{2})\s*\|\s*\d+\s*\|[^|]*\|\s*([0-9A-Fa-f.:]+)\s*\|\s*[A-Z]+\s+\"([^\"]*)\"")
uso = {}
for linha in sys.stdin:
    m = padrao.search(linha)
    if not m:
        continue
    data, hora, ip, caminho = m.groups()
    try:
        ip = str(ipaddress.ip_address(ip))
    except ValueError:
        continue
    caminho = caminho.split("?", 1)[0][:80]
    item = uso.setdefault(ip, {"n": 0, "ultimo": "", "caminhos": collections.Counter()})
    item["n"] += 1
    item["ultimo"] = max(item["ultimo"], data + " " + hora)
    item["caminhos"][caminho] += 1

nomes = {}
try:
    ids = subprocess.run(["docker", "ps", "-q"], capture_output=True, text=True, timeout=20).stdout.split()
    if ids:
        saida = subprocess.run(["docker", "inspect", *ids], capture_output=True, text=True, timeout=60).stdout
        for c in json.loads(saida or "[]"):
            nome = (c.get("Name") or "").lstrip("/")
            redes = ((c.get("NetworkSettings") or {}).get("Networks") or {})
            for rede in redes.values():
                endereco = (rede or {}).get("IPAddress")
                if endereco:
                    nomes[endereco] = nome
except Exception:
    pass

contagem = {"servidor": 0, "conteiner": 0, "interna": 0, "fora": 0}
linhas = []
for ip, item in sorted(uso.items(), key=lambda par: -par[1]["n"]):
    endereco = ipaddress.ip_address(ip)
    if endereco.is_loopback:
        origem, tipo = "o próprio servidor", "servidor"
    elif ip in nomes:
        origem, tipo = "contêiner " + nomes[ip], "conteiner"
    elif endereco.is_private or endereco.is_link_local:
        origem, tipo = "rede interna (" + ip + ")", "interna"
    else:
        origem, tipo = "DE FORA DO SERVIDOR (" + ip + ")", "fora"
    contagem[tipo] += 1
    caminho = item["caminhos"].most_common(1)[0][0]
    n, ultimo = item["n"], item["ultimo"]
    linhas.append(f"{origem} | {n} pedido(s) | último em {ultimo} | mais pedido: {caminho}")

with open(sys.argv[1], "w", encoding="utf-8") as arquivo:
    if linhas:
        arquivo.write("origem | pedidos | último pedido | caminho mais pedido\n")
        arquivo.write("\n".join(linhas[:50]) + "\n")
    else:
        arquivo.write("o registro do Ollama não tem pedidos nos últimos 7 dias (ou não guarda esse tipo de linha). "
                      "Isso não prova que ninguém usa o Ollama: confira com o dono.\n")
print("sim" if contagem["servidor"] else "não", contagem["conteiner"], contagem["interna"], contagem["fora"])
' "$DESTINO/quem-usou.txt" 2>/dev/null)"
read -r usou_servidor usou_conteineres usou_interna usou_fora <<< "${resumo_uso:-? ? ? ?}"

titulo "Situação"
if [ "$servico" -eq 1 ]; then
    echo "Serviço ollama.service: existe"
else
    echo "Serviço ollama.service: NÃO existe"
fi
if [ "$classe_antes" = "nenhuma" ]; then
    echo "Ollama: não achei escuta na porta $porta"
else
    echo "Ollama escuta em: $lista_antes ($classe_antes)"
fi
echo "Ajustes já existentes: ${ajustes:-nenhum}"
if [ -e "$COMPLETO" ]; then
    echo "Ajuste completo do instalador: já gravado"
fi
echo "Contêineres que citam o Ollama: $n_conteineres (veja $DESTINO/conteineres.txt)"
echo "Quem usou nos últimos 7 dias: o próprio servidor: $usou_servidor; contêineres: $usou_conteineres; rede interna: $usou_interna; DE FORA DO SERVIDOR: $usou_fora (veja $DESTINO/quem-usou.txt)"
if [ "$usou_servidor" = "não" ] && [ "$usou_conteineres$usou_interna$usou_fora" = "000" ]; then
    cat "$DESTINO/quem-usou.txt"
fi

# ---------------------------------------------------------------- b) sem serviço
if [ "$servico" -eq 0 ]; then
    echo
    echo "O Ollama não roda como serviço do sistema neste servidor (pode estar em contêiner ou instalado de outro jeito). Este script não muda isso. Nada foi mudado: relate."
    exit 3
fi

# reiniciar: recarrega o systemd e reinicia o Ollama; espera até $ESPERA s a escuta aparecer.
reiniciar() {
    local c passados=0
    systemctl daemon-reload < /dev/null
    c=$?
    echo "daemon-reload: código $c" >> "$DESTINO/mudanca.txt"
    [ "$c" -eq 0 ] || echo "AVISO: systemctl daemon-reload falhou (código $c)."
    timeout -k 5 120 systemctl restart ollama.service < /dev/null
    c=$?
    echo "restart: código $c" >> "$DESTINO/mudanca.txt"
    [ "$c" -eq 0 ] || echo "AVISO: o Ollama não reiniciou (código $c). Veja: sudo systemctl status ollama"
    while :; do
        ler_escuta "$DESTINO/escuta-depois.txt"
        [ "$classe" = "nenhuma" ] || break
        [ "$passados" -lt "$ESPERA" ] || break
        sleep 2
        passados=$((passados + 2))
    done
}

# ---------------------------------------------------------------- e) desfazer
if [ "$desfazer" -eq 1 ]; then
    titulo "Desfazer"
    if [ ! -e "$AJUSTE" ]; then
        echo "Não há ajuste do Guardião para desfazer."
        exit 0
    fi
    if [ "$confirmar" -eq 0 ]; then
        echo "Com --confirmar: apago só $AJUSTE, recarrego o systemd e reinicio o Ollama."
        echo "Nada foi mudado. Para desfazer: sudo bash $ESTE --desfazer --confirmar"
        exit 0
    fi
    rm -f -- "$AJUSTE" || { echo "ERRO: não consegui apagar $AJUSTE. Nada foi mudado." >&2; exit 2; }
    echo "apagado: $AJUSTE" > "$DESTINO/mudanca.txt"
    reiniciar
    if [ "$classe" = "nenhuma" ]; then
        echo "Ollama agora: ATENÇÃO, não achei escuta na porta $porta (veja: journalctl -u ollama -n 50)"
    else
        echo "Ollama agora escuta em: $lista ($classe)"
    fi
    echo "Ajuste do Guardião removido."
    echo "Saídas em: $DESTINO"
    exit 0
fi

# ---------------------------------------------------------------- c) sem --confirmar
if [ "$confirmar" -eq 0 ]; then
    titulo "O que mudaria"
    echo "- O Ollama só atende dentro do próprio servidor (127.0.0.1:$porta). Ninguém de fora alcança."
    echo "- Programas dentro de contêiner deixam de alcançar o Ollama (a não ser contêiner que usa a rede do próprio servidor)."
    echo "- O Ollama reinicia: fica alguns segundos fora do ar."
    echo
    echo "Nada foi mudado. Para aplicar: sudo bash $ESTE --confirmar"
    exit 0
fi

# ---------------------------------------------------------------- d) aplicar
titulo "Aplicando"
classe="$classe_antes"
lista="$lista_antes"
cp -p "$DESTINO/escuta-antes.txt" "$DESTINO/escuta-depois.txt"
# Um ajuste que vem depois do nosso na ordem alfabética e define OLLAMA_HOST venceria o nosso.
vencedor=""
for outro in "$PASTA_AJUSTE"/*.conf; do
    [ -f "$outro" ] || continue
    nome="${outro##*/}"
    [ "$nome" != "zz-guardiao-local.conf" ] || continue
    if [ "$(printf '%s\n%s\n' "zz-guardiao-local.conf" "$nome" | LC_ALL=C sort | tail -n 1)" = "$nome" ] \
        && grep -Eq '^[[:space:]]*Environment.*OLLAMA_HOST=' "$outro"; then
        vencedor="$nome"
    fi
done
if [ -n "$vencedor" ]; then
    echo "ATENÇÃO: o ajuste $vencedor manda mais que o do Guardião e deixaria o Ollama como está. Nada foi mudado: relate."
    echo "não gravado: $vencedor vem depois e define OLLAMA_HOST" > "$DESTINO/mudanca.txt"
    exit 1
fi
if [ -f "$AJUSTE" ] && cmp -s <(conteudo_ajuste) "$AJUSTE"; then
    echo "O ajuste já estava gravado."
    echo "já gravado: $AJUSTE" > "$DESTINO/mudanca.txt"
    [ "$classe_antes" = "só local" ] || reiniciar
else
    if ! install -d -m 0755 -o root -g root "$PASTA_AJUSTE" \
        || ! install -m 0644 -o root -g root <(conteudo_ajuste) "$AJUSTE"; then
        echo "ERRO: não consegui gravar $AJUSTE. Nada foi mudado." >&2
        exit 2
    fi
    echo "gravado: $AJUSTE" > "$DESTINO/mudanca.txt"
    reiniciar
fi

resposta="$(timeout -k 5 15 /usr/bin/python3 -I -c '
import sys, urllib.error, urllib.request
try:
    with urllib.request.urlopen("http://127.0.0.1:" + sys.argv[1] + "/api/version", timeout=10) as r:
        print(r.status)
except urllib.error.HTTPError as e:
    print(e.code)
except Exception as e:
    print("sem resposta, " + type(e).__name__)
' "$porta" 2>/dev/null)"
[ -n "$resposta" ] || resposta="sem resposta"
echo "$resposta" > "$DESTINO/resposta.txt"

titulo "Resultado"
{
    if [ "$classe_antes" = "nenhuma" ]; then
        echo "Ollama antes: sem escuta na porta $porta"
    else
        echo "Ollama antes: $classe_antes ($lista_antes)"
    fi
    case "$classe" in
        "só local") echo "Ollama depois: só local ($lista)" ;;
        nenhuma) echo "Ollama depois: ATENÇÃO, não achei escuta na porta $porta (veja: journalctl -u ollama -n 50)" ;;
        *) echo "Ollama depois: ATENÇÃO, continua escutando em $lista. Outro ajuste manda mais que o do Guardião (veja $DESTINO/ajustes.txt). Para voltar ao que era: sudo bash $ESTE --desfazer --confirmar" ;;
    esac
    if [ "$resposta" = "200" ]; then
        echo "Ollama responde em 127.0.0.1: sim"
    else
        echo "Ollama responde em 127.0.0.1: NÃO (código $resposta)"
    fi
    echo "Ajuste gravado em: $AJUSTE"
    echo "Para desfazer: sudo bash $ESTE --desfazer --confirmar"
    echo "Saídas em: $DESTINO"
} | tee "$DESTINO/RESULTADO.txt"

if [ "$classe" = "só local" ] && [ "$resposta" = "200" ]; then
    exit 0
fi
exit 1
