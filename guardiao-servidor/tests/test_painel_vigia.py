"""Testes da ligação do painel com o laço do vigia: pedidos, pendências, confirmação e instantâneo."""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from guardiao import comandos, config, laco, modelos, tempo
from guardiao.estado import Armazem
from guardiao.painel import contrato
from guardiao.vigia import linha_de_base
from tests.test_laco import DONO, TOKEN, BaseLaco, PararFalso

_CODIGO = re.compile(r"/confirmar ([0-9]{6})")
PASTA = tempfile.mkdtemp(prefix="guardiao-token-painel-")
ARQUIVO = os.path.join(PASTA, "telegram")
TELEGRAM = {"id_dono": DONO, "arquivo_token": ARQUIVO}


def setUpModule():
    fd = os.open(ARQUIVO, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, (TOKEN + "\n").encode())
    os.close(fd)


def tearDownModule():
    shutil.rmtree(PASTA, True)


class TrocaFalsa:
    """A pasta de troca em memória, com a mesma interface de `troca.Troca` do lado do vigia."""

    def __init__(self):
        self.motivo = None
        self.excedeu = False
        self.fila: list = []
        self.publicados: list = []
        self.respostas: dict = {}
        self.historico: list = []
        self.esvaziadas = 0
        self.consumos = 0
        self.limpezas = 0
        self.falhar_publicar = False

    def conferir(self):
        return self.motivo

    def publicar(self, nome, dados):
        if self.falhar_publicar:
            raise OSError("disco")
        self.publicados.append((nome, json.loads(json.dumps(dados, ensure_ascii=False))))

    def responder(self, resposta):
        if not contrato.resposta_valida(resposta):
            raise ValueError("resposta fora do contrato")
        self.respostas[resposta["id"]] = dict(resposta)
        self.historico.append(dict(resposta))

    def consumir(self):
        self.consumos += 1
        pedidos, self.fila = self.fila, []
        return pedidos, 0

    def esvaziar_fila(self):
        self.esvaziadas += 1
        n, self.fila = len(self.fila), []
        return n

    def limpar_respostas(self):
        self.limpezas += 1
        return 0

    def instantaneos(self):
        return [d for nome, d in self.publicados if nome == contrato.ARQUIVO_INSTANTANEO]


class BasePainel(BaseLaco):
    CONFIG = {**BaseLaco.CONFIG, "telegram": TELEGRAM, "painel": {"ligado": True}, "isolamento": {"max_min": 30}}

    def setUp(self):
        super().setUp()
        pasta = tempfile.mkdtemp(prefix="guardiao-config-")
        self.addCleanup(shutil.rmtree, pasta, True)
        self.arquivo_config = Path(pasta) / "config.json"
        self.arquivo_config.write_text(json.dumps(modelos.descongelar(self.cfg), ensure_ascii=False, indent=2),
                                       encoding="utf-8")
        os.chmod(self.arquivo_config, 0o600)
        self.amb.arquivo_config = self.arquivo_config
        self.troca = TrocaFalsa()
        self.g = laco.Guardiao(self.amb, cerebro=self.cerebro, troca=self.troca)
        self.telegram_ok()
        self.n_pedido = 0
        self.uid = 100

    # -- ajudantes -------------------------------------------------------------------
    def pedido(self, comando, argumentos=None):
        self.n_pedido += 1
        p = {"id": f"{self.n_pedido:032x}", "comando": comando, "argumentos": dict(argumentos or {}),
             "quando": tempo.iso(self.agora)}
        self.troca.fila.append(p)
        return p

    def resposta(self, p):
        return self.troca.respostas.get(p["id"])

    def update(self, texto):
        self.uid += 1
        return {"update_id": self.uid, "message": {"message_id": self.uid, "from": {"id": DONO},
                                                   "chat": {"id": DONO, "type": "private"},
                                                   "date": tempo.epoch(self.agora), "text": texto}}

    def telegram(self, *textos):
        self.transporte.responder("telegram_atualizacoes",
                                  {"ok": True, "result": [self.update(t) for t in textos]}, vezes=1)

    def codigo(self):
        codigos = [c for t in self.enviadas() for c in _CODIGO.findall(t)]
        self.assertTrue(codigos, "o código não foi mandado pelo Telegram")
        return codigos[-1]

    def config_mudado(self, **mudancas):
        novo = copy.deepcopy(modelos.descongelar(self.cfg))
        for caminho, valor in mudancas.items():
            secao, chave = caminho.split("__")
            novo[secao][chave] = valor
        return novo

    def pedir_config(self, base_sha=None, **mudancas):
        return self.pedido("config_aplicar", {"config": self.config_mudado(**mudancas),
                                              "base_sha": base_sha or comandos.sha_do_config(self.cfg)})

    def gravar_proposta(self):
        foto = self.fotografia(self.fato("escuta"), vazios=("usuario",))
        proposta = linha_de_base.criar(foto, self.agora)
        Armazem(self.amb.pasta_dados, lambda: {"versao": linha_de_base.VERSAO},
                nome=comandos.ARQUIVO_PROPOSTA).salvar(proposta)

    def registros_painel(self):
        return [r["motivo"] for r in self.diario() if r["registro"] == "painel"]


