import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import camara_sem_papel as csp  # noqa: E402

SITE = "https://spl.exemplo.invalid"

VEREADORES = [
    {"ID": 2, "nome": "Vereador Um da Silva", "nome_parlamentar": "Vereador Um ", "partido_sigla": "AAA", "situacao": "Ativo", "email": "x@exemplo.invalid"},
    {"ID": 3, "nome": "Vereadora Dois", "nome_parlamentar": "Vereadora Dois", "partido_sigla": "BBB", "situacao": "Ativo"},
    {"ID": 4, "nome": "Suplente Tres", "nome_parlamentar": "Suplente Tres", "partido_sigla": "CCC", "situacao": "Suplente"},
    {"ID": 5, "nome": "Ex Vereador", "nome_parlamentar": "Ex Vereador", "partido_sigla": "AAA", "situacao": "Cassado"},
]


def prop(i, tipo, numero, data, situacao="Tramitando", ano=2026, origem=""):
    return {"ID": i, "processo": 1000 + i, "sigla": "X", "tipo": tipo, "tipo_id": 1, "origem": origem, "numero": numero, "ano": ano,
            "ementa": f"\r\nEmenta literal {i}.\r\n", "data": data, "situacao": situacao, "arquivo": "https://spl.exemplo.invalid/doc.pdf"}


PROPOSICOES = [
    prop(30, "P. de Indicação", 5, "20/05/2026 10:00:00"),
    prop(29, "Projeto de Lei do Executivo", 7, "19/05/2026 09:00:00", origem=""),
    prop(28, "Balancete mensal - Camara", 1, "18/05/2026 09:00:00"),
    prop(27, "P.S. Moção", 2, "17/05/2026 09:00:00"),
    prop(26, "Resposta à Indicação", 9, "16/05/2026 09:00:00"),
    prop(25, "Requerimento de Informação", 3, "15/05/2026 09:00:00"),
    prop(24, "P. de Indicação", 4, "10/01/2026 09:00:00"),
]

SESSOES = [
    {"id": "9", "tipo": "Ordinária", "numero": "9", "descricao": "", "data": "10/12/2026", "horario": "09:30"},
    {"id": "8", "tipo": "Ordinária", "numero": "8", "descricao": "Sessão especial", "data": "04/05/2026", "horario": "14:00"},
    {"id": "7", "tipo": "Extraordinária", "numero": "7", "descricao": "", "data": "03/05/2026", "horario": "10:00"},
    {"id": "6", "tipo": "Ordinária", "numero": "6", "descricao": "", "data": "30/12/2025", "horario": "09:00"},
    {"id": "5", "tipo": "Ordinária", "numero": "5", "descricao": "", "data": "29/12/2025", "horario": "09:00"},
]

AUTORES_FILTRO = [{"autor_id": "101", "autor": "Vereador Um da Silva", "autor_vereador": {"vereador_id": "2"}},
                  {"autor_id": "102", "autor": "Vereadora Dois", "autor_vereador": {"vereador_id": "3"}},
                  {"autor_id": "103", "autor": "Ex Vereador", "autor_vereador": {"vereador_id": "5"}}]
POR_AUTOR = {"101": [30, 27], "102": [30, 24]}

CFG = {"camara": {"camara_sem_papel_url": SITE}, "data_coleta": "2026-06-01", "anos": [2026]}


def corte(itens, params, tamanho_pagina):
    pag = int(params.get("pag", 1))
    qtd = tamanho_pagina or int(params.get("qtd", 100))
    ini = (pag - 1) * qtd
    fatia = itens[ini:ini + qtd]
    proxima = str(pag + 1) if ini + qtd < len(itens) else None
    return {"total": len(itens), "dados": fatia, "paginacao": {"anterior": None, "atual": str(pag), "proxima": proxima, "quantidade": "1"}}


class Falso:
    def __init__(self, tamanho_pagina=None):
        self.chamadas = []
        self.tamanho_pagina = tamanho_pagina

    def get(self, path, params=None):
        params = params or {}
        self.chamadas.append((path, dict(params)))
        if path == "Vereador":
            return corte(VEREADORES, params, self.tamanho_pagina)
        if path == "proposicao_filtros":
            return {"tipos": [], "autores": AUTORES_FILTRO}
        if path == "proposicao":
            itens = [p for p in PROPOSICOES if p["ano"] == params["ano"]]
            if "autor_id" in params:
                itens = [p for p in itens if p["ID"] in POR_AUTOR.get(str(params["autor_id"]), [])]
            return corte(itens, params, self.tamanho_pagina)
        if path == "sessao":
            return corte(SESSOES, params, self.tamanho_pagina)
        raise AssertionError(path)


