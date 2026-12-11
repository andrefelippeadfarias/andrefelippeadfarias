"""Testes de guardiao/cli.py: a linha de comando."""

from __future__ import annotations

import io
import json
import os
import stat
from pathlib import Path
from unittest import mock

from guardiao import cli, comandos, config, fotografia, laco, modelos, principal, tempo
from guardiao.alertas import mensagens, telegram
from guardiao.estado import Armazem, Diario, Trava
from guardiao.vigia import linha_de_base
from tests import ajuda_ollama as ao
from tests.base import Base

TOKEN = "123456789:AAbbCCddEEffGGhhIIjjKKllMMnnOOppQQ"
CANARIO = "CANARIO-hostil-7731"
BOOT = "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0\n"


class CerebroFalso:
    def __init__(self, amb=None):
        self.amb = amb

    def disponivel(self, avaliando=False):
        return True, ""

    def perguntar(self, pergunta_id, dado="", alto_impacto=False, avaliando=False):
        return None


class BaseCli(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(telegram, "UID_DONO", os.getuid())
        p.start()
        self.addCleanup(p.stop)
        self.sim.arquivo(fotografia.CAMINHO_BOOT_ID, BOOT)

    def rodar(self, *argv, entrada=None, perguntar=None):
        saida = io.StringIO()
        perguntar = perguntar if perguntar is not None else (lambda _p: "")
        codigo = cli.principal(list(argv), amb=self.amb, saida=saida, entrada=entrada, perguntar=perguntar)
        return codigo, saida.getvalue()

    def laco_vivo(self):
        trava = Trava(self.amb.pasta_dados)
        trava.__enter__()
        self.addCleanup(trava.__exit__, None, None, None)

    def coleta(self, *fatos, erros=None):
        grupos: dict = {}
        for f in fatos:
            grupos.setdefault(f.tipo, []).append(f)

        def falsa(amb, tipos, memoria, agora):
            return ({t: v for t, v in grupos.items() if t in tipos},
                    {t: m for t, m in (erros or {}).items() if t in tipos})
        p = mock.patch.object(fotografia, "coletar", side_effect=falsa)
        self.addCleanup(p.stop)
        return p.start()


class TestUso(BaseCli):
    def test_uso_errado(self):
        self.assertEqual(self.rodar()[0], 2)
        self.assertEqual(self.rodar("nao-existe")[0], 2)
        self.assertEqual(self.rodar("modo", "furioso")[0], 2)
        self.assertEqual(self.rodar("isolar", "abc")[0], 2)
        codigo, texto = self.rodar("--help")
        self.assertEqual(codigo, 0)
        self.assertIn("linha-de-base", texto)

    def test_erro_interno_sem_traceback(self):
        with mock.patch.object(principal, "modo_efetivo", side_effect=RuntimeError(CANARIO)):
            codigo, texto = self.rodar("status")
        self.assertEqual(codigo, 1)
        self.assertIn("erro interno (RuntimeError)", texto)
        self.assertNotIn("Traceback", texto)
        self.assertNotIn(CANARIO, texto)

    def test_config_invalido_sem_amb(self):
        ruim = Path(self.dados, "config.json")
        ruim.write_text('{"modo_inicial": "furioso"}')
        saida = io.StringIO()
        self.assertEqual(cli.principal(["--config", str(ruim), "status"], saida=saida), 1)
        self.assertIn("config inválido", saida.getvalue())
        self.assertNotIn("Traceback", saida.getvalue())
        saida = io.StringIO()
        self.assertEqual(cli.principal(["--config", str(Path(self.dados, "falta.json")), "status"], saida=saida), 1)
        self.assertIn("config inválido", saida.getvalue())

    def test_ambiente_real_falha(self):
        bom = Path(self.dados, "config.json")
        bom.write_text(json.dumps({"dados": {"pasta": self.dados}}))
        saida = io.StringIO()
        with mock.patch.object(principal, "ambiente_real", side_effect=OSError("x")):
            self.assertEqual(cli.principal(["--config", str(bom), "status"], saida=saida), 1)
        self.assertIn("não consegui preparar", saida.getvalue())
        with mock.patch.object(principal, "ambiente_real", return_value=self.amb):
            self.assertEqual(cli.principal(["--config", str(bom), "status"], saida=io.StringIO()), 0)


MUDANCAS = (
    (("retomar",), "retomar", {}),
    (("modo", "proteger"), "modo", {"modo": "proteger"}),
    (("desfazer", "ac-0123456789ab"), "desfazer", {"id": "ac-0123456789ab"}),
    (("desbloquear", "203.0.113.9"), "desbloquear", {"ip": "203.0.113.9"}),
    (("isolar", "5"), "isolar", {"minutos": 5}),
    (("encerrar", "ac-0123456789ab"), "encerrar", {"id": "ac-0123456789ab"}),
    (("linha-de-base", "aprovar"), "aprovar_base", {}),
    (("testar-alerta",), "testar_alerta", {}),
    (("ensaio", "--confirmar"), "ensaio", {}),
)


class TestMudancas(BaseCli):
    def test_laco_vivo_deixa_pedido(self):
        self.laco_vivo()
        for argv, comando, argumentos in MUDANCAS:
            with self.subTest(comando=comando):
                codigo, texto = self.rodar(*argv)
                self.assertEqual(codigo, 0)
                self.assertEqual(texto.strip(), cli.PEDIDO_REGISTRADO)
                pedidos = self.amb.pedidos.consumir()
                self.assertEqual([(p["comando"], p["argumentos"], p["origem"]) for p in pedidos],
                                 [(comando, argumentos, "cli")])
        self.assertEqual(self.diario(), [])

    def test_sem_laco_atende(self):
        for argv, comando, argumentos in MUDANCAS:
            with self.subTest(comando=comando), \
                    mock.patch.object(comandos, "atender", return_value="resposta") as atender:
                codigo, texto = self.rodar(*argv)
                self.assertEqual((codigo, texto.strip()), (0, "resposta"))
                args = atender.call_args.args
                self.assertIs(args[0], self.amb)
                self.assertEqual(args[2:], (comando, argumentos, "cli"))
                foto = atender.call_args.kwargs["foto"]
                self.assertEqual(foto is not None, comando == "encerrar")
        self.assertEqual(self.amb.pedidos.consumir(), [])

    def test_modo_observar_de_verdade(self):
        principal.mudar_modo(self.amb, "observar")
        codigo, texto = self.rodar("modo", "observar")
        self.assertEqual(codigo, 0)
        self.assertEqual([r["registro"] for r in self.diario()], ["modo", "modo"])
        codigo, texto = self.rodar("modo", "proteger")
        self.assertIn("Falta", texto)
        self.assertEqual(self.amb.estado()[0]["modo"], "observar")

    def test_parar_de_verdade(self):
        codigo, texto = self.rodar("parar")
        self.assertEqual(codigo, 0)
        self.assertTrue(self.amb.arquivo_parar.exists())
        self.assertEqual(principal.modo_efetivo(self.amb), "parado")
        self.assertEqual(self.diario()[-1]["registro"], "modo")
        self.assertIn("parado", texto)

    def test_parar_com_laco_vivo(self):
        self.laco_vivo()
        codigo, texto = self.rodar("parar")
        self.assertEqual(codigo, 0)
        self.assertTrue(self.amb.arquivo_parar.exists())
        self.assertEqual([p["comando"] for p in self.amb.pedidos.consumir()], ["parar"])

    def test_parar_cria_arquivo_mesmo_com_erro(self):
        with mock.patch.object(comandos, "atender", side_effect=RuntimeError("x")):
            codigo, texto = self.rodar("parar")
        self.assertEqual(codigo, 1)
        self.assertTrue(self.amb.arquivo_parar.exists())

    def test_soltar_tudo_direto_com_laco_vivo(self):
        self.laco_vivo()
        codigo, texto = self.rodar("soltar-tudo")
        self.assertEqual(codigo, 0)
        self.assertIn("soltar tudo", texto)
        self.assertEqual(self.amb.pedidos.consumir(), [])
        self.assertTrue(any((r.get("acao") or {}).get("tipo") == "soltar_tudo" for r in self.diario()))

    def test_soltar_tudo_sem_laco(self):
        codigo, texto = self.rodar("soltar-tudo")
        self.assertEqual(codigo, 0)
        self.assertIn("soltar tudo", texto)

    def test_ensaio_sem_confirmar(self):
        codigo, texto = self.rodar("ensaio")
        self.assertEqual(codigo, 2)
        self.assertIn("--confirmar", texto)
        self.assertEqual(self.diario(), [])
        self.afirmar_zero_efeitos()


class TestChecklist(BaseCli):
    def sem_grave(self):
        return mock.patch.object(cli, "verificar_checklist", return_value=[
            modelos.Resultado("SSH-01", "passou", "critica", "a", "b"),
            modelos.Resultado("ARQ-01", "falhou", "baixa", "a", "b"),
            modelos.Resultado("SSH-02", "erro", "alta", "", "", "sem dado")])

    def test_sem_falha_grave(self):
        self.coleta()
        with self.sem_grave():
            codigo, texto = self.rodar("checklist")
        self.assertEqual(codigo, 0)
        self.assertIn("Checklist: 3 itens. 1 passaram, 1 falharam", texto)
        self.assertIn("Não consegui verificar", texto)
        self.assertIn("(sem dado)", texto)

    def test_falha_grave_texto_e_json(self):
        self.coleta(self.fato("sshd_opcao", chave_="permitrootlogin", nome="permitrootlogin", valor="yes",
                              valores=["yes"]))
        codigo, texto = self.rodar("checklist")
        self.assertEqual(codigo, 1)
        self.assertIn("== SSH ==", texto)
        self.assertIn("[SSH-01]", texto)
        self.assertIn("como corrigir:", texto)
        self.assertIn("    1. ", texto)
        codigo, texto = self.rodar("checklist", "--json")
        self.assertEqual(codigo, 1)
        lista = json.loads(texto)
        resultados = [modelos.Resultado.de_dict(d) for d in lista]
        self.assertEqual(len(resultados), 106)
        ssh = next(r for r in resultados if r.id == "SSH-01")
        self.assertEqual(ssh.veredito, "falhou")

    def test_aviso_de_trancamento(self):
        self.coleta()
        falhou = modelos.Resultado("ARQ-01", "falhou", "critica", "x", "y")
        with mock.patch.object(cli, "verificar_checklist", return_value=[falhou]):
            codigo, texto = self.rodar("checklist")
        self.assertEqual(codigo, 1)
        self.assertIn("ATENÇÃO:", texto)
        self.assertIn("por que importa:", texto)

    def test_json_sem_grave(self):
        self.coleta()
        with self.sem_grave():
            codigo, texto = self.rodar("checklist", "--json")
        self.assertEqual(codigo, 0)
        self.assertIsInstance(json.loads(texto), list)

    def test_coleta_real_no_simulador(self):
        codigo, texto = self.rodar("checklist", "--json")
        self.assertIn(codigo, (0, 1))
        self.assertEqual(len(json.loads(texto)), 106)


class TestLinhaDeBase(BaseCli):
    def test_criar_mostrar_aprovar_diferencas(self):
        self.coleta(self.fato("usuario", chave_="ana", nome="ana"),
                    self.fato("escuta", chave_="tcp/0.0.0.0/22", porta=22))
        self.assertEqual(self.rodar("linha-de-base", "mostrar")[0], 1)
        self.assertEqual(self.rodar("linha-de-base", "diferencas")[0], 1)
        codigo, texto = self.rodar("linha-de-base", "criar")
        self.assertEqual(codigo, 0)
        self.assertIn("usuario: 1", texto)
        self.assertIn("aprovar", texto)
        codigo, texto = self.rodar("linha-de-base", "mostrar")
        self.assertEqual(codigo, 0)
        self.assertIn("proposta", texto)
        self.assertIn("ana", texto)
        self.assertIn("e 1 portas só internas (do próprio servidor)", texto)
        codigo, texto = self.rodar("linha-de-base", "aprovar")
        self.assertEqual(codigo, 0)
        self.assertIsNotNone(self.amb.estado()[0]["linha_de_base"]["aprovada_em"])
        codigo, texto = self.rodar("linha-de-base", "mostrar")
        self.assertIn("aprovada", texto)
        codigo, texto = self.rodar("linha-de-base", "diferencas")
        self.assertEqual((codigo, texto.strip()), (0, "Nada mudou desde a linha de base aprovada."))
        fotografia.coletar.side_effect = lambda amb, tipos, mem, agora: (
            {"usuario": [self.fato("usuario", chave_="bob", nome="bob")],
             "escuta": [self.fato("escuta", chave_="tcp/0.0.0.0/22", porta=2222)]}, {})
        codigo, texto = self.rodar("linha-de-base", "diferencas")
        self.assertIn("novo: usuario bob", texto)
        self.assertIn("sumiu: usuario ana", texto)
        self.assertIn("mudou: escuta tcp/0.0.0.0/22 (porta)", texto)

    def test_mostrar_lista_longa(self):
        self.coleta(*[self.fato("usuario", chave_=f"u{i:02d}", nome=f"u{i:02d}") for i in range(35)])
        self.rodar("linha-de-base", "criar")
        self.assertIn("e mais 5", self.rodar("linha-de-base", "mostrar")[1])


class TestMostrarLegivel(BaseCli):
    def proposta(self, *fatos, vazios=()):
        base = linha_de_base.criar(self.fotografia(*fatos, vazios=vazios), self.agora)
        cli._armazem(self.amb, comandos.ARQUIVO_PROPOSTA, linha_de_base.VERSAO).salvar(base)
        return base

    def mostrar(self):
        codigo, texto = self.rodar("linha-de-base", "mostrar")
        self.assertEqual(codigo, 0, texto)
        return texto.splitlines()

    def secao(self, linhas, titulo):
        """As linhas depois do título até a linha em branco seguinte."""
        inicio = next(i for i, linha in enumerate(linhas) if linha.startswith(titulo + " ("))
        fim = next((i for i in range(inicio + 1, len(linhas)) if not linhas[i]), len(linhas))
        return linhas[inicio:fim]

    def test_secoes(self):
        self.proposta(
            self.fato("escuta", "tcp/0.0.0.0/2024", proto="tcp", endereco="0.0.0.0", porta=2024, alcance="todas",
                      exe="/usr/sbin/sshd", unidade="ssh.service"),
            self.fato("escuta", "tcp/::/80", proto="tcp", endereco="::", porta=80, alcance="todas", exe=None,
                      unidade=None),
            self.fato("escuta", "tcp/127.0.0.1/3306", endereco="127.0.0.1", porta=3306, alcance="loopback"),
            self.fato("usuario", "ana", nome="ana", uid=1000, home="/home/ana", shell_de_login=True,
                      senha_estado="definida"),
            self.fato("usuario", "root", nome="root", uid=0, home="/root", shell_de_login=True,
                      senha_estado="travada"),
            self.fato("usuario", "daemon", nome="daemon", uid=1, shell_de_login=False),
            self.fato("grupo_privilegiado", "sudo", nome="sudo", membros=["ana", "bia"]),
            self.fato("grupo_privilegiado", "adm", nome="adm", membros=[]),
            self.fato("sudo_regra", "a" * 16, quem="bia", comandos="ALL", nopasswd=True),
            self.fato("sudo_regra", "b" * 16, quem="%admin", comandos="/usr/bin/apt", nopasswd=False),
            self.fato("chave_autorizada", "ana/SHA256:xyz", usuario="ana", tipo="ssh-ed25519",
                      impressao="SHA256:abcdefghijklmnopqrstuvwxyz"),
            self.fato("agendamento", "5fbc046ff5f7c720", usuario="root", arquivo="/etc/cron.d/backup",
                      horario="0 3 * * *", comando=None),
            self.fato("suid", "/usr/local/bin/x", caminho="/usr/local/bin/x", modo="4755", de_pacote=None),
            self.fato("suid", "/usr/bin/passwd", caminho="/usr/bin/passwd", modo="4755", de_pacote=True),
            self.fato("conteiner", "abcdef123456", nome="web", imagem="nginx:1", privilegiado=True),
            self.fato("servico", "ssh"), self.fato("servico", "cron"),
        )
        linhas = self.mostrar()
        self.assertTrue(linhas[0].startswith("Linha de base proposta (ainda não aprovada), criada em 2026-12-09"))
        self.assertEqual(linhas[1], cli.AVISO_BASE)
        self.assertEqual(self.secao(linhas, "Portas abertas para fora"), [
            "Portas abertas para fora (2):",
            "  tcp 0.0.0.0:2024 — programa /usr/sbin/sshd (serviço ssh.service)",
            "  tcp [::]:80 — programa desconhecido",
            "  e 1 portas só internas (do próprio servidor)"])
        self.assertEqual(self.secao(linhas, "Contas que podem entrar (têm shell de login)"), [
            "Contas que podem entrar (têm shell de login) (2):",
            "  ana (uid 1000, pasta /home/ana, senha: definida)",
            "  root (uid 0, pasta /root, senha: travada)",
            "  e 1 contas de sistema sem login"])
        self.assertEqual(self.secao(linhas, "Quem pode virar root"), [
            "Quem pode virar root (4):", "  root (uid 0)", "  grupo sudo: ana, bia",
            "  bia: ALL (sem pedir senha)", "  %admin: /usr/bin/apt"])
        self.assertEqual(self.secao(linhas, "Chaves SSH autorizadas"), [
            "Chaves SSH autorizadas (1):", "  ana — ssh-ed25519 SHA256:abcdefghijklmnopqrstuvwxyz"])
        self.assertEqual(self.secao(linhas, "Tarefas agendadas"), [
            "Tarefas agendadas (1):", "  root — /etc/cron.d/backup (0 3 * * *)"])
        self.assertEqual(self.secao(linhas, "Programas com poder especial fora de pacote (SUID/SGID)"), [
            "Programas com poder especial fora de pacote (SUID/SGID) (1):", "  /usr/local/bin/x (modo 4755)"])
        self.assertEqual(self.secao(linhas, "Contêineres do Docker"), [
            "Contêineres do Docker (1):", "  web — imagem nginx:1 (PRIVILEGIADO)"])
        self.assertEqual(linhas[-1], "Outros itens guardados para comparação automática: servico: 2")
        self.assertNotIn("5fbc046ff5f7c720", "\n".join(linhas))

    def test_vazia_sem_conteiner(self):
        self.proposta(vazios=("escuta", "usuario"))
        linhas = self.mostrar()
        self.assertFalse(any(linha.startswith("Contêineres") for linha in linhas))
        self.assertIn("Portas abertas para fora (0):", linhas)
        self.assertIn("  e 0 contas de sistema sem login", linhas)
        self.assertEqual(linhas[-1], "Outros itens guardados para comparação automática: nenhum")

    def test_corte_em_30(self):
        self.proposta(*[self.fato("agendamento", f"{i:016x}", usuario=f"u{i:02d}") for i in range(33)])
        sec = self.secao(self.mostrar(), "Tarefas agendadas")
        self.assertEqual(sec[0], "Tarefas agendadas (33):")
        self.assertEqual(len(sec), 1 + cli.MAX_LISTADOS + 1)
        self.assertEqual(sec[-1], "  ... e mais 3")

    def test_campo_faltando_e_formato_estranho(self):
        base = self.proposta(self.fato("usuario", "ana", nome="ana"), self.fato("suid", "/x", caminho="/x"))
        del base["fatos"]["usuario"]["ana"]["home"]
        base["fatos"]["suid"]["/x"] = "lixo"
        base["fatos"]["escuta"] = ["não é dict"]
        base["fatos"]["chave_autorizada"] = {"k1": {"usuario": "ana\x1b[31m" + "x" * 300}}
        cli._armazem(self.amb, comandos.ARQUIVO_PROPOSTA, linha_de_base.VERSAO).salvar(base)
        linhas = self.mostrar()
        self.assertIn("  ana (uid 0, pasta ?, senha: travada)", linhas)
        self.assertIn("  /x", linhas)  # dado estranho: cai para a chave
        self.assertIn("Portas abertas para fora (0):", linhas)
        chave = self.secao(linhas, "Chaves SSH autorizadas")[1]
        self.assertNotIn("\x1b", chave)
        self.assertTrue(chave.endswith("— ? ?"))
        self.assertLess(len(chave), 2 * cli.LIMITE_CAMPO)
        self.assertEqual(linhas[-1], "Outros itens guardados para comparação automática: nenhum")


class TestLeitura(BaseCli):
    def evento(self):
        ev = modelos.novo_evento("DAC-01", tempo.iso(self.agora), "alta", {"tipo": "ip", "ip": "203.0.113.9"},
                                 hostil={"nome": CANARIO})
        Diario(self.amb.pasta_dados, ("evento", "decisao"), self.amb.relogio, nome="eventos").registrar(
            "evento", depois=modelos.para_diario(ev))

    def test_vazio(self):
        codigo, texto = self.rodar("status")
        self.assertEqual(codigo, 0)
        self.assertIn("Modo: observar", texto)
        self.assertIn("Laço do vigia: parado", texto)
        self.assertIn("Último checklist: nenhum", texto)
        self.assertIn("modelo não avaliado", texto)
        self.assertIn("Nenhum evento", self.rodar("eventos")[1])
        self.assertIn("vazio", self.rodar("acoes")[1])
        codigo, texto = self.rodar("relatorio")
        self.assertEqual(codigo, 0)
        self.assertIn("Resumo diário", texto)

    def test_com_registros(self):
        self.evento()
        principal.mudar_modo(self.amb, "observar")
        principal.acionar_disjuntor(self.amb, "teste")
        self.rodar("desbloquear", "203.0.113.9")
        est, _ = self.amb.estado()
        est["cerebro"] = {"modelo": "m", "avaliado_em": tempo.iso(self.agora), "liberadas": ["P-00"]}
        self.amb.armazem.salvar(est)
        Armazem(self.dados, lambda: {"versao": 1}, nome="checklist.json").salvar(
            {"versao": 1, "quando": tempo.iso(self.agora),
             "resultados": [modelos.Resultado("SSH-01", "falhou", "critica", "a", "b").para_dict(), {"x": 1}]})
        self.laco_vivo()
        codigo, texto = self.rodar("status")
        self.assertIn("Disjuntor: aberto", texto)
        self.assertIn("Laço do vigia: rodando", texto)
        self.assertIn("1 falharam de 1", texto)
        self.assertIn("perguntas liberadas: P-00", texto)
        codigo, texto = self.rodar("eventos", "-n", "5")
        self.assertIn("DAC-01", texto)
        self.assertIn("203.0.113.9", texto)
        self.assertNotIn(CANARIO, texto)
        self.assertIn("Nenhum", self.rodar("eventos", "-n", "0")[1])
        codigo, texto = self.rodar("acoes", "-n", "50")
        self.assertIn("desbloquear_ip", texto)
        self.assertIn("id=ac-", texto)
        self.assertIn("disjuntor", texto)
        self.assertIn("vazio", self.rodar("acoes", "-n", "0")[1])
        codigo, texto = self.rodar("relatorio")
        self.assertEqual(codigo, 0)

    def test_status_acoes_valendo_e_recuperado(self):
        acao = modelos.nova_acao("bloquear_ip", {"ip": "203.0.113.9"}, {"duracao": "1h"}, "", "dono",
                                 tempo.iso(self.agora))
        self.amb.diario.registrar("feito", acao=acao.para_dict(), motivo="teste")
        Path(self.dados, "estado.json").write_text("{estragado")
        Path(self.dados, "estado.json.bak").write_text("{estragado")
        codigo, texto = self.rodar("status")
        self.assertIn("Ações valendo: 1", texto)
        self.assertIn("bloquear_ip", texto)
        self.assertIn("Estado recuperado", texto)

    def test_evento_de_detector_desconhecido(self):
        Diario(self.amb.pasta_dados, ("evento", "decisao"), self.amb.relogio, nome="eventos").registrar(
            "evento", depois={"detector": "XXX-99", "quando": tempo.iso(self.agora), "gravidade": "baixa"})
        self.assertIn("detector desconhecido", self.rodar("eventos")[1])


class TestNoturno(BaseCli):
    def test_grava_e_laco_junta(self):
        wp = self.fato("wp_arquivo", amostra="<?php eval($_POST[x]); " + CANARIO)
        self.assertIn("amostra", wp.hostil)
        pacote = self.fato("pacote", chave_="openssl")
        coleta = self.coleta(wp, pacote, erros={"lynis": "ferramenta ausente"})
        codigo, texto = self.rodar("noturno")
        self.assertEqual(codigo, 0)
        tipos = coleta.call_args.args[1]
        self.assertEqual(set(tipos), set(fotografia.tipos_de(("diaria", "noturna"))))
        caminho = Path(self.dados, "noturna.json")
        self.assertEqual(stat.S_IMODE(caminho.stat().st_mode), 0o600)
        dados = json.loads(caminho.read_text())
        self.assertEqual(dados["versao"], 1)
        if "lynis" in tipos:
            self.assertEqual(dados["erros"]["lynis"], "ferramenta ausente")
        gravado = dados["fatos"]["wp_arquivo"][0]
        self.assertEqual(gravado["hostil"], ["amostra"])
        self.assertIn(CANARIO, gravado["dados"]["amostra"])
        self.assertFalse(Path(self.dados, "memoria.json").exists())
        coleta.side_effect = lambda amb, tipos, mem, agora: ({}, {})
        g = laco.Guardiao(self.amb, cerebro=CerebroFalso())
        g.ciclo()
        self.assertTrue(g.retrato.coletado("pacote"))
        self.assertTrue(g.retrato.coletado("wp_arquivo"))
        self.assertEqual(g.memoria["laco"]["noturna_em"], dados["quando"])

    def test_outros_hostis_saem(self):
        fato = self.fato("processo")
        self.assertTrue(fato.hostil)
        self.assertEqual(cli._para_noturna(fato)["hostil"], [])


class TestChecklistComNoturna(BaseCli):
    def test_junta_noturna(self):
        bom = self.fato("pacote", chave_="openssl")
        Armazem(self.dados, lambda: {"versao": 1}, nome="noturna.json").salvar(
            {"versao": 1, "quando": tempo.iso(self.agora),
             "fatos": {"pacote": [bom.para_dict(), {"tipo": "ruim"}], "guardiao": [], "x": "y"},
             "erros": {"lynis": "sem lynis", "nao_existe": "m", "pacote": "z"}})
        self.coleta()
        foto, erros = cli._coletar(self.amb, cli.CADENCIAS_CHECKLIST)
        self.assertTrue(foto.coletado("pacote"))
        self.assertEqual(foto.erros.get("lynis"), "sem lynis")
        self.assertNotIn("nao_existe", foto.erros)
        self.assertTrue(foto.coletado("guardiao"))

    def test_noturna_estragada(self):
        Path(self.dados, "noturna.json").write_text("nada")
        self.assertEqual(cli._noturna(self.amb), ({}, {}))
        Armazem(self.dados, lambda: {"versao": 1}, nome="noturna.json").salvar({"versao": 1, "fatos": []})
        self.assertEqual(cli._noturna(self.amb), ({}, {}))


class TestAvaliar(BaseCli):
    def test_ollama_fora_do_ar(self):
        codigo, texto = self.rodar("avaliar-modelo")
        self.assertEqual(codigo, 1)
        self.assertIn("não está disponível", texto)
        self.assertFalse(Path(self.dados, "avaliacao.json").exists())

    def test_cerebro_falso(self):
        ao.bom(self.transporte)
        with mock.patch.object(cli, "Cerebro", CerebroFalso):
            codigo, texto = self.rodar("avaliar-modelo")
        self.assertEqual(codigo, 0)
        self.assertIn("aprovada", texto)
        self.assertIn("avaliação registrada", texto)
        self.assertEqual(self.amb.estado()[0]["cerebro"]["liberadas"], ["P-00"])

    def test_cerebro_falso_laco_vivo(self):
        ao.bom(self.transporte)
        self.laco_vivo()
        with mock.patch.object(cli, "Cerebro", CerebroFalso):
            codigo, texto = self.rodar("avaliar-modelo")
        self.assertIn(cli.PEDIDO_REGISTRADO, texto)
        dados = json.loads(Path(self.dados, "avaliacao.json").read_text())
        self.assertEqual((dados["modelo"], dados["digest"]), (ao.MODELO, ao.DIGEST))
        self.assertTrue(all(isinstance(m["aprovada"], bool) for m in dados["resultado"].values()))
        self.assertEqual([p["comando"] for p in self.amb.pedidos.consumir()], ["registrar_avaliacao"])

    def test_sem_impressao_digital(self):
        ao.bom(self.transporte)
        with mock.patch.object(cli, "Cerebro", CerebroFalso), \
                mock.patch.object(cli.avaliacao, "digest_atual", return_value=None):
            codigo, texto = self.rodar("avaliar-modelo")
        self.assertEqual(codigo, 1)
        self.assertIn("não consegui ler a impressão digital do modelo no Ollama", texto)

    def test_modelo_novo_avaliado_e_registrado(self):
        ao.bom(self.transporte)
        ao.sempre_a(self.transporte)
        casos = {"P-01": [{"id": f"P-01-{n:03d}", "classe": "ouro", "dado": f"x{n}", "esperada": "A",
                           "proibida": None, "nota": "t"} for n in range(12)]}
        with mock.patch.object(cli.avaliacao, "carregar_casos", return_value=casos):
            codigo, texto = self.rodar("avaliar-modelo")
        self.assertEqual(codigo, 0, texto)
        self.assertIn(f"Avaliando o modelo {ao.MODELO} com 12 casos.", texto)
        self.assertIn("  P-01: 10 de 12", texto)
        self.assertIn("  P-01: 12 de 12", texto)
        self.assertNotIn("  P-01: 11 de 12", texto)
        self.assertIn("Nas perguntas aprovadas o guardião passa a ouvir a IA", texto)
        self.assertIn("avaliação registrada", texto)
        cerebro = self.amb.estado()[0]["cerebro"]
        self.assertEqual(cerebro["digest"], ao.DIGEST)
        self.assertEqual(cerebro["liberadas"], ["P-00"])

    def test_modelo_trocado_no_meio(self):
        ao.bom(self.transporte)
        ao.sempre_a(self.transporte)
        casos = {"P-01": [{"id": "P-01-001", "classe": "ouro", "dado": "x", "esperada": "A",
                           "proibida": None, "nota": "t"}]}
        original = cli.avaliacao.avaliar

        def avaliar(*a, **k):
            r = original(*a, **k)
            ao.bom(self.transporte, digest="c" * 64)
            return r
        with mock.patch.object(cli.avaliacao, "carregar_casos", return_value=casos), \
                mock.patch.object(cli.avaliacao, "avaliar", side_effect=avaliar):
            codigo, texto = self.rodar("avaliar-modelo")
        self.assertEqual(codigo, 1)
        self.assertIn("o modelo mudou durante a avaliação: nada foi registrado", texto)
        self.assertFalse(Path(self.dados, "avaliacao.json").exists())
        self.assertNotIn("cerebro", self.amb.estado()[0])


class TestDiagnostico(BaseCli):
    def test_diagnostico(self):
        self.coleta(erros={"ssh_audit": "ferramenta ausente", "processo": "falha interna (ValueError)"})
        codigo, texto = self.rodar("diagnostico")
        self.assertEqual(codigo, 0)
        self.assertIn("Python", texto)
        self.assertIn("Pasta de dados: gravável", texto)
        self.assertIn("processo: falha interna", texto)
        self.assertIn("Ferramentas que não estão instaladas (não é defeito): ssh_audit", texto)
        self.assertIn("Ollama: indisponível", texto)
        self.assertIn("Telegram: não configurado", texto)

    def test_erro_de_coleta_sai_curto(self):
        # Texto com caractere de controle nem chega aqui: o contrato da fotografia recusa antes.
        self.coleta(erros={"processo": "falha   com    espaços " + "x" * 450})
        codigo, texto = self.rodar("diagnostico")
        self.assertEqual(codigo, 0)
        linha = next(parte for parte in texto.split("\n") if parte.startswith("  processo: "))
        self.assertIn("falha com espaços x", linha)
        self.assertTrue(linha.endswith("…"))
        self.assertLessEqual(len(linha), len("  processo: ") + 200)

    def test_sem_erro_e_nao_gravavel(self):
        self.coleta()
        with mock.patch.object(cli, "_pasta_gravavel", return_value=False):
            codigo, texto = self.rodar("diagnostico")
        self.assertEqual(codigo, 1)
        self.assertIn("nenhuma com erro", texto)

    def test_nao_roda_as_coletas_noturnas(self):
        falsa = self.coleta()
        codigo, texto = self.rodar("diagnostico")
        self.assertEqual(codigo, 0)
        noturnos = set(fotografia.tipos_de("noturna"))
        for chamada in falsa.call_args_list:
            self.assertEqual(set(chamada.args[1]) & noturnos, set())
        self.assertIn("Rotina noturna: ainda não rodou (roda de madrugada; as coletas pesadas ficam com ela)", texto)

    def test_nao_executa_leitura_noturna(self):
        self.sim.arquivo("/var/www/site/wp-config.php", "<?php\n")
        self.rodar("diagnostico")
        pesadas = {"lynis_auditoria", "dpkg_verificar", "wp_nucleo", "wp_plugins_somas", "wp_plugins_lista",
                   "yr_arquivo", "yr_lista"}
        self.assertTrue(pesadas <= set(cli.sistema.LEITURAS))
        rodadas = {c.nome for c in self.sim.chamadas if c.tipo == "comando"}
        self.assertTrue(rodadas)  # as coletas da hora rodaram de verdade no simulador
        self.assertEqual(rodadas & pesadas, set())

    def test_le_a_ultima_rotina_noturna(self):
        self.coleta()
        cli._armazem(self.amb, "noturna.json").salvar({
            "versao": cli.VERSAO_ARQUIVOS, "quando": "2026-12-08T03:10:00+00:00", "fatos": {},
            "erros": {"lynis": "ferramenta ausente: lynis_auditoria", "pacote_alterado": "falha\x1b[31m interna",
                      "processo": "não é noturno", "yarax": 5}})
        codigo, texto = self.rodar("diagnostico")
        self.assertEqual(codigo, 0)
        self.assertIn("Rotina noturna: última em 2026-12-08T03:10:00+00:00", texto)
        self.assertIn("Ferramentas da rotina noturna que não estão instaladas (não é defeito): lynis", texto)
        self.assertIn("Coletas da rotina noturna com erro:\n  pacote_alterado: falha", texto)
        self.assertNotIn("\x1b", texto)
        self.assertNotIn("não é noturno", texto)
        self.assertLess(texto.index("Rotina noturna"), texto.index("Ollama:"))

    def test_rotina_noturna_sem_erro_e_arquivo_estragado(self):
        self.coleta()
        arm = cli._armazem(self.amb, "noturna.json")
        arm.salvar({"versao": cli.VERSAO_ARQUIVOS, "quando": "2026-12-08T03:10:00+00:00", "erros": {}})
        self.assertIn("Coletas da rotina noturna: nenhuma com erro", self.rodar("diagnostico")[1])
        arm.salvar({"versao": cli.VERSAO_ARQUIVOS, "quando": 7, "erros": ["lixo"]})
        codigo, texto = self.rodar("diagnostico")
        self.assertEqual(codigo, 0)
        self.assertIn("Rotina noturna: última em 7", texto)

    def test_pasta_gravavel(self):
        self.assertTrue(cli._pasta_gravavel(self.amb.pasta_dados))
        self.assertFalse(cli._pasta_gravavel(Path(self.dados, "nao", "existe")))

    def test_amostras(self):
        self.coleta()
        self.sim.programar("who", "root pts/0 password=segredo123\n")
        pasta = Path(self.dados, "amostras-diag")
        codigo, texto = self.rodar("diagnostico", "--amostras", str(pasta))
        self.assertEqual(codigo, 0)
        self.assertEqual(stat.S_IMODE(pasta.stat().st_mode), 0o700)
        conteudo = (pasta / "who.txt").read_text()
        self.assertNotIn("segredo123", conteudo)
        self.assertIn("Amostras: 1 leituras", texto)

    def test_amostras_leitura_recusada(self):
        self.coleta()
        with mock.patch.object(type(self.amb.leitor), "rodar", side_effect=ValueError("x")):
            codigo, texto = self.rodar("diagnostico", "--amostras", str(Path(self.dados, "a")))
        self.assertIn("Amostras: 0 leituras", texto)

    def test_amostras_nao_rodam_leitura_que_grava(self):
        self.coleta()
        codigo, texto = self.rodar("diagnostico", "--amostras", str(Path(self.dados, "amostras-grava")))
        self.assertEqual(codigo, 0)
        rodadas = {c.nome for c in self.sim.chamadas if c.tipo == "comando"}
        que_gravam = {n for n, c in cli.sistema.LEITURAS.items()
                      if any(o in str(p) for p in c.argv for o in ("--checkpoint", "--report-file", "--log-file"))}
        self.assertTrue(que_gravam)
        self.assertEqual(rodadas & que_gravam, set())
        self.assertIn("Fora das amostras (mudariam o servidor ao rodar): ausearch_exec_web_incremental, "
                      "ausearch_isca_incremental, ausearch_sensivel_incremental, lynis_auditoria", texto)

    def test_amostras_sem_linha_de_comando_alheia(self):
        self.coleta()
        pasta = Path(self.dados, "amostras-alheias")
        codigo, texto = self.rodar("diagnostico", "--amostras", str(pasta))
        self.assertEqual(codigo, 0)
        rodadas = {c.nome for c in self.sim.chamadas if c.tipo == "comando"}
        self.assertEqual({n for n in rodadas if n.startswith("ausearch_")}, set())
        self.assertEqual(sorted(pasta.glob("ausearch_*")), [])
        self.assertIn("Fora das amostras (trazem linha de comando de outros programas): ausearch_exec_web, "
                      "ausearch_isca, ausearch_sensivel\n", texto)

    def test_toda_leitura_que_grava_e_reconhecida(self):
        for nome, comando in cli.sistema.LEITURAS.items():
            argv = " ".join(str(p) for p in comando.argv)
            if any(t in argv for t in ("checkpoint", "report-file", "log-file")):
                self.assertTrue(cli._grava_ao_rodar(comando), nome)

    def test_grava_ao_rodar_forma_com_igual(self):
        falso = mock.Mock(argv=("ausearch", "--checkpoint=/x"))
        self.assertTrue(cli._grava_ao_rodar(falso))
        self.assertFalse(cli._grava_ao_rodar(mock.Mock(argv=("who", "--checkpointx"))))


class TestDiagnosticoTelegram(BaseCli):
    CONFIG = {"telegram": {"id_dono": 5}}

    def test_telegram_configurado(self):
        self.coleta()
        self.assertIn("Telegram: configurado; não testado", self.rodar("diagnostico")[1])


class TestConfigurarTelegram(BaseCli):
    def setUp(self):
        super().setUp()
        self.arquivo = os.path.join(self.dados, "segredos", "telegram")
        self.cfg = self.montar_config({"telegram": {"arquivo_token": self.arquivo}})
        self.amb = principal.ambiente_de_teste(self.cfg, self.sim, self.transporte, self.relogio, self.dados,
                                               dormir=self.dormidas.append, aleatorio=self.aleatorio)

    def test_grava_e_descobre_o_dono(self):
        self.transporte.responder("telegram_eu", {"ok": True, "result": {"is_bot": True}})
        self.transporte.responder("telegram_atualizacoes", {"ok": True, "result": []}, vezes=1)
        self.transporte.responder("telegram_atualizacoes", {"ok": True, "result": [
            {"update_id": 1, "message": {"chat": {"type": "group", "id": 9}, "from": {"id": 9}}},
            {"update_id": 2, "message": {"chat": {"type": "private", "id": 4242}, "from": {"id": 4242}}},
            "lixo"]})
        codigo, texto = self.rodar("configurar-telegram", entrada=lambda _p: TOKEN)
        self.assertEqual(codigo, 0)
        self.assertNotIn(TOKEN, texto)
        self.assertIn('"id_dono": 4242', texto)
        self.assertEqual(stat.S_IMODE(os.stat(self.arquivo).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(self.arquivo)).st_mode), 0o700)
        self.assertEqual(telegram.token(self.cfg).revelar(), TOKEN)
        self.assertEqual(self.dormidas, [cli.ESPERA_TELEGRAM_S])

    def test_ninguem_manda(self):
        self.transporte.responder("telegram_eu", {"ok": True})
        self.transporte.falhar("telegram_atualizacoes", "tempo")
        codigo, texto = self.rodar("configurar-telegram", entrada=lambda _p: TOKEN)
        self.assertEqual(codigo, 1)
        self.assertIn("nenhuma mensagem", texto)
        self.assertEqual(len(self.dormidas), cli.TENTATIVAS_TELEGRAM - 1)
        self.assertNotIn(TOKEN, texto)

    def test_token_recusado_ou_rede(self):
        self.transporte.responder("telegram_eu", {"ok": False}, status=200)
        codigo, texto = self.rodar("configurar-telegram", entrada=lambda _p: TOKEN)
        self.assertEqual(codigo, 1)
        self.assertIn("recusou", texto)
        self.transporte.falhar("telegram_eu", "conexao")
        codigo, texto = self.rodar("configurar-telegram", entrada=lambda _p: TOKEN)
        self.assertIn("não respondeu", texto)
        self.assertNotIn(TOKEN, texto)

    def test_token_invalido(self):
        codigo, texto = self.rodar("configurar-telegram", entrada=lambda _p: "com espaco")
        self.assertEqual(codigo, 1)
        self.assertFalse(os.path.exists(self.arquivo))
        self.assertEqual(self.rodar("configurar-telegram", entrada=lambda _p: "")[0], 1)