class TestDesligado(BaseLaco):
    CONFIG = {**BaseLaco.CONFIG, "telegram": TELEGRAM}

    def test_nada_publicado_nem_consumido(self):
        troca = TrocaFalsa()
        troca.fila.append({"id": "a" * 32, "comando": "parar", "argumentos": {}, "quando": tempo.iso(self.agora)})
        g = laco.Guardiao(self.amb, cerebro=self.cerebro, atender=self.atender, troca=troca)
        self.telegram_ok()
        g.partida()
        r = g.ciclo()
        self.assertEqual(set(r), {"ciclo", "modo", "cadencias", "eventos", "acoes", "perguntas", "falhas"})
        self.assertEqual(r["falhas"], {})
        self.assertEqual((troca.publicados, troca.consumos, troca.esvaziadas, troca.respostas), ([], 0, 0, {}))
        self.assertEqual(len(troca.fila), 1)
        self.assertNotIn("painel", self.amb.memoria())
        self.assertIsNone(g._troca)
        # o laço montado sem troca devolve o mesmo resumo
        self.assertEqual(self.g.ciclo(), r)

    def test_confirmar_do_telegram_sem_painel_segue_o_caminho_antigo(self):
        self.telegram_ok()
        self.transporte.responder("telegram_atualizacoes", {"ok": True, "result": [
            {"update_id": 9, "message": {"message_id": 9, "from": {"id": DONO}, "chat": {"id": DONO, "type": "private"},
                                         "date": tempo.epoch(self.agora), "text": "/confirmar 123456"}}]}, vezes=1)
        self.g.ciclo()
        self.assertEqual([c[2] for c in self.atender.chamadas], ["confirmar"])


class TestPublicar(BasePainel):
    def test_cada_ciclo_publica_instantaneo_que_confere(self):
        self.g.partida()
        self.assertEqual(self.troca.esvaziadas, 1)
        config_pub = [d for n, d in self.troca.publicados if n == contrato.ARQUIVO_CONFIG]
        self.assertEqual(config_pub[0]["config_sha"], comandos.sha_do_config(self.cfg))
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh(n=2)}
        for _ in range(3):
            r = self.g.ciclo()
            self.assertNotIn("painel", r["falhas"])
            self.coleta.fatos = {}
            self.avancar(10)
        insts = self.troca.instantaneos()
        self.assertEqual([i["sequencia"] for i in insts], [1, 2, 3])
        for inst in insts:
            self.assertEqual(contrato.conferir_instantaneo(inst), [])
        self.assertEqual(insts[0]["guardiao"]["ciclo"]["numero"], 1)
        self.assertEqual(insts[0]["guardiao"]["proprio"]["pid"], os.getpid())
        self.assertEqual(sum(insts[-1]["series"]["dados"]["ssh_falhas"]), 2)

    def test_falha_no_publicar_nao_derruba(self):
        self.troca.falhar_publicar = True
        r = self.g.ciclo()
        self.assertEqual(r["falhas"].get("painel"), "OSError")
        self.assertNotIn("coleta", r["falhas"])
        self.assertEqual(r["ciclo"], 1)

    def test_pasta_que_nao_confere(self):
        self.troca.motivo = "saida/ tem dono errado"
        self.pedido("parar")
        self.g.partida()
        self.g.ciclo()
        self.assertEqual((self.troca.publicados, self.troca.consumos, self.troca.esvaziadas), ([], 0, 0))
        self.assertEqual(self.g._painel_motivo, "saida/ tem dono errado")

    def test_conta_que_nao_existe(self):
        with mock.patch.object(laco.troca_mod, "uid_da_conta", return_value=None):
            g = laco.Guardiao(self.amb, cerebro=self.cerebro)
        self.assertIsNone(g._troca)
        g.partida()
        g.ciclo()
        self.assertEqual(g._painel_motivo, "a conta não existe")

    def test_limpa_respostas_a_cada_30(self):
        for _ in range(30):
            self.g.ciclo()
        self.assertEqual(self.troca.limpezas, 1)

    def test_excesso_registrado_uma_vez_por_hora(self):
        self.troca.excedeu = True
        self.g.ciclo()
        self.g.ciclo()
        self.assertEqual(self.registros_painel(), ["pedidos descartados por excesso"])
        self.avancar(3600)
        self.g.ciclo()
        self.assertEqual(len(self.registros_painel()), 2)

    def test_consumir_que_levanta(self):
        self.troca.consumir = mock.Mock(side_effect=RuntimeError("x"))
        r = self.g.ciclo()
        self.assertEqual(r["falhas"].get("painel"), "RuntimeError")


