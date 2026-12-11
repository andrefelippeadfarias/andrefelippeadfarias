from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from unittest import mock

from guardiao import principal, tempo
from guardiao.alertas import telegram
from tests.base import Base

TOKEN = "123456789:AAbbCCddEEffGGhhIIjjKKllMMnnOOppQQ"
DONO = 777
PASTA = tempfile.mkdtemp(prefix="guardiao-token-")
ARQUIVO = os.path.join(PASTA, "telegram")


def setUpModule():
    fd = os.open(ARQUIVO, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, (TOKEN + "\n").encode())
    os.close(fd)


def tearDownModule():
    shutil.rmtree(PASTA, True)


class BaseTelegram(Base):
    CONFIG = {"telegram": {"id_dono": DONO, "arquivo_token": ARQUIVO}, "isolamento": {"max_min": 60}}

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(telegram, "UID_DONO", os.getuid())
        patcher.start()
        self.addCleanup(patcher.stop)

    def atualizacao(self, uid, texto, de=DONO, chat=DONO, tipo="private", idade=0):
        return {"update_id": uid, "message": {"message_id": uid, "from": {"id": de},
                                              "chat": {"id": chat, "type": tipo},
                                              "date": tempo.epoch(self.agora) - idade, "text": texto}}

    def programar(self, *atualizacoes):
        self.transporte.responder("telegram_atualizacoes", {"ok": True, "result": list(atualizacoes)}, vezes=1)

    def sem_token(self, *coisas):
        for c in coisas:
            self.assertNotIn(TOKEN, str(c))
            self.assertNotIn(TOKEN, repr(c))


class TestEnviar(BaseTelegram):
    def test_envio_bom(self):
        self.transporte.responder("telegram_enviar", {"ok": True, "result": {}})
        self.assertTrue(telegram.enviar(self.amb, "olá", urgente=True))
        pedido = self.transporte.pedidos("telegram_enviar")[0]
        self.assertEqual(pedido.dados, {"chat_id": DONO, "text": "olá", "disable_web_page_preview": True,
                                        "disable_notification": False})
        self.assertIn(TOKEN, pedido.url)
        self.assertNotIn("parse_mode", pedido.dados)

    def test_corte(self):
        self.transporte.responder("telegram_enviar", {"ok": True})
        self.assertTrue(telegram.enviar(self.amb, "x" * 5000))
        texto = self.transporte.pedidos("telegram_enviar")[0].dados["text"]
        self.assertEqual(len(texto), telegram.MAX_ENVIO)
        self.assertTrue(texto.endswith(telegram.CORTE))
        telegram.enviar(self.amb, 123)

    def test_envio_ruim(self):
        self.assertFalse(telegram.enviar(self.amb, "x"))  # fora do ar
        self.transporte.responder("telegram_enviar", {"ok": False, "description": "Too Many Requests"}, status=429)
        self.assertFalse(telegram.enviar(self.amb, "x"))
        self.transporte.responder("telegram_enviar", {"ok": False})
        self.assertFalse(telegram.enviar(self.amb, "x"))
        self.transporte.falhar("telegram_enviar", "tempo")
        self.assertFalse(telegram.enviar(self.amb, "x"))

    def test_token_ruim(self):
        with mock.patch.object(telegram, "UID_DONO", os.getuid() + 1):
            self.assertFalse(telegram.enviar(self.amb, "x"))
            self.assertEqual(telegram.receber(self.amb, {}), [])
            ok, motivo = telegram.testar(self.amb)
            self.assertFalse(ok)
            self.sem_token(motivo)

    def test_token_nao_vaza(self):
        s = telegram.token(self.cfg)
        self.sem_token(s, telegram.Carteiro(self.amb, {}))
        self.transporte.responder("telegram_enviar", {"ok": False, "description": "x"}, status=500)
        mem = {}
        c = telegram.Carteiro(self.amb, mem)
        c.entregar(f"vazou {TOKEN} token=abc")
        self.sem_token(mem, c.reenviar(), self.amb.rede.chamadas)
        self.programar(self.atualizacao(1, f"/liberar {TOKEN}"))
        self.sem_token(telegram.receber(self.amb, mem), mem)
        self.transporte.falhar("telegram_eu", "conexao")
        self.sem_token(telegram.testar(self.amb))


