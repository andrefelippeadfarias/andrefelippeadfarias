"""O dia simulado (T9): o guardião DE VERDADE sobre um servidor de mentira.

Coletores (`fotografia.coletar` real), vigia, roteiros, política, executor, comandos e alertas são
os módulos reais; só a máquina (`SistemaSimulado`) e a rede (`TransporteSimulado`) são simuladas.
Os ajudantes de montagem estão em `tests/ajuda_dia.py`. Em todo cenário um canário único vai num
campo hostil e não pode aparecer em diário, diário de eventos, memoria.json nem estado.json; no
Telegram só aparece rotulado.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest

from guardiao import higiene, laco, modelos, principal
from tests import ajuda_dia as dia
from tests.base import Base
from tests.test_laco import CerebroFalso

PASTA_TOKEN = tempfile.mkdtemp(prefix="guardiao-token-dia-")
ARQUIVO_TOKEN = os.path.join(PASTA_TOKEN, "telegram")
IP_ATAQUE = "81.2.69.160"
IP_ATAQUE2 = "45.33.32.156"
IP_ATAQUE3 = "185.220.101.4"
IP_ATAQUE4 = "81.2.70.9"
IP_ADMIN = "198.51.100.7"
ESTRANHO = 999


def setUpModule():
    dia.gravar_token(ARQUIVO_TOKEN)


def tearDownModule():
    shutil.rmtree(PASTA_TOKEN, True)


class BaseDia(Base):
    CONFIG = {"telegram": {"id_dono": dia.DONO, "arquivo_token": ARQUIVO_TOKEN},
              "administradores": {"ips": ["198.51.100.0/24"]},
              "ssh": {"limiar_falhas": 4, "janela_s": 600},
              "web": {"pastas_upload": [dia.UPLOAD]},
              "vigia": {"hora_diaria": 23}}
    CANARIO = "CANARIOzz00"

    def setUp(self):
        super().setUp()
        self.nft = dia.servidor_basico(self)
        dia.telegram_pronto(self)
        self.cerebro = None
        self.g = None

    def guardiao(self, cerebro=None) -> laco.Guardiao:
        self.g = laco.Guardiao(self.amb, cerebro=cerebro)
        self.g.partida()
        return self.g

    def ciclo(self, segundos: float = 10) -> dict:
        self.avancar(segundos)
        return self.g.ciclo()

    def proteger(self):
        dia.entrar_em_proteger(self)

    def registros(self, nome, tipo=None) -> list:
        return [r for r in self.diario() if r["registro"] == nome
                and (tipo is None or (r.get("acao") or {}).get("tipo") == tipo)]

    def acoes(self, resumo) -> list:
        return [x[1:] for x in resumo["acoes"]]

    def tearDown(self):
        self.afirmar_canario_guardado()
        super().tearDown()

    def afirmar_canario_guardado(self):
        if self.g is not None:
            self.g.encerrar()
        gravado = dia.textos_gravados(self)
        self.assertTrue(gravado)
        self.assertNotIn(self.CANARIO, gravado)
        self.assertNotIn(dia.TOKEN, gravado)
        for texto in dia.mensagens_enviadas(self):
            self.assertNotIn(dia.TOKEN, texto)
            inicio = 0
            while (i := texto.find(self.CANARIO, inicio)) >= 0:
                abre = texto.rfind(f"{higiene.ROTULO}: «", 0, i)
                self.assertGreaterEqual(abre, 0, "canário sem rótulo no Telegram")
                self.assertNotIn("»", texto[abre:i], "canário fora do rótulo no Telegram")
                inicio = i + 1


class TestDiaSimulado(BaseDia):
    # 01 ---------------------------------------------------------------------------
    def test_01_observar_so_faria(self):
        self.CANARIO = "CANARIOssh01"
        self.guardiao()
        self.ciclo()  # o primeiro ciclo só marca a posição do journald
        dia.ataque_ssh(self, IP_ATAQUE, 5, self.CANARIO)
        r = self.ciclo()
        self.assertEqual(r["modo"], "observar")
        self.assertEqual(len(r["eventos"]), 1)
        self.assertEqual(self.acoes(r), [("bloquear_ip", "faria")])
        self.assertEqual([x["registro"] for x in self.registros("faria")], ["faria"])
        self.assertEqual(self.registros("feito", "bloquear_ip"), [])
        self.afirmar_zero_efeitos()
        self.assertEqual(self.nft.scripts, [])
        # DAC-01 não alerta na hora (catálogo: "entra no resumo diário"); o alerta sai no resumo.
        self.assertFalse(any("Força bruta" in t for t in dia.mensagens_enviadas(self)))
        dia.mensagens_do_dono(self, dia.atualizacao(self, 1, "/relatorio"))
        self.ciclo()
        resumo = dia.mensagens_enviadas(self)[-1]
        self.assertIn("Resumo diário", resumo)
        self.assertIn("Força bruta no SSH vinda de um IP", resumo)
        self.afirmar_zero_efeitos()

    # 02 ---------------------------------------------------------------------------
    def test_02_proteger_escalada_e_admin_negado(self):
        self.CANARIO = "CANARIOssh02"
        self.proteger()
        self.guardiao()
        self.ciclo()
        dia.ataque_ssh(self, IP_ATAQUE, 5, self.CANARIO)
        r = self.ciclo()
        self.assertEqual(r["modo"], "proteger")
        self.assertEqual(self.acoes(r), [("bloquear_ip", "feito")])
        self.assertEqual(self.nft.elementos[("banidos4", IP_ATAQUE)], 3600)
        # o prazo vence: o kernel tira o elemento, a manutenção concilia
        self.avancar(3600)
        del self.nft.elementos[("banidos4", IP_ATAQUE)]
        r = self.ciclo(60)
        self.assertIn("media", r["cadencias"])
        self.assertEqual(len(self.registros("expirado", "bloquear_ip")), 1)
        dia.ataque_ssh(self, IP_ATAQUE, 5, self.CANARIO)
        r = self.ciclo()
        self.assertEqual(self.acoes(r), [("bloquear_ip", "feito")])
        self.assertEqual(self.nft.elementos[("banidos4", IP_ATAQUE)], 86400)
        feitos = self.registros("feito", "bloquear_ip")
        self.assertEqual([f["acao"]["parametros"]["duracao"] for f in feitos], ["1h", "24h"])
        # o administrador erra a senha: negado pela política
        dia.ataque_ssh(self, IP_ADMIN, 5, self.CANARIO)
        r = self.ciclo()
        self.assertEqual(self.acoes(r), [("bloquear_ip", "negado")])
        negado = self.registros("negado", "bloquear_ip")
        self.assertEqual([n["motivo"] for n in negado], ["admin_protegido"])
        self.assertNotIn(("banidos4", IP_ADMIN), self.nft.elementos)

    # 03 ---------------------------------------------------------------------------
    def test_03_linha_forjada_ignorada(self):
        self.CANARIO = "CANARIOssh03"
        self.proteger()
        self.guardiao()
        self.ciclo()
        dia.linha_forjada(self, IP_ATAQUE, 10, self.CANARIO)
        r = self.ciclo()
        self.assertEqual(len(self.sim.comandos("journal_ssh")), 1)  # a linha forjada foi lida
        # Nenhum evento de SSH nem ação sobre o IP: a linha não vale como falha do sshd. O que sobra
        # é o aviso de entradas forjadas (DIN-06, motivo "forjadas"), que só alerta.
        eventos = [x["depois"] for x in self.g.eventos.ultimos(100) if x["registro"] == "evento"]
        self.assertEqual([(e["detector"], e["resumo"]["motivos"]) for e in eventos], [("DIN-06", ["forjadas"])])
        self.assertEqual(self.acoes(r), [("alertar", "feito")])
        self.assertEqual(self.registros("intencao", "bloquear_ip"), [])
        self.assertNotIn(IP_ATAQUE, dia.textos_gravados(self))
        self.afirmar_zero_efeitos()
        dia.ataque_ssh(self, IP_ATAQUE, 3, self.CANARIO)  # 3 verdadeiras < limiar 4: as 10 forjadas não somaram
        r = self.ciclo()
        self.assertEqual(r["eventos"], [])
        self.afirmar_zero_efeitos()

    # 04 ---------------------------------------------------------------------------
    def test_04_php_em_upload_quarentena_e_desfazer(self):
        self.CANARIO = "CANARIOphp04"
        conteudo = f"<?php /* {self.CANARIO} */ system($_GET['c']); ?>\n".encode()
        self.proteger()
        self.guardiao()
        self.ciclo()
        caminho = dia.php_em_upload(self, "foto.php", conteudo)
        r = self.ciclo(900)  # cadência lenta
        quarentena = [x for x in r["acoes"] if x[1] == "quarentena_arquivo"]
        self.assertEqual([x[2] for x in quarentena], ["feito"])
        self.assertFalse(self.sim.existe(caminho))
        self.assertTrue(any("Executável ou PHP em pasta de upload" in t for t in dia.mensagens_enviadas(self)))
        dia.mensagens_do_dono(self, dia.atualizacao(self, 7, f"/liberar {quarentena[0][0]}"))
        self.ciclo()
        self.assertTrue(self.sim.existe(caminho))
        self.assertEqual(self.sim.conteudo(caminho), conteudo)
        self.assertEqual(len(self.registros("desfeito", "quarentena_arquivo")), 1)
        self.assertTrue(dia.mensagens_enviadas(self)[-1].startswith("desfazer: "))

    # 05 ---------------------------------------------------------------------------
    def test_05_processo_em_tmp_cerebro_agrava_e_encerra(self):
        self.CANARIO = "CANARIOproc05"
        self.proteger()
        cerebro = CerebroFalso({"P-01": "C", "P-02": "A"})
        self.guardiao(cerebro)
        self.ciclo()
        dia.processo_suspeito(self, 5555, f"/tmp/.x/sh -c {self.CANARIO}", socket=False)
        r = self.ciclo()
        self.assertEqual([self.g.eventos.ultimos(10)[0]["depois"]["detector"]], ["DPR-01"])
        self.assertEqual([x for x in self.acoes(r) if x[0] != "alertar"],
                         [("coletar_evidencias", "feito"), ("congelar_processo", "feito")])
        self.assertEqual(self.sim.processos[5555].estado, "parado")
        self.assertEqual(r["perguntas"], 1)
        while self.g.atender_cerebro():
            pass
        r = self.ciclo()  # P-01 = C (duas leituras): pede P-02
        self.assertEqual(r["perguntas"], 1)
        while self.g.atender_cerebro():
            pass
        r = self.ciclo()
        self.assertEqual(cerebro.pedidos, ["P-01", "P-02"])
        self.assertIn(("encerrar_processo", "feito"), self.acoes(r))
        self.assertEqual(self.sim.processos[5555].estado, "morto")
        decisao = [x["depois"] for x in self.g.eventos.ultimos(100) if x["registro"] == "decisao"][-1]
        self.assertEqual((decisao["gravidade_regra"], decisao["gravidade_final"]), ("alta", "critica"))
        evidencias = os.listdir(os.path.join(self.dados, "evidencias"))
        self.assertTrue(any(n.endswith(".json") for n in evidencias))

    # 06 ---------------------------------------------------------------------------
    def test_06_ollama_fora_do_ar_vale_a_regra(self):
        self.CANARIO = "CANARIOproc06"
        self.proteger()
        self.transporte.falhar("ollama_gerar", "conexao")
        self.transporte.falhar("ollama_versao", "conexao")
        self.guardiao()  # cérebro de verdade, com o Ollama fora do ar
        self.ciclo()
        dia.processo_suspeito(self, 5555, f"/tmp/.x/sh -c {self.CANARIO}", socket=False)
        dia.processo_suspeito(self, 6666, f"/tmp/.y/sh -i {self.CANARIO}", inicio=4100, exe="/tmp/.y/sh", socket=True)
        r = self.ciclo()
        detectores = sorted({x["depois"]["detector"] for x in self.g.eventos.ultimos(100) if x["registro"] == "evento"})
        self.assertIn("DPR-04", detectores)
        while self.g.atender_cerebro():
            pass
        for _ in range(3):
            self.ciclo()
        # 5555 (só DPR-01, alta): a regra manda evidência, congelar e alertar; sem cérebro, nada além.
        self.assertEqual(self.sim.processos[5555].estado, "parado")
        self.assertEqual(self.sim.processos[5555].sinais, ["SIGSTOP"])
        # 6666 (shell em socket, DPR-04 crítica pela regra): encerrado sem perguntar ao cérebro.
        self.assertEqual(self.sim.processos[6666].estado, "morto")
        encerrados = {f["acao"]["alvo"]["pid"] for f in self.registros("feito", "encerrar_processo")}
        self.assertEqual(encerrados, {6666})
        self.assertFalse([d for d in (x["depois"] for x in self.g.eventos.ultimos(100) if x["registro"] == "decisao")
                          if d["origem"] != "regra"])
        self.assertEqual(self.g.aguardando, {})

    # 07 ---------------------------------------------------------------------------
    def test_07_dois_erros_do_nft_abrem_o_disjuntor(self):
        self.CANARIO = "CANARIOssh07"
        self.proteger()
        self.guardiao()
        self.ciclo()
        dia.ataque_ssh(self, IP_ATAQUE, 5, self.CANARIO)
        self.assertEqual(self.acoes(self.ciclo()), [("bloquear_ip", "feito")])
        self.nft.recusar = True
        dia.ataque_ssh(self, IP_ATAQUE2, 5, self.CANARIO)
        self.assertEqual(self.acoes(self.ciclo()), [("bloquear_ip", "falhou")])
        dia.ataque_ssh(self, IP_ATAQUE3, 5, self.CANARIO)
        self.assertEqual(self.acoes(self.ciclo()), [("bloquear_ip", "falhou")])
        self.assertEqual(principal.modo_efetivo(self.amb), "contencao")
        self.nft.recusar = False
        r = self.ciclo()
        self.assertEqual(r["modo"], "contencao")
        enviadas = dia.mensagens_enviadas(self)
        self.assertTrue(any("Não consegui bloquear" in t for t in enviadas))
        self.assertTrue(any("entrou em modo de contenção" in t for t in enviadas))
        scripts = len(self.nft.scripts)
        dia.ataque_ssh(self, IP_ATAQUE4, 5, self.CANARIO)
        r = self.ciclo()
        self.assertEqual(self.acoes(r), [("bloquear_ip", "negado")])
        self.assertEqual(self.registros("negado", "bloquear_ip")[-1]["motivo"], "modo_contencao")
        self.assertEqual(len(self.nft.scripts), scripts)
        dia.mensagens_do_dono(self, dia.atualizacao(self, 3, f"/desbloquear {IP_ATAQUE}"))
        self.ciclo()
        self.assertNotIn(("banidos4", IP_ATAQUE), self.nft.elementos)
        self.assertTrue(dia.mensagens_enviadas(self)[-1].startswith("desbloquear: "))
        self.assertEqual(len(self.registros("feito", "desbloquear_ip")), 1)

    # 09 ---------------------------------------------------------------------------
    def test_09_comandos_do_telegram(self):
        self.CANARIO = "CANARIOtg09"
        self.proteger()
        self.guardiao()
        self.ciclo()
        dia.ataque_ssh(self, IP_ATAQUE, 5, self.CANARIO)
        self.ciclo()
        self.assertIn(("banidos4", IP_ATAQUE), self.nft.elementos)
        antes = len(dia.mensagens_enviadas(self))
        desbloquear = dia.atualizacao(self, 12, f"/desbloquear {IP_ATAQUE}")
        dia.mensagens_do_dono(
            self,
            dia.atualizacao(self, 10, "/status"),
            dia.atualizacao(self, 11, "/ajuda"),
            desbloquear,
            dia.atualizacao(self, 13, f"/desbloquear {IP_ATAQUE2} {self.CANARIO}", de=ESTRANHO, chat=ESTRANHO),
            dia.atualizacao(self, 14, "/soltar_tudo", chat=-100123, tipo="group"),
            dia.atualizacao(self, 15, "/parar", idade=121),
        )
        self.ciclo()
        novas = dia.mensagens_enviadas(self)[antes:]
        self.assertEqual(len(novas), 3, novas)
        self.assertTrue(novas[0].startswith("Situação do guardião"))
        self.assertTrue(novas[1].startswith("Comandos que o guardião entende"))
        self.assertTrue(novas[2].startswith("desbloquear: "))
        self.assertNotIn(("banidos4", IP_ATAQUE), self.nft.elementos)
        self.assertEqual(len(self.registros("feito", "desbloquear_ip")), 1)
        self.assertFalse(self.amb.arquivo_parar.exists())
        self.assertEqual(self.registros("feito", "soltar_tudo"), [])
        self.assertEqual(self.amb.memoria()["telegram"]["ultimo_id"], 15)
        # a mesma mensagem chega de novo: não é atendida outra vez
        dia.mensagens_do_dono(self, desbloquear)
        self.ciclo()
        self.assertEqual(len(dia.mensagens_enviadas(self)), antes + 3)
        self.assertEqual(len(self.registros("intencao", "desbloquear_ip")), 1)

    # 10 ---------------------------------------------------------------------------
    def test_10_arquivo_parar(self):
        self.CANARIO = "CANARIOssh10"
        self.proteger()
        self.guardiao()
        self.ciclo()
        self.amb.arquivo_parar.touch()
        chamadas = len(self.sim.chamadas)
        dia.ataque_ssh(self, IP_ATAQUE, 5, self.CANARIO)
        dia.processo_suspeito(self, 5555, f"/tmp/.x/sh -c {self.CANARIO}", socket=True)
        for _ in range(3):
            r = self.ciclo(60)
            self.assertEqual((r["modo"], r["cadencias"], r["eventos"], r["acoes"]), ("parado", [], [], []))
        self.assertEqual(self.sim.chamadas[chamadas:], [])  # nada coletado, nada feito
        self.assertEqual(self.sim.processos[5555].estado, "vivo")
        self.assertEqual(self.registros("intencao"), [])
        dia.mensagens_do_dono(self, dia.atualizacao(self, 20, "/retomar"))
        r = self.ciclo()
        self.assertFalse(self.amb.arquivo_parar.exists())
        self.assertEqual(principal.modo_efetivo(self.amb), "proteger")
        self.assertTrue(any(t.startswith("retomado: modo proteger") for t in dia.mensagens_enviadas(self)))
        r = self.ciclo()
        self.assertEqual(r["modo"], "proteger")



class TestAdminAprendido(BaseDia):
    """TRA-01: o IP de administrador aprendido por chave entra no firewall no mesmo ciclo."""

    CONFIG = {**BaseDia.CONFIG, "administradores": {"ips": ["198.51.100.0/24"], "usuarios": ["ana"]}}
    IP_NOVO = "203.0.113.9"

    def test_proteger_recria_com_o_admin_novo(self):
        self.CANARIO = "CANARIOadm01"
        self.proteger()
        self.guardiao()
        self.ciclo()
        self.assertTrue(self.g._foto_atual().de("tabela_guardiao")[0].dados.get("presente"))
        scripts = len(self.nft.scripts)
        dia.login_por_chave(self, self.IP_NOVO, "ana")
        r = self.ciclo()
        self.assertIn(self.IP_NOVO, self.g.memoria["vigia"]["ips_admin"])
        self.assertNotIn("DIN-02", [e.detector for e in self.g._ciclo["_novos"]])
        self.assertIn(("recriar_tabela", "feito"), self.acoes(r))
        novos = self.nft.scripts[scripts:]
        self.assertEqual(len(novos), 1)
        self.assertRegex(novos[0], r"add element inet guardiao admins4 \{[^}]*" + self.IP_NOVO.replace(".", r"\."))
        r = self.ciclo()  # nada mudou: não recria de novo
        self.assertEqual(len(self.nft.scripts), scripts + 1)

    def test_observar_nao_envia_nada(self):
        self.CANARIO = "CANARIOadm02"
        self.guardiao()
        self.ciclo()
        dia.login_por_chave(self, self.IP_NOVO, "ana")
        r = self.ciclo()
        self.assertIn(self.IP_NOVO, self.g.memoria["vigia"]["ips_admin"])
        self.assertNotIn("recriar_tabela", [x[0] for x in self.acoes(r)])
        self.assertEqual(self.nft.scripts, [])


class TestSaidaDeEmergencia(BaseDia):
    """JOR-02: tabela apagada pelo console, parar, soltar-tudo e retomar: o IP não volta bloqueado."""

    def preparar(self):
        self.CANARIO = "CANARIOemg01"
        self.sim.programar("nft_tudo", '{"nftables": [{"metainfo": {}}]}')  # o nft existe
        self.proteger()
        self.guardiao()
        self.ciclo()
        dia.ataque_ssh(self, IP_ATAQUE, 5, self.CANARIO)
        self.assertEqual(self.acoes(self.ciclo()), [("bloquear_ip", "feito")])
        # o dono, trancado para fora, roda pelo console: nft delete table inet guardiao
        self.nft.tabela = False
        self.nft.elementos = {}
        from guardiao import comandos
        self.atender = lambda comando: comandos.atender(self.amb, self.g.executor, comando, {}, "cli",
                                                        memoria=self.amb.memoria())
        self.atender("parar")
        self.assertEqual(principal.modo_efetivo(self.amb), "parado")
        self.g.encerrar()
        return len(self.nft.scripts)

    def test_soltar_tudo_e_retomar(self):
        scripts = self.preparar()
        self.atender("soltar_tudo")
        self.atender("retomar")
        self.assertEqual(principal.modo_efetivo(self.amb), "proteger")
        r = self.ciclo(60)
        self.assertIn(("recriar_tabela", "feito"), self.acoes(r))
        novos = "\n".join(self.nft.scripts[scripts:])
        self.assertIn("add table inet guardiao", novos)
        self.assertNotIn(IP_ATAQUE, novos)
        self.assertNotIn(("banidos4", IP_ATAQUE), self.nft.elementos)
        self.assertEqual(self.registros("reaplicado", "bloquear_ip"), [])

    def test_sem_soltar_tudo_o_bloqueio_volta(self):
        scripts = self.preparar()
        self.atender("retomar")
        r = self.ciclo(60)
        self.assertIn(("recriar_tabela", "feito"), self.acoes(r))
        self.assertIn(IP_ATAQUE, "\n".join(self.nft.scripts[scripts:]))
        self.assertIn(("banidos4", IP_ATAQUE), self.nft.elementos)
        self.assertEqual(len(self.registros("reaplicado", "bloquear_ip")), 1)


class TestCongelamentoPonta(BaseDia):
    """Congelamento de ponta a ponta: binário apagado só alerta, crítico recongela, prazo do config."""

    def processo_apagado(self, pid=6100, inicio=4100):
        base = f"/proc/{pid}"
        self.sim.arquivo(base + "/stat", dia._stat(pid, inicio, "S"))
        self.sim.arquivo(base + "/status", "Uid:\t1000\t1000\t1000\t1000\nVmRSS:\t 42 kB\n")
        self.sim.arquivo(base + "/cmdline", f"/srv/app/bin/servico\x00{self.CANARIO}\x00".encode())
        self.sim.arquivo(base + "/comm", "servico\n")
        self.sim.arquivo(base + "/cgroup", "0::/system.slice/app.service\n")
        self.sim.link(base + "/exe", "/srv/app/bin/servico (deleted)")
        self.sim.link(base + "/cwd", "/srv/app")
        for fd in ("0", "1", "2"):
            self.sim.link(f"{base}/fd/{fd}", "/dev/null")
        self.sim.processo(pid, inicio)

    def test_binario_apagado_de_usuario_comum_so_alerta(self):
        self.CANARIO = "CANARIOapag01"
        self.proteger()
        self.guardiao()
        self.ciclo()
        antes = len(dia.mensagens_enviadas(self))
        self.processo_apagado()
        r = self.ciclo()
        eventos = [x["depois"] for x in self.g.eventos.ultimos(50) if x["registro"] == "evento"]
        self.assertEqual([(e["detector"], e["gravidade"]) for e in eventos], [("DPR-02", "media")])
        self.assertIn(("alertar", "feito"), self.acoes(r))
        self.assertNotIn("congelar_processo", [a for a, _r in self.acoes(r)])
        self.assertEqual(self.registros("feito", "congelar_processo"), [])
        self.assertEqual(self.sim.processos[6100].estado, "vivo")
        self.assertGreater(len(dia.mensagens_enviadas(self)), antes)

    def isca_lida(self, pid, exe, serie):
        """Texto bruto do ausearch com uma leitura da isca pelo processo `pid` (série `serie`)."""
        linhas = self.amostra("reais/auditd/ausearch-isca-bruto.txt").decode().split("\n")
        antigo = "\n".join(l for l in linhas if ":557)" not in l)
        evento = "\n".join(l for l in linhas if ":557)" in l)
        evento = (evento.replace(":557)", f":{serie})").replace("pid=22456", f"pid={pid}")
                  .replace('exe="/usr/bin/head"', f'exe="{exe}"').replace("1796779074.334", "1796779999.000"))
        return antigo, antigo + "\n" + evento + "\n"

    def programar_auditd(self, isca):
        self.sim.programar("auditctl_estado", self.amostra("reais/auditd/auditctl-s.txt").decode())
        self.sim.programar("auditctl_regras", self.amostra("reais/auditd/auditctl-l.txt").decode())
        self.sim.programar("ausearch_isca", isca)
        self.sim.programar("ausearch_sensivel", "", codigo=1)
        self.sim.programar("ausearch_exec_web", "", codigo=1)

    def test_critico_recongela_depois_do_prazo(self):
        self.CANARIO = "CANARIOcrit01"
        antigo, com_isca = self.isca_lida(5555, "/tmp/.x/sh", 900)
        self.programar_auditd(antigo)
        self.proteger()
        self.guardiao()
        self.ciclo()
        dia.processo_suspeito(self, 5555, f"/tmp/.x/sh -c {self.CANARIO}", socket=False)
        r = self.ciclo()
        self.assertIn(("congelar_processo", "feito"), self.acoes(r))
        self.assertEqual(self.sim.processos[5555].estado, "parado")
        for _ in range(62):  # passa o prazo de 1 hora: o processo é solto
            self.ciclo(60)
        self.assertEqual(self.sim.processos[5555].estado, "vivo")
        self.assertEqual(len(self.registros("desfeito", "congelar_processo")), 1)
        self.programar_auditd(com_isca)  # agora o mesmo processo lê a isca: crítico
        r = self.ciclo()
        eventos = [x["depois"] for x in self.g.eventos.ultimos(50) if x["registro"] == "evento"]
        self.assertIn(("DAU-01", "critica"), [(e["detector"], e["gravidade"]) for e in eventos])
        self.assertIn(("congelar_processo", "feito"), self.acoes(r))
        self.assertEqual(len(self.registros("feito", "congelar_processo")), 2)
        self.assertEqual(self.sim.processos[5555].estado, "parado")


class TestPrazoDoConfig(BaseDia):
    """congelamento.prazo "15min": o congelamento sai com 15 minutos e é solto aos 16."""

    CONFIG = {**BaseDia.CONFIG, "congelamento": {"prazo": "15min"}}

    def test_prazo_de_15_minutos(self):
        self.CANARIO = "CANARIOprz01"
        self.proteger()
        self.guardiao()
        self.ciclo()
        dia.processo_suspeito(self, 5555, f"/tmp/.x/sh -c {self.CANARIO}", socket=False)
        r = self.ciclo()
        self.assertIn(("congelar_processo", "feito"), self.acoes(r))
        (feito,) = self.registros("feito", "congelar_processo")
        self.assertEqual(feito["acao"]["parametros"]["duracao"], "15min")
        for _ in range(14):
            self.ciclo(60)
        self.assertEqual(self.sim.processos[5555].estado, "parado")  # aos 14 minutos ainda não
        self.ciclo(120)  # 16 minutos
        self.assertEqual(self.sim.processos[5555].estado, "vivo")
        self.assertEqual(len(self.registros("desfeito", "congelar_processo")), 1)


class TestDiaSimuladoReinicio(BaseDia):
    """O primeiro bloqueio já é de 24 h, para o reinício ver um bloqueio de 24 h feito há 3 h."""

    CONFIG = {**BaseDia.CONFIG, "bloqueio": {"primeiro": "24h"}}

    # 08 ---------------------------------------------------------------------------
    def test_08_reinicio_reaplica_o_restante(self):
        self.CANARIO = "CANARIOssh08"
        self.proteger()
        self.guardiao()
        self.ciclo()
        dia.ataque_ssh(self, IP_ATAQUE, 5, self.CANARIO)
        self.assertEqual(self.acoes(self.ciclo()), [("bloquear_ip", "feito")])
        self.assertEqual(self.nft.elementos[("banidos4", IP_ATAQUE)], 86400)
        self.g.encerrar()
        # três horas depois o servidor reinicia: tabela do guardião vazia e boot_id novo
        self.avancar(3 * 3600 - 10)
        dia.reiniciar(self, "1b5e6c1e-7a11-4000-8000-000000000002")
        self.guardiao()
        r = self.ciclo()
        self.assertIn(("recriar_tabela", "feito"), self.acoes(r))
        restam = self.nft.elementos[("banidos4", IP_ATAQUE)]
        self.assertEqual(restam, 21 * 3600)
        self.assertIn(f"add element inet guardiao banidos4 {{ {IP_ATAQUE} timeout {21 * 3600}s }}", self.nft.scripts[-1])
        reaplicado = self.registros("reaplicado", "bloquear_ip")
        self.assertEqual(len(reaplicado), 1)
        self.assertEqual(reaplicado[0]["depois"], {"restam_s": 21 * 3600})


if __name__ == "__main__":  # pragma: no cover
    unittest.main()


class TestClienteIAPonta(BaseDia):
    """1.2: programa estranho da conta do site conversando com o Ollama local, em modo observar."""

    def test_estranho_na_ia_local_so_faria_congelar(self):
        self.CANARIO = "CANARIOia01"
        self.guardiao()
        self.ciclo()
        pid, inicio = 6200, 4200
        dia.processo_suspeito(self, pid, f"python3 /tmp/x.py {self.CANARIO}", inicio=inicio, exe="/usr/bin/python3",
                              socket=False)
        self.sim.arquivo(f"/proc/{pid}/status", "Uid:\t33\t33\t33\t33\nVmRSS:\t 42 kB\n")
        self.sim.programar("ss_escutando", 'tcp   LISTEN 0      4096       127.0.0.1:11434      0.0.0.0:*    '
                                           'users:(("ollama",pid=900,fd=3)) uid:998 ino:1 sk:1\n')
        self.sim.programar("ss_conexoes", f'0      0          127.0.0.1:40001   127.0.0.1:11434 '
                                          f'users:(("python3",pid={pid},fd=21))\n')
        r = self.ciclo()
        self.assertEqual(r["modo"], "observar")
        eventos = [x["depois"] for x in self.g.eventos.ultimos(50) if x["registro"] == "evento"]
        dia02 = [e for e in eventos if e["detector"] == "DIA-02"]
        self.assertEqual([(e["entidade"]["pid"], e["gravidade"]) for e in dia02], [(pid, "alta")])
        faria = [x["acao"] for x in self.registros("faria", "congelar_processo")]
        self.assertTrue(any(a["alvo"]["pid"] == pid for a in faria))
        self.assertEqual(self.registros("feito", "congelar_processo"), [])
        self.assertEqual(self.sim.processos[pid].estado, "vivo")
        self.afirmar_zero_efeitos()
