"""Fotografia: produtores, coleta por pedido, boot_id, Retrato e o fato do guardião."""
from __future__ import annotations

import types
import unittest
from unittest import mock

from guardiao import fotografia, modelos, principal, tempo
from guardiao.coletores.comum import Coleta
from tests.base import Base


def _falso(tipos, comportamento):
    chamadas = []

    def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None):
        chamadas.append({"tipos": tipos, "memoria": memoria, "rede": rede})
        return comportamento(tipos, agora, memoria)
    return types.SimpleNamespace(TIPOS=tuple(tipos), coletar=coletar, chamadas=chamadas)


class TestProdutores(Base):
    def test_chaves_sao_os_coletores_do_catalogo(self):
        coletores = {modelos.tipo_de_fato(t)["coletor"] for t in modelos.ids_do_catalogo("fatos")}
        self.assertEqual(set(fotografia.PRODUTORES), coletores - {"guardiao"})
        self.assertEqual(len(fotografia.PRODUTORES), 26)

    def test_tipos_do_modulo_iguais_ao_catalogo(self):
        for nome, modulo in fotografia.PRODUTORES.items():
            with self.subTest(nome):
                # a ordem não é contrato; os tipos e a ausência de repetição são
                self.assertEqual(len(set(modulo.TIPOS)), len(modulo.TIPOS))
                self.assertEqual(sorted(modulo.TIPOS), sorted(modelos.tipos_do_coletor(nome)))

    def test_tipos_de(self):
        rapida = fotografia.tipos_de(("rapida",))
        self.assertNotIn("guardiao", rapida)
        self.assertEqual(set(rapida), set(modelos.tipos_da_cadencia("rapida")) - {"guardiao"})
        self.assertEqual(fotografia.tipos_de("lenta"), modelos.tipos_da_cadencia("lenta"))
        tudo = fotografia.tipos_de(("rapida", "media", "lenta", "diaria", "noturna"))
        self.assertEqual(set(tudo), set(modelos.ids_do_catalogo("fatos")) - {"guardiao"})
        self.assertEqual(fotografia.tipos_de(()), ())


class TestColetar(Base):
    def _ok(self, nome_tipo, campos=None):
        def comportamento(tipos, agora, memoria):
            c = Coleta((nome_tipo,), tipos, agora)
            memoria["vezes"] = memoria.get("vezes", 0) + 1
            return c
        return comportamento

    def test_pedido_parcial_so_chama_os_donos(self):
        a = _falso(("escuta",), self._ok("escuta"))
        b = _falso(("sessao",), self._ok("sessao"))
        falsos = {nome: _falso(m.TIPOS, self._ok(m.TIPOS[0])) for nome, m in fotografia.PRODUTORES.items()}
        falsos.update({"rede_local": a, "sessoes": b})
        memoria = {}
        with mock.patch.dict(fotografia.PRODUTORES, falsos):
            fatos, erros = fotografia.coletar(self.amb, ("escuta", "guardiao"), memoria, self.agora)
        self.assertEqual(fatos, {"escuta": []})
        self.assertEqual(erros, {})
        self.assertEqual(len(a.chamadas), 1)
        self.assertEqual(a.chamadas[0]["tipos"], ("escuta",))
        self.assertIs(a.chamadas[0]["rede"], self.amb.rede)
        self.assertEqual(sum(len(f.chamadas) for n, f in falsos.items() if n != "rede_local"), 0)
        self.assertEqual(memoria, {"rede_local": {"vezes": 1}})

    def test_memoria_por_produtor(self):
        a = _falso(("escuta",), self._ok("escuta"))
        memoria = {"rede_local": {"vezes": 4}, "outro": {"x": 1}}
        with mock.patch.dict(fotografia.PRODUTORES, {"rede_local": a}):
            fotografia.coletar(self.amb, ("escuta",), memoria, self.agora)
        self.assertIs(a.chamadas[0]["memoria"], memoria["rede_local"])
        self.assertEqual(memoria, {"rede_local": {"vezes": 5}, "outro": {"x": 1}})

    def test_produtor_que_levanta(self):
        def quebra(tipos, agora, memoria):
            raise ZeroDivisionError("segredo do invasor")
        tipos = modelos.tipos_do_coletor("rede_local")
        q = _falso(tipos, quebra)
        s = _falso(("sessao",), self._ok("sessao"))
        with mock.patch.dict(fotografia.PRODUTORES, {"rede_local": q, "sessoes": s}):
            fatos, erros = fotografia.coletar(self.amb, tipos + ("sessao",), {}, self.agora)
        self.assertEqual(erros, {t: "falha interna (ZeroDivisionError)" for t in tipos})
        self.assertEqual(fatos, {"sessao": []})

    def test_sem_resposta_e_erro_e_fatos(self):
        def parcial(tipos, agora, memoria):
            c = Coleta(("escuta", "conexao", "interface"), tipos, agora)
            c.erro("conexao", "código de saída 1")
            return types.SimpleNamespace(coletados=("escuta",), fatos=list(c.fatos) + [
                self.fato("escuta", chave_="tcp:22:0.0.0.0", proto="tcp", porta=22, endereco="0.0.0.0"),
                "lixo"], erros=c.erros)
        p = _falso(("escuta", "conexao", "interface"), parcial)
        with mock.patch.dict(fotografia.PRODUTORES, {"rede_local": p}):
            fatos, erros = fotografia.coletar(self.amb, ("escuta", "conexao", "interface"), {}, self.agora)
        self.assertEqual([f.chave for f in fatos["escuta"]], ["tcp:22:0.0.0.0"])
        self.assertEqual(erros, {"conexao": "código de saída 1", "interface": fotografia.SEM_RESPOSTA})

    def test_de_verdade_no_simulador_vazio(self):
        pedidos = fotografia.tipos_de(("rapida", "media", "lenta", "diaria", "noturna"))
        memoria = {}
        fatos, erros = fotografia.coletar(self.amb, pedidos, memoria, self.agora)
        for t in pedidos:
            with self.subTest(t):
                self.assertTrue((t in fatos) != (t in erros))
        self.assertNotIn("guardiao", fatos)
        self.assertLessEqual(set(memoria), set(fotografia.PRODUTORES))
        for f in (f for lista in fatos.values() for f in lista):
            self.assertEqual(modelos.problemas_do_fato(f), [])


