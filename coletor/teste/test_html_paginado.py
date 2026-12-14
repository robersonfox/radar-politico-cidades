import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import html_paginado as hp  # noqa: E402

BASE = "https://camara.exemplo.invalid"
CFG = {"camara": {"url_base": BASE}, "data_coleta": "2026-06-01", "anos": [2025, 2026]}


def vereador(nome, partido, id_):
    return f"""<div class="col-md-6 col-lg-3 mb-4"><div class="view overlay"><img src="https://midia.exemplo.invalid/{id_}.jpg">
<a href="{BASE}/vereadores/{id_}"><div class="mask"><p class="white-text">SAIBA MAIS</p></div></a></div>
<div class="card"><div class="card-body"><h6 class="card-title white-text"><i class="fa fa-user-circle"></i> {nome} </h6>
<p class="card-text green-text">{partido}</p></div></div></div>"""


VEREADORES = "<main><div class='row'>" + vereador("Vereador Um", "AAA", 1) + vereador("Vereadora Dois - Licenciada", "BBB", 2) + \
    vereador("Vereador Tres - Licenciado", "CCC", 3) + "</div></main>"


def item(titulo, ementa, interno, autor, entrada="10/02/2026", status=""):
    return f"""<div class="table-responsive"><table class="table table-sm table-bordered"><thead class="green"><tr class="text-white">
<th colspan="6" class="text-center"><i class="fa fa-gavel"></i>{titulo}</th></tr></thead><tbody>
<tr><th>Ementa</th><td colspan="5">{ementa}</td></tr>
<tr><th>Protocolo</th><td>0101/2026</td><th>Data da Entrada</th><td>{entrada}</td><th>Prolongamento</th><td></td></tr>
</tr><th>Autor</th><td colspan="5"> {autor} </td></tr>
<tr><th>Localização Atual</th><td colspan="5">PLENÁRIO</td></tr>
<tr><th>Status</th><td colspan="5">{status}</td></tr>
<tr><td colspan="6"><button data-target="#collapseCard{interno}">Movimentação</button>
<div class="collapse" id="collapseCard{interno}"><table class="table table-bordered"><thead><tr><th>Data</th><th>Setor</th></tr></thead>
<tbody><tr><td>10/02/2026</td><td>SETOR FICTICIO</td></tr></tbody></table></div></td></tr></tbody></table></div>"""


def paginacao(ultima, caminho):
    return "<ul class='pagination'>" + "".join(f'<li><a href="{BASE}/{caminho}&pagina={n}">{n}</a></li>' for n in (1, 2, ultima)) + "</ul>"


PROP_1 = "<main>" + item("Projeto de Lei Nº 12 de 2026", "EMENTA UM.", 502, "Vereador Um", "12/03/2026", "Em tramitação") + \
    item("Projeto de Lei Nº 11 de 2026", "EMENTA DOIS.", 501, "PREFEITURA MUNICIPAL FICTICIA") + paginacao(3, "projetos-lei") + "</main>"
PROP_2 = "<main>" + item("Projeto de Lei Nº 3 de 2026", "EMENTA TRES.", 402, "Vereador Um e Vereadora Dois") + \
    item("Projeto de Lei Nº 2 de 2026", "EMENTA QUATRO.", 401, "") + paginacao(3, "projetos-lei") + "</main>"
PROP_3 = "<main>" + item("Projeto de Lei Nº 90 de 2024", "EMENTA ANTIGA.", 301, "Vereador Um") + paginacao(3, "projetos-lei") + "</main>"


def linha_sessao(numero, ano, data, categoria, pdf="/documentos/sessoes/arquivo.pdf"):
    return f"""<tr><td class="text-center">{numero}</td><td class="text-center">23ª</td><td class="text-center">{ano}</td>
<td class="text-center">{data}</td><td class="text-left"> {categoria} </td>
<td class="text-center"><a href="{BASE}{pdf}{numero}">pdf</a></td></tr>"""


SESSOES_1 = "<table><thead><tr><th>#</th><th>Legislatura</th></tr></thead><tbody>" + \
    linha_sessao(30, 2026, "10/06/2026", "Sessão Ordinária") + linha_sessao(29, 2026, "20/05/2026", "Sessão Extraordinária") + \
    linha_sessao(28, 2026, "19/05/2026", "Sessão Ordinária") + "</tbody></table>" + paginacao(2, "sessoes")
SESSOES_2 = "<table><tbody>" + linha_sessao(5, 2025, "01/12/2025", "Sessão Solene") + \
    linha_sessao(4, 2024, "01/12/2024", "Sessão Ordinária") + "</tbody></table>" + paginacao(2, "sessoes")

PAGINAS = {
    "/vereadores-atuais": VEREADORES,
    "/projetos-leix": PROP_1, "/projetos-leix?pagina=2": PROP_2, "/projetos-leix?pagina=3": PROP_3,
    "/sessoesx": SESSOES_1, "/sessoesx?pagina=2": SESSOES_2,
}