class TestCarteiro(BaseTelegram):
    def test_pendentes_e_reenvio(self):
        mem = {}
        c = telegram.Carteiro(self.amb, mem)
        self.assertFalse(c.entregar("um"))
        self.assertFalse(c.entregar("dois", urgente=True))
        self.assertEqual([p["texto"] for p in mem["pendentes"]], ["um", "dois"])
        self.assertEqual(c.reenviar(), 0)
        self.transporte.responder("telegram_enviar", {"ok": True}, vezes=1)
        self.assertEqual(c.reenviar(), 1)
        self.assertEqual([p["texto"] for p in mem["pendentes"]], ["dois"])
        self.transporte.responder("telegram_enviar", {"ok": True})
        self.assertEqual(c.reenviar(), 1)
        self.assertEqual(mem["pendentes"], [])
        self.assertTrue(c.entregar("três"))

    def test_maximo_de_pendentes(self):
        mem = {}
        c = telegram.Carteiro(self.amb, mem)
        for i in range(60):
            c.entregar(f"m{i}")
        self.assertEqual(len(mem["pendentes"]), telegram.MAX_PENDENTES)
        self.assertEqual(mem["pendentes"][0]["texto"], "m10")

    def test_limite_por_minuto(self):
        self.transporte.responder("telegram_enviar", {"ok": True})
        mem = {}
        c = telegram.Carteiro(self.amb, mem)
        resultados = [c.entregar(f"m{i}") for i in range(25)]
        self.assertEqual(resultados.count(True), 20)
        self.assertEqual(len(mem["pendentes"]), 5)
        self.assertEqual(len(self.transporte.pedidos("telegram_enviar")), 20)
        self.avancar(61)
        self.assertEqual(c.reenviar(), 5)


