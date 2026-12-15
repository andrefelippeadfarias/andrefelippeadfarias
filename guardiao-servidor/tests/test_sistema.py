"""Testes de guardiao/sistema.py e do simulador do sistema.

Quase tudo roda sobre o `SistemaSimulado`, com `barrar_real` armado: se um desses testes
criar processo ou mandar sinal de verdade, falha. As exceções são as classes marcadas com
`REAL = True`, que chamam o `Sistema` de verdade só com binários inofensivos (/bin/true,
/bin/echo, /bin/sleep, ...) declarados em tabela própria do teste, mandam sinal apenas a
um processo filho criado aqui e usam um soquete AF_UNIX em pasta temporária.
"""

from __future__ import annotations

import ast
import dataclasses
import errno
import hashlib
import inspect
import ipaddress
import os
import pwd
import signal
import socket
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from guardiao import sistema
from guardiao.sistema import (EFEITOS, LEITURAS, CaminhoRecusado, Comando, ComandoNegado, EfeitoNegado, Efeitos,
                              IdentidadeDivergente, Leitor, Parametro, ParametroInvalido, Primitivo, Saida, Sistema,
                              inicio_do_stat, montar_argv, notificar_systemd, permitidos_por_modo, preparar_entrada,
                              validar_parametros)
from tests.simulador_sistema import BOOT_ID, SistemaSimulado, ToqueReal, barrar_real

PACOTE = Path(sistema.__file__).parent
AMOSTRAS = Path(__file__).parent / "amostras" / "reais"
CURSOR = "s=d66fb08b972a418b96c11c5104455a2c;i=5d9;b=59171c6ecd8e4ff79e0afb6ad0d04917;m=5e232edc;t=6622922677f7a;x=5ba7aaea586db5c6"
QUARENTENA = sistema.PASTA_QUARENTENA
UPLOAD = "/var/www/site/wp-content/uploads/shell.php"
COMANDOS = [c for c in list(LEITURAS.values()) + list(EFEITOS.values()) if isinstance(c, Comando)]


def exemplo(parametro: Parametro):
    """Um valor válido para cada tipo de parâmetro."""
    fixos = {"porta": 443, "ip": "203.0.113.7", "rede": "203.0.113.0/24", "unidade": "ssh.service",
             "usuario": "www-data", "cursor": CURSOR, "conteiner": "0123456789ab", "nome": "sshd"}
    if parametro.tipo in fixos:
        return fixos[parametro.tipo]
    if parametro.tipo in ("caminho", "repositorio"):
        return "/home/x" if parametro.prefixos[0] == "/" else parametro.prefixos[0] + "/x"
    if parametro.tipo == "inteiro":
        return parametro.minimo
    return (parametro.opcoes or sistema.CONJUNTOS_NFT)[0]


def exemplos(comando: Comando) -> dict:
    return {nome: exemplo(p) for nome, p in comando.parametros.items()}


class BaseSimulada(unittest.TestCase):
    def setUp(self):
        barrar_real(self)
        self.sim = SistemaSimulado()
        self.addCleanup(self.sim.fechar)
        self.leitor = self.sim.leitor()

    def efeitos(self, modo="proteger", validadores=None, pastas_upload=("/var/www",)) -> Efeitos:
        return Efeitos(self.sim, permitidos_por_modo(modo), validadores, pastas_upload=pastas_upload)


# ---------------------------------------------------------------------------
# Tabelas
# ---------------------------------------------------------------------------

class TestTabelas(unittest.TestCase):
    def test_binarios_por_caminho_absoluto_e_nunca_um_interpretador(self):
        proibidos = {"sh", "bash", "dash", "zsh", "env", "sudo", "su", "xargs", "awk", "perl", "ruby", "python",
                     "python3", "busybox", "nohup", "timeout"}
        for comando in COMANDOS:
            for binario in comando.binarios:
                self.assertTrue(binario.startswith("/"), comando.nome)
                self.assertNotIn(os.path.basename(binario), proibidos, comando.nome)

    def test_cada_tabela_so_tem_a_sua_classe(self):
        self.assertTrue(all(c.classe == "leitura" for c in LEITURAS.values()))
        self.assertTrue(all(e.classe in ("aplicar", "desfazer") for e in EFEITOS.values()))
        self.assertFalse(set(LEITURAS) & set(EFEITOS))

    def test_tabelas_sao_fechadas(self):
        with self.assertRaises(TypeError):
            LEITURAS["rm"] = Comando("rm", ("/bin/rm",))
        with self.assertRaises(TypeError):
            EFEITOS["sinal_parar"] = None
        with self.assertRaises(dataclasses.FrozenInstanceError):
            LEITURAS["who"].argv = ("-a",)
        with self.assertRaises(TypeError):
            LEITURAS["ssh_audit"].parametros["porta"] = Parametro("nome")

    def test_todo_comando_monta_e_cada_parametro_ocupa_um_elemento(self):
        for comando in COMANDOS:
            with self.subTest(comando=comando.nome):
                argv = montar_argv(comando, exemplos(comando))
                self.assertEqual(len(argv), len(comando.argv))
                self.assertFalse([e for e in argv if sistema._MARCADOR.search(e)])
                self.assertTrue(all(isinstance(e, str) and e and "\x00" not in e and "\n" not in e for e in argv))

    def test_comandos_exatos_do_anexo_g(self):
        esperado = {
            "cscli_decisoes": ("decisions", "list", "-o", "json", "-l", "0"),
            "cscli_alertas": ("alerts", "list", "-o", "json", "--since", "1h"),
            "cscli_bloqueadores": ("bouncers", "list", "-o", "json"),
            "fail2ban_estado": ("status",),
            "fail2ban_jaula": ("status", "sshd"),
            "wp_nucleo": ("--path=/var/www/x", "core", "verify-checksums", "--include-root", "--format=json"),
            "wp_plugins_somas": ("--path=/var/www/x", "--skip-plugins", "--skip-themes", "plugin", "verify-checksums",
                                 "--all", "--format=json"),
            "wp_plugins_lista": ("--path=/var/www/x", "--skip-plugins", "--skip-themes", "plugin", "list",
                                 "--fields=name,version,update_version,status", "--format=json"),
            "yr_arquivo": ("scan", "--output-format", "ndjson", "--threads", "1", "--timeout", "300",
                           "/opt/guardiao/x", "/var/www/x"),
            "yr_lista": ("scan", "--output-format", "ndjson", "--threads", "1", "--timeout", "300", "--scan-list",
                         "/opt/guardiao/x", "/var/lib/guardiao/x"),
            "ssh_audit": ("-j", "-p", "443", "127.0.0.1"),
            "needrestart": ("-b",),
            "systemd_seguranca": ("security", "--json=short", "--no-pager", "ssh.service"),
            "systemd_seguranca_texto": ("security", "--no-pager", "ssh.service"),
            "dpkg_verificar": ("--verify",),
            "docker_ids": ("ps", "-q"),
            "docker_inspecionar": ("inspect", "0123456789ab"),
            "redis_ping": ("-h", "127.0.0.1", "-p", "443", "PING"),
            "cscli_permitidos": ("allowlists", "list", "-o", "json"),
            "dpkg_dono": ("-S", "/home/x"),
            "psql_hba": ("-XAt", "-c",
                         "select type,database,user_name,address,netmask,auth_method,error from pg_hba_file_rules"),
            "mysql_usuarios": ("-B", "-N", "-e", "select user,host,plugin,authentication_string='' from mysql.user"),
            "borg_arquivos": ("list", "--json", "--last", "1", "/mnt/x"),
            "lynis_auditoria": ("audit", "system", "--cronjob", "--report-file", "/var/lib/guardiao/lynis-report.dat",
                                "--log-file", "/var/lib/guardiao/lynis.log"),
            "journal_ssh": ("-o", "json", "--no-pager", "--after-cursor=" + CURSOR, "-n", "20000",
                            "_SYSTEMD_UNIT=ssh.service",
                            "_SYSTEMD_UNIT=sshd.service"),
            "nft_elemento_ip": ("get", "element", "inet", "guardiao", "admins4", "{", "203.0.113.7", "}"),
            "nft_guardiao": ("-j", "list", "table", "inet", "guardiao"),
            "openssl_certificado": ("x509", "-noout", "-enddate", "-subject", "-issuer", "-in", "/etc/letsencrypt/x"),
            "sshd_efetivo": ("-T",),
            "ufw_estado": ("status", "verbose"),
            "aa_status": ("--json",),
            "crontab_usuario": ("-l", "-u", "www-data"),
        }
        for nome, argv in esperado.items():
            with self.subTest(comando=nome):
                self.assertEqual(montar_argv(LEITURAS[nome], exemplos(LEITURAS[nome])), argv)
        restic = montar_argv(LEITURAS["restic_instantaneos"], {})
        self.assertEqual(restic[-4:], ("snapshots", "--json", "--latest", "1"))
        for chave in ("isca", "sensivel", "exec_web"):
            simples = montar_argv(LEITURAS[f"ausearch_{chave}"], {})
            incremental = montar_argv(LEITURAS[f"ausearch_{chave}_incremental"], {})
            self.assertEqual(simples, ("--input-logs", "-k", f"guardiao_{chave}", "--format", "raw"))
            self.assertNotIn("--checkpoint", simples)
            self.assertEqual(incremental[-2:], ("--checkpoint", f"/var/lib/guardiao/ausearch-{chave}.ponto"))

    def test_detalhes_que_protegem(self):
        self.assertTrue(LEITURAS["dpkg_verificar"].prioridade_baixa and LEITURAS["find_suid"].prioridade_baixa)
        self.assertTrue(LEITURAS["lynis_auditoria"].prioridade_baixa)
        for nome in ("yr_arquivo", "yr_lista"):  # o yr não tem --cpu-limit: a contenção é o nice e uma thread
            self.assertTrue(LEITURAS[nome].prioridade_baixa)
            self.assertNotIn("--cpu-limit", LEITURAS[nome].argv)
        self.assertFalse(any(c.entrada for c in LEITURAS.values()))  # leitura nenhuma recebe entrada padrão
        self.assertFalse(any("authentication_string from" in e or ",authentication_string," in e
                             for e in LEITURAS["mysql_usuarios"].argv))  # o hash da senha nunca é pedido
        self.assertIn("-xdev", LEITURAS["find_suid"].argv)
        self.assertTrue(all(LEITURAS[n].como_usuario for n in ("wp_nucleo", "wp_plugins_somas", "wp_plugins_lista")))
        self.assertIn("Debug::NoLocking=true", LEITURAS["apt_atualizaveis"].argv)
        self.assertEqual(LEITURAS["nft_elemento_ip"].codigos_ok, (0, 1))
        self.assertEqual(LEITURAS["ssh_audit"].codigos_ok, (0, 2, 3))  # 3 é "achou falhas"; 1 é "não conectou"
        self.assertEqual(LEITURAS["redis_ping"].codigos_ok, (0,))  # NOAUTH sai em stdout com 0; 1 é falha
        for nome in ("journal_ssh", "journal_sudo"):  # teto de linhas além do cursor
            self.assertIn("20000", LEITURAS[nome].argv)
        self.assertEqual(LEITURAS["borg_arquivos"].entrada, "")  # entrada padrão fechada
        self.assertNotIn("--cpu-limit", LEITURAS["yr_arquivo"].argv)
        self.assertTrue(LEITURAS["yr_arquivo"].prioridade_baixa)
        self.assertNotIn("csv", LEITURAS["ausearch_isca"].argv)
        self.assertIn("netmask", LEITURAS["psql_hba"].argv[-1])
        self.assertIn("authentication_string=''", LEITURAS["mysql_usuarios"].argv[-1])
        self.assertIn("systemd_seguranca_texto", LEITURAS)
        self.assertFalse(any("bypass" in e for c in COMANDOS for e in c.argv))

    def test_efeitos_da_tabela(self):
        self.assertEqual(montar_argv(EFEITOS["cscli_remover_decisao"], {"ip": "203.0.113.7"}),
                         ("decisions", "delete", "--ip=203.0.113.7"))
        self.assertEqual(montar_argv(EFEITOS["loginctl_encerrar_sessao"], {"sessao": 12}), ("terminate-session", "12"))
        for nome in ("nft_aplicar", "nft_desfazer"):
            self.assertEqual(EFEITOS[nome].argv, ("-f", "-"))
            self.assertTrue(EFEITOS[nome].exige_validador)
        classes = {nome: efeito.classe for nome, efeito in EFEITOS.items()}
        self.assertEqual(classes, {
            "nft_aplicar": "aplicar", "nft_desfazer": "desfazer", "cscli_remover_decisao": "desfazer",
            "loginctl_encerrar_sessao": "aplicar", "sinal_parar": "aplicar", "sinal_encerrar": "aplicar",
            "sinal_matar": "aplicar", "sinal_continuar": "desfazer", "arquivo_quarentena": "aplicar",
            "arquivo_restaurar": "desfazer"})
        sinais = {n: e.sinal for n, e in EFEITOS.items() if isinstance(e, Primitivo) and e.sinal}
        self.assertEqual(sinais, {"sinal_parar": signal.SIGSTOP, "sinal_encerrar": signal.SIGTERM,
                                  "sinal_matar": signal.SIGKILL, "sinal_continuar": signal.SIGCONT})

    def test_entrada_de_tabela_mal_formada_e_recusada_na_declaracao(self):
        porta = {"porta": Parametro("porta")}
        ruins = [
            dict(nome="x", binarios=("true",)),                                   # binário relativo
            dict(nome="X y", binarios=("/bin/true",)),                            # nome fora do padrão
            dict(nome="x", binarios=()),                                          # sem binário
            dict(nome="x", binarios=("/bin/true",), argv=("{porta}",)),           # marcador sem parâmetro
            dict(nome="x", binarios=("/bin/true",), parametros=porta),            # parâmetro sem marcador
            dict(nome="x", binarios=("/bin/true",), argv=("{porta}:{porta}",), parametros=porta),
            dict(nome="x", binarios=("/bin/true",), argv=("{porta}", "{porta}"), parametros=porta),
            dict(nome="x", binarios=("/bin/true",), argv=("a\nb",)),              # controle no argv
            dict(nome="x", binarios=("/bin/true",), classe="apagar"),
            dict(nome="x", binarios=("/bin/true",), entrada="livre"),
            dict(nome="x", binarios=("/bin/true",), tempo_s=0),
            dict(nome="x", binarios=("/bin/true",), como_usuario=True),           # sem o parâmetro usuario
            dict(nome="x", binarios=("/bin/true",), argv=("{p}",), parametros={"p": Parametro("livre")}),
            dict(nome="x", binarios=("/bin/true",), argv=("{nome}",), parametros={"nome": Parametro("nome")}),
            dict(nome="x", binarios=("/bin/true",), ambiente=(("LD PRELOAD", "x"),)),
        ]
        for campos in ruins:
            with self.subTest(campos=campos):
                with self.assertRaises(ValueError):
                    Comando(**campos)

    def test_indice_recusa_repetido_e_tabela_errada(self):
        leitura = Comando("a", ("/bin/true",))
        efeito = Comando("b", ("/bin/true",), classe="aplicar")
        script = Comando("c", ("/bin/true",), entrada="validada")
        for leitura_esperada, itens in ((True, (leitura, leitura)), (True, (efeito,)), (False, (leitura,)),
                                        (True, (script,))):
            with self.assertRaises(ValueError):
                sistema._indexar(leitura_esperada, *itens)


