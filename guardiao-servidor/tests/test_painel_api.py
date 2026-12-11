"""Testes das rotas do painel (guardiao/painel/api.py), sem rede: fonte falsa e relógio falso."""

from __future__ import annotations

import json
import random
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from guardiao.painel import api as api_mod
from guardiao.painel import autenticacao, contrato, formulario, vitais
from guardiao.painel.api import Api, Pedido
from guardiao.painel.demonstracao import FonteDemonstracao
from guardiao.painel.troca import ErroDeTroca

PORTA = 8787
HOST = f"127.0.0.1:{PORTA}"
ORIGEM = f"http://{HOST}"
SENHA = "senha-boa-do-dono-123"
SEGREDO = "/etc/guardiao/segredo-que-nao-pode-vazar"
INICIO = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
_REGISTRO = autenticacao.criar_registro(SENHA, random.Random(7).randbytes, n=2 ** 14)


class FonteFalsa:
    """Fonte com o instantâneo da demonstração e pedidos guardados em memória."""

    def __init__(self, relogio):
        self.demo = FonteDemonstracao(relogio, random.Random(3).randbytes, semente=11)
        self.com_instantaneo = True
        self.cfg = None
        self.deixados: list = []
        self.resps: dict = {}
        self.falhar_deixar = False
        self.falhar_aviso = False
        self.levantar = False
        self._n = 0

    def instantaneo(self):
        if self.levantar:
            raise RuntimeError(SEGREDO)
        if not self.com_instantaneo:
            return None, None
        return self.demo.instantaneo()

    def config(self):
        return self.cfg

    def deixar(self, comando, argumentos):
        if self.falhar_deixar or (self.falhar_aviso and comando == "aviso_painel"):
            raise ErroDeTroca(SEGREDO)
        self._n += 1
        id_ = f"{self._n:032x}"
        self.deixados.append((id_, comando, argumentos))
        return id_

    def respostas(self, ids):
        return [self.resps[i] for i in ids if i in self.resps]


class BaseApi(unittest.TestCase):
    DEMONSTRACAO = False

    def setUp(self):
        self.t = 1000.0
        self.agora = INICIO
        self.fonte = FonteFalsa(lambda: self.agora)
        self.sessoes = autenticacao.Sessoes(lambda: self.t, random.Random(5).randbytes, inatividade_s=1800)
        self.porteiro = autenticacao.Porteiro(lambda: self.t)
        self.historico = vitais.Historico()
        self.registro = _REGISTRO
        self.api = Api(fonte=self.fonte, sessoes=self.sessoes, porteiro=self.porteiro, historico=self.historico,
                       ler_senha=lambda: self.registro, agora_iso=lambda: "2026-12-11T12:00:00Z", versao="1.1.0",
                       porta=PORTA, demonstracao=self.DEMONSTRACAO, relogio_s=lambda: self.t)
        self.cookie = None
        self.csrf = None

    def avancar(self, s):
        self.t += s
        self.agora += timedelta(seconds=s)

    def pedir(self, metodo, caminho, corpo=None, *, cookie="padrao", csrf="padrao", host=HOST, origem="padrao",
              consulta=None, extras=None):
        cab = {"Host": host}
        if origem == "padrao":
            origem = ORIGEM if metodo == "POST" else None
        if origem is not None:
            cab["Origin"] = origem
        if csrf == "padrao":
            csrf = self.csrf
        if csrf is not None and metodo == "POST":
            cab["X-Guardiao-CSRF"] = csrf
        if host is None:
            del cab["Host"]
        cab.update(extras or {})
        if isinstance(corpo, (dict, list)):
            corpo = json.dumps(corpo).encode("utf-8")
        return self.api.tratar(Pedido(metodo=metodo, caminho=caminho, consulta=consulta or {}, cabecalhos=cab,
                                      corpo=corpo or b"", cookie=self.cookie if cookie == "padrao" else cookie))

    def entrar(self, senha=SENHA):
        r = self.pedir("POST", "/api/entrar", {"senha": senha}, cookie=None)
        self.assertEqual(r.status, 200, r.dados)
        self.cookie, self.csrf = r.cookie, r.dados["csrf"]
        return r

    def ponto(self, seq):
        self.historico.acrescentar({"seq": seq, "t": 1797000000 + seq, "cpu": 1.0, "nucleos": None, "mem": None,
                                    "carga": None, "tarefas": None, "rede": None, "disco": None, "tcp": None})

    def assertErro(self, r, status, erro):
        self.assertEqual(r.status, status, r.dados)
        self.assertEqual(r.dados["erro"], erro)
        self.assertIsInstance(r.dados["mensagem"], str)
        texto = json.dumps(r.dados, ensure_ascii=False)
        self.assertNotIn(SEGREDO, texto)
        self.assertNotIn("Traceback", texto)


