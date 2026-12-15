"""Testes dos formulários de configuração do painel (guardiao/painel/formulario.py)."""

from __future__ import annotations

import copy
import json
import unittest
from unittest import mock

from guardiao import config, modelos
from guardiao.painel import contrato, formulario


def _atual() -> dict:
    return modelos.descongelar(config.padrao())


class TestTextos(unittest.TestCase):
    def setUp(self):
        self.dados = json.loads(formulario.ARQUIVO.read_text(encoding="utf-8"))

    def test_forma_do_json(self):
        self.assertEqual(formulario.conferir_textos(self.dados), [])
        for secao in self.dados["secoes"]:
            for caminho, t in secao["chaves"].items():
                self.assertLessEqual(len(t["rotulo"]), 60, caminho)
                self.assertTrue(t["ajuda"].strip(), caminho)

    def test_nenhuma_chave_em_duas_secoes(self):
        todas = [c for s in self.dados["secoes"] for c in s["chaves"]]
        self.assertEqual(len(todas), len(set(todas)))

    def test_toda_folha_tem_rotulo(self):
        no_json = {c for s in self.dados["secoes"] for c in s["chaves"]}
        self.assertEqual(set(config.chaves()) - no_json, set())
        # As chaves "painel.*" entraram no ESPEC ao mesmo tempo que este JSON. Para o teste passar com ou sem
        # elas no ESPEC, só as "painel.*" são toleradas no JSON sem folha correspondente; qualquer outra sobra
        # é erro de digitação.
        sobra = {c for c in no_json - set(config.chaves()) if not c.startswith("painel.")}
        self.assertEqual(sobra, set())

    def test_conferidor_acusa_problemas(self):
        self.assertTrue(formulario.conferir_textos([]))
        self.assertTrue(formulario.conferir_textos({"versao": 1, "secoes": []}))
        ruim = {"versao": 1, "secoes": [
            {"id": "a", "titulo": "A", "descricao": "d", "chaves": {"x": {"rotulo": "r" * 61, "ajuda": " "}}},
            {"id": "a", "titulo": "", "descricao": "d", "chaves": {"x": {"rotulo": "r"}}},
            {"id": "b", "titulo": "B", "descricao": "d", "chaves": {}},
            {"id": "c"}]}
        problemas = " | ".join(formulario.conferir_textos(ruim))
        for trecho in ("rótulo", "ajuda vazia", "id repetido", "mais de uma seção", "esperado rotulo e ajuda",
                       "textos não vazios", "objeto não vazio", "esperado id"):
            self.assertIn(trecho, problemas)

    def test_json_ilegivel_ou_invalido(self):
        formulario._cache.clear()
        try:
            with mock.patch.object(formulario, "ARQUIVO", formulario.ARQUIVO.with_name("nao-existe.json")):
                with self.assertRaises(ValueError):
                    formulario.textos()
            with mock.patch.object(formulario, "conferir_textos", return_value=["ruim"]):
                with self.assertRaises(ValueError):
                    formulario.textos()
        finally:
            formulario._cache.clear()