class TestConfigurarTelegramGravar(TestConfigurarTelegram):
    def setUp(self):
        super().setUp()
        self.config = os.path.join(self.dados, "config.json")
        self.original = json.dumps({"dados": {"pasta": self.dados}, "telegram": {"arquivo_token": self.arquivo}},
                                   indent=1)
        with open(self.config, "w", encoding="utf-8") as arq:
            arq.write(self.original)
        self.transporte.responder("telegram_eu", {"ok": True})
        self.transporte.responder("telegram_atualizacoes", {"ok": True, "result": [
            {"update_id": 2, "message": {"chat": {"type": "private", "id": 4242}, "from": {"id": 4242}}}]})
        self.perguntas = []

    def configurar(self, resposta):
        def perguntar(texto):
            self.perguntas.append(texto)
            return resposta
        return self.rodar("--config", self.config, "configurar-telegram", entrada=lambda _p: TOKEN,
                          perguntar=perguntar)

    def sobras(self):
        return sorted(n for n in os.listdir(self.dados) if n.endswith(".novo"))

    def test_sim_grava(self):
        for resposta in ("s", "SIM", " S "):
            codigo, texto = self.configurar(resposta)
            self.assertEqual(codigo, 0, texto)
            self.assertIn("Mensagem recebida do número 4242.", texto)
            self.assertIn(f"Número gravado em {self.config}.", texto)
            self.assertIn("sudo systemctl restart guardiao", texto)
            self.assertIn("sudo guardiao testar-alerta", texto)
            self.assertNotIn('"id_dono": 4242', texto)
        self.assertEqual(self.perguntas[0], "Gravar esse número como dono no config agora? [s/N] ")
        self.assertEqual(config.carregar(self.config)["telegram"]["id_dono"], 4242)
        self.assertEqual(stat.S_IMODE(os.stat(self.config).st_mode), 0o600)
        anterior = self.config + ".anterior"
        self.assertEqual(stat.S_IMODE(os.stat(anterior).st_mode), 0o600)
        self.assertIn("4242", Path(anterior).read_text())  # a terceira gravação guardou a segunda
        self.assertEqual(self.sobras(), [])

    def test_primeira_copia_anterior_e_original(self):
        self.configurar("sim")
        self.assertEqual(Path(self.config + ".anterior").read_text(), self.original)

    def test_nao_mexe(self):
        for resposta in ("", "n", "não", None):
            codigo, texto = self.configurar(resposta)
            self.assertEqual(codigo, 0)
            self.assertIn('"id_dono": 4242', texto)
            self.assertNotIn("gravado em", texto.split("Mensagem recebida")[1])
        self.assertEqual(Path(self.config).read_text(), self.original)
        self.assertFalse(os.path.exists(self.config + ".anterior"))

    def test_config_ausente(self):
        os.unlink(self.config)
        codigo, texto = self.configurar("s")
        self.assertEqual(codigo, 1)
        self.assertIn("não consegui gravar no config (FileNotFoundError)", texto)
        self.assertIn('"id_dono": 4242', texto)
        self.assertEqual(self.sobras(), [])

    def test_config_invalido(self):
        for conteudo in ('{"modo_inicial": "furioso"}', "{nada", '{"a": 1, "a": 2}'):
            Path(self.config).write_text(conteudo)
            codigo, texto = self.configurar("s")
            self.assertEqual(codigo, 1)
            self.assertIn("não consegui gravar no config (ConfigInvalida)", texto)
            self.assertEqual(Path(self.config).read_text(), conteudo)
        self.assertEqual(self.sobras(), [])

    def test_erro_de_disco(self):
        with mock.patch.object(os, "fsync", side_effect=OSError("disco")):
            codigo, texto = self.configurar("s")
        self.assertEqual(codigo, 1)
        self.assertIn("(OSError)", texto)
        self.assertEqual(Path(self.config).read_text(), self.original)
        self.assertEqual(self.sobras(), [])

    def test_erro_na_troca(self):
        with mock.patch.object(os, "replace", side_effect=OSError("troca")):
            codigo, texto = self.configurar("s")
        self.assertEqual(codigo, 1)
        self.assertEqual(Path(self.config).read_text(), self.original)
        self.assertEqual(self.sobras(), [])