class TestRotasFelizes(BaseApi):
    def test_sessao_sem_e_com_entrada(self):
        r = self.pedir("GET", "/api/sessao")
        self.assertEqual(r.dados, {"autenticado": False, "csrf": None, "versao": None, "demonstracao": False,
                                   "senha_definida": True, "sessao_s": 0})
        e = self.entrar()
        self.assertEqual(set(e.dados), {"autenticado", "csrf"})
        self.assertRegex(e.cookie, r"^[0-9a-f]{64}$")
        r = self.pedir("GET", "/api/sessao")
        self.assertTrue(r.dados["autenticado"])
        self.assertEqual(r.dados["csrf"], self.csrf)
        self.assertEqual(r.dados["sessao_s"], 1800)
        self.assertEqual(r.dados["versao"], "1.1.0")

    def test_sair_e_presente(self):
        self.entrar()
        self.avancar(100)
        r = self.pedir("POST", "/api/presente")
        self.assertEqual(r.dados, {"sessao_s": 1800})
        r = self.pedir("POST", "/api/sair")
        self.assertEqual((r.status, r.dados, r.cookie), (200, {"autenticado": False}, ""))
        self.assertErro(self.pedir("GET", "/api/catalogo"), 401, "sem_sessao")

    def test_pulso(self):
        self.entrar()
        for s in range(1, 81):
            self.ponto(s)
        r = self.pedir("GET", "/api/pulso", consulta={"seq": "0"})
        self.assertEqual(set(r.dados), {"agora", "seq", "vitais", "instantaneo", "respostas", "sessao_s"})
        self.assertEqual([p["seq"] for p in r.dados["vitais"]], [80])
        self.assertEqual(set(r.dados["instantaneo"]), {"sequencia", "gerado_em", "idade_s"})
        r = self.pedir("GET", "/api/pulso", consulta={"seq": "10"})
        self.assertEqual(len(r.dados["vitais"]), 60)
        self.assertEqual(r.dados["seq"], 80)
        self.fonte.com_instantaneo = False
        self.assertIsNone(self.pedir("GET", "/api/pulso", consulta={"seq": "79"}).dados["instantaneo"])
        for ruim in ("-1", "x", "1.5", "", "１"):
            self.assertErro(self.pedir("GET", "/api/pulso", consulta={"seq": ruim}), 400, "pedido_invalido")

    def test_instantaneo_etag_304_e_sem(self):
        self.entrar()
        r = self.pedir("GET", "/api/instantaneo")
        self.assertEqual(r.status, 200)
        self.assertEqual(contrato.conferir_instantaneo(r.dados), [])
        self.assertEqual(r.etag, '"%d"' % r.dados["sequencia"])
        r2 = self.pedir("GET", "/api/instantaneo", extras={"If-None-Match": r.etag})
        self.assertEqual((r2.status, r2.nao_mudou), (304, True))
        r3 = self.pedir("GET", "/api/instantaneo", extras={"If-None-Match": '"1"'})
        self.assertEqual(r3.status, 200)
        self.fonte.com_instantaneo = False
        self.assertErro(self.pedir("GET", "/api/instantaneo"), 503, "sem_instantaneo")

    def test_vitais(self):
        self.entrar()
        self.ponto(1)
        r = self.pedir("GET", "/api/vitais", consulta={"janela": "15min"})
        self.assertEqual(set(r.dados), {"janela", "passo_s", "pontos"})
        self.assertEqual(self.pedir("GET", "/api/vitais", consulta={"janela": "24h"}).dados["passo_s"], 60)
        for ruim in ({"janela": "1h"}, {}):
            self.assertErro(self.pedir("GET", "/api/vitais", consulta=ruim), 400, "pedido_invalido")

    def test_catalogo(self):
        self.entrar()
        r = self.pedir("GET", "/api/catalogo")
        d = r.dados
        self.assertEqual(set(d), {"versao", "detectores", "grupos_de_detectores", "verificacoes", "categorias",
                                  "acoes", "fatos", "cadencias", "comandos", "formulario", "conversa"})
        self.assertEqual(set(d["detectores"]["DAC-01"]), {"titulo", "grupo", "gravidade", "resposta"})
        self.assertEqual(set(d["verificacoes"]["SSH-01"]),
                         {"titulo", "categoria", "gravidade", "motivo", "passos", "aviso"})
        self.assertTrue(d["verificacoes"]["SSH-01"]["passos"])
        self.assertEqual(set(d["acoes"]["bloquear_ip"]), {"titulo", "classe", "reversivel", "desfaz"})
        self.assertEqual(set(d["fatos"]["escuta"]), {"descricao", "natureza", "cadencia", "campos"})
        self.assertEqual(d["comandos"]["desbloquear"], {"titulo": "Desbloquear um IP", "confirmacao": True,
                                                        "argumentos": {"ip": "ip"}})
        self.assertFalse(d["comandos"]["retomar"]["confirmacao"])
        for interno in contrato.COMANDOS_INTERNOS:
            self.assertNotIn(interno, d["comandos"])
        self.assertIn("secoes", d["formulario"])
        self.assertEqual(set(d["conversa"]), {"ligada", "sugestoes"})
        json.dumps(d)
        self.assertIs(self.pedir("GET", "/api/catalogo").dados, d)  # montado uma vez

    def test_comando_e_respostas(self):
        self.entrar()
        r = self.pedir("POST", "/api/comando", {"comando": "desbloquear", "argumentos": {"ip": "203.0.113.9"}})
        self.assertEqual(set(r.dados), {"id"})
        id_ = r.dados["id"]
        self.assertEqual(self.fonte.deixados[-1][1:], ("desbloquear", {"ip": "203.0.113.9"}))
        espera = {"id": id_, "comando": "desbloquear", "quando": "2026-12-11T12:00:00Z",
                  "estado": "aguardando_confirmacao", "texto": "Pedido guardado."}
        self.fonte.resps[id_] = espera
        for _ in range(3):  # repetida a cada pulso
            self.assertEqual(self.pedir("GET", "/api/pulso", consulta={"seq": "0"}).dados["respostas"], [espera])
        final = dict(espera, estado="atendido", texto="feito")
        self.fonte.resps[id_] = final
        self.assertEqual(self.pedir("GET", "/api/pulso", consulta={"seq": "0"}).dados["respostas"], [final])
        self.assertEqual(self.pedir("GET", "/api/pulso", consulta={"seq": "0"}).dados["respostas"], [])

    def test_no_maximo_50_ids_por_sessao(self):
        self.entrar()
        ids = []
        for _ in range(55):
            self.avancar(0.1)
            ids.append(self.pedir("POST", "/api/comando", {"comando": "retomar", "argumentos": {}}).dados["id"])
        for i in ids:
            self.fonte.resps[i] = {"id": i, "comando": "retomar", "quando": "2026-12-11T12:00:00Z",
                                   "estado": "atendido", "texto": "ok"}
        entregues = [x["id"] for x in self.pedir("GET", "/api/pulso", consulta={"seq": "0"}).dados["respostas"]]
        self.assertEqual(entregues, ids[5:])

    def test_comando_sem_argumentos_e_erro_de_troca(self):
        self.entrar()
        self.assertEqual(self.pedir("POST", "/api/comando", {"comando": "testar_alerta"}).status, 200)
        self.fonte.falhar_deixar = True
        r = self.pedir("POST", "/api/comando", {"comando": "retomar", "argumentos": {}})
        self.assertErro(r, 503, "sem_instantaneo")
        self.assertEqual(r.dados["mensagem"], "não consegui falar com o Guardião")

    def test_config_conferir_e_aplicar(self):
        self.entrar()
        r = self.pedir("POST", "/api/config/conferir", {"mudancas": {"ssh.limiar_falhas": 10}})
        self.assertEqual(r.status, 200, r.dados)
        self.assertEqual(set(r.dados), {"ok", "problemas", "diferencas", "base_sha"})
        self.assertTrue(r.dados["ok"])
        base = r.dados["base_sha"]
        velho = self.pedir("POST", "/api/config/aplicar", {"mudancas": {"ssh.limiar_falhas": 10}, "base_sha": "0" * 64})
        self.assertErro(velho, 409, "config_mudou")
        ruim = self.pedir("POST", "/api/config/aplicar", {"mudancas": {"ssh.limiar_falhas": "x"}, "base_sha": base})
        self.assertErro(ruim, 400, "pedido_invalido")
        ok = self.pedir("POST", "/api/config/aplicar", {"mudancas": {"ssh.limiar_falhas": 10}, "base_sha": base})
        self.assertEqual(set(ok.dados), {"id"})
        _, comando, argumentos = self.fonte.deixados[-1]
        self.assertEqual(comando, "config_aplicar")
        self.assertEqual(argumentos["base_sha"], base)
        self.assertEqual(argumentos["config"]["ssh"]["limiar_falhas"], 10)
        self.assertEqual(formulario.sha(self.fonte.demo.config()["config"]), base)

    def test_config_pelo_config_publicado_e_sem_nada(self):
        self.entrar()
        self.fonte.com_instantaneo = False
        self.assertErro(self.pedir("POST", "/api/config/conferir", {"mudancas": {}}), 503, "sem_instantaneo")
        self.fonte.cfg = self.fonte.demo.config()
        r = self.pedir("POST", "/api/config/conferir", {"mudancas": {"ssh.limiar_falhas": 10}})
        self.assertTrue(r.dados["ok"])
        for ruim in ({"mudancas": []}, {"x": 1}, {"mudancas": {}, "outra": 1}):
            self.assertErro(self.pedir("POST", "/api/config/conferir", ruim), 400, "pedido_invalido")
        for ruim in ({"mudancas": {}}, {"mudancas": {}, "base_sha": 1}):
            self.assertErro(self.pedir("POST", "/api/config/aplicar", ruim), 400, "pedido_invalido")


