"""Testes de guardiao/cli.py: a linha de comando."""

from __future__ import annotations

import io
import json
import os
import stat
from pathlib import Path
from unittest import mock

from guardiao import cli, comandos, fotografia, laco, modelos, principal, tempo
from guardiao.alertas import telegram
from guardiao.estado import Armazem, Diario, Trava
from guardiao.vigia import linha_de_base
from tests.base import Base

TOKEN = "123456789:AAbbCCddEEffGGhhIIjjKKllMMnnOOppQQ"
CANARIO = "CANARIO-hostil-7731"
BOOT = "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0\n"


class CerebroFalso:
    def __init__(self, amb=None):
        self.amb = amb

    def disponivel(self):
        return True, ""

    def perguntar(self, pergunta_id, dado="", alto_impacto=False, avaliando=False):
        return None


class BaseCli(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(telegram, "UID_DONO", os.getuid())
        p.start()
        self.addCleanup(p.stop)
        self.sim.arquivo(fotografia.CAMINHO_BOOT_ID, BOOT)

    def rodar(self, *argv, entrada=None):
        saida = io.StringIO()
        codigo = cli.principal(list(argv), amb=self.amb, saida=saida, entrada=entrada)
        return codigo, saida.getvalue()

    def laco_vivo(self):
        trava = Trava(self.amb.pasta_dados)
        trava.__enter__()
        self.addCleanup(trava.__exit__, None, None, None)

    def coleta(self, *fatos, erros=None):
        grupos: dict = {}
        for f in fatos:
            grupos.setdefault(f.tipo, []).append(f)

        def falsa(amb, tipos, memoria, agora):
            return ({t: v for t, v in grupos.items() if t in tipos},
                    {t: m for t, m in (erros or {}).items() if t in tipos})
        p = mock.patch.object(fotografia, "coletar", side_effect=falsa)
        self.addCleanup(p.stop)
        return p.start()


class TestUso(BaseCli):
    def test_uso_errado(self):
        self.assertEqual(self.rodar()[0], 2)
        self.assertEqual(self.rodar("nao-existe")[0], 2)
        self.assertEqual(self.rodar("modo", "furioso")[0], 2)
        self.assertEqual(self.rodar("isolar", "abc")[0], 2)
        codigo, texto = self.rodar("--help")
        self.assertEqual(codigo, 0)
        self.assertIn("linha-de-base", texto)

    def test_erro_interno_sem_traceback(self):
        with mock.patch.object(principal, "modo_efetivo", side_effect=RuntimeError(CANARIO)):
            codigo, texto = self.rodar("status")
        self.assertEqual(codigo, 1)
        self.assertIn("erro interno (RuntimeError)", texto)
        self.assertNotIn("Traceback", texto)
        self.assertNotIn(CANARIO, texto)

    def test_config_invalido_sem_amb(self):
        ruim = Path(self.dados, "config.json")
        ruim.write_text('{"modo_inicial": "furioso"}')
        saida = io.StringIO()
        self.assertEqual(cli.principal(["--config", str(ruim), "status"], saida=saida), 1)
        self.assertIn("config inválido", saida.getvalue())
        self.assertNotIn("Traceback", saida.getvalue())
        saida = io.StringIO()
        self.assertEqual(cli.principal(["--config", str(Path(self.dados, "falta.json")), "status"], saida=saida), 1)
        self.assertIn("config inválido", saida.getvalue())

    def test_ambiente_real_falha(self):
        bom = Path(self.dados, "config.json")
        bom.write_text(json.dumps({"dados": {"pasta": self.dados}}))
        saida = io.StringIO()
        with mock.patch.object(principal, "ambiente_real", side_effect=OSError("x")):
            self.assertEqual(cli.principal(["--config", str(bom), "status"], saida=saida), 1)
        self.assertIn("não consegui preparar", saida.getvalue())
        with mock.patch.object(principal, "ambiente_real", return_value=self.amb):
            self.assertEqual(cli.principal(["--config", str(bom), "status"], saida=io.StringIO()), 0)


MUDANCAS = (
    (("retomar",), "retomar", {}),
    (("modo", "proteger"), "modo", {"modo": "proteger"}),
    (("desfazer", "ac-0123456789ab"), "desfazer", {"id": "ac-0123456789ab"}),
    (("desbloquear", "203.0.113.9"), "desbloquear", {"ip": "203.0.113.9"}),
    (("isolar", "5"), "isolar", {"minutos": 5}),
    (("encerrar", "ac-0123456789ab"), "encerrar", {"id": "ac-0123456789ab"}),
    (("linha-de-base", "aprovar"), "aprovar_base", {}),
    (("testar-alerta",), "testar_alerta", {}),
    (("ensaio", "--confirmar"), "ensaio", {}),
)


class TestMudancas(BaseCli):
    def test_laco_vivo_deixa_pedido(self):
        self.laco_vivo()
        for argv, comando, argumentos in MUDANCAS:
            with self.subTest(comando=comando):
                codigo, texto = self.rodar(*argv)
                self.assertEqual(codigo, 0)
                self.assertEqual(texto.strip(), cli.PEDIDO_REGISTRADO)
                pedidos = self.amb.pedidos.consumir()
                self.assertEqual([(p["comando"], p["argumentos"], p["origem"]) for p in pedidos],
                                 [(comando, argumentos, "cli")])
        self.assertEqual(self.diario(), [])

    def test_sem_laco_atende(self):
        for argv, comando, argumentos in MUDANCAS:
            with self.subTest(comando=comando), \
                    mock.patch.object(comandos, "atender", return_value="resposta") as atender:
                codigo, texto = self.rodar(*argv)
                self.assertEqual((codigo, texto.strip()), (0, "resposta"))
                args = atender.call_args.args
                self.assertIs(args[0], self.amb)
                self.assertEqual(args[2:], (comando, argumentos, "cli"))
                foto = atender.call_args.kwargs["foto"]
                self.assertEqual(foto is not None, comando == "encerrar")
        self.assertEqual(self.amb.pedidos.consumir(), [])

    def test_modo_observar_de_verdade(self):
        principal.mudar_modo(self.amb, "observar")
        codigo, texto = self.rodar("modo", "observar")
        self.assertEqual(codigo, 0)
        self.assertEqual([r["registro"] for r in self.diario()], ["modo", "modo"])
        codigo, texto = self.rodar("modo", "proteger")
        self.assertIn("Falta", texto)
        self.assertEqual(self.amb.estado()[0]["modo"], "observar")

    def test_parar_de_verdade(self):
        codigo, texto = self.rodar("parar")
        self.assertEqual(codigo, 0)
        self.assertTrue(self.amb.arquivo_parar.exists())
        self.assertEqual(principal.modo_efetivo(self.amb), "parado")
        self.assertEqual(self.diario()[-1]["registro"], "modo")
        self.assertIn("parado", texto)

    def test_parar_com_laco_vivo(self):
        self.laco_vivo()
        codigo, texto = self.rodar("parar")
        self.assertEqual(codigo, 0)
        self.assertTrue(self.amb.arquivo_parar.exists())
        self.assertEqual([p["comando"] for p in self.amb.pedidos.consumir()], ["parar"])

    def test_parar_cria_arquivo_mesmo_com_erro(self):
        with mock.patch.object(comandos, "atender", side_effect=RuntimeError("x")):
            codigo, texto = self.rodar("parar")
        self.assertEqual(codigo, 1)
        self.assertTrue(self.amb.arquivo_parar.exists())

    def test_soltar_tudo_direto_com_laco_vivo(self):
        self.laco_vivo()
        codigo, texto = self.rodar("soltar-tudo")
        self.assertEqual(codigo, 0)
        self.assertIn("soltar tudo", texto)
        self.assertEqual(self.amb.pedidos.consumir(), [])
        self.assertTrue(any((r.get("acao") or {}).get("tipo") == "soltar_tudo" for r in self.diario()))

    def test_soltar_tudo_sem_laco(self):
        codigo, texto = self.rodar("soltar-tudo")
        self.assertEqual(codigo, 0)
        self.assertIn("soltar tudo", texto)

    def test_ensaio_sem_confirmar(self):
        codigo, texto = self.rodar("ensaio")
        self.assertEqual(codigo, 2)
        self.assertIn("--confirmar", texto)
        self.assertEqual(self.diario(), [])
        self.afirmar_zero_efeitos()


class TestChecklist(BaseCli):
    def sem_grave(self):
        return mock.patch.object(cli, "verificar_checklist", return_value=[
            modelos.Resultado("SSH-01", "passou", "critica", "a", "b"),
            modelos.Resultado("ARQ-01", "falhou", "baixa", "a", "b"),
            modelos.Resultado("SSH-02", "erro", "alta", "", "", "sem dado")])

    def test_sem_falha_grave(self):
        self.coleta()
        with self.sem_grave():
            codigo, texto = self.rodar("checklist")
        self.assertEqual(codigo, 0)
        self.assertIn("Checklist: 3 itens. 1 passaram, 1 falharam", texto)
        self.assertIn("Não consegui verificar", texto)
        self.assertIn("(sem dado)", texto)

    def test_falha_grave_texto_e_json(self):
        self.coleta(self.fato("sshd_opcao", chave_="permitrootlogin", nome="permitrootlogin", valor="yes",
                              valores=["yes"]))
        codigo, texto = self.rodar("checklist")
        self.assertEqual(codigo, 1)
        self.assertIn("== SSH ==", texto)
        self.assertIn("[SSH-01]", texto)
        self.assertIn("como corrigir:", texto)
        self.assertIn("    1. ", texto)
        codigo, texto = self.rodar("checklist", "--json")
        self.assertEqual(codigo, 1)
        lista = json.loads(texto)
        resultados = [modelos.Resultado.de_dict(d) for d in lista]
        self.assertEqual(len(resultados), 100)
        ssh = next(r for r in resultados if r.id == "SSH-01")
        self.assertEqual(ssh.veredito, "falhou")

    def test_aviso_de_trancamento(self):
        self.coleta()
        falhou = modelos.Resultado("ARQ-01", "falhou", "critica", "x", "y")
        with mock.patch.object(cli, "verificar_checklist", return_value=[falhou]):
            codigo, texto = self.rodar("checklist")
        self.assertEqual(codigo, 1)
        self.assertIn("ATENÇÃO:", texto)
        self.assertIn("por que importa:", texto)

    def test_json_sem_grave(self):
        self.coleta()
        with self.sem_grave():
            codigo, texto = self.rodar("checklist", "--json")
        self.assertEqual(codigo, 0)
        self.assertIsInstance(json.loads(texto), list)

    def test_coleta_real_no_simulador(self):
        codigo, texto = self.rodar("checklist", "--json")
        self.assertIn(codigo, (0, 1))
        self.assertEqual(len(json.loads(texto)), 100)


class TestLinhaDeBase(BaseCli):
    def test_criar_mostrar_aprovar_diferencas(self):
        self.coleta(self.fato("usuario", chave_="ana", nome="ana"),
                    self.fato("escuta", chave_="tcp/0.0.0.0/22", porta=22))
        self.assertEqual(self.rodar("linha-de-base", "mostrar")[0], 1)
        self.assertEqual(self.rodar("linha-de-base", "diferencas")[0], 1)
        codigo, texto = self.rodar("linha-de-base", "criar")
        self.assertEqual(codigo, 0)
        self.assertIn("usuario: 1", texto)
        self.assertIn("aprovar", texto)
        codigo, texto = self.rodar("linha-de-base", "mostrar")
        self.assertEqual(codigo, 0)
        self.assertIn("proposta", texto)
        self.assertIn("ana", texto)
        self.assertIn("portas abertas (1)", texto)
        codigo, texto = self.rodar("linha-de-base", "aprovar")
        self.assertEqual(codigo, 0)
        self.assertIsNotNone(self.amb.estado()[0]["linha_de_base"]["aprovada_em"])
        codigo, texto = self.rodar("linha-de-base", "mostrar")
        self.assertIn("aprovada", texto)
        codigo, texto = self.rodar("linha-de-base", "diferencas")
        self.assertEqual((codigo, texto.strip()), (0, "Nada mudou desde a linha de base aprovada."))
        fotografia.coletar.side_effect = lambda amb, tipos, mem, agora: (
            {"usuario": [self.fato("usuario", chave_="bob", nome="bob")],
             "escuta": [self.fato("escuta", chave_="tcp/0.0.0.0/22", porta=2222)]}, {})
        codigo, texto = self.rodar("linha-de-base", "diferencas")
        self.assertIn("novo: usuario bob", texto)
        self.assertIn("sumiu: usuario ana", texto)
        self.assertIn("mudou: escuta tcp/0.0.0.0/22 (porta)", texto)

    def test_mostrar_lista_longa(self):
        self.coleta(*[self.fato("usuario", chave_=f"u{i:02d}", nome=f"u{i:02d}") for i in range(35)])
        self.rodar("linha-de-base", "criar")
        self.assertIn("e mais 5", self.rodar("linha-de-base", "mostrar")[1])


class TestLeitura(BaseCli):
    def evento(self):
        ev = modelos.novo_evento("DAC-01", tempo.iso(self.agora), "alta", {"tipo": "ip", "ip": "203.0.113.9"},
                                 hostil={"nome": CANARIO})
        Diario(self.amb.pasta_dados, ("evento", "decisao"), self.amb.relogio, nome="eventos").registrar(
            "evento", depois=modelos.para_diario(ev))

    def test_vazio(self):
        codigo, texto = self.rodar("status")
        self.assertEqual(codigo, 0)
        self.assertIn("Modo: observar", texto)
        self.assertIn("Laço do vigia: parado", texto)
        self.assertIn("Último checklist: nenhum", texto)
        self.assertIn("modelo não avaliado", texto)
        self.assertIn("Nenhum evento", self.rodar("eventos")[1])
        self.assertIn("vazio", self.rodar("acoes")[1])
        codigo, texto = self.rodar("relatorio")
        self.assertEqual(codigo, 0)
        self.assertIn("Resumo diário", texto)

    def test_com_registros(self):
        self.evento()
        principal.mudar_modo(self.amb, "observar")
        principal.acionar_disjuntor(self.amb, "teste")
        self.rodar("desbloquear", "203.0.113.9")
        est, _ = self.amb.estado()
        est["cerebro"] = {"modelo": "m", "avaliado_em": tempo.iso(self.agora), "liberadas": ["P-00"]}
        self.amb.armazem.salvar(est)
        Armazem(self.dados, lambda: {"versao": 1}, nome="checklist.json").salvar(
            {"versao": 1, "quando": tempo.iso(self.agora),
             "resultados": [modelos.Resultado("SSH-01", "falhou", "critica", "a", "b").para_dict(), {"x": 1}]})
        self.laco_vivo()
        codigo, texto = self.rodar("status")
        self.assertIn("Disjuntor: aberto", texto)
        self.assertIn("Laço do vigia: rodando", texto)
        self.assertIn("1 falharam de 1", texto)
        self.assertIn("perguntas liberadas: P-00", texto)
        codigo, texto = self.rodar("eventos", "-n", "5")
        self.assertIn("DAC-01", texto)
        self.assertIn("203.0.113.9", texto)
        self.assertNotIn(CANARIO, texto)
        self.assertIn("Nenhum", self.rodar("eventos", "-n", "0")[1])
        codigo, texto = self.rodar("acoes", "-n", "50")
        self.assertIn("desbloquear_ip", texto)
        self.assertIn("id=ac-", texto)
        self.assertIn("disjuntor", texto)
        self.assertIn("vazio", self.rodar("acoes", "-n", "0")[1])
        codigo, texto = self.rodar("relatorio")
        self.assertEqual(codigo, 0)

    def test_status_acoes_valendo_e_recuperado(self):
        acao = modelos.nova_acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"}, "", "dono",
                                 tempo.iso(self.agora))
        self.amb.diario.registrar("feito", acao=acao.para_dict(), motivo="teste")
        Path(self.dados, "estado.json").write_text("{estragado")
        Path(self.dados, "estado.json.bak").write_text("{estragado")
        codigo, texto = self.rodar("status")
        self.assertIn("Ações valendo: 1", texto)
        self.assertIn("bloquear_ip", texto)
        self.assertIn("Estado recuperado", texto)

    def test_evento_de_detector_desconhecido(self):
        Diario(self.amb.pasta_dados, ("evento", "decisao"), self.amb.relogio, nome="eventos").registrar(
            "evento", depois={"detector": "XXX-99", "quando": tempo.iso(self.agora), "gravidade": "baixa"})
        self.assertIn("detector desconhecido", self.rodar("eventos")[1])


