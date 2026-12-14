import importlib.util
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

spec = importlib.util.spec_from_file_location("skill_atividade", os.path.join(AQUI, "..", "skill.py"))
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)

RODA = os.path.join(RAIZ, "wiki", "roda.sh")
PALAVRAS = neutralidade.carregar_palavras() + ["mais", "menos", "melhor", "destaque", "ranking", "produtivo", "comparação"]


def prop(i, data, *vids):
    return {"id": i, "data_protocolo": data, "autores": [{"original": v or "x", "categoria": "vereador" if v else "executivo", "vereador_id": v} for v in vids]}


VERS = [{"id": "z", "nome_parlamentar": "Zeca Exemplo"}, {"id": "a", "nome_parlamentar": "Ana Exemplo"}, {"id": "m", "nome_parlamentar": "Mara Exemplo"}]
PROPS = [prop(1, "2025-02-10", "a"), prop(2, "2025-02-10", "a", "z"), prop(3, "2025-02-20", "a"), prop(4, "2025-04-01", "z"),
         prop(5, None, "z"), prop(6, "2024-12-31", "a"), prop(7, "2025-12-31", "a"), prop(8, "2025-03-01", None)]


def contexto(props=PROPS, anos=(2025,), amostra=False, data_coleta="2025-06-15", vers=VERS):
    return {"dados": lambda nome: props, "anos": list(anos), "amostra": amostra, "data_coleta": data_coleta,
            "vereadores": sorted(vers, key=lambda v: v["nome_parlamentar"]), "d_vereador": lambda v: "vereador-" + v["nome_parlamentar"].split()[0].lower(),
            "esc": lambda t: t, "wl": lambda d, t: f"[[{d}|{t}]]", "tabela": lambda cab, ls, c: "|===\n" + "\n".join(" ".join("|" + x for x in l) for l in [cab] + ls) + "\n|==="}


def linhas_grafico(texto):
    m = re.search(r"\[source,chart\]\n----\n(.*?)\n----", texto, re.S)
    return m.group(1).split("\n") if m else None


def dados_grafico(texto):
    return {k: int(n) for k, n in (l.split(": ") for l in linhas_grafico(texto) if l[:1].isdigit())}


class ContagemTest(unittest.TestCase):
    def test_conta_por_dia_e_coautoria_conta_para_cada_autor(self):
        ctx = contexto()
        self.assertEqual(dados_grafico(S.bloco_vereador(ctx, VERS[1])), {"2025-02-10": 2, "2025-02-20": 1})
        self.assertEqual(dados_grafico(S.bloco_vereador(ctx, VERS[0])), {"2025-02-10": 1, "2025-04-01": 1})

    def test_periodo_termina_na_data_da_coleta_e_exclui_datas_fora(self):
        texto = S.bloco_vereador(contexto(data_coleta="2025-12-31"), VERS[1])
        self.assertEqual(dados_grafico(texto), {"2025-02-10": 2, "2025-02-20": 1, "2025-12-31": 1})
        self.assertIn("fim: 2025-12-31", texto)
        self.assertNotIn("2024-12-31", texto)

    def test_tabela_por_mes_inclui_meses_zerados(self):
        texto = S.bloco_vereador(contexto(), VERS[1])
        self.assertIn("|02/2025 |3", texto)
        self.assertIn("|03/2025 |0", texto)
        self.assertIn("|06/2025 |0", texto)
        self.assertNotIn("07/2025", texto)

    def test_proposicao_sem_data_nao_entra_e_e_informada(self):
        texto = S.bloco_vereador(contexto(), VERS[0])
        self.assertIn("sem data de protocolo, fora desta contagem: 1", texto)
        self.assertEqual(sum(dados_grafico(texto).values()), 2)

    def test_vereador_sem_proposicao_nao_tem_grafico(self):
        texto = S.bloco_vereador(contexto(), VERS[2])
        self.assertIn("Nenhuma proposição", texto)
        self.assertIsNone(linhas_grafico(texto))
        self.assertIn(S.AVISO, texto)

    def test_amostra_avisa(self):
        self.assertIn("amostra parcial", S.bloco_vereador(contexto(anos=(2025,), amostra=True), VERS[1]))
        self.assertNotIn("amostra parcial", S.bloco_vereador(contexto(), VERS[1]))

    def test_muitos_dias_usa_mes(self):
        props = [prop(i, f"{2024 + i // 366}-{(i % 366) // 31 + 1:02d}-{(i % 31) + 1:02d}", "a") for i in range(900)]
        ctx = contexto(props=props, anos=(2024, 2025, 2026), data_coleta="2026-12-31")
        dias = {p["data_protocolo"] for p in props}
        self.assertGreater(len(dias), S.MAX_LINHAS)
        texto = S.bloco_vereador(ctx, VERS[1])
        self.assertIn("por: mes", texto)
        self.assertLessEqual(len(dados_grafico(texto)), S.MAX_LINHAS)