class TestConfirmacao(BasePainel):
    ARGUMENTOS = {"parar": {}, "modo": {"modo": "observar"}, "soltar_tudo": {}, "isolar": {"minutos": 5},
                  "desbloquear": {"ip": "203.0.113.9"}, "desfazer": {"id": "ac-0123456789ab"}, "aprovar_base": {}}

    def test_cada_comando_com_confirmacao_espera_e_nada_muda(self):
        self.gravar_proposta()
        config_antes = self.arquivo_config.read_bytes()
        diario_antes = len(self.diario())
        for comando in contrato.COMANDOS_COM_CONFIRMACAO:
            with self.subTest(comando):
                if comando == "config_aplicar":
                    p = self.pedir_config(ssh__limiar_falhas=10)
                else:
                    p = self.pedido(comando, self.ARGUMENTOS[comando])
                self.g.ciclo()
                self.assertEqual(self.resposta(p)["estado"], "aguardando_confirmacao", self.resposta(p))
                self.assertIn("painel-confirmar", self.resposta(p)["texto"])
                self.assertEqual(self.g._pendencias.para_instantaneo(self.agora)[0]["tipo"], comando)
                self.assertEqual(self.troca.instantaneos()[-1]["pendencias"][0]["id_pedido"], p["id"])
                self.assertIn(f"pendência criada: {comando}", self.registros_painel())
                self.assertTrue(_CODIGO.search(self.enviadas()[-1]))
                self.g._pendencias.cancelar(self.agora)
                self.g._criadas_em.clear()  # o teto de pendências por hora tem teste próprio
        self.assertFalse(self.amb.arquivo_parar.exists())
        self.afirmar_zero_efeitos()
        self.assertFalse((Path(self.dados) / comandos.ARQUIVO_BASE).exists())
        self.assertEqual(self.arquivo_config.read_bytes(), config_antes)
        novos = [r["registro"] for r in self.diario()[diario_antes:]]
        self.assertEqual(set(novos), {"painel"})

    def test_argumentos_invalidos_recusados(self):
        casos = {"modo": {"modo": "desligar"}, "desbloquear": {"ip": "999.1.1.1"}, "isolar": {"minutos": 0},
                 "desfazer": {"id": "../x"}, "aprovar_base": {}}
        self.g = laco.Guardiao(self.amb, cerebro=self.cerebro, troca=self.troca)
        for comando, argumentos in casos.items():
            p = self.pedido(comando, argumentos)
            self.g.ciclo()
            self.assertEqual(self.resposta(p)["estado"], "recusado", comando)
        self.assertEqual(self.g._pendencias.para_instantaneo(self.agora), [])

    def test_isolar_acima_do_maximo_do_config(self):
        maximo = self.cfg["isolamento"]["max_min"]
        if maximo >= comandos.MAX_MINUTOS:
            self.skipTest("o máximo do config já é o teto")
        p = self.pedido("isolar", {"minutos": maximo + 1})
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "recusado")

    def test_proposta_adulterada_recusada(self):
        self.gravar_proposta()
        arquivo = Path(self.dados) / comandos.ARQUIVO_PROPOSTA
        dados = json.loads(arquivo.read_text())
        dados["fatos"]["escuta"] = {}
        arquivo.write_text(json.dumps(dados))
        p = self.pedido("aprovar_base")
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "recusado")

    def test_aprovar_base_mostra_diferencas(self):
        self.gravar_proposta()
        p = self.pedido("aprovar_base")
        self.g.ciclo()
        self.telegram(f"/confirmar {self.codigo()}")
        self.avancar(10)
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "atendido", self.resposta(p))
        self.assertTrue((Path(self.dados) / comandos.ARQUIVO_BASE).exists())
        self.gravar_proposta()
        self.pedido("aprovar_base")
        self.avancar(10)
        self.g.ciclo()
        linhas = self.troca.instantaneos()[-1]["pendencias"][0]["mudancas"]
        self.assertTrue(any("em relação à base aprovada" in linha for linha in linhas), linhas)

    def test_proposta_trocada_depois_do_pedido_nao_e_aprovada(self):
        # Um painel invadido pede a aprovação e, antes de o dono confirmar, troca a proposta por outra.
        self.gravar_proposta()
        p = self.pedido("aprovar_base")
        self.g.ciclo()
        codigo = self.codigo()
        foto = self.fotografia(self.fato("escuta"), self.fato("escuta", chave_="tcp/0.0.0.0/4444", porta=4444),
                               vazios=("usuario",))
        Armazem(self.amb.pasta_dados, lambda: {"versao": linha_de_base.VERSAO},
                nome=comandos.ARQUIVO_PROPOSTA).salvar(linha_de_base.criar(foto, self.agora))
        self.telegram(f"/confirmar {codigo}")
        self.avancar(10)
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "recusado", self.resposta(p))
        self.assertIn("mudou depois do pedido", self.resposta(p)["texto"])
        self.assertFalse((Path(self.dados) / comandos.ARQUIVO_BASE).exists())

    def test_propor_base_recusado_com_aprovacao_pendente(self):
        self.gravar_proposta()
        self.pedido("aprovar_base")
        self.g.ciclo()
        antes = (Path(self.dados) / comandos.ARQUIVO_PROPOSTA).read_bytes()
        p = self.pedido("propor_base")
        self.avancar(10)
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "recusado")
        self.assertEqual((Path(self.dados) / comandos.ARQUIVO_PROPOSTA).read_bytes(), antes)

    def test_codigo_sai_do_sorteio_seguro(self):
        class Sorteio:
            def randrange(self, *_a):
                return 424242
        self.amb.sorteio = Sorteio()
        self.pedido("parar")
        self.g.ciclo()
        self.assertEqual(self.codigo(), "424242")

    def test_recado_de_partida_vai_ao_dono_uma_vez(self):
        self.amb.aviso_de_partida = "O config novo não carregou."
        self.g.partida()
        self.assertTrue(any("O config novo não carregou." in t for t in self.enviadas()))
        self.assertIsNone(self.amb.aviso_de_partida)

    def test_thread_do_cerebro_para_quando_o_laco_termina(self):
        import threading
        parar, fim = threading.Event(), threading.Event()
        fim.set()
        self.g._laco_cerebro(parar, fim)  # volta na hora: este laço terminou, mesmo sem `parar`
        self.assertFalse(parar.is_set())

    def test_confirmar_parar_pelo_telegram(self):
        p = self.pedido("parar")
        self.g.ciclo()
        self.assertFalse(self.amb.arquivo_parar.exists())
        self.telegram(f"/confirmar {self.codigo()}")
        self.avancar(10)
        self.g.ciclo()
        self.assertTrue(self.amb.arquivo_parar.exists())
        self.assertEqual(self.resposta(p)["estado"], "atendido")
        self.assertIn("pendência confirmada: parar", self.registros_painel())
        self.assertTrue(any(t.startswith("Pedido do painel aplicado") for t in self.enviadas()))

    def test_confirmar_pela_linha_de_comando(self):
        p = self.pedido("desbloquear", {"ip": "203.0.113.9"})
        self.g.ciclo()
        self.amb.pedidos.deixar("confirmar", {}, origem="cli")
        self.g.ciclo()
        self.assertIn(self.resposta(p)["estado"], ("atendido", "recusado"))
        self.assertIn("pendência confirmada: desbloquear", self.registros_painel())
        self.assertEqual(self.g._pendencias.para_instantaneo(self.agora), [])

    def test_cancelar_pelo_telegram_e_pela_linha_de_comando(self):
        p = self.pedido("parar")
        self.g.ciclo()
        self.telegram("/cancelar")
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "recusado")
        self.assertEqual(self.resposta(p)["texto"], "pedido cancelado")
        self.amb.pedidos.deixar("cancelar", {}, origem="cli")
        self.g.ciclo()
        self.assertIn("Não há pedido do painel esperando confirmação.", self.enviadas())
        self.assertFalse(self.amb.arquivo_parar.exists())

    def test_cancelar_pendencia_pelo_painel(self):
        p = self.pedido("parar")
        self.g.ciclo()
        c = self.pedido("cancelar_pendencia")
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "recusado")
        self.assertEqual(self.resposta(c)["estado"], "atendido")
        c2 = self.pedido("cancelar_pendencia")
        self.g.ciclo()
        self.assertEqual(self.resposta(c2)["estado"], "atendido")
        self.assertIn("não havia", self.resposta(c2)["texto"])

    def test_tres_codigos_errados_cancelam(self):
        p = self.pedido("parar")
        self.g.ciclo()
        certo = self.codigo()
        errado = f"{(int(certo) + 1) % 10 ** 6:06d}"
        for _ in range(3):
            self.telegram(f"/confirmar {errado}")
            self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "recusado")
        self.assertIn("três códigos errados", self.resposta(p)["texto"])
        self.assertTrue(any("Código errado" in t for t in self.enviadas()))
        self.telegram(f"/confirmar {certo}")
        self.g.ciclo()
        self.assertFalse(self.amb.arquivo_parar.exists())

    def test_segunda_pendencia_recusada(self):
        self.pedido("parar")
        self.g.ciclo()
        p2 = self.pedido("soltar_tudo")
        self.g.ciclo()
        self.assertEqual(self.resposta(p2)["estado"], "recusado")
        self.assertEqual(self.resposta(p2)["texto"], laco.TEXTO_JA_HA)

    def test_pendencia_vence(self):
        p = self.pedido("parar")
        self.g.ciclo()
        codigo = self.codigo()
        self.avancar(contrato.VALIDADE_CONFIRMACAO_S + 1)
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "expirado")
        self.assertTrue(any(m.startswith("pendência vencida") for m in self.registros_painel()))
        self.telegram(f"/confirmar {codigo}")
        self.g.ciclo()
        self.assertFalse(self.amb.arquivo_parar.exists())

    def test_confirmar_vindo_do_painel_nao_confirma(self):
        self.assertEqual(comandos.atender(self.amb, self.g.executor, "confirmar", {"codigo": "123456"}, "painel"),
                         comandos.TEXTO_DESCONHECIDO)
        self.assertEqual(comandos.atender(self.amb, self.g.executor, "cancelar", {}, "painel"),
                         comandos.TEXTO_DESCONHECIDO)
        self.pedido("parar")
        self.g.ciclo()
        codigo = self.codigo()
        falso = self.pedido("confirmar", {"codigo": codigo})
        self.pedido("cancelar")
        self.g.ciclo()
        self.assertIsNone(self.resposta(falso))
        self.assertFalse(self.amb.arquivo_parar.exists())
        self.assertEqual(len(self.g._pendencias.para_instantaneo(self.agora)), 1)

    def test_comandos_do_painel_recusados_de_outra_origem(self):
        for origem in ("telegram", "cli"):
            for comando in ("propor_base", "rodar_checklist", "config_aplicar", "cancelar_pendencia"):
                self.assertEqual(comandos.atender(self.amb, self.g.executor, comando, {}, origem),
                                 comandos.TEXTO_DESCONHECIDO)


