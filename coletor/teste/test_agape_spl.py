import hashlib
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import agape_spl as sp  # noqa: E402

BASE = "https://camara.exemplo.invalid"
DDL = "ctl00$ContentPlaceHolder1$ddl_ItensExibidos"
PROXIMA = "ctl00$ContentPlaceHolder1$lbNext"
SESSOES_PROXIMA = "ctl00$ContentPlaceHolder1$lvSessoes_lbNext"


def formulario(corpo, estado="estado-1"):
    return (f'<html><body><form method="post" action="./x.aspx" id="formulario">'
            f'<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="{estado}" />'
            f'<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="validacao" />{corpo}</form></body></html>')


def cartao(perfil, autor, nome, partido):
    return f"""<div class='col-xl-2'><div class='kt-portlet custom-user-profile'><div class='kt-widget__head'>
<div class='dropdown-menu'><a class='dropdown-item' href='parlamentar.aspx?id={perfil}'>Perfil do Vereador</a>
<a class='dropdown-item' href='consulta-producao.aspx?autor={autor}'>Proposições Apresentadas</a>
<a class='dropdown-item' href='consulta-producao-mapa.aspx?autor={autor}'>Mapa</a></div>
<div class='kt-widget__content'><a href='parlamentar.aspx?id={perfil}' class='kt-widget__username pb-1'>
    {nome}
</a><span class='kt-widget__username pt-0'><small>({partido})</small></span></div></div></div></div>"""


def grupo_vereadores(legenda, cartoes):
    return f"<div class='custom-fieldset'><div class='custom-legend legend-pill'>{legenda}</div><div class='row'>{''.join(cartoes)}</div></div>"


VEREADORES = formulario(
    grupo_vereadores("ATIVO", [cartao(11, 101, "Vereador Um (Câmara Digital)", "AAA"), cartao(12, 102, "Vereadora Dois", "BBB")])
    + grupo_vereadores("INATIVO", [cartao(13, 103, "Vereador Fora", "CCC")]))


def cartao_tipo(n, rotulo, total, tipo, anos):
    links = "".join(f"<a href='consulta-producao.aspx?tipo={tipo}&ano_proposicao={a}' class='btn'>{a}</a>" for a in anos)
    links += f"<a href='consulta-producao.aspx?tipo={tipo}' class='btn'>TODOS OS ANOS</a>"
    return (f"<div class='card'><div class='card-header'><div class='card-title collapsed'>{rotulo} ({total}) <svg><g><path d='M1'></path></g></svg></div></div>"
            f"<div class='collapse'><div class='card-body'>{links}</div></div></div>")


TIPOS = formulario("<div id='accordion_especie'>"
                   + cartao_tipo(1, "Indicação", 3, 116, [2026, 2025])
                   + cartao_tipo(2, "Projeto de Lei", 1, 103, [2026])
                   + cartao_tipo(3, "Ofício", 9, 190, [2026])
                   + cartao_tipo(4, "Moção de Aplausos", 0, 135, [])
                   + "</div>")


def item(id_, titulo, ementa, data, situacao, autores):
    links = ", ".join(f"<a href='consulta-producao.aspx?autor={a}' target='_blank'>{n}</a>" for a, n in autores)
    return f"""<div class="kt-widget5__item d-block d-md-flex"><div class="kt-widget5__content"><div class="kt-widget5__section">
<a href="processo.aspx?id={id_}&autor=101" class="kt-widget5__title">
    {titulo}
</a><br />
<a href="processo.aspx?id={id_}&autor=101" class="kt-widget5__desc">
    {ementa}
</a>
<div class="kt-widget5__info"><span>Processo N°:</span><a href="processo.aspx?id={id_}" class="kt-font-info">1/2026</a>
<span class="ml-3">Protocolo N°:</span><a class="kt-font-info">5</a><span class="ml-3">ID:</span><span class="kt-font-info">{id_}</span>
<span class="ml-3">Data:</span><span class="kt-font-info">{data} 11:06:57</span>
<span class="ml-3">Situação:</span><span class="kt-font-info">{situacao}</span>
<span class="ml-3">Atividade Atual:</span><span class="kt-font-info">Emitir parecer</span></div>
<div class="kt-widget5__info"><span>Autor(es) da Proposição:</span><span class="kt-font-info">{links}</span></div>
</div></div></div>"""


