"""A conversa do painel: catálogo, escolha da intenção, respostas e pedido de explicação."""

from __future__ import annotations

import copy
import json
import re
import unittest
from pathlib import Path

from guardiao.painel import contrato, conversa

EXEMPLO = Path(__file__).resolve().parent / "amostras" / "painel" / "instantaneo.exemplo.json"
AGORA = "2026-12-11T12:00:11Z"
HOSTIL = "<img src=x onerror=alert(1)>"
CONTROLE = re.compile(r"[\x00-\x1f\x7f]")
CHAVES = {"intencao", "titulo", "linhas", "tabela", "acao_proposta", "opcoes", "sugestoes"}

# A tabela da seção 7 de docs/painel.md, intenção por intenção.
OBRIGATORIAS = {
    "Estado": ["tudo_bem", "modo_atual", "falta_proteger", "guardiao_funcionando", "ia_funcionando"],
    "Acontecimentos": ["aconteceu_hoje", "tentativas_invasao", "eventos_graves", "ultimo_evento", "o_que_fez"],
    "Bloqueios": ["ips_bloqueados", "por_que_bloqueou", "desbloquear_ip", "em_vigor"],
    "Rede": ["portas_abertas", "portas_publicas", "conexoes_saida", "firewall"],
    "Acessos": ["quem_entrou", "logins_falhos", "sessoes_abertas", "chaves_ssh", "usuarios"],
    "Processos": ["processos_suspeitos", "congelados", "servidor_lento"],
    "Persistência": ["agendamentos", "mudancas_base"],
    "Sites e serviços": ["site_no_ar", "conteineres", "bancos", "certificados"],
    "Manutenção": ["atualizacoes", "backup", "disco", "o_que_corrigir", "como_corrigir"],
    "Ações": ["parar", "retomar", "mudar_modo", "soltar_tudo", "isolar", "testar_alerta", "rodar_checklist",
              "propor_base", "aprovar_base"],
    "Ajuda": ["ajuda"],
    "IA no servidor": ["ia_no_servidor"],
}
GLOSSARIO = ["linha_de_base", "modo_observar", "modo_proteger", "disjuntor", "quarentena", "ensaio"]
REVISAO = {
    "está tudo bem?": "tudo_bem",
    "alguém tentou invadir hoje?": "tentativas_invasao",
    "quais IPs foram bloqueados?": "ips_bloqueados",
    "por que bloqueou o IP 192.0.2.200?": "por_que_bloqueou",
    "desbloqueia meu IP 203.0.113.9": "desbloquear_ip",
    "o site está fora?": "site_no_ar",
    "tem atualização pendente?": "atualizacoes",
    "o backup rodou?": "backup",
    "por que o servidor está lento?": "servidor_lento",
    "o que eu preciso corrigir?": "o_que_corrigir",
}
VITAIS = {"pontos": 120, "cpu_agora": 97.0, "cpu_1min": 95.2, "cpu_5min": 80.0, "mem_usada_pct": 91.3,
          "swap_usada_kb": 204800, "carga": [3.1, 2.5, 1.9], "tarefas": 412, "rx_bps_1min": 100.0,
          "tx_bps_1min": 50.0, "tcp_estabelecidas": 12, "entrando_s_1min": 1.0}


def exemplo() -> dict:
    return json.loads(EXEMPLO.read_text(encoding="utf-8"))


def vazio() -> dict:
    """Um instantâneo mínimo válido: listas e dicionários vazios."""
    d = exemplo()
    d["guardiao"]["falta_para_proteger"] = []
    d["guardiao"]["ciclo"]["falhas"] = {}
    d["cerebro"]["liberadas"] = []
    d["cerebro"]["contas"] = {}
    d["contagens"] = {"eventos_24h": {}, "acoes_24h": {}, "valendo": 0, "bloqueios": 0, "aguardando_cerebro": 0}
    for chave in ("eventos", "acoes", "valendo", "pendencias"):
        d[chave] = []
    d["fatos"] = {}
    d["erros_de_coleta"] = {}
    d["series"]["dados"] = {nome: [] for nome in contrato.SERIES}
    d["checklist"] = {"quando": None, "resumo": {}, "resultados": []}
    d["base"] = {"aprovada_em": None, "contagem": {}, "diferencas": None}
    d["noturna"] = {"quando": None, "erros": {}}
    return d