class TestIncomodoComLimite(BasePainel):
    """P-03: um painel invadido não faz o vigia falar com o dono sem limite."""

    def setUp(self):
        super().setUp()
        self.transporte.responder("telegram_eu", {"ok": True, "result": {"id": 1, "is_bot": True}})

    def test_ataque_de_uma_hora(self):
        from guardiao.alertas import mensagens
        self.g.ciclo()
        antes = len(self.enviadas())
        respostas = []
        for i in range(240):
            if i % 2 == 0:
                respostas.append(self.pedido("testar_alerta"))
            else:
                respostas.append(self.pedido("parar"))
                self.pedido("cancelar_pendencia")
            self.g.ciclo()
            self.avancar(15)
        novas = self.enviadas()[antes:]
        codigos = [t for t in novas if _CODIGO.search(t)]
        testes = [t for t in novas if t == mensagens.teste()]
        excesso = [t for t in novas if t == mensagens.pendencias_demais()]
        self.assertLessEqual(len(codigos), contrato.MAX_PENDENCIAS_HORA)
        self.assertGreaterEqual(len(codigos), 1)
        self.assertLessEqual(len(testes), 3600 // contrato.INTERVALO_TESTE_ALERTA_S)
        self.assertGreaterEqual(len(testes), 1)
        self.assertEqual(len(excesso), 1)
        self.assertLessEqual(len(novas), len(codigos) + len(testes) + len(excesso), novas)
        estados = [(self.resposta(p)["estado"], self.resposta(p)["texto"]) for p in respostas]
        self.assertIn(("recusado", laco.TEXTO_PENDENCIAS_DEMAIS), estados)
        self.assertIn(("recusado", laco.TEXTO_TESTE_RECENTE), estados)
        self.assertEqual(self.registros_painel().count("pendências demais nesta hora"), 1)

    def test_pendencias_voltam_depois_da_hora(self):
        for _ in range(contrato.MAX_PENDENCIAS_HORA):
            self.pedido("parar")
            self.pedido("cancelar_pendencia")
            self.g.ciclo()
            self.avancar(1)
        p = self.pedido("parar")
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "recusado")
        self.avancar(3600)
        p = self.pedido("parar")
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "aguardando_confirmacao")

    def test_testar_alerta_do_painel_espacado(self):
        p1 = self.pedido("testar_alerta")
        self.g.ciclo()
        p2 = self.pedido("testar_alerta")
        self.g.ciclo()
        self.assertEqual(self.resposta(p1)["estado"], "atendido")
        self.assertEqual((self.resposta(p2)["estado"], self.resposta(p2)["texto"]),
                         ("recusado", laco.TEXTO_TESTE_RECENTE))
        # a linha de comando não tem esse limite
        self.assertFalse(comandos.atender(self.amb, self.g.executor, "testar_alerta", {}, "cli").startswith(
            "testar_alerta:"))
        self.avancar(contrato.INTERVALO_TESTE_ALERTA_S)
        p3 = self.pedido("testar_alerta")
        self.g.ciclo()
        self.assertEqual(self.resposta(p3)["estado"], "atendido")


