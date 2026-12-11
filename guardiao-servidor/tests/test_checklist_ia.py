"""Testes do checklist IA (inteligência artificial no servidor)."""
from __future__ import annotations

import json

from guardiao import ia, modelos
from guardiao.checklist import ia as cia
from tests.base import Base

CATEGORIA = "IA"
TIPOS = {"IA-01": "escuta", "IA-02": "cliente_ia", "IA-03": "chave_ia", "IA-04": "arquivo_agente",
         "IA-05": "arquivo_agente", "IA-06": "auditd"}


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    CONFIG = {"ia": {"servicos_publicos_aceitos": ["jupyter"], "clientes_aceitos": ["/usr/bin/n8n", "app.service"]},
              "iscas": {"arquivos": ["/root/.config/openai/api_key.bak"]}}

    def v(self, id_, foto, cfg=None):
        r = cia.VERIFICACOES[id_](foto, cfg if cfg is not None else self.cfg, None)
        self.assertEqual(r.id, id_)
        return r

    def ver(self, id_, *fatos, vazios=(), cfg=None):
        return self.v(id_, self.fotografia(*fatos, vazios=vazios), cfg).veredito

    def escuta(self, porta, endereco="0.0.0.0", alcance="todas", exe="/usr/local/bin/ollama", unidade=None, pid=10):
        return self.fato("escuta", chave_=f"tcp/{endereco}/{porta}", proto="tcp", endereco=endereco, porta=porta,
                         alcance=alcance, pid=pid, inicio=1, exe=exe, unidade=unidade, uid=0)

    def cliente(self, exe, unidade=None, pid=50):
        return self.fato("cliente_ia", chave_=f"{pid}-1", pid=pid, inicio=1, exe=exe, uid=1000, unidade=unidade,
                         porta=11434, conexoes=1)

    def chave(self, caminho="/home/ana/.env", **c):
        dados = {"caminho": caminho, "familias": ["openai"], "quantas": 1, "uid": 1000, "modo": "0600",
                 "legivel_por_outros": False, "exposta_na_web": False, **c}
        return self.fato("chave_ia", chave_=caminho, **dados)

    def agente(self, caminho="/home/ana/projeto/CLAUDE.md", **c):
        dados = {"caminho": caminho, "classe": "regras", "uid": 1000, "modo": "0644", "tamanho": 10,
                 "invisiveis": 0, "comando_de_rede": False, "pula_confirmacoes": False, "url_base_fora": False,
                 "executa": False, "em_site": False, **c}
        return self.fato("arquivo_agente", chave_=caminho, **dados)

    def auditd(self, **c):
        dados = {"estado": "ok", "versao": "3.1", "habilitado": 1, "regras": 20, "regras_guardiao": 8,
                 "chaves": ["guardiao_isca"], "perdidos": 0, **c}
        return self.fato("auditd", **dados)


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(cia.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(cia.CORRECOES), ids_da_categoria())
        for id_, c in cia.CORRECOES.items():
            self.assertEqual(set(c), {"motivo", "passos", "aviso"}, id_)
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
            self.assertNotIn("PENDENTE", json.dumps(c), id_)
        for id_ in ("IA-01", "IA-03", "IA-06"):
            self.assertTrue(cia.CORRECOES[id_]["aviso"], id_)
        passos = " ".join(cia.CORRECOES["IA-06"]["passos"])
        self.assertIn("sudo guardiao iscas-ia --confirmar", passos)
        self.assertIn("sudo /opt/guardiao/instalacao/instalar.sh --regras", passos)

    def test_nao_coletado_e_erro(self):
        for id_ in cia.VERIFICACOES:
            r = self.v(id_, self.fotografia())
            self.assertEqual(r.veredito, "erro", id_)
            self.assertIn("não coletado", r.detalhe)

    def test_tipos_sem_campo_hostil(self):
        for tipo in set(TIPOS.values()):
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [], tipo)

    def test_aceito_vem_de_ia(self):
        self.assertTrue(ia.servico_aceito("Jupyter", self.cfg))
        self.assertFalse(ia.servico_aceito("ollama", self.cfg))
        self.assertFalse(ia.servico_aceito("ollama", {}))
        self.assertTrue(ia.cliente_aceito("/x/y", "guardiao.service", self.cfg))
        self.assertTrue(ia.cliente_aceito("/usr/local/bin/ollama", None, self.cfg))
        self.assertTrue(ia.cliente_aceito("/usr/bin/n8n", None, self.cfg))
        self.assertTrue(ia.cliente_aceito(None, "app.service", self.cfg))
        self.assertFalse(ia.cliente_aceito("/tmp/x", "outro.service", self.cfg))
        self.assertFalse(ia.cliente_aceito(None, None, {"ia": "estragado"}))


