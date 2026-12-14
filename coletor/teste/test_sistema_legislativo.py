import hashlib
import os
import sys
import tempfile
import unittest
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import sistema_legislativo as sl  # noqa: E402

BASE = "https://camara.exemplo.invalid"
ORDEM = urllib.parse.quote(sl.ORDEM)

INDICE = """
<html><body><ul>
<li><a href="/documentos/tipo:legislativo-1/subtipo:indicacao-1">Indicação</a></li>
<li><a href="/documentos/tipo:legislativo-1/subtipo:projeto-de-lei-ordinaria-2">Projeto de Lei Ordinária</a></li>
<li><a href="/documentos/tipo:legislativo-1/subtipo:projeto-de-lei-do-poder-executivo-3">Projeto de Lei do Poder Executivo</a></li>
<li><a href="https://camara.exemplo.invalid/documentos/tipo:leis-2/subtipo:lei-ordinaria-4">Lei Ordinária</a></li>
<li><a href="/documentos/tipo:leis-2/subtipo:portaria-5">Portaria</a></li>
<li><a href="/documentos/tipo:admin-3/subtipo:oficio-6">Ofício</a></li>
<li><a href="/documentos/tipo:admin-3/subtipo:oficio-6">Ofício</a></li>
</ul></body></html>
"""


def lista(total, itens):
    corpo = "".join(f"""
<li class="list-item"><a href="{u}"><div class="list-link"><div class="row"><div class="col-md-9">
<span class="title-link"><strong>{t}</strong></span>
<span class="sub-title">Protocolo: 10, Data Protocolo: {d}, Situação: {s}, Processo: 1/2026</span>
Autor(res) : <span class="autores">{a}</span>
<p class="document-desc">{e}</p></div>
<div class="col-md-3"><a href="{u}" class="btn-more">Abrir</a></div></div></div></a></li>""" for u, t, d, s, a, e in itens)
    return f'<p class="filtered-new"><span>({total} registros encontrados.)</span></p><ul class="list list-documentos">{corpo}</ul>'


INDICACOES_2026 = lista(2, [
    ("/documento/indicacao-no-1-2026-101", "Indicação Nº 1/2026", "10/02/2026", "Protocolado", "Vereador Um",
     "Indica a poda de &#225;rvores na Pra&#231;a Exemplo."),
    ("/documento/indicacao-no-2-2026-102", "Indicação Nº 2/2026", "11/02/2026", "Aprovado", "Vereadora Dois, Autor Desconhecido",
     "Indica a  <strong>troca</strong> de lâmpadas.")])
PL_2026 = lista(1, [("/documento/projeto-de-lei-ordinaria-no-5-2026-103", "Projeto de Lei Ordinária Nº 5/2026", "12/02/2026",
                     "Aguardando pauta, em análise", "Poder Executivo", "Dispõe sobre algo.")])
LEIS_2026 = lista(1, [("/documento/lei-ordinaria-no-9-2026-104", "Lei Ordinária Nº 9/2026", "13/02/2026", "Publicada", "Mesa Diretora",
                       "Institui algo.")])
PORTARIAS_2026 = lista(1, [("/documento/portaria-007-2026-105", "007/2026", "14/02/2026", "Publicada", "Presidente", "Nomeia alguém.")])
VAZIA = '<p><span>(0 registros encontrados.)</span></p><ul class="list list-documentos"></ul>'

VEREADORES_HOME = '<a href="/vereadores/mandato:2025-2028-1/exercicio:1">Em exercício</a>'
VEREADORES = """
<div class="list-vereadores-header"><a href="/vereador/fora-da-lista-9" class="item-people"><span class="title">Cabeçalho</span></a></div>
<ul class="list list-vereadores">
<li class="list-item"><a href="/vereador/vereador-um-11 " class="list-link"><img src="https://midia.exemplo.invalid/a.jpg" alt="Vereador Um da Silva">
<strong class="vereador-nome">Vereador Um</strong><p class="vereador-desc"> AAA </p></a></li>
<li class="list-item"><a href="/vereador/vereadora-dois-12" class="list-link"><img src="x" alt="Vereadora Dois">
<strong class="vereador-nome">Vereadora Dois</strong><p class="vereador-desc">BBB</p></a></li>
</ul>"""


