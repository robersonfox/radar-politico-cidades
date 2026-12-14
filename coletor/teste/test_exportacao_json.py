import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import exportacao_json as ej  # noqa: E402

VEREADORES_HTML = """
<a href="https://camara.exemplo.invalid/vereador/ana-um"
   class="vereador-card block bg-white"
   data-name="ana um Ana Maria da Silva Um"
   data-partido="aaa">
  <div><span class="badge">1º Secretário</span></div>
  <h3 class="text-lg">Ana Um</h3>
  <span class="text-sm">AAA</span>
</a>
<a href="https://camara.exemplo.invalid/vereador/beto-dois"
   class="vereador-card block bg-white"
   data-name="Beto Dois Roberto Dois Santos"
   data-partido="bbb">
  <h3 class="text-lg">Beto Dois</h3>
  <span class="text-sm">BBB</span>
</a>
"""

PL = [
    {"id": 11, "numero": 5, "expediente": 5, "ano": 2026, "tipo": "Projeto de Lei do Legislativo", "ementa": "Dispõe sobre algo.",
     "proponente": "Ver.ª Ana Maria da Silva Um (AAA)", "status": None, "data_publicacao": None},
    {"id": 12, "numero": 6, "expediente": 6, "ano": 2026, "tipo": "Projeto de Lei do Legislativo", "ementa": "Institui algo.",
     "proponente": "Ver. Fulano Sem Cadastro (CCC)", "status": "Em tramitação", "data_publicacao": None},
    {"id": 13, "numero": 7, "expediente": 7, "ano": 2026, "tipo": "Projeto de Lei do Legislativo", "ementa": "Cria algo.",
     "proponente": "Ver. Roberto Dois Santos", "status": None, "data_publicacao": None},
]
EXE = [{"numero": 1, "tipo": "Projeto de Lei Ordinário do Executivo", "ano": 2026, "ementa": "Autoriza algo.", "data_publicacao": "", "status": "", "pdf_url": ""}]
LEIS = [{"numero": 9, "tipo": "Lei Ordinária", "ano": 2026, "ementa": "Denomina algo.", "data_publicacao": "02/03/2026", "status": "", "pdf_url": ""},
        {"numero": 9, "tipo": "Lei Ordinária", "ano": 2026, "ementa": "Outra com mesmo número.", "data_publicacao": "", "status": "", "pdf_url": ""}]
DECRETOS = [{"numero": 3, "tipo": "Decreto Legislativo", "ano": 2026, "ementa": "Concede título.", "data_publicacao": "", "status": "", "pdf_url": ""}]

CSV_JUNHO = ('﻿"Sessão";"Data";"Tipo";"Pauta";"Ata";"Transmissão"\n'
             '"2ª SESSÃO ORDINÁRIA";"2026-06-02";"Sessão Ordinária";"https://camara.exemplo.invalid/legislativo/sessao/22";"";"https://video.exemplo.invalid/v"\n'
             '"Reunião da Comissão X - 01/06/2026";"2026-06-01";"Reunião de Comissões";"https://camara.exemplo.invalid/legislativo/sessao/21";"";""\n'
             '"Audiência";"2026-06-03";"Audiência Pública";"https://camara.exemplo.invalid/legislativo/sessao/23";"";""\n'
             '"3ª SESSÃO ORDINÁRIA";"2026-09-02";"Sessão Ordinária";"https://camara.exemplo.invalid/legislativo/sessao/24";"";""\n')
CSV_MAIO = ('"Sessão";"Data";"Tipo";"Pauta";"Ata";"Transmissão"\n'
            '"1ª SESSÃO EXTRAORDINÁRIA";"2026-05-05";"Sessão Extraordinária";"https://camara.exemplo.invalid/legislativo/sessao/20";"";""\n')

CFG = {"camara": {"url_base": "https://camara.exemplo.invalid"}, "data_coleta": "2026-06-10", "anos": [2026]}


class Falso:
    """Cliente simulado: sem rede, sem pausa."""
    def __init__(self, falhar=()):
        self.chamadas = []
        self.falhar = falhar

    def get(self, path, params=None, valido=None):
        self.chamadas.append((path, params))
        if any(f in path for f in self.falhar):
            raise ej.ColetaErro(f"HTTP 503 em {path}")
        if path == "/vereadores":
            return VEREADORES_HTML
        if path == "/legislativo/sessoes/exportar":
            return {6: CSV_JUNHO, 5: CSV_MAIO}.get(params["mes"], '"Sessão";"Data";"Tipo";"Pauta";"Ata";"Transmissão"\n')
        dados = {"projetos-de-lei": PL, "projetos-de-lei-do-executivo": EXE, "leis-municipais": LEIS, "decretos": DECRETOS}
        return json.dumps(dados.get(path.split("/")[2], []))


def coletar(cli=None, paginas=("projetos-de-lei", "projetos-de-lei-do-executivo", "leis-municipais", "decretos"), **kw):
    col = ej.Coleta(cli or Falso(), CFG, [2026], paginas=paginas, **kw)
    return col, col.tratar()


