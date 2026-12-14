import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import agape_spl  # noqa: E402
import exportacao_json  # noqa: E402
import ple  # noqa: E402
import sagl  # noqa: E402
import sapl  # noqa: E402
import sistema_legislativo  # noqa: E402
import splegis  # noqa: E402

DURACAO = 1.5
BASE = "https://camara.exemplo.invalid"


class Relogio:
    def __init__(self):
        self.agora = 100.0
        self.pausas = []

    def monotonic(self):
        return self.agora

    def dormir(self, segundos):
        self.pausas.append(segundos)
        self.agora += segundos

    def abrir(self, corpo):
        def _abrir(url, *args):
            self.agora += DURACAO
            return corpo
        return _abrir


def casos():
    return [
        ("sapl", lambda p, r: sapl.Cliente(BASE, p, abrir=r.abrir("{}"), dormir=r.dormir),
         lambda c, n: c.get(f"x{n}")),
        ("sagl", lambda p, r: sagl.Cliente(BASE, p, abrir=r.abrir("{}"), dormir=r.dormir),
         lambda c, n: c.get(f"x{n}")),
        ("agape_spl", lambda p, r: agape_spl.Cliente(p, abrir=r.abrir("__VIEWSTATE"), dormir=r.dormir),
         lambda c, n: c.get(f"{BASE}/x{n}")),
        ("exportacao_json", lambda p, r: exportacao_json.Cliente(BASE, p, abrir=r.abrir("{}"), dormir=r.dormir),
         lambda c, n: c.get(f"x{n}")),
        ("ple", lambda p, r: ple.Cliente(BASE, p, abrir=r.abrir("{}"), dormir=r.dormir),
         lambda c, n: c.post(f"x{n}", {}, {})),
        ("splegis", lambda p, r: splegis.Cliente(p, abrir=r.abrir("{}"), dormir=r.dormir),
         lambda c, n: c.get(f"{BASE}/x{n}")),
        ("sistema_legislativo", lambda p, r: sistema_legislativo.Cliente(p, abrir=r.abrir("<html></html>"), dormir=r.dormir),
         lambda c, n: c.get(f"{BASE}/x{n}")),
    ]


class PausaContadaDoFimDaRequisicao(unittest.TestCase):
    def test_pausa_de_2s_conta_do_fim_da_requisicao_anterior(self):
        for nome, criar, buscar in casos():
            with self.subTest(conector=nome), tempfile.TemporaryDirectory() as pasta:
                relogio = Relogio()
                with mock.patch("time.monotonic", relogio.monotonic):
                    cliente = criar(pasta, relogio)
                    buscar(cliente, 1)
                    buscar(cliente, 2)
                self.assertEqual(relogio.pausas, [2.0])


if __name__ == "__main__":
    unittest.main()
