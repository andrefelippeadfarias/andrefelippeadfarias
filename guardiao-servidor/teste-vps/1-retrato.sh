#!/usr/bin/env bash
# Retrato do servidor ANTES de instalar o Guardião: sistema, serviços, portas, firewall,
# Ollama, Docker, SSH, contas, processos, ferramentas e (opcional) os testes do pacote.
# Não muda nada no servidor: só lê.
# Grava em /root/guardiao-teste/saidas/retrato (ou $GUARDIAO_TESTE/saidas/retrato):
# um arquivo R-xx.txt por item e o quadro RESUMO.txt.
# Uso: sudo bash teste-vps/1-retrato.sh [--sem-testes]
source "$(dirname "${BASH_SOURCE[0]}")/comum.sh"

ajuda() {
    sed -n '2,7p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

SEM_TESTES=0
for opcao in "$@"; do
    case "$opcao" in
        --sem-testes) SEM_TESTES=1 ;;
        --ajuda|-h) ajuda; exit 0 ;;
        *) echo "Opção desconhecida: $opcao" >&2; ajuda; exit 2 ;;
    esac
done

exigir_root
preparar retrato
titulo "Retrato do servidor"
echo "Pasta de destino: $DESTINO"

# Lista os contêineres que citam o Ollama (CITA:) e os que podem alcançar o servidor (PODE:).
# Só nomes, nunca valores de variável.
conteineres() {
    /usr/bin/python3 -I - <<'PY'
import json, subprocess, sys
def rodar(*argv, limite=60):
    return subprocess.run(list(argv), capture_output=True, text=True, timeout=limite).stdout
try:
    ids = rodar("docker", "ps", "-q", limite=20).split()
except Exception as erro:
    print("docker indisponível:", type(erro).__name__)
    sys.exit(0)
if not ids:
    print("nenhum contêiner rodando")
    sys.exit(0)
try:
    dados = json.loads(rodar("docker", "inspect", *ids) or "[]")
except Exception as erro:
    print("docker inspect falhou:", type(erro).__name__)
    sys.exit(0)
for c in dados:
    nome = (c.get("Name") or "").lstrip("/")
    cfg = c.get("Config") or {}
    host = c.get("HostConfig") or {}
    cita, pode = [], []
    for item in cfg.get("Env") or []:
        chave, _, valor = str(item).partition("=")
        if "ollama" in str(item).lower() or "11434" in valor:
            cita.append("variável " + chave)
    for parte in list(cfg.get("Cmd") or []) + list(cfg.get("Entrypoint") or []):
        if "ollama" in str(parte).lower() or "11434" in str(parte):
            cita.append("comando de entrada")
            break
    if "ollama" in str(cfg.get("Image") or "").lower():
        cita.append("imagem")
    for extra in host.get("ExtraHosts") or []:
        if "host-gateway" in str(extra) or "host.docker.internal" in str(extra):
            pode.append("host-gateway")
    if host.get("NetworkMode") == "host":
        pode.append("rede do servidor")
    if cita:
        print("CITA: " + nome + " (" + ", ".join(sorted(set(cita))) + ")")
    if pode:
        print("PODE: " + nome + " (" + ", ".join(sorted(set(pode))) + ")")
print("fim da lista de contêineres")
PY
}

retrato_ollama() {
    echo "--- a) unidade ollama.service (ativa / habilitada) ---"
    systemctl is-active ollama.service 2>&1
    systemctl is-enabled ollama.service 2>&1
    echo "--- b) versão ---"
    if command -v ollama >/dev/null 2>&1; then
        ollama --version 2>&1
    else
        echo "comando ollama ausente"
    fi
    echo "--- c) modelos (ollama list) ---"
    if command -v ollama >/dev/null 2>&1; then
        timeout 20 ollama list 2>&1
    else
        echo "comando ollama ausente"
    fi
    echo "--- d) variáveis OLLAMA_* da unidade (valor só das que não guardam segredo) ---"
    systemctl show ollama.service -p Environment --value 2>&1 | tr ' ' '\n' | grep '^OLLAMA_' \
        | sed -E '/^OLLAMA_(HOST|ORIGINS|NUM_PARALLEL|MAX_LOADED_MODELS|MAX_QUEUE|KEEP_ALIVE|MODELS|NO_CLOUD|CONTEXT_LENGTH|DEBUG|FLASH_ATTENTION|KV_CACHE_TYPE|SCHED_SPREAD|LOAD_TIMEOUT|NOPRUNE|NOHISTORY)=/!s/=.*/=(valor omitido)/'
    echo "--- e) quem escuta na porta 11434 ---"
    ss -H -l -n -t -p 'sport = :11434' 2>&1
    echo "--- f) conexões abertas com a porta 11434 ---"
    ss -H -n -t -p state established '( sport = :11434 or dport = :11434 )' 2>&1
    echo "--- g) contêineres ---"
    conteineres 2>&1
    return 0
}

