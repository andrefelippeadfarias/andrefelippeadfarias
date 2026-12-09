"""Provas com o nft de verdade. Só roda dentro de `unshare -n` (tests/test_acoes_firewall_real.py o chama).

O nome não começa por `test_`: a descoberta normal não o roda. Sem GUARDIAO_REDE_ISOLADA=1 tudo pula.
"""
from __future__ import annotations

import json
import os
import unittest
from datetime import timedelta

from guardiao import modelos, politica, principal, tempo
from guardiao.acoes import firewall as fw
from guardiao.sistema import Efeitos, Sistema, permitidos_por_modo
from tests.base import Base


class TestNftDeVerdade(Base):
    REAL = True  # usa o nft de verdade, só dentro do namespace de rede isolado
    CONFIG = {"administradores": {"ips": ["198.51.100.0/24", "2001:db8:a::/48"]}, "telegram": {"id_dono": 1},
              "ollama": {"uid": 998, "uids_extras": [1000, 33]}, "ssh": {"portas": [22, 2222]}, "essenciais": {"dns": ["192.0.2.53"]}}

    def setUp(self):
        if os.environ.get("GUARDIAO_REDE_ISOLADA") != "1":
            self.skipTest("só dentro de unshare -n (GUARDIAO_REDE_ISOLADA=1)")
        super().setUp()
        self.sistema = Sistema()
        self.amb = principal.ambiente_de_teste(self.cfg, self.sistema, self.transporte, self.relogio, self.dados)
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = tempo.iso(self.agora)
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")
        # um efeito sem gramática, só para provar o que o nft faz com script ruim
        self.cru = Efeitos(self.sistema, permitidos_por_modo("proteger"), {"nft_aplicar": lambda _s: True})
        self.addCleanup(self.cru.rodar, "nft_aplicar", entrada="add table inet guardiao\ndelete table inet guardiao\n")

    def acao(self, tipo, alvo, parametros=None):
        return modelos.nova_acao(tipo, alvo, parametros, "", "dono", tempo.iso(self.agora))

    def tabela(self) -> dict:
        """{conjunto: {elemento: timeout}} lido por `nft -j list table inet guardiao`."""
        s = self.amb.leitor.rodar("nft_guardiao")
        self.assertTrue(s.ok, s.erro)
        conjuntos = {}
        for item in json.loads(s.saida)["nftables"]:
            if "set" not in item:
                continue
            elementos = {}
            for e in item["set"].get("elem", []):
                if isinstance(e, dict) and "elem" in e:
                    elementos[json.dumps(e["elem"]["val"])] = e["elem"].get("timeout")
                elif isinstance(e, dict) and "prefix" in e:
                    elementos[f"{e['prefix']['addr']}/{e['prefix']['len']}"] = None
                else:
                    elementos[json.dumps(e)] = None
            conjuntos[item["set"]["name"]] = elementos
        return conjuntos

    def recriar(self):
        self.assertEqual(fw.recriar_tabela(self.amb, self.acao("recriar_tabela", {})), "feito")

    def test_tabela_carrega_duas_vezes(self):
        self.recriar()   # sem tabela anterior
        self.recriar()   # com tabela anterior
        t = self.tabela()
        self.assertIn("198.51.100.0/24", t["admins4"])
        self.assertIn("2001:db8:a::/48", t["admins6"])
        self.assertEqual(set(t["portas_ssh"]), {"22", "2222"})
        self.assertIn('"192.0.2.53"', t["essenciais4"])

    def test_contas_liberadas_no_ollama(self):
        """A regra da porta do Ollama carrega com o root, a conta do Ollama e as contas extras do config."""
        self.recriar()
        s = self.amb.leitor.rodar("nft_guardiao")
        self.assertTrue(s.ok, s.erro)
        conjuntos = []
        for item in json.loads(s.saida)["nftables"]:
            for expressao in item.get("rule", {}).get("expr", []):
                casa = expressao.get("match") if isinstance(expressao, dict) else None
                if casa and casa.get("left") == {"meta": {"key": "skuid"}}:
                    conjuntos.append((casa.get("op"), casa.get("right")))
        self.assertEqual(conjuntos, [("!=", {"set": [0, 33, 998, 1000]})])

    def test_bloquear_escalar_desbloquear(self):
        self.recriar()
        b4 = self.acao("bloquear_ip", {"ip": "203.0.113.7"}, {"duracao": "1h"})
        b6 = self.acao("bloquear_ip", {"ip": "2001:db8:1:2:aaaa::5"}, {"duracao": "1h"})
        self.assertEqual(fw.bloquear_ip(self.amb, b4), "feito")
        self.assertEqual(fw.bloquear_ip(self.amb, b6), "feito")
        t = self.tabela()
        self.assertEqual(t["banidos4"], {'"203.0.113.7"': 3600})
        self.assertEqual(t["banidos6"], {'"2001:db8:1:2::"': 3600})
        escala = self.acao("bloquear_ip", {"ip": "203.0.113.7"}, {"duracao": "24h"})
        self.assertEqual(fw.bloquear_ip(self.amb, escala), "feito")
        self.assertEqual(self.tabela()["banidos4"], {'"203.0.113.7"': 86400})
        s = self.acao("bloquear_saida", {"ip": "203.0.113.7"}, {"duracao": "1h"})
        self.assertEqual(fw.bloquear_saida(self.amb, s), "feito")
        d = self.acao("desbloquear_ip", {"ip": "203.0.113.7"})
        self.assertEqual(fw.desbloquear_ip(self.amb, d), "feito")
        d6 = self.acao("desbloquear_ip", {"ip": "2001:db8:1:2::99"})
        self.assertEqual(fw.desbloquear_ip(self.amb, d6), "feito")
        t = self.tabela()
        self.assertEqual((t["banidos4"], t["banidos6"], t["saida4"]), ({}, {}, {}))
        # desfazer o que já saiu conta como desfeito
        self.assertEqual(fw.desfazer_elementos(self.amb, b4), "desfeito")

    def test_porta_isolar_soltar_tudo(self):
        self.recriar()
        p = self.acao("fechar_porta", {"proto": "tcp", "porta": 8080}, {"duracao": "24h"})
        self.assertEqual(fw.fechar_porta(self.amb, p), "feito")
        self.assertEqual(self.tabela()["portas_tcp"], {"8080": 86400})
        self.assertEqual(fw.desfazer_elementos(self.amb, p), "desfeito")
        self.assertEqual(fw.fechar_porta(self.amb, p), "feito")
        i = self.acao("isolar_servidor", {}, {"minutos": 5})
        self.assertEqual(fw.isolar_servidor(self.amb, i), "feito")
        self.assertEqual(len(self.tabela()["isolamento"]), 2)
        self.assertEqual(fw.desfazer_elementos(self.amb, i), "desfeito")
        self.assertEqual(fw.isolar_servidor(self.amb, i), "feito")
        self.assertEqual(fw.bloquear_ip(self.amb, self.acao("bloquear_ip", {"ip": "203.0.113.8"}, {"duracao": "1h"})),
                         "feito")
        self.assertEqual(fw.soltar_tudo(self.amb, self.acao("soltar_tudo", {})), "feito")
        t = self.tabela()
        for c in fw.COM_PRAZO:
            self.assertEqual(t[c], {}, c)
        self.assertIn("198.51.100.0/24", t["admins4"])  # administradores ficam

    def test_atomicidade(self):
        self.recriar()
        self.assertEqual(fw.bloquear_ip(self.amb, self.acao("bloquear_ip", {"ip": "203.0.113.7"}, {"duracao": "1h"})),
                         "feito")
        antes = {c: set(e) for c, e in self.tabela().items()}
        ruim = ("add element inet guardiao banidos4 { 192.0.2.1 timeout 60s }\n"
                "add element inet guardiao inexistente { 192.0.2.2 }\n"
                "add element inet guardiao banidos4 { 192.0.2.3 timeout 60s }\n")
        self.assertFalse(fw.validar_script(ruim, self.cfg))  # o validador recusa antes
        s = self.cru.rodar("nft_aplicar", entrada=ruim)    # e o nft, sozinho, não aplica nada
        self.assertFalse(s.ok)
        self.assertEqual({c: set(e) for c, e in self.tabela().items()}, antes)
        # delete de elemento ausente derruba a transação inteira
        s = self.cru.rodar("nft_aplicar", entrada="delete element inet guardiao banidos4 { 192.0.2.9 }\n"
                                                    "add element inet guardiao banidos4 { 192.0.2.10 timeout 60s }\n")
        self.assertFalse(s.ok)
        self.assertEqual({c: set(e) for c, e in self.tabela().items()}, antes)

    def test_recriar_depois_de_delete_table(self):
        self.recriar()
        self.assertEqual(fw.bloquear_ip(self.amb, self.acao("bloquear_ip", {"ip": "203.0.113.7"}, {"duracao": "1h"})),
                         "feito")
        self.avancar(600)
        self.assertTrue(self.cru.rodar("nft_aplicar", entrada="delete table inet guardiao\n").ok)
        self.assertEqual(self.amb.leitor.rodar("nft_guardiao").codigo, 1)
        self.recriar()
        self.assertEqual(self.tabela()["banidos4"], {'"203.0.113.7"': 3000})


    def test_tabela_com_essenciais_do_telegram(self):
        """REDE-04-B: faixas do Telegram (v4 e v6), DNS privado e um isolamento vigente carregam no nft."""
        isolar = self.acao("isolar_servidor", {}, {"minutos": 5}).para_dict()
        vigentes = [{"acao": isolar, "expira_em": tempo.iso(self.agora + timedelta(minutes=5))}]
        essenciais = [str(r) for r in politica.TELEGRAM] + ["10.0.0.2"]
        script = fw.script_da_tabela(self.cfg, ["198.51.100.0/24"], essenciais, vigentes, {}, self.agora)
        self.assertTrue(fw.validar_script(script, self.cfg))
        s = self.cru.rodar("nft_aplicar", entrada=script)
        self.assertTrue(s.ok, s.erro)
        t = self.tabela()
        self.assertIn("149.154.160.0/20", t["essenciais4"])
        self.assertIn('"10.0.0.2"', t["essenciais4"])
        self.assertIn("2001:67c:4e8::/48", t["essenciais6"])
        self.assertEqual(len(t["isolamento"]), 2)
        self.assertTrue(all(0 < s <= 300 for s in t["isolamento"].values()), t["isolamento"])

    def test_bloqueio_feito_no_futuro_nao_estica_o_prazo(self):
        """REDE-03: bloqueio de 1 h com `feito` 3 dias à frente do relógio entra com no máximo 3600 s."""
        self.recriar()
        presente = self.agora
        self.agora = presente + timedelta(days=3)  # o relógio volta: o diário ficou com um `feito` no futuro
        b4 = self.acao("bloquear_ip", {"ip": "203.0.113.7"}, {"duracao": "1h"})
        self.assertEqual(fw.bloquear_ip(self.amb, b4), "feito")
        self.agora = presente
        self.recriar()
        prazos = list(self.tabela()["banidos4"].values())
        self.assertEqual(len(prazos), 1, prazos)
        self.assertTrue(0 < prazos[0] <= 3600, prazos)


if __name__ == "__main__":
    unittest.main()
