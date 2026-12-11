from __future__ import annotations

from guardiao import modelos
from guardiao.coletores import servicos
from tests.base import Base

A = "coletores/servicos/"
R = "reais/systemd-analyze/"
SEM_SYSTEMD = "System has not been booted with systemd as init system (PID 1). Can't operate.\n"


class TestAnalisadores(Base):
    def texto(self, caminho):
        return self.amostra(caminho).decode()

    def test_unidades_e_arquivos(self):
        u = servicos._analisar_unidades(self.texto(A + "list-units.txt"))
        self.assertEqual(u["fail2ban.service"], ("loaded", "failed", "failed"))
        self.assertEqual(u["sumido.service"], ("not-found", "inactive", "dead"))
        self.assertNotIn("linha", u)
        a = servicos._analisar_arquivos(self.texto(A + "list-unit-files.txt") + "lixo\n")
        self.assertEqual((a["systemd-timesyncd.service"], a["logrotate.service"]), ("masked", "static"))
        self.assertEqual((servicos._analisar_unidades(""), servicos._analisar_arquivos("")), ({}, {}))

    def test_mostrar(self):
        p = servicos._analisar_mostrar(self.texto(A + "show-nginx.txt"))
        self.assertEqual((p["MainPID"], p["User"]), ("812", ""))
        self.assertIn("daemon on;", p["ExecStart"])
        with self.assertRaises(ValueError):
            servicos._analisar_mostrar("lixo\nX=1\n")

    def test_nota_real(self):
        self.assertEqual(servicos._analisar_nota(self.texto(R + "security-offline-ssh-tabela.txt")), (9.4, "UNSAFE"))
        self.assertEqual(servicos._analisar_nota("→ Overall exposure level for a.service: 2.1 OK :-)\n"), (2.1, "OK"))
        for ruim in ("", self.texto(R + "security-offline-ssh.json"),
                     "-> Overall exposure level for a.service: 9.4 TALVEZ\n",
                     "-> Overall exposure level for a.service: 11.0 UNSAFE\n"):
            with self.assertRaises(ValueError):
                servicos._analisar_nota(ruim)

    def test_aa(self):
        d = servicos._analisar_aa(self.texto(A + "aa-status.json"))
        self.assertEqual(d, {"perfis_impostos": 3, "perfis_reclamar": 1, "processos_confinados": 2,
                             "processos_sem_perfil": 2})
        self.assertEqual(servicos._analisar_aa("{}")["perfis_impostos"], 0)
        for ruim in ("[]", '{"profiles": []}', "{", ""):
            with self.assertRaises(ValueError):
                servicos._analisar_aa(ruim)


