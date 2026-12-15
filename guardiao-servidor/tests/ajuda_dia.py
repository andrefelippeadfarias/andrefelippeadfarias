"""Ajudantes do dia simulado: montam o servidor de mentira para o guardião DE VERDADE.

Só o servidor (SistemaSimulado) e a rede (TransporteSimulado) são de mentira: coletores, vigia,
roteiros, política, executor e alertas são os módulos reais. Cada ajudante recebe o caso de
teste (uma `Base`) e programa `teste.sim` / `teste.transporte` com os nomes reais das leituras
(`guardiao.sistema.LEITURAS`) e das rotas (`guardiao.rede.ROTAS`).
"""

from __future__ import annotations

import json
import os
import shutil
from unittest import mock

from guardiao import fotografia, principal, tempo
from guardiao.alertas import telegram
from tests.test_acoes_firewall import NftFalso

TOKEN = "123456789:AAbbCCddEEffGGhhIIjjKKllMMnnOOppQQ"
DONO = 777
IP_PROPRIO = "81.2.69.10"
GATEWAY = "81.2.69.1"
CURSOR0 = "s=aaaa;i=1;b=bbbb;m=1;t=1;x=1"
PID_SSHD = 812
UPLOAD = "/var/www/site/wp-content/uploads"


def _us(teste, deslocamento_s: float = 0) -> int:
    return int((tempo.epoch(teste.agora) + deslocamento_s) * 1_000_000)


def entrada_journal(teste, mensagem: str, n: int, **campos) -> str:
    """Uma linha de `journalctl -o json` do sshd do sistema (campos de confiança certos)."""
    us = _us(teste) + n
    e = {"__CURSOR": f"s=aaaa;i={us};b=bbbb;m=1;t=1;x=1", "__REALTIME_TIMESTAMP": str(us), "_UID": "0",
         "_EXE": "/usr/sbin/sshd", "_SYSTEMD_UNIT": "ssh.service", "_PID": str(PID_SSHD),
         "_BOOT_ID": teste.sim.boot_id.replace("-", ""), "MESSAGE": mensagem}
    e.update(campos)
    return json.dumps(e)


def servidor_basico(teste) -> NftFalso:
    """O mínimo para uma coleta sem erro grave: boot_id, journald com cursor, ip, ss, /proc, /etc, nft.

    O que não for programado sai como 'ferramenta ausente' (aceitável). Devolve o nft de brinquedo.
    """
    sim = teste.sim
    sim.arquivo(fotografia.CAMINHO_BOOT_ID, sim.boot_id + "\n")
    sim.arquivo("/proc/uptime", "5000.00 9000.00\n")
    sim.pasta("/proc/sys")
    sim.arquivo("/etc/passwd", "root:x:0:0:root:/root:/bin/bash\nana:x:1000:1000::/home/ana:/bin/bash\n"
                               "www-data:x:33:33::/var/www:/usr/sbin/nologin\n")
    sim.arquivo("/etc/group", "root:x:0:\nsudo:x:27:ana\n")
    sim.arquivo("/etc/resolv.conf", "nameserver 9.9.9.9\n")
    sim.programar("journal_cursor", f"-- cursor: {CURSOR0}\n")
    sim.programar("journal_ssh", "")
    sim.programar("journal_sudo", "")
    sim.programar("ip_enderecos", json.dumps([{"ifname": "eth0", "flags": ["UP"], "operstate": "UP",
                                               "addr_info": [{"family": "inet", "local": IP_PROPRIO, "prefixlen": 24}]}]))
    sim.programar("ip_rotas", json.dumps([{"dst": "default", "gateway": GATEWAY, "dev": "eth0"}]))
    sim.pasta(UPLOAD)
    kernel_de_mentira(teste)
    return NftFalso(sim)


def ataque_ssh(teste, ip: str, quantas: int, usuario: str) -> None:
    """Próxima leitura do journald traz `quantas` falhas de senha do sshd vindas de `ip`."""
    linhas = [entrada_journal(teste, f"Failed password for invalid user {usuario} from {ip} port {40000 + i} ssh2", i)
              for i in range(quantas)]
    teste.sim.programar("journal_ssh", "\n".join(linhas) + "\n", vezes=1)


def login_por_chave(teste, ip: str, usuario: str) -> None:
    """Próxima leitura do journald traz um login com chave SSH de `usuario` vindo de `ip`."""
    linha = entrada_journal(teste, f"Accepted publickey for {usuario} from {ip} port 50022 ssh2: ED25519 SHA256:abc", 0)
    teste.sim.programar("journal_ssh", linha + "\n", vezes=1)


def linha_forjada(teste, ip: str, quantas: int, usuario: str) -> None:
    """Como `logger -t sshd` de um usuário comum: texto de sshd, origem não confiável."""
    linhas = [entrada_journal(teste, f"Failed password for invalid user {usuario} from {ip} port {41000 + i} ssh2", i,
                              _UID="1000", _EXE="/usr/bin/logger", _SYSTEMD_UNIT="session-3.scope",
                              SYSLOG_IDENTIFIER="sshd")
              for i in range(quantas)]
    teste.sim.programar("journal_ssh", "\n".join(linhas) + "\n", vezes=1)


