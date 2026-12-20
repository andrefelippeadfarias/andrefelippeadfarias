from __future__ import annotations

from guardiao import modelos
from guardiao.coletores import sessoes
from tests.base import Base


class TestSessoes(Base):
    def _programar(self):
        self.sim.programar("loginctl_sessoes", self.amostra("coletores/sessoes/list-sessions.txt").decode())
        for n in (1, 42):
            self.sim.programar("loginctl_sessao", self.amostra(f"coletores/sessoes/show-session-{n}.txt").decode(),
                               args={"sessao": n})

    def coletar(self, **kw):
        return sessoes.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def test_sessoes(self):
        self._programar()
        c = self.coletar()
        self.assertEqual(c.erros, {})
        por = {f.chave: f.dados for f in c.fatos}
        self.assertEqual(set(por), {"1", "42"})
        self.assertEqual(por["42"]["ip_origem"], "203.0.113.9")
        self.assertTrue(por["42"]["remota"])
        self.assertEqual(por["42"]["desde"], "2026-12-08T10:00:00Z")
        self.assertEqual((por["42"]["servico"], por["42"]["lider_pid"], por["42"]["uid"]), ("sshd", 4242, 0))
        self.assertIsNone(por["1"]["ip_origem"])
        self.assertFalse(por["1"]["remota"])
        self.assertEqual(por["1"]["desde"], "2026-12-08T10:00:00Z")
        self.assertEqual(c.descartados, {"sessao": 1})  # "c1" não cabe no parâmetro inteiro
        for f in c.fatos:
            modelos.validar_fato(f)

    def test_amostra_real_sem_logind(self):
        self.sim.programar("loginctl_sessoes", self.amostra("reais/journald/loginctl-list-sessions.txt").decode(),
                           codigo=1)
        c = self.coletar()
        self.assertEqual(c.erros, {"sessao": "código de saída 1"})

    def test_ausente(self):
        self.assertEqual(self.coletar().erros, {"sessao": "ferramenta ausente"})

    def test_vazio(self):
        self.sim.programar("loginctl_sessoes", "")
        c = self.coletar()
        self.assertEqual((c.fatos, c.erros, c.coletados), ([], {}, ("sessao",)))

    def test_sessao_que_fechou_e_pulada(self):
        self.sim.programar("loginctl_sessoes", "7 0 root\n")
        self.sim.programar("loginctl_sessao", codigo=1)
        c = self.coletar()
        self.assertEqual((c.fatos, c.erros), ([], {}))

    def test_consulta_esgotada_e_erro(self):
        self.sim.programar("loginctl_sessoes", "7 0 root\n")
        self.sim.programar("loginctl_sessao", esgotou=True)
        self.assertEqual(self.coletar().erros, {"sessao": "tempo esgotado"})

    def test_malformada_e_fuso_nomeado(self):
        self.sim.programar("loginctl_sessoes", "7 0 root\n")
        self.sim.programar("loginctl_sessao", "lixo sem igual\nId=7\nName=root\nUser=x\nTimestamp=Tue 2026-12-08 10:00:00 BRT\n")
        c = self.coletar()
        self.assertEqual((c.fatos, c.descartados, c.erros), ([], {"sessao": 1}, {}))

    def test_sessoes_demais(self):
        self.sim.programar("loginctl_sessoes", "".join(f"{i} 0 root\n" for i in range(1, 502)))
        self.assertEqual(self.coletar().erros, {"sessao": "sessões demais"})

    def test_pedido_parcial(self):
        self._programar()
        c = self.coletar(tipos=("outro",))
        self.assertEqual(c.coletados, ())
        self.assertEqual(self.sim.comandos("loginctl_sessoes"), [])

    def test_instante(self):
        self.assertEqual(sessoes._instante("2026-12-08 10:00:00 +0530"), "2026-12-08T04:30:00Z")
        self.assertIsNone(sessoes._instante("2026-13-08 10:00:00 UTC"))
        self.assertIsNone(sessoes._instante(""))
        self.assertEqual(sessoes._analisar_lista("1 a\n1 a\n\n"), ["1"])
