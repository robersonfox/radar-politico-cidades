import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.dont_write_bytecode = True
import descobrir as d

MUNICIPIOS = json.dumps([
    {"id": 9900001, "nome": "Cidade Exemplo"},
    {"id": 9900002, "nome": "São José do Exemplo"},
    {"id": 9900003, "nome": "Vila Exemplar"},
])
HTML_CAMARA = "<html><head><title>Câmara Municipal de Cidade Exemplo</title></head><body>Bem-vindo</body></html>"
HTML_SL = HTML_CAMARA.replace("Bem-vindo", '<img src="https://camara-exemplo.ad.sistemalegislativo.com.br/slir/w65/foto.jpg">')
HTML_SUAP = HTML_CAMARA.replace("Bem-vindo", '<a href="https://suap.cidadeexemplo.xx.leg.br/camara/consulta_publica/">Consulta de processos</a>')
HTML_RAILS = HTML_CAMARA.replace("Bem-vindo", '<a href="/sessoes_plenarias">Sessões</a><a href="https://votacoes.cidadeexemplo.xx.leg.br">Votações</a>')
HTML_EXPORTACAO = HTML_CAMARA.replace("Bem-vindo", '<a href="https://cidadeexemplo.mg.leg.br/legislacao/projetos-de-lei">PL</a>'
                                      '<a href="https://cidadeexemplo.mg.leg.br/legislativo/sessoes/pautas">Pautas</a>')
HTML_SAGL_LINK = HTML_CAMARA.replace("Bem-vindo", '<a href="https://e-processo.cidadeexemplo.xx.leg.br?iframe=0">Processo legislativo</a>')
HTML_SAGL_PORTAL = HTML_CAMARA.replace("Bem-vindo", '<div id="sagl-header-root" data-portal-url="https://x.invalid"></div>')
API_SAGL = (200, "u", json.dumps({"op": "init", "grupos": {"titulares": []}}), "application/json")
HTML_SPLEGIS = HTML_CAMARA.replace("Bem-vindo", '<a href="https://splegisconsulta.cidadeexemplo.invalid/">Consulta</a>')
HTML_SAPL = HTML_CAMARA.replace("Bem-vindo", '<a href="https://sapl.cidadeexemplo.xx.leg.br/">Processo legislativo</a>')


class Falso(d.Cliente):
    """Cliente com respostas simuladas; registra as URLs pedidas."""

    def __init__(self, respostas):
        super().__init__(pausa=0)
        self.respostas, self.pedidos = respostas, []

    def buscar(self, url):
        self.pedidos.append(url)
        r = self.respostas.get(url)
        if r is None:
            raise OSError("sem rota")
        return r


class Entrada(unittest.TestCase):
    def test_formas(self):
        self.assertEqual(d.interpretar_entrada("cidade exemplo mg"), ("cidade exemplo", "MG"))
        self.assertEqual(d.interpretar_entrada("Cidade Exemplo/mg"), ("Cidade Exemplo", "MG"))

    def test_uf_invalida(self):
        with self.assertRaises(d.DescobrirErro):
            d.interpretar_entrada("Cidade Exemplo XX")
        with self.assertRaises(d.DescobrirErro):
            d.interpretar_entrada("Cidade")


class Municipio(unittest.TestCase):
    def cliente(self):
        return Falso({d.IBGE_URL.format(uf="MG"): (200, "u", MUNICIPIOS, "application/json")})

    def test_sem_acento_e_caixa(self):
        m = d.resolver_municipio(self.cliente(), "SAO JOSE DO EXEMPLO", "MG")
        self.assertEqual(m, {"codigo": "9900002", "nome": "São José do Exemplo"})

    def test_parecido_lista_e_para(self):
        with self.assertRaises(d.DescobrirErro) as e:
            d.resolver_municipio(self.cliente(), "Vila Exemplo", "MG")
        self.assertIn("Vila Exemplar", str(e.exception))

    def test_inexistente(self):
        with self.assertRaises(d.DescobrirErro):
            d.resolver_municipio(self.cliente(), "Zzzz", "MG")

    def test_ambiguo(self):
        dup = json.dumps([{"id": 1, "nome": "Cidade Exemplo"}, {"id": 2, "nome": "Cidade  Exemplo"}])
        c = Falso({d.IBGE_URL.format(uf="MG"): (200, "u", dup, "")})
        with self.assertRaises(d.DescobrirErro) as e:
            d.resolver_municipio(c, "Cidade Exemplo", "MG")
        self.assertIn("ambíguo", str(e.exception))


