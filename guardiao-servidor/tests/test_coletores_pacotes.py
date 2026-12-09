from __future__ import annotations

import os

from guardiao import modelos, tempo
from guardiao.coletores import pacotes
from tests.base import Base

R = "reais/pacotes/"
A = "coletores/pacotes/"


class TestAnalisadores(Base):
    def texto(self, caminho):
        return self.amostra(caminho).decode()

    def test_apt_get_real(self):
        todos, seg = pacotes._analisar_apt(self.texto(R + "apt-get-s-upgrade.txt"))
        self.assertEqual((len(todos), len(seg)), (103, 90))
        self.assertIn("libc6", seg)
        self.assertIn("docker-ce", todos)
        self.assertNotIn("docker-ce", seg)

    def test_apt_list_real(self):
        todos, seg = pacotes._analisar_apt(self.texto(R + "apt-list-upgradable.txt"))
        self.assertIn("dbus", seg)
        self.assertIn("docker-ce", todos)
        self.assertNotIn("docker-ce", seg)
        self.assertNotIn("Listing...", todos)

    def test_apt_nada_e_malformado(self):
        self.assertEqual(pacotes._analisar_apt(self.texto(A + "apt-get-s-upgrade-nada.txt")), ([], []))
        for ruim in ("", "lixo\nqualquer\n", "Reading package lists...\n"):
            with self.assertRaises(ValueError):
                pacotes._analisar_apt(ruim)

    def test_dpkg_real_e_misto(self):
        d = pacotes._analisar_dpkg(self.texto(R + "dpkg-query-W.txt"))
        self.assertEqual(d["auditd"], (True, "1:3.1.2-2.1ubuntu0.1"))
        m = pacotes._analisar_dpkg(self.texto(A + "dpkg-query-W-misto.txt"))
        self.assertEqual(m["unattended-upgrades"], (False, None))
        self.assertEqual(m["openssl"], (True, "3.0.13-0ubuntu3.4"))
        self.assertNotIn("linha quebrada", m)
        for ruim in ("", "so\tdois\n"):
            with self.assertRaises(ValueError):
                pacotes._analisar_dpkg(ruim)

    def test_verificar_real(self):
        self.assertEqual(pacotes._analisar_verificar(self.texto(R + "dpkg-verify-hello.txt")),
                         [("??5??????", "/usr/bin/hello")])
        self.assertEqual(pacotes._analisar_verificar(self.texto(R + "dpkg-verify-conffile.txt")), [])
        red = pacotes._analisar_verificar(self.texto(R + "dpkg-verify-reduzido.txt"))
        self.assertEqual(len(red), 13)
        sem_root = pacotes._analisar_verificar(self.texto(R + "dpkg-verify-sem-root.txt"))
        self.assertNotIn("/etc/sudoers", [x[1] for x in sem_root])

    def test_needrestart(self):
        self.assertEqual(pacotes._analisar_needrestart(self.texto(R + "needrestart-b.txt"))["ksta"], 0)
        self.assertIsNone(pacotes._analisar_needrestart(self.texto(R + "needrestart-b-sem-root.txt"))["ksta"])
        d = pacotes._analisar_needrestart(self.texto(A + "needrestart-kernel-pendente.txt"))
        self.assertEqual(d, {"ksta": 3, "servicos": ["nginx.service", "ssh.service"]})

    def test_periodic(self):
        self.assertEqual(pacotes._analisar_periodic(self.texto(R + "20auto-upgrades.txt")),
                         {"Update-Package-Lists": "1", "Unattended-Upgrade": "1"})


