"""Testes de guardiao/acoes/vigentes.py."""
from __future__ import annotations

from datetime import timedelta

from guardiao import modelos, tempo
from guardiao.acoes import vigentes as v
from tests.base import Base


class TestVigentes(Base):
    def acao(self, tipo, alvo, parametros=None, quando=None):
        return modelos.nova_acao(tipo, alvo, parametros, "", "dono", quando or tempo.iso(self.agora)).para_dict()

    def reg(self, registro, acao, seg=0):
        return {"registro": registro, "ts": tempo.iso(self.agora + timedelta(seconds=seg)), "acao": acao}

    def ids(self, itens):
        return [i["acao"]["id"] for i in itens]

    def test_feito_dentro_do_prazo(self):
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        regs = [self.reg("intencao", a), self.reg("feito", a)]
        itens = v.vigentes(regs, self.agora + timedelta(seconds=600))
        self.assertEqual(self.ids(itens), [a["id"]])
        self.assertEqual(itens[0]["restam_s"], 3000)
        self.assertEqual(itens[0]["feito_em"], tempo.iso(self.agora))
        self.assertEqual(itens[0]["expira_em"], tempo.iso(self.agora + timedelta(hours=1)))
        self.assertEqual(v.vigentes(regs, self.agora + timedelta(hours=1)), [])
        # o texto do instante também vale
        self.assertEqual(len(v.vigentes(regs, tempo.iso(self.agora))), 1)

    def test_prazo_conta_do_primeiro_feito(self):
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        regs = [self.reg("feito", a), self.reg("reaplicado", a, 3000)]
        self.assertEqual(v.vigentes(regs, self.agora + timedelta(seconds=3600)), [])
        self.assertEqual(v.vigentes(regs, self.agora + timedelta(seconds=3500))[0]["restam_s"], 100)

    def test_ultimo_registro_vale(self):
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        for fim in ("desfeito", "expirado", "falhou", "divergente", "incerto"):
            self.assertEqual(v.vigentes([self.reg("feito", a), self.reg(fim, a, 5)], self.agora), [], fim)
        self.assertEqual(len(v.vigentes([self.reg("incerto", a), self.reg("feito", a, 5)], self.agora)), 1)
        # registros que não são de resultado não mudam nada
        self.assertEqual(len(v.vigentes([self.reg("feito", a), self.reg("faria", a, 5),
                                         self.reg("intencao", a, 6)], self.agora)), 1)

    def test_sem_prazo_e_nunca_vigentes(self):
        # congelamento antigo, gravado antes de o catálogo exigir duração: continua valendo sem prazo
        c = dict(self.acao("congelar_processo", {"pid": 4242, "inicio": 99, "boot_id": self.sim.boot_id},
                           {"duracao": "1h"}), parametros={})
        itens = v.vigentes([self.reg("feito", c)], self.agora + timedelta(days=30))
        self.assertEqual(itens[0]["expira_em"], None)
        self.assertEqual(itens[0]["restam_s"], None)
        r = self.acao("recriar_tabela", {})
        d = self.acao("desbloquear_ip", {"ip": "203.0.113.9"})
        s = self.acao("soltar_tudo", {})
        self.assertEqual(v.vigentes([self.reg("feito", r), self.reg("feito", d), self.reg("feito", s)], self.agora), [])

    def test_soltar_tudo_encerra_rede_anterior(self):
        b = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        p = self.acao("fechar_porta", {"proto": "tcp", "porta": 8080}, {"duracao": "24h"})
        c = self.acao("congelar_processo", {"pid": 4242, "inicio": 99, "boot_id": self.sim.boot_id},
                      {"duracao": "1h"})
        s = self.acao("soltar_tudo", {})
        depois = self.acao("bloquear_ip", {"ip": "203.0.113.10"}, {"duracao": "1h"}, tempo.iso(self.agora + timedelta(1)))
        regs = [self.reg("feito", b), self.reg("feito", p), self.reg("feito", c), self.reg("feito", s, 10),
                self.reg("feito", depois, 20)]
        self.assertEqual(self.ids(v.vigentes(regs, self.agora + timedelta(seconds=30))), [c["id"], depois["id"]])

    def test_desbloquear_encerra_bloqueios_do_ip(self):
        b4 = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        outro = self.acao("bloquear_ip", {"ip": "203.0.113.8"}, {"duracao": "1h"})
        s4 = self.acao("bloquear_saida", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        b6 = self.acao("bloquear_ip", {"ip": "2001:db8:1:2::5"}, {"duracao": "1h"})
        s6 = self.acao("bloquear_saida", {"ip": "2001:db8:1:2::5"}, {"duracao": "1h"})
        d4 = self.acao("desbloquear_ip", {"ip": "203.0.113.9"})
        d6 = self.acao("desbloquear_ip", {"ip": "2001:db8:1:2::77"})
        regs = [self.reg("feito", x) for x in (b4, outro, s4, b6, s6)] + [self.reg("feito", d4, 5),
                                                                         self.reg("feito", d6, 5)]
        # a entrada IPv6 cai pelo /64; a saída IPv6 só pelo mesmo endereço
        self.assertEqual(self.ids(v.vigentes(regs, self.agora)), [outro["id"], s6["id"]])
        # desbloqueio ANTES do bloqueio não encerra
        regs2 = [self.reg("feito", d4), self.reg("feito", b4, 5)]
        self.assertEqual(self.ids(v.vigentes(regs2, self.agora + timedelta(seconds=6))), [b4["id"]])

    def test_isolar_por_minutos(self):
        i = self.acao("isolar_servidor", {}, {"minutos": 10})
        self.assertEqual(v.vigentes([self.reg("feito", i)], self.agora + timedelta(minutes=4))[0]["restam_s"], 360)
        self.assertEqual(v.vigentes([self.reg("feito", i)], self.agora + timedelta(minutes=10)), [])

    def test_registros_malformados_sao_ignorados(self):
        a = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        ruim_dur = dict(a, id="x" * 10, parametros={"duracao": "99d"})
        ruim_min = dict(a, id="y" * 10, tipo="isolar_servidor", parametros={"minutos": True})
        ruim_par = dict(a, id="z" * 10, parametros=["x"])
        desb_ruim = {"id": "w" * 10, "tipo": "desbloquear_ip", "alvo": "203.0.113.9"}
        regs = [None, "texto", {"registro": "feito"}, {"registro": "feito", "ts": "ontem", "acao": a},
                {"registro": "feito", "ts": tempo.iso(self.agora), "acao": {"id": 3, "tipo": "x"}},
                self.reg("feito", ruim_dur), self.reg("feito", ruim_min), self.reg("feito", ruim_par),
                self.reg("feito", desb_ruim), self.reg("feito", a)]
        self.assertEqual(self.ids(v.vigentes(regs, self.agora)), [a["id"]])
        self.assertEqual(v.vigentes(None, self.agora), [])
        self.assertFalse(v._mesmo_ip("bloquear_ip", "203.0.113.9", "2001:db8::1"))
        self.assertFalse(v._mesmo_ip("bloquear_ip", None, "2001:db8::1"))

    def test_congelar_com_duracao_vence(self):
        # FAL-01c: o congelamento tem prazo, conta do primeiro feito e sai de vigentes quando vence
        c = self.acao("congelar_processo", {"pid": 4242, "inicio": 99, "boot_id": self.sim.boot_id},
                      {"duracao": "1h"})
        self.assertEqual(v.prazo_s(c), 3600)
        itens = v.vigentes([self.reg("feito", c)], self.agora + timedelta(minutes=59))
        self.assertEqual(itens[0]["restam_s"], 60)
        self.assertEqual(itens[0]["expira_em"], tempo.iso(self.agora + timedelta(hours=1)))
        self.assertEqual(v.vigentes([self.reg("feito", c)], self.agora + timedelta(minutes=61)), [])

    def test_relogio_atrasado_nao_estica_prazo(self):
        a = self.acao("isolar_servidor", {}, {"minutos": 30})
        b = self.acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"})
        regs = [self.reg("feito", a), self.reg("feito", b)]
        agora = self.agora - timedelta(days=3)
        itens = v.vigentes(regs, agora)
        self.assertEqual(len(itens), 2)
        for item, prazo in zip(itens, (1800, 3600)):
            self.assertLessEqual(item["restam_s"], prazo)
            self.assertLessEqual(tempo.ler(item["expira_em"]), agora + timedelta(seconds=prazo))
            self.assertEqual(item["feito_em"], tempo.iso(self.agora))

    def test_de_rede(self):
        itens = [{"acao": {"tipo": t}} for t in ("bloquear_ip", "bloquear_saida", "fechar_porta", "isolar_servidor",
                                                 "congelar_processo", "quarentena_arquivo")]
        self.assertEqual([i["acao"]["tipo"] for i in v.de_rede(itens + [None, {"acao": "x"}])],
                         ["bloquear_ip", "bloquear_saida", "fechar_porta", "isolar_servidor"])
        self.assertEqual(v.de_rede(None), [])

    def test_com_diario_de_verdade(self):
        a = modelos.nova_acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"}, "", "dono",
                              tempo.iso(self.agora))
        self.amb.diario.registrar("intencao", acao=a.para_dict())
        self.amb.diario.registrar("feito", acao=a.para_dict())
        self.avancar(60)
        itens = v.vigentes(self.amb.diario.ultimos(5000), self.amb.relogio())
        self.assertEqual(itens[0]["restam_s"], 3540)


class TestZonaIPv6(Base):
    def test_zona_nao_vira_ip(self):
        self.assertIsNone(v._ip("fe80::1%$(id)"))
        self.assertIsNone(v._ip("2001:db8::%x;y/64"))
        self.assertFalse(v._mesmo_ip("bloquear_ip", "fe80::1%$(id)", "fe80::2"))
        self.assertTrue(v._mesmo_ip("bloquear_ip", "fe80::1", "fe80::2"))