class TestNoturno(BaseCli):
    def test_grava_e_laco_junta(self):
        wp = self.fato("wp_arquivo", amostra="<?php eval($_POST[x]); " + CANARIO)
        self.assertIn("amostra", wp.hostil)
        pacote = self.fato("pacote", chave_="openssl")
        coleta = self.coleta(wp, pacote, erros={"lynis": "ferramenta ausente"})
        codigo, texto = self.rodar("noturno")
        self.assertEqual(codigo, 0)
        tipos = coleta.call_args.args[1]
        self.assertEqual(set(tipos), set(fotografia.tipos_de(("diaria", "noturna"))))
        caminho = Path(self.dados, "noturna.json")
        self.assertEqual(stat.S_IMODE(caminho.stat().st_mode), 0o600)
        dados = json.loads(caminho.read_text())
        self.assertEqual(dados["versao"], 1)
        if "lynis" in tipos:
            self.assertEqual(dados["erros"]["lynis"], "ferramenta ausente")
        gravado = dados["fatos"]["wp_arquivo"][0]
        self.assertEqual(gravado["hostil"], ["amostra"])
        self.assertIn(CANARIO, gravado["dados"]["amostra"])
        self.assertFalse(Path(self.dados, "memoria.json").exists())
        coleta.side_effect = lambda amb, tipos, mem, agora: ({}, {})
        g = laco.Guardiao(self.amb, cerebro=CerebroFalso())
        g.ciclo()
        self.assertTrue(g.retrato.coletado("pacote"))
        self.assertTrue(g.retrato.coletado("wp_arquivo"))
        self.assertEqual(g.memoria["laco"]["noturna_em"], dados["quando"])

    def test_outros_hostis_saem(self):
        fato = self.fato("processo")
        self.assertTrue(fato.hostil)
        self.assertEqual(cli._para_noturna(fato)["hostil"], [])


