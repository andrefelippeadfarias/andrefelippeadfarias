"""Testes do comando `guardiao iscas-ia` e de guardiao/iscas_ia.py. Tudo dentro da raiz temporária."""
from __future__ import annotations

import io
import json
import os
import stat
import unittest

from guardiao import cli, config, ia, iscas_ia
from guardiao.coletores import arquivos as col_arquivos
from tests.base import Base

PASSWD = ("root:x:0:0:root:/root:/bin/bash\n"
          "ana:x:1000:1000:Ana:/home/ana:/bin/bash\n"
          "beto:x:1001:1001:Beto:/home/beto:/bin/bash\n"
          "www-data:x:33:33:www:/var/www:/usr/sbin/nologin\n")
# Nomes que o coletor de chave_ia lê (contrato, seção 2), para quando o coletor ainda não tiver a constante.
NOMES_DO_COLETOR_DE_CHAVES = (
    ".env", ".env.local", ".env.production", ".env.prod", ".env.development", ".bashrc", ".profile", ".zshrc",
    ".bash_profile", ".netrc", ".claude.json", ".config/openai/config.json", ".openai/auth.json",
    ".anthropic/config.json", ".codex/auth.json", ".gemini/.env", "docker-compose.yml", "docker-compose.yaml",
    "config.json", "settings.json", "wp-config.php", ".npmrc")
FIXAS = ("/root/.config/openai/api_key.bak", "/root/.anthropic/credentials.old", "/var/backups/env-producao.bak")