def producao(total, itens, proxima=False, tamanho="10"):
    proxima_html = (f'<a id="ContentPlaceHolder1_lbNext" class="btn" href="javascript:__doPostBack(&#39;{PROXIMA}&#39;,&#39;&#39;)">Próxima</a>'
                    if proxima else '<a id="ContentPlaceHolder1_lbNext" class="aspNetDisabled btn">Próxima</a>')
    marca = 'selected="selected" '
    opcoes = "".join(f'<option {marca if o == tamanho else ""}value="{o}">{o}</option>' for o in ("10", "50", "100"))
    return formulario(f'<div id="ContentPlaceHolder1_contagem">Localizada(s) <strong>{total}</strong> proposição(ões) para sua busca</div>'
                      f'<div class="kt-widget5">{"".join(itens)}</div>{proxima_html}'
                      f'<select name="{DDL}" id="ContentPlaceHolder1_ddl_ItensExibidos">{opcoes}</select>')


IND_1 = item(501, "Indicação n° 1.001/2026", "Indica a poda de &#225;rvores.", "10/02/2026", "Tramitando", [(101, "Vereador Um (Câmara Digital)")])
IND_2 = item(502, "Indicação n° 1002/2026", "Indica a troca de lâmpadas.", "11/02/2026", "Aprovada",
             [(102, "Vereadora Dois"), (999, "Autor Desconhecido")])
IND_3 = item(503, "Indicação n° 1003/2026", "Indica a limpeza do canal.", "12/02/2026", "Tramitando", [(101, "Vereador Um")])
PL_1 = item(601, "Projeto de Lei n° 5/2026", "Dispõe sobre algo.", "13/02/2026", "Tramitando", [(998, "Executivo Municipal (Câmara Digital)")])

URL_IND = f"{BASE}/consulta-producao.aspx?tipo=116&ano_proposicao=2026"
URL_PL = f"{BASE}/consulta-producao.aspx?tipo=103&ano_proposicao=2026"


def linha_sessao(titulo, data, hora, links, descricao=""):
    return f"""<tr><td><div class="col-xs-12 col-sm-4 ajustar_fonte"><strong>
    {titulo}
    </strong><div><strong>{'Descrição: ' if descricao else ''}</strong><span>{descricao}</span></div></div>
<div class="col-xs-12 col-sm-6 ajustar_fonte">{links}</div>
<div class="col-xs-12 col-sm-2 ajustar_fonte"><strong>Data: </strong>{data}<br /><strong>Horário</strong>{hora}<br /></div></td></tr>"""


def leitura_link(sid, tip, rotulo):
    return f"<p><a href='sessao-leitura.aspx?id={sid}&tip={tip}' class='c'>{rotulo}</a></p>"


def pdf_link(sid, rotulo):
    return f"<p><a target='_blank' href='{BASE}/Arquivo/Documents/SES/{sid}/sessao_{sid}_abc.pdf?identificador=1' class='c'>{rotulo}</a></p>"


def sessoes(linhas, paginas=1, proxima=False):
    nav = (f'<a id="ContentPlaceHolder1_lvSessoes_lbNext" href="javascript:__doPostBack(&#39;{SESSOES_PROXIMA}&#39;,&#39;&#39;)">Próxima</a>'
           if proxima else '<a id="ContentPlaceHolder1_lvSessoes_lbNext" class="aspNetDisabled">Próxima</a>')
    return formulario(f'<table id="tabela">{"".join(linhas)}</table>{nav}'
                      f'<input type="hidden" name="ctl00$ContentPlaceHolder1$lvSessoes_TotalPages" id="ContentPlaceHolder1_lvSessoes_TotalPages" value="{paginas}" />'
                      f'<input type="hidden" name="ctl00$ContentPlaceHolder1$lvSessoes_CurrentPage" id="ContentPlaceHolder1_lvSessoes_CurrentPage" value="0" />'
                      f'<select name="ctl00$ContentPlaceHolder1$ddl_tipo_sessao"><option selected="selected" value="">Todos</option><option value="1">Ordinária</option></select>')


