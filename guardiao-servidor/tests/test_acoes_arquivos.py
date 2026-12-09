"""Quarentena e restauração de arquivos, no sistema simulado."""

from __future__ import annotations

import errno
import hashlib
import os
import unittest
from unittest import mock

from guardiao import higiene, modelos, principal, sistema, tempo
from guardiao.acoes import arquivos
from guardiao.sistema import CaminhoRecusado, EfeitoNegado, ErroSistema
from tests.base import Base

UPLOAD = "/var/www/site/uploads"
PHP = b"<?php system($_GET['c']); ?>\n"


class BaseArquivos(Base):
    CONFIG = {"administradores": {"ips": ["198.51.100.0/24"]}, "telegram": {"id_dono": 1},
              "web": {"pastas_upload": [UPLOAD]}, "quarentena": {"tamanho_max_mb": 1}}

    def proteger(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = tempo.iso(self.agora)
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")

    def acao(self, caminho=UPLOAD + "/shell.php"):
        return modelos.nova_acao("quarentena_arquivo", {"caminho": higiene.caminho_seguro(caminho)}, {}, "", "dono",
                                 tempo.iso(self.agora))

    def ultimo(self):
        return self.diario()[-1]


class TestObservar(BaseArquivos):
    def test_observar_so_registra(self):
        self.sim.arquivo(UPLOAD + "/shell.php", PHP, modo=0o755)
        self.assertEqual(arquivos.quarentena(self.amb, self.acao()), "faria")
        self.assertEqual([r["registro"] for r in self.diario()], ["intencao", "faria"])
        self.afirmar_zero_efeitos()
        self.assertTrue(self.sim.existe(UPLOAD + "/shell.php"))
        self.assertEqual(arquivos.restaurar(self.amb, self.acao()), "falhou")  # nada foi guardado
        self.assertEqual(arquivos.ACOES, {"quarentena_arquivo": (arquivos.quarentena, arquivos.restaurar)})


class TestRestaurarDoDono(BaseArquivos):
    def test_restaurar_em_observar_e_parado(self):
        # JOR-04: a restauração pedida pelo dono vale em qualquer modo; a automática, não
        for parar in (False, True):
            self.proteger()
            self.sim.arquivo(UPLOAD + "/shell.php", PHP)
            acao = modelos.nova_acao("quarentena_arquivo", {"caminho": higiene.caminho_seguro(UPLOAD + "/shell.php")},
                                     {}, "ev-0123456789ab", "regra", tempo.iso(self.agora))
            self.assertEqual(arquivos.quarentena(self.amb, acao), "feito")
            principal.mudar_modo(self.amb, "observar")
            if parar:
                self.amb.arquivo_parar.touch()
            self.assertEqual(arquivos.restaurar(self.amb, acao), "faria")
            self.assertFalse(self.sim.existe(UPLOAD + "/shell.php"))
            self.assertEqual(arquivos.restaurar(self.amb, acao, em_qualquer_modo=True), "desfeito")
            self.assertEqual(self.sim.conteudo(UPLOAD + "/shell.php"), PHP)
            if parar:
                self.amb.arquivo_parar.unlink()
            self.sim.caminho(UPLOAD + "/shell.php").unlink()
            self.avancar(1)


class TestProteger(BaseArquivos):
    def setUp(self):
        super().setUp()
        self.proteger()

    def test_quarentena_e_restauracao_identica(self):
        self.sim.arquivo(UPLOAD + "/shell.php", PHP, modo=0o775)
        acao = self.acao()
        self.assertEqual(arquivos.quarentena(self.amb, acao), "feito")
        destino = arquivos.destino_de(acao)
        self.assertFalse(self.sim.existe(UPLOAD + "/shell.php"))
        self.assertEqual(self.sim.conteudo(destino), PHP)
        self.assertEqual(os.stat(self.sim.caminho(destino)).st_mode & 0o777, 0o660)
        r = self.ultimo()
        self.assertEqual(r["antes"]["sha256"], hashlib.sha256(PHP).hexdigest())
        self.assertEqual(r["antes"]["modo"], 0o775)
        self.assertEqual(r["antes"]["tamanho"], len(PHP))
        self.assertEqual(set(r["antes"]), {"modo", "uid", "gid", "tamanho", "sha256"})
        self.assertEqual(r["depois"], {"destino": destino})
        self.assertNotIn("system(", str(self.diario()))
        self.assertEqual(arquivos.restaurar(self.amb, acao), "desfeito")
        self.assertEqual(self.sim.conteudo(UPLOAD + "/shell.php"), PHP)
        self.assertEqual(os.stat(self.sim.caminho(UPLOAD + "/shell.php")).st_mode & 0o777, 0o644)
        self.assertFalse(self.sim.existe(destino))

    def test_caminho_codificado_no_diario(self):
        self.sim.arquivo(UPLOAD + "/su\nb/a.php", PHP)  # controle numa pasta: o Efeitos recusa
        self.assertEqual(arquivos.quarentena(self.amb, self.acao(UPLOAD + "/su\nb/a.php")), "falhou")
        self.assertNotIn("\n", self.ultimo()["acao"]["alvo"]["caminho"])
        self.assertTrue(self.ultimo()["motivo"].startswith("alvo: "))
        self.assertTrue(self.sim.existe(UPLOAD + "/su\nb/a.php"))
        nome = UPLOAD + "/a b%.php"
        self.sim.arquivo(nome, PHP)
        acao = self.acao(nome)
        self.assertEqual(arquivos.quarentena(self.amb, acao), "feito")
        self.assertEqual(self.ultimo()["acao"]["alvo"]["caminho"], higiene.caminho_seguro(nome))
        self.assertEqual(arquivos.restaurar(self.amb, acao), "desfeito")
        self.assertTrue(self.sim.existe(nome))

    def test_link_para_shadow_nao_e_movido_nem_lido(self):
        self.sim.arquivo("/etc/shadow", "root:$6$segredo:19000::::::\n", modo=0o600)
        self.sim.link(UPLOAD + "/x.php", "/etc/shadow")
        with mock.patch.object(self.amb.leitor, "resumo", wraps=self.amb.leitor.resumo) as resumo:
            self.assertEqual(arquivos.quarentena(self.amb, self.acao(UPLOAD + "/x.php")), "falhou")
        resumo.assert_not_called()
        self.assertIn("link", self.ultimo()["motivo"])
        self.assertTrue(os.path.islink(self.sim.caminho(UPLOAD + "/x.php")))
        self.afirmar_zero_efeitos()

    def test_fora_da_pasta_de_upload(self):
        self.sim.arquivo("/var/www/site/index.php", PHP)
        self.assertEqual(arquivos.quarentena(self.amb, self.acao("/var/www/site/index.php")), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "alvo: o arquivo não está numa pasta de upload configurada")
        self.afirmar_zero_efeitos()

    def test_maior_que_o_teto(self):
        self.sim.arquivo(UPLOAD + "/grande.php", b"x" * (1024 * 1024 + 1))
        self.assertEqual(arquivos.quarentena(self.amb, self.acao(UPLOAD + "/grande.php")), "falhou")
        self.assertIn("tamanho_max_mb", self.ultimo()["motivo"])
        self.afirmar_zero_efeitos()

    def test_arquivo_inexistente(self):
        self.assertEqual(arquivos.quarentena(self.amb, self.acao()), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "alvo: o sistema recusou a leitura (FileNotFoundError)")

    def test_hard_link_recusado_pelo_efeitos(self):
        real = self.sim.arquivo(UPLOAD + "/a.php", PHP)
        os.link(real, self.sim.caminho(UPLOAD + "/b.php"))
        self.assertEqual(arquivos.quarentena(self.amb, self.acao(UPLOAD + "/a.php")), "falhou")
        self.assertTrue(self.sim.existe(UPLOAD + "/a.php"))

    def test_efeito_negado_por_alvo_vira_falhou(self):
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        with mock.patch("guardiao.sistema.Efeitos.mover", side_effect=EfeitoNegado("arquivo_quarentena", sistema.FORA_DE_UPLOAD)):
            self.assertEqual(arquivos.quarentena(self.amb, self.acao()), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "alvo: " + sistema.FORA_DE_UPLOAD)

    def test_conferencia_da_quarentena(self):
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        leitor = self.amb.leitor
        with mock.patch.object(leitor, "resumo", side_effect=[hashlib.sha256(PHP).hexdigest(), "0" * 64]):
            self.assertEqual(arquivos.quarentena(self.amb, self.acao()), "divergente")
        self.sim.arquivo(UPLOAD + "/outro.php", PHP)
        self.sim.falhar("modo", PermissionError(1, "x"))
        self.assertEqual(arquivos.quarentena(self.amb, self.acao(UPLOAD + "/outro.php")), "incerto")
        self.assertEqual(self.ultimo()["depois"]["destino"], arquivos.destino_de(self.acao(UPLOAD + "/outro.php")))

    def test_destino_ocupado_na_restauracao(self):
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        acao = self.acao()
        self.assertEqual(arquivos.quarentena(self.amb, acao), "feito")
        self.sim.arquivo(UPLOAD + "/shell.php", b"novo")
        self.assertEqual(arquivos.restaurar(self.amb, acao), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "o destino já existe; nada foi sobrescrito")
        self.assertEqual(self.sim.conteudo(UPLOAD + "/shell.php"), b"novo")
        self.assertTrue(self.sim.existe(arquivos.destino_de(acao)))

    def test_conteudo_trocado_na_quarentena(self):
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        acao = self.acao()
        self.assertEqual(arquivos.quarentena(self.amb, acao), "feito")
        self.sim.arquivo(arquivos.destino_de(acao), b"trocado", modo=0o600)
        self.assertEqual(arquivos.restaurar(self.amb, acao), "divergente")

    def test_falhas_na_restauracao(self):
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        acao = self.acao()
        self.assertEqual(arquivos.quarentena(self.amb, acao), "feito")
        with mock.patch("guardiao.sistema.Efeitos.mover", side_effect=EfeitoNegado("arquivo_restaurar", "não")):
            self.assertEqual(arquivos.restaurar(self.amb, acao), "falhou")
        self.sim.falhar("modo", PermissionError(1, "x"))
        self.assertEqual(arquivos.restaurar(self.amb, acao), "incerto")
        self.sim.caminho(UPLOAD + "/shell.php").unlink()
        self.assertEqual(arquivos.restaurar(self.amb, acao), "falhou")  # o guardado já não existe
        self.assertIn("FileNotFoundError", self.ultimo()["motivo"])

    def test_registro_adulterado_no_diario(self):
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        acao = self.acao()
        self.amb.diario.registrar("feito", acao=acao.para_dict(), antes={"sha256": "x"},
                                  depois={"destino": "/var/lib/guardiao/quarentena/ac-000000000000"})
        self.assertEqual(arquivos.restaurar(self.amb, acao), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "destino do diário não é o da ação")

    def test_caminho_mal_formado(self):
        acao = self.acao()
        with mock.patch.object(higiene, "caminho_real", side_effect=ValueError("x")):
            self.assertEqual(arquivos.quarentena(self.amb, acao), "falhou")
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        self.assertEqual(arquivos.quarentena(self.amb, acao), "feito")
        with mock.patch.object(higiene, "caminho_real", side_effect=ValueError("x")):
            self.assertEqual(arquivos.restaurar(self.amb, acao), "falhou")


class TestMotivosDoAlvo(BaseArquivos):
    """F2: só o que o alvo provoca leva a marca 'alvo: ' (e não conta para o disjuntor)."""

    def setUp(self):
        super().setUp()
        self.proteger()

    def motivo(self, caminho=UPLOAD + "/shell.php"):
        self.assertEqual(arquivos.quarentena(self.amb, self.acao(caminho)), "falhou")
        return self.ultimo()["motivo"]

    def test_marcados(self):
        with mock.patch.object(higiene, "caminho_real", side_effect=ValueError("x")):
            self.assertEqual(self.motivo(), "alvo: caminho fora da forma codificada")
        self.sim.arquivo(UPLOAD + "/pasta/x", PHP)
        self.assertEqual(self.motivo(UPLOAD + "/pasta"), "alvo: não é arquivo regular (pasta)")
        self.sim.arquivo(UPLOAD + "/g.php", b"x" * (1024 * 1024 + 1))
        self.assertEqual(self.motivo(UPLOAD + "/g.php"), "alvo: arquivo maior que quarentena.tamanho_max_mb")
        self.assertEqual(self.motivo(UPLOAD + "/sumiu.php"), "alvo: o sistema recusou a leitura (FileNotFoundError)")
        self.sim.arquivo(UPLOAD + "/arq", PHP)
        self.assertTrue(self.motivo(UPLOAD + "/arq/x.php").startswith("alvo: "))
        real = self.sim.arquivo(UPLOAD + "/a.php", PHP)
        os.link(real, self.sim.caminho(UPLOAD + "/b.php"))
        self.assertEqual(self.motivo(UPLOAD + "/a.php"), "alvo: o sistema recusou mover (CaminhoRecusado)")
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        for erro in (FileNotFoundError(errno.ENOENT, "x"), NotADirectoryError(errno.ENOTDIR, "x"),
                     CaminhoRecusado(errno.ESTALE, "trocado")):
            with mock.patch("guardiao.sistema.Efeitos.mover", side_effect=erro):
                self.assertEqual(self.motivo(), f"alvo: o sistema recusou mover ({type(erro).__name__})")
        with mock.patch.object(self.amb.leitor, "resumo", side_effect=CaminhoRecusado(errno.EMLINK, "x")):
            self.assertEqual(self.motivo(), "alvo: o sistema recusou a leitura (CaminhoRecusado)")

    def test_sem_marca(self):
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        casos = ((FileExistsError(errno.EEXIST, "x"), "o destino já existe; nada foi sobrescrito"),
                 (OSError(errno.ENOSPC, "x"), "o sistema recusou mover (OSError)"),
                 (PermissionError(errno.EACCES, "x"), "o sistema recusou mover (PermissionError)"),
                 (ErroSistema("x"), "o sistema recusou mover (ErroSistema)"))
        for erro, esperado in casos:
            with mock.patch("guardiao.sistema.Efeitos.mover", side_effect=erro):
                self.assertEqual(self.motivo(), esperado)
        with mock.patch.object(self.amb.leitor, "estado", side_effect=PermissionError(errno.EACCES, "x")):
            self.assertEqual(self.motivo(), "o sistema recusou a leitura (PermissionError)")


class TestRecusaDoDestino(BaseArquivos):
    """REV-03: só a recusa da origem leva a marca; destino, pasta da quarentena e config contam."""

    def setUp(self):
        super().setUp()
        self.proteger()
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)

    def motivo(self, caminho=UPLOAD + "/shell.php", acao=None):
        self.assertEqual(arquivos.quarentena(self.amb, acao or self.acao(caminho)), "falhou")
        return self.ultimo()["motivo"]

    def pasta_quarentena(self):
        return self.sim.caminho(arquivos.PASTA_QUARENTENA)

    def test_pasta_da_quarentena_trocada_por_link(self):
        outra = self.sim.caminho("/var/lib/outra")
        os.makedirs(outra, exist_ok=True)
        os.makedirs(os.path.dirname(self.pasta_quarentena()), exist_ok=True)
        os.symlink(outra, self.pasta_quarentena())
        self.assertFalse(self.motivo().startswith("alvo: "))

    def test_destino_ja_existe(self):
        acao = self.acao()
        os.makedirs(self.sim.caminho(arquivos.destino_de(acao)), exist_ok=True)
        self.assertFalse(self.motivo(acao=acao).startswith("alvo: "))

    def test_falha_ao_preparar_a_quarentena(self):
        with mock.patch.object(arquivos, "_garantir_pasta_quarentena", side_effect=PermissionError(errno.EACCES, "x")):
            self.assertEqual(self.motivo(), "o sistema recusou preparar a quarentena (PermissionError)")

    def test_efeito_negado_por_outro_motivo(self):
        with mock.patch("guardiao.sistema.Efeitos.mover",
                        side_effect=EfeitoNegado("arquivo_quarentena", "tamanho máximo inválido")):
            self.assertEqual(self.motivo(), "tamanho máximo inválido")
        with mock.patch("guardiao.sistema.Efeitos.mover",
                        side_effect=EfeitoNegado("arquivo_quarentena", sistema.FORA_DE_UPLOAD)):
            self.assertEqual(self.motivo(), "alvo: " + sistema.FORA_DE_UPLOAD)

    def test_origem_com_hard_link_sumida_ou_trocada_por_link(self):
        real = self.sim.arquivo(UPLOAD + "/a.php", PHP)
        os.link(real, self.sim.caminho(UPLOAD + "/a-copia.txt"))
        self.assertTrue(self.motivo(UPLOAD + "/a.php").startswith("alvo: "))
        leitura = self.amb.leitor.estado
        acao = self.acao()

        def some_depois(caminho, *a, **k):
            r = leitura(caminho, *a, **k)
            if caminho.endswith("shell.php"):
                os.unlink(self.sim.caminho(UPLOAD + "/shell.php"))
            return r
        with mock.patch.object(self.amb.leitor, "resumo", return_value="0" * 64), \
                mock.patch.object(self.amb.leitor, "estado", side_effect=some_depois):
            self.assertTrue(self.motivo(acao=acao).startswith("alvo: "))
        self.sim.arquivo(UPLOAD + "/alvo.txt", PHP)
        self.sim.arquivo(UPLOAD + "/b.php", PHP)
        acao_b = self.acao(UPLOAD + "/b.php")

        def troca_depois(caminho, *a, **k):
            r = leitura(caminho, *a, **k)
            if caminho.endswith("b.php"):
                os.unlink(self.sim.caminho(UPLOAD + "/b.php"))
                os.symlink(self.sim.caminho(UPLOAD + "/alvo.txt"), self.sim.caminho(UPLOAD + "/b.php"))
            return r
        with mock.patch.object(self.amb.leitor, "resumo", return_value="0" * 64), \
                mock.patch.object(self.amb.leitor, "estado", side_effect=troca_depois):
            self.assertTrue(self.motivo(acao=acao_b).startswith("alvo: "))

    def test_destino_sadio_responde_falso_em_qualquer_duvida(self):
        acao = self.acao()
        with mock.patch.object(self.amb.leitor, "estado", side_effect=PermissionError(errno.EACCES, "x")):
            self.assertFalse(arquivos._destino_sadio(self.amb, arquivos.destino_de(acao)))
        os.makedirs(self.sim.caminho(arquivos.destino_de(acao)), exist_ok=True)
        self.assertFalse(arquivos._destino_sadio(self.amb, arquivos.destino_de(acao)))
        with mock.patch("guardiao.sistema.Efeitos.mover", side_effect=FileNotFoundError(errno.ENOENT, "x")):
            self.assertEqual(self.motivo(acao=acao), "o sistema recusou mover (FileNotFoundError)")


    def test_pasta_da_quarentena_sumida_nao_e_do_alvo(self):
        """REV5-03: a pasta da quarentena sumida é defeito do guardião, não do alvo."""
        acao = self.acao()
        leitura = self.amb.leitor.estado

        def sem_pasta(caminho, *a, **k):
            if caminho == arquivos.PASTA_QUARENTENA:
                raise FileNotFoundError(errno.ENOENT, "x")
            return leitura(caminho, *a, **k)
        with mock.patch.object(self.amb.leitor, "estado", side_effect=sem_pasta):
            self.assertFalse(arquivos._destino_sadio(self.amb, arquivos.destino_de(acao)))
            with mock.patch("guardiao.sistema.Efeitos.mover", side_effect=FileNotFoundError(errno.ENOENT, "x")):
                self.assertFalse(self.motivo(acao=acao).startswith("alvo: "))

    def test_destino_sadio_separa_pasta_e_destino(self):
        acao = self.acao()
        destino = arquivos.destino_de(acao)
        os.makedirs(self.pasta_quarentena(), exist_ok=True)
        self.assertTrue(arquivos._destino_sadio(self.amb, destino))
        leitura = self.amb.leitor.estado

        def destino_negado(caminho, *a, **k):
            if caminho == destino:
                raise PermissionError(errno.EACCES, "x")
            return leitura(caminho, *a, **k)
        with mock.patch.object(self.amb.leitor, "estado", side_effect=destino_negado):
            self.assertFalse(arquivos._destino_sadio(self.amb, destino))
        os.makedirs(self.sim.caminho(destino), exist_ok=True)
        self.assertFalse(arquivos._destino_sadio(self.amb, destino))

