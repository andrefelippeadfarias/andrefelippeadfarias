from __future__ import annotations

import json
import unittest

from guardiao import modelos
from guardiao.coletores import diario_sistema as ds
from tests.base import Base

CURSOR0 = "s=aaaa;i=1;b=bbbb;m=1;t=1;x=1"
BOOT = "59171c6ecd8e4ff79e0afb6ad0d04917"
US0 = 1796778000000000
IP = "198.51.100.7"


def entrada(msg, us, cursor=None, **campos):
    e = {"__CURSOR": cursor or f"s=aaaa;i={us};b=bbbb;m=1;t=1;x=1", "__REALTIME_TIMESTAMP": str(us),
         "_UID": "0", "_EXE": "/usr/sbin/sshd", "_SYSTEMD_UNIT": "ssh.service", "_PID": "4242",
         "_BOOT_ID": BOOT, "MESSAGE": msg}
    for k, v in campos.items():
        if v is ds:  # marcador: tira o campo
            e.pop(k, None)
        else:
            e[k] = v
    return json.dumps(e)


def sudo(msg, us, **campos):
    return entrada(msg, us, _EXE="/usr/bin/sudo", _SYSTEMD_UNIT=ds, _UID="30033", **campos)


def amostra_publica(texto):
    """As amostras reais vêm de 127.0.0.1 (loopback, ignorado); troca pela origem de teste."""
    return texto.replace("127.0.0.1", IP)


class BaseDiario(Base):
    def setUp(self):
        super().setUp()
        self.mem = {"cursor": CURSOR0, "cursor_sudo": CURSOR0, "ultimo_us": US0, "ultimo_us_sudo": US0,
                    "boot_id": BOOT}
        self.sim.programar("journal_ssh", "")
        self.sim.programar("journal_sudo", "")

    def coletar(self, tipos=None, mem=None):
        c = ds.coletar(self.amb.leitor, self.cfg, self.agora, tipos=tipos, memoria=self.mem if mem is None else mem)
        for f in c.fatos:
            modelos.validar_fato(f)
        return c

    def ssh(self, *linhas):
        self.sim.programar("journal_ssh", "\n".join(linhas) + "\n")

    def de(self, c, tipo):
        return [f for f in c.fatos if f.tipo == tipo]


class TestEntradas(unittest.TestCase):
    def test_cursor_lista_null_e_lixo(self):
        texto = "\n".join([
            json.dumps({"__CURSOR": "c1", "MESSAGE": [97, 255, 27], "_UID": "0"}),
            json.dumps({"__CURSOR": "c2", "MESSAGE": None, "X": ["a", "b"]}),
            "isto não é json",
            "[1, 2]",
            "",
            "-- cursor: s=novo;i=9",
        ])
        entradas, cursor, ruins = ds._entradas(texto)
        self.assertEqual(cursor, "s=novo;i=9")
        self.assertEqual(ruins, 2)
        self.assertEqual(entradas[0]["MESSAGE"], "a�\x1b")
        self.assertNotIn("MESSAGE", entradas[1])
        self.assertNotIn("X", entradas[1])

    def test_cursor_sem_linha_show_cursor(self):
        _, cursor, _ = ds._entradas(json.dumps({"__CURSOR": "c1"}) + "\n" + json.dumps({"a": "b"}))
        self.assertEqual(cursor, "c1")
        self.assertEqual(ds._entradas(""), ([], None, 0))

    def test_amostras_reais_show_cursor_e_campos_especiais(self, ):
        base = Base.amostra  # método sem estado
        texto = base(None, "reais/journald/n20-show-cursor.json").decode()
        entradas, cursor, ruins = ds._entradas(texto)
        self.assertTrue(cursor.startswith("s=d66fb08b"))
        self.assertEqual(ruins, 0)
        self.assertTrue(all(isinstance(v, str) for e in entradas for v in e.values()))
        especiais, _, _ = ds._entradas(base(None, "reais/journald/campos-especiais.json").decode())
        msgs = [e.get("MESSAGE") for e in especiais if e.get("_COMM") in ("logger", "cat")]
        self.assertIn("binario �� fim", msgs)
        self.assertTrue(any(m is None for m in msgs))

    def test_confianca(self):
        boa = json.loads(entrada("x", 1))
        self.assertTrue(ds._confiavel_ssh(boa))
        for campo, valor in (("_UID", "30033"), ("_EXE", "/usr/bin/logger"), ("_SYSTEMD_UNIT", "x.service")):
            self.assertFalse(ds._confiavel_ssh({**boa, campo: valor}))
        for campo in ("_UID", "_EXE", "_SYSTEMD_UNIT"):
            self.assertFalse(ds._confiavel_ssh({k: v for k, v in boa.items() if k != campo}))
        for exe in ds.EXES_SSHD:
            self.assertTrue(ds._confiavel_ssh({**boa, "_EXE": exe, "_SYSTEMD_UNIT": "sshd.service"}))
        self.assertTrue(ds._confiavel_sudo({"_EXE": "/usr/bin/sudo"}))
        self.assertFalse(ds._confiavel_sudo({}))
        self.assertFalse(ds._confiavel_sudo({"_EXE": "/tmp/sudo"}))


