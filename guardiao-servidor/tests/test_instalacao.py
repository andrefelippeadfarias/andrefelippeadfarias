"""Instalação: scripts, unidades do systemd e gerador do config (instalacao/).

Não precisa de root. As classes que rodam `bash -n` e `systemd-analyze` tocam processo real e
declaram `REAL = True` (regra de tests/test_arquitetura.py).
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

PROJETO = Path(__file__).resolve().parent.parent
INSTALACAO = PROJETO / "instalacao"
SCRIPTS = ("instalar.sh", "desinstalar.sh")

_spec = importlib.util.spec_from_file_location("gerar_config", INSTALACAO / "gerar_config.py")
gc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gc)

ANEXO_B = (
    "Type=notify", "WatchdogSec=180", "Restart=always", "OnFailure=guardiao-falha.service",
    "ExecStart=/usr/bin/python3 -E -s -B -m guardiao --config /etc/guardiao/config.json vigiar",
    "WorkingDirectory=/opt/guardiao", "NoNewPrivileges=yes",
    "CapabilityBoundingSet=CAP_NET_ADMIN CAP_KILL CAP_DAC_READ_SEARCH CAP_DAC_OVERRIDE CAP_FOWNER CAP_CHOWN "
    "CAP_SYS_PTRACE CAP_SETUID CAP_SETGID",
    "ProtectSystem=full", "ProtectHome=read-only", "PrivateTmp=no",
    "ProtectKernelTunables=yes", "ProtectKernelModules=yes", "ProtectControlGroups=yes",
    "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK",
    "RestrictNamespaces=yes", "SystemCallFilter=@system-service",
    "UMask=0077", "MemoryMax=400M", "CPUQuota=40%", "TasksMax=64",
    # pedidas além do anexo
    "After=network-online.target", "Wants=network-online.target", "StartLimitIntervalSec=300",
    "StartLimitBurst=5", "NotifyAccess=main", "RestartSec=5", "Environment=PYTHONUNBUFFERED=1",
    "ReadWritePaths=/var/lib/guardiao /etc/guardiao", "WantedBy=multi-user.target",
)


def linhas(nome: str) -> list:
    texto = (INSTALACAO / nome).read_text(encoding="utf-8")
    return [l.strip() for l in texto.splitlines() if l.strip() and not l.strip().startswith("#")]


class TestScriptsReais(unittest.TestCase):
    REAL = True

    def test_bash_aceita(self):
        for nome in SCRIPTS:
            r = subprocess.run(["bash", "-n", str(INSTALACAO / nome)], capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, f"{nome}: {r.stderr}")

    def test_systemd_analyze_verify(self):
        analisador = shutil.which("systemd-analyze")
        if not analisador:
            self.skipTest("systemd-analyze não existe neste ambiente")
        with tempfile.TemporaryDirectory() as pasta:
            unidades = []
            for nome in ("guardiao.service", "guardiao-falha.service", "guardiao-noturno.service",
                         "guardiao-noturno.timer"):
                shutil.copy(INSTALACAO / nome, Path(pasta) / nome)
                unidades.append(str(Path(pasta) / nome))
            try:
                r = subprocess.run([analisador, "verify", *unidades], capture_output=True, text=True,
                                   timeout=60, check=False)
            except (OSError, subprocess.SubprocessError) as e:
                self.skipTest(f"systemd-analyze não rodou: {e}")
            saida = r.stdout + r.stderr
            # Sem systemd como PID 1 (contêiner) ou sem /usr/bin/python3 o verify não diz nada útil.
            ambiente = ("Failed to", "System has not been booted", "not found", "No such file",
                        "Command /usr/bin/python3 is not executable")
            if r.returncode != 0 and any(a in saida for a in ambiente):
                self.skipTest(f"systemd-analyze verify não funciona neste ambiente: {saida.strip()[:200]}")
            self.assertEqual(r.returncode, 0, saida)


class TestScriptsTexto(unittest.TestCase):
    def texto(self, nome):
        return (INSTALACAO / nome).read_text(encoding="utf-8")

    def test_nada_perigoso(self):
        for nome in SCRIPTS:
            t = self.texto(nome)
            self.assertIsNone(re.search(r"curl[^\n]*\|\s*(sudo\s+)?(ba)?sh\b", t), nome)
            self.assertIsNone(re.search(r"\beval\b", t), nome)
            self.assertIsNone(re.search(r"rm\s+-[a-zA-Z]*\s+(--\s+)?/(\s|$|\")", t), nome)
            self.assertNotIn("chmod 777", t, nome)
            self.assertIn("set -euo pipefail", t, nome)

    def test_rm_recursivo_so_em_caminho_fixo(self):
        permitidos = ("/opt/guardiao", "/etc/systemd/system/")
        de_dados = ("/etc/guardiao", "/var/lib/guardiao", "/var/lib/guardiao-painel")
        for nome in SCRIPTS:
            t = self.texto(nome)
            funcao = re.search(r"apagar_dados\(\) \{\n(.*?)\n\}", t, re.S)
            corpo_dados = funcao.group(1) if funcao else ""
            for linha in t.splitlines():
                if not re.search(r"\brm\s+-[a-zA-Z]*r", linha):
                    continue
                caminhos = re.findall(r'"([^"]*)"', linha)
                self.assertTrue(caminhos, f"{nome}: rm -r sem caminho entre aspas: {linha}")
                for c in caminhos:
                    self.assertNotIn("$", c, f"{nome}: rm -r com variável: {linha}")
                    if c in de_dados:
                        self.assertEqual(nome, "desinstalar.sh", linha)
                        self.assertIn(linha.strip(), corpo_dados, f"só em apagar_dados: {linha}")
                    else:
                        self.assertTrue(c == "/opt/guardiao" or c.startswith(permitidos), f"{nome}: {linha}")

    def test_opcao_regras_so_carrega_regras_e_reinicia(self):
        t = self.texto("instalar.sh")
        self.assertIn("--regras) REGRAS=1 ;;", t)
        self.assertIn("--regras   só carrega as regras do auditd", t)
        corpo = re.search(r"so_regras\(\) \{\n(.*?)\n\}", t, re.S).group(1)
        comandos = [l.strip() for l in corpo.splitlines() if l.strip() and not l.strip().startswith("#")]
        self.assertIn("instalar_regras_auditd", comandos)
        self.assertIn("systemctl try-restart guardiao.service || aviso \"não consegui reiniciar o guardião\"",
                      comandos)
        for outra in ("copiar_codigo", "gerar_config", "instalar_unidades", "instalar_kit", "ligar_servicos"):
            self.assertNotIn(outra, corpo)
        principal = re.search(r"main\(\) \{\n(.*?)\n\}", t, re.S).group(1)
        self.assertRegex(principal, r'ler_opcoes "\$@"\n\s+if \[ "\$REGRAS" -eq 1 \]; then\n\s+so_regras\n\s+exit 0')

    def test_opcao_regras_sem_auditd_falha(self):
        # V4-05: sem auditd, --regras não diz "Pronto" nem reinicia: avisa e sai com 1.
        t = self.texto("instalar.sh")
        corpo = re.search(r"so_regras\(\) \{\n(.*?)\n\}", t, re.S).group(1)
        checa = 'if ! command -v augenrules >/dev/null 2>&1 || [ ! -d "/etc/audit/rules.d" ]; then'
        self.assertIn(checa, corpo)
        bloco = corpo[corpo.index(checa):corpo.index("\n    fi", corpo.index(checa))]
        self.assertIn("O auditd não está instalado, então as iscas não ficam vigiadas. Instale com: "
                      "sudo apt install auditd. Depois rode de novo: "
                      "sudo /opt/guardiao/instalacao/instalar.sh --regras", bloco)
        self.assertIn("exit 1", bloco)
        self.assertNotIn("systemctl", bloco)
        self.assertLess(corpo.index(checa), corpo.index("instalar_regras_auditd"))
        self.assertLess(corpo.index(checa), corpo.index("systemctl"))
        funcao = re.search(r"instalar_regras_auditd\(\) \{\n(.*?)\n\}", t, re.S).group(1)
        self.assertNotIn("exit 1", funcao)  # na instalação completa o auditd continua opcional

    def test_desinstalar_pede_apagar(self):
        t = self.texto("desinstalar.sh")
        self.assertIn('"APAGAR"', t)
        self.assertIn("nft delete table inet guardiao", t)

    def test_instalar_opcoes_e_atalho(self):
        t = self.texto("instalar.sh")
        for opcao in ("--sim", "--kit", "--sem-kit", "--forcar", "--ajuda"):
            self.assertIn(opcao, t)
        self.assertIn('exec /usr/bin/python3 -E -s -B -m guardiao --config /etc/guardiao/config.json "$@"', t)
        # o vigia é ligado com enable e restart (reinstalação); só as unidades do painel usam enable --now
        self.assertNotRegex(t, r"enable --now[^\n]*guardiao(\.service|-noturno)")
        self.assertIn("systemctl enable guardiao.service guardiao-noturno.timer ||", t)
        self.assertIn("systemctl start guardiao-noturno.timer ||", t)
        self.assertIn("systemctl restart guardiao.service ||", t)
        self.assertIn("https://ollama.com/download/linux", t)
        self.assertNotIn("crowdsec", re.sub(r"#.*", "", t).lower().replace("crowdsec, wp-cli", ""))

    def corpo(self, funcao: str) -> str:
        return re.search(funcao + r"\(\) \{\n(.*?)\n\}", self.texto("instalar.sh"), re.S).group(1)

    def test_copiar_codigo_leva_a_pasta_instalacao(self):
        corpo = self.corpo("copiar_codigo")
        self.assertIn('rm -rf -- "/opt/guardiao/instalacao"', corpo)
        self.assertIn("-cf - instalacao", corpo)
        self.assertIn('chown -R root:root "/opt/guardiao/instalacao"', corpo)
        self.assertIn('find "/opt/guardiao/instalacao" -type d -exec chmod 0755 {} +', corpo)
        self.assertIn('find "/opt/guardiao/instalacao" -type f -exec chmod 0644 {} +', corpo)
        self.assertIn("find \"/opt/guardiao/instalacao\" -type f -name '*.sh' -exec chmod 0755 {} +", corpo)

    def test_copiar_codigo_protege_a_propria_origem(self):
        corpo = self.corpo("copiar_codigo")
        checa = 'if [ "$ORIGEM" = "/opt/guardiao" ]; then'
        self.assertIn(checa, corpo)
        self.assertIn("Rodando a partir de /opt/guardiao: o programa já está no lugar. "
                      "Para atualizar, rode o instalador do pacote novo.", corpo)
        bloco = corpo[corpo.index(checa):corpo.index("\n    fi", corpo.index(checa))]
        self.assertIn("return 0", bloco)
        self.assertLess(corpo.index(checa), corpo.index("rm -rf"))
        self.assertLess(corpo.index(checa), corpo.index("install -d"))

    def test_regras_acha_o_arquivo_pela_pasta_do_script(self):
        t = self.texto("instalar.sh")
        self.assertIn('ORIGEM="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"', t)
        self.assertIn('INSTALACAO="$ORIGEM/instalacao"', t)
        self.assertIn('"$INSTALACAO/guardiao.rules"', self.corpo("instalar_regras_auditd"))

    def test_desinstalar_apaga_opt_inteiro(self):
        self.assertIn('rm -rf -- "/opt/guardiao"', self.texto("desinstalar.sh"))

    def test_opcao_com_painel(self):
        t = self.texto("instalar.sh")
        self.assertIn("--com-painel) COM_PAINEL=1 ;;", t)
        self.assertIn("  --com-painel  instala o painel no navegador sem perguntar", t)
        self.assertIn("[--com-painel]", t.splitlines()[2])
        self.assertIn("--sim) SIM=1 ;;", t)
        corpo = self.corpo("instalar_painel")
        self.assertIn('if [ "$COM_PAINEL" -eq 1 ]; then', corpo)
        self.assertIn('elif ! perguntar "Instalar o painel no navegador?"; then', corpo)
        # Só a pergunta do painel usa COM_PAINEL; o túnel continua perguntando sem atalho.
        self.assertEqual(t.count('"$COM_PAINEL"'), 1)
        self.assertNotIn("COM_PAINEL", self.corpo("perguntar"))
        self.assertIn('perguntar_sem_atalho "Criar a conta de túnel', self.corpo("criar_tunel_do_painel"))


class TestUnidades(unittest.TestCase):
    def test_servico_tem_cada_linha_do_anexo_b(self):
        presentes = linhas("guardiao.service")
        for esperada in ANEXO_B:
            self.assertIn(esperada, presentes, esperada)
        self.assertNotIn("PrivateTmp=yes", presentes)
        texto = (INSTALACAO / "guardiao.service").read_text(encoding="utf-8")
        self.assertRegex(texto, r"#[^\n]*\n(#[^\n]*\n)*PrivateTmp=no")  # comentário explicando

    def test_partida_tem_prazo_maior_que_a_espera_da_trava(self):
        # a partida pode esperar até 60 s pela trava; o padrão de 90 s do systemd é curto demais
        texto = (INSTALACAO / "guardiao.service").read_text(encoding="utf-8")
        self.assertIn("TimeoutStartSec=3min", linhas("guardiao.service"))
        self.assertRegex(texto, r"WatchdogSec=180\n#[^\n]*\nTimeoutStartSec=3min\n")

    def test_memory_deny_write_execute_so_na_unidade_de_falha(self):
        # FAL-02: a proteção é herdada pelo yr e pelo php do wp-cli e os quebra
        for nome in ("guardiao.service", "guardiao-noturno.service"):
            self.assertFalse(any(l.startswith("MemoryDenyWriteExecute") for l in linhas(nome)), nome)
            texto = (INSTALACAO / nome).read_text(encoding="utf-8")
            self.assertIn("# MemoryDenyWriteExecute fica de fora de propósito", texto)
        self.assertIn("MemoryDenyWriteExecute=yes", linhas("guardiao-falha.service"))

    def test_execstart_exata(self):
        exec_ = [l for l in linhas("guardiao.service") if l.startswith("ExecStart=")]
        self.assertEqual(exec_, ["ExecStart=/usr/bin/python3 -E -s -B -m guardiao --config "
                                 "/etc/guardiao/config.json vigiar"])
        falha = linhas("guardiao-falha.service")
        self.assertIn("Type=oneshot", falha)
        self.assertIn("ExecStart=/usr/bin/python3 -E -s -B -m guardiao --config /etc/guardiao/config.json "
                      "avisar-falha", falha)
        noturno = linhas("guardiao-noturno.service")
        for l in ("Type=oneshot", "Nice=19", "IOSchedulingClass=idle", "CPUQuota=50%", "MemoryMax=600M",
                  "TimeoutStartSec=3h", "ExecStart=/usr/bin/python3 -E -s -B -m guardiao --config "
                  "/etc/guardiao/config.json noturno"):
            self.assertIn(l, noturno)

    def test_timer(self):
        t = linhas("guardiao-noturno.timer")
        for l in ("OnCalendar=*-*-* 03:30:00", "RandomizedDelaySec=20min", "Persistent=true",
                  "WantedBy=timers.target"):
            self.assertIn(l, t)

    def test_dropin_ollama(self):
        t = linhas("ollama-guardiao.conf")
        self.assertIn('Environment="OLLAMA_HOST=127.0.0.1:11434" "OLLAMA_NUM_PARALLEL=1" '
                      '"OLLAMA_MAX_LOADED_MODELS=1" "OLLAMA_NO_CLOUD=1"', t)
        self.assertIn("CPUQuota=200%", t)


class RaizFalsa(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.uid = os.getuid()
        self.passwd(ollama=True)

    def passwd(self, ollama: bool):
        (self.raiz / "etc").mkdir(exist_ok=True)
        contas = ["root:x:0:0:root:/root:/bin/bash", "www-data:x:33:33::/var/www:/usr/sbin/nologin"]
        if self.uid != 0:
            contas.append(f"dono:x:{self.uid}:{self.uid}::/home/dono:/bin/bash")
        if ollama:
            contas.append("ollama:x:998:998::/usr/share/ollama:/bin/false")
        (self.raiz / "etc" / "passwd").write_text("\n".join(contas) + "\n", encoding="utf-8")

    def wordpress(self, rel="var/www/x"):
        site = self.raiz / rel
        (site / "wp-content" / "uploads").mkdir(parents=True)
        (site / "wp-config.php").write_text("<?php\n", encoding="utf-8")
        return site

    def detectar(self, sshd="", conexao=None):
        return gc.detectar(self.raiz, sshd, conexao, -3 * 3600)


class TestDeteccao(RaizFalsa):
    def test_wordpress_em_var_www(self):
        self.wordpress()
        self.wordpress("home/ana/public_html/loja")
        self.assertEqual(gc.pastas_upload(self.raiz),
                         ["/var/www/x/wp-content/uploads", "/home/ana/public_html/loja/wp-content/uploads"])
        sites = gc.sites_wordpress(self.raiz)
        self.assertEqual([s["caminho"] for s in sites], ["/var/www/x", "/home/ana/public_html/loja"])
        esperado = "www-data" if self.uid == 0 else "dono"  # pasta do root vira usuário web
        self.assertEqual(sites[0]["usuario"], esperado)

    def test_profundidade_maxima(self):
        self.wordpress("var/www/a/b/c/d/e")  # 5 níveis: fora
        self.assertEqual(gc.pastas_upload(self.raiz), [])
        self.assertEqual(gc.sites_wordpress(self.raiz), [])

    def test_sem_wordpress(self):
        (self.raiz / "var" / "www" / "html").mkdir(parents=True)
        d = self.detectar()
        self.assertEqual(d["pastas_upload"], [])
        self.assertEqual(d["sites_wordpress"], [])
        self.assertEqual(d["logs_web"], [])

    def test_com_e_sem_ollama(self):
        self.assertEqual(gc.uid_ollama(self.raiz), 998)
        self.passwd(ollama=False)
        self.assertIsNone(gc.uid_ollama(self.raiz))
        c = gc.montar(json.loads((PROJETO / "config.exemplo.json").read_text(encoding="utf-8")), self.detectar())
        self.assertFalse(c["ollama"]["ligado"])
        self.assertIsNone(c["ollama"]["uid"])
        self.assertNotIn("ollama.uids_extras", gc.resumo(self.detectar(), c))

    def test_portas_sshd(self):
        self.assertEqual(gc.portas_ssh("port 2222\nport 22\naddressfamily any\nport 2222\n"), [2222, 22])
        self.assertEqual(gc.portas_ssh(""), [22])
        self.assertEqual(gc.portas_ssh(None), [22])
        self.assertEqual(gc.portas_ssh("port abc\nport 99999\n"), [22])

    def test_ip_admin(self):
        self.assertEqual(gc.ip_admin("8.8.4.4 51234 10.0.0.5 22"), "8.8.4.4")
        self.assertIsNone(gc.ip_admin("192.168.1.10 51234 10.0.0.5 22"))
        self.assertIsNone(gc.ip_admin("10.1.2.3 1 2 3"))
        self.assertIsNone(gc.ip_admin("127.0.0.1 1 2 3"))
        self.assertIsNone(gc.ip_admin(""))
        self.assertIsNone(gc.ip_admin("lixo"))

    def test_logs_usuarios_certificados_ferramentas_fuso(self):
        (self.raiz / "var/log/nginx").mkdir(parents=True)
        (self.raiz / "var/log/nginx/access.log").write_text("", encoding="utf-8")
        (self.raiz / "etc/letsencrypt/live/site.com.br").mkdir(parents=True)
        (self.raiz / "etc/letsencrypt/live/site.com.br/fullchain.pem").write_text("x", encoding="utf-8")
        (self.raiz / "usr/bin").mkdir(parents=True)
        for b in ("lynis", "restic"):
            (self.raiz / "usr/bin" / b).write_text("#!/bin/sh\n", encoding="utf-8")
            os.chmod(self.raiz / "usr/bin" / b, 0o755)
        self.assertEqual(gc.logs_web(self.raiz), ["/var/log/nginx/access.log"])
        self.assertEqual(gc.usuarios_web(self.raiz), ["www-data"])
        self.assertEqual(gc.certificados(self.raiz), ["/etc/letsencrypt/live/site.com.br/fullchain.pem"])
        f = gc.ferramentas(self.raiz)
        self.assertTrue(f["lynis"])
        self.assertFalse(f["crowdsec"])
        self.assertEqual(gc.backup_instalado(self.raiz), "restic")
        self.assertEqual(gc.fuso_horas(-3 * 3600), -3)
        self.assertEqual(gc.fuso_horas(19800), 6)  # +5:30 arredonda
        self.assertEqual(gc.fuso_horas(99 * 3600), 14)


class TestConfigGerado(RaizFalsa):
    def gerar(self, *extra, saida=None):
        saida = saida or self.raiz / "etc" / "guardiao" / "config.json"
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            codigo = gc.principal(["--saida", str(saida), "--raiz", str(self.raiz), "--codigo", str(PROJETO),
                                   *extra])
        return codigo, saida, out.getvalue() + err.getvalue()

    def test_config_valida_e_limpa_exemplos(self):
        self.wordpress()
        codigo, saida, texto = self.gerar("--admin-ip", "8.8.4.4")
        self.assertEqual(codigo, 0, texto)
        c = json.loads(saida.read_text(encoding="utf-8"))
        self.assertIsNone(gc.validar(c, PROJETO))
        from guardiao import config as modulo
        modulo.carregar(saida)  # a função pública aceita o arquivo
        self.assertEqual(c["modo_inicial"], "observar")
        self.assertIsNone(c["telegram"]["id_dono"])
        self.assertEqual(c["administradores"]["ips"], ["8.8.4.4"])
        self.assertEqual(c["iscas"], {"arquivos": [], "excecoes": []})
        self.assertEqual(c["backup"]["ferramenta"], "nenhuma")
        self.assertEqual(c["web"]["pastas_upload"], ["/var/www/x/wp-content/uploads"])
        bruto = saida.read_text(encoding="utf-8")
        for exemplo in ("203.0.113.7", "198.51.100.0", "2001:db8", "exemplo.com.br", "192.0.2.10", "portainer"):
            self.assertNotIn(exemplo, bruto)
        self.assertIn("fica para você preencher", texto)
        self.assertIn("- ollama.uids_extras:", texto)  # Ollama encontrado: a linha aparece

    def test_ip_da_sessao_ssh_nao_vira_administrador_sozinho(self):
        # Achado do teste em VPS: o dono respondeu "não" no instalador e o IP da sessão entrou mesmo assim.
        with mock.patch.dict(os.environ, {"SSH_CONNECTION": "8.8.4.4 50000 203.0.113.9 22"}):
            codigo, saida, texto = self.gerar()
        self.assertEqual(codigo, 0, texto)
        self.assertEqual(json.loads(saida.read_text(encoding="utf-8"))["administradores"]["ips"], [])
        self.assertIn("Seu IP de administrador: não definido (preencha depois)", texto)
        self.assertIn("- administradores.ips:", texto)
        self.assertNotIn("8.8.4.4", saida.read_text(encoding="utf-8"))

    def test_ip_pedido_vale_mesmo_com_outra_sessao_ssh(self):
        with mock.patch.dict(os.environ, {"SSH_CONNECTION": "8.8.4.4 50000 203.0.113.9 22"}):
            codigo, saida, _ = self.gerar("--admin-ip", "1.1.1.1")
        self.assertEqual(codigo, 0)
        self.assertEqual(json.loads(saida.read_text(encoding="utf-8"))["administradores"]["ips"], ["1.1.1.1"])

    def test_ip_privado_nao_vira_administrador(self):
        codigo, saida, _ = self.gerar("--admin-ip", "192.168.0.7")
        self.assertEqual(codigo, 0)
        self.assertEqual(json.loads(saida.read_text(encoding="utf-8"))["administradores"]["ips"], [])

    def test_grava_0600(self):
        codigo, saida, _ = self.gerar()
        self.assertEqual(codigo, 0)
        self.assertEqual(stat.S_IMODE(saida.stat().st_mode), 0o600)

    def test_nao_sobrescreve(self):
        saida = self.raiz / "config.json"
        saida.write_text("{}", encoding="utf-8")
        codigo, _, texto = self.gerar(saida=saida)
        self.assertEqual(codigo, 0)
        self.assertEqual(saida.read_text(encoding="utf-8"), "{}")
        self.assertIn("Mantive", texto)
        self.assertFalse(gc.gravar(saida, {"x": 1}))

    def test_invalido_nao_grava(self):
        c = gc.montar(json.loads((PROJETO / "config.exemplo.json").read_text(encoding="utf-8")), self.detectar())
        c["ssh"]["portas"] = []
        self.assertIsNotNone(gc.validar(c, PROJETO))


if __name__ == "__main__":
    unittest.main()
