#!/usr/bin/env bash
# Fase 2: instala o Guardião em modo observar, respondendo "não" a todas as perguntas.
# MUDA O SERVIDOR: cria /opt/guardiao, /etc/guardiao, /var/lib/guardiao, as unidades do
# systemd e o atalho /usr/local/sbin/guardiao, e liga o serviço e a rotina noturna.
# Não põe nada no firewall: tira uma foto do firewall antes e depois e compara.
# Grava em /root/guardiao-teste/saidas/instalacao (ou na pasta de GUARDIAO_TESTE).
# Uso: sudo bash teste-vps/2-instalar-observar.sh
source "$(dirname "${BASH_SOURCE[0]}")/comum.sh"

ajuda() {
    sed -n '2,7p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

for opcao in "$@"; do
    case "$opcao" in
        --ajuda|-h) ajuda; exit 0 ;;
        *) ajuda; exit 2 ;;
    esac
done

exigir_root
preparar instalacao

# GT_INSTALADOR e GT_ESPERA só existem para testar este script fora de um servidor.
INSTALADOR="${GT_INSTALADOR:-$PACOTE/instalacao/instalar.sh}"
ESPERA="${GT_ESPERA:-90}"

if [ ! -f "$INSTALADOR" ]; then
    echo "ERRO: não achei o instalador em $INSTALADOR" >&2
    exit 2
fi
if [ ! -d /run/systemd/system ] && [ -z "${GT_INSTALADOR:-}" ]; then
    echo "ERRO: este servidor não usa systemd; o Guardião não instala." >&2
    exit 2
fi

titulo "Firewall antes"
foto_firewall "$DESTINO/antes"

titulo "Instalando (respostas: não a tudo)"
bash "$INSTALADOR" --sem-kit < /dev/null 2>&1 | tee "$DESTINO/instalador.txt"
codigo_instalador="${PIPESTATUS[0]}"
echo "$codigo_instalador" > "$DESTINO/instalador-codigo.txt"

# Espera o serviço dizer "active" (ou "failed"), olhando a cada 5 segundos, por no mínimo 15
# e no máximo $ESPERA segundos. Só olha: não liga nem reinicia nada.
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
titulo "Firewall depois"
foto_firewall "$DESTINO/depois"

: > "$DESTINO/firewall.diff"
igual=1
for x in nft iptables ip6tables ufw; do
    if ! diff -u "$DESTINO/antes-$x.txt" "$DESTINO/depois-$x.txt" >> "$DESTINO/firewall.diff"; then
        igual=0
    fi
done

titulo "Resultado"
if [ "$igual" -eq 1 ]; then
    echo "Firewall: igual antes e depois da instalação"
else
    echo "Firewall: DIFERENTE antes e depois (veja $DESTINO/firewall.diff)"
fi

if tem systemctl; then
    estado="$(systemctl is-active guardiao.service 2>/dev/null)"
    [ -n "$estado" ] || estado="desconhecido"
else
    estado="desconhecido"
fi
echo "Serviço guardiao: $estado"

if tem nft; then
    if timeout -k 5 60 nft list tables 2>/dev/null | grep -q '^table inet guardiao$'; then
        echo "ATENÇÃO: a tabela inet guardiao já existe (não era esperado antes do ensaio)"
    else
        echo "Tabela inet guardiao: ausente (certo em modo observar)"
    fi
else
    echo "nft ausente"
fi

echo "Código do instalador: $codigo_instalador"
echo "Saídas em: $DESTINO"

if [ "$codigo_instalador" = "0" ] && [ "$estado" = "active" ]; then
    exit 0
fi
exit 1