def comissoes(ano):
    return f"""<ul class="list list-comissao"><li class="list-item">
<a href="#c1" class="list-link"><span class="comissao-name"><strong>Comissão de Obras</strong></span>
<p class="comissao-desc"> Comissão Permanente </p></a>
<div class="comissao-detalhes hide" id="c1">
<ul class="comissao-membros"><p>Membros em exercicio no ano {ano}</p>
<li class="comissao-membros-item"><span class="comissao-membros-cargo"><strong> Presidente </strong></span>
<p class="comissao-membros-nome"><a href="/vereador/vereador-um-11">Vereador Um</a></p></li></ul>
<ul class="comissao-membros"><p>Membros que atuaram em algum momento no ano {ano}</p>
<li class="comissao-membros-item"><span class="comissao-membros-cargo"><strong>Membro</strong></span>
<p class="comissao-membros-nome"><a href="/vereador/vereadora-dois-12">*Vereadora Dois (De 01/02/{ano} até 31/12/{ano})</a></p></li></ul>
</div></li></ul>"""


def lista_sessoes(itens, extra=""):
    corpo = "".join(f'<li class="list-item"><a href="{u}" class="list-link"><strong>{t}</strong></a></li>' for u, t in itens)
    return f'<ul class="list list-sessoes">{corpo}</ul>{extra}'


SESSAO = """
<section class="wrap-title-page"><div class="title"><h1>1ª Reunião Ordinária</h1><p>10 de fevereiro de 2026 | Ordinária</p></div></section>
<section class="wrap-presencas"><div class="row">
<a href="/vereador/vereador-um-11" class="item-full-people green"><img alt="Vereador Um da Silva"><div class="text">
<span class="title">Vereador Um da Silva</span><span class="info"><span class="material-symbols-outlined google-icon">done</span> Presente </span></div></a>
<a href="/vereador/vereadora-dois-12" class="item-full-people"><div class="text"><span class="title">Vereadora Dois</span>
<span class="info"><span class="google-icon">person_off</span>Ausente</span></div></a></div></section>
<div id="pauta-sessao"><div class="into"><p><strong>Data: 10/02/2026 às 15:00:00</strong></p></div></div>
<section class="wrap-videos-sessao"><iframe src="//video.exemplo.invalid/embed/abc"></iframe></section>
<section id="materias-apresentacao-bloco"><div class="item-full-accordion"><button class="open-accordion"><span class="title">
Indicação Nº 1/2026</span><div class="author"><span>Vereador Um</span></div></button>
<div class="content-accordion"><p><strong>Ementa</strong><br>Indica a poda.</p>
<a href="/documento/indicacao-no-1-2026-101" class="btn-border">ir</a></div></div></section>
<section id="materias-discussao-bloco"><div class="item-full-accordion"><button class="open-accordion"><span class="title">
Projeto de Lei Ordinária Nº 5/2026 <span class="resultado-votacao green"> Aprovado </span></span>
<div class="author"><span>Poder Executivo</span></div></button>
<div class="content-accordion"><p><strong>Ementa</strong><br>Dispõe sobre algo.</p>
<a class="btn-more" href="#votos-1" data-ajax="https://camara.exemplo.invalid/sessao/documento/votacao/77">como votou</a>
<a href="/documento/projeto-de-lei-ordinaria-no-5-2026-103">ir</a></div></div></section>"""

VOTOS = """<div class="box-votos">
<div class="item-small-people green"><div class="text"><span class="title">Vereador Um</span>
<span class="info"><span class="google-icon">thumb_up</span> Favorável </span></div></div>
<div class="item-small-people"><div class="text"><span class="title">Vereadora Dois</span>
<span class="info"><span class="google-icon">x</span>Ausente</span></div></div></div>"""

PAGINAS = {
    "/vereadores": VEREADORES_HOME,
    "/vereadores/mandato:2025-2028-1/exercicio:1": VEREADORES,
    "/comissoes": comissoes(2026),
    "/comissoes/ano:2025": comissoes(2025),
    "/documentos": INDICE,
    "/sessoes/ano:2025": lista_sessoes([]),
    "/sessoes/ano:2026": lista_sessoes(
        [("/sessao/reuniao-ordinaria-300", "10/02/2026 - 1ª Reunião Ordinária"),
         ("/sessao/reuniao-da-comissao-de-obras-301", "11/02/2026 - Reunião da Comissão de Obras"),
         ("/sessao/reuniao-da-comissao-de-outra-302", "12/02/2026 - Reunião da Comissão de Outra Coisa"),
         ("/sessao/reuniao-futura-303", "20/12/2026 - 9ª Reunião Ordinária")]),
    "/sessao/reuniao-ordinaria-300": SESSAO,
    "/sessao/reuniao-da-comissao-de-obras-301": SESSAO.replace("1ª Reunião Ordinária", "Reunião da Comissão de Obras"),
    "/sessao/reuniao-futura-303": SESSAO.replace("10 de fevereiro de 2026", "20 de dezembro de 2026"),
    "/sessao/documento/votacao/77": VOTOS,
}


