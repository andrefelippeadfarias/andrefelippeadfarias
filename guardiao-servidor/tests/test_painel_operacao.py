"""Painel: unidades do systemd, etapa do instalador, desinstalador, abrir-painel.bat e o guia de acesso.

Confere os arquivos de instalacao/ como texto. Não roda o instalador nem cria conta ou unidade.
As classes que rodam processo de verdade (o trecho Python do instalador, `systemd-analyze`)
declaram `REAL = True` (regra de tests/test_arquitetura.py).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from guardiao.painel import contrato

PROJETO = Path(__file__).resolve().parent.parent
INSTALACAO = PROJETO / "instalacao"
NOME_MONTAGEM = "run-guardiao\\x2dpainel.mount"

OBRIGATORIAS = (
    "User=guardiao-painel", "Group=guardiao-painel", "WorkingDirectory=/opt/guardiao", "Restart=on-failure",
    "RestartSec=5", "Requires=guardiao-painel-pastas.service", "After=guardiao-painel-pastas.service guardiao.service",
    "NoNewPrivileges=yes", "CapabilityBoundingSet=", "AmbientCapabilities=", "ProtectSystem=strict",
    "ProtectHome=yes", "PrivateTmp=yes", "PrivateDevices=yes", "ProtectKernelTunables=yes",
    "ProtectKernelModules=yes", "ProtectKernelLogs=yes", "ProtectControlGroups=yes", "ProtectClock=yes",
    "ProtectHostname=yes", "RestrictNamespaces=yes", "RestrictRealtime=yes", "RestrictSUIDSGID=yes",
    "LockPersonality=yes", "MemoryDenyWriteExecute=yes", "RestrictAddressFamilies=AF_INET AF_UNIX",
    "IPAddressDeny=any", "IPAddressAllow=localhost", "SystemCallFilter=@system-service",
    "SystemCallArchitectures=native", "UMask=0077", "MemoryMax=150M", "CPUQuota=20%", "TasksMax=64",
    "ReadWritePaths=/run/guardiao-painel/pedidos",
    "ReadOnlyPaths=/run/guardiao-painel/saida /var/lib/guardiao-painel", "WantedBy=multi-user.target",
)
PROIBIDAS = ("ProcSubset", "ProtectProc", "PrivateNetwork")


def texto(nome: str) -> str:
    return (INSTALACAO / nome).read_text(encoding="utf-8")


def linhas(nome: str) -> list:
    return [l.strip() for l in texto(nome).splitlines() if l.strip() and not l.strip().startswith("#")]


def funcao(script: str, nome: str) -> str:
    """Corpo de uma função do script (do nome até a chave que fecha na coluna zero)."""
    m = re.search(rf"^{nome}\(\) \{{\n(.*?)^\}}", texto(script), re.S | re.M)
    if not m:
        raise AssertionError(f"{script}: falta a função {nome}")
    return m.group(1)


def heredoc(script: str, marca: str) -> str:
    m = re.search(rf"<<'{marca}'[^\n]*\n(.*?)^{marca}$", texto(script), re.S | re.M)
    if not m:
        raise AssertionError(f"{script}: falta o trecho {marca}")
    return m.group(1)


class TestUnidadeDoPainel(unittest.TestCase):
    def test_diretivas_obrigatorias(self):
        presentes = linhas("guardiao-painel.service")
        for esperada in OBRIGATORIAS:
            self.assertIn(esperada, presentes, esperada)

    def test_sem_as_proibidas_e_com_o_porque(self):
        for linha in linhas("guardiao-painel.service"):
            for proibida in PROIBIDAS:
                self.assertFalse(linha.startswith(proibida), linha)
        comentarios = " ".join(l for l in texto("guardiao-painel.service").splitlines() if l.startswith("#"))
        for proibida in PROIBIDAS:
            self.assertIn(proibida, comentarios)
        self.assertIn("/proc/stat", comentarios)

    def test_execstart_bate_com_o_contrato(self):
        exec_ = [l for l in linhas("guardiao-painel.service") if l.startswith("ExecStart=")]
        self.assertEqual(exec_, [f"ExecStart=/usr/bin/python3 -E -s -B -m guardiao.painel --troca "
                                 f"{contrato.PASTA_TROCA_PADRAO} --senha {contrato.ARQUIVO_SENHA_PADRAO}"])

    def test_conta_bate_com_o_contrato(self):
        presentes = linhas("guardiao-painel.service")
        self.assertIn(f"User={contrato.CONTA_PADRAO}", presentes)
        self.assertIn(f"Group={contrato.CONTA_PADRAO}", presentes)

    def test_caminhos_do_contrato(self):
        base = contrato.PASTA_TROCA_PADRAO
        self.assertIn(f"ReadWritePaths={base}/{contrato.PASTA_PEDIDOS}", linhas("guardiao-painel.service"))
        self.assertIn(f"Where={base}", linhas("run-guardiao-painel.mount.modelo"))


class TestMontagemPastasDropin(unittest.TestCase):
    def test_modelo_da_montagem(self):
        presentes = linhas("run-guardiao-painel.mount.modelo")
        for l in ("What=tmpfs", "Where=/run/guardiao-painel", "Type=tmpfs", "WantedBy=multi-user.target"):
            self.assertIn(l, presentes)
        opcoes = [l for l in presentes if l.startswith("Options=")]
        self.assertEqual(len(opcoes), 1)
        partes = opcoes[0][len("Options="):].split(",")
        for p in ("size=24m", "nr_inodes=4096", "mode=0750", "uid=0", "gid=@GID@", "nosuid", "nodev", "noexec"):
            self.assertIn(p, partes)

    def test_servico_das_pastas(self):
        presentes = linhas("guardiao-painel-pastas.service")
        for l in ("Type=oneshot", "RemainAfterExit=yes", f"Requires={NOME_MONTAGEM}", f"After={NOME_MONTAGEM}"):
            self.assertIn(l, presentes)
        execs = [l for l in presentes if l.startswith("ExecStart=")]
        self.assertEqual(execs, [
            "ExecStart=/usr/bin/install -d -m 0750 -o root -g guardiao-painel /run/guardiao-painel/saida",
            "ExecStart=/usr/bin/install -d -m 0750 -o root -g guardiao-painel /run/guardiao-painel/saida/respostas",
            "ExecStart=/usr/bin/install -d -m 0700 -o guardiao-painel -g guardiao-painel /run/guardiao-painel/pedidos",
        ])
        base = contrato.PASTA_TROCA_PADRAO
        for pasta in (contrato.PASTA_SAIDA, f"{contrato.PASTA_SAIDA}/{contrato.PASTA_RESPOSTAS}",
                      contrato.PASTA_PEDIDOS):
            self.assertTrue(any(e.endswith(f" {base}/{pasta}") for e in execs), pasta)

    def test_dropin_do_vigia(self):
        presentes = linhas("guardiao-painel-vigia.conf")
        for l in ("[Unit]", "Wants=guardiao-painel-pastas.service", "After=guardiao-painel-pastas.service",
                  "[Service]", "ReadWritePaths=-/run/guardiao-painel"):
            self.assertIn(l, presentes)


class TestInstalador(unittest.TestCase):
    def test_etapa_entre_config_e_ligar(self):
        principal = funcao("instalar.sh", "main")
        ordem = [principal.index(p) for p in ("gerar_config", "instalar_painel", "ligar_servicos")]
        self.assertEqual(ordem, sorted(ordem))

    def test_duas_perguntas_com_padrao_nao(self):
        t = texto("instalar.sh")
        self.assertIn('perguntar "Instalar o painel no navegador?"', t)
        self.assertIn('perguntar_sem_atalho "Criar a conta de túnel SSH só para o painel (painel-tunel)?"', t)
        for nome in ("perguntar", "perguntar_sem_atalho"):
            corpo = funcao("instalar.sh", nome)
            self.assertIn('[s/N] " resposta || resposta=""', corpo)
            self.assertIn("*) return 1 ;;", corpo)
        # a conta de túnel mexe no SSH: o --sim não responde por você
        self.assertNotIn("$SIM", funcao("instalar.sh", "perguntar_sem_atalho"))

    def test_ordem_dos_passos(self):
        corpo = funcao("instalar.sh", "instalar_painel")
        passos = ["useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin",
                  'install -d -m 0750 -o root -g "$PAINEL_CONTA" "$PAINEL_DADOS"',
                  's/@GID@/$gid/g', "guardiao-painel.service", "guardiao.service.d/painel.conf",
                  "ligar_painel_no_config", "systemctl daemon-reload", 'systemctl enable --now "$montagem"',
                  "systemctl enable --now guardiao-painel-pastas.service",
                  "systemctl enable --now guardiao-painel.service",
                  "sudo guardiao painel-senha", "docs/painel-acesso.md", "criar_tunel_do_painel"]
        posicoes = [corpo.index(p) for p in passos]
        self.assertEqual(posicoes, sorted(posicoes))
        self.assertIn("--user-group", corpo)
        self.assertIn("systemd-escape -p --suffix=mount /run/guardiao-painel", texto("instalar.sh"))
        self.assertIn("PAINEL_MONTAGEM_RESERVA='run-guardiao\\x2dpainel.mount'", texto("instalar.sh"))

    def test_unidades_com_modo_0644_root(self):
        corpo = funcao("instalar.sh", "instalar_painel")
        self.assertEqual(corpo.count("install -m 0644 -o root -g root"), 3)
        self.assertIn('chmod 0644 "/etc/systemd/system/$montagem"', corpo)
        self.assertIn('chown root:root "/etc/systemd/system/$montagem"', corpo)

    def test_tunel(self):
        corpo = funcao("instalar.sh", "criar_tunel_do_painel")
        t = texto("instalar.sh")
        self.assertIn('useradd --create-home --shell /usr/sbin/nologin "$TUNEL_CONTA"', corpo)
        self.assertIn('passwd -l "$TUNEL_CONTA"', corpo)
        self.assertIn('if [ ! -e "$TUNEL_CHAVE" ]', corpo)
        self.assertIn('ssh-keygen -q -t ed25519 -N "" -C painel-tunel -f "$TUNEL_CHAVE"', corpo)
        self.assertIn('TUNEL_CHAVE="/root/guardiao-painel-chave"', t)
        self.assertIn('restrict,port-forwarding,permitopen="127.0.0.1:%s"', corpo)
        self.assertIn('install -d -m 0700 -o "$TUNEL_CONTA" -g "$TUNEL_CONTA" "$casa/.ssh"', corpo)
        self.assertIn('chmod 0600 "$casa/.ssh/authorized_keys"', corpo)
        # sshd -t antes do reload; sem passar, apaga o arquivo; nunca restart
        self.assertLess(corpo.index("sshd -t"), corpo.index("systemctl reload ssh"))
        self.assertIn('rm -f -- "$TUNEL_SSHD"', corpo.split("else", 1)[1])
        for script in ("instalar.sh", "desinstalar.sh"):
            self.assertIsNone(re.search(r"restart\s+sshd?\b", texto(script)), script)
        self.assertIn("APAGUE", corpo)

    def test_arquivo_do_sshd(self):
        regra = heredoc("instalar.sh", "SSHD")
        uteis = [l.strip() for l in regra.splitlines() if l.strip() and not l.strip().startswith("#")]
        self.assertEqual(uteis[0], "Match User painel-tunel")
        for l in ("AllowTcpForwarding local", "PermitOpen 127.0.0.1:@PORTA@", "PermitTTY no", "X11Forwarding no",
                  "AllowAgentForwarding no", "ForceCommand /bin/false", "AuthenticationMethods publickey",
                  "PasswordAuthentication no"):
            self.assertIn(l, uteis)
        self.assertIn('TUNEL_SSHD="/etc/ssh/sshd_config.d/60-guardiao-painel.conf"', texto("instalar.sh"))
        # O-07: fecha o bloco no fim
        self.assertEqual(uteis[-1], "Match all")
        self.assertEqual(sum(1 for l in uteis if l.startswith("Match User")), 1)
        self.assertEqual(sum(1 for l in uteis if l.startswith("Match ")), 2)

    def test_include_conferido_antes_de_tudo(self):
        # O-06: sem Include da pasta sshd_config.d, pula o túnel antes de criar conta, chave ou arquivo.
        corpo = funcao("instalar.sh", "criar_tunel_do_painel")
        i = corpo.index("grep -Eiqs")
        self.assertIn("/etc/ssh/sshd_config", corpo[i:corpo.index("\n", i)])
        for depois in ("useradd", "ssh-keygen", '> "$TUNEL_SSHD"', "authorized_keys"):
            self.assertLess(i, corpo.index(depois), depois)
        bloco = corpo[i:corpo.index("useradd")]
        self.assertIn("return 0", bloco)
        self.assertEqual(corpo.count("grep -Eiqs"), 1)
        padrao = re.search(r"local inclui='([^']+)'", corpo).group(1)
        r = re.compile(padrao.replace("[[:space:]]", r"\s"), re.I)
        for boa in ("Include /etc/ssh/sshd_config.d/*.conf", "  include   /etc/ssh/sshd_config.d/*.conf",
                    "INCLUDE sshd_config.d/*.conf", "Include /etc/ssh/sshd_config.d/*"):
            self.assertTrue(r.search(boa), boa)
        for ruim in ("#Include /etc/ssh/sshd_config.d/*.conf", "Include /etc/ssh/outra/*.conf",
                     "Include /etc/ssh/sshd_config.d/50-cloud.conf"):
            self.assertFalse(r.search(ruim), ruim)

    def test_desinstalar(self):
        corpo = funcao("desinstalar.sh", "remover_painel")
        for unidade in ("guardiao-painel.service", "guardiao-painel-pastas.service", '"$montagem"'):
            self.assertIn(f"systemctl disable --now {unidade}", corpo)
        for caminho in ("/etc/systemd/system/guardiao-painel.service",
                        "/etc/systemd/system/guardiao-painel-pastas.service",
                        "/etc/systemd/system/$montagem", "/etc/systemd/system/guardiao.service.d/painel.conf"):
            self.assertIn(caminho, corpo)
        self.assertLess(corpo.index("sshd -t"), corpo.index("systemctl reload ssh"))
        # contas e senha do painel só com --apagar-dados (depois de digitar APAGAR)
        dados = funcao("desinstalar.sh", "apagar_dados")
        fora = texto("desinstalar.sh").replace(dados, "")
        for coisa in ("userdel", 'rm -rf -- "/var/lib/guardiao-painel"', "/root/guardiao-painel-chave\""):
            self.assertIn(coisa, dados)
            self.assertNotIn(coisa, fora)
        self.assertLess(dados.index('"APAGAR"'), dados.index("userdel"))

    def test_desinstalar_desliga_o_painel_no_config(self):
        # O-05
        self.assertIn("desligar_painel_no_config", funcao("desinstalar.sh", "remover_painel"))
        corpo = funcao("desinstalar.sh", "desligar_painel_no_config")
        self.assertIn("then\n        aviso", corpo)
        trecho = heredoc("desinstalar.sh", "DESLIGAR_PAINEL")
        for parte in ('dados["painel"]["ligado"] = False', "modulo.validar(dados)", "0o600", "os.replace(",
                      "os.path.isdir"):
            self.assertIn(parte, trecho)


class TestTrechosDoInstalador(unittest.TestCase):
    """Roda os trechos Python do instalar.sh num config de mentira (processo de verdade)."""

    REAL = True

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.pasta = Path(self._tmp.name)
        self.config = self.pasta / "config.json"

    def rodar(self, marca, *args):
        return subprocess.run([sys.executable, "-E", "-s", "-B", "-", str(self.config), *args],
                              input=heredoc("instalar.sh", marca), capture_output=True, text=True, timeout=60,
                              check=False, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})

    def test_liga_o_painel_e_grava_0600(self):
        self.config.write_text(json.dumps({"ssh": {"portas": [22]}}), encoding="utf-8")
        r = self.rodar("PAINEL_CONFIG", str(PROJETO))
        self.assertEqual(r.returncode, 0, r.stderr)
        dados = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertTrue(dados["painel"]["ligado"])
        self.assertEqual(dados["painel"]["porta"], contrato.PORTA_PADRAO)  # seção nova com os padrões
        self.assertEqual(dados["ssh"], {"portas": [22]})
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o600)
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir()), ["config.json"])

    def test_mantem_o_resto_da_secao(self):
        self.config.write_text(json.dumps({"painel": {"sessao_min": 60}}), encoding="utf-8")
        r = self.rodar("PAINEL_CONFIG", str(PROJETO))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8"))["painel"],
                         {"sessao_min": 60, "ligado": True})

    def test_config_invalido_nao_grava(self):
        bruto = json.dumps({"ssh": {"portas": []}})
        self.config.write_text(bruto, encoding="utf-8")
        r = self.rodar("PAINEL_CONFIG", str(PROJETO))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Nada foi gravado", r.stderr)
        self.assertEqual(self.config.read_text(encoding="utf-8"), bruto)

    def test_desinstalar_desliga_e_grava_0600(self):
        base = {"ssh": {"portas": [22]}, "painel": {"ligado": True, "porta": 8787}}
        self.config.write_text(json.dumps(base), encoding="utf-8")
        r = subprocess.run([sys.executable, "-E", "-s", "-B", "-", str(self.config), str(self.pasta / "nao-existe")],
                           input=heredoc("desinstalar.sh", "DESLIGAR_PAINEL"), capture_output=True, text=True,
                           timeout=60, check=False, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        dados = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertIs(dados["painel"]["ligado"], False)
        self.assertEqual(dados["painel"]["porta"], 8787)
        self.assertEqual(dados["ssh"], {"portas": [22]})
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o600)

    def test_porta(self):
        self.config.write_text(json.dumps({"painel": {"porta": 9000}}), encoding="utf-8")
        self.assertEqual(self.rodar("PORTA").stdout, "9000")
        self.config.write_text(json.dumps({"painel": {"porta": "1; rm"}}), encoding="utf-8")
        self.assertEqual(self.rodar("PORTA").stdout, str(contrato.PORTA_PADRAO))
        self.config.unlink()
        self.assertEqual(self.rodar("PORTA").stdout, str(contrato.PORTA_PADRAO))


class TestAbrirPainelBat(unittest.TestCase):
    def setUp(self):
        self.bruto = (INSTALACAO / "abrir-painel.bat").read_bytes()

    def test_ascii_e_crlf(self):
        self.bruto.decode("ascii")
        self.assertTrue(self.bruto.endswith(b"\r\n"))
        self.assertEqual(self.bruto.count(b"\n"), self.bruto.count(b"\r\n"))

    def test_conteudo(self):
        t = self.bruto.decode("ascii")
        self.assertIn('set "SERVIDOR=COLOQUE_O_IP_AQUI"', t)
        self.assertIn(f'set "PORTA={contrato.PORTA_PADRAO}"', t)
        self.assertIn('set "CHAVE=%USERPROFILE%\\.ssh\\guardiao-painel-chave"', t)
        self.assertIn("where ssh", t)
        self.assertIn('if not exist "%CHAVE%"', t)
        self.assertIn('start "" http://localhost:%PORTA%/', t)
        ssh = [l for l in t.splitlines() if l.startswith("ssh ")]
        self.assertEqual(len(ssh), 1)
        for parte in (" -N ", " -L %PORTA%:127.0.0.1:%PORTA_SERVIDOR% ", '-i "%CHAVE%"', "ExitOnForwardFailure=yes",
                      "ServerAliveInterval=30", "painel-tunel@%SERVIDOR%"):
            self.assertIn(parte, ssh[0])
        self.assertNotIn("root@", t)
        self.assertIn("Deixe esta janela aberta enquanto usa o painel. Para sair, feche a janela.", t)
        self.assertIn("pause", t)

    def test_permissao_da_chave_e_f5(self):
        # O-03 e O-04
        t = self.bruto.decode("ascii")
        self.assertIn("UNPROTECTED PRIVATE KEY FILE", t)
        self.assertIn("bad permissions", t)
        icacls = 'icacls "%%USERPROFILE%%\\.ssh\\guardiao-painel-chave" /inheritance:r /grant:r "%%USERNAME%%":R'
        self.assertIn(icacls, t)
        self.assertIn("F5", t)
        self.assertIn("digite yes", t)


class TestGuia(unittest.TestCase):
    def test_guia_de_acesso(self):
        t = (PROJETO / "docs" / "painel-acesso.md").read_text(encoding="utf-8")
        self.assertIn(str(contrato.PORTA_PADRAO), t)
        for trecho in ("sudo guardiao painel-senha", "sudo guardiao painel-confirmar", "/confirmar", "/cancelar",
                       "proxy_pass http://127.0.0.1:8787", "proxy_set_header Host", '"nomes"', '"https": true', "abrir-painel.bat",
                       "O que o painel NÃO faz", "8790"):
            self.assertIn(trecho, t)

    def test_guia_novas_regras(self):
        t = (PROJETO / "docs" / "painel-acesso.md").read_text(encoding="utf-8")
        for trecho in ("sudo cat /root/guardiao-painel-chave", "-----BEGIN", "-----END", "Todos os arquivos",
                       "C:\\Users\\SEU_USUARIO\\.ssh\\", "linha em branco", "sudo shred -u /root/guardiao-painel-chave",
                       "só abre a tela de senha do painel e nada mais", "UNPROTECTED PRIVATE KEY FILE",
                       "bad permissions",
                       'icacls "%USERPROFILE%\\.ssh\\guardiao-painel-chave" /inheritance:r /grant:r "%USERNAME%":R',
                       "F5", "digite `yes`", "cada item que entra e cada item que sai", "16 milhões de endereços",
                       "6 pedidos de confirmação por hora", "um alerta de teste a cada 10 minutos",
                       "telegram.id_dono", "ollama.url", "ollama.uid", "ollama.uids_extras",
                       "O painel pediu confirmações demais nesta hora"):
            self.assertIn(trecho, t)
        self.assertNotIn("sudo rm /root/guardiao-painel-chave", t)
        self.assertEqual(contrato.MAX_PENDENCIAS_HORA, 6)
        self.assertEqual(contrato.INTERVALO_TESTE_ALERTA_S, 600)
        for chave in ("telegram.id_dono", "ollama.url", "ollama.uid", "ollama.uids_extras"):
            self.assertIn(chave, contrato.SOMENTE_CLI)

    def test_operacao_e_ameacas(self):
        op = (PROJETO / "docs" / "operacao.md").read_text(encoding="utf-8")
        for trecho in ("cada item que entra e cada item que sai", "tamanho de cada rede",
                       "6 pedidos de confirmação por hora", "um alerta de teste a cada 10 minutos",
                       "telegram.id_dono", "ollama.uids_extras", "O painel pediu confirmações demais nesta hora",
                       "sudo guardiao painel-senha"):
            self.assertIn(trecho, op)
        am = (PROJETO / "docs" / "ameacas.md").read_text(encoding="utf-8")
        for risco in ("Confirmação enganosa por lista resumida", "Troca do destino dos códigos", "Chuva de mensagens",
                      "Senhas em paralelo", "Conexões lentas que seguram as vagas"):
            self.assertTrue(any(l.startswith(f"| {risco}") for l in am.splitlines()), risco)

    def test_readme_e_leia(self):
        readme = (PROJETO / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/painel-acesso.md", readme)
        self.assertIn("`painel-senha`", readme)
        self.assertIn("`painel-confirmar", readme)
        leia = (INSTALACAO / "LEIA.md").read_text(encoding="utf-8")
        for nome in ("guardiao-painel.service", "guardiao-painel-pastas.service", "run-guardiao-painel.mount.modelo",
                     "guardiao-painel-vigia.conf", "abrir-painel.bat"):
            self.assertIn(f"`{nome}`", leia)


class TestSystemdAnalyze(unittest.TestCase):
    REAL = True

    def test_verify(self):
        analisador = shutil.which("systemd-analyze")
        if not analisador:
            self.skipTest("systemd-analyze não existe neste ambiente")
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta)
            (destino / NOME_MONTAGEM).write_text(texto("run-guardiao-painel.mount.modelo").replace("@GID@", "999"),
                                                 encoding="utf-8")
            for nome in ("guardiao-painel-pastas.service", "guardiao-painel.service", "guardiao.service",
                         "guardiao-falha.service"):
                shutil.copy(INSTALACAO / nome, destino / nome)
            unidades = [str(destino / n) for n in (NOME_MONTAGEM, "guardiao-painel-pastas.service",
                                                   "guardiao-painel.service")]
            try:
                r = subprocess.run([analisador, "verify", *unidades], capture_output=True, text=True, timeout=60,
                                   check=False, cwd=pasta)
            except (OSError, subprocess.SubprocessError) as e:
                self.skipTest(f"systemd-analyze não rodou: {e}")
            saida = r.stdout + r.stderr
            ambiente = ("Failed to", "System has not been booted", "not found", "No such file",
                        "is not executable", "Unknown user", "Unknown group")
            if r.returncode != 0 and any(a in saida for a in ambiente):
                self.skipTest(f"systemd-analyze verify não funciona neste ambiente: {saida.strip()[:200]}")
            self.assertEqual(r.returncode, 0, saida)


if __name__ == "__main__":
    unittest.main()
