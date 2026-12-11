from __future__ import annotations

import json
from pathlib import Path

from guardiao import modelos, tempo
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import dfe
from tests.base import Base

UP = "/var/www/exemplo.com.br/wp-content/uploads"
SITE = "/var/www/exemplo.com.br"


class _Comum(Base):
    CONFIG = {"administradores": {"ips": ["203.0.113.7", "198.51.100.0/24"], "usuarios": ["admin"]},
              "web": {"pastas_upload": [UP]}, "backup": {"idade_max_h": 26}}

    def setUp(self):
        super().setUp()
        self.n = 0

    def chave(self):
        self.n += 1
        return f"{self.n:016x}"

    def rodar(self, id_, foto, ctx=None):
        return dfe.DETECTORES[id_](foto, self.cfg, self.agora, ctx or Contexto())

    def conferir(self, evento, id_, entidade_tipo):
        item = modelos.do_catalogo("detectores", id_)
        self.assertEqual(evento.detector, id_)
        self.assertEqual(evento.gravidade, item["gravidade"])
        self.assertEqual(evento.entidade["tipo"], entidade_tipo)
        for acao in item["acoes"]:
            if item["alvos"].get(acao):
                self.assertTrue(modelos.montar_alvo(evento, acao))
        if id_ in ("DFE-04", "DFE-05"):  # só a amostra do arquivo, que é do invasor
            self.assertLessEqual(set(evento.hostil), {"amostra"})
        else:
            self.assertEqual(dict(evento.hostil), {})
        self.assertLessEqual(len(evento.fatos), 20)

    def base_de(self, *fatos):
        base: dict = {}
        for f in fatos:
            base.setdefault(f.tipo, {})[f.chave] = modelos.descongelar(f.sem_hostis().dados)
        return Contexto(base=base)


class TestGeral(_Comum):
    def test_chaves_iguais_ao_catalogo(self):
        ids = {x["id"] for x in json.loads(Path("guardiao/catalogo/detectores.json").read_text(encoding="utf-8"))
               ["detectores"] if x["grupo"] == "DFE"}
        self.assertEqual(set(dfe.DETECTORES), ids)

    def test_nada_coletado_nada_emitido(self):
        for id_ in dfe.DETECTORES:
            self.assertEqual(self.rodar(id_, self.fotografia()), [])


class TestDfe01(_Comum):
    def decisao(self, valor, escopo="ip"):
        n = self.n + 1
        self.chave()
        # o campo `tipo` da decisão colide com o argumento de Base.fato: monta direto
        dados = {"id": n, "valor": valor, "escopo": escopo, "tipo": "ban", "origem": "crowdsec",
                 "cenario": "crowdsecurity/ssh-bf", "restante_s": 3600}
        return modelos.novo_fato("crowdsec_decisao", str(n), dados, tempo.iso(self.agora))

    def test_dispara_ip_do_config(self):
        ev = self.rodar("DFE-01", self.fotografia(self.decisao("198.51.100.20"), self.decisao("192.0.2.1")))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DFE-01", "ip")
        self.assertEqual(ev[0].entidade["ip"], "198.51.100.20")
        self.assertEqual(ev[0].resumo["origem"], "crowdsec")
        self.assertEqual(ev[0].resumo["administrador"], "198.51.100.0/24")

    def test_faixa_banida_com_admin_dentro(self):
        ev = self.rodar("DFE-01", self.fotografia(self.decisao("203.0.113.0/24", "rede")))
        self.assertEqual(ev[0].entidade["ip"], "203.0.113.7")
        self.assertEqual(ev[0].resumo["valor"], "203.0.113.0/24")

    def test_faixa_contra_faixa(self):
        ev = self.rodar("DFE-01", self.fotografia(self.decisao("198.51.0.0/16", "rede")))
        self.assertEqual(ev[0].entidade["ip"], "198.51.100.0")

    def test_ip_aprendido(self):
        ctx = Contexto(memoria={"ips_admin": {"192.0.2.50": "2026-01-01T00:00:00Z"}})
        ev = self.rodar("DFE-01", self.fotografia(self.decisao("192.0.2.50")), ctx)
        self.assertEqual(ev[0].entidade["ip"], "192.0.2.50")

    def test_limpo(self):
        foto = self.fotografia(self.decisao("192.0.2.1"), self.decisao("AS1234", "outro"), self.decisao("lixo"),
                               self.decisao("2001:db8::1"))
        self.assertEqual(self.rodar("DFE-01", foto), [])

    def test_nao_coletado(self):
        self.assertEqual(self.rodar("DFE-01", self.fotografia(vazios=("crowdsec",))), [])

    def test_absoluto_base_nao_silencia(self):
        d = self.decisao("203.0.113.7")
        self.assertEqual(len(self.rodar("DFE-01", self.fotografia(d), self.base_de(d))), 1)

    def test_repetido_um_evento(self):
        ev = self.rodar("DFE-01", self.fotografia(self.decisao("203.0.113.7"), self.decisao("203.0.113.7")))
        self.assertEqual(len(ev), 1)


