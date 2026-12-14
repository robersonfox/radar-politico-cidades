import json
import os
import sys
import tempfile
import unittest
from unittest import mock
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import sapl  # noqa: E402


def pagina(itens):
    return {"pagination": {"next_page": None, "total_pages": 1}, "results": itens}


DADOS = {
    "parlamentares/legislatura": [{"id": 2, "numero": 2, "data_inicio": "2025-01-01", "data_fim": "2028-12-31"},
                                  {"id": 1, "numero": 1, "data_inicio": "2021-01-01", "data_fim": "2024-12-31"}],
    "parlamentares/mandato": [{"parlamentar": 10}, {"parlamentar": 11}],
    "parlamentares/parlamentar": [{"id": 10, "nome_parlamentar": "Vereador Um"}, {"id": 11, "nome_parlamentar": "Vereadora Dois"},
                                  {"id": 12, "nome_parlamentar": "Ex Vereador"}],
    "parlamentares/partido": [{"id": 1, "sigla": "AAA"}, {"id": 2, "sigla": "BBB"}],
    "parlamentares/filiacao": [{"data": "2020-01-01", "data_desfiliacao": "2024-01-01", "parlamentar": 10, "partido": 1},
                               {"data": "2024-02-01", "data_desfiliacao": None, "parlamentar": 10, "partido": 2},
                               {"data": "2020-01-01", "data_desfiliacao": None, "parlamentar": 11, "partido": 1}],
    "materia/tipomaterialegislativa": [{"id": 1, "descricao": "INDICAÇÃO"}, {"id": 2, "descricao": "PROJETO DE LEI"}, {"id": 3, "descricao": "REQUERIMENTO"}],
    "base/tipoautor": [{"id": 1, "descricao": "Parlamentar"}, {"id": 4, "descricao": "Órgão"}],
    "base/autor": [{"id": 1, "nome": "Vereador Um", "tipo": 1, "object_id": 10}, {"id": 2, "nome": "PODER EXECUTIVO - PE", "tipo": 4, "object_id": 1}],
    "materia/statustramitacao": [{"id": 1, "descricao": "Protocolada"}, {"id": 2, "descricao": "Aprovada"}],
    "norma/tiponormajuridica": [{"id": 1, "descricao": "Lei"}, {"id": 2, "descricao": "MOCÃO"}],
    "materia/materialegislativa": [
        {"id": 100, "__str__": "INDICAÇÃO nº 1 de 2026", "tipo": 1, "numero": 1, "ano": 2026, "data_apresentacao": "2026-02-01",
         "ementa": "Indica algo.", "autores": [1]},
        {"id": 101, "__str__": "PROJETO DE LEI nº 2 de 2026", "tipo": 2, "numero": 2, "ano": 2026, "data_apresentacao": "2026-02-02",
         "ementa": "Dispõe sobre algo.", "autores": [2]},
        {"id": 102, "__str__": "REQUERIMENTO nº 3 de 2026", "tipo": 3, "numero": 3, "ano": 2026, "data_apresentacao": "2026-02-03",
         "ementa": "Requer algo.", "autores": [1]}],
    "materia/tramitacao": [{"id": 1, "materia": 100, "data_tramitacao": "2026-02-01", "status": 1},
                           {"id": 2, "materia": 100, "data_tramitacao": "2026-03-01", "status": 2}],
    "norma/normajuridica": [{"id": 50, "__str__": "Lei nº 9, de 1 de março de 2026", "tipo": 1, "numero": "9", "ano": 2026, "data": "2026-03-01",
                             "data_publicacao": "2026-03-02", "ementa": "Institui algo.", "materia": 101},
                            {"id": 51, "__str__": "Mocão nº 1", "tipo": 2, "numero": "1", "ano": 2026, "data": "2026-03-01", "ementa": "x", "materia": None}],
    "sessao/tiposessaoplenaria": [{"id": 1, "nome": "Reunião Ordinária"}],
    "sessao/sessaoplenaria": [{"id": 7, "__str__": "1ª Reunião Ordinária", "data_inicio": "2026-03-05", "hora_inicio": "15:00", "tipo": 1, "url_video": ""},
                              {"id": 8, "__str__": "Futura", "data_inicio": "2026-09-05", "hora_inicio": "15:00", "tipo": 1, "url_video": ""}],
    "comissoes/reuniao": [{"id": 3, "nome": "1ª REUNIÃO ORDINÁRIA DA COMISSÃO X", "data": "2026-03-06", "hora_inicio": "10:00:00", "comissao": 1}],
    "comissoes/comissao": [{"id": 1, "nome": "COMISSÃO X", "tipo": 1}],
    "sessao/sessaoplenariapresenca": [{"sessao_plenaria": 7, "parlamentar": 10}, {"sessao_plenaria": 7, "parlamentar": 12}],
    "sessao/ordemdia": [{"id": 20, "sessao_plenaria": 7, "materia": 101, "numero_ordem": 1, "__str__": "x", "resultado": ""}],
    "sessao/expedientemateria": [{"id": 30, "sessao_plenaria": 7, "materia": 100, "numero_ordem": 1, "__str__": "x", "resultado": ""}],
    "sessao/tiporesultadovotacao": [{"id": 2, "nome": "PROPOSIÇÃO APROVADA"}],
    "sessao/registrovotacao": [{"id": 900, "ordem": 20, "expediente": None, "tipo_resultado_votacao": 2}],
    "sessao/votoparlamentar": [{"votacao": 900, "parlamentar": 10, "voto": "Sim"}, {"votacao": 900, "parlamentar": 11, "voto": "Não"}],
    "comissoes/tipocomissao": [{"id": 1, "nome": "Comissão permanente"}],
    "comissoes/cargocomissao": [{"id": 1, "nome": "PRESIDENTE"}],
    "comissoes/periodo": [{"id": 1, "data_inicio": "2026-01-01", "data_fim": "2026-12-31"}],
    "comissoes/composicao": [{"id": 5, "comissao": 1, "periodo": 1}],
    "comissoes/participacao": [{"composicao": 5, "parlamentar": 10, "cargo": 1, "data_designacao": "2026-01-02", "data_desligamento": None}],
}