def textos(resposta) -> list:
    """Todas as strings de uma resposta."""
    saida = []

    def andar(v):
        if isinstance(v, str):
            saida.append(v)
        elif isinstance(v, dict):
            for k, x in v.items():
                saida.append(k)
                andar(x)
        elif isinstance(v, list):
            for x in v:
                andar(x)
    andar(resposta)
    return saida


class TestCatalogo(unittest.TestCase):
    def test_o_arquivo_de_verdade_confere(self):
        dados = conversa.catalogo()
        self.assertEqual(conversa.conferir(dados), [])
        self.assertEqual(dados["iniciais"], ["Está tudo bem?", "O que aconteceu hoje?",
                                             "Quais IPs estão bloqueados?", "O que eu preciso corrigir?"])
        self.assertEqual(conversa.sugestoes_iniciais(), dados["iniciais"])

    def test_conferir_acusa_forma_errada(self):
        certo = copy.deepcopy(conversa.catalogo())
        self.assertNotEqual(conversa.conferir([]), [])
        errado = copy.deepcopy(certo)
        errado["versao"] = 2
        self.assertNotEqual(conversa.conferir(errado), [])
        errado = copy.deepcopy(certo)
        errado["intencoes"][0]["exemplos"] = ["só uma"]
        self.assertNotEqual(conversa.conferir(errado), [])
        errado = copy.deepcopy(certo)
        errado["intencoes"][1]["id"] = errado["intencoes"][0]["id"]
        self.assertNotEqual(conversa.conferir(errado), [])
        errado = copy.deepcopy(certo)
        errado["intencoes"][0]["sugestoes"] = []
        errado["intencoes"][0]["palavras"] = []
        errado["intencoes"][0]["titulo"] = ""
        self.assertEqual(len(conversa.conferir(errado)), 3)
        errado = copy.deepcopy(certo)
        errado["intencoes"][0] = {"id": "x"}
        errado["glossario"] = [{"id": "Y"}]
        errado["iniciais"] = []
        self.assertEqual(len(conversa.conferir(errado)), 3)
        errado = copy.deepcopy(certo)
        errado["intencoes"] = []
        errado["glossario"] = None
        self.assertEqual(len(conversa.conferir(errado)), 2)

    def test_catalogo_ruim_levanta_valueerror(self):
        guardado, arquivo = dict(conversa._cache), conversa.ARQUIVO
        try:
            conversa._cache.clear()
            conversa.ARQUIVO = Path("/nao/existe/conversa.json")
            with self.assertRaises(ValueError):
                conversa.catalogo()
            conversa.ARQUIVO = EXEMPLO  # JSON de outra forma
            with self.assertRaises(ValueError):
                conversa.catalogo()
        finally:
            conversa.ARQUIVO = arquivo
            conversa._cache.clear()
            conversa._cache.update(guardado)

    def test_toda_intencao_tem_funcao_e_vice_versa(self):
        ids = {i["id"] for i in conversa.catalogo()["intencoes"]}
        self.assertEqual(ids, set(conversa.RESPOSTAS))

    def test_todas_as_intencoes_da_secao_7_existem(self):
        por_id = {i["id"]: i for i in conversa.catalogo()["intencoes"]}
        for grupo, ids in OBRIGATORIAS.items():
            for id_ in ids:
                with self.subTest(id_):
                    self.assertIn(id_, por_id)
                    self.assertEqual(por_id[id_]["grupo"], grupo)
                    self.assertGreaterEqual(len(por_id[id_]["exemplos"]), 6)
        glossario = {g["id"] for g in conversa.catalogo()["glossario"]}
        self.assertLessEqual(set(GLOSSARIO), glossario)

    def test_cada_exemplo_volta_para_a_propria_intencao(self):
        for item in conversa.catalogo()["intencoes"]:
            for frase in item["exemplos"]:
                with self.subTest(item["id"], frase=frase):
                    self.assertEqual(conversa.escolher(frase), (item["id"], []))

    def test_sugestoes_levam_a_alguma_resposta(self):
        for item in conversa.catalogo()["intencoes"]:
            for frase in item["sugestoes"]:
                with self.subTest(frase):
                    self.assertIsNotNone(conversa.responder(frase, None, None, AGORA)["intencao"])


