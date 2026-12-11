#!/usr/bin/env python3
"""Gera o config.json do Guardião para ESTE servidor, a partir de config.exemplo.json.

Uso:
    python3 instalacao/gerar_config.py --saida /etc/guardiao/config.json [--admin-ip IP] [--raiz /]
                                       [--codigo PASTA_DO_PROJETO]

- Nunca sobrescreve um arquivo que já existe (sai com 0 dizendo que manteve).
- Só registra IP de administrador quando recebe --admin-ip. Nunca lê o IP da sessão SSH por conta própria.
- Grava com permissão 0600 (só o root lê).
- Valida o resultado com guardiao/config.py antes de gravar; se não validar, mostra o erro e sai com 1.

Só biblioteca padrão. Este arquivo não faz parte do pacote guardiao. As funções de detecção são
puras: recebem a raiz do sistema de arquivos (ou o texto de um comando) e devolvem o que acharam.
"""

from __future__ import annotations

import argparse
import copy
import ipaddress
import json
import os
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PROJETO = AQUI.parent

PASTAS_BINARIOS = ("usr/local/sbin", "usr/local/bin", "usr/sbin", "usr/bin", "sbin", "bin", "snap/bin")
LOGS_WEB = ("/var/log/nginx/access.log", "/var/log/apache2/access.log")
USUARIOS_WEB = ("www-data", "nginx", "apache")
MAX_UPLOADS = 20
PROFUNDIDADE = 4

# adaptador -> binários que mostram que a ferramenta está instalada (basta um)
FERRAMENTAS = {
    "auditd": ("auditctl", "ausearch"),
    "lynis": ("lynis",),
    "crowdsec": ("cscli",),
    "fail2ban": ("fail2ban-client",),
    "wpcli": ("wp",),
    "yarax": ("yr",),
    "ssh_audit": ("ssh-audit",),
    "docker": ("docker",),
    "bancos": ("psql", "mysql", "mariadb", "redis-cli"),
}


# ---------------------------------------------------------------------------
# Funções puras de detecção
# ---------------------------------------------------------------------------

def _real(raiz, caminho: str) -> Path:
    """Caminho absoluto do sistema (`/etc/passwd`) dentro da raiz dada."""
    return Path(raiz) / caminho.lstrip("/")


def _absoluto(raiz, caminho: Path) -> str:
    """Caminho dentro da raiz de volta para a forma absoluta do servidor."""
    rel = os.path.relpath(caminho, raiz)
    return "/" + ("" if rel == "." else rel)


def portas_ssh(texto_sshd_t: str | None) -> list:
    """Portas das linhas `port N` da saída de `sshd -T`. Sem nada válido: [22]."""
    portas = []
    for linha in (texto_sshd_t or "").splitlines():
        partes = linha.split()
        if len(partes) == 2 and partes[0].lower() == "port" and partes[1].isdigit():
            n = int(partes[1])
            if 1 <= n <= 65535 and n not in portas:
                portas.append(n)
    return portas[:8] or [22]


def ip_admin(ssh_connection: str | None) -> str | None:
    """Primeiro campo de SSH_CONNECTION (ou um IP solto), só se for IP público."""
    campos = (ssh_connection or "").split()
    if not campos:
        return None
    try:
        ip = ipaddress.ip_address(campos[0].split("%")[0])
    except ValueError:
        return None
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return str(ip) if ip.is_global else None


def ler_passwd(raiz) -> dict:
    """nome -> uid, de <raiz>/etc/passwd."""
    contas = {}
    try:
        texto = _real(raiz, "/etc/passwd").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return contas
    for linha in texto.splitlines():
        partes = linha.split(":")
        if len(partes) >= 3 and partes[2].isdigit():
            contas.setdefault(partes[0], int(partes[2]))
    return contas


def _bases_web(raiz) -> list:
    bases = [_real(raiz, "/var/www")]
    home = _real(raiz, "/home")
    try:
        bases += sorted(p / "public_html" for p in home.iterdir() if p.is_dir() and not p.is_symlink())
    except OSError:
        pass
    return [b for b in bases if b.is_dir() and not b.is_symlink()]


