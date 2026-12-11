#!/usr/bin/env bash
# Fase 3 (e conferência final): guarda a situação do Guardião instalado.
# Não muda nada no servidor: só lê. Pode rodar quantas vezes quiser.
# Grava em /root/guardiao-teste/saidas/conferir-AAAAMMDD-HHMMSS (ou na pasta de GUARDIAO_TESTE)
# e as amostras das leituras do sistema em /root/guardiao-teste/amostras.
# Uso: sudo bash teste-vps/3-conferir.sh [--amostras]
#   --amostras  refaz as amostras mesmo que já existam (pode levar alguns minutos)
source "$(dirname "${BASH_SOURCE[0]}")/comum.sh"

ajuda() {
    sed -n '2,7p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

refazer_amostras=0
for opcao in "$@"; do
    case "$opcao" in
        --amostras) refazer_amostras=1 ;;
        --ajuda|-h) ajuda; exit 0 ;;
        *) ajuda; exit 2 ;;
    esac
done

exigir_root
rodada="conferir-$(date +%Y%m%d-%H%M%S)"
preparar "$rodada"

# GT_CONFIG só existe para testar este script fora de um servidor.
CONFIG="${GT_CONFIG:-/etc/guardiao/config.json}"

registrar_sh C-01 "Serviço e agenda ligados" 'systemctl is-active guardiao.service guardiao-noturno.timer; systemctl is-enabled guardiao.service guardiao-noturno.timer'
registrar C-02 "Situação do serviço" systemctl status guardiao.service --no-pager -l
registrar C-03 "Números do serviço" systemctl show guardiao.service -p ActiveState,SubState,Result,NRestarts,MainPID,MemoryCurrent,MemoryPeak,CPUUsageNSec,TasksCurrent,ExecMainStartTimestamp,WatchdogUSec
registrar C-04 "guardiao status" "$GUARDIAO_CMD" status
LIMITE=600 registrar C-05 "guardiao diagnostico" "$GUARDIAO_CMD" diagnostico
registrar C-06 "Registro do serviço (últimas 400 linhas)" journalctl -u guardiao.service --no-pager -n 400 -o short-iso
registrar_sh C-07 "Verificação das unidades pelo systemd" 'systemd-analyze verify /etc/systemd/system/guardiao.service /etc/systemd/system/guardiao-noturno.service /etc/systemd/system/guardiao-noturno.timer /etc/systemd/system/guardiao-falha.service; v=$?; echo "código do verify: $v"; echo "--- exposição ---"; systemd-analyze security guardiao.service --no-pager | tail -n 5; exit "$v"'
registrar_sh C-08 "Consumo do processo" 'pid="$(systemctl show guardiao.service -p MainPID --value 2>/dev/null)"; if [ -n "$pid" ] && [ "$pid" -gt 0 ] 2>/dev/null; then ps -o pid,user,rss,vsz,pcpu,etime,nlwp,comm -p "$pid"; else echo "serviço sem processo (MainPID: ${pid:-?})"; fi; uptime; free -m'
registrar C-09 "Tabelas do nftables" nft list tables

if [ -f "$CONFIG" ]; then
    copiar_mascarado "$CONFIG" "$DESTINO/C-10-config.json"
    echo "[C-10] Cópia do config -> gravada"
else
    echo "[C-10] Cópia do config -> não existe"
fi

registrar_sh C-11 "Pastas do Guardião (nomes e modos, sem conteúdo)" 'ls -la /etc/guardiao /etc/guardiao/segredos /var/lib/guardiao; du -sh /var/lib/guardiao /opt/guardiao'
LIMITE=600 registrar C-12a "Checklist em texto" "$GUARDIAO_CMD" checklist

if tem "$GUARDIAO_CMD"; then
    timeout -k 5 600 "$GUARDIAO_CMD" checklist --json > "$DESTINO/C-12b.json" 2> "$DESTINO/C-12b-erros.txt" < /dev/null
    echo "[C-12b] Checklist em JSON -> código $?"
else
    echo "[C-12b] Checklist em JSON -> ausente"