# ---------------------------------------------------------------------------
# Parâmetros
# ---------------------------------------------------------------------------

class TestParametros(unittest.TestCase):
    MALICIOSOS = [
        ("systemctl_mostrar", {"unidade": "-x.service"}),
        ("systemctl_mostrar", {"unidade": "--property=ExecStart"}),
        ("systemctl_mostrar", {"unidade": "ssh.service\n"}),
        ("systemctl_mostrar", {"unidade": "ssh\x00.service"}),
        ("systemctl_mostrar", {"unidade": "a b.service"}),
        ("systemctl_mostrar", {"unidade": "ssh"}),
        ("systemctl_mostrar", {"unidade": 7}),
        ("crontab_usuario", {"usuario": "-u"}),
        ("crontab_usuario", {"usuario": "root\nx"}),
        ("crontab_usuario", {"usuario": ""}),
        ("crontab_usuario", {"usuario": "a" * 40}),
        ("crontab_usuario", {"usuario": "joao silva"}),
        ("openssl_certificado", {"arquivo": "/etc/ssl/../shadow"}),
        ("openssl_certificado", {"arquivo": "/etc/shadow"}),
        ("openssl_certificado", {"arquivo": "/etc/sslx/cert.pem"}),
        ("openssl_certificado", {"arquivo": "etc/ssl/cert.pem"}),
        ("openssl_certificado", {"arquivo": "/etc/ssl/a\nb"}),
        ("openssl_certificado", {"arquivo": "/etc/ssl/a\x00b"}),
        ("openssl_certificado", {"arquivo": "/etc/ssl//cert.pem"}),
        ("openssl_certificado", {"arquivo": "/etc/ssl/./cert.pem"}),
        ("openssl_certificado", {"arquivo": "-in"}),
        ("openssl_certificado", {"arquivo": "/etc/ssl/" + "a" * 5000}),
        ("nft_elemento_ip", {"conjunto": "banidos4", "ip": "203.0.113.7; flush ruleset"}),
        ("nft_elemento_ip", {"conjunto": "banidos4", "ip": "203.0.113.7/24"}),
        ("nft_elemento_ip", {"conjunto": "banidos4", "ip": "fe80::1%eth0"}),
        ("nft_elemento_ip", {"conjunto": "banidos4", "ip": "999.1.1.1"}),
        ("nft_elemento_ip", {"conjunto": "banidos4", "ip": "-1"}),
        ("nft_elemento_ip", {"conjunto": "portas_tcp", "ip": "203.0.113.7"}),
        ("nft_elemento_ip", {"conjunto": "nao_existe", "ip": "203.0.113.7"}),
        ("nft_elemento_ip", {"conjunto": "banidos4 }; flush ruleset; {", "ip": "203.0.113.7"}),
        ("nft_elemento_rede", {"conjunto": "admins4", "rede": "10.0.0.1/8"}),
        ("nft_elemento_rede", {"conjunto": "admins4", "rede": "10.0.0.0"}),
        ("nft_elemento_rede", {"conjunto": "banidos4", "rede": "10.0.0.0/8"}),
        ("nft_elemento_protocolo", {"protocolo": "ipv4, ipv6"}),
        # V1: endereço não especificado, rede larga demais, unidade começando por '-' ou com barra invertida
        ("nft_elemento_ip", {"conjunto": "banidos4", "ip": "0.0.0.0"}),
        ("nft_elemento_ip", {"conjunto": "banidos6", "ip": "::"}),
        ("nft_elemento_rede", {"conjunto": "admins4", "rede": "0.0.0.0/0"}),
        ("nft_elemento_rede", {"conjunto": "admins6", "rede": "::/0"}),
        ("nft_elemento_rede", {"conjunto": "admins4", "rede": "10.0.0.0/7"}),
        ("nft_elemento_rede", {"conjunto": "admins6", "rede": "2000::/3"}),
        ("systemctl_ativo", {"unidade": "-x.service"}),
        ("systemctl_ativo", {"unidade": "..\\x.service"}),
        ("systemctl_ativo", {"unidade": ".x.service"}),
        ("ssh_audit", {"porta": 0}),
        ("ssh_audit", {"porta": 65536}),
        ("ssh_audit", {"porta": "22; id"}),
        ("ssh_audit", {"porta": "-1"}),
        ("ssh_audit", {"porta": True}),
        ("ssh_audit", {"porta": 22.0}),
        ("journal_ssh", {"cursor": "x"}),
        ("journal_ssh", {"cursor": "s=abc;i=1 --file=/etc/shadow"}),
        ("journal_ssh", {"cursor": "-s=1;i=2"}),
        ("docker_inspecionar", {"id": "--format={{.}}"}),
        ("docker_inspecionar", {"id": "abc"}),
        ("docker_inspecionar", {"id": "ABCDEF123456"}),
        ("fail2ban_jaula", {"jaula": "-h"}),
        ("fail2ban_jaula", {"jaula": "sshd x"}),
        ("fail2ban_jaula", {"jaula": "a/b"}),
        ("loginctl_sessao", {"sessao": 0}),
        ("loginctl_sessao", {"sessao": -1}),
        ("loginctl_sessao", {"sessao": "abc"}),
        ("loginctl_sessao", {"sessao": 2 ** 31}),
        ("ip_rotas", {"familia": "4 -6"}),
        ("ip_rotas", {"familia": "7"}),
        ("find_suid", {"raiz": "/home/../etc"}),
        ("wp_nucleo", {"site": "/etc", "usuario": "www-data"}),
        ("wp_nucleo", {"site": "/var/www/loja", "usuario": "root"}),      # wp-cli nunca como root
        ("who", {"extra": "1"}),                                           # parâmetro sobrando
        ("ssh_audit", {}),                                                 # parâmetro faltando
    ]

    def test_parametro_malicioso_e_recusado_sem_repetir_o_valor(self):
        for nome, args in self.MALICIOSOS:
            with self.subTest(comando=nome, args=args):
                with self.assertRaises(ParametroInvalido) as recusa:
                    validar_parametros(LEITURAS[nome], args)
                self.assertNotIn("flush", str(recusa.exception))
                self.assertNotIn("shadow", str(recusa.exception))

    def test_valores_validos_saem_normalizados(self):
        v = validar_parametros
        self.assertEqual(v(LEITURAS["ssh_audit"], {"porta": 22}), {"porta": "22"})
        self.assertEqual(v(LEITURAS["ssh_audit"], {"porta": "2222"}), {"porta": "2222"})
        ip = v(LEITURAS["nft_elemento_ip"], {"conjunto": "banidos6", "ip": ipaddress.ip_address("2001:DB8::1")})
        self.assertEqual(ip["ip"], "2001:db8::1")
        self.assertEqual(v(LEITURAS["nft_elemento_ip"], {"conjunto": "banidos6", "ip": "2001:0db8:0::0001"})["ip"],
                         "2001:db8::1")
        rede = v(LEITURAS["nft_elemento_rede"], {"conjunto": "admins4", "rede": ipaddress.ip_network("10.0.0.0/8")})
        self.assertEqual(rede["rede"], "10.0.0.0/8")
        self.assertEqual(v(LEITURAS["find_suid"], {"raiz": "/"}), {"raiz": "/"})
        mapeado = v(LEITURAS["nft_elemento_ip"], {"conjunto": "banidos4", "ip": "::ffff:127.0.0.1"})
        self.assertEqual(mapeado["ip"], "127.0.0.1")  # V1: IPv4 mapeado vira IPv4
        self.assertEqual(v(LEITURAS["nft_elemento_rede"], {"conjunto": "admins6", "rede": "2001:db8::/32"})["rede"],
                         "2001:db8::/32")
        self.assertEqual(v(LEITURAS["systemctl_ativo"], {"unidade": "user@1000.service"})["unidade"],
                         "user@1000.service")

    def test_revalidar_o_que_ja_foi_validado_nao_muda_nada(self):
        for comando in COMANDOS:
            valores = validar_parametros(comando, exemplos(comando))
            self.assertEqual(validar_parametros(comando, valores), valores, comando.nome)

    def test_caminho_com_espaco_continua_um_unico_argumento(self):
        argv = montar_argv(LEITURAS["wp_nucleo"], {"site": "/var/www/meu site; id $(x)", "usuario": "www-data"})
        self.assertEqual(argv[0], "--path=/var/www/meu site; id $(x)")
        self.assertEqual(len(argv), len(LEITURAS["wp_nucleo"].argv))

    def test_entrada_padrao(self):
        with self.assertRaises(ParametroInvalido):
            preparar_entrada(LEITURAS["who"], "qualquer coisa")
        self.assertIsNone(preparar_entrada(LEITURAS["who"], None))
        script = EFEITOS["nft_aplicar"]
        self.assertEqual(preparar_entrada(script, "add table inet guardiao\n"), b"add table inet guardiao\n")
        for ruim in (None, "", b"add table inet guardiao", 7, "flush\x00ruleset", "a" * (sistema.MAX_ENTRADA + 1)):
            with self.subTest(entrada=str(ruim)[:30]):
                with self.assertRaises(ParametroInvalido):
                    preparar_entrada(script, ruim)

    def test_inicio_do_stat_com_nome_hostil(self):
        real = (AMOSTRAS / "proc" / "comm-com-espaco-e-parenteses" / "stat.txt").read_text(encoding="utf-8")
        self.assertEqual(inicio_do_stat(real), 120535)
        self.assertEqual(inicio_do_stat("7 (a) b) c) S " + " ".join(str(n) for n in range(4, 40))), 22)
        for ruim in ("", "7 (sem fim", "7 (curto) S 1 2 3", "7 (x) S " + " ".join(["z"] * 30)):
            with self.assertRaises(ValueError):
                inicio_do_stat(ruim)

    def test_permitidos_por_modo(self):
        self.assertEqual(permitidos_por_modo("proteger"), frozenset(EFEITOS))
        self.assertEqual(permitidos_por_modo("contencao"), frozenset(
            {"nft_desfazer", "cscli_remover_decisao", "sinal_continuar", "arquivo_restaurar"}))
        self.assertEqual(permitidos_por_modo("observar"), frozenset())
        self.assertEqual(permitidos_por_modo("parado"), frozenset())
        with self.assertRaises(ValueError):
            permitidos_por_modo("livre")