class TestChecklistComNoturna(BaseCli):
    def test_junta_noturna(self):
        bom = self.fato("pacote", chave_="openssl")
        Armazem(self.dados, lambda: {"versao": 1}, nome="noturna.json").salvar(
            {"versao": 1, "quando": tempo.iso(self.agora),
             "fatos": {"pacote": [bom.para_dict(), {"tipo": "ruim"}], "guardiao": [], "x": "y"},
             "erros": {"lynis": "sem lynis", "nao_existe": "m", "pacote": "z"}})
        self.coleta()
        foto, erros = cli._coletar(self.amb, cli.CADENCIAS_CHECKLIST)
        self.assertTrue(foto.coletado("pacote"))
        self.assertEqual(foto.erros.get("lynis"), "sem lynis")
        self.assertNotIn("nao_existe", foto.erros)
        self.assertTrue(foto.coletado("guardiao"))

    def test_noturna_estragada(self):
        Path(self.dados, "noturna.json").write_text("nada")
        self.assertEqual(cli._noturna(self.amb), ({}, {}))
        Armazem(self.dados, lambda: {"versao": 1}, nome="noturna.json").salvar({"versao": 1, "fatos": []})
        self.assertEqual(cli._noturna(self.amb), ({}, {}))


class TestAvaliar(BaseCli):
    def test_ollama_fora_do_ar(self):
        codigo, texto = self.rodar("avaliar-modelo")
        self.assertEqual(codigo, 1)
        self.assertIn("não está disponível", texto)
        self.assertFalse(Path(self.dados, "avaliacao.json").exists())

    def test_cerebro_falso(self):
        with mock.patch.object(cli, "Cerebro", CerebroFalso):
            codigo, texto = self.rodar("avaliar-modelo")
        self.assertEqual(codigo, 0)
        self.assertIn("aprovada", texto)
        self.assertIn("avaliação registrada", texto)
        self.assertEqual(self.amb.estado()[0]["cerebro"]["liberadas"], ["P-00"])

    def test_cerebro_falso_laco_vivo(self):
        self.laco_vivo()
        with mock.patch.object(cli, "Cerebro", CerebroFalso):
            codigo, texto = self.rodar("avaliar-modelo")
        self.assertIn(cli.PEDIDO_REGISTRADO, texto)
        dados = json.loads(Path(self.dados, "avaliacao.json").read_text())
        self.assertTrue(all(isinstance(m["aprovada"], bool) for m in dados["resultado"].values()))
        self.assertEqual([p["comando"] for p in self.amb.pedidos.consumir()], ["registrar_avaliacao"])


