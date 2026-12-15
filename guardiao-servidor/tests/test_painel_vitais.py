"""Testes dos sinais vitais (guardiao/painel/vitais.py), com amostras de /proc de um Linux real."""

from __future__ import annotations

import unittest

from guardiao.painel import vitais as vi

STAT = """cpu  2196 0 645 966404 772 0 307 286 0 0
cpu0 755 0 174 241316 322 0 159 61 0 0
cpu1 459 0 163 241829 92 0 72 65 0 0
intr 123456 0 0
ctxt 99999
btime 1797000000
processes 1070
"""
STAT2 = """cpu  2296 0 695 966754 872 0 307 286 0 0
cpu0 805 0 199 241491 372 0 159 61 0 0
cpu1 509 0 188 242004 142 0 72 65 0 0
intr 123999 0 0
"""
MEMINFO = """MemTotal:        8000000 kB
MemFree:         1000000 kB
MemAvailable:    4900000 kB
Buffers:          100000 kB
SwapCached:            0 kB
SwapTotal:       2000000 kB
SwapFree:        1500000 kB
"""
LOADAVG = "0.42 0.38 0.35 2/412 1070\n"
NETDEV = """Inter-|   Receive                                                |  Transmit
 face |bytes packets errs drop fifo frame compressed multicast|bytes packets errs drop fifo colls carrier compressed
 lo: 214331 613 0 0 0 0 0 0 214331 613 0 0 0 0 0 0
 eth0: 6249249 28250 0 0 0 0 0 0 11150174 28373 0 0 0 0 0 0
 eth1: 751 5 0 0 0 0 0 0 826 7 0 0 0 0 0 0
"""
NETDEV2 = NETDEV.replace("6249249", "6267449").replace("11150174", "11241174").replace("214331", "999999")
DISKSTATS = """   7       0 loop0 10 0 999 0 0 0 0 0 0 0 0 0 0 0 0 0 0
 254       0 vda 8522 5079 541346 10395 2017 776 36256 1765 0 5648 12635 240 0 9832 472 5 1
 254       1 vda1 8000 5000 500000 10000 2000 700 36000 1700 0 5600 12600 240 0 9800 470 5 1
 259       0 nvme0n1 10 0 100 0 5 0 20 0 0 0 0 0 0 0 0 0 0
 259       1 nvme0n1p1 10 0 100 0 5 0 20 0 0 0 0 0 0 0 0 0 0
   8       0 sda 1 0 2 0 1 0 4 0 0 0 0
"""
DISKSTATS2 = DISKSTATS.replace(" 36256 ", " 36336 ")
SNMP = """Ip: Forwarding DefaultTTL InReceives
Ip: 1 64 28000
Tcp: RtoAlgorithm RtoMin RtoMax MaxConn ActiveOpens PassiveOpens AttemptFails EstabResets CurrEstab InSegs OutSegs
Tcp: 1 200 120000 -1 154 56 18 95 14 28842 34694
Udp: InDatagrams NoPorts
Udp: 10 0
"""
SNMP2 = SNMP.replace("-1 154 56 18 95 14", "-1 155 59 18 95 41")

ARQUIVOS = {"/proc/stat": STAT, "/proc/meminfo": MEMINFO, "/proc/loadavg": LOADAVG, "/proc/net/dev": NETDEV,
            "/proc/diskstats": DISKSTATS, "/proc/net/snmp": SNMP}
ARQUIVOS2 = {"/proc/stat": STAT2, "/proc/meminfo": MEMINFO, "/proc/loadavg": LOADAVG, "/proc/net/dev": NETDEV2,
             "/proc/diskstats": DISKSTATS2, "/proc/net/snmp": SNMP2}


def leitor(arquivos):
    return lambda caminho: arquivos.get(caminho)


def ponto_falso(seq, t, cpu=10.0, **extra):
    p = {"seq": seq, "t": t, "cpu": cpu, "nucleos": None if cpu is None else [cpu, cpu + 2],
         "mem": {"total_kb": 1000, "usada_kb": 250,
         "disponivel_kb": 750, "swap_usada_kb": 0}, "carga": [0.5, 0.4, 0.3], "tarefas": 100,
         "rede": {"rx_bps": 100, "tx_bps": 200}, "disco": {"leitura_bps": 0, "escrita_bps": 512},
         "tcp": {"estabelecidas": 5, "entrando_s": 1.0, "saindo_s": 0.0, "falhas_s": 0.0, "resets_s": 0.0}}
    p.update(extra)
    return p


