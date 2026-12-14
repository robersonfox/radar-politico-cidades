import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ple  # noqa: E402


def item(i, tipo="Indicação", sigla=None, autoria="Deputado Um", data="2026-03-02", etapa="Apresentação", situacao=None):
    return {"id": i, "tipoProposicao": tipo, "siglaNumeroAno": sigla or f"IND {i}/2026", "ementa": f"Ementa {i}.",
            "dataLeitura": data, "autoria": autoria, "etapa": etapa, "situacaoProposicao": situacao}


def pagina(itens, ultima=True):
    return {"content": itens, "last": ultima, "totalElements": len(itens)}


class Falso:
    """Cliente simulado: sem rede, sem pausa. Devolve as páginas na ordem."""
    def __init__(self, paginas):
        self.paginas = list(paginas)
        self.chamadas = []

    def post(self, path, filtro, params):
        self.chamadas.append((path, filtro, params))
        if not self.paginas:
            raise ple.ColetaErro("falha simulada")
        r = self.paginas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


CFG = {"camara": {"ple_url": "https://ple.exemplo.invalid"}, "data_coleta": "2026-06-01", "anos": [2026]}


class ClassificacaoTeste(unittest.TestCase):
    def test_grupo_do_tipo(self):
        casos = {"Indicação": "indicacao", "Moção": "mocao", "Projeto de Lei": "projeto", "Projeto de Decreto Legislativo": "projeto",
                 "Proposta de Emenda à Lei Orgânica": "projeto", "Requerimento": "outro", "Lei": "norma"}
        for rotulo, grupo in casos.items():
            self.assertEqual(ple.grupo_do_tipo(rotulo), grupo, rotulo)

    def test_categoria_do_autor(self):
        self.assertEqual(ple.categoria_do_autor("Poder Executivo"), "executivo")
        self.assertEqual(ple.categoria_do_autor("Mesa Diretora"), "mesa_diretora")
        self.assertEqual(ple.categoria_do_autor("Comissão de Exemplo"), "comissao")
        self.assertEqual(ple.categoria_do_autor("Deputado Um"), "outro")


class ColetaTeste(unittest.TestCase):
    def test_proposicao_mapeia_campos_do_contrato(self):
        col = ple.Coleta(Falso([pagina([
            item(1, sigla="IND 7/2026", etapa="Comissões"),
            item(2, tipo="Projeto de Lei", sigla="PL 9/2026", autoria="Poder Executivo", situacao="Em tramitação")])]), CFG, [2026])
        saida = col.tratar()
        a, b = saida["proposicoes"]
        self.assertEqual((a["grupo"], a["numero"], a["titulo"], a["situacao"], a["origem"]), ("indicacao", 7, "IND 7/2026", "Comissões", "Legislativo"))
        self.assertEqual(a["autores"], [{"original": "Deputado Um", "categoria": "outro", "vereador_id": None}])
        self.assertEqual(a["ementa"], "Ementa 1.")
        self.assertEqual((a["ano_listagem"], a["data_protocolo"]), (2026, "2026-03-02"))
        self.assertEqual((b["grupo"], b["situacao"], b["origem"]), ("projeto", "Em tramitação", "Executivo"))

    def test_demais_tabelas_saem_vazias(self):
        saida = ple.Coleta(Falso([pagina([item(1)])]), CFG, [2026]).tratar()
        for nome in ("vereadores", "sessoes", "presencas", "pautas", "comissoes", "votos"):
            self.assertEqual(saida[nome], [], nome)

    def test_pagina_ate_a_ultima_e_filtra_por_ano(self):
        cli = Falso([pagina([item(1)], ultima=False), pagina([item(2)])])
        col = ple.Coleta(cli, CFG, [2026])
        self.assertEqual([p["id"] for p in col.tratar()["proposicoes"]], [1, 2])
        self.assertEqual([c[2]["page"] for c in cli.chamadas], [0, 1])
        self.assertEqual(cli.chamadas[0][1], {"ano": "2026"})
        self.assertFalse(col.cobertura()["amostra"])

    def test_ids_repetidos_entre_paginas_sao_ignorados(self):
        col = ple.Coleta(Falso([pagina([item(1)], ultima=False), pagina([item(1), item(2)])]), CFG, [2026])
        self.assertEqual([p["id"] for p in col.tratar()["proposicoes"]], [1, 2])

    def test_limite_corta_e_marca_amostra(self):
        cli = Falso([pagina([item(1), item(2), item(3)], ultima=False)])
        col = ple.Coleta(cli, CFG, [2026], limite=2)
        self.assertEqual(len(col.tratar()["proposicoes"]), 2)
        self.assertEqual(len(cli.chamadas), 1)
        self.assertTrue(col.cobertura()["amostra"])
        self.assertEqual(col.cobertura()["limites"], {"materias": 2})

    def test_limite_exato_na_ultima_pagina_nao_e_amostra(self):
        col = ple.Coleta(Falso([pagina([item(1), item(2)])]), CFG, [2026], limite=2)
        col.tratar()
        self.assertFalse(col.cobertura()["amostra"])

    def test_falha_de_rede_para_a_coleta_e_registra_aviso(self):
        cli = Falso([pagina([item(1)], ultima=False), ple.ColetaErro("HTTP 500 em proposicao/filter"), pagina([item(9)])])
        col = ple.Coleta(cli, CFG, [2026])
        saida = col.tratar()
        self.assertEqual([p["id"] for p in saida["proposicoes"]], [1])
        self.assertEqual(len(cli.chamadas), 2)
        self.assertTrue(col.cobertura()["amostra"])
        self.assertTrue(any("HTTP 500" in a for a in col.avisos))

    def test_anos_do_mais_recente_para_o_mais_antigo(self):
        cli = Falso([pagina([item(1)]), pagina([item(2)])])
        cfg = dict(CFG, anos=[2025, 2026])
        ple.Coleta(cli, cfg, [2025, 2026]).tratar()
        self.assertEqual([c[1]["ano"] for c in cli.chamadas], ["2026", "2025"])

    def test_amostra_quando_anos_sao_subconjunto_do_config(self):
        col = ple.Coleta(Falso([pagina([item(1)])]), dict(CFG, anos=[2025, 2026]), [2026])
        col.tratar()
        self.assertTrue(col.cobertura()["amostra"])