class TestReceber(BaseTelegram):
    def comando(self, texto):
        self.programar(self.atualizacao(10, texto))
        return telegram.receber(self.amb, {"ultimo_id": 9})

    def test_cada_comando(self):
        casos = {
            "/status": {"resposta": "status"}, "/ajuda": {"resposta": "ajuda"},
            "/relatorio": {"resposta": "relatorio"},
            "/pausar": {"comando": "parar", "argumentos": {}},
            "/retomar": {"comando": "retomar", "argumentos": {}},
            "/soltar_tudo": {"comando": "soltar_tudo", "argumentos": {}},
            "/desbloquear 203.0.113.9": {"comando": "desbloquear", "argumentos": {"ip": "203.0.113.9"}},
            "/desbloquear 2001:DB8::1": {"comando": "desbloquear", "argumentos": {"ip": "2001:db8::1"}},
            "/isolar 15": {"comando": "isolar", "argumentos": {"minutos": 15}},
            "/liberar ac-0123456789ab": {"comando": "desfazer", "argumentos": {"id": "ac-0123456789ab"}},
            "/encerrar ac-0123456789ab": {"comando": "encerrar", "argumentos": {"id": "ac-0123456789ab"}},
        }
        for texto, esperado in casos.items():
            self.assertEqual(self.comando(texto), [esperado], texto)
            if "comando" in esperado:
                self.assertIn(esperado["comando"], principal.COMANDOS)

    def test_desconhecidos(self):
        for texto in ("/status agora", "/pausar ", " /pausar", "/desbloquear 999.1.1.1", "/desbloquear abc",
                      "/isolar 0", "/isolar 61", "/isolar -1", "/liberar ac-xyz", "/liberar ac-0123456789ab; rm",
                      "oi", "/encerrar"):
            self.assertEqual(self.comando(texto), [{"resposta": "desconhecido"}], texto)

    def test_isolar_respeita_config(self):
        cfg = self.montar_config({"isolamento": {"max_min": 10}})
        self.assertEqual(telegram.interpretar("/isolar 11", cfg), {"resposta": "desconhecido"})
        self.assertEqual(telegram.interpretar("/isolar 10", cfg)["comando"], "isolar")

    def test_estranhos_e_grupos(self):
        mem = {}
        self.programar(self.atualizacao(1, "/pausar", de=5, chat=5),
                       self.atualizacao(2, "/pausar", chat=-100, tipo="group"),
                       self.atualizacao(3, "/pausar", de=5),
                       {"update_id": 4, "edited_message": {}},
                       {"update_id": 5, "message": {"from": {"id": DONO}, "chat": {"id": DONO, "type": "private"},
                                                    "date": tempo.epoch(self.agora), "photo": []}},
                       "lixo", {"update_id": "6"})
        self.assertEqual(telegram.receber(self.amb, mem), [])
        self.assertEqual(mem["ignoradas"], 5)
        self.assertEqual(mem["ultimo_id"], 5)
        self.assertEqual(self.transporte.pedidos("telegram_atualizacoes")[0].dados,
                         {"offset": 1, "timeout": 0, "allowed_updates": ["message"]})
        self.assertEqual(self.transporte.pedidos("telegram_enviar"), [])

    def test_encaminhada_ou_de_terceiros_nao_vira_comando(self):
        for indice, chave in enumerate(telegram._DE_TERCEIROS):
            mem = {"ultimo_id": 9}
            atualizacao = self.atualizacao(10 + indice, "/soltar_tudo")
            atualizacao["message"][chave] = {"type": "user"} if chave == "forward_origin" else 1
            self.programar(atualizacao)
            self.assertEqual(telegram.receber(self.amb, mem), [], chave)
            self.assertEqual(mem["ignoradas"], 1, chave)
            self.assertEqual(mem["ultimo_id"], 10 + indice, chave)
        mem = {"ultimo_id": 0}
        atualizacao = self.atualizacao(1, "/soltar_tudo")
        atualizacao["message"]["via_bot"] = None  # basta a chave existir
        self.programar(atualizacao)
        self.assertEqual(telegram.receber(self.amb, mem), [])

    def test_resposta_digitada_pelo_dono_vale(self):
        atualizacao = self.atualizacao(10, "/soltar_tudo")
        atualizacao["message"]["reply_to_message"] = {"message_id": 3, "text": "alerta"}
        self.programar(atualizacao)
        self.assertEqual(telegram.receber(self.amb, {"ultimo_id": 9}),
                         [{"comando": "soltar_tudo", "argumentos": {}}])
        self.assertEqual(self.comando("/soltar_tudo"), [{"comando": "soltar_tudo", "argumentos": {}}])

    def test_velha(self):
        mem = {}
        self.programar(self.atualizacao(7, "/pausar", idade=121), self.atualizacao(8, "/status", idade=120))
        self.assertEqual(telegram.receber(self.amb, mem), [{"resposta": "status"}])
        self.assertEqual(mem["ultimo_id"], 8)
        self.assertEqual(mem["velhas"], 1)

    def test_nao_repete(self):
        mem = {}
        a = self.atualizacao(3, "/pausar")
        self.programar(a)
        self.assertEqual(len(telegram.receber(self.amb, mem)), 1)
        self.programar(a)
        self.assertEqual(telegram.receber(self.amb, mem), [])
        self.assertEqual(self.transporte.pedidos("telegram_atualizacoes")[1].dados["offset"], 4)

    def test_erros(self):
        self.transporte.responder("telegram_atualizacoes", {"ok": False, "description": "Conflict"}, status=409,
                                  vezes=1)
        self.assertEqual(telegram.receber(self.amb, {}), [{"aviso": "conflito_de_bot"}])
        self.transporte.responder("telegram_atualizacoes", {"ok": False}, status=500, vezes=1)
        self.assertEqual(telegram.receber(self.amb, {}), [])
        self.transporte.responder("telegram_atualizacoes", {"ok": True, "result": "x"}, vezes=1)
        self.assertEqual(telegram.receber(self.amb, {}), [])
        self.assertEqual(telegram.receber(self.amb, {}), [])  # fora do ar

    def test_comando_fora_da_lista(self):
        with mock.patch.object(telegram, "SIMPLES", {"/pausar": "explodir"}):
            self.assertEqual(self.comando("/pausar"), [{"resposta": "desconhecido"}])


