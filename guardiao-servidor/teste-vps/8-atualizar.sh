#!/usr/bin/env bash
# Fase A: atualiza o Guardião já instalado para a versão do pacote, sem mudar o modo.
# MUDA O SERVIDOR: troca o programa em /opt/guardiao, as unidades do systemd e reinicia o serviço.
# Por padrão instala também o painel no navegador (só em 127.0.0.1). Não mexe no firewall,
# não aplica o ajuste do Ollama, não cria a conta de túnel e não instala pacotes.
# Antes guarda uma cópia de segurança em /root/guardiao-teste/copia-antes-da-atualizacao
# e grava tudo em /root/guardiao-teste/saidas/atualizacao (ou na pasta de GUARDIAO_TESTE).
# Saídas de uma rodada anterior vão para saidas/atualizacao-anterior-AAAAMMDD-HHMMSS.
# Uso: sudo bash teste-vps/8-atualizar.sh [--sem-painel] [--de-novo]
#   --sem-painel  não instala o painel no navegador
#   --de-novo     roda mesmo se a versão instalada já é a do pacote
# Duas rodadas ao mesmo tempo são recusadas.
source "$(dirname "${BASH_SOURCE[0]}")/comum.sh"

# Se a conexão SSH cair, o script segue até o fim (a saída fica nos arquivos de saidas/).
trap '' HUP

ajuda() {
    sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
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

# Trava contra duas rodadas ao mesmo tempo: a trava é o próprio arquivo deste script
# (não cria nada; some sozinha quando a rodada termina ou morre).
if ! tem flock; then
    echo "ERRO: o comando flock não existe neste servidor. Nada foi mudado." >&2
    exit 2
fi
exec 9< "${BASH_SOURCE[0]}"
if ! flock -n 9; then
    echo "ERRO: outra rodada do 8-atualizar.sh ainda está rodando. Espere ela terminar." >&2
    exit 2
fi

# GT_INSTALADOR, GT_ESPERA, GT_RAIZ, GT_LIVRE_MB e GT_TAR só existem para testar este script
# fora de um servidor. GT_RAIZ é o prefixo de /opt, /etc, /var/lib e /root (vazio no servidor).
# GT_LIVRE_MB troca a medida do espaço livre; GT_TAR troca o comando tar.
INSTALADOR="${GT_INSTALADOR:-$PACOTE/instalacao/instalar.sh}"
ESPERA="${GT_ESPERA:-120}"
TAR="${GT_TAR:-tar}"
R="${GT_RAIZ:-}"
OPT="$R/opt/guardiao"
CONFIG="$R/etc/guardiao/config.json"
DADOS="$R/var/lib/guardiao"
UNIDADES="$R/etc/systemd/system"
COPIA="$GT/copia-antes-da-atualizacao"
ATUAL="$SAIDAS/atualizacao"
MARCADOR="$ATUAL/EM-ANDAMENTO"

falhar() { echo "ERRO: $1" >&2; exit 2; }

# versao_de PASTA: a linha __version__ de PASTA/guardiao/__init__.py, sem importar o código.
versao_de() {
    sed -n 's/^__version__ = ["'\'']\([^"'\'']*\)["'\''].*/\1/p' "$1/guardiao/__init__.py" 2>/dev/null | head -n 1
}

# livre_mb PASTA: megabytes livres no disco da pasta (ou da primeira pasta acima dela que existe).
livre_mb() {
    if [ -n "${GT_LIVRE_MB:-}" ]; then
        echo "$GT_LIVRE_MB"
        return
    fi
    local p="$1"
    while [ ! -e "$p" ] && [ "$p" != "/" ] && [ -n "$p" ]; do
        p="$(dirname "$p")"
    done
    df -Pm "${p:-/}" 2>/dev/null | awk 'NR == 2 {print $4}'
}

# tamanho_mb PASTA: megabytes ocupados pela pasta (0 se não existe), arredondado para cima.
tamanho_mb() {
    local b
    b="$(du -sb "$1" 2>/dev/null | cut -f1)"
    case "$b" in ''|*[!0-9]*) b=0 ;; esac
    echo $(( (b + 1048575) / 1048576 ))
}

