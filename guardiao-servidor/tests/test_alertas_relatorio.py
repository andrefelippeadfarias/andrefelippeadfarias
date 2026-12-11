from __future__ import annotations

import unittest

from guardiao import modelos, tempo
from guardiao.alertas import mensagens, relatorio
from tests.base import Base


def evento(detector, quando, gravidade=None):
    cat = modelos.do_catalogo("detectores", detector)
    return modelos.novo_evento(detector, quando, gravidade or cat["gravidade"], {"tipo": "ip", "ip": "203.0.113.9"})


class TestRelatorio(Base):
    def setUp(self):
        super().setUp()
        self.agora_iso = tempo.iso(self.agora)

    def registro(self, registro, acao, ts):
        return {"registro": registro, "acao": acao.para_dict(), "ts": ts}

    def test_completo(self):
        antes = tempo.iso(tempo.de_epoch(tempo.epoch(self.agora) - 3600))
        velho = tempo.iso(tempo.de_epoch(tempo.epoch(self.agora) - 2 * 86400))
        eventos = [evento("DAC-01", antes), evento("DAC-03", antes), evento("DFE-01", antes, "critica"),
                   evento("DAC-01", velho), evento("DAC-04", antes), evento("DWE-02", antes),
                   evento("DAC-01", antes).para_dict()]
        b1 = modelos.nova_acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "24h"}, "", "dono", antes)
        b2 = modelos.nova_acao("bloquear_ip", {"ip": "203.0.113.8"}, {"duracao": "1h"}, "", "dono", antes)
        b3 = modelos.nova_acao("bloquear_ip", {"ip": "203.0.113.7"}, {"duracao": "24h"}, "", "dono", velho)
        c1 = modelos.nova_acao("congelar_processo", {"pid": 1, "inicio": 1, "boot_id": "x"}, {"duracao": "1h"}, "", "dono", antes)
        acoes = [self.registro("intencao", b1, antes), self.registro("feito", b1, antes),
                 self.registro("feito", b2, antes),           # expirou (1 h)
                 self.registro("feito", b3, velho),           # fora da janela e expirado
                 self.registro("feito", c1, antes), self.registro("desfeito", c1, antes),
                 {"registro": "feito", "acao": {"id": "ac-0", "tipo": "x", "parametros": {"duracao": "zz"}},
                  "ts": antes},
                 {"registro": "modo", "acao": None}, "lixo"]
        resultados = [modelos.Resultado("ATU-01", "falhou", "alta", "a", "b"),
                      modelos.Resultado("ATU-02", "passou", "media", "a", "b"),
                      modelos.Resultado("ATU-03", "falhou", "critica", "a", "b"),
                      modelos.Resultado("ATU-04", "erro", "baixa", "a", "b"),
                      modelos.Resultado("ZZ-99", "falhou", "baixa", "a", "b")]
        t = relatorio.resumo_diario(self.amb, resultados, eventos, acoes, self.agora)
        self.assertIn("Modo atual: observar", t)
        self.assertIn("Eventos nas últimas 24 h: 6", t)
        self.assertIn("Gravidade CRÍTICA: 1", t)
        self.assertIn(modelos.do_catalogo("detectores", "DFE-01")["titulo"], t)
        self.assertIn("Bloquear a entrada de um IP: 2", t)
        self.assertIn("Ações valendo agora: 1", t)
        self.assertIn(b1.id, t)
        self.assertIn("Checklist: 1 passaram, 3 falharam.", t)
        self.assertIn(modelos.do_catalogo("verificacoes", "ATU-03")["titulo"], t)
        self.assertIn("item desconhecido", t)
        self.assertLess(t.index("ATU-03") if "ATU-03" in t else 0, len(t))
        self.assertTrue(t.endswith(relatorio.FRASE_FINAL))
        self.assertLessEqual(len(t), mensagens.LIMITE)

    def test_vazio_e_corte(self):
        t = relatorio.resumo_diario(self.amb, [], [], [], self.agora)
        self.assertIn("Nenhuma ação feita", t)
        self.assertIn("Eventos nas últimas 24 h: 0", t)
        self.assertTrue(t.endswith(relatorio.FRASE_FINAL))
        self.assertFalse(relatorio._recente("lixo", self.agora))
        acoes = []
        for i in range(400):
            a = modelos.nova_acao("bloquear_ip", {"ip": f"198.51.100.{i % 250}"}, {"duracao": "24h"}, "", "dono",
                                  tempo.iso(tempo.de_epoch(tempo.epoch(self.agora) - i)))
            acoes.append(self.registro("feito", a, self.agora_iso))
        t = relatorio.resumo_diario(self.amb, None, None, acoes, self.agora)
        self.assertLessEqual(len(t), mensagens.LIMITE)
        t = relatorio.resumo_diario(self.amb, [modelos.Resultado("ATU-01", "falhou", "alta", "a", "b")] * 3,
                                    [evento("DAC-01", self.agora_iso)] * 3, [], self.agora)
        self.assertTrue(t.endswith(relatorio.FRASE_FINAL))

    def test_corte_forcado(self):
        eventos = [evento("DAC-01", self.agora_iso)]
        original = mensagens.LIMITE
        try:
            mensagens.LIMITE = 300
            t = relatorio.resumo_diario(self.amb, [], eventos, [], self.agora)
        finally:
            mensagens.LIMITE = original
        self.assertLessEqual(len(t), 300)
        self.assertIn("cortada", t)
        self.assertTrue(t.endswith(relatorio.FRASE_FINAL))


if __name__ == "__main__":
    unittest.main()