retrato_cgroups() {
    /usr/bin/python3 -I - <<'PY'
import collections, os
FAMILIA = {"sshd", "sshd-session", "sshd-auth", "cron", "crond", "ollama", "dockerd", "containerd"}
def ler(pid):
    base = "/proc/" + pid
    cgroup, uid, euid, ppid = "", "?", "?", "?"
    for linha in open(base + "/cgroup", encoding="utf-8", errors="replace"):
        partes = linha.rstrip("\n").split(":", 2)
        if len(partes) == 3 and (partes[0] == "0" or not cgroup):
            cgroup = partes[2]
    for linha in open(base + "/status", encoding="utf-8", errors="replace"):
        if linha.startswith("PPid:"):
            ppid = linha.split()[1]
        elif linha.startswith("Uid:"):
            uid, euid = linha.split()[1:3]
    try:
        exe = os.readlink(base + "/exe")
    except OSError:
        exe = "(sem exe)"
    return {"pid": pid, "ppid": ppid, "uid": uid, "euid": euid, "exe": exe, "cgroup": cgroup}
procs = {}
for pid in os.listdir("/proc"):
    if pid.isdigit():
        try:
            procs[pid] = ler(pid)
        except OSError:
            continue
print("== contagem por cgroup, uid e executável ==")
grupos = collections.Counter((p["cgroup"], p["uid"], p["exe"]) for p in procs.values())
for (cgroup, uid, exe), n in sorted(grupos.items()):
    print(f"{n:4d}  uid={uid:<6} {exe:<48} {cgroup}")
print()
print("== SSH, cron, Ollama e Docker: processo, pai e filhos ==")
for p in sorted(procs.values(), key=lambda x: int(x["pid"])):
    if os.path.basename(p["exe"].split(" ")[0]) in FAMILIA:
        print(f"pid={p['pid']} ppid={p['ppid']} uid={p['uid']} euid={p['euid']} exe={p['exe']} cgroup={p['cgroup']}")
        for f in sorted(procs.values(), key=lambda x: int(x["pid"])):
            if f["ppid"] == p["pid"]:
                print(f"    filho: pid={f['pid']} uid={f['uid']} euid={f['euid']} exe={f['exe']} cgroup={f['cgroup']}")
PY
}

export -f conteineres retrato_ollama retrato_cgroups

