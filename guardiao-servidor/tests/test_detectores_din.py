from __future__ import annotations

import json

from guardiao import modelos
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import din
from tests.base import Base

DIGEST = "d" * 64


def ids_do_grupo(grupo):
    with open("guardiao/catalogo/detectores.json", encoding="utf-8") as arq:
        return {x["id"] for x in json.load(arq)["detectores"] if x["grupo"] == grupo}


def base_de(*fatos, tipos=(), **extra):
    base = {t: {} for t in tipos}
    for f in fatos:
        base.setdefault(f.tipo, {})[f.chave] = modelos.descongelar(f.dados)
    return Contexto(base=base, **extra)


class TestDIN(Base):
    CONFIG = {"ollama": {"modelo": "qwen3:4b", "digest": DIGEST, "uid": 998},
              "disco": {"uso_max_pct": 90}, "registros": {"enxurrada_por_min": 3000, "max_linhas_ciclo": 5000}}

    def um(self, detector, foto, ctx=None):
        eventos = din.DETECTORES[detector](foto, self.cfg, self.agora, ctx or Contexto())
        for e in eventos:
            cat = modelos.do_catalogo("detectores", detector)
            self.assertEqual(e.detector, detector)
            self.assertGreaterEqual(modelos.GRAVIDADES.index(e.gravidade), modelos.GRAVIDADES.index(cat["gravidade"]))
            self.assertEqual(e.entidade["tipo"], cat["entidade"])
            for acao in cat["acoes"]:
                modelos.montar_alvo(e, acao)
        return eventos

    def test_chaves_iguais_ao_catalogo(self):
        self.assertEqual(set(din.DETECTORES), ids_do_grupo("DIN"))

    # ---- DIN-01 ----
    def fw(self, **campos):
        dados = {"ufw_instalado": True, "ufw_ativo": True, "entrada_padrao": "descarta"}
        dados.update(campos)
        return self.fato("firewall", **dados)

    def test_din01(self):
        ctx = base_de(self.fw())
        e = self.um("DIN-01", self.fotografia(self.fw(ufw_ativo=False, entrada_padrao="aceita")), ctx)
        self.assertEqual(len(e), 1)
        self.assertEqual(list(e[0].resumo["problemas"]), ["ufw_desligado", "entrada_aceita"])
        self.assertEqual(e[0].gravidade, "alta")
        removido = self.um("DIN-01", self.fotografia(self.fw(ufw_instalado=False, ufw_ativo=None)), ctx)
        self.assertEqual(list(removido[0].resumo["problemas"]), ["ufw_removido"])
        self.assertEqual(self.um("DIN-01", self.fotografia(self.fw()), ctx), [])
        self.assertEqual(self.um("DIN-01", self.fotografia(self.fw(ufw_ativo=False))), [])
        self.assertEqual(self.um("DIN-01", self.fotografia(), ctx), [])
        self.assertEqual(self.um("DIN-01", self.fotografia(self.fw(ufw_ativo=False)), base_de(tipos=("firewall",))), [])

    # ---- DIN-02 ----
    def tab(self, presente=False, cadeias=()):
        return self.fato("tabela_guardiao", presente=presente, cadeias=list(cadeias), conjuntos=[], regras=0,
                         elementos={})

    def gua(self, modo="proteger", capaz=True):
        return self.fato("guardiao", modo=modo, firewall_capaz=capaz)

    def test_din02(self):
        e = self.um("DIN-02", self.fotografia(self.tab(), self.gua()))
        self.assertEqual((len(e), e[0].entidade["detalhe"], e[0].gravidade), (1, "ausente", "alta"))
        self.assertEqual(len(self.um("DIN-02", self.fotografia(self.tab(True), self.gua()), base_de(self.tab()))), 1)
        anterior = Contexto(anterior={"tabela_guardiao": {"tabela_guardiao": {"elementos": {"bloqueio4": 3}}}})
        e = self.um("DIN-02", self.fotografia(self.tab(), self.gua("observar")), anterior)
        self.assertEqual(e[0].resumo["bloqueios_antes"], 3)
        self.assertEqual(self.um("DIN-02", self.fotografia(self.tab(), self.gua("observar"))), [])
        self.assertEqual(self.um("DIN-02", self.fotografia(self.tab(True, ["entrada"]), self.gua())), [])
        self.assertEqual(self.um("DIN-02", self.fotografia(self.tab(), self.gua(capaz=False))), [])
        self.assertEqual(self.um("DIN-02", self.fotografia(self.tab())), [])
        self.assertEqual(self.um("DIN-02", self.fotografia(self.gua())), [])

    # ---- DIN-03 ----
    def prot(self, nome, ativa=True):
        return self.fato("protecao", chave_=nome, nome=nome, instalada=True, ativa=ativa)

    def test_din03(self):
        ctx = base_de(self.prot("fail2ban"), self.prot("crowdsec"), self.prot("journald", False),
                      self.prot("apparmor"), self.fato("apparmor", ativo=True))
        foto = self.fotografia(self.prot("fail2ban", False), self.prot("crowdsec", False),
                               self.prot("journald", True), self.prot("apparmor", False),
                               self.fato("apparmor", ativo=False))
        e = self.um("DIN-03", foto, ctx)
        self.assertEqual([x.entidade["nome"] for x in e], ["apparmor", "fail2ban"])
        so_aa = self.um("DIN-03", self.fotografia(self.fato("apparmor", ativo=False)), ctx)
        self.assertEqual([x.entidade["nome"] for x in so_aa], ["apparmor"])
        self.assertEqual(self.um("DIN-03", foto), [])
        self.assertEqual(self.um("DIN-03", self.fotografia(), ctx), [])
        self.assertEqual(self.um("DIN-03", self.fotografia(self.prot("fail2ban"), self.fato("apparmor", ativo=True)),
                                 ctx), [])

    # ---- DIN-04 ----
    def oll(self, **campos):
        dados = {"instalado": True, "alcance": "loopback", "uid": 998, "exe_sha256": "a" * 64, "versao": "0.9",
                 "variaveis": {}, "enderecos": ["127.0.0.1"]}
        dados.update(campos)
        return self.fato("ollama", **dados)

    def modelo(self, digest=DIGEST, nome="qwen3:4b"):
        return self.fato("ollama_modelo", chave_=nome, nome=nome, digest=digest)

    def test_din04_absoluta_mesmo_com_base(self):
        ruim = self.oll(alcance="todas", uid=0)
        ctx = base_de(ruim)
        e = self.um("DIN-04", self.fotografia(ruim, self.modelo("e" * 64)), ctx)
        self.assertEqual(list(e[0].resumo["problemas"]), ["escuta_fora_do_loopback", "uid_diferente", "modelo_trocado"])
        self.assertEqual(len(e[0].fatos), 2)

    def test_din04_base_e_limpo(self):
        ctx = base_de(self.oll())
        e = self.um("DIN-04", self.fotografia(self.oll(exe_sha256="b" * 64), self.modelo()), ctx)
        self.assertEqual(list(e[0].resumo["problemas"]), ["exe_sha256_mudou"])
        self.assertEqual(self.um("DIN-04", self.fotografia(self.oll(), self.modelo(), self.modelo("e" * 64, "x")), ctx),
                         [])
        self.assertEqual(self.um("DIN-04", self.fotografia(self.oll(exe_sha256="b" * 64))), [])
        self.assertEqual(self.um("DIN-04", self.fotografia(self.oll(instalado=False, alcance="todas"))), [])
        self.assertEqual(self.um("DIN-04", self.fotografia()), [])

    # ---- DIN-05 ----
    def crit(self, caminho, papel="guardiao", **campos):
        dados = {"caminho": caminho, "papel": papel, "existe": True, "sha256": "a" * 64}
        dados.update(campos)
        return self.fato("arquivo_critico", chave_=caminho, **dados)

    def test_din05(self):
        cod, outro = self.crit("/opt/guardiao/x.py"), self.crit("/etc/passwd", "contas")
        ctx = base_de(cod, outro)
        foto = self.fotografia(self.crit("/opt/guardiao/x.py", sha256="b" * 64),
                               self.crit("/etc/passwd", "contas", sha256="b" * 64))
        e = self.um("DIN-05", foto, ctx)
        self.assertEqual([(x.entidade["caminho"], x.gravidade) for x in e], [("/opt/guardiao/x.py", "critica")])
        self.assertEqual(list(e[0].resumo["mudou"]), ["sha256"])
        self.assertEqual(self.um("DIN-05", self.fotografia(cod), ctx), [])
        self.assertEqual(self.um("DIN-05", foto), [])
        self.assertEqual(self.um("DIN-05", self.fotografia(), ctx), [])

    # ---- DIN-06 ----
    def jor(self, lidas=100, intervalo_s=60, descartadas=0, recusadas=0):
        return self.fato("journal_estado", lidas=lidas, intervalo_s=intervalo_s, descartadas=descartadas,
                         recusadas=recusadas)

    def weblog(self, linhas=10, descartadas=0):
        return self.fato("web_log", chave_="/var/log/nginx/access.log", caminho="/var/log/nginx/access.log",
                         linhas=linhas, descartadas=descartadas)

    def test_din06(self):
        e = self.um("DIN-06", self.fotografia(self.jor(lidas=3001), self.weblog(descartadas=5)))
        e = sorted(e, key=lambda x: x.entidade["item"])
        self.assertEqual([x.entidade["item"] for x in e], ["journald", "web_log"])
        self.assertEqual(list(e[0].resumo["motivos"]), ["taxa"])
        self.assertEqual(e[0].resumo["por_min"], 3001)
        self.assertEqual(self.um("DIN-06", self.fotografia(self.jor(lidas=3000), self.weblog(5000))), [])
        e = self.um("DIN-06", self.fotografia(self.jor(intervalo_s=0, descartadas=2, recusadas=1), self.weblog(5001)))
        e = sorted(e, key=lambda x: x.entidade["item"])
        self.assertEqual(list(e[0].resumo["motivos"]), ["descartadas", "forjadas"])
        self.assertNotIn("por_min", e[0].resumo)
        self.assertEqual(list(e[1].resumo["motivos"]), ["linhas"])
        self.assertEqual(self.um("DIN-06", self.fotografia()), [])

    # ---- DIN-07 ----
    def disco(self, montagem, uso, inodes=None):
        return self.fato("disco", chave_=montagem, montagem=montagem, uso_pct=uso, inodes_uso_pct=inodes)

    def test_din07(self):
        foto = self.fotografia(self.disco("/var", 95), self.disco("/", 50, 90), self.disco("/home", 89, 89),
                               self.disco("/srv", 10))
        e = self.um("DIN-07", foto)
        self.assertEqual([x.entidade["detalhe"] for x in e], ["/", "/var"])
        self.assertEqual(e[1].resumo["uso_pct"], 95)
        self.assertEqual(self.um("DIN-07", self.fotografia(self.disco("/", 89))), [])
        self.assertEqual(self.um("DIN-07", self.fotografia()), [])

    # ---- DIN-08 ----
    def test_din08(self):
        maq = self.fato("maquina", boot_id="b" * 32)
        ctx = Contexto(memoria={"boot_id": "a" * 32})
        e = self.um("DIN-08", self.fotografia(maq), ctx)
        self.assertEqual((e[0].resumo["boot_id"], e[0].resumo["boot_anterior"], e[0].gravidade),
                         ("b" * 32, "a" * 32, "info"))
        self.assertEqual(self.um("DIN-08", self.fotografia(maq), Contexto(memoria={"boot_id": ""})), [])
        self.assertEqual(self.um("DIN-08", self.fotografia(maq), Contexto(memoria={"boot_id": "b" * 32})), [])
        self.assertEqual(self.um("DIN-08", self.fotografia(), ctx), [])
        rei = self.fato("reinicio", chave_="c" * 32, boot_id="c" * 32, boot_anterior=None)
        e = self.um("DIN-08", self.fotografia(rei, maq), ctx)
        self.assertEqual(e[0].resumo["boot_id"], "c" * 32)
        self.assertNotIn("boot_anterior", e[0].resumo)
        self.assertEqual(len(e[0].fatos), 2)