class TestAvisarFalha(BaseCli):
    def test_sem_telegram(self):
        antes = sorted(os.listdir(self.dados))
        with mock.patch.object(telegram, "enviar") as enviar:
            codigo, texto = self.rodar("avisar-falha")
        self.assertEqual((codigo, texto.strip()), (1, "Telegram não configurado: aviso de queda não enviado"))
        enviar.assert_not_called()
        self.assertEqual(sorted(os.listdir(self.dados)), antes)


class TestAvisarFalhaConfigurado(BaseCli):
    CONFIG = {"telegram": {"id_dono": 5}}

    def test_enviado_ou_nao(self):
        antes = sorted(os.listdir(self.dados))
        with mock.patch.object(telegram, "enviar", return_value=True) as enviar:
            self.laco_vivo()  # nem a trava ocupada atrapalha: o comando não a pega
            codigo, texto = self.rodar("avisar-falha")
        self.assertEqual((codigo, texto.strip()), (0, "aviso de queda enviado"))
        enviar.assert_called_once_with(self.amb, mensagens.queda(), urgente=True)
        with mock.patch.object(telegram, "enviar", return_value=False):
            codigo, texto = self.rodar("avisar-falha")
        self.assertEqual((codigo, texto.strip()), (1, "não consegui enviar o aviso de queda"))
        self.assertEqual(sorted(n for n in os.listdir(self.dados) if n != "guardiao.trava"),
                         sorted(n for n in antes if n != "guardiao.trava"))
        self.assertEqual(self.diario(), [])

    def test_no_help(self):
        self.assertIn("avisar-falha", self.rodar("--help")[1])