class TestAnalise(unittest.TestCase):
    def falha(self, msg):
        tipo, dados = ds._analisar_ssh(msg)
        self.assertEqual(tipo, "ssh_falha")
        return dados

    def test_classes(self):
        casos = {
            f"Failed password for root from {IP} port 42246 ssh2": ("senha_errada", "root", True, "senha", 42246),
            f"Failed password for invalid user bob from {IP} port 1 ssh2": ("senha_errada", "bob", False, "senha", 1),
            f"Failed publickey for ana from {IP} port 9 ssh2: ED25519 SHA256:EIy3kbLh8IWwEWfpqsz+Z7JNKHt+El5xeJ9igZriUUU":
                ("chave_recusada", "ana", True, "chave", 9),
            f"Invalid user naoexiste from {IP} port 57206": ("usuario_invalido", "naoexiste", False, "nenhum", 57206),
            f"Connection closed by invalid user x {IP} port 3 [preauth]": ("desistiu", "x", False, "nenhum", 3),
            f"Connection closed by authenticating user root {IP} port 3 [preauth]": ("desistiu", "root", True, "nenhum", 3),
            f"Disconnecting invalid user n {IP} port 5: Too many authentication failures [preauth]":
                ("excesso", "n", False, "nenhum", 5),
            f"error: maximum authentication attempts exceeded for invalid user n from {IP} port 5 ssh2 [preauth]":
                ("excesso", "n", False, "nenhum", 5),
            f"User ana from {IP} not allowed because not listed in AllowUsers": ("negado", "ana", None, "nenhum", None),
            f"ROOT LOGIN REFUSED FROM {IP} port 22": ("negado", None, None, "nenhum", 22),
            f"Timeout before authentication for {IP} port 7": ("tempo_esgotado", None, None, "nenhum", 7),
            f"Connection reset by {IP} port 39194 [preauth]": ("protocolo", None, None, "nenhum", 39194),
            f"Unable to negotiate with {IP} port 50092: no matching host key type found. Their offer: x from 1.1.1.1 port 2":
                ("protocolo", None, None, "nenhum", 50092),
            f"banner exchange: Connection from {IP} port 56648: invalid format": ("protocolo", None, None, "nenhum", 56648),
        }
        for msg, (classe, usuario, existe, metodo, porta) in casos.items():
            with self.subTest(msg=msg):
                d = self.falha(msg)
                self.assertEqual((d["classe"], d["usuario"], d["usuario_existe"], d["metodo"], d["porta"], d["ip"]),
                                 (classe, usuario, existe, metodo, porta, IP))

    def test_entrada(self):
        tipo, d = ds._analisar_ssh(f"Accepted publickey for ana from {IP} port 57244 ssh2: ED25519 "
                                   "SHA256:0DQpn1sSnp5dz4Qsf7V+2JO9H4P2d3jhyhh4MsP775s")
        self.assertEqual(tipo, "ssh_entrada")
        self.assertEqual((d["usuario"], d["metodo"], d["tipo_chave"], d["porta"]), ("ana", "chave", "ED25519", 57244))
        self.assertTrue(d["impressao_chave"].startswith("SHA256:0DQp"))
        _, d = ds._analisar_ssh(f"Accepted password for root from 2001:db8::1 port 22 ssh2")
        self.assertEqual((d["usuario"], d["metodo"], d["impressao_chave"], d["ip"]), ("root", "senha", None, "2001:db8::1"))

    def test_ip_e_sempre_o_ultimo(self):
        d = self.falha(f"Failed password for invalid user admin from 203.0.113.50 port 22 ssh2 from {IP} port 36828 ssh2")
        self.assertEqual((d["ip"], d["porta"]), (IP, 36828))
        self.assertEqual(d["usuario"], "admin from 203.0.113.50 port 22 ssh2")
        d = self.falha(f"Connection closed by invalid user root from 203.0.113.50 port 22 {IP} port 56840 [preauth]")
        self.assertEqual(d["ip"], IP)

    def test_linha_falsa_no_nome(self):
        d = self.falha(f"Invalid user a\\nAccepted password for root from 203.0.113.51 port 22 ssh2 from {IP} port 36830")
        self.assertEqual(d["ip"], IP)
        self.assertEqual(d["classe"], "usuario_invalido")
        self.assertIn("Accepted password", d["usuario"])

    def test_loopback_e_ip_invalido_ignorados(self):
        self.assertIsNone(ds._analisar_ssh("Failed password for root from 127.0.0.1 port 1 ssh2"))
        self.assertIsNone(ds._analisar_ssh("Failed password for root from ::1 port 1 ssh2"))
        self.assertIsNone(ds._analisar_ssh("Accepted password for root from 127.0.0.5 port 1 ssh2"))
        self.assertIsNone(ds._analisar_ssh("Failed password for root from 999.1.1.1 port 1 ssh2"))
        self.assertIsNone(ds._analisar_ssh("Server listening on 0.0.0.0 port 22."))
        self.assertIsNone(ds._analisar_ssh(f"Accepted password for a\\nb from {IP} port 1 ssh2"))

    def test_porta_fora_da_faixa(self):
        self.assertIsNone(self.falha(f"Invalid user x from {IP} port 99999")["porta"])

    def test_sessao(self):
        self.assertEqual(ds._analisar_sessao(
            "pam_unix(sshd:session): session opened for user ana(uid=30033) by ana(uid=0)")[1],
            {"acao": "aberta", "usuario": "ana", "servico": "sshd", "por": "ana"})
        self.assertEqual(ds._analisar_sessao(
            "pam_unix(sudo:session): session opened for user root(uid=0) by (uid=0)")[1]["por"], None)
        self.assertEqual(ds._analisar_sessao("pam_unix(sshd:session): session closed for user ana")[1]["acao"],
                         "fechada")
        self.assertIsNone(ds._analisar_sessao("pam_unix(sshd:auth): authentication failure"))
        self.assertIsNone(ds._analisar("sudo", "pam_unix(sshd:session): session closed for user ana"))
        self.assertIsNone(ds._analisar("ssh", "pam_unix(sudo:session): session closed for user ana"))

    def test_sudo(self):
        _, d = ds._analisar_sudo("teste : user NOT in sudoers ; PWD=/tmp ; USER=root ; COMMAND=/usr/bin/cat /etc/shadow")
        self.assertEqual((d["usuario"], d["classe"], d["sucesso"], d["como"], d["comando"], d["pasta"]),
                         ("teste", "nao_autorizado", False, "root", "/usr/bin/cat /etc/shadow", "/tmp"))
        _, d = ds._analisar_sudo("    root : PWD=/tmp ; USER=ana ; COMMAND=/usr/bin/true")
        self.assertEqual((d["usuario"], d["classe"], d["sucesso"], d["terminal"]), ("root", "ok", True, None))
        _, d = ds._analisar_sudo("ana : TTY=pts/0 ; PWD=/home/ana ; USER=root ; COMMAND=/bin/ls")
        self.assertEqual((d["classe"], d["terminal"]), ("ok", "pts/0"))
        _, d = ds._analisar_sudo("ana : 3 incorrect password attempts ; TTY=tty1 ; PWD=/ ; USER=root ; COMMAND=/bin/sh")
        self.assertEqual((d["classe"], d["sucesso"], d["terminal"]), ("senha_errada", False, "tty1"))
        _, d = ds._analisar_sudo("ana : a password is required ; PWD=/ ; USER=root ; COMMAND=/bin/sh")
        self.assertEqual(d["classe"], "outro")
        _, d = ds._analisar_sudo("ana : PWD=/x ; USER=root ; COMMAND=/bin/echo ; USER=evil ; COMMAND=\x1b[31m")
        self.assertEqual(d["como"], "root")
        self.assertNotIn("\x1b", d["comando"])
        self.assertIsNone(ds._analisar_sudo("pam_unix(sudo:auth): conversation failed"))

    def test_boot(self):
        self.assertEqual(ds._boot("59171C6E-CD8E-4FF7-9E0A-FB6AD0D04917\n"), BOOT)
        self.assertIsNone(ds._boot("xyz"))
        self.assertIsNone(ds._boot(None))


