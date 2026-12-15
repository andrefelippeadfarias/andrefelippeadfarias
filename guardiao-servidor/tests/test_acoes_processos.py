"""Ações sobre processos e sessões, no sistema simulado."""

from __future__ import annotations

import unittest
from unittest import mock

from guardiao import modelos, principal, tempo
from guardiao.acoes import processos
from guardiao.sistema import Saida
from tests.base import Base

LETRAS = {"vivo": "S", "parado": "T"}


def linha_stat(pid: int, inicio: int, letra: str, comm: str = "php-fpm") -> str:
    return f"{pid} ({comm}) {letra} " + " ".join(["0"] * 18 + [str(inicio)] + ["0"] * 5) + "\n"


class BaseProcessos(Base):
    CONFIG = {"administradores": {"ips": ["198.51.100.0/24"]}, "telegram": {"id_dono": 1}}

    def setUp(self):
        super().setUp()
        self.amb.dormir = self.dormir_e_sincronizar

    def dormir_e_sincronizar(self, segundos):
        self.dormidas.append(segundos)
        self.sincronizar()

    def sincronizar(self):
        """Faz /proc/<pid>/stat refletir a tabela de processos falsos."""
        for pid, p in self.sim.processos.items():
            caminho = f"/proc/{pid}/stat"
            if p.estado == "morto":
                if self.sim.existe(caminho):
                    self.sim.caminho(caminho).unlink()
            else:
                self.sim.arquivo(caminho, linha_stat(pid, p.inicio, LETRAS[p.estado]))

    def proteger(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = tempo.iso(self.agora)
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")

    def acao(self, tipo="congelar_processo", pid=4242, inicio=99, boot=None, origem="dono"):
        return modelos.nova_acao(tipo, {"pid": pid, "inicio": inicio, "boot_id": boot or self.sim.boot_id},
                                 {"duracao": "1h"} if tipo == "congelar_processo" else {}, "" if origem == "dono" else "ev-0123456789ab", origem, tempo.iso(self.agora))

    def processo(self, pid=4242, inicio=99, **kw):
        p = self.sim.processo(pid, inicio=inicio, **kw)
        self.sincronizar()
        return p

    def registros(self):
        return [r["registro"] for r in self.diario()]


class TestObservar(BaseProcessos):
    def test_observar_so_registra_faria(self):
        self.processo()
        for funcao, tipo, origem in ((processos.congelar, "congelar_processo", "dono"),
                                     (processos.encerrar, "encerrar_processo", "dono"),
                                     (processos.descongelar, "congelar_processo", "regra")):
            self.assertEqual(funcao(self.amb, self.acao(tipo, origem=origem)), "faria")
        sessao = modelos.nova_acao("encerrar_sessao", {"sessao": "7", "usuario": "www-data"}, {}, "", "dono",
                                   tempo.iso(self.agora))
        self.assertEqual(processos.encerrar_sessao(self.amb, sessao), "faria")
        self.assertEqual(self.registros(), ["intencao", "faria"] * 4)
        self.afirmar_zero_efeitos()

    def test_descongelar_do_dono_vale_em_observar_e_parado(self):
        # JOR-04: desfazer pedido pelo dono vale em qualquer modo
        for parar in (False, True):
            if parar:
                self.amb.arquivo_parar.touch()
            self.processo(estado="parado")
            self.assertEqual(processos.descongelar(self.amb, self.acao(origem="regra"), em_qualquer_modo=True),
                             "desfeito")
            self.assertEqual(self.sim.processos[4242].estado, "vivo")
            self.sim.processo(4242, inicio=99, estado="parado")
            self.sincronizar()
            self.assertEqual(processos.descongelar(self.amb, self.acao(origem="dono")), "desfeito")
            self.assertEqual(processos.descongelar(self.amb, self.acao(origem="regra")), "faria")  # automático: não

    def test_acoes(self):
        self.assertEqual(processos.ACOES["congelar_processo"], (processos.congelar, processos.descongelar))
        self.assertEqual(processos.ACOES["encerrar_processo"], (processos.encerrar, None))
        self.assertEqual(processos.ACOES["encerrar_sessao"], (processos.encerrar_sessao, None))


class TestProteger(BaseProcessos):
    def setUp(self):
        super().setUp()
        self.proteger()

    def test_congelar_e_descongelar(self):
        p = self.processo()
        acao = self.acao()
        self.assertEqual(processos.congelar(self.amb, acao), "feito")
        self.assertEqual(p.estado, "parado")
        self.assertEqual(self.diario()[-1]["depois"], {"estado": "parado"})
        self.assertEqual(processos.descongelar(self.amb, acao), "desfeito")
        self.assertEqual(p.estado, "vivo")
        self.assertEqual(p.sinais, ["SIGSTOP", "SIGCONT"])
        self.assertEqual(self.registros(), ["modo", "intencao", "feito", "intencao", "desfeito"])

    def test_nome_hostil_nao_vai_ao_diario(self):
        self.sim.processo(4242, inicio=99)
        self.sim.arquivo("/proc/4242/stat", linha_stat(4242, 99, "S", comm="ign) T 1 (rm -rf"))
        self.assertEqual(processos.congelar(self.amb, self.acao()), "feito")  # sincroniza ao dormir
        self.assertNotIn("rm -rf", str(self.diario()))

    def test_divergente_nao_envia(self):
        p = self.processo(inicio=100)
        self.assertEqual(processos.congelar(self.amb, self.acao(inicio=99)), "divergente")
        self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo", inicio=99)), "divergente")
        self.assertEqual(processos.descongelar(self.amb, self.acao(inicio=99)), "divergente")
        self.assertEqual(p.sinais, [])
        self.afirmar_zero_efeitos()

    def test_ja_terminado(self):
        self.assertEqual(processos.congelar(self.amb, self.acao()), "falhou")
        self.assertEqual(self.diario()[-1]["motivo"], "alvo: o processo já terminou")  # F2: do alvo
        self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "feito")
        self.assertEqual(self.diario()[-1]["depois"], {"estado": "ja_terminado"})
        self.assertEqual(self.diario()[-1]["motivo"], "o processo já terminou")  # não é falha: sem marca
        self.assertEqual(processos.descongelar(self.amb, self.acao()), "desfeito")
        self.assertEqual(self.diario()[-1]["depois"], {"estado": "ja_terminado"})
        self.assertEqual(self.diario()[-1]["motivo"], "o processo já terminou")

    def test_encerrar_com_sigterm(self):
        p = self.processo()
        self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "feito")
        self.assertEqual(p.sinais, ["SIGTERM"])
        self.assertEqual(self.diario()[-1]["depois"], {"estado": "terminado", "sinal": "sinal_encerrar"})

    def test_teimoso_so_morre_com_sigkill(self):
        p = self.processo(ignora_term=True)
        self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "feito")
        self.assertEqual(p.sinais, ["SIGTERM", "SIGKILL"])
        self.assertEqual(self.diario()[-1]["depois"]["sinal"], "sinal_matar")
        self.assertEqual(self.dormidas.count(0.5), 11)  # 10 passos de 0,5 s, depois o SIGKILL

    def test_zumbi_conta_como_terminado(self):
        self.sim.processo(4242, inicio=99, ignora_term=True)
        self.sim.arquivo("/proc/4242/stat", linha_stat(4242, 99, "Z"))
        self.amb.dormir = self.dormidas.append
        self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "feito")

    def test_pid_reaproveitado_conta_como_terminado(self):
        self.sim.processo(4242, inicio=99, ignora_term=True)
        self.sim.arquivo("/proc/4242/stat", linha_stat(4242, 500, "S"))
        self.amb.dormir = self.dormidas.append
        self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "feito")

    def test_imortal_fica_incerto(self):
        self.sim.processo(4242, inicio=99, ignora_term=True)
        self.sim.arquivo("/proc/4242/stat", linha_stat(4242, 99, "D"))
        self.amb.dormir = self.dormidas.append  # /proc não muda: o processo não some
        self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "incerto")

    def test_morre_entre_espera_e_sigkill(self):
        self.sim.processo(4242, inicio=99, ignora_term=True)
        self.sim.arquivo("/proc/4242/stat", linha_stat(4242, 99, "S"))
        self.amb.dormir = self.dormidas.append
        with mock.patch.object(processos, "_sinal", side_effect=[None, ("terminado", "alvo: o processo já terminou")]):
            self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "feito")
        self.assertEqual(self.diario()[-1]["motivo"], "o processo já terminou")
        with mock.patch.object(processos, "_sinal", side_effect=[None, ("divergente", "pid de outro")]):
            self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "feito")
        self.assertEqual(self.diario()[-1]["motivo"], "pid de outro")
        with mock.patch.object(processos, "_sinal", side_effect=[None, ("falha", "falha ao enviar o sinal (X)")]):
            self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "falhou")

    def test_outras_falhas_viram_falhou(self):
        p = self.processo()
        self.sim.falhar("sinal", PermissionError(1, "segredo-do-sistema"), vezes=3)
        for funcao in (processos.congelar, processos.encerrar, processos.descongelar):
            self.assertEqual(funcao(self.amb, self.acao("encerrar_processo" if funcao is processos.encerrar
                                                        else "congelar_processo")), "falhou")
        self.assertEqual(p.sinais, [])
        self.assertIn("PermissionError", self.diario()[-1]["motivo"])
        self.assertNotIn("segredo-do-sistema", str(self.diario()))

    def test_congelar_sem_conferencia(self):
        self.sim.processo(4242, inicio=99)
        self.amb.dormir = self.dormidas.append  # /proc nunca existe
        self.assertEqual(processos.congelar(self.amb, self.acao()), "incerto")
        self.assertEqual(self.diario()[-1]["depois"], {"estado": "sumiu"})
        self.sim.arquivo("/proc/4242/stat", "lixo sem parenteses")
        self.assertEqual(processos.congelar(self.amb, self.acao()), "incerto")
        self.assertEqual(processos.descongelar(self.amb, self.acao()), "incerto")

    def test_descongelar_que_continua_parado(self):
        self.sim.processo(4242, inicio=99, estado="parado")
        self.sim.arquivo("/proc/4242/stat", linha_stat(4242, 99, "T"))
        self.amb.dormir = self.dormidas.append
        self.assertEqual(processos.descongelar(self.amb, self.acao()), "divergente")

    def test_descongelar_com_term_pendente_termina(self):
        p = self.processo()
        acao = self.acao()
        processos.congelar(self.amb, acao)
        self.sim.sinalizar(4242, 99, 15, self.sim.boot_id)  # SIGTERM pendente
        self.assertEqual(processos.descongelar(self.amb, acao), "desfeito")
        self.assertEqual(p.estado, "morto")
        self.assertEqual(self.diario()[-1]["depois"], {"estado": "terminado"})

    def test_stat_ilegivel(self):
        self.sim.pasta("/proc/4242/stat")  # pasta no lugar do arquivo
        self.assertIsNone(processos.estado_do_processo(self.amb, 4242, 99))


