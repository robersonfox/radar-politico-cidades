import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import cmbh  # noqa: E402
from sapl import ColetaErro  # noqa: E402

BASE = "https://camara.exemplo.invalid"

VEREADORES = """
<div class="view-content">
<div class="vereador"><div class="views-field views-field-field-foto"><div class="field-content"><a href="/vereadores/vereador-um"><img src="https://camara.exemplo.invalid/fotos/um.jpg?itok=x" alt=""></a></div></div>
<div class="views-field views-field-field-sigla"><div class="field-content">PSD</div></div>
<div class="views-field views-field-title"><span class="field-content"><a href="/vereadores/vereador-um">Vereador Um</a></span></div></div>
<div class="vereador"><div class="views-field views-field-field-sigla"><div class="field-content">PL</div></div>
<div class="views-field views-field-title"><span class="field-content"><a href="/vereadores/vereadora-dois">Vereadora Dois</a></span></div></div>
</div>
<a href="/vereadores/bancadasblocos">Bancadas</a>"""

PESQUISA = """
<form id="form_pesquisa_proposicoes"><input type="hidden" name="stormCodex" id="stormCodex" value="abc123">
<select name="tipo" id="tipo"><option value="">[Todos]</option><option value="t1">Projeto de Lei</option>
<option value="t2">Ofício</option><option value="t3">Requerimento</option></select></form>"""


def item(titulo, ident, autoria, ementa, situacao):
    return (f"<li><h3><span class='left detalhar' data-caminho='https://x.invalid/proposicao?id={ident}'>{titulo}</span></h3>"
            f"<div><p><strong>Autoria: </strong>{autoria}</p><p><strong>Ementa: </strong>{ementa}</p>"
            f"<p><strong>Situação: </strong>{situacao}</p></div></li>")


def resultado(total, *itens):
    return (f"<div id='resultadoPesquisaInterno'><span class='resumoResultados'>Estão sendo exibidos os itens de 1 a {len(itens)} "
            f"de um total de {total} itens</span><ul class='lista-pesquisas'>{''.join(itens)}</ul></div>")


class FakeCliente:
    def __init__(self, paginas):
        self.paginas, self.pedidos = paginas, []

    def get(self, url, dados=None):
        self.pedidos.append((url, dados))
        if dados is None:
            return self.paginas[url]
        return self.paginas[(dados["tipo"], dados["ano"], dados["paginaRequerida"])]


def coleta(paginas, anos=(2025,), limite=100, tipos=None):
    cfg = {"camara": {"url_base": BASE}, "anos": [2025, 2026]}
    cli = FakeCliente({BASE + "/vereadores": VEREADORES, BASE + cmbh.PAGINA: PESQUISA, **paginas})
    return cli, cmbh.Coleta(cli, cfg, list(anos), limite, tipos)


class TestParsers(unittest.TestCase):
    def test_vereadores_ignora_links_fora_do_bloco_vereador(self):
        self.assertEqual(cmbh.parse_vereadores(VEREADORES), [
            {"nome_parlamentar": "Vereador Um", "partido": "PSD", "url": "/vereadores/vereador-um",
             "foto": "https://camara.exemplo.invalid/fotos/um.jpg?itok=x"},
            {"nome_parlamentar": "Vereadora Dois", "partido": "PL", "url": "/vereadores/vereadora-dois", "foto": None}])

    def test_separar_autores(self):
        self.assertEqual(cmbh.separar_autores("Ver.(a) Vereador Um, Ver.(a) Vereadora Dois e Ver.(a) Terceiro"),
                         ["Vereador Um", "Vereadora Dois", "Terceiro"])

    def test_lista_le_titulo_autoria_ementa_situacao_e_id(self):
        itens = cmbh.parse_lista(resultado(1, item("Projeto de Lei - 635/2025", "id1", "Ver.(a) Vereador Um", "Ementa literal.", "Lei")))
        self.assertEqual(itens[0]["id"], "id1")
        self.assertEqual((itens[0]["numero"], itens[0]["ano"]), (635, 2025))
        self.assertEqual((itens[0]["autoria"], itens[0]["ementa"], itens[0]["situacao"]), ("Ver.(a) Vereador Um", "Ementa literal.", "Lei"))


