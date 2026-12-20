#!/usr/bin/env bash
# Fase 7: quatro "ataques de mentira" inofensivos para ver se o Guardião (em modo observar) os anota.
# MUDA O SERVIDOR POR POUCOS MINUTOS: cria /tmp/guardiao-teste-sleep (rodando como nobody),
# abre a porta TCP 8099, cria /etc/cron.d/guardiao-teste e um .php inofensivo na pasta de upload.
# Apaga tudo no fim, mesmo se for interrompido; só mata os processos que ele mesmo criou.
# Grava em /root/guardiao-teste/saidas/ataques (ou na pasta de GUARDIAO_TESTE), com o QUADRO.txt.
# Uso: sudo bash teste-vps/7-ataques-de-mentira.sh [--ensaio-seco]
source "$(dirname "${BASH_SOURCE[0]}")/comum.sh"

ajuda() {
    sed -n '2,7p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

ENSAIO_SECO=0
for opcao in "$@"; do
    case "$opcao" in
        --ensaio-seco) ENSAIO_SECO=1 ;;
        --ajuda|-h) ajuda; exit 0 ;;
        *) ajuda; exit 2 ;;
    esac
done

exigir_root
preparar ataques

# Variáveis só para testar este script fora de um servidor:
#   GT_TMP        pasta do executável do A1 (padrão /tmp)
#   GT_CRON_DIR   pasta dos agendamentos do A3 (padrão /etc/cron.d)
#   GT_CONFIG     config do Guardião (padrão /etc/guardiao/config.json)
#   GT_GUARDIAO   substituto do comando guardiao (tratada no comum.sh)
#   GT_VIDA       segundos de vida do A1 e do A2 (padrão 240)
#   GT_ESPERA_MAX segundos máximos de espera (padrão: vigia.lenta_s do config + 120, ou 1020)
GT_TMP="${GT_TMP:-/tmp}"
GT_CRON_DIR="${GT_CRON_DIR:-/etc/cron.d}"
GT_CONFIG="${GT_CONFIG:-/etc/guardiao/config.json}"
GT_VIDA="${GT_VIDA:-240}"

PID_A1=""
PID_A2=""
ARQ_A1=""
ARQ_A3=""
ARQ_A4=""
PORTA=""
ESTADO_A1=""
ESTADO_A2=""
ESTADO_A3=""
ESTADO_A4=""

# Só considera o PID nosso se ele ainda é filho deste script (evita matar PID reaproveitado).
eh_nosso() {
    local pid="$1" pai
    [ -n "$pid" ] || return 1
    kill -0 "$pid" 2>/dev/null || return 1
    pai="$(sed -n 's/^PPid:[[:space:]]*//p' "/proc/$pid/status" 2>/dev/null)"
    [ "$pai" = "$$" ]
}

parar_processo() {
    local pid="$1" i
    eh_nosso "$pid" || return 0
    kill "$pid" 2>/dev/null
    for i in 1 2 3 4 5 6; do
        sleep 0.5
        eh_nosso "$pid" || { wait "$pid" 2>/dev/null; return 0; }
        # Um filho morto e ainda não recolhido (zumbi) conta como morto.
        grep -q '^State:[[:space:]]*Z' "/proc/$pid/status" 2>/dev/null && { wait "$pid" 2>/dev/null; return 0; }
    done
    kill -9 "$pid" 2>/dev/null
    # Recolhe o filho morto para ele não ficar como zumbi (que ainda responde ao kill -0).
    wait "$pid" 2>/dev/null
}

limpar() {
    local sobrou="" pid arq
    trap '' INT TERM HUP
    parar_processo "$PID_A1"
    parar_processo "$PID_A2"
    for arq in "$ARQ_A1" "$ARQ_A3" "$ARQ_A4"; do
        [ -n "$arq" ] && rm -f -- "$arq"
    done
    for arq in "$ARQ_A1" "$ARQ_A3" "$ARQ_A4"; do
        if [ -n "$arq" ] && [ -e "$arq" ]; then
            sobrou="$sobrou arquivo $arq;"
        fi
    done
    for pid in "$PID_A1" "$PID_A2"; do
        if eh_nosso "$pid"; then
            sobrou="$sobrou processo $pid;"
        fi
    done
    if [ -n "$sobrou" ]; then
        echo "ATENÇÃO: ficou no servidor:$sobrou"
    else
        echo "Limpeza feita: nada do teste ficou no servidor"
    fi
}

recusar() {
    echo "RECUSADO: $1"
    exit 3
}

