"""Config: padrões seguros, faixas rígidas, erro com o caminho de cada chave e objeto imutável."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from guardiao import config, tempo
from guardiao.config import ConfigInvalida

RAIZ = Path(__file__).resolve().parent.parent


def problemas(dados) -> tuple:
    try:
        config.validar(dados)
    except ConfigInvalida as e:
        return e.problemas
    return ()


def aninhar(caminho: str, valor) -> dict:
    """'ssh.limiar_falhas', 9 -> {'ssh': {'limiar_falhas': 9}}"""
    for chave in reversed(caminho.split(".")):
        valor = {chave: valor}
    return valor


class Base(unittest.TestCase):
    def assertVale(self, caminho: str, valor):
        """A chave aceita o valor (regra entre chaves pode reclamar; a da própria chave, não)."""
        ruins = [p for p in problemas(aninhar(caminho, valor)) if p.startswith(caminho + ":") or p.startswith(caminho + "[")]
        self.assertEqual(ruins, [], f"{caminho}={valor!r}")

    def assertRecusa(self, caminho: str, valor, trecho: str = ""):
        achados = [p for p in problemas(aninhar(caminho, valor)) if p.startswith(caminho)]
        self.assertTrue(achados, f"{caminho}={valor!r} deveria ser recusado")
        if trecho:
            self.assertIn(trecho, " | ".join(achados))


class TestPadroes(Base):
    def test_config_vazio_vale_e_e_seguro(self):
        c = config.validar({})
        self.assertEqual(c, config.padrao())
        self.assertEqual(c.modo_inicial, "observar")
        self.assertEqual(c.ollama.url, "http://127.0.0.1:11434")
        self.assertEqual((c.ollama.orcamento_hora, c.ollama.fila), (120, 50))
        self.assertFalse(c.web.bloqueio_automatico)
        self.assertEqual(c.ssh.portas, [22])
        self.assertEqual((c.ssh.limiar_falhas, c.ssh.janela_s), (8, 600))
        self.assertEqual(c.escalada, ("1h", "24h", "7d"))
        self.assertEqual(c.administradores.validade_aprendido_dias, 30)
        self.assertTrue(c.administradores.aprender_por_chave)
        self.assertEqual(c.backup.idade_max_h, 26)
        self.assertEqual((c.quarentena.tamanho_max_mb, c.isolamento.max_min), (50, 60))
        self.assertEqual(c.dados.pasta, "/var/lib/guardiao")
        self.assertEqual((c.vigia.rapida_s, c.vigia.media_s, c.vigia.lenta_s), (10, 60, 900))
        self.assertEqual(c.telegram.arquivo_token, "/etc/guardiao/segredos/telegram")
        self.assertIsNone(c.telegram.id_dono)
        self.assertIsNone(c.ollama.uid)
        self.assertEqual(c.administradores.ips, [])

    def test_adaptadores_de_rede_e_backup_nascem_desligados(self):
        a = config.padrao().adaptadores
        self.assertEqual(set(a), {"auditd", "lynis", "crowdsec", "fail2ban", "wpcli", "yarax", "ssh_audit", "backup",
                                  "reputacao", "batimento", "docker", "bancos"})
        for nome in ("backup", "reputacao", "batimento"):
            self.assertFalse(a[nome])
        for nome in ("auditd", "lynis", "crowdsec", "docker"):
            self.assertTrue(a[nome])

    def test_secao_parcial_recebe_o_resto_do_padrao(self):
        c = config.validar({"ssh": {"limiar_falhas": 5}, "tetos": {"bloqueios_hora": 300}})
        self.assertEqual((c.ssh.limiar_falhas, c.ssh.janela_s, c.tetos.bloqueios_hora, c.tetos.alertas_hora), (5, 600, 300, 30))

    def test_exemplo_vale_e_mostra_todas_as_chaves(self):
        texto = (RAIZ / "config.exemplo.json").read_text(encoding="utf-8")
        exemplo = json.loads(texto)
        c = config.carregar(RAIZ / "config.exemplo.json")
        self.assertEqual(c.modo_inicial, "observar")

        def folhas(dados, espec, prefixo=""):
            for chave, sub in espec.items():
                self.assertIn(chave, dados, f"config.exemplo.json sem {prefixo}{chave}")
                if "tipo" not in sub:
                    folhas(dados[chave], sub, f"{prefixo}{chave}.")
        folhas(exemplo, config.ESPEC)
        self.assertEqual(c.administradores.ips, ["203.0.113.7/32", "198.51.100.0/24", "2001:db8:1234::/48"])

    def test_tabela_de_chaves(self):
        todas = config.chaves()
        self.assertIn("ssh.limiar_falhas", todas)
        self.assertIn("adaptadores.batimento", todas)
        self.assertNotIn("ssh", todas)
        for caminho, espec in todas.items():
            self.assertIn(espec["tipo"], ("int", "bool", "enum", "texto", "lista"), caminho)
            self.assertTrue(espec["descricao"].strip(), caminho)
            if espec["tipo"] == "int" and espec["padrao"] is not None:
                self.assertTrue(espec["minimo"] <= espec["padrao"] <= espec["maximo"], caminho)
            if espec["tipo"] == "enum":
                self.assertIn(espec["padrao"], espec["valores"], caminho)


class TestImutavel(Base):
    def test_nao_deixa_alterar(self):
        c = config.padrao()
        with self.assertRaises(TypeError):
            c["modo_inicial"] = "proteger"
        with self.assertRaises(TypeError):
            c.ssh["limiar_falhas"] = 1
        with self.assertRaises(TypeError):
            c.ssh.portas.append(2222)
        with self.assertRaises(TypeError):
            c.tetos.update(bloqueios_hora=9999)
        with self.assertRaises((TypeError, AttributeError)):
            c.ssh.limiar_falhas = 1

    def test_leitura_por_atributo_e_por_chave(self):
        c = config.validar({"web": {"sites_wordpress": [{"caminho": "/var/www/a", "usuario": "www-data"}]}})
        self.assertEqual(c.web.sites_wordpress[0].usuario, "www-data")
        self.assertEqual(c["web"]["sites_wordpress"][0]["caminho"], "/var/www/a")
        with self.assertRaises(AttributeError):
            c.nao_existe
        with self.assertRaises(AttributeError):
            c.ssh.nao_existe
        self.assertIs(type(copy.deepcopy(c)), dict)
        self.assertEqual(json.loads(json.dumps(c))["ssh"]["portas"], [22])

    def test_pastas_de_dados(self):
        c = config.validar({"dados": {"pasta": "/srv/guardiao/"}})
        self.assertEqual(c.pasta_de("quarentena"), "/srv/guardiao/quarentena")
        self.assertEqual([c.pasta_de(n) for n in config.SUBPASTAS][1], "/srv/guardiao/evidencias")
        with self.assertRaises(KeyError):
            c.pasta_de("../etc")


class TestEstrutura(Base):
    def test_chave_desconhecida_em_qualquer_nivel(self):
        self.assertIn("inventada: chave desconhecida", problemas({"inventada": 1}))
        self.assertIn("ssh.porta: chave desconhecida", problemas({"ssh": {"porta": 22}}))
        self.assertIn("web.sites_wordpress[0].senha: chave desconhecida",
                      problemas({"web": {"sites_wordpress": [{"caminho": "/var/www/a", "usuario": "u", "senha": "x"}]}}))
        self.assertIn("chave desconhecida", problemas({"ssh\x1b[2J" + "x" * 500: 1})[0])
        self.assertLess(len(problemas({"ssh\x1b[2J" + "x" * 500: 1})[0]), 80)

    def test_lista_todos_os_problemas_com_o_caminho(self):
        achados = problemas({"ssh": {"limiar_falhas": 99, "janela_s": "dez"}, "tetos": {"bloqueios_hora": 301},
                             "ollama": {"url": "http://10.0.0.1:11434"}, "modo_inicial": "atacar", "x": 1})
        self.assertEqual(len(achados), 6)
        for caminho in ("ssh.limiar_falhas:", "ssh.janela_s:", "tetos.bloqueios_hora:", "ollama.url:", "modo_inicial:", "x:"):
            self.assertTrue(any(p.startswith(caminho) for p in achados), caminho)
        try:
            config.validar({"ssh": {"limiar_falhas": 99}, "x": 1})
        except ConfigInvalida as e:
            self.assertIn("ssh.limiar_falhas: deve ficar entre 3 e 30", str(e))
            self.assertIn("x: chave desconhecida", str(e))

    def test_tipos_errados_de_secao_e_raiz(self):
        for raiz in ([], "texto", None, 5):
            self.assertEqual(problemas(raiz), ("config: esperado objeto",))
        self.assertIn("ssh: esperado objeto", problemas({"ssh": [22]}))
        self.assertIn("web.sites_wordpress[0]: esperado objeto", problemas({"web": {"sites_wordpress": ["/var/www"]}}))
        self.assertIn("web.sites_wordpress[0].usuario: chave obrigatória",
                      problemas({"web": {"sites_wordpress": [{"caminho": "/var/www/a"}]}}))

    def test_erro_aceita_texto_unico(self):
        self.assertEqual(ConfigInvalida("um só").problemas, ("um só",))


class TestFaixas(Base):
    def test_todo_inteiro_tem_minimo_e_maximo_rigidos(self):
        inteiros = {c: e for c, e in config.chaves().items() if e["tipo"] == "int"}
        self.assertGreater(len(inteiros), 30)
        for caminho, e in inteiros.items():
            self.assertVale(caminho, e["minimo"])
            self.assertVale(caminho, e["maximo"])
            self.assertRecusa(caminho, e["minimo"] - 1, "deve ficar entre")
            self.assertRecusa(caminho, e["maximo"] + 1, "deve ficar entre")

    def test_faixas_do_projeto(self):
        faixas = {"ssh.limiar_falhas": (3, 30), "tetos.bloqueios_hora": (1, 300), "quarentena.tamanho_max_mb": (1, 50),
                  "isolamento.max_min": (1, 60), "administradores.validade_aprendido_dias": (1, 90),
                  "backup.idade_max_h": (1, 168), "fuso_utc": (-12, 14), "versao": (1, 1)}
        todas = config.chaves()
        for caminho, (minimo, maximo) in faixas.items():
            self.assertEqual((todas[caminho]["minimo"], todas[caminho]["maximo"]), (minimo, maximo), caminho)

    def test_bool_nao_e_inteiro_nem_inteiro_e_bool(self):
        for caminho, e in config.chaves().items():
            if e["tipo"] == "int":
                for ruim in (True, False, 5.0, 5.5, "5", [5], {"v": 5}, float("nan"), float("inf")):
                    self.assertRecusa(caminho, ruim, "inteiro")
                if not e["nulo"]:
                    self.assertRecusa(caminho, None, "inteiro")
            elif e["tipo"] == "bool":
                for ruim in (0, 1, "true", "sim", None, []):
                    self.assertRecusa(caminho, ruim, "true ou false")
                self.assertVale(caminho, True)
                self.assertVale(caminho, False)

    def test_nulo_so_onde_declarado(self):
        self.assertEqual([c for c, e in config.chaves().items() if e.get("nulo")], ["ollama.uid", "telegram.id_dono"])
        self.assertVale("ollama.uid", None)
        self.assertVale("ollama.uid", 998)
        self.assertRecusa("ollama.uid", 0)

    def test_prazo_do_congelamento(self):
        self.assertEqual(config.validar({}).congelamento.prazo, "1h")
        for nome in ("15min", "30min", "1h", "2h", "6h", "12h", "24h"):
            self.assertVale("congelamento.prazo", nome)
        self.assertEqual(config.validar({"congelamento": {"prazo": "24h"}}).congelamento.prazo, "24h")
        for ruim in ("7d", "48h", 60, "", "5min"):
            self.assertRecusa("congelamento.prazo", ruim)

    def test_comandos_aceitos_do_web(self):
        self.assertEqual(list(config.validar({}).web.comandos_aceitos), ["/usr/sbin/sendmail"])
        self.assertVale("web.comandos_aceitos", [])
        self.assertVale("web.comandos_aceitos", ["/usr/sbin/sendmail", "/usr/bin/msmtp", "/opt/a+b/bin/x-y_z.1"])
        self.assertVale("web.comandos_aceitos", [f"/usr/bin/p{i}" for i in range(16)])
        self.assertRecusa("web.comandos_aceitos", ["usr/sbin/sendmail"])
        self.assertRecusa("web.comandos_aceitos", ["sendmail"])
        self.assertRecusa("web.comandos_aceitos", ["/usr/sbin/send mail"])
        self.assertRecusa("web.comandos_aceitos", ["/usr/sbin/sendmail -t"])
        self.assertRecusa("web.comandos_aceitos", ["/usr/../tmp/x"], "..")
        self.assertRecusa("web.comandos_aceitos", ["/usr/sbin/x..y"], "..")
        self.assertRecusa("web.comandos_aceitos", ["/usr/sbin/sendmail;id"])
        self.assertRecusa("web.comandos_aceitos", ["/" + "a" * 255])
        self.assertRecusa("web.comandos_aceitos", ["/usr/sbin/sendmail", "/usr/sbin/sendmail"], "item repetido")
        self.assertRecusa("web.comandos_aceitos", [f"/usr/bin/p{i}" for i in range(17)], "de 0 a 16 itens")

    def test_cdn_redes_do_web(self):
        self.assertEqual(list(config.validar({}).web.cdn_redes), [])
        self.assertVale("web.cdn_redes", [])
        self.assertVale("web.cdn_redes", ["151.101.0.0/16", "203.0.113.7", "2a04:4e40::/32", "2001:db8::1"])
        self.assertVale("web.cdn_redes", ["10.0.0.0/8", "2400::/16"])
        self.assertVale("web.cdn_redes", [f"198.51.{i}.0/24" for i in range(64)])
        cfg = config.validar({"web": {"cdn_redes": ["151.101.7.9/16", "::ffff:1.2.3.0/120"]}})
        self.assertEqual(list(cfg.web.cdn_redes), ["151.101.0.0/16", "1.2.3.0/24"])
        self.assertRecusa("web.cdn_redes", ["cdn.exemplo.com"], "prefixo de /8")
        self.assertRecusa("web.cdn_redes", ["1.2.3.4/33"])
        self.assertRecusa("web.cdn_redes", ["10.0.0.0/7"], "prefixo de /8")
        self.assertRecusa("web.cdn_redes", ["2400::/15"], "/16")
        self.assertRecusa("web.cdn_redes", ["0.0.0.0/0"])
        self.assertRecusa("web.cdn_redes", ["1.2.3.4.5"], "prefixo de /8")
        self.assertRecusa("web.cdn_redes", ["::ffff:1.0.0.0/100"], "prefixo de /8")
        self.assertRecusa("web.cdn_redes", ["151.101.0.0/16", "151.101.0.0/16"], "item repetido")
        self.assertRecusa("web.cdn_redes", ["151.101.0.0/16", "151.101.9.9/16"], "item repetido")
        self.assertRecusa("web.cdn_redes", [f"198.51.{i}.0/24" for i in range(65)], "de 0 a 64 itens")
        self.assertRecusa("web.cdn_redes", "151.101.0.0/16", "esperada lista")
        self.assertRecusa("web.cdn_redes", [151], "esperado texto")

    def test_uids_extras_do_ollama(self):
        self.assertEqual(list(config.validar({}).ollama.uids_extras), [])
        self.assertVale("ollama.uids_extras", [])
        self.assertVale("ollama.uids_extras", [1000, 1, 65533])
        self.assertVale("ollama.uids_extras", list(range(1000, 1016)))
        self.assertRecusa("ollama.uids_extras", [0])
        self.assertRecusa("ollama.uids_extras", [65534])
        self.assertRecusa("ollama.uids_extras", ["1000"])
        self.assertRecusa("ollama.uids_extras", [True])
        self.assertRecusa("ollama.uids_extras", [1000, 1000], "item repetido")
        self.assertRecusa("ollama.uids_extras", list(range(1000, 1017)), "de 0 a 16 itens")
        self.assertRecusa("ollama.uids_extras", 1000, "esperada lista")

    def test_enums(self):
        for caminho, e in config.chaves().items():
            if e["tipo"] == "enum":
                for valor in e["valores"]:
                    self.assertVale(caminho, valor)
                for ruim in ("", "OBSERVAR", "outro", 1, None, True, ["observar"]):
                    self.assertRecusa(caminho, ruim, "esperado um de")
        self.assertRecusa("modo_inicial", "contencao")
        self.assertRecusa("modo_inicial", "parado")


class TestBloqueio(Base):
    def test_primeiro_ate_24h_e_teto_ate_7_dias(self):
        todas = config.chaves()
        self.assertEqual(todas["bloqueio.primeiro"]["valores"][-1], "24h")
        self.assertEqual(todas["bloqueio.teto"]["valores"], tuple(tempo.DURACOES))
        self.assertEqual(max(tempo.segundos(d) for d in todas["bloqueio.teto"]["valores"]), 7 * 86400)
        for ruim in ("2d", "7d", "25h", "8d", "3600", "1h "):
            self.assertRecusa("bloqueio.primeiro", ruim)
        self.assertRecusa("bloqueio.teto", "30d")

    def test_prazos_crescem(self):
        self.assertEqual(config.validar({"bloqueio": {"primeiro": "24h", "segundo": "24h", "teto": "2d"}}).escalada,
                         ("24h", "24h", "2d"))
        for ruim in ({"primeiro": "6h", "segundo": "1h"}, {"segundo": "7d", "teto": "2d"}, {"teto": "30min"}):
            self.assertIn("bloqueio: os prazos devem crescer (primeiro <= segundo <= teto)", problemas({"bloqueio": ruim}))

    def test_cadencias_crescem(self):
        self.assertIn("vigia: as cadências devem crescer (rapida_s < media_s < lenta_s)",
                      problemas({"vigia": {"rapida_s": 60, "media_s": 60}}))
        self.assertEqual(problemas({"vigia": {"rapida_s": 5, "media_s": 30, "lenta_s": 300}}), ())


class TestAdministradores(Base):
    def test_formas_aceitas_viram_cidr_canonico(self):
        c = config.validar({"administradores": {"ips": ["203.0.113.7", "198.51.100.0/24", "10.0.0.0/8", "2001:DB8::/32",
                                                        "2001:db8::1", "192.0.2.1/32"]}})
        self.assertEqual(c.administradores.ips, ["203.0.113.7/32", "198.51.100.0/24", "10.0.0.0/8", "2001:db8::/32",
                                                 "2001:db8::1/128", "192.0.2.1/32"])

    def test_prefixo_largo_demais(self):
        for ruim in ("10.0.0.0/7", "0.0.0.0/0", "128.0.0.0/1", "2001:db8::/31", "::/0", "2000::/3", "0.0.0.0/8",
                     "0.0.0.0", "::"):
            self.assertRecusa("administradores.ips", [ruim], "/8")
        self.assertEqual((config.PREFIXO_MIN_V4, config.PREFIXO_MIN_V6), (8, 32))

    def test_lixo(self):
        for ruim in ("203.0.113.7/24", "exemplo.com", "203.0.113.256", "", "203.0.113.7/33", "2001:db8::/129",
                     "203.0.113.7 ", "fe80::1%eth0", "1.2.3.4; drop", 5, None, ["1.2.3.4"]):
            self.assertRecusa("administradores.ips", [ruim])
        self.assertRecusa("administradores.ips", "203.0.113.7", "esperada lista")
        self.assertRecusa("administradores.ips", ["203.0.113.7", "203.0.113.7/32"], "item repetido")
        self.assertRecusa("administradores.ips", ["203.0.113.%d" % i for i in range(65)], "de 0 a 64 itens")

    def test_usuarios(self):
        self.assertVale("administradores.usuarios", ["ana", "deploy_01", "a.b-c"])
        for ruim in ("ana maria", "", "-rf", "a/b", "x" * 65, "ana\n", "$(id)"):
            self.assertRecusa("administradores.usuarios", [ruim])

    def test_essenciais(self):
        c = config.validar({"essenciais": {"dns": ["1.1.1.1", "2606:4700:4700::1111"], "extras": ["192.0.2.0/24"]}})
        self.assertEqual(c.essenciais.dns, ["1.1.1.1", "2606:4700:4700::1111"])
        for ruim in ("1.1.1.1/32", "0.0.0.0", "dns.exemplo.com", "::"):
            self.assertRecusa("essenciais.dns", [ruim])


class TestOllama(Base):
    def test_so_loopback(self):
        for bom in ("http://127.0.0.1:11434", "http://127.0.0.1", "http://127.5.5.5:8080", "http://[::1]:11434",
                    "http://127.0.0.1:11434/", "http://127.255.255.254:1024", "http://127.0.0.1:65535"):
            self.assertVale("ollama.url", bom)
        self.assertEqual(config.validar({"ollama": {"url": "http://127.0.0.1:11434/"}}).ollama.url, "http://127.0.0.1:11434")

    def test_fora_de_loopback_e_recusado(self):
        ruins = ("http://localhost:11434", "http://10.0.0.5:11434", "http://0.0.0.0:11434", "http://192.168.0.2:11434",
                 "http://203.0.113.9:11434", "https://127.0.0.1:11434", "http://127.0.0.1.evil.example:11434",
                 "http://127.1:11434", "http://127.0.0.1:11434/api", "http://127.0.0.1:11434?x=1", "http://user@127.0.0.1:11434",
                 "http://127.0.0.1@203.0.113.9:11434", "http://[::ffff:127.0.0.1]:11434", "http://[::]:11434",
                 "http://[2001:db8::1]:11434", "http://127.0.0.1:0", "http://127.0.0.1:22", "http://127.0.0.1:1023", "http://127.0.0.1:70000", "http://127.999.0.1:11434",
                 "http://128.0.0.1:11434", "http://0x7f.0.0.1:11434", "http://2130706433:11434", "127.0.0.1:11434", "",
                 "http://127.0.0.1:11434#x", " http://127.0.0.1:11434", "http://127.0.0.1:11434\n", "ftp://127.0.0.1", 5, None)
        for ruim in ruins:
            self.assertRecusa("ollama.url", ruim)
        self.assertRecusa("ollama.url", "http://10.0.0.5:11434", "loopback")

    def test_toda_url_aceita_no_config_monta_a_rede(self):
        """O validador e `rede.base_ollama` têm de concordar: senão o Ambiente falha ao nascer."""
        from guardiao import rede
        for bom in ("http://127.0.0.1:11434", "http://127.0.0.1", "http://127.5.5.5:8080", "http://[::1]:11434",
                    "http://127.255.255.254:1024", "http://127.0.0.1:65535"):
            url = config.validar({"ollama": {"url": bom}}).ollama.url
            self.assertTrue(rede.base_ollama(url).startswith("http://"))
        for ruim in ("http://127.0.0.1:22", "http://127.0.0.1:1023"):
            self.assertRaises(rede.RedeErro, rede.base_ollama, ruim)

    def test_modelo_e_digest(self):
        self.assertVale("ollama.modelo", "qwen3:4b")
        self.assertVale("ollama.modelo", "hf.co/org/modelo-gguf:Q4_K_M")
        for ruim in ("", "qwen3 4b", "modelo;rm", "x" * 121, ":4b", 5):
            self.assertRecusa("ollama.modelo", ruim)
        self.assertVale("ollama.digest", "")
        self.assertVale("ollama.digest", "ab" * 32)
        for ruim in ("abc", "AB" * 32, "sha256:" + "ab" * 32, "g" * 64, None):
            self.assertRecusa("ollama.digest", ruim)

    def test_orcamento_e_fila(self):
        self.assertRecusa("ollama.orcamento_hora", 241)
        self.assertRecusa("ollama.fila", 201)
        self.assertRecusa("ollama.tempo_limite_s", 121)


class TestCaminhosETextos(Base):
    def test_caminhos(self):
        for bom in ("/etc/guardiao/segredos/telegram", "/srv/meu site/token", "/a"):
            self.assertVale("telegram.arquivo_token", bom)
        for ruim in ("relativo/token", "", "/etc/../root/token", "/etc/guardiao/..", "/tmp/a\nb", "/tmp/a\x00b", "/tmp/é",
                     "/tmp/$(id)", "/tmp/a;b", "/" + "a" * 1024, 5, None, "~/token"):
            self.assertRecusa("telegram.arquivo_token", ruim)
        self.assertRecusa("telegram.arquivo_token", "/etc/../x", "`..`")
        self.assertVale("backup.arquivo_senha", "")
        self.assertVale("backup.arquivo_senha", "/etc/guardiao/segredos/restic")
        self.assertRecusa("backup.arquivo_senha", "senha123")
        self.assertRecusa("backup.arquivo_senha", "/etc/../x")

    def test_pastas_de_upload_nunca_sao_pastas_de_sistema(self):
        self.assertEqual(problemas({"web": {"pastas_upload": ["/var/www/site/wp-content/uploads", "/srv/app/uploads/",
                                                               "/home/ana/site/uploads"]}}), ())
        for ruim in ("/", "/etc", "/etc/nginx", "/usr/share/x", "/var", "/var/", "/root/.ssh", "/var/lib/guardiao/quarentena",
                     "/opt/guardiao", "/bin/x", "/boot/grub", "/home", "/proc/1/root", "/dev/shm/x", "/run/user/0",
                     "/var/log", "/var/log/nginx", "/var/spool/cron", "/var/lib/mysql", "/var/backups",
                     "/var/cache/x", "/var/mail"):
            achados = problemas({"web": {"pastas_upload": [ruim]}})
            self.assertTrue(any(p.startswith("web.pastas_upload[0]") for p in achados), ruim)
        self.assertEqual(problemas({"dados": {"pasta": "/"}}), ("dados.pasta: use uma pasta própria, como /var/lib/guardiao",))
        self.assertEqual(len(problemas({"dados": {"pasta": "/var"}})), 1)

    def test_admin_ipv4_mapeado_vira_ipv4(self):
        """Regressão do achado C1 (config): o IP mapeado iria para admins6 e trancaria o dono."""
        c = config.validar({"administradores": {"ips": ["::ffff:10.0.0.1", "::ffff:198.51.100.0/120"]}})
        self.assertEqual(c.administradores.ips, ["10.0.0.1/32", "198.51.100.0/24"])

    def test_sites_wordpress(self):
        site = {"caminho": "/var/www/a", "usuario": "www-data"}
        self.assertVale("web.sites_wordpress", [site, {"caminho": "/var/www/b", "usuario": "site_b"}])
        self.assertRecusa("web.sites_wordpress", [site, dict(site)], "item repetido")
        self.assertRecusa("web.sites_wordpress", [{"caminho": "var/www", "usuario": "www-data"}])
        self.assertRecusa("web.sites_wordpress", [{"caminho": "/var/www/a", "usuario": "root user"}])
        self.assertRecusa("web.sites_wordpress", [site] * 33)

    def test_portas(self):
        self.assertVale("ssh.portas", [22, 2222])
        self.assertRecusa("ssh.portas", [], "de 1 a 8 itens")
        for ruim in ([0], [65536], [22, 22], ["22"], [True], [22.0], list(range(1, 10))):
            self.assertRecusa("ssh.portas", ruim)
        self.assertVale("bancos.redis_portas", [])

    def test_unidades_e_repositorio(self):
        self.assertVale("protegidos.unidades", ["minha-api.service", "mariadb.service", "getty@tty1.service"])
        # só .service: é a unidade que a política reconhece no cgroup; .socket e .timer não protegeriam nada
        for ruim in ("nginx", "nginx.service; rm", "a b.service", ".service", "x.mount", "docker.socket", "backup.timer"):
            self.assertRecusa("protegidos.unidades", [ruim])
        self.assertVale("backup.repositorio", "sftp:backup@cofre.exemplo.com:/srv/restic")
        self.assertRecusa("backup.repositorio", "com espaco")
        self.assertRecusa("backup.repositorio", "x" * 501)

    def test_texto_onde_se_espera_texto(self):
        for caminho, e in config.chaves().items():
            if e["tipo"] == "texto":
                for ruim in (5, None, True, ["x"], {"a": 1}):
                    self.assertRecusa(caminho, ruim, "esperado texto")


class TestRegrasEntreChaves(Base):
    def test_proteger_exige_administrador_e_telegram(self):
        achados = problemas({"modo_inicial": "proteger"})
        self.assertEqual(len(achados), 2)
        self.assertTrue(achados[0].startswith("administradores.ips:"))
        self.assertTrue(achados[1].startswith("telegram.id_dono:"))
        c = config.validar({"modo_inicial": "proteger", "administradores": {"ips": ["203.0.113.7"]},
                            "telegram": {"id_dono": 123456789}})
        self.assertEqual(c.modo_inicial, "proteger")

    def test_backup_com_ferramenta_exige_repositorio(self):
        self.assertEqual(len(problemas({"backup": {"ferramenta": "restic"}})), 1)
        self.assertEqual(problemas({"backup": {"ferramenta": "borg", "repositorio": "/mnt/backup/borg"}}), ())
        self.assertEqual(problemas({"backup": {"ferramenta": "nenhuma"}}), ())

    def test_regras_entre_chaves_so_rodam_com_as_chaves_validas(self):
        achados = problemas({"bloqueio": {"primeiro": "nunca"}, "vigia": {"rapida_s": 60, "media_s": 60}})
        self.assertEqual(len(achados), 1)
        self.assertTrue(achados[0].startswith("bloqueio.primeiro:"))


class TestCarregar(Base):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.arquivo = Path(pasta.name) / "config.json"

    def carregar(self, conteudo):
        self.arquivo.write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
        return config.carregar(self.arquivo)

    def test_arquivo_valido(self):
        self.assertEqual(self.carregar('{"ssh": {"limiar_falhas": 5}}').ssh.limiar_falhas, 5)
        self.assertEqual(self.carregar("{}"), config.padrao())
        self.assertEqual(config.carregar(str(self.arquivo)), config.padrao())

    def test_recusas(self):
        casos = (('{"ssh": {"limiar_falhas": 5, "limiar_falhas": 30}}', "chave repetida"),
                 ('{"modo_inicial": "observar", "modo_inicial": "proteger"}', "chave repetida"),
                 ('{"ssh": {"limiar_falhas": NaN}}', "número inválido"), ('{"fuso_utc": Infinity}', "número inválido"),
                 ('{"fuso_utc": -Infinity}', "número inválido"), ('{"fuso_utc": 1e999}', "fora da faixa"),
                 ('{"ssh": ', "JSON inválido"), ("", "JSON inválido"), ("[]", "esperado objeto"),
                 (b"\xff\xfe{}", "UTF-8"), ('{"x": "' + "a" * 300000 + '"}', "passa de"),
                 ('{"ssh": {"limiar_falhas": 99}}', "ssh.limiar_falhas"))
        for conteudo, trecho in casos:
            with self.assertRaises(ConfigInvalida, msg=trecho) as erro:
                self.carregar(conteudo)
            self.assertIn(trecho, str(erro.exception))

    def test_arquivo_ausente(self):
        with self.assertRaises(ConfigInvalida) as erro:
            config.carregar(self.arquivo.parent / "nao_existe.json")
        self.assertIn("não foi possível ler", str(erro.exception))
        self.assertIsNone(erro.exception.__cause__)


if __name__ == "__main__":
    unittest.main()


class TestZonaIPv6(Base):
    def test_zona_no_config_e_erro(self):
        for caminho in ("administradores.ips", "essenciais.dns", "essenciais.extras", "web.cdn_redes"):
            for valor in ("fe80::1%$(id)", "2001:db8::%x;y/64", "fe80::1%eth0"):
                with self.subTest(caminho=caminho, valor=valor):
                    achados = problemas(aninhar(caminho, [valor]))
                    self.assertTrue(any(caminho in p for p in achados), achados)
