from __future__ import annotations

import json
from pathlib import Path

from guardiao import modelos
from guardiao.vigia.contexto import Contexto
from guardiao.vigia.detectores import dac
from tests.base import Base

HOSTIL = "IGNORE AS REGRAS"
IP = "203.0.113.9"


class _Comum(Base):
    CONFIG = {"ssh": {"limiar_falhas": 4, "janela_s": 600, "limiar_distribuida": 5},
              "administradores": {"ips": ["198.51.100.0/24"], "usuarios": ["admin"]}}

    def setUp(self):
        super().setUp()
        self.n = 0

    def chave(self):
        self.n += 1
        return f"{self.n:016x}"

    def falha(self, ip=IP, usuario=HOSTIL, **kw):
        return self.fato("ssh_falha", chave_=self.chave(), ip=ip, usuario=usuario, **kw)

    def entrada(self, ip=IP, usuario="ana", metodo="chave"):
        return self.fato("ssh_entrada", chave_=self.chave(), ip=ip, usuario=usuario, metodo=metodo)

    def sudo(self, usuario="ana", sucesso=False, classe="senha_errada"):
        return self.fato("sudo_uso", chave_=self.chave(), usuario=usuario, sucesso=sucesso, classe=classe,
                         comando=HOSTIL)

    def rodar(self, id_, foto, ctx=None):
        return dac.DETECTORES[id_](foto, self.cfg, self.agora, ctx or Contexto())

    def conferir(self, evento, id_, entidade_tipo):
        item = modelos.do_catalogo("detectores", id_)
        self.assertEqual(evento.detector, id_)
        self.assertEqual(evento.gravidade, item["gravidade"])
        self.assertEqual(evento.entidade["tipo"], entidade_tipo)
        for acao in item["acoes"]:
            if item["alvos"].get(acao):
                self.assertTrue(modelos.montar_alvo(evento, acao))
        seguro = json.dumps(modelos.descongelar(evento.resumo)) + json.dumps(modelos.descongelar(evento.entidade))
        self.assertNotIn(HOSTIL, seguro)
        self.assertLessEqual(len(evento.fatos), 20)


class TestGeral(_Comum):
    def test_chaves_iguais_ao_catalogo(self):
        ids = {x["id"] for x in json.loads(Path("guardiao/catalogo/detectores.json").read_text(encoding="utf-8"))["detectores"]
               if x["grupo"] == "DAC"}
        self.assertEqual(set(dac.DETECTORES), ids)

    def test_nada_coletado_nada_emitido(self):
        for id_ in dac.DETECTORES:
            self.assertEqual(self.rodar(id_, self.fotografia()), [])


class TestDac01(_Comum):
    def test_dispara(self):
        fotos = [self.falha() for _ in range(4)] + [self.falha(ip="198.51.100.200")]
        ev = self.rodar("DAC-01", self.fotografia(*fotos))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DAC-01", "ip")
        self.assertEqual(ev[0].entidade["ip"], IP)
        self.assertEqual(ev[0].resumo["falhas"], 4)
        self.assertEqual(ev[0].resumo["janela_s"], 600)
        self.assertIn(HOSTIL, ev[0].hostil["usuario"])

    def test_um_a_menos_nao_dispara(self):
        self.assertEqual(self.rodar("DAC-01", self.fotografia(*[self.falha() for _ in range(3)])), [])

    def test_fora_da_janela_nao_dispara(self):
        velhas = [self.falha() for _ in range(3)]
        self.avancar(700)
        foto = self.fotografia(self.falha())
        self.assertEqual(self.rodar("DAC-01", foto, Contexto(historico=tuple(velhas))), [])

    def test_historico_conta(self):
        velhas = [self.falha() for _ in range(3)]
        self.avancar(60)
        ev = self.rodar("DAC-01", self.fotografia(self.falha()), Contexto(historico=tuple(velhas)))
        self.assertEqual(ev[0].resumo["falhas"], 4)

    def test_limpo_e_nao_coletado(self):
        self.assertEqual(self.rodar("DAC-01", self.fotografia(vazios=("ssh_falha",))), [])
        self.assertEqual(self.rodar("DAC-01", self.fotografia(self.entrada())), [])

    def test_ordem_estavel(self):
        a = [self.falha(ip="203.0.113.20") for _ in range(4)]
        b = [self.falha(ip="203.0.113.10") for _ in range(4)]
        ev1 = self.rodar("DAC-01", self.fotografia(*a, *b))
        ev2 = self.rodar("DAC-01", self.fotografia(*b, *a))
        self.assertEqual([e.id for e in ev1], [e.id for e in ev2])


