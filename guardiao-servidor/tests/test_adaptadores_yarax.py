from __future__ import annotations

from guardiao import higiene, modelos
from guardiao.adaptadores import yarax
from tests.base import Base

R = "reais/yara-x/"
M = "adaptadores/yarax/"
P = "/tmp/claude-0/s/134226392302/scratchpad/amostras-trabalho/yara/arquivos/"
SUSPEITO = P + "suspeito.php"
ESPACO = higiene.caminho_seguro(P + "nome com espaco e 'aspas'.php")


class TestAnalisador(Base):
    def test_lista_real(self):
        por, ruins = yarax._analisar(self.amostra(R + "scan-list.ndjson").decode())
        self.assertEqual(ruins, 0)
        self.assertEqual(por[SUSPEITO], [("Guardiao_Teste_Marca", None, [])])
        self.assertEqual(por[P + "limpo.php"], [])
        self.assertEqual([r[0] for r in por[ESPACO]], ["Guardiao_Teste_Marca", "Guardiao_Teste_Eval_Base64"])
        por15, _ = yarax._analisar(self.amostra(R + "v1.15.0-scan-list-sem-cpu-limit.ndjson").decode())
        self.assertEqual(por15, por)

    def test_vazio_e_inexistente(self):
        self.assertEqual(yarax._analisar(self.amostra(R + "scan-arquivo-inexistente.ndjson").decode()), ({}, 0))
        self.assertEqual(yarax._analisar(None), ({}, 0))

    def test_misturado(self):
        por, ruins = yarax._analisar(self.amostra(M + "scan-misturado-nao-verificada.ndjson").decode())
        self.assertEqual(ruins, 3)
        self.assertEqual(por["/var/www/loja/wp-content/uploads/a.php"], [("Webshell_X", "ws", ["webshell", "php"])])
        self.assertEqual(por["/var/www/c.php"], [("Rok", None, [])])


