#!/usr/bin/env bash
# Fase A: atualiza o Guardião já instalado para a versão do pacote, sem mudar o modo.
# MUDA O SERVIDOR: troca o programa em /opt/guardiao, as unidades do systemd e reinicia o serviço.
# Por padrão instala também o painel no navegador (só em 127.0.0.1). Não mexe no firewall,
# não aplica o ajuste do Ollama, não cria a conta de túnel e não instala pacotes.
# Antes guarda uma cópia de segurança em /root/guardiao-teste/copia-antes-da-atualizacao
# e grava tudo em /root/guardiao-teste/saidas/atualizacao (ou na pasta de GUARDIAO_TESTE).
# Uso: sudo bash teste-vps/8-atualizar.sh [--sem-painel] [--de-novo]
#   --sem-painel  não instala o painel no navegador
#   --de-novo     roda mesmo se a versão instalada já é a do pacote
source "$(dirname "${BASH_SOURCE[0]}")/comum.sh"

ajuda() {
    sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

com_painel=1
de_novo=0
for opcao in "$@"; do
    case "$opcao" in
        --sem-painel) com_painel=0 ;;
        --de-novo) de_novo=1 ;;
        --ajuda|-h) ajuda; exit 0 ;;
        *) ajuda; exit 2 ;;
    esac
done

exigir_root

# GT_INSTALADOR, GT_ESPERA e GT_RAIZ só existem para testar este script fora de um servidor.
# GT_RAIZ é o prefixo de /opt, /etc, /var/lib e /root (vazio no servidor).
INSTALADOR="${GT_INSTALADOR:-$PACOTE/instalacao/instalar.sh}"
ESPERA="${GT_ESPERA:-90}"
R="${GT_RAIZ:-}"
OPT="$R/opt/guardiao"
CONFIG="$R/etc/guardiao/config.json"
DADOS="$R/var/lib/guardiao"
UNIDADES="$R/etc/systemd/system"
COPIA="$GT/copia-antes-da-atualizacao"

falhar() { echo "ERRO: $1" >&2; exit 2; }

# versao_de PASTA: a linha __version__ de PASTA/guardiao/__init__.py, sem importar o código.
versao_de() {
    sed -n 's/^__version__ = ["'\'']\([^"'\'']*\)["'\''].*/\1/p' "$1/guardiao/__init__.py" 2>/dev/null | head -n 1
}

# livre_mb PASTA: megabytes livres no disco da pasta.
livre_mb() {
    df -Pm "$1" 2>/dev/null | awk 'NR == 2 {print $4}'
}

# ---------------------------------------------------------------- a) conferências
titulo "Conferências"
if [ ! -d "$OPT/guardiao" ] || [ ! -f "$CONFIG" ]; then
    falhar "o Guardião não está instalado: use o 2-instalar-observar.sh"
fi
[ -f "$INSTALADOR" ] || falhar "não achei o instalador em $INSTALADOR"
if [ ! -d /run/systemd/system ] && [ -z "${GT_INSTALADOR:-}" ]; then
    falhar "este servidor não usa systemd; o Guardião não instala."
fi

modo_antes="$(modo_do_guardiao)"
if [ "$modo_antes" != "observar" ]; then
    falhar "este roteiro só atualiza em modo observar; o modo agora é ${modo_antes:-desconhecido}"
fi

for lugar in "$R/opt" "$R/root"; do
    livre="$(livre_mb "$lugar")"
    case "$livre" in
        ''|*[!0-9]*) falhar "não consegui medir o espaço livre em $lugar" ;;
    esac
    if [ "$livre" -lt 300 ]; then
        falhar "pouco espaço livre em $lugar: $livre MB (precisa de 300 MB)"
    fi
done

versao_antes="$(versao_de "$OPT")"
versao_pacote="$(versao_de "$PACOTE")"
[ -n "$versao_antes" ] || versao_antes="?"
[ -n "$versao_pacote" ] || falhar "não consegui ler a versão do pacote em $PACOTE/guardiao/__init__.py"
echo "Versão instalada: $versao_antes. Versão do pacote: $versao_pacote. Modo: $modo_antes."
if [ "$versao_antes" = "$versao_pacote" ] && [ "$de_novo" -eq 0 ]; then
    echo "Já está na versão $versao_pacote. Nada a fazer."
    exit 0