def coletar(cli=None, cfg=CFG, anos=(2026,), **limites):
    col = csp.Coleta(cli or Falso(), cfg, list(anos), **limites)
    return col, col.tratar()


class ClassificacaoTeste(unittest.TestCase):
    def test_grupo_do_tipo(self):
        for rotulo, esperado in [("P. de Indicação", "indicacao"), ("P.S. Moção", "mocao"), ("Projeto de Lei", "projeto"),
                                 ("Proposta de Emenda à Lei Orgânica", "projeto"), ("Requerimento de Informação", "outro"),
                                 ("Veto", "outro"), ("Sanção", "outro"), ("Resposta à Indicação", None), ("Balancete mensal - Camara", None),
                                 ("Teste de Fluxo", None)]:
            self.assertEqual(csp.grupo_do_tipo(rotulo), esperado, rotulo)

    def test_data_em_formato_iso(self):
        self.assertEqual(csp.so_data("14/12/2026 15:09:31"), "2026-12-14")
        self.assertEqual(csp.so_data("05/01/2026"), "2026-01-05")
        self.assertIsNone(csp.so_data("sem data"))

    def test_origem_executivo_pelo_rotulo_do_tipo(self):
        self.assertEqual(csp.origem_do_tipo({"tipo": "Projeto de Lei do Executivo", "origem": ""}), "Executivo")
        self.assertEqual(csp.origem_do_tipo({"tipo": "Projeto de Lei", "origem": "Poder Executivo"}), "Executivo")
        self.assertEqual(csp.origem_do_tipo({"tipo": "Projeto de Lei", "origem": ""}), "Legislativo")


class ColetaTeste(unittest.TestCase):
    def setUp(self):
        self.col, self.s = coletar()

    def test_vereadores_so_em_exercicio_sem_dados_pessoais(self):
        self.assertEqual(self.s["vereadores"], [
            {"id": "vereador-2", "nome_parlamentar": "Vereador Um", "partido": "AAA", "url": f"{SITE}/parlamentar.aspx?id=2"},
            {"id": "vereador-3", "nome_parlamentar": "Vereadora Dois", "partido": "BBB", "url": f"{SITE}/parlamentar.aspx?id=3"}])

    def test_proposicoes_filtram_tipos_e_mapeiam_campos(self):
        p = {x["id"]: x for x in self.s["proposicoes"]}
        self.assertEqual(set(p), {30, 29, 27, 25, 24})
        self.assertEqual(p[30]["grupo"], "indicacao")
        self.assertEqual(p[30]["titulo"], "P. de Indicação 5/2026")
        self.assertEqual(p[30]["data_protocolo"], "2026-05-20")
        self.assertEqual(p[30]["situacao"], "Tramitando")
        self.assertEqual(p[30]["ementa"], "\r\nEmenta literal 30.\r\n")
        self.assertEqual(p[30]["url"], f"{SITE}/processo.aspx?id=1030")
        self.assertEqual(p[29]["origem"], "Executivo")
        self.assertEqual(p[29]["grupo"], "projeto")
        self.assertEqual(p[27]["grupo"], "mocao")
        self.assertEqual(p[25]["grupo"], "outro")
        self.assertTrue(all("_data" not in x for x in self.s["proposicoes"]))

    def test_autoria_so_de_vereadores_em_exercicio(self):
        p = {x["id"]: x for x in self.s["proposicoes"]}
        self.assertEqual([a["vereador_id"] for a in p[30]["autores"]], ["vereador-2", "vereador-3"])
        self.assertEqual(p[30]["autores"][0], {"original": "Vereador Um", "categoria": "vereador", "vereador_id": "vereador-2"})
        self.assertEqual([a["vereador_id"] for a in p[27]["autores"]], ["vereador-2"])
        self.assertEqual(p[29]["autores"], [])
        self.assertEqual(p[25]["autores"], [])

    def test_autoria_nao_consulta_autor_sem_vereador_em_exercicio(self):
        consultados = {c[1]["autor_id"] for c in self.col.c.chamadas if "autor_id" in c[1]}
        self.assertEqual(consultados, {"101", "102"})

    def test_autoria_para_de_paginar_ao_passar_da_proposicao_mais_antiga(self):
        col, s = coletar(limite=2)
        self.assertEqual([p["id"] for p in s["proposicoes"]], [30, 29])
        self.assertEqual([a["vereador_id"] for a in s["proposicoes"][0]["autores"]], ["vereador-2", "vereador-3"])

    def test_dados_nao_publicados_ficam_vazios(self):
        for nome in ("presencas", "pautas", "comissoes", "votos"):
            self.assertEqual(self.s[nome], [])

    def test_sessoes_plenarias_futuras_e_hora(self):
        s = {x["id"]: x for x in self.s["sessoes"]}
        self.assertEqual(set(s), {"9", "8", "7"})
        self.assertTrue(s["9"]["futura_na_coleta"])
        self.assertFalse(s["8"]["futura_na_coleta"])
        self.assertEqual(s["8"]["titulo"], "Sessão especial")
        self.assertEqual(s["7"]["titulo"], "Sessão Extraordinária 7")
        self.assertEqual((s["8"]["data"], s["8"]["hora"], s["8"]["categoria"], s["8"]["comissao"]), ("2026-05-04", "14:00", "plenaria", None))
        self.assertEqual([x["data"] for x in self.s["sessoes"]], ["2026-05-03", "2026-05-04", "2026-12-10"])

    def test_sessoes_limitadas_as_mais_recentes_antes_da_coleta(self):
        _, s = coletar(limite_sessoes=1)
        self.assertEqual({x["id"] for x in s["sessoes"]}, {"9", "8"})

    def test_paginacao_percorre_todas_as_paginas(self):
        _, s = coletar(Falso(tamanho_pagina=1))
        self.assertEqual(len(s["proposicoes"]), 5)
        self.assertEqual(len(s["vereadores"]), 2)


