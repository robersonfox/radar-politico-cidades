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


def prop(i, data, *vids, grupo="indicacao"):
    return {"id": i, "grupo": grupo, "data_protocolo": data, "autores": [{"original": v or "x", "categoria": "vereador" if v else "executivo", "vereador_id": v} for v in vids]}


VERS = [{"id": "z", "nome_parlamentar": "Zeca Exemplo"}, {"id": "a", "nome_parlamentar": "Ana Exemplo"}, {"id": "m", "nome_parlamentar": "Mara Exemplo"}]
PROPS = [prop(1, "2025-02-10", "a"), prop(2, "2025-02-10", "a", "z", grupo="projeto"), prop(3, "2025-02-20", "a", grupo="mocao"), prop(4, "2025-04-01", "z"),
         prop(5, None, "z"), prop(6, "2024-12-31", "a"), prop(7, "2025-12-31", "a"), prop(8, "2025-03-01", None)]


def contexto(props=PROPS, anos=(2025,), amostra=False, data_coleta="2025-06-15", vers=VERS):
    return {"dados": lambda nome: props, "anos": list(anos), "amostra": amostra, "data_coleta": data_coleta,
            "vereadores": sorted(vers, key=lambda v: v["nome_parlamentar"]), "d_vereador": lambda v: "vereador-" + v["nome_parlamentar"].split()[0].lower(),
            "esc": lambda t: t, "wl": lambda d, t: f"[[{d}|{t}]]", "tabela": lambda cab, ls, c: "|===\n" + "\n".join(" ".join("|" + x for x in l) for l in [cab] + ls) + "\n|==="}


def linhas_grafico(texto):
    m = re.search(r"\[source,chart\]\n----\n(.*?)\n----", texto, re.S)
    return m.group(1).split("\n") if m else None


def dados_grafico(texto):
    return {k: int(n.split(" | ")[0]) for k, n in (l.split(": ", 1) for l in linhas_grafico(texto) if l[:1].isdigit())}


def detalhes_grafico(texto):
    return {k: n.split(" | ")[1] if " | " in n else None for k, n in (l.split(": ", 1) for l in linhas_grafico(texto) if l[:1].isdigit())}


def barras(texto):
    linhas = linhas_grafico(texto)
    corpo = [l for l in linhas if not re.match(r"^(tipo|titulo|unidade): ", l)]
    return [(l.split(": ", 1)[0], int(l.split(": ", 1)[1].split(" | ")[0]), l.split(" | ", 1)[1] if " | " in l else None) for l in corpo]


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

    def test_vereador_nao_tem_tabela_e_ponto_traz_detalhe_por_tipo(self):
        texto = S.bloco_vereador(contexto(), VERS[1])
        self.assertNotIn("|===", texto)
        self.assertEqual(detalhes_grafico(texto), {"2025-02-10": "1 indicação, 1 projeto", "2025-02-20": "1 moção"})

    def test_detalhe_por_tipo_em_ordem_alfabetica_com_plural(self):
        props = [prop(1, "2025-02-10", "a"), prop(2, "2025-02-10", "a"), prop(3, "2025-02-10", "a", grupo="projeto"),
                 prop(4, "2025-02-10", "a", grupo="mocao"), prop(5, "2025-02-10", "a", grupo="mocao")]
        texto = S.bloco_vereador(contexto(props=props), VERS[1])
        self.assertEqual(detalhes_grafico(texto), {"2025-02-10": "2 indicações, 2 moções, 1 projeto"})
        self.assertEqual(dados_grafico(texto), {"2025-02-10": 5})

    def test_sem_detalhe_quando_bloco_passa_do_limite(self):
        original = S.MAX_CARACTERES
        S.MAX_CARACTERES = 150
        try:
            texto = S.bloco_vereador(contexto(), VERS[1])
        finally:
            S.MAX_CARACTERES = original
        self.assertIn("por: dia", texto)
        self.assertEqual(detalhes_grafico(texto), {"2025-02-10": None, "2025-02-20": None})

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
        self.assertTrue(all(d.endswith("indicações") or d.endswith("indicação") for d in detalhes_grafico(texto).values()))


class DetalheTest(unittest.TestCase):
    def test_corta_excedente_em_outros(self):
        tipos = {f"tipo numero {i:02d} de proposicao": 1 for i in range(12)}
        texto = S.detalhe(tipos)
        self.assertLessEqual(len(texto), S.MAX_DETALHE)
        self.assertRegex(texto, r", \d+ outros$")
        total = sum(int(x.split()[0]) for x in texto.split(", "))
        self.assertEqual(total, 12)

    def test_cabendo_nao_usa_outros(self):
        self.assertEqual(S.detalhe({"projetos": 2, "indicações": 3}), "3 indicações, 2 projetos")