class TestDfe02(_Comum):
    def cs(self, **kw):
        d = {"estado": "ok", "bloqueador_ativo": True}
        d.update(kw)
        return self.fato("crowdsec", chave_="crowdsec", **d)

    def au(self, **kw):
        d = {"estado": "ok", "regras_guardiao": 3, "chaves": ["guardiao_isca", "guardiao_sensivel"]}
        d.update(kw)
        return self.fato("auditd", chave_="auditd", **d)

    def test_crowdsec_parou(self):
        ctx = self.base_de(self.cs(), self.au())
        ev = self.rodar("DFE-02", self.fotografia(self.cs(estado="desligado"), self.au()), ctx)
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DFE-02", "servico")
        self.assertEqual(ev[0].entidade["nome"], "crowdsec")
        self.assertEqual(list(ev[0].resumo["problemas"]), ["estado_desligado"])

    def test_bloqueador_parado(self):
        ev = self.rodar("DFE-02", self.fotografia(self.cs(bloqueador_ativo=False)), self.base_de(self.cs()))
        self.assertEqual(ev[0].entidade["detalhe"], "bloqueador_parado")

    def test_auditd(self):
        ctx = self.base_de(self.au())
        ev = self.rodar("DFE-02", self.fotografia(self.au(estado="erro")), ctx)
        self.assertEqual(ev[0].entidade["detalhe"], "estado_erro")
        ev = self.rodar("DFE-02", self.fotografia(self.au(regras_guardiao=0, chaves=["guardiao_isca"])), ctx)
        self.assertEqual(list(ev[0].resumo["problemas"]), ["regras_ausentes", "chaves_ausentes"])
        self.assertEqual(list(ev[0].resumo["chaves_ausentes"]), ["guardiao_sensivel"])

    def test_limpo(self):
        ctx = self.base_de(self.cs(), self.au())
        self.assertEqual(self.rodar("DFE-02", self.fotografia(self.cs(), self.au()), ctx), [])

    def test_na_base_ja_parado_nao_dispara(self):
        ctx = self.base_de(self.cs(estado="ausente"), self.au(estado="desligado"))
        foto = self.fotografia(self.cs(estado="ausente"), self.au(estado="desligado"))
        self.assertEqual(self.rodar("DFE-02", foto, ctx), [])

    def test_sem_base_nao_dispara(self):
        self.assertEqual(self.rodar("DFE-02", self.fotografia(self.cs(estado="desligado"))), [])
        ctx = Contexto(base={"crowdsec": {}})
        self.assertEqual(self.rodar("DFE-02", self.fotografia(self.cs(estado="desligado")), ctx), [])

    def test_nao_coletado(self):
        ctx = self.base_de(self.cs(), self.au())
        self.assertEqual(self.rodar("DFE-02", self.fotografia(), ctx), [])


