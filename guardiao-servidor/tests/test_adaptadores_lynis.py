from __future__ import annotations

from unittest import mock

from guardiao.adaptadores import lynis
from tests.base import Base

REAIS = "reais/lynis/"
MAO = "adaptadores/lynis/"


class TestAnalisador(Base):
    def texto(self, nome):
        return self.amostra(nome).decode("utf-8", "replace")

    def test_relatorio_real(self):
        rel = lynis._relatorio(self.texto(REAIS + "lynis-report-1.dat"))
        r = lynis._resumo(rel, -3)
        self.assertEqual(r, {"versao": "3.0.9", "executado_em": "2026-12-09T04:12:38Z", "indice": 61,
                             "avisos": 2, "sugestoes": 53, "testes": 248})
        aviso = [a for a in rel["achados"] if a["classe"] == "aviso"]
        self.assertEqual(aviso[:1], [{"classe": "aviso", "teste": "PKGS-7392",
                                  "texto": "Found one or more vulnerable packages.", "detalhe": None}])
        kern = [a for a in rel["achados"] if a["teste"] == "KRNL-5788"][0]
        self.assertEqual(kern["detalhe"], "/vmlinuz or /boot/vmlinuz")

    def test_relatorio_bordas(self):
        rel = lynis._relatorio(self.texto(MAO + "relatorio-bordas.dat"))
        r = lynis._resumo(rel, 0)
        self.assertEqual((r["executado_em"], r["indice"], r["testes"]), (None, None, None))
        self.assertEqual([a["teste"] for a in rel["achados"]], ["SSH-7408", "SSH-7408", "AUTH-9286", "AUTH-9286"])
        self.assertNotIn("\x1b", rel["achados"][0]["texto"])
        self.assertEqual(rel["achados"][0]["detalhe"], "detalhe longo")

    def test_relatorio_vazio(self):
        self.assertEqual(lynis._relatorio(""), {"valores": {}, "achados": []})
        self.assertIsNone(lynis._resumo({"valores": {}, "achados": []}, 0)["versao"])

    def test_texto_longo_cortado(self):
        rel = lynis._relatorio("warning[]=X-1|" + "a" * 900 + "|" + "b" * 900 + "|-|\n")
        self.assertLessEqual(len(rel["achados"][0]["texto"]), 500)
        self.assertLessEqual(len(rel["achados"][0]["detalhe"]), 500)


class TestColeta(Base):
    def programar_real(self, nome="lynis-report-1.dat", pasta=REAIS):
        self.sim.programar("lynis_auditoria", "")
        self.sim.arquivo(lynis.RELATORIO, self.amostra(pasta + nome).decode("utf-8", "replace"))

    def coletar(self, **kw):
        return lynis.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def test_saida_real(self):
        self.programar_real()
        c = self.coletar()
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        self.assertEqual(c.coletados, lynis.TIPOS)
        estado = [f for f in c.fatos if f.tipo == "lynis"]
        self.assertEqual(len(estado), 1)
        self.assertEqual((estado[0].chave, estado[0].dados["estado"], estado[0].dados["indice"]), ("lynis", "ok", 61))
        achados = [f for f in c.fatos if f.tipo == "lynis_achado"]
        self.assertEqual(len(achados), 55)  # SSH-7408 repete o texto com detalhes diferentes
        self.assertEqual(len({f.chave for f in achados}), 55)

    def test_codigo_78_aceito(self):
        self.sim.programar("lynis_auditoria", "", codigo=78)
        self.sim.arquivo(lynis.RELATORIO, self.amostra(REAIS + "lynis-report-2.dat").decode())
        self.assertEqual(self.coletar().erros, {})

    def test_bordas_sem_duplicata(self):
        self.programar_real("relatorio-bordas.dat", MAO)
        c = self.coletar()
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        self.assertEqual(len([f for f in c.fatos if f.tipo == "lynis_achado"]), 3)

    def test_ferramenta_ausente(self):
        c = self.coletar()
        self.assertEqual(c.erros, {})
        self.assertEqual([(f.tipo, f.dados["estado"]) for f in c.fatos], [("lynis", "ausente")])
        self.assertEqual(c.coletados, lynis.TIPOS)

    def test_desligado(self):
        self.cfg = self.montar_config({"adaptadores": {"lynis": False}})
        c = self.coletar()
        self.assertEqual([(f.tipo, f.dados["estado"]) for f in c.fatos], [("lynis", "desligado")])
        self.assertEqual(self.sim.comandos("lynis_auditoria"), [])
        c = self.coletar(tipos=("lynis_achado",))
        self.assertEqual((c.fatos, c.coletados), ([], ("lynis_achado",)))

    def test_execucao_concorrente(self):
        self.sim.programar("lynis_auditoria", self.amostra(REAIS + "erro-pid-file-existe.stdout.txt").decode(), codigo=1)
        self.sim.arquivo(lynis.RELATORIO, self.amostra(REAIS + "lynis-report-1.dat").decode())  # relatório velho
        c = self.coletar()
        self.assertEqual(c.erros, {"lynis": "código de saída 1", "lynis_achado": "código de saída 1"})
        self.assertEqual(c.fatos, [])

    def test_sem_relatorio(self):
        self.sim.programar("lynis_auditoria", "")
        c = self.coletar()
        self.assertEqual(set(c.erros), set(lynis.TIPOS))

    def test_relatorio_vazio_ou_malformado(self):
        for texto in ("", "lixo sem formato\n\x00\x01", "warning[]=X-1|a|-|-|\n"):
            self.sim.programar("lynis_auditoria", "")
            self.sim.arquivo(lynis.RELATORIO, texto)
            c = self.coletar()
            self.assertEqual(set(c.erros), set(lynis.TIPOS), texto)

    def test_esgotou(self):
        self.sim.programar("lynis_auditoria", esgotou=True)
        self.assertEqual(self.coletar().erros["lynis"], "tempo esgotado")

    def test_pedido_parcial(self):
        self.programar_real()
        c = self.coletar(tipos=("lynis",))
        self.assertEqual({f.tipo for f in c.fatos}, {"lynis"})
        self.assertEqual(len(self.sim.comandos("lynis_auditoria")), 1)
        c = self.coletar(tipos=("maquina",))
        self.assertEqual((c.fatos, c.coletados), ([], ()))
        self.assertEqual(len(self.sim.comandos("lynis_auditoria")), 1)
        c = self.coletar(tipos=("lynis_achado",))
        self.assertEqual({f.tipo for f in c.fatos}, {"lynis_achado"})
        self.cfg = self.montar_config({"adaptadores": {"lynis": False}})
        self.assertEqual(self.coletar(tipos=("lynis_achado",)).fatos, [])

    def test_achados_demais(self):
        linhas = "".join(f"suggestion[]=T-{i}|texto {i}|-|-|\n" for i in range(5))
        self.sim.programar("lynis_auditoria", "")
        self.sim.arquivo(lynis.RELATORIO, "lynis_version=3.0.9\n" + linhas)
        with mock.patch.object(lynis, "MAX_ACHADOS", 3):
            c = self.coletar()
        self.assertIn("lynis_achado", c.erros)
        self.assertIn("lynis", c.coletados)

    def test_resumo_que_falha_vira_erro(self):
        self.programar_real()
        with mock.patch.object(lynis, "_resumo", side_effect=ValueError("x")):
            c = self.coletar()
        self.assertEqual(c.erros, {"lynis": "relatório do lynis malformado"})
        self.assertIn("lynis_achado", c.coletados)