def filtrar(path, params):
    itens = DADOS[path]
    for k, v in params.items():
        if k.endswith("__in"):
            campo = k[:-4]
            validos = set(v.split(","))
            itens = [i for i in itens if str(i.get(campo if campo != "id" else "id")) in validos]
    return itens


class Falso:
    """Cliente simulado: sem rede, sem pausa."""
    def __init__(self):
        self.chamadas = []

    def get(self, path, params=None):
        self.chamadas.append((path, params))
        return pagina(filtrar(path, params or {}))

    def listar(self, path, params=None, limite=None):
        itens = self.get(path, params)["results"]
        return itens[:limite] if limite is not None else itens

    def em_lote(self, path, campo, ids, params=None):
        ids = sorted({i for i in ids if i is not None})
        return self.get(path, {campo + "__in": ",".join(str(i) for i in ids)})["results"] if ids else []


CFG = {"camara": {"sapl_url": "https://sapl.exemplo.invalid", "url_base": "https://sapl.exemplo.invalid"}, "data_coleta": "2026-06-01", "anos": [2026]}


class ClassificacaoTeste(unittest.TestCase):
    def test_grupo_da_materia(self):
        for desc, esperado in [("INDICAÇÃO", "indicacao"), ("Moção", "mocao"), ("PROJETO DE LEI COMPLEMENTAR", "projeto"),
                               ("PROPOSTA DE EMENDA A LEI ORGÂNICA", "projeto"), ("REQUERIMENTO", "outro"), ("MENSAGEM DE VETO A PROPOSIÇÃO DE LEI", "outro")]:
            self.assertEqual(sapl.grupo_da_materia(desc), esperado, desc)

    def test_categoria_do_autor(self):
        tipos = {1: "Parlamentar", 3: "Comissão", 4: "Órgão", 8: "Mesa Diretora"}
        self.assertEqual(sapl.categoria_do_autor({"nome": "PODER EXECUTIVO - PE", "tipo": 4}, tipos), "executivo")
        self.assertEqual(sapl.categoria_do_autor({"nome": "Fulano", "tipo": 1}, tipos), "vereador")
        self.assertEqual(sapl.categoria_do_autor({"nome": "CCJ", "tipo": 3}, tipos), "comissao")
        self.assertEqual(sapl.categoria_do_autor({"nome": "Mesa Diretora", "tipo": 8}, tipos), "mesa_diretora")
        self.assertEqual(sapl.categoria_do_autor({"nome": "Outro", "tipo": 4}, tipos), "outro")