# ---------------------------------------------------------------------------
# Leitor
# ---------------------------------------------------------------------------

class TestLeitorComandos(BaseSimulada):
    def test_leitura_programada_devolve_saida_e_fica_registrada(self):
        self.sim.programar("sshd_efetivo", "port 22\npermitrootlogin no\n")
        saida = self.leitor.rodar("sshd_efetivo")
        self.assertEqual((saida.codigo, saida.saida, saida.ok, saida.ausente), (0, "port 22\npermitrootlogin no\n", True, False))
        self.assertEqual([c.nome for c in self.sim.comandos()], ["sshd_efetivo"])
        self.assertEqual(self.sim.efeitos_feitos(), [])

    def test_ferramenta_ausente_nao_e_excecao(self):
        saida = self.leitor.rodar("cscli_decisoes")
        self.assertTrue(saida.ausente)
        self.assertFalse(saida.ok)
        self.assertEqual(saida.codigo, -1)
        self.sim.programar("lynis_auditoria", ausente=True)
        self.assertTrue(self.leitor.rodar("lynis_auditoria").ausente)

    def test_comando_fora_da_tabela_e_recusado(self):
        for nome in ("rm", "nft_aplicar", "sinal_matar", "", None, 7, "ss_escutando; id"):
            with self.subTest(nome=nome):
                with self.assertRaises(ComandoNegado):
                    self.leitor.rodar(nome)
        self.assertEqual(self.sim.chamadas, [])

    def test_parametro_invalido_nao_chega_ao_sistema(self):
        with self.assertRaises(ParametroInvalido):
            self.leitor.rodar("systemctl_mostrar", unidade="--help")
        with self.assertRaises(ParametroInvalido):
            self.leitor.rodar("who", entrada="texto")  # leitura não tem entrada padrão: vira parâmetro desconhecido
        self.assertEqual(self.sim.chamadas, [])

    def test_codigo_aceito_tempo_esgotado_e_corte(self):
        self.sim.programar("nft_elemento_ip", codigo=1)
        self.sim.programar("nft_elemento_ip", "elemento\n", args={"ip": "203.0.113.7"})
        ausente = self.leitor.rodar("nft_elemento_ip", conjunto="banidos4", ip="203.0.113.8")
        presente = self.leitor.rodar("nft_elemento_ip", conjunto="banidos4", ip="203.0.113.7")
        self.assertEqual((ausente.codigo, ausente.ok, presente.codigo, presente.ok), (1, True, 0, True))
        self.sim.programar("sshd_efetivo", codigo=255, erro="sshd: no hostkeys available")
        self.assertFalse(self.leitor.rodar("sshd_efetivo").ok)
        self.sim.programar("dpkg_verificar", esgotou=True, duracao_ms=900000)
        lenta = self.leitor.rodar("dpkg_verificar")
        self.assertEqual((lenta.esgotou, lenta.ok, lenta.codigo, lenta.duracao_ms), (True, False, -1, 900000))
        self.sim.programar("who", "x" * (LEITURAS["who"].max_bytes + 10))
        grande = self.leitor.rodar("who")
        self.assertEqual((grande.truncada, grande.ok, len(grande.saida)), (True, False, LEITURAS["who"].max_bytes))

    def test_lista_de_arquivos_do_yr_e_um_arquivo_na_pasta_do_guardiao(self):
        self.sim.programar("yr_lista", "")
        self.leitor.rodar("yr_lista", regras="/opt/guardiao/regras.yar", lista="/var/lib/guardiao/yr-lista.txt")
        chamada = self.sim.comandos("yr_lista")[0]
        self.assertIsNone(chamada.entrada)
        self.assertEqual(chamada.args, {"regras": "/opt/guardiao/regras.yar",
                                        "lista": "/var/lib/guardiao/yr-lista.txt"})
        for fora in ("/tmp/lista.txt", "/var/www/lista.txt", "/var/lib/guardiao/../../etc/passwd", "/dev/stdin"):
            with self.subTest(lista=fora):
                with self.assertRaises(ParametroInvalido):
                    self.leitor.rodar("yr_lista", regras="/opt/guardiao/regras.yar", lista=fora)
        self.assertEqual(len(self.sim.comandos("yr_lista")), 1)

    def test_leitor_nao_expoe_o_sistema(self):
        self.assertTrue(all(nome.startswith("_") for nome in vars(self.leitor)))


class TestLeitorArquivos(BaseSimulada):
    def setUp(self):
        super().setUp()
        self.fora = tempfile.mkdtemp(prefix="guardiao-fora-")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.fora, ignore_errors=True))
        self.segredo = Path(self.fora) / "segredo.txt"
        self.segredo.write_text("SEGREDO-DE-FORA", encoding="utf-8")
        self.sim.arquivo("/etc/passwd", "root:x:0:0::/root:/bin/bash\n", 0o644)

    def test_ler_respeita_o_limite_de_bytes(self):
        self.assertEqual(self.leitor.ler("/etc/passwd", 4), b"root")
        self.assertEqual(self.leitor.ler("/etc/passwd", 10 ** 6), b"root:x:0:0::/root:/bin/bash\n")
        self.assertEqual(self.leitor.ler("/etc/passwd", 0), b"")
        self.assertEqual(self.leitor.ler("//etc/./passwd", 4), b"root")
        self.sim.arquivo("/var/log/bruto", b"ol\xe1\xff")
        self.assertEqual(self.leitor.ler_texto("/var/log/bruto", 100), "ol��")

    def test_ler_a_partir_de_um_deslocamento(self):
        self.assertEqual(self.leitor.ler("/etc/passwd", 4, inicio=5), b"x:0:")
        self.assertEqual(self.leitor.ler("/etc/passwd", 100, inicio=27), b"\n")
        self.assertEqual(self.leitor.ler("/etc/passwd", 100, inicio=28), b"")
        self.assertEqual(self.leitor.ler("/etc/passwd", 100, inicio=10 ** 9), b"")
        self.assertEqual(self.leitor.ler("/etc/passwd", 4, inicio=-3), b"root")

    def test_ler_so_arquivo_regular(self):
        with self.assertRaises(FileNotFoundError):
            self.leitor.ler("/etc/nao-existe", 10)
        with self.assertRaises(CaminhoRecusado):
            self.leitor.ler("/etc", 10)
        os.mkfifo(self.sim.caminho("/etc/fila"))
        with self.assertRaises(CaminhoRecusado):
            self.leitor.ler("/etc/fila", 10)  # e não fica preso esperando quem escreva
        with self.assertRaises(CaminhoRecusado):
            self.leitor.resumo("/etc", 10)

    def test_caminho_que_tenta_sair_da_raiz_e_recusado(self):
        for caminho in ("/../etc/passwd", "/etc/../../etc/passwd", "etc/passwd", "", "/etc/pas\x00swd", None, 7,
                        "../" * 20 + "etc/passwd"):
            with self.subTest(caminho=caminho):
                with self.assertRaises(CaminhoRecusado):
                    self.leitor.ler(caminho, 100)
                self.assertFalse(self.leitor.existe(caminho))

    def test_link_nao_e_seguido(self):
        self.sim.link("/var/www/atalho", str(self.segredo))
        self.sim.link("/var/www/pasta", self.fora)
        for caminho in ("/var/www/atalho", "/var/www/pasta/segredo.txt"):
            with self.subTest(caminho=caminho):
                with self.assertRaises(OSError):
                    self.leitor.ler(caminho, 100)
                with self.assertRaises(OSError):
                    self.leitor.resumo(caminho, 100)
        with self.assertRaises(OSError):
            self.leitor.listar("/var/www/pasta", 10)
        with self.assertRaises(CaminhoRecusado):
            self.leitor.estado("/var/www/pasta/segredo.txt")

    def test_link_seguido_continua_preso_na_raiz(self):
        # absoluto: recomeça da raiz falsa, nunca da máquina
        self.sim.link("/var/www/atalho", str(self.segredo))
        with self.assertRaises(FileNotFoundError):
            self.leitor.ler("/var/www/atalho", 100, seguir_link=True)
        self.sim.link("/var/www/senhas", "/etc/passwd")
        self.assertEqual(self.leitor.ler("/var/www/senhas", 4, seguir_link=True), b"root")
        # relativo com '..' de sobra: para na raiz falsa
        self.sim.link("/var/www/sobe", "../../../../../../../../etc/passwd")
        self.assertEqual(self.leitor.ler("/var/www/sobe", 4, seguir_link=True), b"root")
        # link no meio do caminho, relativo e absoluto
        self.sim.arquivo("/dados/real/a.txt", "oi")
        self.sim.link("/atalho", "/dados/real")
        self.sim.link("/dados/perto", "real")
        self.assertEqual(self.leitor.ler("/atalho/a.txt", 10, seguir_link=True), b"oi")
        self.assertEqual(self.leitor.ler("/dados/perto/a.txt", 10, seguir_link=True), b"oi")
        self.assertEqual(self.leitor.listar("/atalho", 10, seguir_link=True), ["a.txt"])
        self.assertEqual(self.leitor.estado("/atalho", seguir_link=True).tipo, "pasta")
        self.sim.link("/para-a-raiz", "/")
        self.assertEqual(self.leitor.estado("/para-a-raiz", seguir_link=True).tipo, "pasta")

    def test_link_em_circulo_tem_fim(self):
        self.sim.link("/a", "/b")
        self.sim.link("/b", "/a")
        with self.assertRaises(CaminhoRecusado) as recusa:
            self.leitor.ler("/a", 10, seguir_link=True)
        self.assertEqual(recusa.exception.errno, errno.ELOOP)

    def test_estado_e_lstat(self):
        self.sim.arquivo("/usr/bin/passwd", b"x" * 123, 0o4755)
        self.sim.pasta("/tmp", 0o1777)
        self.sim.link("/etc/atalho", "passwd")
        suid = self.leitor.estado("/usr/bin/passwd")
        real = os.lstat(self.sim.caminho("/usr/bin/passwd"))
        self.assertEqual((suid.tipo, suid.modo, suid.tamanho, suid.uid, suid.gid, suid.inode, suid.dispositivo),
                         ("arquivo", 0o4755, 123, real.st_uid, real.st_gid, real.st_ino, real.st_dev))
        self.assertEqual(suid.mtime, real.st_mtime)
        self.assertEqual((self.leitor.estado("/tmp").tipo, self.leitor.estado("/tmp").modo), ("pasta", 0o1777))
        self.assertEqual(self.leitor.estado("/").tipo, "pasta")
        self.assertEqual(self.leitor.estado("/etc/atalho").tipo, "link")
        self.assertEqual(self.leitor.estado("/etc/atalho", seguir_link=True).tipo, "arquivo")
        os.mkfifo(self.sim.caminho("/etc/fila"))
        self.assertEqual(self.leitor.estado("/etc/fila").tipo, "fifo")
        with self.assertRaises(FileNotFoundError):
            self.leitor.estado("/etc/nada")

    def test_link_devolve_o_alvo_como_esta_gravado(self):
        self.sim.link("/proc/77/exe", "/tmp/.x/minerador (deleted)")
        self.assertEqual(self.leitor.link("/proc/77/exe"), "/tmp/.x/minerador (deleted)")
        self.sim.link("/proc/atalho", "77")
        with self.assertRaises(CaminhoRecusado):
            self.leitor.link("/proc/atalho/exe")
        with self.assertRaises(OSError):
            self.leitor.link("/etc/passwd")  # não é link

    def test_existe(self):
        self.sim.link("/etc/quebrado", "/nao/existe")
        self.assertTrue(self.leitor.existe("/etc/passwd"))
        self.assertTrue(self.leitor.existe("/etc"))
        self.assertTrue(self.leitor.existe("/etc/quebrado"))  # o link existe, mesmo sem alvo
        self.assertFalse(self.leitor.existe("/etc/nada"))
        self.assertFalse(self.leitor.existe("/etc/passwd/x"))

    def test_listar_em_ordem_e_com_limite(self):
        for nome in ("c.conf", "a.conf", "b.conf"):
            self.sim.arquivo(f"/etc/cron.d/{nome}")
        self.assertEqual(self.leitor.listar("/etc/cron.d", 10), ["a.conf", "b.conf", "c.conf"])
        self.assertEqual(len(self.leitor.listar("/etc/cron.d", 2)), 2)
        self.assertEqual(self.leitor.listar("/etc/cron.d", 0), [])
        self.assertEqual(self.leitor.listar("/", 10), ["etc"])
        with self.assertRaises(OSError):
            self.leitor.listar("/etc/passwd", 10)

    def test_resumo_e_espaco(self):
        self.sim.arquivo("/var/www/a.php", b"<?php echo 1;")
        self.assertEqual(self.leitor.resumo("/var/www/a.php", 1000), hashlib.sha256(b"<?php echo 1;").hexdigest())
        with self.assertRaises(CaminhoRecusado) as recusa:
            self.leitor.resumo("/var/www/a.php", 5)
        self.assertEqual(recusa.exception.errno, errno.EFBIG)
        espaco = self.leitor.espaco("/var/www")
        self.assertGreater(espaco.total, 0)
        self.assertGreaterEqual(espaco.total, espaco.livre)
        self.assertGreaterEqual(espaco.inodes, espaco.inodes_livres)

    def test_mesmo_arquivo_compara_dispositivo_e_inode(self):
        self.sim.arquivo("/usr/sbin/sshd", b"ELF-sshd", 0o755)
        self.sim.arquivo("/usr/sbin/copia", b"ELF-sshd", 0o755)
        self.sim.link("/proc/7/exe", "/usr/sbin/sshd")
        self.assertTrue(self.leitor.mesmo_arquivo("/proc/7/exe", "/usr/sbin/sshd"))
        self.assertFalse(self.leitor.mesmo_arquivo("/proc/7/exe", "/usr/sbin/copia"))  # mesmo conteúdo não basta
        self.assertFalse(self.leitor.mesmo_arquivo("/proc/7/exe", "/usr/sbin"))  # pasta
        with self.assertRaises(OSError):
            self.leitor.mesmo_arquivo("/proc/7/exe", "/usr/sbin/nao-existe")
        self.sim.link("/proc/8/exe", "/usr/sbin/sumiu")
        with self.assertRaises(OSError):
            self.leitor.mesmo_arquivo("/proc/8/exe", "/usr/sbin/sshd")

    def test_mesmo_arquivo_nao_segue_link_no_caminho(self):
        self.sim.arquivo("/usr/sbin/sshd", b"ELF-sshd", 0o755)
        self.sim.link("/usr/sbin/atalho", "/usr/sbin/sshd")
        self.sim.link("/proc/7/exe", "/usr/sbin/sshd")
        try:
            self.assertFalse(self.leitor.mesmo_arquivo("/proc/7/exe", "/usr/sbin/atalho"))
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Efeitos
# ---------------------------------------------------------------------------

