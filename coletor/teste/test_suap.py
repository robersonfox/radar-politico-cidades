import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import suap  # noqa: E402

BASE = "https://suap.exemplo.invalid"

FORMULARIO = """<form method="get"><ul id="id_classificacao">
<li><label><input type="radio" name="classificacao" value="PL" checked> Processo Legislativo</label></li>
<li><label><input type="radio" name="classificacao" value="PA"> Processo Administrativo</label></li></ul></form>"""


def caixa(uuid, processo, assunto, autores, data, situacao="Em trâmite"):
    return f"""<div class="general-box"><div class="primary-info"><div class="status-info">
<span class="status status-em-tramite ">{situacao}</span><span class="status status-publico ">Público</span></div>
<h3 class="title"><a href="/processo_eletronico/visualizar_processo/{uuid}/">Processo {processo}</a></h3>
<div class="extra-info"><dl><dt>Assunto:</dt><dd>{assunto}</dd></dl></div></div>
<dl class="secondary-info"><div class="list-item"><dt><span class="fas"></span> Tipo:</dt><dd>Legislativo</dd></div>
<div class="list-item"><dt><span class="fas"></span> Interessados:</dt><dd>{autores}</dd></div>
<div class="list-item"><dt><span class="fas"></span> Data de criação:</dt><dd>{data} 10:00</dd></div></dl></div>"""


def pagina(total, *caixas):
    return f'<ul class="pagination"><li class="disabled">\n\t\tTotal de {total} itens\n\t</li></ul>' + "".join(caixas)


PAG1 = pagina(
    3,
    caixa("u-1", "00000.000001.2026-01", "Projeto de Lei nº 5/2026 - Dispõe sobre  algo.", "Vereador Um, Vereadora Dois", "10/02/2026"),
    caixa("u-2", "00000.000002.2026-02", "Projeto de Lei nº 6/2026 - Institui algo.", "Prefeito de Cidade Exemplo", "11/02/2026", "Finalizado"))
PAG2 = pagina(
    3,
    caixa("u-3", "00000.000003.2026-03", "OFÍCIO Nº 10/2026/ABC\nResposta ao Ofício nº 9/2026.", "Secretaria Exemplo", "12/02/2026"))


def url(cl, ano, pagina=1):
    u = f"{BASE}/camara/consulta_publica/?classificacao={cl}&ano={ano}&consultapublicaprocesso_form=Enviar"
    return u + (f"&page={pagina}" if pagina > 1 else "")


class Falso:
    def __init__(self, paginas):
        self.paginas, self.pedidos = paginas, []

    def get(self, u):
        self.pedidos.append(u)
        if u not in self.paginas:
            raise suap.ColetaErro(f"página inesperada: {u}")
        return self.paginas[u]


PAGINAS = {BASE + "/camara/consulta_publica/": FORMULARIO, url("PL", 2026): PAG1, url("PL", 2026, 2): PAG2}
CFG = {"camara": {"suap_url": BASE}, "data_coleta": "2026-06-01", "anos": [2026]}


class ParsersTeste(unittest.TestCase):
    def test_classificacoes_do_formulario(self):
        self.assertEqual(suap.parse_classificacoes(FORMULARIO), [{"codigo": "PL", "rotulo": "Processo Legislativo"},
                                                                 {"codigo": "PA", "rotulo": "Processo Administrativo"}])

    def test_pagina_de_resultados(self):
        itens = suap.parse_pagina(PAG1)
        self.assertEqual(suap.total_itens(PAG1), 3)
        self.assertEqual(len(itens), 2)
        self.assertEqual(itens[0], {"processo": "00000.000001.2026-01", "url": "/processo_eletronico/visualizar_processo/u-1/",
                                    "situacao": "Em trâmite", "assunto": "Projeto de Lei nº 5/2026 - Dispõe sobre algo.",
                                    "autores_original": "Vereador Um, Vereadora Dois", "data_protocolo": "2026-02-10"})
        self.assertEqual(itens[1]["situacao"], "Finalizado")

    def test_assunto_com_tipo_numero_ano_e_ementa(self):
        a = suap.parse_assunto("Projeto de Decreto Legislativo nº 1.027/2026 - Concede título.")
        self.assertEqual((a["tipo"], a["numero"], a["ano"], a["titulo"], a["ementa"]),
                         ("Projeto de Decreto Legislativo", 1027, 2026, "Projeto de Decreto Legislativo nº 1.027/2026", "Concede título."))
        self.assertEqual(suap.parse_assunto("Indicação 3/2026")["ementa"], "")
        self.assertEqual(suap.parse_assunto("Requerimento- 4/2026 - Pede algo.")["tipo"], "Requerimento")
        self.assertIsNone(suap.parse_assunto("Texto sem número"))

    def test_categoria_do_autor(self):
        self.assertEqual([suap.categoria_do_autor(n) for n in ("Prefeito de Cidade Exemplo", "Mesa Diretora", "Comissão de Obras", "Vereador Um")],
                         ["executivo", "mesa_diretora", "comissao", "outro"])


