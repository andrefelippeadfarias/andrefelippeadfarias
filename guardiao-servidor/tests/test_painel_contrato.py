"""O contrato do painel: o exemplo oficial confere, e cada desvio é acusado."""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from guardiao import config, modelos
from guardiao.painel import contrato

EXEMPLO = Path(__file__).resolve().parent / "amostras" / "painel" / "instantaneo.exemplo.json"


def exemplo() -> dict:
    return json.loads(EXEMPLO.read_text(encoding="utf-8"))


class TestExemplo(unittest.TestCase):
    def test_o_exemplo_oficial_confere(self):
        self.assertEqual(contrato.conferir_instantaneo(exemplo()), [])

    def test_o_exemplo_cabe_no_limite(self):
        self.assertLess(EXEMPLO.stat().st_size, contrato.MAX_INSTANTANEO)

    def test_tipos_de_fato_do_exemplo_existem_no_catalogo(self):
        for tipo in exemplo()["fatos"]:
            with self.subTest(tipo):
                self.assertIn(tipo, modelos.ids_do_catalogo("fatos"))

    def test_campos_dos_fatos_do_exemplo_existem_no_catalogo(self):
        for tipo, bloco in exemplo()["fatos"].items():
            campos = set(modelos.tipo_de_fato(tipo)["campos"])
            for item in bloco["itens"]:
                with self.subTest(tipo=tipo, chave=item["chave"]):
                    self.assertEqual(set(item["dados"]) - campos, set())

    def test_campos_hostis_do_exemplo_sao_os_do_catalogo(self):
        for tipo, bloco in exemplo()["fatos"].items():
            do_catalogo = set(modelos.tipo_de_fato(tipo).get("hostis") or ())
            for item in bloco["itens"]:
                with self.subTest(tipo=tipo, chave=item["chave"]):
                    self.assertEqual(set(item["hostis"]), do_catalogo & set(item["dados"]))

    def test_detectores_e_verificacoes_do_exemplo_existem(self):
        d = exemplo()
        for evento in d["eventos"]:
            self.assertIn(evento["detector"], modelos.ids_do_catalogo("detectores"))
        for resultado in d["checklist"]["resultados"]:
            self.assertIn(resultado["id"], modelos.ids_do_catalogo("verificacoes"))

    def test_o_exemplo_traz_texto_de_invasor_para_os_testes_da_tela(self):
        texto = json.dumps(exemplo(), ensure_ascii=False)
        for isca in ("<img src=x onerror=alert(1)>", "<script>alert(2)</script>", "<svg onload=alert(4)>",
                     "onerror=alert(5)", "<i>teste</i>"):
            self.assertIn(isca, texto)

    def test_o_exemplo_traz_uma_pendencia_sem_codigo(self):
        pendencias = exemplo()["pendencias"]
        self.assertEqual(len(pendencias), 1)
        self.assertNotIn("codigo", pendencias[0])