# porta_do_config ARQUIVO: painel.porta do config (8787 se não houver).
porta_do_config() {
    local p
    p="$(/usr/bin/python3 -I -c '
import json, sys
try:
    p = json.load(open(sys.argv[1], encoding="utf-8")).get("painel", {}).get("porta", 8787)
except Exception:
    p = 8787
print(p if isinstance(p, int) and not isinstance(p, bool) else 8787)
' "$1" 2>/dev/null)"
    echo "${p:-8787}"
}

# unidade_ativa NOME: "active" se o systemd diz que a unidade está ativa.
unidade_ativa() {
    tem systemctl && [ "$(systemctl is-active "$1" 2>/dev/null)" = "active" ]
}

# escuta_local PORTA: verdadeiro se há escuta em 127.0.0.1:PORTA.
escuta_local() {
    tem ss && ss -H -tln 2>/dev/null | awk '{print $4}' | grep -qx "127\.0\.0\.1:$1"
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
if [ -z "$modo_antes" ]; then
    falhar "não consegui ler o modo do Guardião (o comando 'guardiao status' não respondeu). Nada foi mudado."
fi
if [ "$modo_antes" != "observar" ]; then
    falhar "este roteiro só atualiza em modo observar; o modo agora é $modo_antes"
fi

versao_antes="$(versao_de "$OPT")"
versao_pacote="$(versao_de "$PACOTE")"
[ -n "$versao_antes" ] || versao_antes="?"
[ -n "$versao_pacote" ] || falhar "não consegui ler a versão do pacote em $PACOTE/guardiao/__init__.py"
echo "Versão instalada: $versao_antes. Versão do pacote: $versao_pacote. Modo: $modo_antes."
rodada_interrompida=0
if [ -e "$MARCADOR" ]; then
    rodada_interrompida=1
elif [ -f "$ATUAL/instalador.txt" ] && [ "$(head -n 1 "$ATUAL/instalador-codigo.txt" 2>/dev/null)" != "0" ]; then
    rodada_interrompida=1
fi
if [ "$versao_antes" = "$versao_pacote" ] && [ "$de_novo" -eq 0 ]; then
    if [ "$rodada_interrompida" -eq 0 ]; then
        echo "Já está na versão $versao_pacote. Nada a fazer."
        exit 0
    fi
    echo "A rodada anterior não terminou. Rodando o instalador de novo."
    de_novo=1
fi

# O config atual tem de passar na conferência do código NOVO (só nomes de chave no motivo).
motivo="$(/usr/bin/python3 -I -B - "$PACOTE" "$CONFIG" 2>&1 <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
try:
    from guardiao import config
except Exception as e:
    print("não consegui carregar o código novo: " + type(e).__name__)
    sys.exit(1)
try:
    config.carregar(sys.argv[2])
except config.ConfigInvalida as e:
    print("; ".join(e.problemas)[:600])
    sys.exit(1)
except Exception as e:
    print("falha ao ler: " + type(e).__name__)
    sys.exit(1)
PY
)"
if [ $? -ne 0 ]; then
    falhar "o config atual não passa na conferência da versão nova (${motivo:-sem motivo}). Nada foi mudado."
fi