def materia(ordem, titulo, pid, autores, ementa, acao):
    links = "".join(f"<a href='consulta-producao.aspx?autor={a}'>{n}</a>" for a, n in autores)
    return f"""<tr><td><div class="col-xs-12 col-sm-4 ajustar_fonte"><strong>Ordem:</strong>
 {ordem}&nbsp; <a href="processo.aspx?id={pid}" style="color: black"><strong>
 {titulo}
 </strong></a></div>
<div class="col-xs-12 col-sm-4 ajustar_fonte"><strong>Autor:</strong> <span>{links}</span></div>
<div class="col-xs-12 p-top-6 ajustar_fonte"><a href="{BASE}/processo.aspx?id={pid}">
   {ementa}
 </a><br /></div>
<div class="col-xs-12 col-sm-4 ajustar_fonte"><strong>Fase: </strong> 2. Leitura</div>
<div class="col-xs-12 col-sm-4 ajustar_fonte"><strong>Ação: </strong>
 {acao}
</div></td></tr>"""


def leitura(linhas, paginas=1):
    return formulario(f'<table id="ContentPlaceHolder1_grv_sessoes_proposicoes">{"".join(linhas)}</table>'
                      f'<input type="hidden" name="ctl00$ContentPlaceHolder1$grv_sessoes_proposicoes_TotalPages" id="x_TotalPages" value="{paginas}" />')


SESSAO_FUTURA = linha_sessao("Ordinária N° 9", "10/06/2026", "09:00", pdf_link(40, "Pauta da Sessão"))
SESSAO_3 = linha_sessao("Ordinária N° 8", "20/05/2026", "09:00",
                        leitura_link(30, 1, "Pequeno Expediente") + leitura_link(30, 3, "Ordem do dia") + pdf_link(30, "Ata da Sessão"))
SESSAO_2 = linha_sessao("Extraordinária N° 2", "10/05/2026", "14:00", leitura_link(20, 1, "Pequeno Expediente"))
SESSAO_1 = linha_sessao("Audiência Pública N° 001", "01/04/2026", "16:26", pdf_link(10, "Ata da Sessão"), "Tema X")
URL_SESSOES = f"{BASE}/sessoes.aspx?dt_ini=01-01-2026&dt_fim=31-12-2026"

LEITURA_30_1 = leitura([materia(1, "Projeto de Lei N° 5 /2026", 601, [(998, "Executivo Municipal (Câmara Digital)")], "Dispõe sobre algo.", "Lido em Plenário")])
LEITURA_30_3 = leitura([materia(1, "Indicação N° 1001 /2026", 501, [(101, "Vereador Um (Câmara Digital)")], "Indica a poda de árvores.", "Lida e Aprovada"),
                        materia(2, "Indicação N° 1002 /2026", 502, [(102, "Vereadora Dois"), (999, "Autor Desconhecido")], "Indica a troca.", "Lida e Aprovada")],
                       paginas=3)
LEITURA_20_1 = leitura([materia(1, "Indicação N° 1003 /2026", 503, [(101, "Vereador Um")], "Indica a limpeza.", "Lido em Plenário")])


class Falso:
    """Cliente simulado: GET por URL, POST por (URL, controle do postback, tamanho da página)."""

    def __init__(self, paginas, posts=None):
        self.paginas = paginas
        self.posts = posts or {}
        self.pedidos = []
        self.enviados = []

    def get(self, url):
        self.pedidos.append(("GET", url))
        if url not in self.paginas:
            raise sp.ColetaErro(f"página inesperada: {url}")
        return self.paginas[url]

    def post(self, url, dados, pagina=None):
        self.pedidos.append(("POST", url))
        self.enviados.append(dados)
        chave = (url, dados["__EVENTTARGET"], dados.get(DDL))
        if chave not in self.posts:
            raise sp.ColetaErro(f"postback inesperado: {chave}")
        return self.posts[chave]