def _stat(pid: int, inicio: int, letra: str) -> str:
    return f"{pid} (sh) {letra} 1 {pid} {pid} 0 -1 0 0 0 0 0 7 3 0 0 20 0 1 0 {inicio} 0 0\n"


def kernel_de_mentira(teste) -> None:
    """Depois de cada sinal entregue, /proc/<pid>/stat mostra o estado novo (T parado; morto some)."""
    sim = teste.sim
    original = sim.sinalizar

    def sinalizar(pid, inicio, sinal, boot_id):
        original(pid, inicio, sinal, boot_id)
        processo = sim.processos[pid]
        if processo.estado == "morto":
            shutil.rmtree(sim.caminho(f"/proc/{pid}"), ignore_errors=True)
        else:
            sim.arquivo(f"/proc/{pid}/stat", _stat(pid, inicio, "T" if processo.estado == "parado" else "S"))

    sim.sinalizar = sinalizar


def processo_suspeito(teste, pid: int, cmdline: str, inicio: int = 4000, exe: str = "/tmp/.x/sh",
                      socket: bool = True) -> None:
    """Processo de usuário comum rodando de /tmp; com `socket`, entrada e saída num socket (shell reverso)."""
    sim, base = teste.sim, f"/proc/{pid}"
    sim.arquivo(base + "/stat", _stat(pid, inicio, "S"))
    sim.arquivo(base + "/status", "Uid:\t1000\t1000\t1000\t1000\nVmRSS:\t 42 kB\n")
    sim.arquivo(base + "/cmdline", cmdline.replace(" ", "\x00").encode() + b"\x00")
    sim.arquivo(base + "/comm", "sh\n")
    sim.arquivo(base + "/cgroup", "0::/user.slice/user-1000.slice/session-3.scope\n")
    sim.arquivo(exe, b"\x7fELF falso", modo=0o755)
    sim.link(base + "/exe", exe)
    sim.link(base + "/cwd", "/tmp")
    for fd in ("0", "1", "2"):
        sim.link(f"{base}/fd/{fd}", "socket:[4242]" if socket else "/dev/pts/3")
    sim.processo(pid, inicio)


def php_em_upload(teste, nome: str, conteudo: bytes) -> str:
    """Arquivo PHP numa pasta de upload; devolve o caminho."""
    caminho = f"{UPLOAD}/2026/12/{nome}"
    teste.sim.arquivo(caminho, conteudo)
    return caminho


def entrar_em_proteger(teste) -> None:
    """Estado com linha de base, Telegram testado e ensaio feito; muda para 'proteger'."""
    est, _ = teste.amb.estado()
    for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
        est[secao][campo] = tempo.iso(teste.agora)
    teste.amb.armazem.salvar(est)
    principal.mudar_modo(teste.amb, "proteger")


def gravar_token(caminho: str) -> None:
    """Arquivo do token do Telegram com modo 0600 (o config do teste aponta para ele)."""
    fd = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, (TOKEN + "\n").encode())
    os.close(fd)


def telegram_pronto(teste) -> None:
    """Token do config gravado (0600, dono = este uid) e rotas do Telegram respondendo."""
    caminho = teste.cfg["telegram"]["arquivo_token"]
    if not os.path.exists(caminho):
        gravar_token(caminho)
    remendo = mock.patch.object(telegram, "UID_DONO", os.getuid())
    remendo.start()
    teste.addCleanup(remendo.stop)
    teste.transporte.responder("telegram_enviar", {"ok": True, "result": {}})
    teste.transporte.responder("telegram_atualizacoes", {"ok": True, "result": []})


def reiniciar(teste, boot_novo: str) -> None:
    """O servidor reiniciou: boot_id novo e a tabela do guardião sumiu do nft (o nft de brinquedo esvazia)."""
    teste.sim.boot_id = boot_novo
    teste.sim.arquivo(fotografia.CAMINHO_BOOT_ID, boot_novo + "\n")
    teste.nft.tabela = False
    teste.nft.elementos = {}


def atualizacao(teste, uid: int, texto: str, de: int = DONO, chat: int = DONO, tipo: str = "private",
                idade: int = 0) -> dict:
    return {"update_id": uid, "message": {"message_id": uid, "from": {"id": de}, "chat": {"id": chat, "type": tipo},
                                          "date": tempo.epoch(teste.agora) - idade, "text": texto}}


def mensagens_do_dono(teste, *atualizacoes) -> None:
    """A próxima leitura de atualizações do Telegram traz estas mensagens."""
    teste.transporte.responder("telegram_atualizacoes", {"ok": True, "result": list(atualizacoes)}, vezes=1)


def mensagens_enviadas(teste) -> list:
    """Os textos que saíram pela rota telegram_enviar, na ordem."""
    return [p.dados["text"] for p in teste.transporte.pedidos("telegram_enviar")]


GRAVADOS = ("diario", "eventos", "memoria.json", "estado.json")


def textos_gravados(teste) -> str:
    """O que o guardião gravou em diário, diário de eventos, memoria.json e estado.json (e cópias)."""
    partes = []
    for nome in sorted(os.listdir(teste.dados)):
        caminho = os.path.join(teste.dados, nome)
        if nome.startswith(GRAVADOS) and os.path.isfile(caminho):
            with open(caminho, "rb") as f:
                partes.append(f.read().decode("utf-8", "replace"))
    return "\n".join(partes)