def lista_url(subtipo, tipo, ano, pagina=1):
    u = f"/documentos/tipo:{tipo}/subtipo:{subtipo}/ano:{ano}/ordem:{ORDEM}"
    return u + (f"/page:{pagina}" if pagina > 1 else "")


for _ano in (2025, 2026):
    for _tipo, _sub, _html in (("legislativo-1", "indicacao-1", INDICACOES_2026), ("legislativo-1", "projeto-de-lei-ordinaria-2", PL_2026),
                               ("legislativo-1", "projeto-de-lei-do-poder-executivo-3", VAZIA), ("leis-2", "lei-ordinaria-4", LEIS_2026),
                               ("leis-2", "portaria-5", PORTARIAS_2026)):
        PAGINAS[lista_url(_sub, _tipo, _ano)] = _html if _ano == 2026 else VAZIA


class Falso:
    """Cliente simulado: devolve as páginas de PAGINAS; falha se pedirem algo que não existe."""

    def __init__(self, paginas=None):
        self.paginas = paginas or PAGINAS
        self.pedidos = []

    def get(self, url):
        self.pedidos.append(url)
        chave = url[len(BASE):] if url.startswith(BASE) else url
        if chave not in self.paginas:
            raise sl.ColetaErro(f"página inesperada: {url}")
        return self.paginas[chave]


CFG = {"camara": {"url_base": BASE}, "data_coleta": "2026-06-01", "anos": [2025, 2026]}


class HtmlMinimoTeste(unittest.TestCase):
    def test_seletores_e_texto(self):
        raiz = sl.arvore('<div class="a b"><ul><li><a href="/x/1" class="k">Um <b>dois</b>t</a><li><a href="/y">Três</a></ul>'
                         '<span id="z">&#225;gua<br>fria</span><script>var x = "<a>";</script></div>')
        self.assertEqual([sl.texto(a) for a in sl.selecionar(raiz, "div.a ul > li > a")], ["Um doist", "Três"])
        self.assertEqual([a.get("href") for a in sl.selecionar(raiz, 'a[href^="/x"], #z')], ["/x/1", None])
        self.assertEqual(sl.texto(sl.um(raiz, "#z")), "água fria")
        self.assertIsNone(sl.um(raiz, "section"))
        self.assertEqual(len(sl.selecionar(raiz, "a")), 2)

    def test_datas(self):
        self.assertEqual(sl.data_br("Data Protocolo: 01/12/2026, Situação"), "2026-12-01")
        self.assertEqual(sl.data_extenso("9 de março de 2025 | Ordinária"), "2025-03-09")
        self.assertIsNone(sl.data_extenso("sem data"))


class TiposTeste(unittest.TestCase):
    def test_grupo_pelo_rotulo(self):
        for rotulo, esperado in [("Indicação", "indicacao"), ("Moção", "mocao"), ("Projeto de Lei Complementar", "projeto"),
                                 ("Projeto de Decreto Legislativo", "projeto"), ("Proposta de Emenda à Lei Orgânica", "projeto"),
                                 ("Lei Ordinária", "norma"), ("Decreto Legislativo", "norma"), ("Resolução", "norma"),
                                 ("Emenda à Lei Orgânica", "norma"), ("Requerimento", "outro"), ("Portaria", "outro"),
                                 ("Ofício Gabinete", None), ("Emenda", None)]:
            self.assertEqual(sl.grupo_do_tipo(rotulo), esperado, rotulo)

    def test_tipos_vem_do_indice_sem_repetir(self):
        tipos = sl.parse_tipos(INDICE)
        self.assertEqual([t["subtipo"] for t in tipos], ["indicacao-1", "projeto-de-lei-ordinaria-2", "projeto-de-lei-do-poder-executivo-3",
                                                         "lei-ordinaria-4", "portaria-5", "oficio-6"])
        self.assertEqual(tipos[3], {"tipo": "leis-2", "subtipo": "lei-ordinaria-4", "rotulo": "Lei Ordinária"})