class TestLeitura(unittest.TestCase):
    def test_completa(self):
        b = vi.ler_bruto(leitor(ARQUIVOS))
        self.assertEqual(b["stat"]["total"], [2196, 0, 645, 966404, 772, 0, 307, 286])
        self.assertEqual(len(b["stat"]["nucleos"]), 2)
        self.assertEqual(b["mem"]["MemAvailable"], 4900000)
        self.assertEqual(b["carga"], {"cargas": [0.42, 0.38, 0.35], "tarefas": 412})
        self.assertEqual(b["rede"], {"rx": 6249249 + 751, "tx": 11150174 + 826})
        self.assertEqual(b["disco"], {"leitura": (541346 + 100 + 2) * 512, "escrita": (36256 + 20 + 4) * 512})
        self.assertEqual(b["tcp"], {"CurrEstab": 14, "ActiveOpens": 154, "PassiveOpens": 56, "AttemptFails": 18,
                                    "EstabResets": 95})

    def test_cada_ausente(self):
        nomes = {"/proc/stat": "stat", "/proc/meminfo": "mem", "/proc/loadavg": "carga", "/proc/net/dev": "rede",
                 "/proc/diskstats": "disco", "/proc/net/snmp": "tcp"}
        for caminho, chave in nomes.items():
            arquivos = dict(ARQUIVOS)
            del arquivos[caminho]
            b = vi.ler_bruto(leitor(arquivos))
            self.assertIsNone(b[chave], caminho)
            self.assertEqual(sum(v is None for v in b.values()), 1)
            p = vi.ponto(b, b, 1, 1, 1.0)
            campo = {"stat": "cpu"}.get(chave, chave)
            self.assertIsNone(p[campo])

    def test_leitor_que_levanta(self):
        def ruim(_caminho):
            raise OSError("negado")
        b = vi.ler_bruto(ruim)
        self.assertTrue(all(v is None for v in b.values()))
        p = vi.ponto(None, b, 1, 1, 1.0)
        self.assertEqual({k for k, v in p.items() if v is not None}, {"seq", "t"})

    def test_linhas_quebradas(self):
        quebrados = {
            "/proc/stat": ["cpu  1 2 x 4 5", "cpu 1 2", "intr 1", "cpu  1 2 3 -4 5 6"],
            "/proc/meminfo": ["MemTotal: abc kB\nMemAvailable: 1\nSwapTotal: 1\nSwapFree: 1", "MemTotal: 5 kB",
                              "MemTotal:\nMemAvailable: 1\nSwapTotal: 1\nSwapFree: 1"],
            "/proc/loadavg": ["0.1 0.2", "a b c 1/2", "0.1 0.2 0.3 12", ""],
            "/proc/net/dev": ["eth0: 1 2 3", "eth0: x 0 0 0 0 0 0 0 1 0 0 0 0 0 0 0", ""],
            "/proc/diskstats": [" 254 0 vda 1 2 x 4 5 6 7 8"],
            "/proc/net/snmp": ["Tcp: CurrEstab\n", "Tcp: CurrEstab ActiveOpens\nTcp: 1",
                               "Tcp: CurrEstab\nTcp: 1", "Tcp: A B\nTcp: x y"],
        }
        chaves = {"/proc/stat": "stat", "/proc/meminfo": "mem", "/proc/loadavg": "carga", "/proc/net/dev": "rede",
                  "/proc/diskstats": "disco", "/proc/net/snmp": "tcp"}
        for caminho, textos in quebrados.items():
            for texto in textos:
                b = vi.ler_bruto(leitor(dict(ARQUIVOS, **{caminho: texto})))
                self.assertIsNone(b[chaves[caminho]], (caminho, texto))
        b = vi.ler_bruto(leitor(dict(ARQUIVOS, **{"/proc/stat": 123})))
        self.assertIsNone(b["stat"])

    def test_sem_interfaces_e_discos(self):
        b = vi.ler_bruto(leitor(dict(ARQUIVOS, **{"/proc/net/dev": NETDEV.split(" eth0")[0],
                                                  "/proc/diskstats": "linha curta\n"})))
        self.assertEqual(b["rede"], {"rx": 0, "tx": 0})
        self.assertEqual(b["disco"], {"leitura": 0, "escrita": 0})