class TestRestosNaFila(BasePainel):
    def test_restos_registrados_uma_vez_por_hora(self):
        self.troca.restos = True
        for _ in range(5):
            self.g.ciclo()
            self.avancar(60)
        self.assertEqual(self.registros_painel().count("restos na fila do painel que não saem"), 1)
        self.avancar(3600)
        self.g.ciclo()
        self.assertEqual(self.registros_painel().count("restos na fila do painel que não saem"), 2)


class TestExplicarNaRecarga(BasePainel):
    def test_pedidos_na_espera_expiram(self):
        """P-07: a recarga do config responde "expirado" às explicações que esperavam."""
        args = {"pergunta": "o que é isso?", "linhas": ["porta 22 aberta"]}
        pedidos = [self.pedido("explicar", args), self.pedido("explicar", args)]
        self.g.ciclo()
        self.assertEqual(len(self.g._explicar), 2)
        self.g._recarregar = True
        parar = PararFalso(lambda: [], None)
        with mock.patch.object(laco.sistema, "notificar_systemd"), \
                mock.patch.object(laco.Guardiao, "_laco_cerebro"), mock.patch.object(laco.Guardiao, "ciclo",
                                                                                     return_value={"falhas": {}}):
            codigo = self.g.rodar(parar)
        parar._evento.set()
        self.assertEqual(codigo, contrato.RECARREGAR)
        for p in pedidos:
            self.assertEqual((self.resposta(p)["estado"], self.resposta(p)["texto"]),
                             ("expirado", laco.TEXTO_RECARREGOU))
        self.assertEqual(len(self.g._explicar), 0)