class TestDescrever(unittest.TestCase):
    def setUp(self):
        self.desc = formulario.descrever()
        self.campos = {c["caminho"]: c for s in self.desc["secoes"] for c in s["campos"]}

    def test_toda_folha_uma_vez(self):
        todos = [c["caminho"] for s in self.desc["secoes"] for c in s["campos"]]
        self.assertEqual(sorted(todos), sorted(config.chaves()))
        for campo in self.campos.values():
            self.assertTrue({"caminho", "rotulo", "ajuda", "tipo", "minimo", "maximo", "opcoes", "item",
                             "somente_cli"} <= set(campo))
        json.dumps(self.desc)

    def test_tipos(self):
        c = self.campos
        self.assertEqual((c["ssh.limiar_falhas"]["tipo"], c["ssh.limiar_falhas"]["minimo"],
                          c["ssh.limiar_falhas"]["maximo"]), ("int", 3, 30))
        self.assertEqual(c["ssh.limiar_falhas"]["rotulo"], "Falhas que contam como força bruta")
        self.assertEqual(c["web.bloqueio_automatico"]["tipo"], "bool")
        self.assertEqual(c["backup.ferramenta"]["tipo"], "enum")
        self.assertEqual(c["backup.ferramenta"]["opcoes"], ["nenhuma", "restic", "borg"])
        self.assertEqual((c["ollama.url"]["tipo"], c["ollama.url"]["forma"]), ("texto", "url_loopback"))
        self.assertIn("exemplo", c["ollama.url"])
        self.assertEqual(c["administradores.ips"]["tipo"], "lista")
        self.assertEqual((c["administradores.ips"]["item"]["tipo"], c["administradores.ips"]["item"]["forma"]),
                         ("texto", "rede"))
        self.assertEqual(c["administradores.ips"]["maximo"], 64)
        self.assertEqual(c["ssh.portas"]["item"]["tipo"], "int")
        self.assertEqual((c["ssh.portas"]["item"]["minimo"], c["ssh.portas"]["item"]["maximo"]), (1, 65535))
        sites = c["web.sites_wordpress"]
        self.assertEqual(sites["tipo"], "lista_objeto")
        self.assertEqual(set(sites["item"]), {"caminho", "usuario"})
        self.assertEqual(sites["item"]["usuario"]["forma"], "nome")
        self.assertTrue(c["ollama.uid"]["nulo"])

    def test_somente_cli(self):
        for caminho, campo in self.campos.items():
            self.assertEqual(campo["somente_cli"], caminho in contrato.SOMENTE_CLI, caminho)
        self.assertTrue(self.campos["telegram.arquivo_token"]["somente_cli"])

    def test_folha_sem_rotulo_vai_para_outros(self):
        espec = dict(config.ESPEC, extra_teste={"nova": {"tipo": "bool", "padrao": True, "descricao": "Uma novidade."}})
        with mock.patch.object(config, "ESPEC", espec):
            desc = formulario.descrever()
        outros = desc["secoes"][-1]
        self.assertEqual(outros["id"], "outros")
        self.assertEqual(outros["campos"][0]["rotulo"], "extra_teste.nova")
        self.assertEqual(outros["campos"][0]["ajuda"], "Uma novidade.")

    def test_chave_do_json_fora_do_espec_e_ignorada(self):
        espec = {k: v for k, v in config.ESPEC.items() if k != "painel"}
        with mock.patch.object(config, "ESPEC", espec):
            desc = formulario.descrever()
        caminhos = [c["caminho"] for s in desc["secoes"] for c in s["campos"]]
        self.assertFalse([c for c in caminhos if c.startswith("painel.")])
        self.assertNotIn("painel", [s["id"] for s in desc["secoes"]])