def _pastas_ate(base: Path, profundidade: int):
    """Pastas a partir de base (inclusive) até `profundidade` níveis abaixo, sem seguir links."""
    for atual, subpastas, _ in os.walk(base, followlinks=False):
        nivel = len(Path(atual).relative_to(base).parts)
        subpastas.sort()
        if nivel >= profundidade:
            subpastas[:] = []
        yield Path(atual)


def pastas_upload(raiz) -> list:
    """wp-content/uploads até 4 níveis abaixo de /var/www e de /home/*/public_html (no máximo 20)."""
    achadas = []
    for base in _bases_web(raiz):
        for pasta in _pastas_ate(base, PROFUNDIDADE):
            alvo = pasta / "wp-content" / "uploads"
            if alvo.is_dir() and not alvo.is_symlink():
                caminho = _absoluto(raiz, alvo)
                if caminho not in achadas:
                    achadas.append(caminho)
            if len(achadas) >= MAX_UPLOADS:
                return achadas
    return achadas


def sites_wordpress(raiz) -> list:
    """Pastas com wp-config.php (até 4 níveis); o usuário é o dono da pasta.

    Se a pasta é do root (ou o dono não está no passwd), usa o primeiro usuário web que existir:
    o wp-cli nunca deve rodar como root.
    """
    por_uid = {uid: nome for nome, uid in reversed(list(ler_passwd(raiz).items()))}
    reserva = (usuarios_web(raiz) or ["www-data"])[0]
    sites = []
    for base in _bases_web(raiz):
        for pasta in _pastas_ate(base, PROFUNDIDADE):
            if (pasta / "wp-config.php").is_file():
                try:
                    uid = pasta.stat().st_uid
                except OSError:
                    continue
                nome = por_uid.get(uid)
                usuario = nome if nome and uid != 0 else reserva
                sites.append({"caminho": _absoluto(raiz, pasta), "usuario": usuario})
                if len(sites) >= 32:
                    return sites
    return sites


def logs_web(raiz) -> list:
    return [c for c in LOGS_WEB if _real(raiz, c).is_file()]


def usuarios_web(raiz) -> list:
    contas = ler_passwd(raiz)
    return [u for u in USUARIOS_WEB if u in contas]


def uid_ollama(raiz) -> int | None:
    uid = ler_passwd(raiz).get("ollama")
    return uid if uid is not None and 1 <= uid <= 65533 else None


def certificados(raiz) -> list:
    live = _real(raiz, "/etc/letsencrypt/live")
    try:
        nomes = sorted(p.name for p in live.iterdir() if p.is_dir())
    except OSError:
        return []
    saida = [f"/etc/letsencrypt/live/{n}/fullchain.pem" for n in nomes
             if (live / n / "fullchain.pem").exists()]
    return saida[:32]


def fuso_horas(deslocamento_s: int) -> int:
    """Deslocamento do fuso (segundos a leste do UTC) em horas inteiras, entre -12 e 14."""
    return max(-12, min(14, round(deslocamento_s / 3600)))


def achar_binario(raiz, nome: str) -> str | None:
    for pasta in PASTAS_BINARIOS:
        alvo = _real(raiz, "/" + pasta) / nome
        if alvo.is_file() and os.access(alvo, os.X_OK):
            return "/" + pasta + "/" + nome
    return None


def ferramentas(raiz) -> dict:
    """adaptador -> instalado? (pelo binário nos caminhos usuais)."""
    return {nome: any(achar_binario(raiz, b) for b in bins) for nome, bins in FERRAMENTAS.items()}


def backup_instalado(raiz) -> str | None:
    for nome in ("restic", "borg"):
        if achar_binario(raiz, nome):
            return nome
    return None


# ---------------------------------------------------------------------------
# Montagem
# ---------------------------------------------------------------------------