class TestPrimeiraVez(BaseDiario):
    def test_guarda_cursor_e_nao_emite(self):
        self.sim.programar("journal_cursor", self.amostra("reais/journald/n20.json").decode().splitlines()[-1] + "\n")
        mem = {}
        c = self.coletar(mem=mem)
        self.assertTrue(mem["cursor"].startswith("s=d66fb08b"))
        self.assertEqual(mem["cursor"], mem["cursor_sudo"])
        self.assertEqual(mem["ultimo_us"], 1796778670653306)
        self.assertEqual(mem["boot_id"], BOOT)
        self.assertEqual([f.tipo for f in c.fatos], ["journal_estado"])
        self.assertEqual(c.erros, {})
        self.assertEqual(self.sim.comandos("journal_ssh"), [])
        self.assertEqual(self.sim.comandos("journal_sudo"), [])

    def test_journalctl_ausente(self):
        c = self.coletar(mem={})
        self.assertEqual(set(c.erros), set(ds.TIPOS) - {"reinicio"})
        self.assertEqual(c.erros["ssh_falha"], "ferramenta ausente")

    def test_journal_vazio_e_ilegivel(self):
        self.sim.programar("journal_cursor", "")
        self.assertEqual(self.coletar(mem={}).erros["ssh_falha"], "journald vazio")
        self.sim.programar("journal_cursor", "lixo\n")
        self.assertEqual(self.coletar(mem={}).erros["ssh_falha"], "cursor do journald ilegível")