registrar R-01 "Sistema operacional" cat /etc/os-release
registrar R-02 "Kernel" uname -a
registrar_sh R-03 "Python" '/usr/bin/python3 --version; command -v python3; python3 --version'
registrar R-04 "Memória" free -m
registrar_sh R-05 "Disco" 'df -hT -x tmpfs -x devtmpfs -x overlay; echo; df -h /root /opt /var/lib /tmp'
registrar_sh R-06 "Processadores e carga" 'nproc; uptime; cat /proc/loadavg'
registrar_sh R-07 "systemd e virtualização" 'systemctl --version | head -n 2; systemctl is-system-running; systemd-detect-virt'
registrar R-08 "Serviços rodando" systemctl list-units --type=service --state=running --no-pager --no-legend
registrar R-09 "Unidades com falha" systemctl --failed --no-pager --no-legend
registrar R-10 "Agendamentos do systemd" systemctl list-timers --all --no-pager
registrar R-11 "Portas escutando" ss -H -l -n -t -u -p -e
registrar R-12 "ufw" ufw status verbose
registrar R-13 "nftables" nft list ruleset
registrar_sh R-14 "iptables" 'iptables-save; echo "--- ip6tables ---"; ip6tables-save'
registrar R-15 "Ollama" bash -c retrato_ollama
registrar_sh R-16 "Docker" 'docker version --format "{{.Server.Version}}"; docker ps --format "{{.ID}} {{.Image}} {{.Names}} {{.Status}} {{.Ports}}"; echo "--- redes ---"; docker network ls'
registrar_sh R-17 "SSH efetivo" 'sshd -T; echo "--- unidades ---"; systemctl is-active ssh.service sshd.service ssh.socket'
registrar_sh R-18 "fail2ban e CrowdSec" 'systemctl is-active fail2ban crowdsec; echo "--- fail2ban ---"; fail2ban-client status; echo "--- crowdsec ---"; cscli version'
registrar_sh R-19 "Web" 'systemctl list-units --type=service --state=running --no-pager --no-legend | grep -E -i "nginx|apache|httpd|php|litespeed|caddy"; echo "--- pastas ---"; ls -d /var/www/*/ /home/*/public_html /home/*/htdocs 2>/dev/null; echo "--- wp-config ---"; find /var/www /home /srv -maxdepth 5 -name wp-config.php 2>/dev/null | head -n 50'
registrar_sh R-20 "Contas" 'awk -F: '"'"'$7 !~ /(nologin|false)$/ { print $1 ":" $3 ":" $7 }'"'"' /etc/passwd; echo "--- grupos ---"; getent group sudo admin wheel docker'
registrar_sh R-21 "Sessões" 'who -a; echo "--- loginctl ---"; loginctl list-sessions --no-pager'
registrar R-22 "Grupos de controle (cgroup) dos processos" bash -c retrato_cgroups
registrar_sh R-23 "Agentes do provedor" 'systemctl list-units --all --no-pager --no-legend | grep -E -i "hostinger|monarx|qemu-guest|cloud-init|imunify|bitninja"; echo "--- pacotes ---"; dpkg -l | grep -E -i "hostinger|monarx|qemu-guest-agent|cloud-init|imunify|bitninja"'
registrar_sh R-24 "Ferramentas" 'for f in nft iptables-save ufw unshare setpriv timeout curl tar sha256sum journalctl auditctl ausearch augenrules lynis ssh-audit needrestart cscli fail2ban-client wp yr docker redis-cli psql mysql restic borg aa-status ollama; do echo "$f: $(command -v "$f" || echo ausente)"; done; echo "--- versões ---"; nft --version; unshare --version; tar --version | head -n 1'
registrar_sh R-25 "Travas do kernel e montagem das pastas temporárias" 'sysctl kernel.unprivileged_userns_clone kernel.apparmor_restrict_unprivileged_userns user.max_user_namespaces kernel.yama.ptrace_scope 2>&1; echo "--- /tmp ---"; findmnt -no OPTIONS -T /tmp; echo "--- /dev/shm ---"; findmnt -no OPTIONS -T /dev/shm'
registrar_sh R-26 "Registro do sistema (journald)" 'journalctl --disk-usage; echo "--- campos das últimas entradas do SSH (sem a mensagem) ---"; journalctl -o json --no-pager -n 5 -u ssh.service -u sshd.service --output-fields=_SYSTEMD_UNIT,_EXE,_UID,_COMM,SYSLOG_IDENTIFIER'
registrar_sh R-27 "Relógio" 'date; timedatectl show'
registrar_sh R-28 "Atualizações pendentes (só a contagem)" 'apt list --upgradable 2>/dev/null | grep -c /'

if [ "$SEM_TESTES" -eq 0 ]; then
    echo "Rodando os testes automáticos do pacote: leva de 1 a 5 minutos."
    (
        cd "$PACOTE" || exit 1
        LIMITE=1500 registrar R-30 "Testes automáticos do pacote" nice -n 19 /usr/bin/python3 -B -m unittest discover -s tests -t .
    )
fi