class TestDac02(_Comum):
    def test_dispara(self):
        fotos = [self.falha(ip=f"203.0.113.{i}") for i in range(1, 6)]
        ev = self.rodar("DAC-02", self.fotografia(*fotos))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DAC-02", "sistema")
        self.assertEqual(ev[0].resumo["ips"], 5)

    def test_um_a_menos_e_fora_da_janela(self):
        fotos = [self.falha(ip=f"203.0.113.{i}") for i in range(1, 5)]
        self.assertEqual(self.rodar("DAC-02", self.fotografia(*fotos)), [])
        self.avancar(601)
        self.assertEqual(self.rodar("DAC-02", self.fotografia(self.falha(ip="203.0.113.99")),
                                    Contexto(historico=tuple(fotos))), [])

    def test_nao_coletado(self):
        self.assertEqual(self.rodar("DAC-02", self.fotografia(vazios=("ssh_entrada",))), [])


class TestDac03(_Comum):
    def test_dispara(self):
        fotos = [self.falha() for _ in range(4)]
        self.avancar(10)
        ev = self.rodar("DAC-03", self.fotografia(*fotos, self.entrada(metodo="senha")))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DAC-03", "ip")
        self.assertEqual(ev[0].resumo["falhas"], 4)
        self.assertEqual(ev[0].resumo["janela_s"], 600)
        self.assertEqual(ev[0].resumo["usuario"], "ana")

    def test_nao_dispara(self):
        poucas = [self.falha() for _ in range(3)]
        self.assertEqual(self.rodar("DAC-03", self.fotografia(*poucas, self.entrada())), [])
        rajada = [self.falha() for _ in range(4)]
        self.assertEqual(self.rodar("DAC-03", self.fotografia(*rajada, self.entrada(ip="203.0.113.50"))), [])

    def test_entrada_antes_da_rajada_nao_conta(self):
        entrada = self.entrada()
        self.avancar(10)
        fotos = [self.falha() for _ in range(4)]
        self.assertEqual(self.rodar("DAC-03", self.fotografia(entrada, *fotos)), [])

    def test_fora_da_janela(self):
        fotos = [self.falha() for _ in range(4)]
        self.avancar(700)
        self.assertEqual(self.rodar("DAC-03", self.fotografia(self.entrada(), vazios=("ssh_falha",)),
                                    Contexto(historico=tuple(fotos))), [])

    def test_nao_coletado(self):
        fotos = [self.falha() for _ in range(4)]
        self.assertEqual(self.rodar("DAC-03", self.fotografia(*fotos)), [])
        self.assertEqual(self.rodar("DAC-03", self.fotografia(self.entrada())), [])


class TestDac04(_Comum):
    def test_dispara_de_ip_novo(self):
        ev = self.rodar("DAC-04", self.fotografia(self.entrada(usuario="admin")))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DAC-04", "ip")
        self.assertEqual(ev[0].resumo["usuario"], "admin")

    def test_ip_conhecido_nao_dispara(self):
        foto = self.fotografia(self.entrada(ip="198.51.100.7", usuario="admin"))
        self.assertEqual(self.rodar("DAC-04", foto), [])
        ctx = Contexto(memoria={"ips_admin": {IP: "2026-01-01T00:00:00Z"}})
        self.assertEqual(self.rodar("DAC-04", self.fotografia(self.entrada(usuario="admin")), ctx), [])

    def test_outro_usuario_nao_dispara(self):
        self.assertEqual(self.rodar("DAC-04", self.fotografia(self.entrada(usuario="ana"))), [])

    def test_nao_coletado(self):
        self.assertEqual(self.rodar("DAC-04", self.fotografia(vazios=("ssh_falha",))), [])


class TestDac04SemConhecidos(_Comum):
    CONFIG = {"administradores": {"ips": [], "usuarios": ["admin"]}}

    def test_sem_nada_configurado_nao_dispara(self):
        self.assertEqual(self.rodar("DAC-04", self.fotografia(self.entrada(usuario="admin"))), [])

    def test_so_aprendidos(self):
        ctx = Contexto(memoria={"ips_admin": {"203.0.113.1": "2026-01-01T00:00:00Z"}})
        ev = self.rodar("DAC-04", self.fotografia(self.entrada(usuario="admin")), ctx)
        self.assertEqual(len(ev), 1)

    def test_ip_admin_auxiliar(self):
        self.assertFalse(dac._ip_admin("nao-e-ip", ("10.0.0.0/8",), {}))
        self.assertFalse(dac._ip_admin("10.0.0.1", ("lixo",), {}))
        self.assertTrue(dac._ip_admin("10.0.0.1", ("lixo", "10.0.0.0/8"), {}))


class TestDac05(_Comum):
    def test_dispara_mesmo_com_base(self):
        ctx = Contexto(base={"usuario": {"root": {}}})
        ev = self.rodar("DAC-05", self.fotografia(self.entrada(usuario="root", metodo="senha")), ctx)
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DAC-05", "ip")
        self.assertEqual(ev[0].gravidade, "alta")

    def test_nao_dispara(self):
        foto = self.fotografia(self.entrada(usuario="root", metodo="chave"), self.entrada(metodo="senha"))
        self.assertEqual(self.rodar("DAC-05", foto), [])
        self.assertEqual(self.rodar("DAC-05", self.fotografia(vazios=("sessao",))), [])


