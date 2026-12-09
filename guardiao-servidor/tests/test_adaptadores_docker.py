from __future__ import annotations

from guardiao.adaptadores import docker
from tests.base import Base

M = "adaptadores/docker/"
A, B = "a1b2c3d4e5f6", "0123456789ab"


class TestAnalisadores(Base):
    def test_ids(self):
        self.assertEqual(docker._analisar_ids(self.amostra(M + "ps-q-nao-verificada.txt").decode()), [A, B])
        self.assertEqual(docker._analisar_ids(""), [])
        with self.assertRaises(ValueError):
            docker._analisar_ids("ZZZ\n")

    def test_perigoso(self):
        d = docker._analisar_inspecao(self.amostra(M + "inspect-perigoso-nao-verificada.json").decode())
        self.assertEqual(d["nome"], "portainer")
        self.assertEqual(d["imagem"], "portainer/portainer-ce:latest")
        self.assertTrue(d["privilegiado"] and d["docker_sock"] and d["rodando"])
        self.assertEqual((d["modo_pid"], d["modo_rede"]), ("host", "host"))
        self.assertEqual(d["capacidades"], ["SYS_ADMIN", "NET_ADMIN"])
        self.assertEqual(d["publicadas"], ["tcp/0.0.0.0/9000", "tcp/0.0.0.0/9443", "tcp/::/9443", "udp/127.0.0.1/5353"])
        self.assertEqual(d["montagens"], ["/var/run/docker.sock:/var/run/docker.sock:rw",
                                          "/var/lib/docker/volumes/dados/_data:/data:ro"])
        self.assertEqual(d["criado_em"], "2026-11-30T12:34:56Z")
        self.assertEqual(d["usuario"], "")

    def test_comportado(self):
        d = docker._analisar_inspecao(self.amostra(M + "inspect-comportado-nao-verificada.json").decode())
        self.assertFalse(d["privilegiado"] or d["docker_sock"])
        self.assertEqual((d["capacidades"], d["opcoes_seguranca"], d["publicadas"]), ([], [], []))
        self.assertTrue(d["somente_leitura"])
        self.assertEqual(d["criado_em"], "2026-11-30T12:00:00Z")

    def test_malformado(self):
        for ruim in ("[", "[]", "[1,2]", "3", '[{"Id":"curto"}]'):
            with self.assertRaises(ValueError):
                docker._analisar_inspecao(ruim)
        self.assertIsNone(docker._criado("2026-13-40T00:00:00Z"))
        self.assertIsNone(docker._criado(None))