class Candidatos(unittest.TestCase):
    def test_padroes(self):
        c = d.gerar_candidatos("São José do Exemplo", "MG")
        self.assertIn("https://saojosedoexemplo.mg.leg.br/", c)
        self.assertIn("https://www.saojosedoexemplo.mg.leg.br/", c)
        self.assertIn("https://camarasaojosedoexemplo.mg.gov.br/", c)
        self.assertIn("https://sapl.saojosedoexemplo.mg.leg.br/", c)


class Verificacao(unittest.TestCase):
    def test_aceita(self):
        self.assertTrue(d.verificar_site(HTML_CAMARA, "Cidade Exemplo"))

    def test_descarta_outro_municipio_e_pagina_qualquer(self):
        self.assertFalse(d.verificar_site(HTML_CAMARA, "Vila Exemplar"))
        self.assertFalse(d.verificar_site("<title>Loja</title>Cidade Exemplo", "Cidade Exemplo"))


class Fluxo(unittest.TestCase):
    def respostas(self, html, api=None):
        r = {d.IBGE_URL.format(uf="XX".replace("XX", "MG")): (200, "u", MUNICIPIOS, "")}
        r["https://cidadeexemplo.mg.leg.br/"] = (200, "https://cidadeexemplo.mg.leg.br/", html, "text/html")
        if api is not None:
            r["https://sapl.cidadeexemplo.xx.leg.br/api/parlamentares/legislatura/?format=json"] = api
            r["https://cidadeexemplo.mg.leg.br/api/parlamentares/legislatura/?format=json"] = api
        return r

    def test_sapl_identificado(self):
        api = (200, "u", json.dumps({"count": 0, "results": []}), "application/json")
        c = Falso(self.respostas(HTML_SAPL, api))
        res = d.descobrir(c, "Cidade Exemplo/MG")
        self.assertEqual(res["municipio"]["codigo"], "9900001")
        site = res["sites"][0]
        self.assertEqual(site["plataforma"], "SAPL")
        self.assertEqual(site["sapl_url"], "https://sapl.cidadeexemplo.xx.leg.br")
        bloco = d.bloco_config(res, site)
        self.assertEqual(bloco["camara"]["url_base"], "https://cidadeexemplo.mg.leg.br")
        self.assertEqual(bloco["camara"]["plataforma"], "sapl")
        self.assertEqual(bloco["cidade"], {"nome": "Cidade Exemplo", "uf": "MG"})
        self.assertIn("CONFIRME", d.relatorio(res))

    def test_sistema_legislativo_identificado_por_link_ou_imagem(self):
        for html in (HTML_SL, HTML_CAMARA.replace("Bem-vindo", '<a href="https://exemplo.sistemalegislativo.com.br/x">x</a>')):
            res = d.descobrir(Falso(self.respostas(html)), "Cidade Exemplo/MG")
            site = res["sites"][0]
            self.assertEqual(site["plataforma"], "Sistema Legislativo")
            bloco = d.bloco_config(res, site)
            self.assertEqual(bloco["camara"], {"url_base": "https://cidadeexemplo.mg.leg.br", "plataforma": "sistema_legislativo"})
            texto = d.relatorio(res)
            self.assertIn("plataforma: Sistema Legislativo", texto)
            self.assertNotIn("sem conector", texto)

    def test_exportacao_json_identificada_pelos_dois_enderecos_da_plataforma(self):
        res = d.descobrir(Falso(self.respostas(HTML_EXPORTACAO)), "Cidade Exemplo/MG")
        site = res["sites"][0]
        self.assertEqual(site["plataforma"], "Exportação JSON")
        self.assertEqual(d.bloco_config(res, site)["camara"], {"url_base": "https://cidadeexemplo.mg.leg.br", "plataforma": "exportacao_json"})
        self.assertIn("plataforma: Exportação JSON", d.relatorio(res))
        so_um = HTML_CAMARA.replace("Bem-vindo", '<a href="/legislacao/projetos-de-lei">PL</a>')
        res = d.descobrir(Falso(self.respostas(so_um)), "Cidade Exemplo/MG")
        self.assertEqual(res["sites"][0]["plataforma"], "desconhecida")

    def test_agape_spl_identificado_pelo_credito_ou_pelos_links_de_consulta(self):
        sinais = ('<a href="https://agapeconsultoria.com.br"><img src="https://agapeconsultoria.com.br/logo.png"></a>',
                  '<a href="consulta-producao.aspx?autor=1">Proposições</a>', '<a href="/consulta-tipo.aspx">Por tipo</a>')
        for sinal in sinais:
            res = d.descobrir(Falso(self.respostas(HTML_CAMARA.replace("Bem-vindo", sinal))), "Cidade Exemplo/MG")
            site = res["sites"][0]
            self.assertEqual(site["plataforma"], "Ágape SPL")
            self.assertEqual(d.bloco_config(res, site)["camara"], {"url_base": "https://cidadeexemplo.mg.leg.br", "plataforma": "agape_spl"})
            texto = d.relatorio(res)
            self.assertIn("plataforma: Ágape SPL", texto)
            self.assertNotIn("sem conector", texto)

    def test_splegis_identificado_por_link_ou_quadro(self):
        for html in (HTML_SPLEGIS, HTML_CAMARA.replace("Bem-vindo", '<iframe src="https://splegispd.invalid/pasta/Presencas.html"></iframe>')):
            res = d.descobrir(Falso(self.respostas(html)), "Cidade Exemplo/MG")
            site = res["sites"][0]
            self.assertEqual(site["plataforma"], "SPLEGIS")
            bloco = d.bloco_config(res, site)
            self.assertEqual(bloco["camara"], {"url_base": "https://cidadeexemplo.mg.leg.br", "plataforma": "splegis"})
            texto = d.relatorio(res)
            self.assertIn("plataforma: SPLEGIS", texto)
            self.assertNotIn("sem conector", texto)

    def test_splegis_nao_reconhece_texto_solto(self):
        res = d.descobrir(Falso(self.respostas(HTML_CAMARA.replace("Bem-vindo", "<p>sistema splegis</p>"))), "Cidade Exemplo/MG")
        self.assertEqual(res["sites"][0]["plataforma"], "desconhecida")

    def test_camara_sem_papel_identificada_por_link_do_dominio_da_plataforma(self):
        html = HTML_CAMARA.replace("Bem-vindo", '<a href="https://camara.camarasempapel.exemplo.invalid/consulta.aspx?x=1">Processo legislativo</a>')
        res = d.descobrir(Falso(self.respostas(html)), "Cidade Exemplo/MG")
        site = res["sites"][0]
        self.assertEqual(site["plataforma"], "Câmara sem Papel")
        self.assertEqual(site["camara_sem_papel_url"], "https://camara.camarasempapel.exemplo.invalid")
        self.assertEqual(d.bloco_config(res, site)["camara"], {"url_base": "https://cidadeexemplo.mg.leg.br", "plataforma": "camara_sem_papel",
                                                              "camara_sem_papel_url": "https://camara.camarasempapel.exemplo.invalid"})
        texto = d.relatorio(res)
        self.assertIn("plataforma: Câmara sem Papel", texto)
        self.assertNotIn("sem conector", texto)

    def test_sagl_identificado_por_link_do_portal_e_usa_o_portal_como_url_base(self):
        r = self.respostas(HTML_SAGL_LINK)
        r["https://e-processo.cidadeexemplo.xx.leg.br/@@vereadores?op=init"] = API_SAGL
        res = d.descobrir(Falso(r), "Cidade Exemplo/MG")
        site = res["sites"][0]
        self.assertEqual((site["plataforma"], site["sagl_url"]), ("SAGL", "https://e-processo.cidadeexemplo.xx.leg.br"))
        self.assertEqual(d.bloco_config(res, site)["camara"], {"url_base": "https://e-processo.cidadeexemplo.xx.leg.br", "plataforma": "sagl"})
        self.assertIn("plataforma: SAGL", d.relatorio(res))
        self.assertNotIn("sem conector", d.relatorio(res))

    def test_sagl_identificado_pela_marca_do_portal_no_proprio_site(self):
        r = self.respostas(HTML_SAGL_PORTAL)
        r["https://cidadeexemplo.mg.leg.br/@@vereadores?op=init"] = API_SAGL
        site = d.descobrir(Falso(r), "Cidade Exemplo/MG")["sites"][0]
        self.assertEqual((site["plataforma"], site["sagl_url"]), ("SAGL", "https://cidadeexemplo.mg.leg.br"))

    def test_sagl_so_vale_se_a_api_responde(self):
        r = self.respostas(HTML_SAGL_LINK)
        r["https://e-processo.cidadeexemplo.xx.leg.br/@@vereadores?op=init"] = (200, "u", "<html>login</html>", "text/html")
        self.assertEqual(d.descobrir(Falso(r), "Cidade Exemplo/MG")["sites"][0]["plataforma"], "desconhecida")

    def test_rails_votacoes_identificado_por_sessoes_e_subdominio_de_votacoes(self):
        res = d.descobrir(Falso(self.respostas(HTML_RAILS)), "Cidade Exemplo/MG")
        site = res["sites"][0]
        self.assertEqual(site["plataforma"], "Rails com votações em CSV")
        self.assertEqual(d.bloco_config(res, site)["camara"]["plataforma"], "rails_votacoes")
        self.assertIn("plataforma: Rails com votações em CSV", d.relatorio(res))

    def test_so_um_dos_sinais_do_rails_nao_basta(self):
        for html in (HTML_CAMARA.replace("Bem-vindo", '<a href="/sessoes_plenarias">x</a>'),
                     HTML_CAMARA.replace("Bem-vindo", '<a href="https://votacoes.cidadeexemplo.xx.leg.br">x</a>')):
            self.assertEqual(d.descobrir(Falso(self.respostas(html)), "Cidade Exemplo/MG")["sites"][0]["plataforma"], "desconhecida")


    def test_html_paginado_identificado_pelos_enderecos_do_menu(self):
        menu = ('<a href="https://cidadeexemplo.mg.leg.br/projetos-leix">PL</a><a href="https://cidadeexemplo.mg.leg.br/sessoesx">Sessões</a>')
        res = d.descobrir(Falso(self.respostas(HTML_CAMARA.replace("Bem-vindo", menu))), "Cidade Exemplo/MG")
        site = res["sites"][0]
        self.assertEqual(site["plataforma"], "HTML paginado")
        self.assertEqual(d.bloco_config(res, site)["camara"], {"url_base": "https://cidadeexemplo.mg.leg.br", "plataforma": "html_paginado"})
        self.assertIn("plataforma: HTML paginado", d.relatorio(res))

    def test_so_um_dos_enderecos_do_menu_nao_basta(self):
        html = HTML_CAMARA.replace("Bem-vindo", '<a href="/sessoesx">Sessões</a>')
        res = d.descobrir(Falso(self.respostas(html)), "Cidade Exemplo/MG")
        self.assertEqual(res["sites"][0]["plataforma"], "desconhecida")


    def test_solucoes_publicas_identificado_pelo_link_do_rodape(self):
        html = HTML_CAMARA.replace("Bem-vindo", 'A plataforma de gerenciamento deste site é fornecida por <a href="http://www.solucoespublicas.com">www.solucoespublicas.com</a>')
        res = d.descobrir(Falso(self.respostas(html)), "Cidade Exemplo/MG")
        site = res["sites"][0]
        self.assertEqual(site["plataforma"], "Soluções Públicas")
        self.assertEqual(d.bloco_config(res, site)["camara"], {"url_base": "https://cidadeexemplo.mg.leg.br", "plataforma": "solucoes_publicas"})
        texto = d.relatorio(res)
        self.assertIn("plataforma: Soluções Públicas", texto)
        self.assertNotIn("sem conector", texto)


    def test_suap_identificado_pelo_link_da_consulta_publica(self):
        relativo = HTML_CAMARA.replace("Bem-vindo", '<a href="/camara/consulta_publica/">Consulta</a>')
        casos = ((HTML_SUAP, "https://suap.cidadeexemplo.xx.leg.br"), (relativo, "https://cidadeexemplo.mg.leg.br"))
        for html, suap_url in casos:
            res = d.descobrir(Falso(self.respostas(html)), "Cidade Exemplo/MG")
            site = res["sites"][0]
            self.assertEqual(site["plataforma"], "SUAP")
            bloco = d.bloco_config(res, site)
            self.assertEqual(bloco["camara"], {"url_base": "https://cidadeexemplo.mg.leg.br", "suap_url": suap_url, "plataforma": "suap"})
            texto = d.relatorio(res)
            self.assertIn("plataforma: SUAP", texto)
            self.assertNotIn("sem conector", texto)

    def test_plataforma_desconhecida(self):
        c = Falso(self.respostas(HTML_CAMARA))
        res = d.descobrir(c, "Cidade Exemplo MG")
        site = res["sites"][0]
        self.assertEqual(site["plataforma"], "desconhecida")
        self.assertNotIn("sapl_url", d.bloco_config(res, site)["camara"])
        self.assertNotIn("plataforma", d.bloco_config(res, site)["camara"])
        self.assertIn("sinais", d.relatorio(res))

    def test_nenhum_candidato(self):
        c = Falso({d.IBGE_URL.format(uf="MG"): (200, "u", MUNICIPIOS, "")})
        res = d.descobrir(c, "Cidade Exemplo MG")
        self.assertEqual(res["sites"], [])
        self.assertIn("--url", d.relatorio(res))

    def test_url_pula_candidatos(self):
        r = self.respostas(HTML_CAMARA)
        r["https://camara.exemplo.invalid/"] = (200, "https://camara.exemplo.invalid/", HTML_CAMARA, "")
        c = Falso(r)
        res = d.descobrir(c, "Cidade Exemplo MG", url="https://camara.exemplo.invalid/")
        self.assertEqual(len(res["sites"]), 1)
        self.assertNotIn("https://cidadeexemplo.mg.leg.br/", c.pedidos)

    def test_link_com_endereco_invalido_e_ignorado(self):
        html = HTML_CAMARA.replace("Bem-vindo", '<a href="http://[invalido">x</a><a href="https://e-processo.cidadeexemplo.xx.leg.br">p</a>')
        r = self.respostas(html)
        r["https://e-processo.cidadeexemplo.xx.leg.br/@@vereadores?op=init"] = API_SAGL
        site = d.descobrir(Falso(r), "Cidade Exemplo/MG")["sites"][0]
        self.assertEqual(site["plataforma"], "SAGL")

    def test_sagl_vence_credito_textual_da_agape_e_de_solucoes_publicas(self):
        extra = '<a href="https://agapeconsultoria.com.br/">Ágape</a><a href="https://solucoespublicas.com/">SP</a>'
        r = self.respostas(HTML_SAGL_PORTAL.replace("</body>", extra + "</body>"))
        r["https://cidadeexemplo.mg.leg.br/@@vereadores?op=init"] = API_SAGL
        site = d.descobrir(Falso(r), "Cidade Exemplo/MG")["sites"][0]
        self.assertEqual(site["plataforma"], "SAGL")

    def test_url_sem_esquema_assume_https(self):
        r = self.respostas(HTML_CAMARA)
        r["https://camara.exemplo.invalid"] = (200, "https://camara.exemplo.invalid", HTML_CAMARA, "")
        res = d.descobrir(Falso(r), "Cidade Exemplo MG", url="camara.exemplo.invalid")
        self.assertEqual(len(res["sites"]), 1)

    def test_ibge_fora_do_ar_vira_erro_claro(self):
        with self.assertRaises(d.DescobrirErro) as e:
            d.resolver_municipio(Falso({}), "Cidade Exemplo", "MG")
        self.assertIn("IBGE", str(e.exception))

    def test_ibge_com_json_que_nao_e_lista_vira_erro_claro(self):
        c = Falso({d.IBGE_URL.format(uf="MG"): (200, "u", json.dumps({"erro": "x"}), "")})
        with self.assertRaises(d.DescobrirErro) as e:
            d.resolver_municipio(c, "Cidade Exemplo", "MG")
        self.assertIn("IBGE", str(e.exception))


