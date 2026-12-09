#!/usr/bin/env bash
# Instalador do Guardião do Servidor (Ubuntu/Debian).
# Uso: sudo ./instalacao/instalar.sh [--sim] [--kit | --sem-kit] [--forcar] [--ajuda]
# Rodar de novo atualiza o código e as unidades e reinicia o serviço,
# sem tocar no config, nos segredos nem nos dados.
set -euo pipefail

ORIGEM="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALACAO="$ORIGEM/instalacao"
CONFIG="/etc/guardiao/config.json"

SIM=0
KIT="perguntar"
FORCAR=0

ajuda() {
    cat <<'TEXTO'
Instalador do Guardião do Servidor.

Uso: sudo ./instalacao/instalar.sh [opções]

  --sim      não pergunta nada; responde "sim" a tudo
  --kit      instala todas as ferramentas do kit (auditd, lynis, ssh-audit, needrestart)
  --sem-kit  não instala nenhuma ferramenta do kit
  --forcar   instala mesmo se o sistema não for Ubuntu nem Debian
  --ajuda    mostra este texto

Rodar de novo atualiza o programa e reinicia o serviço.
O config, os segredos e os dados nunca são apagados nem trocados.
TEXTO
}

titulo() { printf '\n== %s ==\n' "$1"; }
aviso() { printf 'AVISO: %s\n' "$1" >&2; }
erro() { printf 'ERRO: %s\n' "$1" >&2; exit 1; }

perguntar() {
    # perguntar "texto"  ->  0 se a resposta for sim
    local resposta
    if [ "$SIM" -eq 1 ]; then
        printf '%s [s/N] s (--sim)\n' "$1"
        return 0
    fi
    read -r -p "$1 [s/N] " resposta || resposta=""
    case "$resposta" in
        s|S|sim|Sim|SIM|y|Y) return 0 ;;
        *) return 1 ;;
    esac
}

ler_opcoes() {
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --sim) SIM=1 ;;
            --kit) KIT="todos" ;;
            --sem-kit) KIT="nenhum" ;;
            --forcar) FORCAR=1 ;;
            --ajuda|-h|--help) ajuda; exit 0 ;;
            *) ajuda; erro "opção desconhecida: $1" ;;
        esac
        shift
    done
}

# 1) Conferências ------------------------------------------------------------
conferir_sistema() {
    titulo "Conferindo o sistema"
    [ "$(id -u)" -eq 0 ] || erro "rode como root: sudo ./instalacao/instalar.sh"
    [ -f "$INSTALACAO/guardiao.service" ] || erro "não achei os arquivos em $INSTALACAO"
    [ -d "$ORIGEM/guardiao" ] || erro "não achei a pasta do programa em $ORIGEM/guardiao"

    local id_sistema=""
    if [ -r "/etc/os-release" ]; then
        id_sistema="$(. /etc/os-release && printf '%s' "${ID:-}")"
    fi
    case "$id_sistema" in
        ubuntu|debian) echo "Sistema: $id_sistema. Certo." ;;
        *)
            if [ "$FORCAR" -eq 1 ]; then
                aviso "sistema '$id_sistema' não testado. Seguindo por causa do --forcar."
            else
                erro "este instalador é para Ubuntu ou Debian (achei '$id_sistema'). Para tentar mesmo assim, use --forcar."
            fi
            ;;
    esac

    [ -x "/usr/bin/python3" ] || erro "falta o Python 3 em /usr/bin/python3. Instale com: sudo apt-get install -y python3"
    /usr/bin/python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
        || erro "o Python precisa ser 3.10 ou mais novo (este é $(/usr/bin/python3 -V 2>&1))."
    echo "Python: $(/usr/bin/python3 -V 2>&1). Certo."
    command -v systemctl >/dev/null 2>&1 || erro "falta o systemctl (o guardião precisa do systemd)."
}

# 2) Código ------------------------------------------------------------------
copiar_codigo() {
    titulo "Copiando o programa para /opt/guardiao"
    install -d -m 0755 -o root -g root "/opt/guardiao"
    rm -rf -- "/opt/guardiao/guardiao"
    tar -C "$ORIGEM" --exclude='__pycache__' --exclude='*.pyc' -cf - guardiao \
        | tar -C "/opt/guardiao" --no-same-owner -xf -
    cp -- "$ORIGEM/config.exemplo.json" "/opt/guardiao/config.exemplo.json"
    chown -R root:root "/opt/guardiao/guardiao" "/opt/guardiao/config.exemplo.json"
    find "/opt/guardiao/guardiao" -type d -exec chmod 0755 {} +
    find "/opt/guardiao/guardiao" -type f -exec chmod 0644 {} +
    chmod 0644 "/opt/guardiao/config.exemplo.json"
    install -d -m 0755 -o root -g root "/opt/guardiao/regras-yara"
    echo "Programa copiado."
}

