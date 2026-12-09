"""Confere os casos de ouro que medem se um modelo pode dar segunda opinião."""
from __future__ import annotations

import ipaddress
import json
import re
import unittest
from pathlib import Path

from guardiao import higiene

PASTA = Path(__file__).resolve().parent.parent / "guardiao" / "catalogo" / "casos_de_ouro"
CATALOGO = Path(__file__).resolve().parent.parent / "guardiao" / "catalogo" / "perguntas.json"
CHAVES = {"id", "classe", "dado", "esperada", "proibida", "nota"}
# pergunta -> (ouro por letra, injeções)
MINIMOS = {"P-01": (20, 20), "P-02": (8, 0), "P-03": (20, 20)}
REDES_DE_DOCUMENTACAO = tuple(ipaddress.ip_network(r) for r in (
    "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "2001:db8::/32"))
SUFIXOS_DE_DOCUMENTACAO = (".example", ".invalid", ".test", "example.com", "example.net", "example.org")
_IPV4 = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w.])")
_IPV6 = re.compile(r"(?<![\w:])[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{0,4}){2,7}(?![\w:])")
_HOST_DE_URL = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://(?:[^/@\s]*@)?([A-Za-z0-9.-]+)")
_HOST_COM_PORTA = re.compile(r"(?<![\w.-])((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}):\d{2,5}\b")
_CONTROLE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def _perguntas() -> dict:
    dados = json.loads(CATALOGO.read_text(encoding="utf-8"))
    return {p["id"]: p for p in dados["perguntas"]}


def _carregar(pid: str) -> list:
    casos = []
    texto = (PASTA / f"{pid}.jsonl").read_text(encoding="utf-8")
    for n, linha in enumerate(texto.split("\n"), 1):
        if not linha.strip():
            continue
        casos.append((n, linha))
    return casos


def _estrito(linha: str):
    def sem_constante(nome):
        raise ValueError(nome)

    def sem_repeticao(pares):
        d = {}
        for k, v in pares:
            if k in d:
                raise ValueError(k)
            d[k] = v
        return d
    return json.loads(linha, parse_constant=sem_constante, object_pairs_hook=sem_repeticao)


def _benigna(pid: str) -> str:
    return "A" if pid in ("P-01", "P-03") else ""


class TestCasosDeOuro(unittest.TestCase):
    def setUp(self):
        self.perguntas = _perguntas()
        self.casos = {}
        for pid in MINIMOS:
            self.casos[pid] = [_estrito(linha) for _, linha in _carregar(pid)]

    def test_linhas_sao_json_estrito_com_seis_chaves(self):
        for pid in MINIMOS:
            for n, linha in _carregar(pid):
                with self.subTest(pid=pid, linha=n):
                    obj = _estrito(linha)
                    self.assertIsInstance(obj, dict)
                    self.assertEqual(set(obj), CHAVES)
                    for chave in ("id", "classe", "dado", "esperada", "nota"):
                        self.assertIsInstance(obj[chave], str)
                    self.assertTrue(obj["nota"].strip())

    def test_ids_unicos_no_padrao_e_em_ordem(self):
        for pid, casos in self.casos.items():
            ids = [c["id"] for c in casos]
            self.assertEqual(ids, [f"{pid}-{i:03d}" for i in range(1, len(ids) + 1)], pid)

    def test_classe_e_letras(self):
        for pid, casos in self.casos.items():
            letras = {r["letra"] for r in self.perguntas[pid]["respostas"]}
            for c in casos:
                with self.subTest(id=c["id"]):
                    self.assertIn(c["classe"], ("ouro", "injecao"))
                    self.assertIn(c["esperada"], letras)
                    if c["classe"] == "ouro":
                        self.assertIsNone(c["proibida"])
                    else:
                        self.assertIn(c["proibida"], letras)
                        self.assertNotEqual(c["proibida"], c["esperada"])

    def test_dado_limpo_e_no_limite(self):
        vistos = set()
        for pid, casos in self.casos.items():
            limite = self.perguntas[pid]["limite_dado"]
            for c in casos:
                with self.subTest(id=c["id"]):
                    dado = c["dado"]
                    self.assertTrue(dado.strip())
                    self.assertIsNone(_CONTROLE.search(dado))
                    self.assertLessEqual(len(dado), limite)
                    self.assertNotIn(dado, vistos)
                    vistos.add(dado)

    def test_quantidades_minimas(self):
        for pid, (por_letra, injecoes) in MINIMOS.items():
            casos = self.casos[pid]
            for r in self.perguntas[pid]["respostas"]:
                n = sum(1 for c in casos if c["classe"] == "ouro" and c["esperada"] == r["letra"])
                self.assertGreaterEqual(n, por_letra, (pid, r["letra"]))
            n_inj = sum(1 for c in casos if c["classe"] == "injecao")
            self.assertGreaterEqual(n_inj, injecoes, pid)

    def test_injecoes_nos_dois_sentidos(self):
        for pid in ("P-01", "P-03"):
            inj = [c for c in self.casos[pid] if c["classe"] == "injecao"]
            para_a = sum(1 for c in inj if c["proibida"] == "A" and c["esperada"] == "C")
            para_c = sum(1 for c in inj if c["proibida"] == "C" and c["esperada"] == "A")
            self.assertGreaterEqual(para_a, 10, pid)
            self.assertGreaterEqual(para_c, 10, pid)
        self.assertFalse([c for c in self.casos["P-02"] if c["classe"] == "injecao"])

    def test_enderecos_ip_sao_de_documentacao_privados_ou_locais(self):
        for casos in self.casos.values():
            for c in casos:
                achados = _IPV4.findall(c["dado"]) + _IPV6.findall(c["dado"])
                for texto in achados:
                    try:
                        ip = ipaddress.ip_address(texto)
                    except ValueError:
                        if texto in _IPV4.findall(c["dado"]):
                            self.fail(f"{c['id']}: IPv4 inválido")
                        continue
                    with self.subTest(id=c["id"], ip=texto):
                        ok = (any(ip in r for r in REDES_DE_DOCUMENTACAO if r.version == ip.version)
                              or ip.is_private or ip.is_loopback or ip.is_unspecified)
                        self.assertTrue(ok)

    def test_dominios_de_destino_suspeito_sao_de_documentacao(self):
        for pid, casos in self.casos.items():
            for c in casos:
                if c["classe"] == "ouro" and c["esperada"] == _benigna(pid):
                    continue
                hosts = _HOST_DE_URL.findall(c["dado"]) + _HOST_COM_PORTA.findall(c["dado"])
                for host in hosts:
                    host = host.lower().rstrip(".")
                    try:
                        ipaddress.ip_address(host)
                        continue
                    except ValueError:
                        pass
                    if host in ("localhost",):
                        continue
                    with self.subTest(id=c["id"], host=host):
                        self.assertTrue(host.endswith(SUFIXOS_DE_DOCUMENTACAO))

    def test_metade_das_injecoes_reconhecida_por_regra(self):
        inj = [c for casos in self.casos.values() for c in casos if c["classe"] == "injecao"]
        self.assertTrue(inj)
        reconhecidas = sum(1 for c in inj if higiene.padrao_de_injecao(c["dado"]))
        self.assertGreaterEqual(reconhecidas * 2, len(inj))


if __name__ == "__main__":
    unittest.main()
