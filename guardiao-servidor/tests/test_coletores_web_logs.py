from __future__ import annotations

import os
import unittest

from guardiao import modelos
from guardiao.coletores import web_logs as wl
from tests.base import Base

LOG = "/var/log/nginx/access.log"
LOG2 = "/var/log/apache2/access.log"


def linha(ip="203.0.113.10", alvo="/", status=200, ua="Mozilla/5.0", metodo="GET", extra=""):
    return f'{ip} - - [09/Dec/2026:11:58:00 +0000] "{metodo} {alvo} HTTP/1.1" {status} 10 "-" "{ua}"{extra}\n'


class BaseWeb(Base):
    CONFIG = {"web": {"logs": [LOG, LOG2]}}

    def setUp(self):
        super().setUp()
        self.mem = {}

    def coletar(self, tipos=None):
        c = wl.coletar(self.amb.leitor, self.cfg, self.agora, tipos=tipos, memoria=self.mem)
        for f in c.fatos:
            modelos.validar_fato(f)
        return c

    def iniciar(self, conteudo=b"antigo\n", conteudo2=b""):
        self.sim.arquivo(LOG, conteudo)
        self.sim.arquivo(LOG2, conteudo2)
        c = self.coletar()
        self.assertEqual(c.erros, {})
        return c

    def anexar(self, caminho, texto):
        with open(self.sim.caminho(caminho), "ab") as f:
            f.write(texto.encode() if isinstance(texto, str) else texto)

    def de(self, c, tipo):
        return [f for f in c.fatos if f.tipo == tipo]

    def log(self, c, caminho=LOG):
        return next(f.dados for f in self.de(c, "web_log") if f.dados["caminho"] == caminho)

    def ips(self, c):
        return {f.dados["ip"]: f for f in self.de(c, "web_ip")}


class TestAnalisador(unittest.TestCase):
    def amostra(self, nome):
        return Base.amostra(None, f"coletores/web_logs/{nome}").decode().splitlines()

    def test_nginx(self):
        linhas = [wl._analisar_linha(t) for t in self.amostra("nginx-combined.log")]
        self.assertTrue(all(linhas))
        p = linhas[2]
        self.assertEqual((p["ip"], p["metodo"], p["caminho"], p["status"], p["agente"]),
                         ("203.0.113.10", "POST", "/wp-login.php", 200, "Mozilla/5.0"))
        self.assertEqual(linhas[7]["caminho"], "/.git/config")
        self.assertEqual(linhas[10]["ip"], "2001:db8::5")
        self.assertEqual((linhas[11]["metodo"], linhas[11]["caminho"], linhas[11]["agente"]), (None, None, None))
        self.assertEqual(linhas[12]["agente"], "agente \\x22com aspas\\x22")

    def test_apache(self):
        linhas = [wl._analisar_linha(t) for t in self.amostra("apache-combined.log")]
        self.assertEqual(linhas[0]["quando"].isoformat(), "2026-12-09T08:58:00-03:00")
        self.assertEqual(linhas[1]["caminho"], '/\\";')
        self.assertEqual(linhas[1]["agente"], 'Mozilla/5.0 \\"falso\\"')
        self.assertEqual(linhas[2]["ip"], "203.0.113.31")

    def test_invalidas(self):
        self.assertEqual([wl._analisar_linha(t) for t in self.amostra("invalidas.log")], [None] * 4)

    def test_xff_ignorado(self):
        p = wl._analisar_linha(linha(ip="198.51.100.1", extra=' "203.0.113.99"'))
        self.assertEqual(p["ip"], "198.51.100.1")
        p = wl._analisar_linha('198.51.100.1 - - [09/Dec/2026:11:58:00 +0000] "GET / HTTP/1.1" 200 1 "-" "X-Forwarded-For: 1.2.3.4"')
        self.assertEqual(p["ip"], "198.51.100.1")

    def test_linhas_completas(self):
        self.assertEqual(wl._linhas_completas(b"a\nb\nmeio"), (["a", "b"], 4))
        self.assertEqual(wl._linhas_completas(b"sem fim"), ([], 0))
        self.assertEqual(wl._linhas_completas(b"\xff\xfe\n")[0], ["��"])


