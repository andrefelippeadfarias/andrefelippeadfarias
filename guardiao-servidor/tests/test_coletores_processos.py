from __future__ import annotations

import re

from guardiao import modelos
from guardiao.coletores import processos
from tests.base import Base

R = "reais/proc/"


def _bytes_do_hexdump(texto: str) -> bytes:
    saida = b""
    for linha in texto.splitlines():
        partes = linha.split("|")[0].split()
        saida += bytes(int(p, 16) for p in partes[1:])
    return saida


class TestAnalisadores(Base):
    def test_stat_com_parenteses_no_nome(self):
        s = processos._analisar_stat(self.amostra(R + "comm-com-espaco-e-parenteses/stat.txt").decode())
        self.assertEqual((s["pid"], s["comm"], s["ppid"], s["estado"], s["inicio"]),
                         (4563, "mau) S 1 (x", 4553, "S", 120535))

    def test_stat_thread_de_kernel(self):
        s = processos._analisar_stat(self.amostra(R + "thread-de-kernel/stat.txt").decode())
        self.assertTrue(s["flags"] & processos.PF_KTHREAD)
        self.assertEqual((s["pid"], s["ppid"]), (2, 0))

    def test_stat_estado_estranho_e_malformado(self):
        self.assertEqual(processos._analisar_stat("9 (x) W 1 0 0 0 0 0 0 0 0 0 1 2 0 0 0 0 0 0 7")["estado"], "?")
        for ruim in ("", "9 x S 1", "9 (x) S 1"):
            with self.assertRaises((ValueError, IndexError)):
                processos._analisar_stat(ruim)

    def test_status(self):
        st = processos._analisar_status(self.amostra(R + "processo-python-comum/status.txt").decode())
        self.assertIn("uid", st)
        self.assertEqual(processos._analisar_status("Uid:\t5\t6\t6\t6\n")["mem_kb"], 0)
        with self.assertRaises(KeyError):
            processos._analisar_status("Name: x\n")

    def test_cmdline(self):
        dados = _bytes_do_hexdump(self.amostra(R + "processo-python-comum/cmdline.hexdump.txt").decode())
        self.assertEqual(processos._analisar_cmdline(dados), "python3 comum.py arg com espaco  --opcao=valor")
        self.assertIsNone(processos._analisar_cmdline(b""))
        self.assertEqual(len(processos._analisar_cmdline(b"a" * 99999)), modelos.LIMITE_HOSTIL)

    def test_exe(self):
        apagado = self.amostra(R + "binario-apagado/readlink-exe.txt").decode().strip()
        exe, ap, mem = processos._analisar_exe(apagado)
        self.assertTrue(ap and not mem and exe.endswith("sleep-apagado"))
        exe, ap, mem = processos._analisar_exe(self.amostra(R + "binario-em-memoria/readlink-exe.txt").decode().strip())
        self.assertEqual((exe, ap, mem), (None, True, True))
        self.assertEqual(processos._analisar_exe(None), (None, False, False))
        self.assertEqual(processos._analisar_exe("/dev/shm/x")[2], True)
        self.assertIsNone(processos._analisar_exe("relativo")[0])

    def test_tipo_fd(self):
        casos = {"socket:[1]": "socket", "pipe:[2]": "pipe", "/dev/null": "nulo", "/dev/pts/0": "terminal",
                 "/var/log/x": "arquivo", "anon_inode:[eventfd]": "outro"}
        for alvo, esperado in casos.items():
            self.assertEqual(processos._tipo_fd(alvo), esperado)

    def test_passwd(self):
        self.assertEqual(processos._analisar_passwd("root:x:0:0::/:/bin/sh\nlixo\nb:x:z:1\nc:x:0:0\n"), {0: "root"})


