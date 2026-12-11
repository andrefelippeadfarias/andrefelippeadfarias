from __future__ import annotations

from datetime import datetime, timezone

from guardiao.adaptadores import backup
from tests.base import Base

REAIS = "reais/backup/"
MAO = "adaptadores/backup/"
RESTIC = {"adaptadores": {"backup": True},
          "backup": {"ferramenta": "restic", "repositorio": "sftp:backup@cofre.exemplo:/srv/restic"}}
BORG = {"adaptadores": {"backup": True}, "backup": {"ferramenta": "borg", "repositorio": "/srv/backup/borg"}}
UTC = timezone.utc


class TestAnalisadores(Base):
    def texto(self, nome):
        return self.amostra(nome).decode()

    def test_restic_real_varios_grupos(self):
        ultimo, n = backup._restic(self.texto(REAIS + "restic-snapshots-latest-1.json"))
        self.assertEqual((ultimo, n), (datetime(2026, 12, 9, 1, 15, 35, 700452, UTC), 2))
        ultimo, n = backup._restic(self.texto(REAIS + "restic-snapshots-latest-1-host.json"))
        self.assertEqual(n, 1)

    def test_restic_vazio_e_feito_a_mao(self):
        self.assertEqual(backup._restic(self.texto(REAIS + "restic-repositorio-vazio.json")), (None, 0))
        ultimo, n = backup._restic(self.texto(MAO + "restic-tres-grupos.json"))
        self.assertEqual((ultimo, n), (datetime(2026, 12, 9, 6, 0, tzinfo=UTC), 3))

    def test_restic_malformado(self):
        for texto in ("", "{}", '[{"time": "2026-12-09T01:00:00"}]', "[1]", "[{"):
            with self.assertRaises(ValueError):
                backup._restic(texto)

    def test_borg_real_hora_local(self):
        ultimo, n = backup._borg(self.texto(REAIS + "borg-list-last-1.json"), -3)
        self.assertEqual((ultimo, n), (datetime(2026, 12, 9, 4, 16, 30, tzinfo=UTC), 1))
        self.assertEqual(backup._borg(self.texto(REAIS + "borg-repositorio-vazio.json"), -3), (None, 0))
        ultimo, _ = backup._borg(self.texto(MAO + "borg-so-start.json"), 0)
        self.assertEqual(ultimo, datetime(2026, 12, 9, 1, 16, 30, tzinfo=UTC))

    def test_borg_malformado(self):
        for texto in (self.texto(MAO + "borg-hora-invalida.json"), "[]", '{"archives": {}}', "",
                      '{"archives": [1]}', '{"archives": [{"time": "2026-12-09T01:16:30.000000+02:00 lixo"}]}',
                      '{"archives": [{"time": 5}]}'):
            with self.assertRaises(ValueError, msg=texto):
                backup._borg(texto, 0)

    def test_borg_com_fuso_explicito(self):
        ultimo, _ = backup._borg('{"archives": [{"time": "2026-12-09T01:00:00+02:00"}]}', -3)
        self.assertEqual(ultimo, datetime(2026, 12, 8, 23, 0, tzinfo=UTC))

    def test_remoto(self):
        self.assertTrue(backup._remoto("restic", "sftp:u@h:/x"))
        self.assertFalse(backup._remoto("restic", "/srv/restic"))
        self.assertFalse(backup._remoto("restic", "local:/srv/restic"))
        self.assertTrue(backup._remoto("borg", "ssh://u@h/x"))
        self.assertTrue(backup._remoto("borg", "u@h:repo"))
        self.assertFalse(backup._remoto("borg", "/srv/backup"))
        self.assertIsNone(backup._remoto("borg", ""))


class _Base(Base):
    def coletar(self, **kw):
        return backup.coletar(self.amb.leitor, self.cfg, self.agora, **kw)

    def unico(self, c):
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        self.assertEqual(len(c.fatos), 1)
        self.assertEqual(c.fatos[0].chave, "backup")
        return dict(c.fatos[0].dados)


class TestSemFerramenta(_Base):
    def test_padrao_desligado(self):
        d = self.unico(self.coletar())
        self.assertEqual((d["estado"], d["ferramenta"], d["remoto"]), ("desligado", "nenhuma", None))
        self.assertEqual(self.sim.comandos("restic_instantaneos") + self.sim.comandos("borg_arquivos"), [])

    def test_ligado_sem_ferramenta(self):
        self.cfg = self.montar_config({"adaptadores": {"backup": True}})
        d = self.unico(self.coletar())
        self.assertEqual((d["estado"], d["ferramenta"]), ("desligado", "nenhuma"))

    def test_ferramenta_estranha_vira_nenhuma(self):
        cfg = {"adaptadores": {"backup": True}, "backup": {"ferramenta": "rsync"}}
        d = self.unico(backup.coletar(self.amb.leitor, cfg, self.agora))
        self.assertEqual(d["ferramenta"], "nenhuma")