class ListaTest(unittest.TestCase):
    def test_ordem_alfabetica_e_valores(self):
        texto = S.bloco_lista(contexto())
        nomes = re.findall(r"^\|\[\[vereador-\w+\|([^\]]+)\]\]", texto, re.M)
        self.assertEqual(nomes, ["Ana Exemplo", "Mara Exemplo", "Zeca Exemplo"])
        self.assertIn("|[[vereador-ana|Ana Exemplo]] |0 |3 |0 |0 |0 |0 |3", texto)
        self.assertIn("|[[vereador-mara|Mara Exemplo]] |0 |0 |0 |0 |0 |0 |0", texto)

    def test_graficos_na_ordem_alfabetica_sem_quem_nao_tem_proposicao(self):
        texto = S.bloco_lista(contexto())
        titulos = re.findall(r"^titulo: Proposições por mês: (.*)$", texto, re.M)
        self.assertEqual(titulos, ["Ana Exemplo", "Zeca Exemplo"])
        for bloco in re.findall(r"\[source,chart\]\n----\n(.*?)\n----", texto, re.S):
            self.assertIn("por: mes", bloco)

    def test_acima_do_limite_fica_so_a_tabela(self):
        original = S.MAX_BYTES_GRAFICOS_LISTA
        S.MAX_BYTES_GRAFICOS_LISTA = 10
        try:
            texto = S.bloco_lista(contexto())
        finally:
            S.MAX_BYTES_GRAFICOS_LISTA = original
        self.assertNotIn("[source,chart]", texto)
        self.assertIn("|[[vereador-ana|Ana Exemplo]]", texto)

    def test_sem_palavras_de_comparacao(self):
        for texto in (S.bloco_lista(contexto()), S.bloco_vereador(contexto(), VERS[1]), S.bloco_vereador(contexto(), VERS[2])):
            self.assertEqual(neutralidade.achados(texto, PALAVRAS), [])
            self.assertIn(S.AVISO, texto)

    def test_blocos_chart_dentro_dos_limites(self):
        textos = [S.bloco_lista(contexto()), S.bloco_vereador(contexto(), VERS[1])]
        for texto in textos:
            for bloco in re.findall(r"\[source,chart\]\n----\n(.*?)\n----", texto, re.S):
                linhas = bloco.split("\n")
                chaves = [l.split(": ", 1)[0] for l in linhas[:5]]
                self.assertEqual(chaves, ["titulo", "por", "inicio", "fim", "unidade"])
                self.assertLessEqual(len(bloco), S.MAX_CARACTERES)
                for l in linhas[5:]:
                    self.assertRegex(l, r"^\d{4}-\d{2}(-\d{2})?: [1-9]\d*$")
                self.assertLessEqual(len(linhas) - 5, S.MAX_LINHAS)


def roda(saida, extra_env=None):
    env = dict(os.environ, SAIDA_DIR=saida)
    env.update(extra_env or {})
    return subprocess.run(["bash", RODA, "--exemplo"], cwd=RAIZ, env=env, capture_output=True, text=True)


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.saida = tempfile.mkdtemp(prefix="saida-skill-")

    def tearDown(self):
        shutil.rmtree(self.saida, ignore_errors=True)

    def entrada(self, d):
        with open(os.path.join(self.saida, "wiki", "entradas", d + ".adoc"), encoding="utf-8") as f:
            return f.read()

    def test_exemplo_com_skill_passa_no_verificador_e_mostra_os_blocos(self):
        r = roda(self.saida)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("OK: todos os testes passaram", r.stdout)
        self.assertIn("== Proposições ao longo do tempo", self.entrada("vereador-vereador-um"))
        self.assertIn("[source,chart]", self.entrada("vereador-vereador-um"))
        self.assertIn("[source,chart]", self.entrada("vereadores"))

    def test_sem_skills_o_pipeline_segue_igual(self):
        vazio = tempfile.mkdtemp(prefix="skills-vazio-")
        try:
            r = roda(self.saida, {"SKILLS_DIR": vazio})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("eventos: 39", r.stdout)
            for d in ("vereador-vereador-um", "vereadores"):
                self.assertNotIn("chart", self.entrada(d))
                self.assertNotIn("ao longo do tempo", self.entrada(d))
        finally:
            shutil.rmtree(vazio, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