class TestColeta(unittest.TestCase):
    def test_pagina_ate_o_total_e_liga_autor_ao_vereador_sem_acento(self):
        p1 = resultado(3, item("Projeto de Lei - 2/2025", "b", "Ver.(a) Vereadora Dois", "E2.", "Em tramitação"),
                       item("Projeto de Lei - 1/2025", "a", "Executivo Municipal", "E1.", "Lei"))
        p2 = resultado(3, item("Projeto de Lei - 0/2025", "c", "Ver.(a) vereador um", "E0.", "Arquivado"))
        cli, col = coleta({("t1", "2025", "1"): p1, ("t1", "2025", "2"): p2})
        col.tratar()
        props = {p["id"]: p for p in col.r_proposicoes}
        self.assertEqual(sorted(props), ["a", "b", "c"])
        self.assertEqual(props["b"]["autores"], [{"original": "Vereadora Dois", "categoria": "vereador", "vereador_id": "vereadora-dois"}])
        self.assertEqual(props["c"]["autores"][0]["vereador_id"], "vereador-um")
        self.assertEqual((props["a"]["origem"], props["a"]["grupo"]), ("Executivo", "projeto"))
        self.assertEqual(len([p for p in cli.pedidos if p[1]]), 2)

    def test_id_do_vereador_decodifica_url_e_a_proposicao_aponta_para_a_busca_da_camara(self):
        cmbh_vereadores = VEREADORES.replace("/vereadores/vereador-um", "/vereadores/nen%C3%A9m-da-farm%C3%A1cia")
        cli, col = coleta({("t1", "2025", "1"): resultado(1, item("Projeto de Lei - 1/2025", "a", "Ver.(a) Vereador Um", "E.", "Lei"))})
        cli.paginas[BASE + "/vereadores"] = cmbh_vereadores
        col.tratar()
        self.assertEqual(col.r_vereadores[0]["id"], "nenem-da-farmacia")
        self.assertEqual(col.r_proposicoes[0]["url"], BASE + cmbh.PAGINA)

    def test_tipos_padrao_excluem_requerimento_e_oficio_e_marcam_amostra(self):
        cli, col = coleta({("t1", "2025", "1"): resultado(1, item("Projeto de Lei - 1/2025", "a", "Ver.(a) Vereador Um", "E.", "Lei"))})
        col.tratar()
        self.assertEqual({p[1]["tipo"] for p in cli.pedidos if p[1]}, {"t1"})
        self.assertTrue(col.cobertura()["amostra"])

    def test_limite_interrompe_a_coleta(self):
        p1 = resultado(2, item("Projeto de Lei - 2/2025", "b", "Ver.(a) Vereador Um", "E.", "Lei"),
                       item("Projeto de Lei - 1/2025", "a", "Ver.(a) Vereador Um", "E.", "Lei"))
        _, col = coleta({("t1", "2025", "1"): p1}, limite=1)
        col.tratar()
        self.assertEqual(len(col.r_proposicoes), 1)
        self.assertTrue(col.atingiu)