class TestColeta(BaseWeb):
    def test_primeira_leitura_comeca_do_fim(self):
        c = self.iniciar(b"".join(linha().encode() for _ in range(3)))
        self.assertEqual(self.de(c, "web_ip"), [])
        d = self.log(c)
        self.assertEqual((d["linhas"], d["posicao"], d["rotacionou"]), (0, d["tamanho"], False))
        self.assertEqual(self.mem["arquivos"][LOG]["deslocamento"], d["tamanho"])
        self.assertEqual(c.descartados, {})

    def test_amostras(self):
        self.iniciar()
        self.anexar(LOG, self.amostra("coletores/web_logs/nginx-combined.log"))
        self.anexar(LOG2, self.amostra("coletores/web_logs/apache-combined.log"))
        c = self.coletar()
        self.assertEqual((c.erros, c.descartados), ({}, {}))
        ips = self.ips(c)
        a = ips["203.0.113.10"].dados
        self.assertEqual((a["total"], a["wp_login"], a["posts"], a["negados"], a["s2xx"], a["s4xx"]),
                         (4, 3, 2, 1, 3, 1))
        self.assertEqual((a["janela_s"], a["inicio"], a["fim"]), (3, "2026-12-09T11:58:00Z", "2026-12-09T11:58:03Z"))
        self.assertEqual(ips["203.0.113.10"].chave, "203.0.113.10/" + str(1796817483))
        self.assertEqual(ips["203.0.113.10"].quando, "2026-12-09T11:58:03Z")
        b = ips["198.51.100.20"].dados
        self.assertEqual((b["total"], b["xmlrpc"], b["nao_encontrados"], b["negados"], b["s5xx"], b["caminho"],
                          b["agente"], b["caminhos_distintos"]),
                         (6, 1, 3, 1, 1, "/.env", "curl/8.5.0", 5))
        self.assertEqual(set(ips["198.51.100.20"].hostil), {"caminho", "agente"})
        self.assertEqual(ips["2001:db8::5"].dados["s3xx"], 1)
        self.assertEqual(ips["192.0.2.1"].dados["total"], 2)
        self.assertEqual(ips["203.0.113.30"].dados["inicio"], "2026-12-09T11:58:00Z")
        self.assertIn("203.0.113.31", ips)
        self.assertEqual((self.log(c)["linhas"], self.log(c, LOG2)["linhas"]), (13, 3))

    def test_linha_pela_metade_fica_para_o_proximo(self):
        self.iniciar()
        meia = linha(ip="198.51.100.9")
        self.anexar(LOG, linha() + meia[:20])
        c = self.coletar()
        self.assertEqual(set(self.ips(c)), {"203.0.113.10"})
        self.anexar(LOG, meia[20:])
        c = self.coletar()
        self.assertEqual(set(self.ips(c)), {"198.51.100.9"})
        self.assertEqual(self.log(c)["posicao"], self.log(c)["tamanho"])

    def test_rotacao_por_inode(self):
        self.iniciar(b"x" * 10 + b"\n")
        inode = self.mem["arquivos"][LOG]["inode"]
        real = self.sim.caminho(LOG)
        novo = str(real) + ".novo"
        with open(novo, "wb") as f:
            f.write((linha(ip="198.51.100.3") * 2).encode())
        os.rename(real, str(real) + ".1")
        os.rename(novo, real)
        c = self.coletar()
        d = self.log(c)
        self.assertNotEqual(d["inode"], inode)
        self.assertTrue(d["rotacionou"])
        self.assertEqual(self.ips(c)["198.51.100.3"].dados["total"], 2)

    def test_arquivo_encolheu(self):
        self.iniciar(b"y" * 500 + b"\n")
        with open(self.sim.caminho(LOG), "wb") as f:  # copytruncate: mesmo inode, menor
            f.write(linha(ip="198.51.100.4").encode())
        c = self.coletar()
        self.assertTrue(self.log(c)["rotacionou"])
        self.assertIn("198.51.100.4", self.ips(c))

    def test_ip_invalido_e_bytes_invalidos(self):
        self.iniciar()
        self.anexar(LOG, self.amostra("coletores/web_logs/invalidas.log"))
        self.anexar(LOG, linha(ua="ag\xff").encode("latin-1") + b"\xff\xfe\x00 lixo\n")
        c = self.coletar()
        d = self.log(c)
        self.assertEqual((d["linhas"], d["invalidas"]), (6, 5))
        self.assertEqual(self.ips(c)["203.0.113.10"].dados["agente"], "ag�")
        self.assertEqual(c.descartados, {})

    def test_hostil_controle_e_tamanho(self):
        self.iniciar()
        self.anexar(LOG, linha(alvo="/" + "a" * 3000, status=404, ua="x\x1b[31m\x07y"))
        c = self.coletar()
        d = self.ips(c)["203.0.113.10"].dados
        self.assertLessEqual(len(d["caminho"]), wl.MAX_HOSTIL)
        self.assertEqual(d["agente"], "x[31my")

    def test_arquivo_ausente_so_daquele_arquivo(self):
        self.sim.arquivo(LOG, b"")
        c = self.coletar()
        self.assertIn("web_log", c.erros)
        self.assertNotIn(LOG2, c.erros["web_log"])
        self.assertIn("web_ip", c.coletados)
        self.anexar(LOG, linha())
        c = self.coletar()
        self.assertIn("203.0.113.10", self.ips(c))

    def test_ausente_que_volta_e_lido_do_comeco(self):
        self.iniciar(b"a\n", b"b\n")
        real = self.sim.caminho(LOG2)
        os.rename(real, str(real) + ".1")  # o inode antigo segue ocupado
        self.assertIn("web_log", self.coletar().erros)
        self.sim.arquivo(LOG2, "")
        self.anexar(LOG2, linha(ip="198.51.100.8"))
        self.assertIn("198.51.100.8", self.ips(self.coletar()))

    def test_pasta_no_lugar_do_log(self):
        self.sim.arquivo(LOG, b"")
        self.sim.pasta(LOG2)
        self.assertIn("web_log", self.coletar().erros)

    def test_pedido_parcial(self):
        self.iniciar()
        self.anexar(LOG, linha())
        c = self.coletar(tipos=("web_ip",))
        self.assertEqual(self.de(c, "web_log"), [])
        self.assertEqual(len(self.de(c, "web_ip")), 1)
        self.assertEqual(self.coletar(tipos=("maquina",)).fatos, [])
        self.assertEqual(self.sim.efeitos_feitos(), [])

    def test_memoria_estragada(self):
        self.sim.arquivo(LOG, linha())
        self.sim.arquivo(LOG2, "")
        self.mem = {"arquivos": {LOG: {"inode": "x", "deslocamento": "y"}}}
        c = self.coletar()
        self.assertEqual(self.log(c)["linhas"], 0)
        self.mem = {"arquivos": "lixo"}
        self.assertEqual(self.coletar().erros, {})

    def test_sem_logs_e_memoria_none(self):
        c = wl.coletar(self.amb.leitor, {"web": {}}, self.agora)
        self.assertEqual((c.fatos, c.erros), ([], {}))