class ParsersTeste(unittest.TestCase):
    def test_lista_de_documentos(self):
        self.assertEqual(sl.total_registros(INDICACOES_2026), 2)
        self.assertEqual(sl.total_registros("Nenhum registro encontrado"), 0)
        a, b = sl.parse_lista(INDICACOES_2026)
        self.assertEqual((a["titulo"], a["numero"], a["data_protocolo"], a["situacao"]), ("Indicação Nº 1/2026", 1, "2026-02-10", "Protocolado"))
        self.assertEqual(a["ementa"], "Indica a poda de árvores na Praça Exemplo.")
        self.assertEqual(a["url"], "/documento/indicacao-no-1-2026-101")
        self.assertEqual(b["autores_original"], "Vereadora Dois, Autor Desconhecido")
        self.assertEqual(b["ementa"], "Indica a troca de lâmpadas.")
        self.assertEqual(sl.parse_lista(PL_2026)[0]["situacao"], "Aguardando pauta, em análise")

    def test_vereadores_e_link_do_mandato(self):
        self.assertEqual(sl.link_do_mandato(VEREADORES_HOME), "/vereadores/mandato:2025-2028-1/exercicio:1")
        self.assertIsNone(sl.link_do_mandato("<a href='/outro'>x</a>"))
        v = sl.parse_vereadores(VEREADORES)
        self.assertEqual([(x["nome_parlamentar"], x["partido"], x["url"], x["nome_completo"]) for x in v],
                         [("Vereador Um", "AAA", "/vereador/vereador-um-11", "Vereador Um da Silva"),
                          ("Vereadora Dois", "BBB", "/vereador/vereadora-dois-12", "Vereadora Dois")])

    def test_comissoes(self):
        linhas = sl.parse_comissoes(comissoes(2025))
        self.assertEqual([(r["ano_referencia"], r["lista"], r["cargo"], r["membro"], r["inicio"], r["fim"]) for r in linhas],
                         [(2025, "em_exercicio", "Presidente", "Vereador Um", None, None),
                          (2025, "atuou_no_ano", "Membro", "Vereadora Dois", "2025-02-01", "2025-12-31")])
        self.assertEqual((linhas[0]["comissao"], linhas[0]["tipo_comissao"]), ("Comissão de Obras", "Comissão Permanente"))

    def test_lista_de_sessoes_e_paginas(self):
        itens, ultima = sl.parse_lista_sessoes(lista_sessoes([("/sessao/a-9", "05/03/2026 - Reunião")], '<a href="/sessoes/ano:2026/page:4">4</a>'))
        self.assertEqual((itens, ultima), ([{"data": "2026-03-05", "titulo": "Reunião", "url": "/sessao/a-9"}], 4))

    def test_sessao(self):
        s = sl.parse_sessao(SESSAO)
        self.assertEqual((s["titulo"], s["data"], s["tipo"], s["hora"]), ("1ª Reunião Ordinária", "2026-02-10", "Ordinária", "15:00"))
        self.assertEqual([(p["nome_completo"], p["situacao"], p["vereador_url"]) for p in s["presencas"]],
                         [("Vereador Um da Silva", "Presente", "/vereador/vereador-um-11"), ("Vereadora Dois", "Ausente", "/vereador/vereadora-dois-12")])
        self.assertEqual(s["video"], "https://video.exemplo.invalid/embed/abc")
        apresentacao, votacao = s["materias"]
        self.assertEqual((apresentacao["bloco"], apresentacao["titulo"], apresentacao["resultado"], apresentacao["ementa"]),
                         ("apresentacao", "Indicação Nº 1/2026", None, "Indica a poda."))
        self.assertIsNone(apresentacao["votacao_url"])
        self.assertEqual((votacao["bloco"], votacao["titulo"], votacao["resultado"], votacao["autoria_original"]),
                         ("discussao_votacao", "Projeto de Lei Ordinária Nº 5/2026", "Aprovado", "Poder Executivo"))
        self.assertEqual(votacao["votacao_url"], BASE + "/sessao/documento/votacao/77")
        self.assertEqual(votacao["documento_url"], "/documento/projeto-de-lei-ordinaria-no-5-2026-103")

    def test_votos_sao_o_que_a_pagina_publica(self):
        self.assertEqual(sl.parse_votos(VOTOS), [{"parlamentar": "Vereador Um", "voto": "Favorável"}, {"parlamentar": "Vereadora Dois", "voto": "Ausente"}])


