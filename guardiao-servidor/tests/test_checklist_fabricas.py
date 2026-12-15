"""Testes das fábricas do checklist."""
from __future__ import annotations

from guardiao import modelos
from guardiao.checklist import fabricas as fb
from tests.base import Base


def _esc(fato):
    return fato.chave


class TestResultado(Base):
    def test_gravidade_do_catalogo_e_limpeza(self):
        r = fb.resultado("SSH-01", "falhou", "a\x00b\x1b[31m" + "x" * 500, "y" * 300, "z\n" * 600)
        self.assertEqual(r.gravidade, "critica")
        self.assertNotIn("\x00", r.encontrado)
        self.assertNotIn("\x1b", r.encontrado)
        self.assertLessEqual(len(r.encontrado), 200)
        self.assertLessEqual(len(r.esperado), 200)
        self.assertLessEqual(len(r.detalhe), 400)
        self.assertNotIn("\n", r.detalhe)

    def test_id_fora_do_catalogo(self):
        with self.assertRaises(modelos.ContratoInvalido):
            fb.resultado("XXX-99", "passou")

    def test_sem_dado(self):
        foto = self.fotografia(vazios=("pacotes",))
        self.assertIsNone(fb.sem_dado("ATU-03", foto, "pacotes"))
        r = fb.sem_dado("ATU-03", foto, "pacotes", "sysctl")
        self.assertEqual((r.veredito, r.detalhe), ("erro", "sysctl não coletado"))

    def test_veredito_invalido_na_fabrica(self):
        with self.assertRaises(ValueError):
            fb.um_fato("ATU-03", "pacotes", None, lambda d, c, b: (True, ""), "x", ausente="talvez")
        with self.assertRaises(ValueError):
            fb.nenhum("FW-01", "escuta", lambda d, c, b: False, "x", _esc, vazio="talvez")


class TestUmFato(Base):
    def _pac(self, **campos):
        return self.fotografia(self.fato("pacotes", **campos))

    def test_um_fato(self):
        v = fb.um_fato("ATU-03", "pacotes", None, lambda d, c, b: (d["pendentes"] == 0, str(d["pendentes"])), "zero")
        self.assertEqual(v(self._pac(pendentes=0), self.cfg, None).veredito, "passou")
        r = v(self._pac(pendentes=3), self.cfg, None)
        self.assertEqual((r.veredito, r.encontrado, r.esperado), ("falhou", "3", "zero"))
        r = v(self.fotografia(), self.cfg, None)
        self.assertEqual((r.veredito, r.detalhe), ("erro", "pacotes não coletado"))
        self.assertEqual(v(self.fotografia(vazios=("pacotes",)), self.cfg, None).veredito, "erro")

    def test_ausente_configuravel(self):
        for ausente in ("nao_se_aplica", "passou", "falhou", "erro"):
            v = fb.um_fato("ATU-03", "pacotes", None, lambda d, c, b: (True, ""), "x", ausente=ausente)
            self.assertEqual(v(self.fotografia(vazios=("pacotes",)), self.cfg, None).veredito, ausente)

    def test_dado_estranho(self):
        for decide in (lambda d, c, b: (True, d["nao_existe"]), lambda d, c, b: 1 + "a",
                       lambda d, c, b: ("sim", "x")):
            r = fb.um_fato("ATU-03", "pacotes", None, decide, "x")(self._pac(), self.cfg, None)
            self.assertEqual((r.veredito, r.detalhe), ("erro", "dado fora do esperado"))

    def test_campo_em(self):
        v = fb.campo_em("ATU-02", "pacotes", None, "automaticas_ligadas", (True,), "ligadas")
        self.assertEqual(v(self._pac(automaticas_ligadas=True), self.cfg, None).veredito, "passou")
        self.assertEqual(v(self._pac(automaticas_ligadas=False), self.cfg, None).veredito, "falhou")
        v = fb.campo_em("ATU-02", "pacotes", None, "kernel_pendente", (False,), "não")
        r = v(self._pac(kernel_pendente=None), self.cfg, None)
        self.assertEqual((r.veredito, r.detalhe), ("erro", "não foi possível saber"))
        v = fb.campo_em("ATU-02", "pacotes", None, "inexistente", (1,), "x")
        self.assertEqual(v(self._pac(), self.cfg, None).detalhe, "dado fora do esperado")

    def test_campo_max_min(self):
        v = fb.campo_max("ATU-03", "pacotes", None, "idade_lista_h", 168, "até 168 h")
        self.assertEqual(v(self._pac(idade_lista_h=10), self.cfg, None).veredito, "passou")
        self.assertEqual(v(self._pac(idade_lista_h=168), self.cfg, None).veredito, "passou")
        self.assertEqual(v(self._pac(idade_lista_h=169), self.cfg, None).veredito, "falhou")
        self.assertEqual(v(self._pac(idade_lista_h=None), self.cfg, None).detalhe, "não foi possível saber")
        v = fb.campo_max("ATU-03", "pacotes", None, "idade_lista_h", lambda cfg: 5, "x")
        self.assertEqual(v(self._pac(idade_lista_h=6), self.cfg, None).veredito, "falhou")
        v = fb.campo_max("ATU-03", "pacotes", None, "lista_seguranca", 5, "x")
        self.assertEqual(v(self._pac(), self.cfg, None).detalhe, "dado fora do esperado")
        v = fb.campo_max("ATU-03", "pacotes", None, "idade_lista_h", "5", "x")
        self.assertEqual(v(self._pac(idade_lista_h=1), self.cfg, None).detalhe, "dado fora do esperado")
        v = fb.campo_min("ATU-03", "pacotes", None, "pendentes", lambda cfg: 2, "x")
        self.assertEqual(v(self._pac(pendentes=2), self.cfg, None).veredito, "passou")
        self.assertEqual(v(self._pac(pendentes=1), self.cfg, None).veredito, "falhou")
        v = fb.campo_min("ATU-03", "pacotes", None, "idade_lista_h", 1, "x")
        self.assertEqual(v(self._pac(idade_lista_h=None), self.cfg, None).veredito, "erro")
        self.assertEqual(v(self.fotografia(), self.cfg, None).veredito, "erro")