def aprova(entrada):
    return True


class TestEfeitosPermissao(BaseSimulada):
    def tentar_tudo(self, efeitos: Efeitos) -> dict:
        """Tenta cada efeito da tabela e devolve {nome: passou}."""
        resultado = {}
        for nome, efeito in EFEITOS.items():
            self.sim.processo(4321, 1000, "parado")
            self.sim.arquivo(UPLOAD, "<?php", 0o644) if not self.sim.existe(UPLOAD) else None
            guardado = f"{QUARENTENA}/{nome}/shell.php"
            self.sim.arquivo(guardado, "<?php", 0o600)
            try:
                if isinstance(efeito, Comando):
                    efeitos.rodar(nome, entrada="flush set inet guardiao banidos4\n" if efeito.entrada else None,
                                  **exemplos(efeito))
                elif efeito.sinal:
                    efeitos.sinalizar(4321, 1000, nome, BOOT_ID)
                elif nome == "arquivo_quarentena":
                    efeitos.mover(UPLOAD, f"{QUARENTENA}/{nome}/novo.php", nome, 1000)
                    efeitos.modo_arquivo(guardado, 0o000, nome)
                else:
                    efeitos.mover(guardado, "/var/www/site/devolvido.php", nome, 1000)
                    efeitos.modo_arquivo("/var/www/site/devolvido.php", 0o644, nome)
                resultado[nome] = True
            except EfeitoNegado as negado:
                self.assertEqual(negado.efeito, nome)
                self.assertIn("modo atual", negado.motivo)
                resultado[nome] = False
        return resultado

    def test_observar_e_parado_recusam_tudo(self):
        for modo in ("observar", "parado"):
            with self.subTest(modo=modo):
                validadores = {"nft_aplicar": aprova, "nft_desfazer": aprova}
                resultado = self.tentar_tudo(self.efeitos(modo, validadores))
                self.assertEqual(set(resultado.values()), {False})
                self.assertEqual(len(resultado), len(EFEITOS))
                self.assertEqual(self.sim.chamadas, [])
                self.assertEqual(self.sim.processos[4321].estado, "parado")

    def test_contencao_so_desfaz(self):
        resultado = self.tentar_tudo(self.efeitos("contencao", {"nft_aplicar": aprova, "nft_desfazer": aprova}))
        passaram = {nome for nome, passou in resultado.items() if passou}
        self.assertEqual(passaram, {"nft_desfazer", "cscli_remover_decisao", "sinal_continuar", "arquivo_restaurar"})
        self.assertTrue(all(EFEITOS[nome].classe == "desfazer" for nome in passaram))
        feitos = [c.nome for c in self.sim.efeitos_feitos()]
        self.assertEqual(feitos, ["nft_desfazer", "cscli_remover_decisao", "SIGCONT", "mover", "modo_arquivo"])

    def test_proteger_libera_todos(self):
        resultado = self.tentar_tudo(self.efeitos("proteger", {"nft_aplicar": aprova, "nft_desfazer": aprova}))
        self.assertEqual(set(resultado.values()), {True})

    def test_nome_fora_da_tabela(self):
        efeitos = self.efeitos("proteger")
        for nome in ("rm", "ss_escutando", "", None, 5, "nft_aplicar; id"):
            with self.subTest(nome=nome):
                with self.assertRaises(EfeitoNegado) as negado:
                    efeitos.rodar(nome)
                self.assertIn("tabela", negado.exception.motivo)
        self.assertEqual(EfeitoNegado("x y; rm", "teste").efeito, "?")  # nome estranho não é repetido
        with self.assertRaises(ValueError):
            Efeitos(self.sim, frozenset({"rm"}))
        self.assertEqual(self.sim.chamadas, [])

    def test_primitivo_nao_roda_como_comando(self):
        with self.assertRaises(EfeitoNegado) as negado:
            self.efeitos().rodar("sinal_matar")
        self.assertIn("não é comando", negado.exception.motivo)

    def test_parametro_de_efeito_tambem_e_validado(self):
        efeitos = self.efeitos()
        for ip in ("-x", "203.0.113.7 --all", "203.0.113.0/24", ""):
            with self.assertRaises(ParametroInvalido):
                efeitos.rodar("cscli_remover_decisao", ip=ip)
        with self.assertRaises(ParametroInvalido):
            efeitos.rodar("loginctl_encerrar_sessao", sessao="1; reboot")
        with self.assertRaises(ParametroInvalido):
            efeitos.rodar("cscli_remover_decisao", entrada="x", ip="203.0.113.7")
        self.assertEqual(self.sim.chamadas, [])
        self.sim.programar("cscli_remover_decisao", "1 decision(s) deleted\n")
        self.assertTrue(efeitos.rodar("cscli_remover_decisao", ip="203.0.113.7").ok)
        self.assertEqual(self.sim.efeitos_feitos()[0].args, {"ip": "203.0.113.7"})

    def test_efeito_que_exige_validador_sem_validador_e_recusado(self):
        script = "add element inet guardiao banidos4 { 203.0.113.7 timeout 1h }\n"
        with self.assertRaises(EfeitoNegado) as negado:
            self.efeitos().rodar("nft_aplicar", entrada=script)
        self.assertIn("exige validador", negado.exception.motivo)
        with self.assertRaises(EfeitoNegado):  # validador do outro efeito não serve
            self.efeitos(validadores={"nft_desfazer": aprova}).rodar("nft_aplicar", entrada=script)
        self.assertEqual(self.sim.chamadas, [])

    def test_validador_tem_de_devolver_true(self):
        script = "add element inet guardiao banidos4 { 203.0.113.7 timeout 1h }\n"

        def explode(entrada):
            raise ValueError("linha fora da gramática")

        for validador in (lambda e: False, lambda e: None, lambda e: "ok", lambda e: 1, explode):
            with self.assertRaises(EfeitoNegado) as negado:
                self.efeitos(validadores={"nft_aplicar": validador}).rodar("nft_aplicar", entrada=script)
            self.assertIn("validador", negado.exception.motivo)
        self.assertEqual(self.sim.chamadas, [])
        vistos = []
        self.sim.programar("nft_aplicar", "")
        efeitos = self.efeitos(validadores={"nft_aplicar": lambda e: vistos.append(e) is None})
        self.assertTrue(efeitos.rodar("nft_aplicar", entrada=script).ok)
        self.assertEqual(vistos, [script])
        self.assertEqual(self.sim.efeitos_feitos()[0].entrada, script.encode("utf-8"))
        with self.assertRaises(ParametroInvalido):  # script vazio nem chega ao validador
            efeitos.rodar("nft_aplicar", entrada="")
        with self.assertRaises(ParametroInvalido):
            efeitos.rodar("nft_aplicar")

    def test_validador_so_se_registra_para_efeito_com_script(self):
        for validadores in ({"cscli_remover_decisao": aprova}, {"sinal_parar": aprova}, {"rm": aprova},
                            {"nft_aplicar": "não é função"}):
            with self.assertRaises(ValueError):
                Efeitos(self.sim, permitidos_por_modo("proteger"), validadores)

    def test_efeitos_nao_expoe_o_sistema(self):
        efeitos = self.efeitos()
        publicos = [nome for nome in dir(efeitos) if not nome.startswith("_")]
        self.assertEqual(sorted(publicos), ["modo_arquivo", "mover", "pastas_upload", "permitidos", "rodar", "sinalizar"])
        self.assertTrue(all(getattr(efeitos, nome) is not self.sim for nome in publicos))
        self.assertEqual(efeitos.permitidos, frozenset(EFEITOS))