class Falso:
    def __init__(self, paginas=None):
        self.paginas = paginas or PAGINAS
        self.pedidos = []

    def get(self, url):
        self.pedidos.append(url)
        chave = url[len(BASE):] if url.startswith(BASE) else url
        if chave not in self.paginas:
            raise hp.ColetaErro(f"página inesperada: {url}")
        return self.paginas[chave]


class ParsersTeste(unittest.TestCase):
    def test_vereadores_sem_sufixo_de_licenca(self):
        v = hp.parse_vereadores(VEREADORES)
        self.assertEqual([(x["nome_parlamentar"], x["partido"], x["url"]) for x in v],
                         [("Vereador Um", "AAA", BASE + "/vereadores/1"), ("Vereadora Dois", "BBB", BASE + "/vereadores/2"),
                          ("Vereador Tres", "CCC", BASE + "/vereadores/3")])

    def test_vereador_sem_link_no_proprio_cartao_nao_herda_o_do_vizinho(self):
        sem_link = vereador("Vereadora Dois", "BBB", 2).replace(f'<a href="{BASE}/vereadores/2">', "<a>")
        v = hp.parse_vereadores("<main><div class='row'>" + vereador("Vereador Um", "AAA", 1) + sem_link + "</div></main>")
        self.assertEqual([(x["nome_parlamentar"], x["partido"], x["url"]) for x in v],
                         [("Vereador Um", "AAA", BASE + "/vereadores/1"), ("Vereadora Dois", "BBB", "")])

    def test_proposicao_le_campos_e_ignora_a_movimentacao(self):
        p = hp.parse_proposicoes(PROP_1)
        self.assertEqual(len(p), 2)
        self.assertEqual(p[0], {"id": 502, "titulo": "Projeto de Lei Nº 12 de 2026", "rotulo": "Projeto de Lei", "numero": 12, "ano": 2026,
                                "ementa": "EMENTA UM.", "protocolo": "0101/2026", "data_protocolo": "2026-03-12",
                                "autores_original": "Vereador Um", "situacao": "Em tramitação"})
        self.assertEqual(p[1]["situacao"], "")

    def test_proposicao_com_autoria_vazia_e_linha_mal_fechada(self):
        self.assertEqual(hp.parse_proposicoes(PROP_2)[1]["autores_original"], "")

    def test_sessoes_e_total_de_paginas(self):
        s = hp.parse_sessoes(SESSOES_1)
        self.assertEqual([(x["numero"], x["data"], x["categoria"]) for x in s],
                         [(30, "2026-06-10", "Sessão Ordinária"), (29, "2026-05-20", "Sessão Extraordinária"), (28, "2026-05-19", "Sessão Ordinária")])
        self.assertEqual(s[0]["url"], BASE + "/documentos/sessoes/arquivo.pdf30")
        self.assertEqual(hp.total_paginas(SESSOES_1), 2)
        self.assertEqual(hp.total_paginas("<p>sem paginação</p>"), 1)

    def test_tipo_da_sessao(self):
        self.assertEqual(hp.tipo_da_sessao("Sessão Extraordinária"), "Extraordinária")