class TestLista(Base):
    def _escutas(self, *portas):
        return self.fotografia(*[self.fato("escuta", chave_=f"tcp/0.0.0.0/{p}", proto="tcp", endereco="0.0.0.0",
                                           porta=p) for p in portas], vazios=("escuta",))

    def test_nenhum(self):
        v = fb.nenhum("FW-01", "escuta", lambda d, c, b: d["porta"] > 1000, "nenhuma alta", _esc)
        self.assertEqual(v(self._escutas(22, 80), self.cfg, None).veredito, "passou")
        self.assertEqual(v(self._escutas(), self.cfg, None).veredito, "passou")
        r = v(self._escutas(*range(2000, 2008), 22), self.cfg, None)
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("(8 no total)", r.encontrado)
        self.assertEqual(r.encontrado.count(";"), 4)
        self.assertEqual(v(self.fotografia(), self.cfg, None).detalhe, "escuta não coletado")
        v = fb.nenhum("FW-01", "escuta", lambda d, c, b: d["x"], "x", _esc)
        self.assertEqual(v(self._escutas(22), self.cfg, None).detalhe, "dado fora do esperado")

    def test_descreve_e_limpo(self):
        v = fb.nenhum("FW-01", "escuta", lambda d, c, b: True, "x", lambda f: "a\x07b" + "c" * 300)
        r = v(self._escutas(*range(1, 10)), self.cfg, None)
        self.assertNotIn("\x07", r.encontrado)
        self.assertLessEqual(len(r.encontrado), 200)

    def test_todos(self):
        v = fb.todos("FW-01", "escuta", lambda d, c, b: d["porta"] < 1000, "baixas", _esc)
        self.assertEqual(v(self._escutas(22), self.cfg, None).veredito, "passou")
        self.assertEqual(v(self._escutas(), self.cfg, None).veredito, "nao_se_aplica")
        r = v(self._escutas(22, 5000), self.cfg, None)
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "tcp/0.0.0.0/5000 (1 no total)"))
        self.assertEqual(v(self.fotografia(), self.cfg, None).veredito, "erro")
        v = fb.todos("FW-01", "escuta", lambda d, c, b: True, "x", _esc, vazio="passou")
        self.assertEqual(v(self._escutas(), self.cfg, None).veredito, "passou")


