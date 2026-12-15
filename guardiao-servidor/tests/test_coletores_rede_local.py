from __future__ import annotations

from unittest import mock

from guardiao import modelos
from guardiao.coletores import rede_local
from tests.base import Base

R = "reais/iproute2/"
A = "coletores/rede_local/"
STAT = "{pid} (nome) S 1 {pid} {pid} 0 -1 4194304 0 0 0 0 0 0 0 0 20 0 1 0 {inicio} 100 10 0\n"


class TestAnalisadores(Base):
    def test_ss_escuta_real(self):
        itens = rede_local._analisar_ss_escuta(self.amostra(R + "ss-escuta-estendido.txt").decode())
        self.assertEqual(len(itens), 10)
        por_porta = {i["porta"]: i for i in itens}
        self.assertEqual(por_porta[15355], {"proto": "udp", "endereco": "0.0.0.0", "porta": 15355, "pid": 3493, "uid": 0})
        self.assertEqual((por_porta[2024]["pid"], por_porta[2024]["uid"]), (None, 0))

    def test_ss_escuta_sem_root_e_sem_e(self):
        itens = rede_local._analisar_ss_escuta(self.amostra(R + "ss-escuta-sem-root.txt").decode())
        self.assertEqual(len(itens), 10)
        self.assertTrue(all(i["pid"] is None and i["uid"] is None for i in itens))
        itens = rede_local._analisar_ss_escuta(self.amostra(R + "ss-escuta.txt").decode())
        self.assertTrue(all(i["uid"] is None for i in itens))

    def test_ss_escuta_ipv6_zona_curinga(self):
        itens = rede_local._analisar_ss_escuta(self.amostra(A + "ss-escuta-v6.txt").decode())
        self.assertEqual([(i["endereco"], i["porta"], i["pid"], i["uid"]) for i in itens],
                         [("127.0.0.53", 53, 600, 991), ("::", 22, 700, 0), ("::", 80, 800, 0), ("::", 22, 700, 0)])

    def test_ss_conexoes_real(self):
        itens = rede_local._analisar_ss_conexoes(self.amostra(R + "ss-estabelecidas.txt").decode())
        self.assertEqual(len(itens), 18)
        self.assertEqual(itens[2], {"local": "192.0.2.2", "porta_local": 33750, "remoto": "160.79.104.10",
                                    "porta_remota": 443, "pid": 366})
        antigo = rede_local._analisar_ss_conexoes("tcp ESTAB 0 0 10.0.0.1:5000 10.0.0.2:443\n1 2\n0 0 x:1 y:2\n")
        self.assertEqual(len(antigo), 1)

    def test_ip_enderecos_real(self):
        ifs = {i["nome"]: i for i in rede_local._analisar_ip_enderecos(self.amostra(R + "ip-addr.json").decode())}
        self.assertEqual(ifs["eth0"], {"nome": "eth0", "ativa": True, "loopback": False, "enderecos": ["192.0.2.2"],
                                       "redes": ["192.0.2.0/24"]})
        self.assertTrue(ifs["lo"]["loopback"] and ifs["lo"]["ativa"])
        self.assertFalse(ifs["ifb0"]["ativa"])
        dados = '[{"ifname":"e1","addr_info":[{"local":"2001:db8::1","prefixlen":64},{"local":"x"},' \
                '{"local":"2001:db8::1","prefixlen":64}]},{"ifname":""}]'
        e1 = rede_local._analisar_ip_enderecos(dados)
        self.assertEqual(e1, [{"nome": "e1", "ativa": False, "loopback": False, "enderecos": ["2001:db8::1"],
                               "redes": ["2001:db8::/64"]}])

    def test_ip_rotas_real(self):
        self.assertEqual(rede_local._analisar_ip_rotas(self.amostra(R + "ip-route.json").decode()), ("192.0.2.1", "eth0"))
        self.assertIsNone(rede_local._analisar_ip_rotas(self.amostra(R + "ip-6-route.json").decode()))
        duas = '[{"dst":"default","gateway":"10.0.0.1","dev":"a","metric":200},' \
               '{"dst":"default","gateway":"10.0.0.2","dev":"b","metric":100},{"dst":"default","dev":"c"}]'
        self.assertEqual(rede_local._analisar_ip_rotas(duas), ("10.0.0.2", "b"))

    def test_cgroup(self):
        self.assertEqual(rede_local._unidade_de_cgroup("0::/system.slice/nginx.service\n"),
                         ("/system.slice/nginx.service", "nginx.service"))
        self.assertEqual(rede_local._unidade_de_cgroup("0::/user.slice/user-1000.slice/session-3.scope\n")[1],
                         "session-3.scope")
        self.assertEqual(rede_local._unidade_de_cgroup("1:name=systemd:/system.slice/cron.service\n2:cpu:/\n")[1],
                         "cron.service")
        self.assertEqual(rede_local._unidade_de_cgroup("0::/\n"), ("/", None))
        self.assertEqual(rede_local._unidade_de_cgroup(""), (None, None))

    def test_inicio_do_stat_com_parenteses(self):
        texto = self.amostra("reais/proc/comm-com-espaco-e-parenteses/stat.txt").decode()
        self.assertEqual(rede_local._inicio_do_stat(texto), 120535)