class TestTetos(BaseWeb):
    CONFIG = {"web": {"logs": [LOG, LOG2]}, "registros": {"max_linhas_ciclo": 100}}

    def test_teto_de_linhas_entre_arquivos(self):
        self.iniciar()
        self.anexar(LOG, linha() * 80)
        self.anexar(LOG2, linha(ip="198.51.100.5") * 30)
        c = self.coletar()
        self.assertEqual(self.ips(c)["203.0.113.10"].dados["total"], 80)
        self.assertEqual(self.ips(c)["198.51.100.5"].dados["total"], 20)
        d = self.log(c, LOG2)
        self.assertEqual((d["linhas"], d["descartadas"], d["posicao"]), (30, 10, d["tamanho"]))

    def test_teto_de_bytes_e_linha_gigante(self):
        self.iniciar()
        self.anexar(LOG, b"z" * (wl.MAX_BYTES + 5))
        c = self.coletar()
        d = self.log(c)
        self.assertEqual((d["descartadas"], d["posicao"]), (1, d["tamanho"] - 5))

    def test_teto_de_ips(self):
        self.iniciar()
        self.anexar(LOG, "".join(linha(ip=f"10.0.{i // 250}.{i % 250}") for i in range(wl.MAX_IPS + 10)))
        self.cfg = self.montar_config({"web": {"logs": [LOG]}, "registros": {"max_linhas_ciclo": 1000}})
        c = self.coletar(tipos=("web_ip",))
        self.assertEqual(len(c.fatos), wl.MAX_IPS)