class TestColeta(Base):
    def coletar(self, **kw):
        c = docker.coletar(self.amb.leitor, self.cfg, self.agora, **kw)
        self.assertEqual(c.descartados, {})
        return c

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def programar_bom(self):
        self.sim.programar("docker_ids", self.amostra(M + "ps-q-nao-verificada.txt").decode())
        self.sim.programar("docker_inspecionar", self.amostra(M + "inspect-perigoso-nao-verificada.json").decode(), args={"id": A})
        self.sim.programar("docker_inspecionar", self.amostra(M + "inspect-comportado-nao-verificada.json").decode(), args={"id": B})

    def test_dois_conteineres(self):
        self.programar_bom()
        self.sim.arquivo("/run/docker.sock", "", modo=0o660)
        self.sim.arquivo("/etc/docker/daemon.json", '{"hosts": ["unix:///var/run/docker.sock", "tcp://0.0.0.0:2375"]}')
        c = self.coletar()
        self.assertEqual(c.erros, {})
        cs = self.por(c, "conteiner")
        self.assertEqual(sorted(cs), [B, A])
        self.assertTrue(cs[A]["privilegiado"])
        d = self.por(c, "docker")["docker"]
        self.assertEqual((d["estado"], d["conteineres"], d["soquete_modo"], d["api_tcp"]), ("ok", 2, "0660", True))

    def test_lib_como_link_le_usr_lib(self):
        self.programar_bom()
        self.sim.link("/lib", "usr/lib")
        self.sim.arquivo("/usr/lib/systemd/system/docker.service",
                         "ExecStart=/usr/bin/dockerd -H fd:// -H tcp://0.0.0.0:2375\n")
        c = self.coletar()
        self.assertNotIn("docker", c.erros)
        self.assertIs(self.por(c, "docker")["docker"]["api_tcp"], True)

    def test_ausente(self):
        c = self.coletar()
        d = self.por(c, "docker")["docker"]
        self.assertEqual((d["estado"], d["conteineres"], d["api_tcp"], d["soquete_modo"]), ("ausente", 0, None, None))
        self.assertEqual(self.por(c, "conteiner"), {})
        self.assertIn("conteiner", c.coletados)

    def test_parado(self):
        self.sim.programar("docker_ids", "", codigo=1, erro=self.amostra(M + "ps-parado-nao-verificada.txt.stderr").decode())
        self.sim.arquivo("/lib/systemd/system/docker.service", "ExecStart=/usr/bin/dockerd -H fd://\n")
        c = self.coletar()
        d = self.por(c, "docker")["docker"]
        self.assertEqual((d["estado"], d["api_tcp"]), ("desligado", False))
        self.assertIn("conteiner", c.coletados)

    def test_amostras_reais_do_docker_29(self):
        # `docker ps -q` e `docker inspect` capturados de um Docker 29.9.3 de verdade
        ids = docker._analisar_ids(self.amostra("reais/docker/ps-q.txt").decode())
        self.assertEqual(len(ids), 2)
        self.sim.programar("docker_ids", self.amostra("reais/docker/ps-q.txt").decode())
        for nome in ("perigoso", "comportado"):
            texto = self.amostra(f"reais/docker/inspect-{nome}.json").decode()
            ident = docker._analisar_inspecao(texto)["id"]
            self.sim.programar("docker_inspecionar", texto, args={"id": next(i for i in ids if ident.startswith(i))})
        c = self.coletar()
        self.assertEqual(c.erros, {})
        por_nome = {f["nome"]: f for f in self.por(c, "conteiner").values()}
        ruim, bom = por_nome["perigoso"], por_nome["comportado"]
        self.assertEqual((ruim["privilegiado"], ruim["modo_pid"], ruim["docker_sock"], ruim["publicadas"]),
                         (True, "host", True, ["tcp/0.0.0.0/8081"]))
        self.assertEqual((bom["privilegiado"], bom["docker_sock"], bom["publicadas"], bom["somente_leitura"]),
                         (False, False, ["tcp/127.0.0.1/8082"], True))
        self.assertEqual(bom["opcoes_seguranca"], ["no-new-privileges"])

    def test_parado_mensagem_do_docker_novo(self):
        # saída real do Docker 29 com o serviço parado (tests/amostras/reais/docker/)
        self.sim.programar("docker_ids", "", codigo=1, erro=self.amostra("reais/docker/ps-parado.txt.stderr").decode())
        c = self.coletar()
        self.assertEqual(self.por(c, "docker")["docker"]["estado"], "desligado")
        self.assertNotIn("conteiner", c.erros)

    def test_codigo_de_erro_e_malformado(self):
        self.sim.programar("docker_ids", "", codigo=2)
        c = self.coletar()
        self.assertEqual(c.erros, {"conteiner": "código de saída 2"})
        self.assertEqual(self.por(c, "docker")["docker"]["estado"], "erro")
        self.sim.programar("docker_ids", "isto nao e id\n")
        c = self.coletar()
        self.assertEqual(c.erros, {"conteiner": "lista de contêineres malformada"})

    def test_inspecao_falha_malformada_e_sumiu(self):
        self.sim.programar("docker_ids", A + "\n" + B + "\n")
        self.sim.programar("docker_inspecionar", "", codigo=1, erro=self.amostra(M + "inspect-sumiu-nao-verificada.txt.stderr").decode(),
                           args={"id": A})
        self.sim.programar("docker_inspecionar", self.amostra(M + "inspect-comportado-nao-verificada.json").decode(), args={"id": B})
        c = self.coletar()
        self.assertEqual(list(self.por(c, "conteiner")), [B])
        self.sim.programar("docker_inspecionar", '[{"Id": "x"', args={"id": B})
        self.assertEqual(self.coletar().erros, {"conteiner": "inspeção malformada"})
        self.sim.programar("docker_inspecionar", "[", codigo=0, esgotou=True, args={"id": B})
        self.assertEqual(self.coletar().erros, {"conteiner": "tempo esgotado"})

    def test_vazio(self):
        self.sim.programar("docker_ids", "")
        c = self.coletar()
        self.assertEqual(self.por(c, "docker")["docker"]["conteineres"], 0)
        self.assertEqual(self.sim.comandos("docker_inspecionar"), [])

    def test_pedido_parcial(self):
        self.programar_bom()
        c = self.coletar(tipos=("docker",))
        self.assertEqual(self.sim.comandos("docker_inspecionar"), [])
        self.assertEqual(c.coletados, ("docker",))
        self.assertEqual(self.coletar(tipos=("bancos",)).fatos, [])
        self.assertEqual(len(self.sim.comandos("docker_ids")), 1)


class TestDesligado(Base):
    CONFIG = {"adaptadores": {"docker": False}}

    def test_desligado(self):
        c = docker.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertEqual([f.dados["estado"] for f in c.fatos], ["desligado"])
        self.assertEqual(self.sim.comandos(), [])