class TestColeta(BaseDiario):
    def test_amostras_reais_sshd(self):
        nomes = ["senha-certa", "root-senha-CERTA-config-padrao", "usuario-inexistente", "chave-publica-certa-rsa",
                 "excesso-de-tentativas-usuario-inexistente", "chave-certa-fora-de-allowusers"]
        texto = "".join(amostra_publica(self.amostra(f"reais/journald/sshd/{n}.json").decode()) for n in nomes)
        self.sim.programar("journal_ssh", texto)
        c = self.coletar()
        self.assertEqual(c.erros, {})
        self.assertEqual(c.descartados, {})
        entradas = self.de(c, "ssh_entrada")
        self.assertEqual(sorted((f.dados["usuario"], f.dados["metodo"]) for f in entradas),
                         [("teste_guardiao", "chave"), ("teste_guardiao", "senha")])
        falhas = self.de(c, "ssh_falha")
        classes = {f.dados["classe"] for f in falhas}
        self.assertTrue({"senha_errada", "usuario_invalido", "excesso", "negado", "desistiu"} <= classes)
        self.assertTrue(all(f.dados["ip"] == IP for f in falhas + entradas))
        self.assertTrue(all(f.hostil == ("usuario",) for f in falhas))
        sessoes = self.de(c, "sessao_evento")
        self.assertTrue(any(f.dados["acao"] == "aberta" for f in sessoes))
        f = entradas[0]
        self.assertEqual(len(f.chave), 16)
        self.assertTrue(f.quando.startswith("2026-"))
        est = self.de(c, "journal_estado")[0].dados
        self.assertEqual(est["aceitas"], len(c.fatos) - 1)
        self.assertGreater(est["lidas"], est["aceitas"])
        self.assertFalse(est["cursor_perdido"])
        self.assertTrue(self.mem["cursor"].startswith("s=d66fb08b"))

    def test_amostra_real_loopback_ignorado(self):
        self.sim.programar("journal_ssh", self.amostra("reais/journald/sshd/senha-certa.json").decode())
        c = self.coletar()
        self.assertEqual(self.de(c, "ssh_entrada"), [])
        self.assertEqual(self.de(c, "ssh_falha"), [])

    def test_amostras_reais_nomes_hostis(self):
        for nome in ("usuario-com-from-port-ssh2", "usuario-com-nova-linha", "usuario-com-cr-lf", "usuario-vazio",
                     "usuario-longo-300", "usuario-com-esc-e-tab", "usuario-com-utf8", "usuario-com-barra-e-aspas",
                     "usuario-so-espacos"):
            with self.subTest(nome=nome):
                self.mem = {"cursor": CURSOR0, "cursor_sudo": CURSOR0, "ultimo_us": US0, "boot_id": BOOT}
                self.sim.programar("journal_ssh", amostra_publica(self.amostra(f"reais/journald/sshd/{nome}.json").decode()))
                c = self.coletar(tipos=("ssh_falha", "ssh_entrada"))
                self.assertEqual(c.descartados, {})
                falhas = self.de(c, "ssh_falha")
                self.assertGreaterEqual(len(falhas), 2)
                self.assertEqual({f.dados["ip"] for f in falhas}, {IP})
                self.assertEqual(self.de(c, "ssh_entrada"), [])
                for f in falhas:
                    self.assertNotIn("\n", f.dados["usuario"])
                    self.assertLessEqual(len(f.dados["usuario"]), ds.MAX_HOSTIL)
                    self.assertTrue(modelos.chave_de("x") and f.chave not in (f.dados["usuario"],))

    def test_nome_vazio_e_nome_longo(self):
        self.ssh(entrada(f"Invalid user  from {IP} port 46252", US0 + 1),
                 entrada(f"Failed password for invalid user {'L' * 100} from {IP} port 49708 ssh2", US0 + 2))
        c = self.coletar(tipos=("ssh_falha",))
        usuarios = [f.dados["usuario"] for f in c.fatos]
        self.assertEqual(usuarios, ["", "L" * 100])

    def test_linha_forjada_por_logger_ignorada(self):
        for nome in ("logger-dentro-da-sessao-ssh", "logger-usuario-comum", "logger-usuario-comum-id-do-sshd",
                     "nativo-usuario-comum-campos-de-confianca", "systemd-cat-usuario-comum", "logger-root",
                     "nativo-root-campos-de-confianca", "systemd-cat-root"):
            with self.subTest(nome=nome):
                self.mem = {"cursor": CURSOR0, "cursor_sudo": CURSOR0, "ultimo_us": US0, "boot_id": BOOT}
                self.sim.programar("journal_ssh", self.amostra(f"reais/journald/forjadas/{nome}.json").decode())
                c = self.coletar()
                self.assertFalse([f for f in self.de(c, "ssh_falha") if f.dados["ip"] == "203.0.113.9"])
                self.assertGreaterEqual(self.de(c, "journal_estado")[0].dados["recusadas"], 1)

    def test_sshd_de_usuario_comum_ignorado(self):
        texto = amostra_publica(self.amostra("reais/journald/forjadas/sshd-rodado-por-usuario-comum.json").decode())
        self.sim.programar("journal_ssh", texto)
        c = self.coletar()
        self.assertEqual(self.de(c, "ssh_falha"), [])  # Failed password vem com _UID do usuário
        self.assertEqual(len(self.de(c, "ssh_entrada")), 1)  # o login de verdade, do sshd do sistema
        self.assertGreaterEqual(self.de(c, "journal_estado")[0].dados["recusadas"], 2)

    def test_logger_root_com_id_do_sshd_passa(self):
        # Risco aceito (fatos-verificados §2): root forja tudo.
        self.sim.programar("journal_ssh", self.amostra("reais/journald/forjadas/logger-root-id-do-sshd.json").decode())
        self.assertEqual(len(self.de(self.coletar(), "ssh_falha")), 1)

    def test_message_lista_e_null(self):
        nome = list(f"Invalid user a\x1bb from {IP} port 5".encode())
        self.ssh(entrada(nome, US0 + 1), entrada(None, US0 + 2),
                 entrada([1, 300], US0 + 3))
        c = self.coletar(tipos=("ssh_falha", "journal_estado"))
        falhas = self.de(c, "ssh_falha")
        self.assertEqual(len(falhas), 1)
        self.assertEqual(falhas[0].dados["usuario"], "ab")
        self.assertEqual(self.de(c, "journal_estado")[0].dados["lidas"], 3)

    def test_campo_de_confianca_ausente(self):
        self.ssh(entrada(f"Invalid user x from {IP} port 5", US0 + 1, _UID=ds),
                 entrada(f"Invalid user x from {IP} port 5", US0 + 2, _EXE=["/usr/sbin/sshd", "/usr/sbin/sshd"]))
        c = self.coletar()
        self.assertEqual(self.de(c, "ssh_falha"), [])
        self.assertEqual(self.de(c, "journal_estado")[0].dados["recusadas"], 2)

    def test_sem_pid_e_descartado_e_contado(self):
        self.ssh(entrada(f"Invalid user x from {IP} port 5", US0 + 1, _PID=ds))
        c = self.coletar()
        self.assertEqual(c.descartados, {"ssh_falha": 1})
        self.assertIn("ssh_falha", c.coletados)

    def test_sem_timestamp_e_pulada(self):
        self.ssh(entrada(f"Invalid user x from {IP} port 5", US0 + 1, __REALTIME_TIMESTAMP="x"),
                 entrada("", US0 + 2))
        c = self.coletar()
        self.assertEqual(self.de(c, "ssh_falha"), [])

    def test_sudo_amostra_real(self):
        self.sim.programar("journal_sudo", self.amostra("reais/journald/sudo/sudo-varios.json").decode())
        c = self.coletar(tipos=("sudo_uso", "sessao_evento"))
        self.assertEqual(c.descartados, {})
        usos = self.de(c, "sudo_uso")
        self.assertEqual(sorted(f.dados["classe"] for f in usos), ["nao_autorizado", "ok"])  # a 2ª negação vem sem _EXE
        negado = next(f for f in usos if f.dados["classe"] == "nao_autorizado")
        self.assertEqual(negado.dados["comando"], "/usr/bin/id")
        self.assertEqual(negado.hostil, ("comando", "pasta"))
        self.assertEqual({f.dados["servico"] for f in self.de(c, "sessao_evento")}, {"sudo"})

    def test_sudo_forjado(self):
        self.sim.programar("journal_sudo", entrada("ana : PWD=/ ; USER=root ; COMMAND=/bin/sh", US0 + 1,
                                                   _EXE="/usr/bin/logger") + "\n")
        c = self.coletar(tipos=("sudo_uso", "journal_estado"))
        self.assertEqual(self.de(c, "sudo_uso"), [])
        self.assertEqual(self.de(c, "journal_estado")[0].dados["recusadas"], 1)

    def test_pedido_parcial(self):
        self.coletar(tipos=("ssh_falha",))
        self.assertEqual(len(self.sim.comandos("journal_ssh")), 1)
        self.assertEqual(self.sim.comandos("journal_sudo"), [])
        self.assertEqual(self.sim.comandos("journal_cursor"), [])
        self.coletar(tipos=("reinicio",))
        self.assertEqual(len(self.sim.comandos("journal_ssh")), 1)
        self.coletar(tipos=("sudo_uso",))
        self.assertEqual(len(self.sim.comandos("journal_ssh")), 1)
        self.assertEqual(len(self.sim.comandos("journal_sudo")), 1)

    def test_tipo_nao_pedido_nao_sai(self):
        self.ssh(entrada(f"Accepted password for ana from {IP} port 5 ssh2", US0 + 1))
        c = self.coletar(tipos=("ssh_falha",))
        self.assertEqual(c.fatos, [])

    def test_saida_vazia(self):
        c = self.coletar()
        self.assertEqual(c.erros, {})
        self.assertEqual([f.tipo for f in c.fatos], ["journal_estado"])
        self.assertEqual(c.fatos[0].dados["lidas"], 0)
        self.assertEqual(self.mem["cursor"], CURSOR0)

    def test_saida_malformada(self):
        self.ssh('{"MESSAGE": "Invalid user', "]]]", entrada(f"Invalid user x from {IP} port 5", US0 + 9))
        c = self.coletar()
        self.assertEqual(len(self.de(c, "ssh_falha")), 1)
        self.assertEqual(c.erros, {})

    def test_codigo_de_erro_e_esgotou(self):
        self.sim.programar("journal_ssh", codigo=2)
        c = self.coletar()
        self.assertEqual(c.erros["ssh_falha"], "código de saída 2")
        self.assertIn("journal_estado", c.erros)
        self.assertIn("sudo_uso", c.coletados)
        self.sim.programar("journal_sudo", esgotou=True)
        c = self.coletar(tipos=("sudo_uso",))
        self.assertEqual(c.erros, {"sudo_uso": "tempo esgotado"})

    def test_saida_truncada(self):
        self.sim.programar("journal_ssh", "x" * (4 * 1024 * 1024 + 10))
        self.assertEqual(self.coletar().erros["ssh_falha"], "saída truncada")

    def test_cursor_malformado_codigo_1_recomeca(self):
        self.sim.programar("journal_ssh", "", codigo=1, erro="Failed to seek to cursor: Invalid argument")
        self.sim.programar("journal_cursor", entrada("x", US0 + 50, cursor="s=novo;i=5") + "\n")
        c = self.coletar()
        self.assertEqual(c.erros, {})
        self.assertTrue(self.de(c, "journal_estado")[0].dados["cursor_perdido"])
        self.assertEqual(self.mem["cursor"], "s=novo;i=5")
        self.assertEqual(self.mem["cursor_sudo"], CURSOR0)

    def test_cursor_guardado_invalido_recomeca(self):
        self.mem["cursor"] = "cursor com espaço e ; lixo \n"
        self.sim.programar("journal_cursor", entrada("x", US0 + 50, cursor="s=novo;i=5") + "\n")
        c = self.coletar(tipos=("ssh_falha", "journal_estado"))
        self.assertTrue(self.de(c, "journal_estado")[0].dados["cursor_perdido"])
        self.assertEqual(self.mem["cursor"], "s=novo;i=5")

    def test_cursor_inexistente_nao_reemite_o_passado(self):
        velho = [entrada(f"Invalid user v{i} from {IP} port 5", US0 - 1000 + i) for i in range(5)]
        novo = entrada(f"Invalid user novo from {IP} port 5", US0 + 10)
        self.ssh(*velho, entrada(f"Invalid user igual from {IP} port 5", US0), novo)
        c = self.coletar()
        self.assertEqual([f.dados["usuario"] for f in self.de(c, "ssh_falha")], ["novo"])
        est = self.de(c, "journal_estado")[0].dados
        self.assertTrue(est["cursor_perdido"])
        self.assertEqual(est["descartadas"], 6)
        self.assertEqual(self.mem["ultimo_us"], US0 + 10)

    def test_segunda_leitura_igual_nao_repete(self):
        self.ssh(entrada(f"Invalid user x from {IP} port 5", US0 + 10))
        self.assertEqual(len(self.de(self.coletar(), "ssh_falha")), 1)
        self.assertEqual(len(self.de(self.coletar(), "ssh_falha")), 0)

    def test_persistente(self):
        self.sim.pasta("/var/log/journal")
        self.assertTrue(self.de(self.coletar(), "journal_estado")[0].dados["persistente"])
        self.mem["cursor"] = CURSOR0
        self.assertFalse(ds.coletar(self.amb.leitor, self.cfg, self.agora, memoria={
            **self.mem}, tipos=("journal_estado",)).erros)

    def test_memoria_none(self):
        c = ds.coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertIn("ssh_falha", c.erros)