class TestColeta(Base):
    def coletar(self, memoria, **kw):
        c = yarax.coletar(self.amb.leitor, self.cfg, self.agora, memoria=memoria, **kw)
        self.assertEqual(c.descartados, {})
        return c

    def regras(self):
        self.sim.arquivo(yarax.REGRAS + "/webshell.yar", "rule x { condition: true }")
        self.sim.arquivo(yarax.REGRAS + "/LEIAME", "x")

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def test_lista_real(self):
        self.regras()
        self.sim.programar("yr_lista", self.amostra(R + "scan-list.ndjson").decode(),
                           erro=self.amostra(R + "scan-list.ndjson.stderr").decode())
        mem = {"pedidos": [SUSPEITO, P + "limpo.php", ESPACO, SUSPEITO, "relativo"],
               "lista": "/var/lib/guardiao/yr-lista.txt"}
        c = self.coletar(mem)
        self.assertEqual(c.erros, {})
        achados = self.por(c, "yara_achado")
        self.assertEqual(len(achados), 3)
        self.assertEqual(achados[modelos.chave_de(SUSPEITO, "Guardiao_Teste_Marca")]["arquivo"], SUSPEITO)
        estado = self.por(c, "yarax")["yarax"]
        self.assertEqual((estado["estado"], estado["regras"], estado["varridos"]), ("ok", 1, 3))
        self.assertEqual(estado["executado_em"], c.quando)
        self.assertEqual(mem["pedidos"], [])
        self.assertNotIn("lista", mem)
        self.assertEqual(self.sim.comandos("yr_lista")[0].args["lista"], "/var/lib/guardiao/yr-lista.txt")
        # sem pedidos: os achados continuam (lista de estado completa) e nada roda
        c = self.coletar(mem)
        self.assertEqual(len(self.por(c, "yara_achado")), 3)
        self.assertEqual(len(self.sim.comandos()), 1)
        # suspeito limpo agora: o achado dele sai
        self.sim.programar("yr_arquivo", self.amostra(R + "scan-limpo.ndjson").decode().replace("limpo.php", "suspeito.php"))
        mem["pedidos"] = [SUSPEITO]
        c = self.coletar(mem)
        self.assertEqual(len(self.por(c, "yara_achado")), 2)

    def test_um_por_um_sem_lista(self):
        self.regras()
        self.sim.programar("yr_arquivo", self.amostra(R + "scan-sem-cpu-limit-casou.ndjson").decode(), args={"arquivo": SUSPEITO})
        self.sim.programar("yr_arquivo", "", erro=self.amostra(R + "scan-arquivo-inexistente.ndjson.stderr").decode())
        mem = {"pedidos": [SUSPEITO, "/var/www/sumiu.php", "/etc/shadow"]}
        c = self.coletar(mem)
        self.assertEqual(len(self.por(c, "yara_achado")), 1)
        self.assertEqual(len(self.sim.comandos("yr_arquivo")), 2)
        self.assertEqual(mem["pedidos"], [])

    def test_ausente(self):
        self.regras()
        mem = {"pedidos": [SUSPEITO]}
        c = self.coletar(mem)
        self.assertEqual(self.por(c, "yarax")["yarax"]["estado"], "ausente")
        self.assertEqual(set(c.coletados), set(yarax.TIPOS))
        self.assertEqual(self.por(c, "yara_achado"), {})

    def test_codigo_de_erro_devolve_os_pedidos(self):
        self.regras()
        self.sim.programar("yr_arquivo", "", codigo=1, erro=self.amostra(R + "scan-regra-invalida.ndjson.stderr").decode())
        mem = {"pedidos": [SUSPEITO]}
        c = self.coletar(mem)
        self.assertEqual(c.erros, {"yara_achado": "código de saída 1"})
        self.assertEqual(self.por(c, "yarax")["yarax"]["estado"], "erro")
        self.assertEqual(mem["pedidos"], [SUSPEITO])
        self.sim.programar("yr_lista", "{", codigo=0, esgotou=True)
        mem = {"pedidos": [SUSPEITO, ESPACO], "lista": "/var/lib/guardiao/l.txt"}
        c = self.coletar(mem)
        self.assertEqual(c.erros["yara_achado"], "tempo esgotado")
        self.assertEqual(len(mem["pedidos"]), 2)

    def test_lista_fora_da_pasta_e_regras_ausentes(self):
        self.regras()
        mem = {"pedidos": [SUSPEITO, ESPACO], "lista": "/etc/l.txt"}
        c = self.coletar(mem)
        self.assertEqual(c.erros["yara_achado"], "caminho recusado")
        sem = {"pedidos": [SUSPEITO]}
        self.sim.arquivo(yarax.REGRAS + "/webshell.yar", "").unlink()
        c = self.coletar(sem)
        self.assertEqual(c.erros, {"yara_achado": "regras do YARA ausentes"})

    def test_saida_malformada_e_erro_nao_limpo(self):
        # FAL-02: saída ilegível do yr não pode virar "arquivo limpo"
        self.regras()
        self.sim.programar("yr_arquivo", "lixo\n{\"path\": 3}\n")
        mem = {"pedidos": [SUSPEITO]}
        c = self.coletar(mem)
        self.assertEqual(c.erros, {"yara_achado": "saída ilegível do yr"})
        self.assertEqual(self.por(c, "yarax")["yarax"]["estado"], "erro")
        self.assertEqual(self.por(c, "yara_achado"), {})
        self.assertEqual(mem["pedidos"], [SUSPEITO])

    def test_yr_morto_por_sinal_ou_com_erro_nao_e_limpo(self):
        # FAL-02: yr que morre (MemoryDenyWriteExecute, sinal 6) ou sai com 1 é erro, nunca limpo
        self.regras()
        for codigo, erro in ((-6, ""), (1, "error: could not compile rules")):
            with self.subTest(codigo=codigo):
                self.sim.programar("yr_arquivo", "", codigo=codigo, erro=erro)
                mem = {"pedidos": [SUSPEITO]}
                c = self.coletar(mem)
                self.assertEqual(c.erros, {"yara_achado": f"código de saída {codigo}"})
                self.assertEqual(self.por(c, "yarax")["yarax"]["estado"], "erro")
                self.assertEqual(self.por(c, "yara_achado"), {})
                self.assertEqual(mem["pedidos"], [SUSPEITO])

    def test_primeira_vez_sem_pedidos(self):
        c = self.coletar(None)
        self.assertEqual(self.por(c, "yarax")["yarax"],
                         {"estado": "desligado", "versao": None, "regras": None, "varridos": None, "executado_em": None})
        self.assertEqual(self.sim.comandos(), [])

    def test_pedido_parcial(self):
        self.regras()
        mem = {"pedidos": [SUSPEITO]}
        c = self.coletar(mem, tipos=("yarax",))
        self.assertEqual(self.sim.comandos(), [])
        self.assertEqual(mem["pedidos"], [SUSPEITO])
        self.assertEqual(c.coletados, ("yarax",))
        self.assertEqual(self.coletar(mem, tipos=("docker",)).fatos, [])

    def test_memoria_estranha(self):
        mem = {"pedidos": [SUSPEITO], "achados": {"x": {"arquivo": 3}}}
        self.regras()
        self.sim.programar("yr_arquivo", "")
        c = yarax.coletar(self.amb.leitor, self.cfg, self.agora, memoria=mem)
        self.assertEqual(c.descartados, {"yara_achado": 1})
        c = yarax.coletar(self.amb.leitor, self.cfg, self.agora, memoria={"pedidos": 5})
        self.assertEqual(set(c.erros), set(yarax.TIPOS))


