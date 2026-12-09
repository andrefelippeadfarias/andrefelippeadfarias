"""Testes de guardiao/laco.py: o ciclo nos 8 passos, do evento à ação, cérebro, comandos e rodar."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
from pathlib import Path
from unittest import mock

from guardiao import fotografia, laco, modelos, principal, tempo
from guardiao.alertas import telegram
from guardiao.estado import Armazem, Trava
from guardiao.vigia import detectores as detectores_pkg
from tests.base import Base
from tests.test_acoes_firewall import NftFalso

TOKEN = "123456789:AAbbCCddEEffGGhhIIjjKKllMMnnOOppQQ"
DONO = 777
PASTA = tempfile.mkdtemp(prefix="guardiao-token-laco-")
ARQUIVO = os.path.join(PASTA, "telegram")
CANARIO = "CANARIO-hostil-5521"
IP_ATAQUE = "81.2.69.160"
IP_ADMIN = "198.51.100.7"
TITULO_DPR = "Processo rodando de pasta temporária"


def setUpModule():
    fd = os.open(ARQUIVO, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, (TOKEN + "\n").encode())
    os.close(fd)


def tearDownModule():
    shutil.rmtree(PASTA, True)


class Coleta:
    """Substituto de fotografia.coletar: devolve os fatos programados dos tipos pedidos."""

    def __init__(self):
        self.chamadas: list = []
        self.fatos: dict = {}
        self.erros: dict = {}
        self.levantar = None

    def __call__(self, amb, tipos, memoria, agora):
        self.chamadas.append(set(tipos))
        if self.levantar is not None:
            raise self.levantar
        return ({t: list(v) for t, v in self.fatos.items() if t in tipos},
                {t: m for t, m in self.erros.items() if t in tipos})


class CerebroFalso:
    def __init__(self, letras=None):
        self.letras = dict(letras or {})
        self.pedidos: list = []

    def perguntar(self, pergunta_id, dado="", alto_impacto=False, avaliando=False):
        self.pedidos.append(pergunta_id)
        letra = self.letras.get(pergunta_id)
        if letra is None:
            return None
        return modelos.Resposta(pergunta_id, letra, (letra, letra) if alto_impacto else (letra,), "m", "modelo", 5)

    def disponivel(self):
        return True, "ok"


class AtenderFalso:
    def __init__(self, texto="feito pelo dono", erro=None):
        self.chamadas: list = []
        self.texto = texto
        self.erro = erro

    def __call__(self, amb, executor, comando, argumentos, origem, foto=None, memoria=None):
        self.chamadas.append((amb, executor, comando, argumentos, origem, foto, memoria))
        if self.erro is not None:
            raise self.erro
        return self.texto


class BaseLaco(Base):
    CONFIG = {"telegram": {"id_dono": DONO, "arquivo_token": ARQUIVO},
              "administradores": {"ips": ["198.51.100.0/24"]},
              "ssh": {"limiar_falhas": 4, "janela_s": 600},
              "vigia": {"hora_diaria": 23}}

    def setUp(self):
        super().setUp()
        for alvo, valor in ((telegram, ("UID_DONO", os.getuid())),):
            p = mock.patch.object(alvo, *valor)
            p.start()
            self.addCleanup(p.stop)
        self.sim.arquivo(fotografia.CAMINHO_BOOT_ID, "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0\n")
        self.coleta = Coleta()
        p = mock.patch.object(fotografia, "coletar", self.coleta)
        p.start()
        self.addCleanup(p.stop)
        self.cerebro = CerebroFalso()
        self.atender = AtenderFalso()
        self.g = laco.Guardiao(self.amb, cerebro=self.cerebro, atender=self.atender)
        self.n = 0

    # -- montagem ------------------------------------------------------------------
    def telegram_ok(self):
        self.transporte.responder("telegram_enviar", {"ok": True, "result": {}})

    def enviadas(self) -> list:
        return [p.dados["text"] for p in self.transporte.pedidos("telegram_enviar")]

    def falhas_ssh(self, ip=IP_ATAQUE, n=4):
        saida = []
        for _ in range(n):
            self.n += 1
            saida.append(self.fato("ssh_falha", chave_=f"{self.n:016x}", ip=ip, usuario=CANARIO))
        return saida

    def processo(self, pid=4242, cmdline=None):
        dados = {"pid": pid, "ppid": 1, "inicio": 1000 + pid, "uid": 1000, "euid": 1000, "usuario": "ana",
                 "exe": "/tmp/x", "exe_apagado": False, "exe_em_memoria": False, "comm": "x",
                 "cmdline": cmdline or f"/tmp/x {CANARIO}", "cwd": "/home/ana", "unidade": None, "cgroup": None,
                 "em_conteiner": False, "fd0": "terminal", "fd1": "terminal", "fd2": "terminal",
                 "thread_de_kernel": False, "cpu_pct": None}
        return self.fato("processo", chave_=f"{pid}-{dados['inicio']}", **dados)

    def programar_processo(self):
        self.coleta.fatos = {"processo": [self.processo()], "conexao_saida": []}

    def proteger(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = tempo.iso(self.agora)
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")

    def registros(self, nome, tipo=None):
        return [r for r in self.diario() if r["registro"] == nome
                and (tipo is None or (r.get("acao") or {}).get("tipo") == tipo)]


class TestCadencias(BaseLaco):
    def test_cadencias(self):
        r = self.g.ciclo()
        self.assertEqual(r["cadencias"], ["rapida", "media", "lenta"])
        self.assertEqual(self.coleta.chamadas[0], set(fotografia.tipos_de(("rapida", "media", "lenta"))))
        self.avancar(10)
        self.assertEqual(self.g.ciclo()["cadencias"], ["rapida"])
        self.assertEqual(self.coleta.chamadas[1], set(fotografia.tipos_de("rapida")))
        self.avancar(50)
        self.assertEqual(self.g.ciclo()["cadencias"], ["rapida", "media"])
        self.assertEqual(self.coleta.chamadas[2], set(fotografia.tipos_de(("rapida", "media"))))
        self.g.ciclo()  # nada devido: nem chama o coletor
        self.assertEqual(len(self.coleta.chamadas), 3)
        proibidos = set(fotografia.tipos_de(("diaria", "noturna")))
        for chamada in self.coleta.chamadas:
            self.assertFalse(chamada & proibidos)
        self.assertTrue(self.g.retrato.coletado("guardiao"))


class TestParado(BaseLaco):
    def test_parado_atende_comandos_sem_coletar(self):
        self.amb.arquivo_parar.touch()
        self.amb.pedidos.deixar("retomar", {}, origem="cli")
        self.telegram_ok()
        r = self.g.ciclo()
        self.assertEqual(r["modo"], "parado")
        self.assertEqual(self.coleta.chamadas, [])
        self.assertEqual([c[2] for c in self.atender.chamadas], ["retomar"])
        self.assertIn("feito pelo dono", self.enviadas())


class TestObservar(BaseLaco):
    def test_forca_bruta_so_faria(self):
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh()}
        r = self.g.ciclo()
        self.assertEqual(len(r["eventos"]), 1)
        self.assertEqual([x[1:] for x in r["acoes"]], [("bloquear_ip", "faria")])
        tipos = [x["registro"] for x in self.g.eventos.ultimos(100)]
        self.assertEqual(tipos, ["evento", "decisao"])
        self.assertTrue(self.registros("faria", "bloquear_ip"))
        self.afirmar_zero_efeitos()


class TestProteger(BaseLaco):
    def setUp(self):
        super().setUp()
        self.proteger()
        self.nft = NftFalso(self.sim)

    def test_bloqueia_uma_vez(self):
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh()}
        r = self.g.ciclo()
        self.assertEqual(r["modo"], "proteger")
        self.assertEqual([x[1:] for x in r["acoes"]], [("bloquear_ip", "feito")])
        self.assertIn(("banidos4", IP_ATAQUE), self.nft.elementos)
        self.avancar(10)
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh()}
        r2 = self.g.ciclo()
        self.assertEqual(r2["acoes"], [])
        self.assertEqual(len(self.registros("feito", "bloquear_ip")), 1)

    def test_ja_valendo_nao_repete(self):
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh()}
        self.g.ciclo()
        evento_dict = self.g.eventos.ultimos(10)[0]["depois"]
        evento = modelos.Evento.de_dict(evento_dict)
        self.assertEqual(self.g.tratar(evento, primeira_vez=False), [])
        self.assertEqual(len(self.registros("feito", "bloquear_ip")), 1)

    def test_admin_negado(self):
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh(ip=IP_ADMIN)}
        r = self.g.ciclo()
        self.assertEqual([x[1:] for x in r["acoes"]], [("bloquear_ip", "negado")])
        negado = self.registros("negado", "bloquear_ip")
        self.assertEqual(negado[0]["motivo"], "admin_protegido")
        self.assertNotIn(("banidos4", IP_ADMIN), self.nft.elementos)

    def test_falha_de_rede_avisa(self):
        self.telegram_ok()
        self.nft.recusar = True
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh()}
        r = self.g.ciclo()
        self.assertEqual([x[1:] for x in r["acoes"]], [("bloquear_ip", "falhou")])
        self.assertTrue(any("Não consegui bloquear" in t for t in self.enviadas()))

    def test_recriar_tabela_grava_memoria(self):
        evento = mock.Mock(id="ev-000000000000")
        acao = modelos.nova_acao("recriar_tabela", {}, {}, "ev-000000000000", "regra", tempo.iso(self.agora))
        decisao = mock.Mock(acoes=(acao,), gravidade_final="alta")
        with mock.patch.object(laco.roteiros, "decidir", return_value=decisao), \
                mock.patch.object(laco.modelos, "para_diario", return_value={}), \
                mock.patch.object(laco.modelos, "do_catalogo", return_value={"acoes": []}), \
                mock.patch.object(laco.politica, "avaliar", return_value=mock.Mock(permitida=True)), \
                mock.patch.object(laco.roteiros, "perguntas_para", return_value=[]), \
                mock.patch.object(self.g.executor, "reaplicar", return_value="feito") as reap:
            self.g._ciclo = {"modo": "proteger", "acoes": [], "perguntas": 0}
            self.g.tratar(evento)
        reap.assert_called_once_with("ev-000000000000")
        self.assertTrue((Path(self.dados) / "memoria.json").exists())

    def test_situacao_refeita_a_cada_acao(self):
        # Regressão (dia simulado): a evidência guardada por coletar_evidencias no MESMO evento tem de
        # valer para o encerrar_processo seguinte (seção 4: a situação é montada a cada ação).
        alvo = {"pid": 4242, "inicio": 5242, "boot_id": "0f1e2d3c4b5a69788796a5b4c3d2e1f0"}
        quando = tempo.iso(self.agora)
        coletar = modelos.nova_acao("coletar_evidencias", alvo, {}, "ev-000000000000", "regra", quando)
        encerrar = modelos.nova_acao("encerrar_processo", alvo, {}, "ev-000000000000", "regra", quando)
        decisao = mock.Mock(acoes=(coletar, encerrar), gravidade_final="critica")
        chave = (4242, 5242, alvo["boot_id"])
        vistas = []

        def avaliar(acao, situacao, _decisao):
            vistas.append((acao.tipo, chave in situacao.evidencias))
            return mock.Mock(permitida=True)

        with mock.patch.object(laco.roteiros, "decidir", return_value=decisao), \
                mock.patch.object(laco.modelos, "para_diario", return_value={}), \
                mock.patch.object(laco.modelos, "do_catalogo", return_value={"acoes": []}), \
                mock.patch.object(laco.politica, "avaliar", side_effect=avaliar), \
                mock.patch.object(laco.roteiros, "perguntas_para", return_value=[]), \
                mock.patch.object(self.g.executor, "evidencias", side_effect=[frozenset(), frozenset({chave})]), \
                mock.patch.object(self.g.executor, "aplicar", return_value="feito"):
            self.g._ciclo = {"modo": "proteger", "acoes": [], "perguntas": 0}
            self.g.tratar(mock.Mock(id="ev-000000000000"))
        self.assertEqual(vistas, [("coletar_evidencias", False), ("encerrar_processo", True)])


class TestAlertas(BaseLaco):
    def test_alerta_e_reenvio(self):
        self.programar_processo()
        self.g.ciclo()  # Telegram fora do ar: fica pendente
        self.assertEqual(len(self.g._correio["pendentes"]), 1)
        tentativas = len(self.enviadas())
        self.telegram_ok()
        self.avancar(60)
        self.g.ciclo()
        textos = self.enviadas()[tentativas:]
        self.assertTrue(any(TITULO_DPR in t for t in textos))
        self.assertEqual(self.g._correio["pendentes"], [])

    def test_alerta_na_hora(self):
        self.telegram_ok()
        self.programar_processo()
        r = self.g.ciclo()
        self.assertIn(("alertar", "feito"), [x[1:] for x in r["acoes"]])
        self.assertEqual(sum(TITULO_DPR in t for t in self.enviadas()), 1)


class TestCerebro(BaseLaco):
    def alertas(self):
        return sum(TITULO_DPR in t for t in self.enviadas())

    def primeiro(self):
        self.telegram_ok()
        self.programar_processo()
        r = self.g.ciclo()
        self.assertEqual(r["perguntas"], 1)
        self.assertEqual(len(self.g.aguardando), 1)
        self.assertEqual(self.alertas(), 1)
        return r

    def test_critico_refaz(self):
        self.cerebro.letras = {"P-01": "C", "P-02": "A"}
        r1 = self.primeiro()
        self.assertTrue(self.g.atender_cerebro())
        self.assertFalse(self.g.atender_cerebro())
        self.avancar(10)
        r2 = self.g.ciclo()
        self.assertEqual(r2["perguntas"], 1)  # P-02
        self.assertTrue(self.g.atender_cerebro())
        self.assertEqual(self.cerebro.pedidos, ["P-01", "P-02"])
        self.avancar(10)
        r3 = self.g.ciclo()
        antigos = {x[0] for x in r1["acoes"]}
        novos = r3["acoes"]
        self.assertTrue(novos)
        self.assertFalse({x[0] for x in novos} & antigos)
        self.assertIn("encerrar_processo", [x[1] for x in novos])
        self.assertEqual(self.alertas(), 2)
        self.assertEqual(self.g.aguardando, {})
        decisoes = [r["depois"] for r in self.g.eventos.ultimos(100) if r["registro"] == "decisao"]
        self.assertEqual(decisoes[-1]["gravidade_final"], "critica")

    def benigno(self, letras):
        self.cerebro.letras = letras
        self.primeiro()
        self.g.atender_cerebro()
        self.avancar(10)
        r = self.g.ciclo()
        self.assertEqual(r["acoes"], [])
        self.assertEqual(self.alertas(), 1)
        self.assertEqual(self.g.aguardando, {})

    def test_benigno(self):
        self.benigno({"P-01": "A"})

    def test_sem_resposta(self):
        self.benigno({})

    def test_espera_abandonada(self):
        self.cerebro.letras = {"P-01": "C"}
        self.primeiro()
        self.avancar(901)
        self.g.ciclo()
        self.assertEqual(self.g.aguardando, {})
        self.g.atender_cerebro()
        self.avancar(10)
        r = self.g.ciclo()
        self.assertEqual(r["acoes"], [])
        self.assertEqual(self.alertas(), 1)

    def test_fila_recusa_nao_guarda(self):
        with mock.patch.object(self.g.fila, "pedir", return_value=False):
            self.programar_processo()
            r = self.g.ciclo()
        self.assertEqual(r["perguntas"], 0)
        self.assertEqual(self.g.aguardando, {})

    def test_resposta_orfa_ignorada(self):
        self.g.fila._prontas.append(("ev-000000000001", "P-01", None))
        self.g.ciclo()
        self.assertEqual(self.g.falhas, {})

    def test_erro_na_resposta(self):
        self.cerebro.letras = {"P-01": "A"}
        self.primeiro()
        self.g.atender_cerebro()
        with mock.patch.object(self.g, "tratar", side_effect=RuntimeError("x")):
            self.avancar(10)
            r = self.g.ciclo()
        self.assertEqual(r["falhas"].get("cerebro"), "RuntimeError")
        self.assertEqual(self.g.aguardando, {})


class TestComandos(BaseLaco):
    def update(self, uid, texto):
        return {"update_id": uid, "message": {"message_id": uid, "from": {"id": DONO},
                                              "chat": {"id": DONO, "type": "private"},
                                              "date": tempo.epoch(self.agora), "text": texto}}

    def programar(self, *atualizacoes):
        self.transporte.responder("telegram_atualizacoes", {"ok": True, "result": list(atualizacoes)}, vezes=1)

    def test_pedido_e_telegram(self):
        self.telegram_ok()
        self.amb.pedidos.deixar("desbloquear", {"ip": "81.2.69.160"}, origem="cli")
        self.programar(self.update(5, "/pausar"))
        self.g.ciclo()
        self.assertEqual(len(self.atender.chamadas), 2)
        tg, cli = self.atender.chamadas
        self.assertEqual(tg[2:5], ("parar", {}, "telegram"))
        self.assertEqual(cli[2:5], ("desbloquear", {"ip": "81.2.69.160"}, "cli"))
        self.assertIs(tg[0], self.amb)
        self.assertIs(tg[1], self.g.executor)
        self.assertIsInstance(tg[5], modelos.Fotografia)
        self.assertIs(tg[6], self.g.memoria)
        self.assertEqual(self.enviadas().count("feito pelo dono"), 2)
        self.assertEqual(self.amb.memoria()["telegram"]["ultimo_id"], 5)

    def test_atender_que_levanta(self):
        self.atender.erro = RuntimeError("segredo do invasor")
        self.amb.pedidos.deixar("retomar", {}, origem="cli")
        r = self.g.ciclo()
        self.assertEqual(r["falhas"], {"comando": "RuntimeError"})
        self.assertEqual(r["ciclo"], 1)

    def test_leituras(self):
        self.telegram_ok()
        self.programar(self.update(1, "/status"), self.update(2, "/ajuda"), self.update(3, "/qualquer"),
                       self.update(4, "/relatorio"))
        self.g.ciclo()
        textos = self.enviadas()
        self.assertTrue(textos[0].startswith("Situação do guardião"))
        self.assertTrue(textos[1].startswith("Comandos que o guardião entende"))
        self.assertTrue(textos[2].startswith("Comandos que o guardião entende"))
        self.assertIn("Resumo diário", textos[3])
        self.assertEqual(self.atender.chamadas, [])

    def test_conflito_uma_vez_por_hora(self):
        self.telegram_ok()
        self.transporte.responder("telegram_atualizacoes", {"ok": False, "description": "Conflict"}, status=409)
        for _ in range(3):
            self.g.ciclo()
            self.avancar(10)
        self.assertEqual(sum("Outro programa" in t for t in self.enviadas()), 1)
        self.avancar(3600)
        self.g.ciclo()
        self.assertEqual(sum("Outro programa" in t for t in self.enviadas()), 2)

    def test_atender_padrao_e_comandos(self):
        g = laco.Guardiao(self.amb, cerebro=self.cerebro)
        falso = mock.Mock(atender=mock.Mock(return_value="ok"))
        with mock.patch.dict("sys.modules", {"guardiao.comandos": falso}), \
                mock.patch("guardiao.comandos", falso, create=True):
            self.amb.pedidos.deixar("retomar", {}, origem="cli")
            g.ciclo()
        falso.atender.assert_called_once()

    def test_registrar_avaliacao_esquece_disponibilidade(self):
        self.cerebro.esquecer = mock.Mock()
        self.amb.pedidos.deixar("retomar", {}, origem="cli")
        self.g.ciclo()
        self.cerebro.esquecer.assert_not_called()
        self.amb.pedidos.deixar("registrar_avaliacao", {}, origem="cli")
        self.g.ciclo()
        self.cerebro.esquecer.assert_called_once_with()


class TestFalhas(BaseLaco):
    def test_produtor_e_detector(self):
        self.coleta.erros = {"processo": "falha interna (OSError)"}

        def quebra(*_a):
            raise ValueError("x")

        with mock.patch.dict(detectores_pkg.DETECTORES, {"DAC-01": quebra}):
            r = self.g.ciclo()
        self.assertEqual(r["falhas"]["coleta:processo"], "falha interna (OSError)")
        self.assertEqual(r["falhas"]["detector:DAC-01"], "ValueError")

    def test_coleta_que_levanta(self):
        self.coleta.levantar = RuntimeError("x")
        r = self.g.ciclo()
        self.assertEqual(r["falhas"]["coleta"], "RuntimeError")
        self.assertEqual(r["ciclo"], 1)

    def test_erro_diario_abre_disjuntor(self):
        from guardiao.estado import ErroDiario
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh()}
        with mock.patch.object(self.g.eventos, "registrar", side_effect=ErroDiario("x")):
            r = self.g.ciclo()
        self.assertEqual(r["falhas"]["decisao"], "ErroDiario")
        self.assertEqual(principal.modo_efetivo(self.amb), "contencao")

    def test_evento_com_defeito(self):
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh()}
        with mock.patch.object(self.g, "tratar", side_effect=KeyError("x")):
            r = self.g.ciclo()
        self.assertEqual(r["falhas"]["decisao"], "KeyError")

    def test_modo_ilegivel(self):
        with mock.patch.object(principal, "modo_efetivo", side_effect=OSError("x")):
            r = self.g.ciclo()
        self.assertEqual(r["modo"], "contencao")
        self.assertEqual(r["falhas"]["modo"], "OSError")

    def test_disjuntor_que_nao_grava(self):
        from guardiao.estado import ErroDiario
        with mock.patch.object(principal, "acionar_disjuntor", side_effect=ErroDiario("x")), \
                mock.patch.object(self.g, "_passo_vigia", side_effect=ErroDiario("x")):
            r = self.g.ciclo()
        self.assertEqual(r["falhas"]["vigia"], "ErroDiario")

    def test_memoria_estragada(self):
        Path(self.dados, "memoria.json").write_text("[1]")
        g = laco.Guardiao(self.amb, cerebro=self.cerebro, atender=self.atender)
        self.assertEqual(set(g.memoria) >= {"vigia", "telegram", "laco"}, True)
        with mock.patch.object(self.amb, "memoria", side_effect=OSError("x")):
            g = laco.Guardiao(self.amb, cerebro=self.cerebro, atender=self.atender)
        self.assertIsInstance(g.memoria["vigia"], dict)


class TestMemoria(BaseLaco):
    def test_gravacao_e_canario(self):
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh(), "processo": [self.processo()], "conexao_saida": []}
        self.g.ciclo()
        arquivo = Path(self.dados) / "memoria.json"
        self.assertFalse(arquivo.exists())
        self.assertTrue(self.g.memoria["vigia"]["anterior"])
        self.avancar(60)
        self.g.ciclo()
        self.assertTrue(arquivo.exists())
        mem = json.loads(arquivo.read_text())
        self.assertNotIn("anterior", mem["vigia"])
        self.assertIn("historico", mem["vigia"])
        self.assertIn("anterior", self.g.memoria["vigia"])  # em RAM continua
        self.g.encerrar()
        achados = [p for p in Path(self.dados).rglob("*") if p.is_file() and CANARIO.encode() in p.read_bytes()]
        self.assertEqual(achados, [])
        self.assertTrue(self.g.eventos.ultimos(10))


class TestNoturna(BaseLaco):
    def gravar(self, quando, fatos):
        Armazem(self.dados, lambda: {"versao": 1}, nome="noturna.json").salvar(
            {"versao": 1, "quando": quando, "fatos": fatos, "erros": {"lynis": "sem lynis", "x": 1, "zz_nada": "m"}})

    def test_juntada_uma_vez(self):
        bom = self.fato("pacote", chave_="openssl")
        self.gravar(tempo.iso(self.agora), {"pacote": [bom.para_dict(), {"tipo": "estragado"}],
                                           "guardiao": [], "nao_existe": [], "suid": "x"})
        with mock.patch.object(self.g.retrato, "juntar", wraps=self.g.retrato.juntar) as juntar:
            self.g.ciclo()
            self.avancar(10)
            self.g.ciclo()
        primeiro, segundo = juntar.call_args_list
        self.assertEqual(len(primeiro.args[0]["pacote"]), 1)
        self.assertEqual(primeiro.args[1], {"lynis": "sem lynis"})
        self.assertNotIn("pacote", segundo.args[0])
        self.assertEqual(self.g.memoria["laco"]["noturna_em"], tempo.iso(self.agora - __import__("datetime").timedelta(seconds=10)))
        self.assertTrue(self.g.retrato.coletado("pacote"))

    def test_estragado(self):
        Path(self.dados, "noturna.json").write_bytes(b"\x00nao e json")
        r = self.g.ciclo()
        self.assertEqual(r["falhas"], {})
        self.assertNotIn("noturna_em", self.g.memoria["laco"])
        self.gravar("ontem", {})
        self.avancar(10)
        self.assertEqual(self.g.ciclo()["falhas"], {})
        with mock.patch.object(self.g._noturna, "carregar", side_effect=OSError("x")):
            self.assertEqual(self.g._noturna_nova(), ({}, {}))
        with mock.patch.object(self.g._noturna, "carregar", return_value=([], "ok")):
            self.assertEqual(self.g._noturna_nova(), ({}, {}))


class TestResumoDiario(BaseLaco):
    CONFIG = {**BaseLaco.CONFIG, "vigia": {"hora_diaria": 6}}

    def test_uma_vez_por_dia(self):
        self.telegram_ok()
        self.g.ciclo()
        conta = lambda: sum("Resumo diário" in t for t in self.enviadas())  # noqa: E731
        self.assertEqual(conta(), 1)
        dados = json.loads((Path(self.dados) / "checklist.json").read_text())
        self.assertTrue(dados["resultados"])
        self.avancar(60)
        self.g.ciclo()
        self.assertEqual(conta(), 1)
        self.avancar(86400 - 60)
        self.g.ciclo()
        self.assertEqual(conta(), 2)
        self.assertTrue(self.g._resultados_guardados())


class TestModo(BaseLaco):
    def test_avisos(self):
        self.telegram_ok()
        self.g.ciclo()
        self.assertFalse(any("modo do guardião mudou" in t for t in self.enviadas()))
        self.amb.arquivo_parar.touch()
        self.avancar(10)
        self.g.ciclo()
        self.assertTrue(any("de observar para parado" in t for t in self.enviadas()))
        principal.retomar(self.amb)
        principal.acionar_disjuntor(self.amb, "motivo de teste")
        self.avancar(10)
        self.g.ciclo()
        self.assertTrue(any("contenção" in t and "motivo de teste" in t for t in self.enviadas()))


class TestStatusPartida(BaseLaco):
    def test_status(self):
        self.coleta.fatos = {"backup": [self.fato("backup", idade_h=2)]}
        self.g.ciclo()
        st = self.g.status()
        self.assertEqual(st["modo"], "observar")
        self.assertEqual(st["backup_idade_s"], 7200)
        self.assertTrue(st["cerebro"])
        self.assertIsNone(st["ultima_acao"])
        self.coleta.fatos = {"ssh_falha": self.falhas_ssh()}
        self.avancar(10)
        self.g.ciclo()
        self.assertIn("faria", self.g.status()["ultima_acao"])
        self.cerebro.disponivel = mock.Mock(side_effect=RuntimeError)
        self.assertFalse(self.g.status()["cerebro"])

    def test_partida(self):
        self.telegram_ok()
        self.g.partida()
        self.assertTrue(self.enviadas()[0].startswith("O guardião começou a vigiar"))

    def test_cerebro_padrao(self):
        g = laco.Guardiao(self.amb)
        self.assertEqual(type(g.cerebro).__name__, "Cerebro")


class PararFalso:
    def __init__(self, watchdogs, limite):
        self.watchdogs = watchdogs
        self.limite = limite
        self._evento = threading.Event()

    def is_set(self):
        if self.limite is not None and len(self.watchdogs()) >= self.limite:
            self._evento.set()
        return self._evento.is_set()

    def wait(self, s):
        return self._evento.wait(0.01)


class TestRodar(BaseLaco):
    def notificacoes(self, notificar):
        return [c.args[0] for c in notificar.call_args_list]

    def test_rodar_tres_ciclos(self):
        with mock.patch.object(laco.sistema, "notificar_systemd") as notificar:
            parar = PararFalso(lambda: [x for x in self.notificacoes(notificar) if x == "WATCHDOG=1"], 3)
            self.assertEqual(self.g.rodar(parar), 0)
        avisos = self.notificacoes(notificar)
        self.assertEqual(avisos[0], "READY=1")
        self.assertEqual(avisos.count("WATCHDOG=1"), 3)
        self.assertTrue((Path(self.dados) / "memoria.json").exists())
        self.assertTrue(self.dormidas)

    def test_trava_ocupada(self):
        with Trava(self.dados), mock.patch.object(laco.sistema, "notificar_systemd") as notificar:
            self.assertEqual(self.g.rodar(PararFalso(lambda: [], 0)), 3)
        notificar.assert_not_called()

    def test_cinco_falhas_saem_com_1(self):
        self.coleta.levantar = RuntimeError("x")
        self.amb.dormir = self.avancar  # o sono anda o relógio: a coleta volta a ser devida
        with mock.patch.object(laco.sistema, "notificar_systemd"), \
                mock.patch.object(self.g, "partida", side_effect=RuntimeError):
            self.assertEqual(self.g.rodar(PararFalso(lambda: [], None)), 1)

    def test_ciclo_que_levanta(self):
        with mock.patch.object(laco.sistema, "notificar_systemd"), \
                mock.patch.object(self.g, "ciclo", side_effect=RuntimeError), \
                mock.patch.object(self.g, "encerrar", side_effect=RuntimeError):
            self.assertEqual(self.g.rodar(PararFalso(lambda: [], None)), 1)

    def test_laco_do_cerebro(self):
        parar = PararFalso(lambda: [], None)
        chamadas = []

        def atender():
            chamadas.append(1)
            if len(chamadas) == 1:
                raise RuntimeError
            if len(chamadas) >= 3:
                parar._evento.set()
            return len(chamadas) == 2

        with mock.patch.object(self.g, "atender_cerebro", side_effect=atender):
            self.g._laco_cerebro(parar)
        self.assertEqual(len(chamadas), 3)


class TestCongeladoPorPrazo(BaseLaco):
    """FAL-01: o laço avisa o dono quando o prazo solta o processo e não congela o mesmo de novo."""

    def setUp(self):
        super().setUp()
        from tests.test_acoes_processos import LETRAS, linha_stat
        self._linha, self._letras = linha_stat, LETRAS
        self.sim.arquivo(fotografia.CAMINHO_BOOT_ID, self.sim.boot_id + "\n")
        self.proteger()
        NftFalso(self.sim)
        self.p = self.sim.processo(4242, inicio=1000 + 4242)
        self.sincronizar()
        self.amb.dormir = lambda s: (self.dormidas.append(s), self.sincronizar())

    def sincronizar(self):
        self.sim.arquivo("/proc/4242/stat", self._linha(4242, self.p.inicio, self._letras[self.p.estado]))

    def test_solta_avisa_e_nao_recongela(self):
        self.telegram_ok()
        self.programar_processo()
        r = self.g.ciclo()
        self.assertIn(("congelar_processo", "feito"), [x[1:] for x in r["acoes"]])
        self.assertEqual(self.p.estado, "parado")
        alertas = sum(TITULO_DPR in t for t in self.enviadas())
        id_congelar = self.registros("feito", "congelar_processo")[0]["acao"]["id"]
        self.coleta.fatos = {"processo": [], "conexao_saida": []}
        self.avancar(3700)
        self.sincronizar()
        r = self.g.ciclo()  # manutenção: o prazo venceu
        self.assertEqual(self.p.estado, "vivo")
        from guardiao.alertas import mensagens
        self.assertIn(mensagens.descongelado_por_prazo(id_congelar, 4242, "desfeito"), self.enviadas())
        congelados = len(self.registros("feito", "congelar_processo"))
        self.programar_processo()  # o detector dispara de novo para o MESMO processo
        self.avancar(10)
        r = self.g.ciclo()
        negados = self.registros("negado", "congelar_processo")
        self.assertIn(("congelar_processo", "negado"), [x[1:] for x in r["acoes"]])
        self.assertEqual(self.p.estado, "vivo")
        self.assertEqual(congelados, 1)
        self.assertIn("ja_liberado", json.dumps(negados[-1], ensure_ascii=False))
        self.assertGreater(sum(TITULO_DPR in t for t in self.enviadas()), alertas)

    def test_prazo_vence_e_evento_volta_no_mesmo_ciclo(self):
        """O conciliar roda antes da decisão: não recongela o processo que o prazo acabou de soltar."""
        self.telegram_ok()
        self.programar_processo()
        self.g.ciclo()
        self.assertEqual(self.p.estado, "parado")
        alertas = sum(TITULO_DPR in t for t in self.enviadas())
        id_congelar = self.registros("feito", "congelar_processo")[0]["acao"]["id"]
        self.avancar(3700)
        self.sincronizar()
        self.programar_processo()  # no MESMO ciclo em que o prazo vence, o detector dispara de novo
        r = self.g.ciclo()
        self.assertEqual(self.p.estado, "vivo")
        self.assertIn(("congelar_processo", "negado"), [x[1:] for x in r["acoes"]])
        self.assertEqual(len(self.registros("feito", "congelar_processo")), 1)
        negados = self.registros("negado", "congelar_processo")
        self.assertIn("ja_liberado", json.dumps(negados[-1], ensure_ascii=False))
        self.assertNotIn("congelar_processo", [i["acao"].get("tipo") for i in self.g.executor.ativas()])
        from guardiao.alertas import mensagens
        self.assertIn(mensagens.descongelado_por_prazo(id_congelar, 4242, "desfeito"), self.enviadas())
        self.assertGreater(sum(TITULO_DPR in t for t in self.enviadas()), alertas)


class TestAvisarSoltos(BaseLaco):
    """Só avisa sucesso, a primeira falha e a desistência; passa tentativa e desistiu."""

    def test_filtra_tentativas(self):
        from guardiao.alertas import mensagens
        avisos = []
        self.g._avisar = lambda texto, urgente=False: avisos.append(texto)
        self.g.executor.soltos_por_prazo = [
            {"id": "a1", "pid": 11, "resultado": "desfeito", "tentativa": 3, "desistiu": False},
            {"id": "a2", "pid": 12, "resultado": "expirado", "tentativa": 2, "desistiu": False},
            {"id": "a3", "pid": 13, "resultado": "falhou", "tentativa": 1, "desistiu": False},
            {"id": "a4", "pid": 14, "resultado": "falhou", "tentativa": 2, "desistiu": False},
            {"id": "a5", "pid": 15, "resultado": "incerto", "tentativa": 4, "desistiu": False},
            {"id": "a6", "pid": 16, "resultado": "falhou", "tentativa": 5, "desistiu": True},
        ]
        self.g._avisar_soltos()
        self.assertEqual(avisos, [
            mensagens.descongelado_por_prazo("a1", 11, "desfeito", 3, False),
            mensagens.descongelado_por_prazo("a2", 12, "expirado", 2, False),
            mensagens.descongelado_por_prazo("a3", 13, "falhou", 1, False),
            mensagens.descongelado_por_prazo("a6", 16, "falhou", 5, True),
        ])
        self.assertIn("desistiu", avisos[-1])

    def test_conciliar_com_defeito_nao_impede_eventos(self):
        self.g._ciclo = {"_novos": [], "eventos": [], "falhas": {}, "acoes": []}
        tratados = []
        self.g.tratar = tratados.append
        self.g._ciclo["_novos"] = [mock.Mock(id="e1", gravidade="alta")]
        with mock.patch.object(self.g.executor, "conciliar", side_effect=RuntimeError):
            self.g._passo_decisao()
        self.assertEqual(len(tratados), 1)
        self.assertEqual(self.g._ciclo["falhas"].get("decisao"), "RuntimeError")


class TestEsperaTrava(BaseLaco):
    """TRA-02: o serviço espera a trava de um comando curto em vez de sair com 3 na hora."""

    def test_trava_solta_durante_a_espera(self):
        outra = Trava(self.dados)
        outra.__enter__()
        chamadas = []

        def dormir(s):
            chamadas.append(s)
            if len(chamadas) == 3:
                outra.__exit__(None, None, None)

        self.amb.dormir = dormir
        parar = threading.Event()
        with mock.patch.object(laco.sistema, "notificar_systemd") as notificar, \
                mock.patch.object(self.g, "partida", side_effect=lambda: parar.set()):
            self.assertEqual(self.g.rodar(parar), 0)
        self.assertEqual(chamadas, [0.5, 0.5, 0.5])
        notificar.assert_any_call("READY=1")

    def test_trava_presa_sempre(self):
        chamadas = []
        self.amb.dormir = chamadas.append
        with Trava(self.dados), mock.patch.object(laco.sistema, "notificar_systemd") as notificar:
            self.assertEqual(self.g.rodar(threading.Event()), 3)
        self.assertEqual(len(chamadas), 120)
        self.assertEqual(laco.ESPERA_TRAVA_S, 60)
        notificar.assert_not_called()


class TestTetoPorHora(BaseLaco):
    """Bater no teto por hora avisa o dono uma vez por hora e por tipo, sem abrir o disjuntor (REDE-02)."""
    CONFIG = {**BaseLaco.CONFIG, "tetos": {"bloqueios_hora": 1}}
    IPS = ("81.2.69.161", "81.2.69.162", "81.2.69.163", "81.2.69.164", "81.2.69.165", "81.2.69.166")

    def setUp(self):
        super().setUp()
        self.proteger()
        self.nft = NftFalso(self.sim)
        self.telegram_ok()

    def estourar(self, ips):
        for ip in ips:
            self.avancar(10)
            self.coleta.fatos = {"ssh_falha": self.falhas_ssh(ip=ip)}
            self.g.ciclo()

    def avisos(self) -> int:
        return sum("Limite por hora atingido" in t for t in self.enviadas())

    def test_avisa_uma_vez_e_segue_protegendo(self):
        self.estourar(self.IPS[:4])
        negados = [r for r in self.registros("negado", "bloquear_ip") if r["motivo"] == "teto_por_hora"]
        self.assertGreaterEqual(len(negados), 2)
        self.assertEqual(principal.modo_efetivo(self.amb), "proteger")
        self.assertEqual(self.avisos(), 1)
        self.assertIn("1 vezes", next(t for t in self.enviadas() if "Limite por hora" in t))
        self.assertIn("bloquear_ip", self.g.memoria["laco"]["tetos_avisados"])
        # outro tipo de ação continua sendo executado
        self.avancar(10)
        self.programar_processo()
        r = self.g.ciclo()
        self.assertIn("feito", [x[2] for x in r["acoes"] if x[1] != "bloquear_ip"])
        # passada mais de uma hora, estourar de novo avisa de novo
        self.avancar(laco.TETO_AVISO_S + 60)
        self.estourar(self.IPS[4:])
        self.assertEqual(self.avisos(), 2)

    def test_memoria_estranha_nao_quebra(self):
        for n, lixo in enumerate(("texto", ["x"], {"bloquear_ip": 5}, {"bloquear_ip": "ontem"})):
            with self.subTest(lixo=lixo):
                self.g.memoria["laco"]["tetos_avisados"] = lixo
                self.estourar([f"81.2.{70 + n}.{i}" for i in (10, 11, 12)])
                self.assertIsInstance(self.g.memoria["laco"]["tetos_avisados"]["bloquear_ip"], str)
        self.assertEqual(principal.modo_efetivo(self.amb), "proteger")

    def test_aviso_no_futuro_nao_cala(self):
        futuro = tempo.iso(self.agora + laco.timedelta(hours=5))
        self.g.memoria["laco"]["tetos_avisados"] = {"bloquear_ip": futuro}
        self.estourar(self.IPS[:3])
        self.assertEqual(self.avisos(), 1)
