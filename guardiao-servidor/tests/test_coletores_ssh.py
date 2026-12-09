from __future__ import annotations

import base64
import hashlib
import struct

from guardiao import modelos
from guardiao.coletores import ssh
from tests.base import Base

PASSWD = ("root:x:0:0:root:/root:/bin/bash\n"
          "andre:x:1000:1000::/home/andre:/bin/bash\n"
          "fora:x:1001:1001::/home/fora:/bin/bash\n"
          "daemon:x:1:1::/usr/sbin:/usr/sbin/nologin\n"
          "sem:x:2:2::relativo:/bin/sh\n")


def _s(b: bytes) -> bytes:
    return struct.pack(">I", len(b)) + b


def blob_ed25519(semente: int) -> bytes:
    return _s(b"ssh-ed25519") + _s(bytes((semente + i) % 256 for i in range(32)))


def blob_rsa() -> bytes:
    n = (1 << 2047) | 12345
    return _s(b"ssh-rsa") + _s(b"\x01\x00\x01") + _s(b"\x00" + n.to_bytes(256, "big"))


def linha(blob: bytes, tipo="ssh-ed25519", prefixo="", comentario=" texto do invasor\x1b[31m") -> str:
    return f"{prefixo}{tipo} {base64.b64encode(blob).decode()}{comentario}"


def impressao(blob: bytes) -> str:
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