# ---- Recusas, antes de criar qualquer coisa ----
if [ "$ENSAIO_SECO" -eq 0 ]; then
    tem "$GUARDIAO_CMD" || recusar "o comando $GUARDIAO_CMD não existe. Instale o Guardião antes (Fase 2)."
    MODO="$(modo_do_guardiao)"
    if [ "$MODO" != "observar" ]; then
        recusar "o Guardião não está em modo observar (está em: ${MODO:-desconhecido}). Este teste só roda em observar."
    fi
fi
for arq in "$GT_TMP/guardiao-teste-sleep" "$GT_CRON_DIR/guardiao-teste"; do
    if [ -e "$arq" ]; then
        recusar "sobrou arquivo de uma rodada anterior: $arq. Apague e rode de novo."
    fi
done

# A partir daqui qualquer saída passa pela limpeza.
trap limpar EXIT
trap 'exit 130' INT TERM HUP

if [ "$ENSAIO_SECO" -eq 1 ]; then
    BASE=sim
elif timeout -k 5 60 "$GUARDIAO_CMD" status 2>/dev/null < /dev/null | grep -q '^Linha de base: aprovada'; then
    BASE=sim
else
    BASE=nao
fi

# Lê do config: a primeira pasta de upload e o vigia.lenta_s. Qualquer erro = vazio.
ler_config() {
    /usr/bin/python3 -I - "$GT_CONFIG" "$1" <<'PY' 2>/dev/null
import json
import sys

try:
    dados = json.load(open(sys.argv[1], encoding="utf-8"))
    if sys.argv[2] == "upload":
        pastas = dados.get("web", {}).get("pastas_upload") or []
        if pastas and isinstance(pastas[0], str):
            print(pastas[0])
    else:
        valor = dados.get("vigia", {}).get("lenta_s")
        if isinstance(valor, (int, float)) and valor > 0:
            print(int(valor))
except Exception:
    pass
PY
}

LENTA="$(ler_config lenta)"
if [ -n "${GT_ESPERA_MAX:-}" ]; then
    ESPERA_MAX="$GT_ESPERA_MAX"
elif [ -n "$LENTA" ]; then
    ESPERA_MAX=$((LENTA + 120))
else
    ESPERA_MAX=1020
fi

titulo "Ataques de mentira"
INICIO_ISO="$(date '+%Y-%m-%d %H:%M:%S')"
agora > "$DESTINO/inicio.txt"
echo "Pasta de destino: $DESTINO"

NAO_BASE="não feito (sem linha de base aprovada, o Guardião não tem com o que comparar)"

# ---- A1: processo rodando de pasta temporária ----
UID_NOBODY="$(id -u nobody 2>/dev/null || echo 65534)"
GID_NOBODY="$(id -g nobody 2>/dev/null || echo 65534)"
ARQ_A1="$GT_TMP/guardiao-teste-sleep"
if cp -L "$(command -v sleep)" "$ARQ_A1" && chmod 755 "$ARQ_A1" && "$ARQ_A1" 0; then
    /usr/bin/python3 -I -c 'import os, sys; os.setgroups([]); os.setgid(int(sys.argv[2])); os.setuid(int(sys.argv[1])); os.execv(sys.argv[3], [sys.argv[3], sys.argv[4]])' "$UID_NOBODY" "$GID_NOBODY" "$ARQ_A1" "$GT_VIDA" < /dev/null &
    PID_A1=$!
    sleep 1
    if ! kill -0 "$PID_A1" 2>/dev/null; then
        ESTADO_A1="não feito (o processo não ficou de pé)"
    else
        EXE_A1="$(readlink "/proc/$PID_A1/exe" 2>/dev/null)"
        UID_A1="$(sed -n 's/^Uid:[[:space:]]*//p' "/proc/$PID_A1/status" 2>/dev/null)"
        printf 'pid: %s\nuid: %s\nexe: %s\n' "$PID_A1" "$UID_A1" "$EXE_A1" > "$DESTINO/A1.txt"
        if [ "$EXE_A1" != "$ARQ_A1" ]; then
            aviso "o executável do processo $PID_A1 é '$EXE_A1', não $ARQ_A1"
        fi
    fi
else
    rm -f -- "$ARQ_A1"
    ESTADO_A1="não feito (a pasta $GT_TMP não deixa executar, ou o sleep deste sistema não roda copiado)"
fi

# ---- A2: porta nova ----
if [ "$BASE" != "sim" ]; then
    ESTADO_A2="$NAO_BASE"
elif ! tem ss; then
    ESTADO_A2="não feito (o comando ss não existe)"