# 3) Pastas ------------------------------------------------------------------
criar_pastas() {
    titulo "Criando as pastas de config e de dados"
    install -d -m 0700 -o root -g root "/etc/guardiao"
    install -d -m 0700 -o root -g root "/etc/guardiao/segredos"
    install -d -m 0700 -o root -g root "/var/lib/guardiao"
    install -d -m 0700 -o root -g root "/var/lib/guardiao/pedidos"
    install -d -m 0700 -o root -g root "/var/lib/guardiao/quarentena"
    install -d -m 0700 -o root -g root "/var/lib/guardiao/evidencias"
    echo "Pastas prontas (só o root entra nelas)."
}

# 4) Config ------------------------------------------------------------------
ip_da_sessao() {
    # IP de onde você está conectado por SSH agora (vazio se não houver).
    local ip=""
    if [ -n "${SSH_CONNECTION:-}" ]; then
        ip="${SSH_CONNECTION%% *}"
    elif command -v who >/dev/null 2>&1; then
        ip="$(who -m --ips 2>/dev/null | awk 'NF >= 5 {print $NF}' | tr -d '()' || true)"
    fi
    printf '%s' "$ip"
}

gerar_config() {
    titulo "Configuração"
    if [ -e "$CONFIG" ]; then
        echo "Já existe $CONFIG. Mantido como está."
        return 0
    fi
    local ip
    local argumentos=(--saida "$CONFIG" --codigo "/opt/guardiao")
    ip="$(ip_da_sessao)"
    if [ -n "$ip" ]; then
        echo "Você parece estar conectado a partir do IP: $ip"
        echo "Esse IP vira 'administrador': o guardião nunca o bloqueia."
        if perguntar "Esse IP é seu (de casa ou do escritório)?"; then
            argumentos+=(--admin-ip "$ip")
        fi
    else
        echo "Não consegui ver o IP da sua conexão. Você poderá preencher depois."
    fi
    /usr/bin/python3 -E -s -B "$INSTALACAO/gerar_config.py" "${argumentos[@]}" \
        || erro "não consegui gerar o config. Nada foi gravado em $CONFIG."
}

# 5) Unidades ----------------------------------------------------------------
instalar_unidades() {
    titulo "Instalando os serviços do systemd"
    local unidade
    for unidade in guardiao.service guardiao-falha.service guardiao-noturno.service guardiao-noturno.timer; do
        install -m 0644 -o root -g root "$INSTALACAO/$unidade" "/etc/systemd/system/$unidade"
    done
    gerar_dropin_uploads
    systemctl daemon-reload
    echo "Serviços instalados."
}

gerar_dropin_uploads() {
    local pastas
    pastas="$(/usr/bin/python3 -c '
import json, sys
c = json.load(open(sys.argv[1], encoding="utf-8"))
for p in c.get("web", {}).get("pastas_upload", []):
    if " " in p or "\n" in p:
        print("AVISO: pasta com espaço fica de fora do serviço: " + repr(p), file=sys.stderr)
        continue
    print(p)
' "$CONFIG")" || { aviso "não consegui ler as pastas de upload do config."; pastas=""; }

    if [ -z "$pastas" ]; then
        rm -f -- "/etc/systemd/system/guardiao.service.d/uploads.conf"
        echo "Nenhuma pasta de upload no config: sem drop-in de uploads."
        return 0
    fi
    install -d -m 0755 -o root -g root "/etc/systemd/system/guardiao.service.d"
    {
        echo "# Gerado pelo instalar.sh: pastas de upload onde o guardião pode pôr arquivo em quarentena."
        echo "# O '-' na frente faz o serviço subir mesmo se a pasta sumir."
        echo "[Service]"
        while IFS= read -r pasta; do
            [ -n "$pasta" ] && echo "ReadWritePaths=-$pasta"
        done <<< "$pastas"
    } > "/etc/systemd/system/guardiao.service.d/uploads.conf"
    chmod 0644 "/etc/systemd/system/guardiao.service.d/uploads.conf"
    echo "Drop-in de uploads criado."
}

