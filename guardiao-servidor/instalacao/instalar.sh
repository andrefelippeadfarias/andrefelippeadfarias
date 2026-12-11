#!/usr/bin/env bash
# Instalador do Guardião do Servidor (Ubuntu/Debian).
# Uso: sudo ./instalacao/instalar.sh [--sim] [--kit | --sem-kit] [--com-painel] [--forcar] [--regras] [--ajuda]
# Rodar de novo atualiza o código e as unidades e reinicia o serviço,
# sem tocar no config, nos segredos nem nos dados.
set -euo pipefail

ORIGEM="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALACAO="$ORIGEM/instalacao"
CONFIG="/etc/guardiao/config.json"

SIM=0
KIT="perguntar"
FORCAR=0
REGRAS=0
COM_PAINEL=0

ajuda() {
    cat <<'TEXTO'
Instalador do Guardião do Servidor.

Uso: sudo ./instalacao/instalar.sh [opções]

  --sim      não pergunta nada; responde "sim" a tudo (menos à conta de túnel do SSH)
  --kit      instala todas as ferramentas do kit (auditd, lynis, ssh-audit, needrestart)
  --sem-kit  não instala nenhuma ferramenta do kit
  --com-painel  instala o painel no navegador sem perguntar (as outras perguntas continuam)
  --forcar   instala mesmo se o sistema não for Ubuntu nem Debian
  --regras   só carrega as regras do auditd (iscas novas) e reinicia o guardião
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
            --regras) REGRAS=1 ;;
            --com-painel) COM_PAINEL=1 ;;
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
    # Conferência antes de qualquer rm: rodando de dentro de /opt/guardiao, apagar a cópia
    # apagaria a própria origem.
    if [ "$ORIGEM" = "/opt/guardiao" ]; then
        echo "Rodando a partir de /opt/guardiao: o programa já está no lugar. Para atualizar, rode o instalador do pacote novo."
        return 0
    fi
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
    # A pasta instalacao/ vai junto: "sudo /opt/guardiao/instalacao/instalar.sh --regras" precisa dela.
    rm -rf -- "/opt/guardiao/instalacao"
    tar -C "$ORIGEM" --exclude='__pycache__' --exclude='*.pyc' -cf - instalacao \
        | tar -C "/opt/guardiao" --no-same-owner -xf -
    chown -R root:root "/opt/guardiao/instalacao"
    find "/opt/guardiao/instalacao" -type d -exec chmod 0755 {} +
    find "/opt/guardiao/instalacao" -type f -exec chmod 0644 {} +
    find "/opt/guardiao/instalacao" -type f -name '*.sh' -exec chmod 0755 {} +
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

# 5b) Painel no navegador (opcional) -----------------------------------------
PAINEL_CONTA="guardiao-painel"
PAINEL_DADOS="/var/lib/guardiao-painel"
PAINEL_MONTAGEM_RESERVA='run-guardiao\x2dpainel.mount'
TUNEL_CONTA="painel-tunel"
TUNEL_CHAVE="/root/guardiao-painel-chave"
TUNEL_SSHD="/etc/ssh/sshd_config.d/60-guardiao-painel.conf"

nome_da_montagem() {
    # Nome da unidade de montagem de /run/guardiao-painel (o hífen vira \x2d).
    local nome=""
    if command -v systemd-escape >/dev/null 2>&1; then
        nome="$(systemd-escape -p --suffix=mount /run/guardiao-painel 2>/dev/null || true)"
    fi
    [ -n "$nome" ] || nome="$PAINEL_MONTAGEM_RESERVA"
    printf '%s' "$nome"
}

porta_do_painel() {
    # painel.porta do config (8787 se faltar ou estiver fora do padrão).
    /usr/bin/python3 -E -s -B - "$CONFIG" <<'PORTA' 2>/dev/null || printf '8787'
import json, sys
try:
    porta = json.load(open(sys.argv[1], encoding="utf-8")).get("painel", {}).get("porta", 8787)
except (OSError, ValueError, AttributeError):
    porta = 8787
print(porta if isinstance(porta, int) and not isinstance(porta, bool) and 1024 <= porta <= 65535 else 8787, end="")
PORTA
}

