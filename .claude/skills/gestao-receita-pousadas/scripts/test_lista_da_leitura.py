"""Extração das buscas da Booking do registro do leitor. Dados sintéticos."""
import json
import tempfile
import unittest
from pathlib import Path

import lista_da_leitura as L


def linha(*blocos):
    return json.dumps({"message": {"content": list(blocos)}})


def uso(i, nomes, ci="2027-03-15", co="2027-03-16"):
    e = {"checkin_date": ci, "checkout_date": co}
    return {"type": "tool_use", "id": i, "name": "mcp__Booking_com__accommodations_search_headless",
            "input": {**e, "hotel_names": nomes} if nomes else e}


def resposta(i, hoteis, texto=None):
    t = texto or json.dumps({"accommodations": [{"id": a, "name": f"H{a}", "price": {"book": v, "charges": [
        {"amount": 30, "included_in_display_price": False}, {"amount": 5, "included_in_display_price": True}]}} for a, v in hoteis]})
    return {"type": "tool_result", "tool_use_id": i, "content": [{"type": "text", "text": t}]}


class TestLeitura(unittest.TestCase):
    def test_le_grupos_resposta_em_arquivo_e_busca_livre(self):
        with tempfile.TemporaryDirectory() as d:
            grande = Path(d, "grande.txt")
            grande.write_text(json.dumps({"accommodations": [{"id": 7, "name": "H7", "price": {"book": 900}}]}))
            f = Path(d, "agent-x.jsonl")
            f.write_text("\n".join([linha(uso("a", ["Pousada D'Biagy Premium"]), uso("b", ["DOM Hotel"])),
                                    linha(resposta("a", [(1, 100), (99, 1)])), linha(resposta("b", [(2, 200)])), "lixo",
                                    linha(uso("c", None)), linha(resposta("c", [], f"Output has been saved to {grande}."))]))
            est, livres = L.ler([str(f)], {1, 2})
        self.assertEqual([(x["grupo"], [h["id"] for h in x["hoteis"]]) for x in est], [("G1", [1]), ("G2", [2])])
        self.assertEqual(est[0]["hoteis"][0]["taxas_fora"], 30)
        self.assertEqual(livres[0]["hoteis"], [{"id": 7, "nome": "H7", "total": 900}])

    def test_junta_troca_so_o_relido_e_vazio_nao_apaga(self):
        h = lambda i: [{"id": i, "total": i}]
        at = {"lido_em": "x", "a_partir_de": [{"checkin": "1", "checkout": "2", "grupo": None, "hoteis": h(1)},
                                              {"checkin": "3", "checkout": "4", "grupo": "G1", "hoteis": h(2)},
                                              {"checkin": "3", "checkout": "4", "grupo": "G2", "hoteis": h(3)}]}
        n = [{"checkin": "1", "checkout": "2", "grupo": g, "hoteis": h(8)} for g in ("G1", "G2")] + \
            [{"checkin": "3", "checkout": "4", "grupo": "G1", "hoteis": []}, {"checkin": "3", "checkout": "4", "grupo": "G2", "hoteis": h(9)}]
        r = L.juntar(at, n, "agora")
        self.assertEqual([(x["checkin"], x["grupo"], x["hoteis"][0]["id"]) for x in r["a_partir_de"]],
                         [("1", "G1", 8), ("1", "G2", 8), ("3", "G1", 2), ("3", "G2", 9)])
        self.assertEqual(r["lido_em"], "agora")


if __name__ == "__main__":
    unittest.main()