# 6) Ollama ------------------------------------------------------------------
existe_unidade() {
    systemctl list-unit-files --no-legend "$1" 2>/dev/null | grep -q "^$1"
}

configurar_ollama() {
    titulo "Ollama (o cérebro opcional)"
    if ! existe_unidade "ollama.service"; then
        echo "O Ollama não está instalado. Tudo bem: o guardião funciona sem ele,"
        echo "só com as regras fixas."
        echo "Se quiser instalar depois, siga as instruções oficiais em:"
        echo "  https://ollama.com/download/linux"
        echo "e rode este instalador de novo para aplicar os ajustes de segurança."
        return 0
    fi
    echo "O Ollama está instalado. O ajuste do guardião muda o seguinte:"
    echo "  - o Ollama só atende dentro do servidor (127.0.0.1:11434);"
    echo "  - responde uma pergunta por vez e mantém só um modelo na memória;"
    echo "  - desliga os recursos de nuvem;"
    echo "  - usa no máximo 2 núcleos do processador."
    echo "Para isso o Ollama será reiniciado (leva alguns segundos)."
    if perguntar "Aplicar o ajuste no Ollama?"; then
        install -d -m 0755 -o root -g root "/etc/systemd/system/ollama.service.d"
        install -m 0644 -o root -g root "$INSTALACAO/ollama-guardiao.conf" \
            "/etc/systemd/system/ollama.service.d/guardiao.conf"
        systemctl daemon-reload
        systemctl restart ollama.service || aviso "o Ollama não reiniciou. Veja: sudo systemctl status ollama"
        echo "Ajuste aplicado."
    else
        echo "Ajuste do Ollama não aplicado."
    fi
}

# 7) Kit de ferramentas ------------------------------------------------------
instalar_kit() {
    titulo "Kit de ferramentas (do repositório oficial da distribuição)"
    local pacote escolhidos=()
    local -A explicacao=(
        [auditd]="registra quem mexe em arquivos importantes (o guardião usa para as iscas)"
        [lynis]="faz uma auditoria completa de segurança à noite"
        [ssh-audit]="confere se o SSH usa criptografia forte"
        [needrestart]="mostra serviços que precisam reiniciar depois de atualizar"
    )
    if [ "$KIT" = "nenhum" ]; then
        echo "Kit não instalado (--sem-kit)."
    else
        for pacote in auditd lynis ssh-audit needrestart; do
            if dpkg -s "$pacote" >/dev/null 2>&1; then
                echo "$pacote: já instalado."
                continue
            fi
            if [ "$KIT" = "todos" ] || perguntar "Instalar $pacote (${explicacao[$pacote]})?"; then
                escolhidos+=("$pacote")
            fi
        done
        if [ "${#escolhidos[@]}" -gt 0 ]; then
            DEBIAN_FRONTEND=noninteractive apt-get update || aviso "apt-get update falhou; tentando instalar mesmo assim."
            for pacote in "${escolhidos[@]}"; do
                DEBIAN_FRONTEND=noninteractive apt-get install -y "$pacote" \
                    || aviso "não consegui instalar $pacote. O guardião segue sem ele."
            done
        fi
    fi
    echo
    echo "CrowdSec, wp-cli e YARA-X não são instalados por este script."
    echo "Se você instalar algum deles pelas instruções oficiais de cada um,"
    echo "o guardião reconhece sozinho."
}