class TestDfe03(_Comum):
    def achado(self, teste="SSH-7408", texto="Considere endurecer o SSH", classe="aviso"):
        return self.fato("lynis_achado", chave_=modelos.chave_de(classe, teste, texto), teste=teste, texto=texto,
                         classe=classe)

    def test_dispara_novo(self):
        velho = self.achado("KRNL-5820")
        lynis = self.fato("lynis", chave_="lynis", indice=70)
        foto = self.fotografia(velho, self.achado(), self.achado(texto="outro"), lynis)
        ev = self.rodar("DFE-03", foto, self.base_de(velho))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DFE-03", "sistema")
        self.assertEqual(ev[0].entidade["detalhe"], "SSH-7408")
        self.assertEqual(ev[0].resumo["achados"], 2)
        self.assertEqual(ev[0].resumo["indice"], 70)

    def test_na_base_nao_dispara(self):
        a = self.achado()
        self.assertEqual(self.rodar("DFE-03", self.fotografia(a), self.base_de(a)), [])

    def test_sem_base_nao_dispara(self):
        self.assertEqual(self.rodar("DFE-03", self.fotografia(self.achado())), [])

    def test_sem_lynis(self):
        ev = self.rodar("DFE-03", self.fotografia(self.achado()), Contexto(base={"lynis_achado": {}}))
        self.assertNotIn("indice", ev[0].resumo)

    def test_nao_coletado(self):
        self.assertEqual(self.rodar("DFE-03", self.fotografia(), Contexto(base={"lynis_achado": {}})), [])


class TestDfe04(_Comum):
    def wp(self, caminho=f"{SITE}/wp-includes/x.php", **kw):
        return self.fato("wp_arquivo", chave_=caminho, caminho=caminho, site=SITE, **kw)

    def test_dispara(self):
        foto = self.fotografia(self.wp(classe="alterado", origem="nucleo", plugin=None),
                               self.wp(f"{UP}/2024/a.php", classe="estranho", origem="plugin", plugin="akismet"))
        ev = self.rodar("DFE-04", foto)
        self.assertEqual(len(ev), 2)
        for e in ev:
            self.conferir(e, "DFE-04", "arquivo")
        por = {e.entidade["caminho"]: e for e in ev}
        self.assertTrue(por[f"{UP}/2024/a.php"].resumo["em_upload"])
        self.assertEqual(por[f"{UP}/2024/a.php"].resumo["plugin"], "akismet")
        self.assertFalse(por[f"{SITE}/wp-includes/x.php"].resumo["em_upload"])
        self.assertNotIn("plugin", por[f"{SITE}/wp-includes/x.php"].resumo)

    def test_limpo_e_nao_coletado(self):
        self.assertEqual(self.rodar("DFE-04", self.fotografia(vazios=("wp_arquivo",))), [])
        self.assertEqual(self.rodar("DFE-04", self.fotografia(vazios=("wp_site",))), [])

    def test_base_nao_silencia(self):
        a = self.wp()
        self.assertEqual(len(self.rodar("DFE-04", self.fotografia(a), self.base_de(a))), 1)


class TestDfe05(_Comum):
    def yara(self, arquivo=f"{UP}/s.php", regra="webshell_php"):
        return self.fato("yara_achado", chave_=modelos.chave_de(arquivo, regra), arquivo=arquivo, regra=regra)

    def test_dispara_um_por_arquivo(self):
        ev = self.rodar("DFE-05", self.fotografia(self.yara(), self.yara(regra="b374k"), self.yara(f"{SITE}/x.php")))
        self.assertEqual(len(ev), 2)
        for e in ev:
            self.conferir(e, "DFE-05", "arquivo")
        por = {e.entidade["caminho"]: e for e in ev}
        self.assertEqual(list(por[f"{UP}/s.php"].resumo["regras"]), ["b374k", "webshell_php"])
        self.assertTrue(por[f"{UP}/s.php"].resumo["em_upload"])

    def test_limpo_e_nao_coletado(self):
        self.assertEqual(self.rodar("DFE-05", self.fotografia(vazios=("yara_achado",))), [])

    def test_base_nao_silencia(self):
        a = self.yara()
        self.assertEqual(len(self.rodar("DFE-05", self.fotografia(a), self.base_de(a))), 1)


