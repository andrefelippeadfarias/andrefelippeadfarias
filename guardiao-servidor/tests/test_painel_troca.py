"""Testes da pasta de troca entre o vigia e o painel (guardiao/painel/troca.py)."""

from __future__ import annotations

import copy
import json
import os
import stat
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from guardiao import tempo
from guardiao.painel import contrato, troca

UID_PAINEL = 54321
EXEMPLO = Path(__file__).resolve().parent / "amostras" / "painel" / "instantaneo.exemplo.json"


class Relogio:
    def __init__(self):
        self.agora = datetime.now(timezone.utc).replace(microsecond=0)

    def __call__(self):
        return self.agora


class Sorteio:
    def __init__(self):
        self.n = 0

    def __call__(self, n):
        self.n += 1
        return self.n.to_bytes(n, "big")


class BaseTroca(unittest.TestCase):
    def setUp(self):
        if os.geteuid() != 0:
            self.skipTest("precisa de root para chown")
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name) / "troca"
        self.saida = self.raiz / "saida"
        self.respostas_dir = self.saida / "respostas"
        self.pedidos = self.raiz / "pedidos"
        for p in (self.raiz, self.saida, self.respostas_dir):
            p.mkdir()
            os.chmod(p, 0o750)
        os.chown(self.saida, 0, 4321)
        self.pedidos.mkdir()
        os.chmod(self.pedidos, 0o700)
        os.chown(self.pedidos, UID_PAINEL, UID_PAINEL)
        self.relogio = Relogio()
        self.troca = troca.Troca(self.raiz, UID_PAINEL, self.relogio, uid_vigia=0)
        self.n = 0

    def pedido(self, comando="retomar", quando=None, id_=None, nome=None, extra=None, dono=UID_PAINEL, mtime=None):
        self.n += 1
        id_ = id_ or f"{self.n:032x}"
        dados = {"id": id_, "comando": comando, "argumentos": {},
                 "quando": quando or tempo.iso(self.relogio())}
        if extra:
            dados.update(extra)
        caminho = self.pedidos / (nome or id_ + ".json")
        caminho.write_text(json.dumps(dados), encoding="utf-8")
        os.chown(caminho, dono, dono)
        if mtime is not None:
            os.utime(caminho, ns=(mtime, mtime))
        return id_

    def resposta(self, id_, estado="atendido"):
        return {"id": id_, "comando": "retomar", "quando": tempo.iso(self.relogio()), "estado": estado, "texto": "ok"}


class TestConferir(BaseTroca):
    def test_tudo_certo(self):
        self.assertIsNone(self.troca.conferir())

    def test_raiz_ausente(self):
        t = troca.Troca(self.raiz / "nada", UID_PAINEL, self.relogio, uid_vigia=0)
        self.assertIsNotNone(t.conferir())

    def test_saida_link(self):
        os.rename(self.saida, self.raiz / "outra")
        os.symlink(self.raiz / "outra", self.saida)
        self.assertIn("pasta de verdade", self.troca.conferir())

    def test_saida_escrita_grupo(self):
        os.chmod(self.saida, 0o770)
        self.assertIn("escrita", self.troca.conferir())

    def test_respostas_ausente(self):
        os.rmdir(self.respostas_dir)
        self.assertIn("respostas", self.troca.conferir())

    def test_pedidos_dono_errado(self):
        os.chown(self.pedidos, 0, 0)
        self.assertIn("conta do painel", self.troca.conferir())

    def test_pedidos_arquivo(self):
        os.rmdir(self.pedidos)
        self.pedidos.write_text("x")
        self.assertIn("pasta de verdade", self.troca.conferir())

    def test_pedidos_ausente_e_dono_errado_da_raiz(self):
        os.rmdir(self.pedidos)
        self.assertIn("pedidos", self.troca.conferir())
        t = troca.Troca(self.raiz, UID_PAINEL, self.relogio, uid_vigia=999)
        self.assertIn("dono", t.conferir())

    def test_uid_da_conta(self):
        self.assertEqual(troca.uid_da_conta("root"), 0)
        self.assertIsNone(troca.uid_da_conta("conta-que-nao-existe-xyz"))