class ColetaTeste(unittest.TestCase):
    def setUp(self):
        self.cli = Falso()
        self.col = sl.Coleta(self.cli, CFG, [2026], limite=100, limite_sessoes=100)
        self.s = self.col.tratar()

    def test_vereadores_sem_nome_completo(self):
        self.assertEqual(self.s["vereadores"], [{"id": "vereador-um-11", "nome_parlamentar": "Vereador Um", "partido": "AAA", "url": "/vereador/vereador-um-11"},
                                                {"id": "vereadora-dois-12", "nome_parlamentar": "Vereadora Dois", "partido": "BBB", "url": "/vereador/vereadora-dois-12"}])

    def test_proposicoes_grupo_origem_autores(self):
        p = {x["titulo"]: x for x in self.s["proposicoes"]}
        self.assertEqual(len(p), 5)
        ind = p["Indicação Nº 2/2026"]
        self.assertEqual((ind["grupo"], ind["subtipo"], ind["subtipo_rotulo"], ind["ano_listagem"], ind["origem"]),
                         ("indicacao", "indicacao-1", "Indicação", 2026, "Legislativo"))
        self.assertEqual([(a["categoria"], a["vereador_id"]) for a in ind["autores"]], [("vereador", "vereadora-dois-12"), ("outro", None)])
        self.assertEqual(p["Indicação Nº 1/2026"]["id"], 101)
        self.assertEqual(p["Projeto de Lei Ordinária Nº 5/2026"]["origem"], "Executivo")
        self.assertEqual(p["Projeto de Lei Ordinária Nº 5/2026"]["grupo"], "projeto")
        self.assertEqual(p["Lei Ordinária Nº 9/2026"]["grupo"], "norma")
        self.assertEqual(p["Lei Ordinária Nº 9/2026"]["autores"][0]["categoria"], "mesa_diretora")
        self.assertEqual((p["007/2026"]["grupo"], p["007/2026"]["numero"]), ("outro", 7))

    def test_materia_repetida_entre_paginas_e_gravada_uma_vez(self):
        def it(n):
            return (f"/documento/indicacao-no-{n}-2026-{100 + n}", f"Indicação Nº {n}/2026", "10/02/2026", "Protocolado", "Vereador Um", f"Ementa {n}.")
        paginas = dict(PAGINAS)
        url = lista_url("indicacao-1", "legislativo-1", 2026)
        paginas[url] = lista(4, [it(4), it(3)])
        paginas[url + "/page:2"] = lista(4, [it(3), it(2)])
        col = sl.Coleta(Falso(paginas), CFG, [2026], 100, 100)
        ids = [x["id"] for x in col.tratar()["proposicoes"] if x["grupo"] == "indicacao"]
        self.assertEqual(sorted(ids), sorted(set(ids)))

    def test_ofico_nao_e_coletado(self):
        self.assertFalse([u for u in self.cli.pedidos if "oficio" in u])

    def test_comissoes_so_dos_anos_pedidos_e_reaproveita_a_pagina_atual(self):
        self.assertEqual({r["ano_referencia"] for r in self.s["comissoes"]}, {2026})
        self.assertEqual(self.cli.pedidos.count(BASE + "/comissoes"), 1)
        self.assertNotIn(BASE + "/comissoes/ano:2025", self.cli.pedidos)
        membro = next(r for r in self.s["comissoes"] if r["lista"] == "em_exercicio")
        self.assertEqual((membro["membro"], membro["vereador_id"]), ("Vereador Um", "vereador-um-11"))

    def test_sessoes_comissao_futura_e_descartada(self):
        s = {x["id"]: x for x in self.s["sessoes"]}
        self.assertEqual(set(s), {300, 301, 303})
        self.assertEqual((s[300]["categoria"], s[300]["comissao"], s[300]["hora"], s[300]["futura_na_coleta"]), ("plenaria", None, "15:00", False))
        self.assertEqual((s[301]["categoria"], s[301]["comissao"]), ("comissao", "Comissão de Obras"))
        self.assertTrue(s[303]["futura_na_coleta"])
        self.assertTrue(any("descartada" in a for a in self.col.avisos))

    def test_presencas_pautas_e_votos(self):
        pres = [p for p in self.s["presencas"] if p["sessao_id"] == 300]
        self.assertEqual([(p["vereador_id"], p["situacao"]) for p in pres], [("vereador-um-11", "Presente"), ("vereadora-dois-12", "Ausente")])
        pautas = {(p["sessao_id"], p["bloco"]): p for p in self.s["pautas"]}
        votada = pautas[(300, "discussao_votacao")]
        self.assertEqual((votada["resultado"], votada["votacao_id"], votada["autor_categorias"], votada["ementa"]),
                         ("Aprovado", 77, "executivo", "Dispõe sobre algo."))
        self.assertIsNone(pautas[(300, "apresentacao")]["votacao_id"])
        self.assertEqual(pautas[(300, "apresentacao")]["autores_vereadores_ids"], "vereador-um-11")
        votos = [v for v in self.s["votos"] if v["sessao_id"] == 300]
        self.assertEqual([(v["vereador_id"], v["voto"], v["votacao_id"]) for v in votos],
                         [("vereador-um-11", "Favorável", 77), ("vereadora-dois-12", "Ausente", 77)])

    def test_votacao_fora_do_dominio_nao_e_coletada(self):
        paginas = dict(PAGINAS)
        paginas["/sessao/reuniao-ordinaria-300"] = SESSAO.replace(BASE + "/sessao", "https://outro.exemplo.invalid/sessao")
        col = sl.Coleta(Falso(paginas), CFG, [2026])
        s = col.tratar()
        self.assertFalse([v for v in s["votos"] if v["sessao_id"] == 300])
        self.assertTrue(any("fora do domínio" in a for a in col.avisos))