class ColetaTeste(unittest.TestCase):
    def setUp(self):
        self.col = sapl.Coleta(Falso(), CFG, [2026])
        self.s = self.col.tratar()

    def test_vereadores_usam_filiacao_vigente(self):
        v = {x["nome_parlamentar"]: x for x in self.s["vereadores"]}
        self.assertEqual(set(v), {"Vereador Um", "Vereadora Dois"})
        self.assertEqual(v["Vereador Um"]["partido"], "BBB")
        self.assertEqual(v["Vereador Um"]["url"], "/parlamentar/10")

    def test_proposicoes_grupo_origem_e_situacao(self):
        p = {x["id"]: x for x in self.s["proposicoes"]}
        self.assertEqual(p[100]["grupo"], "indicacao")
        self.assertEqual(p[100]["situacao"], "Aprovada")
        self.assertEqual(p[100]["autores"][0]["vereador_id"], "parlamentar-10")
        self.assertEqual(p[101]["origem"], "Executivo")
        self.assertEqual(p[102]["grupo"], "outro")
        self.assertEqual(p["norma-50"]["origem"], "Executivo")
        self.assertNotIn("norma-51", p)

    def test_sessoes_ignoram_futuras_e_incluem_comissao(self):
        ids = {s["id"]: s for s in self.s["sessoes"]}
        self.assertEqual(set(ids), {7, "reuniao-3"})
        self.assertEqual(ids["reuniao-3"]["comissao"], "COMISSÃO X")
        self.assertEqual(ids["reuniao-3"]["tipo"], "Ordinária")

    def test_presenca_so_vereadores_da_legislatura(self):
        self.assertEqual([(p["sessao_id"], p["vereador_id"]) for p in self.s["presencas"]], [(7, "parlamentar-10")])

    def test_pauta_votos_e_resultado(self):
        pautas = {p["bloco"]: p for p in self.s["pautas"]}
        self.assertEqual(pautas["discussao_votacao"]["resultado"], "PROPOSIÇÃO APROVADA")
        self.assertEqual(pautas["discussao_votacao"]["votacao_id"], 900)
        self.assertIsNone(pautas["apresentacao"]["votacao_id"])
        self.assertEqual({v["voto"] for v in self.s["votos"]}, {"Sim", "Não"})

    def test_comissoes(self):
        c = self.s["comissoes"][0]
        self.assertEqual((c["comissao"], c["cargo"], c["membro"], c["lista"]), ("COMISSÃO X", "PRESIDENTE", "Vereador Um", "em_exercicio"))

    def test_comissao_com_periodo_sem_data_fim_esta_em_exercicio(self):
        original = DADOS["comissoes/periodo"]
        DADOS["comissoes/periodo"] = [{"id": 1, "data_inicio": "2026-01-01", "data_fim": None}]
        try:
            s = sapl.Coleta(Falso(), CFG, [2026]).tratar()
        finally:
            DADOS["comissoes/periodo"] = original
        self.assertEqual([(c["comissao"], c["lista"]) for c in s["comissoes"]], [("COMISSÃO X", "em_exercicio")])

    def test_url_absoluta_quando_o_site_da_camara_e_outro(self):
        cfg = {**CFG, "camara": {"sapl_url": "https://sapl.exemplo.invalid", "url_base": "https://camara.exemplo.invalid"}}
        s = sapl.Coleta(Falso(), cfg, [2026]).tratar()
        self.assertEqual(s["vereadores"][0]["url"], "https://sapl.exemplo.invalid/parlamentar/10")


