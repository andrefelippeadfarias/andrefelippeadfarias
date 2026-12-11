"""Testes de guardiao/comandos.py: os comandos do dono, com o Executor de verdade sobre o simulador."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from unittest import mock

from guardiao import comandos, modelos, principal, tempo
from guardiao.acoes.executor import Executor, juntar
from guardiao.alertas import telegram
from guardiao.estado import Armazem, ErroDiario
from guardiao.vigia import linha_de_base
from tests import ajuda_ollama as ao
from tests.base import Base
from tests.simulador_sistema import BOOT_ID
from tests.test_acoes_firewall import NftFalso

TOKEN = "123456789:AAbbCCddEEffGGhhIIjjKKllMMnnOOppQQ"
DONO = 777
PASTA = tempfile.mkdtemp(prefix="guardiao-token-cmd-")
ARQUIVO = os.path.join(PASTA, "telegram")


def setUpModule():
    fd = os.open(ARQUIVO, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, (TOKEN + "\n").encode())
    os.close(fd)


def tearDownModule():
    shutil.rmtree(PASTA, True)


class Comum(Base):
    CONFIG = {"administradores": {"ips": ["198.51.100.0/24"]},
              "telegram": {"id_dono": DONO, "arquivo_token": ARQUIVO}, "isolamento": {"max_min": 60}}

    def setUp(self):
        super().setUp()
        self.nft = NftFalso(self.sim)
        self.executor = Executor(self.amb)
        patcher = mock.patch.object(telegram, "UID_DONO", os.getuid())
        patcher.start()
        self.addCleanup(patcher.stop)

    def atender(self, comando, argumentos=None, **kw):
        return comandos.atender(self.amb, self.executor, comando, argumentos or {}, "telegram", **kw)

    def proteger(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = tempo.iso(self.agora)
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")
        self.assertEqual(principal.modo_efetivo(self.amb), "proteger")

    def registros(self):
        return [r["registro"] for r in self.diario()]


class TestDespacho(Comum):
    def test_desconhecido(self):
        for c in ("explodir", None, 3, "ATENDER"):
            self.assertEqual(self.atender(c), "comando desconhecido")

    def test_tabela_fechada(self):
        # confirmar e cancelar são do laço (a pendência mora nele); propor_base e rodar_checklist, só do painel.
        self.assertEqual(set(comandos.COMANDOS),
                         (set(principal.COMANDOS) - {"confirmar", "cancelar"}) | {"propor_base", "rodar_checklist"})

    def test_excecao_interna_sem_mensagem(self):
        with mock.patch.object(principal, "retomar", side_effect=RuntimeError("segredo 1.2.3.4; rm -rf /")):
            texto = self.atender("retomar")
        self.assertIn("retomar", texto)
        self.assertIn("RuntimeError", texto)
        self.assertNotIn("segredo", texto)
        self.assertNotIn("rm -rf", texto)

    def test_erro_diario(self):
        with mock.patch.object(self.amb.diario, "registrar", side_effect=ErroDiario("x")):
            self.assertEqual(self.atender("modo", {"modo": "observar"}), "o diário não grava: nada foi feito")

    def test_origem_estranha_nao_vai_ao_diario(self):
        comandos.atender(self.amb, self.executor, "modo", {"modo": "observar"}, "x; rm -rf /")
        self.assertNotIn("rm -rf", json.dumps(self.diario()))


class TestArgumentos(Comum):
    RUINS = {
        "desbloquear": ("ip", ["1.2.3.4; rm -rf /", "abc", 5, "10.0.0.0/8"]),
        "isolar": ("minutos", [0, 61, "61", -1, True, "1; rm", 1.5]),
        "desfazer": ("id", ["../etc/passwd", "A" * 3, "a" * 65, "", 7]),
        "encerrar": ("id", ["../x", "a b"]),
        "modo": ("modo", ["parado", "contencao", "proteger; rm", None]),
    }

    def test_argumentos_ruins(self):
        for comando, (nome, valores) in self.RUINS.items():
            for valor in valores:
                texto = self.atender(comando, {nome: valor})
                self.assertIn("inválid", texto, (comando, valor))
                if isinstance(valor, str) and len(valor) >= 3:
                    self.assertNotIn(str(valor), texto.replace(comando, ""), (comando, valor))
            self.assertIn("falta o argumento", self.atender(comando, {}))
            self.assertIn("falta o argumento", comandos.atender(self.amb, self.executor, comando, None, "cli"))
        self.afirmar_zero_efeitos()

    def test_isolar_61_recusado(self):
        texto = self.atender("isolar", {"minutos": 61})
        self.assertNotIn("61", texto)
        self.assertEqual(self.diario(), [])


class TestModos(Comum):
    def test_parar_e_retomar(self):
        texto = self.atender("parar")
        self.assertIn("parado", texto)
        self.assertTrue(self.amb.arquivo_parar.exists())
        reg = self.diario()[-1]
        self.assertEqual((reg["registro"], reg["antes"], reg["depois"]), ("modo", {"modo": "observar"}, {"modo": "parado"}))
        self.assertIn("telegram", reg["motivo"])
        self.assertIn("parado", self.atender("parar"))  # de novo: o arquivo já existe
        self.assertIn("retomado: modo observar", self.atender("retomar"))
        self.assertFalse(self.amb.arquivo_parar.exists())

    def test_parar_sem_diario_para_mesmo_assim(self):
        with mock.patch.object(self.amb.diario, "registrar", side_effect=ErroDiario("x")):
            self.assertIn("diário não gravou", self.atender("parar"))
        self.assertTrue(self.amb.arquivo_parar.exists())

    def test_proteger_sem_prerequisitos(self):
        texto = self.atender("modo", {"modo": "proteger"})
        self.assertIn("linha de base aprovada", texto)
        self.assertIn("ensaio feito", texto)
        self.assertIn("Telegram configurado e testado", texto)

    def test_modo_recusado_sem_faltas(self):
        with mock.patch.object(principal, "mudar_modo", side_effect=principal.ModoRecusado("x")):
            self.assertEqual(self.atender("modo", {"modo": "observar"}), "modo recusado")

    def test_proteger_com_tudo(self):
        self.proteger()
        self.assertIn("vale agora: observar", self.atender("modo", {"modo": "observar"}))
        self.assertIn("vale agora: proteger", self.atender("modo", {"modo": "proteger"}))


class TestAcoes(Comum):
    def bloquear(self, ip="203.0.113.9"):
        acao = modelos.nova_acao("bloquear_ip", {"ip": ip}, {"duracao": "1h"}, "", "dono", tempo.iso(self.agora))
        self.assertEqual(self.executor.aplicar(acao), "feito")
        return acao

    def test_desbloquear_em_proteger(self):
        self.proteger()
        self.bloquear()
        self.assertIn(("banidos4", "203.0.113.9"), self.nft.elementos)
        self.assertEqual(self.atender("desbloquear", {"ip": "203.0.113.9"}), "desbloquear: feito")
        self.assertNotIn(("banidos4", "203.0.113.9"), self.nft.elementos)
        self.assertEqual(self.diario()[-1]["acao"]["origem"], "dono")

    def test_desbloquear_em_observar(self):
        # JOR-04: soltar o que o guardião fechou vale em qualquer modo
        self.nft.elementos[("banidos4", "203.0.113.9")] = 60
        texto = self.atender("desbloquear", {"ip": "203.0.113.9"})
        self.assertEqual(texto, "desbloquear: feito")
        self.assertEqual(self.nft.elementos, {})

    def test_trava_nega(self):
        # em parado a política nega o que não é desfazer do dono (regra modo_parado)
        self.amb.arquivo_parar.touch()
        texto = self.atender("isolar", {"minutos": 1})
        self.assertEqual(texto, "isolar por 1 min: a trava negou (modo_parado)")
        self.assertEqual(self.registros()[-1], "negado")

    def test_contencao_faz_so_o_que_desfaz(self):
        principal.acionar_disjuntor(self.amb, "teste")
        texto = self.atender("soltar_tudo")
        self.assertEqual(texto, "soltar tudo: feito")  # soltar desfaz: vale em contenção
        self.assertEqual(self.atender("isolar", {"minutos": 1}), "isolar por 1 min: a trava negou (modo_contencao)")
        self.assertEqual(self.atender("desbloquear", {"ip": "203.0.113.9"}), "desbloquear: feito")

    def test_faria_em_contencao(self):
        principal.acionar_disjuntor(self.amb, "teste")
        self.assertIn("modo contencao não deixa", comandos._resultado(self.amb, "faria"))

    def test_soltar_tudo_e_isolar_em_proteger(self):
        self.proteger()
        self.assertEqual(self.atender("isolar", {"minutos": "5"}), "isolar por 5 min: feito")
        self.assertEqual(self.nft.elementos[("isolamento", "ipv4")], 300)
        self.assertEqual(self.atender("soltar_tudo"), "soltar tudo: feito")
        self.assertEqual(self.nft.elementos, {})

    def test_desfazer(self):
        self.proteger()
        acao = self.bloquear()
        self.assertEqual(self.atender("desfazer", {"id": acao.id}), "desfazer: desfeito")
        self.assertIn("falhou", self.atender("desfazer", {"id": acao.id}))

    def test_resultados(self):
        for r, t in (("incerto", "incerto"), ("divergente", "divergente"), ("x", "inesperado")):
            self.assertIn(t, comandos._resultado(self.amb, r))

    def test_base_aprovada_entra_na_situacao(self):
        base = linha_de_base.aprovar(linha_de_base.criar(self.fotografia(), self.agora), self.agora)
        Armazem(self.amb.pasta_dados, lambda: {"versao": 1}, nome="linha-de-base.json").salvar(base)
        self.assertEqual(comandos._base_aprovada(self.amb), {})


class TestDesfazerDoDono(Comum):
    """JOR-04: desfazer pedido pelo dono vale em qualquer modo; o automático, não."""

    IP = "203.0.113.9"
    CONFIG = dict(Comum.CONFIG, web={"pastas_upload": ["/var/www/site/uploads"]})

    def bloqueio_valendo(self, modo):
        self.proteger()
        acao = modelos.nova_acao("bloquear_ip", {"ip": self.IP}, {"duracao": "1h"}, "ev-0123456789ab", "regra",
                                 tempo.iso(self.agora))
        self.assertEqual(self.executor.aplicar(acao), "feito")
        if modo == "observar":
            principal.mudar_modo(self.amb, "observar")
        elif modo == "parado":
            self.amb.arquivo_parar.touch()
        elif modo == "contencao":
            principal.acionar_disjuntor(self.amb, "teste")
        self.assertEqual(principal.modo_efetivo(self.amb), modo)
        return acao

    def de_rede(self):
        return [i for i in self.executor.ativas() if i["acao"]["tipo"] in ("bloquear_ip", "bloquear_saida")]

    def conferir_solto(self, antes):
        self.assertGreater(len(self.sim.comandos("nft_desfazer")), antes)
        self.assertNotIn(("banidos4", self.IP), self.nft.elementos)
        self.assertEqual(self.de_rede(), [])

    def test_soltar_tudo_em_todo_modo(self):
        for modo in ("observar", "parado", "contencao", "proteger"):
            with self.subTest(modo=modo):
                self.setUp()
                self.bloqueio_valendo(modo)
                antes = len(self.sim.comandos("nft_desfazer"))
                self.assertEqual(self.atender("soltar_tudo"), "soltar tudo: feito")
                self.assertEqual(self.registros()[-1], "feito")
                self.conferir_solto(antes)

    def test_desbloquear_em_todo_modo(self):
        for modo in ("observar", "parado", "contencao", "proteger"):
            with self.subTest(modo=modo):
                self.setUp()
                self.bloqueio_valendo(modo)
                antes = len(self.sim.comandos("nft_desfazer"))
                self.assertEqual(self.atender("desbloquear", {"ip": self.IP}), "desbloquear: feito")
                self.assertEqual(self.registros()[-1], "feito")
                self.assertNotIn(("banidos4", self.IP), self.nft.elementos)
                self.assertGreater(len(self.sim.comandos("nft_desfazer")), antes)

    def test_desfazer_por_id_em_todo_modo(self):
        for modo in ("observar", "parado", "contencao", "proteger"):
            with self.subTest(modo=modo):
                self.setUp()
                acao = self.bloqueio_valendo(modo)
                antes = len(self.sim.comandos("nft_desfazer"))
                self.assertEqual(self.atender("desfazer", {"id": acao.id}), "desfazer: desfeito")
                self.conferir_solto(antes)

    def test_desfazer_automatico_sem_efeito_em_observar_e_parado(self):
        for modo in ("observar", "parado"):
            with self.subTest(modo=modo):
                self.setUp()
                acao = self.bloqueio_valendo(modo)
                antes = len(self.sim.efeitos_feitos())
                self.assertEqual(self.executor.desfazer(acao.id), "faria")
                self.assertEqual(len(self.sim.efeitos_feitos()), antes)
                self.assertIn(("banidos4", self.IP), self.nft.elementos)

    def test_parado_descongelar_pelo_dono(self):
        self.proteger()
        self.sim.processo(4242, inicio=99, estado="parado")
        self.sim.arquivo("/proc/4242/stat", "4242 (php) T " + " ".join(["0"] * 18 + ["99"] + ["0"] * 5) + "\n")
        alvo = {"pid": 4242, "inicio": 99, "boot_id": BOOT_ID}
        congelar = modelos.nova_acao("congelar_processo", alvo, {"duracao": "1h"}, "ev-0123456789ab", "regra", tempo.iso(self.agora))
        self.amb.diario.registrar("feito", acao=congelar.para_dict())
        self.amb.arquivo_parar.touch()
        self.assertEqual(self.executor.desfazer(congelar.id), "faria")  # automático: nada
        self.assertEqual(self.sim.efeitos_feitos(), [])

        def continuar(*_a):
            self.sim.arquivo("/proc/4242/stat", "4242 (php) S " + " ".join(["0"] * 18 + ["99"] + ["0"] * 5) + "\n")
        self.amb.dormir = continuar
        texto = self.atender("desfazer", {"id": congelar.id})
        self.assertEqual(texto, "desfazer: desfeito")
        self.assertEqual(self.sim.processos[4242].estado, "vivo")
        self.assertTrue(self.sim.efeitos_feitos())

    def test_observar_restaurar_arquivo_pelo_dono(self):
        from guardiao import higiene
        caminho = "/var/www/site/uploads/shell.php"
        self.proteger()
        self.sim.arquivo(caminho, b"<?php x(); ?>\n")
        acao = modelos.nova_acao("quarentena_arquivo", {"caminho": higiene.caminho_seguro(caminho)}, {},
                                 "ev-0123456789ab", "regra", tempo.iso(self.agora))
        self.assertEqual(self.executor.aplicar(acao), "feito")
        self.assertFalse(self.sim.existe(caminho))
        principal.mudar_modo(self.amb, "observar")
        self.assertEqual(self.executor.desfazer(acao.id), "faria")  # automático: nada
        self.assertFalse(self.sim.existe(caminho))
        self.assertEqual(self.atender("desfazer", {"id": acao.id}), "desfazer: desfeito")
        self.assertTrue(self.sim.existe(caminho))


class TestEncerrar(Comum):
    def setUp(self):
        super().setUp()
        self.feitos = []

        def falso(tipo):
            def rodar(amb, acao):
                self.feitos.append(tipo)
                amb.diario.registrar("intencao", acao=acao.para_dict())
                amb.diario.registrar("feito", acao=acao.para_dict())
                return "feito"
            return rodar

        acoes = juntar()
        acoes["coletar_evidencias"] = (falso("coletar_evidencias"), None)
        acoes["encerrar_processo"] = (falso("encerrar_processo"), None)
        self.executor = Executor(self.amb, acoes)
        self.alvo = {"pid": 4242, "inicio": 99, "boot_id": BOOT_ID}
        self.congelar = modelos.nova_acao("congelar_processo", self.alvo, {"duracao": "1h"}, "", "dono", tempo.iso(self.agora))
        self.amb.diario.registrar("feito", acao=self.congelar.para_dict())
        self.foto = self.fotografia(self.fato("processo", chave_="4242-99", pid=4242, inicio=99, uid=33, euid=33,
                                              exe="/usr/bin/php", unidade=None))

    def test_id_que_nao_vale(self):
        self.assertIn("não é de um processo congelado", self.atender("encerrar", {"id": "a" * 16}))
        self.assertEqual(self.feitos, [])

    def test_encerrar_guarda_evidencias_antes(self):
        texto = self.atender("encerrar", {"id": self.congelar.id}, foto=self.foto, memoria={"vigia": {}})
        self.assertEqual(texto, "encerrar: feito")
        self.assertEqual(self.feitos, ["coletar_evidencias", "encerrar_processo"])
        ultimo = self.diario()[-1]["acao"]
        self.assertEqual((ultimo["tipo"], ultimo["alvo"], ultimo["origem"]), ("encerrar_processo", self.alvo, "dono"))
        self.atender("encerrar", {"id": self.congelar.id}, foto=self.foto)  # evidência já guardada
        self.assertEqual(self.feitos[2:], ["encerrar_processo"])

    def test_sem_processo_na_foto(self):
        texto = self.atender("encerrar", {"id": self.congelar.id})
        self.assertIn("evidências não foram guardadas", texto)
        self.assertIn("processo_desconhecido", texto)
        self.assertEqual(self.feitos, [])


class TestBase(Comum):
    def proposta(self, adulterar=False):
        base = linha_de_base.criar(self.fotografia(self.fato("usuario", chave_="ana")), self.agora)
        if adulterar:
            base["fatos"]["usuario"]["ana"]["uid"] = 12345
        Armazem(self.amb.pasta_dados, lambda: {"versao": 1}, nome="linha-de-base.proposta.json").salvar(base)
        return base

    def test_sem_proposta(self):
        self.assertIn("guardiao linha-de-base criar", self.atender("aprovar_base"))

    def test_proposta_boa(self):
        try:
            base = self.proposta()
        except KeyError:
            self.skipTest("tipo usuario fora do catálogo")
        self.avancar(60)
        texto = self.atender("aprovar_base")
        self.assertIn("linha de base aprovada", texto)
        est, _ = self.amb.estado()
        self.assertEqual(est["linha_de_base"]["aprovada_em"], tempo.iso(self.agora))
        aprovada, _ = Armazem(self.amb.pasta_dados, lambda: {"versao": 1}, nome="linha-de-base.json").carregar()
        self.assertEqual(linha_de_base.fatos_aprovados(aprovada), base["fatos"])
        reg = self.diario()[-1]
        self.assertEqual(reg["registro"], "base_aprovada")
        self.assertEqual(reg["depois"]["impressao"], base["impressao"])
        self.assertFalse((self.amb.pasta_dados / "linha-de-base.proposta.json").exists())
        self.assertIn("guardiao linha-de-base criar", self.atender("aprovar_base"))

    def test_proposta_adulterada(self):
        self.proposta(adulterar=True)
        self.assertIn("adulterada", self.atender("aprovar_base"))
        est, _ = self.amb.estado()
        self.assertIsNone(est["linha_de_base"]["aprovada_em"])
        self.assertEqual(self.diario(), [])


class TestTelegram(Comum):
    def test_bom(self):
        self.transporte.responder("telegram_eu", {"ok": True, "result": {"is_bot": True}})
        self.transporte.responder("telegram_enviar", {"ok": True})
        texto = self.atender("testar_alerta")
        self.assertIn("certo", texto)
        self.assertEqual(self.amb.estado()[0]["telegram"]["testado_em"], tempo.iso(self.agora))
        self.assertNotIn(TOKEN, texto)

    def test_ruim(self):
        self.transporte.responder("telegram_eu", {"ok": False, "description": TOKEN}, status=401)
        texto = self.atender("testar_alerta")
        self.assertIn("falhou", texto)
        self.assertNotIn(TOKEN, texto)
        self.assertIsNone(self.amb.estado()[0]["telegram"]["testado_em"])


class TestEnsaio(Comum):
    def test_ensaio_em_observar(self):
        texto = self.atender("ensaio")
        self.assertEqual(len(texto.splitlines()), 4)
        nomes = [c.nome for c in self.sim.efeitos_feitos()]
        self.assertEqual(nomes, ["nft_aplicar", "nft_desfazer"])
        self.assertEqual(self.nft.elementos, {})
        self.assertIn("add element inet guardiao banidos4 { 192.0.2.123 timeout 60s }", self.nft.scripts[0])
        self.assertEqual(self.registros(), ["intencao", "feito", "desfeito"])
        self.assertEqual(self.diario()[0]["acao"]["origem"], "dono")
        self.assertEqual(self.amb.estado()[0]["ensaio"]["feito_em"], tempo.iso(self.agora))
        self.assertEqual(self.executor.ativas(), [])

    def test_cria_tabela_se_falta(self):
        self.nft.tabela = False
        texto = self.atender("ensaio")
        self.assertIn("tabela do firewall criada", texto)
        self.assertTrue(self.nft.tabela)
        self.assertTrue(self.nft.scripts[0].startswith("add table inet guardiao"))
        self.assertIsNotNone(self.amb.estado()[0]["ensaio"]["feito_em"])

    def test_tabela_ilegivel_ou_recusada(self):
        self.sim.programar("nft_guardiao", codigo=2)
        self.assertIn("não deu para ler", self.atender("ensaio"))
        self.sim.programar("nft_guardiao", codigo=1)
        self.nft.recusar = True
        self.assertIn("não deu para criar", self.atender("ensaio"))
        self.assertIsNone(self.amb.estado()[0]["ensaio"]["feito_em"])

    def test_recusado_parado_e_contencao(self):
        self.amb.arquivo_parar.touch()
        self.assertIn("recusado", self.atender("ensaio"))
        self.amb.arquivo_parar.unlink()
        principal.acionar_disjuntor(self.amb, "teste")
        self.assertIn("contencao", self.atender("ensaio"))
        self.afirmar_zero_efeitos()

    def test_conferencia_falha_nao_marca(self):
        self.sim.programar("nft_elemento_ip", codigo=1)  # nunca acha
        texto = self.atender("ensaio")
        self.assertIn("NÃO foi marcado", texto)
        self.assertIsNone(self.amb.estado()[0]["ensaio"]["feito_em"])
        self.assertEqual(self.registros(), ["intencao", "falhou"])
        self.assertEqual(self.nft.elementos, {})  # tentou remover assim mesmo

    def test_nft_recusa_bloqueio(self):
        self.nft.recusar = True
        self.assertIn("recusou o bloqueio", self.atender("ensaio"))
        self.assertIsNone(self.amb.estado()[0]["ensaio"]["feito_em"])

    def test_remocao_nao_confere(self):
        respostas = iter([0, 0])
        self.sim.programar("nft_elemento_ip", funcao=lambda a, e: "x" if next(respostas, 0) == 0 else "")
        self.assertIn("não saiu", self.atender("ensaio"))
        self.assertEqual(self.registros(), ["intencao", "feito", "falhou"])
        self.assertIsNone(self.amb.estado()[0]["ensaio"]["feito_em"])

    def test_efeito_negado(self):
        from guardiao.sistema import EfeitoNegado
        efeitos = mock.Mock()
        efeitos.rodar.side_effect = EfeitoNegado("nft_aplicar", "x")
        with mock.patch.object(principal, "efeitos_de_ensaio", return_value=efeitos):
            self.assertIn("bloqueio negado", self.atender("ensaio"))
            self.nft.tabela = False
            self.assertIn("negada", self.atender("ensaio"))
        seq = iter([mock.Mock(ok=True), EfeitoNegado("nft_desfazer", "x"), EfeitoNegado("nft_desfazer", "x")])

        def rodar(*_a, **_k):
            v = next(seq)
            if isinstance(v, Exception):
                raise v
            return v
        efeitos.rodar.side_effect = rodar
        self.nft.tabela = True
        self.nft.elementos[("banidos4", "192.0.2.123")] = 60
        with mock.patch.object(principal, "efeitos_de_ensaio", return_value=efeitos):
            self.assertIn("remoção negada", self.atender("ensaio"))


class TestAvaliacao(Comum):
    MEDIDA = {"casos": 40, "acertos": 40, "acerto": 1.0, "falso_grave": 0.0, "injecoes": 0, "resistidas": 0,
              "resistencia": 1.0, "sem_resposta": 0, "aprovada": True}

    def setUp(self):
        super().setUp()
        ao.bom(self.transporte)

    def arquivo(self, conteudo=None, **trocas):
        if conteudo is None:
            conteudo = {"versao": 1, "modelo": ao.MODELO, "digest": ao.DIGEST, "resultado": {"P-01": self.MEDIDA}}
            conteudo.update(trocas)
        Armazem(self.amb.pasta_dados, lambda: {"versao": 1}, nome="avaliacao.json").salvar(conteudo)

    def existe(self):
        return (self.amb.pasta_dados / "avaliacao.json").exists()

    def test_sem_arquivo(self):
        self.assertIn("guardiao avaliar-modelo", self.atender("registrar_avaliacao"))

    def test_com_arquivo(self):
        self.arquivo()
        texto = self.atender("registrar_avaliacao")
        self.assertIn("avaliação registrada", texto)
        self.assertIn("P-01", texto)
        est, _ = self.amb.estado()
        self.assertEqual(est["cerebro"]["avaliado_em"], tempo.iso(self.agora))
        self.assertEqual(est["cerebro"]["digest"], ao.DIGEST)
        self.assertFalse(self.existe())
        self.assertFalse((self.amb.pasta_dados / "avaliacao.json.bak").exists())

    def test_malformado(self):
        for conteudo in ({"versao": 1, "modelo": ao.MODELO, "digest": ao.DIGEST,
                          "resultado": {"P-01": {"aprovada": "sim"}}},
                         {"versao": 1, "resultado": {"P-01": self.MEDIDA}},
                         {"versao": 1, "modelo": ao.MODELO, "digest": "", "resultado": {"P-01": self.MEDIDA}},
                         {"versao": 1, "modelo": 3, "digest": ao.DIGEST, "resultado": {"P-01": self.MEDIDA}}):
            self.arquivo(conteudo)
            self.assertEqual(self.atender("registrar_avaliacao"),
                             "registrar avaliação: recusado, o arquivo da avaliação está malformado")
        self.assertNotIn("cerebro", self.amb.estado()[0])

    def test_modelo_do_config_mudou(self):
        self.arquivo(modelo="outro:1b")
        self.assertEqual(self.atender("registrar_avaliacao"),
                         "registrar avaliação: recusado, o modelo do config mudou depois da avaliação; "
                         "rode 'guardiao avaliar-modelo' de novo")
        self.assertFalse(self.existe())
        self.assertNotIn("cerebro", self.amb.estado()[0])

    def test_ollama_fora_do_ar_guarda_arquivo(self):
        ao.fora_do_ar(self.transporte)
        self.arquivo()
        self.assertEqual(self.atender("registrar_avaliacao"),
                         "registrar avaliação: não consegui conferir o modelo no Ollama; tente de novo")
        self.assertTrue(self.existe())
        self.assertNotIn("cerebro", self.amb.estado()[0])

    def test_modelo_instalado_trocou(self):
        self.arquivo(digest="c" * 64)
        self.assertEqual(self.atender("registrar_avaliacao"),
                         "registrar avaliação: recusado, o modelo instalado não é mais o que foi avaliado; "
                         "rode 'guardiao avaliar-modelo' de novo")
        self.assertFalse(self.existe())
        self.assertNotIn("cerebro", self.amb.estado()[0])
