"""Testes dos scripts da pasta teste-vps/ (roteiro docs/teste-vps.md).

As classes que rodam bash tocam processo real e declaram `REAL = True` (regra de
tests/test_arquitetura.py). Todos rodam com GUARDIAO_TESTE numa pasta temporária e o Guardião
trocado por /bin/false ou por um substituto em bash. O 6-ensaio.sh só roda com o substituto e
só como root com nft presente (o nft é usado só para listar; nenhuma regra é mudada).
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "teste-vps"
ROTEIRO = RAIZ / "docs" / "teste-vps.md"


def scripts() -> list:
    return sorted(PASTA.glob("*.sh"))


def numerados() -> list:
    return [s for s in scripts() if s.name != "comum.sh"]


def ambiente(pasta_teste: str) -> dict:
    amb = dict(os.environ)
    amb["GUARDIAO_TESTE"] = pasta_teste
    amb["GT_GUARDIAO"] = "/bin/false"
    amb["GT_INSTALADOR"] = "/bin/false"
    return amb


def limpar(linha: str) -> str:
    """Tira da linha o que está entre aspas e o comentário (# no começo ou depois de espaço)."""
    sem_aspas = re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", " ", linha)
    return re.sub(r"(^|\s)#.*$", "", sem_aspas)


def linhas_limpas(caminho: Path) -> list:
    return [(n, limpar(l)) for n, l in enumerate(caminho.read_text(encoding="utf-8").splitlines(), 1)]


PERIGOSOS = ("modo proteger", "guardiao isolar", " parar", "soltar-tudo", "nft add", "nft delete",
             "nft flush", "nft insert", "ufw enable", "ufw disable", "ufw allow", "ufw deny",
             "ufw delete", "ufw reset", "iptables -A", "iptables -D", "iptables -I", "iptables -F",
             "systemctl stop", "systemctl disable", "systemctl mask", "reboot", "shutdown", "pkill",
             "killall", "rm -rf")


class TestScripts(unittest.TestCase):
    REAL = True

    def test_bash_aceita(self):
        self.assertTrue(scripts())
        for s in scripts():
            r = subprocess.run(["bash", "-n", str(s)], capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, f"{s.name}: {r.stderr}")

    def test_ajuda(self):
        base = tempfile.mkdtemp(prefix="guardiao-tvps-")
        self.addCleanup(shutil.rmtree, base, True)
        pasta = os.path.join(base, "nao-existe")
        for s in numerados():
            r = subprocess.run(["bash", str(s), "--ajuda"], capture_output=True, text=True, timeout=30,
                               env=ambiente(pasta), stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 0, f"{s.name}: {r.stderr}")
            self.assertTrue((r.stdout + r.stderr).strip(), s.name)
            self.assertFalse(os.path.exists(pasta), f"{s.name} --ajuda criou {pasta}")

    def test_recusa_sem_root(self):
        if shutil.which("setpriv") is None:
            self.skipTest("setpriv não existe neste ambiente")
        if os.geteuid() != 0:
            self.skipTest("precisa rodar como root para trocar de usuário")
        base = tempfile.mkdtemp(prefix="guardiao-tvps-")
        self.addCleanup(shutil.rmtree, base, True)
        os.chmod(base, 0o755)
        copia = os.path.join(base, "teste-vps")
        shutil.copytree(PASTA, copia)
        for raiz, pastas, arquivos in os.walk(copia):
            os.chmod(raiz, 0o755)
            for a in arquivos:
                os.chmod(os.path.join(raiz, a), 0o755)
        pasta = os.path.join(base, "gt")
        for s in numerados():
            r = subprocess.run(["setpriv", "--reuid=65534", "--regid=65534", "--clear-groups",
                                "bash", os.path.join(copia, s.name)], capture_output=True, text=True,
                               timeout=30, env=ambiente(pasta), stdin=subprocess.DEVNULL, cwd=base)
            self.assertEqual(r.returncode, 2, f"{s.name}: {r.stdout} {r.stderr}")
            self.assertIn("rode como root", r.stdout + r.stderr, s.name)
            self.assertFalse(os.path.exists(pasta), s.name)


def substituto(pasta: str, jeito: str, atraso: int = 3) -> str:
    """Cria em PASTA um substituto do comando guardiao para o 6-ensaio.sh.

    jeito: "pedido" (responde "pedido registrado" e registra o ensaio no diário depois de
    ATRASO segundos), "direto" (responde com as quatro frases), "nunca" (pedido que nunca
    termina) ou "falha" (pedido que termina com uma linha "falhou")."""
    diario = os.path.join(pasta, "diario.txt")
    ok = os.path.join(pasta, "ensaio-ok")
    Path(diario).write_text("2026-01-01 00:00:00 faria matar {\"pid\": 1} id=velho - antigo\n", encoding="utf-8")
    ip = '{"ip": "192.0.2.123"}'
    linhas = {
        "pedido": [f"X intencao bloquear_ip {ip} id=a1 - ensaio", f"X feito bloquear_ip {ip} id=a1 - ensaio",
                   f"X desfeito bloquear_ip {ip} id=a1 - ensaio"],
        "nunca": [],
        "falha": [f"X intencao bloquear_ip {ip} id=a1 - ensaio",
                  f"X falhou bloquear_ip {ip} id=a1 - ensaio: nft recusou a regra"],
    }
    if jeito == "direto":
        resposta = ('echo "tabela do firewall criada"; echo "bloqueio de 192.0.2.123 aplicado e conferido"; '
                    f'echo "bloqueio removido e conferido"; echo "ensaio marcado como feito"; : > "{ok}"')
    else:
        escrever = "".join(f'echo "$(date +%s) {l[2:]}" >> "{diario}"; ' for l in linhas[jeito])
        marcar = f': > "{ok}"' if jeito == "pedido" else ":"
        resposta = ('echo "pedido registrado; o guardião atende em até 10 segundos."; '
                    f'( sleep {atraso}; {escrever}{marcar} ) > /dev/null 2>&1 < /dev/null &')
    texto = f"""#!/usr/bin/env bash
case "$1" in
    status)
        echo "Modo: observar"
        if [ -e "{ok}" ]; then echo "Para proteger falta: nada"; else echo "Para proteger falta: ensaio feito"; fi ;;
    acoes) cat "{diario}" ;;
    ensaio) {resposta} ;;
    *) exit 1 ;;
esac
"""
    caminho = os.path.join(pasta, "guardiao-falso")
    Path(caminho).write_text(texto, encoding="utf-8")
    os.chmod(caminho, 0o755)
    return caminho


class TestEnsaio(unittest.TestCase):
    REAL = True

    def setUp(self):
        if os.geteuid() != 0:
            self.skipTest("o 6-ensaio.sh exige root")
        if shutil.which("nft") is None:
            self.skipTest("nft não existe neste ambiente")
        self.base = tempfile.mkdtemp(prefix="guardiao-tvps-")
        self.addCleanup(shutil.rmtree, self.base, True)

    def rodar(self, jeito: str, espera: int = 60, atraso: int = 3) -> subprocess.CompletedProcess:
        amb = ambiente(os.path.join(self.base, "gt"))
        amb["GT_GUARDIAO"] = substituto(self.base, jeito, atraso)
        amb["GT_ESPERA_ENSAIO"] = str(espera)
        # --forcar: as recusas do Ollama e do Docker dependem do servidor, não deste teste.
        return subprocess.run(["bash", str(PASTA / "6-ensaio.sh"), "--forcar"], capture_output=True,
                              text=True, timeout=240, env=amb, stdin=subprocess.DEVNULL)

    def test_pedido_espera_o_servico(self):
        r = self.rodar("pedido", atraso=7)
        self.assertIn("Esperando ele fazer o ensaio", r.stdout)
        for rotulo in ("bloqueio aplicado e conferido", "bloqueio removido e conferido", "marcado como feito"):
            self.assertIn(f"Ensaio: {rotulo} -> sim", r.stdout)
        self.assertNotIn("AVISO", r.stdout)

    def test_resposta_direta(self):
        r = self.rodar("direto")
        self.assertNotIn("Esperando", r.stdout)
        for rotulo in ("bloqueio aplicado e conferido", "bloqueio removido e conferido", "marcado como feito"):
            self.assertIn(f"Ensaio: {rotulo} -> sim", r.stdout)

    def test_servico_que_nao_termina(self):
        r = self.rodar("nunca", espera=10)
        self.assertIn("AVISO: o serviço não registrou o fim do ensaio em 10 s", r.stdout)
        self.assertIn("Ensaio: bloqueio aplicado e conferido -> NÃO", r.stdout)
        self.assertIn("Ensaio: marcado como feito -> NÃO", r.stdout)
        self.assertEqual(r.returncode, 1)

    def test_falha_no_diario(self):
        r = self.rodar("falha", atraso=1)
        self.assertIn("Ensaio: o diário registrou falha: ", r.stdout)
        self.assertIn("nft recusou a regra", r.stdout)
        self.assertIn("Ensaio: bloqueio removido e conferido -> NÃO", r.stdout)
        self.assertEqual(r.returncode, 1)


class TestComum(unittest.TestCase):
    REAL = True

    def test_registrar_avisa_limite(self):
        base = tempfile.mkdtemp(prefix="guardiao-tvps-")
        self.addCleanup(shutil.rmtree, base, True)
        linha = f'source "{PASTA / "comum.sh"}"; DESTINO="{base}"; LIMITE=1 registrar X-1 "Demora" sleep 5; ' \
                f'LIMITE=1 registrar_sh X-2 "Demora sh" "sleep 5"; true'
        r = subprocess.run(["bash", "-c", linha], capture_output=True, text=True, timeout=60,
                           env=ambiente(base), stdin=subprocess.DEVNULL)
        self.assertIn("[X-1] Demora -> código 124 (passou do limite de 1 s)", r.stdout)
        self.assertIn("[X-2] Demora sh -> código 124 (passou do limite de 1 s)", r.stdout)
        for nome in ("X-1.txt", "X-2.txt"):
            self.assertIn("# passou do limite de 1 s", Path(base, nome).read_text(encoding="utf-8"))


class TestEmpacotar(unittest.TestCase):
    REAL = True

    def setUp(self):
        if os.geteuid() != 0:
            self.skipTest("o 9-empacotar.sh exige root")
        self.base = tempfile.mkdtemp(prefix="guardiao-tvps-")
        self.addCleanup(shutil.rmtree, self.base, True)
        os.makedirs(os.path.join(self.base, "saidas", "conferir-20260101-000000"))

    def test_proctitle_e_sem_conferencia(self):
        Path(self.base, "saidas", "audit.txt").write_text(
            "type=PROCTITLE proctitle=2F7573722F62696E2F707974686F6E33\n", encoding="utf-8")
        r = subprocess.run(["bash", str(PASTA / "9-empacotar.sh")], capture_output=True, text=True,
                           timeout=120, env=ambiente(self.base), stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertNotIn("Conferência final", r.stdout)
        self.assertIn("linha de comando do auditd", Path(self.base, "possiveis-segredos.txt").read_text(encoding="utf-8"))
        self.assertIn("--mesmo-assim e diga no relatório quais linhas eram", r.stdout)
        self.assertIn("Pasta vazia quer dizer", Path(self.base, "LEIA-ME.txt").read_text(encoding="utf-8"))


FRASES_ATUALIZAR = ("Versão: 1.0.0 -> ", "Modo: observar (igual)", "Firewall: igual antes e depois da atualização",
                    "Serviço guardiao: ", "Código do instalador: 0", "Avisos do instalador: nenhum",
                    "Cópia de antes em: ", "Saídas em: ")
# A porta do painel no config falso é sorteada na hora (F3): os testes não dependem da 8787 livre.
CONFIG_VALIDO = '{{"modo_inicial": "observar", "ssh": {{"limiar_falhas": 5}}, "painel": {{"porta": {porta}}}}}\n'
CONFIG_COM_PAINEL = ('{{"modo_inicial": "observar", "ssh": {{"limiar_falhas": 5}}, '
                     '"painel": {{"porta": {porta}, "ligado": true}}}}')


def porta_livre() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]



class TestAtualizar(unittest.TestCase):
    """8-atualizar.sh com GT_RAIZ numa pasta temporária, Guardião e instalador substitutos."""
    REAL = True

    def setUp(self):
        if os.geteuid() != 0:
            self.skipTest("o 8-atualizar.sh exige root")
        self.base = tempfile.mkdtemp(prefix="guardiao-tvps-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.raiz = os.path.join(self.base, "raiz")
        self.gt = os.path.join(self.base, "gt")
        self.versao = Path(PASTA.parent, "guardiao", "__init__.py").read_text(encoding="utf-8")
        self.versao = re.search(r'^__version__ = "([^"]+)"', self.versao, re.M).group(1)
        self.porta = porta_livre()

    def instalar_falso(self, versao="1.0.0", modo="observar"):
        r = self.raiz
        for pasta in ("opt/guardiao/guardiao", "etc/guardiao/segredos", "var/lib/guardiao/evidencias",
                      "etc/systemd/system", "root"):
            os.makedirs(os.path.join(r, pasta), exist_ok=True)
        Path(r, "opt/guardiao/guardiao/__init__.py").write_text(f'__version__ = "{versao}"\n', encoding="utf-8")
        Path(r, "etc/guardiao/config.json").write_text(CONFIG_VALIDO.format(porta=self.porta), encoding="utf-8")
        Path(r, "etc/guardiao/segredos/telegram").write_text("segredo\n", encoding="utf-8")
        Path(r, "var/lib/guardiao/estado.json").write_text("{}\n", encoding="utf-8")
        Path(r, "var/lib/guardiao/evidencias/grande.bin").write_text("evidencia\n", encoding="utf-8")
        Path(self.base, "base").write_text("diferenca velha\n", encoding="utf-8")
        Path(r, "etc/systemd/system/guardiao.service").write_text("[Service]\n", encoding="utf-8")
        Path(self.base, "modo").write_text(modo + "\n", encoding="utf-8")

    def rodar(self, *opcoes, codigo_instalador=0, liga_painel=True, extra_instalador="", **mais):
        guardiao = os.path.join(self.base, "guardiao-falso")
        Path(guardiao).write_text(
            "#!/usr/bin/env bash\n"
            f'[ "$1" = status ] && [ -s "{self.base}/modo" ] && echo "Modo: $(cat "{self.base}/modo")"\n'
            f'[ "$1" = linha-de-base ] && {{ cat "{self.base}/base" 2>/dev/null || exit 3; }}\n'
            "exit 0\n", encoding="utf-8")
        os.chmod(guardiao, 0o755)
        instalador = os.path.join(self.base, "instalar-falso.sh")
        painel = (f'case "$*" in *--com-painel*) echo \'{CONFIG_COM_PAINEL.format(porta=self.porta)}\' '
                  f'> "{self.raiz}/etc/guardiao/config.json" ;; esac\n') if liga_painel else ""
        Path(instalador).write_text(
            f'printf "%s\\n" "$*" > "{self.base}/argumentos"\n'
            f'cat > "{self.base}/entrada"\n'
            f'[ -e "{self.gt}/saidas/atualizacao/EM-ANDAMENTO" ] && echo sim > "{self.base}/marcador-durante"\n'
            f'echo \'__version__ = "{self.versao}"\' > "{self.raiz}/opt/guardiao/guardiao/__init__.py"\n'
            f'echo "diferenca nova" >> "{self.base}/base"\n'
            + painel + extra_instalador +
            f"exit {codigo_instalador}\n", encoding="utf-8")
        amb = ambiente(self.gt)
        amb.update(GT_GUARDIAO=guardiao, GT_INSTALADOR=instalador, GT_ESPERA="0", GT_RAIZ=self.raiz)
        amb.update(mais)
        return subprocess.run(["bash", str(PASTA / "8-atualizar.sh"), *opcoes], capture_output=True, text=True,
                              timeout=180, env=amb, stdin=subprocess.DEVNULL)

    def test_aborta_sem_instalacao(self):
        r = self.rodar()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("o Guardião não está instalado: use o 2-instalar-observar.sh", r.stderr)
        self.assertFalse(os.path.exists(self.gt))

    def test_aborta_em_modo_proteger(self):
        self.instalar_falso(modo="proteger")
        r = self.rodar()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("este roteiro só atualiza em modo observar; o modo agora é proteger", r.stderr)
        self.assertFalse(os.path.exists(self.gt))
        self.assertFalse(os.path.exists(os.path.join(self.base, "argumentos")))

    def test_mesma_versao_nada_a_fazer(self):
        self.instalar_falso(versao=self.versao)
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"Já está na versão {self.versao}. Nada a fazer.", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.base, "argumentos")))

    def test_caminho_feliz(self):
        self.instalar_falso()
        r = self.rodar()
        self.assertEqual(Path(self.base, "argumentos").read_text(encoding="utf-8"), "--sem-kit --com-painel\n")
        self.assertEqual(Path(self.base, "entrada").read_text(encoding="utf-8"), "")
        for frase in FRASES_ATUALIZAR + ("Config: só o painel mudou", f"Versão: 1.0.0 -> {self.versao}"):
            self.assertIn(frase, r.stdout)
        copia = Path(self.gt, "copia-antes-da-atualizacao")
        self.assertEqual(stat.S_IMODE(copia.stat().st_mode), 0o700)
        for nome in ("config.json", "dados.tar.gz", "programa.tar.gz", "unidades.tar.gz", "versao.txt"):
            self.assertTrue((copia / nome).is_file(), nome)
        self.assertNotIn("segredo", "".join(str(p) for p in copia.rglob("*")))
        nomes = subprocess.run(["tar", "-tzf", str(copia / "dados.tar.gz")], capture_output=True, text=True).stdout
        self.assertIn("guardiao/estado.json", nomes)
        self.assertNotIn("evidencias", nomes)
        self.assertIn("evidencias/ e quarentena/ ficam fora da cópia: o instalador não toca nelas.", r.stdout)
        saidas = Path(self.gt, "saidas", "atualizacao")
        self.assertTrue(Path(self.base, "marcador-durante").exists())
        self.assertFalse((saidas / "EM-ANDAMENTO").exists())
        self.assertEqual((saidas / "base-novidades.txt").read_text(encoding="utf-8"), "diferenca nova\n")
        self.assertIn(f"Linha de base: 1 diferenças novas depois da atualização (veja {saidas}/base-novidades.txt)",
                      r.stdout)
        linhas = (saidas / "RESULTADO.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual([l.split(":")[0] for l in linhas],
                         ["Versão", "Modo", "Firewall", "Serviço guardiao", "Painel", "Config", "Escutas",
                          "Contêineres", "Linha de base", "Código do instalador", "Avisos do instalador",
                          "Cópia de antes em", "Saídas em"])
        self.assertEqual(Path(self.gt, "saidas", "atualizacao", "config-mudancas.txt").read_text(encoding="utf-8"),
                         "painel.ligado\n")
        self.assertFalse(list(Path(self.gt, "saidas").rglob("*config.json")))
        # Segunda rodada: a cópia da primeira vale e não é trocada.
        antes = (copia / "versao.txt").read_text(encoding="utf-8")
        r2 = self.rodar("--de-novo")
        self.assertIn("já existe uma cópia", r2.stdout)
        self.assertEqual((copia / "versao.txt").read_text(encoding="utf-8"), antes)
        # As saídas da primeira rodada foram guardadas, não sobrescritas.
        anteriores = list(Path(self.gt, "saidas").glob("atualizacao-anterior-*"))
        self.assertEqual(len(anteriores), 1)
        self.assertTrue((anteriores[0] / "RESULTADO.txt").is_file())

    def nada_mudou(self, r, frase):
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn(frase, r.stderr)
        self.assertFalse(os.path.exists(self.gt))
        self.assertFalse(os.path.exists(os.path.join(self.base, "argumentos")))

    def test_modo_desconhecido(self):
        self.instalar_falso(modo="")
        self.nada_mudou(self.rodar(), "ERRO: não consegui ler o modo do Guardião (o comando 'guardiao status' "
                                      "não respondeu). Nada foi mudado.")

    def test_config_recusado_pela_versao_nova(self):
        self.instalar_falso()
        Path(self.raiz, "etc/guardiao/config.json").write_text('{"modo": "x", "web": {"y": 1}}\n', encoding="utf-8")
        r = self.rodar()
        self.nada_mudou(r, "ERRO: o config atual não passa na conferência da versão nova (modo: chave desconhecida; "
                           "web.y: chave desconhecida). Nada foi mudado.")
        self.assertNotIn('"x"', r.stderr)

    def test_porta_do_painel_ocupada(self):
        import socket
        if not shutil.which("ss"):
            self.skipTest("sem ss")
        s = socket.socket()
        self.addCleanup(s.close)
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        porta = s.getsockname()[1]
        self.instalar_falso()
        Path(self.raiz, "etc/guardiao/config.json").write_text(f'{{"painel": {{"porta": {porta}}}}}\n', encoding="utf-8")
        r = self.rodar()
        self.nada_mudou(r, f"ERRO: a porta {porta} já está em uso por outro programa (")
        self.assertIn("O painel não cabe nela. Rode de novo com --sem-painel e relate.", r.stderr)
        r2 = self.rodar("--sem-painel")
        self.assertIn("Código do instalador: 0", r2.stdout)

    def test_pouco_espaco(self):
        self.instalar_falso()
        r = self.rodar(GT_LIVRE_MB="400")
        self.nada_mudou(r, "pouco espaço livre para a cópia em ")
        self.assertRegex(r.stderr, r"há 400 MB, precisa de mais de 50[0-9] MB\. Nada foi mudado\.")
        self.nada_mudou(self.rodar(GT_LIVRE_MB="200"), "pouco espaço livre em ")

    def test_tar_que_falha_apaga_o_parcial(self):
        self.instalar_falso()
        tar = os.path.join(self.base, "tar-falso")
        Path(tar).write_text('#!/usr/bin/env bash\n[ "$1" = -czf ] && echo metade > "$2"\nexit 1\n', encoding="utf-8")
        os.chmod(tar, 0o755)
        r = self.rodar(GT_TAR=tar)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("Apaguei o arquivo pela metade", r.stderr)
        copia = Path(self.gt, "copia-antes-da-atualizacao")
        self.assertFalse((copia / "dados.tar.gz").exists())
        self.assertFalse((copia / "versao.txt").exists())
        self.assertFalse(os.path.exists(os.path.join(self.base, "argumentos")))
        # A próxima rodada refaz a cópia.
        self.rodar()
        self.assertTrue((copia / "versao.txt").is_file())

    def test_rodada_interrompida_roda_de_novo(self):
        self.instalar_falso()
        self.rodar()
        os.remove(os.path.join(self.base, "argumentos"))
        Path(self.gt, "saidas", "atualizacao", "EM-ANDAMENTO").write_text("", encoding="utf-8")
        r = self.rodar()
        self.assertIn("A rodada anterior não terminou. Rodando o instalador de novo.", r.stdout)
        self.assertNotIn("Nada a fazer", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.base, "argumentos")))
        self.assertFalse(Path(self.gt, "saidas", "atualizacao", "EM-ANDAMENTO").exists())
        # Sem instalador-codigo.txt igual a 0 também conta como interrompida.
        os.remove(os.path.join(self.base, "argumentos"))
        Path(self.gt, "saidas", "atualizacao", "instalador-codigo.txt").write_text("1\n", encoding="utf-8")
        self.assertIn("A rodada anterior não terminou.", self.rodar().stdout)
        # Rodada completa: nada a fazer.
        os.remove(os.path.join(self.base, "argumentos"))
        self.assertIn("Nada a fazer.", self.rodar().stdout)
        self.assertFalse(os.path.exists(os.path.join(self.base, "argumentos")))

    def test_painel_nao_ligado_no_config(self):
        self.instalar_falso()
        r = self.rodar(liga_painel=False)
        self.assertIn("Config: ATENÇÃO, o painel não foi ligado no config (veja instalador.txt)", r.stdout)
        self.assertEqual(r.returncode, 1)

    def test_avisos_do_instalador(self):
        self.instalar_falso()
        r = self.rodar("--sem-painel", extra_instalador='echo "AVISO: um"\necho "AVISO: dois"\n')
        destino = Path(self.gt, "saidas", "atualizacao")
        self.assertIn(f"Avisos do instalador: ATENÇÃO, 2 (veja {destino}/instalador.txt)", r.stdout)
        self.assertIn("AVISO: dois", r.stdout)
        self.assertEqual(r.returncode, 1)

    def test_linha_de_base_que_falha(self):
        self.instalar_falso()
        os.remove(os.path.join(self.base, "base"))
        r = self.rodar("--sem-painel")
        destino = Path(self.gt, "saidas", "atualizacao")
        self.assertIn(f"Linha de base: não consegui comparar (veja {destino}/depois-base.txt)", r.stdout)

    def test_sem_painel(self):
        self.instalar_falso()
        r = self.rodar("--sem-painel")
        self.assertEqual(Path(self.base, "argumentos").read_text(encoding="utf-8"), "--sem-kit\n")
        self.assertIn("Painel: não instalado (--sem-painel)", r.stdout)
        self.assertIn("Config: igual", r.stdout)

    def test_duas_rodadas_ao_mesmo_tempo(self):
        import fcntl
        self.instalar_falso()
        with open(PASTA / "8-atualizar.sh", encoding="utf-8") as trava:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = self.rodar()
        self.nada_mudou(r, "ERRO: outra rodada do 8-atualizar.sh ainda está rodando. Espere ela terminar.")
        # Solta a trava: a rodada seguinte anda.
        self.assertIn("Código do instalador: 0", self.rodar().stdout)

    def test_pasta_anterior_nao_colide(self):
        self.instalar_falso()
        self.rodar("--sem-painel")
        saidas = Path(self.gt, "saidas")
        carimbo = subprocess.run(["date", "+%Y%m%d-%H%M%S"], capture_output=True, text=True).stdout.strip()
        # Ocupa os nomes dos próximos 30 segundos: a cópia tem de ganhar um sufixo.
        for segundos in range(31):
            nome = subprocess.run(["date", "-d", f"+{segundos} seconds", "+%Y%m%d-%H%M%S"],
                                  capture_output=True, text=True).stdout.strip()
            (saidas / f"atualizacao-anterior-{nome}").mkdir(exist_ok=True)
            (saidas / f"atualizacao-anterior-{nome}" / "de-antes").write_text("x", encoding="utf-8")
        self.assertTrue(carimbo)
        r = self.rodar("--sem-painel", "--de-novo")
        self.assertIn("Código do instalador: 0", r.stdout)
        movida = re.search(r"Saídas da rodada anterior movidas para (\S+)", r.stdout).group(1)
        self.assertRegex(movida, r"atualizacao-anterior-\d{8}-\d{6}-\d+$")
        self.assertTrue(Path(movida, "RESULTADO.txt").is_file())
        for pasta in saidas.glob("atualizacao-anterior-*"):
            if pasta != Path(movida):
                self.assertEqual([p.name for p in pasta.iterdir()], ["de-antes"])

    def test_instalador_que_falha(self):
        self.instalar_falso()
        r = self.rodar(codigo_instalador=1)
        self.assertIn("Código do instalador: 1", r.stdout)
        self.assertEqual(r.returncode, 1)


