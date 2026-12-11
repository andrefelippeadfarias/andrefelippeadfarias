from __future__ import annotations

from unittest import mock

from guardiao import modelos
from guardiao.coletores import maquina
from guardiao.sistema import Espaco
from tests.base import Base

A = "coletores/maquina/"


class TestAnalisadores(Base):
    def test_os_release(self):
        v = maquina._analisar_os_release(self.amostra(A + "os-release.txt").decode() + "# c\nsem_igual\nX='y'\n")
        self.assertEqual((v["ID"], v["VERSION_ID"], v["PRETTY_NAME"], v["X"]), ("ubuntu", "24.04", "Ubuntu 24.04.1 LTS", "y"))

    def test_meminfo_cpus_uptime_carga(self):
        m = maquina._analisar_meminfo(self.amostra(A + "meminfo.txt").decode() + "Lixo: abc\n")
        self.assertEqual((m["MemTotal"], m["HugePages_Total"]), (8029036, 0))
        self.assertNotIn("Lixo", m)
        self.assertEqual(maquina._analisar_cpus(self.amostra(A + "cpuinfo.txt").decode()), 2)
        self.assertEqual(maquina._analisar_uptime(self.amostra("reais/proc/uptime.txt").decode()), 1206)
        for ruim in ("", "-5 1", "abc"):
            with self.assertRaises((ValueError, IndexError)):
                maquina._analisar_uptime(ruim)
        with self.assertRaises(ValueError):
            maquina._analisar_carga("-1 0 0")

    def test_elf(self):
        cab = b"\x7fELF\x02\x01\x01" + b"\x00" * 11 + b"\x3e\x00"
        self.assertEqual(maquina._arquitetura_elf(cab), "x86_64")
        self.assertIsNone(maquina._arquitetura_elf(b"MZ" + b"\x00" * 30))
        self.assertEqual(maquina._arquitetura_elf(b"\x7fELF\x02\x02\x01" + b"\x00" * 11 + b"\x00\xb7"), "aarch64")

    def test_timedatectl(self):
        d = maquina._analisar_timedatectl(self.amostra(A + "timedatectl.txt").decode())
        self.assertEqual(d, {"sincronizado": True, "ntp_ligado": True, "fuso": "America/Sao_Paulo"})
        for ruim in ("", "NTP=yes\n", "NTP=yes\nNTPSynchronized=no\nTimezone=\n"):
            with self.assertRaises(ValueError):
                maquina._analisar_timedatectl(ruim)

    def test_mounts_reais(self):
        m = maquina._analisar_mounts(self.amostra("reais/proc/self-mounts.txt").decode())
        self.assertIn(("/dev/vda", "/", "ext4", m[5][3]), m)
        self.assertEqual(maquina._montagem_de(m, "/tmp")[1], "/")
        self.assertEqual(maquina._montagem_de(m, "/dev/shm")[2], "tmpfs")
        proprias = maquina._analisar_mounts(self.amostra(A + "mounts.txt").decode())
        self.assertIn("/mnt/com espaco", [x[1] for x in proprias])
        self.assertIsNone(maquina._montagem_de([], "/tmp"))

    def test_valor_sysctl(self):
        self.assertEqual(maquina._valor_sysctl("2\n"), ("2", 2))
        self.assertEqual(maquina._valor_sysctl("-1\n"), ("-1", -1))
        self.assertEqual(maquina._valor_sysctl("32768\t60999\n"), ("32768 60999", None))
        self.assertEqual(maquina._valor_sysctl("9999999999\n"), ("9999999999", 9999999999))


