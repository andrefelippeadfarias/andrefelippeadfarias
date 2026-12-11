"""Testes de guardiao/estado.py: trava, armazém, diário encadeado e fila de pedidos.

Tudo em pasta temporária e com relógio injetado. A única classe que cria processo de
verdade é `TestTravaEntreProcessos` (`REAL = True`): ela sobe um segundo interpretador
Python, que segura a trava, e o mata para provar que o kernel solta a trava sozinho.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import signal
import stat
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from guardiao import estado
from guardiao.estado import (GENESE, ORIGENS_DE_CONTENCAO, Armazem, Diario, ErroDiario, ErroEstado, OutraExecucao,
                             Pedidos, Trava)

RAIZ = Path(__file__).resolve().parent.parent
BRT = timezone(timedelta(hours=-3))
REGISTROS = ("intencao", "feito", "falhou", "incerto", "divergente", "desfeito", "expirado", "reaplicado", "negado",
             "faria", "disjuntor", "retomada", "modo", "base_aprovada")
COMANDOS = ("desbloquear", "soltar_tudo", "isolar", "modo", "parar", "retomar", "desfazer")
DISCO_CHEIO = OSError(errno.ENOSPC, "No space left on device")


def modo_de(caminho) -> int:
    return stat.S_IMODE(os.lstat(caminho).st_mode)


def sha(bruto: bytes) -> str:
    return hashlib.sha256(bruto).hexdigest()


class BaseEstado(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="guardiao-estado-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.pasta = self.tmp / "dados"
        self.agora = datetime(2026, 12, 9, 21, 30, 0, tzinfo=BRT)

    def relogio(self) -> datetime:
        return self.agora

    def avancar(self, segundos: float = 1) -> None:
        self.agora += timedelta(seconds=segundos)


# ---------------------------------------------------------------------------
# Trava
# ---------------------------------------------------------------------------

class TestPastaCriada(BaseEstado):
    def setUp(self):
        super().setUp()
        self.pasta.mkdir(parents=True, exist_ok=True)

    def test_pasta_existente_frouxa_volta_a_0700(self):
        """E2: pasta de dados já criada com 0777 é apertada para 0700."""
        frouxa = self.pasta / "dados"
        frouxa.mkdir()
        os.chmod(frouxa, 0o777)
        Diario(frouxa, REGISTROS, self.relogio)
        self.assertEqual(modo_de(frouxa), 0o700)

    def test_pasta_que_e_link_e_recusada(self):
        alvo = self.pasta / "alvo"
        alvo.mkdir(mode=0o700)
        os.symlink(alvo, self.pasta / "atalho")
        with self.assertRaises(ErroEstado):
            Diario(self.pasta / "atalho", REGISTROS, self.relogio)

    def test_diario_que_e_link_nao_e_lido(self):
        """E3: _linhas não segue link no diario.jsonl."""
        fora = self.pasta / "fora.jsonl"
        fora.write_bytes(b"{}\n")
        diario = Diario(self.pasta / "d", REGISTROS, self.relogio)
        os.symlink(fora, diario.arquivo)
        with self.assertRaises(OSError):
            diario.verificar()


class TestTrava(BaseEstado):
    def test_segunda_trava_e_recusada_e_a_saida_solta(self):
        with Trava(self.pasta) as trava:
            self.assertEqual(trava.caminho, self.pasta / "guardiao.trava")
            with self.assertRaises(OutraExecucao):
                with Trava(self.pasta):
                    self.fail("duas execuções ao mesmo tempo")
            with Trava(self.pasta, "outra.trava"):  # nome diferente, trava diferente
                pass
        with Trava(self.pasta):
            pass
        self.assertEqual((modo_de(self.pasta), modo_de(self.pasta / "guardiao.trava")), (0o700, 0o600))

    def test_erro_dentro_do_bloco_solta_a_trava(self):
        with self.assertRaises(RuntimeError):
            with Trava(self.pasta):
                raise RuntimeError("falha no meio do ciclo")
        with Trava(self.pasta):
            pass

    def test_quem_espera_entra_quando_a_outra_sai(self):
        entrou = []

        def esperar():
            with Trava(self.pasta, esperar=True):
                entrou.append(True)

        with Trava(self.pasta):
            fio = threading.Thread(target=esperar)
            fio.start()
        fio.join(10)
        self.assertEqual(entrou, [True])

    def test_link_no_lugar_da_trava_nao_e_seguido(self):
        self.pasta.mkdir(parents=True)
        alvo = self.tmp / "alvo"
        alvo.write_text("intacto", encoding="utf-8")
        os.symlink(alvo, self.pasta / "guardiao.trava")
        with self.assertRaises(OSError):
            with Trava(self.pasta):
                self.fail("abriu a trava por um link")
        self.assertEqual(alvo.read_text(encoding="utf-8"), "intacto")

    def test_falha_do_flock_nao_deixa_descritor_aberto(self):
        with mock.patch.object(estado.fcntl, "flock", side_effect=OSError(errno.ENOLCK, "sem travas")):
            with self.assertRaises(OSError):
                with Trava(self.pasta):
                    self.fail("entrou sem trava")
        with Trava(self.pasta):
            pass


class TestTravaEntreProcessos(BaseEstado):
    REAL = True  # cria um segundo processo Python e o mata com SIGKILL

    FILHO = ("import os, signal, sys\n"
             "sys.path.insert(0, sys.argv[1])\n"
             "from guardiao.estado import Trava\n"
             "with Trava(sys.argv[2]):\n"
             "    os.write(int(sys.argv[3]), b'1')\n"
             "    signal.pause()\n")

    def test_trava_exclui_o_segundo_processo_e_a_morte_dele_a_solta(self):
        leitura, escrita = os.pipe()
        os.set_inheritable(escrita, True)
        pid = os.posix_spawn(sys.executable, [sys.executable, "-B", "-c", self.FILHO, str(RAIZ), str(self.pasta),
                                              str(escrita)], {"PATH": "/usr/bin:/bin"})
        try:
            os.close(escrita)
            self.assertEqual(os.read(leitura, 1), b"1")  # o filho já segura a trava
            with self.assertRaises(OutraExecucao):
                with Trava(self.pasta):
                    self.fail("dois processos com a trava")
        finally:
            os.close(leitura)
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        with Trava(self.pasta):  # o processo morreu sem soltar: o kernel soltou por ele
            pass


# ---------------------------------------------------------------------------
# Armazém
# ---------------------------------------------------------------------------

def inicial() -> dict:
    return {"versao": 1, "modo": "observar", "bloqueios": {}, "cursor": None}


class TestArmazem(BaseEstado):
    def setUp(self):
        super().setUp()
        self.armazem = Armazem(self.pasta, inicial)

    def test_primeira_execucao_devolve_o_estado_inicial(self):
        self.assertEqual(self.armazem.carregar(), (inicial(), "novo"))
        self.assertNotIn("novo", ORIGENS_DE_CONTENCAO)
        self.assertEqual(modo_de(self.pasta), 0o700)

    def test_salvar_e_carregar(self):
        novo = {**inicial(), "modo": "proteger", "bloqueios": {"203.0.113.7": {"ate": "2026-12-10T01:30:00Z"}},
                "nota": "ação — acentuação preservada"}
        self.armazem.salvar(novo)
        self.assertEqual(self.armazem.carregar(), (novo, "ok"))
        self.assertEqual(modo_de(self.armazem.arquivo), 0o600)
        self.assertEqual(sorted(os.listdir(self.pasta)), ["estado.json"])  # sem .bak (não havia versão anterior) nem .tmp
        self.assertIn("acentuação", self.armazem.arquivo.read_text(encoding="utf-8"))

    def test_copia_guarda_a_versao_anterior(self):
        self.armazem.salvar({**inicial(), "modo": "observar"})
        self.armazem.salvar({**inicial(), "modo": "proteger"})
        self.assertEqual(json.loads(self.armazem.copia.read_text(encoding="utf-8"))["modo"], "observar")
        self.assertEqual(json.loads(self.armazem.arquivo.read_text(encoding="utf-8"))["modo"], "proteger")
        self.assertEqual(modo_de(self.armazem.copia), 0o600)
        self.assertEqual(sorted(os.listdir(self.pasta)), ["estado.json", "estado.json.bak"])
        with mock.patch.object(os, "link", side_effect=OSError(errno.EPERM, "sem hard link")):
            self.armazem.salvar({**inicial(), "modo": "contencao"})  # cai na cópia comum
        self.assertEqual(json.loads(self.armazem.copia.read_text(encoding="utf-8"))["modo"], "proteger")
        self.assertEqual(modo_de(self.armazem.copia), 0o600)

    def test_principal_corrompido_recupera_da_copia_e_sinaliza(self):
        self.armazem.salvar({**inicial(), "modo": "observar"})
        self.armazem.salvar({**inicial(), "modo": "proteger"})
        for lixo in (b"", b"{\"versao\": 1, \"modo\": \"prot", b"\xff\xfe\x00", b"[1, 2]", b"null",
                     b"{\"versao\": 2, \"modo\": \"proteger\"}"):
            with self.subTest(lixo=lixo):
                self.armazem.arquivo.write_bytes(lixo)
                recuperado, origem = self.armazem.carregar()
                self.assertEqual((recuperado["modo"], origem), ("observar", "bak"))
                self.assertIn(origem, ORIGENS_DE_CONTENCAO)  # quem chama entra em contenção

    def test_principal_sumido_tambem_recupera_da_copia(self):
        self.armazem.salvar({**inicial(), "modo": "observar"})
        self.armazem.salvar({**inicial(), "modo": "proteger"})
        self.armazem.arquivo.unlink()
        self.assertEqual(self.armazem.carregar()[1], "bak")

    def test_sem_nada_que_sirva_volta_o_inicial_e_sinaliza(self):
        self.armazem.salvar(inicial())
        self.armazem.arquivo.write_bytes(b"lixo")
        self.assertEqual(self.armazem.carregar(), (inicial(), "perdido"))  # corrompido e sem cópia
        self.armazem.copia.write_bytes(b"lixo")
        self.assertEqual(self.armazem.carregar(), (inicial(), "perdido"))  # os dois corrompidos
        self.armazem.arquivo.unlink()
        self.assertEqual(self.armazem.carregar(), (inicial(), "perdido"))  # só a cópia, e corrompida
        self.assertIn("perdido", ORIGENS_DE_CONTENCAO)

    def test_salvar_depois_de_recuperar_nao_estraga_a_copia_boa(self):
        self.armazem.salvar({**inicial(), "modo": "observar"})
        self.armazem.salvar({**inicial(), "modo": "proteger"})
        self.armazem.arquivo.write_bytes(b"corrompido")
        self.armazem.salvar({**inicial(), "modo": "contencao"})
        self.assertEqual(json.loads(self.armazem.copia.read_text(encoding="utf-8"))["modo"], "observar")
        self.assertEqual(self.armazem.carregar(), ({**inicial(), "modo": "contencao"}, "ok"))

    def test_o_que_nao_e_arquivo_regular_conta_como_corrompido(self):
        self.armazem.arquivo.mkdir()
        self.assertEqual(self.armazem.carregar()[1], "perdido")
        self.armazem.arquivo.rmdir()
        fora = self.tmp / "fora.json"
        fora.write_text(json.dumps({"versao": 1, "modo": "proteger"}), encoding="utf-8")
        os.symlink(fora, self.armazem.arquivo)
        self.assertEqual(self.armazem.carregar(), (inicial(), "perdido"))  # link não é seguido
        self.armazem.arquivo.unlink()
        with mock.patch.object(estado, "_MAX_ESTADO", 10):
            self.armazem.salvar(inicial())
            self.assertEqual(self.armazem.carregar()[1], "perdido")  # grande demais para ser nosso

    def test_campo_novo_do_estado_inicial_aparece_em_estado_antigo(self):
        self.armazem.salvar({"versao": 1, "modo": "proteger"})
        carregado, origem = self.armazem.carregar()
        self.assertEqual((carregado, origem), ({**inicial(), "modo": "proteger"}, "ok"))

    def test_estado_invalido_nao_e_gravado(self):
        self.armazem.salvar(inicial())
        for ruim in (None, [], "texto", {}, {"modo": "proteger"}, {"versao": 2}, {"versao": 1, "x": {1, 2}},
                     {"versao": 1, "x": float("nan")}, {"versao": 1, "x": object()}):
            with self.subTest(ruim=ruim):
                with self.assertRaises(ErroEstado):
                    self.armazem.salvar(ruim)
        self.assertEqual(self.armazem.carregar(), (inicial(), "ok"))
        for modelo in (lambda: None, lambda: {"modo": "x"}, lambda: []):
            with self.assertRaises(ErroEstado):
                Armazem(self.pasta, modelo)

    def test_disco_cheio_levanta_erro_e_preserva_o_que_havia(self):
        self.armazem.salvar({**inicial(), "modo": "observar"})
        for alvo in ("write", "fsync", "replace"):
            with self.subTest(alvo=alvo):
                with mock.patch.object(os, alvo, side_effect=DISCO_CHEIO):
                    with self.assertRaises(ErroEstado) as falha:
                        self.armazem.salvar({**inicial(), "modo": "proteger"})
                self.assertIn("No space left", str(falha.exception))
                self.assertEqual(self.armazem.carregar()[0]["modo"], "observar")
                self.assertFalse([n for n in os.listdir(self.pasta) if n.endswith(".tmp")])


# ---------------------------------------------------------------------------
# Diário
# ---------------------------------------------------------------------------

class TestDiario(BaseEstado):
    def setUp(self):
        super().setUp()
        self.diario = Diario(self.pasta, REGISTROS, self.relogio)

    def encher(self, quantos: int, diario=None) -> list:
        feitos = []
        for n in range(quantos):
            self.avancar()
            feitos.append((diario or self.diario).registrar(
                "intencao" if n % 2 == 0 else "feito", acao={"id": f"a{n}", "tipo": "bloquear_ip"},
                antes={"banido": False}, depois={"banido": True}, motivo=f"motivo {n}", ciclo=n))
        return feitos

    def linhas(self, arquivo=None) -> list:
        return (arquivo or self.diario.arquivo).read_bytes().split(b"\n")[:-1]

    def reescrever(self, linhas: list, arquivo=None) -> None:
        (arquivo or self.diario.arquivo).write_bytes(b"".join(linha + b"\n" for linha in linhas))

    def test_registro_tem_os_campos_do_contrato_e_a_hora_do_relogio(self):
        registro = self.diario.registrar("intencao", acao={"id": "a1"}, antes=None, depois={"ip": "203.0.113.7"},
                                         motivo="força bruta — 8 falhas", ciclo=42)
        self.assertEqual(tuple(registro), estado.CAMPOS_DIARIO)
        self.assertEqual(registro, {"seq": 1, "ts": "2026-12-10T00:30:00Z", "ciclo": 42, "registro": "intencao",
                                    "acao": {"id": "a1"}, "antes": None, "depois": {"ip": "203.0.113.7"},
                                    "motivo": "força bruta — 8 falhas", "anterior": GENESE})
        self.assertEqual(json.loads(self.linhas()[0]), registro)
        self.assertIn("força bruta — 8 falhas".encode("utf-8"), self.linhas()[0])
        self.assertEqual((modo_de(self.pasta), modo_de(self.diario.arquivo)), (0o700, 0o600))

    def test_cada_linha_aponta_para_o_sha256_da_anterior(self):
        feitos = self.encher(6)
        linhas = self.linhas()
        self.assertEqual([r["seq"] for r in feitos], [1, 2, 3, 4, 5, 6])
        for n in range(1, 6):
            self.assertEqual(feitos[n]["anterior"], sha(linhas[n - 1]))
        self.assertEqual(self.diario.verificar(), [])
        self.assertEqual(self.diario.cabeca(), {"seq": 6, "hash": sha(linhas[-1])})
        self.assertEqual(self.diario.verificar(self.diario.cabeca()), [])

    def test_diario_vazio(self):
        self.assertEqual(self.diario.verificar(), [])
        self.assertEqual(self.diario.ultimos(5), [])
        self.assertEqual(self.diario.cabeca(), {"seq": 0, "hash": GENESE})
        self.assertEqual(self.diario.verificar({"seq": 0, "hash": GENESE}), [])

    def test_linha_alterada_e_acusada(self):
        self.encher(5)
        linhas = self.linhas()
        linhas[1] = linhas[1].replace(b"motivo 1", b"motivo X")
        self.reescrever(linhas)
        problemas = self.diario.verificar()
        self.assertEqual(len(problemas), 1)
        self.assertIn("diario.jsonl:3", problemas[0])
        self.assertIn("não encadeia", problemas[0])

    def test_linha_removida_e_acusada(self):
        self.encher(5)
        linhas = self.linhas()
        del linhas[2]
        self.reescrever(linhas)
        problemas = self.diario.verificar()
        self.assertTrue(any("não encadeia" in p for p in problemas))
        self.assertTrue(any("fora de ordem (esperado 3, veio 4)" in p for p in problemas))
        self.reescrever(self.linhas()[1:])  # sem a primeira de todas
        self.assertTrue(self.diario.verificar())

    def test_linhas_fora_de_ordem_sao_acusadas(self):
        self.encher(5)
        linhas = self.linhas()
        linhas[1], linhas[2] = linhas[2], linhas[1]
        self.reescrever(linhas)
        problemas = self.diario.verificar()
        self.assertTrue(any("fora de ordem" in p for p in problemas))
        self.assertTrue(any("não encadeia" in p for p in problemas))

    def test_linha_forjada_com_sequencia_certa_e_acusada(self):
        self.encher(3)
        linhas = self.linhas()
        forjada = json.loads(linhas[1])
        forjada["registro"], forjada["motivo"] = "desfeito", "inventado"
        linhas[1] = estado._json(forjada).encode("utf-8")  # mesmo formato, hash anterior certo
        self.reescrever(linhas)
        self.assertEqual(len(self.diario.verificar()), 1)  # a linha seguinte denuncia

    def test_corte_ou_troca_no_fim_so_aparece_com_a_cabeca_guardada(self):
        self.encher(5)
        cabeca = self.diario.cabeca()
        linhas = self.linhas()
        self.reescrever(linhas[:3])
        self.assertEqual(self.diario.verificar(), [])  # a cadeia que sobrou está inteira
        self.assertEqual(len(self.diario.verificar(cabeca)), 1)
        self.assertIn("cabeça guardada", self.diario.verificar(cabeca)[0])
        self.reescrever(linhas[:4] + [linhas[4].replace(b"motivo 4", b"motivo Z")])
        self.assertEqual(len(self.diario.verificar(cabeca)), 1)
        self.diario.arquivo.unlink()
        self.assertEqual(len(self.diario.verificar(cabeca)), 1)

    def test_lixo_e_tipo_desconhecido_sao_acusados(self):
        self.encher(3)
        linhas = self.linhas()
        self.reescrever([linhas[0], b"isto nao e json", b"[1, 2]", b'{"seq": 2}', b"\xff\xfe"] + linhas[1:])
        problemas = self.diario.verificar()
        self.assertEqual(sum("ilegível" in p for p in problemas), 4)
        self.reescrever(linhas)
        restrito = Diario(self.pasta, ("intencao",), self.relogio)
        self.assertEqual(restrito.verificar(), ["diario.jsonl:2: tipo de registro desconhecido"])

    def test_registro_fora_da_lista_ou_invalido_nao_e_gravado(self):
        self.encher(1)
        for tipo in ("apagado", "", None, "INTENCAO", 5, ["intencao"], {"registro": "feito"}):
            with self.subTest(tipo=tipo):
                with self.assertRaises(ErroDiario):
                    self.diario.registrar(tipo)
        with self.assertRaises(ErroDiario):
            self.diario.registrar("feito", acao={"x": {1, 2}})
        with self.assertRaises(ErroDiario):
            self.diario.registrar("feito", depois=float("inf"))
        with self.assertRaises(ErroDiario):
            self.diario.registrar("feito", motivo="x" * estado.MAX_LINHA)
        self.assertEqual(len(self.linhas()), 1)
        self.assertEqual(self.diario.verificar(), [])

    def test_relogio_sem_fuso_e_recusado(self):
        for ruim in (lambda: datetime(2026, 12, 9, 21, 30), lambda: "2026-12-09", lambda: 1796778649.0):
            with self.assertRaises(ErroEstado):
                Diario(self.pasta, REGISTROS, ruim).registrar("feito")
        self.assertFalse(self.diario.arquivo.exists())

    def test_ultimos(self):
        self.encher(7)
        self.assertEqual([r["seq"] for r in self.diario.ultimos(3)], [5, 6, 7])
        self.assertEqual([r["seq"] for r in self.diario.ultimos(100)], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(self.diario.ultimos(0), [])
        self.assertEqual(self.diario.ultimos(1)[0]["motivo"], "motivo 6")

    def test_disco_cheio_levanta_erro_e_nao_deixa_meia_linha(self):
        self.encher(2)
        tamanho = self.diario.arquivo.stat().st_size
        with mock.patch.object(os, "write", side_effect=DISCO_CHEIO):
            with self.assertRaises(ErroDiario) as falha:
                self.diario.registrar("intencao", acao={"id": "a9"})
        self.assertIn("sem intenção gravada não há efeito", str(falha.exception))
        self.assertIn("No space left", str(falha.exception))
        self.assertIsInstance(falha.exception.__cause__, OSError)
        escrever, vezes = os.write, []

        def metade_e_falha(fd, dados):
            if vezes:
                raise DISCO_CHEIO
            vezes.append(1)
            return escrever(fd, dados[:len(dados) // 2])

        with mock.patch.object(os, "write", side_effect=metade_e_falha):
            with self.assertRaises(ErroDiario):
                self.diario.registrar("intencao", acao={"id": "a9"})
        with mock.patch.object(os, "fsync", side_effect=DISCO_CHEIO):
            with self.assertRaises(ErroDiario):
                self.diario.registrar("intencao", acao={"id": "a9"})
        with mock.patch.object(os, "fsync", side_effect=DISCO_CHEIO), \
                mock.patch.object(os, "ftruncate", side_effect=OSError(errno.EIO, "erro de disco")):
            with self.assertRaises(ErroDiario):
                self.diario.registrar("intencao", acao={"id": "a9"})
            self.diario.arquivo.write_bytes(self.diario.arquivo.read_bytes()[:tamanho])
        self.assertEqual(self.diario.arquivo.stat().st_size, tamanho)
        self.assertEqual(self.diario.verificar(), [])
        self.assertEqual(self.diario.registrar("feito")["seq"], 3)  # voltou o espaço: segue de onde parou
        self.assertEqual(self.diario.verificar(), [])

    def test_primeira_gravacao_que_falha_nao_cria_diario_valido(self):
        with mock.patch.object(os, "open", side_effect=OSError(errno.EROFS, "Read-only file system")):
            with self.assertRaises(ErroDiario):
                self.diario.registrar("intencao")
        self.assertEqual(self.diario.ultimos(1), [])

    def test_linha_cortada_por_queda_e_acusada_mas_nao_trava_o_diario(self):
        self.encher(2)
        with open(self.diario.arquivo, "ab") as f:
            f.write(b'{"seq": 3, "ts": "2026-12-10T00:3')  # a máquina caiu no meio da gravação
        novo = self.diario.registrar("retomada", motivo="voltou")
        linhas = self.linhas()
        self.assertEqual(len(linhas), 4)
        self.assertEqual((novo["seq"], novo["anterior"]), (3, sha(linhas[2])))
        self.assertEqual(self.diario.verificar(), ["diario.jsonl:3: linha ilegível ou incompleta"])
        self.assertEqual([r["seq"] for r in self.diario.ultimos(5)], [1, 2, 3])

    def test_diario_grande_so_le_o_fim_para_continuar_a_cadeia(self):
        with mock.patch.object(estado, "_CAUDA", 1000):
            self.encher(30)
            self.assertEqual(self.diario.cabeca()["seq"], 30)
        self.assertGreater(self.diario.arquivo.stat().st_size, 5 * 1000)
        self.assertEqual(self.diario.verificar(), [])

    def test_dois_escritores_na_mesma_pasta_mantem_uma_cadeia_so(self):
        outro = Diario(self.pasta, REGISTROS, self.relogio)
        sequencias = []
        for n in range(6):
            sequencias.append((self.diario if n % 2 else outro).registrar("feito", motivo=str(n))["seq"])
        self.assertEqual(sequencias, [1, 2, 3, 4, 5, 6])
        self.assertEqual(self.diario.verificar(), [])

    def test_rotacao_mantem_a_cadeia(self):
        diario = Diario(self.pasta, REGISTROS, self.relogio, max_bytes=700)
        feitos = self.encher(12, diario)
        antigos = sorted(p.name for p in self.pasta.iterdir() if p.name.startswith("diario-"))
        self.assertGreaterEqual(len(antigos), 3)
        self.assertEqual(antigos[0], "diario-000001.jsonl")
        self.assertTrue(all(modo_de(self.pasta / nome) == 0o600 for nome in antigos))
        self.assertTrue(all((self.pasta / nome).stat().st_size <= 700 for nome in antigos))
        primeira_do_novo = json.loads(self.linhas(self.pasta / antigos[1])[0])
        ultima_do_antigo = self.linhas(self.pasta / antigos[0])[-1]
        self.assertEqual(primeira_do_novo["anterior"], sha(ultima_do_antigo))
        self.assertEqual(primeira_do_novo["seq"], json.loads(ultima_do_antigo)["seq"] + 1)
        self.assertEqual(diario.verificar(), [])
        self.assertEqual(diario.verificar(diario.cabeca()), [])
        self.assertEqual([r["seq"] for r in diario.ultimos(12)], list(range(1, 13)))
        self.assertEqual(diario.ultimos(12), feitos)
        # adulteração num arquivo antigo aparece na verificação da cadeia inteira
        linhas = self.linhas(self.pasta / antigos[0])
        self.reescrever([linhas[0].replace(b"motivo 0", b"motivo X")] + linhas[1:], self.pasta / antigos[0])
        self.assertTrue(any(p.startswith("diario-000001.jsonl:2") for p in diario.verificar()))
        # e arquivo antigo removido do meio também
        self.reescrever(linhas, self.pasta / antigos[0])
        (self.pasta / antigos[1]).unlink()
        self.assertTrue(diario.verificar())

    def test_rotacao_apaga_os_mais_velhos_e_a_cadeia_restante_confere(self):
        diario = Diario(self.pasta, REGISTROS, self.relogio, max_bytes=700, manter=2)
        self.encher(20, diario)
        antigos = sorted(p.name for p in self.pasta.iterdir() if p.name.startswith("diario-"))
        self.assertEqual(len(antigos), 2)
        self.assertNotIn("diario-000001.jsonl", antigos)
        self.assertEqual(diario.verificar(), [])  # começa no meio, mas tudo o que sobrou encadeia
        self.assertEqual(diario.registrar("feito")["seq"], 21)
        self.assertEqual(diario.ultimos(1)[0]["seq"], 21)

    def test_inicio_removido_e_acusado(self):
        """E1: cortar as primeiras linhas (as intenções mais antigas) não passa calado, nem com a cabeça."""
        self.encher(5)
        cabeca = self.diario.cabeca()
        for corte in (1, 2):
            with self.subTest(corte=corte):
                self.encher(0)
                linhas = self.linhas()
                self.reescrever(linhas[corte:])
                problemas = self.diario.verificar(cabeca)
                self.assertTrue(any("início do diário removido" in p for p in problemas), problemas)
                self.reescrever(linhas)

    def test_rotacao_com_inicio_cortado_alem_da_ancora_e_acusada(self):
        diario = Diario(self.pasta, REGISTROS, self.relogio, max_bytes=700, manter=2)
        self.encher(20, diario)
        self.assertTrue(diario.ancora.exists())
        primeiro = sorted(p for p in self.pasta.iterdir() if p.name.startswith("diario-"))[0]
        primeiro.write_bytes(b"".join(l + b"\n" for l in primeiro.read_bytes().split(b"\n")[1:-1]))
        self.assertTrue(any("início do diário removido" in p for p in diario.verificar()))
        diario.ancora.write_bytes(b"lixo")
        self.assertTrue(any("âncora" in p for p in diario.verificar()))

    def test_diarios_de_nomes_diferentes_nao_se_misturam(self):
        outro = Diario(self.pasta, REGISTROS, self.relogio, nome="eventos", max_bytes=700)
        self.encher(6, outro)
        self.encher(2)
        self.assertEqual((self.diario.cabeca()["seq"], outro.cabeca()["seq"]), (2, 6))
        self.assertEqual((self.diario.verificar(), outro.verificar()), ([], []))


# ---------------------------------------------------------------------------
# Pedidos
# ---------------------------------------------------------------------------

class TestPedidos(BaseEstado):
    def setUp(self):
        super().setUp()
        self.fila = self.pasta / "pedidos"
        self.pedidos = Pedidos(self.fila, self.relogio, COMANDOS)

    def test_rejeitado_com_nome_repetido_nao_trava_a_fila(self):
        """E3: pasta em pedidos/ com o mesmo nome de pasta não vazia em rejeitados/ não levanta OSError."""
        os.mkdir(self.fila / "d.json")
        os.makedirs(self.fila / "rejeitados" / "d.json" / "k")
        identificador = self.pedidos.deixar("parar")
        self.assertEqual([p["id"] for p in self.pedidos.consumir()], [identificador])
        self.assertFalse((self.fila / "d.json").exists())

    def test_deixar_e_consumir_em_ordem(self):
        primeiro = self.pedidos.deixar("desbloquear", {"ip": "203.0.113.7"}, origem="telegram")
        self.avancar()
        segundo = self.pedidos.deixar("modo", {"modo": "proteger"})
        self.avancar(-3600)  # relógio voltou: o contador ainda põe o pedido novo depois, se o instante empatar
        terceiro = self.pedidos.deixar("parar")
        self.assertEqual(sorted(n for n in os.listdir(self.fila) if n != "rejeitados"),
                         sorted(f"{i}.json" for i in (primeiro, segundo, terceiro)))
        self.assertTrue(all(modo_de(self.fila / f"{i}.json") == 0o600 for i in (primeiro, segundo, terceiro)))
        self.assertEqual((modo_de(self.fila), modo_de(self.fila / "rejeitados")), (0o700, 0o700))
        consumidos = self.pedidos.consumir()
        self.assertEqual([p["id"] for p in consumidos], sorted([primeiro, segundo, terceiro]))
        self.assertEqual(consumidos[-2], {"comando": "desbloquear", "argumentos": {"ip": "203.0.113.7"},
                                          "origem": "telegram", "quando": "2026-12-10T00:30:00Z", "id": primeiro})
        self.assertEqual(consumidos[-1]["argumentos"], {"modo": "proteger"})
        self.assertEqual(os.listdir(self.fila), ["rejeitados"])
        self.assertEqual(self.pedidos.consumir(), [])

    def test_mesmo_instante_sai_na_ordem_em_que_entrou(self):
        ids = [self.pedidos.deixar("desbloquear", {"ip": f"203.0.113.{n}"}) for n in range(12)]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual([p["argumentos"]["ip"] for p in self.pedidos.consumir()],
                         [f"203.0.113.{n}" for n in range(12)])

    def test_limite_deixa_o_resto_na_fila(self):
        for n in range(5):
            self.pedidos.deixar("desfazer", {"id": n})
        self.assertEqual([p["argumentos"]["id"] for p in self.pedidos.consumir(limite=2)], [0, 1])
        self.assertEqual([p["argumentos"]["id"] for p in self.pedidos.consumir()], [2, 3, 4])

    def test_pedido_recusado_na_entrada(self):
        for comando, argumentos, origem in (("apagar_tudo", None, "cli"), ("", None, "cli"), (None, None, "cli"),
                                            ("parar", [1], "cli"), ("parar", "x", "cli"), ("parar", None, ""),
                                            ("parar", None, "o" * 41), ("parar", None, 5),
                                            ("parar", {"x": {1}}, "cli"), ("parar", {"x": "y" * 70000}, "cli")):
            with self.subTest(comando=comando, origem=origem):
                with self.assertRaises(ErroEstado):
                    self.pedidos.deixar(comando, argumentos, origem)
        self.assertEqual(os.listdir(self.fila), ["rejeitados"])

    def test_pedido_malformado_vai_para_os_rejeitados(self):
        bom = self.pedidos.deixar("retomar")
        valido = json.loads((self.fila / f"{bom}.json").read_text(encoding="utf-8"))
        ruins = {
            "00-lixo.json": b"isto nao e json",
            "01-lista.json": b"[1, 2, 3]",
            "02-comando-estranho.json": json.dumps({**valido, "comando": "rm -rf /"}).encode(),
            "03-campo-a-mais.json": json.dumps({**valido, "extra": 1}).encode(),
            "04-campo-a-menos.json": json.dumps({"comando": "parar"}).encode(),
            "05-argumentos-lista.json": json.dumps({**valido, "argumentos": []}).encode(),
            "06-quando-ruim.json": json.dumps({**valido, "quando": "ontem"}).encode(),
            "07-grande.json": json.dumps({**valido, "argumentos": {"x": "y" * 70000}}).encode(),
            "08-sem-extensao": json.dumps(valido).encode(),
            "09-binario.json": b"\xff\xfe\x00",
        }
        for nome, conteudo in ruins.items():
            (self.fila / nome).write_bytes(conteudo)
        (self.fila / "10-pasta.json").mkdir()
        os.symlink(self.fila / f"{bom}.json", self.fila / "11-link.json")
        (self.fila / ".12-temporario.json.tmp").write_bytes(b"gravacao em andamento")
        consumidos = self.pedidos.consumir()
        self.assertEqual([p["id"] for p in consumidos], [bom])
        self.assertEqual(sorted(os.listdir(self.fila / "rejeitados")), sorted(list(ruins) + ["10-pasta.json", "11-link.json"]))
        self.assertEqual(sorted(os.listdir(self.fila)), [".12-temporario.json.tmp", "rejeitados"])
        self.assertEqual(self.pedidos.consumir(), [])

    def test_pedido_de_outro_dono_e_rejeitado(self):
        identificador = self.pedidos.deixar("soltar_tudo")
        with mock.patch.object(os, "geteuid", return_value=os.geteuid() + 1):
            self.assertEqual(self.pedidos.consumir(), [])
        self.assertEqual(os.listdir(self.fila / "rejeitados"), [f"{identificador}.json"])

    def test_falha_de_gravacao_levanta_erro_e_nao_deixa_pedido_pela_metade(self):
        for alvo in ("write", "fsync", "replace"):
            with mock.patch.object(os, alvo, side_effect=DISCO_CHEIO):
                with self.assertRaises(ErroEstado) as falha:
                    self.pedidos.deixar("parar")
            self.assertIn("No space left", str(falha.exception))
        self.assertEqual(os.listdir(self.fila), ["rejeitados"])
        self.assertEqual(self.pedidos.consumir(), [])

    def test_duas_pontas_na_mesma_pasta(self):
        cli = Pedidos(self.fila, self.relogio, COMANDOS)
        telegram = Pedidos(self.fila, self.relogio, COMANDOS)
        cli.deixar("isolar", {"minutos": 10})
        self.avancar()
        telegram.deixar("retomar", origem="telegram")
        self.assertEqual([(p["comando"], p["origem"]) for p in self.pedidos.consumir()],
                         [("isolar", "cli"), ("retomar", "telegram")])

    def test_relogio_sem_fuso_e_recusado(self):
        with self.assertRaises(ErroEstado):
            Pedidos(self.fila, lambda: datetime(2026, 12, 9), COMANDOS).deixar("parar")


# ---------------------------------------------------------------------------
# Lista em arquivo
# ---------------------------------------------------------------------------

class TestGravarLista(BaseEstado):
    def test_grava_uma_linha_por_item_com_arquivo_privado(self):
        itens = ["/var/www/a.php", "/var/www/b c.php", "/srv/ção.php"]
        caminho = estado.gravar_lista(self.pasta, "yr-lista.txt", itens)
        self.assertEqual(caminho, str(self.pasta / "yr-lista.txt"))
        self.assertEqual(Path(caminho).read_bytes(), ("\n".join(itens) + "\n").encode("utf-8"))
        self.assertEqual((modo_de(caminho), modo_de(self.pasta)), (0o600, 0o700))
        estado.gravar_lista(self.pasta, "yr-lista.txt", iter(["/var/www/c.php"]))  # regrava por cima, sem resto
        self.assertEqual(Path(caminho).read_bytes(), b"/var/www/c.php\n")
        self.assertEqual(sorted(os.listdir(self.pasta)), ["yr-lista.txt"])

    def test_recusa_nome_e_linha_ruins(self):
        for nome in ("", "../x.txt", "a/b.txt", ".oculto.txt", "lista", "LISTA.txt", "x.txt\n", None, 7,
                     "a" * 60 + ".txt"):
            with self.subTest(nome=nome):
                with self.assertRaises(ErroEstado):
                    estado.gravar_lista(self.pasta, nome, ["/var/www/a.php"])
        for linhas in ([], ["/a", ""], ["/a\n/b"], ["/a\x00"], ["/a\r"], [b"/a"], [None], ["/a\x1b[0m"]):
            with self.subTest(linhas=linhas):
                with self.assertRaises(ErroEstado):
                    estado.gravar_lista(self.pasta, "yr-lista.txt", linhas)
        self.assertFalse(self.pasta.exists())

    def test_nao_segue_link_plantado_no_lugar(self):
        self.pasta.mkdir(mode=0o700)
        alvo = self.tmp / "alvo.txt"
        alvo.write_text("intacto", encoding="utf-8")
        os.symlink(alvo, self.pasta / "yr-lista.txt")
        os.symlink(alvo, self.pasta / ".yr-lista.txt.tmp")
        with self.assertRaises(OSError):
            estado.gravar_lista(self.pasta, "yr-lista.txt", ["/var/www/a.php"])
        self.assertEqual(alvo.read_text(encoding="utf-8"), "intacto")


if __name__ == "__main__":
    unittest.main()