class ColetaTeste(unittest.TestCase):
    def setUp(self):
        self.cli = Falso(PAGINAS)
        self.col = suap.Coleta(self.cli, CFG, [2026], limite=100)
        self.s = self.col.tratar()

    def test_so_a_classificacao_legislativa_e_coletada(self):
        self.assertEqual(self.cli.pedidos, [BASE + "/camara/consulta_publica/", url("PL", 2026), url("PL", 2026, 2)])
        self.assertTrue(any("PA" in a for a in self.col.avisos))

    def test_proposicoes_no_contrato(self):
        p = self.s["proposicoes"]
        self.assertEqual(len(p), 2)
        self.assertEqual(p[0], {
            "id": "u-1", "grupo": "projeto", "subtipo": "projeto-de-lei", "subtipo_rotulo": "Projeto de Lei", "titulo": "Projeto de Lei nº 5/2026",
            "numero": 5, "ano_listagem": 2026, "data_protocolo": "2026-02-10", "situacao": "Em trâmite",
            "autores": [{"original": "Vereador Um", "categoria": "outro", "vereador_id": None},
                        {"original": "Vereadora Dois", "categoria": "outro", "vereador_id": None}],
            "ementa": "Dispõe sobre algo.", "url": BASE + "/processo_eletronico/visualizar_processo/u-1/", "origem": "Legislativo"})
        self.assertEqual((p[1]["origem"], p[1]["situacao"]), ("Executivo", "Finalizado"))

    def test_oficio_e_ignorado_com_aviso(self):
        self.assertFalse([x for x in self.s["proposicoes"] if "Ofício" in x["titulo"]])
        self.assertTrue(any("ofício (1)" in a for a in self.col.avisos))

    def test_o_que_a_plataforma_nao_publica_fica_vazio(self):
        for nome in ("vereadores", "sessoes", "presencas", "pautas", "comissoes", "votos"):
            self.assertEqual(self.s[nome], [])


class CoberturaTeste(unittest.TestCase):
    def test_completa_quando_nada_foi_cortado(self):
        col = suap.Coleta(Falso(PAGINAS), CFG, [2026], limite=100)
        col.tratar()
        self.assertEqual(col.cobertura(), {"anos_coletados": [2026], "amostra": False, "limites": {"materias": 100}})

    def test_amostra_quando_o_limite_e_atingido_sem_ler_a_pagina_seguinte(self):
        cli = Falso(PAGINAS)
        col = suap.Coleta(cli, CFG, [2026], limite=1)
        s = col.tratar()
        self.assertEqual(len(s["proposicoes"]), 1)
        self.assertTrue(col.cobertura()["amostra"])
        self.assertNotIn(url("PL", 2026, 2), cli.pedidos)

    def test_amostra_quando_anos_sao_subconjunto_do_config(self):
        col = suap.Coleta(Falso(PAGINAS), dict(CFG, anos=[2025, 2026]), [2026], limite=100)
        col.tratar()
        self.assertTrue(col.cobertura()["amostra"])


class PrincipalTeste(unittest.TestCase):
    def test_somente_cache_grava_tratado_e_cobertura(self):
        with tempfile.TemporaryDirectory() as d:
            bruto = os.path.join(d, "dados", "bruto")
            os.makedirs(bruto)
            for u, html in PAGINAS.items():
                with open(os.path.join(bruto, hashlib.sha1(u.encode()).hexdigest()[:16] + ".html"), "w", encoding="utf-8") as f:
                    f.write(html)
            cfg = os.path.join(d, "cidade.config.json")
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump({"camara": {"suap_url": BASE + "/"}, "data_coleta": "2026-06-01", "anos": [2026]}, f)
            with contextlib.redirect_stdout(io.StringIO()):
                suap.principal(["--config", cfg, "--somente-cache"])
            with open(os.path.join(d, "dados", "tratado", "proposicoes.json"), encoding="utf-8") as f:
                self.assertEqual([p["id"] for p in json.load(f)], ["u-1", "u-2"])
            with open(os.path.join(d, "dados", "tratado", "cobertura.json"), encoding="utf-8") as f:
                self.assertFalse(json.load(f)["amostra"])

    def test_config_sem_suap_url_e_recusado(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "c.json")
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump({"camara": {"url_base": BASE}, "data_coleta": "2026-06-01", "anos": [2026]}, f)
            with self.assertRaises(suap.ColetaErro):
                suap.carregar_config(cfg)


if __name__ == "__main__":
    unittest.main()
