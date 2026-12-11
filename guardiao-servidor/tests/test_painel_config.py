"""Testes da seção `painel` do config, dos registros novos do diário e dos comandos do painel na CLI."""

from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from guardiao import cli, config, modelos, principal
from guardiao.painel import autenticacao, contrato, troca
from tests.base import Base

RAIZ = Path(__file__).resolve().parent.parent
SENHA = "uma senha bem comprida"


def _com_painel(**valores) -> dict:
    return {"painel": valores}


class TestSecaoPainel(Base):
    def test_padroes(self):
        p = config.padrao()["painel"]
        self.assertIs(p["ligado"], False)
        self.assertEqual(p["porta"], 8787)
        self.assertEqual(p["conta"], "guardiao-painel")
        self.assertEqual(p["pasta_troca"], "/run/guardiao-painel")
        self.assertEqual(p["arquivo_senha"], "/var/lib/guardiao-painel/senha.json")
        self.assertEqual(p["sessao_min"], 30)
        self.assertIs(p["https"], False)
        self.assertEqual(list(p["nomes"]), [])
        self.assertEqual(dict(p["conversa"]), {"ligada": True, "explicar": True, "orcamento_hora": 30})
        self.assertEqual(p["porta"], contrato.PORTA_PADRAO)
        self.assertEqual(p["conta"], contrato.CONTA_PADRAO)
        self.assertEqual(p["pasta_troca"], contrato.PASTA_TROCA_PADRAO)
        self.assertEqual(p["arquivo_senha"], contrato.ARQUIVO_SENHA_PADRAO)

    def test_faixas(self):
        recusados = ({"porta": 80}, {"porta": 65536}, {"sessao_min": 1}, {"sessao_min": 241},
                     {"conversa": {"orcamento_hora": 121}}, {"conversa": {"orcamento_hora": -1}},
                     {"ligado": "sim"}, {"conta": "conta com espaço"}, {"pasta_troca": "relativa"},
                     {"pasta_troca": "/run/../etc"}, {"nomes": ["a.com"] * 2},
                     {"nomes": [f"n{i}.com" for i in range(9)]}, {"desconhecida": 1})
        for valores in recusados:
            with self.subTest(valores):
                with self.assertRaises(config.ConfigInvalida):
                    config.validar(_com_painel(**valores))
        for valores in ({"porta": 1024}, {"porta": 65535}, {"sessao_min": 5}, {"sessao_min": 240},
                        {"conversa": {"orcamento_hora": 0}}, {"ligado": True, "https": True}):
            with self.subTest(valores):
                config.validar(_com_painel(**valores))

    def test_nomes_de_host(self):
        ruins = ("painel exemplo.com", "painel/exemplo.com", "painel.exemplo.com:8787", "a" * 254,
                 "-painel.exemplo.com", "painel.-exemplo.com", "painel-.exemplo.com", "", "painel..com",
                 ".painel.com", "a" * 64 + ".com", "painel.com\n")
        for nome in ruins:
            with self.subTest(nome=nome):
                with self.assertRaises(config.ConfigInvalida) as erro:
                    config.validar(_com_painel(nomes=[nome]))
                self.assertIn("painel.nomes[0]", str(erro.exception))
        for nome in ("painel.exemplo.com.br", "localhost", "PAINEL.Exemplo.com", "a" * 63 + ".b", "x1-y2.z",
                     ".".join(["a" * 49] * 5) + ".a"):
            with self.subTest(nome=nome):
                self.assertEqual(list(config.validar(_com_painel(nomes=[nome]))["painel"]["nomes"]), [nome])

    def test_pasta_troca_em_run_nao_afrouxa_upload(self):
        config.validar(_com_painel(pasta_troca="/run/guardiao-painel"))
        with self.assertRaises(config.ConfigInvalida):
            config.validar({"web": {"pastas_upload": ["/run/guardiao-painel"]}})

    def test_exemplo_carrega(self):
        cfg = config.carregar(RAIZ / "config.exemplo.json")
        self.assertIs(cfg["painel"]["ligado"], False)
        bruto = json.loads((RAIZ / "config.exemplo.json").read_text(encoding="utf-8"))
        self.assertIn("painel", bruto)

    def test_somente_cli_existem(self):
        chaves = config.chaves()
        for caminho in contrato.SOMENTE_CLI:
            with self.subTest(caminho):
                self.assertIn(caminho, chaves)

    def test_registros_novos(self):
        self.assertIn("config", modelos.REGISTROS)
        self.assertIn("painel", modelos.REGISTROS)
        enum = json.loads((RAIZ / "schemas/diario.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(set(enum["properties"]["registro"]["enum"]), set(modelos.REGISTROS))
        self.assertEqual(self.amb.diario.registrar("painel", motivo="entrada")["registro"], "painel")
        self.assertEqual(self.amb.diario.registrar("config", motivo="aplicado")["registro"], "config")


class TestPrincipal(Base):
    def test_bytes_aleatorios(self):
        a, b = principal.bytes_aleatorios(16), principal.bytes_aleatorios(16)
        self.assertEqual((len(a), len(b)), (16, 16))
        self.assertNotEqual(a, b)
        self.assertEqual(principal.bytes_aleatorios(0), b"")

    def test_arquivo_config(self):
        self.assertIsNone(self.amb.arquivo_config)
        amb = principal.ambiente_de_teste(self.cfg, self.sim, self.transporte, self.relogio, self.dados,
                                          arquivo_config=str(Path(self.dados, "c.json")))
        self.assertEqual(amb.arquivo_config, Path(self.dados, "c.json"))
        real = principal.ambiente_real(self.cfg, arquivo_config="/etc/guardiao/config.json")
        self.assertEqual(real.arquivo_config, Path("/etc/guardiao/config.json"))


class BaseCliPainel(Base):
    def setUp(self):
        super().setUp()
        self.pasta = Path(tempfile.mkdtemp(prefix="guardiao-painel-"))
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def rodar(self, *argv, entrada=None, amb=None):
        saida = io.StringIO()
        codigo = cli.principal(list(argv), amb=amb or self.amb, saida=saida, entrada=entrada,
                               perguntar=lambda _p: "")
        return codigo, saida.getvalue()

    def ambiente(self, cfg, arquivo_config=None):
        return principal.ambiente_de_teste(cfg, self.sim, self.transporte, self.relogio, self.dados,
                                           dormir=self.dormidas.append, aleatorio=self.aleatorio,
                                           arquivo_config=arquivo_config)


class TestPainelSenha(BaseCliPainel):
    def amb_com_senha(self):
        caminho = self.pasta / "senha.json"
        cfg = self.montar_config(_com_painel(arquivo_senha=str(caminho)))
        return self.ambiente(cfg), caminho

    def test_grava_e_confere(self):
        amb, caminho = self.amb_com_senha()
        respostas = iter([SENHA, SENHA])
        codigo, texto = self.rodar("painel-senha", entrada=lambda _p: next(respostas), amb=amb)
        self.assertEqual(codigo, 0, texto)
        self.assertNotIn(SENHA, texto)
        registro = autenticacao.ler_registro(caminho)
        self.assertTrue(autenticacao.conferir_senha(registro, SENHA))
        self.assertFalse(autenticacao.conferir_senha(registro, SENHA + "x"))
        pedidos = Path(self.dados, "pedidos")
        self.assertEqual([p for p in pedidos.iterdir() if p.is_file()] if pedidos.exists() else [], [])

    def test_senhas_diferentes(self):
        amb, caminho = self.amb_com_senha()
        respostas = iter([SENHA, SENHA + "x"])
        codigo, _texto = self.rodar("painel-senha", entrada=lambda _p: next(respostas), amb=amb)
        self.assertEqual(codigo, 1)
        self.assertFalse(caminho.exists())

    def test_pasta_inexistente(self):
        cfg = self.montar_config(_com_painel(arquivo_senha=str(self.pasta / "falta" / "senha.json")))
        respostas = iter([SENHA, SENHA])
        codigo, texto = self.rodar("painel-senha", entrada=lambda _p: next(respostas), amb=self.ambiente(cfg))
        self.assertEqual(codigo, 1)
        self.assertIn("não consegui gravar a senha", texto)
        self.assertNotIn("Traceback", texto)


class TestLinhaPainel(BaseCliPainel):
    def montar_troca(self):
        for parte in ("saida", "saida/respostas", "pedidos"):
            (self.pasta / parte).mkdir()
        for parte in (self.pasta, self.pasta / "saida", self.pasta / "saida" / "respostas"):
            os.chmod(parte, 0o750)

    def linha(self, amb) -> str:
        return cli._linha_painel(amb)

    def test_desligado(self):
        self.assertEqual(self.linha(self.amb), "Painel: desligado")

    def test_conta_inexistente(self):
        cfg = self.montar_config(_com_painel(ligado=True, conta="conta-que-nao-existe"))
        with mock.patch.object(troca, "uid_da_conta", return_value=None):
            self.assertEqual(self.linha(self.ambiente(cfg)),
                             "Painel: ligado, mas a conta conta-que-nao-existe não existe")

    def test_pasta_certa_e_errada(self):
        self.montar_troca()
        cfg = self.montar_config(_com_painel(ligado=True, pasta_troca=str(self.pasta)))
        amb = self.ambiente(cfg)
        uid = os.geteuid()
        with mock.patch.object(troca, "uid_da_conta", return_value=uid):
            self.assertEqual(self.linha(amb), "Painel: ligado (pasta de troca certa)")
            shutil.rmtree(self.pasta / "pedidos")
            self.assertEqual(self.linha(amb), "Painel: ligado, mas pedidos/ não existe")
        with mock.patch.object(troca, "uid_da_conta", return_value=uid), \
                mock.patch.object(troca.Troca, "conferir", return_value="motivo\x1b[31m sujo"):
            linha = self.linha(amb)
        self.assertTrue(linha.startswith("Painel: ligado, mas motivo"))
        self.assertNotIn("\x1b", linha)
        with mock.patch.object(troca, "uid_da_conta", return_value=uid), \
                mock.patch.object(troca.Troca, "conferir", side_effect=PermissionError):
            self.assertIn("não consegui conferir", self.linha(amb))

    def test_status_e_diagnostico(self):
        from tests.test_cli import CerebroFalso
        with mock.patch.object(cli, "Cerebro", CerebroFalso), \
                mock.patch("guardiao.fotografia.coletar", return_value=({}, {})):
            for comando in ("status", "diagnostico"):
                with self.subTest(comando):
                    _codigo, texto = self.rodar(comando)
                    self.assertIn("Painel: desligado", texto)


class GuardiaoFalso:
    """Substitui guardiao.laco.Guardiao: devolve os códigos da lista e guarda o ambiente de cada volta."""

    codigos: list = []
    ambientes: list = []
    ao_rodar = None

    def __init__(self, amb):
        self.amb = amb
        GuardiaoFalso.ambientes.append(amb)

    def rodar(self, parar):
        if GuardiaoFalso.ao_rodar:
            GuardiaoFalso.ao_rodar(len(GuardiaoFalso.ambientes))
        return GuardiaoFalso.codigos.pop(0)


class TestRecarga(BaseCliPainel):
    def setUp(self):
        super().setUp()
        self.arquivo = self.pasta / "config.json"
        self.escrever(self.arquivo, {"dados": {"pasta": self.dados}, "ssh": {"limiar_falhas": 8}})
        self.amb = self.ambiente(config.carregar(self.arquivo), arquivo_config=self.arquivo)
        GuardiaoFalso.codigos = []
        GuardiaoFalso.ambientes = []
        GuardiaoFalso.ao_rodar = None
        p = mock.patch("guardiao.laco.Guardiao", GuardiaoFalso)
        p.start()
        self.addCleanup(p.stop)
        self.erros = io.StringIO()
        p = mock.patch("sys.stderr", self.erros)
        p.start()
        self.addCleanup(p.stop)

    @staticmethod
    def escrever(caminho, dados):
        Path(caminho).write_text(json.dumps(dados), encoding="utf-8")

    def vigiar(self, amb=None, injetado=True):
        return cli._cmd_vigiar(amb or self.amb, None, io.StringIO(), None, injetado=injetado)

    def test_recarrega_o_config_novo(self):
        GuardiaoFalso.codigos = [contrato.RECARREGAR, 0]

        def mudar(volta):
            if volta == 1:
                self.escrever(self.arquivo, {"dados": {"pasta": self.dados}, "ssh": {"limiar_falhas": 12}})
        GuardiaoFalso.ao_rodar = mudar
        self.assertEqual(self.vigiar(), 0)
        primeiro, segundo = GuardiaoFalso.ambientes
        self.assertEqual(primeiro.cfg["ssh"]["limiar_falhas"], 8)
        self.assertEqual(segundo.cfg["ssh"]["limiar_falhas"], 12)
        self.assertIsNot(primeiro, segundo)
        for nome in ("relogio", "dormir", "aleatorio", "sistema", "transporte", "raiz", "pasta_dados",
                     "arquivo_config"):
            self.assertEqual(getattr(segundo, nome), getattr(primeiro, nome), nome)
        self.assertEqual(self.erros.getvalue(), "")

    def test_restaura_a_copia_antes(self):
        GuardiaoFalso.codigos = [contrato.RECARREGAR, 0]
        velha = self.pasta / "config.json.antes-20261210T000000Z"
        nova = self.pasta / "config.json.antes-20261211T000000Z"
        self.escrever(velha, {"dados": {"pasta": self.dados}, "ssh": {"limiar_falhas": 9}})
        self.escrever(nova, {"dados": {"pasta": self.dados}, "ssh": {"limiar_falhas": 10}})
        os.utime(velha, (1000, 1000))
        os.utime(nova, (2000, 2000))
        (self.pasta / "config.json.antes-link").symlink_to(velha)
        GuardiaoFalso.ao_rodar = lambda volta: volta == 1 and self.arquivo.write_text("{quebrado", encoding="utf-8")
        self.assertEqual(self.vigiar(), 0)
        self.assertEqual(GuardiaoFalso.ambientes[1].cfg["ssh"]["limiar_falhas"], 10)
        self.assertEqual(self.arquivo.read_bytes(), nova.read_bytes())
        self.assertEqual(self.arquivo.stat().st_mode & 0o777, 0o600)
        self.assertIn("voltei para a cópia config.json.antes-20261211T000000Z", self.erros.getvalue())
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir() if p.name.startswith(".")), [])

    def test_sem_copia_segue_com_o_antigo(self):
        GuardiaoFalso.codigos = [contrato.RECARREGAR, contrato.RECARREGAR, 0]
        self.escrever(self.pasta / "config.json.antes-1", {"modo_inicial": "furioso"})
        GuardiaoFalso.ao_rodar = lambda volta: volta == 1 and self.arquivo.write_text("{", encoding="utf-8")
        self.assertEqual(self.vigiar(), 0)
        self.assertEqual(len(GuardiaoFalso.ambientes), 3)
        self.assertIs(GuardiaoFalso.ambientes[1].cfg, self.amb.cfg)
        self.assertIn("sigo com o config anterior", self.erros.getvalue())

    def test_sem_arquivo_config_sai_com_zero(self):
        GuardiaoFalso.codigos = [contrato.RECARREGAR]
        self.assertEqual(self.vigiar(self.ambiente(self.cfg)), 0)
        self.assertEqual(len(GuardiaoFalso.ambientes), 1)

    def test_outros_codigos_passam(self):
        GuardiaoFalso.codigos = [3]
        self.assertEqual(self.vigiar(), 3)

    def test_ambiente_real_na_recarga(self):
        GuardiaoFalso.codigos = [contrato.RECARREGAR, 0]
        outro = self.ambiente(self.cfg, arquivo_config=self.arquivo)
        with mock.patch("signal.signal"), \
                mock.patch.object(cli.princ, "ambiente_real", return_value=outro) as real:
            self.assertEqual(self.vigiar(injetado=False), 0)
        self.assertEqual(real.call_args.kwargs["arquivo_config"], self.arquivo)
        self.assertIs(GuardiaoFalso.ambientes[1], outro)

    def test_ambiente_novo_falha(self):
        GuardiaoFalso.codigos = [contrato.RECARREGAR, 0]
        with mock.patch("signal.signal"), \
                mock.patch.object(cli.princ, "ambiente_real", side_effect=PermissionError):
            self.assertEqual(self.vigiar(injetado=False), 0)
        self.assertIs(GuardiaoFalso.ambientes[1], self.amb)
        self.assertIn("sigo com o anterior", self.erros.getvalue())

    def test_parar_marcado_nao_recarrega(self):
        GuardiaoFalso.codigos = [contrato.RECARREGAR]
        GuardiaoFalso.ao_rodar = lambda _v: None
        with mock.patch("threading.Event.is_set", return_value=True):
            self.assertEqual(self.vigiar(), 0)
        self.assertEqual(len(GuardiaoFalso.ambientes), 1)

    def test_principal_passa_o_arquivo(self):
        with mock.patch.object(cli.princ, "ambiente_real", return_value=self.amb) as real:
            cli.principal(["--config", str(self.arquivo), "status"], saida=io.StringIO())
        self.assertEqual(real.call_args.kwargs["arquivo_config"], str(self.arquivo))


if __name__ == "__main__":  # pragma: no cover
    import unittest
    unittest.main()