class TestColetor(Base):
    def preparar(self):
        s = self.sim
        s.programar("systemctl_unidades", self.amostra(A + "list-units.txt").decode())
        s.programar("systemctl_arquivos", self.amostra(A + "list-unit-files.txt").decode())
        s.programar("systemctl_mostrar", "LoadState=loaded\nUser=\nMainPID=0\n")
        s.programar("systemctl_mostrar", self.amostra(A + "show-nginx.txt").decode(),
                    args={"unidade": "nginx.service"})
        s.programar("systemctl_mostrar", self.amostra(A + "show-www.txt").decode(),
                    args={"unidade": "fail2ban.service"})
        s.programar("systemd_seguranca_texto", self.amostra(R + "security-offline-ssh-tabela.txt").decode())
        s.programar("aa_status", self.amostra(A + "aa-status.json").decode())

    def coletar(self, **kw):
        return servicos.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def test_tudo(self):
        self.preparar()
        c = self.coletar()
        self.assertEqual(servicos.TIPOS, modelos.tipos_do_coletor("servicos"))
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        self.assertEqual(c.coletados, servicos.TIPOS)
        s = self.por(c, "servico")
        self.assertNotIn("sumido.service", s)
        self.assertNotIn("logrotate.timer", s)
        self.assertEqual(len(s), 8)
        self.assertEqual((s["nginx.service"]["pid"], s["nginx.service"]["usuario"]), (812, None))
        self.assertTrue(s["nginx.service"]["habilitada"])
        f2b = s["fail2ban.service"]
        self.assertEqual((f2b["falhou"], f2b["habilitada"], f2b["usuario"], f2b["pid"]),
                         (True, False, "www-data", None))
        e = self.por(c, "servico_exposicao")
        self.assertEqual(sorted(e), ["auditd.service", "cron.service", "nginx.service", "ssh.service",
                                     "systemd-journald.service"])
        self.assertEqual(e["ssh.service"], {"nome": "ssh.service", "nota": 9.4, "classificacao": "UNSAFE"})
        p = self.por(c, "protecao")
        self.assertEqual(sorted(p), sorted(servicos.PROTECOES))
        self.assertEqual((p["auditd"]["ativa"], p["auditd"]["habilitada"]), (True, True))
        self.assertEqual((p["fail2ban"]["instalada"], p["fail2ban"]["ativa"]), (True, False))
        self.assertEqual((p["crowdsec"]["instalada"], p["crowdsec"]["unidade"], p["crowdsec"]["habilitada"]),
                         (False, None, None))
        self.assertEqual((p["logrotate"]["unidade"], p["logrotate"]["ativa"]), ("logrotate.timer", True))
        sinc = p["sincronia_relogio"]
        self.assertEqual((sinc["instalada"], sinc["ativa"], sinc["habilitada"]), (True, False, False))
        self.assertEqual((p["unattended_upgrades"]["instalada"], p["unattended_upgrades"]["ativa"]), (True, False))
        aa = self.por(c, "apparmor")["apparmor"]
        self.assertEqual((aa["disponivel"], aa["ativo"], aa["perfis_impostos"]), (True, True, 3))
        self.assertEqual(len(self.sim.comandos("systemctl_unidades")), 1)

    def test_sem_systemd(self):
        self.preparar()
        self.sim.programar("systemctl_unidades", SEM_SYSTEMD, codigo=1)
        self.sim.programar("systemctl_arquivos", SEM_SYSTEMD, codigo=1)
        c = self.coletar()
        self.assertEqual(c.erros, {t: "código de saída 1" for t in ("servico", "servico_exposicao", "protecao")})
        self.assertEqual(len(self.sim.comandos("systemctl_unidades")), 1)
        self.assertEqual(c.coletados, ("apparmor",))

    def test_ausente(self):
        c = self.coletar()
        self.assertEqual(c.erros, {t: "ferramenta ausente" for t in ("servico", "servico_exposicao", "protecao")})
        self.assertEqual(self.por(c, "apparmor")["apparmor"],
                         {"disponivel": False, "ativo": False, "perfis_impostos": 0, "perfis_reclamar": 0,
                          "processos_confinados": 0, "processos_sem_perfil": 0})

    def test_saida_vazia(self):
        self.sim.programar("systemctl_unidades", "")
        self.sim.programar("systemctl_arquivos", "")
        c = self.coletar(tipos=("servico", "servico_exposicao", "protecao"))
        self.assertEqual((c.erros, c.fatos[0].tipo), ({}, "protecao"))
        self.assertEqual(len(c.fatos), len(servicos.PROTECOES))
        self.assertFalse(any(f.dados["instalada"] for f in c.fatos))

    def test_mostrar_e_nota_falham(self):
        self.preparar()
        self.sim.programar("systemctl_mostrar", "", codigo=1, args={"unidade": "ssh.service"})
        self.sim.programar("systemd_seguranca_texto", "", codigo=1, args={"unidade": "cron.service"})
        c = self.coletar(tipos=("servico", "servico_exposicao"))
        self.assertEqual(c.erros, {"servico": "código de saída 1", "servico_exposicao": "código de saída 1"})
        self.assertEqual(c.fatos, [])
        self.preparar()
        self.sim.programar("systemctl_mostrar", "lixo\n", args={"unidade": "ssh.service"})
        self.sim.programar("systemd_seguranca_texto", self.amostra(R + "security-offline-ssh.json").decode())
        c = self.coletar(tipos=("servico", "servico_exposicao"))
        self.assertEqual(c.erros, {"servico": "leitura indisponível", "servico_exposicao": "leitura indisponível"})

    def test_truncada_e_unidades_demais(self):
        self.preparar()
        self.sim.programar("systemctl_unidades", "a.service loaded active running x\n" * 80000)
        self.assertEqual(self.coletar(tipos=("servico",)).erros, {"servico": "saída truncada"})
        linhas = "".join(f"u{i}.service loaded active running x\n" for i in range(servicos.MAX_UNIDADES + 1))
        self.sim.programar("systemctl_unidades", linhas)
        self.assertEqual(self.coletar(tipos=("servico",)).erros, {"servico": "unidades demais para listar"})

    def test_apparmor_ausente_no_kernel_e_variantes(self):
        self.sim.programar("aa_status", "", codigo=1)  # stderr real: "apparmor not present."
        aa = self.por(self.coletar(tipos=("apparmor",)), "apparmor")["apparmor"]
        self.assertEqual((aa["disponivel"], aa["ativo"]), (True, False))
        self.sim.programar("aa_status", self.amostra(A + "aa-status.json").decode(), codigo=2)
        aa = self.por(self.coletar(tipos=("apparmor",)), "apparmor")["apparmor"]
        self.assertEqual((aa["ativo"], aa["perfis_impostos"]), (False, 3))
        self.sim.programar("aa_status", "", codigo=2)
        self.assertFalse(self.por(self.coletar(tipos=("apparmor",)), "apparmor")["apparmor"]["ativo"])
        self.sim.programar("aa_status", "", codigo=4)
        self.assertEqual(self.coletar(tipos=("apparmor",)).erros, {"apparmor": "código de saída 4"})
        self.sim.programar("aa_status", '{"profiles": ')
        self.assertEqual(self.coletar(tipos=("apparmor",)).erros, {"apparmor": "leitura indisponível"})

    def test_pedido_parcial_nao_roda_a_mais(self):
        self.preparar()
        c = self.coletar(tipos=("apparmor",))
        self.assertEqual(c.coletados, ("apparmor",))
        self.assertEqual(self.sim.comandos("systemctl_unidades"), [])
        c = self.coletar(tipos=("protecao",))
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        self.assertEqual(self.sim.comandos("systemctl_mostrar"), [])
        self.assertEqual(self.sim.comandos("systemd_seguranca_texto"), [])
        self.assertEqual(len(self.sim.comandos("aa_status")), 1)