class ColetaTeste(unittest.TestCase):
    def coletar(self, anos=(2026,), limite=100, limite_sessoes=100, paginas=None):
        self.cli = Falso(paginas)
        self.col = hp.Coleta(self.cli, CFG, list(anos), limite, limite_sessoes)
        return self.col.tratar()

    def test_autoria_executivo_vereadores_e_vazia(self):
        s = self.coletar()
        p = {x["titulo"]: x for x in s["proposicoes"]}
        self.assertEqual(len(p), 4)
        um = p["Projeto de Lei Nº 12 de 2026"]
        self.assertEqual((um["id"], um["grupo"], um["subtipo"], um["origem"], um["situacao"], um["ano_listagem"]),
                         (502, "projeto", "projeto-de-lei", "Legislativo", "Em tramitação", 2026))
        self.assertEqual(um["autores"], [{"original": "Vereador Um", "categoria": "vereador", "vereador_id": "vereador-um"}])
        self.assertEqual(p["Projeto de Lei Nº 11 de 2026"]["origem"], "Executivo")
        dois = p["Projeto de Lei Nº 3 de 2026"]
        self.assertEqual([a["vereador_id"] for a in dois["autores"]], ["vereador-um", "vereadora-dois"])
        self.assertEqual(p["Projeto de Lei Nº 2 de 2026"]["autores"], [])

    def test_autor_com_sufixo_de_licenca_casa_com_o_vereador_e_preserva_o_texto(self):
        self.coletar()
        self.assertEqual(self.col.autor("Vereador Tres - Licenciado"),
                         {"original": "Vereador Tres - Licenciado", "categoria": "vereador", "vereador_id": "vereador-tres"})

    def test_para_na_primeira_pagina_so_com_anos_anteriores(self):
        self.coletar(paginas=dict(PAGINAS, **{"/projetos-leix?pagina=2": PROP_3}))
        self.assertIn(BASE + "/projetos-leix?pagina=2", self.cli.pedidos)
        self.assertNotIn(BASE + "/projetos-leix?pagina=3", self.cli.pedidos)

    def test_proposicoes_sem_id_interno_nao_se_descartam_entre_si(self):
        sem_botao = lambda t, e: item(t, e, 1, "Vereador Um").replace('<button data-target="#collapseCard1">Movimentação</button>', "")
        html = "<main>" + sem_botao("Projeto de Lei Nº 12 de 2026", "EMENTA UM.") + sem_botao("Projeto de Lei Nº 11 de 2026", "EMENTA DOIS.") \
            + sem_botao("Projeto de Lei Nº 10 de 2026", "EMENTA TRES.") + "</main>"
        s = self.coletar(paginas=dict(PAGINAS, **{"/projetos-leix": html}))
        self.assertEqual([x["id"] for x in s["proposicoes"]], ["12-2026", "11-2026", "10-2026"])

    def test_ano_fora_dos_anos_pedidos_nao_e_coletado(self):
        s = self.coletar(anos=(2025, 2026))
        self.assertNotIn("Projeto de Lei Nº 90 de 2024", [x["titulo"] for x in s["proposicoes"]])

    def test_limite_de_proposicoes_marca_amostra_e_nao_pede_mais_paginas(self):
        s = self.coletar(limite=2)
        self.assertEqual(len(s["proposicoes"]), 2)
        self.assertNotIn(BASE + "/projetos-leix?pagina=2", self.cli.pedidos)
        self.assertEqual(self.col.cobertura()["amostra"], True)

    def test_sessoes_so_lista_com_link_da_ata(self):
        s = self.coletar(anos=(2025, 2026))
        sessoes = {x["id"]: x for x in s["sessoes"]}
        self.assertEqual(sorted(sessoes), ["2025-solene-5", "2026-extraordinaria-29", "2026-ordinaria-28", "2026-ordinaria-30"])
        self.assertEqual((sessoes["2026-extraordinaria-29"]["tipo"], sessoes["2026-extraordinaria-29"]["titulo"], sessoes["2026-extraordinaria-29"]["categoria"]),
                         ("Extraordinária", "Sessão Extraordinária", "plenaria"))
        self.assertEqual((sessoes["2026-extraordinaria-29"]["hora"], sessoes["2026-extraordinaria-29"]["comissao"], sessoes["2026-extraordinaria-29"]["video"]), (None, None, None))
        self.assertTrue(sessoes["2026-ordinaria-30"]["futura_na_coleta"] is True and sessoes["2026-ordinaria-28"]["futura_na_coleta"] is False)

    def test_limite_de_sessoes_fica_com_as_mais_recentes(self):
        s = self.coletar(limite_sessoes=1)
        self.assertEqual([x["id"] for x in s["sessoes"]], ["2026-extraordinaria-29", "2026-ordinaria-30"])
        self.assertTrue(self.col.cobertura()["amostra"])

    def test_listas_que_so_existem_em_pdf_ficam_vazias(self):
        s = self.coletar()
        for nome in ("presencas", "pautas", "comissoes", "votos"):
            self.assertEqual(s[nome], [])

    def test_cobertura_completa_quando_nenhum_limite_e_atingido(self):
        self.coletar(anos=(2025, 2026))
        self.assertEqual(self.col.cobertura(), {"anos_coletados": [2025, 2026], "amostra": False,
                                                "limites": {"materias": 100, "sessoes": 100}})

    def test_cobertura_amostra_quando_anos_sao_subconjunto(self):
        self.coletar(anos=(2026,))
        self.assertTrue(self.col.cobertura()["amostra"])

    def test_layout_nao_reconhecido_gera_aviso(self):
        s = self.coletar(paginas={"/vereadores-atuais": "<p></p>", "/projetos-leix": "<p></p>", "/sessoesx": "<p></p>"})
        self.assertEqual((s["vereadores"], s["proposicoes"], s["sessoes"]), ([], [], []))
        self.assertEqual(len([a for a in self.col.avisos if "layout" in a]), 3)


class ConfigTeste(unittest.TestCase):
    def test_url_base_obrigatoria(self):
        with tempfile.TemporaryDirectory() as d:
            arq = os.path.join(d, "c.json")
            with open(arq, "w") as f:
                json.dump({"camara": {}, "data_coleta": "2026-01-01", "anos": [2026]}, f)
            with self.assertRaises(hp.ColetaErro):
                hp.carregar_config(arq)


class ClienteTeste(unittest.TestCase):
    def test_usa_cliente_com_cache_pausa_e_teto(self):
        pausas, pedidos = [], []

        def abrir(url):
            pedidos.append(url)
            return "<p>ok</p>"

        with tempfile.TemporaryDirectory() as d:
            cli = hp.Cliente(d, max_requisicoes=2, abrir=abrir, dormir=pausas.append)
            cli.get(BASE + "/a")
            cli.get(BASE + "/a")
            cli.get(BASE + "/b")
            self.assertEqual((len(pedidos), cli.do_cache), (2, 1))
            self.assertTrue(pausas and pausas[0] > 0)
            with self.assertRaises(hp.ColetaErro):
                cli.get(BASE + "/c")


if __name__ == "__main__":
    unittest.main()