class TestColetor(Base):
    def preparar(self):
        s = self.sim
        s.arquivo("/proc/sys/kernel/random/boot_id", self.amostra("reais/proc/boot_id.txt"))
        s.arquivo("/proc/sys/kernel/hostname", "web01\n")
        s.arquivo("/proc/sys/kernel/osrelease", "6.8.0-45-generic\n")
        s.arquivo("/proc/sys/kernel/arch", "x86_64\n")
        s.arquivo("/etc/os-release", self.amostra(A + "os-release.txt"))
        s.arquivo("/proc/uptime", self.amostra("reais/proc/uptime.txt"))
        s.arquivo("/proc/loadavg", "0.52 0.40 0.30 1/200 999\n")
        s.arquivo("/proc/meminfo", self.amostra(A + "meminfo.txt"))
        s.arquivo("/proc/cpuinfo", self.amostra(A + "cpuinfo.txt"))
        s.arquivo("/proc/self/mounts", self.amostra(A + "mounts.txt"))
        s.pasta("/var/tmp")
        s.pasta("/mnt/com espaco")
        s.programar("timedatectl", self.amostra(A + "timedatectl.txt").decode())
        s.pasta("/run/systemd/timesync")
        for chave in maquina.CHAVES_SYSCTL[:-1]:
            s.arquivo("/proc/sys/" + chave.replace(".", "/"), "1\n")

    def coletar(self, **kw):
        return maquina.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def test_tudo(self):
        self.preparar()
        self.sim.arquivo("/run/reboot-required", "")
        c = self.coletar()
        self.assertEqual(maquina.TIPOS, modelos.tipos_do_coletor("maquina"))
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        self.assertEqual(c.coletados, maquina.TIPOS)
        m = self.por(c, "maquina")["maquina"]
        self.assertEqual((m["hostname"], m["distro_id"], m["cpus"], m["ligado_s"], m["arquitetura"]),
                         ("web01", "ubuntu", 2, 1206, "x86_64"))
        self.assertEqual(m["mem_disponivel_kb"], 6123456)
        self.assertTrue(m["reinicio_pendente"])
        r = self.por(c, "relogio")["relogio"]
        self.assertEqual(r["servico"], "systemd-timesyncd.service")
        discos = self.por(c, "disco")
        self.assertEqual(sorted(discos), ["/", "/mnt/com%20espaco", "/var/tmp"])
        self.assertTrue(discos["/mnt/com%20espaco"]["somente_leitura"])
        mont = self.por(c, "montagem")
        self.assertEqual(sorted(mont), sorted(maquina.PASTAS_MONTAGEM))
        self.assertFalse(mont["/tmp"]["separada"])
        self.assertTrue(mont["/var/tmp"]["separada"] and mont["/var/tmp"]["noexec"])
        self.assertTrue(mont["/dev/shm"]["nodev"] and not mont["/dev/shm"]["noexec"])
        sysctl = self.por(c, "sysctl")
        self.assertEqual(len(sysctl), len(maquina.CHAVES_SYSCTL) - 1)
        self.assertNotIn(maquina.CHAVES_SYSCTL[-1], sysctl)
        self.assertEqual(sysctl["kernel.sysrq"]["inteiro"], 1)

    def test_boot_em(self):
        self.preparar()
        from guardiao import tempo
        m = self.por(self.coletar(tipos=("maquina",)), "maquina")["maquina"]
        self.assertEqual(tempo.epoch(self.agora) - tempo.epoch(m["boot_em"]), 1206)
        self.assertFalse(m["reinicio_pendente"])

    def test_sem_arch_usa_elf_e_sem_tudo_desconhecida(self):
        self.preparar()
        (self.sim.caminho("/proc/sys/kernel/arch")).unlink()
        self.sim.arquivo("/usr/bin/env", b"\x7fELF\x02\x01\x01" + b"\x00" * 11 + b"\xb7\x00" + b"\x00" * 40)
        self.assertEqual(self.por(self.coletar(tipos=("maquina",)), "maquina")["maquina"]["arquitetura"], "aarch64")
        self.sim.arquivo("/usr/bin/env", b"lixo")
        self.assertEqual(self.por(self.coletar(tipos=("maquina",)), "maquina")["maquina"]["arquitetura"],
                         "desconhecida")

    def test_maquina_arquivo_faltando_ou_malformado(self):
        self.preparar()
        self.sim.caminho("/proc/meminfo").unlink()
        c = self.coletar(tipos=("maquina",))
        self.assertEqual(c.erros, {"maquina": "leitura indisponível"})
        self.preparar_boot("nao-e-id!")
        self.preparar_boot("")

    def preparar_boot(self, texto):
        self.preparar()
        self.sim.arquivo("/proc/sys/kernel/random/boot_id", texto)
        self.assertIn("maquina", self.coletar(tipos=("maquina",)).erros)

    def test_os_release_incompleto(self):
        self.preparar()
        self.sim.arquivo("/etc/os-release", "NAME=x\n")
        self.assertIn("maquina", self.coletar(tipos=("maquina",)).erros)

    def test_relogio_ausente_erro_vazio_malformado(self):
        self.preparar()
        self.sim.programar("timedatectl", ausente=True)
        self.assertEqual(self.coletar(tipos=("relogio",)).erros, {"relogio": "ferramenta ausente"})
        self.sim.programar("timedatectl", codigo=1)
        self.assertEqual(self.coletar(tipos=("relogio",)).erros, {"relogio": "código de saída 1"})
        self.sim.programar("timedatectl", "")
        self.assertIn("relogio", self.coletar(tipos=("relogio",)).erros)
        self.sim.programar("timedatectl", "Timezone=UTC\nNTP=no\nNTPSyn")
        self.assertIn("relogio", self.coletar(tipos=("relogio",)).erros)
        self.sim.programar("timedatectl", "Timezone=UTC\nNTP=no\nNTPSynchronized=no\n")
        c = self.coletar(tipos=("relogio",))
        self.assertEqual(self.por(c, "relogio")["relogio"]["servico"], None)

    def test_pedido_parcial_nao_roda_comando(self):
        self.preparar()
        c = self.coletar(tipos=("sysctl", "montagem"))
        self.assertEqual(self.sim.comandos("timedatectl"), [])
        self.assertEqual(c.coletados, ("montagem", "sysctl"))
        self.assertEqual({f.tipo for f in c.fatos}, {"montagem", "sysctl"})

    def test_montagens_ilegiveis_ou_vazias(self):
        self.preparar()
        self.sim.arquivo("/proc/self/mounts", "")
        c = self.coletar(tipos=("disco", "montagem"))
        self.assertEqual(set(c.erros), {"disco", "montagem"})
        self.sim.arquivo("/proc/self/mounts", "x / ext4 rw 0 0\n" * (maquina.LIMITE_MONTAGENS + 1))
        self.assertEqual(set(self.coletar(tipos=("disco",)).erros), {"disco"})

    def test_montagens_reais_do_conteiner(self):
        self.preparar()
        self.sim.arquivo("/proc/self/mounts", self.amostra("reais/proc/self-mounts.txt"))
        for p in ("/opt/claude-code", "/opt/env-runner"):
            self.sim.pasta(p)
        c = self.coletar(tipos=("disco", "montagem"))
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        self.assertEqual(sorted(self.por(c, "disco")), ["/", "/opt/claude-code", "/opt/env-runner"])
        self.assertTrue(self.por(c, "montagem")["/dev/shm"]["separada"])

    def test_disco_ilegivel_e_valores(self):
        self.preparar()
        self.sim.caminho("/mnt/com espaco").rmdir()
        self.assertEqual(self.coletar(tipos=("disco",)).erros, {"disco": "espaço em disco ilegível"})
        self.sim.pasta("/mnt/com espaco")
        with mock.patch.object(type(self.amb.leitor), "espaco", return_value=Espaco(0, 0, 0, 0)):
            d = self.por(self.coletar(tipos=("disco",)), "disco")["/"]
        self.assertEqual((d["uso_pct"], d["inodes_uso_pct"]), (0, None))
        with mock.patch.object(type(self.amb.leitor), "espaco", return_value=Espaco(4096, 1024, 100, 25)):
            d = self.por(self.coletar(tipos=("disco",)), "disco")["/"]
        self.assertEqual((d["total_kb"], d["livre_kb"], d["uso_pct"], d["inodes_uso_pct"]), (4, 1, 75, 75))

    def test_montado_por_cima_vale_o_ultimo(self):
        self.preparar()
        self.sim.arquivo("/proc/self/mounts", "/dev/sda1 / ext4 rw 0 0\n/dev/sdc /srv ext4 rw 0 0\n"
                                              "tmpfs /srv tmpfs rw 0 0\n")
        self.assertEqual(sorted(self.por(self.coletar(tipos=("disco",)), "disco")), ["/"])

    def test_montagem_falha_interna(self):
        self.preparar()
        with mock.patch.object(maquina, "_montagem", side_effect=KeyError("x")):
            self.assertEqual(self.coletar(tipos=("montagem",)).erros, {"montagem": "leitura indisponível"})

    def test_os_release_link_do_debian(self):
        self.preparar()
        self.sim.caminho("/etc/os-release").unlink()
        self.sim.arquivo("/usr/lib/os-release", self.amostra(A + "os-release.txt"))
        self.sim.link("/etc/os-release", "../usr/lib/os-release")
        c = self.coletar(tipos=("maquina",))
        self.assertEqual(c.erros, {})
        self.assertEqual(self.por(c, "maquina")["maquina"]["distro_id"], "ubuntu")

    def test_os_release_so_em_usr_lib_ou_em_lugar_nenhum(self):
        self.preparar()
        self.sim.caminho("/etc/os-release").unlink()
        self.assertEqual(self.coletar(tipos=("maquina",)).erros, {"maquina": "leitura indisponível"})
        self.sim.arquivo("/usr/lib/os-release", self.amostra(A + "os-release.txt"))
        c = self.coletar(tipos=("maquina",))
        self.assertEqual(c.erros, {})
        self.assertEqual(self.por(c, "maquina")["maquina"]["distro_versao"], "24.04")

    def test_montagens_do_processo_1_vencem(self):
        self.preparar()
        x = "/dev/sda1 / ext4 rw 0 0\n"
        self.sim.arquivo("/proc/1/mounts", x)
        self.sim.arquivo("/proc/self/mounts", x + "/dev/sda1 /usr ext4 ro 0 0\n/dev/sda1 /home ext4 ro 0 0\n"
                                              "/dev/sda1 /var/tmp ext4 ro 0 0\n")
        self.sim.pasta("/usr")
        self.sim.pasta("/home")
        c = self.coletar(tipos=("disco", "montagem"))
        self.assertEqual(c.erros, {})
        self.assertEqual(sorted(self.por(c, "disco")), ["/"])
        # "montagem" não tem /home no catálogo; /var/tmp faz o mesmo papel.
        self.assertFalse(self.por(c, "montagem")["/var/tmp"]["separada"])

    def test_proc_self_como_link(self):
        self.preparar()
        self.sim.caminho("/proc/self/mounts").unlink()
        self.sim.caminho("/proc/self").rmdir()
        self.sim.arquivo("/proc/4242/mounts", "/dev/sda1 / ext4 rw 0 0\n")
        self.sim.link("/proc/self", "4242")
        c = self.coletar(tipos=("disco", "montagem"))
        self.assertEqual(c.erros, {})
        self.assertEqual(sorted(self.por(c, "disco")), ["/"])

    def test_proc_1_vazio_usa_o_segundo_e_os_dois_vazios_erram(self):
        self.preparar()
        self.sim.arquivo("/proc/1/mounts", "")
        self.sim.arquivo("/proc/self/mounts", "/dev/sda1 / ext4 rw 0 0\n")
        c = self.coletar(tipos=("disco", "montagem"))
        self.assertEqual(c.erros, {})
        self.sim.arquivo("/proc/self/mounts", "")
        self.assertEqual(self.coletar(tipos=("disco", "montagem")).erros,
                         {"disco": "montagens ilegíveis", "montagem": "montagens ilegíveis"})

    def test_sysctl_ilegivel(self):
        self.preparar()
        chave = maquina.CHAVES_SYSCTL[0]
        caminho = "/proc/sys/" + chave.replace(".", "/")
        self.sim.caminho(caminho).unlink()
        self.sim.pasta(caminho)  # pasta no lugar do arquivo: OSError que não é "não existe"
        self.assertEqual(self.coletar(tipos=("sysctl",)).erros, {"sysctl": "sysctl ilegível"})

    def test_relogio_falha_inesperada(self):
        self.preparar()
        with mock.patch.object(maquina, "_analisar_timedatectl", side_effect=KeyError("x")):
            self.assertEqual(self.coletar(tipos=("relogio",)).erros, {"relogio": "leitura indisponível"})