class TestConfig(BasePainel):
    def test_config_aplicado_e_recarrega(self):
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh(n=2)}
        p = self.pedir_config(ssh__limiar_falhas=10)
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "aguardando_confirmacao")
        self.assertIn("ssh.limiar_falhas: 4 -> 10", self.troca.instantaneos()[-1]["pendencias"][0]["mudancas"])
        self.telegram(f"/confirmar {self.codigo()}")
        self.avancar(10)
        parar = PararFalso(lambda: [], None)
        with mock.patch.object(laco.sistema, "notificar_systemd"):
            codigo = self.g.rodar(parar)
        parar._evento.set()
        self.assertEqual(codigo, contrato.RECARREGAR)
        self.assertEqual(json.loads(self.arquivo_config.read_text())["ssh"]["limiar_falhas"], 10)
        self.assertEqual(os.stat(self.arquivo_config).st_mode & 0o777, 0o600)
        copias = list(self.arquivo_config.parent.glob("config.json.antes-*"))
        self.assertEqual(len(copias), 1)
        self.assertRegex(copias[0].name, r"^config\.json\.antes-[0-9]{8}T[0-9]{6}Z$")
        self.assertEqual(json.loads(copias[0].read_text())["ssh"]["limiar_falhas"], 4)
        registros = [r for r in self.diario() if r["registro"] == "config"]
        self.assertEqual(registros[0]["depois"], {"caminhos": ["ssh.limiar_falhas"]})
        self.assertEqual(registros[0]["motivo"], "painel")
        self.assertEqual(self.resposta(p)["estado"], "atendido")
        # (14) as séries sobrevivem à recarga
        novo = laco.Guardiao(self.amb, cerebro=self.cerebro, troca=TrocaFalsa())
        self.assertEqual(sum(novo._series.exportar(self.agora)["dados"]["ssh_falhas"]), 4)
        self.assertIsNotNone(novo._config_em)

    def test_intervalo_minimo_entre_aplicacoes(self):
        for limiar in (10, 11):
            p = self.pedir_config(ssh__limiar_falhas=limiar)
            self.g.ciclo()
            self.telegram(f"/confirmar {self.codigo()}")
            self.avancar(10)
            self.g.ciclo()
            self.cfg = self.amb.cfg = self.g.cfg = config.carregar(self.arquivo_config)
        self.assertEqual(self.resposta(p)["estado"], "recusado")
        self.assertIn("2 minutos", self.resposta(p)["texto"])

    def test_config_recusado(self):
        casos = [
            self.pedir_config(base_sha="0" * 64, ssh__limiar_falhas=10),
            self.pedir_config(ssh__limiar_falhas="muitas"),
            self.pedir_config(painel__porta=9999),
            self.pedir_config(dados__pasta="/var/lib/outra"),
            self.pedir_config(),
            self.pedido("config_aplicar", {"config": [], "base_sha": comandos.sha_do_config(self.cfg)}),
        ]
        antes = self.arquivo_config.read_bytes()
        self.g.ciclo()
        for p in casos:
            self.assertEqual(self.resposta(p)["estado"], "recusado", self.resposta(p))
        self.assertIn("mudou", self.resposta(casos[0])["texto"])
        self.assertIn("config inválido", self.resposta(casos[1])["texto"])
        self.assertIn("painel.porta", self.resposta(casos[2])["texto"])
        self.assertIn("dados.pasta", self.resposta(casos[3])["texto"])
        self.assertIn("nada mudou", self.resposta(casos[4])["texto"])
        self.assertEqual(self.arquivo_config.read_bytes(), antes)

    def test_aplicar_config_direto(self):
        novo = self.config_mudado(ssh__limiar_falhas=12, administradores__ips=[f"198.51.100.{n}" for n in range(8)])
        ok, texto, linhas = comandos.conferir_config(self.amb, novo, comandos.sha_do_config(self.cfg))
        self.assertTrue(ok, texto)
        self.assertIn("administradores.ips: sai 198.51.100.0/24 (256 endereços)", linhas)
        self.assertIn("administradores.ips: entra 198.51.100.7/32", linhas)
        for n in range(12):
            self.agora += timedelta(seconds=1)
            ok, texto, caminhos = comandos.aplicar_config(self.amb, novo, comandos.sha_do_config(self.amb.cfg))
            self.assertTrue(ok, texto)
            self.amb.cfg = config.validar(
                dict(novo, ssh=dict(novo["ssh"], limiar_falhas=12 + n % 2)))
            novo = self.config_mudado(ssh__limiar_falhas=13 - n % 2)
            novo["administradores"]["ips"] = [f"198.51.100.{k}" for k in range(8)]
        copias = list(self.arquivo_config.parent.glob("config.json.antes-*"))
        self.assertEqual(len(copias), comandos.MAX_COPIAS_CONFIG)

    def _conferir(self, novo):
        return comandos.conferir_config(self.amb, novo, comandos.sha_do_config(self.cfg))

    def test_confirmacao_mostra_cada_item(self):
        """P-01: o ataque dos 11 IPs inocentes mais um /8 aparece inteiro, com o tamanho do /8."""
        self.amb.cfg = self.cfg = config.validar(dict(modelos.descongelar(self.cfg),
                                                     administradores={"ips": []}))
        ips = [f"198.51.100.{n}" for n in range(11)] + ["45.0.0.0/8"]
        ok, texto, linhas = self._conferir(self.config_mudado(administradores__ips=ips))
        self.assertTrue(ok, texto)
        entram = [x for x in linhas if x.startswith("administradores.ips: entra ")]
        self.assertEqual(len(entram), 12, linhas)
        self.assertIn("administradores.ips: entra 45.0.0.0/8 (16.777.216 endereços)", linhas)
        self.assertIn("administradores.ips: entra 198.51.100.3/32", linhas)
        self.assertFalse(any("itens" in x for x in linhas), linhas)

    def test_lista_que_perde_item(self):
        self.amb.cfg = self.cfg = config.validar(dict(modelos.descongelar(self.cfg),
                                                     administradores={"ips": ["198.51.100.1", "203.0.113.0/24"]}))
        ok, texto, linhas = self._conferir(self.config_mudado(administradores__ips=["203.0.113.0/24"]))
        self.assertTrue(ok, texto)
        self.assertEqual(linhas, ["administradores.ips: sai 198.51.100.1/32"])

    def test_lista_de_objetos(self):
        site = {"caminho": "/var/www/site", "usuario": "site"}
        ok, texto, linhas = self._conferir(self.config_mudado(web__sites_wordpress=[site]))
        self.assertTrue(ok, texto)
        self.assertEqual(linhas, ['web.sites_wordpress: entra {"caminho":"/var/www/site","usuario":"site"}'])

    def test_mudanca_gigante_recusada(self):
        ips = [f"10.{n}.0.0/16" for n in range(40)]
        ok, texto, linhas = self._conferir(self.config_mudado(administradores__ips=ips))
        self.assertFalse(ok)
        self.assertEqual(texto, comandos.GRANDE_DEMAIS)
        self.assertEqual(linhas, [])

    def test_chaves_novas_somente_cli(self):
        casos = {"telegram.id_dono": 987654, "ollama.url": "http://127.0.0.1:11435", "ollama.uid": 1234,
                 "ollama.uids_extras": [1001]}
        for caminho, valor in casos.items():
            with self.subTest(caminho=caminho):
                ok, texto, linhas = self._conferir(self.config_mudado(**{caminho.replace(".", "__"): valor}))
                self.assertFalse(ok)
                self.assertIn("só mudam pela linha de comando", texto)
                self.assertIn(caminho, texto)

    def test_sem_arquivo_de_config(self):
        self.amb.arquivo_config = None
        ok, texto, caminhos = comandos.aplicar_config(self.amb, self.config_mudado(ssh__limiar_falhas=9),
                                                      comandos.sha_do_config(self.cfg))
        self.assertFalse(ok)
        self.assertEqual(caminhos, [])

    def test_gravar_que_falha(self):
        with mock.patch.object(comandos, "_gravar_atomico", side_effect=OSError("x")):
            ok, texto, _ = comandos.aplicar_config(self.amb, self.config_mudado(ssh__limiar_falhas=9),
                                                   comandos.sha_do_config(self.cfg))
        self.assertFalse(ok)
        self.assertIn("OSError", texto)


