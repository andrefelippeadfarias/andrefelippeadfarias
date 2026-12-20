from __future__ import annotations

import json

from guardiao import modelos
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import dar
from tests.base import Base


def ids_do_grupo(grupo):
    with open("guardiao/catalogo/detectores.json", encoding="utf-8") as arq:
        return {x["id"] for x in json.load(arq)["detectores"] if x["grupo"] == grupo}


def base_de(*fatos, tipos=(), **extra):
    base = {t: {} for t in tipos}
    for f in fatos:
        base.setdefault(f.tipo, {})[f.chave] = modelos.descongelar(f.dados)
    return Contexto(base=base, **extra)


class TestDAR(Base):
    def conferir(self, e, detector, gravidade):
        self.assertEqual((e.detector, e.gravidade), (detector, gravidade))
        for acao in modelos.do_catalogo("detectores", detector)["acoes"]:
            modelos.montar_alvo(e, acao)

    def test_chaves_iguais_ao_catalogo(self):
        self.assertEqual(set(dar.DETECTORES), ids_do_grupo("DAR"))

    # ---- DAR-01 ----
    def critico(self, caminho, **campos):
        dados = {"caminho": caminho, "existe": True, "papel": "contas", "sha256": "a" * 64, "modo": "0644",
                 "uid": 0, "gid": 0}
        dados.update(campos)
        return self.fato("arquivo_critico", chave_=caminho, **dados)

    def test_dar01_alterado_dispara(self):
        passwd, sudo, guard = self.critico("/etc/passwd"), self.critico("/etc/sudoers", papel="sudo"), \
            self.critico("/etc/guardiao/config.json", papel="guardiao")
        ctx = base_de(passwd, sudo, guard)
        foto = self.fotografia(self.critico("/etc/passwd", sha256="b" * 64),
                               self.critico("/etc/sudoers", papel="sudo", modo="0666", uid=1000),
                               self.critico("/etc/guardiao/config.json", papel="guardiao", sha256="c" * 64),
                               self.critico("/etc/novo"))
        eventos = dar.detectar_dar_01(foto, self.cfg, self.agora, ctx)
        self.assertEqual([e.entidade["caminho"] for e in eventos], ["/etc/passwd", "/etc/sudoers"])
        self.conferir(eventos[0], "DAR-01", "alta")
        self.assertEqual(eventos[0].resumo["mudou"], ["sha256"])
        self.assertEqual(eventos[1].resumo["mudou"], ["modo", "uid"])
        self.assertEqual(eventos[1].resumo["uid_antes"], 0)

    def test_dar01_limpo_sem_base_nao_coletado(self):
        f = self.critico("/etc/passwd")
        self.assertEqual(dar.detectar_dar_01(self.fotografia(f), self.cfg, self.agora, base_de(f)), [])
        mudado = self.critico("/etc/passwd", existe=False)
        self.assertEqual(dar.detectar_dar_01(self.fotografia(mudado), self.cfg, self.agora, Contexto()), [])
        self.assertEqual(dar.detectar_dar_01(self.fotografia(), self.cfg, self.agora, base_de(f)), [])
        self.assertEqual(len(dar.detectar_dar_01(self.fotografia(mudado), self.cfg, self.agora, base_de(f))), 1)

    # ---- DAR-02 ----
    def suid(self, caminho, **campos):
        dados = {"caminho": caminho, "modo": "4755", "uid": 0, "gid": 0, "suid": True, "sgid": False,
                 "de_pacote": True, "sha256": "a" * 64}
        dados.update(campos)
        return self.fato("suid", chave_=caminho, **dados)

    def test_dar02_novo_e_alterado(self):
        su = self.suid("/usr/bin/su")
        ctx = base_de(su)
        foto = self.fotografia(self.suid("/usr/bin/su", sha256="b" * 64), self.suid("/tmp/sh", de_pacote=False),
                               self.suid("/usr/bin/novo", de_pacote=None))
        eventos = dar.detectar_dar_02(foto, self.cfg, self.agora, ctx)
        self.assertEqual([(e.entidade["caminho"], e.gravidade) for e in eventos],
                         [("/tmp/sh", "critica"), ("/usr/bin/novo", "alta"), ("/usr/bin/su", "alta")])
        self.conferir(eventos[2], "DAR-02", "alta")
        self.assertEqual(eventos[2].resumo["mudou"], ["sha256"])
        self.assertTrue(eventos[0].resumo["novo"])

    def test_dar02_limpo_sem_base_nao_coletado(self):
        f = self.suid("/usr/bin/su")
        self.assertEqual(dar.detectar_dar_02(self.fotografia(f), self.cfg, self.agora, base_de(f)), [])
        self.assertEqual(dar.detectar_dar_02(self.fotografia(f), self.cfg, self.agora, Contexto()), [])
        self.assertEqual(dar.detectar_dar_02(self.fotografia(), self.cfg, self.agora, base_de(tipos=("suid",))), [])

    # ---- DAR-03 ----
    def log(self, tamanho, inode=10):
        return self.fato("arquivo_log", chave_="/var/log/auth.log", caminho="/var/log/auth.log", tamanho=tamanho,
                         inode=inode)

    def test_dar03_encolheu_dispara_mesmo_com_base(self):
        antes = self.log(5000)
        ctx = base_de(antes, anterior={"arquivo_log": {antes.chave: modelos.descongelar(antes.dados)}})
        eventos = dar.detectar_dar_03(self.fotografia(self.log(100)), self.cfg, self.agora, ctx)
        self.assertEqual(len(eventos), 1)
        e = eventos[0]
        self.conferir(e, "DAR-03", "alta")
        self.assertEqual(e.entidade["caminho"], "/var/log/auth.log")
        self.assertEqual((e.resumo["tamanho_antes"], e.resumo["tamanho"], e.resumo["encolheu"]), (5000, 100, 4900))

    def test_dar03_nao_dispara(self):
        antes = {"arquivo_log": {"/var/log/auth.log": modelos.descongelar(self.log(5000).dados)}}
        ctx = Contexto(anterior=antes)
        for agora in (self.log(6000), self.log(5000), self.log(100, inode=11)):
            self.assertEqual(dar.detectar_dar_03(self.fotografia(agora), self.cfg, self.agora, ctx), [])
        self.assertEqual(dar.detectar_dar_03(self.fotografia(self.log(1)), self.cfg, self.agora, Contexto()), [])
        self.assertEqual(dar.detectar_dar_03(self.fotografia(), self.cfg, self.agora, ctx), [])