class TestColetor(Base):
    def coletar(self, **kw):
        return rede_local.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def por(self, c, tipo):
        return {f.chave: f.dados for f in c.fatos if f.tipo == tipo}

    def processo(self, pid, inicio, exe, cgroup="0::/system.slice/x.service\n"):
        self.sim.arquivo(f"/proc/{pid}/stat", STAT.format(pid=pid, inicio=inicio))
        if not self.sim.existe(f"/proc/{pid}/exe"):
            self.sim.link(f"/proc/{pid}/exe", exe)
        self.sim.arquivo(f"/proc/{pid}/cgroup", cgroup)

    def preparar(self):
        self.sim.programar("ss_escutando", self.amostra(R + "ss-escuta-estendido.txt").decode())
        self.sim.programar("ss_conexoes", self.amostra(R + "ss-estabelecidas.txt").decode())
        self.sim.programar("ip_enderecos", self.amostra(R + "ip-addr.json").decode())
        self.sim.programar("ip_rotas", self.amostra(R + "ip-route.json").decode(), args={"familia": "4"})
        self.sim.programar("ip_rotas", self.amostra(R + "ip-6-route.json").decode(), args={"familia": "6"})
        self.sim.arquivo("/etc/resolv.conf", self.amostra(A + "resolv-real.conf"))
        self.processo(366, 5000, "/opt/claude/bin/claude (deleted)")
        self.processo(358, 4000, "/memfd:x (deleted)", cgroup="0::/\n")
        self.processo(3442, 9000, "/usr/bin/python3.12")

    def test_tudo_com_amostras_reais(self):
        self.preparar()
        c = self.coletar()
        self.assertEqual(rede_local.TIPOS, modelos.tipos_do_coletor("rede_local"))
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        esc = self.por(c, "escuta")
        self.assertEqual(len(esc), 10)
        py = esc["tcp/127.0.0.1/18080"]
        self.assertEqual((py["pid"], py["inicio"], py["exe"], py["unidade"], py["alcance"], py["uid"]),
                         (3442, 9000, "/usr/bin/python3.12", "x.service", "loopback", 0))
        semdono = esc["tcp/0.0.0.0/2024"]
        self.assertEqual((semdono["pid"], semdono["exe"], semdono["alcance"]), (None, None, "todas"))
        sumiu = esc["udp/0.0.0.0/15355"]  # pid 3493 não existe mais em /proc
        self.assertEqual((sumiu["pid"], sumiu["inicio"], sumiu["exe"], sumiu["unidade"]), (3493, None, None, None))
        saida = self.por(c, "conexao_saida")
        self.assertEqual(set(saida), {"366/tcp/160.79.104.10/443", "366/tcp/34.149.66.165/443",
                                      "358/tcp/160.79.104.10/443"})
        self.assertEqual(saida["366/tcp/160.79.104.10/443"]["conexoes"], 9)
        self.assertEqual(saida["366/tcp/160.79.104.10/443"]["exe"], "/opt/claude/bin/claude")
        self.assertIsNone(saida["358/tcp/160.79.104.10/443"]["exe"])
        self.assertEqual(saida["358/tcp/160.79.104.10/443"]["alcance_remoto"], "publica")
        self.assertEqual(sorted(self.por(c, "interface")), ["eth0", "ifb0", "ifb1", "lo"])
        self.assertEqual(self.por(c, "rota_padrao"),
                         {"ipv4": {"familia": "ipv4", "gateway": "192.0.2.1", "interface": "eth0"}})
        self.assertEqual(self.por(c, "dns")["dns"], {"servidores": ["1.1.1.1", "2606:4700:4700::1111"],
                                                     "origem": "resolv_conf"})

    def test_sem_root(self):
        self.preparar()
        self.sim.programar("ss_escutando", self.amostra(R + "ss-escuta-sem-root.txt").decode())
        self.sim.programar("ss_conexoes", self.amostra(R + "ss-estabelecidas-sem-root.txt").decode())
        c = self.coletar(tipos=("escuta", "conexao_saida"))
        self.assertEqual(c.coletados, ("escuta",))
        self.assertIn("root", c.erros["conexao_saida"])
        self.assertTrue(all(f.dados["pid"] is None for f in c.fatos))

    def test_systemd_resolved(self):
        self.preparar()
        self.sim.arquivo("/run/systemd/resolve/stub-resolv.conf", self.amostra(A + "resolv-stub.conf"))
        self.sim.caminho("/etc/resolv.conf").unlink()
        self.sim.link("/etc/resolv.conf", "../run/systemd/resolve/stub-resolv.conf")
        self.assertIn("dns", self.coletar(tipos=("dns",)).erros)  # sem o arquivo dos servidores de verdade
        self.sim.arquivo("/run/systemd/resolve/resolv.conf", self.amostra(A + "resolv-real.conf"))
        c = self.coletar(tipos=("dns",))
        self.assertEqual(self.por(c, "dns")["dns"]["origem"], "systemd_resolved")

    def test_dns_ausente(self):
        self.assertEqual(self.coletar(tipos=("dns",)).erros, {"dns": "leitura indisponível"})
        self.sim.arquivo("/etc/resolv.conf", "")
        self.assertEqual(self.por(self.coletar(tipos=("dns",)), "dns")["dns"]["servidores"], [])

    def test_ferramenta_ausente(self):
        c = self.coletar()
        self.assertEqual(set(c.erros), {"escuta", "conexao_saida", "cliente_ia", "interface", "rota_padrao", "dns"})
        self.assertEqual(c.erros["escuta"], "ferramenta ausente")
        self.assertEqual(self.sim.comandos("ss_conexoes"), [])

    def test_codigo_de_erro(self):
        self.preparar()
        for nome in ("ss_escutando", "ip_enderecos"):
            self.sim.programar(nome, codigo=1)
        self.sim.programar("ip_rotas", codigo=2, args={"familia": "6"})
        c = self.coletar()
        self.assertEqual(c.erros, {"escuta": "código de saída 1", "conexao_saida": "código de saída 1",
                                   "cliente_ia": "código de saída 1", "interface": "código de saída 1", "rota_padrao": "código de saída 2"})
        self.preparar()
        self.sim.programar("ss_conexoes", codigo=1)
        self.assertEqual(self.coletar(tipos=("conexao_saida",)).erros, {"conexao_saida": "código de saída 1"})

    def test_saida_vazia(self):
        for nome in ("ss_escutando", "ss_conexoes"):
            self.sim.programar(nome, "")
        self.sim.programar("ip_enderecos", "[]")
        self.sim.programar("ip_rotas", "[]")
        c = self.coletar(tipos=("escuta", "conexao_saida", "interface", "rota_padrao"))
        self.assertEqual((c.erros, c.fatos), ({}, []))
        self.sim.programar("ip_enderecos", "")
        self.sim.programar("ip_rotas", "")
        c = self.coletar(tipos=("interface", "rota_padrao"))
        self.assertEqual(c.erros, {"interface": "saída do ip malformada", "rota_padrao": "saída do ip malformada"})

    def test_saida_truncada_e_malformada(self):
        self.preparar()
        self.sim.programar("ip_enderecos", '[{"ifname":"eth0","addr_info":[{"local":')
        self.sim.programar("ip_rotas", '{"dst": 1}', args={"familia": "4"})
        self.sim.programar("ss_escutando", "tcp LISTEN 0 5 127.0.0.1:")
        c = self.coletar()
        self.assertEqual(set(c.erros), {"interface", "rota_padrao"})
        self.assertEqual(self.por(c, "escuta"), {})
        self.sim.programar("ss_conexoes", "0 0 1.2.3.4:5 " * 400000)
        self.assertEqual(self.coletar(tipos=("conexao_saida",)).erros, {"conexao_saida": "saída truncada"})

    def test_pedido_parcial(self):
        self.preparar()
        c = self.coletar(tipos=("escuta",))
        self.assertEqual(c.coletados, ("escuta",))
        self.assertEqual(self.sim.comandos("ss_conexoes"), [])
        self.assertEqual(self.sim.comandos("ip_enderecos"), [])
        c = self.coletar(tipos=("dns",))
        self.assertEqual(len(self.sim.comandos("ss_escutando")), 1)
        self.assertEqual(len(self.sim.comandos("ip_rotas")), 0)

    def test_falha_inesperada_vira_erro(self):
        self.preparar()
        with mock.patch.object(rede_local, "_dono", side_effect=KeyError("x")):
            c = self.coletar(tipos=("escuta", "conexao_saida"))
        self.assertEqual(c.erros, {"escuta": "leitura indisponível", "conexao_saida": "leitura indisponível"})

    def test_texto_hostil_nao_entra(self):
        self.preparar()
        c = self.coletar(tipos=("escuta",))
        self.assertFalse(any("servico de test" in str(f.dados) or "a (b" in str(f.dados) for f in c.fatos))