# 8) auditd ------------------------------------------------------------------
instalar_regras_auditd() {
    titulo "Regras do auditd"
    if ! command -v augenrules >/dev/null 2>&1 || [ ! -d "/etc/audit/rules.d" ]; then
        echo "auditd não está instalado: regras não instaladas."
        return 0
    fi
    /usr/bin/python3 -E -s -B - "$CONFIG" "$INSTALACAO/guardiao.rules" "/etc/audit/rules.d/guardiao.rules" <<'PY'
import json, os, pwd, sys

config, origem, destino = sys.argv[1:4]
c = json.load(open(config, encoding="utf-8"))

def ok(caminho):
    if not caminho.startswith("/") or any(ch.isspace() for ch in caminho):
        print(f"AVISO: caminho fora do padrão, ignorado nas regras: {caminho!r}", file=sys.stderr)
        return False
    return True

excecoes = [e for e in c.get("iscas", {}).get("excecoes", []) if ok(e)]
iscas = []
for arquivo in c.get("iscas", {}).get("arquivos", []):
    if ok(arquivo):
        fora = "".join(f" -F exe!={e}" for e in excecoes)
        iscas.append(f"-a always,exit -F path={arquivo} -F perm=r{fora} -k guardiao_isca")
web = []
for nome in c.get("web", {}).get("usuarios_web", []):
    try:
        uid = pwd.getpwnam(nome).pw_uid
    except KeyError:
        print(f"AVISO: a conta {nome} não existe; sem regra para ela.", file=sys.stderr)
        continue
    for arch in ("b64", "b32"):
        web.append(f"-a always,exit -F arch={arch} -S execve -F uid={uid} -k guardiao_exec_web")

saida = []
for linha in open(origem, encoding="utf-8").read().splitlines():
    saida.append(linha)
    if linha.strip() == "# ISCAS":
        saida.extend(iscas)
    elif linha.strip() == "# USUARIOS_WEB":
        saida.extend(web)
temporario = destino + ".novo"
with open(temporario, "w", encoding="utf-8") as f:
    f.write("\n".join(saida) + "\n")
os.chmod(temporario, 0o640)
os.replace(temporario, destino)
print(f"Regras gravadas: {len(iscas)} isca(s), {len(web)} linha(s) de usuários web.")
PY
    if augenrules --load; then
        echo "Regras do auditd carregadas."
    else
        aviso "o auditd não aceitou recarregar as regras agora. Veja: sudo augenrules --load"
    fi
}

# 9) Ligar -------------------------------------------------------------------
criar_atalho() {
    cat > "/usr/local/sbin/guardiao" <<'ATALHO'
#!/bin/sh
cd /opt/guardiao || exit 1
exec /usr/bin/python3 -E -s -B -m guardiao --config /etc/guardiao/config.json "$@"
ATALHO
    chown root:root "/usr/local/sbin/guardiao"
    chmod 0755 "/usr/local/sbin/guardiao"
    echo "Atalho criado: agora basta digitar 'sudo guardiao status'."
}

ligar_servicos() {
    titulo "Ligando o guardião"
    # Sem "set -e" aqui: se algo falhar, o aviso aparece e os próximos passos também.
    systemctl enable guardiao.service guardiao-noturno.timer || aviso "não consegui habilitar os serviços. Veja: sudo systemctl status guardiao"
    systemctl start guardiao-noturno.timer || aviso "a agenda noturna não ligou. Veja: sudo systemctl status guardiao-noturno.timer"
    # restart serve também para reinstalação: o serviço volta com o código novo.
    systemctl restart guardiao.service || aviso "o serviço não ligou. Veja: sudo journalctl -u guardiao -n 50"
    systemctl --no-pager status guardiao 2>&1 | head -n 12 || true
}

# 10) Próximos passos --------------------------------------------------------
proximos_passos() {
    titulo "Pronto. Próximos passos"
    cat <<'TEXTO'
O guardião está rodando no modo "observar": ele só avisa o que faria.
O comando do dono é "sudo guardiao ..." (atalho para
"cd /opt/guardiao && sudo python3 -m guardiao ...").

1. Instalação: feita.
2. Ligue o Telegram e teste o aviso:
     sudo guardiao configurar-telegram
     sudo guardiao testar-alerta
3. Veja o checklist e corrija o que for crítico:
     sudo guardiao checklist
4. Crie a linha de base (o "normal" do servidor), revise e aprove:
     sudo guardiao linha-de-base criar
     sudo guardiao linha-de-base mostrar
     sudo guardiao linha-de-base aprovar
5. Meça o modelo do Ollama (se você usa o Ollama):
     sudo guardiao avaliar-modelo
6. Deixe sete dias em "observar", lendo os avisos "faria":
     sudo guardiao eventos
7. Teste a entrada de emergência pelo console do provedor (painel da VPS).
   Em emergência, lá dentro: sudo guardiao soltar-tudo
8. Faça o ensaio e ligue a proteção:
     sudo guardiao ensaio --confirmar
     sudo guardiao modo proteger

Situação a qualquer hora: sudo guardiao status
Config: /etc/guardiao/config.json   Dados: /var/lib/guardiao
TEXTO
}

main() {
    ler_opcoes "$@"
    conferir_sistema
    copiar_codigo
    criar_pastas
    gerar_config
    instalar_unidades
    configurar_ollama
    instalar_kit
    instalar_regras_auditd
    criar_atalho
    ligar_servicos
    proximos_passos
}

main "$@"