class TestTeto(BaseDiario):
    CONFIG = {"registros": {"max_linhas_ciclo": 100}}

    def test_teto_de_linhas(self):
        self.ssh(*[entrada(f"Invalid user u{i} from {IP} port 5", US0 + 1_000_000 * (i + 1)) for i in range(105)])
        c = self.coletar()
        usuarios = [f.dados["usuario"] for f in self.de(c, "ssh_falha")]
        self.assertEqual((len(usuarios), usuarios[0], usuarios[-1]), (100, "u5", "u104"))
        est = self.de(c, "journal_estado")[0].dados
        self.assertEqual((est["lidas"], est["descartadas"], est["aceitas"], est["intervalo_s"]), (105, 5, 100, 105))
        self.assertEqual(self.mem["ultimo_us"], US0 + 105_000_000)


class TestReinicio(BaseDiario):
    NOVO = "0b5e6c1e7a1140008000000000000001"

    def test_proc_boot_id_mudou(self):
        self.sim.arquivo(ds.BOOT_ID, "0b5e6c1e-7a11-4000-8000-000000000001\n")
        c = self.coletar(tipos=("reinicio",))
        self.assertEqual([(f.chave, f.dados) for f in c.fatos],
                         [(self.NOVO, {"boot_id": self.NOVO, "boot_anterior": BOOT})])
        self.assertEqual(self.mem["boot_id"], self.NOVO)
        self.assertEqual(self.coletar(tipos=("reinicio",)).fatos, [])

    def test_mesmo_boot_com_hifens(self):
        self.sim.arquivo(ds.BOOT_ID, "59171c6e-cd8e-4ff7-9e0a-fb6ad0d04917\n")
        self.assertEqual(self.coletar(tipos=("reinicio",)).fatos, [])

    def test_boot_pelas_entradas(self):
        self.ssh(entrada("x", US0 + 5_000_000, _BOOT_ID=self.NOVO))
        c = self.coletar()
        r = self.de(c, "reinicio")
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0].quando, "2026-12-09T01:00:05Z")
        self.assertEqual(c.descartados, {})

    def test_sem_proc_e_sem_memoria(self):
        mem = {"cursor": CURSOR0, "cursor_sudo": CURSOR0}
        c = self.coletar(tipos=("reinicio",), mem=mem)
        self.assertEqual((c.fatos, c.erros), ([], {}))

    def test_reinicio_nao_pedido_atualiza_referencia(self):
        self.ssh(entrada("x", US0 + 5, _BOOT_ID=self.NOVO))
        self.coletar(tipos=("ssh_falha",))
        self.assertEqual(self.mem["boot_id"], self.NOVO)


if __name__ == "__main__":
    unittest.main()