class TestTestar(BaseTelegram):
    def test_testar(self):
        self.transporte.responder("telegram_eu", {"ok": True, "result": {"is_bot": True}})
        self.transporte.responder("telegram_enviar", {"ok": True}, vezes=1)
        self.assertEqual(telegram.testar(self.amb), (True, "mensagem de teste entregue"))
        self.assertFalse(telegram.testar(self.amb)[0])  # envio falha
        self.transporte.responder("telegram_eu", {"ok": False})
        self.assertFalse(telegram.testar(self.amb)[0])
        self.transporte.responder("telegram_eu", {"ok": False, "description": "Unauthorized"}, status=401)
        ok, motivo = telegram.testar(self.amb)
        self.assertFalse(ok)
        self.assertIn("http", motivo)


if __name__ == "__main__":
    unittest.main()


class TestConfirmacaoDoPainel(unittest.TestCase):
    """/confirmar NNNNNN e /cancelar: a confirmação dos pedidos do painel pelo outro canal."""

    def test_interpretar(self):
        from guardiao import config
        cfg = config.padrao()
        self.assertEqual(telegram.interpretar("/confirmar 012345", cfg),
                         {"comando": "confirmar", "argumentos": {"codigo": "012345"}})
        self.assertEqual(telegram.interpretar("/cancelar", cfg), {"comando": "cancelar", "argumentos": {}})
        for texto in ("/confirmar 12345", "/confirmar 1234567", "/confirmar abcdef", "/confirmar  123456",
                      "/confirmar 123456 ", "/confirmar ١٢٣٤٥٦", "/cancelar agora"):
            with self.subTest(texto):
                self.assertEqual(telegram.interpretar(texto, cfg), {"resposta": "desconhecido"})
        self.assertIn("confirmar", principal.COMANDOS)
        self.assertIn("cancelar", principal.COMANDOS)

    def test_mensagens(self):
        from guardiao.alertas import mensagens
        texto = mensagens.pendencia_do_painel("config_aplicar", ["ssh.limiar_falhas: 8 -> 10"], "012345")
        self.assertIn("Para aplicar responda: /confirmar 012345", texto)
        self.assertIn("Vale 10 minutos.", texto)
        self.assertIn("Se não foi você, ignore esta mensagem e troque a senha do painel.", texto)
        self.assertIn("mudar a configuração", texto)
        self.assertIn("/confirmar", mensagens.ajuda())
        self.assertIn("/cancelar", mensagens.ajuda())
        self.assertIn("painel-senha", mensagens.entrada_no_painel())
        self.assertIn("senhas erradas", mensagens.trava_no_painel())
        self.assertIn("aplicado", mensagens.resultado_do_painel("parar", True, "parado"))
        self.assertIn("não aplicado", mensagens.resultado_do_painel("outro", False, "x"))
        self.assertIn("três", mensagens.codigo_errado(True))
        self.assertIn("Nada foi aplicado", mensagens.codigo_errado())
        self.assertIn("cancelado", mensagens.pendencia_cancelada("modo"))
        self.assertIn("Não há", mensagens.sem_pendencia())