class LegislaturaTeste(unittest.TestCase):
    def test_legislatura_atual_sem_data_fim_e_vigente(self):
        leg = [{"id": 2, "numero": 2, "data_inicio": "2025-01-01", "data_fim": None},
               {"id": 1, "numero": 1, "data_inicio": "2021-01-01", "data_fim": "2024-12-31"}]
        with mock.patch.dict(DADOS, {"parlamentares/legislatura": leg}):
            col = sapl.Coleta(Falso(), CFG, [2026])
            col.vereadores()
        self.assertEqual({v["nome_parlamentar"] for v in col.r_vereadores}, {"Vereador Um", "Vereadora Dois"})

    def test_sem_legislaturas_levanta_erro_claro(self):
        with mock.patch.dict(DADOS, {"parlamentares/legislatura": []}):
            col = sapl.Coleta(Falso(), CFG, [2026])
            with self.assertRaises(sapl.ColetaErro) as e:
                col.vereadores()
        self.assertIn("legislatura", str(e.exception))


class CoberturaTeste(unittest.TestCase):
    def cobertura(self, cfg, anos, **limites):
        col = sapl.Coleta(Falso(), cfg, anos, **limites)
        col.tratar()
        return col.cobertura()

    def test_completa_quando_todos_os_anos_e_nenhum_limite_atingido(self):
        c = self.cobertura(CFG, [2026], limite=1000, limite_sessoes=1000, limite_normas=1000)
        self.assertFalse(c["amostra"])
        self.assertEqual(c["anos_coletados"], [2026])
        self.assertEqual(c["limites"], {"materias": 1000, "sessoes": 1000, "normas": 1000})

    def test_amostra_quando_anos_sao_subconjunto_do_config(self):
        cfg = dict(CFG, anos=[2025, 2026])
        c = self.cobertura(cfg, [2026], limite=1000, limite_sessoes=1000, limite_normas=1000)
        self.assertTrue(c["amostra"])
        self.assertEqual(c["anos_coletados"], [2026])

    def test_amostra_quando_limite_corta_resultados(self):
        self.assertTrue(self.cobertura(CFG, [2026], limite=1, limite_sessoes=1000, limite_normas=1000)["amostra"])
        self.assertTrue(self.cobertura(CFG, [2026], limite=1000, limite_sessoes=1000, limite_normas=1)["amostra"])


class ClienteTeste(unittest.TestCase):
    def novo(self, pasta, respostas, max_requisicoes=150):
        self.urls = []
        self.pausas = []

        def abrir(url):
            self.urls.append(url)
            return json.dumps(respostas.pop(0))
        return sapl.Cliente("https://sapl.exemplo.invalid/", pasta, abrir=abrir, dormir=self.pausas.append, max_requisicoes=max_requisicoes)

    def test_cache_evita_repetir_requisicao_e_pagina(self):
        with tempfile.TemporaryDirectory() as d:
            p1 = {"pagination": {"next_page": 2}, "results": [{"id": 1}]}
            p2 = {"pagination": {"next_page": None}, "results": [{"id": 2}]}
            c = self.novo(d, [p1, p2])
            self.assertEqual(c.listar("a/b"), [{"id": 1}, {"id": 2}])
            self.assertEqual(c.listar("a/b"), [{"id": 1}, {"id": 2}])
            self.assertEqual(len(self.urls), 2)
            self.assertEqual(c.requisicoes, 2)
            self.assertEqual(c.do_cache, 2)
            self.assertIn("page=2", urllib.parse.unquote(self.urls[1]))
            self.assertTrue(self.urls[0].startswith("https://sapl.exemplo.invalid/api/a/b/"))

    def test_pausa_minima_de_dois_segundos(self):
        with tempfile.TemporaryDirectory() as d:
            r = {"pagination": {"next_page": None}, "results": []}
            c = self.novo(d, [r, r])
            c.get("x")
            c.get("y")
            self.assertTrue(self.pausas and self.pausas[0] > 1.5)

    def test_teto_de_requisicoes(self):
        with tempfile.TemporaryDirectory() as d:
            r = {"pagination": {"next_page": None}, "results": []}
            c = self.novo(d, [r, r], max_requisicoes=1)
            c.get("x")
            with self.assertRaises(sapl.ColetaErro):
                c.get("y")


if __name__ == "__main__":
    unittest.main()