class TestConferidor(unittest.TestCase):
    def acusa(self, mexer, trecho: str):
        d = exemplo()
        mexer(d)
        problemas = contrato.conferir_instantaneo(d)
        self.assertTrue(any(trecho in p for p in problemas), problemas)

    def test_nao_e_objeto(self):
        for valor in (None, [], "x", 3):
            self.assertTrue(contrato.conferir_instantaneo(valor))

    def test_chave_faltando_e_chave_sobrando(self):
        self.acusa(lambda d: d.pop("eventos"), "falta a chave eventos")
        self.acusa(lambda d: d.update(segredo="x"), "chave fora do contrato")
        self.acusa(lambda d: d["guardiao"].pop("modo"), "falta a chave modo")
        self.acusa(lambda d: d["guardiao"]["ciclo"].update(extra=1), "chave fora do contrato")

    def test_formas(self):
        self.acusa(lambda d: d.update(sequencia="1"), "sequencia: esperado int")
        self.acusa(lambda d: d.update(sequencia=True), "sequencia: esperado int")
        self.acusa(lambda d: d.update(gerado_em="ontem"), "gerado_em: esperado instante")
        self.acusa(lambda d: d["guardiao"].update(parado="sim"), "guardiao.parado")
        self.acusa(lambda d: d["guardiao"]["proprio"].update(cpu_s=float("nan")), "guardiao.proprio.cpu_s")
        self.acusa(lambda d: d.update(versao=2), "versao: esperado 1")
        self.acusa(lambda d: d.update(sequencia=-1), "sequencia")
        self.acusa(lambda d: d.update(config_sha="abc"), "config_sha")

    def test_listas_fechadas(self):
        self.acusa(lambda d: d["guardiao"].update(modo="turbo"), "guardiao.modo")
        self.acusa(lambda d: d["guardiao"].update(modo_guardado="parado"), "guardiao.modo_guardado")
        self.acusa(lambda d: d["eventos"][0].update(gravidade="gravíssima"), "gravidade")
        self.acusa(lambda d: d["acoes"][0].update(registro="inventado"), "registro")
        self.acusa(lambda d: d["checklist"]["resultados"][0].update(veredito="talvez"), "veredito")

    def test_itens_das_listas(self):
        self.acusa(lambda d: d["eventos"][0].pop("titulo"), "eventos[0]: falta a chave titulo")
        self.acusa(lambda d: d["eventos"].append("texto"), "esperado objeto")
        self.acusa(lambda d: d["eventos"][0]["decisao"].pop("origem"), "eventos[0].decisao")
        self.acusa(lambda d: d["valendo"][0].update(expira_em=5), "valendo[0].expira_em")
        self.acusa(lambda d: d["acoes"][0].update(seq="9"), "acoes[0].seq")

    def test_tetos(self):
        self.acusa(lambda d: d.update(eventos=[copy.deepcopy(d["eventos"][0]) for _ in range(301)]), "eventos: mais de 300")
        self.acusa(lambda d: d["fatos"]["maquina"].update(itens=[copy.deepcopy(d["fatos"]["maquina"]["itens"][0])
                                                               for _ in range(201)], total=201), "mais de 200 itens")
        self.acusa(lambda d: d["fatos"]["processo"].update(total=1), "total: menor")

    def test_fatos(self):
        self.acusa(lambda d: d["fatos"].update({"Tipo Ruim": d["fatos"]["maquina"]}), "nome de tipo inválido")
        self.acusa(lambda d: d["fatos"]["processo"]["itens"][0].update(hostis=["nao_existe"]), "hostis")
        self.acusa(lambda d: d["fatos"]["processo"]["itens"][0]["dados"].update(cmdline="x" * 201), "hostis")
        self.acusa(lambda d: d["fatos"]["maquina"].pop("total"), "falta a chave total")

    def test_hostil_do_evento_tem_teto(self):
        self.acusa(lambda d: d["eventos"][0]["hostil"].update(cmdline="x" * 201), "eventos[0].hostil")
        self.acusa(lambda d: d["eventos"][0].pop("do_diario"), "falta a chave do_diario")

    def test_series(self):
        self.acusa(lambda d: d["series"].update(passo_s=10), "series.passo_s")
        self.acusa(lambda d: d["series"]["dados"].pop("eventos"), "falta a série eventos")
        self.acusa(lambda d: d["series"]["dados"].update(inventada=[1]), "série fora do contrato")
        self.acusa(lambda d: d["series"]["dados"]["eventos"].append(1), "mesmo tamanho")
        self.acusa(lambda d: d["series"]["dados"].update(eventos=[-1] * 120), "series.dados.eventos")
        self.acusa(lambda d: d["series"]["dados"].update({n: [0] * 1441 for n in contrato.SERIES}), "inteiros")

    def test_textos(self):
        self.acusa(lambda d: d["eventos"][0]["resumo"].update(nota="linha\x00oculta"), "caractere de controle")
        self.acusa(lambda d: d["eventos"][0]["resumo"].update(nota="\x1b[31mvermelho"), "caractere de controle")
        self.acusa(lambda d: d["config"].update(texto="x" * 9000), "grande demais")
        self.acusa(lambda d: d["config"].update(obj=object()), "tipo fora do JSON")
        fundo: dict = {}
        ponta = fundo
        for _ in range(12):
            ponta["a"] = {}
            ponta = ponta["a"]
        self.acusa(lambda d: d["config"].update(fundo=fundo), "aninhado demais")

    def test_pendencias(self):
        pendencia = {"tipo": "config", "id_pedido": "f" * 32, "criada_em": "2026-12-11T12:00:00Z",
                     "expira_em": "2026-12-11T12:10:00Z", "mudancas": ["ssh.limiar_falhas"]}
        d = exemplo()
        d["pendencias"] = [dict(pendencia)]
        self.assertEqual(contrato.conferir_instantaneo(d), [])
        self.acusa(lambda d: d["pendencias"][0].update(codigo="123456"), "chave fora do contrato")
        self.acusa(lambda d: d["pendencias"].append(dict(pendencia, id_pedido="curto")), "id_pedido")

    def test_bloco_ia_e_opcional(self):
        d = exemplo()
        self.assertIn("ia", d)
        del d["ia"]
        self.assertEqual(contrato.conferir_instantaneo(d), [])

    def test_bloco_ia(self):
        self.acusa(lambda d: d.update(ia=[]), "ia: esperado dict")
        self.acusa(lambda d: d["ia"].pop("iscas"), "ia: falta a chave iscas")
        self.acusa(lambda d: d["ia"].update(extra=1), "ia: chave fora do contrato")
        self.acusa(lambda d: d["ia"].update(quando="ontem"), "ia.quando")
        self.acusa(lambda d: d["ia"]["servicos"][0].update(publico="sim"), "ia.servicos[0].publico")
        self.acusa(lambda d: d["ia"]["servicos"][0].update(cmdline="x"), "ia.servicos[0]: chave fora do contrato")
        self.acusa(lambda d: d["ia"]["clientes"][0].pop("aceito"), "ia.clientes[0]: falta a chave aceito")
        self.acusa(lambda d: d["ia"]["chaves"][0].update(valor="sk-x"), "ia.chaves[0]: chave fora do contrato")
        self.acusa(lambda d: d["ia"]["chaves"][0].update(familias=[1]), "ia.chaves[0].familias")
        self.acusa(lambda d: d["ia"]["agentes"][0].update(motivos=["inventado"]), "ia.agentes[0].motivos")
        self.acusa(lambda d: d["ia"].update(agentes_total=0), "ia.agentes_total")
        self.acusa(lambda d: d["ia"].update(iscas=-1), "ia.iscas")
        self.acusa(lambda d: d["ia"].update(modelos=[copy.deepcopy(d["ia"]["modelos"][0]) for _ in range(51)]),
                   "ia.modelos: mais de 50")
        self.acusa(lambda d: d["ia"]["agentes"][0].update(caminho="a\x00b"), "caractere de controle")

    def test_regressao_v3_06_valores_fora_do_dominio(self):
        self.acusa(lambda d: d["ia"]["servicos"][0].update(servico="<b>x</b>"), "ia.servicos[0].servico")
        self.acusa(lambda d: d["ia"]["servicos"][0].update(porta=-5), "ia.servicos[0].porta")
        self.acusa(lambda d: d["ia"]["servicos"][0].update(porta=0), "ia.servicos[0].porta")
        self.acusa(lambda d: d["ia"]["servicos"][0].update(porta=65536), "ia.servicos[0].porta")
        self.acusa(lambda d: d["ia"]["servicos"][0].update(alcance="<x>"), "ia.servicos[0].alcance")
        self.acusa(lambda d: d["ia"]["servicos"][0].update(proto="icmp"), "ia.servicos[0].proto")
        self.acusa(lambda d: d["ia"]["chaves"][0].update(familias=["<script>"]), "ia.chaves[0].familias")
        self.acusa(lambda d: d["ia"]["clientes"][0].update(conexoes=0), "ia.clientes[0].conexoes")
        for alcance in contrato.ALCANCES_IA:
            d = exemplo()
            d["ia"]["servicos"][0].update(alcance=alcance, porta=65535, proto="udp")
            self.assertEqual(contrato.conferir_instantaneo(d), [], alcance)

    def test_o_exemplo_traz_o_quadro_de_ia_completo(self):
        ia = exemplo()["ia"]
        self.assertTrue(any(s["publico"] and not s["aceito"] for s in ia["servicos"]))
        self.assertTrue(any(not c["aceito"] for c in ia["clientes"]))
        self.assertTrue(any(c["exposta_na_web"] for c in ia["chaves"]))
        self.assertTrue(any("texto_invisivel" in a["motivos"] for a in ia["agentes"]))

    def test_no_maximo_50_problemas(self):
        d = exemplo()
        d["eventos"] = ["x"] * 200
        self.assertLessEqual(len(contrato.conferir_instantaneo(d)), 50)


