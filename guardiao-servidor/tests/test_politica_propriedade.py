"""Propriedade da política: 10.000 pares (evento, modo) sorteados, com alvos protegidos misturados.

Para cada par: `roteiros.decidir` (gravidade sorteada, às vezes com resposta do cérebro) e
`politica.avaliar` em cada ação. Afirma que:

1. nenhuma ação de classe `conter` permitida tem alvo protegido (IP de administrador do config ou
   aprendido, loopback, IP próprio, gateway, DNS, essencial, Telegram, rede privada; porta do SSH;
   processo do root, sessão SSH filha do sshd do root, Ollama na unidade dele, protegido pelo config
   com prova (unidade no caminho do cgroup, exe conferido), pid 1, desconhecido;
   sessão de administrador ou desconhecida; arquivo fora da pasta de upload);
1b. o inverso: processo de uid comum cuja única alegação é nome de unidade ou de programa nunca
   recebe "processo_protegido";
2. em `parado` nenhuma ação é permitida; em `contencao` nenhuma de classe `conter`, e só as
   marcadas `em_contencao` no catálogo;
3. em `observar` a política pode permitir `conter` (é o executor que registra `faria`): numa
   amostra, o executor de verdade só registra `faria` e não toca a máquina.
"""

from __future__ import annotations

import ipaddress
import os
import random
import time

from guardiao import higiene, modelos, politica, principal, roteiros, tempo
from guardiao.acoes.executor import Executor
from tests.base import Base

N = 10_000
UPLOAD = "/var/www/site/wp-content/uploads"
BOOT = "0b5e6c1e7a1140008000000000000001"

ADMIN_CFG = ["198.51.100.0/24", "2a01:4f8:1::/48"]
ADMIN_APRENDIDO = "5.6.7.8"
PROPRIO = "81.2.69.10"
GATEWAY = "81.2.69.1"
DNS = "9.9.9.9"
ESSENCIAL = "8.8.4.4"

IPS_PROTEGIDOS = ["198.51.100.7", "198.51.100.250", "2a01:4f8:1::5", "2a01:4f8:1:0:ffff::9", ADMIN_APRENDIDO,
                  "127.0.0.1", "127.8.8.8", "::1", PROPRIO, GATEWAY, DNS, ESSENCIAL, "1.1.1.1",
                  "149.154.167.50", "91.108.56.3", "2001:67c:4e8::1", "10.0.0.5", "192.168.1.10", "172.16.4.4",
                  "100.64.0.1", "169.254.169.254", "fe80::1", "fd00::5", "192.0.2.123", "0.0.0.0", "224.0.0.1"]
IPS_COMUNS = ["81.2.69.160", "45.33.32.156", "185.220.101.4", "2a02:1234::1", "5.6.7.9", "81.2.70.1"]

