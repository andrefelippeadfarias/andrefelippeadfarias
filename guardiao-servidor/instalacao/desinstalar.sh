#!/usr/bin/env bash
# Desinstalador do Guardião do Servidor.
# Uso: sudo ./instalacao/desinstalar.sh [--apagar-dados] [--ajuda]
# Sem --apagar-dados, o config (/etc/guardiao) e os dados (/var/lib/guardiao) ficam guardados.
set -euo pipefail

APAGAR_DADOS=0

ajuda() {
    cat <<'TEXTO'
Desinstalador do Guardião do Servidor.

Uso: sudo ./instalacao/desinstalar.sh [opções]

  --apagar-dados  apaga também o config, o token do Telegram e os dados
                  (/etc/guardiao e /var/lib/guardiao). Pede confirmação.
  --ajuda         mostra este texto
TEXTO
}

titulo() { printf '\n== %s ==\n' "$1"; }
aviso() { printf 'AVISO: %s\n' "$1" >&2; }
erro() { printf 'ERRO: %s\n' "$1" >&2; exit 1; }

ler_opcoes() {
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --apagar-dados) APAGAR_DADOS=1 ;;
            --ajuda|-h|--help) ajuda; exit 0 ;;
            *) ajuda; erro "opção desconhecida: $1" ;;
        esac
        shift
    done
}

parar_unidades() {
    titulo "Parando o guardião"
    systemctl disable --now guardiao-noturno.timer guardiao.service 2>/dev/null || true
    systemctl stop guardiao-noturno.service guardiao-falha.service 2>/dev/null || true
    echo "Serviços parados."
}

apagar_firewall() {
    titulo "Removendo os bloqueios do guardião"
    if command -v nft >/dev/null 2>&1; then
        nft delete table inet guardiao 2>/dev/null || true
    fi
    echo "Tabela de firewall do guardião removida (se existia). O ufw e o Docker não foram tocados."
}

remover_unidades() {
    titulo "Removendo os serviços"
    rm -f -- "/etc/systemd/system/guardiao.service" \
             "/etc/systemd/system/guardiao-falha.service" \
             "/etc/systemd/system/guardiao-noturno.service" \
             "/etc/systemd/system/guardiao-noturno.timer"
    rm -rf -- "/etc/systemd/system/guardiao.service.d"
    local ollama=0
    if [ -f "/etc/systemd/system/ollama.service.d/guardiao.conf" ]; then
        rm -f -- "/etc/systemd/system/ollama.service.d/guardiao.conf"
        rmdir "/etc/systemd/system/ollama.service.d" 2>/dev/null || true
        ollama=1
    fi
    systemctl daemon-reload || true
    systemctl reset-failed guardiao.service guardiao-falha.service guardiao-noturno.service 2>/dev/null || true
    if [ "$ollama" -eq 1 ]; then
        systemctl restart ollama.service || aviso "o Ollama não reiniciou. Veja: sudo systemctl status ollama"
        echo "Ajuste do Ollama removido (o Ollama continua instalado)."
    fi
    echo "Serviços removidos."
}

remover_auditd() {
    if [ -f "/etc/audit/rules.d/guardiao.rules" ]; then
        titulo "Removendo as regras do auditd"
        rm -f -- "/etc/audit/rules.d/guardiao.rules"
        augenrules --load || aviso "o auditd não recarregou agora. Veja: sudo augenrules --load"
    fi
}

remover_codigo() {
    titulo "Removendo o programa"
    rm -f -- "/usr/local/sbin/guardiao"
    rm -rf -- "/opt/guardiao"
    echo "Programa e atalho removidos."
}

apagar_dados() {
    titulo "Apagar config e dados"
    echo "Isto apaga /etc/guardiao (config e token do Telegram) e /var/lib/guardiao"
    echo "(diário, evidências e arquivos em quarentena). Não tem volta."
    local resposta
    read -r -p "Digite APAGAR para confirmar: " resposta || resposta=""
    if [ "$resposta" = "APAGAR" ]; then
        rm -rf -- "/etc/guardiao" "/var/lib/guardiao"
        echo "Config e dados apagados."
        return 0
    fi
    echo "Confirmação diferente de APAGAR: config e dados mantidos."
    return 1
}

main() {
    ler_opcoes "$@"
    [ "$(id -u)" -eq 0 ] || erro "rode como root: sudo ./instalacao/desinstalar.sh"
    parar_unidades
    apagar_firewall
    remover_unidades
    remover_auditd
    remover_codigo
    local manteve=1
    if [ "$APAGAR_DADOS" -eq 1 ] && apagar_dados; then
        manteve=0
    fi
    titulo "Feito"
    if [ "$manteve" -eq 1 ]; then
        echo "Ficaram guardados:"
        echo "  /etc/guardiao      (config e token do Telegram)"
        echo "  /var/lib/guardiao  (diário, evidências e quarentena)"
        echo "Para apagar também: sudo ./instalacao/desinstalar.sh --apagar-dados"
    else
        echo "Nada do guardião ficou no servidor."
    fi
    echo "As ferramentas do kit (auditd, lynis, ssh-audit, needrestart) continuam instaladas."
}

main "$@"