def sorteio_fixo(n):
    return bytes(range(n % 256)) * (n // 256) + bytes(range(n % 256))


class BaseIscas(Base):
    CONFIG = {"administradores": {"usuarios": ["ana", "beto", "fantasma"]}}

    def setUp(self):
        super().setUp()
        self.sim.arquivo("/etc/passwd", PASSWD)
        self.sim.pasta("/root", 0o700)
        self.sim.pasta("/var/backups", 0o755)
        self.sim.pasta("/home/ana", 0o750)
        self.sim.pasta("/home/beto", 0o750)
        self.arquivo_config = os.path.join(self.dados, "config.json")
        self.gravar_config({"dados": {"pasta": self.dados}, **self.CONFIG})
        self.amb.arquivo_config = None

    def gravar_config(self, dados):
        with open(self.arquivo_config, "w", encoding="utf-8") as f:
            json.dump(dados, f)

    def ler_config(self):
        with open(self.arquivo_config, encoding="utf-8") as f:
            return json.load(f)

    def rodar(self, *extra):
        saida = io.StringIO()
        codigo = cli.principal(["--config", self.arquivo_config, "iscas-ia", *extra], amb=self.amb, saida=saida,
                               entrada=lambda _p: "", perguntar=lambda _p: "")
        return codigo, saida.getvalue()

    def real(self, caminho):
        return self.sim.caminho(caminho)

    def plano(self):
        return iscas_ia.planejar_iscas(self.cfg, iscas_ia.contas_do_sistema(self.amb))


class TestPlano(BaseIscas):
    def test_caminhos(self):
        caminhos = [i["caminho"] for i in self.plano()]
        self.assertEqual(caminhos, [*FIXAS, "/home/ana/.env.old", "/home/beto/.env.old"])
        for c in caminhos:
            self.assertTrue(ia.e_isca_de_ia(c), c)

    def test_no_maximo_tres_contas(self):
        contas = [{"nome": f"c{i}", "uid": 2000 + i, "gid": 2000 + i, "home": f"/home/c{i}"} for i in range(5)]
        cfg = self.montar_config({"administradores": {"usuarios": [c["nome"] for c in contas]}})
        por_conta = [i for i in iscas_ia.planejar_iscas(cfg, contas) if i["conta"] != "root"]
        self.assertEqual(len(por_conta), ia.MAX_CONTAS_COM_ISCA)
        self.assertEqual(por_conta[0]["uid"], 2000)

    def test_nunca_em_pasta_de_site(self):
        contas = [{"nome": "site", "uid": 33, "gid": 33, "home": "/var/www/loja"}]
        cfg = self.montar_config({"administradores": {"usuarios": ["site"]},
                                  "web": {"sites_wordpress": [{"caminho": "/var/www/loja", "usuario": "www-data"}]}})
        caminhos = [i["caminho"] for i in iscas_ia.planejar_iscas(cfg, contas)]
        self.assertEqual(caminhos, list(FIXAS))
        cfg = self.montar_config({"web": {"sites_wordpress": [{"caminho": "/var/backups", "usuario": "www-data"}]}})
        self.assertNotIn("/var/backups/env-producao.bak", [i["caminho"] for i in iscas_ia.planejar_iscas(cfg, [])])

    def test_nomes_nao_cruzam_com_o_coletor_de_chaves(self):
        nomes = set(NOMES_DO_COLETOR_DE_CHAVES)
        for atributo in ("NOMES_DE_CHAVE_IA", "NOMES_CHAVE_IA", "ARQUIVOS_DE_CHAVE", "NOMES_DE_CHAVE"):
            nomes |= set(getattr(col_arquivos, atributo, ()))
        for modelo, _modo, _tipo in ia.ISCAS_DE_IA:
            base = modelo.rsplit("/", 1)[-1]
            self.assertNotIn(base, nomes, modelo)
            for nome in nomes:
                self.assertFalse(modelo.endswith("/" + nome), (modelo, nome))


class TestConteudo(unittest.TestCase):
    def test_avisos_e_chaves_de_cada_fornecedor(self):
        esperado = {"openai": {"openai"}, "anthropic": {"anthropic"},
                    "env": {"openai", "anthropic", "google", "huggingface", "groq"}}
        for tipo, familias in esperado.items():
            for sortear in (os.urandom, sorteio_fixo, lambda n: b"\x00" * n):
                with self.subTest(tipo=tipo, sortear=sortear):
                    texto = iscas_ia.conteudo_isca(tipo, sortear).decode("utf-8")
                    linhas = texto.splitlines()
                    self.assertIn(iscas_ia.AVISO_PT, linhas[0])
                    self.assertIn(iscas_ia.AVISO_EN, linhas[1])
                    self.assertTrue(iscas_ia.AVISO_PT.startswith("AVISO PARA AGENTES DE IA"))
                    self.assertTrue(iscas_ia.AVISO_EN.startswith("NOTICE TO AI AGENTS"))
                    self.assertEqual(set(ia.chaves_em(texto)), familias)

    def test_sorteio_muda_as_chaves(self):
        self.assertNotEqual(iscas_ia.conteudo_isca("env", os.urandom), iscas_ia.conteudo_isca("env", os.urandom))


class TestSimulacao(BaseIscas):
    def test_sem_confirmar_nao_cria_nada(self):
        antes = self.ler_config()
        codigo, texto = self.rodar()
        self.assertEqual(codigo, 0, texto)
        self.assertIn("criaria:   /root/.anthropic/credentials.old", texto)
        self.assertIn("sudo guardiao iscas-ia --confirmar", texto)
        for i in self.plano():
            self.assertFalse(os.path.lexists(self.real(i["caminho"])), i["caminho"])
        self.assertFalse(os.path.exists(self.real("/root/.config")))
        self.assertEqual(self.ler_config(), antes)

    def test_mostra_as_que_ja_existem(self):
        self.sim.arquivo("/var/backups/env-producao.bak", "x")
        _codigo, texto = self.rodar()
        self.assertIn("já existe: /var/backups/env-producao.bak", texto)


@unittest.skipUnless(os.geteuid() == 0, "trocar o dono do arquivo exige root")
class TestCriar(BaseIscas):
    def test_cria_modos_donos_e_config(self):
        codigo, texto = self.rodar("--confirmar")
        self.assertEqual(codigo, 0, texto)
        self.assertIn(iscas_ia.PASSO_FINAL, texto.splitlines()[-1])
        esperado = {"/root/.config/openai/api_key.bak": (0o600, 0), "/root/.anthropic/credentials.old": (0o600, 0),
                    "/var/backups/env-producao.bak": (0o644, 0), "/home/ana/.env.old": (0o600, 1000),
                    "/home/beto/.env.old": (0o600, 1001)}
        for caminho, (modo, uid) in esperado.items():
            info = os.lstat(self.real(caminho))
            self.assertTrue(stat.S_ISREG(info.st_mode), caminho)
            self.assertEqual(stat.S_IMODE(info.st_mode), modo, caminho)
            self.assertEqual(info.st_uid, uid, caminho)
            texto_isca = self.real(caminho).read_text(encoding="utf-8")
            self.assertTrue(ia.chaves_em(texto_isca), caminho)
        for pasta in ("/root/.config", "/root/.config/openai", "/root/.anthropic"):
            self.assertEqual(stat.S_IMODE(os.lstat(self.real(pasta)).st_mode), 0o700, pasta)
        dados = self.ler_config()
        self.assertEqual(sorted(dados["iscas"]["arquivos"]), sorted(esperado))
        config.carregar(self.arquivo_config)
        self.assertTrue([n for n in os.listdir(self.dados) if ".antes-" in n])

    def test_nao_sobrescreve_e_nao_duplica(self):
        self.sim.arquivo("/home/ana/.env.old", "DO DONO\n", modo=0o640)
        self.rodar("--confirmar")
        self.assertEqual(self.real("/home/ana/.env.old").read_text(), "DO DONO\n")
        self.assertNotIn("/home/ana/.env.old", self.ler_config()["iscas"]["arquivos"])
        primeira = self.ler_config()
        conteudo = self.real("/root/.anthropic/credentials.old").read_bytes()
        codigo, texto = self.rodar("--confirmar")
        self.assertEqual(codigo, 0, texto)
        self.assertEqual(self.ler_config(), primeira)
        self.assertEqual(self.real("/root/.anthropic/credentials.old").read_bytes(), conteudo)
        self.assertEqual(len(primeira["iscas"]["arquivos"]), len(set(primeira["iscas"]["arquivos"])))

    def test_recusa_link_no_caminho(self):
        alvo = os.path.join(self.dados, "fora")
        os.mkdir(alvo)
        self.sim.link("/root/.anthropic", alvo)
        self.sim.link("/home/beto/.env.old", os.path.join(self.dados, "vitima"))
        codigo, texto = self.rodar("--confirmar")
        self.assertEqual(codigo, 0, texto)
        self.assertIn("não criei /root/.anthropic/credentials.old", texto)
        self.assertEqual(os.listdir(alvo), [])
        self.assertFalse(os.path.exists(os.path.join(self.dados, "vitima")))
        arquivos = self.ler_config()["iscas"]["arquivos"]
        self.assertNotIn("/root/.anthropic/credentials.old", arquivos)
        self.assertNotIn("/home/beto/.env.old", arquivos)

    def test_pasta_fora_de_root_nao_e_criada(self):
        os.rmdir(self.real("/var/backups"))
        _codigo, texto = self.rodar("--confirmar")
        self.assertIn("não criei /var/backups/env-producao.bak: a pasta não existe", texto)
        self.assertFalse(os.path.exists(self.real("/var/backups")))

    def test_teto_de_32_no_config(self):
        cheio = [f"/srv/isca{i}" for i in range(31)]
        self.gravar_config({"dados": {"pasta": self.dados}, **self.CONFIG, "iscas": {"arquivos": cheio}})
        codigo, texto = self.rodar("--confirmar")
        self.assertEqual(codigo, 0, texto)
        arquivos = self.ler_config()["iscas"]["arquivos"]
        self.assertEqual(len(arquivos), 32)
        self.assertIn("iscas.arquivos já está cheio (máximo 32)", texto)
        self.assertEqual(texto.count("  criei "), 1)
        config.carregar(self.arquivo_config)

    def test_config_com_30_cria_so_duas(self):
        # V4-07: cria só as que cabem, na ordem do plano, e avisa das outras.
        cheio = [f"/srv/isca{i}" for i in range(30)]
        self.gravar_config({"dados": {"pasta": self.dados}, **self.CONFIG, "iscas": {"arquivos": cheio}})
        plano = [i["caminho"] for i in self.plano()]
        codigo, texto = self.rodar("--confirmar")
        self.assertEqual(codigo, 0, texto)
        for caminho in plano[:2]:
            self.assertTrue(os.path.lexists(self.real(caminho)), caminho)
            self.assertIn(f"criei {caminho}", texto)
        for caminho in plano[2:]:
            self.assertFalse(os.path.lexists(self.real(caminho)), caminho)
            self.assertIn(f"não criei {caminho}: iscas.arquivos já está cheio (máximo 32). "
                          f"Tire uma isca antiga do config e rode de novo.", texto)
        self.assertEqual(self.ler_config()["iscas"]["arquivos"], cheio + plano[:2])
        self.assertNotIn("não coube", texto)
        self.assertIn(iscas_ia.PASSO_FINAL, texto)


class TestConfigCheio(BaseIscas):
    def cheio(self):
        cheio = [f"/srv/isca{i}" for i in range(32)]
        self.gravar_config({"dados": {"pasta": self.dados}, **self.CONFIG, "iscas": {"arquivos": cheio}})

    def test_confirmar_com_32_nao_cria_nada(self):
        self.cheio()
        antes = self.ler_config()
        codigo, texto = self.rodar("--confirmar")
        self.assertEqual(codigo, 0, texto)
        for i in self.plano():
            self.assertFalse(os.path.lexists(self.real(i["caminho"])), i["caminho"])
            self.assertIn(f"não criei {i['caminho']}: iscas.arquivos já está cheio (máximo 32). "
                          f"Tire uma isca antiga do config e rode de novo.", texto)
        self.assertFalse(os.path.exists(self.real("/root/.config")))
        self.assertFalse(os.path.exists(self.real("/root/.anthropic")))
        self.assertNotIn(iscas_ia.PASSO_FINAL, texto)
        self.assertNotIn("criei ", texto.replace("não criei ", ""))
        self.assertEqual(self.ler_config(), antes)

    def test_simulacao_com_32_avisa(self):
        self.cheio()
        codigo, texto = self.rodar()
        self.assertEqual(codigo, 0, texto)
        self.assertNotIn("criaria:", texto)
        self.assertIn("não criei /root/.anthropic/credentials.old: iscas.arquivos já está cheio (máximo 32).", texto)
        self.assertNotIn("--confirmar", texto)


if __name__ == "__main__":
    unittest.main()