class TestIA01(Ajuda):
    def test_passou(self):
        self.assertEqual(self.ver("IA-01", self.escuta(11434, "127.0.0.1", "loopback"),
                                  self.escuta(22, exe="/usr/sbin/sshd")), "passou")
        self.assertEqual(self.ver("IA-01", vazios=("escuta",)), "passou")

    def test_ollama_publico_falha(self):
        r = self.v("IA-01", self.fotografia(self.escuta(11434)))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("ollama", r.encontrado)

    def test_aceito_passa(self):
        self.assertEqual(self.ver("IA-01", self.escuta(8888, exe="/usr/bin/jupyter")), "passou")

    def test_pela_linha_de_comando_do_processo(self):
        proc = self.fato("processo", chave_="10-1", pid=10, inicio=1, exe="/usr/bin/node",
                         cmdline="node /usr/lib/node_modules/n8n/bin/n8n start")
        self.assertEqual(self.ver("IA-01", self.escuta(5678, exe="/usr/bin/node"), proc), "falhou")
        self.assertEqual(self.ver("IA-01", self.escuta(5678, exe="/usr/bin/node")), "passou")

    def test_conteiner(self):
        pub = self.fato("conteiner", chave_="a" * 12, id="a" * 64, imagem="ollama/ollama:latest",
                        publicadas=["tcp/0.0.0.0/11434"])
        local = self.fato("conteiner", chave_="b" * 12, id="b" * 64, imagem="ollama/ollama:latest",
                          publicadas=["tcp/127.0.0.1/11434"])
        self.assertEqual(self.ver("IA-01", pub, vazios=("escuta",)), "falhou")
        self.assertEqual(self.ver("IA-01", local, vazios=("escuta",)), "passou")

    def test_dado_estranho_e_erro(self):
        pub = self.fato("conteiner", chave_="a" * 12, id="a" * 64, imagem="ollama/ollama", publicadas=["lixo"])
        self.assertEqual(self.ver("IA-01", pub, vazios=("escuta",)), "erro")


class TestIA02(Ajuda):
    def ollama(self, instalado=True):
        return self.fato("ollama", instalado=instalado)

    def test_passou(self):
        self.assertEqual(self.ver("IA-02", self.cliente("/usr/bin/n8n"), self.cliente("/x", "guardiao.service", 51),
                                  self.ollama()), "passou")
        self.assertEqual(self.ver("IA-02", self.ollama(), vazios=("cliente_ia",)), "passou")

    def test_falhou(self):
        r = self.v("IA-02", self.fotografia(self.cliente("/tmp/.x/bot"), self.ollama()))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("/tmp/.x/bot", r.encontrado)

    def test_sem_ollama_nao_se_aplica(self):
        self.assertEqual(self.ver("IA-02", self.ollama(False), vazios=("cliente_ia",)), "nao_se_aplica")

    def test_fato_ausente(self):
        self.assertEqual(self.ver("IA-02", self.ollama()), "erro")


class TestIA03(Ajuda):
    def test_passou(self):
        self.assertEqual(self.ver("IA-03", self.chave()), "passou")
        self.assertEqual(self.ver("IA-03", vazios=("chave_ia",)), "passou")

    def test_falhou(self):
        self.assertEqual(self.ver("IA-03", self.chave(exposta_na_web=True)), "falhou")
        r = self.v("IA-03", self.fotografia(self.chave(legivel_por_outros=True, modo="0644")))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("0644", r.encontrado)

    def test_fato_ausente(self):
        self.assertEqual(self.ver("IA-03"), "erro")


class TestIA04(Ajuda):
    def test_passou(self):
        self.assertEqual(self.ver("IA-04", self.agente()), "passou")

    def test_falhou(self):
        self.assertEqual(self.ver("IA-04", self.agente(pula_confirmacoes=True)), "falhou")

    def test_fato_ausente(self):
        self.assertEqual(self.ver("IA-04"), "erro")


class TestIA05(Ajuda):
    def test_passou(self):
        self.assertEqual(self.ver("IA-05", self.agente(comando_de_rede=True), self.agente("/a/.mcp.json", executa=True,
                                                                                          classe="mcp")), "passou")

    def test_falhou(self):
        for c in ({"invisiveis": 3}, {"url_base_fora": True}, {"comando_de_rede": True, "executa": True}):
            with self.subTest(c=c):
                self.assertEqual(self.ver("IA-05", self.agente(**c)), "falhou")
        r = self.v("IA-05", self.fotografia(self.agente(invisiveis=2)))
        self.assertIn("invisíveis", r.encontrado)

    def test_fato_ausente(self):
        self.assertEqual(self.ver("IA-05"), "erro")


class TestIA06(Ajuda):
    def test_passou(self):
        self.assertEqual(self.ver("IA-06", self.auditd()), "passou")
        cfg = self.montar_config({"iscas": {"arquivos": ["/home/ana/.env.old"]}})
        self.assertEqual(self.ver("IA-06", self.auditd(), cfg=cfg), "passou")

    def test_falhou(self):
        self.assertEqual(self.ver("IA-06", self.auditd(estado="desligado")), "falhou")
        self.assertEqual(self.ver("IA-06", self.auditd(regras_guardiao=0)), "falhou")
        cfg = self.montar_config({"iscas": {"arquivos": ["/etc/segredo.txt"]}})
        r = self.v("IA-06", self.fotografia(self.auditd()), cfg)
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("nenhuma isca de IA", r.encontrado)

    def test_fato_ausente(self):
        self.assertEqual(self.ver("IA-06", vazios=("auditd",)), "erro")