def detectar(raiz, texto_sshd_t: str | None, ssh_connection: str | None, deslocamento_s: int) -> dict:
    return {
        "portas_ssh": portas_ssh(texto_sshd_t),
        "ip_admin": ip_admin(ssh_connection),
        "pastas_upload": pastas_upload(raiz),
        "sites_wordpress": sites_wordpress(raiz),
        "logs_web": logs_web(raiz),
        "usuarios_web": usuarios_web(raiz),
        "uid_ollama": uid_ollama(raiz),
        "certificados": certificados(raiz),
        "fuso": fuso_horas(deslocamento_s),
        "ferramentas": ferramentas(raiz),
        "backup": backup_instalado(raiz),
        "psql": bool(achar_binario(raiz, "psql")),
        "mysql": bool(achar_binario(raiz, "mysql") or achar_binario(raiz, "mariadb")),
    }


def montar(exemplo: dict, d: dict) -> dict:
    """Config deste servidor: o exemplo com as detecções e sem nenhum dado de exemplo."""
    c = copy.deepcopy(exemplo)
    c["modo_inicial"] = "observar"
    c["fuso_utc"] = d["fuso"]
    c["administradores"]["ips"] = [d["ip_admin"]] if d["ip_admin"] else []
    c["administradores"]["usuarios"] = []
    c["ssh"]["portas"] = d["portas_ssh"]
    c["ollama"]["uid"] = d["uid_ollama"]
    c["ollama"]["ligado"] = d["uid_ollama"] is not None
    c["ollama"]["digest"] = ""
    c["telegram"]["id_dono"] = None
    c["web"]["pastas_upload"] = d["pastas_upload"]
    c["web"]["sites_wordpress"] = d["sites_wordpress"]
    c["web"]["logs"] = d["logs_web"]
    c["web"]["usuarios_web"] = d["usuarios_web"]
    c["web"]["bloqueio_automatico"] = False
    c["docker"] = {"privilegiados_permitidos": [], "sock_permitido": []}
    c["bancos"]["postgres"] = d["psql"]
    c["bancos"]["mysql"] = d["mysql"]
    adapt = dict(d["ferramentas"])
    adapt["wpcli"] = adapt["wpcli"] and bool(d["sites_wordpress"])
    # backup.ferramenta exige o repositório; o dono preenche os dois juntos depois.
    adapt.update({"backup": False, "reputacao": False, "batimento": False})
    c["adaptadores"] = adapt
    c["iscas"] = {"arquivos": [], "excecoes": []}
    c["backup"]["ferramenta"] = "nenhuma"
    c["backup"]["repositorio"] = ""
    c["backup"]["arquivo_senha"] = ""
    c["essenciais"] = {"dns": [], "gateway": [], "extras": []}
    c["protegidos"] = {"unidades": [], "executaveis": []}
    c["arquivos"]["criticos_extras"] = []
    c["arquivos"]["certificados"] = d["certificados"]
    return c


def validar(config: dict, codigo) -> str | None:
    """Valida com guardiao/config.py. Devolve None se está certo, ou o texto do erro."""
    codigo = str(Path(codigo).resolve())
    if codigo not in sys.path:
        sys.path.insert(0, codigo)
    from guardiao import config as modulo  # noqa: E402 (depende de --codigo)
    try:
        modulo.validar(config)
    except modulo.ConfigInvalida as e:
        return str(e)
    return None


def gravar(caminho, config: dict) -> bool:
    """Grava com 0600. Devolve False (sem tocar em nada) se o arquivo já existe."""
    caminho = Path(caminho)
    caminho.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    texto = json.dumps(config, ensure_ascii=False, indent=2) + "\n"
    try:
        fd = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(texto)
    os.chmod(caminho, 0o600)
    return True


