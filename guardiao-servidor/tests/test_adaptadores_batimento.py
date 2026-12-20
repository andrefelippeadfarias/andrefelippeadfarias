from __future__ import annotations

import json
import os
import shutil
import tempfile
from unittest import mock

from guardiao.adaptadores import batimento
from tests.base import Base

UUID = "0f1e2d3c-4b5a-6978-8a9b-acbdcedf0123"


class _ComSegredo(Base):
    def setUp(self):
        super().setUp()
        self.pasta = tempfile.mkdtemp(prefix="guardiao-batimento-")
        self.addCleanup(shutil.rmtree, self.pasta, True)
        self.arquivo = os.path.join(self.pasta, "batimento")
        fd = os.open(self.arquivo, os.O_WRONLY | os.O_CREAT, 0o600)
        os.write(fd, (UUID + "\n").encode())
        os.close(fd)
        os.chmod(self.arquivo, 0o600)
        self.cfg = dict(self.cfg, adaptadores=dict(self.cfg.get("adaptadores") or {}, batimento=True),
                        batimento={"arquivo_url": self.arquivo, "intervalo_s": 60})
        patcher = mock.patch.object(batimento, "UID_DONO", os.getuid())
        patcher.start()
        self.addCleanup(patcher.stop)

    def coletar(self, memoria, rede=True):
        c = batimento.coletar(self.amb.leitor, self.cfg, self.agora, memoria=memoria,
                              rede=self.amb.rede if rede else None)
        self.assertEqual(c.descartados, {})
        self.assertNotIn(UUID, repr(c.fatos) + repr(c.erros) + json.dumps(memoria))
        return c

    def estado(self, c):
        return c.fatos[0].dados


class TestBatimento(_ComSegredo):
    def test_manda_e_respeita_intervalo(self):
        self.transporte.responder("batimento_ok", b"OK")
        mem = {}
        d = self.estado(self.coletar(mem))
        self.assertEqual(d, {"estado": "ok", "ultimo_sinal": "2026-12-09T12:00:00Z", "ultimo_ok": True,
                             "falhas_seguidas": 0})
        pedidos = self.transporte.pedidos("batimento_ok")
        self.assertEqual(len(pedidos), 1)
        self.assertIn(UUID, pedidos[0].url)
        self.avancar(30)
        self.coletar(mem)
        self.assertEqual(len(self.transporte.pedidos("batimento_ok")), 1)
        self.avancar(30)
        self.coletar(mem)
        self.assertEqual(len(self.transporte.pedidos("batimento_ok")), 2)

    def test_falha_de_rede_conta(self):
        self.transporte.falhar("batimento_ok", "conexao")
        mem = {}
        self.coletar(mem)
        self.avancar(60)
        d = self.estado(self.coletar(mem))
        self.assertEqual((d["estado"], d["ultimo_ok"], d["falhas_seguidas"]), ("erro", False, 2))
        self.transporte.responder("batimento_ok", b"OK")
        self.avancar(60)
        self.assertEqual(self.estado(self.coletar(mem))["falhas_seguidas"], 0)

    def test_http_erro(self):
        self.transporte.responder("batimento_ok", b"nope", status=404)
        self.assertEqual(self.estado(self.coletar({}))["ultimo_ok"], False)

    def test_segredo_ruim(self):
        os.chmod(self.arquivo, 0o644)
        c = self.coletar({})
        self.assertEqual(c.erros, {"batimento": "arquivo do segredo do batimento recusado"})
        self.assertFalse(batimento.sinalizar_falha(self.amb.rede, self.cfg))

    def test_sem_rede(self):
        self.assertEqual(self.coletar({}, rede=False).erros, {"batimento": "rede indisponível"})
        self.assertFalse(batimento.sinalizar_falha(None, self.cfg))

    def test_memoria_estragada_e_config_ruim(self):
        self.transporte.responder("batimento_ok", b"OK")
        d = self.estado(self.coletar({"ultimo": 3, "falhas": True, "ok": "sim"}))
        self.assertEqual(d["falhas_seguidas"], 0)
        self.cfg = dict(self.cfg, batimento={"arquivo_url": self.arquivo, "intervalo_s": "x"})
        self.assertEqual(self.coletar({}).erros, {"batimento": "batimento ilegível"})

    def test_sinalizar_falha(self):
        self.transporte.responder("batimento_falha", b"OK")
        self.assertTrue(batimento.sinalizar_falha(self.amb.rede, self.cfg))
        self.assertTrue(self.transporte.pedidos("batimento_falha")[0].url.endswith(UUID + "/fail"))
        self.transporte.falhar("batimento_falha", "tempo")
        self.assertFalse(batimento.sinalizar_falha(self.amb.rede, self.cfg))

    def test_excecao_nao_carrega_segredo(self):
        self.transporte.falhar("batimento_ok", "tempo")
        with self.assertRaises(Exception) as ctx:
            batimento._mandar(self.amb.rede, "batimento_ok", self.arquivo)
        self.assertNotIn(UUID, repr(ctx.exception) + str(ctx.exception.args))

    def test_pedido_parcial(self):
        c = batimento.coletar(self.amb.leitor, self.cfg, self.agora, tipos=("reputacao",), rede=self.amb.rede)
        self.assertEqual(c.fatos, [])
        self.assertEqual(self.transporte.pedidos(), [])


class TestNaoConfigurado(Base):
    CONFIG = {"adaptadores": {"batimento": True}}

    def test_desligado_sem_erro(self):
        self.cfg = dict(self.cfg, batimento={"arquivo_url": "", "intervalo_s": 60})
        c = batimento.coletar(self.amb.leitor, self.cfg, self.agora, rede=self.amb.rede)
        self.assertEqual((c.erros, c.fatos[0].dados["estado"]), ({}, "desligado"))
        self.assertFalse(batimento.sinalizar_falha(self.amb.rede, self.cfg))
        self.assertEqual(self.transporte.pedidos(), [])

    def test_desligado_no_config(self):
        cfg = dict(self.cfg, adaptadores={"batimento": False})
        c = batimento.coletar(self.amb.leitor, cfg, self.agora, rede=self.amb.rede)
        self.assertEqual(c.fatos[0].dados["estado"], "desligado")