class TestEscolha(unittest.TestCase):
    def test_normalizar(self):
        self.assertEqual(conversa.normalizar("Está TUDO bem?!"), ["esta", "tudo", "bem"])
        self.assertEqual(conversa.normalizar(None), [])
        self.assertEqual(len("".join(conversa.normalizar("a" * 10000))), contrato.MAX_MENSAGEM_CONVERSA)

    def test_perguntas_da_revisao(self):
        inst = exemplo()
        for frase, esperado in REVISAO.items():
            with self.subTest(frase):
                self.assertEqual(conversa.responder(frase, inst, VITAIS, AGORA)["intencao"], esperado)

    def test_sem_acento_e_com_maiusculas(self):
        for frase, esperado in (("ESTA TUDO BEM", "tudo_bem"), ("Quais Portas Estao Abertas", "portas_abertas"),
                                ("O BACKUP RODOU", "backup"), ("alguem tentou invadir", "tentativas_invasao")):
            with self.subTest(frase):
                self.assertEqual(conversa.escolher(frase)[0], esperado)

    def test_empate_devolve_opcoes(self):
        id_, opcoes = conversa.escolher("bloqueio ip")
        self.assertIsNone(id_)
        self.assertGreaterEqual(len(opcoes), 2)
        self.assertLessEqual(len(opcoes), 3)
        r = conversa.responder("bloqueio ip", exemplo(), None, AGORA)
        self.assertIsNone(r["intencao"])
        self.assertEqual(r["titulo"], "Você quis dizer:")
        for frase, id_ in zip(r["opcoes"], opcoes):
            self.assertEqual(conversa.escolher(frase), (id_, []))

    def test_lixo_nao_entendi(self):
        self.assertEqual(conversa.escolher("asdf qwer"), (None, []))
        self.assertEqual(conversa.escolher("1234 !!"), (None, []))
        r = conversa.responder("asdf qwer", exemplo(), None, AGORA)
        self.assertEqual(r["titulo"], "Não entendi")
        self.assertEqual(r["linhas"], ["Posso responder sobre o que o Guardião está vendo neste servidor."])
        self.assertEqual(r["sugestoes"], conversa.sugestoes_iniciais())

    def test_mensagem_vazia(self):
        for msg in ("", "   ", "\n\t", None):
            r = conversa.responder(msg, exemplo(), None, AGORA)
            self.assertEqual(r["titulo"], "Escreva uma pergunta.")
            self.assertEqual(r["sugestoes"], conversa.sugestoes_iniciais())

    def test_mensagem_enorme_e_cortada(self):
        r = conversa.responder("está tudo bem? " + "x" * 10000, exemplo(), None, AGORA)
        self.assertEqual(set(r), CHAVES)
        conversa.escolher("porta " * 5000)

    def test_glossario(self):
        for frase, titulo in (("o que é linha de base?", "Linha de base"), ("O que significa disjuntor", "Disjuntor"),
                              ("o que e o modo proteger", "Modo proteger"), ("que é quarentena?", "Quarentena"),
                              ("o que é ensaio", "Ensaio"), ("o que é modo observar?", "Modo observar")):
            with self.subTest(frase):
                r = conversa.responder(frase, None, None, AGORA)
                self.assertEqual((r["intencao"], r["titulo"]), ("glossario", titulo))
        self.assertNotEqual(conversa.responder("o que é xyzzy", None, None, AGORA)["intencao"], "glossario")


