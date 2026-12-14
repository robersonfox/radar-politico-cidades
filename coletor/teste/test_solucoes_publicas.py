import hashlib
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import solucoes_publicas as sp  # noqa: E402
from sapl import ColetaErro  # noqa: E402
from sistema_legislativo import Cliente  # noqa: E402

BASE = "https://camara.exemplo.invalid"
P = BASE + sp.CAMINHO

VEREADORES = """
<div class="row">
<div class="col-md-3"><div class="panel panel-veradores"><a href="/vereadores/vereador-um" title="Página do vereador VEREADOR UM">
<img alt="Nome Completo Um"><div class="panel-footer"><strong class="sigla-partido">PSD</strong>
<strong class="panel-title text-center">VEREADOR UM</strong></div></a></div></div>
<div class="col-md-3"><div class="panel panel-veradores"><a href="/vereadores/vereadora-dois" title="Página da vereadora VEREADORA DOIS">
<img alt="Nome Completo Dois"><div class="panel-footer"><strong class="sigla-partido">PL</strong>
<strong class="panel-title text-center">VEREADORA DOIS</strong></div></a></div></div>
</div>"""

INDICE = """
<div class="list-group">
<a href="/atividade-legislativa/proposicoes/indicacao" class="list-group-item"><span class="badge">3</span>Indicação    </a>
<a href="/atividade-legislativa/proposicoes/projeto-de-lei-ordinaria" class="list-group-item"><span class="badge">1</span>Projeto de Lei Ordinária    </a>
<a href="/atividade-legislativa/proposicoes/votacao-personalizada" class="list-group-item"><span class="badge">1</span>Votação Personalizada    </a>
</div>
<div class="list-group"><a href="/outra/pagina/indicacao" class="list-group-item">Fora</a></div>"""


def item(titulo, ident, ementa, autoria, materia, situacao=None):
    sit = f"<dt>Situação:</dt><dd>{situacao}</dd>" if situacao else ""
    return f"""
<div class="panel panel-primary rg-index-item"><div class="panel-heading"><h3 class="panel-title">{titulo}</h3></div>
<div class="panel-body"><dl class="dl-horizontal"><dt>Identificação:</dt><dd>{ident}</dd>
<dt>Ementa/Assunto:</dt><dd>{ementa}</dd><dt>Autoria:</dt><dd>{autoria}</dd>{sit}
<dt></dt><dd><a class="btn btn-primary" href="{BASE}{sp.CAMINHO}/materia/{materia}">Mais informações</a></dd></dl></div></div>"""


def autor(nome, slug_):
    return f'<ul class="list-inline"><li><a title="{nome}" href="{BASE}/vereadores/{slug_}">{nome}</a></li></ul>'


def pagina(itens, ultima=1):
    pag = "".join(f'<li><a href="{P}/{n}" data-ci-pagination-page="{n}">{n}</a></li>' for n in range(2, ultima + 1))
    return f'<div>{"".join(itens)}</div><ul class="pagination"><li class="active"><a href="">1</a></li>{pag}</ul>'


def detalhe(assunto, data="29/11/2026", situacao=""):
    return f"""
<div class="alert alert-warning rg-alert"><strong>Situação atual:</strong> {situacao}</div>
<ul class="list-group"><li class="list-group-item"><strong>Identificação:</strong> X-1/2026</li>
<li class="list-group-item"><strong>Assunto:</strong> {assunto}  </li></ul>
<div class="list-group"><a class="list-group-item" href="{BASE}/docs/proposicoes/X_1_2026.pdf" data-toggle="modal-pdf">
Documento - {data} </a></div>"""


INDICACAO_1 = pagina([
    item("Indicação 0003/2026", "IND-0003/2026", "Indico a troca de l&acirc;mpadas, conforme o proc...", autor("VEREADOR UM", "vereador-um"), 30),
    item("Indicação 0002/2026", "IND-0002/2026", "Indico a poda de árvores.", autor("OUTRO NOME", "ex-vereador") + "", 20),
    item("Indicação 0900/2025", "IND-0900/2025", "Indico algo de 2025.", autor("VEREADOR UM", "vereador-um"), 10),
], ultima=2)
INDICACAO_2 = pagina([item("Indicação 0001/2025", "IND-0001/2025", "Antiga.", autor("VEREADOR UM", "vereador-um"), 5)], ultima=2)
PLO_1 = pagina([item("Projeto de Lei Ordinária 0005/2026", "PLO-0005/2026", "Dispõe sobre algo.", "Executivo Municipal", 40,
                     "Aguardando parecer")])