class ClassificacaoTeste(unittest.TestCase):
    def test_grupo_do_tipo(self):
        for tipo, esperado in [("Projeto de Lei do Legislativo", "projeto"), ("Projeto de Resolução", "projeto"), ("Lei Ordinária", "norma"),
                               ("Decreto Legislativo", "norma"), ("Resolução", "norma"), ("Emenda à Lei Orgânica", "norma"),
                               ("Indicação", "indicacao"), ("Moção de Aplauso", "mocao"), ("Convocação", "outro")]:
            self.assertEqual(ej.grupo_do_tipo(tipo), esperado, tipo)

    def test_categoria_e_nome_do_autor(self):
        self.assertEqual(ej.categoria_do_autor("Ver.ª Fulana de Tal (AAA)"), "vereador")
        self.assertEqual(ej.categoria_do_autor("Poder Executivo"), "executivo")
        self.assertEqual(ej.categoria_do_autor("Mesa Diretora"), "mesa_diretora")
        self.assertEqual(ej.categoria_do_autor("Comissão de Justiça"), "comissao")
        self.assertEqual(ej.categoria_do_autor("Cidadãos"), "outro")
        self.assertEqual(ej.nome_do_autor("Ver.ª Ágata Sá (PC DO B)"), "AGATA SA")
        self.assertEqual(ej.nome_do_autor("Ver. Adalberto Souza"), "ADALBERTO SOUZA")

    def test_sessao_e_data(self):
        self.assertEqual(ej.classificar_sessao("Sessão Solene"), "plenaria")
        self.assertEqual(ej.classificar_sessao("Reunião de Comissões"), "comissao")
        self.assertIsNone(ej.classificar_sessao("Audiência Pública"))
        self.assertEqual(ej.tipo_da_sessao("Sessão Extraordinária"), "Extraordinária")
        self.assertEqual(ej.data_iso("02/03/2026"), "2026-03-02")
        self.assertIsNone(ej.data_iso(""))


class VereadoresTeste(unittest.TestCase):
    def test_extrai_nome_parlamentar_partido_e_nome_completo(self):
        v = ej.extrair_vereadores(VEREADORES_HTML)
        self.assertEqual(v[0], ("ana-um", "Ana Um", "AAA", "ANA MARIA DA SILVA UM"))
        self.assertEqual(v[1], ("beto-dois", "Beto Dois", "BBB", "ROBERTO DOIS SANTOS"))

    def test_registro_nao_tem_dado_pessoal_alem_do_contrato(self):
        _, s = coletar()
        self.assertEqual(set(s["vereadores"][0]), {"id", "nome_parlamentar", "partido", "url"})
        self.assertEqual(s["vereadores"][0]["url"], "/vereador/ana-um")


class ProposicoesTeste(unittest.TestCase):
    def setUp(self):
        _, self.s = coletar()
        self.p = {x["id"]: x for x in self.s["proposicoes"]}

    def test_autoria_casa_pelo_nome_completo(self):
        a = self.p[11]["autores"][0]
        self.assertEqual((a["categoria"], a["vereador_id"]), ("vereador", "vereador-ana-um"))
        self.assertEqual(self.p[13]["autores"][0]["vereador_id"], "vereador-beto-dois")

    def test_autor_fora_da_lista_vira_outro(self):
        a = self.p[12]["autores"][0]
        self.assertEqual((a["categoria"], a["vereador_id"]), ("outro", None))
        self.assertEqual(self.p[12]["situacao"], "Em tramitação")
        self.assertEqual(self.p[11]["situacao"], "")

    def test_titulo_ementa_literal_e_url(self):
        self.assertEqual(self.p[11]["titulo"], "Projeto de Lei do Legislativo 5/2026")
        self.assertEqual(self.p[11]["ementa"], "Dispõe sobre algo.")
        self.assertEqual(self.p[11]["url"], "/legislacao/norma/11?fonte=api&pagina=projetos-de-lei")
        self.assertEqual(self.p[11]["grupo"], "projeto")
        self.assertEqual(self.p[11]["origem"], "Legislativo")

    def test_executivo_e_ids_sinteticos_sem_colisao(self):
        exe = self.p["projetos-de-lei-do-executivo-2026-1"]
        self.assertEqual((exe["origem"], exe["grupo"]), ("Executivo", "projeto"))
        leis = [x for x in self.s["proposicoes"] if x["subtipo"] == "lei-ordinaria"]
        self.assertEqual([x["id"] for x in leis], ["leis-municipais-2026-9", "leis-municipais-2026-9-2"])
        self.assertEqual(leis[0]["data_protocolo"], "2026-03-02")
        self.assertIsNone(leis[1]["data_protocolo"])
        self.assertEqual(leis[0]["url"], "/legislacao/leis-municipais?ano=2026&numero=9")

    def test_decreto_legislativo_e_norma_do_legislativo(self):
        d = self.p["decretos-2026-3"]
        self.assertEqual((d["grupo"], d["origem"]), ("norma", "Legislativo"))

    def test_limite_reparte_entre_paginas(self):
        col, s = coletar(limite=4)
        self.assertEqual(len(s["proposicoes"]), 4)
        self.assertEqual({p["subtipo"] for p in s["proposicoes"]}, {"projeto-de-lei-do-legislativo", "projeto-de-lei-ordinario-do-executivo",
                                                                    "lei-ordinaria", "decreto-legislativo"})
        self.assertTrue(col.cobertura()["amostra"])

    def test_pagina_que_falha_e_registrada_e_as_outras_seguem(self):
        col, s = coletar(Falso(falhar=("leis-municipais",)))
        self.assertEqual(len(s["proposicoes"]), 5)
        self.assertTrue(any("HTTP 503" in a for a in col.avisos))
        self.assertTrue(col.cobertura()["amostra"])