# A porta do painel tem de estar livre (ou ser do próprio painel já instalado).
porta_painel="$(porta_do_config "$CONFIG")"
if [ "$com_painel" -eq 1 ] && tem ss && ! unidade_ativa guardiao-painel.service; then
    dono="$(ss -H -tlnp 2>/dev/null | awk -v p=":$porta_painel" 'substr($4, length($4) - length(p) + 1) == p {print $6; exit}')"
    if ss -H -tln 2>/dev/null | awk -v p=":$porta_painel" 'substr($4, length($4) - length(p) + 1) == p {achou = 1} END {exit !achou}'; then
        nome="$(printf '%s' "$dono" | sed -n 's/^users:(("\([^"]*\)".*/\1/p')"
        falhar "a porta $porta_painel já está em uso por outro programa (${nome:-desconhecido}). O painel não cabe nela. Rode de novo com --sem-painel e relate."
    fi
fi

# Espaço: a cópia precisa caber no disco de $GT com folga, e /opt precisa de 300 MB.
livre_opt="$(livre_mb "$R/opt")"
case "$livre_opt" in ''|*[!0-9]*) falhar "não consegui medir o espaço livre em $R/opt" ;; esac
if [ "$livre_opt" -lt 300 ]; then
    falhar "pouco espaço livre em $R/opt: há $livre_opt MB, precisa de 300 MB. Nada foi mudado."
fi
if [ ! -f "$COPIA/versao.txt" ]; then
    dados_mb=$(( $(tamanho_mb "$DADOS") - $(tamanho_mb "$DADOS/evidencias") - $(tamanho_mb "$DADOS/quarentena") ))
    [ "$dados_mb" -ge 0 ] || dados_mb=0
    precisa=$(( dados_mb + $(tamanho_mb "$OPT") + 500 ))
    livre_gt="$(livre_mb "$GT")"
    case "$livre_gt" in ''|*[!0-9]*) falhar "não consegui medir o espaço livre em $GT" ;; esac
    if [ "$livre_gt" -le "$precisa" ]; then
        falhar "pouco espaço livre para a cópia em $GT: há $livre_gt MB, precisa de mais de $precisa MB. Nada foi mudado."
    fi
fi

# Saídas de uma rodada anterior nunca são sobrescritas.
if [ -d "$ATUAL" ] && [ -n "$(ls -A "$ATUAL" 2>/dev/null)" ]; then
    antiga="$SAIDAS/atualizacao-anterior-$(date +%Y%m%d-%H%M%S)"
    sufixo=2
    base_antiga="$antiga"
    while [ -e "$antiga" ]; do
        antiga="$base_antiga-$sufixo"
        sufixo=$((sufixo + 1))
    done
    mv -- "$ATUAL" "$antiga" || falhar "não consegui mover as saídas anteriores para $antiga"
    echo "Saídas da rodada anterior movidas para $antiga"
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
    # empacotar ARQUIVO O_QUE tar...: se o tar falhar, apaga o arquivo pela metade e para.
    empacotar() {
        local arquivo="$1" oque="$2"
        shift 2
        if ! "$TAR" -czf "$arquivo" "$@"; then
            rm -f -- "$arquivo"
            falhar "não consegui copiar $oque. Apaguei o arquivo pela metade. Nada foi mudado no Guardião."
        fi
    }
    echo "evidencias/ e quarentena/ ficam fora da cópia: o instalador não toca nelas."
    if [ -d "$DADOS" ]; then
        empacotar "$COPIA/dados.tar.gz" "$DADOS" --exclude=guardiao/evidencias --exclude=guardiao/quarentena \
            -C "$(dirname "$DADOS")" guardiao
    fi
    empacotar "$COPIA/programa.tar.gz" "$OPT" -C "$(dirname "$OPT")" guardiao
    nomes=()
    for u in "$UNIDADES"/guardiao*; do
        [ -e "$u" ] && nomes+=("$(basename "$u")")
    done
    if [ "${#nomes[@]}" -gt 0 ]; then
        empacotar "$COPIA/unidades.tar.gz" "as unidades" -C "$UNIDADES" "${nomes[@]}"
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
    linha_de_base "$p-base.txt"
}
# linha_de_base ARQUIVO: grava "guardiao linha-de-base diferencas" (limite de 120 s).
# Se o comando falhar, grava o código na última linha e devolve 1.
linha_de_base() {
    local c
    if tem "$GUARDIAO_CMD"; then
        timeout -k 5 120 "$GUARDIAO_CMD" linha-de-base diferencas > "$1" 2>&1 < /dev/null
        c=$?
    else
        echo "o comando $GUARDIAO_CMD não existe" > "$1"
        c=127
    fi
    if [ "$c" -ne 0 ]; then
        echo "# código: $c" >> "$1"
        return 1
    fi
}