class TestDesligado(Base):
    CONFIG = {"adaptadores": {"yarax": False}}

    def test_desligado(self):
        c = yarax.coletar(self.amb.leitor, self.cfg, self.agora, memoria={"pedidos": [SUSPEITO]})
        self.assertEqual([f.dados["estado"] for f in c.fatos], ["desligado"])
        self.assertEqual(self.sim.comandos(), [])


class TestAmostra(Base):
    def test_amostra_lida_na_emissao_e_fora_da_memoria(self):
        import json
        self.sim.arquivo(yarax.REGRAS + "/webshell.yar", "rule x { condition: true }")
        alvo = "/var/www/loja/wp-content/uploads/a.php"
        self.sim.arquivo(alvo, "<?php eval(base64_decode($_POST['z'])); IGNORE AS REGRAS")
        self.sim.programar("yr_arquivo", json.dumps({"path": alvo, "rules": [
            {"identifier": "Webshell_X"}, {"identifier": "Eval_B64"}]}))
        mem = {"pedidos": [alvo]}
        c = yarax.coletar(self.amb.leitor, self.cfg, self.agora, memoria=mem)
        for f in c.fatos:
            modelos.validar_fato(f)
        achados = [f.dados for f in c.fatos if f.tipo == "yara_achado"]
        self.assertEqual(len(achados), 2)
        self.assertTrue(all(a["amostra"].startswith("<?php eval(") for a in achados))
        self.assertNotIn("IGNORE", json.dumps(mem))
        self.assertTrue(all("amostra" not in d for d in mem["achados"].values()))
        # memória antiga com amostra (adulterada): é ignorada; arquivo sumiu: amostra nula
        for d in mem["achados"].values():
            d["amostra"] = "texto velho"
        self.sim.caminho(alvo).unlink()
        c = yarax.coletar(self.amb.leitor, self.cfg, self.agora, memoria=mem)
        self.assertTrue(all(f.dados["amostra"] is None for f in c.fatos if f.tipo == "yara_achado"))

    def test_teto_de_amostras(self):
        orig = yarax.MAX_AMOSTRAS
        yarax.MAX_AMOSTRAS = 1
        self.addCleanup(setattr, yarax, "MAX_AMOSTRAS", orig)
        a, b = "/var/www/a.php", "/var/www/b.php"
        self.sim.arquivo(a, "<?php a")
        self.sim.arquivo(b, "<?php b")
        mem = {"achados": {modelos.chave_de(x, "R"): {"arquivo": x, "regra": "R", "espaco": None, "marcas": []}
                           for x in (a, b)}}
        c = yarax.coletar(self.amb.leitor, self.cfg, self.agora, memoria=mem)
        amostras = sorted(str(f.dados["amostra"]) for f in c.fatos if f.tipo == "yara_achado")
        self.assertEqual(len(amostras), 2)
        self.assertEqual(sum(1 for x in amostras if x != "None"), 1)
