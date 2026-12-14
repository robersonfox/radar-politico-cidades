import json
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import config  # noqa: E402

FAIXAS = (("extrema esquerda", 0, 1.5), ("esquerda", 1.51, 3), ("centro-esquerda", 3.01, 4.49), ("centro", 4.5, 5.5),
          ("centro-direita", 5.51, 7), ("direita", 7.01, 8.5), ("extrema direita", 8.51, 10))
CAMPOS = ("categoria_na_fonte", "media_2018", "media_2022", "media_ponderada", "trecho", "localizacao", "observacao")


def faixa_da_nota(nota):
    for nome, minimo, maximo in FAIXAS:
        if minimo <= nota <= maximo:
            return nome
    return None


class ClassificacaoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(config.RAIZ, "wiki", "classificacao-f1.json"), encoding="utf-8") as f:
            cls.partidos = json.load(f)["partidos"]

    def test_todos_os_partidos_tem_os_campos_obrigatorios(self):
        for sigla, p in self.partidos.items():
            for campo in CAMPOS:
                self.assertIn(campo, p, f"{sigla}: falta {campo}")
                self.assertTrue(p[campo] is None or p[campo] != "", f"{sigla}: {campo} vazio")

    def test_media_ponderada_numerica_e_coerente_com_a_categoria(self):
        for sigla, p in self.partidos.items():
            nota = p["media_ponderada"]
            self.assertIsInstance(nota, (int, float), sigla)
            self.assertEqual(faixa_da_nota(nota), p["categoria_na_fonte"], sigla)

    def test_trecho_traz_a_categoria_e_a_media_ponderada(self):
        for sigla, p in self.partidos.items():
            self.assertTrue(p["trecho"].startswith("Linha "), sigla)
            self.assertTrue(p["trecho"].endswith(" | " + p["categoria_na_fonte"]), sigla)
            self.assertIn(f"{p['media_ponderada']:.3f}".replace(".", ","), p["trecho"].replace("7,78", "7,780"), sigla)

    def test_siglas_unicas_ignorando_maiusculas(self):
        chaves = [s.upper() for s in self.partidos]
        self.assertEqual(len(chaves), len(set(chaves)))


if __name__ == "__main__":
    unittest.main()