# ---------- Resumo para decisão ----------
resumo() {
    local id="" versao="" suportado=1 py="" py_ok=1 estado n linha

    echo "RESUMO PARA DECISÃO"

    if [ -r /etc/os-release ]; then
        id="$(. /etc/os-release 2>/dev/null; echo "${ID:-}")"
        versao="$(. /etc/os-release 2>/dev/null; echo "${VERSION_ID:-}")"
    fi
    if [ "$id" = "ubuntu" ] || [ "$id" = "debian" ]; then
        echo "Sistema: $id $versao (suportado)"
    else
        suportado=0
        echo "Sistema: ${id:-desconhecido} $versao (NÃO SUPORTADO: precisa ser Ubuntu ou Debian)"
    fi

    if [ -x /usr/bin/python3 ]; then
        py="$(/usr/bin/python3 -I -c 'import platform; print(platform.python_version())' 2>/dev/null)"
        if /usr/bin/python3 -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
            echo "Python: $py (ok)"
        else
            py_ok=0
            echo "Python: $py (PEQUENO DEMAIS: precisa 3.10 ou mais novo)"
        fi
    else
        py_ok=0
        echo "Python: - (ausente)"
    fi

    if [ -d /run/systemd/system ]; then echo "systemd: presente"; else echo "systemd: AUSENTE"; fi
    if tem nft; then echo "nft: presente"; else echo "nft: ausente"; fi

    if tem ufw; then
        if timeout 20 ufw status 2>/dev/null | grep -q '^Status: active'; then
            echo "ufw: ativo"
        else
            echo "ufw: inativo"
        fi
    else
        echo "ufw: ausente"
    fi

    if tem docker; then
        if n="$(timeout 20 docker ps -q 2>/dev/null)"; then
            echo "Docker: $(printf '%s' "$n" | grep -c .) contêineres rodando"
        else
            echo "Docker: instalado mas sem resposta"
        fi
    else
        echo "Docker: ausente"
    fi

    local f2b="inativo" cs="inativo"
    if tem systemctl; then
        timeout 10 systemctl is-active --quiet fail2ban 2>/dev/null && f2b="ativo"
        timeout 10 systemctl is-active --quiet crowdsec 2>/dev/null && cs="ativo"
    fi
    echo "fail2ban: $f2b   crowdsec: $cs"

    if tem augenrules && [ -d /etc/audit/rules.d ]; then
        echo "auditd: instalado (o instalador vai gravar /etc/audit/rules.d/guardiao.rules)"
    else
        echo "auditd: ausente"
    fi

    estado="ausente"
    if tem systemctl; then
        if timeout 10 systemctl is-active --quiet ollama.service 2>/dev/null; then
            estado="ativo"
        elif timeout 10 systemctl cat ollama.service >/dev/null 2>&1; then
            estado="inativo"
        fi
    fi
    local fora=0 lista cita pode
    if tem ss; then
        fora="$(timeout 20 ss -H -n -t state established '( sport = :11434 )' 2>/dev/null \
            | awk '{ r = $NF } r !~ /^127\./ && r !~ /^\[::1\]/ && r !~ /^\[::ffff:127\./ { n++ } END { print n + 0 }')"
    fi
    lista="$(timeout 120 bash -c conteineres 2>/dev/null)"
    cita="$(printf '%s\n' "$lista" | sed -n 's/^CITA: \([^ ]*\).*/\1/p' | paste -sd, - | sed 's/,/, /g')"
    pode="$(printf '%s\n' "$lista" | sed -n 's/^PODE: \([^ ]*\).*/\1/p' | paste -sd, - | sed 's/,/, /g')"
    echo "Ollama: serviço $estado; conexões de fora na porta 11434: ${fora:-0}; contêineres que citam o Ollama: ${cita:-nenhum}; contêineres que podem alcançar o servidor: ${pode:-nenhum}"

    if findmnt -no OPTIONS -T /tmp 2>/dev/null | tr ',' '\n' | grep -qx noexec; then
        echo "Pastas temporárias: /tmp NÃO deixa executar (noexec)"
    else
        echo "Pastas temporárias: /tmp deixa executar"
    fi

    echo "Memória disponível: $(free -m 2>/dev/null | awk '/^Mem:/ { print $7 }') MB"

    if [ "$SEM_TESTES" -eq 1 ]; then
        echo "Testes: pulados (--sem-testes)"
    else
        local ran res
        ran="$(grep '^Ran ' "$DESTINO/R-30.txt" 2>/dev/null | tail -n 1)"
        res="$(sed '/^# código/,$d' "$DESTINO/R-30.txt" 2>/dev/null | grep -v '^[[:space:]]*$' | tail -n 1)"
        case "$res" in
            OK*|FAILED*) ;;
            *) res="sem resultado" ;;
        esac
        echo "Testes: ${ran:-sem linha Ran} / $res"
    fi

    if [ "$suportado" -eq 0 ] || [ "$py_ok" -eq 0 ]; then
        echo "PARE: o Guardião não instala neste servidor."
    fi
    echo "Retrato concluído"
}

echo
resumo | tee "$DESTINO/RESUMO.txt"
exit 0