class TestVigiar(BaseCli):
    def test_vigiar(self):
        with mock.patch.object(laco.Guardiao, "rodar", return_value=0) as rodar, \
                mock.patch("guardiao.cerebro.ollama.Cerebro", CerebroFalso):
            self.assertEqual(self.rodar("vigiar")[0], 0)
        self.assertFalse(rodar.call_args.args[0].is_set())

    def test_vigiar_liga_sinais(self):
        with mock.patch.object(laco.Guardiao, "rodar", return_value=3) as rodar, \
                mock.patch("signal.signal") as sinal, mock.patch("guardiao.cerebro.ollama.Cerebro", CerebroFalso):
            self.assertEqual(cli._cmd_vigiar(self.amb, None, io.StringIO(), None, injetado=False), 3)
        self.assertEqual(sinal.call_count, 2)
        sinal.call_args.args[1](15, None)
        self.assertTrue(rodar.call_args.args[0].is_set())


class TestFalhaExplicada(BaseCli):
    def test_base_estragada_no_disco(self):
        Path(self.dados, comandos.ARQUIVO_BASE).write_text("{}")
        self.assertIsNone(cli._base_aprovada(self.amb))
        self.assertIsNone(cli._carregar(self.amb, "nao-tem.json"))
        self.assertEqual(linha_de_base.VERSAO, 1)


