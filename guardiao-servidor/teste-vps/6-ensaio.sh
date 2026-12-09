#!/usr/bin/env bash
# Fase 6: roda "guardiao ensaio --confirmar" e confere que nada fora do Guardião mudou.
# MUDA O SERVIDOR: cria a tabela "inet guardiao" no nftables (a única coisa que este teste
# põe no firewall). O ensaio bloqueia 192.0.2.123 por 1 minuto e desfaz o bloqueio.
# Recusa (código 3) se o Guardião não estiver instalado e em modo observar, sem nft,
# ou se há conexão de fora com o Ollama (a não ser com --forcar).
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

titulo "Firewall antes"
foto_firewall "$DESTINO/antes"
timeout -k 5 60 nft list tables > "$DESTINO/antes-tabelas.txt" 2>&1

titulo "Ensaio"
timeout -k 5 180 "$GUARDIAO_CMD" ensaio --confirmar < /dev/null 2>&1 | tee "$DESTINO/ensaio.txt"
codigo_ensaio="${PIPESTATUS[0]}"
echo "$codigo_ensaio" > "$DESTINO/ensaio-codigo.txt"

foto_firewall "$DESTINO/depois"
timeout -k 5 60 nft list table inet guardiao > "$DESTINO/tabela-guardiao.txt" 2>&1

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

ensaio_ok=1
for linha in "bloqueio de 192.0.2.123 aplicado e conferido" "bloqueio removido e conferido" "ensaio marcado como feito"; do
    if grep -qF "$linha" "$DESTINO/ensaio.txt"; then
        echo "Ensaio: $linha -> sim"
    else
        echo "Ensaio: $linha -> NÃO"
        ensaio_ok=0
    fi
done

timeout -k 5 60 "$GUARDIAO_CMD" status > "$DESTINO/status-depois.txt" 2>&1 < /dev/null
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