class TestRestic(_Base):
    CONFIG = RESTIC

    def test_saida_real(self):
        self.sim.programar("restic_instantaneos", self.amostra(REAIS + "restic-snapshots-latest-1.json").decode())
        d = self.unico(self.coletar())
        self.assertEqual(d, {"estado": "ok", "ferramenta": "restic", "ultimo": "2026-12-09T01:15:35Z",
                             "idade_h": 10, "copias": None, "remoto": True})

    def test_repositorio_vazio(self):
        self.sim.programar("restic_instantaneos", "[]\n")
        d = self.unico(self.coletar())
        self.assertEqual((d["estado"], d["ultimo"], d["idade_h"], d["copias"]), ("ok", None, None, 0))

    def test_backup_no_futuro_tem_idade_zero(self):
        self.sim.programar("restic_instantaneos", '[{"time": "2027-01-01T00:00:00Z"}]')
        self.assertEqual(self.unico(self.coletar())["idade_h"], 0)

    def test_ausente(self):
        self.assertEqual(self.unico(self.coletar())["estado"], "ausente")

    def test_senha_errada_vira_estado_erro(self):
        self.sim.programar("restic_instantaneos", "", codigo=1,
                           erro=self.amostra(REAIS + "restic-senha-errada.json.stderr").decode())
        d = self.unico(self.coletar())
        self.assertEqual((d["estado"], d["ultimo"]), ("erro", None))

    def test_esgotou(self):
        self.sim.programar("restic_instantaneos", esgotou=True)
        c = self.coletar()
        self.assertEqual((c.erros, c.fatos), ({"backup": "tempo esgotado"}, []))

    def test_vazia_e_malformada(self):
        for texto in ("", "[{", "{}"):
            self.sim.programar("restic_instantaneos", texto)
            self.assertEqual(self.coletar().erros, {"backup": "saída do backup ilegível"})

    def test_pedido_parcial(self):
        self.sim.programar("restic_instantaneos", "[]")
        c = self.coletar(tipos=("lynis",))
        self.assertEqual((c.fatos, c.coletados), ([], ()))
        self.assertEqual(self.sim.comandos("restic_instantaneos"), [])
        self.coletar(tipos=("backup",))
        self.assertEqual(len(self.sim.comandos("restic_instantaneos")), 1)
        self.assertEqual(self.sim.comandos("borg_arquivos"), [])


class TestBorg(_Base):
    CONFIG = BORG

    def test_saida_real(self):
        self.sim.programar("borg_arquivos", self.amostra(REAIS + "borg-list-last-1.json").decode())
        d = self.unico(self.coletar())
        self.assertEqual(d, {"estado": "ok", "ferramenta": "borg", "ultimo": "2026-12-09T04:16:30Z",
                             "idade_h": 7, "copias": None, "remoto": False})
        self.assertEqual(self.sim.comandos("borg_arquivos")[0].args["repositorio"], "/srv/backup/borg")

    def test_repositorio_inexistente(self):
        self.sim.programar("borg_arquivos", "", codigo=2,
                           erro=self.amostra(REAIS + "borg-repositorio-inexistente.json.stderr").decode())
        self.assertEqual(self.unico(self.coletar())["estado"], "erro")

    def test_malformada(self):
        self.sim.programar("borg_arquivos", '{"archives": [{"time": "ontem"}]}')
        self.assertEqual(self.coletar().erros, {"backup": "saída do backup ilegível"})


class TestBorgRemoto(_Base):
    CONFIG = {"adaptadores": {"backup": True}, "backup": {"ferramenta": "borg", "repositorio": "ssh://u@h/repo"}}

    def test_repositorio_remoto_e_lido(self):
        self.sim.programar("borg_arquivos", self.amostra(REAIS + "borg-list-last-1.json").decode())
        c = self.coletar()
        self.assertEqual(c.erros, {})
        d = self.unico(c)
        self.assertEqual((d["estado"], d["ferramenta"], d["remoto"]), ("ok", "borg", True))
        self.assertEqual(self.sim.comandos("borg_arquivos")[0].args["repositorio"], "ssh://u@h/repo")


class TestBorgRepositorioRecusado(_Base):
    CONFIG = {"adaptadores": {"backup": True}, "backup": {"ferramenta": "borg", "repositorio": "u@h:../segredo"}}

    def test_repositorio_que_a_leitura_recusa(self):
        c = self.coletar()
        self.assertEqual(c.erros, {"backup": "repositório do borg fora dos caminhos aceitos"})
        self.assertEqual(self.sim.comandos("borg_arquivos"), [])


class TestLeitorQueFalha(_Base):
    CONFIG = RESTIC

    def test_erro_do_leitor(self):
        class Leitor:
            def rodar(self, *a, **k):
                raise OSError("x")
        c = backup.coletar(Leitor(), self.cfg, self.agora)
        self.assertEqual(c.erros, {"backup": "consulta do backup falhou"})