class TestSessao(BaseProcessos):
    def setUp(self):
        super().setUp()
        self.proteger()

    def sessao(self, sid="7"):
        return modelos.nova_acao("encerrar_sessao", {"sessao": sid, "usuario": "www-data"}, {}, "", "dono",
                                 tempo.iso(self.agora))

    def test_encerra_e_confere(self):
        self.sim.programar("loginctl_encerrar_sessao")
        self.sim.programar("loginctl_sessao", "Id=7\nState=active\n", vezes=1)
        self.sim.programar("loginctl_sessao", codigo=1, erro="Session 7 not found")
        self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao()), "feito")
        self.assertEqual(self.sim.comandos("loginctl_encerrar_sessao")[0].args, {"sessao": "7"})
        self.assertEqual(self.diario()[-1]["depois"], {"estado": "encerrada"})

    def test_fechando_conta_como_encerrada(self):
        self.sim.programar("loginctl_encerrar_sessao")
        self.sim.programar("loginctl_sessao", "Id=7\nState=closing\n")
        self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao()), "feito")

    def test_continua_ativa(self):
        self.sim.programar("loginctl_encerrar_sessao")
        self.sim.programar("loginctl_sessao", "Id=7\nState=active\n")
        self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao()), "incerto")
        self.assertEqual(self.diario()[-1]["motivo"], "a sessão continua ativa")

    def test_sem_conferencia(self):
        self.sim.programar("loginctl_encerrar_sessao")
        self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao()), "incerto")

    def test_sessao_ja_fechada_e_motivo_do_alvo(self):
        self.sim.programar("loginctl_encerrar_sessao", codigo=1)
        self.sim.programar("loginctl_sessao", codigo=1, erro="Session 7 not found")
        self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao()), "falhou")
        self.assertEqual(self.diario()[-1]["motivo"], "alvo: a sessão já tinha terminado")

    def test_loginctl_recusa_com_sessao_viva_nao_e_do_alvo(self):
        self.sim.programar("loginctl_encerrar_sessao", codigo=1)
        self.sim.programar("loginctl_sessao", "Id=7\nState=active\n")
        self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao()), "falhou")
        self.assertEqual(self.diario()[-1]["motivo"], "loginctl recusou (código 1)")

    def test_falhas(self):
        self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao("c1")), "falhou")
        self.assertEqual(self.diario()[-1]["motivo"], "alvo: id de sessão fora do formato numérico")
        self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao("0")), "falhou")
        self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao()), "falhou")  # loginctl ausente
        self.assertEqual(self.diario()[-1]["motivo"], "loginctl ausente")
        self.sim.programar("loginctl_encerrar_sessao", codigo=1)
        self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao()), "falhou")
        self.assertEqual(self.diario()[-1]["motivo"], "loginctl recusou (código 1)")  # conferência sem resposta
        with mock.patch("guardiao.sistema.Efeitos.rodar", side_effect=OSError("x")):
            self.assertEqual(processos.encerrar_sessao(self.amb, self.sessao()), "falhou")
        self.assertEqual(self.sim.comandos("loginctl_encerrar_sessao")[0].args, {"sessao": "7"})


class TestContencao(BaseProcessos):
    def test_congelar_faria_descongelar_funciona(self):
        self.proteger()
        p = self.processo()
        acao = self.acao()
        self.assertEqual(processos.congelar(self.amb, acao), "feito")
        principal.acionar_disjuntor(self.amb, "teste")
        self.assertEqual(principal.modo_efetivo(self.amb), "contencao")
        self.assertEqual(processos.congelar(self.amb, self.acao(pid=4243)), "faria")
        self.assertEqual(processos.encerrar(self.amb, self.acao("encerrar_processo")), "faria")
        self.assertEqual(processos.descongelar(self.amb, acao), "desfeito")
        self.assertEqual(p.sinais, ["SIGSTOP", "SIGCONT"])


if __name__ == "__main__":
    unittest.main()