class TestEfeitosSinais(BaseSimulada):
    def setUp(self):
        super().setUp()
        self.proc = self.sim.processo(4321, 987654)
        self.efe = self.efeitos()

    def test_sinal_com_identidade_conferida(self):
        self.efe.sinalizar(4321, 987654, "sinal_parar", BOOT_ID)
        self.assertEqual(self.proc.estado, "parado")
        self.efe.sinalizar(4321, 987654, "sinal_continuar", BOOT_ID)
        self.assertEqual(self.proc.estado, "vivo")
        self.efe.sinalizar(4321, 987654, "sinal_encerrar", BOOT_ID)
        self.assertEqual(self.proc.estado, "morto")
        self.assertEqual(self.proc.sinais, ["SIGSTOP", "SIGCONT", "SIGTERM"])
        self.assertEqual([c.nome for c in self.sim.efeitos_feitos()], ["SIGSTOP", "SIGCONT", "SIGTERM"])
        with self.assertRaises(ProcessLookupError):
            self.efe.sinalizar(4321, 987654, "sinal_matar", BOOT_ID)

    def test_identidade_divergente_nao_envia_sinal(self):
        outro_boot = "11111111-2222-4333-8444-555555555555"
        for inicio, boot in ((987655, BOOT_ID), (0, BOOT_ID), (987654, outro_boot)):
            with self.subTest(inicio=inicio, boot=boot):
                with self.assertRaises(IdentidadeDivergente):
                    self.efe.sinalizar(4321, inicio, "sinal_matar", boot)
        self.assertEqual((self.proc.estado, self.proc.sinais, self.sim.chamadas), ("vivo", [], []))

    def test_boot_id_da_fotografia_sem_hifens(self):
        # Regressão (dia simulado): a fotografia guarda o boot_id sem hífens; o sinal tem de sair igual.
        self.efe.sinalizar(4321, 987654, "sinal_parar", BOOT_ID.replace("-", ""))
        self.assertEqual(self.proc.sinais, ["SIGSTOP"])
        with self.assertRaises(IdentidadeDivergente):
            self.efe.sinalizar(4321, 987654, "sinal_matar", "1" * 32)
        with self.assertRaises(EfeitoNegado):
            self.efe.sinalizar(4321, 987654, "sinal_matar", "G" * 32)
        self.assertEqual(self.proc.sinais, ["SIGSTOP"])

    def test_alvo_ou_pedido_invalido(self):
        ruins = [(1, 987654, "sinal_matar", BOOT_ID), (0, 987654, "sinal_matar", BOOT_ID),
                 (-4321, 987654, "sinal_matar", BOOT_ID), ("4321", 987654, "sinal_matar", BOOT_ID),
                 (True, 987654, "sinal_matar", BOOT_ID), (4321, -1, "sinal_matar", BOOT_ID),
                 (4321, "987654", "sinal_matar", BOOT_ID), (4321, 987654, "sinal_matar", ""),
                 (4321, 987654, "sinal_matar", None), (4321, 987654, "sinal_matar", "boot"),
                 (4321, 987654, "arquivo_quarentena", BOOT_ID), (4321, 987654, "nft_aplicar", BOOT_ID),
                 (4321, 987654, "SIGKILL", BOOT_ID), (4321, 987654, 9, BOOT_ID)]
        for pid, inicio, sinal, boot in ruins:
            with self.subTest(pid=pid, inicio=inicio, sinal=sinal, boot=boot):
                with self.assertRaises(EfeitoNegado):
                    self.efe.sinalizar(pid, inicio, sinal, boot)
        with self.assertRaises(ProcessLookupError):
            self.efe.sinalizar(999, 1, "sinal_matar", BOOT_ID)
        self.assertEqual((self.proc.sinais, self.sim.chamadas), ([], []))


class TestEfeitosArquivos(BaseSimulada):
    def setUp(self):
        super().setUp()
        self.sim.arquivo(UPLOAD, "<?php system($_GET[0]);", 0o644)
        self.sim.pasta(f"{QUARENTENA}/q1", 0o700)
        self.destino = f"{QUARENTENA}/q1/shell.php"
        self.efe = self.efeitos()

    def test_quarentena_e_restauracao_identica(self):
        antes = os.lstat(self.sim.caminho(UPLOAD))
        self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 50 * 1024 * 1024)
        self.efe.modo_arquivo(self.destino, 0o000, "arquivo_quarentena")
        self.assertFalse(self.sim.existe(UPLOAD))
        self.assertEqual(self.sim.conteudo(self.destino), b"<?php system($_GET[0]);")
        self.assertEqual(stat.S_IMODE(os.lstat(self.sim.caminho(self.destino)).st_mode), 0)
        self.efe.mover(self.destino, UPLOAD, "arquivo_restaurar", 50 * 1024 * 1024)
        self.efe.modo_arquivo(UPLOAD, 0o644, "arquivo_restaurar")
        depois = os.lstat(self.sim.caminho(UPLOAD))
        self.assertEqual(self.sim.conteudo(UPLOAD), b"<?php system($_GET[0]);")
        self.assertEqual((depois.st_mode, depois.st_uid, depois.st_gid, depois.st_mtime_ns),
                         (antes.st_mode, antes.st_uid, antes.st_gid, antes.st_mtime_ns))
        self.assertFalse(self.sim.existe(self.destino))
        self.assertEqual([c.tipo for c in self.sim.efeitos_feitos()], ["mover", "modo", "mover", "modo"])

    def test_quarentena_so_entra_e_restauracao_so_sai(self):
        casos = [(UPLOAD, "/tmp/shell.php", "arquivo_quarentena"),
                 (UPLOAD, QUARENTENA, "arquivo_quarentena"),
                 (UPLOAD, QUARENTENA + "x/shell.php", "arquivo_quarentena"),
                 (UPLOAD, None, "arquivo_quarentena"),
                 (UPLOAD, "/etc/cron.d/x", "arquivo_restaurar"),
                 (UPLOAD, self.destino, "sinal_matar"),
                 (UPLOAD, self.destino, "nft_aplicar"),
                 (UPLOAD, self.destino, "apagar")]
        for origem, destino, efeito in casos:
            with self.subTest(destino=destino, efeito=efeito):
                with self.assertRaises(EfeitoNegado):
                    self.efe.mover(origem, destino, efeito, 1000)
        for limite in (0, -1, True, "1000", None, 10.5):
            with self.assertRaises(EfeitoNegado):
                self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", limite)
        self.assertEqual(self.sim.chamadas, [])
        self.assertTrue(self.sim.existe(UPLOAD))

    def test_restaurar_so_para_pasta_de_upload(self):
        """S1: restauração não devolve arquivo para pasta de execução do root nem afrouxa /etc/shadow."""
        self.sim.arquivo(self.destino, "* * * * * root sh", 0o000)
        self.sim.arquivo("/etc/shadow", "root:$6$x", 0o600)
        for destino in ("/etc/cron.d/mal", "/var/spool/cron/root", "/var/wwwx/a.php", "/var/www/../../etc/x", "/"):
            with self.subTest(destino=destino), self.assertRaises(EfeitoNegado):
                self.efe.mover(self.destino, destino, "arquivo_restaurar", 1000)
        for caminho, modo in (("/etc/shadow", 0o777), ("/etc/shadow", 0o644), (UPLOAD, 0o755), (UPLOAD, 0o664),
                              (UPLOAD, 0o646)):
            with self.subTest(caminho=caminho, modo=oct(modo)), self.assertRaises(EfeitoNegado):
                self.efe.modo_arquivo(caminho, modo, "arquivo_restaurar")
        self.assertEqual(self.sim.chamadas, [])
        self.assertFalse(self.sim.existe("/etc/cron.d/mal"))
        sem_pastas = self.efeitos(pastas_upload=())
        with self.assertRaises(EfeitoNegado):
            sem_pastas.modo_arquivo(UPLOAD, 0o644, "arquivo_restaurar")

    def test_controle_no_nome_do_arquivo_aceito_e_na_pasta_recusado(self):
        """F3: webshell com quebra de linha, tab ou ESC no nome vai para a quarentena e volta igual."""
        pasta = "/var/www/site/wp-content/uploads"
        for i, nome in enumerate(("a\nb.php", "a\tb.php", "a\x1bb.php", "x" * 251 + ".php")):
            with self.subTest(nome=nome[:8]):
                origem, destino = f"{pasta}/{nome}", f"{QUARENTENA}/q1/n{i}"
                self.sim.arquivo(origem, "<?php", 0o644)
                self.efe.mover(origem, destino, "arquivo_quarentena", 1000)
                self.assertFalse(self.sim.existe(origem))
                self.efe.mover(destino, origem, "arquivo_restaurar", 1000)
                self.efe.modo_arquivo(origem, 0o644, "arquivo_restaurar")
                self.assertEqual(self.sim.conteudo(origem), b"<?php")
        for ruim in (f"{pasta}/su\nb/a.php", f"{pasta}/su\x1bb/a.php", f"{pasta}/" + "x" * 256, f"{pasta}/..",
                     f"{pasta}/.", f"{pasta}/", "/var/www", "/var/www/",f"{pasta}/a\x00b", None, 7, "/etc/a\nb"):
            with self.subTest(ruim=ruim), self.assertRaises(EfeitoNegado):
                self.efe.mover(ruim, f"{QUARENTENA}/q1/r", "arquivo_quarentena", 1000)

    def test_nome_de_arquivo(self):
        for bom in ("a", "a\nb.php", "\x7f", "é" * 127, ".a", "..."):
            self.assertTrue(sistema._nome_de_arquivo(bom), repr(bom))
        for ruim in ("", ".", "..", "a/b", "a\x00b", "é" * 128, "x" * 256, "\ud800", None, b"a"):
            self.assertFalse(sistema._nome_de_arquivo(ruim), repr(ruim))

    def test_quarentena_so_tira_de_pasta_de_upload(self):
        """S2: binário do sistema ou /etc/shadow não entram na quarentena."""
        self.sim.arquivo("/etc/shadow", "root:$6$x", 0o600)
        for origem in ("/etc/shadow", "/usr/bin/sudo", "/var/lib/guardiao/estado.json"):
            with self.subTest(origem=origem), self.assertRaises(EfeitoNegado):
                self.efe.mover(origem, self.destino, "arquivo_quarentena", 1000)
        self.assertTrue(self.sim.existe("/etc/shadow"))
        with self.assertRaises(EfeitoNegado):
            self.efeitos(pastas_upload=()).mover(UPLOAD, self.destino, "arquivo_quarentena", 1000)

    def test_pastas_upload_de_sistema_recusadas(self):
        for ruins in (("/etc",), ("/var/lib/guardiao/q",), ("/var",), ("/",), ("relativa/x",), "/var/www",
                      ("/var/www/../etc",), (None,)):
            with self.subTest(pastas=ruins), self.assertRaises(ValueError):
                self.efeitos(pastas_upload=ruins)
        self.assertEqual(self.efeitos(pastas_upload=("/srv/site/",)).pastas_upload, ("/srv/site",))

    def test_mover_recusa_link(self):
        self.sim.arquivo("/etc/shadow", "root:$6$segredo", 0o600)
        self.sim.link("/var/www/site/wp-content/uploads/atalho.php", "/etc/shadow")
        with self.assertRaises(CaminhoRecusado):
            self.efe.mover("/var/www/site/wp-content/uploads/atalho.php", self.destino, "arquivo_quarentena", 1000)
        # link em pasta do caminho de origem
        self.sim.link("/var/www/outro", "/etc")
        with self.assertRaises(CaminhoRecusado):
            self.efe.mover("/var/www/outro/shadow", self.destino, "arquivo_quarentena", 1000)
        # link em pasta do caminho de destino
        self.sim.link(f"{QUARENTENA}/q2", "/etc")
        with self.assertRaises(CaminhoRecusado):
            self.efe.mover(UPLOAD, f"{QUARENTENA}/q2/cron", "arquivo_quarentena", 1000)
        self.assertEqual(self.sim.conteudo("/etc/shadow"), b"root:$6$segredo")
        self.assertEqual(self.sim.leitor().listar("/etc", 10), ["shadow"])
        self.assertTrue(self.sim.existe(UPLOAD))
        self.assertEqual(self.sim.chamadas, [])

    def test_mover_recusa_arquivo_grande(self):
        self.sim.arquivo(UPLOAD, b"x" * 2001)
        with self.assertRaises(CaminhoRecusado) as recusa:
            self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 2000)
        self.assertEqual(recusa.exception.errno, errno.EFBIG)
        self.assertTrue(self.sim.existe(UPLOAD))
        self.assertFalse(self.sim.existe(self.destino))
        self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 2001)
        self.assertEqual(len(self.sim.conteudo(self.destino)), 2001)

    def test_mover_so_arquivo_regular_de_um_nome_e_sem_sobrescrever(self):
        self.sim.pasta("/var/www/site/pasta")
        with self.assertRaises(CaminhoRecusado):
            self.efe.mover("/var/www/site/pasta", self.destino, "arquivo_quarentena", 1000)
        os.mkfifo(self.sim.caminho("/var/www/site/fila"))
        with self.assertRaises(CaminhoRecusado):
            self.efe.mover("/var/www/site/fila", self.destino, "arquivo_quarentena", 1000)
        with self.assertRaises(EfeitoNegado):
            self.efe.mover("/", self.destino, "arquivo_quarentena", 1000)
        with self.assertRaises(CaminhoRecusado):  # a camada de baixo também recusa, por conta própria
            self.sim.mover("/", self.destino, 1000)
        with self.assertRaises(FileNotFoundError):
            self.efe.mover("/var/www/site/nada.php", self.destino, "arquivo_quarentena", 1000)
        os.link(self.sim.caminho(UPLOAD), self.sim.caminho("/var/www/site/outro-nome.php"))
        with self.assertRaises(CaminhoRecusado) as recusa:
            self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 1000)
        self.assertEqual(recusa.exception.errno, errno.EMLINK)
        os.unlink(self.sim.caminho("/var/www/site/outro-nome.php"))
        self.sim.arquivo(self.destino, "evidência anterior")
        with self.assertRaises(FileExistsError):
            self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 1000)
        self.assertEqual(self.sim.conteudo(self.destino), "evidência anterior".encode("utf-8"))
        self.assertTrue(self.sim.existe(UPLOAD))
        self.assertEqual(self.sim.chamadas, [])

    def test_mover_entre_particoes_copia_com_tudo_igual(self):
        os.utime(self.sim.caminho(UPLOAD), ns=(1_700_000_000_123_456_789, 1_600_000_000_987_654_321))
        os.chmod(self.sim.caminho(UPLOAD), 0o640)
        antes = os.lstat(self.sim.caminho(UPLOAD))
        with mock.patch.object(os, "link", side_effect=OSError(errno.EXDEV, "outra partição")):
            self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 1000)
        depois = os.lstat(self.sim.caminho(self.destino))
        self.assertFalse(self.sim.existe(UPLOAD))
        self.assertEqual(self.sim.conteudo(self.destino), b"<?php system($_GET[0]);")
        self.assertEqual((depois.st_mode, depois.st_uid, depois.st_gid, depois.st_mtime_ns),
                         (antes.st_mode, antes.st_uid, antes.st_gid, antes.st_mtime_ns))
        self.assertNotEqual(depois.st_ino, antes.st_ino)

    def test_copia_que_falha_nao_deixa_resto(self):
        self.sim.arquivo(self.destino, "já existe")
        with mock.patch.object(os, "link", side_effect=OSError(errno.EXDEV, "outra partição")):
            with self.assertRaises(FileExistsError):
                self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 1000)
            os.unlink(self.sim.caminho(self.destino))
            with mock.patch.object(os, "fsync", side_effect=OSError(errno.ENOSPC, "disco cheio")):
                with self.assertRaises(OSError):
                    self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 1000)
        self.assertTrue(self.sim.existe(UPLOAD))
        self.assertFalse(self.sim.existe(self.destino))
        with mock.patch.object(os, "link", side_effect=OSError(errno.EACCES, "sem permissão")):
            with self.assertRaises(PermissionError):
                self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 1000)

    def test_origem_trocada_durante_a_operacao(self):
        real = self.sim.caminho(UPLOAD)
        ligar = os.link

        def troca_antes(origem, destino, **kw):
            os.unlink(real)
            real.write_text("outro arquivo", encoding="utf-8")
            return ligar(origem, destino, **kw)

        with mock.patch.object(os, "link", side_effect=troca_antes):
            with self.assertRaises(CaminhoRecusado) as recusa:
                self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 1000)
        self.assertEqual(recusa.exception.errno, errno.ESTALE)
        self.assertFalse(self.sim.existe(self.destino))
        self.assertEqual(self.sim.conteudo(UPLOAD), b"outro arquivo")

        def troca_depois(origem, destino, **kw):
            ligar(origem, destino, **kw)
            os.unlink(real)
            real.write_text("terceiro arquivo", encoding="utf-8")

        with mock.patch.object(os, "link", side_effect=troca_depois):
            with self.assertRaises(CaminhoRecusado):
                self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 1000)
        self.assertFalse(self.sim.existe(self.destino))
        self.assertEqual(self.sim.conteudo(UPLOAD), b"terceiro arquivo")

    def test_modo_arquivo(self):
        self.efe.mover(UPLOAD, self.destino, "arquivo_quarentena", 1000)
        for modo in (0o4755, 0o2755, 0o1777, -1, True, "600", None):
            with self.subTest(modo=modo):
                with self.assertRaises(EfeitoNegado):
                    self.efe.modo_arquivo(self.destino, modo, "arquivo_quarentena")
        self.sim.arquivo("/etc/sudoers", "root ALL=(ALL) ALL", 0o440)
        with self.assertRaises(EfeitoNegado):  # quarentena não mexe fora da pasta dela
            self.efe.modo_arquivo("/etc/sudoers", 0o666, "arquivo_quarentena")
        with self.assertRaises(EfeitoNegado):
            self.efe.modo_arquivo(self.destino, 0o600, "sinal_parar")
        self.sim.link(f"{QUARENTENA}/q1/atalho", "/etc/sudoers")
        with self.assertRaises(CaminhoRecusado):
            self.efe.modo_arquivo(f"{QUARENTENA}/q1/atalho", 0o666, "arquivo_quarentena")
        with self.assertRaises(CaminhoRecusado):
            self.efe.modo_arquivo(f"{QUARENTENA}/q1", 0o777, "arquivo_quarentena")
        self.assertEqual(stat.S_IMODE(os.lstat(self.sim.caminho("/etc/sudoers")).st_mode), 0o440)
        self.efe.modo_arquivo(self.destino, 0o600, "arquivo_quarentena")
        self.assertEqual(stat.S_IMODE(os.lstat(self.sim.caminho(self.destino)).st_mode), 0o600)