class TestPublicar(BaseTroca):
    def test_publicar(self):
        self.troca.publicar(contrato.ARQUIVO_CONFIG, {"config": {"a": "é"}, "config_sha": "x"})
        arq = self.saida / contrato.ARQUIVO_CONFIG
        self.assertEqual(json.loads(arq.read_text(encoding="utf-8"))["config"], {"a": "é"})
        self.assertIn("é", arq.read_text(encoding="utf-8"))
        st = os.stat(arq)
        self.assertEqual(stat.S_IMODE(st.st_mode), 0o640)
        self.assertEqual(st.st_gid, 4321)
        self.assertEqual([n for n in os.listdir(self.saida) if n.startswith(".")], [])

    def test_nome_fora(self):
        with self.assertRaises(troca.ErroDeTroca):
            self.troca.publicar("../x.json", {})

    def test_acima_do_limite(self):
        with self.assertRaises(troca.ErroDeTroca):
            self.troca.publicar(contrato.ARQUIVO_CONFIG, {"x": "a" * contrato.MAX_INSTANTANEO})
        self.assertEqual(os.listdir(self.saida), ["respostas"])

    def test_nao_vira_json(self):
        with self.assertRaises(troca.ErroDeTroca):
            self.troca.publicar(contrato.ARQUIVO_CONFIG, {"x": float("nan")})

    def test_substitui(self):
        self.troca.publicar(contrato.ARQUIVO_CONFIG, {"v": 1})
        self.troca.publicar(contrato.ARQUIVO_CONFIG, {"v": 2})
        self.assertEqual(json.loads((self.saida / contrato.ARQUIVO_CONFIG).read_text())["v"], 2)
        self.assertEqual(sorted(os.listdir(self.saida)), ["config.json", "respostas"])

    def test_temporario_preso_e_pasta_sumida(self):
        # Um temporário que não sai (aqui, uma pasta com o nome dele) é erro; arquivo velho é só tirado
        # (veja TestTemporarioVelho).
        os.mkdir(self.saida / (".tmp-" + contrato.ARQUIVO_CONFIG))
        (self.saida / (".tmp-" + contrato.ARQUIVO_CONFIG) / "dentro").write_text("x")
        with self.assertRaises(troca.ErroDeTroca):
            self.troca.publicar(contrato.ARQUIVO_CONFIG, {"v": 1})
        os.unlink(self.saida / (".tmp-" + contrato.ARQUIVO_CONFIG) / "dentro")
        os.rmdir(self.saida / (".tmp-" + contrato.ARQUIVO_CONFIG))
        os.mkdir(self.saida / contrato.ARQUIVO_CONFIG)  # destino é pasta: replace falha
        with self.assertRaises(troca.ErroDeTroca):
            self.troca.publicar(contrato.ARQUIVO_CONFIG, {"v": 1})
        self.assertFalse((self.saida / (".tmp-" + contrato.ARQUIVO_CONFIG)).exists())
        t = troca.Troca(self.raiz / "nada", UID_PAINEL, self.relogio, uid_vigia=0)
        with self.assertRaises(troca.ErroDeTroca):
            t.publicar(contrato.ARQUIVO_CONFIG, {})


