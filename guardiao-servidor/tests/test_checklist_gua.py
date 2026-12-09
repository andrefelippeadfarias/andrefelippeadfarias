"""Testes do checklist GUA (o próprio guardião e o Ollama)."""
from __future__ import annotations

import json

from guardiao import modelos
from guardiao.checklist import gua
from tests.base import Base

CATEGORIA = "GUA"
DIGEST = "a" * 64
TIPOS = {"GUA-01": "ollama", "GUA-02": "ollama", "GUA-03": "ollama_modelo", "GUA-04": "ollama",
         "GUA-05": "ollama", "GUA-06": "arquivo_critico", "GUA-07": "arquivo_critico",
         "GUA-08": "arquivo_critico", "GUA-09": "arquivo_critico", "GUA-10": "tabela_guardiao",
         "GUA-11": "guardiao", "GUA-12": "crowdsec", "GUA-13": "guardiao", "GUA-14": "batimento"}
LIMITES = {"OLLAMA_NUM_PARALLEL": "1", "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_NO_CLOUD": "1"}


def ids_da_categoria():
    with open("guardiao/catalogo/verificacoes.json", encoding="utf-8") as f:
        return {x["id"] for x in json.load(f)["verificacoes"] if x["categoria"] == CATEGORIA}


class Ajuda(Base):
    CONFIG = {"ollama": {"digest": DIGEST, "uid": 998},
              "administradores": {"ips": ["203.0.113.7", "198.51.100.0/24"]}}

    def v(self, id_, foto):
        r = gua.VERIFICACOES[id_](foto, self.cfg, None)
        self.assertEqual(r.id, id_)
        return r

    def ver(self, id_, *fatos, vazios=()):
        return self.v(id_, self.fotografia(*fatos, vazios=vazios)).veredito

    def ollama(self, **c):
        dados = {"instalado": True, "ativo": True, "responde": True, "versao": "0.31.2",
                 "enderecos": ["127.0.0.1"], "porta": 11434, "alcance": "loopback", "uid": 998,
                 "variaveis": dict(LIMITES), **c}
        return self.fato("ollama", **dados)

    def arq(self, caminho, papel="guardiao", **c):
        dados = {"caminho": caminho, "existe": True, "papel": papel, "modo": "0600",
                 "uid": 0, "gid": 0, **c}
        return self.fato("arquivo_critico", chave_=caminho, **dados)

    def guardiao(self, **c):
        dados = {"modo": "observar", "base_aprovada": True, "telegram_testado": True, "ensaio_feito": True,
                 "modelo_avaliado": True, **c}
        return self.fato("guardiao", **dados)


class TestGeral(Ajuda):
    def test_costura(self):
        self.assertEqual(set(gua.VERIFICACOES), ids_da_categoria())
        self.assertEqual(set(gua.CORRECOES), ids_da_categoria())
        for id_, c in gua.CORRECOES.items():
            self.assertTrue(c["motivo"].strip(), id_)
            self.assertGreaterEqual(len(c["passos"]), 1, id_)
        for id_ in ("GUA-10", "GUA-11", "GUA-12"):
            self.assertTrue(gua.CORRECOES[id_]["aviso"], id_)

    def test_nao_coletado_e_erro(self):
        for id_ in gua.VERIFICACOES:
            r = self.v(id_, self.fotografia())
            self.assertEqual(r.veredito, "erro", id_)
            self.assertIn("não coletado", r.detalhe)

    def test_coletado_sem_fato(self):
        for id_, tipo in TIPOS.items():
            esperado = "falhou" if id_ == "GUA-03" else "erro"
            self.assertEqual(self.ver(id_, vazios=(tipo,)), esperado, id_)

    def test_tipos_sem_campo_hostil(self):
        for tipo in set(TIPOS.values()) | {"escuta"}:
            self.assertEqual(list(modelos.tipo_de_fato(tipo)["hostis"]), [], tipo)

    def test_dado_estranho_e_erro(self):
        fatos = [self.ollama(), self.fato("ollama_modelo", chave_="qwen3:4b", nome="qwen3:4b", digest=DIGEST),
                 self.arq("/etc/guardiao/config.json"), self.fato("tabela_guardiao", presente=True),
                 self.guardiao(), self.fato("crowdsec", estado="ok", permitidos=[]),
                 self.fato("batimento", estado="ok", ultimo_ok=True)]
        foto = self.fotografia(*fatos)
        for lista in foto.fatos.values():
            object.__setattr__(lista[0], "dados", {})
        for id_ in gua.VERIFICACOES:
            if id_ in ("GUA-11", "GUA-07", "GUA-08", "GUA-09"):
                continue
            self.assertEqual(self.v(id_, foto).veredito, "erro", id_)

    def test_ollama_ausente_nao_se_aplica(self):
        for id_ in ("GUA-01", "GUA-02", "GUA-04", "GUA-05"):
            self.assertEqual(self.ver(id_, self.ollama(instalado=False)), "nao_se_aplica", id_)