class TestDiagnostico(BaseCli):
    def test_diagnostico(self):
        self.coleta(erros={"lynis": "ferramenta ausente", "processo": "falha interna (ValueError)"})
        codigo, texto = self.rodar("diagnostico")
        self.assertEqual(codigo, 0)
        self.assertIn("Python", texto)
        self.assertIn("Pasta de dados: gravável", texto)
        self.assertIn("processo: falha interna", texto)
        self.assertIn("não estão instaladas (não é defeito): lynis", texto)
        self.assertIn("Ollama: indisponível", texto)
        self.assertIn("Telegram: não configurado", texto)

    def test_sem_erro_e_nao_gravavel(self):
        self.coleta()
        with mock.patch.object(cli, "_pasta_gravavel", return_value=False):
            codigo, texto = self.rodar("diagnostico")
        self.assertEqual(codigo, 1)
        self.assertIn("nenhuma com erro", texto)

    def test_pasta_gravavel(self):
        self.assertTrue(cli._pasta_gravavel(self.amb.pasta_dados))
        self.assertFalse(cli._pasta_gravavel(Path(self.dados, "nao", "existe")))

    def test_amostras(self):
        self.coleta()
        self.sim.programar("who", "root pts/0 password=segredo123\n")
        pasta = Path(self.dados, "amostras-diag")
        codigo, texto = self.rodar("diagnostico", "--amostras", str(pasta))
        self.assertEqual(codigo, 0)
        self.assertEqual(stat.S_IMODE(pasta.stat().st_mode), 0o700)
        conteudo = (pasta / "who.txt").read_text()
        self.assertNotIn("segredo123", conteudo)
        self.assertIn("Amostras: 1 leituras", texto)

    def test_amostras_leitura_recusada(self):
        self.coleta()
        with mock.patch.object(type(self.amb.leitor), "rodar", side_effect=ValueError("x")):
            codigo, texto = self.rodar("diagnostico", "--amostras", str(Path(self.dados, "a")))
        self.assertIn("Amostras: 0 leituras", texto)


