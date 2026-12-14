import os
import shutil
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import habilidades  # noqa: E402


class HabilidadesTest(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="hab-")
        self.pasta = os.path.join(self.base, "skills")
        self.tratado = os.path.join(self.base, "tratado")
        os.makedirs(self.pasta)
        os.makedirs(self.tratado)

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def skill(self, nome, codigo, arquivo="skill.py"):
        os.makedirs(os.path.join(self.pasta, nome), exist_ok=True)
        with open(os.path.join(self.pasta, nome, arquivo), "w", encoding="utf-8") as f:
            f.write(codigo)

    def test_pasta_inexistente_nao_tem_skill(self):
        self.assertEqual(habilidades.descobrir(os.path.join(self.base, "nada"), self.tratado), [])

    def test_descobre_em_ordem_alfabetica_e_ignora_o_que_nao_e_skill(self):
        self.skill("b", "X = 1\n")
        self.skill("a", "X = 2\n")
        self.skill("_c", "X = 3\n")
        self.skill("d", "X = 4\n", arquivo="outro.py")
        self.assertEqual([m.X for m in habilidades.descobrir(self.pasta, self.tratado)], [2, 1])

    def test_ignora_skill_cujos_dados_faltam(self):
        self.skill("a", 'DADOS = ["proposicoes"]\nX = 1\n')
        self.assertEqual(habilidades.descobrir(self.pasta, self.tratado), [])
        with open(os.path.join(self.tratado, "proposicoes.json"), "w") as f:
            f.write("[]")
        self.assertEqual(len(habilidades.descobrir(self.pasta, self.tratado)), 1)

    def test_chama_so_o_que_a_skill_define_e_descarta_vazio(self):
        self.skill("a", 'def bloco_vereador(ctx, v):\n    return "A " + v + ctx["x"]\n')
        self.skill("b", "def bloco_vereador(ctx, v):\n    return None\n\ndef bloco_lista(ctx):\n    return 'L'\n")
        h = habilidades.Habilidades(habilidades.descobrir(self.pasta, self.tratado), {"x": "!"})
        self.assertEqual(h.vereador("v"), ["A v!"])
        self.assertEqual(h.lista(), ["L"])

    def test_sem_skills_devolve_listas_vazias(self):
        h = habilidades.Habilidades([], {})
        self.assertEqual((h.vereador("v"), h.lista()), ([], []))


if __name__ == "__main__":
    unittest.main()