class TestComandos(unittest.TestCase):
    def acao(self, msg):
        return conversa.responder(msg, exemplo(), None, AGORA)["acao_proposta"]

    def test_comandos_exatos(self):
        casos = {
            "/pausar": ("parar", {}), "/retomar": ("retomar", {}), "/soltar_tudo": ("soltar_tudo", {}),
            "/desbloquear 203.0.113.9": ("desbloquear", {"ip": "203.0.113.9"}),
            "/desbloquear 2001:DB8::1": ("desbloquear", {"ip": "2001:db8::1"}),
            "/isolar 10": ("isolar", {"minutos": 10}),
            "/liberar ac-0123456789ab": ("desfazer", {"id": "ac-0123456789ab"}),
            "/encerrar ac-aa11bb22cc33": ("encerrar", {"id": "ac-aa11bb22cc33"}),
        }
        for msg, (comando, argumentos) in casos.items():
            with self.subTest(msg):
                acao = self.acao(msg)
                self.assertEqual((acao["comando"], acao["argumentos"]), (comando, argumentos))
                permitidos = contrato.COMANDOS_COM_CONFIRMACAO + contrato.COMANDOS_DIRETOS
                self.assertIn(acao["comando"], permitidos)
                self.assertEqual("Telegram" in acao["texto"], comando in contrato.COMANDOS_COM_CONFIRMACAO)

    def test_comandos_de_leitura(self):
        for msg, intencao in (("/status", "tudo_bem"), ("/ajuda", "ajuda"), ("/relatorio", "aconteceu_hoje")):
            r = conversa.responder(msg, exemplo(), None, AGORA)
            self.assertEqual(r["intencao"], intencao)
            self.assertIsNone(r["acao_proposta"])

    def test_formas_faladas(self):
        casos = {"desbloquear 1.2.3.4": {"ip": "1.2.3.4"}, "desbloqueia o ip 1.2.3.4": {"ip": "1.2.3.4"},
                 "Desbloqueia meu IP 203.0.113.9.": {"ip": "203.0.113.9"}, "isolar por 10 minutos": {"minutos": 10},
                 "mudar para o modo proteger": {"modo": "proteger"}, "trocar para observar": {"modo": "observar"},
                 "desfazer a ação ac-0123456789ab": {"id": "ac-0123456789ab"},
                 "encerrar a ação ac-0123456789ab": {"id": "ac-0123456789ab"}}
        for msg, argumentos in casos.items():
            with self.subTest(msg):
                self.assertEqual(self.acao(msg)["argumentos"], argumentos)

    def test_acoes_sem_argumento(self):
        for msg, comando in (("rodar o checklist", "rodar_checklist"), ("testar o alerta", "testar_alerta"),
                             ("propor a linha de base", "propor_base"), ("aprovar a linha de base", "aprovar_base"),
                             ("parar o guardião", "parar"), ("retomar", "retomar"), ("soltar tudo", "soltar_tudo")):
            with self.subTest(msg):
                self.assertEqual(self.acao(msg), {"comando": comando, "argumentos": {},
                                                  "texto": self.acao(msg)["texto"]})

    def test_argumentos_invalidos_nao_geram_acao(self):
        for msg in ("/desbloquear abc", "/desbloquear 999.1.1.1", "/desbloquear", "/isolar 0", "/isolar 61",
                    "/isolar 9999", "/isolar dez", "/liberar ac-xyz", "/encerrar ac-0123456789AB", "/encerrar",
                    "desbloquear o ip 300.1.1.1", "desbloquear", "isolar por 90 minutos", "isolar o servidor",
                    "mudar o modo", "desfazer uma ação", "encerrar o processo"):
            with self.subTest(msg):
                r = conversa.responder(msg, exemplo(), None, AGORA)
                self.assertIsNone(r["acao_proposta"])
                self.assertTrue(r["linhas"])

    def test_barra_desconhecida_cai_na_escolha(self):
        self.assertEqual(conversa.responder("/qualquer", exemplo(), None, AGORA)["titulo"], "Não entendi")

    def test_acao_interna_e_recusada(self):
        with self.assertRaises(ValueError):
            conversa._acao("explicar", {}, "x")