class TestConsumir(BaseTroca):
    def test_pedido_bom(self):
        id_ = self.pedido()
        pedidos, descartados = self.troca.consumir()
        self.assertEqual([p["id"] for p in pedidos], [id_])
        self.assertEqual(descartados, 0)
        self.assertEqual(os.listdir(self.pedidos), [])

    def test_ordem_por_modificacao(self):
        a = self.pedido(mtime=3_000_000_000)
        b = self.pedido(mtime=1_000_000_000)
        c = self.pedido(mtime=2_000_000_000)
        pedidos, _ = self.troca.consumir()
        self.assertEqual([p["id"] for p in pedidos], [b, c, a])

    def _descarta(self):
        pedidos, descartados = self.troca.consumir()
        self.assertEqual(pedidos, [])
        self.assertEqual(descartados, 1)
        self.assertEqual([n for n in os.listdir(self.pedidos) if not n.startswith(".")], [])

    def test_link_simbolico(self):
        os.symlink("/etc/passwd", self.pedidos / ("a" * 32 + ".json"))
        self._descarta()
        self.assertTrue(os.path.exists("/etc/passwd"))

    def test_link_fisico(self):
        id_ = self.pedido()
        os.link(self.pedidos / (id_ + ".json"), self.raiz / "outro")
        self._descarta()

    def test_fifo(self):
        os.mkfifo(self.pedidos / ("b" * 32 + ".json"))
        self._descarta()

    def test_pasta(self):
        os.mkdir(self.pedidos / ("c" * 32 + ".json"))
        self._descarta()

    def test_outro_dono(self):
        self.pedido(dono=0)
        self._descarta()

    def test_grande(self):
        self.pedido(extra={"argumentos": {"x": "a" * contrato.MAX_PEDIDO}})
        self._descarta()

    def test_json_quebrado(self):
        p = self.pedidos / ("d" * 32 + ".json")
        p.write_text("{nao")
        os.chown(p, UID_PAINEL, UID_PAINEL)
        self._descarta()

    def test_chave_a_mais(self):
        self.pedido(extra={"origem": "cli"})
        self._descarta()

    def test_chave_repetida(self):
        id_ = "e" * 32
        p = self.pedidos / (id_ + ".json")
        p.write_text('{"id":"%s","id":"%s","comando":"retomar","argumentos":{},"quando":"%s"}'
                     % (id_, id_, tempo.iso(self.relogio())))
        os.chown(p, UID_PAINEL, UID_PAINEL)
        self._descarta()

    def test_comando_fora(self):
        self.pedido(comando="ensaio")
        self._descarta()

    def test_id_diferente_do_nome(self):
        self.pedido(nome="f" * 32 + ".json")
        self._descarta()

    def test_quando_velho(self):
        self.pedido(quando=tempo.iso(self.relogio() - timedelta(seconds=contrato.IDADE_MAX_PEDIDO_S + 5)))
        self._descarta()

    def test_quando_futuro(self):
        self.pedido(quando=tempo.iso(self.relogio() + timedelta(seconds=120)))
        self._descarta()

    def test_quando_impossivel(self):
        self.pedido(quando="2026-02-30T00:00:00Z")
        self._descarta()

    def test_nome_fora_do_padrao(self):
        (self.pedidos / "lixo.txt").write_text("x")
        os.mkdir(self.pedidos / "pasta")
        pedidos, descartados = self.troca.consumir()
        self.assertEqual((pedidos, descartados), ([], 2))
        self.assertEqual(os.listdir(self.pedidos), [])

    def test_temporarios(self):
        novo = self.pedidos / ".x.tmp"
        velho = self.pedidos / ".y.tmp"
        novo.write_text("x")
        velho.write_text("y")
        antigo = self.relogio().timestamp() - 120
        os.utime(velho, (antigo, antigo))
        self.assertEqual(self.troca.consumir(), ([], 0))
        self.assertTrue(novo.exists())
        self.assertFalse(velho.exists())

    def test_bons_e_ruins_juntos(self):
        os.symlink("/etc/passwd", self.pedidos / ("a" * 32 + ".json"))
        bom = self.pedido()
        pedidos, descartados = self.troca.consumir()
        self.assertEqual([p["id"] for p in pedidos], [bom])
        self.assertEqual(descartados, 1)

    def test_sem_pasta(self):
        os.rmdir(self.pedidos)
        self.assertEqual(self.troca.consumir(), ([], 0))
        self.assertEqual(self.troca.esvaziar_fila(), 0)


class TestLimites(BaseTroca):
    def test_por_ciclo(self):
        for _ in range(25):
            self.pedido()
        pedidos, descartados = self.troca.consumir()
        self.assertEqual((len(pedidos), descartados), (20, 5))
        self.assertTrue(self.troca.excedeu)
        self.assertEqual(os.listdir(self.pedidos), [])
        self.pedido()
        self.troca.consumir()
        self.assertFalse(self.troca.excedeu)

    def test_por_hora(self):
        for _ in range(12):
            for _ in range(20):
                self.pedido()
            pedidos, _ = self.troca.consumir()
            self.assertEqual(len(pedidos), 20)
            self.relogio.agora += timedelta(seconds=60)
        self.pedido()
        self.assertEqual(self.troca.consumir(), ([], 1))
        self.assertTrue(self.troca.excedeu)
        self.relogio.agora += timedelta(seconds=3600)
        self.pedido()
        pedidos, _ = self.troca.consumir()
        self.assertEqual(len(pedidos), 1)


