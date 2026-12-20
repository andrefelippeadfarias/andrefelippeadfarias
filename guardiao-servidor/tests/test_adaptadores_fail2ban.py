from __future__ import annotations

from unittest import mock

from guardiao.adaptadores import fail2ban
from tests.base import Base

R = "reais/fail2ban/"


class TestAnalisadores(Base):
    def test_estado_real(self):
        self.assertEqual(fail2ban._analisar_estado(self.amostra(R + "status.txt").decode()), ["sshd"])
        self.assertEqual(fail2ban._analisar_estado(self.amostra(R + "status-sem-banidos.txt").decode()), ["sshd"])

    def test_estado_varias_e_ruins(self):
        texto = "Status\n|- Number of jail:\t3\n`- Jail list:\tsshd, nginx-http-auth,recidive\n"
        self.assertEqual(fail2ban._analisar_estado(texto), ["nginx-http-auth", "recidive", "sshd"])
        self.assertEqual(fail2ban._analisar_estado("Status\n`- Jail list:\t\n"), [])
        for ruim in ("", "Status\n|- Number of jail:\t1\n", "`- Jail list:\tssh d;rm\n"):
            with self.assertRaises(ValueError):
                fail2ban._analisar_estado(ruim)

    def test_jaula_real(self):
        d = fail2ban._analisar_jaula(self.amostra(R + "status-sshd.txt").decode())
        self.assertEqual(d, {"falhas_atuais": 3, "falhas_total": 12, "banidos_atuais": 3, "banidos_total": 3,
                             "ips": ["198.51.100.44", "2001:db8::bad", "203.0.113.77"]})
        d = fail2ban._analisar_jaula(self.amostra(R + "status-sshd-sem-banidos.txt").decode())
        self.assertEqual((d["banidos_atuais"], d["ips"]), (0, []))

    def test_jaula_ruim(self):
        with self.assertRaises(KeyError):
            fail2ban._analisar_jaula("Status for the jail: sshd\n")
        with self.assertRaises(ValueError):
            fail2ban._analisar_jaula("Currently failed:\tx\n")


class TestColeta(Base):
    def programar_real(self):
        self.sim.programar("fail2ban_estado", self.amostra(R + "status.txt").decode())
        self.sim.programar("fail2ban_jaula", self.amostra(R + "status-sshd.txt").decode(), args={"jaula": "sshd"})

    def estado(self, c):
        return [f.dados for f in c.fatos if f.tipo == "fail2ban"][0]

    def test_saida_real(self):
        self.programar_real()
        c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        self.assertEqual(self.estado(c), {"estado": "ok", "versao": None, "jaulas": ["sshd"]})
        j = [f for f in c.fatos if f.tipo == "fail2ban_jaula"]
        self.assertEqual([f.chave for f in j], ["sshd"])
        self.assertEqual(len(j[0].dados["ips"]), 3)

    def test_ausente(self):
        c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["estado"], "ausente")
        self.assertEqual(c.coletados, fail2ban.TIPOS)

    def test_servidor_parado_real(self):
        self.sim.programar("fail2ban_estado", "", codigo=255,
                           erro=self.amostra(R + "status-servidor-parado.txt.stderr").decode())
        c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["estado"], "desligado")
        self.assertEqual(c.erros, {"fail2ban_jaula": "fail2ban parado"})

    def test_sem_root_real(self):
        self.sim.programar("fail2ban_estado", "", codigo=255,
                           erro=self.amostra(R + "status-sem-root.txt.stderr").decode())
        c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["estado"], "erro")
        self.assertEqual(c.erros, {"fail2ban_jaula": "código de saída 255"})

    def test_saida_vazia(self):
        self.sim.programar("fail2ban_estado", "")
        c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["estado"], "erro")
        self.assertIn("fail2ban_jaula", c.erros)

    def test_jaula_some_entre_comandos(self):
        self.sim.programar("fail2ban_estado", self.amostra(R + "status.txt").decode())
        self.sim.programar("fail2ban_jaula", self.amostra(R + "status-cadeia-inexistente.txt").decode(), codigo=255)
        c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(c.erros, {"fail2ban_jaula": "código de saída 255"})
        self.assertEqual(c.coletados, ("fail2ban",))

    def test_jaula_truncada(self):
        self.sim.programar("fail2ban_estado", self.amostra(R + "status.txt").decode())
        self.sim.programar("fail2ban_jaula", "Status for the jail: sshd\n|- Filter\n|  |- Currently fa")
        c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(c.erros, {"fail2ban_jaula": "status de jaula ilegível"})

    def test_jaulas_demais(self):
        self.programar_real()
        with mock.patch.object(fail2ban, "MAX_JAULAS", 0):
            c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["estado"], "erro")
        self.assertEqual(self.sim.comandos("fail2ban_jaula"), [])

    def test_pedido_parcial(self):
        self.programar_real()
        c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora, tipos=("fail2ban",))
        self.assertEqual(len(c.fatos), 1)
        self.assertEqual(self.sim.comandos("fail2ban_jaula"), [])
        c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora, tipos=("ssh_servico",))
        self.assertEqual(len(self.sim.comandos("fail2ban_estado")), 1)

    def test_leitor_falha(self):
        with mock.patch.object(self.amb.leitor, "rodar", side_effect=OSError("x")):
            c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual(self.estado(c)["estado"], "erro")


class TestDesligado(Base):
    CONFIG = {"adaptadores": {"fail2ban": False}}

    def test_desligado(self):
        c = fail2ban.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual([f.dados["estado"] for f in c.fatos], ["desligado"])
        self.assertEqual(c.coletados, fail2ban.TIPOS)