# ---------------------------------------------------------------------------
# Simulador
# ---------------------------------------------------------------------------

class TestSimulador(BaseSimulada):
    def test_mesma_interface_publica_do_sistema_real(self):
        def forma(funcao):
            return [(p.name, p.kind, p.default) for p in inspect.signature(funcao).parameters.values()]

        publicos = [n for n, _ in inspect.getmembers(Sistema, inspect.isfunction) if not n.startswith("_")]
        self.assertEqual(sorted(publicos), ["executar", "modo_arquivo", "mover", "sinalizar"])
        for nome in publicos:
            self.assertEqual(forma(getattr(Sistema, nome)), forma(getattr(SistemaSimulado, nome)), nome)
        atributos = [n for n in vars(Sistema()) if not n.startswith("_")]
        self.assertEqual(atributos, ["raiz"])
        self.assertTrue(all(hasattr(self.sim, n) for n in atributos))

    def test_resposta_mais_especifica_e_fila_de_temporarias(self):
        self.sim.programar("systemctl_ativo", "inactive\n", codigo=3)
        self.sim.programar("systemctl_ativo", "active\n", args={"unidade": "ssh.service"})
        self.sim.programar("systemctl_ativo", "failed\n", codigo=3, args={"unidade": "nginx.service"}, vezes=1)
        self.sim.programar("systemctl_ativo", "activating\n", codigo=3, args={"unidade": "nginx.service"}, vezes=2)
        rodar = self.leitor.rodar
        self.assertEqual(rodar("systemctl_ativo", unidade="ssh.service").saida, "active\n")
        self.assertEqual(rodar("systemctl_ativo", unidade="cron.service").saida, "inactive\n")
        vistos = [rodar("systemctl_ativo", unidade="nginx.service").saida for _ in range(4)]
        self.assertEqual(vistos, ["failed\n", "activating\n", "activating\n", "inactive\n"])
        self.sim.programar("systemctl_ativo", "unknown\n", codigo=4)  # a permanente mais nova vale
        self.assertEqual(rodar("systemctl_ativo", unidade="cron.service").saida, "unknown\n")
        self.assertEqual(len(self.sim.comandos("systemctl_ativo")), 7)
        self.assertEqual(len(self.sim.comandos()), 7)

    def test_resposta_calculada(self):
        banidos = {"203.0.113.7"}
        self.sim.programar("nft_elemento_ip", funcao=lambda args, entrada: Saida(
            0 if args["ip"] in banidos else 1, "", "", ok=True))
        self.sim.programar("who", funcao=lambda args, entrada: "root pts/0\n")
        self.assertEqual(self.leitor.rodar("nft_elemento_ip", conjunto="banidos4", ip="203.0.113.7").codigo, 0)
        self.assertEqual(self.leitor.rodar("nft_elemento_ip", conjunto="banidos4", ip="203.0.113.9").codigo, 1)
        self.assertEqual(self.leitor.rodar("who").saida, "root pts/0\n")

    def test_programacao_errada_e_acusada(self):
        for args, kwargs in ((("ss_escutand",), {}), (("sinal_parar",), {}), (("who",), {"args": {"x": 1}}),
                             (("who",), {"vezes": 0})):
            with self.assertRaises(ValueError):
                self.sim.programar(*args, **kwargs)
        with self.assertRaises(ValueError):
            self.sim.programar("ssh_audit", args={"porta": 0})
        with self.assertRaises(ValueError):
            self.sim.falhar("comando", OSError())
        with self.assertRaises(ValueError):
            self.sim.processo(5, 1, "zumbi")
        for caminho in ("relativo", "/a/../b"):
            with self.assertRaises(ValueError):
                self.sim.caminho(caminho)

    def test_executar_confere_como_o_real(self):
        with self.assertRaises(ComandoNegado):
            self.sim.executar("who", {})
        with self.assertRaises(ParametroInvalido):
            self.sim.executar(LEITURAS["ssh_audit"], {"porta": "-1"})
        with self.assertRaises(ParametroInvalido):
            self.sim.executar(LEITURAS["who"], {}, b"entrada")
        with self.assertRaises(ParametroInvalido):
            self.sim.executar(EFEITOS["nft_aplicar"], {})  # efeito com script exige a entrada
        self.assertEqual(self.sim.chamadas, [])

    def test_processos_falsos(self):
        teimoso = self.sim.processo(50, 10, ignora_term=True)
        parado = self.sim.processo(51, 11, "parado")
        self.sim.sinalizar(50, 10, signal.SIGTERM, BOOT_ID)
        self.assertEqual(teimoso.estado, "vivo")
        self.sim.sinalizar(50, 10, signal.SIGKILL, BOOT_ID)
        self.assertEqual(teimoso.estado, "morto")
        self.sim.sinalizar(51, 11, signal.SIGTERM, BOOT_ID)  # parado não recebe o SIGTERM até continuar
        self.assertEqual(parado.estado, "parado")
        self.sim.sinalizar(51, 11, signal.SIGCONT, BOOT_ID)
        self.assertEqual(parado.estado, "morto")
        self.sim.processo(os.getpid(), 12)
        for protegido in (1, os.getpid()):  # como no real: nem o init, nem o próprio guardião
            with self.assertRaises(EfeitoNegado):
                self.sim.sinalizar(protegido, 12, signal.SIGKILL, BOOT_ID)
        self.assertEqual(self.sim.processos[os.getpid()].sinais, [])

    def test_falhas_programadas(self):
        self.sim.processo(60, 5)
        self.sim.arquivo("/a.txt", "a")
        self.sim.pasta("/destino")
        self.sim.falhar("sinal", PermissionError(errno.EPERM, "sem permissão"))
        self.sim.falhar("mover", OSError(errno.EIO, "erro de disco"), vezes=2)
        self.sim.falhar("modo", OSError(errno.EROFS, "somente leitura"))
        with self.assertRaises(PermissionError):
            self.sim.sinalizar(60, 5, signal.SIGSTOP, BOOT_ID)
        for _ in range(2):
            with self.assertRaises(OSError):
                self.sim.mover("/a.txt", "/destino/a.txt", 10)
        with self.assertRaises(OSError):
            self.sim.modo_arquivo("/a.txt", 0o600)
        self.assertEqual(self.sim.chamadas, [])
        self.sim.sinalizar(60, 5, signal.SIGSTOP, BOOT_ID)
        self.sim.mover("/a.txt", "/destino/a.txt", 10)
        self.sim.modo_arquivo("/destino/a.txt", 0o600)
        self.assertEqual([c.tipo for c in self.sim.efeitos_feitos()], ["sinal", "mover", "modo"])

    def test_arvore_de_arquivos(self):
        self.sim.arquivo("/srv/dados/a.bin", b"\x00\x01", 0o600, mtime=1_700_000_000)
        self.sim.permissoes("/srv/dados/a.bin", 0o640)
        estado = self.leitor.estado("/srv/dados/a.bin")
        self.assertEqual((estado.modo, estado.tamanho, estado.mtime), (0o640, 2, 1_700_000_000))
        self.assertEqual(self.sim.conteudo("/srv/dados/a.bin"), b"\x00\x01")
        self.assertTrue(str(self.sim.caminho("/srv")).startswith(self.sim.raiz))
        self.sim.pasta("/trancada", 0o000)
        emprestada = SistemaSimulado(raiz=self.sim.raiz)
        emprestada.fechar()  # raiz emprestada não é apagada
        self.assertTrue(os.path.isdir(self.sim.raiz))

    def test_barreira_contra_o_sistema_real(self):
        with self.assertRaises(ToqueReal):
            subprocess.Popen(["/bin/true"])
        with self.assertRaises(ToqueReal):
            os.kill(os.getpid(), 0)
        with self.assertRaises(ToqueReal):
            Sistema().executar(Comando("verdadeiro", ("/bin/true",)), {})
        with self.assertRaises(ToqueReal):
            Sistema().sinalizar(os.getpid() + 7, 1, signal.SIGCONT, BOOT_ID)
        self.assertFalse(issubclass(ToqueReal, Exception))  # nenhum `except Exception` engole a barreira