class TestRespostas(unittest.TestCase):
    def conferir(self, r):
        self.assertEqual(set(r), CHAVES)
        for t in textos(r):
            self.assertIsNone(CONTROLE.search(t), t)
        if r["tabela"] is not None:
            self.assertLessEqual(len(r["tabela"]["linhas"]), 15)
            for n, coluna in enumerate(r["tabela"]["colunas"]):
                for linha in r["tabela"]["linhas"]:
                    if HOSTIL in linha[n]:
                        self.assertIn(n, r["tabela"]["colunas_hostis"], coluna)
        for t in r["linhas"] + [r["titulo"]] + r["sugestoes"] + r["opcoes"]:
            self.assertNotIn(HOSTIL, t)
        if r["acao_proposta"] is not None:
            self.assertIn(r["acao_proposta"]["comando"], contrato.COMANDOS_COM_CONFIRMACAO + contrato.COMANDOS_DIRETOS)

    def test_nunca_levanta_para_nenhuma_intencao(self):
        vazio_ = vazio()
        self.assertEqual(contrato.conferir_instantaneo(vazio_), [])
        for item in conversa.catalogo()["intencoes"]:
            for inst in (None, exemplo(), vazio_):
                for vitais in (None, VITAIS, {"pontos": 0}):
                    for frase in item["exemplos"]:
                        with self.subTest(item["id"], frase=frase, inst=inst is None):
                            r = conversa.responder(frase, inst, vitais, AGORA)
                            self.conferir(r)
                            self.assertEqual(r["intencao"], item["id"])
                            if inst is None and item["id"] not in conversa.SEM_INSTANTANEO:
                                self.assertEqual(r["titulo"], "Sem dados do Guardião")

    def test_funcoes_aguentam_instantaneo_estranho(self):
        estranho = {"guardiao": [], "fatos": {"processo": {"itens": [None, {"dados": 3}]}, "escuta": []},
                    "eventos": [None, {"gravidade": "nenhuma", "quando": "ontem"}], "valendo": [None],
                    "acoes": "x", "config": {"fuso_utc": True}, "checklist": {"resultados": [{"veredito": "falhou"}]},
                    "series": {"dados": {"ssh_falhas": [1, -1, "2", True]}}, "base": {"aprovada_em": "x",
                                                                                     "diferencas": {"total": 2}}}
        for id_, funcao in conversa.RESPOSTAS.items():
            with self.subTest(id_):
                self.conferir(conversa._por_intencao(id_, "x 1.2.3.4 SSH-01", estranho, None, "ruim"))

    def test_alcance_em_portugues_simples(self):
        for bruto, simples in (("loopback", "só no servidor"), ("privada", "rede interna"), ("publica", "de fora"),
                               ("todas", "de fora")):
            self.assertEqual(conversa._alcance(bruto), simples)
        r = conversa.responder("quais portas estão abertas?", exemplo(), None, AGORA)
        valores = {linha[3] for linha in r["tabela"]["linhas"]}
        self.assertTrue(valores)
        self.assertTrue(valores <= {"só no servidor", "rede interna", "de fora"}, valores)

    def test_sem_dados(self):
        r = conversa.responder("está tudo bem?", None, None, AGORA)
        self.assertEqual(r["titulo"], "Sem dados do Guardião")
        self.assertEqual(r["linhas"], ["O Guardião ainda não publicou nada. Confira se o serviço está rodando."])

    def test_tudo_bem(self):
        r = conversa.responder("está tudo bem?", exemplo(), None, AGORA)
        self.assertTrue(r["linhas"][-1].startswith("Atenção:"))
        self.assertIn("1 evento grave nas últimas 24 horas.", r["linhas"])
        self.assertIn("Último ciclo há 2 segundos.", r["linhas"])
        self.assertTrue(any("lynis" in x for x in r["linhas"]))
        self.assertTrue(any("ensaio feito" in x for x in r["linhas"]))
        calmo = vazio()
        r = conversa.responder("está tudo bem?", calmo, None, AGORA)
        self.assertEqual(r["linhas"][-1], "Nada grave nas últimas 24 horas.")
        calmo["guardiao"]["disjuntor"] = {"aberto": True, "desde": "2026-12-11T11:00:00Z", "motivo": "ações demais"}
        calmo["guardiao"]["parado"] = True
        calmo["guardiao"]["ciclo"]["falhas"] = {"processos": "x"}
        r = conversa.responder("está tudo bem?", calmo, None, "2026-12-11T13:00:00Z")
        self.assertIn("disjuntor", r["linhas"][-1])
        self.assertIn("parado", r["linhas"][-1])
        self.assertTrue(any("11/12 08:00" in x for x in r["linhas"]))

    def test_ia_no_servidor(self):
        for frase in ("tem alguma IA exposta?", "quem está usando o ollama?", "tem chave de IA vazada?"):
            self.assertEqual(conversa.escolher(frase), ("ia_no_servidor", []), frase)
        r = conversa.responder("tem alguma IA exposta?", exemplo(), None, AGORA)
        self.assertEqual(r["intencao"], "ia_no_servidor")
        self.assertEqual(r["linhas"][0], "1 serviço de IA aberto para fora sem você ter aceitado.")
        self.assertEqual(r["linhas"][1], "2 programas usam a IA local agora; 1 desconhecido.")
        self.assertEqual(r["linhas"][2], "1 chave de IA exposta e 1 arquivo de agente com problema.")
        self.assertIn("Ao vivo", r["linhas"][-1])
        celulas = [c for linha in r["tabela"]["linhas"] for c in linha]
        self.assertIn("exposta na web", celulas)
        self.assertIn("texto invisível, comando de rede", celulas)
        self.assertIn("kworkerd", celulas)
        self.assertEqual(r["tabela"]["colunas_hostis"], [])
        calmo = exemplo()
        calmo["ia"].update(servicos=[], clientes=[], chaves=[], agentes=[], agentes_total=0)
        r = conversa.responder("tem alguma IA exposta?", calmo, None, AGORA)
        self.assertEqual(r["linhas"][0], "Nenhum serviço de IA exposto.")
        self.assertIsNone(r["tabela"])
        antigo = exemplo()
        del antigo["ia"]
        r = conversa.responder("tem alguma IA exposta?", antigo, None, AGORA)
        self.assertIn("ainda não publicou", r["linhas"][0])

    def test_por_que_bloqueou(self):
        inst = exemplo()
        r = conversa.responder("por que bloqueou o IP 198.51.100.77?", inst, None, AGORA)
        self.assertIn("Força bruta no SSH vinda de um IP", r["linhas"][0])
        self.assertIn("11/12 08:41", r["linhas"][1])
        r = conversa.responder("por que bloqueou o IP 192.0.2.200?", inst, None, AGORA)
        self.assertIn("sem evento ligado", r["linhas"][0])
        r = conversa.responder("por que bloqueou o IP 203.0.113.7?", inst, None, AGORA)
        self.assertIn("Motivo anotado", r["linhas"][1])
        r = conversa.responder("por que bloqueou o IP 192.0.2.99?", inst, None, AGORA)
        self.assertEqual(r["linhas"], ["Não há registro do IP 192.0.2.99 nas últimas ações."])
        r = conversa.responder("por que bloqueou o IP?", inst, None, AGORA)
        self.assertIn("Diga o IP", r["linhas"][0])

    def test_servidor_lento(self):
        inst = exemplo()
        item = inst["fatos"]["processo"]["itens"][1]
        for n in range(6):
            novo = copy.deepcopy(item)
            novo["dados"]["pid"], novo["dados"]["cpu_pct"] = 500 + n, float(n)
            inst["fatos"]["processo"]["itens"].append(novo)
        r = conversa.responder("por que o servidor está lento?", inst, VITAIS, AGORA)
        self.assertTrue(any("95%" in x for x in r["linhas"]))
        self.assertTrue(any("Carga" in x for x in r["linhas"]))
        self.assertEqual(len(r["tabela"]["linhas"]), 5)
        self.assertEqual([x[0] for x in r["tabela"]["linhas"]], ["40211", "505", "504", "503", "502"])
        self.assertEqual(r["tabela"]["colunas_hostis"], [4])
        r = conversa.responder("por que o servidor está lento?", exemplo(), None, AGORA)
        self.assertIn("sinais vitais ainda não chegaram", r["linhas"][0])

    def test_o_que_corrigir_e_como_corrigir(self):
        r = conversa.responder("o que eu preciso corrigir?", exemplo(), None, AGORA)
        self.assertEqual([x[0] for x in r["tabela"]["linhas"]], ["SSH-01", "ATU-01"])
        r = conversa.responder("como corrigir a verificação ssh-01?", exemplo(), None, AGORA)
        self.assertTrue(r["linhas"][0].startswith("SSH-01:"))
        self.assertTrue(any(x.startswith("1. ") for x in r["linhas"]))
        r = conversa.responder("como corrigir FW01", None, None, AGORA)
        self.assertTrue(r["linhas"][0].startswith("FW-01:"))
        r = conversa.responder("como corrigir?", exemplo(), None, AGORA)
        self.assertIn("SSH-01", r["linhas"][0])

    def test_site_no_ar(self):
        r = conversa.responder("o site está no ar?", exemplo(), None, AGORA)
        self.assertIn("não testa o site de fora", r["linhas"][0])
        self.assertIn("443", r["linhas"][1])
        nomes = [x[1] for x in r["tabela"]["linhas"]]
        self.assertIn("site-wordpress", nomes)

    def test_tabela_corta_em_15(self):
        inst = exemplo()
        r = conversa.responder("quais portas estão abertas?", inst, None, AGORA)
        self.assertEqual(r["tabela"]["colunas_hostis"], [])
        item = inst["fatos"]["escuta"]["itens"][0]
        inst["fatos"]["escuta"]["itens"] = [copy.deepcopy(item) for _ in range(20)]
        inst["fatos"]["escuta"]["total"] = 20
        r = conversa.responder("quais portas estão abertas?", inst, None, AGORA)
        self.assertEqual(len(r["tabela"]["linhas"]), 15)
        self.assertEqual(r["linhas"][-1], "e mais 5")

    def test_texto_hostil_so_em_coluna_hostil(self):
        inst = exemplo()
        achou = False
        for item in conversa.catalogo()["intencoes"]:
            r = conversa.responder(item["exemplos"][0], inst, VITAIS, AGORA)
            if r["tabela"]:
                for linha in r["tabela"]["linhas"]:
                    for n, celula in enumerate(linha):
                        if HOSTIL in celula:
                            achou = True
                            self.assertIn(n, r["tabela"]["colunas_hostis"])
            self.assertNotIn(HOSTIL, " ".join(r["linhas"]))
        self.assertTrue(achou)

    def test_ajuda(self):
        r = conversa.responder("o que você sabe fazer?", None, None, AGORA)
        grupos = {i["grupo"] for i in conversa.catalogo()["intencoes"]}
        for g in grupos:
            self.assertTrue(any(x.startswith(g + ":") for x in r["linhas"]), g)


