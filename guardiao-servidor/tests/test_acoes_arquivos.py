"""Quarentena e restauração de arquivos, no sistema simulado."""

from __future__ import annotations

import hashlib
import os
import unittest
from unittest import mock

from guardiao import higiene, modelos, principal, tempo
from guardiao.acoes import arquivos
from guardiao.sistema import EfeitoNegado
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
        self.sim.arquivo(UPLOAD + "/a\nb.php", PHP)  # controle no nome: o Efeitos recusa
        self.assertEqual(arquivos.quarentena(self.amb, self.acao(UPLOAD + "/a\nb.php")), "falhou")
        self.assertNotIn("\n", self.ultimo()["acao"]["alvo"]["caminho"])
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
        self.assertEqual(self.ultimo()["motivo"], "o arquivo não está numa pasta de upload configurada")
        self.afirmar_zero_efeitos()

    def test_maior_que_o_teto(self):
        self.sim.arquivo(UPLOAD + "/grande.php", b"x" * (1024 * 1024 + 1))
        self.assertEqual(arquivos.quarentena(self.amb, self.acao(UPLOAD + "/grande.php")), "falhou")
        self.assertIn("tamanho_max_mb", self.ultimo()["motivo"])
        self.afirmar_zero_efeitos()

    def test_arquivo_inexistente(self):
        self.assertEqual(arquivos.quarentena(self.amb, self.acao()), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "o sistema recusou a leitura (FileNotFoundError)")

    def test_hard_link_recusado_pelo_efeitos(self):
        real = self.sim.arquivo(UPLOAD + "/a.php", PHP)
        os.link(real, self.sim.caminho(UPLOAD + "/b.php"))
        self.assertEqual(arquivos.quarentena(self.amb, self.acao(UPLOAD + "/a.php")), "falhou")
        self.assertTrue(self.sim.existe(UPLOAD + "/a.php"))

    def test_efeito_negado_por_alvo_vira_falhou(self):
        self.sim.arquivo(UPLOAD + "/shell.php", PHP)
        with mock.patch("guardiao.sistema.Efeitos.mover", side_effect=EfeitoNegado("arquivo_quarentena", "recusa")):
            self.assertEqual(arquivos.quarentena(self.amb, self.acao()), "falhou")
        self.assertEqual(self.ultimo()["motivo"], "recusa")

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