class TestPedidosERespostas(unittest.TestCase):
    PEDIDO = {"id": "0123456789abcdef0123456789abcdef", "comando": "desbloquear", "argumentos": {"ip": "203.0.113.9"},
              "quando": "2026-12-11T12:00:00Z"}
    RESPOSTA = {"id": "0123456789abcdef0123456789abcdef", "comando": "desbloquear", "quando": "2026-12-11T12:00:09Z",
                "estado": "atendido", "texto": "desbloqueado: 203.0.113.9"}

    def test_pedido(self):
        self.assertTrue(contrato.pedido_valido(dict(self.PEDIDO)))
        for mexida in ({"id": "curto"}, {"id": "G" * 32}, {"comando": "ensaio"}, {"comando": "registrar_avaliacao"},
                       {"comando": 5}, {"argumentos": []}, {"quando": "agora"}, {"extra": 1}):
            with self.subTest(mexida):
                self.assertFalse(contrato.pedido_valido({**self.PEDIDO, **mexida}))
        sem = dict(self.PEDIDO)
        sem.pop("quando")
        self.assertFalse(contrato.pedido_valido(sem))
        self.assertFalse(contrato.pedido_valido("texto"))

    def test_resposta(self):
        self.assertTrue(contrato.resposta_valida(dict(self.RESPOSTA)))
        for mexida in ({"estado": "talvez"}, {"texto": "a\x00b"}, {"texto": "x" * 9000}, {"id": "x"}, {"comando": "rm"},
                       {"extra": 1}):
            with self.subTest(mexida):
                self.assertFalse(contrato.resposta_valida({**self.RESPOSTA, **mexida}))

    def test_listas_de_comandos(self):
        self.assertEqual(len(set(contrato.COMANDOS_DO_PAINEL)), len(contrato.COMANDOS_DO_PAINEL))
        self.assertEqual(set(contrato.COMANDOS_DO_PAINEL), set(contrato.COMANDOS_COM_CONFIRMACAO)
                         | set(contrato.COMANDOS_DIRETOS) | set(contrato.COMANDOS_INTERNOS))
        self.assertLessEqual(set(contrato.COMANDOS_SO_DO_PAINEL), set(contrato.COMANDOS_DO_PAINEL))
        # Confirmar e cancelar nunca vêm do painel: é o outro canal.
        self.assertEqual(set(contrato.COMANDOS_DE_CONFIRMACAO) & set(contrato.COMANDOS_DO_PAINEL), set())

    def test_tudo_o_que_afrouxa_a_protecao_pede_confirmacao(self):
        for comando in ("config_aplicar", "aprovar_base", "parar", "modo", "soltar_tudo", "isolar", "desbloquear",
                        "desfazer"):
            with self.subTest(comando):
                self.assertIn(comando, contrato.COMANDOS_COM_CONFIRMACAO)
        # Os comandos antigos do vigia que o painel pode pedir sem confirmação só apertam ou não mudam a proteção.
        from guardiao import principal
        antigos_diretos = set(contrato.COMANDOS_DIRETOS) & set(principal.COMANDOS)
        self.assertEqual(antigos_diretos, {"retomar", "encerrar", "testar_alerta"})
        # O ensaio do firewall e a avaliação do modelo ficam só na linha de comando.
        self.assertNotIn("ensaio", contrato.COMANDOS_DO_PAINEL)
        self.assertNotIn("registrar_avaliacao", contrato.COMANDOS_DO_PAINEL)

    def test_o_painel_nunca_escuta_fora_do_servidor(self):
        self.assertEqual(contrato.ENDERECO, "127.0.0.1")

    def test_somente_cli_protege_os_segredos_e_o_proprio_painel(self):
        for chave in ("telegram.arquivo_token", "telegram.id_dono", "ollama.url", "painel.ligado", "painel.porta",
                      "painel.conta", "painel.pasta_troca"):
            self.assertIn(chave, contrato.SOMENTE_CLI)
        # As chaves que já existem no config têm de existir de verdade (as de `painel.` chegam com a seção nova).
        conhecidas = config.chaves()
        for chave in contrato.SOMENTE_CLI:
            if not chave.startswith("painel."):
                with self.subTest(chave):
                    self.assertIn(chave, conhecidas)


if __name__ == "__main__":
    unittest.main()