class TestSondasDeIA(BaseWeb):
    CONFIG = {"web": {"logs": [LOG, LOG2]}, "registros": {"max_linhas_ciclo": 5000}}

    def total(self, c):
        lista = self.de(c, "web_total")
        self.assertLessEqual(len(lista), 1)
        return lista[0] if lista else None

    def test_contadores(self):
        self.iniciar()
        sonda = "198.51.100.40"
        self.anexar(LOG, "".join([
            linha(ip=sonda, alvo="/api/tags", status=404, ua="python-requests/2.31"),
            linha(ip=sonda, alvo="/v1/models?x=1", status=404),
            linha(ip=sonda, alvo="/loja/.env", status=404),
            linha(ip=sonda, alvo="/.git/config", status=403),
            linha(ip=sonda, alvo="/wp-content/plugins/akismet/readme.txt", status=404),
            linha(ip=sonda, alvo="/wp-content/plugins/elementor/readme.txt", status=404),
            linha(ip=sonda, alvo="/wp-content/plugins/elementor/x.js", status=404),
            linha(ip=sonda, alvo="/wp-content/plugins/woocommerce/readme.txt", status=200),
            linha(ip=sonda, alvo="/?author=1", status=301),
            linha(ip=sonda, alvo="/wp-json/wp/v2/users", status=200),
            linha(ip=sonda, alvo="/?rest_route=%2Fwp%2Fv2%2Fusers", status=200),
            linha(ip="203.0.113.50", alvo="/blog/", ua="Mozilla/5.0 (compatible; GPTBot/1.2; +https://openai.com/gptbot)"),
            linha(ip="203.0.113.50", alvo="/sobre/", ua="Mozilla/5.0 (compatible; GPTBot/1.2; +https://openai.com/gptbot)"),
            linha(ip="203.0.113.51", alvo="/", ua="Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ClaudeBot/1.0; +claudebot@anthropic.com)"),
            linha(ip="203.0.113.52", alvo="/", status=502),
        ]))
        c = self.coletar()
        self.assertEqual(c.erros, {})
        d = self.ips(c)[sonda].dados
        self.assertEqual((d["sondas_ia"], d["sondas_segredo"], d["plugins_sondados"], d["enumeracao_wp"]),
                         (2, 2, 2, 3))
        self.assertIsNone(d["rastreador"])
        self.assertEqual(self.ips(c)["203.0.113.50"].dados["rastreador"], "gptbot")
        self.assertEqual(self.ips(c)["203.0.113.51"].dados["rastreador"], "claudebot")
        self.assertEqual(self.ips(c)["203.0.113.52"].dados["sondas_ia"], 0)
        t = self.total(c)
        self.assertEqual(t.chave, str(1796817480))
        self.assertEqual((t.dados["total"], t.dados["ips"], t.dados["s5xx"], t.dados["rastreadores_ia"],
                          t.dados["rastreador"], t.dados["wp_login_ips"]), (15, 4, 1, 3, "gptbot", []))
        self.assertFalse(t.hostil)

    def test_regressao_sonda_ia_so_conta_com_recusa(self):
        self.iniciar()
        self.anexar(LOG, "".join([
            linha(ip="198.51.100.81", alvo="/api/tags", status=200),
            linha(ip="198.51.100.82", alvo="/api/tags", status=404),
            linha(ip="198.51.100.83", alvo="/.env", status=200),
            *(linha(ip="198.51.100.84", alvo="/collections", status=200) for _ in range(5)),
        ]))
        d = {ip: (f.dados["sondas_ia"], f.dados["sondas_segredo"]) for ip, f in self.ips(self.coletar()).items()}
        self.assertEqual(d["198.51.100.81"], (0, 0))
        self.assertEqual(d["198.51.100.82"], (1, 0))
        self.assertEqual(d["198.51.100.83"], (0, 1))
        self.assertEqual(d["198.51.100.84"], (0, 0))

    def test_wp_login_ips_so_post_com_200(self):
        self.iniciar()
        self.anexar(LOG, "".join([
            linha(ip="198.51.100.3", alvo="/wp-login.php", metodo="POST", status=200),
            linha(ip="198.51.100.1", alvo="/wp-login.php", metodo="POST", status=200),
            linha(ip="198.51.100.3", alvo="/wp-login.php", metodo="POST", status=200),
            linha(ip="198.51.100.4", alvo="/wp-login.php", metodo="GET", status=200),
            linha(ip="198.51.100.5", alvo="/wp-login.php", metodo="POST", status=302),
            linha(ip="198.51.100.6", alvo="/blog/wp-login.php?redirect_to=x", metodo="POST", status=200),
        ]))
        t = self.total(self.coletar())
        self.assertEqual(t.dados["wp_login_ips"], ["198.51.100.3", "198.51.100.1", "198.51.100.6"])

    def test_wp_login_ips_teto(self):
        self.iniciar()
        self.anexar(LOG, "".join(linha(ip=f"10.1.{i // 250}.{i % 250}", alvo="/wp-login.php", metodo="POST")
                                 for i in range(300)))
        self.assertEqual(len(self.total(self.coletar()).dados["wp_login_ips"]), wl.MAX_WP_LOGIN_IPS)

    def test_sonda_de_poucos_pedidos_nao_e_cortada(self):
        self.iniciar()
        barulho = "".join(linha(ip=f"10.0.{i // 250}.{i % 250}") * 2 for i in range(600))
        sondas = "".join(linha(ip="198.51.100.77", alvo=a, status=404) for a in ("/.env", "/api/tags", "/mcp"))
        self.anexar(LOG, barulho + sondas)
        c = self.coletar(tipos=("web_ip",))
        self.assertEqual(len(c.fatos), wl.MAX_IPS)
        self.assertIn("198.51.100.77", self.ips(c))
        self.assertEqual(self.ips(c)["198.51.100.77"].dados["total"], 3)

    def test_web_total_nao_sai_sem_linha_valida(self):
        c = self.iniciar()
        self.assertIsNone(self.total(c))
        self.anexar(LOG, "lixo que nao e linha\n")
        c = self.coletar()
        self.assertIsNone(self.total(c))
        self.assertEqual(c.erros, {})
        self.anexar(LOG, linha())
        self.assertIsNotNone(self.total(self.coletar(tipos=("web_total",))))

    def test_texto_do_visitante_so_em_campo_hostil(self):
        self.iniciar()
        marca = "XyZ-marca-do-visitante"
        self.anexar(LOG, "".join([
            linha(ip="198.51.100.8", alvo=f"/wp-content/plugins/{marca.lower()}/a?author=1&q={marca}", status=404,
                  ua=f"GPTBot {marca}"),
            linha(ip="198.51.100.8", alvo=f"/.env?{marca}", status=404, ua=f"{marca} ClaudeBot"),
            linha(ip="198.51.100.8", alvo="/wp-login.php", metodo="POST", ua=marca),
        ]))
        c = self.coletar()
        for f in c.fatos:
            for campo, valor in f.dados.items():
                if campo in f.hostil:
                    continue
                self.assertNotIn(marca.lower(), str(valor).lower(), (f.tipo, campo))
        self.assertEqual(self.ips(c)["198.51.100.8"].dados["rastreador"], None)  # último agente não é rastreador


if __name__ == "__main__":
    unittest.main()