def paginas_base():
    p = {f"{BASE}/parlamentares.aspx": VEREADORES, f"{BASE}/consulta-tipo.aspx": TIPOS,
         URL_IND: producao(3, [IND_1, IND_2]), URL_PL: producao(1, [PL_1]),
         f"{BASE}/consulta-producao.aspx?tipo=116&ano_proposicao=2025": producao(0, []),
         URL_SESSOES: sessoes([SESSAO_FUTURA, SESSAO_3], paginas=2, proxima=True),
         f"{BASE}/sessao-leitura.aspx?id=30&tip=1": LEITURA_30_1, f"{BASE}/sessao-leitura.aspx?id=30&tip=3": LEITURA_30_3,
         f"{BASE}/sessao-leitura.aspx?id=20&tip=1": LEITURA_20_1}
    posts = {(URL_IND, DDL, "50"): producao(3, [IND_1, IND_2], proxima=True, tamanho="50"),
             (URL_IND, PROXIMA, "50"): producao(3, [IND_3], tamanho="50"),
             (URL_SESSOES, SESSOES_PROXIMA, None): sessoes([SESSAO_2, SESSAO_1], paginas=2)}
    return p, posts


CFG = {"camara": {"url_base": BASE}, "data_coleta": "2026-06-01", "anos": [2026]}


def coleta(limite=100, limite_sessoes=100, anos=None):
    p, posts = paginas_base()
    cli = Falso(p, posts)
    col = sp.Coleta(cli, CFG, anos or [2026], limite=limite, limite_sessoes=limite_sessoes)
    return cli, col, col.tratar()


class FormularioTeste(unittest.TestCase):
    def test_campos_do_navegador_sem_botoes(self):
        html = formulario('<input type="text" name="t" value="x" /><input type="submit" name="b" value="Ok" />'
                          '<select name="s"><option value="1">a</option><option selected="selected" value="2">b</option></select>'
                          '<select name="u"><option value="7">z</option></select><input type="checkbox" name="c" value="1" />')
        self.assertEqual(sp.campos_do_formulario(html), {"__VIEWSTATE": "estado-1", "__EVENTVALIDATION": "validacao", "t": "x", "s": "2", "u": "7"})

    def test_alvo_do_postback_e_link_inativo(self):
        self.assertEqual(sp.alvo_do_postback(producao(5, [], proxima=True), "a[id$=lbNext]"), PROXIMA)
        self.assertIsNone(sp.alvo_do_postback(producao(5, [], proxima=False), "a[id$=lbNext]"))

    def test_postback_leva_o_estado_da_pagina(self):
        dados = sp.postback(producao(5, [], tamanho="50"), PROXIMA)
        self.assertEqual((dados["__VIEWSTATE"], dados["__EVENTTARGET"], dados[DDL]), ("estado-1", PROXIMA, "50"))