PAGINAS = {
    "/vereadores": VEREADORES, sp.CAMINHO: INDICE,
    sp.CAMINHO + "/indicacao": INDICACAO_1, sp.CAMINHO + "/indicacao/2": INDICACAO_2,
    sp.CAMINHO + "/projeto-de-lei-ordinaria": PLO_1,
    sp.CAMINHO + "/materia/30": detalhe("Indico a troca de lâmpadas, conforme o processo completo."),
    sp.CAMINHO + "/materia/20": detalhe("Indico a poda de árvores.", data="10/10/9202"),
    sp.CAMINHO + "/materia/40": detalhe("Dispõe sobre algo."),
}


class Rede:
    def __init__(self, paginas):
        self.paginas, self.chamadas = paginas, []

    def __call__(self, url):
        self.chamadas.append(url)
        return self.paginas[url[len(BASE):]]


def coleta(tmp, paginas=None, anos=(2026,), cfg_anos=(2026,), limite=100, tipos=None, max_requisicoes=50):
    rede = Rede(paginas or PAGINAS)
    cli = Cliente(os.path.join(tmp, "bruto"), max_requisicoes=max_requisicoes, abrir=rede, dormir=lambda s: None)
    cfg = {"camara": {"url_base": BASE}, "anos": list(cfg_anos), "data_coleta": "2026-12-14"}
    col = sp.Coleta(cli, cfg, list(anos), limite, tipos)
    return col, col.tratar(), rede


class TestParsers(unittest.TestCase):
    def test_tipos_so_da_barra_lateral_com_total(self):
        self.assertEqual(sp.parse_tipos(INDICE), [
            {"slug": "indicacao", "rotulo": "Indicação", "total": 3},
            {"slug": "projeto-de-lei-ordinaria", "rotulo": "Projeto de Lei Ordinária", "total": 1},
            {"slug": "votacao-personalizada", "rotulo": "Votação Personalizada", "total": 1}])

    def test_lista_com_ementa_truncada_autor_sem_link_e_situacao(self):
        itens = sp.parse_lista(INDICACAO_1 + PLO_1)
        self.assertEqual(sp.ultima_pagina(INDICACAO_1), 2)
        self.assertEqual((itens[0]["numero"], itens[0]["ano"]), (3, 2026))
        self.assertTrue(itens[0]["ementa"].endswith("..."))
        self.assertIn("lâmpadas", itens[0]["ementa"])
        self.assertEqual(itens[0]["autores"], [{"nome": "VEREADOR UM", "url": f"{BASE}/vereadores/vereador-um"}])
        self.assertEqual(itens[3]["autores"], [{"nome": "Executivo Municipal", "url": ""}])
        self.assertEqual((itens[3]["situacao"], itens[0]["situacao"]), ("Aguardando parecer", ""))

    def test_detalhe_traz_assunto_completo_data_e_situacao_vazia(self):
        d = sp.parse_detalhe(detalhe("Texto completo.", situacao="Em tramitação"))
        self.assertEqual(d, {"ementa": "Texto completo.", "situacao": "Em tramitação", "data": "2026-11-29"})
        self.assertEqual(sp.parse_detalhe(detalhe("Outro."))["situacao"], "")

    def test_vereadores_nome_partido_e_url(self):
        self.assertEqual([(v["nome_parlamentar"], v["partido"]) for v in sp.parse_vereadores(VEREADORES)],
                         [("VEREADOR UM", "PSD"), ("VEREADORA DOIS", "PL")])
        self.assertEqual(set(sp.parse_vereadores(VEREADORES)[0]), {"nome_parlamentar", "partido", "url"})

    def test_categoria_do_autor(self):
        self.assertEqual([sp.categoria_do_autor(n) for n in ("Executivo Municipal", "Mesa Diretora", "Comissão de Justiça", "Iniciativa popular")],
                         ["executivo", "mesa_diretora", "comissao", "outro"])