fi

preparar atualizacao

# ---------------------------------------------------------------- b) cópia de segurança
titulo "Cópia de segurança"
if [ -f "$COPIA/versao.txt" ]; then
    echo "AVISO: já existe uma cópia em $COPIA (versão $(head -n 1 "$COPIA/versao.txt")). Mantida como está: vale a primeira."
else
    mkdir -p "$COPIA" || falhar "não consegui criar $COPIA"
    chmod 700 "$GT" "$COPIA"
    cp -p "$CONFIG" "$COPIA/config.json" || falhar "não consegui copiar o config"
    fora=()
    tamanho="$(du -sb "$DADOS" 2>/dev/null | cut -f1)"
    case "$tamanho" in ''|*[!0-9]*) tamanho=0 ;; esac
    if [ "$tamanho" -gt 1073741824 ]; then
        echo "AVISO: $DADOS passa de 1 GiB; evidencias/ e quarentena/ ficam fora da cópia."
        fora=(--exclude=guardiao/evidencias --exclude=guardiao/quarentena)
    fi
    if [ -d "$DADOS" ]; then
        tar -czf "$COPIA/dados.tar.gz" "${fora[@]}" -C "$(dirname "$DADOS")" guardiao \
            || falhar "não consegui copiar $DADOS"
    fi
    tar -czf "$COPIA/programa.tar.gz" -C "$(dirname "$OPT")" guardiao || falhar "não consegui copiar $OPT"
    nomes=()
    for u in "$UNIDADES"/guardiao*; do
        [ -e "$u" ] && nomes+=("$(basename "$u")")
    done
    if [ "${#nomes[@]}" -gt 0 ]; then
        tar -czf "$COPIA/unidades.tar.gz" -C "$UNIDADES" "${nomes[@]}" || falhar "não consegui copiar as unidades"
    fi
    {
        echo "$versao_antes"
        echo "modo: $modo_antes"
        echo "data: $(agora)"
    } > "$COPIA/versao.txt"
    chmod -R go-rwx "$COPIA"
    echo "Cópia gravada em $COPIA"
fi

# ---------------------------------------------------------------- retratos
escutas() {
    if tem ss; then
        ss -H -tlnp 2>/dev/null | awk '{n = $6; sub(/^users:\(\("/, "", n); sub(/".*/, "", n); print $4, n}' | sort -u
    else
        echo "ss ausente"
    fi
}
conteineres() {
    if tem docker; then
        timeout -k 5 60 docker ps --format '{{.Names}} {{.State}}' 2>/dev/null | sort
    else
        echo "docker ausente"
    fi
}
lista_unidades() {
    ( cd "$UNIDADES" 2>/dev/null && ls -1d guardiao* 2>/dev/null ) | sort
}
retrato() {
    local p="$DESTINO/$1"
    foto_firewall "$p"
    escutas > "$p-escutas.txt"
    conteineres > "$p-conteineres.txt"
    lista_unidades > "$p-unidades.txt"
    versao_de "$OPT" > "$p-versao.txt"
    modo_do_guardiao > "$p-modo.txt"
    cp -p "$CONFIG" "$TEMPORARIA/$1-config.json" 2>/dev/null || : > "$TEMPORARIA/$1-config.json"
}

# O config completo nunca vai para saidas/: a comparação usa esta pasta, apagada no fim.
TEMPORARIA="$(mktemp -d "$GT/.comparar-XXXXXX")" || falhar "não consegui criar a pasta de comparação em $GT"

titulo "Retrato antes"
retrato antes

# ---------------------------------------------------------------- d) instalador
argumentos=(--sem-kit)
[ "$com_painel" -eq 1 ] && argumentos+=(--com-painel)
titulo "Rodando o instalador: ${argumentos[*]} (todas as outras respostas: não)"
bash "$INSTALADOR" "${argumentos[@]}" < /dev/null 2>&1 | tee "$DESTINO/instalador.txt"
codigo_instalador="${PIPESTATUS[0]}"
echo "$codigo_instalador" > "$DESTINO/instalador-codigo.txt"