class TestFilaGigante(BaseTroca):
    """Uma conta do painel invadida enche a fila: o vigia não lê tudo nem guarda tudo na memória."""

    def test_so_abre_um_tanto_por_chamada_e_apaga_o_resto(self):
        for _ in range(90):
            self.pedido()
        pedidos, descartados = self.troca.consumir()
        self.assertEqual(len(pedidos), contrato.MAX_PEDIDOS_POR_CICLO)
        self.assertEqual(descartados, 90 - contrato.MAX_PEDIDOS_POR_CICLO)
        self.assertTrue(self.troca.excedeu)
        self.assertEqual(os.listdir(self.pedidos), [])

    def test_listagem_tem_teto(self):
        for _ in range(30):
            self.pedido()
        self.assertEqual(len(troca._nomes(os.open(self.pedidos, os.O_RDONLY | os.O_DIRECTORY), teto=10)), 10)

    def test_o_descritor_da_pasta_continua_valendo_depois_de_listar(self):
        self.pedido()
        fd = os.open(self.pedidos, os.O_RDONLY | os.O_DIRECTORY)
        try:
            nomes = troca._nomes(fd)
            self.assertEqual(len(nomes), 1)
            os.close(os.open(nomes[0], os.O_RDONLY, dir_fd=fd))  # ainda dá para abrir por ele
            self.assertEqual(troca._nomes(fd), nomes)             # e para listar de novo
        finally:
            os.close(fd)

    def test_esvaziar_fila_gigante(self):
        for _ in range(150):
            self.pedido()
        self.assertEqual(self.troca.esvaziar_fila(), 150)
        self.assertEqual(os.listdir(self.pedidos), [])


class TestTemporarioVelho(BaseTroca):
    def test_sobra_de_gravacao_interrompida_nao_trava_a_publicacao(self):
        (self.saida / (".tmp-" + contrato.ARQUIVO_CONFIG)).write_text("lixo")
        self.troca.publicar(contrato.ARQUIVO_CONFIG, {"config": {}, "config_sha": "0" * 64})
        self.assertEqual(json.loads((self.saida / contrato.ARQUIVO_CONFIG).read_text())["config_sha"], "0" * 64)
        self.assertEqual([n for n in os.listdir(self.saida) if n.startswith(".tmp-")], [])


class TestRespostas(BaseTroca):
    def setUp(self):
        super().setUp()
        self.fonte = troca.FonteReal(self.raiz, self.relogio, Sorteio())

    def test_ida_e_volta(self):
        id_ = "1" * 32
        self.troca.responder(self.resposta(id_, "aguardando_confirmacao"))
        self.troca.responder(self.resposta(id_))
        self.assertEqual([r["estado"] for r in self.fonte.respostas([id_, "2" * 32, "../x", 5])], ["atendido"])

    def test_invalida(self):
        r = self.resposta("1" * 32)
        r["estado"] = "outro"
        with self.assertRaises(troca.ErroDeTroca):
            self.troca.responder(r)
        self.assertEqual(os.listdir(self.respostas_dir), [])

    def test_resposta_corrompida_nao_volta(self):
        id_ = "3" * 32
        (self.respostas_dir / (id_ + ".json")).write_text("{x")
        self.assertEqual(self.fonte.respostas([id_]), [])

    def test_limpeza_por_idade(self):
        self.troca.responder(self.resposta("1" * 32))
        self.troca.responder(self.resposta("2" * 32))
        antigo = self.relogio().timestamp() - contrato.VALIDADE_RESPOSTA_S - 10
        os.utime(self.respostas_dir / ("1" * 32 + ".json"), (antigo, antigo))
        self.assertEqual(self.troca.limpar_respostas(), 1)
        self.assertEqual(os.listdir(self.respostas_dir), ["2" * 32 + ".json"])

    def test_limpeza_por_quantidade(self):
        base = self.relogio().timestamp() - 1000
        for i in range(contrato.MAX_RESPOSTAS + 3):
            id_ = f"{i:032x}"
            self.troca.responder(self.resposta(id_))
            os.utime(self.respostas_dir / (id_ + ".json"), (base + i, base + i))
        self.assertEqual(self.troca.limpar_respostas(), 3)
        nomes = os.listdir(self.respostas_dir)
        self.assertEqual(len(nomes), contrato.MAX_RESPOSTAS)
        self.assertNotIn(f"{0:032x}.json", nomes)
        self.assertIn(f"{3:032x}.json", nomes)

    def test_limpeza_sem_pasta(self):
        os.rmdir(self.respostas_dir)
        self.assertEqual(self.troca.limpar_respostas(), 0)


