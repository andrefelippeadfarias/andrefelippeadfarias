"""Testes da política (a trava final antes de qualquer efeito)."""
from __future__ import annotations

import copy
import ipaddress
import random

from guardiao import modelos, politica, tempo
from tests.base import Base
from tests.simulador_sistema import BOOT_ID

EV = "ev-0123456789ab"
ADMIN_V6 = "2001:db8:1234::/48"


class _BasePolitica(Base):
    """Cenário e ajudantes comuns aos testes da política."""

    CONFIG = {
        "administradores": {"ips": ["198.51.100.0/24", "8.8.4.4", "2a00:1450:4001:81a::1"], "usuarios": ["admin"]},
        "telegram": {"id_dono": 1},
        "ssh": {"portas": [22, 2222]},
        "essenciais": {"dns": ["1.1.1.1"], "gateway": [], "extras": ["9.9.9.9"]},
        "protegidos": {"unidades": ["nginx.service"], "executaveis": ["/usr/sbin/nginx"]},
        "web": {"pastas_upload": ["/var/www/uploads"]},
        "isolamento": {"max_min": 30},
        "tetos": {"bloqueios_hora": 3},
    }

    def setUp(self):
        super().setUp()
        self.quando = tempo.iso(self.agora)
        self.foto = self.fotografia(
            self.fato("interface", chave_="eth0", nome="eth0", enderecos=["5.6.7.8", "2a01:4f8:1:2::5"],
                      redes=["5.6.7.0/24"]),
            self.fato("rota_padrao", chave_="ipv4", familia="ipv4", gateway="5.6.7.1", interface="eth0"),
            self.fato("dns", chave_="dns", servidores=["8.8.8.8"], origem="resolv_conf"),
            self.proc(4242, 99, uid=1000), self.proc(1, 5, uid=1000), self.proc(777, 7, uid=0, exe="/usr/sbin/sshd"),
            # 500: sessão SSH cujo pai é o sshd do root (777); 503: Ollama na unidade dele
            self.proc(500, 9, uid=1000, exe="/usr/sbin/sshd", ppid=777), self.proc(501, 1, uid=1000, exe="/usr/sbin/nginx"),
            self.proc(502, 1, uid=1000, unidade="nginx.service", cgroup="/system.slice/nginx.service"),
            self.proc(503, 1, uid=998, exe="/usr/local/bin/ollama", cgroup="/system.slice/ollama.service"),
            self.proc(600, 1, uid=1000, euid=0),
            self.fato("sessao", chave_="10", id="10", usuario="deploy", ip_origem="203.0.113.50"),
            self.fato("sessao", chave_="11", id="11", usuario="deploy", ip_origem="198.51.100.9"),
            self.fato("sessao", chave_="12", id="12", usuario="www-data", ip_origem="45.33.32.156"),
        )
        base = {"escuta": {"tcp/0.0.0.0/80": {"proto": "tcp", "porta": 80}}}
        self.sit = politica.montar_situacao(self.cfg, "proteger", self.agora, foto=self.foto, base=base,
                                            memoria_vigia={"ips_admin": {"77.88.99.10": self.quando}},
                                            evidencias=[(4242, 99, BOOT_ID)], pid_proprio=4000)

    def proc(self, pid, inicio, uid=1000, euid=None, exe="/tmp/x", unidade=None,
             cgroup="/user.slice/user-1000.slice/session-3.scope", ppid=1, exe_confere=True, **outros):
        """Por padrão um processo comum: sessão de usuário, filho do pid 1, executável conferido."""
        outros.setdefault("em_conteiner", False)  # o padrão do catálogo de teste para bool é True
        outros.update(cgroup=cgroup, ppid=ppid, exe_confere=exe_confere)
        return self.fato("processo", chave_=f"{pid}-{inicio}", pid=pid, inicio=inicio, uid=uid,
                         euid=uid if euid is None else euid, exe=exe, unidade=unidade, **outros)

    def acao(self, tipo, alvo=None, parametros=None, origem="regra"):
        return modelos.nova_acao(tipo, alvo or {}, parametros, "" if origem == "dono" else EV, origem, self.quando)

    def dec(self, gravidade="critica", regra=None):
        return modelos.Decisao(EV, regra or gravidade, gravidade, (), (), "", "regra")

    def av(self, acao, sit=None, decisao="padrao", **mudar):
        sit = sit or self.sit
        if mudar:
            sit = politica.Situacao(**{**sit.__dict__, **mudar})
        return politica.avaliar(acao, sit, self.dec() if decisao == "padrao" else decisao)

    def nega(self, regra, acao, **kw):
        p = self.av(acao, **kw)
        self.assertFalse(p.permitida, regra)
        self.assertEqual(p.regra, regra)

    def passa(self, acao, **kw):
        p = self.av(acao, **kw)
        self.assertEqual((p.permitida, p.regra), (True, "permitida"))

    def bloq(self, ip, origem="regra", duracao="1h", tipo="bloquear_ip"):
        acao = self.acao(tipo, {"ip": "45.33.32.156"}, {"duracao": duracao}, origem)
        # o alvo entra cru: a política não confia que Acao já canonizou (ex.: IPv4 mapeado)
        object.__setattr__(acao, "alvo", {"ip": ip})
        return acao

    def proc_acao(self, tipo, pid, inicio, origem="regra", boot=BOOT_ID):
        return self.acao(tipo, {"pid": pid, "inicio": inicio, "boot_id": boot},
                         {"duracao": "1h"} if tipo == "congelar_processo" else None, origem=origem)