class TestSshdSysctl(Base):
    def _ssh(self, valor):
        return self.fotografia(self.fato("sshd_opcao", chave_="permitrootlogin", nome="permitrootlogin",
                                         valor=valor, valores=[valor]))

    def test_sshd(self):
        v = fb.sshd("SSH-01", "PermitRootLogin", ("no", "prohibit-password"), "no")
        self.assertEqual(v(self._ssh("no"), self.cfg, None).veredito, "passou")
        self.assertEqual(v(self._ssh("NO"), self.cfg, None).veredito, "passou")
        r = v(self._ssh("yes"), self.cfg, None)
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "yes"))
        self.assertEqual(v(self.fotografia(vazios=("sshd_opcao",)), self.cfg, None).veredito, "erro")
        self.assertEqual(v(self.fotografia(), self.cfg, None).veredito, "erro")
        v = fb.sshd("SSH-01", "permitrootlogin", lambda valor: valor.startswith("prohibit"), "x")
        self.assertEqual(v(self._ssh("prohibit-password"), self.cfg, None).veredito, "passou")
        v = fb.sshd("SSH-01", "permitrootlogin", lambda valor: valor["x"], "x")
        self.assertEqual(v(self._ssh("no"), self.cfg, None).detalhe, "dado fora do esperado")

    def _sys(self, valor, inteiro):
        return self.fotografia(self.fato("sysctl", chave_="kernel.randomize_va_space", nome="kernel.randomize_va_space",
                                         valor=valor, inteiro=inteiro))

    def test_sysctl(self):
        v = fb.sysctl("KER-01", "kernel.randomize_va_space", (2,), "2")
        self.assertEqual(v(self._sys("2", 2), self.cfg, None).veredito, "passou")
        self.assertEqual(v(self._sys("1", 1), self.cfg, None).veredito, "falhou")
        self.assertEqual(v(self._sys("x", None), self.cfg, None).veredito, "falhou")
        self.assertEqual(v(self.fotografia(vazios=("sysctl",)), self.cfg, None).veredito, "nao_se_aplica")
        self.assertEqual(v(self.fotografia(), self.cfg, None).veredito, "erro")
        v = fb.sysctl("KER-01", "kernel.randomize_va_space", ("2",), "2")
        self.assertEqual(v(self._sys("2", 2), self.cfg, None).veredito, "passou")
        v = fb.sysctl("KER-01", "kernel.randomize_va_space", lambda s: s == "2", "2")
        self.assertEqual(v(self._sys("2", 2), self.cfg, None).veredito, "passou")
        v = fb.sysctl("KER-01", "kernel.randomize_va_space", (True,), "2")
        self.assertEqual(v(self._sys("1", 1), self.cfg, None).detalhe, "dado fora do esperado")

    def test_sysctl_valor_nulo_e_estranho(self):
        v = fb.sysctl("KER-01", "kernel.randomize_va_space", (2,), "2")
        fato = self.fato("sysctl", chave_="kernel.randomize_va_space", nome="kernel.randomize_va_space",
                         valor="2", inteiro=2)
        for valor, esperado in ((None, "nao_se_aplica"), (5, "erro")):
            falso = modelos.Fato.__new__(modelos.Fato)
            object.__setattr__(falso, "tipo", "sysctl")
            object.__setattr__(falso, "chave", fato.chave)
            object.__setattr__(falso, "dados", {"valor": valor, "inteiro": None})

            class Foto:
                def coletado(self, tipo):
                    return True

                def um(self, tipo, chave=None):
                    return falso
            self.assertEqual(v(Foto(), self.cfg, None).veredito, esperado)


class TestComBase(Base):
    def test_com_base(self):
        ok = lambda foto, cfg, base: fb.resultado("FW-08", "passou", "igual", "igual")  # noqa: E731
        v = fb.com_base("FW-08", "conteiner", ok)
        foto = self.fotografia(vazios=("conteiner",))
        r = v(foto, self.cfg, None)
        self.assertEqual((r.veredito, r.detalhe), ("erro", "sem linha de base aprovada"))
        self.assertEqual(v(foto, self.cfg, {}).veredito, "passou")
        self.assertEqual(v(self.fotografia(), self.cfg, {}).detalhe, "conteiner não coletado")
        ruim = fb.com_base("FW-08", "conteiner", lambda foto, cfg, base: base["x"])
        self.assertEqual(ruim(foto, self.cfg, {}).detalhe, "dado fora do esperado")
        outro = fb.com_base("FW-08", "conteiner", lambda foto, cfg, base: fb.resultado("SSH-01", "passou"))
        self.assertEqual(outro(foto, self.cfg, {}).veredito, "erro")