class ClienteTeste(unittest.TestCase):
    def novo(self, pasta, respostas, max_requisicoes=60):
        self.chamadas = []
        self.pausas = []

        def abrir(url, corpo):
            self.chamadas.append((url, corpo))
            r = respostas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r if isinstance(r, str) else json.dumps(r)
        return ple.Cliente("https://ple.exemplo.invalid/", pasta, abrir=abrir, dormir=self.pausas.append, max_requisicoes=max_requisicoes)

    def test_cache_evita_repetir_requisicao(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [pagina([item(1)])])
            p = {"page": 0, "size": 50}
            self.assertEqual(c.post("proposicao/filter", {"ano": "2026"}, p)["content"][0]["id"], 1)
            self.assertEqual(c.post("proposicao/filter", {"ano": "2026"}, p)["content"][0]["id"], 1)
            self.assertEqual((c.requisicoes, c.do_cache, len(self.chamadas)), (1, 1, 1))
            url, corpo = self.chamadas[0]
            self.assertTrue(url.startswith("https://ple.exemplo.invalid/pleservico/api/public/proposicao/filter?"))
            self.assertEqual(json.loads(corpo), {"ano": "2026"})

    def test_filtros_diferentes_nao_compartilham_cache(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [pagina([item(1)]), pagina([item(2)])])
            c.post("proposicao/filter", {"ano": "2026"}, {"page": 0})
            c.post("proposicao/filter", {"ano": "2025"}, {"page": 0})
            self.assertEqual(c.requisicoes, 2)

    def test_pausa_minima_de_dois_segundos(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [pagina([]), pagina([])])
            c.post("x", {}, {"page": 0})
            c.post("x", {}, {"page": 1})
            self.assertTrue(self.pausas and self.pausas[0] > 1.5)

    def test_teto_de_requisicoes(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [pagina([]), pagina([])], max_requisicoes=1)
            c.post("x", {}, {"page": 0})
            with self.assertRaises(ple.ColetaErro):
                c.post("x", {}, {"page": 1})

    def test_falhas_viram_erro_de_coleta_sem_nova_tentativa(self):
        erros = [urllib.error.HTTPError("u", 503, "x", {}, None), urllib.error.URLError("sem rota"), TimeoutError(), "<html>"]
        for erro in erros:
            with tempfile.TemporaryDirectory() as d:
                c = self.novo(d, [erro, pagina([])])
                with self.assertRaises(ple.ColetaErro):
                    c.post("x", {}, {"page": 0})
                self.assertEqual(len(self.chamadas), 1)
                self.assertEqual(os.listdir(d), [])


class ConfigTeste(unittest.TestCase):
    def escrever(self, d, camara):
        caminho = os.path.join(d, "cidade.config.json")
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump({"camara": camara, "data_coleta": "2026-06-01", "anos": [2026]}, f)
        return caminho

    def test_ple_url_normalizada(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = ple.carregar_config(self.escrever(d, {"ple_url": "https://ple.exemplo.invalid/"}))
            self.assertEqual(cfg["camara"]["ple_url"], "https://ple.exemplo.invalid")

    def test_ple_url_ausente_ou_invalida(self):
        with tempfile.TemporaryDirectory() as d:
            for camara in ({}, {"ple_url": "ple.exemplo.invalid"}, {"ple_url": "https://ple.exemplo.invalid/pleservico"}):
                with self.assertRaises(ple.ColetaErro):
                    ple.carregar_config(self.escrever(d, camara))


if __name__ == "__main__":
    unittest.main()