class ParsersTeste(unittest.TestCase):
    def test_vereadores_so_do_grupo_ativo(self):
        v = sp.parse_vereadores(VEREADORES)
        self.assertEqual([(x["nome_parlamentar"], x["partido"], x["url"], x["autor_id"]) for x in v],
                         [("Vereador Um", "AAA", "parlamentar.aspx?id=11", "101"), ("Vereadora Dois", "BBB", "parlamentar.aspx?id=12", "102")])

    def test_tipos_com_anos_e_sem_contagem_no_rotulo(self):
        t = sp.parse_tipos(TIPOS)
        self.assertEqual([(x["tipo"], x["rotulo"], x["anos"]) for x in t],
                         [("116", "Indicação", [2026, 2025]), ("103", "Projeto de Lei", [2026]), ("190", "Ofício", [2026])])

    def test_lista_de_proposicoes(self):
        html = producao(3, [IND_1, IND_2])
        self.assertEqual(sp.total_registros(html), 3)
        a, b = sp.parse_lista(html)
        self.assertEqual((a["id"], a["titulo"], a["numero"], a["ano"], a["data_protocolo"], a["situacao"]),
                         (501, "Indicação n° 1.001/2026", 1001, 2026, "2026-02-10", "Tramitando"))
        self.assertEqual(a["ementa"], "Indica a poda de árvores.")
        self.assertEqual(b["autores"], [{"nome": "Vereadora Dois", "autor_id": "102"}, {"nome": "Autor Desconhecido", "autor_id": "999"}])

    def test_lista_de_sessoes(self):
        s = sp.parse_lista_sessoes(sessoes([SESSAO_3, SESSAO_1], paginas=4))
        self.assertEqual(sp.total_paginas(sessoes([], paginas=4)), 4)
        self.assertEqual((s[0]["id"], s[0]["titulo"], s[0]["tipo"], s[0]["data"], s[0]["hora"]), (30, "Ordinária N° 8", "Ordinária", "2026-05-20", "09:00"))
        self.assertEqual([(x["rotulo"], x["url"]) for x in s[0]["leituras"]],
                         [("Pequeno Expediente", "sessao-leitura.aspx?id=30&tip=1"), ("Ordem do dia", "sessao-leitura.aspx?id=30&tip=3")])
        self.assertEqual((s[1]["id"], s[1]["tipo"], s[1]["leituras"]), (10, "Audiência Pública", []))

    def test_leitura_da_sessao(self):
        m = sp.parse_leitura(LEITURA_30_3)
        self.assertEqual(len(m), 2)
        self.assertEqual((m[1]["ordem"], m[1]["titulo"], m[1]["url"], m[1]["ementa"], m[1]["resultado"]),
                         (2, "Indicação N° 1002 /2026", "processo.aspx?id=502", "Indica a troca.", "Lida e Aprovada"))
        self.assertEqual([a["autor_id"] for a in m[1]["autores"]], ["102", "999"])