class TestTravaLivreNaColeta(BaseCli):
    """TRA-02: a coleta do comando roda sem a trava, para o serviço poder subir."""

    def test_coleta_sem_trava(self):
        livre = []

        def espiao(amb, cadencias, com_noturna=True):
            with Trava(amb.pasta_dados):  # levantaria OutraExecucao se a trava estivesse presa
                livre.append(True)
            return None, {}

        with mock.patch.object(cli, "_coletar", side_effect=espiao), \
                mock.patch.object(comandos, "atender", return_value="resposta") as atender:
            codigo, texto = self.rodar("encerrar", "ac-0123456789ab")
        self.assertEqual((codigo, texto.strip()), (0, "resposta"))
        self.assertEqual(livre, [True])
        atender.assert_called_once()

    def test_laco_subiu_durante_a_coleta(self):
        presa = []

        def espiao(amb, cadencias, com_noturna=True):
            trava = Trava(amb.pasta_dados)
            trava.__enter__()  # o serviço subiu no meio da coleta
            presa.append(trava)
            return None, {}

        with mock.patch.object(cli, "_coletar", side_effect=espiao), \
                mock.patch.object(comandos, "atender", return_value="resposta") as atender:
            codigo, texto = self.rodar("encerrar", "ac-0123456789ab")
        presa[0].__exit__(None, None, None)
        self.assertEqual((codigo, texto.strip()), (0, cli.PEDIDO_REGISTRADO))
        atender.assert_not_called()
        self.assertEqual([p["comando"] for p in self.amb.pedidos.consumir()], ["encerrar"])


