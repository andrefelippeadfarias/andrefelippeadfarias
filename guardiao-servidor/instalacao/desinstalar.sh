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
                  (/etc/guardiao e /var/lib/guardiao), a senha do painel
                  (/var/lib/guardiao-painel) e as contas do painel. Pede confirmação.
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

PAINEL_MONTAGEM_RESERVA='run-guardiao\x2dpainel.mount'
TUNEL_SSHD="/etc/ssh/sshd_config.d/60-guardiao-painel.conf"
CONFIG="/etc/guardiao/config.json"

nome_da_montagem() {
    local nome=""
    if command -v systemd-escape >/dev/null 2>&1; then
        nome="$(systemd-escape -p --suffix=mount /run/guardiao-painel 2>/dev/null || true)"
    fi
    [ -n "$nome" ] || nome="$PAINEL_MONTAGEM_RESERVA"
    printf '%s' "$nome"
}

desligar_painel_no_config() {
    # Volta só painel.ligado para false. Se algo falhar, avisa e segue a desinstalação.
    [ -f "$CONFIG" ] || return 0
    if ! /usr/bin/python3 -E -s -B - "$CONFIG" "/opt/guardiao" <<'DESLIGAR_PAINEL'
import json, os, sys

caminho, codigo = sys.argv[1], sys.argv[2]
with open(caminho, encoding="utf-8") as f:
    dados = json.load(f)
if not isinstance(dados, dict) or not isinstance(dados.get("painel"), dict):
    sys.exit(0)
dados["painel"]["ligado"] = False
if os.path.isdir(os.path.join(codigo, "guardiao")):
    sys.path.insert(0, codigo)
    from guardiao import config as modulo
    modulo.validar(dados)
temporario = os.path.join(os.path.dirname(caminho) or ".", ".config.json.painel")
try:
    os.unlink(temporario)
except FileNotFoundError:
    pass
fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as f:
    json.dump(dados, f, ensure_ascii=False, indent=2)
    f.write("\n")
    f.flush()
    os.fsync(f.fileno())
os.chmod(temporario, 0o600)
os.replace(temporario, caminho)
print("Painel desligado no config (painel.ligado = false).")
DESLIGAR_PAINEL
    then
        aviso "não consegui desligar o painel no config. Mude painel.ligado para false à mão em $CONFIG."
    fi
}

remover_painel() {
    titulo "Removendo o painel no navegador"
    local montagem
    montagem="$(nome_da_montagem)"
    systemctl disable --now guardiao-painel.service 2>/dev/null || true
    systemctl disable --now guardiao-painel-pastas.service 2>/dev/null || true
    systemctl disable --now "$montagem" 2>/dev/null || true
    rm -f -- "/etc/systemd/system/guardiao-painel.service" \
             "/etc/systemd/system/guardiao-painel-pastas.service" \
             "/etc/systemd/system/$montagem" \
             "/etc/systemd/system/guardiao.service.d/painel.conf"
    if [ -f "$TUNEL_SSHD" ]; then
        rm -f -- "$TUNEL_SSHD"
        if sshd -t; then
            systemctl reload ssh 2>/dev/null || systemctl reload sshd \
                || aviso "o SSH não recarregou. Veja: sudo systemctl status ssh"
            echo "Regra do túnel do painel removida do SSH."
        else
            aviso "o SSH acusou um problema que não é do guardião (sshd -t). Não recarreguei o SSH."
        fi
    fi
    desligar_painel_no_config
    echo "Serviços do painel removidos."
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
    echo "Do painel: apaga /var/lib/guardiao-painel (senha do painel), a chave do túnel em /root"
    echo "e as contas guardiao-painel e painel-tunel (com a pasta pessoal do túnel)."
    local resposta
    read -r -p "Digite APAGAR para confirmar: " resposta || resposta=""
    if [ "$resposta" = "APAGAR" ]; then
        rm -rf -- "/etc/guardiao" "/var/lib/guardiao"
        rm -rf -- "/var/lib/guardiao-painel"
        rm -f -- "/root/guardiao-painel-chave" "/root/guardiao-painel-chave.pub"
        if id -u painel-tunel >/dev/null 2>&1; then
            userdel -r painel-tunel 2>/dev/null || aviso "não consegui apagar a conta painel-tunel."
        fi
        if id -u guardiao-painel >/dev/null 2>&1; then
            userdel guardiao-painel 2>/dev/null || aviso "não consegui apagar a conta guardiao-painel."
        fi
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
    remover_painel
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
        echo "  /var/lib/guardiao-painel  (senha do painel), se o painel foi instalado"
        echo "  as contas guardiao-painel e painel-tunel, se existem (sem serviço nem regra do SSH,"
        echo "  a conta de túnel não abre mais o painel), e a chave em /root/guardiao-painel-chave, se ficou"
        echo "Para apagar também: sudo ./instalacao/desinstalar.sh --apagar-dados"
    else
        echo "Nada do guardião ficou no servidor."
    fi
    echo "As ferramentas do kit (auditd, lynis, ssh-audit, needrestart) continuam instaladas."
}

main "$@"