class SessoesTeste(unittest.TestCase):
    def test_so_plenarias_ate_a_data_de_coleta(self):
        _, s = coletar()
        self.assertEqual([(x["id"], x["tipo"], x["data"]) for x in s["sessoes"]], [(20, "Extraordinária", "2026-05-05"), (22, "Ordinária", "2026-06-02")])
        self.assertEqual(s["sessoes"][1]["url"], "/legislativo/sessao/22")
        self.assertEqual(s["sessoes"][1]["video"], "https://video.exemplo.invalid/v")
        self.assertEqual(s["sessoes"][1]["categoria"], "plenaria")

    def test_limite_para_de_pedir_meses_e_marca_amostra(self):
        cli = Falso()
        col, s = coletar(cli, limite_sessoes=1)
        meses = [p["mes"] for path, p in cli.chamadas if path == "/legislativo/sessoes/exportar"]
        self.assertEqual(meses, [6, 5])
        self.assertEqual([x["id"] for x in s["sessoes"]], [22])
        self.assertTrue(col.cobertura()["amostra"])

    def test_dados_sem_fonte_ficam_vazios(self):
        _, s = coletar()
        for nome in ("presencas", "pautas", "comissoes", "votos"):
            self.assertEqual(s[nome], [])

    def test_cobertura_completa_sem_limite_atingido(self):
        col, _ = coletar(limite=1000, limite_sessoes=1000)
        self.assertFalse(col.cobertura()["amostra"])


class ClienteTeste(unittest.TestCase):
    def novo(self, pasta, respostas, max_requisicoes=100):
        self.urls = []
        self.pausas = []

        def abrir(url):
            self.urls.append(url)
            r = respostas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return ej.Cliente("https://camara.exemplo.invalid/", pasta, abrir=abrir, dormir=self.pausas.append, max_requisicoes=max_requisicoes)

    def test_cache_evita_repetir_requisicao(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["[1]"])
            self.assertEqual(c.get("/a/b", {"ano": 2026, "formato": "json"}), "[1]")
            self.assertEqual(c.get("/a/b", {"formato": "json", "ano": 2026}), "[1]")
            self.assertEqual((c.requisicoes, c.do_cache, len(self.urls)), (1, 1, 1))
            self.assertEqual(self.urls[0], "https://camara.exemplo.invalid/a/b?ano=2026&formato=json")

    def test_resposta_em_latin1_e_decodificada(self):
        class Resp:
            def read(self):
                return "Sessão;Data".encode("latin-1")

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with mock.patch("urllib.request.urlopen", return_value=Resp()):
            self.assertEqual(ej.Cliente._abrir("https://camara.exemplo.invalid/a"), "Sessão;Data")

    def test_pausa_minima_entre_requisicoes(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["x", "y"])
            c.get("/a")
            c.get("/b")
            self.assertEqual(len(self.pausas), 1)
            self.assertGreater(self.pausas[0], 1.0)

    def test_erro_http_nao_tenta_de_novo_nem_grava_cache(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [urllib.error.HTTPError("u", 403, "x", {}, None)])
            with self.assertRaises(ej.ColetaErro):
                c.get("/a")
            self.assertEqual((len(self.urls), os.listdir(d)), (1, []))

    def test_resposta_invalida_nao_vai_para_o_cache(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["<html>desafio</html>"])
            with self.assertRaises(ej.ColetaErro):
                c.get("/a", valido=ej.lista_json)
            self.assertEqual(os.listdir(d), [])

    def test_teto_de_requisicoes(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["x", "y"], max_requisicoes=1)
            c.get("/a")
            with self.assertRaises(ej.ColetaErro):
                c.get("/b")


class ConfigTeste(unittest.TestCase):
    def test_url_base_obrigatoria(self):
        with tempfile.TemporaryDirectory() as d:
            arq = os.path.join(d, "c.json")
            with open(arq, "w", encoding="utf-8") as f:
                json.dump({"camara": {}, "data_coleta": "2026-06-10", "anos": [2026]}, f)
            with self.assertRaises(ej.ColetaErro):
                ej.carregar_config(arq)


if __name__ == "__main__":
    unittest.main()
