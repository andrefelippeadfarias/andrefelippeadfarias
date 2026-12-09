"""Testes do ponto de montagem: Ambiente, modos, disjuntor e retomada."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from guardiao import principal, sistema
from guardiao.estado import ErroDiario
from guardiao.rede import Rede
from guardiao.sistema import EfeitoNegado, Efeitos, Leitor
from tests.base import Base

PRONTO = {"administradores": {"ips": ["198.51.100.0/24"]}, "telegram": {"id_dono": 123456}}


def _desfazer():
    return frozenset(n for n, e in sistema.EFEITOS.items() if e.classe == "desfazer")


class TestAmbiente(Base):
    def test_objetos_montados(self):
        amb = self.amb
        self.assertIsInstance(amb.leitor, Leitor)
        self.assertIsInstance(amb.rede, Rede)
        self.assertEqual(amb.raiz, self.raiz)
        self.assertEqual(str(amb.pasta_dados), self.dados)
        self.assertEqual(amb.agora(), self.agora)
        self.avancar(60)
        self.assertEqual(amb.agora(), self.agora)
        self.assertIs(amb.aleatorio, self.aleatorio)
        amb.dormir(3)
        self.assertEqual(self.dormidas, [3])

    def test_leitor_usa_o_simulador(self):
        self.sim.programar("who", "root pts/0\n")
        self.assertEqual(self.amb.leitor.rodar("who").saida, "root pts/0\n")

    def test_pedidos_aceitam_os_comandos(self):
        for comando in principal.COMANDOS:
            self.amb.pedidos.deixar(comando)
        self.assertEqual([p["comando"] for p in self.amb.pedidos.consumir()], list(principal.COMANDOS))

    def test_estado_inicial_vem_do_config(self):
        est, origem = self.amb.estado()
        self.assertEqual(origem, "novo")
        self.assertEqual(est, principal.estado_inicial(self.cfg))
        self.assertEqual(est["modo"], "observar")

    def test_ambiente_real_monta_sem_tocar_em_nada(self):
        cfg = self.montar_config()
        amb = principal.ambiente_real(cfg)
        self.assertIsInstance(amb.sistema, sistema.Sistema)
        self.assertEqual(amb.raiz, "/")
        self.assertEqual(str(amb.pasta_dados), self.dados)
        self.assertEqual(amb.agora().utcoffset().total_seconds(), 0)
        self.assertEqual(principal.modo_efetivo(amb), "observar")

    def test_ambiente_de_teste_com_padroes(self):
        amb = principal.ambiente_de_teste(self.cfg, self.sim, self.transporte, self.relogio, self.dados)
        self.assertIsNone(amb.dormir(5))
        self.assertEqual(amb.aleatorio.random(), principal.random.Random(0).random())


class TestModoEfetivo(Base):
    CONFIG = PRONTO

    def pronto(self):
        est, _ = self.amb.estado()
        est["linha_de_base"]["aprovada_em"] = "2026-12-09T12:00:00Z"
        est["telegram"]["testado_em"] = "2026-12-09T12:00:00Z"
        est["ensaio"]["feito_em"] = "2026-12-09T12:00:00Z"
        self.amb.armazem.salvar(est)

    def test_observar_por_padrao(self):
        self.assertEqual(principal.modo_efetivo(self.amb), "observar")

    def test_proteger_guardado_e_pronto(self):
        self.pronto()
        principal.mudar_modo(self.amb, "proteger")
        self.assertEqual(principal.modo_efetivo(self.amb), "proteger")

    def test_proteger_sem_requisitos_vale_observar(self):
        est, _ = self.amb.estado()
        est["modo"] = "proteger"
        self.amb.armazem.salvar(est)
        self.assertEqual(principal.modo_efetivo(self.amb), "observar")

    def test_disjuntor_da_contencao(self):
        self.pronto()
        principal.mudar_modo(self.amb, "proteger")
        principal.acionar_disjuntor(self.amb, "dois erros do nft")
        self.assertEqual(principal.modo_efetivo(self.amb), "contencao")

    def test_parar_vence_tudo(self):
        self.pronto()
        principal.mudar_modo(self.amb, "proteger")
        principal.acionar_disjuntor(self.amb, "teste")
        (self.amb.pasta_dados / "PARAR").write_text("")
        self.assertEqual(principal.modo_efetivo(self.amb), "parado")

    def test_estado_recuperado_da_copia_da_contencao(self):
        self.pronto()
        principal.mudar_modo(self.amb, "proteger")
        self.amb.armazem.arquivo.write_text("{corrompido")
        self.assertEqual(self.amb.estado()[1], "bak")
        self.assertEqual(principal.modo_efetivo(self.amb), "contencao")
        principal.retomar(self.amb)
        self.assertEqual(self.amb.estado()[1], "ok")
        # a cópia é de antes de ligar proteger: vale o que ela diz
        self.assertEqual(principal.modo_efetivo(self.amb), "observar")

    def test_estado_perdido_da_contencao(self):
        principal.mudar_modo(self.amb, "observar")
        principal.mudar_modo(self.amb, "observar")
        self.amb.armazem.arquivo.write_text("x")
        self.amb.armazem.copia.write_text("x")
        self.assertEqual(principal.modo_efetivo(self.amb), "contencao")

    def test_modo_desconhecido_vale_observar(self):
        est, _ = self.amb.estado()
        est["modo"] = "inventado"
        self.amb.armazem.salvar(est)
        self.assertEqual(principal.modo_efetivo(self.amb), "observar")


class TestFaltaParaProteger(Base):
    def test_tudo_falta(self):
        faltas = principal.falta_para_proteger(self.amb)
        self.assertEqual(len(faltas), 4)
        self.assertTrue(any("linha de base" in f for f in faltas))
        self.assertTrue(any("Telegram" in f for f in faltas))
        self.assertTrue(any("administradores" in f for f in faltas))
        self.assertTrue(any("ensaio" in f for f in faltas))

    def test_telegram_sem_id_falta_mesmo_testado(self):
        est, _ = self.amb.estado()
        est["telegram"]["testado_em"] = "2026-12-09T12:00:00Z"
        self.amb.armazem.salvar(est)
        self.assertTrue(any("Telegram" in f for f in principal.falta_para_proteger(self.amb)))


class TestFaltaComConfigPronta(Base):
    CONFIG = PRONTO

    def test_nada_falta(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = "2026-12-09T12:00:00Z"
        self.amb.armazem.salvar(est)
        self.assertEqual(principal.falta_para_proteger(self.amb), [])

    def test_so_o_estado_falta(self):
        self.assertEqual(len(principal.falta_para_proteger(self.amb)), 3)


class TestEfeitosDoModo(Base):
    CONFIG = PRONTO

    def preparar_proteger(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = "2026-12-09T12:00:00Z"
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")

    def test_efeitos_recebem_as_pastas_de_upload_do_config(self):
        self.assertEqual(principal.efeitos_do_modo(self.amb).pastas_upload,
                         tuple(p.rstrip("/") for p in self.amb.cfg["web"]["pastas_upload"]))

    def test_observar_nenhum_efeito(self):
        efeitos = principal.efeitos_do_modo(self.amb)
        self.assertIsInstance(efeitos, Efeitos)
        self.assertEqual(efeitos.permitidos, frozenset())
        self.sim.processo(4242, inicio=1)
        with self.assertRaises(EfeitoNegado):
            efeitos.sinalizar(4242, 1, "sinal_parar", self.sim.boot_id)
        self.afirmar_zero_efeitos()

    def test_parado_nenhum_efeito(self):
        self.preparar_proteger()
        (self.amb.pasta_dados / "PARAR").write_text("")
        efeitos = principal.efeitos_do_modo(self.amb, {"nft_aplicar": lambda s: True})
        self.assertEqual(efeitos.permitidos, frozenset())
        with self.assertRaises(EfeitoNegado):
            efeitos.rodar("nft_aplicar", entrada="add element inet guardiao banidos4 { 203.0.113.7 }\n")
        self.afirmar_zero_efeitos()

    def test_contencao_so_desfaz(self):
        self.preparar_proteger()
        principal.acionar_disjuntor(self.amb, "teto")
        efeitos = principal.efeitos_do_modo(self.amb)
        self.assertEqual(efeitos.permitidos, _desfazer())
        self.assertTrue(all(sistema.EFEITOS[n].classe == "desfazer" for n in efeitos.permitidos))
        self.assertNotIn("nft_aplicar", efeitos.permitidos)

    def test_em_qualquer_modo_libera_so_desfazer(self):
        # JOR-04: desfazer pedido pelo dono vale em observar e em parado; sem o pedido, nada.
        desfazer = frozenset(n for n, e in sistema.EFEITOS.items() if e.classe == "desfazer")
        self.assertTrue(desfazer)
        self.assertEqual(principal.modo_efetivo(self.amb), "observar")
        self.assertEqual(principal.efeitos_do_modo(self.amb, em_qualquer_modo=True).permitidos, desfazer)
        self.assertEqual(principal.efeitos_do_modo(self.amb, em_qualquer_modo=False).permitidos, frozenset())
        (self.amb.pasta_dados / "PARAR").write_text("")
        self.assertEqual(principal.modo_efetivo(self.amb), "parado")
        self.assertEqual(principal.efeitos_do_modo(self.amb, em_qualquer_modo=True).permitidos, desfazer)
        self.assertEqual(principal.efeitos_do_modo(self.amb).permitidos, frozenset())

    def test_em_qualquer_modo_em_proteger_continua_tudo(self):
        self.preparar_proteger()
        self.assertEqual(principal.efeitos_do_modo(self.amb, em_qualquer_modo=True).permitidos,
                         frozenset(sistema.EFEITOS))

    def test_proteger_tudo(self):
        self.preparar_proteger()
        validadores = {"nft_aplicar": lambda s: True}
        efeitos = principal.efeitos_do_modo(self.amb, validadores)
        self.assertEqual(efeitos.permitidos, frozenset(sistema.EFEITOS))
        self.sim.programar("nft_aplicar", "")
        efeitos.rodar("nft_aplicar", entrada="flush set inet guardiao banidos4\n")
        self.assertEqual(len(self.sim.efeitos_feitos()), 1)


class TestMudancas(Base):
    CONFIG = PRONTO

    def test_mudar_modo_registra_antes(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = "2026-12-09T12:00:00Z"
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger", "dono pediu")
        registro = self.diario()[-1]
        self.assertEqual(registro["registro"], "modo")
        self.assertEqual(registro["antes"], {"modo": "observar"})
        self.assertEqual(registro["depois"], {"modo": "proteger"})
        self.assertEqual(registro["motivo"], "dono pediu")
        self.assertEqual(self.amb.estado()[0]["modo"], "proteger")

    def test_proteger_recusado_sem_requisitos(self):
        with self.assertRaises(principal.ModoRecusado) as ctx:
            principal.mudar_modo(self.amb, "proteger")
        self.assertEqual(len(ctx.exception.faltas), 3)
        self.assertEqual(self.diario(), [])
        self.assertEqual(self.amb.estado()[0]["modo"], "observar")

    def test_modo_que_o_dono_nao_escolhe(self):
        for modo in ("contencao", "parado", "ativo"):
            with self.assertRaises(principal.ModoRecusado):
                principal.mudar_modo(self.amb, modo)
        self.assertEqual(self.diario(), [])

    def test_disjuntor_registra_e_grava(self):
        principal.acionar_disjuntor(self.amb, "dois erros seguidos")
        registro = self.diario()[-1]
        self.assertEqual(registro["registro"], "disjuntor")
        self.assertEqual(registro["motivo"], "dois erros seguidos")
        disj = self.amb.estado()[0]["disjuntor"]
        self.assertTrue(disj["aberto"])
        self.assertEqual(disj["desde"], "2026-12-09T12:00:00Z")

    def test_retomar_fecha_disjuntor_e_tira_parar(self):
        principal.acionar_disjuntor(self.amb, "x")
        self.amb.arquivo_parar.write_text("")
        principal.retomar(self.amb)
        self.assertEqual(self.diario()[-1]["registro"], "retomada")
        self.assertTrue(self.diario()[-1]["antes"]["parado"])
        self.assertFalse(self.amb.arquivo_parar.exists())
        self.assertFalse(self.amb.estado()[0]["disjuntor"]["aberto"])
        self.assertEqual(principal.modo_efetivo(self.amb), "observar")

    def test_retomar_sem_parar(self):
        principal.retomar(self.amb)
        self.assertFalse(self.diario()[-1]["antes"]["parado"])

    def test_falha_no_diario_impede_cada_mudanca(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = "2026-12-09T12:00:00Z"
        self.amb.armazem.salvar(est)
        self.amb.arquivo_parar.write_text("")
        antes = self.amb.armazem.arquivo.read_bytes()
        with mock.patch.object(self.amb.diario, "registrar", side_effect=ErroDiario("disco cheio")):
            for chamada in (lambda: principal.mudar_modo(self.amb, "proteger"),
                            lambda: principal.acionar_disjuntor(self.amb, "x"),
                            lambda: principal.retomar(self.amb)):
                with self.assertRaises(ErroDiario):
                    chamada()
        self.assertEqual(self.amb.armazem.arquivo.read_bytes(), antes)
        self.assertTrue(self.amb.arquivo_parar.exists())
        self.assertEqual(self.diario(), [])

    def test_diario_real_sem_permissao_impede(self):
        # Falha de gravação simulada sem depender de chmod (root ignora permissão): o
        # diario.jsonl é uma pasta, e também um os.open que nega com PermissionError.
        self.amb.diario.arquivo.mkdir()
        with self.assertRaises(ErroDiario):
            principal.acionar_disjuntor(self.amb, "x")
        self.assertFalse(self.amb.estado()[0]["disjuntor"]["aberto"])
        self.amb.diario.arquivo.rmdir()
        abrir = os.open

        def negar(caminho, *args, **kwargs):
            if str(caminho).endswith(".jsonl"):
                raise PermissionError(13, "Permission denied")
            return abrir(caminho, *args, **kwargs)

        with mock.patch("guardiao.estado.os.open", side_effect=negar), self.assertRaises(ErroDiario):
            principal.acionar_disjuntor(self.amb, "x")
        self.assertFalse(self.amb.estado()[0]["disjuntor"]["aberto"])


if __name__ == "__main__":
    unittest.main()


class TestFase3Principal(Base):
    CONFIG = PRONTO

    def preparar_proteger(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = "2026-12-09T12:00:00Z"
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")

    def test_registrar_avaliacao_e_o_ultimo_comando(self):
        self.assertEqual(principal.COMANDOS[-1], "registrar_avaliacao")
        self.amb.pedidos.deixar("registrar_avaliacao")
        self.assertEqual([p["comando"] for p in self.amb.pedidos.consumir()], ["registrar_avaliacao"])

    def test_memoria_vazia_sem_arquivo(self):
        self.assertEqual(self.amb.memoria(), {"versao": principal.VERSAO_MEMORIA})
        self.assertFalse((self.amb.pasta_dados / "memoria.json").exists())

    def test_memoria_le_o_disco_agora(self):
        mem = self.amb.memoria()
        mem["vigia"] = {"x": 1}
        self.amb.memorias.salvar(mem)
        self.assertTrue((self.amb.pasta_dados / "memoria.json").exists())
        self.assertEqual(self.amb.memoria()["vigia"], {"x": 1})
        self.assertNotIn("memoria", self.amb.estado()[0])

    def test_memoria_que_nao_e_dict(self):
        with mock.patch.object(self.amb.memorias, "carregar", return_value=([1], "ok")):
            self.assertEqual(self.amb.memoria(), {})

    def test_memoria_corrompida_volta_ao_inicial(self):
        (self.amb.pasta_dados / "memoria.json").write_text("[1, 2]")
        self.assertEqual(self.amb.memoria(), {"versao": principal.VERSAO_MEMORIA})

    def test_ensaio_em_observar_so_nft(self):
        efeitos = principal.efeitos_de_ensaio(self.amb, {"nft_aplicar": lambda s: True})
        self.assertIsInstance(efeitos, Efeitos)
        self.assertEqual(efeitos.permitidos, frozenset({"nft_aplicar", "nft_desfazer"}))
        self.sim.processo(4242, inicio=1)
        with self.assertRaises(EfeitoNegado):
            efeitos.sinalizar(4242, 1, "sinal_parar", self.sim.boot_id)
        self.sim.programar("nft_aplicar", "")
        efeitos.rodar("nft_aplicar", entrada="add element inet guardiao banidos4 { 192.0.2.123 }\n")
        self.assertEqual(len(self.sim.efeitos_feitos()), 1)

    def test_ensaio_em_proteger_tambem_so_nft(self):
        self.preparar_proteger()
        self.assertEqual(principal.efeitos_de_ensaio(self.amb).permitidos,
                         frozenset({"nft_aplicar", "nft_desfazer"}))

    def test_ensaio_parado_nada(self):
        (self.amb.pasta_dados / "PARAR").write_text("")
        efeitos = principal.efeitos_de_ensaio(self.amb, {"nft_aplicar": lambda s: True})
        self.assertEqual(efeitos.permitidos, frozenset())
        with self.assertRaises(EfeitoNegado):
            efeitos.rodar("nft_aplicar", entrada="add element inet guardiao banidos4 { 192.0.2.123 }\n")
        self.afirmar_zero_efeitos()

    def test_ensaio_contencao_nada(self):
        principal.acionar_disjuntor(self.amb, "teto")
        self.assertEqual(principal.efeitos_de_ensaio(self.amb).permitidos, frozenset())

    def test_ensaio_no_all(self):
        self.assertIn("efeitos_de_ensaio", principal.__all__)