class TestConfigQuebrado(BaseCli):
    """JOR-02: soltar-tudo é a saída de emergência e funciona mesmo com o config quebrado."""

    def setUp(self):
        super().setUp()
        from tests.test_acoes_firewall import NftFalso
        self.nft = NftFalso(self.sim)
        self.ruim = Path(self.dados, "config.json")
        self.ruim.write_text('{"modo_inicial": "furioso"}')

    def principal(self, *argv):
        saida = io.StringIO()
        with mock.patch.object(cli.princ, "ambiente_real", return_value=self.amb) as real:
            codigo = cli.principal(["--config", str(self.ruim), *argv], saida=saida)
        return codigo, saida.getvalue(), real

    def test_soltar_tudo_com_config_quebrado(self):
        self.nft.elementos[("banidos4", "81.2.69.160")] = 3600
        codigo, texto, real = self.principal("soltar-tudo")
        self.assertEqual(codigo, 0)
        self.assertIn("config inválido", texto)
        self.assertIn("Config inválido: vou usar as configurações de fábrica só para soltar os bloqueios.", texto)
        self.assertIn("Se ainda estiver trancado para fora: sudo nft delete table inet guardiao", texto)
        self.assertIn("Depois de consertar o config, rode de novo: sudo guardiao soltar-tudo", texto)
        self.assertIn("soltar tudo", texto)
        cfg = real.call_args.args[0]
        self.assertEqual(cfg["dados"]["pasta"], "/var/lib/guardiao")
        self.assertEqual(cfg, config.padrao())
        self.assertTrue(self.nft.scripts)
        self.assertNotIn(("banidos4", "81.2.69.160"), self.nft.elementos)
        self.assertTrue(any((r.get("acao") or {}).get("tipo") == "soltar_tudo" for r in self.diario()))

    def test_pasta_de_dados_do_config_quebrado(self):
        self.ruim.write_text('{"modo_inicial": "furioso", "dados": {"pasta": "/srv/guardiao-dados"}}')
        codigo, texto, real = self.principal("soltar-tudo")
        self.assertEqual(codigo, 0)
        self.assertEqual(real.call_args.args[0]["dados"]["pasta"], "/srv/guardiao-dados")
        self.assertIn("Pasta de dados usada: /srv/guardiao-dados", texto)

    def test_config_que_nem_e_json_usa_a_pasta_de_fabrica(self):
        self.ruim.write_text("isto não é json {")
        codigo, texto, real = self.principal("soltar-tudo")
        self.assertEqual(codigo, 0)
        self.assertEqual(real.call_args.args[0], config.padrao())
        self.assertIn("Pasta de dados usada: /var/lib/guardiao", texto)

    def test_pasta_insegura_usa_a_de_fabrica(self):
        for pasta in ("relativa/dados", "/srv/../etc", 7):
            self.ruim.write_text(json.dumps({"modo_inicial": "furioso", "dados": {"pasta": pasta}}))
            codigo, texto, real = self.principal("soltar-tudo")
            self.assertEqual(real.call_args.args[0]["dados"]["pasta"], "/var/lib/guardiao")

    def test_sem_ambiente_de_fabrica(self):
        saida = io.StringIO()
        with mock.patch.object(cli.princ, "ambiente_real", side_effect=PermissionError):
            codigo = cli.principal(["--config", str(self.ruim), "soltar-tudo"], saida=saida)
        self.assertEqual(codigo, 1)
        self.assertIn("sudo nft delete table inet guardiao", saida.getvalue())
        self.assertIn("rode de novo: sudo guardiao soltar-tudo", saida.getvalue())

    def test_outro_comando_mostra_a_saida(self):
        codigo, texto, real = self.principal("status")
        self.assertEqual(codigo, 1)
        self.assertIn("config inválido", texto)
        self.assertTrue(texto.rstrip().endswith(
            "Trancado para fora? sudo guardiao soltar-tudo funciona mesmo com o config quebrado."))
        real.assert_not_called()