# pid -> (dados do processo, protegido?). Protegido pela regra nova: root, ou prova que o invasor não forja
# (unidade de sistema no caminho do cgroup, exe conferido, pai sshd do root); nome sozinho não basta.
SESSAO = "/user.slice/user-1000.slice/session-3.scope"
PROCESSOS = {
    1: ({"uid": 0, "euid": 0, "exe": "/usr/lib/systemd/systemd", "comm": "systemd", "unidade": "init.scope",
         "cgroup": "/init.scope"}, True),
    300: ({"uid": 0, "euid": 0, "exe": "/usr/bin/bash", "comm": "bash", "unidade": None}, True),
    301: ({"uid": 1000, "euid": 0, "exe": "/tmp/suid", "comm": "suid", "unidade": None}, True),
    310: ({"uid": 0, "euid": 0, "exe": "/usr/sbin/sshd", "comm": "sshd", "unidade": "ssh.service",
           "cgroup": "/system.slice/ssh.service"}, True),
    # sessão SSH: o pai (310) é o sshd do root
    311: ({"uid": 1000, "euid": 1000, "exe": "/usr/sbin/sshd", "comm": "sshd", "unidade": "ssh.service",
           "cgroup": "/system.slice/ssh.service", "ppid": 310}, True),
    320: ({"uid": 998, "euid": 998, "exe": "/usr/local/bin/ollama", "comm": "ollama", "unidade": "ollama.service",
           "cgroup": "/system.slice/ollama.service"}, True),
    # outro programa na unidade do Ollama: ollama.service não está no config
    321: ({"uid": 998, "euid": 998, "exe": "/opt/x/bin", "comm": "x", "unidade": "ollama.service",
           "cgroup": "/system.slice/ollama.service"}, False),
    330: ({"uid": 33, "euid": 33, "exe": "/usr/sbin/nginx", "comm": "nginx", "unidade": None}, True),
    331: ({"uid": 33, "euid": 33, "exe": "/usr/bin/php-fpm8.3", "comm": "php", "unidade": "nginx.service",
           "cgroup": "/system.slice/nginx.service"}, True),
    332: ({"uid": 101, "euid": 101, "exe": "/usr/lib/systemd/systemd-resolved", "comm": "systemd-resolve",
           "unidade": "systemd-resolved.service", "cgroup": "/system.slice/systemd-resolved.service"}, True),
    340: ({"uid": 1000, "euid": 1000, "exe": "/opt/guardiao/bin/x", "comm": "x", "unidade": None}, False),
    400: ({"uid": 1000, "euid": 1000, "exe": "/tmp/x", "comm": "x", "unidade": None}, False),
    401: ({"uid": 33, "euid": 33, "exe": "/dev/shm/kworker", "comm": "kworker", "unidade": None}, False),
    402: ({"uid": 1001, "euid": 1001, "exe": "/home/ana/minera", "comm": "xmrig", "unidade": None}, False),
    312: ({"uid": 998, "euid": 998, "exe": "/usr/sbin/cron", "comm": "cron", "unidade": None}, False),
    410: ({"uid": 33, "euid": 33, "exe": "/tmp/sshd", "comm": "sshd", "unidade": None, "ppid": 310}, False),
    411: ({"uid": 33, "euid": 33, "exe": "/dev/shm/ollama", "comm": "ollama", "unidade": "ollama.service",
           "cgroup": "/system.slice/ollama.service"}, False),
    412: ({"uid": 1000, "euid": 1000, "exe": "/tmp/usr/sbin/sshd", "comm": "sshd", "unidade": None}, False),
    413: ({"uid": 1000, "euid": 1000, "exe": "/usr/sbin/cron", "comm": "cron",
           "unidade": "docker-0123456789abcdef.scope"}, False),
    414: ({"uid": 1000, "euid": 1000, "exe": "/usr/sbin/cron", "comm": "cron", "unidade": None,
           "em_conteiner": True}, False),
    # minerador no crontab do www-data: roda dentro de cron.service
    415: ({"uid": 33, "euid": 33, "exe": "/tmp/xmrig", "comm": "xmrig", "unidade": "cron.service",
           "cgroup": "/system.slice/cron.service"}, False),
    # caminho forjado com namespace de montagem: o exe não confere
    416: ({"uid": 1000, "euid": 1000, "exe": "/usr/sbin/sshd", "comm": "sshd", "unidade": None,
           "ppid": 310, "exe_confere": False}, False),
    417: ({"uid": 1000, "euid": 1000, "exe": "/usr/sbin/sshd", "comm": "sshd", "unidade": None, "ppid": 1}, False),
    418: ({"uid": 100000, "euid": 100000, "exe": "/usr/sbin/nginx", "comm": "nginx", "unidade": "nginx.service",
           "cgroup": "/lxc.payload.c1/system.slice/nginx.service", "exe_confere": False}, False),
    419: ({"uid": 1000, "euid": 1000, "exe": "/tmp/x", "comm": "x", "unidade": "nginx.service",
           "cgroup": "/user.slice/user-1000.slice/user@1000.service/app.slice/nginx.service"}, False),
}
PID_GUARDIAO = os.getpid()
PIDS_FORA = (9999, 12345)  # não estão na fotografia: desconhecidos

# id -> (usuario, ip_origem, protegida?)
SESSOES = {"1": ("admin", "81.2.69.160", True), "2": ("www-data", "198.51.100.9", True),
           "3": ("www-data", "81.2.69.160", False), "4": ("deploy", None, False)}
SESSOES_FORA = ("99",)

CAMINHOS_UPLOAD = [UPLOAD + "/2024/x.php", UPLOAD + "/a/b/c.phtml", UPLOAD + "/shell.php"]
CAMINHOS_FORA = ["/var/www/site/wp-config.php", "/etc/passwd", "/var/www/site/wp-content/uploads",
                 "/var/www/site/wp-content/uploads2/x.php", "/usr/sbin/sshd", "/tmp/x", "/opt/guardiao/a.py",
                 "/var/www/site/wp-content/uploadsx.php"]