class TestInstantaneo(BaseTroca):
    def setUp(self):
        super().setUp()
        self.exemplo = json.loads(EXEMPLO.read_text(encoding="utf-8"))
        self.fonte = troca.FonteReal(self.raiz, self.relogio, Sorteio())
        self.arq = self.saida / contrato.ARQUIVO_INSTANTANEO

    def test_sem_arquivo(self):
        self.assertEqual(self.fonte.instantaneo(), (None, None))
        self.assertIsNone(self.fonte.config())

    def test_le_exemplo_com_idade(self):
        self.troca.publicar(contrato.ARQUIVO_INSTANTANEO, self.exemplo)
        self.relogio.agora = tempo.ler(self.exemplo["gerado_em"]) + timedelta(seconds=7.5)
        dados, idade = self.fonte.instantaneo()
        self.assertEqual(dados, self.exemplo)
        self.assertEqual(idade, 7.5)
        self.relogio.agora -= timedelta(seconds=100)
        self.assertEqual(self.fonte.instantaneo()[1], 0.0)

    def test_corrompido_mantem_o_bom(self):
        self.troca.publicar(contrato.ARQUIVO_INSTANTANEO, self.exemplo)
        self.assertEqual(self.fonte.instantaneo()[0], self.exemplo)
        self.arq.write_text("{quebrado")
        self.assertEqual(self.fonte.instantaneo()[0], self.exemplo)

    def test_nao_confere(self):
        ruim = copy.deepcopy(self.exemplo)
        ruim["versao"] = 99
        self.troca.publicar(contrato.ARQUIVO_INSTANTANEO, ruim)
        self.assertEqual(self.fonte.instantaneo(), (None, None))

    def test_config(self):
        self.troca.publicar(contrato.ARQUIVO_CONFIG, {"config": {"a": 1}, "config_sha": "x"})
        self.assertEqual(self.fonte.config(), {"config": {"a": 1}, "config_sha": "x"})
        self.troca.publicar(contrato.ARQUIVO_CONFIG, {"outra": 1})
        self.assertIsNone(self.fonte.config())
        (self.saida / contrato.ARQUIVO_CONFIG).write_text("{x")
        self.assertIsNone(self.fonte.config())