class Pausa(unittest.TestCase):
    def test_pausa_minima_entre_requisicoes(self):
        class Resp:
            status = 200
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def geturl(self):
                return "https://exemplo.invalid/"

            def read(self, n):
                return b"ok"

        esperas, relogio = [], [100.0]
        original = d.urllib.request.urlopen
        d.urllib.request.urlopen = lambda req, timeout: Resp()
        try:
            c = d.Cliente(pausa=2.0, dormir=esperas.append, agora=lambda: relogio[0])
            c.buscar("https://exemplo.invalid/")
            self.assertEqual(esperas, [])
            relogio[0] += 0.5
            c.buscar("https://exemplo.invalid/")
            self.assertAlmostEqual(esperas[0], 1.5)
        finally:
            d.urllib.request.urlopen = original


class Decodificacao(unittest.TestCase):
    def buscar_com(self, tipo, bruto):
        class Resp:
            status = 200
            headers = {"Content-Type": tipo}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def geturl(self):
                return "https://exemplo.invalid/"

            def read(self, n):
                return bruto

        original = d.urllib.request.urlopen
        d.urllib.request.urlopen = lambda req, timeout: Resp()
        try:
            return d.Cliente(pausa=0).buscar("https://exemplo.invalid/")[2]
        finally:
            d.urllib.request.urlopen = original

    def test_usa_charset_do_content_type(self):
        corpo = "<title>Câmara Municipal</title>".encode("iso-8859-1")
        self.assertIn("Câmara Municipal", self.buscar_com("text/html; charset=ISO-8859-1", corpo))

    def test_usa_charset_do_meta(self):
        corpo = '<meta charset="windows-1252"><title>Câmara Municipal</title>'.encode("cp1252")
        self.assertIn("Câmara Municipal", self.buscar_com("text/html", corpo))

    def test_sem_declaracao_cai_em_latin1_quando_nao_e_utf8(self):
        corpo = "<title>Câmara Municipal</title>".encode("iso-8859-1")
        self.assertIn("Câmara Municipal", self.buscar_com("text/html", corpo))

    def test_utf8_continua_funcionando(self):
        corpo = "<title>Câmara Municipal</title>".encode("utf-8")
        self.assertIn("Câmara Municipal", self.buscar_com("text/html", corpo))


class Origem(unittest.TestCase):
    def test_remove_porta_padrao(self):
        self.assertEqual(d.origem("https://www.exemplo.invalid:443/x"), "https://www.exemplo.invalid")
        self.assertEqual(d.origem("http://www.exemplo.invalid:80/"), "http://www.exemplo.invalid")

    def test_mantem_porta_diferente_da_padrao(self):
        self.assertEqual(d.origem("https://www.exemplo.invalid:8443/"), "https://www.exemplo.invalid:8443")


if __name__ == "__main__":
    unittest.main()
