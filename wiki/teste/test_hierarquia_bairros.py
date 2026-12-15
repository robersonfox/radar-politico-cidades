import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hierarquia  # noqa: E402

TODAS = {"bairros", "bairro-santa-maria", "bairro-santa-maria-madalena", "bairro-santa-maria-parte-2"}


class HierarquiaBairrosTest(unittest.TestCase):
    def test_raiz_e_partes_da_raiz(self):
        self.assertIsNone(hierarquia.pai("bairros", TODAS))
        self.assertEqual(hierarquia.pai("bairros-parte-2", TODAS), "bairros")

    def test_bairro_cujo_nome_comeca_com_o_de_outro_continua_filho_da_raiz(self):
        self.assertEqual(hierarquia.pai("bairro-santa-maria-madalena", TODAS), "bairros")
        self.assertEqual(hierarquia.pai("bairro-santa-maria", TODAS), "bairros")

    def test_parte_de_um_bairro_e_filha_dele_so_se_ele_existe(self):
        self.assertEqual(hierarquia.pai("bairro-santa-maria-parte-2", TODAS), "bairro-santa-maria")
        self.assertEqual(hierarquia.pai("bairro-outro-parte-2", TODAS), "bairros")


if __name__ == "__main__":
    unittest.main()