class TestPonto(unittest.TestCase):
    def setUp(self):
        self.b1 = vi.ler_bruto(leitor(ARQUIVOS))
        self.b2 = vi.ler_bruto(leitor(ARQUIVOS2))

    def test_duas_leituras(self):
        p = vi.ponto(self.b1, self.b2, 1797000011, 5021, 1.0)
        self.assertEqual((p["seq"], p["t"]), (5021, 1797000011))
        # total: 100+50+350+100 = 600; ocioso 350+100 = 450 -> 25%
        self.assertEqual(p["cpu"], 25.0)
        self.assertEqual(p["nucleos"], [25.0, 25.0])
        self.assertEqual(p["mem"], {"total_kb": 8000000, "usada_kb": 3100000, "disponivel_kb": 4900000,
                                    "swap_usada_kb": 500000})
        self.assertEqual((p["carga"], p["tarefas"]), ([0.42, 0.38, 0.35], 412))
        self.assertEqual(p["rede"], {"rx_bps": 18200, "tx_bps": 91000})
        self.assertEqual(p["disco"], {"leitura_bps": 0, "escrita_bps": 80 * 512})
        self.assertEqual(p["tcp"], {"estabelecidas": 41, "entrando_s": 3.0, "saindo_s": 1.0, "falhas_s": 0.0,
                                    "resets_s": 0.0})
        p2 = vi.ponto(self.b1, self.b2, 1, 1, 2.0)
        self.assertEqual(p2["rede"]["rx_bps"], 9100)
        self.assertEqual(p2["tcp"]["entrando_s"], 1.5)

    def test_sem_anterior(self):
        p = vi.ponto(None, self.b2, 1, 1, 1.0)
        self.assertIsNone(p["cpu"])
        self.assertIsNone(p["nucleos"])
        self.assertEqual(p["rede"], {"rx_bps": None, "tx_bps": None})
        self.assertEqual(p["tcp"]["estabelecidas"], 41)
        self.assertIsNone(p["tcp"]["entrando_s"])
        self.assertEqual(p["mem"]["usada_kb"], 3100000)

    def test_contador_diminuiu(self):
        p = vi.ponto(self.b2, self.b1, 1, 1, 1.0)
        self.assertIsNone(p["cpu"])
        self.assertIsNone(p["rede"]["rx_bps"])
        self.assertIsNone(p["disco"]["escrita_bps"])
        self.assertIsNone(p["tcp"]["entrando_s"])
        self.assertEqual(p["tcp"]["estabelecidas"], 14)

    def test_casos_de_borda(self):
        self.assertIsNone(vi.ponto(self.b1, self.b1, 1, 1, 1.0)["cpu"])  # nada passou
        self.assertIsNone(vi.ponto(self.b1, self.b2, 1, 1, 0)["rede"]["rx_bps"])
        b3 = vi.ler_bruto(leitor(dict(ARQUIVOS2, **{"/proc/stat": STAT2.replace("cpu1 509", "cpuX 509")})))
        p = vi.ponto(self.b1, b3, 1, 1, 1.0)
        self.assertEqual(p["cpu"], 25.0)
        self.assertIsNone(p["nucleos"])  # núcleos mudaram de número
        b4 = vi.ler_bruto(leitor(dict(ARQUIVOS2, **{"/proc/stat": "cpu  2296 0 695 966754\n"})))
        self.assertIsNone(vi.ponto(self.b1, b4, 1, 1, 1.0)["cpu"])
        tudo_ocupado = vi.ler_bruto(leitor(dict(ARQUIVOS2, **{"/proc/stat": "cpu  2296 0 645 966404 772 0 307 286\n"})))
        self.assertEqual(vi.ponto(self.b1, tudo_ocupado, 1, 1, 1.0)["cpu"], 100.0)


