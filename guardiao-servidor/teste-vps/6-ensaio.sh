#!/usr/bin/env bash
# Fase 6: roda "guardiao ensaio --confirmar" e confere que nada fora do Guardião mudou.
# MUDA O SERVIDOR: cria a tabela "inet guardiao" no nftables (a única coisa que este teste
# põe no firewall). O ensaio bloqueia 192.0.2.123 por 1 minuto e desfaz o bloqueio.
# Recusa (código 3) se o Guardião não estiver instalado e em modo observar, sem nft,
# ou se há conexão de fora com o Ollama ou contêiner que usa o Ollama (a não ser com --forcar).
# Grava em /root/guardiao-teste/saidas/ensaio (ou na pasta de GUARDIAO_TESTE).
# Uso: sudo bash teste-vps/6-ensaio.sh [--forcar]
source "$(dirname "${BASH_SOURCE[0]}")/comum.sh"

ajuda() {
    sed -n '2,8p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

forcar=0
for opcao in "$@"; do
    case "$opcao" in
        --forcar) forcar=1 ;;
        --ajuda|-h) ajuda; exit 0 ;;
        *) ajuda; exit 2 ;;
    esac
done

exigir_root
preparar ensaio

recusar() {
    echo "RECUSADO: $1"
    exit 3
}

tem "$GUARDIAO_CMD" || recusar "o Guardião não está instalado"
tem nft || recusar "o comando nft não existe neste servidor"
modo="$(modo_do_guardiao)"
[ "$modo" = "observar" ] || recusar "o Guardião não está em modo observar (está em: ${modo:-?})"

if [ "$forcar" -eq 0 ] && tem ss; then
    ss -H -n -t state established '( sport = :11434 )' 2>/dev/null \
        | awk '{ r = $NF; if (r !~ /^127\./ && r !~ /^\[::1\]/ && r !~ /^\[::ffff:127\./) print }' > "$DESTINO/clientes-ollama.txt"
    clientes="$(grep -c . "$DESTINO/clientes-ollama.txt")"
    if [ "$clientes" -gt 0 ]; then
        recusar "há $clientes conexão(ões) de fora usando o Ollama (porta 11434); o ensaio cortaria esse uso. Fale com o dono. Para rodar mesmo assim: --forcar"
    fi
    # Programa do próprio servidor, de outra conta, ligado ao Ollama agora: depois do ensaio só o
    # root e a conta do Ollama falam com a porta 11434. O ss mostra "uid:N" quando o dono não é o root.
    uid_ollama="$(id -u ollama 2>/dev/null || echo nenhum)"
    ss -H -n -t -e state established '( dport = :11434 )' 2>/dev/null \
        | grep -E 'uid:[0-9]+' | grep -v -E "uid:${uid_ollama}( |\$)" > "$DESTINO/clientes-locais-ollama.txt"
    locais="$(grep -c . "$DESTINO/clientes-locais-ollama.txt")"
    if [ "$locais" -gt 0 ]; then
        recusar "há $locais conexão(ões) de programa de outra conta deste servidor usando o Ollama (porta 11434); o ensaio cortaria esse uso. Fale com o dono. Para rodar mesmo assim: --forcar"
    fi
fi

# Contêineres: depois do ensaio a porta 11434 só atende o próprio servidor.
if [ "$forcar" -eq 0 ]; then
    lista="$(listar_conteineres 2>/dev/null)"
    printf '%s\n' "$lista" > "$DESTINO/conteineres.txt"
    cita="$(printf '%s\n' "$lista" | sed -n 's/^CITA: \([^ ]*\).*/\1/p' | paste -sd, - | sed 's/,/, /g')"
    if [ -n "$cita" ]; then
        recusar "há contêiner que usa ou publica o Ollama ($cita); depois do ensaio a porta 11434 só atende o próprio servidor, e o contêiner perderia o acesso. Fale com o dono. Para rodar mesmo assim: --forcar"
    fi
    if printf '%s\n' "$lista" | grep -q -E '^(docker indisponível|docker inspect falhou)' \
        && timeout 10 systemctl is-active --quiet docker 2>/dev/null; then
        recusar "o Docker está ativo mas não respondeu; não deu para ver se algum contêiner usa o Ollama. Para rodar mesmo assim: --forcar"
    fi
    printf '%s\n' "$lista" | sed -n 's/^PODE: \([^ ]*\).*/\1/p' | while IFS= read -r nome; do
        echo "AVISO: o contêiner $nome alcança o servidor; confirme com o dono que ele não usa o Ollama."
    done
fi

titulo "Firewall antes"
foto_firewall "$DESTINO/antes"
timeout -k 5 60 nft list tables > "$DESTINO/antes-tabelas.txt" 2>&1
timeout -k 5 60 "$GUARDIAO_CMD" acoes -n 300 > "$DESTINO/diario-antes.txt" 2>&1 < /dev/null

titulo "Ensaio"
timeout -k 5 180 "$GUARDIAO_CMD" ensaio --confirmar < /dev/null 2>&1 | tee "$DESTINO/ensaio.txt"
codigo_ensaio="${PIPESTATUS[0]}"
echo "$codigo_ensaio" > "$DESTINO/ensaio-codigo.txt"

# ler_diario: grava o diário de agora em diario-depois.txt e só as linhas novas em diario-novas.txt.
ler_diario() {
    timeout -k 5 60 "$GUARDIAO_CMD" acoes -n 300 > "$DESTINO/diario-depois.txt" 2>&1 < /dev/null
    grep -v -x -F -f "$DESTINO/diario-antes.txt" "$DESTINO/diario-depois.txt" > "$DESTINO/diario-novas.txt"
}