ligar_painel_no_config() {
    # Muda só painel.ligado para true. Confere com o validador do guardião antes de gravar.
    /usr/bin/python3 -E -s -B - "$CONFIG" "/opt/guardiao" <<'PAINEL_CONFIG'
import json, os, sys

caminho, codigo = sys.argv[1], sys.argv[2]
sys.path.insert(0, codigo)
from guardiao import config as modulo

with open(caminho, encoding="utf-8") as f:
    dados = json.load(f)
if not isinstance(dados, dict):
    print("AVISO: o config não é um objeto JSON. Nada foi gravado.", file=sys.stderr)
    sys.exit(1)
if not isinstance(dados.get("painel"), dict):
    # Config de uma instalação anterior, sem a seção do painel: entra com os padrões.
    dados["painel"] = json.loads(json.dumps(modulo.padrao()["painel"]))
dados["painel"]["ligado"] = True
try:
    modulo.validar(dados)
except modulo.ConfigInvalida as e:
    print(f"AVISO: o config não passou na conferência. Nada foi gravado. {e}", file=sys.stderr)
    sys.exit(1)
pasta = os.path.dirname(caminho) or "."
temporario = os.path.join(pasta, ".config.json.painel")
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
print("Painel ligado no config (painel.ligado = true).")
PAINEL_CONFIG
}

instalar_painel() {
    titulo "Painel no navegador (opcional)"
    echo "O painel mostra no navegador tudo o que o guardião vigia, com dados ao vivo."
    echo "Ele roda com uma conta própria, sem poderes, e só escuta dentro do servidor (127.0.0.1)."
    echo "O que afrouxa a proteção só vale depois da sua confirmação pelo Telegram ou pelo terminal."
    if [ "$COM_PAINEL" -eq 1 ]; then
        echo "Instalar o painel no navegador? [s/N] s (--com-painel)"
    elif ! perguntar "Instalar o painel no navegador?"; then
        echo "Painel não instalado. Dá para instalar depois rodando este instalador de novo."
        return 0
    fi

    echo "1) Conta do sistema '$PAINEL_CONTA': sem senha, sem login e sem pasta pessoal."
    if id -u "$PAINEL_CONTA" >/dev/null 2>&1; then
        echo "   A conta já existe. Mantida."
    elif getent group "$PAINEL_CONTA" >/dev/null 2>&1; then
        useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin \
            --gid "$PAINEL_CONTA" "$PAINEL_CONTA" || erro "não consegui criar a conta $PAINEL_CONTA."
    else
        useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin \
            --user-group "$PAINEL_CONTA" || erro "não consegui criar a conta $PAINEL_CONTA."
    fi
    local gid
    gid="$(getent group "$PAINEL_CONTA" | cut -d: -f3)"
    case "$gid" in
        ''|*[!0-9]*) erro "não achei o número do grupo $PAINEL_CONTA." ;;
    esac

    echo "2) Pasta $PAINEL_DADOS: guarda o resumo da senha do painel (o painel só lê)."
    install -d -m 0750 -o root -g "$PAINEL_CONTA" "$PAINEL_DADOS"

    echo "3) Serviços do painel: a montagem de 24 MB, as pastas da troca, o painel e o ajuste do vigia."
    local montagem
    montagem="$(nome_da_montagem)"
    sed "s/@GID@/$gid/g" "$INSTALACAO/run-guardiao-painel.mount.modelo" > "/etc/systemd/system/$montagem"
    chown root:root "/etc/systemd/system/$montagem"
    chmod 0644 "/etc/systemd/system/$montagem"
    install -m 0644 -o root -g root "$INSTALACAO/guardiao-painel-pastas.service" \
        "/etc/systemd/system/guardiao-painel-pastas.service"
    install -m 0644 -o root -g root "$INSTALACAO/guardiao-painel.service" "/etc/systemd/system/guardiao-painel.service"
    install -d -m 0755 -o root -g root "/etc/systemd/system/guardiao.service.d"
    install -m 0644 -o root -g root "$INSTALACAO/guardiao-painel-vigia.conf" \
        "/etc/systemd/system/guardiao.service.d/painel.conf"

    echo "4) Config: liga painel.ligado (o resto do config fica como está)."
    ligar_painel_no_config || aviso "não liguei o painel no config. Confira com: sudo guardiao diagnostico"

    echo "5) Liga a montagem, as pastas e o painel."
    systemctl daemon-reload
    systemctl enable --now "$montagem" || aviso "a montagem não ligou. Veja: sudo systemctl status '$montagem'"
    systemctl enable --now guardiao-painel-pastas.service \
        || aviso "as pastas do painel não foram criadas. Veja: sudo systemctl status guardiao-painel-pastas"
    systemctl enable --now guardiao-painel.service \
        || aviso "o painel não ligou. Veja: sudo journalctl -u guardiao-painel -n 50"
    # O guardião pega o drop-in e o config novos na etapa "Ligando o guardião" (restart).
    if systemctl is-active --quiet guardiao.service; then
        echo "   O guardião já estava rodando: ele reinicia logo adiante para ler o ajuste novo."
    fi

    echo
    echo "Defina a senha do painel: sudo guardiao painel-senha"
    echo "Para abrir: veja docs/painel-acesso.md"
    criar_tunel_do_painel
}