class TestColeta(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_coleta_filtra_ano_e_para_na_primeira_pagina_sem_ano_alvo(self):
        col, saida, rede = coleta(self.tmp.name)
        self.assertEqual([p["titulo"] for p in saida["proposicoes"]], ["Indicação 0003/2026", "Indicação 0002/2026", "Projeto de Lei Ordinária 0005/2026"])
        self.assertIn(P + "/indicacao/2", rede.chamadas)
        self.assertNotIn(P + "/materia/10", rede.chamadas)
        self.assertNotIn(P + "/materia/5", rede.chamadas)
        self.assertNotIn(P + "/votacao-personalizada", rede.chamadas)
        self.assertIn("Votação Personalizada", " ".join(col.avisos))

    def test_registro_usa_detalhe_autoria_e_origem(self):
        _, saida, _ = coleta(self.tmp.name)
        ind, outra, plo = saida["proposicoes"]
        self.assertEqual(ind["ementa"], "Indico a troca de lâmpadas, conforme o processo completo.")
        self.assertEqual((ind["id"], ind["grupo"], ind["subtipo"], ind["origem"], ind["data_protocolo"]), (30, "indicacao", "indicacao", "Legislativo", "2026-11-29"))
        self.assertEqual(ind["autores"], [{"original": "VEREADOR UM", "categoria": "vereador", "vereador_id": "vereador-um"}])
        self.assertEqual(outra["autores"], [{"original": "OUTRO NOME", "categoria": "outro", "vereador_id": None}])
        self.assertIsNone(outra["data_protocolo"])
        self.assertEqual((plo["grupo"], plo["origem"], plo["situacao"], plo["autores"][0]["categoria"]), ("projeto", "Executivo", "Aguardando parecer", "executivo"))

    def test_sessoes_presencas_pautas_comissoes_ficam_vazias(self):
        _, saida, _ = coleta(self.tmp.name)
        for nome in ("sessoes", "presencas", "pautas", "comissoes"):
            self.assertEqual(saida[nome], [])
        self.assertEqual([v["id"] for v in saida["vereadores"]], ["vereador-um", "vereadora-dois"])

    def test_limite_e_tipos_marcam_amostra(self):
        col, saida, _ = coleta(self.tmp.name, limite=1)
        self.assertEqual(len(saida["proposicoes"]), 1)
        self.assertEqual(col.cobertura(), {"anos_coletados": [2026], "amostra": True, "limites": {"materias": 1}})
        with tempfile.TemporaryDirectory() as t2:
            col, saida, _ = coleta(t2, tipos=["projeto-de-lei-ordinaria"])
            self.assertEqual([p["subtipo"] for p in saida["proposicoes"]], ["projeto-de-lei-ordinaria"])
            self.assertTrue(col.cobertura()["amostra"])

    def test_sem_limite_nem_filtro_a_coleta_e_completa(self):
        col, _, _ = coleta(self.tmp.name)
        self.assertFalse(col.cobertura()["amostra"])
        with tempfile.TemporaryDirectory() as t2:
            col, _, _ = coleta(t2, anos=(2026,), cfg_anos=(2025, 2026))
            self.assertTrue(col.cobertura()["amostra"])

    def test_teto_de_requisicoes_interrompe(self):
        with self.assertRaises(ColetaErro):
            coleta(self.tmp.name, max_requisicoes=3)

    def test_cache_nao_repete_requisicao(self):
        coleta(self.tmp.name)
        _, _, rede = coleta(self.tmp.name)
        self.assertEqual(rede.chamadas, [])
        arq = hashlib.sha1((BASE + "/vereadores").encode()).hexdigest()[:16] + ".html"
        self.assertTrue(os.path.isfile(os.path.join(self.tmp.name, "bruto", arq)))


class TestConfig(unittest.TestCase):
    def test_url_base_obrigatoria(self):
        with tempfile.TemporaryDirectory() as t:
            caminho = os.path.join(t, "c.json")
            with open(caminho, "w") as f:
                json.dump({"camara": {}, "anos": [2026], "data_coleta": "2026-12-14"}, f)
            with self.assertRaises(ColetaErro):
                sp.carregar_config(caminho)


if __name__ == "__main__":
    unittest.main()
