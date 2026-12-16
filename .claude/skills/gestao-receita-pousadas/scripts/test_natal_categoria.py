import unittest

import natal_categoria as nc

SCAN = {"P1": {
    "1": [{"id": 7562933, "nome": "Recanto", "total": 2194.58, "hidro": True},
          {"id": 1, "nome": "A", "total": 1000, "nota": 9.5, "hidro": True},
          {"id": 2, "nome": "B", "total": 2000, "nota": 8.0, "hidro": True},
          {"id": 3, "nome": "C", "total": 3000, "nota": 9.8, "hidro": True}],
    "2": [{"id": 2, "nome": "B", "total": 2400, "hidro": True},
          {"id": 4, "nome": "D", "total": 4000, "nota": 9.0, "hidro": True}],
    "4": [{"id": 5, "nome": "E", "total": 1200, "hidro": False},
          {"id": 6, "nome": "F", "total": 1600, "hidro": False}],
    "8": [{"id": 14824789, "nome": "Villa", "total": 2411.24, "hidro": False}]},
    "erros": []}


class TestNatalCategoria(unittest.TestCase):
    def test_faixas_separa_categoria_e_nossos(self):
        fx = nc.faixas(SCAN)["P1"]
        self.assertEqual(fx["nossos"], {"Recanto": 1097.29, "Villa": 1205.62})
        self.assertEqual(fx["hidro"]["n"], 4)            # B entra uma vez, pelo menor preço
        self.assertEqual(fx["hidro"]["valores"], [500, 1000, 1500, 2000])
        self.assertEqual(fx["hidro"]["nota9_n"], 3)
        self.assertEqual(fx["sem_hidro"]["n"], 2)

    def test_avaliar_posicao(self):
        lin = nc.avaliar(SCAN, {"P1": {"Q7": 1908, "Balcony": 2000}}, {"Recanto": 0.575, "Villa": 0.55})
        q7 = [l for l in lin if l["quarto"] == "Q7"][0]
        bal = [l for l in lin if l["quarto"] == "Balcony"][0]
        self.assertEqual(q7["categoria"], "hidro")
        self.assertEqual(q7["posicao"], "faixa")         # R$ 1.097 entre p25 875 e p75 1.625
        self.assertEqual(bal["categoria"], "sem_hidro")
        self.assertEqual(bal["posicao"], "acima")        # R$ 1.100 acima do p75 de 750


if __name__ == "__main__":
    unittest.main()
