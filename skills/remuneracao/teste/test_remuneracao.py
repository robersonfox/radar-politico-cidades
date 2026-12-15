import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(AQUI)))
sys.path.insert(0, os.path.join(RAIZ, "wiki"))
import neutralidade  # noqa: E402

spec = importlib.util.spec_from_file_location("skill_remuneracao", os.path.join(AQUI, "..", "skill.py"))
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)

RODA = os.path.join(RAIZ, "wiki", "roda.sh")
PALAVRAS = neutralidade.carregar_palavras() + ["mais", "menos", "melhor", "destaque", "ranking", "produtivo", "comparação"]
VERS = [{"id": "a", "nome_parlamentar": "Ana Exemplo"}, {"id": "z", "nome_parlamentar": "Zeca Exemplo"}, {"id": "m", "nome_parlamentar": "Mara Exemplo"}]


def r(vid, mes, valor):
    return {"vereador_id": vid, "mes": mes, "valor": valor}


LINHAS = [r("a", "2025-01", 18402.02), r("a", "2025-02", 18402.02), r("a", "2025-04", 20000), r("z", "2025-01", 100.5),
          r("a", "2025-02", 0.01), r("x", "2025-01", 5), r("a", "2024-12", 7), r("a", "2025-13", 7), r("a", "2025-03", -1),
          r("a", "2025-03", "10"), r("a", "2025-03", True), r("a", "2025-12", 3)]


def contexto(linhas=LINHAS, amostra=False, data_coleta="2025-06-15", anos=(2025,)):
    return {"dados": lambda nome: linhas, "anos": list(anos), "amostra": amostra, "data_coleta": data_coleta,
            "vereadores": VERS, "d_vereador": lambda v: "vereador-" + v["id"],
            "esc": lambda t: t, "wl": lambda d, t: t, "tabela": lambda *a: ""}


def grafico(texto):
    m = re.search(r"\[source,chart\]\n----\n(.*?)\n----", texto, re.S)
    return m.group(1).split("\n")


class TestFormato(unittest.TestCase):
    def test_reais_com_milhar_e_centavos(self):
        self.assertEqual(S.reais(123456700), "1.234.567,00")
        self.assertEqual(S.reais(5), "0,05")
        self.assertEqual(S.reais(1840202), "18.402,02")


class TestLista(unittest.TestCase):
    def test_card_soma_a_classe_no_periodo_e_ignora_linhas_invalidas(self):
        texto = S.bloco_lista(contexto())
        total = 1840202 + 1840202 + 1 + 2000000 + 10050
        self.assertIn(f"[small]#R$# [big]#{S.reais(total)}#", texto)
        self.assertIn("*Valor gasto com a classe*", texto)
        self.assertIn("de 01/2025 a 04/2025", texto)
        self.assertIn("Vereadores com valor nos dados: 2 de 3.", texto)
        self.assertIn("não somadas: 7.", texto)

    def test_nao_lista_valor_por_vereador(self):
        texto = S.bloco_lista(contexto())
        self.assertNotIn("Ana Exemplo", texto)
        self.assertNotIn("18.402", texto)

    def test_sem_valor_nenhum_nao_gera_bloco(self):
        self.assertIsNone(S.bloco_lista(contexto(linhas=[])))
        self.assertIsNone(S.bloco_vereador(contexto(linhas=[]), VERS[0]))

    def test_amostra_avisa(self):
        self.assertIn("amostra parcial", S.bloco_lista(contexto(amostra=True)))


class TestVereador(unittest.TestCase):
    def test_card_e_grafico_mensal_com_valor_exato_no_detalhe(self):
        texto = S.bloco_vereador(contexto(), VERS[0])
        self.assertIn(f"[big]#{S.reais(1840202 + 1840202 + 1 + 2000000)}#", texto)
        g = grafico(texto)
        self.assertIn("por: mes", g)
        self.assertIn("inicio: 2025-01-01", g)
        self.assertIn("fim: 2025-04-30", g)
        self.assertIn("unidade: reais", g)
        self.assertIn("2025-01: 18402 | R$ 18.402,02", g)
        self.assertIn("2025-02: 18402 | R$ 18.402,03", g)
        self.assertIn("2025-04: 20000 | R$ 20.000,00", g)
        self.assertIn("Meses sem valor nos dados deste vereador: 1", texto)

    def test_periodo_do_grafico_e_o_da_classe_para_todos(self):
        g = grafico(S.bloco_vereador(contexto(), VERS[1]))
        self.assertIn("inicio: 2025-01-01", g)
        self.assertIn("fim: 2025-04-30", g)
        self.assertIn("2025-01: 101 | R$ 100,50", g)

    def test_vereador_sem_valor_recebe_so_a_frase(self):
        texto = S.bloco_vereador(contexto(), VERS[2])
        self.assertIn("Nenhum valor de remuneração deste vereador", texto)
        self.assertNotIn("[source,chart]", texto)

    def test_titulo_longo_do_grafico_cai_para_o_curto(self):
        vers = [{"id": "a", "nome_parlamentar": "N" * 90}]
        ctx = contexto(linhas=[r("a", "2025-01", 1000)])
        ctx["vereadores"] = vers
        self.assertIn("titulo: Remuneração por mês", grafico(S.bloco_vereador(ctx, vers[0])))
        self.assertLessEqual(len(grafico(S.bloco_vereador(ctx, vers[0]))[0]) - len("titulo: "), 80)

    def test_texto_passa_na_neutralidade(self):
        for texto in (S.bloco_lista(contexto()), S.bloco_vereador(contexto(), VERS[0]), S.bloco_vereador(contexto(), VERS[2])):
            baixo = texto.lower()
            for palavra in PALAVRAS:
                self.assertIsNone(re.search(r"\b" + re.escape(palavra.lower()) + r"\b", baixo), palavra)


def ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def roda(saida, env_extra):
    env = dict(os.environ, SAIDA_DIR=saida, **env_extra)
    return subprocess.run(["bash", RODA], capture_output=True, text=True, env=env, cwd=RAIZ)


class TestPipeline(unittest.TestCase):
    def test_gera_card_na_lista_e_grafico_no_vereador_e_passa_no_verificador(self):
        dados, saida = tempfile.mkdtemp(prefix="dados-rem-"), tempfile.mkdtemp(prefix="saida-rem-")
        try:
            tratado = os.path.join(dados, "tratado")
            shutil.copytree(os.path.join(RAIZ, "exemplo", "dados", "tratado"), tratado)
            linhas = [{"vereador_id": "vereador-um", "mes": f"2026-{m:02d}", "valor": 1000 + m} for m in range(1, 4)]
            with open(os.path.join(tratado, "remuneracoes.json"), "w", encoding="utf-8") as f:
                json.dump(linhas, f)
            res = roda(saida, {"DADOS_TRATADO": tratado, "CIDADE_CONFIG": os.path.join(RAIZ, "exemplo", "cidade.config.json")})
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            entradas = os.path.join(saida, "wiki", "entradas")
            lista = ler(os.path.join(entradas, "vereadores.adoc"))
            self.assertIn("*Valor gasto com a classe*", lista)
            self.assertIn("[big]#3.006,00#", lista)
            pagina = ler(os.path.join(entradas, "vereador-vereador-um.adoc"))
            self.assertIn("2026-02: 1002 | R$ 1.002,00", pagina)
        finally:
            shutil.rmtree(dados, ignore_errors=True)
            shutil.rmtree(saida, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