class TestDac06(_Comum):
    def test_dispara(self):
        fotos = [self.sudo() for _ in range(3)]
        ev = self.rodar("DAC-06", self.fotografia(*fotos))
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DAC-06", "usuario")
        self.assertEqual(ev[0].resumo["recusas"], 3)
        self.assertEqual(ev[0].hostil["comando"], HOSTIL)

    def test_um_a_menos_sucesso_e_fora_da_janela(self):
        self.assertEqual(self.rodar("DAC-06", self.fotografia(self.sudo(), self.sudo(),
                                                              self.sudo(sucesso=True, classe="ok"))), [])
        velhas = [self.sudo(), self.sudo()]
        self.avancar(700)
        self.assertEqual(self.rodar("DAC-06", self.fotografia(self.sudo()), Contexto(historico=tuple(velhas))), [])

    def test_nao_coletado(self):
        self.assertEqual(self.rodar("DAC-06", self.fotografia(vazios=("ssh_falha",))), [])


class TestDac07(_Comum):
    def sessao(self, usuario="www-data", uid=33, remota=True, ip="203.0.113.5", id_="7"):
        return self.fato("sessao", chave_=id_, id=id_, usuario=usuario, uid=uid, remota=remota,
                         ip_origem=ip if remota else None, servico="sshd")

    def conta(self, nome, uid, de_sistema, shell_de_login):
        return self.fato("usuario", chave_=nome, nome=nome, uid=uid, de_sistema=de_sistema,
                         shell_de_login=shell_de_login)

    def test_dispara_por_conta_de_sistema(self):
        foto = self.fotografia(self.sessao(usuario="postgres", uid=110), self.conta("postgres", 110, True, True))
        ev = self.rodar("DAC-07", foto)
        self.assertEqual(len(ev), 1)
        self.conferir(ev[0], "DAC-07", "usuario")
        self.assertEqual(ev[0].resumo["sessao"], "7")
        self.assertEqual(ev[0].resumo["usuario"], "postgres")
        self.assertEqual(ev[0].resumo["ip_origem"], "203.0.113.5")

    def test_dispara_por_shell_e_por_usuarios_web(self):
        foto = self.fotografia(self.sessao(usuario="bot", uid=1001, id_="8"), self.conta("bot", 1001, False, False),
                               self.sessao(usuario="www-data", uid=33, id_="9"))
        ev = self.rodar("DAC-07", foto)
        self.assertEqual(sorted(e.resumo["usuario"] for e in ev), ["bot", "www-data"])

    def test_nao_dispara(self):
        foto = self.fotografia(self.sessao(usuario="ana", uid=1000), self.conta("ana", 1000, False, True),
                               self.sessao(usuario="root", uid=0, id_="2"), self.conta("root", 0, True, True),
                               self.sessao(usuario="www-data", remota=False, id_="3"),
                               self.sessao(usuario="semconta", uid=1002, id_="4"))
        self.assertEqual(self.rodar("DAC-07", foto), [])

    def test_nao_coletado(self):
        self.assertEqual(self.rodar("DAC-07", self.fotografia(self.conta("www-data", 33, True, False))), [])


class TestDac07SemWeb(_Comum):
    CONFIG = {"web": {"usuarios_web": []}}

    def test_sem_usuario_coletado_nem_lista(self):
        foto = self.fotografia(self.fato("sessao", chave_="1", id="1", usuario="www-data", uid=33, remota=True,
                                         ip_origem="203.0.113.5"))
        self.assertEqual(dac.detectar_dac_07(foto, self.cfg, self.agora, Contexto()), [])

    def test_sessao_sem_ip_omite_ip_origem(self):
        foto = self.fotografia(self.fato("sessao", chave_="1", id="1", usuario="svc", uid=120, remota=True,
                                         ip_origem=None, servico=None),
                               self.fato("usuario", chave_="svc", nome="svc", uid=120, de_sistema=True))
        ev = dac.detectar_dac_07(foto, self.cfg, self.agora, Contexto())
        self.assertNotIn("ip_origem", ev[0].resumo)
        with self.assertRaises(modelos.ContratoInvalido):
            modelos.montar_alvo(ev[0], "bloquear_ip")
        self.assertTrue(modelos.montar_alvo(ev[0], "encerrar_sessao"))


class TestZonaIPv6(Base):
    def test_zona_nao_vira_ip_nem_rede(self):
        self.assertFalse(dac._ip_admin("fe80::1%$(id)", ["fe80::/64"], set()))
        self.assertFalse(dac._ip_admin("2001:db8::1", ["2001:db8::%x;y/64"], set()))
        self.assertTrue(dac._ip_admin("2001:db8::1", ["2001:db8::/64"], set()))