class TestOllama(Ajuda):
    def test_gua_01(self):
        self.assertEqual(self.ver("GUA-01", self.ollama()), "passou")
        self.assertEqual(self.ver("GUA-01", self.ollama(enderecos=[], alcance=None, ativo=False)), "passou")
        self.assertEqual(self.ver("GUA-01", self.ollama(enderecos=["0.0.0.0"], alcance="todas")), "falhou")
        self.assertEqual(self.ver("GUA-01", self.ollama(enderecos=["10.0.0.5"], alcance="privada")), "falhou")
        esc = self.fato("escuta", chave_="tcp/0.0.0.0/11434", proto="tcp", endereco="0.0.0.0", porta=11434,
                        alcance="todas", exe="/usr/local/bin/ollama")
        outra = self.fato("escuta", chave_="tcp/0.0.0.0/443", proto="tcp", endereco="0.0.0.0", porta=443,
                          alcance="todas", exe="/usr/sbin/nginx")
        r = self.v("GUA-01", self.fotografia(self.ollama(), esc, outra))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "tcp/0.0.0.0/11434"))
        self.assertEqual(self.ver("GUA-01", self.ollama(porta=None), outra), "passou")
        self.assertEqual(self.ver("GUA-01", self.ollama(enderecos=[], alcance=None)), "erro")

    def test_gua_02(self):
        self.assertEqual(self.ver("GUA-02", self.ollama(versao="0.31.2")), "passou")
        self.assertEqual(self.ver("GUA-02", self.ollama(versao="v1.0")), "passou")
        self.assertEqual(self.ver("GUA-02", self.ollama(versao="0.31.1")), "falhou")
        self.assertEqual(self.ver("GUA-02", self.ollama(versao="0.5.7")), "falhou")
        self.assertEqual(self.ver("GUA-02", self.ollama(versao=None)), "erro")
        self.assertEqual(self.ver("GUA-02", self.ollama(versao="desconhecida")), "erro")

    def test_gua_03(self):
        def modelo(digest=DIGEST, nome="qwen3:4b"):
            return self.fato("ollama_modelo", chave_=nome, nome=nome, digest=digest)
        self.assertEqual(self.ver("GUA-03", modelo()), "passou")
        r = self.v("GUA-03", self.fotografia(modelo("b" * 64)))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("bbbbbbbbbbbb", r.encontrado)
        self.assertEqual(self.ver("GUA-03", modelo(nome="llama3:8b")), "falhou")

    def test_gua_04(self):
        self.assertEqual(self.ver("GUA-04", self.ollama()), "passou")
        r = self.v("GUA-04", self.fotografia(self.ollama(variaveis={"OLLAMA_NUM_PARALLEL": "4"})))
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("OLLAMA_NUM_PARALLEL=4", r.encontrado)
        self.assertIn("OLLAMA_NO_CLOUD=(ausente)", r.encontrado)

    def test_gua_05(self):
        self.assertEqual(self.ver("GUA-05", self.ollama()), "passou")
        self.assertEqual(self.ver("GUA-05", self.ollama(uid=None, ativo=False)), "passou")
        self.assertEqual(self.ver("GUA-05", self.ollama(uid=0)), "falhou")
        self.assertEqual(self.ver("GUA-05", self.ollama(uid=1000)), "falhou")
        self.assertEqual(self.ver("GUA-05", self.ollama(uid=None)), "erro")


class TestOllamaDesligado(Base):
    CONFIG = {"ollama": {"ligado": False}}

    def test_gua_03_nao_se_aplica(self):
        r = gua.verificar_gua_03(self.fotografia(vazios=("ollama_modelo",)), self.cfg, None)
        self.assertEqual(r.veredito, "nao_se_aplica")


class TestSemDigest(Base):
    def test_gua_03_sem_digest_falha(self):
        foto = self.fotografia(self.fato("ollama_modelo", chave_="qwen3:4b", nome="qwen3:4b", digest="c" * 64))
        r = gua.verificar_gua_03(foto, self.cfg, None)
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("sem impressão", r.encontrado)

    def test_gua_05_sem_uid_no_config(self):
        foto = self.fotografia(self.fato("ollama", instalado=True, uid=997))
        self.assertEqual(gua.verificar_gua_05(foto, self.cfg, None).veredito, "passou")

    def test_gua_11_sem_admins(self):
        r = gua.verificar_gua_11(self.fotografia(self.fato("guardiao", modo="observar")), self.cfg, None)
        self.assertEqual(r.veredito, "falhou")
        self.assertIn("aprendizado por chave", r.encontrado)

    def test_gua_12_sem_admins(self):
        foto = self.fotografia(self.fato("crowdsec", estado="ok", permitidos=[]))
        self.assertEqual(gua.verificar_gua_12(foto, self.cfg, None).veredito, "nao_se_aplica")