# ---------------------------------------------------------------------------
# Sistema de verdade (binários inofensivos e processo filho próprio)
# ---------------------------------------------------------------------------

def _real(nome: str, *binarios: str, argv: tuple = (), **opcoes) -> Comando:
    return Comando(nome, binarios, argv, **opcoes)


# Tabela só de teste: nada daqui existe nas tabelas do guardião.
REAIS = {c.nome: c for c in (
    _real("verdadeiro", "/nao/existe/true", "/bin/true", "/usr/bin/true"),
    _real("falso", "/bin/false", "/usr/bin/false", codigos_ok=(0, 1)),
    _real("falso_estrito", "/bin/false", "/usr/bin/false"),
    _real("fantasma", "/nao/existe/fantasma", "/tambem/nao/existe"),
    _real("eco", "/bin/echo", argv=("{palavra}",), parametros={"palavra": Parametro("nome")}),
    _real("mostrar", "/usr/bin/printf", argv=("[%s]", "{arquivo}"),
          parametros={"arquivo": Parametro("caminho", prefixos=("/tmp",))}),
    _real("gato", "/bin/cat", entrada="validada", max_bytes=1024 * 1024),
    _real("gato_mudo", "/bin/cat"),
    _real("ambiente", "/usr/bin/env", ambiente=(("BORG_BASE_DIR", "/var/lib/guardiao/borg"),)),
    _real("onde", "/bin/pwd"),
    _real("tagarela", "/usr/bin/yes", max_bytes=1000),
    _real("dormir", "/bin/sleep", argv=("30",), tempo_s=5),
    _real("ls_ruim", "/bin/ls", argv=("/nao/existe/pasta",)),
    _real("gentil", "/usr/bin/nice", prioridade_baixa=True),
    _real("quem", "/usr/bin/id", argv=("-u",), parametros={"usuario": Parametro("usuario")}, como_usuario=True),
)}


class TestSistemaReal(unittest.TestCase):
    REAL = True  # cria processos de verdade, só com os binários inofensivos de REAIS

    def setUp(self):
        self.sistema = Sistema()

    def rodar(self, nome: str, args=None, entrada=None, sistema_=None) -> Saida:
        return (sistema_ or self.sistema).executar(REAIS[nome], args or {}, entrada)

    def test_comando_simples_usa_o_primeiro_binario_que_existe(self):
        saida = self.rodar("verdadeiro")
        self.assertEqual((saida.codigo, saida.saida, saida.erro), (0, "", ""))
        self.assertTrue(saida.ok)
        self.assertFalse(saida.ausente or saida.truncada or saida.esgotou)
        self.assertGreaterEqual(saida.duracao_ms, 0)
        self.assertEqual(self.rodar("eco", {"palavra": "guardiao"}).saida, "guardiao\n")

    def test_binario_ausente_devolve_saida_ausente(self):
        saida = self.rodar("fantasma")
        self.assertEqual((saida.ausente, saida.ok, saida.codigo, saida.saida), (True, False, -1, ""))
        self.assertIn("ferramenta ausente", saida.erro)
        with mock.patch.object(subprocess, "Popen", side_effect=FileNotFoundError(2, "sumiu no meio")):
            self.assertTrue(self.rodar("verdadeiro").ausente)
        with mock.patch.object(subprocess, "Popen", side_effect=PermissionError(13, "/caminho/secreto")):
            falha = self.rodar("verdadeiro")
        self.assertEqual((falha.ausente, falha.ok, falha.codigo), (False, False, -1))
        self.assertNotIn("secreto", falha.erro)

    def test_codigos_aceitos(self):
        self.assertEqual((self.rodar("falso").codigo, self.rodar("falso").ok), (1, True))
        self.assertEqual((self.rodar("falso_estrito").codigo, self.rodar("falso_estrito").ok), (1, False))
        ruim = self.rodar("ls_ruim")
        self.assertEqual((ruim.codigo, ruim.ok, ruim.saida), (2, False, ""))
        self.assertIn("No such file or directory", ruim.erro)  # LC_ALL=C: mensagem sempre em inglês

    def test_so_o_que_esta_declarado_roda(self):
        for coisa in ("ls", ["/bin/ls"], None, ("/bin/ls", "-l")):
            with self.assertRaises(ComandoNegado):
                self.sistema.executar(coisa, {})
        with self.assertRaises(ParametroInvalido):
            self.rodar("eco", {"palavra": "-n"})
        with self.assertRaises(ParametroInvalido):
            self.rodar("verdadeiro", entrada=b"sobrando")
        with self.assertRaises(ParametroInvalido):
            self.rodar("gato")

    def test_parametro_vira_um_unico_argumento_e_nao_ha_shell(self):
        hostil = "/tmp/a b; id $(reboot) `x` | y > /tmp/z *"
        self.assertEqual(self.rodar("mostrar", {"arquivo": hostil}).saida, f"[{hostil}]")

    def test_corte_por_max_bytes(self):
        saida = self.rodar("tagarela")
        self.assertEqual((saida.truncada, saida.ok, saida.codigo, len(saida.saida)), (True, False, -1, 1000))
        self.assertEqual(saida.saida[:4], "y\ny\n")

    def test_tempo_limite_mata_o_processo(self):
        instantes = iter([0.0, 100.0, 100.5])
        saida = self.rodar("dormir", sistema_=Sistema(relogio=lambda: next(instantes)))
        self.assertEqual((saida.esgotou, saida.ok, saida.codigo, saida.duracao_ms), (True, False, -1, 100500))

    def test_ambiente_nao_e_herdado(self):
        with mock.patch.dict(os.environ, {"GUARDIAO_CANARIO": "segredo-do-ambiente", "LD_PRELOAD": "/tmp/x.so",
                                          "LC_ALL": "pt_BR.UTF-8", "PATH": "/tmp/malicioso:/usr/bin"}):
            saida = self.rodar("ambiente")
        variaveis = dict(linha.split("=", 1) for linha in saida.saida.splitlines())
        self.assertEqual(variaveis, {"LC_ALL": "C", "PATH": sistema.AMBIENTE["PATH"],
                                     "BORG_BASE_DIR": "/var/lib/guardiao/borg"})

    def test_pasta_de_trabalho_e_entrada_fechada(self):
        self.assertEqual(self.rodar("onde").saida, "/\n")
        self.assertEqual(self.rodar("gato_mudo").saida, "")  # stdin é /dev/null: o cat termina na hora

    def test_entrada_padrao_grande_chega_inteira(self):
        entrada = b"/var/www/arquivo.php\n" * 20000  # bem mais que o tampão de um pipe
        saida = self.rodar("gato", entrada=entrada)
        self.assertTrue(saida.ok)
        self.assertEqual(saida.saida.encode("utf-8"), entrada)
        self.assertEqual(self.rodar("gato", entrada=b"").saida, "")

    def test_processo_que_nao_le_a_entrada_nao_trava(self):
        surdo = _real("surdo", "/bin/true", entrada="validada")
        self.assertTrue(self.sistema.executar(surdo, {}, b"/a\n" * 100000).ok)

    def test_prioridade_baixa(self):
        self.assertEqual(self.rodar("gentil").saida, "19\n")

    def test_como_outro_usuario(self):
        with self.assertRaises(ParametroInvalido):
            self.rodar("quem", {"usuario": "root"})
        with self.assertRaises(ParametroInvalido):
            self.rodar("quem", {"usuario": "conta_que_nao_existe_guardiao"})
        with mock.patch.object(pwd, "getpwnam", return_value=pwd.getpwuid(0)):
            with self.assertRaises(ParametroInvalido):  # nome diferente, mas uid 0
                self.rodar("quem", {"usuario": "toor"})
        try:
            conta = pwd.getpwnam("nobody")
        except KeyError:
            self.skipTest("máquina sem a conta nobody")
        if os.geteuid() != 0:
            self.skipTest("trocar de usuário exige root")
        self.assertEqual(self.rodar("quem", {"usuario": "nobody"}).saida, f"{conta.pw_uid}\n")


class TestSinalReal(unittest.TestCase):
    REAL = True  # manda sinal de verdade, só para um processo filho criado aqui

    def setUp(self):
        self.pid = os.posix_spawn("/bin/sleep", ["sleep", "300"], {})
        self.vivo = True
        self.addCleanup(self.recolher)
        with open(f"/proc/{self.pid}/stat", encoding="utf-8") as f:
            self.inicio = inicio_do_stat(f.read())
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as f:
            self.boot = f.read().strip()
        self.sistema = Sistema()

    def recolher(self):
        if self.vivo:
            os.kill(self.pid, signal.SIGKILL)
            os.waitpid(self.pid, 0)

    def test_parar_continuar_e_matar_pelo_efeitos(self):
        efeitos = Efeitos(self.sistema, permitidos_por_modo("proteger"))
        efeitos.sinalizar(self.pid, self.inicio, "sinal_parar", self.boot)
        self.assertTrue(os.WIFSTOPPED(os.waitpid(self.pid, os.WUNTRACED)[1]))
        efeitos.sinalizar(self.pid, self.inicio, "sinal_continuar", self.boot)
        self.assertTrue(os.WIFCONTINUED(os.waitpid(self.pid, os.WCONTINUED)[1]))
        efeitos.sinalizar(self.pid, self.inicio, "sinal_matar", self.boot)
        situacao = os.waitpid(self.pid, 0)[1]
        self.vivo = False
        self.assertEqual((os.WIFSIGNALED(situacao), os.WTERMSIG(situacao)), (True, signal.SIGKILL))
        with self.assertRaises(ProcessLookupError):  # recolhido: o PID não é mais de ninguém
            self.sistema.sinalizar(self.pid, self.inicio, signal.SIGKILL, self.boot)

    def test_identidade_divergente_nao_envia_sinal(self):
        outro_boot = "11111111-2222-4333-8444-555555555555"
        for inicio, boot in ((self.inicio + 1, self.boot), (self.inicio, outro_boot)):
            with self.assertRaises(IdentidadeDivergente):
                self.sistema.sinalizar(self.pid, inicio, signal.SIGKILL, boot)
        self.assertEqual(os.waitpid(self.pid, os.WNOHANG), (0, 0))  # segue vivo

    def test_processo_que_some_entre_o_pidfd_e_a_conferencia(self):
        abrir = open

        def sem_stat(caminho, *args, **kwargs):
            if str(caminho).endswith("/stat"):
                raise FileNotFoundError(2, "sumiu")
            return abrir(caminho, *args, **kwargs)

        with mock.patch("builtins.open", side_effect=sem_stat):
            with self.assertRaises(ProcessLookupError):
                self.sistema.sinalizar(self.pid, self.inicio, signal.SIGKILL, self.boot)
        self.assertEqual(os.waitpid(self.pid, os.WNOHANG), (0, 0))

    def test_init_e_o_proprio_guardiao_nunca_recebem_sinal(self):
        for pid in (1, 0, -1, os.getpid()):
            with self.assertRaises(EfeitoNegado):
                self.sistema.sinalizar(pid, self.inicio, signal.SIGCONT, self.boot)


class TestNotificarSystemd(unittest.TestCase):
    REAL = True  # usa um soquete AF_UNIX de verdade, em pasta temporária

    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="guardiao-notify-")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.pasta, ignore_errors=True))
        self.caminho = os.path.join(self.pasta, "notify")
        self.servidor = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.addCleanup(self.servidor.close)
        self.servidor.bind(self.caminho)
        self.servidor.setblocking(False)

    def test_envia_o_estado_ao_soquete(self):
        self.assertTrue(notificar_systemd("READY=1", {"NOTIFY_SOCKET": self.caminho}))
        self.assertEqual(self.servidor.recv(100), b"READY=1")
        self.assertTrue(notificar_systemd("STATUS=vigiando\x00", {"NOTIFY_SOCKET": self.caminho}))
        self.assertEqual(self.servidor.recv(100), b"STATUS=vigiando")
        with mock.patch.dict(os.environ, {"NOTIFY_SOCKET": self.caminho}):
            self.assertTrue(notificar_systemd("WATCHDOG=1"))
        self.assertEqual(self.servidor.recv(100), b"WATCHDOG=1")

    def test_soquete_abstrato(self):
        nome = f"guardiao-teste-{os.getpid()}"
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as abstrato:
            abstrato.bind("\0" + nome)
            abstrato.setblocking(False)
            self.assertTrue(notificar_systemd("READY=1", {"NOTIFY_SOCKET": "@" + nome}))
            self.assertEqual(abstrato.recv(100), b"READY=1")

    def test_calado_quando_nao_ha_a_quem_avisar(self):
        self.assertFalse(notificar_systemd("READY=1", {}))
        self.assertFalse(notificar_systemd("READY=1", {"NOTIFY_SOCKET": ""}))
        self.assertFalse(notificar_systemd("READY=1", {"NOTIFY_SOCKET": "relativo/notify"}))
        self.assertFalse(notificar_systemd("READY=1", {"NOTIFY_SOCKET": self.caminho + "-nao-existe"}))
        self.assertFalse(notificar_systemd("", {"NOTIFY_SOCKET": self.caminho}))
        with mock.patch.dict(os.environ, clear=True):
            self.assertFalse(notificar_systemd("READY=1"))