class TestDiretos(BasePainel):
    def test_propor_base_e_rodar_checklist(self):
        self.coleta.fatos = {"escuta": [self.fato("escuta")]}
        self.g.ciclo()  # o pedido usa a fotografia do ciclo anterior
        p = self.pedido("propor_base")
        c = self.pedido("rodar_checklist")
        with mock.patch.object(linha_de_base, "_tipos_da_base", return_value=("escuta",)):
            self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "atendido", self.resposta(p))
        self.assertTrue((Path(self.dados) / comandos.ARQUIVO_PROPOSTA).exists())
        self.assertEqual(self.resposta(c)["estado"], "atendido")
        self.assertRegex(self.resposta(c)["texto"], r"^checklist: [0-9]+ falharam de [0-9]+$")
        self.assertTrue(self.troca.instantaneos()[-1]["guardiao"]["linha_de_base"]["ha_proposta"])
        self.assertIsNotNone(self.troca.instantaneos()[-1]["checklist"]["quando"])

    def test_propor_base_sem_coletar_tudo(self):
        p = self.pedido("propor_base")
        with mock.patch.object(linha_de_base, "_tipos_da_base", return_value=("escuta", "usuario")):
            self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "recusado")
        self.assertIn("ainda não coletei tudo (faltam: escuta, usuario)", self.resposta(p)["texto"])

    def test_sem_fotografia(self):
        for comando in ("propor_base", "rodar_checklist"):
            texto = comandos.atender(self.amb, self.g.executor, comando, {}, "painel", foto=None)
            self.assertTrue(texto.startswith(f"{comando}: ainda não há fotografia"))

    def test_retomar_e_testar_alerta(self):
        self.amb.arquivo_parar.touch()
        p = self.pedido("retomar")
        e = self.pedido("encerrar", {"id": "ac-0123456789ab"})
        self.g.ciclo()
        self.assertEqual(self.resposta(p)["estado"], "atendido")
        self.assertFalse(self.amb.arquivo_parar.exists())
        self.assertEqual(self.resposta(e)["estado"], "recusado")

    def test_explicar_invalido(self):
        p = self.pedido("explicar", {"pergunta": "x"})
        self.g.ciclo()
        self.assertEqual((self.resposta(p)["estado"], self.resposta(p)["texto"]),
                         ("recusado", "pedido inválido"))

    def test_aviso_painel_um_por_tipo_por_minuto(self):
        antes = len(self.enviadas())
        pedidos = [self.pedido("aviso_painel", {"tipo": "trava"}), self.pedido("aviso_painel", {"tipo": "trava"}),
                   self.pedido("aviso_painel", {"tipo": "entrada"}), self.pedido("aviso_painel", {"tipo": "x"})]
        self.g.ciclo()
        self.assertEqual([self.resposta(p)["estado"] for p in pedidos], ["atendido"] * 3 + ["recusado"])
        self.assertEqual(self.registros_painel(), ["aviso do painel: trava", "aviso do painel: entrada"])
        self.assertEqual(len(self.enviadas()) - antes, 2)
        self.avancar(30)
        self.pedido("aviso_painel", {"tipo": "trava"})
        self.g.ciclo()
        self.assertEqual(len(self.registros_painel()), 2)
        self.avancar(31)
        self.pedido("aviso_painel", {"tipo": "trava"})
        self.g.ciclo()
        self.assertEqual(len(self.registros_painel()), 3)

    def test_comando_fora_da_lista_sem_resposta(self):
        p = self.pedido("ensaio")
        self.g.ciclo()
        self.assertIsNone(self.resposta(p))


class TestSigilo(BasePainel):
    def test_codigo_nao_aparece_em_lugar_nenhum(self):
        self.pedido("parar")
        self.g.ciclo()
        codigo = self.codigo()
        self.g.ciclo()
        self.g.encerrar()
        tudo = json.dumps([self.troca.publicados, self.troca.historico], ensure_ascii=False)
        self.assertNotIn(codigo, tudo)
        self.assertNotIn(codigo, repr(self.g._pendencias))
        for pasta in (Path(self.dados), self.arquivo_config.parent):
            for arquivo in pasta.rglob("*"):
                if arquivo.is_file():
                    self.assertNotIn(codigo.encode(), arquivo.read_bytes(), str(arquivo))
        # a resposta do pedido confirmado também não leva o código
        self.telegram(f"/confirmar {codigo}")
        self.g.ciclo()
        self.assertNotIn(codigo, json.dumps(self.troca.historico))
        for arquivo in Path(self.dados).rglob("*"):
            if arquivo.is_file():
                self.assertNotIn(codigo.encode(), arquivo.read_bytes(), str(arquivo))


if __name__ == "__main__":
    unittest.main()