class TestRobustez(unittest.TestCase):
    def test_foto_so_do_dominio_da_camara_e_sem_caracteres_que_alterem_o_asciidoc(self):
        _, col = coleta({})
        self.assertEqual(col.foto("/fotos/a.jpg?itok=x"), BASE + "/fotos/a.jpg?itok=x")
        self.assertEqual(col.foto("fotos/a.jpg"), BASE + "/fotos/a.jpg")
        for ruim in ("https://outro.invalid/a.jpg", "/x.jpg[,,link=https://outro.invalid]", "/a b.jpg", "javascript:alert(1)"):
            self.assertIsNone(col.foto(ruim), ruim)
        self.assertEqual(len(col.avisos), 4)

    def test_total_nao_reconhecido_avisa_e_marca_amostra(self):
        corpo = "<ul class='lista-pesquisas'>" + item("Projeto de Lei - 1/2025", "a", "Ver.(a) Vereador Um", "E.", "Lei") + "</ul>"
        _, col = coleta({("t1", "2025", "1"): corpo})
        col.tratar()
        self.assertEqual(len(col.r_proposicoes), 1)
        self.assertTrue(col.parcial_por_tipos)
        self.assertTrue(any("total de itens não reconhecido" in a for a in col.avisos))

    def test_pagina_repetida_interrompe_a_paginacao(self):
        p = resultado(70, item("Projeto de Lei - 1/2025", "a", "Ver.(a) Vereador Um", "E.", "Lei"))
        cli, col = coleta({("t1", "2025", str(n)): p for n in range(1, 11)})
        col.tratar()
        self.assertEqual(len([x for x in cli.pedidos if x[1]]), 2)

    def test_vereador_repetido_gera_aviso(self):
        _, col = coleta({})
        col.c.paginas[BASE + "/vereadores"] = VEREADORES + VEREADORES.split("</div>\n<a")[0].split('<div class="view-content">')[1]
        col.vereadores()
        self.assertTrue(any("vereador repetido" in a for a in col.avisos))


class TestSessao(unittest.TestCase):
    def cliente(self, respostas):
        pasta = tempfile.mkdtemp()
        cli = cmbh.ClienteCMBH(BASE, pasta, pausa=5.0, dormir=lambda s: None)
        fila = list(respostas)
        cli._requisitar = lambda url, dados=None, referer=None: fila.pop(0)
        return cli

    def test_abre_sessao_busca_token_e_nao_guarda_recusa_no_cache(self):
        cli = self.cliente([PESQUISA, "Pesquisa de fonte não autorizada."])
        with self.assertRaises(ColetaErro):
            cli.get(BASE + cmbh.BUSCA, cmbh.campos_busca("t1", 2025, 1))
        self.assertEqual(cli.token, "abc123")
        self.assertEqual(os.listdir(cli.pasta), [])

    def test_pagina_de_erro_nao_vai_para_o_cache(self):
        cli = self.cliente(["<html>Manutenção</html>", resultado(1, item("Projeto de Lei - 1/2025", "a", "Ver.(a) Vereador Um", "E.", "Lei"))])
        with self.assertRaises(ColetaErro):
            cli.get(BASE + "/vereadores")
        self.assertEqual(os.listdir(cli.pasta), [])
        with self.assertRaises(ColetaErro):
            cli.token = "abc"
            cli.abrir = cli._abrir_sessao
            cli._requisitar = lambda *a, **k: "<html>erro</html>"
            cli.get(BASE + cmbh.BUSCA, cmbh.campos_busca("t1", 2025, 1))
        self.assertEqual(os.listdir(cli.pasta), [])

    def test_resposta_vazia_interrompe(self):
        cli = self.cliente([PESQUISA, ""])
        with self.assertRaises(ColetaErro):
            cli.get(BASE + cmbh.BUSCA, cmbh.campos_busca("t1", 2025, 1))

    def test_resposta_valida_vai_para_o_cache(self):
        corpo = resultado(1, item("Projeto de Lei - 1/2025", "a", "Ver.(a) Vereador Um", "E.", "Lei"))
        cli = self.cliente([PESQUISA, corpo])
        dados = cmbh.campos_busca("t1", 2025, 1)
        self.assertEqual(cli.get(BASE + cmbh.BUSCA, dados), corpo)
        self.assertEqual(cli.get(BASE + cmbh.BUSCA, dados), corpo)
        self.assertEqual(cli.do_cache, 1)


if __name__ == "__main__":
    unittest.main()