perguntar_sem_atalho() {
    # Como perguntar, mas o --sim não responde por você: esta pergunta mexe no SSH.
    local resposta
    read -r -p "$1 [s/N] " resposta || resposta=""
    case "$resposta" in
        s|S|sim|Sim|SIM|y|Y) return 0 ;;
        *) return 1 ;;
    esac
}

criar_tunel_do_painel() {
    local porta
    porta="$(porta_do_painel)"
    echo
    echo "A conta de túnel deixa você abrir o painel do seu computador sem abrir porta nenhuma."
    echo "Ela não tem senha nem terminal: com a chave dela só se chega a 127.0.0.1:$porta (a tela de senha)."
    if ! perguntar_sem_atalho "Criar a conta de túnel SSH só para o painel (painel-tunel)?"; then
        echo "Conta de túnel não criada. O guia docs/painel-acesso.md mostra outros caminhos."
        return 0
    fi

    # Antes de criar conta, chave ou arquivo: o SSH precisa ler a pasta sshd_config.d.
    local inclui='^[[:space:]]*include[[:space:]]+(/etc/ssh/)?sshd_config\.d/\*(\.conf)?([[:space:]]|$)'
    if ! grep -Eiqs "$inclui" /etc/ssh/sshd_config; then
        echo "O seu /etc/ssh/sshd_config não tem a linha 'Include /etc/ssh/sshd_config.d/*.conf',"
        echo "então a regra do túnel não valeria. Pulei o túnel: nenhuma conta nem chave foi criada."
        return 0
    fi

    echo "Criando a conta '$TUNEL_CONTA' (sem senha, sem terminal)."
    if ! id -u "$TUNEL_CONTA" >/dev/null 2>&1; then
        useradd --create-home --shell /usr/sbin/nologin "$TUNEL_CONTA" \
            || { aviso "não consegui criar a conta $TUNEL_CONTA. Seguindo sem túnel."; return 0; }
    fi
    passwd -l "$TUNEL_CONTA" >/dev/null || aviso "não consegui travar a senha de $TUNEL_CONTA."

    echo "Gerando a chave do túnel em $TUNEL_CHAVE (só se ainda não existe)."
    if [ ! -e "$TUNEL_CHAVE" ]; then
        ssh-keygen -q -t ed25519 -N "" -C painel-tunel -f "$TUNEL_CHAVE" \
            || { aviso "não consegui gerar a chave. Seguindo sem túnel."; return 0; }
    fi
    [ -r "$TUNEL_CHAVE.pub" ] || { aviso "falta a chave pública $TUNEL_CHAVE.pub. Seguindo sem túnel."; return 0; }

    echo "Autorizando a chave: ela só pode encaminhar para 127.0.0.1:$porta."
    local casa
    casa="$(getent passwd "$TUNEL_CONTA" | cut -d: -f6)"
    case "$casa" in
        /home/*) ;;
        *) aviso "pasta pessoal de $TUNEL_CONTA fora do padrão ($casa). Seguindo sem túnel."; return 0 ;;
    esac
    install -d -m 0700 -o "$TUNEL_CONTA" -g "$TUNEL_CONTA" "$casa/.ssh"
    printf 'restrict,port-forwarding,permitopen="127.0.0.1:%s" %s\n' "$porta" "$(cat "$TUNEL_CHAVE.pub")" \
        > "$casa/.ssh/authorized_keys"
    chown "$TUNEL_CONTA:$TUNEL_CONTA" "$casa/.ssh/authorized_keys"
    chmod 0600 "$casa/.ssh/authorized_keys"

    echo "Gravando a regra do SSH em $TUNEL_SSHD e conferindo com 'sshd -t'."
    install -d -m 0755 -o root -g root "/etc/ssh/sshd_config.d"
    sed "s/@PORTA@/$porta/g" > "$TUNEL_SSHD" <<'SSHD'
# Gerado pelo instalar.sh do Guardião: a conta painel-tunel só encaminha para o painel.
Match User painel-tunel
    AllowTcpForwarding local
    PermitOpen 127.0.0.1:@PORTA@
    PermitTTY no
    X11Forwarding no
    AllowAgentForwarding no
    ForceCommand /bin/false
    AuthenticationMethods publickey
    PasswordAuthentication no
# Fecha o bloco: nenhuma regra de outro arquivo cai dentro dele.
Match all
SSHD
    chmod 0644 "$TUNEL_SSHD"
    if sshd -t; then
        systemctl reload ssh 2>/dev/null || systemctl reload sshd \
            || aviso "o SSH não recarregou. Veja: sudo systemctl status ssh"
        echo "Regra do SSH valendo."
    else
        rm -f -- "$TUNEL_SSHD"
        aviso "o SSH recusou a regra (sshd -t). Apaguei o arquivo e o SSH segue como estava. Seguindo sem túnel."
        return 0
    fi

    echo
    echo "Chave particular do túnel: $TUNEL_CHAVE"
    echo "Copie esse arquivo para o seu computador e depois APAGUE do servidor:"
    echo "  sudo shred -u $TUNEL_CHAVE"
    echo "Passo a passo (Windows, Mac e Linux): docs/painel-acesso.md"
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

so_regras() {
    # --regras: depois de "sudo guardiao iscas-ia --confirmar". Não muda mais nada do instalador.
    [ "$(id -u)" -eq 0 ] || erro "rode como root: sudo /opt/guardiao/instalacao/instalar.sh --regras"
    if ! command -v augenrules >/dev/null 2>&1 || [ ! -d "/etc/audit/rules.d" ]; then
        echo "O auditd não está instalado, então as iscas não ficam vigiadas. Instale com: sudo apt install auditd. Depois rode de novo: sudo /opt/guardiao/instalacao/instalar.sh --regras" >&2
        exit 1
    fi
    instalar_regras_auditd
    if command -v systemctl >/dev/null 2>&1; then
        systemctl try-restart guardiao.service || aviso "não consegui reiniciar o guardião"
    fi
    echo "Pronto: regras carregadas."
}

main() {
    ler_opcoes "$@"
    if [ "$REGRAS" -eq 1 ]; then
        so_regras
        exit 0
    fi
    conferir_sistema
    copiar_codigo
    criar_pastas
    gerar_config
    instalar_unidades
    instalar_painel
    configurar_ollama
    instalar_kit
    instalar_regras_auditd
    criar_atalho
    ligar_servicos
    proximos_passos
}

main "$@"