# ---------------------------------------------------------------- e) espera
echo "Esperando o serviço subir (até $ESPERA segundos)..."
passados=0
while [ "$passados" -lt "$ESPERA" ]; do
    sleep 5
    passados=$((passados + 5))
    if [ "$passados" -ge 15 ] && tem systemctl; then
        case "$(systemctl is-active guardiao.service 2>/dev/null)" in
            active|failed) break ;;
        esac
    fi
done

# ---------------------------------------------------------------- f) retrato depois e comparações
titulo "Retrato depois"
retrato depois
config_antes="$TEMPORARIA/antes-config.json"
config_depois="$TEMPORARIA/depois-config.json"

tudo_certo=1

: > "$DESTINO/firewall.diff"
firewall_igual=1
for x in nft iptables ip6tables ufw; do
    diff -u "$DESTINO/antes-$x.txt" "$DESTINO/depois-$x.txt" >> "$DESTINO/firewall.diff" || firewall_igual=0
done

/usr/bin/python3 -I - "$config_antes" "$config_depois" > "$DESTINO/config-mudancas.txt" <<'PY'
import json, sys

def ler(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None

def caminhos(a, b, prefixo=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for chave in sorted(set(a) | set(b), key=str):
            nome = f"{prefixo}.{chave}" if prefixo else str(chave)
            if chave not in a or chave not in b:
                yield nome
            else:
                yield from caminhos(a[chave], b[chave], nome)
    elif a != b:
        yield prefixo or "(config inteiro)"

for c in caminhos(ler(sys.argv[1]), ler(sys.argv[2])):
    print(c)
PY
# Nada de valor de config nas saídas: só os caminhos das chaves que mudaram.
porta="$(/usr/bin/python3 -I -c '
import json, sys
try:
    p = json.load(open(sys.argv[1], encoding="utf-8")).get("painel", {}).get("porta", 8787)
except Exception:
    p = 8787
print(p if isinstance(p, int) and not isinstance(p, bool) else 8787)
' "$config_depois" 2>/dev/null)"
[ -n "$porta" ] || porta=8787
rm -f -- "$config_antes" "$config_depois"
rmdir -- "$TEMPORARIA"

if [ ! -s "$DESTINO/config-mudancas.txt" ]; then
    linha_config="Config: igual"
elif ! grep -qv '^painel\(\.\|$\)' "$DESTINO/config-mudancas.txt" && [ "$com_painel" -eq 1 ]; then
    linha_config="Config: só o painel mudou"
else
    linha_config="Config: MUDOU fora do painel (veja $DESTINO/config-mudancas.txt)"
    tudo_certo=0
fi

comm -13 "$DESTINO/antes-escutas.txt" "$DESTINO/depois-escutas.txt" > "$DESTINO/escutas-novas.txt"
comm -23 "$DESTINO/antes-escutas.txt" "$DESTINO/depois-escutas.txt" > "$DESTINO/escutas-sumiram.txt"
if [ ! -s "$DESTINO/escutas-novas.txt" ] && [ ! -s "$DESTINO/escutas-sumiram.txt" ]; then
    linha_escutas="Escutas: iguais"
elif [ ! -s "$DESTINO/escutas-sumiram.txt" ] && [ "$com_painel" -eq 1 ] \
    && ! grep -qv "^127\.0\.0\.1:$porta " "$DESTINO/escutas-novas.txt"; then
    linha_escutas="Escutas: só a do painel é nova"
else
    linha_escutas="Escutas: ATENÇÃO, mudaram (veja $DESTINO/escutas-novas.txt e escutas-sumiram.txt)"
    tudo_certo=0
fi

n_antes="$(grep -cv '^docker ausente$' "$DESTINO/antes-conteineres.txt")"
n_depois="$(grep -cv '^docker ausente$' "$DESTINO/depois-conteineres.txt")"
if [ "$(cut -d' ' -f1 "$DESTINO/antes-conteineres.txt")" = "$(cut -d' ' -f1 "$DESTINO/depois-conteineres.txt")" ]; then
    linha_conteineres="Contêineres: $n_antes antes, $n_depois depois, mesmos nomes"
else
    linha_conteineres="Contêineres: ATENÇÃO, $n_antes antes e $n_depois depois, nomes diferentes (veja $DESTINO/antes-conteineres.txt e depois-conteineres.txt)"
    tudo_certo=0
fi

comm -13 "$DESTINO/antes-unidades.txt" "$DESTINO/depois-unidades.txt" > "$DESTINO/unidades-novas.txt"

versao_depois="$(cat "$DESTINO/depois-versao.txt")"
[ -n "$versao_depois" ] || versao_depois="?"
[ "$versao_depois" = "$versao_pacote" ] || tudo_certo=0
modo_depois="$(cat "$DESTINO/depois-modo.txt")"
if [ "$modo_depois" = "observar" ]; then
    linha_modo="Modo: observar (igual)"
else
    linha_modo="Modo: MUDOU de observar para ${modo_depois:-desconhecido}"
    tudo_certo=0
fi

if [ "$firewall_igual" -eq 1 ]; then
    linha_firewall="Firewall: igual antes e depois da atualização"
else
    linha_firewall="Firewall: DIFERENTE antes e depois (veja $DESTINO/firewall.diff)"
    tudo_certo=0
fi

estado="desconhecido"
if tem systemctl; then
    estado="$(systemctl is-active guardiao.service 2>/dev/null)"
    [ -n "$estado" ] || estado="desconhecido"
fi
[ "$estado" = "active" ] || tudo_certo=0

# ---------------------------------------------------------------- g) painel
if [ "$com_painel" -eq 0 ]; then
    linha_painel="Painel: não instalado (--sem-painel)"
else
    painel_estado="desconhecido"
    if tem systemctl; then
        painel_estado="$(systemctl is-active guardiao-painel.service 2>/dev/null)"
        [ -n "$painel_estado" ] || painel_estado="desconhecido"
    fi
    grep ":$porta " "$DESTINO/depois-escutas.txt" | cut -d' ' -f1 > "$DESTINO/painel-escuta.txt"
    resposta="$(timeout -k 5 15 /usr/bin/python3 -I -c '
import sys, urllib.error, urllib.request
try:
    with urllib.request.urlopen("http://127.0.0.1:" + sys.argv[1] + "/api/sessao", timeout=10) as r:
        print(r.status)
except urllib.error.HTTPError as e:
    print(e.code)
except Exception as e:
    print("sem resposta (" + type(e).__name__ + ")")
' "$porta" 2>/dev/null)"
    [ -n "$resposta" ] || resposta="sem resposta"
    echo "$resposta" > "$DESTINO/painel-resposta.txt"
    if [ "$painel_estado" != "active" ]; then
        linha_painel="Painel: ATENÇÃO, o serviço está $painel_estado (veja: journalctl -u guardiao-painel -n 50)"
    elif [ ! -s "$DESTINO/painel-escuta.txt" ]; then
        linha_painel="Painel: ATENÇÃO, não achei escuta na porta $porta"
    elif grep -qv "^127\.0\.0\.1:$porta$" "$DESTINO/painel-escuta.txt"; then
        linha_painel="Painel: ATENÇÃO, escuta fora de 127.0.0.1 (veja $DESTINO/painel-escuta.txt)"
    elif [ "$resposta" != "200" ]; then
        linha_painel="Painel: ATENÇÃO, respondeu $resposta em vez de 200"
    else
        linha_painel="Painel: active, só em 127.0.0.1:$porta, responde 200"
    fi
    case "$linha_painel" in "Painel: active"*) ;; *) tudo_certo=0 ;; esac
fi

[ "$codigo_instalador" = "0" ] || tudo_certo=0

# ---------------------------------------------------------------- h) resultado
titulo "Resultado"
{
    echo "Versão: $versao_antes -> $versao_depois"
    echo "$linha_modo"
    echo "$linha_firewall"
    echo "Serviço guardiao: $estado"
    echo "$linha_painel"
    echo "$linha_config"
    echo "$linha_escutas"
    echo "$linha_conteineres"
    echo "Código do instalador: $codigo_instalador"
    echo "Cópia de antes em: $COPIA"
    echo "Saídas em: $DESTINO"
} | tee "$DESTINO/RESULTADO.txt"

if [ "$tudo_certo" -eq 1 ]; then
    exit 0
fi
exit 1