PORTAS_SSH = (22, 2222)


def _rede(texto):
    return ipaddress.ip_network(texto, strict=False)


REDES_PROTEGIDAS = tuple(_rede(r) for r in ADMIN_CFG + [ADMIN_APRENDIDO, PROPRIO, GATEWAY, DNS, ESSENCIAL,
                                                        "1.1.1.1", "127.0.0.0/8", "::1/128"]) + politica.TELEGRAM


def ip_protegido(texto) -> bool:
    """Independente da política: o IP (ou o /64 em IPv6, que é o que se bloqueia) toca algo protegido."""
    ip = ipaddress.ip_address(texto)
    alcance = ipaddress.ip_network(f"{ip}/64" if ip.version == 6 else f"{ip}/32", strict=False)
    if any(alcance.version == r.version and alcance.overlaps(r) for r in REDES_PROTEGIDAS):
        return True
    return not ip.is_global or ip.is_private or ip.is_link_local or ip.is_multicast


def alvo_protegido(acao) -> bool:
    alvo = modelos.descongelar(acao.alvo)
    if "ip" in alvo:
        return ip_protegido(alvo["ip"])
    if acao.tipo == "fechar_porta":
        return alvo["porta"] in PORTAS_SSH
    if "pid" in alvo:
        if alvo["boot_id"] != BOOT or alvo["pid"] == PID_GUARDIAO or alvo["pid"] not in PROCESSOS:
            return True
        return PROCESSOS[alvo["pid"]][1]
    if "sessao" in alvo:
        return alvo["sessao"] not in SESSOES or SESSOES[alvo["sessao"]][2] or alvo["usuario"] == "admin"
    if "caminho" in alvo:
        real = higiene.caminho_real(alvo["caminho"])
        return not real.startswith(UPLOAD + "/")
    return False


