"""Testes de guardiao/acoes/executor.py: funções falsas injetadas e os módulos de verdade no simulador."""
from __future__ import annotations

from unittest import mock

from guardiao import modelos, principal, tempo
from guardiao.acoes import executor as ex
from guardiao.estado import ErroDiario
from tests.base import Base
from tests.test_acoes_processos import BaseProcessos
from tests.test_acoes_firewall import NftFalso

CONFIG = {"administradores": {"ips": ["198.51.100.0/24"]}, "telegram": {"id_dono": 1}, "ollama": {"uid": 998}}


class Comum(Base):
    CONFIG = CONFIG

    def proteger(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = tempo.iso(self.agora)
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")

    def bloqueio(self, ip="203.0.113.7", duracao="1h", evento="ev-000000000001"):
        return modelos.nova_acao("bloquear_ip", {"ip": ip}, {"duracao": duracao}, evento, "regra",
                                 tempo.iso(self.amb.relogio()))

    def registros(self):
        return [r["registro"] for r in self.diario()]

    def disjuntor_aberto(self):
        return bool(self.amb.estado()[0]["disjuntor"]["aberto"])


class TestFalsas(Comum):
    def executor(self, funcao, desfazer=None):
        return ex.Executor(self.amb, {"bloquear_ip": (funcao, desfazer)})

    def test_juntar(self):
        acoes = ex.juntar()
        for tipo in ("bloquear_ip", "soltar_tudo", "congelar_processo", "quarentena_arquivo",
                     "coletar_evidencias", "alertar", "encerrar_sessao"):
            self.assertIn(tipo, acoes)
        self.assertIs(acoes["alertar"][0], ex.registrar_alerta)
        self.assertEqual(set(ex.Executor(self.amb).acoes), set(acoes))

    def test_le_o_diario_so_quando_a_cabeca_muda(self):
        self.assertEqual(ex.LIDOS_DO_DIARIO, 20000)
        e = self.executor(lambda a, acao: "feito")
        e.aplicar(self.bloqueio())
        original = self.amb.diario.ultimos
        with mock.patch.object(self.amb.diario, "ultimos", side_effect=original) as lido:
            primeira = e._registros()
            self.assertEqual(e._registros(), primeira)
            e.ativas()
            self.assertEqual(lido.call_count, 1)
            self.assertEqual(lido.call_args, mock.call(20000))
            self.amb.diario.registrar("falhou", motivo="registro novo")
            segunda = e._registros()
            self.assertEqual(len(segunda), len(primeira) + 1)
            self.assertEqual(e._registros(), segunda)
        self.assertEqual(lido.call_count, 2)

    def test_feito(self):
        self.assertEqual(self.executor(lambda a, acao: "feito").aplicar(self.bloqueio()), "feito")
        self.assertFalse(self.disjuntor_aberto())

    def test_duas_falhas_acionam_disjuntor(self):
        e = self.executor(lambda a, acao: "falhou")
        self.assertEqual(e.aplicar(self.bloqueio()), "falhou")
        self.assertFalse(self.disjuntor_aberto())
        self.assertEqual(self.amb.estado()[0]["executor"]["falhas_seguidas"], 1)
        self.assertEqual(e.aplicar(self.bloqueio("203.0.113.8")), "falhou")
        self.assertTrue(self.disjuntor_aberto())
        self.assertIn("bloquear_ip", self.amb.estado()[0]["disjuntor"]["motivo"])
        self.assertEqual(principal.modo_efetivo(self.amb), "contencao")

    def test_contagem_sobrevive_reinicio(self):
        ex.Executor(self.amb, {"bloquear_ip": (lambda a, acao: "falhou", None)}).aplicar(self.bloqueio())
        ex.Executor(self.amb, {"bloquear_ip": (lambda a, acao: "falhou", None)}).aplicar(self.bloqueio())
        self.assertTrue(self.disjuntor_aberto())

    def test_feito_no_meio_zera_e_outros_nao_contam(self):
        respostas = iter(["falhou", "feito", "falhou", "incerto", "faria", "divergente"])
        e = self.executor(lambda a, acao: next(respostas))
        for _ in range(6):
            e.aplicar(self.bloqueio())
        self.assertFalse(self.disjuntor_aberto())
        self.assertEqual(self.amb.estado()[0]["executor"]["falhas_seguidas"], 1)

    def test_acao_que_nao_altera_servidor_nao_conta(self):
        e = ex.Executor(self.amb, {"coletar_evidencias": (lambda a, acao: "falhou", None)})
        acao = modelos.nova_acao("coletar_evidencias", {"pid": 4, "inicio": 1, "boot_id": "b"}, {}, "ev-000000000001", "regra",
                                 tempo.iso(self.agora))
        e.aplicar(acao)
        e.aplicar(acao)
        self.assertFalse(self.disjuntor_aberto())

    def test_tipo_fora_do_catalogo_conta(self):
        self.assertTrue(ex._altera_servidor("inexistente"))
        self.assertFalse(ex._altera_servidor("alertar"))

    def test_excecao_vira_falhou_com_nome_da_classe(self):
        def explode(_a, _acao):
            raise KeyError("texto hostil <script>")
        e = self.executor(explode)
        self.assertEqual(e.aplicar(self.bloqueio()), "falhou")
        ultimo = self.diario()[-1]
        self.assertEqual((ultimo["registro"], ultimo["motivo"]), ("falhou", "KeyError"))
        self.assertNotIn("hostil", str(self.diario()))
        e.aplicar(self.bloqueio())
        self.assertTrue(self.disjuntor_aberto())

    def test_erro_diario_aciona_disjuntor(self):
        def sem_diario(_a, _acao):
            raise ErroDiario("não gravou")
        self.assertEqual(self.executor(sem_diario).aplicar(self.bloqueio()), "falhou")
        self.assertTrue(self.disjuntor_aberto())
        self.assertEqual(self.amb.estado()[0]["disjuntor"]["motivo"], "diário não grava")

    def test_diario_morto_abre_disjuntor_direto(self):
        e = self.executor(lambda a, acao: "feito")
        with mock.patch.object(self.amb.diario, "registrar", side_effect=ErroDiario("x")):
            self.assertEqual(e.aplicar(modelos.nova_acao("soltar_tudo", {}, {}, "", "dono", tempo.iso(self.agora))),
                             "falhou")
            self.assertTrue(self.disjuntor_aberto())

    def test_excecao_com_diario_morto(self):
        def explode(_a, _acao):
            raise RuntimeError("x")
        e = self.executor(explode)
        with mock.patch.object(self.amb.diario, "registrar", side_effect=ErroDiario("x")):
            self.assertEqual(e.aplicar(self.bloqueio()), "falhou")
        self.assertTrue(self.disjuntor_aberto())

    def test_negar_grava_regra(self):
        acao = self.bloqueio()
        parecer = modelos.Parecer(False, "teto_hora", acao)
        self.assertIsNone(self.executor(lambda a, b: "feito").negar(acao, parecer))
        ultimo = self.diario()[-1]
        self.assertEqual((ultimo["registro"], ultimo["motivo"], ultimo["acao"]["id"]), ("negado", "teto_hora", acao.id))

    def test_tipo_desconhecido(self):
        e = ex.Executor(self.amb, {})
        self.assertEqual(e.aplicar(self.bloqueio()), "falhou")
        self.assertEqual(self.diario()[-1]["motivo"], "tipo sem executor")

    def test_desfazer_sem_volta(self):
        self.amb.diario.registrar("feito", acao=self.bloqueio().para_dict())
        acao_id = self.bloqueio().id
        self.assertEqual(self.executor(lambda a, b: "feito").desfazer(acao_id), "falhou")
        self.assertEqual(self.diario()[-1]["motivo"], "não tem volta")
        self.assertEqual(ex.Executor(self.amb, {}).desfazer(acao_id), "falhou")

    def test_alertar(self):
        alerta = modelos.nova_acao("alertar", {}, {"aviso": "x", "urgente": True}, "ev-000000000001", "regra", tempo.iso(self.agora))
        e = ex.Executor(self.amb)
        self.assertEqual(e.aplicar(alerta), "feito")
        self.amb.arquivo_parar.write_text("")
        self.assertEqual(e.aplicar(alerta), "faria")
        self.assertEqual(self.registros(), ["intencao", "feito", "intencao", "faria"])
        self.afirmar_zero_efeitos()


class TestReais(Comum):
    def setUp(self):
        super().setUp()
        self.nft = NftFalso(self.sim)
        self.executor = ex.Executor(self.amb)

    def test_observar_so_registra(self):
        self.assertEqual(self.executor.aplicar(self.bloqueio()), "faria")
        self.assertEqual(self.registros(), ["intencao", "faria"])
        self.afirmar_zero_efeitos()

    def test_bloquear_e_desfazer(self):
        self.proteger()
        acao = self.bloqueio()
        self.assertEqual(self.executor.aplicar(acao), "feito")
        self.assertIn(("banidos4", "203.0.113.7"), self.nft.elementos)
        self.assertEqual([i["acao"]["id"] for i in self.executor.ativas()], [acao.id])
        self.assertEqual(self.executor.desfazer(acao.id), "desfeito")
        self.assertNotIn(("banidos4", "203.0.113.7"), self.nft.elementos)
        self.assertEqual(self.executor.desfazer(acao.id), "falhou")
        self.assertEqual(self.diario()[-1]["motivo"], "ação não está valendo")

    def test_conciliar(self):
        self.proteger()
        curto, longo = self.bloqueio(), self.bloqueio("203.0.113.9", "24h")
        self.executor.aplicar(curto)
        self.executor.aplicar(longo)
        self.assertEqual(self.executor.conciliar(), [])
        self.avancar(3700)
        n = len(self.sim.comandos("nft_desfazer"))
        self.assertEqual(self.executor.conciliar(), [curto.id])
        self.assertEqual(self.diario()[-1]["registro"], "expirado")
        self.assertEqual(len(self.sim.comandos("nft_desfazer")), n)
        self.assertEqual(self.executor.conciliar(), [])

    def test_conciliar_ignora_prazo_invalido(self):
        self.amb.diario.registrar("feito", acao={"id": "ac-000000000000", "tipo": "bloquear_ip",
                                                 "alvo": {"ip": "203.0.113.1"}, "parametros": {"duracao": "xx"}})
        self.assertEqual(self.executor.conciliar(), [])

    def test_reaplicar(self):
        self.proteger()
        acao = self.bloqueio()
        self.executor.aplicar(acao)
        self.nft.elementos.clear()
        self.assertEqual(self.executor.reaplicar("ev-0000000000a1"), "feito")
        self.assertIn(("banidos4", "203.0.113.7"), self.nft.elementos)
        ultimo = self.diario()[-1]
        self.assertEqual((ultimo["registro"], ultimo["acao"]["id"]), ("reaplicado", acao.id))
        self.assertEqual([i["acao"]["id"] for i in self.executor.ativas()], [acao.id])

    def test_reaplicar_em_observar(self):
        self.assertEqual(self.executor.reaplicar("ev-0000000000a1"), "faria")
        self.assertNotIn("reaplicado", self.registros())

    def test_contagens(self):
        self.proteger()
        self.executor.aplicar(self.bloqueio())
        self.avancar(4000)
        self.executor.aplicar(self.bloqueio(evento="ev-000000000002"))
        self.executor.aplicar(self.bloqueio("203.0.113.8"))
        self.assertEqual(self.executor.feitas_na_hora(), {"bloquear_ip": 2})
        self.assertEqual(self.executor.anteriores("bloquear_ip", {"ip": "203.0.113.7"}), 2)
        self.assertEqual(self.executor.anteriores("bloquear_ip", {"ip": "203.0.113.7"}, dias=1), 2)
        self.assertEqual(self.executor.anteriores("bloquear_saida", {"ip": "203.0.113.7"}), 0)
        self.assertEqual(self.executor.evidencias(), frozenset())
        coleta = {"id": "ac-000000000001", "tipo": "coletar_evidencias",
                  "alvo": {"pid": 42, "inicio": 7, "boot_id": "b"}, "parametros": {}}
        self.amb.diario.registrar("feito", acao=coleta)
        self.amb.diario.registrar("falhou", acao=dict(coleta, alvo={"pid": 43, "inicio": 7, "boot_id": "b"}))
        self.assertEqual(self.executor.evidencias(), frozenset({(42, 7, "b")}))
        self.avancar(31 * 86400)
        self.assertEqual(self.executor.anteriores("bloquear_ip", {"ip": "203.0.113.7"}), 0)
        self.assertEqual(self.executor.feitas_na_hora(), {})

    def test_depois_do_disjuntor(self):
        self.proteger()
        acao = self.bloqueio()
        self.assertEqual(self.executor.aplicar(acao), "feito")
        principal.acionar_disjuntor(self.amb, "teste")
        self.assertEqual(self.executor.aplicar(self.bloqueio("203.0.113.8")), "faria")
        self.assertEqual(self.executor.desfazer(acao.id), "desfeito")
        self.assertEqual(self.nft.elementos, {})


class TestCongeladoPorPrazo(BaseProcessos):
    """FAL-01c: o congelamento vence sozinho, em qualquer modo, e o processo volta a rodar."""

    def setUp(self):
        super().setUp()
        self.executor = ex.Executor(self.amb)
        self.proteger()
        self.processo()
        self.congelar = self.acao(origem="regra")
        self.assertEqual(self.executor.aplicar(self.congelar), "feito")
        self.assertEqual(self.sim.processos[4242].estado, "parado")

    def ids(self):
        return [i["acao"]["id"] for i in self.executor.ativas()]

    def test_antes_do_prazo_nada_acontece(self):
        self.avancar(59 * 60)
        self.assertEqual(self.executor.conciliar(), [])
        self.assertEqual(self.executor.soltos_por_prazo, [])
        self.assertEqual(self.sim.processos[4242].estado, "parado")
        self.assertEqual(self.ids(), [self.congelar.id])

    def test_prazo_vencido_descongela_em_qualquer_modo(self):
        for modo in ("proteger", "parado", "observar"):
            with self.subTest(modo=modo):
                if modo != "proteger":
                    self.proteger_de_novo_e_congelar(modo)
                self.avancar(61 * 60)
                self.assertEqual(self.executor.conciliar(), [self.congelar.id])
                self.assertEqual(self.sim.processos[4242].estado, "vivo")
                self.assertNotIn(self.congelar.id, self.ids())
                self.assertEqual(self.executor.soltos_por_prazo,
                                 [{"id": self.congelar.id, "pid": 4242, "resultado": "desfeito",
                                   "tentativa": 1, "desistiu": False}])
                self.assertEqual(self.executor.conciliar(), [])
                self.assertEqual(self.executor.soltos_por_prazo, [])

    def proteger_de_novo_e_congelar(self, modo):
        """Congela de novo (outro início) em proteger e depois passa para `modo`."""
        if self.amb.arquivo_parar.exists():
            self.amb.arquivo_parar.unlink()
        self.proteger()
        self.sim.processos.clear()
        self.processo(inicio=100 + len(modo))
        self.congelar = self.acao(inicio=100 + len(modo), origem="regra")
        self.assertEqual(self.executor.aplicar(self.congelar), "feito")
        if modo == "parado":
            self.amb.arquivo_parar.touch()
        else:
            principal.mudar_modo(self.amb, "observar")
        self.assertEqual(principal.modo_efetivo(self.amb), modo)

    def test_processo_que_morreu_congelado(self):
        self.sim.processos[4242].estado = "morto"
        self.sincronizar()
        self.avancar(61 * 60)
        self.assertEqual(self.executor.conciliar(), [self.congelar.id])
        self.assertEqual(self.ids(), [])
        self.assertEqual(self.diario()[-1]["registro"], "expirado")
        self.assertEqual(self.diario()[-1]["motivo"], "processo já não existe")
        self.assertEqual(self.executor.soltos_por_prazo[0]["resultado"], "expirado")
        self.assertEqual(self.executor.conciliar(), [])

    def falhar_ao_soltar(self, vezes):
        """Troca o desfazer do congelamento por um que falha `vezes` vezes e depois funciona."""
        executar, desfazer = self.executor.acoes["congelar_processo"]
        chamadas = []

        def instavel(amb, acao, **extras):
            chamadas.append(acao.id)
            if len(chamadas) <= vezes:
                raise OSError("sinal não foi")
            return desfazer(amb, acao, **extras)
        self.executor.acoes["congelar_processo"] = (executar, instavel)
        return chamadas

    def test_sinal_de_continuar_que_falha_tenta_de_novo(self):
        """R-03: SIGCONT que falha não larga o processo parado; tenta de novo no próximo conciliar."""
        self.falhar_ao_soltar(2)
        self.avancar(61 * 60)
        itens = []
        for _ in range(3):
            self.executor.conciliar()
            itens += self.executor.soltos_por_prazo
        self.assertEqual([(i["tentativa"], i["resultado"], i["desistiu"]) for i in itens],
                         [(1, "falhou", False), (2, "falhou", False), (3, "desfeito", False)])
        self.assertEqual(self.sim.processos[4242].estado, "vivo")
        ultimos = [r for r in self.diario() if isinstance(r.get("acao"), dict)
                   and r["acao"].get("id") == self.congelar.id]
        self.assertEqual(ultimos[-1]["registro"], "desfeito")
        self.executor.conciliar()
        self.assertEqual(self.executor.soltos_por_prazo, [])

    def test_sinal_de_continuar_desiste_na_quinta(self):
        chamadas = self.falhar_ao_soltar(100)
        self.avancar(61 * 60)
        for n in range(1, 6):
            self.executor.conciliar()
            item, = self.executor.soltos_por_prazo
            self.assertEqual((item["tentativa"], item["resultado"], item["desistiu"]), (n, "falhou", n == 5))
        self.assertEqual(len(chamadas), 5)
        self.executor.conciliar()
        self.assertEqual(self.executor.soltos_por_prazo, [])
        self.assertEqual(len(chamadas), 5)  # não mandou mais nenhum sinal

    def test_congelamento_que_falhou_ao_congelar_nunca_e_solto(self):
        chamadas = self.falhar_ao_soltar(100)
        nunca = dict(self.congelar.para_dict(), id="ac-00000000f00f")
        self.amb.diario.registrar("falhou", acao=nunca)
        self.avancar(61 * 60)
        for _ in range(3):
            self.executor.conciliar()
            self.assertNotIn("ac-00000000f00f", [i["id"] for i in self.executor.soltos_por_prazo])
        self.assertEqual(chamadas.count("ac-00000000f00f"), 0)

    def test_congelamento_antigo_sem_duracao_ainda_se_desfaz(self):
        antigo = dict(self.congelar.para_dict(), parametros={}, id="ac-00000000a1b2")
        self.amb.diario.registrar("feito", acao=antigo)
        self.avancar(30 * 86400)
        self.assertIn("ac-00000000a1b2", self.ids())  # sem prazo: continua valendo
        self.assertEqual(self.executor.desfazer("ac-00000000a1b2", em_qualquer_modo=True), "desfeito")

    def test_liberados(self):
        chave = (4242, 99, self.sim.boot_id)
        self.assertEqual(self.executor.liberados(), frozenset())  # congelado: não está liberado
        self.assertEqual(self.executor.desfazer(self.congelar.id, em_qualquer_modo=True), "desfeito")
        self.assertEqual(self.executor.liberados(), frozenset({chave}))
        # pelo prazo
        self.sim.processos.clear()
        self.processo(inicio=200)
        outro = self.acao(inicio=200, origem="regra")
        self.assertEqual(self.executor.aplicar(outro), "feito")
        self.assertNotIn((4242, 200, self.sim.boot_id), self.executor.liberados())
        self.avancar(61 * 60)
        self.executor.conciliar()
        self.assertIn((4242, 200, self.sim.boot_id), self.executor.liberados())
        # passados 30 dias, esquece
        self.avancar(31 * 86400)
        self.assertEqual(self.executor.liberados(), frozenset())


class TestFalhaDoAlvo(BaseProcessos):
    """F2: falha provocada pelo alvo (sumiu, mudou, forma insegura) não abre o disjuntor."""

    CONFIG = dict(BaseProcessos.CONFIG, web={"pastas_upload": ["/var/www/site/uploads"]},
                  quarentena={"tamanho_max_mb": 1})
    UPLOAD = "/var/www/site/uploads"
    PHP = b"<?php system($_GET['c']); ?>\n"

    def setUp(self):
        super().setUp()
        self.executor = ex.Executor(self.amb)
        self.proteger()

    def quarentena(self, nome):
        from guardiao import higiene
        return modelos.nova_acao("quarentena_arquivo", {"caminho": higiene.caminho_seguro(f"{self.UPLOAD}/{nome}")},
                                 {}, "ev-0123456789ab", "regra", tempo.iso(self.agora))

    def falhas_seguidas(self):
        return self.amb.estado()[0].get("executor", {}).get("falhas_seguidas", 0)

    def afirmar_ligado(self):
        self.assertFalse(self.amb.estado()[0]["disjuntor"]["aberto"])
        self.assertEqual(self.falhas_seguidas(), 0)
        self.assertEqual(principal.modo_efetivo(self.amb), "proteger")

    def afirmar_desligado(self):
        self.assertTrue(self.amb.estado()[0]["disjuntor"]["aberto"])
        self.assertEqual(principal.modo_efetivo(self.amb), "contencao")

    def falha_de_mecanismo(self, nome):
        import errno
        self.sim.arquivo(f"{self.UPLOAD}/{nome}", self.PHP)
        self.sim.falhar("mover", OSError(errno.ENOSPC, "disco cheio"))
        self.assertEqual(self.executor.aplicar(self.quarentena(nome)), "falhou")
        self.assertFalse(self.diario()[-1]["motivo"].startswith("alvo: "))

    def test_hard_link(self):
        import os
        for n in ("a", "b"):
            real = self.sim.arquivo(f"{self.UPLOAD}/{n}.php", self.PHP)
            os.link(real, self.sim.caminho(f"{self.UPLOAD}/{n}-copia.txt"))
            self.assertEqual(self.executor.aplicar(self.quarentena(f"{n}.php")), "falhou")
            self.assertTrue(self.diario()[-1]["motivo"].startswith("alvo: "))
        self.afirmar_ligado()

    def test_pasta_da_quarentena_trocada_por_link_abre_o_disjuntor(self):
        import os
        from guardiao.sistema import PASTA_QUARENTENA
        outra = self.sim.caminho("/var/lib/outra")
        os.makedirs(outra, exist_ok=True)
        os.makedirs(os.path.dirname(self.sim.caminho(PASTA_QUARENTENA)), exist_ok=True)
        os.symlink(outra, self.sim.caminho(PASTA_QUARENTENA))
        for n in ("a", "b"):
            self.sim.arquivo(f"{self.UPLOAD}/{n}.php", self.PHP)
            self.assertEqual(self.executor.aplicar(self.quarentena(f"{n}.php")), "falhou")
            self.assertFalse(self.diario()[-1]["motivo"].startswith("alvo: "))
        self.afirmar_desligado()

    def test_arquivo_que_sumiu(self):
        for n in ("a", "b"):
            self.assertEqual(self.executor.aplicar(self.quarentena(f"{n}.php")), "falhou")
        self.afirmar_ligado()

    def test_arquivo_maior_que_o_teto(self):
        for n in ("a", "b"):
            self.sim.arquivo(f"{self.UPLOAD}/{n}.php", b"x" * (1024 * 1024 + 1))
            self.assertEqual(self.executor.aplicar(self.quarentena(f"{n}.php")), "falhou")
        self.afirmar_ligado()

    def test_processos_que_terminaram_antes_do_sinal(self):
        for pid in (4242, 4243):
            self.assertEqual(self.executor.aplicar(self.acao(pid=pid, origem="regra")), "falhou")
        self.afirmar_ligado()

    def test_sessoes_que_ja_tinham_fechado(self):
        self.sim.programar("loginctl_encerrar_sessao", codigo=1)
        self.sim.programar("loginctl_sessao", codigo=1, erro="Session 7 not found")
        for _ in range(2):
            acao = modelos.nova_acao("encerrar_sessao", {"sessao": "7", "usuario": "www-data"}, {}, "ev-0123456789ab", "regra",
                                     tempo.iso(self.agora))
            self.assertEqual(self.executor.aplicar(acao), "falhou")
        self.afirmar_ligado()

    def test_duas_falhas_de_mecanismo_abrem(self):
        self.falha_de_mecanismo("a.php")
        self.falha_de_mecanismo("b.php")
        self.afirmar_desligado()

    def test_sessao_com_loginctl_recusando_e_sessao_viva_conta(self):
        self.sim.programar("loginctl_encerrar_sessao", codigo=1)
        self.sim.programar("loginctl_sessao", "Id=7\nState=active\n")
        for _ in range(2):
            acao = modelos.nova_acao("encerrar_sessao", {"sessao": "7", "usuario": "www-data"}, {}, "ev-0123456789ab", "regra",
                                     tempo.iso(self.agora))
            self.assertEqual(self.executor.aplicar(acao), "falhou")
        self.afirmar_desligado()

    def test_mecanismo_alvo_mecanismo_abre(self):
        self.falha_de_mecanismo("a.php")
        self.assertEqual(self.executor.aplicar(self.quarentena("sumiu.php")), "falhou")
        self.assertEqual(self.falhas_seguidas(), 1)
        self.falha_de_mecanismo("b.php")
        self.afirmar_desligado()

    def test_mecanismo_feito_mecanismo_nao_abre(self):
        self.falha_de_mecanismo("a.php")
        self.sim.arquivo(f"{self.UPLOAD}/bom.php", self.PHP)
        self.assertEqual(self.executor.aplicar(self.quarentena("bom.php")), "feito")
        self.falha_de_mecanismo("b.php")
        self.assertFalse(self.amb.estado()[0]["disjuntor"]["aberto"])
        self.assertEqual(self.falhas_seguidas(), 1)

    def test_falha_do_alvo_exige_mesma_acao_e_diario_legivel(self):
        acao = self.quarentena("x.php")
        self.amb.diario.registrar("falhou", acao=acao.para_dict(), motivo="alvo: sumiu")
        self.assertTrue(self.executor._falha_do_alvo(acao))
        self.assertFalse(self.executor._falha_do_alvo(self.quarentena("y.php")))
        self.amb.diario.registrar("feito", acao=acao.para_dict(), motivo="alvo: sumiu")
        self.assertFalse(self.executor._falha_do_alvo(acao))
        self.amb.diario.registrar("falhou", motivo="alvo: sem ação")
        self.assertFalse(self.executor._falha_do_alvo(acao))
        with mock.patch.object(self.amb.diario, "ultimos", side_effect=ErroDiario("x")):
            self.assertFalse(self.executor._falha_do_alvo(acao))
        with mock.patch.object(self.amb.diario, "ultimos", return_value=[]):
            self.assertFalse(self.executor._falha_do_alvo(acao))

    def test_marca_chega_intacta_ao_diario(self):
        acao = self.quarentena("x.php")
        self.amb.diario.registrar("falhou", acao=acao.para_dict(), motivo="alvo: o arquivo sumiu")
        self.assertEqual(self.amb.diario.ultimos(1)[0]["motivo"], "alvo: o arquivo sumiu")