class CoberturaTeste(unittest.TestCase):
    def cobertura(self, anos, **limites):
        col = sl.Coleta(Falso(), CFG, anos, **limites)
        col.tratar()
        return col, col.cobertura()

    def test_completa_quando_todos_os_anos_e_nenhum_limite_atingido(self):
        _, c = self.cobertura([2025, 2026], limite=1000, limite_sessoes=1000)
        self.assertFalse(c["amostra"])
        self.assertEqual((c["anos_coletados"], c["limites"]), ([2025, 2026], {"materias": 1000, "sessoes": 1000}))

    def test_amostra_quando_anos_sao_subconjunto_do_config(self):
        self.assertTrue(self.cobertura([2026], limite=1000, limite_sessoes=1000)[1]["amostra"])

    def test_amostra_e_corte_quando_limite_de_proposicoes_e_atingido(self):
        col, c = self.cobertura([2026], limite=3, limite_sessoes=1000)
        self.assertTrue(c["amostra"])
        self.assertEqual(len(col.r_proposicoes), 3)

    def test_limite_de_sessoes_fica_com_as_mais_recentes(self):
        col, c = self.cobertura([2026], limite=1000, limite_sessoes=1)
        self.assertTrue(c["amostra"])
        self.assertEqual({s["id"] for s in col.r_sessoes if s["categoria"] == "plenaria"}, {300, 303})


class ClienteTeste(unittest.TestCase):
    def novo(self, pasta, respostas, **kw):
        self.urls, self.pausas = [], []

        def abrir(url):
            self.urls.append(url)
            return respostas.pop(0)
        return sl.Cliente(pasta, abrir=abrir, dormir=self.pausas.append, **kw)

    def test_cache_pelo_hash_da_url_e_sem_repetir_requisicao(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["<p>a</p>"])
            url = BASE + "/vereadores"
            self.assertEqual(c.get(url), "<p>a</p>")
            self.assertEqual(c.get(url), "<p>a</p>")
            self.assertEqual((len(self.urls), c.requisicoes, c.do_cache), (1, 1, 1))
            self.assertTrue(os.path.isfile(os.path.join(d, hashlib.sha1(url.encode()).hexdigest()[:16] + ".html")))

    def test_pausa_minima_de_dois_segundos(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["a", "b"])
            c.get(BASE + "/1")
            c.get(BASE + "/2")
            self.assertTrue(self.pausas and self.pausas[0] > 1.5)

    def test_teto_de_requisicoes(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["a", "b"], max_requisicoes=1)
            c.get(BASE + "/1")
            with self.assertRaises(sl.ColetaErro):
                c.get(BASE + "/2")

    def test_somente_cache_falha_sem_ir_a_rede(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["a"], somente_cache=True)
            with self.assertRaises(sl.ColetaErro) as e:
                c.get(BASE + "/1")
            self.assertIn("--somente-cache", str(e.exception))
            self.assertEqual(self.urls, [])

    def test_somente_cache_le_o_que_existe(self):
        with tempfile.TemporaryDirectory() as d:
            url = BASE + "/1"
            with open(os.path.join(d, hashlib.sha1(url.encode()).hexdigest()[:16] + ".html"), "w", encoding="utf-8") as f:
                f.write("<p>ok</p>")
            self.assertEqual(self.novo(d, [], somente_cache=True).get(url), "<p>ok</p>")


if __name__ == "__main__":
    unittest.main()