class TestBootId(Base):
    def test_le_sem_hifens(self):
        self.sim.arquivo(fotografia.CAMINHO_BOOT_ID, "0B5E6C1E-7a11-4000-8000-000000000001\n")
        self.assertEqual(fotografia.boot_id(self.amb.leitor), "0b5e6c1e7a1140008000000000000001")

    def test_ilegivel_ou_estranho(self):
        leitor = mock.Mock()
        leitor.ler_texto.side_effect = OSError("x")
        self.assertEqual(fotografia.boot_id(leitor), "")
        self.sim.arquivo(fotografia.CAMINHO_BOOT_ID, "nao e boot\n")
        self.assertEqual(fotografia.boot_id(self.amb.leitor), "")


class TestRetrato(Base):
    def _escuta(self, porta):
        return self.fato("escuta", chave_=f"tcp:{porta}:0.0.0.0", proto="tcp", porta=porta, endereco="0.0.0.0")

    def test_estado_troca_inteiro(self):
        r = fotografia.Retrato()
        self.assertFalse(r.coletado("escuta"))
        r.juntar({"escuta": [self._escuta(22), self._escuta(80)]}, {})
        r.juntar({"sessao": []}, {})
        self.assertEqual(len(r.fotografia(self.agora, "b").de("escuta")), 2)
        r.juntar({"escuta": [self._escuta(443)]}, {})
        foto = r.fotografia(self.agora, "b")
        self.assertEqual([f.dados["porta"] for f in foto.de("escuta")], [443])
        self.assertTrue(foto.coletado("sessao"))
        self.assertEqual(foto.quando, tempo.iso(self.agora))
        self.assertTrue(r.coletado("escuta"))

    def test_erro_tira_e_volta(self):
        r = fotografia.Retrato()
        r.juntar({"escuta": [self._escuta(22)]}, {})
        r.juntar({"escuta": [self._escuta(80)]}, {"escuta": "tempo esgotado"})
        foto = r.fotografia(self.agora, "b")
        self.assertFalse(foto.coletado("escuta"))
        self.assertFalse(r.coletado("escuta"))
        self.assertEqual(foto.erros, {"escuta": "tempo esgotado"})
        r.juntar({"escuta": [self._escuta(22)]}, {})
        foto = r.fotografia(self.agora, "b")
        self.assertTrue(foto.coletado("escuta"))
        self.assertEqual(dict(foto.erros), {})

    def test_evento_uma_vez(self):
        r = fotografia.Retrato()
        falha = self.fato("ssh_falha")
        r.juntar({"ssh_falha": [falha]}, {})
        self.assertEqual(r.fotografia(self.agora, "b").de("ssh_falha"), (falha,))
        r.juntar({"escuta": []}, {})
        foto = r.fotografia(self.agora, "b")
        self.assertEqual(foto.de("ssh_falha"), ())
        self.assertTrue(foto.coletado("ssh_falha"))
        r.juntar({}, {"ssh_falha": "ferramenta ausente"})
        self.assertFalse(r.coletado("ssh_falha"))
        self.assertEqual(r.de("ssh_falha"), ())


class TestFatoDoGuardiao(Base):
    def test_observar(self):
        r = fotografia.Retrato()
        fato = fotografia.fato_do_guardiao(self.amb, r, self.agora)
        self.assertEqual(modelos.problemas_do_fato(fato), [])
        self.assertEqual(fato.dados["modo"], "observar")
        self.assertFalse(fato.dados["firewall_capaz"])
        self.assertFalse(fato.dados["base_aprovada"])
        self.assertIsNone(fato.dados["base_aprovada_em"])
        self.assertEqual(fato.dados["cerebro_ligado"], bool(self.cfg["ollama"]["ligado"]))
        self.assertFalse(fato.dados["disjuntor"])

    def test_disjuntor_e_estado(self):
        est, _ = self.amb.estado()
        est["linha_de_base"]["aprovada_em"] = tempo.iso(self.agora)
        est["telegram"]["testado_em"] = tempo.iso(self.agora)
        est["cerebro"] = {"avaliado_em": tempo.iso(self.agora)}
        self.amb.armazem.salvar(est)
        principal.acionar_disjuntor(self.amb, "teste")
        r = fotografia.Retrato()
        fw = modelos.novo_fato("firewall", "firewall", {**self.fato("firewall").dados, "nft_disponivel": True},
                               tempo.iso(self.agora))
        r.juntar({"firewall": [fw]}, {})
        dados = fotografia.fato_do_guardiao(self.amb, r, self.agora).dados
        self.assertEqual(dados["modo"], "contencao")
        self.assertTrue(dados["disjuntor"])
        self.assertTrue(dados["base_aprovada"])
        self.assertTrue(dados["telegram_testado"])
        self.assertTrue(dados["modelo_avaliado"])
        self.assertFalse(dados["ensaio_feito"])
        self.assertTrue(dados["firewall_capaz"])


if __name__ == "__main__":
    unittest.main()
