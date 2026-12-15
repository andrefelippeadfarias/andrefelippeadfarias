"""Testes do registro do checklist."""
from __future__ import annotations

from guardiao import modelos
from guardiao.checklist import fabricas as fb
from guardiao.checklist import registro
from tests.base import Base

IDS = modelos.ids_do_catalogo("verificacoes")


def _fixa(veredito):
    return lambda id_: (lambda foto, cfg, base: fb.resultado(id_, veredito))


def _correcao():
    return {"motivo": "porque sim", "passos": ["sudo true"], "aviso": ""}


class TestExecutar(Base):
    def test_ordem_do_catalogo_e_isolamento(self):
        def explode(foto, cfg, base):
            raise RuntimeError("segredo /etc/shadow")
        verif = {IDS[2]: _fixa("passou")(IDS[2]), IDS[0]: _fixa("falhou")(IDS[0]), IDS[1]: explode,
                 IDS[3]: _fixa("passou")(IDS[4]), IDS[5]: lambda foto, cfg, base: "x"}
        res = registro.executar(self.fotografia(), None, self.cfg, verif)
        self.assertEqual([r.id for r in res], [IDS[0], IDS[1], IDS[2], IDS[3], IDS[5]])
        self.assertEqual([r.veredito for r in res], ["falhou", "erro", "passou", "erro", "erro"])
        self.assertEqual(res[1].detalhe, "falha interna na verificação")
        self.assertNotIn("shadow", repr(res))

    def test_vazio(self):
        self.assertEqual(registro.executar(self.fotografia(), None, self.cfg, {}), [])


class TestResumo(Base):
    def test_resumo(self):
        grav = {i: modelos.do_catalogo("verificacoes", i)["gravidade"] for i in IDS}
        baixa = next(i for i in IDS if grav[i] == "baixa")
        media = next(i for i in IDS if grav[i] == "media")
        critica = next(i for i in IDS if grav[i] == "critica")
        res = [fb.resultado(baixa, "falhou"), fb.resultado(media, "falhou"), fb.resultado(critica, "falhou"),
               fb.resultado(IDS[0], "passou"), fb.resultado(IDS[1], "erro")]
        r = registro.resumo(res)
        self.assertEqual(r["total"], 5)
        self.assertEqual(r["por_veredito"], {"passou": 1, "falhou": 3, "nao_se_aplica": 0, "erro": 1})
        self.assertEqual(r["falhas_por_gravidade"]["critica"], 1)
        self.assertEqual(r["falhas_por_gravidade"]["alta"], 0)
        self.assertEqual(r["falharam"], [critica, media, baixa])


class TestCorrecao(Base):
    def test_correcao(self):
        c = registro.correcao("SSH-01", {"SSH-01": {"motivo": "m", "passos": ["a", "b"], "aviso": "cuidado"}})
        self.assertEqual(c, {"titulo": modelos.do_catalogo("verificacoes", "SSH-01")["titulo"],
                             "gravidade": "critica", "motivo": "m", "passos": ["a", "b"], "aviso": "cuidado"})
        c = registro.correcao("SSH-01", {})
        self.assertEqual((c["passos"], c["motivo"], c["aviso"]), ([], "", ""))
        with self.assertRaises(modelos.ContratoInvalido):
            registro.correcao("XXX-99", {})


class TestConferir(Base):
    def test_tudo_certo(self):
        verif = {i: _fixa("passou")(i) for i in IDS}
        corr = {i: _correcao() for i in IDS}
        self.assertEqual(registro.conferir(verif, corr), [])

    def test_problemas(self):
        verif = {i: _fixa("passou")(i) for i in IDS[1:]}
        verif["ZZZ-01"] = _fixa("passou")(IDS[0])
        corr = {i: _correcao() for i in IDS[:-1]}
        corr["ZZZ-02"] = _correcao()
        corr[IDS[1]] = {"motivo": " ", "passos": [], "aviso": 3}
        corr[IDS[2]] = {"passos": ["ok", ""]}
        corr[IDS[3]] = "texto"
        p = registro.conferir(verif, corr)
        self.assertIn(f"{IDS[0]}: sem função de verificação", p)
        self.assertIn(f"{IDS[-1]}: sem correção", p)
        self.assertIn("ZZZ-01: função sem item no catálogo", p)
        self.assertIn("ZZZ-02: correção sem item no catálogo", p)
        self.assertIn(f"{IDS[1]}: correção sem motivo", p)
        self.assertIn(f"{IDS[1]}: correção sem passos", p)
        self.assertIn(f"{IDS[1]}: aviso deve ser texto", p)
        self.assertIn(f"{IDS[2]}: correção sem passos", p)
        self.assertIn(f"{IDS[3]}: correção não é um dicionário", p)