class TestColetor(Base):
    def coletar(self, **kw):
        return processos.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def proc_real(self, pid: int, pasta: str):
        """Monta /proc/<pid> a partir de uma amostra real (stat, status, comm, cmdline, links)."""
        s, base = self.sim, f"/proc/{pid}"
        s.arquivo(base + "/stat", self.amostra(R + pasta + "/stat.txt"))
        s.arquivo(base + "/status", self.amostra(R + pasta + "/status.txt"))
        try:
            s.arquivo(base + "/comm", self.amostra(R + pasta + "/comm.txt"))
        except OSError:
            pass
        s.arquivo(base + "/cmdline", _bytes_do_hexdump(self.amostra(R + pasta + "/cmdline.hexdump.txt").decode()))
        for linha in self.amostra(R + pasta + "/links.txt").decode().splitlines():
            m = re.search(r"/proc/\d+/(\S+) -> (.*)$", linha)
            if m:
                s.link(base + "/" + m.group(1), m.group(2))

    def simples(self, pid, stat_extra="", exe="/usr/bin/x", cgroup="0::/system.slice/nginx.service\n"):
        s, base = self.sim, f"/proc/{pid}"
        s.arquivo(base + "/stat", f"{pid} (x) S 1 0 0 0 -1 0 0 0 0 0 7 3 0 0 20 0 1 0 500 0 0{stat_extra}\n")
        s.arquivo(base + "/status", "Uid:\t1000\t1000\t1000\t1000\nVmRSS:\t 42 kB\n")
        s.arquivo(base + "/cmdline", b"x\x00-y\x00")
        s.arquivo(base + "/comm", "x\n")
        if cgroup is not None:
            s.arquivo(base + "/cgroup", cgroup)
        if exe:
            s.link(base + "/exe", exe)
        s.link(base + "/cwd", "/srv")
        s.link(base + "/fd/0", "/dev/pts/1")
        s.link(base + "/fd/1", "pipe:[5]")

    def por(self, c):
        return {f.chave: f.dados for f in c.fatos}

    def test_amostras_reais(self):
        self.sim.arquivo("/etc/passwd", "root:x:0:0:root:/root:/bin/bash\n")
        self.proc_real(2, "thread-de-kernel")
        self.proc_real(4558, "binario-apagado")
        self.proc_real(4563, "comm-com-espaco-e-parenteses")
        self.proc_real(4570, "processo-python-comum")
        self.proc_real(4571, "binario-em-memoria")
        self.sim.pasta("/proc/sys")
        self.sim.arquivo("/proc/uptime", "1 1\n")
        c = self.coletar()
        self.assertEqual(processos.TIPOS, modelos.tipos_do_coletor("processos"))
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        fatos = {f.dados["pid"]: f for f in c.fatos}
        self.assertEqual(len(fatos), 5)
        k = fatos[2].dados
        self.assertTrue(k["thread_de_kernel"])
        self.assertEqual((k["exe"], k["cmdline"], k["usuario"]), (None, None, "root"))
        ap = fatos[4558].dados
        self.assertTrue(ap["exe_apagado"])
        self.assertEqual((ap["fd0"], ap["fd1"], ap["fd2"]), ("socket", "nulo", "nulo"))
        self.assertEqual(fatos[4563].dados["comm"], "mau) S 1 (x")
        self.assertEqual(fatos[4563].chave, "4563-120535")
        self.assertTrue(fatos[4571].dados["exe_em_memoria"])
        self.assertIsNone(fatos[4571].dados["exe"])
        for f in c.fatos:
            self.assertIsNone(f.dados["cpu_pct"])

    def test_cpu_pct_e_cgroup(self):
        self.simples(10)
        memoria = {}
        self.coletar(memoria=memoria)
        self.assertEqual(memoria["cpu"], {"10-500": 10})
        self.sim.arquivo("/proc/10/stat", "10 (x) S 1 0 0 0 -1 0 0 0 0 0 57 3 0 0 20 0 1 0 500 0 0\n")
        self.avancar(10)
        d = self.por(self.coletar(memoria=memoria))["10-500"]
        self.assertEqual(d["cpu_pct"], 5.0)
        self.assertEqual((d["unidade"], d["em_conteiner"], d["usuario"]), ("nginx.service", False, None))
        self.assertEqual((d["fd0"], d["fd1"], d["fd2"], d["cwd"], d["mem_kb"]), ("terminal", "pipe", "fechado", "/srv", 42))

    def test_conteiner_sem_cgroup_sem_comm(self):
        self.simples(11, cgroup="0::/system.slice/docker-abc.scope\n")
        self.simples(12, cgroup=None, exe=None)
        self.sim.caminho("/proc/12/comm").unlink()
        d = self.por(self.coletar())
        self.assertTrue(d["11-500"]["em_conteiner"])
        self.assertEqual((d["12-500"]["cgroup"], d["12-500"]["comm"], d["12-500"]["exe"]), (None, "x", None))

    def test_processo_que_some_e_lixo_em_proc(self):
        self.simples(20)
        self.sim.pasta("/proc/21")  # sumiu: sem stat
        self.sim.pasta("/proc/self")
        self.sim.arquivo("/proc/22/stat", "lixo")
        self.sim.arquivo("/proc/22/status", "Uid:\t0\t0\n")
        self.sim.arquivo("/proc/22/cmdline", "")
        c = self.coletar()
        self.assertEqual(list(self.por(c)), ["20-500"])
        self.assertEqual((c.erros, c.descartados), ({}, {}))

    def test_fd_ilegivel(self):
        self.simples(30)
        self.sim.arquivo("/proc/30/fd/2", "não é link")
        self.assertEqual(self.por(self.coletar())["30-500"]["fd2"], "desconhecido")

    def test_proc_vazio_e_ausente(self):
        c = self.coletar()
        self.assertEqual(c.erros, {"processo": "/proc ilegível"})
        self.sim.pasta("/proc")
        c = self.coletar()
        self.assertEqual((c.erros, c.fatos, c.coletados), ({}, [], ("processo",)))

    def test_teto(self):
        self.sim.pasta("/proc")
        velho = processos.MAX_PROCESSOS
        processos.MAX_PROCESSOS = 2
        try:
            for pid in (1, 2, 3):
                self.sim.pasta(f"/proc/{pid}")
            self.assertIn("mais de 2", self.coletar().erros["processo"])
        finally:
            processos.MAX_PROCESSOS = velho

    def test_pedido_parcial(self):
        self.simples(40)
        c = self.coletar(tipos=("outro",))
        self.assertEqual((c.fatos, c.coletados), ([], ()))

    def test_exe_confere(self):
        self.sim.arquivo("/usr/bin/x", b"ELF", 0o755)
        self.simples(50)                       # exe /usr/bin/x existe
        self.simples(51, exe="/usr/bin/nao-existe")
        self.simples(52, exe="/usr/bin/x (deleted)")
        self.simples(53, exe="/memfd:mau (deleted)")
        self.simples(54, exe=None)
        d = self.por(self.coletar())
        self.assertTrue(d["50-500"]["exe_confere"])
        for chave in ("51-500", "52-500", "53-500", "54-500"):
            self.assertIs(d[chave]["exe_confere"], False, chave)