class ListaTest(unittest.TestCase):
    def test_barras_em_ordem_alfabetica_com_total_e_detalhe(self):
        texto = S.bloco_lista(contexto())
        self.assertEqual(linhas_grafico(texto)[0], "tipo: barras")
        self.assertEqual(barras(texto), [("Ana Exemplo", 3, "1 indicação, 1 moção, 1 projeto"), ("Mara Exemplo", 0, None),
                                         ("Zeca Exemplo", 2, "1 indicação, 1 projeto")])

    def test_ordem_escrita_e_alfabetica_mesmo_com_totais_diferentes(self):
        vers = [{"id": "b", "nome_parlamentar": "Beto Exemplo"}, {"id": "c", "nome_parlamentar": "Caio Exemplo"}]
        props = [prop(1, "2025-02-10", "c"), prop(2, "2025-02-11", "c")]
        self.assertEqual([b[0] for b in barras(S.bloco_lista(contexto(props=props, vers=vers)))], ["Beto Exemplo", "Caio Exemplo"])

    def test_pagina_da_lista_sem_tabela_nem_grafico_por_vereador(self):
        texto = S.bloco_lista(contexto())
        self.assertNotIn("|===", texto)
        self.assertEqual(texto.count("[source,chart]"), 1)
        self.assertNotIn("por: mes", texto)
        self.assertIn(S.AVISO, texto)
        self.assertIn("== Proposições ao longo do tempo", texto)

    def test_rotulo_sem_dois_pontos_e_com_ate_40_caracteres(self):
        vers = [{"id": "a", "nome_parlamentar": "Dra. Exemplo: Saude"}, {"id": "b", "nome_parlamentar": "Vereador Com Nome Parlamentar Muito Comprido Exemplo"}]
        props = [prop(1, "2025-02-10", "a", "b")]
        rotulos = [b[0] for b in barras(S.bloco_lista(contexto(props=props, vers=vers)))]
        self.assertEqual(rotulos[0], "Dra. Exemplo - Saude")
        self.assertEqual(len(rotulos[1]), 40)
        self.assertTrue(rotulos[1].endswith("…"))
        self.assertTrue(all(":" not in r for r in rotulos))

    def test_no_maximo_40_barras_por_grafico(self):
        vers = [{"id": f"v{i:02d}", "nome_parlamentar": f"Vereador {i:02d}"} for i in range(45)]
        texto = S.bloco_lista(contexto(props=[], vers=vers))
        blocos = re.findall(r"\[source,chart\]\n----\n(.*?)\n----", texto, re.S)
        self.assertEqual([len([l for l in b.split("\n") if re.match(r"^Vereador \d+: ", l)]) for b in blocos], [40, 5])
        for b in blocos:
            self.assertLessEqual(len(re.search(r"titulo: (.*)", b).group(1)), 80)

    def test_sem_palavras_de_comparacao(self):
        for texto in (S.bloco_lista(contexto()), S.bloco_vereador(contexto(), VERS[1]), S.bloco_vereador(contexto(), VERS[2])):
            self.assertEqual(neutralidade.achados(texto, PALAVRAS), [])
            self.assertIn(S.AVISO, texto)

    def test_blocos_chart_dentro_dos_limites(self):
        texto = S.bloco_lista(contexto())
        for bloco in re.findall(r"\[source,chart\]\n----\n(.*?)\n----", texto, re.S):
            linhas = bloco.split("\n")
            self.assertEqual([l.split(": ", 1)[0] for l in linhas[:3]], ["tipo", "titulo", "unidade"])
            self.assertLessEqual(len(linhas[2]) - len("unidade: "), 30)
            self.assertLessEqual(len(bloco), S.MAX_CARACTERES)
            for l in linhas[3:]:
                self.assertRegex(l, r"^[^:|]{1,40}: \d+( \| [^|\n]{1,160})?$")
        texto = S.bloco_vereador(contexto(), VERS[1])
        for bloco in re.findall(r"\[source,chart\]\n----\n(.*?)\n----", texto, re.S):
            linhas = bloco.split("\n")
            self.assertEqual([l.split(": ", 1)[0] for l in linhas[:5]], ["titulo", "por", "inicio", "fim", "unidade"])
            self.assertLessEqual(len(bloco), S.MAX_CARACTERES)
            for l in linhas[5:]:
                self.assertRegex(l, r"^\d{4}-\d{2}(-\d{2})?: [1-9]\d*( \| [^|\n]{1,160})?$")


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