class ColetaTeste(unittest.TestCase):
    def test_vereadores_ids_e_urls(self):
        _, _, s = coleta()
        self.assertEqual(s["vereadores"], [{"id": "vereador-um", "nome_parlamentar": "Vereador Um", "partido": "AAA", "url": f"{BASE}/parlamentar.aspx?id=11"},
                                           {"id": "vereadora-dois", "nome_parlamentar": "Vereadora Dois", "partido": "BBB", "url": f"{BASE}/parlamentar.aspx?id=12"}])

    def test_proposicoes_autores_origem_e_paginacao(self):
        cli, _, s = coleta()
        p = {x["id"]: x for x in s["proposicoes"]}
        self.assertEqual(sorted(p), [501, 502, 503, 601])
        self.assertEqual(p[502]["autores"], [{"original": "Vereadora Dois", "categoria": "vereador", "vereador_id": "vereadora-dois"},
                                             {"original": "Autor Desconhecido", "categoria": "outro", "vereador_id": None}])
        self.assertEqual(p[501]["autores"][0]["vereador_id"], "vereador-um")
        self.assertEqual((p[501]["grupo"], p[501]["subtipo"], p[501]["subtipo_rotulo"], p[501]["ano_listagem"], p[501]["origem"]),
                         ("indicacao", "116", "Indicação", 2026, "Legislativo"))
        self.assertEqual((p[601]["grupo"], p[601]["origem"], p[601]["autores"][0]["categoria"]), ("projeto", "Executivo", "executivo"))
        self.assertEqual(p[501]["url"], f"{BASE}/processo.aspx?id=501")
        self.assertEqual(p[501]["ementa"], "Indica a poda de árvores.")
        self.assertEqual([c for c in cli.pedidos if c[0] == "POST" and "tipo=116" in c[1]], [("POST", URL_IND)] * 2)
        self.assertEqual({e[DDL] for e in cli.enviados if DDL in e}, {"50"})

    def test_tipo_sem_grupo_ou_sem_o_ano_nao_e_pedido(self):
        cli, _, _ = coleta()
        urls = [u for _, u in cli.pedidos]
        self.assertFalse([u for u in urls if "tipo=190" in u or "tipo=135" in u or "ano_proposicao=2025" in u])

    def test_limite_divide_entre_os_tipos(self):
        cli, col, s = coleta(limite=2)
        self.assertEqual(sorted(x["id"] for x in s["proposicoes"]), [501, 601])
        self.assertFalse([c for c in cli.pedidos if c[0] == "POST" and "tipo=116" in c[1]])
        self.assertIn("materias", col.atingiu)

    def test_sessoes_pautas_e_blocos(self):
        _, _, s = coleta()
        self.assertEqual([(x["id"], x["data"], x["tipo"], x["categoria"], x["futura_na_coleta"]) for x in s["sessoes"]],
                         [(10, "2026-04-01", "Audiência Pública", "plenaria", False), (20, "2026-05-10", "Extraordinária", "plenaria", False),
                          (30, "2026-05-20", "Ordinária", "plenaria", False), (40, "2026-06-10", "Ordinária", "plenaria", True)])
        self.assertEqual(s["sessoes"][2]["url"], f"{BASE}/sessao-leitura.aspx?id=30&tip=1")
        self.assertEqual(s["sessoes"][0]["url"].startswith(f"{BASE}/Arquivo/Documents/SES/10/"), True)
        self.assertEqual([(x["sessao_id"], x["bloco"], x["ordem"]) for x in s["pautas"]],
                         [(20, "apresentacao", 1), (30, "apresentacao", 1), (30, "discussao_votacao", 1), (30, "discussao_votacao", 2)])
        d = s["pautas"][3]
        self.assertEqual((d["materia"], d["resultado"], d["autoria_original"], d["autores_vereadores_ids"], d["autor_categorias"], d["votacao_id"]),
                         ("Indicação N° 1002 /2026", "Lida e Aprovada", "Vereadora Dois, Autor Desconhecido", "vereadora-dois", "outro;vereador", None))
        self.assertEqual(d["documento_url"], f"{BASE}/processo.aspx?id=502")

    def test_nao_deduz_o_que_a_plataforma_nao_publica(self):
        _, col, s = coleta()
        self.assertEqual((s["presencas"], s["comissoes"], "votos" in s), ([], [], False))
        self.assertTrue([a for a in col.avisos if "presença" in a])

    def test_pauta_com_varias_paginas_avisa_que_leu_so_a_primeira(self):
        _, col, _ = coleta()
        self.assertTrue([a for a in col.avisos if "sessão 30" in a and "3 páginas" in a])

    def test_limite_de_sessoes_para_na_primeira_pagina_e_marca_amostra(self):
        cli, col, s = coleta(limite_sessoes=1)
        self.assertEqual([x["id"] for x in s["sessoes"]], [30, 40])
        self.assertFalse([c for c in cli.pedidos if c[0] == "POST" and c[1] == URL_SESSOES])
        self.assertIn("sessoes", col.atingiu)
        self.assertTrue(col.cobertura()["amostra"])


class PaginacaoRepetidaTeste(unittest.TestCase):
    def test_pagina_repetida_pelo_site_nao_duplica_proposicoes(self):
        p, posts = paginas_base()
        posts[(URL_IND, PROXIMA, "50")] = producao(3, [IND_2, IND_3], tamanho="50")
        cli = Falso(p, posts)
        col = sp.Coleta(cli, CFG, [2026], limite=100)
        ids = [x["id"] for x in col.tratar()["proposicoes"] if x["subtipo"] == "116"]
        self.assertEqual(len(ids), len(set(ids)))