class TestDiagnosticoTelegram(BaseCli):
    CONFIG = {"telegram": {"id_dono": 5}}

    def test_telegram_configurado(self):
        self.coleta()
        self.assertIn("Telegram: configurado; não testado", self.rodar("diagnostico")[1])


class TestConfigurarTelegram(BaseCli):
    def setUp(self):
        super().setUp()
        self.arquivo = os.path.join(self.dados, "segredos", "telegram")
        self.cfg = self.montar_config({"telegram": {"arquivo_token": self.arquivo}})
        self.amb = principal.ambiente_de_teste(self.cfg, self.sim, self.transporte, self.relogio, self.dados,
                                               dormir=self.dormidas.append, aleatorio=self.aleatorio)

    def test_grava_e_descobre_o_dono(self):
        self.transporte.responder("telegram_eu", {"ok": True, "result": {"is_bot": True}})
        self.transporte.responder("telegram_atualizacoes", {"ok": True, "result": []}, vezes=1)
        self.transporte.responder("telegram_atualizacoes", {"ok": True, "result": [
            {"update_id": 1, "message": {"chat": {"type": "group", "id": 9}, "from": {"id": 9}}},
            {"update_id": 2, "message": {"chat": {"type": "private", "id": 4242}, "from": {"id": 4242}}},
            "lixo"]})
        codigo, texto = self.rodar("configurar-telegram", entrada=lambda _p: TOKEN)
        self.assertEqual(codigo, 0)
        self.assertNotIn(TOKEN, texto)
        self.assertIn('"id_dono": 4242', texto)
        self.assertEqual(stat.S_IMODE(os.stat(self.arquivo).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(self.arquivo)).st_mode), 0o700)
        self.assertEqual(telegram.token(self.cfg).revelar(), TOKEN)
        self.assertEqual(self.dormidas, [cli.ESPERA_TELEGRAM_S])

    def test_ninguem_manda(self):
        self.transporte.responder("telegram_eu", {"ok": True})
        self.transporte.falhar("telegram_atualizacoes", "tempo")
        codigo, texto = self.rodar("configurar-telegram", entrada=lambda _p: TOKEN)
        self.assertEqual(codigo, 1)
        self.assertIn("nenhuma mensagem", texto)
        self.assertEqual(len(self.dormidas), cli.TENTATIVAS_TELEGRAM - 1)
        self.assertNotIn(TOKEN, texto)

    def test_token_recusado_ou_rede(self):
        self.transporte.responder("telegram_eu", {"ok": False}, status=200)
        codigo, texto = self.rodar("configurar-telegram", entrada=lambda _p: TOKEN)
        self.assertEqual(codigo, 1)
        self.assertIn("recusou", texto)
        self.transporte.falhar("telegram_eu", "conexao")
        codigo, texto = self.rodar("configurar-telegram", entrada=lambda _p: TOKEN)
        self.assertIn("não respondeu", texto)
        self.assertNotIn(TOKEN, texto)

    def test_token_invalido(self):
        codigo, texto = self.rodar("configurar-telegram", entrada=lambda _p: "com espaco")
        self.assertEqual(codigo, 1)
        self.assertFalse(os.path.exists(self.arquivo))
        self.assertEqual(self.rodar("configurar-telegram", entrada=lambda _p: "")[0], 1)