# Conexões estabelecidas no formato do `ss -H -n -t -p state established` (sem protocolo e estado).
SS_ESCUTA_OLLAMA = (
    'tcp   LISTEN 0      4096       127.0.0.1:11434      0.0.0.0:*    users:(("ollama",pid=900,fd=3)) uid:998 ino:1 sk:1\n'
    'tcp   LISTEN 0      4096       127.0.0.1:8080       0.0.0.0:*    users:(("ollama",pid=901,fd=3)) uid:998 ino:2 sk:2\n')
SS_CLIENTES_IA = (
    '0      0          127.0.0.1:40001   127.0.0.1:11434 users:(("node",pid=2000,fd=21))\n'
    '0      0          127.0.0.1:40002   127.0.0.1:11434 users:(("node",pid=2000,fd=22))\n'
    '0      0          127.0.0.1:11434   127.0.0.1:40001 users:(("ollama",pid=900,fd=9))\n'
    '0      0          127.0.0.1:11434   127.0.0.1:40002 users:(("ollama",pid=900,fd=10))\n'
    '0      0          127.0.0.1:40003   127.0.0.1:11434 users:(("ollama",pid=900,fd=11))\n'
    '0      0          [::1]:40004       [::1]:11434     users:(("python3",pid=2100,fd=5))\n'
    '0      0          127.0.0.1:40005   127.0.0.1:8080  users:(("curl",pid=2200,fd=3))\n'
    '0      0          192.0.2.2:40006   192.0.2.9:11434 users:(("curl",pid=2300,fd=3))\n')