class TestConversa(BaseApi):
    def setUp(self):
        super().setUp()
        self.entrar()

    def test_resposta_e_explicacao(self):
        r = self.pedir("POST", "/api/conversa", {"mensagem": "quais portas estão abertas?"})
        self.assertEqual(set(r.dados), {"id", "resposta", "explicacao"})
        self.assertEqual(set(r.dados["resposta"]),
                         {"intencao", "titulo", "linhas", "tabela", "acao_proposta", "opcoes", "sugestoes"})
        self.assertEqual(r.dados["explicacao"], {"estado": "pendente"})
        id_ = r.dados["id"]
        self.assertEqual(self.fonte.deixados[-1][1], "explicar")
        caminho = "/api/conversa/" + id_
        self.assertEqual(self.pedir("GET", caminho).dados, {"estado": "pendente", "texto": None})
        self.fonte.resps[id_] = {"id": id_, "comando": "explicar", "quando": "2026-12-11T12:00:00Z",
                                 "estado": "atendido", "texto": "Explicação."}
        self.assertEqual(self.pedir("GET", caminho).dados, {"estado": "pronta", "texto": "Explicação."})
        self.fonte.resps[id_]["estado"] = "recusado"
        self.assertEqual(self.pedir("GET", caminho).dados, {"estado": "falhou", "texto": None})
        self.fonte.resps[id_]["estado"] = "aguardando_confirmacao"
        self.assertEqual(self.pedir("GET", caminho).dados["estado"], "pendente")

    def test_explicacao_falha_por_tempo(self):
        id_ = self.pedir("POST", "/api/conversa", {"mensagem": "quais portas estão abertas?"}).dados["id"]
        self.avancar(149)
        self.assertEqual(self.pedir("GET", "/api/conversa/" + id_).dados["estado"], "pendente")
        self.avancar(2)
        self.assertEqual(self.pedir("GET", "/api/conversa/" + id_).dados["estado"], "falhou")

    def test_id_de_outra_sessao_e_desconhecido(self):
        id_ = self.pedir("POST", "/api/conversa", {"mensagem": "quais portas estão abertas?"}).dados["id"]
        self.entrar()  # outra sessão
        self.assertErro(self.pedir("GET", "/api/conversa/" + id_), 404, "nao_encontrado")
        self.assertErro(self.pedir("GET", "/api/conversa/" + "f" * 32), 404, "nao_encontrado")
        self.assertErro(self.pedir("GET", "/api/conversa/../x"), 404, "nao_encontrado")

    def test_sem_explicacao(self):
        r = self.pedir("POST", "/api/conversa", {"mensagem": "o que você sabe fazer?"})
        self.assertEqual((r.dados["id"], r.dados["explicacao"]["estado"]), (None, "indisponivel"))
        self.fonte.falhar_deixar = True
        r = self.pedir("POST", "/api/conversa", {"mensagem": "quais portas estão abertas?"})
        self.assertEqual((r.dados["id"], r.dados["explicacao"]["estado"]), (None, "indisponivel"))
        self.api.configurar({"conversa": {"ligada": True, "explicar": False}})
        r = self.pedir("POST", "/api/conversa", {"mensagem": "quais portas estão abertas?"})
        self.assertEqual((r.dados["id"], r.dados["explicacao"]["estado"]), (None, "desligada"))

    def test_sem_instantaneo(self):
        self.fonte.com_instantaneo = False
        r = self.pedir("POST", "/api/conversa", {"mensagem": "quais portas estão abertas?"})
        self.assertEqual(r.status, 200)

    def test_mensagem_com_controle_ou_substituto(self):
        for ruim in ("oi\u0000tudo", "\ud800 portas", "a\x1bb", "a\x7fb", "linha\rnova"):
            corpo = json.dumps({"mensagem": ruim}).encode("utf-8")
            self.assertErro(self.pedir("POST", "/api/conversa", corpo), 400, "pedido_invalido")
        for boa in ("Como estão as portas? 🔒", "linha um\nlinha\tdois"):
            self.assertEqual(self.pedir("POST", "/api/conversa", {"mensagem": boa}).status, 200, boa)

    def test_desligada_e_mensagem_ruim(self):
        for ruim in ({"mensagem": ""}, {"mensagem": "x" * 501}, {"mensagem": 3}, {"outra": "a"}):
            self.assertErro(self.pedir("POST", "/api/conversa", ruim), 400, "pedido_invalido")
        self.api.configurar({"conversa": {"ligada": False, "explicar": True}})
        r = self.pedir("POST", "/api/conversa", {"mensagem": "oi"})
        self.assertErro(r, 403, "comando_interno")
        self.assertEqual(r.dados["mensagem"], "a conversa está desligada")
        self.assertFalse(self.pedir("GET", "/api/catalogo").dados["conversa"]["ligada"])


