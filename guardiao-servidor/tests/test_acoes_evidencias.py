"""Coleta de evidências de processo, no sistema simulado."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import unittest
from unittest import mock

from guardiao import modelos, principal, tempo
from guardiao.acoes import evidencias
from tests.base import Base
from tests.test_acoes_processos import linha_stat

PID = 4242
BINARIO = b"\x7fELF" + b"\x00" * 100
SEGREDO = "S3nhaMuitoSecreta"
ENVIRON = "DB_PASSWORD=EnvSecretoXYZ"


class BaseEvidencias(Base):
    def setUp(self):
        super().setUp()
        self.montar()

    def montar(self, inicio=99, binario=BINARIO, fds=3):
        base = f"/proc/{PID}"
        self.sim.arquivo(f"{base}/stat", linha_stat(PID, inicio, "S", comm="kworker"))
        self.sim.arquivo(f"{base}/status", "Name:\tkworker\nUid:\t33\t33\t33\t33\n")
        self.sim.arquivo(f"{base}/cmdline", f"/tmp/.x/m\x00--senha={SEGREDO}\x00-o\x00pool:3333\x00".encode())
        self.sim.arquivo(f"{base}/environ", ENVIRON + "\x00")
        self.sim.arquivo(f"{base}/maps", "00400000-00452000 r-xp 00000000 08:02 173521 /tmp/.x/m\n")
        self.sim.arquivo("/proc/sys/kernel/random/boot_id", self.sim.boot_id + "\n")
        if binario is not None:
            self.sim.arquivo("/tmp/.x/m", binario, modo=0o755)
        self.sim.pasta("/tmp/.x")
        os.symlink(str(self.sim.caminho("/tmp/.x/m")), self.sim.caminho(f"{base}/exe"))  # o kernel segue o link de verdade
        self.sim.link(f"{base}/cwd", "/tmp/.x")
        for i in range(fds):
            self.sim.link(f"{base}/fd/{i}", "socket:[12345]" if i == 2 else "/dev/null")
        self.sim.programar("ss_conexoes",
                           '0 0 10.0.0.5:41234 203.0.113.7:3333 users:(("m",pid=4242,fd=2))\n'
                           '0 0 10.0.0.5:22 198.51.100.4:5555 users:(("sshd",pid=900,fd=4))\n')

    def acao(self, inicio=99, boot=None):
        return modelos.nova_acao("coletar_evidencias", {"pid": PID, "inicio": inicio,
                                                        "boot_id": boot or self.sim.boot_id},
                                 {}, "", "dono", tempo.iso(self.agora))

    def evidencia(self, acao):
        caminho = os.path.join(self.dados, "evidencias", f"{acao.id}.json")
        with open(caminho, encoding="utf-8") as f:
            return json.load(f), caminho

    def ultimo(self):
        return self.diario()[-1]


class TestColeta(BaseEvidencias):
    def test_coleta_completa_em_observar(self):
        self.assertEqual(principal.modo_efetivo(self.amb), "observar")
        acao = self.acao()
        with mock.patch.object(self.amb.leitor, "ler", wraps=self.amb.leitor.ler) as ler, \
                mock.patch.object(self.amb.leitor, "ler_texto", wraps=self.amb.leitor.ler_texto) as ler_texto:
            self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        lidos = [c.args[0] for c in ler.call_args_list + ler_texto.call_args_list]
        self.assertFalse(any("environ" in c for c in lidos))
        dados, caminho = self.evidencia(acao)
        with open(caminho, encoding="utf-8") as f:
            bruto = f.read()
        self.assertNotIn(SEGREDO, bruto)
        self.assertNotIn("EnvSecretoXYZ", bruto)
        self.assertIn("pool:3333", dados["cmdline"])
        self.assertEqual(dados["exe"], str(self.sim.caminho("/tmp/.x/m")))
        self.assertEqual(dados["cwd"], "/tmp/.x")
        self.assertEqual(dados["fd"]["alvos"]["2"], "socket:[12345]")
        self.assertFalse(dados["fd"]["cortado"])
        self.assertEqual(len(dados["conexoes"]), 1)
        self.assertIn("203.0.113.7", dados["conexoes"][0])
        self.assertIn("r-xp", dados["maps"])
        self.assertIn("Uid", dados["status"])
        self.assertEqual(dados["instante"], tempo.iso(self.agora))
        self.assertEqual(dados["erros"], {})
        sha = hashlib.sha256(BINARIO).hexdigest()
        self.assertEqual(dados["binario"], {"copiado": True, "sha256": sha, "tamanho": len(BINARIO), "nota": ""})
        binario = caminho[:-5] + ".bin"
        with open(binario, "rb") as f:
            self.assertEqual(f.read(), BINARIO)
        self.assertEqual(stat.S_IMODE(os.stat(caminho).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(binario).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(caminho)).st_mode), 0o700)
        r = self.ultimo()
        self.assertEqual(r["registro"], "feito")
        self.assertEqual(r["depois"], {"arquivo": caminho, "sha256": sha, "tamanho": len(BINARIO)})
        self.assertNotIn("pool:3333", str(self.diario()))
        self.assertNotIn("kworker", str(self.diario()))
        self.afirmar_zero_efeitos()
        self.assertEqual(evidencias.ACOES, {"coletar_evidencias": (evidencias.coletar, None)})

    def test_parado_so_registra_faria(self):
        self.amb.arquivo_parar.write_text("")
        self.assertEqual(evidencias.coletar(self.amb, self.acao()), "faria")
        self.assertFalse(os.path.exists(os.path.join(self.dados, "evidencias")))

    def test_contencao_ainda_coleta(self):
        principal.acionar_disjuntor(self.amb, "teste")
        self.assertEqual(evidencias.coletar(self.amb, self.acao()), "feito")

    def test_identidade_divergente(self):
        self.assertEqual(evidencias.coletar(self.amb, self.acao(inicio=98)), "divergente")
        self.assertEqual(evidencias.coletar(self.amb, self.acao(boot="11111111-2222-4333-8444-555555555555")),
                         "divergente")
        self.assertFalse(os.path.exists(os.path.join(self.dados, "evidencias")))

    def test_boot_id_da_fotografia_sem_hifens(self):
        # Regressão (dia simulado): o alvo vem da fotografia (sem hífens); o arquivo do kernel tem hífens.
        self.assertEqual(evidencias.coletar(self.amb, self.acao(boot=self.sim.boot_id.replace("-", ""))), "feito")
        self.assertEqual(evidencias.coletar(self.amb, self.acao(boot="1" * 32)), "divergente")

    def test_sem_boot_id_vale_o_inicio(self):
        self.sim.caminho("/proc/sys/kernel/random/boot_id").unlink()
        self.assertEqual(evidencias.coletar(self.amb, self.acao()), "feito")

    def test_processo_sumiu_ou_stat_ilegivel(self):
        self.sim.caminho(f"/proc/{PID}/stat").unlink()
        self.assertEqual(evidencias.coletar(self.amb, self.acao()), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "o processo não existe mais")
        self.sim.arquivo(f"/proc/{PID}/stat", "lixo")
        self.assertEqual(evidencias.coletar(self.amb, self.acao()), "falhou")

    def test_binario_grande_demais(self):
        self.sim.arquivo("/tmp/.x/m", b"\x00" * (20 * 1024 * 1024 + 1))
        acao = self.acao()
        self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        dados, caminho = self.evidencia(acao)
        self.assertEqual(dados["binario"]["nota"], "executável maior que 20 MiB")
        self.assertFalse(os.path.exists(caminho[:-5] + ".bin"))
        self.assertEqual(self.ultimo()["depois"]["sha256"], None)

    def test_binario_cresce_durante_a_leitura(self):
        acao = self.acao()
        with mock.patch.object(evidencias, "MAX_BINARIO", 10):
            self.sim.arquivo("/tmp/.x/m", b"x" * 11)
            self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        self.assertEqual(self.evidencia(acao)[0]["binario"]["nota"], "executável maior que 20 MiB")

    def test_binario_apagado_e_copiado(self):
        self.sim.caminho(f"/proc/{PID}/exe").unlink()
        apagado = self.sim.arquivo("/.exe/4242/m (deleted)", BINARIO)
        os.symlink(str(apagado), self.sim.caminho(f"/proc/{PID}/exe"))
        self.sim.caminho("/tmp/.x/m").unlink()
        acao = self.acao()
        self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        dados, caminho = self.evidencia(acao)
        self.assertTrue(dados["binario"]["copiado"])
        self.assertEqual(dados["binario"]["sha256"], hashlib.sha256(BINARIO).hexdigest())
        with open(caminho[:-5] + ".bin", "rb") as f:
            self.assertEqual(f.read(), BINARIO)

    def test_processo_trocou_durante_a_copia(self):
        self.sim.arquivo(f"/proc/{PID}/stat", linha_stat(PID, 99, "S", comm="kworker"))
        original = self.amb.leitor.ler_exe

        def troca(pid, inicio, n):
            self.sim.arquivo(f"/proc/{PID}/stat", linha_stat(PID, 100, "S", comm="kworker"))
            return original(pid, inicio, n)
        acao = self.acao()
        with mock.patch.object(self.amb.leitor, "ler_exe", side_effect=troca):
            self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        dados, caminho = self.evidencia(acao)
        self.assertEqual(dados["binario"]["nota"], "processo trocou durante a cópia")
        self.assertFalse(dados["binario"]["copiado"])
        self.assertFalse(os.path.exists(caminho[:-5] + ".bin"))

    def test_processo_sumiu_durante_a_copia(self):
        acao = self.acao()
        with mock.patch.object(self.amb.leitor, "ler_exe", side_effect=FileNotFoundError(2, "x")):
            self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        self.assertEqual(self.evidencia(acao)[0]["binario"]["nota"], "executável ilegível (FileNotFoundError)")

    def test_binario_ausente_ou_nao_regular(self):
        self.sim.caminho("/tmp/.x/m").unlink()
        acao = self.acao()
        self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        self.assertEqual(self.evidencia(acao)[0]["binario"]["nota"], "executável ilegível (FileNotFoundError)")
        self.sim.pasta("/tmp/.x/m")
        self.avancar(1)
        acao = self.acao()
        self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        self.assertEqual(self.evidencia(acao)[0]["binario"]["nota"], "executável não é arquivo regular")

    def test_exe_ilegivel(self):
        self.sim.caminho(f"/proc/{PID}/exe").unlink()
        self.sim.caminho(f"/proc/{PID}/fd/1").unlink()
        self.sim.arquivo(f"/proc/{PID}/fd/1", "não é link")
        self.sim.programar("ss_conexoes", codigo=1)
        acao = self.acao()
        self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        dados = self.evidencia(acao)[0]
        self.assertEqual(dados["binario"]["nota"], "executável ilegível")
        self.assertIn("exe", dados["erros"])
        self.assertIn("conexoes", dados["erros"])
        self.assertTrue(dados["fd"]["alvos"]["1"].startswith("<"))

    def test_muitos_descritores(self):
        self.sim.caminho(f"/proc/{PID}/fd").rename(self.sim.caminho("/fdvelho"))
        for i in range(70):
            self.sim.link(f"/proc/{PID}/fd/{i}", "/dev/null")
        acao = self.acao()
        self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        fd = self.evidencia(acao)[0]["fd"]
        self.assertTrue(fd["cortado"])
        self.assertEqual(len(fd["alvos"]), 64)

    def test_pasta_cheia(self):
        with mock.patch.object(evidencias, "MAX_PASTA", 0):
            acao = self.acao()
            self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        self.assertEqual(self.evidencia(acao)[0]["binario"]["nota"], "pasta de evidências cheia (500 MiB)")

    def test_arquivo_de_evidencia_ja_existe(self):
        acao = self.acao()
        self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        self.assertEqual(evidencias.coletar(self.amb, acao), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "arquivo de evidência já existe")

    def test_bin_ja_existe(self):
        acao = self.acao()
        os.makedirs(os.path.join(self.dados, "evidencias"))
        open(os.path.join(self.dados, "evidencias", f"{acao.id}.bin"), "wb").close()
        self.assertEqual(evidencias.coletar(self.amb, acao), "feito")
        self.assertEqual(self.evidencia(acao)[0]["binario"]["nota"], "cópia do executável falhou (FileExistsError)")

    def test_json_como_link_nao_e_seguido(self):
        acao = self.acao()
        pasta = os.path.join(self.dados, "evidencias")
        os.makedirs(pasta)
        alvo = os.path.join(self.dados, "alvo")
        os.symlink(alvo, os.path.join(pasta, f"{acao.id}.json"))
        self.assertEqual(evidencias.coletar(self.amb, acao), "falhou")
        self.assertFalse(os.path.exists(alvo))

    def test_pasta_de_evidencias_invalida(self):
        open(os.path.join(self.dados, "evidencias"), "w").close()
        self.assertEqual(evidencias.coletar(self.amb, self.acao()), "falhou")
        self.assertIn("FileExistsError", self.ultimo()["motivo"])
        os.unlink(os.path.join(self.dados, "evidencias"))
        os.makedirs(os.path.join(self.dados, "real"))
        os.symlink(os.path.join(self.dados, "real"), os.path.join(self.dados, "evidencias"))
        self.assertEqual(evidencias.coletar(self.amb, self.acao()), "falhou")
        self.assertIn("NotADirectoryError", self.ultimo()["motivo"])

    def test_falha_ao_gravar(self):
        acao = self.acao()
        with mock.patch.object(evidencias, "_escrever", side_effect=OSError("x")):
            self.assertEqual(evidencias.coletar(self.amb, acao), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "não deu para gravar a evidência (OSError)")
        with mock.patch.object(evidencias, "_criar", side_effect=PermissionError(1, "x")):
            self.assertEqual(evidencias.coletar(self.amb, acao), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "não deu para criar a evidência (PermissionError)")


if __name__ == "__main__":
    unittest.main()