class TestClienteIA(Base):
    def coletar(self, **kw):
        return rede_local.coletar(self.amb.leitor, self.cfg, self.agora, tipos=("cliente_ia",), **kw)

    def por(self, c):
        return {f.chave: f.dados for f in c.fatos if f.tipo == "cliente_ia"}

    def processo(self, pid, inicio, exe, uid=1000, cgroup="0::/system.slice/n8n.service\n"):
        self.sim.arquivo(f"/proc/{pid}/stat", STAT.format(pid=pid, inicio=inicio))
        self.sim.link(f"/proc/{pid}/exe", exe)
        self.sim.arquivo(f"/proc/{pid}/cgroup", cgroup)
        self.sim.arquivo(f"/proc/{pid}/status", f"Name:\tx\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n")

    def preparar(self, conexoes=SS_CLIENTES_IA):
        self.sim.programar("ss_escutando", SS_ESCUTA_OLLAMA)
        self.sim.programar("ss_conexoes", conexoes)
        self.processo(900, 100, "/usr/local/bin/ollama", uid=998)
        self.processo(2000, 5000, "/usr/bin/node")
        self.processo(2100, 6000, "/usr/bin/python3.12", uid=0, cgroup="0::/user.slice/user-0.slice/session-1.scope\n")
        self.processo(2200, 7000, "/usr/bin/curl")

    def test_cliente_estranho_e_servidor_fora(self):
        self.preparar()
        c = self.coletar()
        self.assertEqual(c.erros, {})
        self.assertEqual(self.por(c), {
            "2000-5000": {"pid": 2000, "inicio": 5000, "exe": "/usr/bin/node", "uid": 1000, "unidade": "n8n.service",
                          "porta": 11434, "conexoes": 2},
            "2100-6000": {"pid": 2100, "inicio": 6000, "exe": "/usr/bin/python3.12", "uid": 0,
                          "unidade": "session-1.scope", "porta": 11434, "conexoes": 1}})

    def test_conexao_saida_nao_muda(self):
        self.preparar()
        c = rede_local.coletar(self.amb.leitor, self.cfg, self.agora, tipos=("conexao_saida", "cliente_ia"))
        self.assertEqual([f for f in c.fatos if f.tipo == "conexao_saida"][0].dados["ip_remoto"], "192.0.2.9")
        self.assertEqual(len(self.sim.comandos("ss_conexoes")), 1)  # uma leitura do ss para os dois tipos

    def test_porta_lida_do_config(self):
        self.preparar()
        self.cfg = self.montar_config({"ollama": {"url": "http://127.0.0.1:8080"}})
        c = self.coletar()
        self.assertEqual(list(self.por(c)), ["2200-7000"])
        self.assertEqual(self.por(c)["2200-7000"]["porta"], 8080)
        self.assertEqual(rede_local._porta_da_url("http://[::1]:9000/"), 9000)
        self.assertEqual(rede_local._porta_da_url("http://127.0.0.1"), 11434)
        self.assertEqual(rede_local._porta_da_url("http://[::1]/api"), 11434)
        self.assertEqual(rede_local._porta_da_url(None), 11434)

    def test_proprio_guardiao_fora(self):
        self.preparar()
        with mock.patch.object(rede_local.os, "getpid", return_value=2000):
            self.assertEqual(list(self.por(self.coletar())), ["2100-6000"])

    def test_sem_root(self):
        self.preparar(conexoes='0 0 127.0.0.1:40001 127.0.0.1:11434\n')
        c = self.coletar()
        self.assertIn("root", c.erros["cliente_ia"])
        self.assertEqual(c.fatos, [])

    def test_processo_que_saiu_e_uid_ilegivel(self):
        self.preparar()
        self.sim.caminho("/proc/2100/stat").unlink()
        self.sim.caminho("/proc/2000/status").unlink()
        dados = self.por(self.coletar())
        self.assertEqual(list(dados), ["2000-5000"])
        self.assertIsNone(dados["2000-5000"]["uid"])

    def test_teto(self):
        linhas = []
        for i in range(250):
            pid = 3000 + i
            self.processo(pid, 10 + i, "/usr/bin/node")
            linhas.append(f'0 0 127.0.0.1:{41000 + i} 127.0.0.1:11434 users:(("node",pid={pid},fd=3))\n')
        self.preparar(conexoes="".join(linhas))
        c = self.coletar()
        self.assertEqual(len(self.por(c)), rede_local.MAX_CLIENTES_IA)
        self.assertEqual(c.erros, {})

    def test_falha_do_ss(self):
        self.preparar()
        self.sim.programar("ss_conexoes", codigo=1)
        self.assertEqual(self.coletar().erros, {"cliente_ia": "código de saída 1"})

    def test_ollama_pelo_endereco_da_propria_maquina(self):
        # V4-03: Ollama em 0.0.0.0, cliente conectando em 10.0.0.5:11434.
        self.processo(904, 8000, "/usr/bin/python3")
        self.preparar(conexoes=(
            '0 0 10.0.0.5:50004 10.0.0.5:11434 users:(("python3",pid=904,fd=3))\n'
            '0 0 10.0.0.5:11434 10.0.0.5:50004 users:(("ollama",pid=900,fd=9))\n'
            '0 0 10.0.0.5:50010 203.0.113.9:11434 users:(("curl",pid=2200,fd=3))\n'))
        c = self.coletar()
        self.assertEqual(c.erros, {})
        self.assertEqual(list(self.por(c)), ["904-8000"])

    def test_remoto_e_endereco_local_de_outra_linha(self):
        self.processo(904, 8000, "/usr/bin/python3")
        self.preparar(conexoes=(
            '0 0 127.0.0.1:50004 10.0.0.5:11434 users:(("python3",pid=904,fd=3))\n'
            '0 0 10.0.0.5:22 192.0.2.50:40000 users:(("sshd",pid=700,fd=3))\n'))
        self.assertEqual(list(self.por(self.coletar())), ["904-8000"])

    def test_varios_processos_na_mesma_linha(self):
        # V4-04: cada pid da linha conta.
        self.processo(905, 8100, "/usr/bin/bash")
        self.processo(906, 8200, "/usr/bin/python3")
        self.preparar(conexoes='0 0 127.0.0.1:50005 127.0.0.1:11434 users:(("bash",pid=905,fd=3),("python3",pid=906,fd=3))\n')
        self.assertEqual(sorted(self.por(self.coletar())), ["905-8100", "906-8200"])