class TestConferirAtualizacao(unittest.TestCase):
    """8b-conferir-atualizacao.sh com um Guardião substituto."""
    REAL = True

    def setUp(self):
        if os.geteuid() != 0:
            self.skipTest("o 8b exige root")
        self.base = tempfile.mkdtemp(prefix="guardiao-tvps-")
        self.addCleanup(shutil.rmtree, self.base, True)

    def rodar(self, eventos: str, base: str = "um\ndois\n", raiz: str = "") -> str:
        Path(self.base, "eventos").write_text(eventos, encoding="utf-8")
        Path(self.base, "base").write_text(base, encoding="utf-8")
        guardiao = os.path.join(self.base, "guardiao-falso")
        Path(guardiao).write_text(
            "#!/usr/bin/env bash\n"
            f'case "$1" in eventos) cat "{self.base}/eventos" ;; linha-de-base) cat "{self.base}/base" ;; '
            "checklist) exit 1 ;; esac\nexit 0\n", encoding="utf-8")
        os.chmod(guardiao, 0o755)
        amb = ambiente(os.path.join(self.base, "gt"))
        amb.update(GT_GUARDIAO=guardiao, GT_CONFIG=os.path.join(self.base, "nao-existe.json"),
                   GT_RAIZ=raiz or os.path.join(self.base, "raiz"))
        r = subprocess.run(["bash", str(PASTA / "8b-conferir-atualizacao.sh")], capture_output=True, text=True,
                           timeout=300, env=amb, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def test_resumo(self):
        saida = self.rodar("x DIN-05 a\ny DIA-01 b\nz DPE-02 c\n")
        self.assertIn("U-06: não consegui ler as verificações IA (veja U-06.txt)", saida)
        self.assertIn("U-11: 2 linha(s) de diferença", saida)
        self.assertIn("U-12: 2 linha(s) com alertas esperados (veja U-12.txt)", saida)
        self.assertRegex(saida, r"U-02: guardiao\.service: [^;]+; guardiao-painel\.service: [^;]+; guardiao-noturno")
        self.assertNotIn(": , ", saida)
        self.assertIn("U-12: nenhum (código 0)", self.rodar("x DIA-01 b\n"))
        self.assertRegex(saida, r"U-13: (não achei escuta na porta 11434|.+:11434 \((só local|rede interna|aberto)\))")
        self.assertIn("U-14: sem ajuste só local (código 0)", saida)

    def test_nada_mudou_e_ajuste_do_ollama(self):
        raiz = os.path.join(self.base, "raiz")
        pasta = Path(raiz, "etc/systemd/system/ollama.service.d")
        pasta.mkdir(parents=True)
        (pasta / "guardiao.conf").write_text("[Service]\n", encoding="utf-8")
        saida = self.rodar("", base="Nada mudou desde a linha de base aprovada.\n", raiz=raiz)
        self.assertIn("U-11: nada mudou (código 0)", saida)
        self.assertIn("U-14: sem ajuste só local (código 0)", saida)
        (pasta / "zz-guardiao-local.conf").write_text("[Service]\n", encoding="utf-8")
        saida = self.rodar("", base="Nada mudou desde a linha de base aprovada.\n", raiz=raiz)
        self.assertIn("U-14: ajuste só local gravado (código 0)", saida)

    def test_painel_nao_instalado_e_erro_do_cano(self):
        saida = self.rodar("")
        u02 = re.search(r"^U-02: (.*)$", saida, re.M).group(1)
        if "guardiao-painel.service: não instalado" in u02:
            self.assertIn("U-03: painel não instalado (código ", saida)
            self.assertIn("U-04: painel não instalado (código ", saida)
        # find de uma pasta que não existe: o código do find aparece, não o do sort.
        if not Path("/run/guardiao-painel/saida").exists():
            self.assertNotRegex(saida, r"U-04: .*\(código 0\)")


class TestOllamaLocal(unittest.TestCase):
    """8c-ollama-local.sh com GT_RAIZ e GT_BIN (systemctl, ss, journalctl e docker falsos)."""
    REAL = True

    def setUp(self):
        if os.geteuid() != 0:
            self.skipTest("o 8c exige root")
        import http.server
        import threading
        self.base = tempfile.mkdtemp(prefix="guardiao-tvps-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.raiz = os.path.join(self.base, "raiz")
        self.gt = os.path.join(self.base, "gt")
        self.bin = os.path.join(self.base, "bin")
        os.makedirs(self.bin)
        os.makedirs(os.path.join(self.raiz, "etc/guardiao"))

        class Versao(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if self.path == "/api/version" else 404)
                self.end_headers()
                self.wfile.write(b'{"version": "0.0.0"}')

            def log_message(self, *args):
                pass

        self.http = http.server.HTTPServer(("127.0.0.1", 0), Versao)
        self.porta = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        Path(self.raiz, "etc/guardiao/config.json").write_text(
            f'{{"ollama": {{"url": "http://127.0.0.1:{self.porta}"}}}}\n', encoding="utf-8")
        b = self.base
        falsos = {
            "systemctl": f'echo "$*" >> "{b}/chamadas"\n'
                         f'case "$1" in\n'
                         f'  list-unit-files) [ -e "{b}/servico" ] && echo "ollama.service enabled enabled" ;;\n'
                         f'  cat) cat "{b}/unidade" ;;\n'
                         f'  restart) touch "{b}/reiniciado" ;;\n'
                         f'esac\nexit 0\n',
            "ss": f'if [ -e "{b}/reiniciado" ]; then cat "{b}/ss-depois"; else cat "{b}/ss-antes"; fi\n',
            "journalctl": f'echo "$*" > "{b}/journalctl-argumentos"\ncat "{b}/registro"\n',
            "docker": 'case "$1" in\n  ps) echo abc ;;\n'
                      '  inspect) echo \'[{"Name": "/n8n", "Config": {"Env": ["OLLAMA_URL=http://x:11434"]}, '
                      '"NetworkSettings": {"Networks": {"rede": {"IPAddress": "172.18.0.5"}}}}]\' ;;\nesac\n',
        }
        for nome, corpo in falsos.items():
            caminho = os.path.join(self.bin, nome)
            Path(caminho).write_text("#!/usr/bin/env bash\n" + corpo, encoding="utf-8")
            os.chmod(caminho, 0o755)
        Path(b, "servico").write_text("", encoding="utf-8")
        Path(b, "ss-antes").write_text(f"LISTEN 0 4096 0.0.0.0:{self.porta} 0.0.0.0:*\n", encoding="utf-8")
        Path(b, "ss-depois").write_text(f"LISTEN 0 4096 127.0.0.1:{self.porta} 0.0.0.0:*\n", encoding="utf-8")
        Path(b, "unidade").write_text(
            "# /etc/systemd/system/ollama.service\n[Service]\nEnvironment=\"PATH=/usr/bin\"\n"
            "# /etc/systemd/system/ollama.service.d/override.conf\n[Service]\n"
            f'Environment="OLLAMA_HOST=0.0.0.0:{self.porta}" "SEGREDO=abc"\nEnvironment="SEGREDO=abc"\n',
            encoding="utf-8")
        Path(b, "registro").write_text(
            "[GIN] 2026/12/01 - 10:00:00 | 200 |  1.2s |       127.0.0.1 | POST     \"/api/generate\"\n"
            "[GIN] 2026/12/02 - 11:00:00 | 200 |  1.2s |       127.0.0.1 | POST     \"/api/generate\"\n"
            "[GIN] 2026/12/03 - 12:00:00 | 200 |  0.1s |      172.18.0.5 | POST     \"/api/chat\"\n"
            "[GIN] 2026/12/04 - 13:00:00 | 404 |  0.1s |         8.8.8.8 | GET      \"/api/tags?chave=abc\"\n"
            "time=2026-12-04 level=INFO msg=\"prompt SEGREDO=abc\"\n", encoding="utf-8")

    def rodar(self, *opcoes) -> subprocess.CompletedProcess:
        amb = ambiente(self.gt)
        amb.update(GT_BIN=self.bin, GT_RAIZ=self.raiz, GT_ESPERA="0")
        return subprocess.run(["bash", str(PASTA / "8c-ollama-local.sh"), *opcoes], capture_output=True,
                              text=True, timeout=180, env=amb, stdin=subprocess.DEVNULL)

    @property
    def ajuste(self) -> Path:
        return Path(self.raiz, "etc/systemd/system/ollama.service.d/zz-guardiao-local.conf")

    def esperado(self, porta) -> str:
        return ("# Guardião: o Ollama só atende dentro do próprio servidor (ninguém de fora alcança).\n"
                "# Gravado por teste-vps/8c-ollama-local.sh, com a confirmação do dono.\n"
                "# Para desfazer: sudo bash teste-vps/8c-ollama-local.sh --desfazer --confirmar\n"
                "[Service]\n"
                f'Environment="OLLAMA_HOST=127.0.0.1:{porta}"\n')

    def saidas(self) -> Path:
        pastas = sorted(Path(self.gt, "saidas").glob("ollama-local-*"))
        self.assertTrue(pastas)
        return pastas[-1]

    def chamadas(self) -> list:
        caminho = Path(self.base, "chamadas")
        return caminho.read_text(encoding="utf-8").splitlines() if caminho.exists() else []

    def test_sem_servico(self):
        os.remove(os.path.join(self.base, "servico"))
        for opcoes in ((), ("--confirmar",)):
            r = self.rodar(*opcoes)
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            self.assertIn("Serviço ollama.service: NÃO existe", r.stdout)
            self.assertIn("O Ollama não roda como serviço do sistema neste servidor (pode estar em contêiner ou "
                          "instalado de outro jeito). Este script não muda isso. Nada foi mudado: relate.", r.stdout)
            self.assertFalse(Path(self.raiz, "etc/systemd").exists())
            self.assertNotIn("restart ollama.service", self.chamadas())

    def test_sem_confirmar(self):
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(self.ajuste.exists())
        self.assertNotIn("restart ollama.service", self.chamadas())
        for frase in ("Serviço ollama.service: existe", f"Ollama escuta em: 0.0.0.0:{self.porta} (aberto)",
                      "Ajustes já existentes: nenhum", "Contêineres que citam o Ollama: 1 (veja ",
                      "Quem usou nos últimos 7 dias: o próprio servidor: sim; contêineres: 1; rede interna: 0; "
                      "DE FORA DO SERVIDOR: 1 (veja ",
                      f"- O Ollama só atende dentro do próprio servidor (127.0.0.1:{self.porta}). Ninguém de fora alcança.",
                      "- Programas dentro de contêiner deixam de alcançar o Ollama (a não ser contêiner que usa a rede "
                      "do próprio servidor).",
                      "- O Ollama reinicia: fica alguns segundos fora do ar.",
                      "Nada foi mudado. Para aplicar: sudo bash teste-vps/8c-ollama-local.sh --confirmar"):
            self.assertIn(frase, r.stdout)
        self.assertEqual(Path(self.base, "journalctl-argumentos").read_text(encoding="utf-8"),
                         "-u ollama.service --since -7d --no-pager -o cat\n")

    def test_aplicar(self):
        r = self.rodar("--confirmar")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ajuste.read_text(encoding="utf-8"), self.esperado(self.porta))
        self.assertNotEqual(self.porta, 11434)
        for proibido in ("CPUQuota", "NUM_PARALLEL", "MAX_LOADED", "NO_CLOUD"):
            self.assertNotIn(proibido, self.ajuste.read_text(encoding="utf-8"))
        self.assertEqual(stat.S_IMODE(self.ajuste.stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(self.ajuste.parent.stat().st_mode), 0o755)
        chamadas = self.chamadas()
        self.assertLess(chamadas.index("daemon-reload"), chamadas.index("restart ollama.service"))
        pasta = self.saidas()
        linhas = (pasta / "RESULTADO.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(linhas, [
            f"Ollama antes: aberto (0.0.0.0:{self.porta})",
            f"Ollama depois: só local (127.0.0.1:{self.porta})",
            "Ollama responde em 127.0.0.1: sim",
            f"Ajuste gravado em: {self.ajuste}",
            "Para desfazer: sudo bash teste-vps/8c-ollama-local.sh --desfazer --confirmar",
            f"Saídas em: {pasta}"])
        # De novo: já gravado e já só local, sem reiniciar.
        os.remove(os.path.join(self.base, "chamadas"))
        r2 = self.rodar("--confirmar")
        self.assertIn("O ajuste já estava gravado.", r2.stdout)
        self.assertNotIn("restart ollama.service", self.chamadas())
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)

    def test_outro_ajuste_manda_mais(self):
        Path(self.base, "ss-depois").write_text(f"LISTEN 0 4096 0.0.0.0:{self.porta} 0.0.0.0:*\n", encoding="utf-8")
        r = self.rodar("--confirmar")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"Ollama depois: ATENÇÃO, continua escutando em 0.0.0.0:{self.porta}. Outro ajuste manda "
                      f"mais que o do Guardião (veja {self.saidas()}/ajustes.txt)", r.stdout)
        self.assertIn("Para voltar ao que era: sudo bash teste-vps/8c-ollama-local.sh --desfazer --confirmar", r.stdout)
        self.assertTrue(self.ajuste.exists())

    def test_override_antes_nao_impede(self):
        pasta = self.ajuste.parent
        pasta.mkdir(parents=True)
        (pasta / "override.conf").write_text('[Service]\nEnvironment="OLLAMA_HOST=0.0.0.0:11434"\n', encoding="utf-8")
        r = self.rodar("--confirmar")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Ajustes já existentes: override.conf", r.stdout)
        self.assertIn(f"Ollama depois: só local (127.0.0.1:{self.porta})", r.stdout)
        self.assertEqual(self.ajuste.read_text(encoding="utf-8"), self.esperado(self.porta))

    def test_ajuste_depois_do_nosso_impede(self):
        pasta = self.ajuste.parent
        pasta.mkdir(parents=True)
        (pasta / "zzz-outro.conf").write_text('[Service]\nEnvironment="OLLAMA_HOST=0.0.0.0:11434"\n', encoding="utf-8")
        r = self.rodar("--confirmar")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("ATENÇÃO: o ajuste zzz-outro.conf manda mais que o do Guardião e deixaria o Ollama como está. "
                      "Nada foi mudado: relate.", r.stdout)
        self.assertFalse(self.ajuste.exists())
        self.assertNotIn("daemon-reload", self.chamadas())
        self.assertNotIn("restart ollama.service", self.chamadas())

    def test_ajuste_completo_ja_gravado(self):
        pasta = self.ajuste.parent
        pasta.mkdir(parents=True)
        completo = pasta / "guardiao.conf"
        completo.write_bytes(Path(RAIZ, "instalacao/ollama-guardiao.conf").read_bytes())
        r = self.rodar("--confirmar")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Ajuste completo do instalador: já gravado", r.stdout)
        r = self.rodar("--desfazer", "--confirmar")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(self.ajuste.exists())
        self.assertTrue(completo.exists())

    def test_porta_do_config(self):
        Path(self.raiz, "etc/guardiao/config.json").write_text('{"ollama": {"url": "http://127.0.0.1:12345"}}\n',
                                                               encoding="utf-8")
        self.rodar("--confirmar")
        self.assertEqual(self.ajuste.read_text(encoding="utf-8"), self.esperado(12345))

    def test_desfazer_apaga_so_o_do_guardiao(self):
        self.ajuste.parent.mkdir(parents=True)
        vizinho = self.ajuste.parent / "override.conf"
        vizinho.write_text("[Service]\n", encoding="utf-8")
        completo = self.ajuste.parent / "guardiao.conf"
        completo.write_text("[Service]\n", encoding="utf-8")
        self.ajuste.write_text("x\n", encoding="utf-8")
        r = self.rodar("--desfazer")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.ajuste.exists())
        self.assertIn("Nada foi mudado. Para desfazer: sudo bash teste-vps/8c-ollama-local.sh --desfazer --confirmar",
                      r.stdout)
        r = self.rodar("--desfazer", "--confirmar")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(self.ajuste.exists())
        self.assertEqual(vizinho.read_text(encoding="utf-8"), "[Service]\n")
        self.assertEqual(completo.read_text(encoding="utf-8"), "[Service]\n")
        self.assertIn(f"Ollama agora escuta em: 127.0.0.1:{self.porta} (só local)", r.stdout)
        self.assertIn("Ajuste do Guardião removido.", r.stdout)
        chamadas = self.chamadas()
        self.assertLess(chamadas.index("daemon-reload"), chamadas.index("restart ollama.service"))
        r = self.rodar("--desfazer", "--confirmar")
        self.assertIn("Não há ajuste do Guardião para desfazer.", r.stdout)
        self.assertEqual(r.returncode, 0)

    def test_quem_usou_e_nada_de_segredo(self):
        self.rodar("--confirmar")
        pasta = self.saidas()
        tabela = (pasta / "quem-usou.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(tabela, [
            "origem | pedidos | último pedido | caminho mais pedido",
            "o próprio servidor | 2 pedido(s) | último em 2026/12/02 11:00:00 | mais pedido: /api/generate",
            "contêiner n8n | 1 pedido(s) | último em 2026/12/03 12:00:00 | mais pedido: /api/chat",
            "DE FORA DO SERVIDOR (8.8.8.8) | 1 pedido(s) | último em 2026/12/04 13:00:00 | mais pedido: /api/tags"])
        ajustes = (pasta / "ajustes.txt").read_text(encoding="utf-8")
        self.assertIn(f"OLLAMA_HOST=0.0.0.0:{self.porta}", ajustes)
        for arquivo in Path(self.gt).rglob("*"):
            if arquivo.is_file():
                texto = arquivo.read_text(encoding="utf-8", errors="replace")
                self.assertNotIn("SEGREDO", texto, arquivo)
                self.assertNotIn("abc", texto, arquivo)
                self.assertNotIn("PATH=/usr/bin", texto, arquivo)
        # O 9-empacotar.sh leva as saídas do 8c e não acusa segredo nelas.
        os.makedirs(os.path.join(self.gt, "saidas", "conferir-20260101-000000"))
        r = subprocess.run(["bash", str(PASTA / "9-empacotar.sh")], capture_output=True, text=True,
                           timeout=120, env=ambiente(self.gt), stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Nenhum possível segredo encontrado.", r.stdout)
        pacote = re.search(r"^Resultado: (\S+)$", r.stdout, re.M).group(1)
        nomes = subprocess.run(["tar", "-tzf", pacote], capture_output=True, text=True).stdout
        self.assertIn(f"saidas/{pasta.name}/quem-usou.txt", nomes)
        Path(self.base, "registro").write_text("nada aqui\n", encoding="utf-8")
        r = self.rodar()
        self.assertIn("Isso não prova que ninguém usa o Ollama: confira com o dono.", r.stdout)
        self.assertEqual((self.saidas() / "quem-usou.txt").read_text(encoding="utf-8"),
                         "o registro do Ollama não tem pedidos nos últimos 7 dias (ou não guarda esse tipo de linha). "
                         "Isso não prova que ninguém usa o Ollama: confira com o dono.\n")


class TestRegrasDosScripts(unittest.TestCase):
    def test_todo_script_do_roteiro_existe(self):
        citados = sorted(set(re.findall(r"teste-vps/([A-Za-z0-9_.-]+\.sh)", ROTEIRO.read_text(encoding="utf-8"))))
        self.assertTrue(citados)
        for nome in citados:
            caminho = PASTA / nome
            self.assertTrue(caminho.is_file(), nome)
            self.assertTrue(os.access(caminho, os.X_OK), f"{nome} não é executável")

    def test_todos_carregam_o_comum(self):
        for s in numerados():
            linhas = s.read_text(encoding="utf-8").splitlines()
            self.assertTrue(any(l.lstrip().startswith("source") and "comum.sh" in l for l in linhas), s.name)

    def test_nada_perigoso(self):
        for s in scripts():
            for n, linha in linhas_limpas(s):
                for termo in PERIGOSOS:
                    # Palavra inteira: "parar_processo" (função do script 7) não é "guardiao parar".
                    padrao = r"(?<![\w-])" + re.escape(termo.strip()) + r"(?![\w-])"
                    self.assertIsNone(re.search(padrao, linha), f"{s.name}:{n}: {termo!r}")

    def test_nao_le_segredos(self):
        leitores = re.compile(r"\b(cat|head|tail|less|cp|grep)\b")
        for s in scripts():
            for n, linha in linhas_limpas(s):
                if "/etc/guardiao/segredos" in linha:
                    self.assertIsNone(leitores.search(linha), f"{s.name}:{n}")

    def test_so_o_script_7_mata_e_so_por_pid(self):
        comando_kill = re.compile(r"(?<![\w./-])kill\b(?![.-])")
        for s in scripts():
            originais = s.read_text(encoding="utf-8").splitlines()
            for n, linha in linhas_limpas(s):
                if comando_kill.search(linha):
                    self.assertEqual(s.name, "7-ataques-de-mentira.sh", f"{s.name}:{n}")
                    self.assertRegex(originais[n - 1], r"\bkill\s+(-0\s+|-9\s+)?\"?\$", f"{s.name}:{n}")

    def test_ensaio_espera_o_servico(self):
        texto = (PASTA / "6-ensaio.sh").read_text(encoding="utf-8")
        self.assertIn("pedido registrado", texto)
        self.assertIn("diario-novas.txt", texto)
        linhas = texto.splitlines()

        def primeira(trecho: str) -> int:
            achadas = [n for n, l in enumerate(linhas) if trecho in l]
            self.assertTrue(achadas, trecho)
            return achadas[0]

        foto = primeira('foto_firewall "$DESTINO/depois"')
        self.assertGreater(foto, primeira('ensaio --confirmar < /dev/null'))
        self.assertGreater(foto, primeira('while :; do'))


if __name__ == "__main__":
    unittest.main()
