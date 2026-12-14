import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import config  # noqa: E402

RAIZ = config.RAIZ


class SessoesComIdMistoTest(unittest.TestCase):
    def test_plenaria_com_id_inteiro_e_reuniao_com_id_texto_no_mesmo_dia(self):
        with tempfile.TemporaryDirectory() as tmp:
            tratado = os.path.join(tmp, "tratado")
            shutil.copytree(os.path.join(RAIZ, "exemplo", "dados", "tratado"), tratado)
            caminho = os.path.join(tratado, "sessoes.json")
            with open(caminho, encoding="utf-8") as f:
                sessoes = json.load(f)
            plenaria = next(s for s in sessoes if s["categoria"] == "plenaria")
            comissao = next(s for s in sessoes if s["categoria"] == "comissao")
            sessoes.append(dict(comissao, id="reuniao-5", data=plenaria["data"]))
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump(sessoes, f, ensure_ascii=False)
            env = dict(os.environ, DADOS_TRATADO=tratado, SAIDA_DIR=os.path.join(tmp, "saida"),
                       CIDADE_CONFIG=os.path.join(RAIZ, "exemplo", "cidade.config.json"))
            r = subprocess.run([sys.executable, "gerar_comissoes_sessoes.py"], cwd=os.path.join(RAIZ, "wiki"),
                               env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