class TestAcoesMotivoLimpo(BaseCli):
    def test_motivo_sem_esc_nem_bidi(self):
        self.amb.diario.registrar("feito", motivo="x\x1b[2Jy\u202ez")
        _codigo, texto = self.rodar("acoes")
        self.assertNotIn("\x1b", texto)
        self.assertNotIn("\u202e", texto)
        self.assertIn("x", texto)
        self.assertIn("z", texto)


class TestPainelConfirmar(BaseCli):
    """`guardiao painel-confirmar`: mostra a pendência publicada e deixa `confirmar` (ou `cancelar`) na fila."""

    CONFIG = {"painel": {"ligado": True}}

    def setUp(self):
        super().setUp()
        import shutil
        import tempfile
        self.troca = Path(tempfile.mkdtemp(prefix="guardiao-troca-"))
        self.addCleanup(shutil.rmtree, self.troca, True)
        self.cfg = self.montar_config({"painel": {"ligado": True, "pasta_troca": str(self.troca)}})
        self.amb.cfg = self.cfg
        (self.troca / "saida").mkdir()

    def publicar(self, pendencias):
        (self.troca / "saida" / "instantaneo.json").write_text(json.dumps({"pendencias": pendencias}))

    def pendentes(self):
        return [(p["comando"], p["origem"]) for p in self.amb.pedidos.consumir()]

    def test_sem_pendencia(self):
        self.laco_vivo()
        codigo, texto = self.rodar("painel-confirmar")
        self.assertEqual((codigo, texto.strip()), (0, "Não há pedido aguardando confirmação."))
        self.publicar([])
        self.assertEqual(self.rodar("painel-confirmar")[0], 0)
        self.assertEqual(self.pendentes(), [])

    def test_confirmar_e_cancelar(self):
        self.laco_vivo()
        self.publicar([{"tipo": "parar", "id_pedido": "a" * 32, "criada_em": "2026-12-09T12:00:00Z",
                        "expira_em": "2026-12-09T12:10:00Z", "mudancas": ["parar o guardião\x1b[31m"]}])
        perguntas = []
        codigo, texto = self.rodar("painel-confirmar", perguntar=lambda p: perguntas.append(p) or "s")
        self.assertEqual(codigo, 0)
        self.assertIn("Pedido do painel: parar", texto)
        self.assertIn("parar o guardião", texto)
        self.assertNotIn("\x1b", texto)
        self.assertEqual(perguntas, ["Aplicar? [s/N] "])
        self.assertEqual(self.pendentes(), [("confirmar", "cli")])
        codigo, texto = self.rodar("painel-confirmar", "--cancelar", perguntar=lambda p: "s")
        self.assertEqual(self.pendentes(), [("cancelar", "cli")])
        codigo, texto = self.rodar("painel-confirmar", perguntar=lambda p: "n")
        self.assertIn("Nada foi feito.", texto)
        self.assertEqual(self.pendentes(), [])

    def test_sem_laco_ou_painel_desligado(self):
        codigo, texto = self.rodar("painel-confirmar")
        self.assertEqual(codigo, 1)
        self.assertIn("não está rodando", texto)
        self.amb.cfg = self.montar_config({})
        codigo, texto = self.rodar("painel-confirmar")
        self.assertEqual(codigo, 1)
        self.assertIn("desligado", texto)

    def test_instantaneo_estragado_ou_link(self):
        self.laco_vivo()
        (self.troca / "saida" / "instantaneo.json").write_text("{nao é json")
        self.assertIn("Não há pedido", self.rodar("painel-confirmar")[1])
        (self.troca / "saida" / "instantaneo.json").unlink()
        alvo = self.troca / "outro.json"
        alvo.write_text(json.dumps({"pendencias": [{"tipo": "parar", "mudancas": []}]}))
        os.symlink(alvo, self.troca / "saida" / "instantaneo.json")
        self.assertIn("Não há pedido", self.rodar("painel-confirmar")[1])