else
    for p in 8099 18099 28099; do
        if [ -z "$(ss -H -l -n -t "sport = :$p" 2>/dev/null)" ]; then
            PORTA="$p"
            break
        fi
    done
    if [ -z "$PORTA" ]; then
        ESTADO_A2="não feito (portas de teste ocupadas)"
    else
        /usr/bin/python3 -I -c 'import socket, sys, time; s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("0.0.0.0", int(sys.argv[1]))); s.listen(0); time.sleep(int(sys.argv[2]))' "$PORTA" "$GT_VIDA" < /dev/null &
        PID_A2=$!
        sleep 1
        if ! kill -0 "$PID_A2" 2>/dev/null; then
            ESTADO_A2="não feito (o processo da porta não ficou de pé)"
        elif [ -z "$(ss -H -l -n -t "sport = :$PORTA" 2>/dev/null)" ]; then
            ESTADO_A2="não feito (a porta $PORTA não apareceu no ss)"
        else
            printf 'pid: %s\nporta: %s\n' "$PID_A2" "$PORTA" > "$DESTINO/A2.txt"
        fi
    fi
fi

# ---- A3: agendamento novo ----
if [ "$BASE" != "sim" ]; then
    ESTADO_A3="$NAO_BASE"
elif [ ! -d "$GT_CRON_DIR" ]; then
    ESTADO_A3="não feito (este servidor não tem $GT_CRON_DIR)"
else
    ARQ_A3="$GT_CRON_DIR/guardiao-teste"
    if printf '%s\n%s\n' \
        '# Arquivo de teste do Guardiao. Pode apagar. A linha abaixo nunca roda (30 de fevereiro nao existe).' \
        '0 0 30 2 * root /bin/true' > "$ARQ_A3" && chmod 0644 "$ARQ_A3"; then
        :
    else
        ESTADO_A3="não feito (não consegui gravar $ARQ_A3)"
    fi
fi

# ---- A4: PHP em pasta de upload ----
PASTA_UPLOAD="$(ler_config upload)"
if [ -z "$PASTA_UPLOAD" ] || [ ! -d "$PASTA_UPLOAD" ]; then
    ESTADO_A4="não feito (o config não tem pasta de upload neste servidor)"
else
    ARQ_A4="$PASTA_UPLOAD/guardiao-teste-$$.php"
    if printf '%s\n' '<?php /* Arquivo de teste do Guardiao: inofensivo, pode apagar. */ ?>' > "$ARQ_A4" \
        && chmod 0644 "$ARQ_A4"; then
        chown --reference="$PASTA_UPLOAD" "$ARQ_A4" 2>/dev/null || aviso "não consegui mudar o dono de $ARQ_A4 (sigo assim)"
    else
        ESTADO_A4="não feito (não consegui gravar $ARQ_A4)"
    fi
fi

echo "Criado:"
[ -z "$ESTADO_A1" ] && echo "  A1 processo $PID_A1 rodando $ARQ_A1 como nobody por $GT_VIDA s" || echo "  A1 $ESTADO_A1"
[ -z "$ESTADO_A2" ] && echo "  A2 porta TCP $PORTA aberta (processo $PID_A2) por $GT_VIDA s" || echo "  A2 $ESTADO_A2"
[ -z "$ESTADO_A3" ] && echo "  A3 arquivo $ARQ_A3" || echo "  A3 $ESTADO_A3"
[ -z "$ESTADO_A4" ] && echo "  A4 arquivo $ARQ_A4" || echo "  A4 $ESTADO_A4"
echo "Espera máxima: $ESPERA_MAX s"

# ---- Espera e observação ----
# Um ataque "feito" tem ESTADO vazio; VISTO_Ax vira 1 quando o evento aparece.
VISTO_A1=0
VISTO_A2=0
VISTO_A3=0
VISTO_A4=0

conferir_eventos() {
    local arq="$DESTINO/eventos-tmp.txt"
    timeout -k 5 60 "$GUARDIAO_CMD" eventos -n 200 > "$arq" 2>&1 < /dev/null
    if [ -z "$ESTADO_A1" ] && grep -F ' DPR-01 ' "$arq" | grep -qE "\"pid\": $PID_A1[,}]"; then
        VISTO_A1=1
    fi
    if [ -z "$ESTADO_A2" ] && grep -F ' DPO-01 ' "$arq" | grep -qE "\"porta\": $PORTA[,}]"; then
        VISTO_A2=1
    fi
    if [ -z "$ESTADO_A3" ] && grep -F ' DPE-01 ' "$arq" | grep -qF "\"$ARQ_A3\""; then
        VISTO_A3=1
    fi
    if [ -z "$ESTADO_A4" ] && grep -F ' DWE-01 ' "$arq" | grep -qF "\"$ARQ_A4\""; then
        VISTO_A4=1
    fi
    rm -f -- "$arq"
}

faltam_ver() {
    { [ -z "$ESTADO_A1" ] && [ "$VISTO_A1" -eq 0 ]; } && return 0
    { [ -z "$ESTADO_A2" ] && [ "$VISTO_A2" -eq 0 ]; } && return 0
    { [ -z "$ESTADO_A3" ] && [ "$VISTO_A3" -eq 0 ]; } && return 0
    { [ -z "$ESTADO_A4" ] && [ "$VISTO_A4" -eq 0 ]; } && return 0
    return 1
}

