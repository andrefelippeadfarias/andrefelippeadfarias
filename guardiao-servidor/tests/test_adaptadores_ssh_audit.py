from __future__ import annotations

from guardiao.adaptadores import ssh_audit
from tests.base import Base

REAIS = "reais/ssh-audit/"
MAO = "adaptadores/ssh-audit/"


class TestAnalisador(Base):
    def texto(self, nome):
        return self.amostra(nome).decode()

    def test_real(self):
        d = ssh_audit._analisar(self.texto(REAIS + "ssh-audit-j.json"))
        self.assertEqual(d["programa"], "OpenSSH_9.6p1")
        self.assertIsNone(d["versao"])
        self.assertEqual(d["fracos_kex"], ["ecdh-sha2-nistp256", "ecdh-sha2-nistp384", "ecdh-sha2-nistp521"])
        self.assertEqual(d["fracos_chave"], ["ecdsa-sha2-nistp256"])
        self.assertEqual(d["fracos_cifra"], [])
        self.assertEqual(d["fracos_mac"], ["hmac-sha1-etm@openssh.com", "hmac-sha1"])
        self.assertEqual(d["cves"], [])

    def test_real_2223_igual(self):
        d = ssh_audit._analisar(self.texto(REAIS + "ssh-audit-j-porta-2223.json"))
        self.assertIn("hmac-sha1", d["fracos_mac"])

    def test_servidor_antigo_feito_a_mao(self):
        d = ssh_audit._analisar(self.texto(MAO + "servidor-antigo.json"))
        self.assertEqual(d["programa"], "OpenSSH_7.4[31m")
        self.assertEqual(d["cves"], ["CVE-2023-38408"])
        self.assertEqual(d["fracos_kex"], ["diffie-hellman-group1-sha1"])
        self.assertEqual(d["fracos_chave"], ["ssh-dss"])
        self.assertEqual(d["fracos_cifra"], ["3des-cbc"])
        self.assertEqual(d["fracos_mac"], [])

    def test_porta_fechada_nao_e_json(self):
        with self.assertRaises(ValueError):
            ssh_audit._analisar(self.texto(REAIS + "ssh-audit-j-porta-fechada.json"))
        for texto in ("", "[]", '{"banner": "x"}', '{"banner": {"soft'):
            with self.assertRaises(ValueError):
                ssh_audit._analisar(texto)

    def test_listas_cortadas(self):
        kex = ",".join(f'{{"algorithm": "a{i}", "notes": {{"fail": ["x"]}}}}' for i in range(100))
        d = ssh_audit._analisar(f'{{"banner": {{}}, "kex": [{kex}]}}')
        self.assertEqual(len(d["fracos_kex"]), ssh_audit.MAX_ITENS)
        self.assertIsNone(d["programa"])


class TestColeta(Base):
    CONFIG = {"ssh": {"portas": [2222, 22]}}

    def coletar(self, **kw):
        return ssh_audit.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def unico(self, c):
        self.assertEqual(len(c.fatos), 1)
        return c.fatos[0].dados

    def test_saida_real_codigo_3(self):
        self.sim.programar("ssh_audit", self.amostra(REAIS + "ssh-audit-j.json").decode(), codigo=3)
        c = self.coletar()
        self.assertEqual((c.erros, c.descartados, c.coletados), ({}, {}, ("ssh_audit",)))
        d = self.unico(c)
        self.assertEqual((d["estado"], d["porta"], d["programa"]), ("ok", 2222, "OpenSSH_9.6p1"))
        self.assertEqual(c.fatos[0].chave, "ssh_audit")
        self.assertEqual(self.sim.comandos("ssh_audit")[0].args["porta"], "2222")

    def test_ferramenta_ausente(self):
        c = self.coletar()
        self.assertEqual(c.erros, {})
        self.assertEqual(self.unico(c)["estado"], "ausente")

    def test_desligado(self):
        self.cfg = self.montar_config({"adaptadores": {"ssh_audit": False}})
        c = self.coletar()
        self.assertEqual((self.unico(c)["estado"], self.unico(c)["porta"]), ("desligado", 22))
        self.assertEqual(self.sim.comandos("ssh_audit"), [])

    def test_porta_fechada(self):
        self.sim.programar("ssh_audit", self.amostra(REAIS + "ssh-audit-j-porta-fechada.json").decode(), codigo=1)
        c = self.coletar()
        self.assertEqual((c.erros, c.fatos), ({"ssh_audit": "código de saída 1"}, []))

    def test_saida_vazia_e_malformada(self):
        for texto in ("", '{"banner": {"software": "x"', "\x1b[0;31m[exception]\x1b[0m"):
            self.sim.programar("ssh_audit", texto, codigo=3)
            c = self.coletar()
            self.assertEqual(c.erros, {"ssh_audit": "saída do ssh-audit ilegível"}, texto)

    def test_esgotou(self):
        self.sim.programar("ssh_audit", esgotou=True)
        self.assertEqual(self.coletar().erros, {"ssh_audit": "tempo esgotado"})

    def test_pedido_parcial(self):
        self.sim.programar("ssh_audit", self.amostra(REAIS + "ssh-audit-j.json").decode(), codigo=3)
        c = self.coletar(tipos=("lynis",))
        self.assertEqual((c.fatos, c.coletados), ([], ()))
        self.assertEqual(self.sim.comandos("ssh_audit"), [])


class TestSemPortas(Base):
    def test_config_sem_portas_usa_22(self):
        cfg = {"ssh": {"portas": []}, "adaptadores": {"ssh_audit": True}}
        self.sim.programar("ssh_audit", self.amostra(REAIS + "ssh-audit-j.json").decode(), codigo=3)
        c = ssh_audit.coletar(self.amb.leitor, cfg, self.agora)
        self.assertEqual(c.fatos[0].dados["porta"], 22)
        cfg = {"ssh": {"portas": ["x"]}}
        c = ssh_audit.coletar(self.amb.leitor, cfg, self.agora)
        self.assertEqual(c.fatos[0].dados["porta"], 22)