class TestSsh(Base):
    def coletar(self, **kw):
        return ssh.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def _real(self):
        self.sim.programar("sshd_efetivo", self.amostra("reais/openssh/sshd-T.txt").decode())

    def test_sshd_t_real(self):
        self._real()
        c = self.coletar(tipos=("sshd_opcao", "ssh_servico"))
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        op = {f.chave: f.dados for f in c.fatos if f.tipo == "sshd_opcao"}
        self.assertEqual(op["permitrootlogin"]["valor"], "without-password")
        self.assertEqual(op["listenaddress"]["valores"], ["[::]:22", "0.0.0.0:22"])
        self.assertEqual(len(op["hostkey"]["valores"]), 3)
        serv = next(f.dados for f in c.fatos if f.tipo == "ssh_servico")
        self.assertEqual((serv["portas"], serv["enderecos"], serv["por_soquete"]), ([22], ["::", "0.0.0.0"], False))
        self.assertFalse(serv["ativo"])
        self.assertIsNone(serv["unidade"])

    def test_sem_root_codigo_1(self):
        self.sim.programar("sshd_efetivo", self.amostra("reais/openssh/sshd-T-sem-root.txt").decode(), codigo=1)
        self.sim.arquivo("/etc/passwd", PASSWD)
        c = self.coletar()
        self.assertEqual(c.erros, {"sshd_opcao": "código de saída 1", "ssh_servico": "código de saída 1"})
        self.assertEqual(set(c.coletados), {"chave_autorizada", "chave_servidor"})

    def test_ausente_nao_e_erro(self):
        c = self.coletar(tipos=("sshd_opcao", "ssh_servico"))
        self.assertEqual(c.erros, {})
        self.assertEqual([f.tipo for f in c.fatos], ["ssh_servico"])
        self.assertEqual(c.fatos[0].dados["portas"], [])

    def test_vazio_e_malformado(self):
        self.sim.programar("sshd_efetivo", "\n  \nport\nport abc\nlistenaddress nada:x\nbanner\n")
        c = self.coletar(tipos=("sshd_opcao", "ssh_servico"))
        self.assertEqual(c.erros, {})
        op = {f.chave: f.dados for f in c.fatos if f.tipo == "sshd_opcao"}
        self.assertEqual((op["port"]["valor"], op["port"]["valores"]), ("", ["abc"]))
        self.assertEqual(c.descartados, {})
        serv = next(f.dados for f in c.fatos if f.tipo == "ssh_servico")
        self.assertEqual((serv["portas"], serv["enderecos"]), ([], []))

    def test_truncado(self):
        self.sim.programar("sshd_efetivo", "x" * (2 * 1024 * 1024))
        c = self.coletar(tipos=("sshd_opcao",))
        self.assertEqual(c.erros, {"sshd_opcao": "saída truncada"})

    def test_servico_por_soquete_e_ativo(self):
        self.sim.programar("sshd_efetivo", codigo=1)
        self.sim.link("/etc/systemd/system/sockets.target.wants/ssh.socket", "/usr/lib/systemd/system/ssh.socket")
        self.sim.arquivo("/usr/lib/systemd/system/ssh.socket", "[Socket]\nListenStream=22\n")
        self.sim.arquivo("/run/systemd/generator/ssh.socket.d/addresses.conf",
                         "[Socket]\nListenStream=\nListenStream=0.0.0.0:2222\nListenStream=[::]:2222\n")
        self.sim.arquivo("/run/systemd/generator/ssh.socket.d/nota.txt", "ListenStream=9\n")
        self.sim.link("/run/systemd/units/invocation:ssh.socket", "abc")
        c = self.coletar(tipos=("ssh_servico",))
        self.assertEqual(c.erros, {})
        d = c.fatos[0].dados
        self.assertEqual((d["unidade"], d["por_soquete"], d["ativo"]), ("ssh.socket", True, True))
        self.assertEqual((d["portas"], d["enderecos"]), ([2222], ["0.0.0.0", "::"]))

    def test_servico_por_pid(self):
        self._real()
        self.sim.link("/etc/systemd/system/multi-user.target.wants/ssh.service", "/usr/lib/systemd/system/ssh.service")
        self.sim.arquivo("/run/sshd.pid", "321\n")
        self.sim.arquivo("/proc/321/comm", "sshd\n")
        d = self.coletar(tipos=("ssh_servico",)).fatos[0].dados
        self.assertEqual((d["unidade"], d["ativo"]), ("ssh.service", True))

    def test_chaves_autorizadas(self):
        self.sim.programar("sshd_efetivo", "authorizedkeysfile .ssh/authorized_keys %h/.ssh/extra /etc/ssh/%u/%U\n")
        self.sim.arquivo("/etc/passwd", PASSWD)
        a, b = blob_ed25519(1), blob_rsa()
        conteudo = "\n".join([
            "# comentario", "",
            linha(a),
            linha(b, "ssh-rsa", prefixo='command="/bin/echo a,b",from="10.0.0.1",no-pty '),
            linha(a),                                      # repetida
            "ssh-ed25519 !!!nao-e-base64",                   # malformada
            linha(blob_ed25519(2), "ssh-rsa"),             # tipo não bate com o blob
            "ssh-ed25519",                                  # curta
            "lixo " + linha(a, prefixo=""),                 # opção sem chave depois
        ]) + "\n"
        self.sim.arquivo("/home/andre/.ssh/authorized_keys", conteudo, modo=0o600)
        self.sim.arquivo("/home/andre/.ssh/extra", linha(blob_ed25519(3)) + "\n")
        self.sim.pasta("/home/fora")
        self.sim.link("/home/fora/.ssh", "/root/.ssh")    # pasta .ssh por link: nunca seguida
        self.sim.arquivo("/root/.ssh/authorized_keys", linha(blob_ed25519(4)) + "\n")
        self.sim.link("/root/.ssh/extra", "/home/andre/.ssh/extra")
        c = self.coletar(tipos=("chave_autorizada",))
        self.assertEqual(c.erros, {})
        self.assertEqual(c.descartados, {"chave_autorizada": 3})
        por = {f.chave: f.dados for f in c.fatos}
        self.assertEqual(set(por), {f"andre/{impressao(a)}", f"andre/{impressao(b)}",
                                    f"andre/{impressao(blob_ed25519(3))}", f"root/{impressao(blob_ed25519(4))}"})
        rsa = por[f"andre/{impressao(b)}"]
        self.assertEqual((rsa["bits"], rsa["opcoes"]), (2048, ["command", "from", "no-pty"]))
        ed = por[f"andre/{impressao(a)}"]
        self.assertEqual((ed["bits"], ed["modo"], ed["dono_uid"], ed["tipo"]), (256, "0600", 0, "ssh-ed25519"))
        texto = repr([f.dados for f in c.fatos])
        self.assertNotIn("invasor", texto)
        self.assertNotIn(base64.b64encode(a).decode(), texto)
        self.assertNotIn("/bin/echo", texto)
        for f in c.fatos:
            modelos.validar_fato(f)

    def test_impressao_conhecida(self):
        # vetor conferido com ssh-keygen -lf: a mesma fórmula do OpenSSH
        self.assertEqual(ssh._impressao(b"abc"), "SHA256:ungWv48Bz+pBQUDeXa4iI7ADYaOWF3qctBD/YfIAFa0")

    def test_sem_passwd_e_erro(self):
        self.sim.programar("sshd_efetivo", "port 22\n")
        c = self.coletar(tipos=("chave_autorizada",))
        self.assertEqual(c.erros, {"chave_autorizada": "falha ao ler as chaves autorizadas"})

    def test_chaves_do_servidor(self):
        self.sim.arquivo("/etc/ssh/ssh_host_ed25519_key", "PRIVADA", modo=0o600)
        self.sim.arquivo("/etc/ssh/ssh_host_ed25519_key.pub", linha(blob_ed25519(9)) + "\n")
        self.sim.arquivo("/etc/ssh/ssh_host_rsa_key", "PRIVADA", modo=0o644)
        self.sim.arquivo("/etc/ssh/ssh_host_rsa_key.pub", "quebrada\n")
        self.sim.arquivo("/etc/ssh/ssh_host_ecdsa_key", "PRIVADA", modo=0o600)
        self.sim.arquivo("/etc/ssh/sshd_config", "Port 22\n")
        c = self.coletar(tipos=("chave_servidor",))
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        por = {f.dados["tipo"]: f.dados for f in c.fatos}
        self.assertEqual(set(por), {"ed25519", "rsa", "ecdsa"})
        self.assertEqual((por["ed25519"]["bits"], por["ed25519"]["modo"]), (256, "0600"))
        self.assertEqual((por["rsa"]["bits"], por["rsa"]["modo"]), (None, "0644"))
        self.assertIsNone(por["ecdsa"]["bits"])
        self.assertNotIn("PRIVADA", repr([f.dados for f in c.fatos]))
        self.assertEqual(self.sim.comandos("sshd_efetivo"), [])

    def test_sem_etc_ssh(self):
        c = self.coletar(tipos=("chave_servidor",))
        self.assertEqual((c.fatos, c.erros, c.coletados), ([], {}, ("chave_servidor",)))

    def test_auxiliares(self):
        self.assertEqual(ssh._endereco_porta("22"), (None, 22))
        self.assertEqual(ssh._endereco_porta("::1"), ("::1", None))
        self.assertEqual(ssh._endereco_porta("10.0.0.1:2200 rdomain x"[:13]), ("10.0.0.1", 2200))
        self.assertIsNone(ssh._bits("ssh-xyz", b""))
        dss = _s(b"ssh-dss") + _s(b"\x00" + (1 << 1023).to_bytes(128, "big"))
        self.assertEqual(ssh._bits("ssh-dss", dss), 1024)
        self.assertEqual(ssh._separar_opcoes('a="b c"'), ('a="b c"', ""))
        self.assertEqual(ssh._arquivos_autorizados({"authorizedkeysfile": ["none"]}, {"home": "/h", "nome": "u"}), [])