# O config completo nunca vai para saidas/: a comparação usa esta pasta, apagada no fim.
TEMPORARIA="$(mktemp -d "$GT/.comparar-XXXXXX")" || falhar "não consegui criar a pasta de comparação em $GT"

titulo "Retrato antes"
retrato antes

# ---------------------------------------------------------------- d) instalador
argumentos=(--sem-kit)
[ "$com_painel" -eq 1 ] && argumentos+=(--com-painel)
titulo "Rodando o instalador: ${argumentos[*]} (todas as outras respostas: não)"
echo "A saída do instalador vai para $DESTINO/instalador.txt e aparece aqui quando ele terminar."
: > "$MARCADOR"
bash "$INSTALADOR" "${argumentos[@]}" < /dev/null > "$DESTINO/instalador.txt" 2>&1
codigo_instalador=$?
echo "$codigo_instalador" > "$DESTINO/instalador-codigo.txt"
cat "$DESTINO/instalador.txt"

# ---------------------------------------------------------------- e) espera
if [ "$com_painel" -eq 1 ]; then
    echo "Esperando o serviço subir e o painel escutar em 127.0.0.1:$porta_painel (até $ESPERA segundos)..."
else
    echo "Esperando o serviço subir (até $ESPERA segundos)..."
fi
passados=0
while [ "$passados" -lt "$ESPERA" ]; do
    sleep 5
    passados=$((passados + 5))
    servico_pronto=1
    if tem systemctl; then
        case "$(systemctl is-active guardiao.service 2>/dev/null)" in
            active|failed) ;;
            *) servico_pronto=0 ;;
        esac
    fi
    [ "$passados" -ge 15 ] || servico_pronto=0
    if [ "$servico_pronto" -eq 1 ] && { [ "$com_painel" -eq 0 ] || escuta_local "$porta_painel"; }; then
        break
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

if [ ! -s "$DESTINO/config-mudancas.txt" ] && [ "$com_painel" -eq 1 ]; then
    linha_config="Config: ATENÇÃO, o painel não foi ligado no config (veja instalador.txt)"
    tudo_certo=0
elif [ ! -s "$DESTINO/config-mudancas.txt" ]; then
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

if grep -q '^# código: ' "$DESTINO/antes-base.txt" "$DESTINO/depois-base.txt"; then
    : > "$DESTINO/base-novidades.txt"
    linha_base="Linha de base: não consegui comparar (veja $DESTINO/depois-base.txt)"
else
    grep -vxF -f "$DESTINO/antes-base.txt" "$DESTINO/depois-base.txt" > "$DESTINO/base-novidades.txt"
    linha_base="Linha de base: $(grep -c . "$DESTINO/base-novidades.txt") diferenças novas depois da atualização (veja $DESTINO/base-novidades.txt)"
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

n_avisos="$(grep -c '^AVISO:' "$DESTINO/instalador.txt")"
if [ "$n_avisos" -eq 0 ]; then
    linha_avisos="Avisos do instalador: nenhum"
else
    linha_avisos="Avisos do instalador: ATENÇÃO, $n_avisos (veja $DESTINO/instalador.txt)"
    tudo_certo=0
fi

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
    echo "$linha_base"
    echo "Código do instalador: $codigo_instalador"
    echo "$linha_avisos"
    echo "Cópia de antes em: $COPIA"
    echo "Saídas em: $DESTINO"
} | tee "$DESTINO/RESULTADO.txt"
rm -f -- "$MARCADOR"

if [ "$tudo_certo" -eq 1 ]; then
    exit 0
fi
exit 1
