"""Testes de guardiao/painel/demonstracao.py: os dados de mentira do modo de demonstração."""

from __future__ import annotations

import hashlib
import json
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from guardiao import config, modelos
from guardiao.painel import contrato, demonstracao
from guardiao.painel.demonstracao import FonteDemonstracao
from guardiao.painel.troca import ErroDeTroca

CATALOGO = Path(__file__).resolve().parent.parent / "guardiao" / "catalogo"
INICIO = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)


def _catalogo(nome: str) -> dict:
    return json.loads((CATALOGO / nome).read_text(encoding="utf-8"))


class Relogio:
    def __init__(self, inicio=INICIO):
        self.agora = inicio

    def __call__(self):
        return self.agora

    def andar(self, segundos: float) -> None:
        self.agora += timedelta(seconds=segundos)


class Sorteio:
    """Sorteio falso e previsível: bytes de um contador."""

    def __init__(self):
        self.n = 0

    def __call__(self, tamanho: int) -> bytes:
        self.n += 1
        return hashlib.sha256(str(self.n).encode()).digest()[:tamanho]


def nova(semente=7):
    relogio = Relogio()
    return FonteDemonstracao(relogio, Sorteio(), semente=semente), relogio


class TestInstantaneo(unittest.TestCase):
    def setUp(self):
        self.fonte, self.relogio = nova()

    def test_o_inicial_confere_com_o_contrato(self):
        d, idade = self.fonte.instantaneo()
        self.assertEqual(contrato.conferir_instantaneo(d), [])
        self.assertEqual(idade, 0.0)
        self.assertEqual(d["gerado_em"], "2026-12-11T12:00:00Z")
        self.assertEqual(len(d["eventos"]), 40)
        self.assertEqual(len(d["acoes"]), 60)
        self.assertEqual(sum(1 for e in d["eventos"] if e["gravidade"] == "critica"), 2)
        self.assertEqual(len({e["id"] for e in d["eventos"]}), 40)

    def test_anda_com_o_tempo_e_sempre_confere(self):
        anterior, _ = self.fonte.instantaneo()
        ids_iniciais = {e["id"] for e in anterior["eventos"]}
        for passo in (10, 60, 600, 7200, 30 * 3600):
            with self.subTest(passo=passo):
                self.relogio.agora = INICIO + timedelta(seconds=passo)
                d, idade = self.fonte.instantaneo()
                self.assertEqual(contrato.conferir_instantaneo(d), [])
                self.assertGreater(d["sequencia"], anterior["sequencia"])
                self.assertGreater(d["guardiao"]["ciclo"]["numero"], anterior["guardiao"]["ciclo"]["numero"])
                self.assertLessEqual(len(d["eventos"]), contrato.MAX_EVENTOS)
                self.assertLessEqual(len(d["acoes"]), contrato.MAX_ACOES)
                self.assertGreater(d["acoes"][0]["seq"], anterior["acoes"][0]["seq"] - (1 if passo == 10 else 0))
                if passo >= 600:
                    self.assertTrue({e["id"] for e in d["eventos"]} - ids_iniciais)
                    self.assertGreater(d["eventos"][0]["quando"], anterior["eventos"][0]["quando"])
                self.assertLessEqual(len(json.dumps(d, ensure_ascii=False).encode("utf-8")), contrato.MAX_INSTANTANEO)
                anterior = d
        self.assertEqual(len(d["eventos"]), contrato.MAX_EVENTOS)

    def test_sequencia_sobe_um_a_cada_10_s(self):
        d0, _ = self.fonte.instantaneo()
        self.relogio.andar(9)
        d1, idade = self.fonte.instantaneo()
        self.assertEqual(d1["sequencia"], d0["sequencia"])
        self.assertEqual(idade, 9.0)
        self.relogio.andar(1)
        d2, idade = self.fonte.instantaneo()
        self.assertEqual(d2["sequencia"], d0["sequencia"] + 1)
        self.assertEqual(idade, 0.0)
        self.assertNotEqual(d2["guardiao"]["ciclo"]["inicio"], d0["guardiao"]["ciclo"]["inicio"])

    def test_eventos_novos_nascem_entre_40_e_90_s(self):
        self.relogio.andar(3600)
        d, _ = self.fonte.instantaneo()
        novos = sorted(e["quando"] for e in d["eventos"] if e["quando"] > "2026-12-11T12:00:00Z")
        self.assertGreaterEqual(len(novos), 3600 // 90)
        self.assertLessEqual(len(novos), 3600 // 40)
        detectores = {e["detector"] for e in d["eventos"] if e["quando"] > "2026-12-11T12:00:00Z"}
        self.assertTrue({"DAC-01", "DPO-01", "DPE-01", "DWE-01", "DPR-01", "DAC-04"} <= detectores)
        for e in d["eventos"]:
            if e["detector"] == "DAC-01" and not e["do_diario"]:
                self.assertTrue(e["entidade"]["ip"].startswith(("198.51.100.", "203.0.113.")))

    def test_series_andam_e_tem_24_h(self):
        d0, _ = self.fonte.instantaneo()
        self.relogio.andar(120)
        d1, _ = self.fonte.instantaneo()
        for nome in contrato.SERIES:
            self.assertEqual(len(d0["series"]["dados"][nome]), contrato.MAX_PONTOS_SERIE)
        self.assertEqual(d0["series"]["dados"]["ssh_falhas"][2:], d1["series"]["dados"]["ssh_falhas"][:-2])
        self.assertNotEqual(d0["series"]["fim"], d1["series"]["fim"])
        # mais falhas de SSH de madrugada (Brasília) que à tarde
        falhas = d0["series"]["dados"]["ssh_falhas"]
        # o último ponto é 12:00 UTC (9 h em Brasília); 4 h de Brasília foi 5 h antes
        madrugada = sum(falhas[-1 - 300 - 30:-1 - 300 + 30])
        tarde = sum(falhas[-1 - 18 * 60 - 30:-1 - 18 * 60 + 30])  # 15 h de Brasília do dia anterior
        self.assertGreater(madrugada, tarde)

    def test_prazos_valendo_e_nft_diminuem(self):
        d0, _ = self.fonte.instantaneo()
        expiras = sorted(v["expira_em"] for v in d0["valendo"])
        self.assertEqual(expiras, ["2026-12-11T12:12:00Z", "2026-12-11T12:50:00Z"])
        restantes0 = sorted(i["dados"]["restante_s"] for i in d0["fatos"]["nft_elemento"]["itens"])
        self.relogio.andar(60)
        d1, _ = self.fonte.instantaneo()
        restantes1 = sorted(i["dados"]["restante_s"] for i in d1["fatos"]["nft_elemento"]["itens"])
        self.assertEqual(restantes0, [720, 3000])
        self.assertEqual(restantes1, [660, 2940])
        self.assertEqual(d1["contagens"]["bloqueios"], 2)

    def test_cpu_dos_processos_varia(self):
        d0, _ = self.fonte.instantaneo()
        self.relogio.andar(10)
        d1, _ = self.fonte.instantaneo()
        cpu0 = [i["dados"]["cpu_pct"] for i in d0["fatos"]["processo"]["itens"]]
        cpu1 = [i["dados"]["cpu_pct"] for i in d1["fatos"]["processo"]["itens"]]
        self.assertNotEqual(cpu0, cpu1)

    def test_conteudo_pedido(self):
        d, _ = self.fonte.instantaneo()
        f = d["fatos"]
        self.assertEqual(d["guardiao"]["modo"], "observar")
        self.assertEqual(d["guardiao"]["falta_para_proteger"], ["ensaio feito"])
        self.assertIsNotNone(d["guardiao"]["linha_de_base"]["aprovada_em"])
        self.assertTrue(d["guardiao"]["telegram"]["configurado"])
        self.assertEqual((d["cerebro"]["modelo"], d["cerebro"]["liberadas"]), ("qwen3:4b", ["P-00"]))
        self.assertEqual(f["maquina"]["itens"][0]["dados"]["hostname"], "servidor-exemplo")
        quantos = {"disco": 2, "escuta": 13, "conexao_saida": 8, "processo": 60, "sessao": 2, "usuario": 6,
                   "chave_autorizada": 3, "agendamento": 14, "servico": 5, "nft_elemento": 2, "conteiner": 6,
                   "ollama_modelo": 2, "certificado": 3, "fail2ban_jaula": 1}
        for tipo, n in quantos.items():
            self.assertEqual(len(f[tipo]["itens"]), n, tipo)
        self.assertEqual(f["processo"]["total"], 187)
        for tipo, n in {"cliente_ia": 2, "arquivo_agente": 2, "chave_ia": 2}.items():
            self.assertEqual(len(f[tipo]["itens"]), n, tipo)
        portas = {i["dados"]["porta"] for i in f["escuta"]["itens"]}
        self.assertTrue({22, 80, 443, 3306, 5432, 6379, 11434, 8787, 8080} <= portas)
        self.assertEqual(sum(1 for i in f["conteiner"]["itens"] if i["dados"]["docker_sock"]), 1)
        self.assertIn(9, [i["dados"]["dias_restantes"] for i in f["certificado"]["itens"]])
        self.assertEqual(f["backup"]["itens"][0]["dados"]["idade_h"], 7)
        self.assertEqual(f["pacotes"]["itens"][0]["dados"]["pendentes_seguranca"], 4)
        self.assertEqual(f["lynis"]["itens"][0]["dados"]["indice"], 71)
        self.assertEqual(f["crowdsec"]["itens"][0]["dados"]["estado"], "ausente")
        self.assertTrue(f["tabela_guardiao"]["itens"][0]["dados"]["presente"])
        for tipo in ("redis", "pg_hba_regra", "mysql_conta", "auditd", "fail2ban", "wp_site", "protecao", "firewall"):
            self.assertIn(tipo, f)
        self.assertEqual(d["base"]["diferencas"]["total"], 2)
        self.assertIn("ferramenta ausente", d["noturna"]["erros"].values())
        registros = {a["registro"] for a in d["acoes"]}
        self.assertTrue({"faria", "feito", "desfeito", "negado", "expirado", "modo", "base_aprovada"} <= registros)
        quandos = [e["quando"] for e in d["eventos"]]
        self.assertEqual(quandos, sorted(quandos, reverse=True))
        self.assertGreaterEqual(min(quandos), "2026-12-10T12:00:00Z")

    def test_bloco_ia(self):
        d, _ = self.fonte.instantaneo()
        ia = d["ia"]
        self.assertEqual(contrato.conferir_instantaneo(d), [])
        self.assertEqual([(s["servico"], s["porta"], s["publico"], s["aceito"]) for s in ia["servicos"]],
                         [("n8n", 5678, True, False), ("ollama", 11434, False, False)])
        self.assertEqual([(c["exe"], c["aceito"]) for c in ia["clientes"]],
                         [("/tmp/.cache/kworkerd", False), ("/usr/bin/python3.12", True)])
        self.assertEqual([m["nome"] for m in ia["modelos"]], ["qwen3:4b", "nomic-embed-text:latest"])
        self.assertEqual(ia["agentes"], [{"caminho": "/home/deploy/projeto/CLAUDE.md", "classe": "regras",
                                          "motivos": ["texto_invisivel", "comando_de_rede"]}])
        self.assertTrue(ia["chaves"][0]["exposta_na_web"])
        # o cliente estranho é ocasional: some e volta
        self.relogio.andar(30 * 10)
        d2, _ = self.fonte.instantaneo()
        self.assertEqual([c["exe"] for c in d2["ia"]["clientes"]], ["/usr/bin/python3.12"])
        self.relogio.andar(60 * 10)
        d3, _ = self.fonte.instantaneo()
        self.assertEqual(len(d3["ia"]["clientes"]), 2)

    def test_fatos_seguem_o_catalogo(self):
        catalogo = {t["tipo"]: t for t in _catalogo("fatos.json")["tipos"]}
        d, _ = self.fonte.instantaneo()
        for tipo, bloco in d["fatos"].items():
            self.assertIn(tipo, catalogo)
            self.assertEqual(catalogo[tipo]["natureza"], "estado")
            chaves = [i["chave"] for i in bloco["itens"]]
            self.assertEqual(len(chaves), len(set(chaves)), tipo)
            for item in bloco["itens"]:
                with self.subTest(tipo=tipo, chave=item["chave"]):
                    self.assertLessEqual(set(item["dados"]), set(catalogo[tipo]["campos"]))
                    fato = modelos.Fato(tipo=tipo, chave=item["chave"], dados=item["dados"],
                                        quando=bloco["quando"], fonte=catalogo[tipo]["coletor"],
                                        hostil=tuple(item["hostis"]))
                    self.assertEqual(modelos.problemas_do_fato(fato), [])

    def test_detectores_acoes_e_verificacoes_existem(self):
        detectores = {x["id"] for x in _catalogo("detectores.json")["detectores"]}
        acoes = {x["tipo"] for x in _catalogo("acoes.json")["acoes"]}
        verificacoes = [x["id"] for x in _catalogo("verificacoes.json")["verificacoes"]]
        self.relogio.andar(4 * 3600)
        d, _ = self.fonte.instantaneo()
        for e in d["eventos"]:
            self.assertIn(e["detector"], detectores)
            if e["decisao"]:
                self.assertLessEqual(set(e["decisao"]["acoes"]), acoes)
        for a in d["acoes"] + d["valendo"]:
            if a["tipo"] is not None:
                self.assertIn(a["tipo"], acoes)
        resultados = d["checklist"]["resultados"]
        self.assertEqual([r["id"] for r in resultados], verificacoes)
        self.assertEqual(len(resultados), 106)
        self.assertEqual(d["checklist"]["resumo"], {"passou": 66, "falhou": 28, "nao_se_aplica": 8, "erro": 4})

    def test_textos_do_invasor_presentes(self):
        for passo in (0, 30 * 3600):
            self.relogio.agora = INICIO + timedelta(seconds=passo)
            d, _ = self.fonte.instantaneo()
            texto = json.dumps(d, ensure_ascii=False)
            with self.subTest(passo=passo):
                self.assertIn("<img src=x onerror=alert('xss')>", texto)
                self.assertIn("foto.php\"><svg onload=alert(2)>", json.loads(texto)["fatos"]["upload_suspeito"]
                              ["itens"][0]["dados"]["nome"])
                usuarios = [e["hostil"].get("usuario") for e in d["eventos"] if e["detector"] == "DAC-01"]
                self.assertIn("admin'--<script>alert(1)</script>", usuarios)
        cmds = [i["dados"]["cmdline"] for i in d["fatos"]["processo"]["itens"]]
        self.assertIn(demonstracao.CMD_HOSTIL, cmds)

    def test_determinismo(self):
        outra, relogio = nova()
        for passo in (0, 3700):
            self.relogio.agora = relogio.agora = INICIO + timedelta(seconds=passo)
            self.assertEqual(self.fonte.instantaneo(), outra.instantaneo())
        diferente, relogio = nova(semente=8)
        self.assertNotEqual(diferente.instantaneo()[0]["eventos"], FonteDemonstracao(Relogio(), Sorteio(), 7)
                            .instantaneo()[0]["eventos"])

    def test_semente_do_sorteio(self):
        a = FonteDemonstracao(Relogio(), lambda n: b"\x05" * n)
        b = FonteDemonstracao(Relogio(), lambda n: b"\x05" * n)
        self.assertEqual(a.semente, b.semente)
        self.assertEqual(a.instantaneo(), b.instantaneo())

    def test_relogio_para_tras_nao_quebra(self):
        self.relogio.andar(-100)
        d, idade = self.fonte.instantaneo()
        self.assertEqual(contrato.conferir_instantaneo(d), [])
        self.assertEqual(d["sequencia"], demonstracao.SEQUENCIA_INICIAL)
        self.assertEqual(idade, 0.0)

    def test_rapido(self):
        self.relogio.andar(30 * 3600)
        comeco = time.perf_counter()
        self.fonte.instantaneo()
        self.assertLess(time.perf_counter() - comeco, 0.5)

    def test_quem_mexe_no_resultado_nao_estraga_o_proximo(self):
        d, _ = self.fonte.instantaneo()
        d["config"]["painel"]["porta"] = 1
        d["eventos"].clear()
        d2, _ = self.fonte.instantaneo()
        self.assertEqual(len(d2["eventos"]), 40)
        self.assertNotEqual(d2["config"]["painel"]["porta"], 1)


class TestConfig(unittest.TestCase):
    def test_config_com_painel_e_sha_certo(self):
        fonte, _ = nova()
        c = fonte.config()
        self.assertEqual(set(c), {"config", "config_sha"})
        self.assertIn("painel", c["config"])
        self.assertEqual(c["config_sha"], hashlib.sha256(modelos.canonico(c["config"]).encode("utf-8")).hexdigest())
        self.assertEqual(c["config_sha"], fonte.instantaneo()[0]["config_sha"])
        config.validar(c["config"])  # o config de exemplo, com a seção do painel, é aceito

    def test_sem_o_arquivo_usa_o_minimo(self):
        with mock.patch.object(demonstracao, "_RAIZ", Path("/nao/existe")):
            c = demonstracao._carregar_config()
        self.assertEqual(c["painel"]["porta"], contrato.PORTA_PADRAO)
        self.assertEqual(c["versao"], 1)

    def test_catalogo_ausente_da_checklist_vazia(self):
        with mock.patch.object(demonstracao, "_CATALOGO", Path("/nao/existe")):
            self.assertEqual(demonstracao._carregar_verificacoes(), [])


class TestPedidos(unittest.TestCase):
    def setUp(self):
        self.fonte, self.relogio = nova()

    def test_comando_com_confirmacao(self):
        id_ = self.fonte.deixar("desbloquear", {"ip": "203.0.113.9"})
        self.assertRegex(id_, r"^[0-9a-f]{32}$")
        [r] = self.fonte.respostas([id_])
        self.assertTrue(contrato.resposta_valida(r))
        self.assertEqual(r["estado"], "aguardando_confirmacao")
        d, _ = self.fonte.instantaneo()
        self.assertEqual(contrato.conferir_instantaneo(d), [])
        [p] = d["pendencias"]
        self.assertEqual((p["tipo"], p["id_pedido"]), ("desbloquear", id_))
        self.assertIn("203.0.113.9", p["mudancas"][0])
        self.relogio.andar(15)
        [r] = self.fonte.respostas([id_])
        self.assertEqual(r["estado"], "atendido")
        self.assertEqual(r["texto"], demonstracao.TEXTO_FEITO)
        self.assertEqual(self.fonte.instantaneo()[0]["pendencias"], [])

    def test_uma_pendencia_por_vez_e_cancelamento(self):
        primeiro = self.fonte.deixar("modo", {"modo": "proteger"})
        segundo = self.fonte.deixar("parar", {})
        self.assertEqual(self.fonte.respostas([segundo])[0]["estado"], "recusado")
        cancelar = self.fonte.deixar("cancelar_pendencia", {})
        [r] = self.fonte.respostas([primeiro])
        self.assertEqual((r["estado"], r["texto"]), ("recusado", demonstracao.TEXTO_CANCELADO))
        self.assertEqual(self.fonte.instantaneo()[0]["pendencias"], [])
        self.assertEqual(self.fonte.respostas([cancelar]), [])
        self.relogio.andar(2)
        self.assertEqual(self.fonte.respostas([cancelar])[0]["estado"], "atendido")

    def test_comando_direto(self):
        id_ = self.fonte.deixar("testar_alerta", {})
        self.assertEqual(self.fonte.respostas([id_]), [])
        self.relogio.andar(2)
        [r] = self.fonte.respostas([id_])
        self.assertEqual((r["estado"], r["comando"]), ("atendido", "testar_alerta"))
        self.assertTrue(contrato.resposta_valida(r))

    def test_explicar(self):
        id_ = self.fonte.deixar("explicar", {"pergunta": "o que é isto?"})
        self.relogio.andar(3)
        self.assertEqual(self.fonte.respostas([id_]), [])
        self.relogio.andar(1)
        [r] = self.fonte.respostas([id_])
        self.assertEqual(r["estado"], "atendido")
        self.assertTrue(r["texto"].startswith("(demonstração)"))

    def test_comando_invalido(self):
        for comando in ("formatar_disco", None, "confirmar"):
            with self.assertRaises(ErroDeTroca):
                self.fonte.deixar(comando, {})
        with self.assertRaises(ErroDeTroca):
            self.fonte.deixar("retomar", "nao e dict")
        with self.assertRaises(ErroDeTroca):
            self.fonte.deixar("retomar", {"x": object()})
        with self.assertRaises(ErroDeTroca):
            self.fonte.deixar("config_aplicar", {"config": "x" * (contrato.MAX_PEDIDO + 1)})

    def test_respostas_ignora_ids_estranhos_e_vencem(self):
        id_ = self.fonte.deixar("retomar", {})
        self.assertEqual(self.fonte.respostas(["../x", 5, "f" * 32]), [])
        self.relogio.andar(contrato.VALIDADE_RESPOSTA_S + 1)
        self.assertEqual(self.fonte.respostas([id_]), [])

    def test_memoria_limitada(self):
        for _ in range(contrato.MAX_RESPOSTAS + 5):
            self.fonte.deixar("retomar", {})
        self.assertEqual(len(self.fonte._pedidos), contrato.MAX_RESPOSTAS)

    def test_texto_hostil_do_argumento_e_limpo(self):
        self.fonte.deixar("desbloquear", {"ip": "1.2.3.4\x07‮" + "x" * 300})
        [p] = self.fonte.instantaneo()[0]["pendencias"]
        self.assertNotIn("\x07", p["mudancas"][0])
        self.assertLess(len(p["mudancas"][0]), 120)

    def test_vitais_brutos(self):
        self.assertIsNone(self.fonte.vitais_brutos())


if __name__ == "__main__":
    unittest.main()