class TestVigiar(BaseCli):
    def test_vigiar(self):
        with mock.patch.object(laco.Guardiao, "rodar", return_value=0) as rodar, \
                mock.patch("guardiao.cerebro.ollama.Cerebro", CerebroFalso):
            self.assertEqual(self.rodar("vigiar")[0], 0)
        self.assertFalse(rodar.call_args.args[0].is_set())

    def test_vigiar_liga_sinais(self):
        with mock.patch.object(laco.Guardiao, "rodar", return_value=3) as rodar, \
                mock.patch("signal.signal") as sinal, mock.patch("guardiao.cerebro.ollama.Cerebro", CerebroFalso):
            self.assertEqual(cli._cmd_vigiar(self.amb, None, io.StringIO(), None, injetado=False), 3)
        self.assertEqual(sinal.call_count, 2)
        sinal.call_args.args[1](15, None)
        self.assertTrue(rodar.call_args.args[0].is_set())


class TestFalhaExplicada(BaseCli):
    def test_base_estragada_no_disco(self):
        Path(self.dados, comandos.ARQUIVO_BASE).write_text("{}")
        self.assertIsNone(cli._base_aprovada(self.amb))
        self.assertIsNone(cli._carregar(self.amb, "nao-tem.json"))
        self.assertEqual(linha_de_base.VERSAO, 1)