class TestEntrada(BaseApi):
    def test_senha_errada_espera_crescente_e_trava(self):
        esperas = []
        for n in range(5):
            r = self.pedir("POST", "/api/entrar", {"senha": "errada-errada"}, cookie=None)
            self.assertErro(r, 401, "senha_errada")
            esperas.append(r.dados["espere_s"])
            if n < 4:
                self.assertFalse([d for d in self.fonte.deixados if d[1] == "aviso_painel"])
            self.avancar(r.dados["espere_s"])
        self.assertEqual(esperas, [1, 2, 4, 8, 16])
        self.assertEqual([d[1:] for d in self.fonte.deixados], [("aviso_painel", {"tipo": "trava"})])
        self.avancar(16)
        r = self.entrar()
        self.assertEqual(self.fonte.deixados[-1][1:], ("aviso_painel", {"tipo": "entrada"}))
        self.assertEqual(self.porteiro.espera(), 0.0)

    def test_tentativa_antes_da_hora_nao_avalia(self):
        self.pedir("POST", "/api/entrar", {"senha": "errada-errada"}, cookie=None)
        chamadas = []
        self.registro = dict(_REGISTRO)
        original = api_mod.conferir_senha
        api_mod.conferir_senha = lambda *a: chamadas.append(a) or original(*a)
        self.addCleanup(setattr, api_mod, "conferir_senha", original)
        r = self.pedir("POST", "/api/entrar", {"senha": SENHA}, cookie=None)
        self.assertErro(r, 423, "entrada_travada")
        self.assertEqual(r.dados["espere_s"], 1)
        self.assertEqual(chamadas, [])
        self.assertIsNone(r.cookie)

    def _conferir_lento(self, chamadas, comecou=None, soltar=None):
        original = api_mod.conferir_senha

        def lento(registro, senha):
            chamadas.append(senha)
            if comecou is not None:
                comecou.set()
                soltar.wait(5)
            else:
                time.sleep(0.2)
            return original(registro, senha)
        return lento

    def test_uma_senha_avaliada_por_vez(self):
        chamadas, respostas = [], []
        barreira = threading.Barrier(20)

        def tentar():
            barreira.wait(5)
            respostas.append(self.pedir("POST", "/api/entrar", {"senha": "errada-errada"}, cookie=None))

        with mock.patch.object(api_mod, "conferir_senha", self._conferir_lento(chamadas)):
            threads = [threading.Thread(target=tentar) for _ in range(20)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(10)
        self.assertEqual(len(chamadas), 1)
        self.assertEqual(sorted(r.status for r in respostas), [401] + [423] * 19)
        for r in respostas:
            self.assertGreaterEqual(r.dados["espere_s"], 1)
            self.assertIsNone(r.cookie)
        # a sequência normal de espera continua: 1, 2, 4
        esperas = [next(r for r in respostas if r.status == 401).dados["espere_s"]]
        for _ in range(2):
            self.avancar(esperas[-1])
            r = self.pedir("POST", "/api/entrar", {"senha": "errada-errada"}, cookie=None)
            self.assertErro(r, 401, "senha_errada")
            esperas.append(r.dados["espere_s"])
        self.assertEqual(esperas, [1, 2, 4])

    def test_senha_certa_durante_avaliacao_de_outra_recebe_423(self):
        chamadas, comecou, soltar = [], threading.Event(), threading.Event()
        resultado = []
        with mock.patch.object(api_mod, "conferir_senha", self._conferir_lento(chamadas, comecou, soltar)):
            t = threading.Thread(target=lambda: resultado.append(
                self.pedir("POST", "/api/entrar", {"senha": "errada-errada"}, cookie=None)))
            t.start()
            self.assertTrue(comecou.wait(5))
            r = self.pedir("POST", "/api/entrar", {"senha": SENHA}, cookie=None)
            soltar.set()
            t.join(10)
        self.assertErro(r, 423, "entrada_travada")
        self.assertEqual(r.dados["espere_s"], 1)
        self.assertIsNone(r.cookie)
        self.assertEqual(chamadas, ["errada-errada"])
        self.assertEqual(resultado[0].status, 401)
        self.assertEqual(self.sessoes.restante(None), 0)

    def test_aviso_que_falha_nao_derruba(self):
        self.fonte.falhar_aviso = True
        self.entrar()

    def test_sem_senha_definida(self):
        self.registro = None
        self.assertErro(self.pedir("POST", "/api/entrar", {"senha": SENHA}, cookie=None), 503, "senha_nao_definida")
        self.assertFalse(self.pedir("GET", "/api/sessao").dados["senha_definida"])

    def test_corpo_ruim(self):
        for corpo in (b"{", b"[]", b'["senha"]', b"\xff\xfe", b'{"senha": 1}', b'{"senha": "a", "b": 1}',
                      json.dumps({"senha": "a" * 257}).encode()):
            self.assertErro(self.pedir("POST", "/api/entrar", corpo, cookie=None), 400, "pedido_invalido")


class TestDemonstracao(BaseApi):
    DEMONSTRACAO = True

    def test_aceita_demonstracao_sem_aviso(self):
        self.registro = None
        self.assertTrue(self.pedir("GET", "/api/sessao").dados["senha_definida"])
        self.assertErro(self.pedir("POST", "/api/entrar", {"senha": SENHA}, cookie=None), 401, "senha_errada")
        self.avancar(2)
        self.entrar(contrato.SENHA_DEMONSTRACAO)
        self.assertEqual(self.fonte.deixados, [])
        self.assertTrue(self.pedir("GET", "/api/sessao").dados["demonstracao"])


class TestSeguranca(BaseApi):
    GETS = ("/api/pulso", "/api/instantaneo", "/api/vitais", "/api/catalogo", "/api/conversa/" + "a" * 32)
    POSTS = ("/api/sair", "/api/presente", "/api/comando", "/api/config/conferir", "/api/config/aplicar",
             "/api/conversa")

    def test_sem_cookie_401(self):
        self.entrar()
        for caminho in self.GETS:
            self.assertErro(self.pedir("GET", caminho, cookie=None), 401, "sem_sessao")
        for caminho in self.POSTS:
            self.assertErro(self.pedir("POST", caminho, {}, cookie=None), 401, "sem_sessao")
            self.assertErro(self.pedir("POST", caminho, {}, cookie="0" * 64), 401, "sem_sessao")

    def test_sem_csrf_e_sem_origem_403(self):
        self.entrar()
        for caminho in self.POSTS:
            self.assertErro(self.pedir("POST", caminho, {}, csrf=None), 403, "csrf")
            self.assertErro(self.pedir("POST", caminho, {}, csrf="0" * 64), 403, "csrf")
        for caminho in self.POSTS + ("/api/entrar",):
            self.assertErro(self.pedir("POST", caminho, {}, origem=None), 403, "origem")
            self.assertErro(self.pedir("POST", caminho, {}, origem="http://evil.com"), 403, "origem")
            self.assertErro(self.pedir("POST", caminho, {}, origem="http://127.0.0.1:9999"), 403, "origem")
        self.assertEqual(self.fonte.deixados[-1][1:], ("aviso_painel", {"tipo": "entrada"}))
        self.assertEqual(len(self.fonte.deixados), 1)

    def test_host(self):
        # Nome de fora, IP de fora, nome parecido e porta impossível: recusados (barra a troca de DNS).
        for host in ("evil.com", "", None, "painel.exemplo.com", "10.0.0.5:8787", "127.0.0.1.evil.com", "localhost.evil.com",
                     "evil.com:8787", "127.0.0.2:8787", "localhost:0", "localhost:99999", "localhost:abc", "localhost:",
                     "[::1]:8787", "127.0.0.1:8787@evil.com", "x" * 400):
            self.assertErro(self.pedir("GET", "/api/sessao", host=host), 421, "host")
        # localhost e 127.0.0.1 valem com qualquer porta: o túnel pode usar outra porta no computador do dono.
        for host in (HOST, f"localhost:{PORTA}", f"LOCALHOST:{PORTA}", "localhost:8790", "127.0.0.1:9999", "localhost",
                     "127.0.0.1"):
            self.assertEqual(self.pedir("GET", "/api/sessao", host=host).status, 200, host)
        self.api.configurar({"nomes": ["painel.exemplo.com"]})
        for host in ("painel.exemplo.com", "Painel.Exemplo.com:443", f"painel.exemplo.com:{PORTA}"):
            self.assertEqual(self.pedir("GET", "/api/sessao", host=host).status, 200)
        r = self.pedir("POST", "/api/entrar", {"senha": SENHA}, cookie=None, host="painel.exemplo.com",
                       origem="https://painel.exemplo.com")
        self.assertEqual(r.status, 200)

    def test_metodo_e_rota(self):
        self.entrar()
        self.assertErro(self.pedir("PUT", "/api/sessao"), 405, "metodo")
        self.assertErro(self.pedir("DELETE", "/api/nada"), 405, "metodo")
        self.assertErro(self.pedir("POST", "/api/sessao", {}), 405, "metodo")
        self.assertErro(self.pedir("GET", "/api/entrar"), 405, "metodo")
        self.assertErro(self.pedir("GET", "/api/comando"), 405, "metodo")
        self.assertErro(self.pedir("GET", "/api/nada"), 404, "nao_encontrado")
        self.assertErro(self.pedir("GET", "/api/"), 404, "nao_encontrado")

    def test_automaticas_nao_renovam_e_presente_renova(self):
        self.entrar()
        self.ponto(1)
        for _ in range(29):
            self.avancar(60)
            self.assertEqual(self.pedir("GET", "/api/pulso", consulta={"seq": "0"}).status, 200)
            self.assertEqual(self.pedir("GET", "/api/instantaneo").status, 200)
            self.assertEqual(self.pedir("GET", "/api/vitais", consulta={"janela": "15min"}).status, 200)
        self.avancar(60)
        self.assertErro(self.pedir("GET", "/api/pulso", consulta={"seq": "0"}), 401, "sem_sessao")

        self.entrar()
        for _ in range(40):
            self.avancar(60)
            self.assertEqual(self.pedir("POST", "/api/presente").status, 200)
        self.assertEqual(self.pedir("GET", "/api/catalogo").status, 200)

    def test_sessao_min_do_config(self):
        self.api.configurar({"sessao_min": 5, "https": True, "nomes": "nao-e-lista"})
        self.assertTrue(self.api.https)
        self.entrar()
        self.assertEqual(self.pedir("GET", "/api/sessao").dados["sessao_s"], 300)
        self.api.configurar(None)  # ignorado

    def test_limite_por_segundo(self):
        self.entrar()
        codigos = [self.pedir("GET", "/api/vitais", consulta={"janela": "15min"}).status for _ in range(21)]
        self.assertEqual(codigos[:20], [200] * 20)
        self.assertEqual(codigos[20], 429)
        self.assertErro(self.pedir("GET", "/api/catalogo"), 429, "devagar")

    def test_comandos_internos_e_desconhecidos(self):
        self.entrar()
        for comando in contrato.COMANDOS_INTERNOS + ("config_aplicar", "ensaio", "confirmar", "x" * 300):
            r = self.pedir("POST", "/api/comando", {"comando": comando, "argumentos": {}})
            self.assertErro(r, 403, "comando_interno")
            self.avancar(0.1)
        self.assertEqual([d for d in self.fonte.deixados if d[1] != "aviso_painel"], [])

    def test_argumentos_fora_da_forma(self):
        self.entrar()
        casos = [
            ("modo", {"modo": "contencao"}), ("modo", {}), ("modo", {"modo": "observar", "x": 1}),
            ("desbloquear", {"ip": ""}), ("desbloquear", {"ip": "1" * 46}), ("desbloquear", {"ip": 5}),
            ("isolar", {"minutos": 0}), ("isolar", {"minutos": 61}), ("isolar", {"minutos": True}),
            ("isolar", {"minutos": "5"}), ("desfazer", {"id": "ac-123"}), ("desfazer", {"id": "AC-0123456789ab"}),
            ("encerrar", {"id": "ac-0123456789abc"}), ("encerrar", {}), ("retomar", {"x": 1}),
            ("parar", []), ("aprovar_base", "x"),
        ]
        for comando, argumentos in casos:
            with self.subTest(comando=comando, argumentos=argumentos):
                self.avancar(0.1)
                r = self.pedir("POST", "/api/comando", {"comando": comando, "argumentos": argumentos})
                self.assertErro(r, 400, "pedido_invalido")
        bons = [("modo", {"modo": "proteger"}), ("isolar", {"minutos": 60}), ("desfazer", {"id": "ac-0123456789ab"}),
                ("encerrar", {"id": "ac-0123456789ab"}), ("soltar_tudo", {})]
        for comando, argumentos in bons:
            self.avancar(0.1)
            self.assertEqual(self.pedir("POST", "/api/comando", {"comando": comando, "argumentos": argumentos})
                             .status, 200)
        for corpo in (b"{", b"[]", b"\xff", b'{"comando": 1}', b'{"comando": "retomar", "x": 1}'):
            self.avancar(0.1)
            self.assertErro(self.pedir("POST", "/api/comando", corpo), 400, "pedido_invalido")

    def test_numero_nao_finito_e_aninhamento_viram_400(self):
        self.entrar()
        ruins = [b"Infinity", b"-Infinity", b"NaN", b"1e400", b"-1e400"]
        for numero in ruins:
            casos = [("/api/comando", b'{"comando": "isolar", "argumentos": {"minutos": ' + numero + b"}}"),
                     ("/api/config/conferir", b'{"mudancas": {"ssh.limiar_falhas": ' + numero + b"}}"),
                     ("/api/conversa", b'{"mensagem": "oi", "x": ' + numero + b"}")]
            for rota, corpo in casos:
                self.assertErro(self.pedir("POST", rota, corpo), 400, "pedido_invalido")
        fundo = b"[" * 100000 + b"]" * 100000
        for rota, chave in (("/api/comando", b"comando"), ("/api/config/conferir", b"mudancas"),
                            ("/api/conversa", b"mensagem")):
            self.assertErro(self.pedir("POST", rota, b'{"' + chave + b'": ' + fundo + b"}"), 400, "pedido_invalido")
        r = self.pedir("POST", "/api/config/conferir", {"mudancas": {"ssh.limiar_falhas": 10.5}})
        self.assertEqual(r.status, 200)

    def test_ip_de_desbloquear_tem_de_ser_ip(self):
        self.entrar()
        for ruim in ("1.2.3.4; rm -rf /", "nao-e-ip", "1.2.3.4/24", "999.1.1.1"):
            r = self.pedir("POST", "/api/comando", {"comando": "desbloquear", "argumentos": {"ip": ruim}})
            self.assertErro(r, 400, "pedido_invalido")
        for bom in ("2001:db8::1", "203.0.113.9"):
            r = self.pedir("POST", "/api/comando", {"comando": "desbloquear", "argumentos": {"ip": bom}})
            self.assertEqual(r.status, 200, bom)

    def test_excecao_vira_500_sem_detalhe(self):
        self.entrar()
        self.fonte.levantar = True
        for metodo, caminho, corpo in (("GET", "/api/instantaneo", None), ("GET", "/api/pulso", None),
                                       ("POST", "/api/conversa", {"mensagem": "oi"}),
                                       ("POST", "/api/config/conferir", {"mudancas": {}})):
            self.avancar(0.1)
            self.assertErro(self.pedir(metodo, caminho, corpo), 500, "erro_interno")

    def test_nenhum_erro_vaza_texto_de_excecao(self):
        self.entrar()
        self.fonte.falhar_deixar = True
        r = self.pedir("POST", "/api/comando", {"comando": "retomar", "argumentos": {}})
        self.assertErro(r, 503, "sem_instantaneo")
        self.api.historico = None  # quebra o pulso
        self.assertErro(self.pedir("GET", "/api/pulso"), 500, "erro_interno")


if __name__ == "__main__":
    unittest.main()