class TestDfe06(_Comum):
    def bk(self, **kw):
        d = {"estado": "ok", "ferramenta": "restic", "idade_h": 30, "ultimo": "2026-12-08T00:00:00Z"}
        d.update(kw)
        return self.fato("backup", chave_="backup", **d)

    def test_dispara(self):
        ev = self.rodar("DFE-06", self.fotografia(self.bk()))
        self.conferir(ev[0], "DFE-06", "sistema")
        self.assertEqual((ev[0].resumo["idade_h"], ev[0].resumo["idade_max_h"]), (30, 26))
        self.assertIn("ultimo", ev[0].resumo)
        self.assertNotIn("ultimo", self.rodar("DFE-06", self.fotografia(self.bk(ultimo=None)))[0].resumo)

    def test_limpo(self):
        for f in (self.bk(idade_h=26), self.bk(idade_h=None), self.bk(estado="ausente")):
            self.assertEqual(self.rodar("DFE-06", self.fotografia(f)), [])

    def test_nao_coletado(self):
        self.assertEqual(self.rodar("DFE-06", self.fotografia(vazios=("lynis",))), [])

    def test_base_nao_silencia(self):
        a = self.bk()
        self.assertEqual(len(self.rodar("DFE-06", self.fotografia(a), self.base_de(a))), 1)


class TestAmostraP03(_Comum):
    CONFIG = {**_Comum.CONFIG, "ollama": {"ligado": True}}
    AMOSTRA = "<?php @eval(base64_decode($_POST['k'])); ?> AMOSTRA-UNICA"

    def eventos(self, amostra):
        wp = f"{SITE}/wp-includes/y.php"
        ev4 = self.rodar("DFE-04", self.fotografia(self.fato(
            "wp_arquivo", chave_=wp, caminho=wp, site=SITE, classe="estranho", origem="nucleo", plugin=None,
            amostra=amostra)))
        arq = f"{UP}/z.php"
        fatos = [self.fato("yara_achado", chave_=modelos.chave_de(arq, r), arquivo=arq, regra=r,
                           amostra=amostra if r == "b" else None) for r in ("a", "b")]
        ev5 = self.rodar("DFE-05", self.fotografia(*fatos))
        return ev4 + ev5

    def test_com_amostra_vira_p03_e_fica_fora_do_seguro(self):
        from guardiao import roteiros
        ev = self.eventos(self.AMOSTRA)
        self.assertEqual([e.detector for e in ev], ["DFE-04", "DFE-05"])
        for e in ev:
            self.assertEqual(dict(e.hostil), {"amostra": self.AMOSTRA})
            self.assertNotIn("AMOSTRA-UNICA", json.dumps(e.sem_hostis().para_dict()))
            # DFE-05 é crítica e sem pergunta no catálogo: o cérebro não é consultado
            esperado = [("P-03", self.AMOSTRA)] if e.detector == "DFE-04" else []
            self.assertEqual([(p, d) for p, d, _ in roteiros.perguntas_para(e, self.cfg)], esperado)

    def test_sem_amostra_sem_pergunta(self):
        from guardiao import roteiros
        for amostra in (None, ""):
            with self.subTest(amostra=amostra):
                for e in self.eventos(amostra):
                    self.assertEqual(dict(e.hostil), {})
                    self.assertEqual(roteiros.perguntas_para(e, self.cfg), [])


class TestRedeComZona(_Comum):
    def test_zona_recusada(self):
        """HOS-01: texto depois do `%` não vira rede."""
        for ruim in ("2001:db8::%;flush ruleset $(id)/64", "fe80::1%eth0", None, 5):
            self.assertIsNone(dfe._rede(ruim), ruim)
        self.assertIsNotNone(dfe._rede("203.0.113.0/24"))