class CoberturaTeste(unittest.TestCase):
    def test_completa_quando_todos_os_anos_e_nenhum_limite_atingido(self):
        col, _ = coletar(limite=1000, limite_sessoes=1000)
        c = col.cobertura()
        self.assertFalse(c["amostra"])
        self.assertEqual(c["limites"], {"materias": 1000, "sessoes": 1000})

    def test_amostra_quando_anos_sao_subconjunto_do_config(self):
        col, _ = coletar(cfg=dict(CFG, anos=[2025, 2026]), anos=(2026,), limite=1000, limite_sessoes=1000)
        self.assertTrue(col.cobertura()["amostra"])
        self.assertEqual(col.cobertura()["anos_coletados"], [2026])

    def test_amostra_quando_limite_corta_resultados(self):
        self.assertTrue(coletar(limite=1, limite_sessoes=1000)[0].cobertura()["amostra"])
        self.assertTrue(coletar(limite=1000, limite_sessoes=1)[0].cobertura()["amostra"])


class ClienteTeste(unittest.TestCase):
    def novo(self, pasta, corpos, max_requisicoes=150):
        self.urls, self.pausas = [], []

        def abrir(url):
            self.urls.append(url)
            return corpos.pop(0)
        return csp.Cliente(SITE + "/", pasta, abrir=abrir, dormir=self.pausas.append, max_requisicoes=max_requisicoes)

    def test_url_cache_e_pausa(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [json.dumps({"dados": []}), json.dumps({"dados": []})])
            c.get("proposicao", {"v": 2, "ano": 2026})
            c.get("proposicao", {"v": 2, "ano": 2026})
            c.get("sessao", {"v": 2})
            self.assertEqual(len(self.urls), 2)
            self.assertEqual(c.do_cache, 1)
            self.assertTrue(self.urls[0].startswith(f"{SITE}/api/proposicao/?"))
            self.assertTrue(self.pausas and self.pausas[0] > 1.5)

    def test_resposta_que_nao_e_json_interrompe_a_coleta(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["<html>página de verificação</html>"])
            with self.assertRaises(csp.ColetaErro):
                c.get("Vereador", {"v": 2})
            self.assertEqual(os.listdir(d), [])

    def test_teto_de_requisicoes(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [json.dumps({"dados": []})] * 2, max_requisicoes=1)
            c.get("x")
            with self.assertRaises(csp.ColetaErro):
                c.get("y")

    def test_resposta_sem_lista_de_dados_interrompe_a_coleta(self):
        class Estranho:
            def get(self, path, params=None):
                return {"erro": "x"}
        with self.assertRaises(csp.ColetaErro):
            csp.Coleta(Estranho(), CFG, [2026]).tratar()


class ConfigTeste(unittest.TestCase):
    def carregar(self, camara):
        with tempfile.TemporaryDirectory() as d:
            caminho = os.path.join(d, "c.json")
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump({"camara": camara, "data_coleta": "2026-06-01", "anos": [2026]}, f)
            return csp.carregar_config(caminho)

    def test_remove_barra_e_api_do_endereco(self):
        cfg = self.carregar({"camara_sem_papel_url": f"{SITE}/api/"})
        self.assertEqual(cfg["camara"]["camara_sem_papel_url"], SITE)

    def test_exige_endereco(self):
        with self.assertRaises(csp.ColetaErro):
            self.carregar({"url_base": SITE})


if __name__ == "__main__":
    unittest.main()