class TestExplicacao(unittest.TestCase):
    def test_sem_colunas_hostis_e_tamanhos(self):
        inst = exemplo()
        r = conversa.responder("processos suspeitos", inst, None, AGORA)
        pedido = conversa.pedido_de_explicacao("processos suspeitos", r)
        self.assertEqual(pedido["pergunta"], "processos suspeitos")
        junto = " ".join(pedido["linhas"])
        self.assertNotIn(HOSTIL, junto)
        self.assertIn("minerd", junto)
        self.assertLessEqual(len(pedido["linhas"]), 20)
        self.assertTrue(all(len(x) <= 300 for x in pedido["linhas"]))
        tamanho = len(json.dumps(pedido, ensure_ascii=False).encode("utf-8"))
        self.assertLessEqual(tamanho, contrato.MAX_PEDIDO_EXPLICAR)

    def test_corta_linhas(self):
        resposta = {"intencao": "tudo_bem", "titulo": "t", "linhas": ["x" * 1000] * 30, "tabela": None,
                    "acao_proposta": None, "opcoes": [], "sugestoes": []}
        pedido = conversa.pedido_de_explicacao("p" * 900, resposta)
        self.assertLessEqual(len(pedido["linhas"]), 20)
        self.assertTrue(all(len(x) <= 300 for x in pedido["linhas"]))
        self.assertLessEqual(len(pedido["pergunta"]), contrato.MAX_MENSAGEM_CONVERSA)
        self.assertLessEqual(len(json.dumps(pedido, ensure_ascii=False).encode("utf-8")), contrato.MAX_PEDIDO_EXPLICAR)

    def test_none_nos_casos_previstos(self):
        inst = exemplo()
        for msg, i in (("asdf qwer", inst), ("o que é disjuntor?", inst), ("ajuda", inst), ("/isolar 5", inst),
                       ("bloqueio ip", inst), ("", inst), ("está tudo bem?", None)):
            with self.subTest(msg):
                self.assertIsNone(conversa.pedido_de_explicacao(msg, conversa.responder(msg, i, None, AGORA)))
        self.assertIsNone(conversa.pedido_de_explicacao("x", None))
        sem_linhas = {"intencao": "tudo_bem", "titulo": "t", "linhas": [], "tabela": None, "acao_proposta": None,
                      "opcoes": [], "sugestoes": []}
        self.assertIsNone(conversa.pedido_de_explicacao("x", sem_linhas))


if __name__ == "__main__":
    unittest.main()