# ---------------------------------------------------------------------------
# Arquitetura dos três módulos de infraestrutura
# ---------------------------------------------------------------------------

class TestDocumentacao(unittest.TestCase):
    """docs/infra.md é a referência dos outros agentes: não pode ficar para trás das tabelas."""

    @classmethod
    def setUpClass(cls):
        texto = (PACOTE.parent / "docs" / "infra.md").read_text(encoding="utf-8")
        cls.texto = texto
        cls.linhas = {linha.split("`")[1]: linha for linha in texto.splitlines() if linha.startswith("| `")}

    def test_toda_leitura_tem_linha_com_comando_e_parametros(self):
        for nome, comando in LEITURAS.items():
            with self.subTest(leitura=nome):
                linha = self.linhas.get(nome, "")
                colunas = [coluna.strip() for coluna in linha.split("|")]
                self.assertEqual(len(colunas), 7, "linha da tabela ausente ou malformada")
                self.assertTrue(colunas[2].startswith("`" + comando.binarios[0].rsplit("/", 1)[1]))
                for parametro in comando.parametros:
                    self.assertIn(f"`{parametro}` ({comando.parametros[parametro].tipo}", linha)
                for codigo in comando.codigos_ok:
                    self.assertTrue(codigo == 0 or f" {codigo}" in colunas[5], f"código {codigo}")
        self.assertIn(f"({len(LEITURAS)} comandos)", self.texto)

    def test_todo_efeito_tem_linha_com_a_classe(self):
        for nome, efeito in EFEITOS.items():
            with self.subTest(efeito=nome):
                self.assertIn(f"| `{nome}` | {efeito.classe} |", self.linhas.get(nome, ""))

    def test_assinaturas_publicas_citadas(self):
        for classe in (Leitor, Efeitos, Sistema, SistemaSimulado):
            for nome, membro in vars(classe).items():
                if not nome.startswith("_") and inspect.isfunction(membro):
                    with self.subTest(metodo=f"{classe.__name__}.{nome}"):
                        self.assertRegex(self.texto, rf"\b{nome}\b")
        for tipo in sistema.VALIDADORES:
            self.assertIn(f"| `{tipo}` |", self.texto)


class TestArquitetura(unittest.TestCase):
    MODULOS = ("sistema.py", "rede.py", "estado.py")

    def importados(self, arquivo: str) -> set:
        arvore = ast.parse((PACOTE / arquivo).read_text(encoding="utf-8"))
        nomes = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes.update(a.name.split(".")[0] for a in no.names)
            elif isinstance(no, ast.ImportFrom):
                nomes.add((no.module or "").split(".")[0])
        return nomes

    def test_cada_perigo_mora_em_um_modulo_so(self):
        rede = {"urllib", "http", "ssl", "ftplib", "smtplib"}
        self.assertIn("subprocess", self.importados("sistema.py"))
        self.assertFalse(self.importados("sistema.py") & rede)
        self.assertFalse(self.importados("rede.py") & {"subprocess", "signal", "socket"})
        self.assertFalse(self.importados("estado.py") & (rede | {"subprocess", "signal", "socket"}))
        for arquivo in self.MODULOS:  # infraestrutura não depende do resto do pacote
            self.assertFalse(self.importados(arquivo) & {"guardiao", "pickle", "marshal", "shelve", "uuid", "random"})

    def test_nada_de_shell_eval_exec_ou_relogio_direto(self):
        for arquivo in self.MODULOS:
            arvore = ast.parse((PACOTE / arquivo).read_text(encoding="utf-8"))
            for no in ast.walk(arvore):
                if isinstance(no, ast.Call):
                    alvo = no.func
                    if isinstance(alvo, ast.Name):
                        self.assertNotIn(alvo.id, {"eval", "exec", "compile", "__import__"}, f"{arquivo}:{no.lineno}")
                    else:
                        self.assertNotIn(getattr(alvo, "attr", ""), {"system", "popen", "now", "utcnow", "today",
                                                                     "uuid4"}, f"{arquivo}:{no.lineno}")
                    for chave in no.keywords:
                        self.assertNotEqual(chave.arg, "shell", f"{arquivo}:{no.lineno}")
                if isinstance(no, ast.Attribute) and no.attr in ("kill", "killpg", "pidfd_open", "pidfd_send_signal",
                                                                 "Popen"):
                    self.assertEqual(arquivo, "sistema.py", f"{arquivo}:{no.lineno}")

    def test_todo_modulo_tem_future_annotations(self):
        for arquivo in self.MODULOS:
            self.assertIn("from __future__ import annotations", (PACOTE / arquivo).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()


def _stat(pid: int, inicio: int) -> str:
    return f"{pid} (x) S " + " ".join(["0"] * 18 + [str(inicio)] + ["0"] * 5) + "\n"


class TestFase3Leituras(unittest.TestCase):
    def test_novas_leituras(self):
        self.assertEqual(LEITURAS["cscli_permitidos"].codigos_ok, (0, 1))
        self.assertEqual(LEITURAS["cscli_permitidos"].tempo_s, 30)
        self.assertEqual(LEITURAS["dpkg_dono"].codigos_ok, (0, 1))
        self.assertEqual(LEITURAS["dpkg_dono"].tempo_s, 10)
        self.assertEqual(montar_argv(LEITURAS["dpkg_dono"], validar_parametros(
            LEITURAS["dpkg_dono"], {"arquivo": "/usr/bin/ls"})), ("-S", "/usr/bin/ls"))
        for ruim in ("usr/bin/ls", "-S", "/usr/../etc", "/a\nb"):
            with self.assertRaises(ParametroInvalido):
                validar_parametros(LEITURAS["dpkg_dono"], {"arquivo": ruim})

    def test_redis_ping_com_porta(self):
        self.assertIs(LEITURAS["redis_ping"].parametros["porta"], LEITURAS["ssh_audit"].parametros["porta"])
        self.assertEqual(montar_argv(LEITURAS["redis_ping"], validar_parametros(LEITURAS["redis_ping"], {"porta": 6380})),
                         ("-h", "127.0.0.1", "-p", "6380", "PING"))
        for ruim in (0, 70000, "-1", "6379 x", None):
            with self.assertRaises(ParametroInvalido):
                validar_parametros(LEITURAS["redis_ping"], {"porta": ruim})

    def test_borg_repositorio_aceito(self):
        for bom in ("/mnt/backup/borg", "/var/backups/x", "ssh://borg@backup.example.com/./repo",
                    "ssh://borg@backup.example.com:2222/srv/borg", "ssh://u_1@10.0.0.5/repo", "ssh://borg@h/",
                    "borg@backup.example.com:repo", "borg@backup.example.com:/srv/borg-1", "u@h:a@b:c"):
            with self.subTest(bom=bom):
                self.assertEqual(validar_parametros(LEITURAS["borg_arquivos"], {"repositorio": bom}),
                                 {"repositorio": bom})

    def test_borg_repositorio_recusado(self):
        for ruim in ("-oProxyCommand=x@h:p", "--rsh=x", "borg@backup:repo dois", "borg@host:'x'", 'borg@host:"x"',
                     "borg@host:a\\b", "borg@host:../x", "ssh://borg@host/a/../b", "borg@host:a\nb", "borg@host:\x00",
                     "a" * 290 + "@host:" + "b" * 10, "borg@-oProxyCommand:x", "-borg@host:x", "host:repo",
                     "ssh://host/repo", "ssh://borg@host:99999/x", "/etc/borg", "relativo/repo", "borg@host:",
                     "borg@host:x;id", "", 7, "/mnt/../etc", "borg@host:$(id)"):
            with self.subTest(ruim=str(ruim)[:40]):
                with self.assertRaises(ParametroInvalido):
                    validar_parametros(LEITURAS["borg_arquivos"], {"repositorio": ruim})


class TestLeitorExe(BaseSimulada):
    def setUp(self):
        super().setUp()
        self.sim.arquivo("/proc/4242/stat", _stat(4242, 777))
        self.sim.arquivo("/usr/bin/php-fpm", b"\x7fELF" + b"A" * 100)
        self.sim.link("/proc/4242/exe", "/usr/bin/php-fpm")  # relativo à raiz falsa: aponta para o binário dela

    def ligar(self, alvo_real: str, pid: int = 4242):
        self.sim.caminho(f"/proc/{pid}/exe").unlink()
        os.symlink(alvo_real, self.sim.caminho(f"/proc/{pid}/exe"))

    def test_processo_normal(self):
        self.ligar(str(self.sim.caminho("/usr/bin/php-fpm")))
        self.assertEqual(self.leitor.ler_exe(4242, 777, 4), b"\x7fELF")
        self.assertEqual(self.leitor.ler_exe(4242, 777, 10 ** 6), b"\x7fELF" + b"A" * 100)
        self.assertEqual(self.leitor.ler_exe(4242, 777, 0), b"")

    def test_binario_apagado(self):
        apagado = self.sim.arquivo("/.exe/4242/mineiro (deleted)", b"\x7fELFmal")
        self.ligar(str(apagado))
        self.assertTrue(self.leitor.link("/proc/4242/exe").endswith(" (deleted)"))
        self.assertEqual(self.leitor.ler_exe(4242, 777, 100), b"\x7fELFmal")

    def test_inicio_que_nao_bate(self):
        self.ligar(str(self.sim.caminho("/usr/bin/php-fpm")))
        with self.assertRaises(IdentidadeDivergente):
            self.leitor.ler_exe(4242, 778, 10)
        self.sim.arquivo("/proc/4242/stat", "lixo")
        with self.assertRaises(IdentidadeDivergente):
            self.leitor.ler_exe(4242, 777, 10)

    def test_inicio_muda_durante_a_leitura(self):
        self.ligar(str(self.sim.caminho("/usr/bin/php-fpm")))
        original = os.read
        def trocar(fd, n):
            dados = original(fd, n)
            if dados.startswith(b"\x7fELF"):
                self.sim.arquivo("/proc/4242/stat", _stat(4242, 999))
            return dados
        with mock.patch.object(sistema.os, "read", trocar):
            with self.assertRaises(IdentidadeDivergente):
                self.leitor.ler_exe(4242, 777, 10)

    def test_pid_inexistente_e_invalido(self):
        with self.assertRaises(FileNotFoundError):
            self.leitor.ler_exe(5555, 1, 10)
        for ruim in (0, -1, True, "4242", 1.5):
            with self.assertRaises(CaminhoRecusado):
                self.leitor.ler_exe(ruim, 777, 10)

    def test_exe_que_nao_e_arquivo_regular(self):
        self.ligar(str(self.sim.pasta("/usr/lib")))
        with self.assertRaises(CaminhoRecusado):
            self.leitor.ler_exe(4242, 777, 10)

    def test_exe_quebrado(self):
        self.ligar(str(self.sim.caminho("/nao/existe")))
        with self.assertRaises(FileNotFoundError):
            self.leitor.ler_exe(4242, 777, 10)


class TestLeitorExeReal(unittest.TestCase):
    REAL = True  # só lê o próprio executável por /proc/self; não cria processo nem manda sinal
    def test_le_o_proprio_executavel(self):
        with open("/proc/self/stat", encoding="utf-8") as f:
            inicio = inicio_do_stat(f.read())
        leitor = Leitor(Sistema(), "/")
        self.assertEqual(leitor.ler_exe(os.getpid(), inicio, 4), b"\x7fELF")
        with self.assertRaises(IdentidadeDivergente):
            leitor.ler_exe(os.getpid(), inicio + 1, 4)