class TestPolitica(_BasePolitica):
    def test_ja_liberado(self):
        # FAL-01c: processo já solto (pelo dono ou pelo prazo) não é congelado de novo sozinho
        liberado = politica.montar_situacao(self.cfg, "proteger", self.agora, self.foto,
                                            liberados=[(4242, 99, BOOT_ID)])
        self.assertEqual(liberado.liberados, frozenset({(4242, 99, BOOT_ID)}))
        self.assertEqual(politica.montar_situacao(self.cfg, "proteger", self.agora).liberados, frozenset())
        for origem in ("regra", "regra+cerebro"):
            parecer = politica.avaliar(self.proc_acao("congelar_processo", 4242, 99, origem), liberado, self.dec("alta"))
            self.assertEqual((parecer.permitida, parecer.regra), (False, "ja_liberado"), origem)
        self.assertTrue(politica.avaliar(self.proc_acao("congelar_processo", 4242, 99, "dono"), liberado).permitida)
        # encerrar_processo do mesmo alvo segue as regras de antes
        for evidencias in ((), [(4242, 99, BOOT_ID)]):
            antes = politica.montar_situacao(self.cfg, "proteger", self.agora, self.foto, evidencias=evidencias)
            depois = politica.montar_situacao(self.cfg, "proteger", self.agora, self.foto, evidencias=evidencias,
                                              liberados=[(4242, 99, BOOT_ID)])
            acao = self.proc_acao("encerrar_processo", 4242, 99)
            self.assertEqual(politica.avaliar(acao, antes, self.dec()), politica.avaliar(acao, depois, self.dec()))

    def test_ja_liberado_cede_a_prova_critica(self):
        # R-02: processo solto pelo prazo não fica imune se surgir prova crítica depois
        liberado = politica.montar_situacao(self.cfg, "proteger", self.agora, self.foto,
                                            evidencias=[(4242, 99, BOOT_ID)], liberados=[(4242, 99, BOOT_ID)])
        congela = self.proc_acao("congelar_processo", 4242, 99)
        p = politica.avaliar(congela, liberado, self.dec("alta"))
        self.assertEqual((p.permitida, p.regra), (False, "ja_liberado"))
        p = politica.avaliar(congela, liberado, None)
        self.assertEqual((p.permitida, p.regra), (False, "ja_liberado"))
        p = politica.avaliar(congela, liberado, self.dec("critica"))
        self.assertEqual((p.permitida, p.regra), (True, "permitida"))
        p = politica.avaliar(self.proc_acao("congelar_processo", 4242, 99, "dono"), liberado)
        self.assertEqual((p.permitida, p.regra), (True, "permitida"))
        # root continua protegido mesmo com prova crítica
        root = politica.montar_situacao(self.cfg, "proteger", self.agora, self.foto, liberados=[(777, 7, BOOT_ID)])
        p = politica.avaliar(self.proc_acao("congelar_processo", 777, 7), root, self.dec("critica"))
        self.assertEqual((p.permitida, p.regra), (False, "processo_do_root"))


    # -- situação ------------------------------------------------------------------------
    def test_montar_situacao(self):
        s = self.sit
        self.assertIn("5.6.7.8", s.proprios)
        self.assertIn("2a01:4f8:1:2::5", s.proprios)
        for r in ("5.6.7.1/32", "8.8.8.8/32", "1.1.1.1/32", "9.9.9.9/32"):
            self.assertIn(r, s.essenciais)
        self.assertIn("198.51.100.0/24", s.admins)
        self.assertIn("77.88.99.10/32", s.admins)
        self.assertEqual(s.portas_base, frozenset({"tcp:80"}))
        vazia = politica.montar_situacao(self.cfg, "observar", self.agora, memoria_vigia={"ips_admin": ["x", 3]})
        self.assertEqual(vazia.proprios, ())
        self.assertEqual(vazia.feitas_na_hora, {})
        self.assertNotIn("x", vazia.admins)
        sem = politica.montar_situacao({}, "proteger", self.agora)
        self.assertEqual((sem.admins, sem.essenciais), ((), ()))

    # -- modos e ordem -----------------------------------------------------------------
    def test_modo_parado_ganha_de_tudo(self):
        self.nega("modo_parado", self.bloq("127.0.0.1"), modo="parado")
        self.nega("modo_parado", self.acao("isolar_servidor", parametros={"minutos": 10}, origem="dono"), modo="parado")
        self.nega("modo_parado", self.bloq("45.33.32.156", origem="dono"), modo="parado")
        self.nega("modo_parado", self.acao("soltar_tudo", origem="dono"), modo="desconhecido")

    def test_parado_deixa_o_dono_desfazer(self):
        # R-01: o dono trancado para fora consegue soltar mesmo com o guardião parado
        soltar = self.acao("soltar_tudo", origem="dono")
        desbloq = self.acao("desbloquear_ip", {"ip": "45.33.32.156"}, origem="dono")
        self.passa(soltar, modo="parado")
        self.passa(desbloq, modo="parado")
        self.nega("modo_parado", self.acao("desbloquear_ip", {"ip": "45.33.32.156"}), modo="parado")
        # soltar_tudo não aceita origem regra no contrato; força para provar que a trava também nega
        forjada = copy.copy(soltar)
        object.__setattr__(forjada, "origem", "regra")
        self.nega("modo_parado", forjada, modo="parado")
        self.nega("modo_parado", self.bloq("45.33.32.156"), modo="desconhecido")

    def test_modo_contencao(self):
        self.nega("modo_contencao", self.bloq("45.33.32.156"), modo="contencao")
        self.passa(self.acao("desbloquear_ip", {"ip": "45.33.32.156"}), modo="contencao")
        self.passa(self.acao("soltar_tudo", origem="dono"), modo="contencao")

    def test_observar_avalia_normalmente(self):
        self.passa(self.bloq("45.33.32.156"), modo="observar")
        self.nega("admin_protegido", self.bloq("198.51.100.4"), modo="observar")

    def test_origem_invalida(self):
        a = self.bloq("45.33.32.156")
        object.__setattr__(a, "origem", "cerebro")
        self.nega("origem_invalida", a)
        b = self.acao("soltar_tudo", origem="dono")
        object.__setattr__(b, "origem", "regra")
        object.__setattr__(b, "evento", EV)
        self.nega("origem_invalida", b)
        c = self.bloq("45.33.32.156")
        object.__setattr__(c, "evento", "")
        self.nega("origem_invalida", c)
        d = self.acao("recriar_tabela")
        object.__setattr__(d, "origem", "regra+cerebro")
        self.nega("origem_invalida", d)

    def test_isolamento_longo(self):
        self.nega("isolamento_longo", self.acao("isolar_servidor", parametros={"minutos": 31}, origem="dono"))
        self.passa(self.acao("isolar_servidor", parametros={"minutos": 30}, origem="dono"))

    # -- IPs -------------------------------------------------------------------------
    def test_ip_invalido(self):
        a = self.bloq("45.33.32.156")
        object.__setattr__(a, "alvo", {"ip": "999.1.1.1"})
        self.nega("ip_invalido", a)
        d = self.acao("desbloquear_ip", {"ip": "45.33.32.156"})
        object.__setattr__(d, "alvo", {"ip": "nada"})
        self.nega("ip_invalido", d)

    def test_listas_de_nunca_bloquear(self):
        casos = {
            "loopback": ["127.0.0.1", "::1", "127.9.9.9"],
            "ip_proprio": ["5.6.7.8", "2a01:4f8:1:2::abcd"],
            "admin_protegido": ["198.51.100.200", "8.8.4.4", "77.88.99.10", "2a00:1450:4001:81a::99"],
            "essencial": ["5.6.7.1", "8.8.8.8", "1.1.1.1", "9.9.9.9"],
            "telegram": ["149.154.167.50", "91.108.56.1", "2001:67c:4e8::1", "2001:b28:f23d::9"],
            "metadados": ["169.254.169.254", "169.254.1.1", "fe80::1"],
            "rede_privada": ["10.0.0.5", "192.168.1.1", "172.16.0.1", "100.64.0.1", "fd00::1", "224.0.0.1",
                             "0.0.0.0", "240.0.0.1", "203.0.113.9"],
        }
        for regra, ips in casos.items():
            for ip in ips:
                for tipo in politica.ACOES_DE_IP:
                    with self.subTest(ip=ip, tipo=tipo):
                        self.nega(regra, self.bloq(ip, tipo=tipo, duracao="1h"))
                        self.nega(regra, self.bloq(ip, origem="dono", tipo=tipo))
        self.passa(self.bloq("45.33.32.156"))
        self.passa(self.bloq("45.33.32.156", tipo="bloquear_saida"), decisao=self.dec("alta"))
        self.passa(self.acao("desbloquear_ip", {"ip": "198.51.100.4"}))

    def test_ipv6_de_admin_no_mesmo_64(self):
        cfg = self.montar_config({"administradores": {"ips": ["2a00:1450:4001:81a::1"]}})
        sit = politica.montar_situacao(cfg, "proteger", self.agora)
        # o executor bloqueia o /64: um vizinho do admin derrubaria o admin junto
        self.nega("admin_protegido", self.bloq("2a00:1450:4001:81a:ffff::7"), sit=sit)
        self.passa(self.bloq("2a00:1450:4001:81b::7"), sit=sit)

    def test_ipv4_mapeado(self):
        self.nega("admin_protegido", self.bloq("::ffff:198.51.100.9"), decisao=self.dec())
        sit = politica.montar_situacao(self.cfg, "proteger", self.agora, memoria_vigia={"ips_admin": ["::ffff:45.1.2.3"]})
        self.nega("admin_protegido", self.bloq("45.1.2.3"), sit=sit)
        self.nega("telegram", self.bloq("::ffff:149.154.167.50"))

    # -- portas ----------------------------------------------------------------------
    def test_portas(self):
        def porta(p, proto="tcp", origem="regra"):
            return self.acao("fechar_porta", {"proto": proto, "porta": p}, {"duracao": "1h"}, origem)
        self.nega("porta_ssh", porta(22))
        self.nega("porta_ssh", porta(2222, "udp"))
        self.nega("porta_ssh", porta(22, origem="dono"))
        self.nega("porta_da_base", porta(80))
        self.passa(porta(80, "udp"))
        self.passa(porta(8080))

    # -- processos -------------------------------------------------------------------
    def test_processo_desconhecido(self):
        for tipo in politica.ACOES_DE_PROCESSO:
            self.nega("processo_desconhecido", self.proc_acao(tipo, 9999, 1))
            self.nega("processo_desconhecido", self.proc_acao(tipo, 4242, 98))
            self.nega("processo_desconhecido", self.proc_acao(tipo, 4242, 99, boot="outro-boot"))
            self.nega("processo_desconhecido", self.proc_acao(tipo, 4242, 99), foto=None)
        self.passa(self.proc_acao("congelar_processo", 4242, 99))
        self.passa(self.proc_acao("encerrar_processo", 4242, 99))

    def test_regras_de_processo(self):
        casos = [("pid_reservado", 1, 5), ("processo_do_root", 777, 7), ("processo_do_root", 600, 1),
                 ("processo_protegido", 500, 9), ("processo_protegido", 501, 1),
                 ("processo_protegido", 502, 1), ("processo_protegido", 503, 1)]
        for regra, pid, inicio in casos:
            for tipo in ("congelar_processo", "encerrar_processo"):
                for origem in ("regra", "dono"):
                    with self.subTest(regra=regra, pid=pid, tipo=tipo):
                        self.nega(regra, self.proc_acao(tipo, pid, inicio, origem), evidencias=frozenset({(pid, inicio, BOOT_ID)}))
            # coletar evidências só lê: nenhuma regra de processo abaixo a barra
            self.passa(self.proc_acao("coletar_evidencias", pid, inicio))

    def test_pid_proprio(self):
        foto = self.fotografia(self.proc(4000, 3))
        self.nega("pid_reservado", self.proc_acao("congelar_processo", 4000, 3), foto=foto)
        self.passa(self.proc_acao("congelar_processo", 4000, 3), foto=foto, pid_proprio=None)

    # -- sessões ---------------------------------------------------------------------
    def test_sessao_de_admin(self):
        def sess(sid, usuario, origem="regra"):
            return self.acao("encerrar_sessao", {"sessao": sid, "usuario": usuario}, origem=origem)
        self.nega("sessao_de_admin", sess("10", "admin"))
        self.nega("sessao_de_admin", sess("10", "admin", "dono"))
        self.nega("sessao_de_admin", sess("11", "deploy"))
        self.nega("sessao_de_admin", sess("99", "deploy"))
        self.nega("sessao_de_admin", sess("10", "deploy"), foto=None)
        self.passa(sess("10", "deploy"))
        self.passa(sess("12", "www-data"))

    # -- quarentena ------------------------------------------------------------------
    def test_fora_de_upload(self):
        def q(c, origem="regra"):
            return self.acao("quarentena_arquivo", {"caminho": c}, origem=origem)
        self.passa(q("/var/www/uploads/2026/shell.php"))
        self.nega("fora_de_upload", q("/var/www/uploads/../../../etc/passwd"))
        self.nega("fora_de_upload", q("/var/www/uploads-outro/a.php"))
        self.nega("fora_de_upload", q("/var/www/uploads"))
        self.nega("fora_de_upload", q("/etc/shadow", "dono"))
        a = q("/var/www/uploads/a.php")
        object.__setattr__(a, "alvo", {"caminho": "relativo"})
        self.nega("fora_de_upload", a)

    # -- prazo, gravidade, evidência, teto ------------------------------------------
    def test_prazo_acima_do_teto(self):
        self.nega("prazo_acima_do_teto", self.acao("fechar_porta", {"proto": "tcp", "porta": 8080}, {"duracao": "7d"}))
        self.passa(self.acao("fechar_porta", {"proto": "tcp", "porta": 8080}, {"duracao": "24h"}))
        self.passa(self.bloq("45.33.32.156", duracao="7d"))

    def test_gravidade(self):
        self.nega("gravidade_insuficiente", self.bloq("45.33.32.156"), decisao=None)
        self.nega("gravidade_insuficiente", self.bloq("45.33.32.156"), decisao=self.dec("baixa"))
        self.passa(self.bloq("45.33.32.156"), decisao=self.dec("media"))
        self.passa(self.bloq("45.33.32.156", origem="dono"), decisao=None)
        self.passa(self.proc_acao("congelar_processo", 4242, 99, "dono"), decisao=None)

    def test_regra_insuficiente(self):
        subida = modelos.Decisao(EV, "media", "alta", (), (), "", "regra+cerebro")
        self.nega("regra_insuficiente", self.acao("encerrar_sessao", {"sessao": "10", "usuario": "deploy"}),
                  decisao=subida)
        self.passa(self.acao("encerrar_sessao", {"sessao": "10", "usuario": "deploy"}), decisao=self.dec("alta"))

    def test_sem_evidencia(self):
        foto = self.fotografia(self.proc(4243, 99))
        self.nega("sem_evidencia", self.proc_acao("encerrar_processo", 4243, 99), foto=foto)
        self.nega("sem_evidencia", self.proc_acao("encerrar_processo", 4243, 99, "dono"), foto=foto)
        self.passa(self.proc_acao("congelar_processo", 4243, 99), foto=foto)

    def test_teto_por_hora(self):
        a = self.bloq("45.33.32.156")
        self.passa(a, feitas_na_hora={"bloquear_ip": 2})
        self.nega("teto_por_hora", a, feitas_na_hora={"bloquear_ip": 3})
        sit = politica.Situacao(**{**self.sit.__dict__, "feitas_na_hora": {"bloquear_ip": 3}})
        self.assertTrue(politica.teto_estourado(a, sit))
        self.assertFalse(politica.teto_estourado(a, self.sit))
        dono = self.bloq("45.33.32.156", origem="dono")
        self.passa(dono, feitas_na_hora={"bloquear_ip": 99})
        self.assertFalse(politica.teto_estourado(dono, sit))
        iso = self.acao("isolar_servidor", parametros={"minutos": 5}, origem="dono")
        self.assertFalse(politica.teto_estourado(iso, sit))
        # teto de outra seção do config (quarentena.teto_hora) e padrão do catálogo
        q = self.acao("quarentena_arquivo", {"caminho": "/var/www/uploads/a"})
        self.nega("teto_por_hora", q, feitas_na_hora={"quarentena_arquivo": 20})
        sem_teto = politica.Situacao(**{**self.sit.__dict__, "cfg": {}, "feitas_na_hora": {"alertar": 30}})
        self.assertTrue(politica.teto_estourado(self.acao("alertar", parametros={"aviso": "x", "urgente": True}), sem_teto))

    # -- propriedades ----------------------------------------------------------------
    def test_propriedade_alvos_protegidos_nunca_passam(self):
        rnd = random.Random(20261209)
        redes_admin = [ipaddress.ip_network(r) for r in ("198.51.100.0/24", "2a00:1450:4001:81a::/64")]
        sits = [self.sit] + [politica.Situacao(**{**self.sit.__dict__, "modo": m}) for m in ("observar", "contencao", "parado")]

        def ip_em(rede):
            return str(rede.network_address + rnd.randrange(rede.num_addresses if rede.num_addresses < 2 ** 32 else 2 ** 32))

        geradores = [
            lambda: ip_em(rnd.choice(redes_admin)),
            lambda: rnd.choice(["5.6.7.8", "2a01:4f8:1:2::" + format(rnd.randrange(65536), "x")]),
            lambda: ip_em(rnd.choice([ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("::1/128")])),
            lambda: ip_em(rnd.choice(politica.TELEGRAM)),
            lambda: "::ffff:" + ip_em(redes_admin[0]),
            lambda: ip_em(ipaddress.ip_network("169.254.0.0/16")),
        ]
        procs = [(1, 5), (777, 7), (600, 1), (500, 9), (501, 1), (502, 1), (503, 1)]
        for _ in range(10000):
            escolha = rnd.randrange(4)
            origem = rnd.choice(["regra", "regra+cerebro", "dono"])
            if escolha < 2:
                acao = self.bloq(rnd.choice(geradores)(), origem, rnd.choice(["1h", "24h"]), rnd.choice(politica.ACOES_DE_IP))
            elif escolha == 2:
                acao = self.acao("fechar_porta", {"proto": rnd.choice(["tcp", "udp"]), "porta": rnd.choice([22, 2222])},
                                 {"duracao": "1h"}, origem)
            else:
                pid, inicio = rnd.choice(procs)
                acao = self.proc_acao(rnd.choice(["congelar_processo", "encerrar_processo"]), pid, inicio, origem)
            sit = rnd.choice(sits)
            sit = politica.Situacao(**{**sit.__dict__, "evidencias": frozenset((p, i, BOOT_ID) for p, i in procs)})
            p = politica.avaliar(acao, sit, rnd.choice([None, self.dec("critica")]))
            self.assertFalse(p.permitida, (acao.tipo, acao.alvo))

    def test_propriedade_acoes_legitimas_passam(self):
        rnd = random.Random(424242)
        publica = ipaddress.ip_network("45.0.0.0/8")
        for _ in range(2000):
            escolha = rnd.randrange(4)
            if escolha == 0:
                ip = str(publica.network_address + rnd.randrange(publica.num_addresses))
                acao = self.bloq(ip, rnd.choice(["regra", "regra+cerebro"]), rnd.choice(["1h", "24h", "7d"]))
            elif escolha == 1:
                acao = self.acao("fechar_porta", {"proto": "tcp", "porta": rnd.randrange(3000, 60000)}, {"duracao": "24h"})
            elif escolha == 2:
                acao = self.proc_acao(rnd.choice(["congelar_processo", "encerrar_processo", "coletar_evidencias"]), 4242, 99)
            else:
                acao = self.acao("quarentena_arquivo", {"caminho": f"/var/www/uploads/{rnd.randrange(10 ** 6)}.php"})
            p = politica.avaliar(acao, self.sit, self.dec("critica"))
            self.assertTrue(p.permitida, (acao.tipo, acao.alvo, p.regra))