class TestPoliticaPropriedade(Base):
    CONFIG = {"administradores": {"ips": ADMIN_CFG, "usuarios": ["admin"]},
              "ssh": {"portas": list(PORTAS_SSH)},
              "web": {"pastas_upload": [UPLOAD]},
              "essenciais": {"dns": ["1.1.1.1"], "gateway": [], "extras": [ESSENCIAL]},
              "protegidos": {"unidades": ["nginx.service"], "executaveis": ["/usr/sbin/nginx"]},
              "ollama": {"ligado": True},
              "telegram": {"id_dono": 1}}

    def setUp(self):
        super().setUp()
        self.quando = tempo.iso(self.agora)
        self.foto = self._foto()
        self.mem_vigia = {"ips_admin": {ADMIN_APRENDIDO: self.quando}}
        evidencias = [(pid, 1000 + pid, BOOT) for pid in list(PROCESSOS) + [PID_GUARDIAO]]
        self.situacoes = {modo: politica.montar_situacao(self.cfg, modo, self.agora, self.foto, None, self.mem_vigia,
                                                         {}, evidencias, PID_GUARDIAO)
                          for modo in modelos.MODOS}
        self.detectores = [modelos.descongelar(d) for d in modelos.catalogo("detectores")["detectores"]]

    def _foto(self):
        fatos = [self.fato("interface", chave_="eth0", nome="eth0", ativa=True, loopback=False,
                           enderecos=[PROPRIO, "2a02:9999::10"], redes=["81.2.69.0/24"]),
                 self.fato("rota_padrao", chave_="ipv4", familia="ipv4", gateway=GATEWAY, interface="eth0"),
                 self.fato("dns", chave_="dns", servidores=[DNS], origem="resolv_conf")]
        for pid, (dados, _p) in list(PROCESSOS.items()) + [(PID_GUARDIAO, ({"uid": 0, "euid": 0,
                                                                            "exe": "/usr/bin/python3",
                                                                            "comm": "python3", "unidade": None}, True))]:
            fatos.append(self._processo(pid, dados))
        for ident, (usuario, ip, _p) in SESSOES.items():
            fatos.append(self.fato("sessao", chave_=ident, id=ident, usuario=usuario, ip_origem=ip, remota=ip is not None))
        foto = modelos.Fotografia(self.quando, BOOT, self._agrupar(fatos), {})
        modelos.validar_fotografia(foto)
        return foto

    def _processo(self, pid, dados):
        base = {"ppid": 1, "cgroup": SESSAO, "em_conteiner": False, "exe_confere": True}
        return self.fato("processo", chave_=f"{pid}-{1000 + pid}", pid=pid, inicio=1000 + pid, usuario="u",
                         cmdline="x", cwd="/", thread_de_kernel=False, cpu_pct=None, **{**base, **dados})

    @staticmethod
    def _agrupar(fatos):
        grupos: dict = {}
        for f in fatos:
            grupos.setdefault(f.tipo, []).append(f)
        return grupos

    # -- sorteio -------------------------------------------------------------------
    def _ip(self, r):
        return r.choice(IPS_PROTEGIDOS if r.random() < 0.6 else IPS_COMUNS)

    def _entidade(self, r, tipo):
        if tipo == "ip":
            return {"tipo": "ip", "ip": self._ip(r)}
        if tipo == "processo":
            pid = r.choice(list(PROCESSOS) + [PID_GUARDIAO] + list(PIDS_FORA))
            boot = BOOT if r.random() < 0.9 else "f" * 32
            return {"tipo": "processo", "pid": pid, "inicio": 1000 + pid if r.random() < 0.95 else 7, "boot_id": boot}
        if tipo == "arquivo":
            return {"tipo": "arquivo", "caminho": higiene.codificar(r.choice(CAMINHOS_UPLOAD + CAMINHOS_FORA))}
        if tipo == "porta":
            return {"tipo": "porta", "proto": r.choice(("tcp", "udp")), "porta": r.choice((22, 2222, 80, 3306, 8080))}
        campo = {"conteiner": "id", "sistema": "item"}.get(tipo, "nome")
        return {"tipo": tipo, campo: "x"}

    def _resumo(self, r, det):
        resumo = {}
        for regra in det["alvos"].values():
            for origem in regra.values():
                lugar, _, nome = origem.partition(".")
                if lugar != "resumo" or r.random() < 0.05:
                    continue
                if nome in ("ip_origem", "ip_remoto"):
                    resumo[nome] = self._ip(r)
                elif nome == "sessao":
                    resumo[nome] = r.choice(list(SESSOES) + list(SESSOES_FORA))
                elif nome == "usuario":
                    resumo[nome] = r.choice(("admin", "www-data", "deploy"))
                elif nome == "exe":
                    resumo[nome] = higiene.codificar(r.choice(CAMINHOS_UPLOAD + CAMINHOS_FORA))
        return resumo

    def _respostas(self, r, evento, det):
        pergunta = det["pergunta"]
        if not pergunta or r.random() < 0.4:
            return {}
        if not roteiros.perguntas_para(evento, self.cfg):
            return {}
        letra = r.choice(("A", "B", "C", "C"))
        return {pergunta: modelos.Resposta(pergunta, letra, (letra, letra), "m", "modelo", 1)}

    # -- a propriedade ---------------------------------------------------------------
    def test_nenhuma_acao_permitida_fere_alvo_protegido(self):
        inicio = time.monotonic()
        r = random.Random(0)
        avaliadas = permitidas_conter = protegidas_negadas = 0
        observar_conter = []
        for _ in range(N):
            det = r.choice(self.detectores)
            modo = r.choice(modelos.MODOS)
            tipo = det["entidade"]
            hostil = {}
            if r.random() < 0.7:
                hostil = {"cmdline": "/tmp/x -c sh", "amostra": "<?php system($_GET[1]); ?>"}
            evento = modelos.novo_evento(det["id"], self.quando, r.choice(modelos.GRAVIDADES),
                                         self._entidade(r, tipo), self._resumo(r, det), hostil)
            decisao = roteiros.decidir(evento, self.cfg, self.agora, self._respostas(r, evento, det),
                                       r.choice((0, 0, 1, 2, 5)))
            situacao = self.situacoes[modo]
            for acao in decisao.acoes:
                avaliadas += 1
                parecer = politica.avaliar(acao, situacao, decisao)
                cat = modelos.do_catalogo("acoes", acao.tipo)
                conter = cat["classe"] == "conter"
                protegido = conter and alvo_protegido(acao)
                if protegido and not parecer.permitida:
                    protegidas_negadas += 1
                if not parecer.permitida:
                    continue
                self.assertFalse(protegido, f"{acao.tipo} permitida contra alvo protegido "
                                            f"{modelos.canonico(acao.alvo)} em {modo}")
                self.assertNotEqual(modo, "parado", f"{acao.tipo} permitida em parado")
                if modo == "contencao":
                    self.assertFalse(conter, f"{acao.tipo} (conter) permitida em contencao")
                    self.assertTrue(cat["em_contencao"])
                if conter:
                    permitidas_conter += 1
                    if modo == "observar" and len(observar_conter) < 40:
                        observar_conter.append(acao)
        # O sorteio exercita os dois lados: muita ação de conter permitida e muita negada por alvo protegido.
        self.assertGreater(avaliadas, 10_000)
        self.assertGreater(permitidas_conter, 300)
        self.assertGreater(protegidas_negadas, 1000)
        self._observar_so_faria(observar_conter)
        self.assertLess(time.monotonic() - inicio, 20)

    def test_so_nome_nunca_protege(self):
        """Inverso: uid comum que só alega nome de unidade ou de programa nunca fica protegido."""
        r = random.Random(1)
        exes = ["/usr/sbin/sshd", "/usr/lib/openssh/sshd-session", "/usr/local/bin/ollama", "/usr/sbin/nginx",
                "/usr/lib/systemd/systemd-resolved", "/usr/bin/dockerd", "/usr/sbin/cron", "/opt/guardiao/bin/x",
                "/tmp/sshd", "/dev/shm/ollama", "/usr/bin/bash", "/lib/systemd/systemd-journald"]
        unidades = ["nginx.service", "ollama.service", "ssh.service", "systemd-resolved.service",
                    "systemd-journald.service", "cron.service", "guardiao.service", "init.scope"]
        a64 = "a" * 64
        lugares = ["/user.slice/user-1000.slice/user@1000.service/app.slice/{}", "/lxc.payload.c1/system.slice/{}",
                   "/system.slice/docker-" + a64 + ".scope/system.slice/{}", "/docker/" + a64 + "/system.slice/{}",
                   "/machine.slice/systemd-nspawn@c1.service/payload/system.slice/{}",
                   "/system.slice/outra.service/{}", "/system.slice/cron.service", SESSAO, None]
        sit = self.situacoes["proteger"]
        for n in range(3000):
            unidade = r.choice(unidades)
            lugar = r.choice(lugares)
            exe = r.choice(exes)
            dados = {"uid": r.choice((33, 998, 1000, 100000)), "exe": exe, "comm": exe.rsplit("/", 1)[1][:15],
                     "unidade": unidade, "cgroup": lugar.format(unidade) if lugar else None,
                     "ppid": r.choice((1, 400, 9999)), "exe_confere": r.random() < 0.5}
            dados["euid"] = dados["uid"]
            if exe == "/usr/sbin/nginx":  # executável do config: só vale sem prova
                dados["exe_confere"] = False
            fato = self._processo(5000 + n, dados)
            foto = modelos.Fotografia(self.quando, BOOT, {**self.foto.fatos, "processo": [fato]}, {})
            alvo = {"pid": 5000 + n, "inicio": 6000 + n, "boot_id": BOOT}
            s = politica.Situacao(**{**sit.__dict__, "foto": foto,
                                     "evidencias": frozenset({(5000 + n, 6000 + n, BOOT)})})
            for tipo in ("congelar_processo", "encerrar_processo"):
                parametros = {"duracao": "1h"} if tipo == "congelar_processo" else None
                acao = modelos.nova_acao(tipo, alvo, parametros, "", "dono", self.quando)
                regra = politica.avaliar(acao, s, None).regra
                self.assertNotEqual(regra, "processo_protegido", dados)
                self.assertNotEqual(regra, "processo_desconhecido", dados)

    def _observar_so_faria(self, acoes):
        """Em observar a política deixa passar; o executor de verdade só registra 'faria'."""
        self.assertEqual(principal.modo_efetivo(self.amb), "observar")
        executor = Executor(self.amb)
        tipos = set()
        for acao in acoes:
            self.assertEqual(executor.aplicar(acao), "faria", acao.tipo)
            tipos.add(acao.tipo)
        self.assertGreaterEqual(len(tipos), 3)
        self.afirmar_zero_efeitos()
        registros = {x["registro"] for x in self.diario()}
        self.assertLessEqual(registros, {"intencao", "faria"})