class CoberturaTeste(unittest.TestCase):
    def test_completa_quando_nada_foi_cortado(self):
        _, col, _ = coleta()
        self.assertEqual(col.cobertura(), {"anos_coletados": [2026], "amostra": False, "limites": {"materias": 100, "sessoes": 100}})

    def test_amostra_quando_anos_sao_subconjunto_do_config(self):
        p, posts = paginas_base()
        cfg = {**CFG, "anos": [2025, 2026]}
        col = sp.Coleta(Falso(p, posts), cfg, [2026], limite=100, limite_sessoes=100)
        col.tratar()
        self.assertTrue(col.cobertura()["amostra"])


class ClienteTeste(unittest.TestCase):
    def novo(self, pasta, respostas, **kw):
        self.chamadas, self.pausas = [], []

        def abrir(url, dados=None):
            self.chamadas.append((url, dados))
            return respostas.pop(0)
        return sp.Cliente(pasta, abrir=abrir, dormir=self.pausas.append, **kw)

    def test_cache_do_get_pelo_hash_da_url(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [formulario("a")])
            url = BASE + "/parlamentares.aspx"
            self.assertEqual(c.get(url), c.get(url))
            self.assertEqual((len(self.chamadas), c.requisicoes, c.do_cache), (1, 1, 1))
            self.assertTrue(os.path.isfile(os.path.join(d, hashlib.sha1(url.encode()).hexdigest()[:16] + ".html")))

    def test_cache_do_post_ignora_o_estado_do_formulario(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [formulario("a")])
            url = BASE + "/consulta-producao.aspx?tipo=1&ano_proposicao=2026"
            c.post(url, {"__VIEWSTATE": "um", "__EVENTTARGET": PROXIMA, DDL: "50"})
            c.post(url, {"__VIEWSTATE": "outro", "__EVENTTARGET": PROXIMA, DDL: "50"})
            c2 = self.novo(d, [formulario("b")])
            c2.post(url, {"__VIEWSTATE": "um", "__EVENTTARGET": PROXIMA, DDL: "100"})
            self.assertEqual((c.requisicoes, c.do_cache, c2.requisicoes), (1, 1, 1))
            self.assertEqual(self.chamadas[0][1][DDL], "100")

    def test_cache_do_post_distingue_a_pagina_pedida(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [formulario("a"), formulario("b")])
            url = BASE + "/consulta-producao.aspx?tipo=1&ano_proposicao=2026"
            dados = {"__VIEWSTATE": "mesmo", "__EVENTTARGET": PROXIMA, DDL: "50"}
            segunda = c.post(url, dados, pagina=2)
            terceira = c.post(url, dados, pagina=3)
            self.assertNotEqual(segunda, terceira)
            self.assertEqual((c.requisicoes, c.do_cache), (2, 0))

    def test_pausa_minima_de_dois_segundos(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [formulario("a"), formulario("b")])
            c.get(BASE + "/1")
            c.post(BASE + "/2", {"__EVENTTARGET": "x"})
            self.assertTrue(self.pausas and self.pausas[0] > 1.5)

    def test_teto_de_requisicoes(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [formulario("a"), formulario("b")], max_requisicoes=1)
            c.get(BASE + "/1")
            with self.assertRaises(sp.ColetaErro):
                c.get(BASE + "/2")

    def test_resposta_sem_formulario_da_plataforma_interrompe_e_nao_entra_no_cache(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["<html>Verifique que voce e humano</html>"])
            with self.assertRaises(sp.ColetaErro) as e:
                c.get(BASE + "/1")
            self.assertIn("anti-robô", str(e.exception))
            self.assertEqual(os.listdir(d), [])

    def test_somente_cache_falha_sem_ir_a_rede(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [formulario("a")], somente_cache=True)
            with self.assertRaises(sp.ColetaErro) as e:
                c.post(BASE + "/1", {"__EVENTTARGET": "x"})
            self.assertIn("--somente-cache", str(e.exception))
            self.assertEqual(self.chamadas, [])


if __name__ == "__main__":
    unittest.main()