class TestColetor(Base):
    def preparar(self, needrestart=A + "needrestart-kernel-pendente.txt"):
        s = self.sim
        s.programar("apt_atualizaveis", self.amostra(R + "apt-get-s-upgrade.txt").decode())
        s.programar("dpkg_pacotes", self.amostra(R + "dpkg-query-W.txt").decode())
        s.programar("dpkg_verificar", self.amostra(R + "dpkg-verify-reduzido.txt").decode())
        if needrestart:
            s.programar("needrestart", self.amostra(needrestart).decode())
        s.arquivo("/etc/apt/apt.conf.d/20auto-upgrades", self.amostra(R + "20auto-upgrades.txt"))
        s.arquivo("/var/lib/apt/periodic/update-success-stamp", "")
        t = tempo.epoch(self.agora) - 30 * 3600
        os.utime(s.caminho("/var/lib/apt/periodic/update-success-stamp"), (t, t))

    def coletar(self, **kw):
        return pacotes.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def test_tudo(self):
        self.preparar()
        self.sim.arquivo("/run/reboot-required", "")
        c = self.coletar()
        self.assertEqual(pacotes.TIPOS, modelos.tipos_do_coletor("pacotes"))
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        self.assertEqual(c.coletados, pacotes.TIPOS)
        r = self.por(c, "pacotes")["pacotes"]
        self.assertEqual((r["pendentes"], r["pendentes_seguranca"], len(r["lista_seguranca"])), (103, 90, 50))
        self.assertTrue(r["automaticas_instaladas"])
        self.assertTrue(r["automaticas_ligadas"])
        self.assertEqual(r["idade_lista_h"], 30)
        self.assertTrue(r["reinicio_pendente"] and r["needrestart"] and r["kernel_pendente"])
        self.assertEqual(r["servicos_pendentes"], ["nginx.service", "ssh.service"])
        p = self.por(c, "pacote")
        self.assertEqual(sorted(p), sorted(pacotes.INTERESSE))
        self.assertEqual(p["auditd"]["versao"], "1:3.1.2-2.1ubuntu0.1")
        self.assertEqual((p["nginx"]["instalado"], p["nginx"]["versao"]), (False, None))
        alt = self.por(c, "pacote_alterado")
        self.assertIn("/usr/bin/hello", alt)
        self.assertNotIn("/etc/bash.bashrc", alt)
        self.assertTrue(alt["/usr/bin/hello"]["soma_difere"])
        self.assertEqual(len(self.sim.comandos("dpkg_pacotes")), 1)

    def test_needrestart_real_sem_root_e_ausente(self):
        for amostra, kernel in ((R + "needrestart-b.txt", None), (R + "needrestart-b-sem-root.txt", None)):
            self.preparar(amostra)
            r = self.por(self.coletar(tipos=("pacotes",)), "pacotes")["pacotes"]
            self.assertEqual(r["kernel_pendente"], kernel)
            self.assertEqual(r["needrestart"], amostra.endswith("b.txt"))
        self.sim.programar("needrestart", "NEEDRESTART-KSTA: 1\n")
        self.assertFalse(self.por(self.coletar(tipos=("pacotes",)), "pacotes")["pacotes"]["kernel_pendente"])
        self.sim.programar("needrestart", ausente=True)
        r = self.por(self.coletar(tipos=("pacotes",)), "pacotes")["pacotes"]
        self.assertEqual((r["needrestart"], r["kernel_pendente"], r["servicos_pendentes"]), (False, None, []))

    def test_sem_carimbo_lista_e_sem_auto(self):
        self.preparar(None)
        self.sim.caminho("/var/lib/apt/periodic/update-success-stamp").unlink()
        self.sim.caminho("/etc/apt/apt.conf.d/20auto-upgrades").unlink()
        self.sim.programar("dpkg_pacotes", self.amostra(A + "dpkg-query-W-misto.txt").decode())
        c = self.coletar(tipos=("pacotes",))
        r = self.por(c, "pacotes")["pacotes"]
        self.assertEqual((r["idade_lista_h"], r["automaticas_ligadas"], r["automaticas_instaladas"]),
                         (None, False, False))
        self.assertFalse(r["reinicio_pendente"])
        self.sim.pasta("/var/lib/apt/lists")
        t = tempo.epoch(self.agora) + 60  # no futuro conta zero
        os.utime(self.sim.caminho("/var/lib/apt/lists"), (t, t))
        self.sim.arquivo("/etc/apt/apt.conf.d/20auto-upgrades",
                         'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "0";\n')
        r = self.por(self.coletar(tipos=("pacotes",)), "pacotes")["pacotes"]
        self.assertEqual((r["idade_lista_h"], r["automaticas_ligadas"]), (0, False))

    def test_ferramentas_ausentes_e_codigos(self):
        c = self.coletar()
        self.assertEqual(c.erros, {"pacotes": "ferramenta ausente", "pacote": "ferramenta ausente",
                                   "pacote_alterado": "ferramenta ausente"})
        self.preparar()
        self.sim.programar("apt_atualizaveis", "E: falhou\n", codigo=100)
        self.sim.programar("dpkg_pacotes", "", codigo=2)
        self.sim.programar("dpkg_verificar", esgotou=True)
        c = self.coletar()
        self.assertEqual(c.erros, {"pacotes": "código de saída 100", "pacote": "código de saída 2",
                                   "pacote_alterado": "tempo esgotado"})
        self.assertEqual(c.fatos, [])

    def test_saida_vazia_e_malformada(self):
        self.preparar()
        self.sim.programar("apt_atualizaveis", "")
        self.sim.programar("dpkg_pacotes", "lixo sem tab\n")
        self.sim.programar("dpkg_verificar", "")
        c = self.coletar()
        self.assertEqual(c.erros, {"pacotes": "saída do apt não reconhecida", "pacote": "lista de pacotes vazia"})
        self.assertEqual(c.coletados, ("pacote_alterado",))
        self.preparar()
        self.sim.programar("apt_atualizaveis", "x" * (3 * 1024 * 1024))
        self.assertEqual(self.coletar(tipos=("pacotes",)).erros, {"pacotes": "saída truncada"})

    def test_dpkg_falha_derruba_resumo_com_motivo(self):
        self.preparar()
        self.sim.programar("dpkg_pacotes", ausente=True)
        self.assertEqual(self.coletar(tipos=("pacotes",)).erros, {"pacotes": "ferramenta ausente"})

    def test_alterados_demais_e_caminho_ruim(self):
        self.preparar()
        self.sim.programar("dpkg_verificar", "??5??????   /x\n" * (pacotes.MAX_ALTERADOS + 1))
        self.assertIn("pacote_alterado", self.coletar(tipos=("pacote_alterado",)).erros)
        self.sim.programar("dpkg_verificar", "??5??????   /" + "a" * 13000 + "\n")
        self.assertEqual(self.coletar(tipos=("pacote_alterado",)).erros,
                         {"pacote_alterado": "leitura indisponível"})

    def test_erro_generico_vira_leitura_indisponivel(self):
        self.assertEqual(pacotes._motivo_de(OSError("x")), "leitura indisponível")
        self.assertEqual(pacotes._motivo_de(ValueError("texto qualquer")), "leitura indisponível")

    def test_pedido_parcial_nao_roda_a_mais(self):
        self.preparar()
        c = self.coletar(tipos=("pacote",))
        self.assertEqual(c.coletados, ("pacote",))
        self.assertEqual(self.sim.comandos("apt_atualizaveis"), [])
        self.assertEqual(self.sim.comandos("dpkg_verificar"), [])
        self.assertEqual(self.sim.comandos("needrestart"), [])
        c = self.coletar(tipos=("pacote_alterado",))
        self.assertEqual(len(self.sim.comandos("dpkg_pacotes")), 1)