class TestPontaAPonta(BaseTroca):
    def test_deixar_e_consumir(self):
        fonte = troca.FonteReal(self.raiz, self.relogio, Sorteio())
        id_ = fonte.deixar("desbloquear", {"ip": "203.0.113.9"})
        arq = self.pedidos / (id_ + ".json")
        self.assertEqual(stat.S_IMODE(os.stat(arq).st_mode), 0o600)
        os.chown(arq, UID_PAINEL, UID_PAINEL)
        pedidos, descartados = self.troca.consumir()
        self.assertEqual(descartados, 0)
        self.assertEqual(pedidos[0]["id"], id_)
        self.assertEqual(pedidos[0]["argumentos"], {"ip": "203.0.113.9"})

    def test_deixar_recusa(self):
        fonte = troca.FonteReal(self.raiz, self.relogio, Sorteio())
        with self.assertRaises(troca.ErroDeTroca):
            fonte.deixar("ensaio", {})
        with self.assertRaises(troca.ErroDeTroca):
            fonte.deixar("retomar", {"x": "a" * contrato.MAX_PEDIDO})
        with self.assertRaises(troca.ErroDeTroca):
            troca.FonteReal(self.raiz / "nada", self.relogio, Sorteio()).deixar("retomar", {})
        (self.pedidos / ("." + f"{1:032x}" + ".tmp")).write_text("x")
        sorteio = Sorteio()
        with self.assertRaises(troca.ErroDeTroca):
            troca.FonteReal(self.raiz, self.relogio, sorteio).deixar("retomar", {})
        os.mkdir(self.pedidos / f"{2:032x}.json")  # destino pasta: replace falha
        with self.assertRaises(troca.ErroDeTroca):
            troca.FonteReal(self.raiz, self.relogio, sorteio).deixar("retomar", {})
        self.assertFalse((self.pedidos / ("." + f"{2:032x}" + ".tmp")).exists())


class TestEsvaziar(BaseTroca):
    def test_esvaziar(self):
        self.pedido()
        (self.pedidos / ".x.tmp").write_text("x")
        os.mkdir(self.pedidos / "vazia")
        cheia = self.pedidos / "cheia"
        cheia.mkdir()
        (cheia / "a").write_text("a")
        self.assertEqual(self.troca.esvaziar_fila(), 3)
        self.assertEqual(os.listdir(self.pedidos), ["cheia"])



class TestPastaCheiaNaFila(BaseTroca):
    """P-05: pasta não vazia dentro de pedidos/ sai em profundidade limitada, sem seguir link."""

    def _arvore(self, base: Path, niveis: int) -> None:
        atual = base
        for i in range(niveis):
            atual.mkdir()
            (atual / f"arq{i}").write_text("x")
            os.chown(atual / f"arq{i}", UID_PAINEL, UID_PAINEL)
            os.chown(atual, UID_PAINEL, UID_PAINEL)
            atual = atual / f"sub{i}"

    def test_pasta_com_subpastas_some(self):
        self._arvore(self.pedidos / "lixo", 3)
        (self.pedidos / "lixo" / "outra").mkdir()
        (self.pedidos / "lixo" / "outra" / "a").write_text("y")
        self.troca.consumir()
        self.assertEqual(os.listdir(self.pedidos), [])
        self.assertFalse(self.troca.restos)

    def test_link_dentro_some_e_alvo_fica(self):
        fora = Path(self._tmp.name) / "fora.txt"
        fora.write_text("importante")
        pasta = self.pedidos / "lixo"
        pasta.mkdir()
        os.symlink(fora, pasta / "link")
        os.symlink(Path(self._tmp.name), pasta / "link_pasta")
        os.chown(pasta, UID_PAINEL, UID_PAINEL)
        self.troca.consumir()
        self.assertEqual(os.listdir(self.pedidos), [])
        self.assertEqual(fora.read_text(), "importante")
        self.assertTrue(self.saida.is_dir())

    def test_profundidade_dez_deixa_restos(self):
        self._arvore(self.pedidos / "fundo", 10)
        pedidos, _ = self.troca.consumir()
        self.assertEqual(pedidos, [])
        self.assertTrue(self.troca.restos)
        self.assertTrue((self.pedidos / "fundo").exists())

    def test_restos_zera_no_proximo_consumir(self):
        self._arvore(self.pedidos / "fundo", 10)
        self.troca.consumir()
        self.assertTrue(self.troca.restos)
        import shutil
        shutil.rmtree(self.pedidos / "fundo")
        self.troca.consumir()
        self.assertFalse(self.troca.restos)

    def test_pasta_com_nome_de_pedido_some(self):
        nome = "a" * 32 + ".json"
        self._arvore(self.pedidos / nome, 3)
        pedidos, descartados = self.troca.consumir()
        self.assertEqual(pedidos, [])
        self.assertEqual(descartados, 1)
        self.assertEqual(os.listdir(self.pedidos), [])
        self.assertFalse(self.troca.restos)


if __name__ == "__main__":
    unittest.main()