class TestNomesComControle(BaseArquivos):
    """F3: webshell com controle no nome do arquivo vai para a quarentena e volta idêntica."""

    def setUp(self):
        super().setUp()
        self.proteger()

    def test_vai_e_volta_com_o_mesmo_nome(self):
        for nome in ("a\nb.php", "a\tb.php", "a\x1bb.php", "x" * 251 + ".php"):
            with self.subTest(nome=nome[:8]):
                caminho = f"{UPLOAD}/{nome}"
                self.sim.arquivo(caminho, PHP + nome.encode(), modo=0o755)
                acao = self.acao(caminho)
                self.assertEqual(arquivos.quarentena(self.amb, acao), "feito")
                self.assertFalse(self.sim.existe(caminho))
                self.assertEqual(arquivos.restaurar(self.amb, acao), "desfeito")
                self.assertEqual(self.sim.conteudo(caminho), PHP + nome.encode())
        linhas = self.amb.diario.arquivo.read_text(encoding="utf-8").split("\n")
        self.assertEqual(len(linhas) - 1, len(self.diario()))  # uma linha por registro: sem quebra crua
        for controle in ("\t", "\x1b", "\\n", "\\t", "\\u001b"):
            self.assertNotIn(controle, "".join(linhas))

    def test_recusados(self):
        for caminho in (UPLOAD + "/su\nb/a.php", UPLOAD + "/" + "x" * 256, UPLOAD + "/.."):
            with self.subTest(caminho=caminho[-12:]):
                self.assertEqual(arquivos.quarentena(self.amb, self.acao(caminho)), "falhou")
                self.assertTrue(self.ultimo()["motivo"].startswith("alvo: "))
        self.afirmar_zero_efeitos()


class TestContencao(BaseArquivos):
    def test_restauracao_vale_em_contencao(self):
        self.proteger()
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        acao = self.acao()
        self.assertEqual(arquivos.quarentena(self.amb, acao), "feito")
        self.sim.arquivo(UPLOAD + "/c.php", PHP)
        automatica = modelos.nova_acao("quarentena_arquivo", {"caminho": higiene.caminho_seguro(UPLOAD + "/c.php")},
                                       {}, "ev-0123456789ab", "regra", tempo.iso(self.agora))
        self.assertEqual(arquivos.quarentena(self.amb, automatica), "feito")
        principal.acionar_disjuntor(self.amb, "teste")
        self.sim.arquivo(UPLOAD + "/b.php", PHP)
        self.assertEqual(arquivos.quarentena(self.amb, self.acao(UPLOAD + "/b.php")), "faria")
        self.assertEqual(arquivos.restaurar(self.amb, acao), "desfeito")
        self.amb.arquivo_parar.write_text("")
        self.assertEqual(arquivos.quarentena(self.amb, acao), "faria")
        self.assertEqual(arquivos.restaurar(self.amb, automatica), "faria")  # automática: nada em parado


if __name__ == "__main__":
    unittest.main()