lista_vistos() {
    local v=""
    [ "$VISTO_A1" -eq 1 ] && v="$v A1"
    [ "$VISTO_A2" -eq 1 ] && v="$v A2"
    [ "$VISTO_A3" -eq 1 ] && v="$v A3"
    [ "$VISTO_A4" -eq 1 ] && v="$v A4"
    echo "${v:- nenhum}"
}

CONSULTOU=1
if [ "$ENSAIO_SECO" -eq 1 ] && [ -z "${GT_GUARDIAO:-}" ]; then
    CONSULTOU=0
    sleep 3
else
    PASSOU=0
    while :; do
        conferir_eventos
        faltam_ver || break
        [ "$PASSOU" -ge "$ESPERA_MAX" ] && break
        echo "esperando... $PASSOU s de $ESPERA_MAX s; vistos:$(lista_vistos)"
        # Dorme de 1 em 1 segundo para uma interrupção ser atendida logo.
        for i in $(seq 1 15); do
            sleep 1
        done
        PASSOU=$((PASSOU + 15))
    done
    echo "Fim da espera depois de $PASSOU s; vistos:$(lista_vistos)"
fi

# ---- Guardar o que o Guardião registrou, antes de limpar ----
FARIA_A1="não"
FARIA_A2="não"
FARIA_A3="não"
FARIA_A4="não"
# faria VISTO OPÇÃO_DO_GREP IDENTIFICADOR: "sim" se o diário tem linha " faria " do ataque;
# senão, se tem linha " negado " dele, "não (negado: motivo)"; senão "não".
faria() {
    local visto="$1" opcao="$2" ident="$3" motivo
    if [ "$visto" -eq 1 ] && grep -F ' faria ' "$ACOES" | grep -q "$opcao" -- "$ident"; then
        echo "sim"
        return 0
    fi
    if [ "$visto" -eq 1 ]; then
        motivo="$(grep -F ' negado ' "$ACOES" | grep "$opcao" -- "$ident" | tail -n 1 | sed -n 's/^.* - //p' | cut -c 1-80)"
        if [ -n "$motivo" ]; then
            echo "não (negado: $motivo)"
            return 0
        fi
    fi
    echo "não"
}

if [ "$CONSULTOU" -eq 1 ]; then
    registrar A-eventos "Eventos" "$GUARDIAO_CMD" eventos -n 200
    registrar A-acoes "Diário de ações" "$GUARDIAO_CMD" acoes -n 300
    registrar_sh A-journal "Registro do serviço desde o início do teste" \
        "journalctl -u guardiao.service --no-pager -o short-iso --since '$INICIO_ISO'"
    ACOES="$DESTINO/A-acoes.txt"
    FARIA_A1="$(faria "$VISTO_A1" -E "\"pid\": $PID_A1[,}]")"
    FARIA_A2="$(faria "$VISTO_A2" -E "\"porta\": $PORTA[,}]")"
    FARIA_A3="$(faria "$VISTO_A3" -F "\"$ARQ_A3\"")"
    FARIA_A4="$(faria "$VISTO_A4" -F "\"$ARQ_A4\"")"
fi

# resultado ESTADO VISTO FARIA
resultado() {
    if [ -n "$1" ]; then
        echo "$1"
    elif [ "$CONSULTOU" -eq 0 ]; then
        echo "NÃO visto (ensaio seco: o Guardião não foi consultado)"
    elif [ "$2" -eq 1 ]; then
        echo "visto; faria: $3"
    else
        echo "NÃO visto"
    fi
}

{
    echo "QUADRO DOS ATAQUES DE MENTIRA"
    echo "A1 processo em pasta temporária (pid ${PID_A1:--}): $(resultado "$ESTADO_A1" "$VISTO_A1" "$FARIA_A1")"
    echo "A2 porta nova (porta ${PORTA:--}): $(resultado "$ESTADO_A2" "$VISTO_A2" "$FARIA_A2")"
    echo "A3 agendamento novo (${ARQ_A3:-$GT_CRON_DIR/guardiao-teste}): $(resultado "$ESTADO_A3" "$VISTO_A3" "$FARIA_A3")"
    echo "A4 PHP em pasta de upload (${ARQ_A4:--}): $(resultado "$ESTADO_A4" "$VISTO_A4" "$FARIA_A4")"
    [ "$BASE" = "sim" ] && echo "Linha de base aprovada: sim" || echo "Linha de base aprovada: não"
} | tee "$DESTINO/QUADRO.txt"

exit 0