class TestArquivos(Ajuda):
    CAMINHOS = {"GUA-06": "/etc/guardiao/config.json", "GUA-07": "/etc/guardiao/segredos/telegram",
                "GUA-08": "/opt/guardiao", "GUA-09": None}

    def caminho(self, id_):
        return self.CAMINHOS[id_] or self.cfg["dados"]["pasta"]

    def test_passou(self):
        for id_ in self.CAMINHOS:
            modo = "0755" if id_ == "GUA-08" else ("0700" if id_ == "GUA-09" else "0600")
            self.assertEqual(self.ver(id_, self.arq(self.caminho(id_), modo=modo)), "passou", id_)

    def test_falhou(self):
        for id_ in self.CAMINHOS:
            c = self.caminho(id_)
            self.assertEqual(self.ver(id_, self.arq(c, modo="0777")), "falhou", id_)
            self.assertEqual(self.ver(id_, self.arq(c, modo="0600", uid=1000)), "falhou", id_)
            self.assertEqual(self.ver(id_, self.arq(c, modo="0600", gid=1000)), "falhou", id_)
            self.assertEqual(self.ver(id_, self.arq(c, existe=False, modo=None, uid=None, gid=None)), "falhou", id_)
            self.assertEqual(self.ver(id_, self.arq(c, modo=None)), "erro", id_)
        self.assertEqual(self.ver("GUA-06", self.arq("/etc/guardiao/config.json", modo="0640")), "falhou")
        self.assertEqual(self.ver("GUA-08", self.arq("/opt/guardiao", modo="0775")), "falhou")

    def test_outro_arquivo_nao_conta(self):
        r = self.v("GUA-06", self.fotografia(self.arq("/etc/passwd", papel="contas")))
        self.assertEqual(r.veredito, "erro")


class TestGuardiao(Ajuda):
    def test_gua_10(self):
        self.assertEqual(self.ver("GUA-10", self.fato("tabela_guardiao", presente=True)), "passou")
        self.assertEqual(self.ver("GUA-10", self.fato("tabela_guardiao", presente=False)), "falhou")

    def test_gua_11(self):
        self.assertEqual(self.ver("GUA-11", self.guardiao()), "passou")

    def test_gua_12(self):
        def cs(**c):
            return self.fato("crowdsec", **{"estado": "ok", **c})
        self.assertEqual(self.ver("GUA-12", cs(permitidos=["203.0.113.0/24", "198.51.100.0/24"])), "passou")
        self.assertEqual(self.ver("GUA-12", cs(permitidos=["203.0.113.7", "lixo", "198.51.0.0/16"])), "passou")
        r = self.v("GUA-12", self.fotografia(cs(permitidos=["203.0.113.7", "2001:db8::/32"])))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "fora da lista: 198.51.100.0/24"))
        self.assertEqual(self.ver("GUA-12", cs(permitidos=None)), "erro")
        self.assertEqual(self.ver("GUA-12", cs(estado="erro")), "erro")
        self.assertEqual(self.ver("GUA-12", cs(estado="ausente")), "nao_se_aplica")

    def test_gua_13(self):
        self.assertEqual(self.ver("GUA-13", self.guardiao()), "passou")
        r = self.v("GUA-13", self.fotografia(self.guardiao(ensaio_feito=False, telegram_testado=False)))
        self.assertEqual((r.veredito, r.encontrado), ("falhou", "Telegram não testado; ensaio não feito (modo observar)"))

    def test_gua_14(self):
        def bat(**c):
            return self.fato("batimento", **{"estado": "ok", "ultimo_ok": True, **c})
        self.assertEqual(self.ver("GUA-14", bat()), "passou")
        self.assertEqual(self.ver("GUA-14", bat(ultimo_ok=False)), "falhou")
        self.assertEqual(self.ver("GUA-14", bat(estado="desligado")), "falhou")
        self.assertEqual(self.ver("GUA-14", bat(ultimo_ok=None)), "erro")


class TestEnsaioCitado(Base):
    def test_gua_13_ensaio_com_confirmar(self):
        """JOR-03: sem --confirmar o ensaio só mostra um texto."""
        ensaios = [p for p in gua.CORRECOES["GUA-13"]["passos"] if "guardiao ensaio" in p]
        self.assertTrue(ensaios)
        for p in ensaios:
            self.assertIn("guardiao ensaio --confirmar", p)


class TestZonaIPv6(Base):
    def test_rede_com_zona_e_invalida(self):
        for texto in ("fe80::1%$(id)", "2001:db8::%x;y/64"):
            with self.assertRaises(ValueError):
                gua._rede(texto)
        self.assertEqual(str(gua._rede(" 198.51.100.7/24 ")), "198.51.100.0/24")