class TestHistorico(unittest.TestCase):
    def test_vazio(self):
        h = vi.Historico()
        self.assertIsNone(h.ultimo())
        self.assertEqual(h.desde(0), [])
        r = h.resumo()
        self.assertEqual(r["pontos"], 0)
        self.assertTrue(all(v is None for k, v in r.items() if k != "pontos"))
        self.assertEqual(h.janela("24h"), {"janela": "24h", "passo_s": 60, "pontos": []})
        with self.assertRaises(ValueError):
            h.janela("1h")

    def test_desde_e_ultimo(self):
        h = vi.Historico()
        for i in range(1, 101):
            h.acrescentar(ponto_falso(i, 6000 + i))
        self.assertEqual(h.ultimo()["seq"], 100)
        self.assertEqual([p["seq"] for p in h.desde(0)], [100])
        self.assertEqual([p["seq"] for p in h.desde(97)], [98, 99, 100])
        self.assertEqual(len(h.desde(1)), 60)
        self.assertEqual(h.desde(1)[-1]["seq"], 100)
        self.assertEqual(len(h.desde(1, maximo=5)), 5)
        self.assertEqual(h.desde(1, maximo=0), [])
        self.assertEqual(h.desde(100), [])
        self.assertEqual([p["seq"] for p in h.desde("x")], [100])
        j = h.janela("15min")
        self.assertEqual((j["janela"], j["passo_s"], len(j["pontos"])), ("15min", 1, 100))

    def test_virada_de_minuto(self):
        h = vi.Historico()
        h.acrescentar(ponto_falso(1, 6000, cpu=10.0))
        h.acrescentar(ponto_falso(2, 6030, cpu=20.0, nucleos=[1.0], rede=None, tcp={"estabelecidas": 3}))
        h.acrescentar(ponto_falso(3, 6059, cpu=None))
        self.assertEqual(h.janela("24h")["pontos"], [])
        h.acrescentar(ponto_falso(4, 6060, cpu=50.0))
        m = h.janela("24h")["pontos"]
        self.assertEqual(len(m), 1)
        self.assertEqual((m[0]["seq"], m[0]["t"]), (3, 6000))
        self.assertEqual(m[0]["cpu"], 15.0)
        self.assertEqual(m[0]["nucleos"], [5.5, 12.0])
        self.assertEqual(m[0]["rede"], {"rx_bps": 100, "tx_bps": 200})
        self.assertEqual(m[0]["tcp"]["estabelecidas"], 4.3)
        self.assertEqual(m[0]["tcp"]["entrando_s"], 1.0)
        self.assertEqual(m[0]["carga"], [0.5, 0.4, 0.3])

    def test_media_estranha(self):
        self.assertIsNone(vi._media(["a", "b"]))
        self.assertIsNone(vi._media([None]))

    def test_tetos(self):
        h = vi.Historico()
        for i in range(1, 1000):
            h.acrescentar(ponto_falso(i, i))
        self.assertEqual(len(h.janela("15min")["pontos"]), 900)
        self.assertEqual(h.janela("15min")["pontos"][0]["seq"], 100)
        h2 = vi.Historico(segundos=10, minutos=1440)
        for i in range(1, 1500):
            h2.acrescentar(ponto_falso(i, i * 60))
        self.assertEqual(len(h2.janela("24h")["pontos"]), 1440)
        self.assertEqual(len(h2.janela("15min")["pontos"]), 10)

    def test_resumo(self):
        h = vi.Historico()
        for i in range(400):
            h.acrescentar(ponto_falso(i + 1, 10000 + i, cpu=50.0 if i >= 340 else 10.0))
        r = h.resumo()
        self.assertEqual(r["pontos"], 400)
        self.assertEqual(r["cpu_agora"], 50.0)
        self.assertEqual(r["cpu_1min"], 50.0)
        self.assertEqual(r["cpu_5min"], 18.0)
        self.assertEqual(r["mem_usada_pct"], 25.0)
        self.assertEqual((r["swap_usada_kb"], r["carga"], r["tarefas"]), (0, [0.5, 0.4, 0.3], 100))
        self.assertEqual((r["rx_bps_1min"], r["tx_bps_1min"]), (100.0, 200.0))
        self.assertEqual((r["tcp_estabelecidas"], r["entrando_s_1min"]), (5, 1.0))
        h.acrescentar(ponto_falso(500, 20000, cpu=None, mem=None, tcp=None, rede=None))
        r = h.resumo()
        self.assertIsNone(r["cpu_agora"])
        self.assertIsNone(r["mem_usada_pct"])
        self.assertIsNone(r["rx_bps_1min"])
        self.assertIsNone(r["tcp_estabelecidas"])


class TestProcDeVerdade(unittest.TestCase):
    def test_le_o_proc(self):
        def ler(caminho):
            try:
                with open(caminho, encoding="utf-8", errors="replace") as f:
                    return f.read(1 << 20)
            except OSError:
                return None
        b1 = vi.ler_bruto(ler)
        soma = 0
        for i in range(200000):  # um pouco de trabalho para o contador andar, sem dormir
            soma += i
        b2 = vi.ler_bruto(ler)
        p = vi.ponto(b1, b2, 1, 2, 0.05)
        if p["cpu"] is not None:
            self.assertGreaterEqual(p["cpu"], 0.0)
            self.assertLessEqual(p["cpu"], 100.0)
        self.assertIsNotNone(b2["stat"])


if __name__ == "__main__":
    unittest.main()