class TestProtecaoSoComProva(_BasePolitica):
    """Só protege processo de uid comum com prova que o invasor não forja: lugar no cgroup, exe conferido, pai."""

    TIPOS = ("congelar_processo", "encerrar_processo")
    ALVO = 7000

    def regra_de(self, tipo, *outros, cfg=None, **proc):
        """Regra para o processo 7000 numa fotografia com ele e os processos dados."""
        foto = self.fotografia(self.proc(self.ALVO, 3, **proc), *outros)
        sit = politica.Situacao(**{**self.sit.__dict__, "foto": foto, **({"cfg": cfg} if cfg else {})})
        return self.av(self.proc_acao(tipo, self.ALVO, 3), sit=sit).regra

    def protegido(self, *outros, **proc):
        for tipo in self.TIPOS:
            with self.subTest(tipo=tipo, proc=proc):
                self.assertEqual(self.regra_de(tipo, *outros, **proc), "processo_protegido")

    def livre(self, *outros, **proc):
        for tipo in self.TIPOS:
            with self.subTest(tipo=tipo, proc=proc):
                self.assertNotEqual(self.regra_de(tipo, *outros, **proc), "processo_protegido")
                self.assertNotEqual(self.regra_de(tipo, *outros, **proc), "processo_do_root")

    def do_root(self, *outros, **proc):
        for tipo in self.TIPOS:
            with self.subTest(tipo=tipo, proc=proc, root=True):
                self.assertEqual(self.regra_de(tipo, *outros, **{**proc, "uid": 0, "euid": 0}), "processo_do_root")

    def pai(self, uid=0, exe="/usr/sbin/sshd", pid=900, inicio=2, **outros):
        """sshd do root, mais velho que o alvo (que nasce em 3)."""
        return self.proc(pid, inicio, uid=uid, exe=exe, cgroup="/system.slice/ssh.service", **outros)

    # T1
    def test_cron_do_www_data_nao_e_protegido(self):
        for exe in ("/tmp/xmrig", "/usr/bin/bash"):
            caso = dict(uid=33, cgroup="/system.slice/cron.service", unidade="cron.service", exe=exe)
            self.livre(**caso)
            self.do_root(**caso)

    # T2
    def test_unidade_do_dono_so_pelo_caminho_do_cgroup(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["protegidos"]["unidades"] = ["minha-api.service"]
        a64 = "a" * 64
        sim = ("/system.slice/minha-api.service", "/system.slice/system-apps.slice/minha-api.service",
               "/apps.slice/minha-api.service", "/system.slice/minha-api.service/trabalhador")
        nao = ("/user.slice/user-1000.slice/user@1000.service/app.slice/minha-api.service",
               "/lxc.payload.c1/system.slice/minha-api.service",
               "/machine.slice/systemd-nspawn@c1.service/payload/system.slice/minha-api.service",
               "/system.slice/docker-" + a64 + ".scope/system.slice/minha-api.service",
               "/docker/" + a64 + "/system.slice/minha-api.service",
               "/kubepods.slice/kubepods-pod1.slice/cri-containerd-" + a64 + ".scope/system.slice/minha-api.service",
               "/system.slice/outra.service/minha-api.service", None)  # "" o catálogo recusa: vai no teste abaixo
        for cgroup in sim + nao:
            for tipo in self.TIPOS:
                with self.subTest(cgroup=cgroup, tipo=tipo):
                    regra = self.regra_de(tipo, cfg=cfg, uid=1001, exe="/srv/api/bin/api", cgroup=cgroup,
                                          unidade="minha-api.service")
                    if cgroup in sim:
                        self.assertEqual(regra, "processo_protegido")
                    else:
                        self.assertNotEqual(regra, "processo_protegido")
                    root = self.regra_de(tipo, cfg=cfg, uid=0, exe="/srv/api/bin/api", cgroup=cgroup)
                    self.assertEqual(root, "processo_do_root")

    def test_unidade_de_sistema(self):
        self.assertEqual(politica._unidade_de_sistema("/system.slice/a.service/b.service"), "a.service")
        for cgroup in (None, "", 5, "system.slice/a.service", "/a.scope/b.service", "/a.slice"):
            with self.subTest(cgroup=cgroup):
                self.assertIsNone(politica._unidade_de_sistema(cgroup))

    # T3
    def test_caminho_forjado_nao_protege(self):
        caso = dict(uid=1000, exe="/usr/sbin/sshd", exe_confere=False, ppid=900)
        self.livre(self.pai(), **caso)
        self.do_root(self.pai(), **caso)
        self.livre(uid=1000, exe="/usr/sbin/nginx", exe_confere=False)
        self.protegido(uid=1000, exe="/usr/sbin/nginx")

    def test_exe_provado(self):
        self.assertTrue(politica._exe_provado({"exe": "/usr/sbin/sshd", "exe_confere": True}))
        for dados in ({"exe": "/usr/sbin/sshd", "exe_confere": False}, {"exe": "/usr/sbin/sshd"},
                      {"exe": "/usr/sbin/sshd", "exe_confere": 1}, {"exe": "sshd", "exe_confere": True},
                      {"exe": "/usr/sbin/../../tmp/sshd", "exe_confere": True}, {"exe": None, "exe_confere": True},
                      {"exe": ["/usr/sbin/sshd"], "exe_confere": True}):
            with self.subTest(dados=dados):
                self.assertFalse(politica._exe_provado(dados))

    # T4
    def test_familia_do_ssh_pelo_pai(self):
        for exe in ("/usr/sbin/sshd", "/usr/lib/openssh/sshd-session", "/usr/lib/openssh/sshd-auth"):
            filho = dict(uid=1000, exe=exe, ppid=900)
            self.protegido(self.pai(), **filho)
            self.do_root(self.pai(), **filho)
            self.livre(self.pai(uid=1000), **filho)
            self.livre(self.pai(exe="/tmp/sshd"), **filho)
            self.livre(self.pai(exe_confere=False), **filho)
            self.livre(**filho)  # pai fora da fotografia
            self.livre(self.pai(pid=901), uid=1000, exe=exe, ppid=1)  # pai é o pid 1 de teste (fora da foto)
        self.livre(self.proc(1, 5, uid=0, exe="/usr/lib/systemd/systemd", cgroup="/init.scope"),
                   uid=1000, exe="/usr/sbin/sshd", ppid=1)
        self.livre(self.pai(), uid=1000, exe="/tmp/sshd", ppid=900)

    def test_pai_duvidoso_nao_prova_nada(self):
        """REV7-02: dois fatos com o pid do pai, ou pai mais novo que o filho (pid reaproveitado), não protegem."""
        filho = dict(uid=1000, exe="/usr/sbin/sshd", ppid=900)
        intruso = self.proc(900, 1, uid=1000, exe="/tmp/a")  # mesmo pid, outra hora de início
        self.protegido(self.pai(), **filho)
        self.livre(self.pai(), intruso, **filho)
        self.livre(intruso, self.pai(), **filho)
        self.livre(self.pai(inicio=4), **filho)  # o alvo nasceu em 3
        self.protegido(self.pai(inicio=3), **filho)

    # T5
    def test_ollama_so_na_unidade_dele(self):
        caso = dict(uid=998, exe="/usr/local/bin/ollama")
        self.protegido(cgroup="/system.slice/ollama.service", **caso)
        for cgroup in ("/system.slice/cron.service", "/user.slice/user-1000.slice/session-3.scope",
                       "/system.slice/php8.3-fpm.service"):
            self.livre(cgroup=cgroup, **caso)
            self.do_root(cgroup=cgroup, **caso)
        self.livre(cgroup="/system.slice/ollama.service", exe="/usr/local/bin/ollama", uid=998, exe_confere=False)

    # T6
    def test_programa_do_systemd_so_na_unidade_dele(self):
        caso = dict(uid=101, exe="/usr/lib/systemd/systemd-resolved")
        self.protegido(cgroup="/system.slice/systemd-resolved.service", **caso)
        self.livre(cgroup="/system.slice/php8.3-fpm.service", **caso)
        self.do_root(cgroup="/system.slice/php8.3-fpm.service", **caso)

    # T7
    def test_conteiner_com_systemd_proprio(self):
        caso = dict(uid=100000, unidade="evil.service", cgroup="/lxc.payload.c1/system.slice/evil.service",
                    exe="/usr/sbin/sshd", exe_confere=False)
        self.livre(**caso)
        self.do_root(**caso)

    # T8
    def test_processo_comum_em_sessao(self):
        self.livre(exe="/tmp/x")
        self.do_root(exe="/tmp/x")

    # T9: antes bastava o nome do programa ou da unidade
    def test_nome_sozinho_nao_protege_mais(self):
        for exe in ("/usr/bin/dockerd", "/usr/sbin/cron", "/usr/bin/containerd-shim-runc-v2",
                    "/opt/guardiao/bin/python3", "/usr/sbin/sshd", "/usr/local/bin/ollama"):
            self.livre(uid=998, exe=exe)
            self.do_root(uid=998, exe=exe)
        for unidade in ("ssh.service", "cron.service", "docker.service", "guardiao.service", "init.scope"):
            self.livre(uid=1000, exe="/tmp/x", unidade=unidade)
            self.livre(uid=1000, exe="/tmp/x", unidade=unidade,
                       cgroup="/user.slice/user-1000.slice/user@1000.service/app.slice/" + unidade)

    def test_executavel_do_dono_continua(self):
        self.protegido(uid=998, exe="/usr/sbin/nginx")
        self.livre(uid=998, exe="/tmp/usr/sbin/nginx")