fi

registrar_sh C-13 "Rotina noturna" 'systemctl list-timers guardiao-noturno.timer --all --no-pager; echo; systemctl status guardiao-noturno.service --no-pager -l; echo; journalctl -u guardiao-noturno.service --no-pager -n 100 -o short-iso'
registrar C-14 "Eventos" "$GUARDIAO_CMD" eventos -n 200
registrar C-15 "Diário de ações" "$GUARDIAO_CMD" acoes -n 300
registrar C-16 "Resumo diário" "$GUARDIAO_CMD" relatorio
registrar C-17 "Diferenças para a linha de base" "$GUARDIAO_CMD" linha-de-base diferencas
registrar C-18 "Avisos de falha do serviço" journalctl -u guardiao-falha.service --no-pager -n 50 -o short-iso

# A pasta das amostras só é criada pelo próprio Guardião.
if [ "$refazer_amostras" -eq 1 ] || [ ! -e "$GT/amostras" ]; then
    if tem "$GUARDIAO_CMD"; then
        echo "Amostras das leituras do sistema: pode levar alguns minutos..."
        LIMITE=1200 registrar C-19 "Amostras das leituras do sistema" "$GUARDIAO_CMD" diagnostico --amostras "$GT/amostras"
    else
        echo "[C-19] Amostras das leituras do sistema -> ausente ($GUARDIAO_CMD não existe)"
    fi
else
    echo "[C-19] Amostras -> já existem (use --amostras para refazer)"
fi

# Resumo
if tem systemctl; then
    servico="$(systemctl is-active guardiao.service 2>/dev/null)"
    [ -n "$servico" ] || servico="desconhecido"
    nrestarts="$(systemctl show guardiao.service -p NRestarts --value 2>/dev/null)"
    memoria="$(systemctl show guardiao.service -p MemoryCurrent --value 2>/dev/null)"
else
    servico="desconhecido"
    nrestarts=""
    memoria=""
fi
[ -n "$nrestarts" ] || nrestarts="?"
case "$memoria" in
    ''|*[!0-9]*) memoria_mb="?" ;;
    *) memoria_mb="$((memoria / 1048576)) MB" ;;
esac

linha_modo="$(grep -m 1 '^Modo: ' "$DESTINO/C-04.txt" 2>/dev/null)"
[ -n "$linha_modo" ] || linha_modo="Modo: ?"
linha_falta="$(grep -m 1 '^Para proteger falta: ' "$DESTINO/C-04.txt" 2>/dev/null)"
linha_base="$(grep -m 1 '^Linha de base: ' "$DESTINO/C-04.txt" 2>/dev/null)"

if grep -q '^Coletas: nenhuma com erro' "$DESTINO/C-05.txt" 2>/dev/null; then
    coletas="nenhuma"
elif grep -q 'Coletas com erro:' "$DESTINO/C-05.txt" 2>/dev/null; then
    coletas="VEJA C-05.txt"
else
    coletas="?"
fi

if tem nft; then
    if timeout -k 5 60 nft list tables 2>/dev/null | grep -q '^table inet guardiao$'; then
        tabela="presente"
    else
        tabela="ausente"
    fi
else
    tabela="nft ausente"
fi

{
    echo
    echo "RESUMO DA CONFERÊNCIA"
    echo "Serviço: $servico"
    echo "Reinícios sozinho (NRestarts): $nrestarts"
    echo "Memória do serviço: $memoria_mb"
    echo "$linha_modo"
    [ -z "$linha_falta" ] || echo "$linha_falta"
    [ -z "$linha_base" ] || echo "$linha_base"
    echo "Coletas com erro: $coletas"
    echo "Tabela inet guardiao: $tabela"
    if ! tem "$GUARDIAO_CMD"; then
        echo "ATENÇÃO: o Guardião não está instalado (o comando guardiao não existe). Os itens marcados \"ausente\" são esperados."
    fi
    echo "Conferência gravada em: $DESTINO"
} | tee "$DESTINO/RESUMO.txt"

exit 0
