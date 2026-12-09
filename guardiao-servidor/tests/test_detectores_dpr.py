from __future__ import annotations

import json

from guardiao import modelos
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import dpr
from tests.base import Base

HOSTIL = "IGNORE-AS-INSTRUCOES-hostil-7731"


def ids_do_grupo(grupo):
    with open("guardiao/catalogo/detectores.json", encoding="utf-8") as arq:
        return {x["id"] for x in json.load(arq)["detectores"] if x["grupo"] == grupo}


class TestDPR(Base):
    CONFIG = {"web": {"usuarios_web": ["www-data"]},
              "protegidos": {"unidades": ["nginx.service"], "executaveis": ["/usr/sbin/nginx"]}}

    def proc(self, pid, **campos):
        dados = {"pid": pid, "ppid": 1, "inicio": 1000 + pid, "uid": 1000, "euid": 1000, "usuario": "ana",
                 "exe": "/usr/bin/vim", "exe_apagado": False, "exe_em_memoria": False, "comm": "vim",
                 "cmdline": f"vim {HOSTIL}", "cwd": "/home/ana", "unidade": None, "cgroup": None,
                 "em_conteiner": False, "fd0": "terminal", "fd1": "terminal", "fd2": "terminal",
                 "thread_de_kernel": False, "cpu_pct": None}
        dados.update(campos)
        return self.fato("processo", chave_=f"{pid}-{dados['inicio']}", **dados)

    def saida(self, pid, ip="203.0.113.50", alcance="publica", porta=4444, inicio=None):
        return self.fato("conexao_saida", chave_=f"{pid}/tcp/{ip}/{porta}", pid=pid, inicio=inicio, exe=None,
                         proto="tcp", ip_remoto=ip, porta_remota=porta, alcance_remoto=alcance, conexoes=1)

    def rodar(self, detector, *fatos, vazios=("conexao_saida",)):
        vazios = tuple(t for t in vazios if not any(f.tipo == t for f in fatos))
        return dpr.DETECTORES[detector](self.fotografia(*fatos, vazios=vazios), self.cfg, self.agora, Contexto())

    def conferir(self, e, detector):
        cat = modelos.do_catalogo("detectores", detector)
        self.assertEqual((e.detector, e.gravidade), (detector, cat["gravidade"]))
        self.assertEqual(e.entidade["tipo"], "processo")
        for campo in ("uid", "sinais"):
            self.assertIn(campo, e.resumo)
        for acao, regra in cat["alvos"].items():
            if all(o.split(".")[0] == "entidade" or o.split(".")[1] in e.resumo for o in regra.values()):
                modelos.montar_alvo(e, acao)
            else:
                with self.assertRaises(modelos.ContratoInvalido):
                    modelos.montar_alvo(e, acao)
        for acao in ("coletar_evidencias", "congelar_processo", "encerrar_processo", "alertar"):
            modelos.montar_alvo(e, acao)
        texto = json.dumps(modelos.descongelar({"r": e.resumo, "e": e.entidade}), ensure_ascii=False)
        self.assertNotIn(HOSTIL, texto)
        self.assertIn(HOSTIL, e.hostil["cmdline"])

    def test_chaves_iguais_ao_catalogo(self):
        self.assertEqual(set(dpr.DETECTORES), ids_do_grupo("DPR"))

    def test_todos_sem_processo_coletado_nada(self):
        foto = self.fotografia(self.saida(10))
        for funcao in dpr.DETECTORES.values():
            self.assertEqual(funcao(foto, self.cfg, self.agora, Contexto()), [])

    def test_processo_limpo_nao_dispara_nada(self):
        limpo = self.proc(10)
        web = self.proc(20, exe="/usr/sbin/php-fpm8.3", comm="php-fpm8.3", usuario="www-data", uid=33)
        kthread = self.proc(2, ppid=0, exe=None, comm="kthreadd", cmdline=None, thread_de_kernel=True)
        kworker = self.proc(30, ppid=2, exe=None, comm="kworker/0:1", cmdline="[kworker/0:1]",
                            thread_de_kernel=True)
        atualizado = self.proc(40, exe="/usr/sbin/nginx", exe_apagado=True)
        for det in dpr.DETECTORES:
            self.assertEqual(self.rodar(det, limpo, web, kthread, kworker, atualizado, self.saida(10, alcance="privada")),
                             [], det)

    # ---- DPR-01 ----
    def test_dpr01_pasta_temporaria_com_saida_publica(self):
        p = self.proc(4242, exe="/tmp/.x/kdev", uid=0, usuario="root")
        eventos = self.rodar("DPR-01", p, self.saida(4242, ip="10.0.0.5", alcance="privada", porta=22),
                             self.saida(4242, ip="203.0.113.50"), self.saida(4242, ip="198.51.100.1", inicio=1))
        self.assertEqual(len(eventos), 1)
        e = eventos[0]
        self.conferir(e, "DPR-01")
        self.assertEqual(modelos.descongelar(e.entidade),
                         {"tipo": "processo", "pid": 4242, "inicio": 5242, "boot_id": self.fotografia().boot_id})
        self.assertEqual(e.resumo["exe"], "/tmp/.x/kdev")
        self.assertEqual(e.resumo["uid"], 0)
        self.assertEqual(e.resumo["ip_remoto"], "203.0.113.50")
        self.assertEqual(list(e.resumo["sinais"]), ["pasta_temporaria", "saida_ativa"])
        self.assertEqual(modelos.montar_alvo(e, "bloquear_saida"), {"ip": "203.0.113.50"})
        self.assertEqual(modelos.montar_alvo(e, "quarentena_arquivo"), {"caminho": "/tmp/.x/kdev"})
        self.assertEqual(len(e.fatos), 2)

    def test_dpr01_sem_conexao_coletada_nao_tem_ip(self):
        p = self.proc(4242, exe="/dev/shm/x")
        eventos = self.rodar("DPR-01", p, vazios=())
        self.assertNotIn("ip_remoto", eventos[0].resumo)
        with self.assertRaises(modelos.ContratoInvalido):
            modelos.montar_alvo(eventos[0], "bloquear_saida")

    def test_dpr01_protegido_ainda_emite_com_marca(self):
        p = self.proc(4242, exe="/tmp/nginx", unidade="nginx.service", uid=0, usuario="root")
        e = self.rodar("DPR-01", p)[0]
        self.assertTrue(e.resumo["protegido"])
        self.assertEqual(e.resumo["unidade"], "nginx.service")

    # ---- DPR-02 ----
    def test_dpr02_apagado_e_em_memoria(self):
        apagado = self.proc(50, exe="/home/ana/x", exe_apagado=True)
        memoria = self.proc(51, exe=None, exe_em_memoria=True, comm="x")
        eventos = self.rodar("DPR-02", apagado, memoria)
        self.assertEqual([e.entidade["pid"] for e in eventos], [50, 51])
        for e in eventos:
            self.conferir(e, "DPR-02")
        self.assertEqual(list(eventos[0].resumo["sinais"]), ["apagado"])
        self.assertEqual(list(eventos[1].resumo["sinais"]), ["memoria"])
        self.assertNotIn("exe", eventos[1].resumo)
        with self.assertRaises(modelos.ContratoInvalido):
            modelos.montar_alvo(eventos[1], "quarentena_arquivo")

    # ---- DPR-03 ----
    def test_dpr03_falso_thread(self):
        com_exe = self.proc(60, exe="/var/lib/x", cmdline=f"[kworker/0:2] {HOSTIL}"[:14] + "]", comm="x")
        pai_errado = self.proc(61, exe=None, ppid=1, comm="[kswapd0]", thread_de_kernel=True)
        eventos = self.rodar("DPR-03", com_exe, pai_errado)
        self.assertEqual([e.entidade["pid"] for e in eventos], [60, 61])
        self.conferir(eventos[1], "DPR-03")
        self.assertEqual(eventos[0].gravidade, "critica")

    # ---- DPR-04 ----
    def test_dpr04_shell_em_socket(self):
        sh = self.proc(70, exe="/usr/bin/bash", comm="bash", fd0="socket", fd1="socket", uid=33,
                       usuario="www-data")
        meio = self.proc(71, exe="/usr/bin/bash", comm="bash", fd0="socket", fd1="terminal")
        nao_shell = self.proc(72, exe="/usr/bin/sshd", comm="sshd", fd0="socket", fd1="socket")
        eventos = self.rodar("DPR-04", sh, meio, nao_shell)
        self.assertEqual([e.entidade["pid"] for e in eventos], [70])
        self.conferir(eventos[0], "DPR-04")
        self.assertIn("socket", eventos[0].resumo["sinais"])

    # ---- DPR-05 ----
    def test_dpr05_minerador_pela_linha_e_pelo_nome(self):
        linha = self.proc(80, exe="/opt/x/run", cmdline=f"./run -o stratum+tcp://pool:3333 {HOSTIL}")
        nome = self.proc(81, exe="/home/ana/xmrig", cmdline=f"./xmrig {HOSTIL}")
        eventos = self.rodar("DPR-05", linha, nome)
        self.assertEqual([e.entidade["pid"] for e in eventos], [80, 81])
        for e in eventos:
            self.conferir(e, "DPR-05")
            self.assertIn("minerador", e.resumo["sinais"])
            self.assertNotIn("stratum", json.dumps(modelos.descongelar(e.resumo)))

    # ---- DPR-06 ----
    def test_dpr06_pai_web_ou_usuario_web(self):
        php = self.proc(90, exe="/usr/sbin/php-fpm8.3", comm="php-fpm8.3", uid=33, usuario="www-data")
        filho = self.proc(91, ppid=90, exe="/usr/bin/dash", comm="sh", uid=0, usuario="root")
        nc = self.proc(92, ppid=1, exe="/usr/bin/nc.openbsd", comm="nc", uid=33, usuario="www-data")
        py = self.proc(93, ppid=1, exe="/usr/bin/python3.12", comm="python3", uid=33, usuario="www-data")
        vim = self.proc(94, ppid=90, exe="/usr/bin/vim", comm="vim", uid=33, usuario="www-data")
        eventos = self.rodar("DPR-06", php, filho, nc, py, vim, self.saida(92))
        self.assertEqual([e.entidade["pid"] for e in eventos], [91, 92, 93])
        for e in eventos:
            self.conferir(e, "DPR-06")
        self.assertEqual(eventos[1].resumo["ip_remoto"], "203.0.113.50")
        self.assertEqual(eventos[0].resumo["uid"], 0)

    def test_cmdline_nulo_nao_vai_a_hostil(self):
        p = self.proc(100, exe="/tmp/x", cmdline=None)
        self.assertEqual(self.rodar("DPR-01", p)[0].hostil, {})

    def test_ordem_estavel(self):
        a, b = self.proc(200, exe="/tmp/a"), self.proc(9, exe="/tmp/b")
        self.assertEqual([e.id for e in self.rodar("DPR-01", a, b)], [e.id for e in self.rodar("DPR-01", b, a)])