class TestConferir(unittest.TestCase):
    def setUp(self):
        self.atual = _atual()
        self.copia = copy.deepcopy(self.atual)

    def tearDown(self):
        self.assertEqual(self.atual, self.copia)  # conferir nunca altera o config em vigor

    def test_mudanca_boa(self):
        r = formulario.conferir(self.atual, {"ssh.limiar_falhas": 10})
        self.assertTrue(r["ok"], r["problemas"])
        self.assertEqual(r["problemas"], [])
        self.assertEqual(r["diferencas"], [{"caminho": "ssh.limiar_falhas",
                                            "rotulo": "Falhas que contam como força bruta", "antes": 8, "depois": 10}])
        self.assertEqual(config.validar(r["candidato"])["ssh"]["limiar_falhas"], 10)
        self.assertEqual(r["base_sha"], formulario.sha(self.atual))
        json.dumps(r)

    def test_aceita_config_congelado(self):
        r = formulario.conferir(config.padrao(), {"ssh.limiar_falhas": 10})
        self.assertTrue(r["ok"])
        self.assertEqual(r["base_sha"], formulario.sha(self.atual))

    def test_fora_da_faixa(self):
        r = formulario.conferir(self.atual, {"ssh.limiar_falhas": 99})
        self.assertFalse(r["ok"])
        self.assertIsNone(r["candidato"])
        self.assertIn("Falhas que contam como força bruta", r["problemas"][0])
        self.assertIn("entre 3 e 30", r["problemas"][0])

    def test_tipo_errado(self):
        r = formulario.conferir(self.atual, {"ssh.limiar_falhas": "dez", "web.bloqueio_automatico": 1})
        self.assertFalse(r["ok"])
        texto = " ".join(r["problemas"])
        self.assertIn("inteiro", texto)
        self.assertIn("true ou false", texto)

    def test_caminho_desconhecido_e_secao(self):
        for caminho in ("ssh.nao_existe", "ssh", "painel.conversa", 5):
            r = formulario.conferir(self.atual, {caminho: 1})
            self.assertFalse(r["ok"])
            self.assertIn("campo desconhecido", r["problemas"][0])
            self.assertIsNone(r["candidato"])

    def test_somente_cli(self):
        r = formulario.conferir(self.atual, {"dados.pasta": "/var/lib/outra"})
        self.assertFalse(r["ok"])
        self.assertIn("só pela linha de comando", r["problemas"][0])

    def test_lista_inteira(self):
        r = formulario.conferir(self.atual, {"administradores.ips": ["203.0.113.10", "198.51.100.0/24"],
                                             "web.sites_wordpress": [{"caminho": "/var/www/a", "usuario": "a"}]})
        self.assertTrue(r["ok"], r["problemas"])
        self.assertEqual(r["candidato"]["administradores"]["ips"], ["203.0.113.10/32", "198.51.100.0/24"])
        self.assertEqual(len(r["diferencas"]), 2)
        ruim = formulario.conferir(self.atual, {"administradores.ips": ["203.0.113.10", "isto não é ip"]})
        self.assertFalse(ruim["ok"])
        self.assertIn("IPs de administrador", ruim["problemas"][0])

    def test_regra_cruzada(self):
        r = formulario.conferir(self.atual, {"vigia.rapida_s": 60, "vigia.media_s": 30})
        self.assertFalse(r["ok"])
        self.assertIn("cadências", r["problemas"][0])

    def test_numero_nao_finito_vira_problema(self):
        for ruim in (float("inf"), float("-inf"), float("nan"), [float("inf")], {"a": [float("nan")]}):
            r = formulario.conferir(self.atual, {"ssh.limiar_falhas": ruim})
            self.assertFalse(r["ok"])
            self.assertIsNone(r["candidato"])
            self.assertIn("finito", r["problemas"][0])
            json.dumps(r, allow_nan=False)

    def test_nada_mudou(self):
        r = formulario.conferir(self.atual, {"ssh.limiar_falhas": 8})
        self.assertFalse(r["ok"])
        self.assertEqual(r["diferencas"], [])
        self.assertIn("Nada mudou", r["problemas"][0])
        self.assertFalse(formulario.conferir(self.atual, {})["ok"])

    def test_mudancas_que_nao_servem(self):
        self.assertFalse(formulario.conferir(self.atual, ["ssh.limiar_falhas"])["ok"])
        gigante = {f"x{i}": 1 for i in range(201)}
        r = formulario.conferir(self.atual, gigante)
        self.assertFalse(r["ok"])
        self.assertIn("demais", r["problemas"][0])

    def test_texto_enorme(self):
        enorme = "a" * 100000
        r = formulario.conferir(self.atual, {"backup.repositorio": "/" + enorme, "ollama.modelo": enorme,
                                             enorme: 1})
        self.assertFalse(r["ok"])
        self.assertTrue(all(len(p) < 1000 for p in r["problemas"]))
        r = formulario.conferir(self.atual, {"ollama.modelo": enorme})
        self.assertFalse(r["ok"])
        self.assertLess(len(json.dumps(r["problemas"])), 2000)

    def test_candidato_grande_demais(self):
        with mock.patch.object(contrato, "MAX_PEDIDO", 100):
            r = formulario.conferir(self.atual, {"ssh.limiar_falhas": 10})
        self.assertFalse(r["ok"])
        self.assertIn("grande demais", r["problemas"][0])


class TestValorESha(unittest.TestCase):
    def test_valor(self):
        atual = _atual()
        self.assertEqual(formulario.valor(atual, "ssh.limiar_falhas"), 8)
        self.assertEqual(formulario.valor(atual, "painel.conversa.ligada"), True)
        with self.assertRaises(KeyError):
            formulario.valor(atual, "ssh.nada")
        with self.assertRaises(KeyError):
            formulario.valor(atual, "ssh.limiar_falhas.mais")

    def test_sha(self):
        a, b = _atual(), _atual()
        self.assertEqual(formulario.sha(a), formulario.sha(b))
        self.assertEqual(formulario.sha(a), formulario.sha(config.padrao()))
        self.assertRegex(formulario.sha(a), r"^[0-9a-f]{64}$")
        b["ssh"]["limiar_falhas"] = 9
        self.assertNotEqual(formulario.sha(a), formulario.sha(b))


if __name__ == "__main__":
    unittest.main()