# ensaio_terminou: o diário novo já tem o desfeito do 192.0.2.123 ou uma falha.
ensaio_terminou() {
    grep -F ' desfeito ' "$DESTINO/diario-novas.txt" | grep -qF '192.0.2.123' && return 0
    grep -qF ' falhou ' "$DESTINO/diario-novas.txt"
}

if grep -qF "pedido registrado" "$DESTINO/ensaio.txt"; then
    # Com o serviço rodando, o pedido é atendido no ciclo seguinte e o resultado vai para o diário.
    # GT_ESPERA_ENSAIO só existe para testar este script fora de um servidor.
    espera_ensaio="${GT_ESPERA_ENSAIO:-120}"
    echo "O serviço recebeu o pedido. Esperando ele fazer o ensaio (até $espera_ensaio s)..."
    passou=0
    while :; do
        ler_diario
        ensaio_terminou && break
        if [ "$passou" -ge "$espera_ensaio" ]; then
            echo "AVISO: o serviço não registrou o fim do ensaio em $espera_ensaio s"
            echo "       Se o serviço recusou o ensaio, o motivo só chega pelo Telegram do dono (se estiver ligado): pergunte a ele."
            break
        fi
        sleep 5
        passou=$((passou + 5))
    done
else
    ler_diario
fi

foto_firewall "$DESTINO/depois"
timeout -k 5 60 nft list table inet guardiao > "$DESTINO/tabela-guardiao.txt" 2>&1
timeout -k 5 60 "$GUARDIAO_CMD" status > "$DESTINO/status-depois.txt" 2>&1 < /dev/null

titulo "Comparações"
sem_tabela_guardiao "$DESTINO/antes-nft.txt" "$DESTINO/antes-outras.txt"
sem_tabela_guardiao "$DESTINO/depois-nft.txt" "$DESTINO/depois-outras.txt"
outras_iguais=1
diff -u "$DESTINO/antes-outras.txt" "$DESTINO/depois-outras.txt" > "$DESTINO/outras-tabelas.diff" || outras_iguais=0
for x in iptables ip6tables; do
    diff -u "$DESTINO/antes-$x.txt" "$DESTINO/depois-$x.txt" >> "$DESTINO/outras-tabelas.diff" || outras_iguais=0
done
if [ "$outras_iguais" -eq 1 ]; then
    echo "Outras tabelas: iguais antes e depois"
else
    echo "Outras tabelas: DIFERENTES (veja $DESTINO/outras-tabelas.diff)"
fi

if [ "$(cat "$DESTINO/antes-ufw.txt")" = "ufw ausente" ]; then
    echo "ufw: ausente"
elif diff -u "$DESTINO/antes-ufw.txt" "$DESTINO/depois-ufw.txt" > "$DESTINO/ufw.diff"; then
    echo "ufw: igual antes e depois"
else
    echo "ufw: DIFERENTE (veja $DESTINO/ufw.diff)"
fi

if timeout -k 5 60 nft list tables 2>/dev/null | grep -q '^table inet guardiao$'; then
    echo "Tabela inet guardiao: presente"
else
    echo "Tabela inet guardiao: ausente"
fi

NOVAS="$DESTINO/diario-novas.txt"
ensaio_ok=1
# sim_ou_nao RÓTULO CONDIÇÃO: imprime "Ensaio: RÓTULO -> sim|NÃO"; NÃO zera o ensaio_ok.
sim_ou_nao() {
    if [ "$2" -eq 1 ]; then
        echo "Ensaio: $1 -> sim"
    else
        echo "Ensaio: $1 -> NÃO"
        ensaio_ok=0
    fi
}
# Atenção: " feito " (com espaço antes) não casa com "desfeito".
aplicado=0
if grep -qF "bloqueio de 192.0.2.123 aplicado e conferido" "$DESTINO/ensaio.txt" \
    || grep -F ' feito ' "$NOVAS" | grep -qF '192.0.2.123'; then
    aplicado=1
fi
removido=0
if grep -qF "bloqueio removido e conferido" "$DESTINO/ensaio.txt" \
    || grep -F ' desfeito ' "$NOVAS" | grep -qF '192.0.2.123'; then
    removido=1
fi
marcado=0
linha_falta="$(grep -m 1 '^Para proteger falta:' "$DESTINO/status-depois.txt")"
if grep -qF "ensaio marcado como feito" "$DESTINO/ensaio.txt"; then
    marcado=1
elif [ -n "$linha_falta" ] && ! printf '%s\n' "$linha_falta" | grep -qF "ensaio feito"; then
    marcado=1
fi
sim_ou_nao "bloqueio aplicado e conferido" "$aplicado"
sim_ou_nao "bloqueio removido e conferido" "$removido"
sim_ou_nao "marcado como feito" "$marcado"
grep -F ' falhou ' "$NOVAS" | while IFS= read -r linha; do
    echo "Ensaio: o diário registrou falha: $linha"
done

grep -E '^(Modo:|Para proteger falta:)' "$DESTINO/status-depois.txt"

if tem curl; then
    registrar F6-ollama "Ollama responde ao root depois do ensaio" curl -sS -m 5 http://127.0.0.1:11434/api/version
fi

echo
echo "Agora confira à mão: sessão SSH nova, sites do dono, contêineres. Se algo parou: sudo guardiao soltar-tudo ; se não resolver: sudo nft delete table inet guardiao"
echo "Código do ensaio: $codigo_ensaio"
echo "Saídas em: $DESTINO"

if [ "$ensaio_ok" -eq 1 ] && [ "$outras_iguais" -eq 1 ]; then
    exit 0
fi
exit 1
