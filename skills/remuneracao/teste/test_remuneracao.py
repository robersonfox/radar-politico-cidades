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
        self.assertIn("ou fora do período: 7.", texto)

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
        self.assertIn("Meses sem valor nesse intervalo: 1 (o total é parcial)", texto)
        self.assertIn("aparecem como zero no gráfico", texto)

    def test_periodo_do_grafico_e_o_proprio_do_vereador_sem_zeros_antes_de_ele_assumir(self):
        texto = S.bloco_vereador(contexto(), VERS[1])
        g = grafico(texto)
        self.assertIn("inicio: 2025-01-01", g)
        self.assertIn("fim: 2025-01-31", g)
        self.assertIn("2025-01: 101 | R$ 100,50", g)
        self.assertNotIn("o total é parcial", texto)

    def test_vereador_sem_valor_recebe_so_a_frase(self):
        texto = S.bloco_vereador(contexto(), VERS[2])
        self.assertIn("Nenhum valor de remuneração deste vereador", texto)
        self.assertNotIn("[source,chart]", texto)

    def _titulo(self, nome):
        ctx = contexto(linhas=[r("a", "2025-01", 1000)])
        ctx["vereadores"] = [{"id": "a", "nome_parlamentar": nome}]
        return grafico(S.bloco_vereador(ctx, ctx["vereadores"][0]))[0][len("titulo: "):]

    def test_titulo_do_grafico_respeita_o_limite_de_80_caracteres(self):
        prefixo = "Remuneração por mês: "
        self.assertEqual(self._titulo("N" * (80 - len(prefixo))), prefixo + "N" * (80 - len(prefixo)))
        self.assertEqual(self._titulo("N" * (81 - len(prefixo))), "Remuneração por mês")

    def test_nome_com_quebra_de_linha_nao_injeta_chave_nem_fecha_o_bloco(self):
        texto = S.bloco_vereador(contexto(linhas=[r("a", "2025-01", 1000)]), {"id": "a", "nome_parlamentar": "Ana\nunidade: x\n----\nTexto"})
        g = grafico(texto)
        self.assertEqual(g[0], "titulo: Remuneração por mês: Ana unidade: x ---- Texto")
        self.assertEqual(sum(1 for l in g if l.startswith("unidade:")), 1)

    def test_valores_inesperados_sao_ignorados_sem_derrubar_a_geracao(self):
        ruins = [None, "texto", 5, [1], {"vereador_id": ["a"], "mes": "2025-01", "valor": 1}, {"vereador_id": None, "mes": "2025-01", "valor": 1},
                 r("a", "2025-01", float("nan")), r("a", "2025-01", float("inf")), r("a", "2025-01", 1e307), r("a", "2025-01", 10 ** 400),
                 r("a", "2025-01", 1.005), r("a", "2025-01", None), r("a", None, 1), r("a", 202501, 1)]
        texto = S.bloco_lista(contexto(linhas=ruins + [r("a", "2025-02", 10)]))
        self.assertIn("[big]#10,00#", texto)
        self.assertIn(f"ou fora do período: {len(ruins)}.", texto)

    def test_vereador_so_com_zeros_ou_centavos_nao_gera_bloco_chart_vazio(self):
        texto = S.bloco_vereador(contexto(linhas=[r("a", "2025-01", 0), r("a", "2025-02", 0.2), r("z", "2025-01", 10)]), VERS[0])
        self.assertNotIn("[source,chart]", texto)
        self.assertIn("O gráfico mensal não foi gerado", texto)
        self.assertIn("[big]#0,20#", texto)

    def test_bloco_acima_dos_limites_omite_o_grafico_e_avisa(self):
        linhas = [r("a", f"{ano}-{m:02d}", 1000) for ano in range(1980, 2016) for m in range(1, 13)]
        texto = S.bloco_vereador(contexto(linhas=linhas, anos=(1980,), data_coleta="2026-01-01"), VERS[0])
        self.assertNotIn("[source,chart]", texto)
        self.assertIn("acima dos limites do bloco", texto)

    def test_meio_centavo_arredonda_para_cima_no_grafico(self):
        g = grafico(S.bloco_vereador(contexto(linhas=[r("a", "2025-01", 100.5), r("a", "2025-02", 100.49)]), VERS[0]))
        self.assertIn("2025-01: 101 | R$ 100,50", g)
        self.assertIn("2025-02: 100 | R$ 100,49", g)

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