def resumo(d: dict, c: dict) -> str:
    def lista(v):
        return ", ".join(str(x) for x in v) if v else "nenhum"
    ligados = [n for n, v in c["adaptadores"].items() if v]
    linhas = [
        "O que foi encontrado neste servidor:",
        f"- Portas do SSH: {lista(d['portas_ssh'])}",
        f"- Seu IP de administrador: {d['ip_admin'] or 'não definido (preencha depois)'}",
        f"- Sites WordPress: {lista([s['caminho'] for s in d['sites_wordpress']])}",
        f"- Pastas de upload vigiadas: {lista(d['pastas_upload'])}",
        f"- Logs do site: {lista(d['logs_web'])}",
        f"- Contas do servidor web: {lista(d['usuarios_web'])}",
        f"- Ollama: {'encontrado (uid ' + str(d['uid_ollama']) + ')' if d['uid_ollama'] else 'não encontrado (guardião funciona sem ele)'}",
        f"- Certificados: {lista(d['certificados'])}",
        f"- Fuso: UTC{d['fuso']:+d}",
        f"- Ferramentas que o guardião vai usar: {lista(ligados)}",
        "",
        "O que fica para você preencher depois (em /etc/guardiao/config.json):",
        "- Telegram: rode 'sudo guardiao configurar-telegram'.",
    ]
    if not d["ip_admin"]:
        linhas.append("- administradores.ips: o IP de onde você entra no servidor (nunca é bloqueado).")
    linhas.append("- administradores.usuarios: o nome da sua conta no servidor.")
    linhas.append("- iscas.arquivos: arquivos falsos que ninguém deve ler (opcional).")
    if d["uid_ollama"] is not None:
        linhas.append("- ollama.uids_extras: se outros programas deste servidor usam o Ollama, ponha aqui o número (UID) "
                      "da conta de cada um; veja com 'id -u NOME'.")
    if d["backup"]:
        linhas.append(f"- backup: achei o {d['backup']}; preencha backup.ferramenta, repositorio e arquivo_senha "
                      "e ligue adaptadores.backup.")
    else:
        linhas.append("- backup: não achei restic nem borg. Faça backup fora do servidor.")
    linhas.append("O guardião começa no modo 'observar': só avisa o que faria, sem bloquear nada.")
    return "\n".join(linhas)


def _sshd_t(raiz) -> str:
    if str(Path(raiz).resolve()) != "/":
        return ""
    binario = achar_binario("/", "sshd")
    if not binario:
        return ""
    try:
        r = subprocess.run([binario, "-T"], capture_output=True, text=True, timeout=15, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def principal(argv=None) -> int:
    p = argparse.ArgumentParser(description="Gera o config.json do Guardião para este servidor.")
    p.add_argument("--saida", required=True, help="onde gravar (ex.: /etc/guardiao/config.json)")
    p.add_argument("--admin-ip", default=None, help="IP público do administrador")
    p.add_argument("--raiz", default="/", help="raiz do sistema de arquivos (para testes)")
    p.add_argument("--codigo", default=str(PROJETO), help="pasta que contém o pacote guardiao/")
    p.add_argument("--exemplo", default=None, help="config de exemplo (padrão: o do projeto)")
    a = p.parse_args(argv)

    saida = Path(a.saida)
    if saida.exists():
        print(f"O arquivo {saida} já existe. Mantive como está, sem mudar nada.")
        return 0
    exemplo_caminho = Path(a.exemplo) if a.exemplo else Path(a.codigo) / "config.exemplo.json"
    if not exemplo_caminho.is_file():
        exemplo_caminho = PROJETO / "config.exemplo.json"
    try:
        exemplo = json.loads(exemplo_caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"Erro: não consegui ler o exemplo {exemplo_caminho}: {e}", file=sys.stderr)
        return 1

    if a.admin_ip is not None and ip_admin(a.admin_ip) is None:
        print(f"Aviso: {a.admin_ip} não é um IP público; não vou usá-lo como administrador.")
    # Só vira administrador o IP pedido de propósito com --admin-ip. O IP da sessão SSH (variável
    # SSH_CONNECTION) nunca entra sozinho: quem pergunta ao dono é o instalador, e o "não" dele vale.
    d = detectar(a.raiz, _sshd_t(a.raiz), a.admin_ip, time.localtime().tm_gmtoff)
    config = montar(exemplo, d)
    erro = validar(config, a.codigo)
    if erro:
        print(f"Erro: o config gerado não passou na conferência e não foi gravado.\n{erro}", file=sys.stderr)
        return 1
    if not gravar(saida, config):
        print(f"O arquivo {saida} já existe. Mantive como está, sem mudar nada.")
        return 0
    print(f"Config gravado em {saida} (só o root lê).")
    print(resumo(d, config))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
