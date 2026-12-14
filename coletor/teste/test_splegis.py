import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import splegis  # noqa: E402

WS = "https://ws.exemplo.invalid/ws/ws2.asmx"
DADOS = "https://dados.exemplo.invalid/pasta"

VOTACOES = """﻿<?xml version="1.0" encoding="utf-8"?>
<CMSP>
  <Sessoes Periodo="05/03/2026" />
  <Sessao Nome="1ª Sessão Ordinária" Data="05/03/2026" />
  <Sessao Nome="1ª Sessão Extraordinária" Data="05/03/2026">
    <Votacao VotacaoID="10" TipoVotacao="Nominal" Materia="PL 7 /2026 , DO EXECUTIVO" Ementa=" Dispõe sobre algo&amp;#x0D;&#xA;fictício." Resultado="Aprovado" Sim="1" Nao="1">
      <Vereador Nome="VEREADOR UM" Partido="AAA" IDParlamentar="1" Voto="Sim" />
      <Vereador Nome="VEREADORA DOIS" Partido="BBB" IDParlamentar="2" Voto="Não" />
      <Vereador Nome="EX VEREADOR" Partido="CCC" IDParlamentar="9" Voto="Abstenção" />
    </Votacao>
    <Votacao VotacaoID="11" TipoVotacao="Simbólica" Materia="IND 3/2026, do  Ver. VEREADOR UM (AAA)" Ementa=" Indica algo." Resultado="Aprovado">
      <VotoContrario Partido_Vereador="BBB" />
    </Votacao>
    <Votacao VotacaoID="12" TipoVotacao="Simbólica" Materia="Prorrogação da sessão" Ementa="" />
  </Sessao>
</CMSP>
"""

PRESENCAS = """<?xml version="1.0" encoding="utf-8"?>
<CMSP>
  <Presencas Data="05/03/2026" />
  <Vereador Nome="VEREADOR UM" IDParlamentar="1" Partido="AAA">
    <Sessao Nome="1ª Sessão Ordinária" Presenca="Presente" />
    <Sessao Nome="1ª Sessão Extraordinária" Presenca="Presente" />
  </Vereador>
  <Vereador Nome="VEREADORA DOIS" IDParlamentar="2" Partido="BBB">
    <Sessao Nome="1ª Sessão Ordinária" Presenca=" " />
    <Sessao Nome="1ª Sessão Extraordinária" Presenca="Licença&lt;sup&gt;1&lt;/sup&gt;" />
  </Vereador>
</CMSP>
"""

CALENDARIO = '<script>var calendarEvents = ["05/3/2026","10/1/2025","20/9/2026"];</script>'

VEREADORES = [
    {"chave": 1, "nome": "VEREADOR UM", "mandatos": [{"inicio": "2025-01-01T00:00:00", "fim": "2028-12-31T00:00:00"}],
     "filiacoes": [{"inicio": "2020-01-01T00:00:00", "partido": {"sigla": "ZZZ"}}, {"inicio": "2024-02-01T00:00:00", "partido": {"sigla": "AAA"}}],
     "cargos": [{"chave": "P", "nome": "Presidente", "inicio": "2026-01-10T00:00:00", "fim": None,
                 "ente": {"chave": 56, "nome": "Comissão - COMISSÃO FICTÍCIA UM"}},
                {"chave": "1", "nome": "1º Secretário", "inicio": "2026-01-01T00:00:00", "fim": None,
                 "ente": {"chave": 1, "nome": "MESA DA CAMARA - 2026"}}]},
    {"chave": 2, "nome": "VEREADORA DOIS", "mandatos": [{"inicio": "2025-01-01T00:00:00", "fim": "2028-12-31T00:00:00"}],
     "filiacoes": [{"inicio": "2020-01-01T00:00:00", "partido": {"sigla": "BBB"}}],
     "cargos": [{"chave": "M", "nome": "Membro", "inicio": "2025-03-01T00:00:00", "fim": "2026-02-01T00:00:00",
                 "ente": {"chave": 56, "nome": "Comissão - COMISSÃO FICTÍCIA UM"}}]},
    {"chave": 3, "nome": "LICENCIADO", "mandatos": [{"inicio": "2025-01-01T00:00:00", "fim": "2028-12-31T00:00:00"}], "filiacoes": []},
    {"chave": 9, "nome": "EX VEREADOR", "mandatos": [{"inicio": "2021-01-01T00:00:00", "fim": "2024-12-31T00:00:00"}], "filiacoes": []},
]

PROJETOS = [
    {"chave": "501", "tipo": "PL", "numero": 7, "ano": 2026, "data": "2026-02-01T00:00:00", "ementa": " Dispõe sobre algo fictício."},
    {"chave": "502", "tipo": "IND", "numero": 3, "ano": 2026, "data": "2026-02-02T10:00:00", "ementa": " Indica algo."},
    {"chave": "503", "tipo": "REQ", "numero": 1, "ano": 2026, "data": "2026-02-03T00:00:00", "ementa": " Requer algo."},
    {"chave": "504", "tipo": "MOC", "numero": 2, "ano": 2026, "data": "2026-02-04T00:00:00", "ementa": " Moção fictícia."},
]

AUTORES = {
    "PL": [{"tipo": "PL", "numero": 7, "ano": 2026, "autores": [{"chave": 100, "nome": "PREFEITO FICTICIO"}]}],
    "IND": [{"tipo": "IND", "numero": 3, "ano": 2026, "autores": [{"chave": 1, "nome": "VEREADOR UM"}]}],
    "MOC": [{"tipo": "MOC", "numero": 2, "ano": 2026, "autores": [{"chave": 3, "nome": "LICENCIADO"}]}],
}

PAUTAS = [
    {"chave": "1", "sessao": "sessão não cadastrada", "data": "2026-03-01T00:00:00", "status": "Prevista", "projetos": []},
    {"chave": "2", "sessao": "sessão não cadastrada", "data": "2026-12-20T00:00:00", "status": "Prevista",
     "projetos": [{"chave": "501", "tipo": "PL", "numero": 7, "ano": 2026}, {"chave": "9", "tipo": "PL", "numero": 1, "ano": 2000}]},
]


def respostas():
    return {
        f"{WS}/VereadoresCMSPJSON": json.dumps(VEREADORES),
        f"{WS}/ComissoesCMSPJSON": json.dumps([{"chave": 56, "nome": "COMISSÃO FICTÍCIA UM"}]),
        f"{WS}/PromoventesCMSPJSON": json.dumps([
            {"chave": 1, "nome": "VEREADOR UM", "tipo": {"nome": "VEREADOR"}},
            {"chave": 3, "nome": "LICENCIADO", "tipo": {"nome": "VEREADOR"}},
            {"chave": 100, "nome": "PREFEITO FICTICIO", "tipo": {"nome": "EXECUTIVO"}},
            {"chave": 101, "nome": "VEREADOR DOIS", "tipo": {"nome": "VEREADOR"}},
            {"chave": 102, "nome": "VEREADOR DOIS", "tipo": {"nome": "EXECUTIVO"}}]),
        f"{WS}/TiposDeMateriaJSON": json.dumps([
            {"sigla": "PL", "nome": "PROJETO DE LEI"}, {"sigla": "IND", "nome": "INDICACAO"},
            {"sigla": "REQ", "nome": "REQUERIMENTO"}, {"sigla": "MOC", "nome": "MOCAO"}]),
        f"{WS}/ProjetosPorAnoJSON?ano=2026": json.dumps(PROJETOS),
        f"{WS}/PautasSessoesPlenariasJSON?Ano=2026": json.dumps(PAUTAS),
        f"{WS}/ProjetosAutoresJSON?ano=2026&tipo=PL&numero=7": json.dumps(AUTORES["PL"]),
        f"{WS}/ProjetosAutoresJSON?ano=2026&tipo=IND&numero=3": json.dumps(AUTORES["IND"]),
        f"{WS}/ProjetosAutoresJSON?ano=2026&tipo=MOC&numero=2": json.dumps(AUTORES["MOC"]),
        f"{DADOS}/Presencas.html": CALENDARIO,
        f"{DADOS}/PRESENCAS_05_03_2026.xml": PRESENCAS,
        f"{DADOS}/VOTACOES_05_03_2026.xml": VOTACOES,
    }


class Falso:
    def __init__(self, dados, http=None):
        self.dados, self.http, self.pedidos, self.esperas = dados, http or {}, [], []

    def abrir(self, url):
        self.pedidos.append(url)
        if url in self.http:
            raise urllib.error.HTTPError(url, self.http[url], "erro", {}, io.BytesIO())
        return self.dados[url]

    def cliente(self, pasta, **kw):
        return splegis.Cliente(pasta, abrir=self.abrir, dormir=self.esperas.append, **kw)


def config(**camara):
    c = {"url_base": "https://camara.exemplo.invalid", "splegis_ws_url": WS, "splegis_dados_url": DADOS}
    c.update(camara)
    return {"camara": c, "anos": [2026], "data_coleta": "2026-03-10"}


class Parsers(unittest.TestCase):
    def test_calendario_ordena_e_completa_datas(self):
        self.assertEqual(splegis.datas_do_calendario(CALENDARIO), ["2025-01-10", "2026-03-05", "2026-09-20"])
        self.assertEqual(splegis.datas_do_calendario("sem calendario"), [])

    def test_votacoes_nominal_e_simbolica(self):
        sessoes = splegis.parse_votacoes(VOTACOES)
        self.assertEqual([s["nome"] for s in sessoes], ["1ª Sessão Ordinária", "1ª Sessão Extraordinária"])
        self.assertEqual(sessoes[1]["data"], "2026-03-05")
        nominal, simbolica, _ = sessoes[1]["votacoes"]
        self.assertEqual([(v["nome"], v["voto"]) for v in nominal["votos"]], [("VEREADOR UM", "Sim"), ("VEREADORA DOIS", "Não"), ("EX VEREADOR", "Abstenção")])
        self.assertEqual(nominal["ementa"], "Dispõe sobre algo fictício.")
        self.assertEqual(simbolica["votos"], [])

    def test_presencas_limpa_nota_de_rodape_e_marca_vazio(self):
        v1, v2 = splegis.parse_presencas(PRESENCAS)
        self.assertEqual(v1["sessoes"]["1ª Sessão Ordinária"], "Presente")
        self.assertEqual(v2["sessoes"], {"1ª Sessão Ordinária": "Sem registro de presença", "1ª Sessão Extraordinária": "Licença"})

    def test_materia(self):
        self.assertEqual(splegis.parse_materia("PL 806 /2026 , DO EXECUTIVO"), ("PL", 806, 2026, "EXECUTIVO"))
        self.assertEqual(splegis.parse_materia("IND 3/2026, do  Ver. X (AAA)"), ("IND", 3, 2026, "Ver. X (AAA)"))
        self.assertEqual(splegis.parse_materia("PLO 1/2026"), ("PLO", 1, 2026, ""))
        self.assertEqual(splegis.parse_materia("Inversão de pauta item 3"), (None, None, None, ""))

    def test_grupo_do_tipo_pelo_rotulo(self):
        self.assertEqual(splegis.grupo_do_tipo("INDICACAO"), "indicacao")
        self.assertEqual(splegis.grupo_do_tipo("MOÇÃO"), "mocao")
        self.assertEqual(splegis.grupo_do_tipo("PROJETO DE DECRETO LEGISLATIVO"), "projeto")
        self.assertIsNone(splegis.grupo_do_tipo("REQUERIMENTO"))
        self.assertIsNone(splegis.grupo_do_tipo("DESPACHO"))

    def test_tipo_da_sessao(self):
        self.assertEqual(splegis.tipo_da_sessao("168ª Sessão Extraordinária"), "Extraordinária")
        self.assertEqual(splegis.tipo_da_sessao("168ª Sessão Ordinária"), "Ordinária")
        self.assertEqual(splegis.tipo_da_sessao("Sessão Solene"), "Solene")


class ClienteTeste(unittest.TestCase):
    def test_cache_pausa_e_limite(self):
        with tempfile.TemporaryDirectory() as d:
            f = Falso({"https://x.invalid/a": "1", "https://x.invalid/b": "2"})
            c = f.cliente(d, max_requisicoes=2)
            self.assertEqual(c.get("https://x.invalid/a"), "1")
            self.assertEqual(c.get("https://x.invalid/a"), "1")
            self.assertEqual(c.get("https://x.invalid/b"), "2")
            self.assertEqual((c.requisicoes, c.do_cache), (2, 1))
            self.assertTrue(f.esperas and max(f.esperas) <= 2.0 and min(f.esperas) > 0)
            with self.assertRaises(splegis.ColetaErro):
                c.get("https://x.invalid/c")
            self.assertEqual(len(f.pedidos), 2)

    def test_pausa_minima_de_dois_segundos(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(splegis.Cliente(d, pausa=0.1).pausa, 2.0)

    def test_404_aceito_vira_marcador_e_nao_repete(self):
        with tempfile.TemporaryDirectory() as d:
            u = "https://x.invalid/dia.xml"
            f = Falso({}, {u: 404})
            c = f.cliente(d)
            self.assertIsNone(c.get(u, aceitar_ausente=True))
            self.assertIsNone(c.get(u, aceitar_ausente=True))
            self.assertEqual(len(f.pedidos), 1)

    def test_404_nao_persiste_entre_execucoes(self):
        with tempfile.TemporaryDirectory() as d:
            u = "https://x.invalid/dia.xml"
            Falso({}, {u: 404}).cliente(d).get(u, aceitar_ausente=True)
            f = Falso({u: "<Presencas/>"})
            self.assertEqual(f.cliente(d).get(u, aceitar_ausente=True), "<Presencas/>")
            self.assertEqual(len(f.pedidos), 1)

    def test_resposta_em_latin1_e_decodificada(self):
        class Resp:
            def read(self):
                return "<Votacao Nome='Sessão'/>".encode("latin-1")

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with mock.patch("urllib.request.urlopen", return_value=Resp()):
            self.assertEqual(splegis.Cliente._abrir("https://x.invalid/a.xml"), "<Votacao Nome='Sessão'/>")

    def test_erro_http_nao_e_contornado(self):
        with tempfile.TemporaryDirectory() as d:
            for codigo in (403, 404, 429, 500):
                u = f"https://x.invalid/{codigo}"
                f = Falso({}, {u: codigo})
                with self.assertRaises(splegis.ColetaErro):
                    f.cliente(d).get(u)
                self.assertEqual(len(f.pedidos), 1)

    def test_falha_de_rede_para_sem_nova_tentativa(self):
        with tempfile.TemporaryDirectory() as d:
            def abrir(url):
                raise urllib.error.URLError("certificado inválido")
            c = splegis.Cliente(d, abrir=abrir, dormir=lambda s: None)
            with self.assertRaises(splegis.ColetaErro):
                c.get("https://x.invalid/a")
            self.assertEqual(c.requisicoes, 1)

    def test_somente_cache_falha_se_faltar(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(splegis.ColetaErro):
                splegis.Cliente(d, somente_cache=True).get("https://x.invalid/a")


class ColetaTeste(unittest.TestCase):
    def tratar(self, cfg=None, falso=None, **kw):
        falso = falso or Falso(respostas())
        with tempfile.TemporaryDirectory() as d:
            col = splegis.Coleta(falso.cliente(d), cfg or config(), [2026], **kw)
            return col, col.tratar(), falso

    def test_vereadores_so_quem_aparece_na_lista_de_presenca(self):
        col, saida, _ = self.tratar()
        self.assertEqual([(v["id"], v["nome_parlamentar"], v["partido"]) for v in saida["vereadores"]],
                         [("parlamentar-1", "VEREADOR UM", "AAA"), ("parlamentar-2", "VEREADORA DOIS", "BBB")])
        self.assertTrue(all(set(v) == {"id", "nome_parlamentar", "partido", "url"} for v in saida["vereadores"]))

    def test_mandato_com_fim_nulo_e_vigente(self):
        dados = respostas()
        vereadores = [dict(v, mandatos=[{"inicio": "2025-01-01T00:00:00", "fim": None}]) for v in VEREADORES]
        dados[f"{WS}/VereadoresCMSPJSON"] = json.dumps(vereadores)
        _, saida, _ = self.tratar(falso=Falso(dados))
        self.assertEqual([v["id"] for v in saida["vereadores"]], ["parlamentar-1", "parlamentar-2"])

    def test_sem_presenca_usa_mandato_vigente(self):
        r = respostas()
        r[f"{DADOS}/Presencas.html"] = "sem calendario"
        col, saida, _ = self.tratar(falso=Falso(r))
        self.assertEqual([v["id"] for v in saida["vereadores"]], ["parlamentar-1", "parlamentar-2", "parlamentar-3"])
        self.assertFalse([s for s in saida["sessoes"] if not s["futura_na_coleta"]])

    def test_proposicoes_mapeiam_grupo_autoria_e_origem(self):
        _, saida, _ = self.tratar()
        por = {p["titulo"]: p for p in saida["proposicoes"]}
        self.assertEqual(set(por), {"PL 7/2026", "IND 3/2026", "MOC 2/2026"})
        pl = por["PL 7/2026"]
        self.assertEqual((pl["grupo"], pl["origem"], pl["ementa"], pl["data_protocolo"]), ("projeto", "Executivo", "Dispõe sobre algo fictício.", "2026-02-01"))
        self.assertEqual(pl["autores"], [{"original": "PREFEITO FICTICIO", "categoria": "executivo", "vereador_id": None}])
        self.assertEqual(por["IND 3/2026"]["autores"], [{"original": "VEREADOR UM", "categoria": "vereador", "vereador_id": "parlamentar-1"}])
        self.assertEqual(por["MOC 2/2026"]["autores"][0]["categoria"], "outro")

    def test_limite_registra_amostra_e_escolhe_as_mais_recentes(self):
        col, saida, _ = self.tratar(limite=2)
        self.assertEqual([p["titulo"] for p in saida["proposicoes"]], ["MOC 2/2026", "IND 3/2026"])
        self.assertEqual(col.cobertura(), {"anos_coletados": [2026], "amostra": True, "limites": {"materias": 2, "sessoes": 15}})

    def test_cobertura_completa(self):
        col, _, _ = self.tratar()
        self.assertFalse(col.cobertura()["amostra"])

    def test_sessoes_presencas_e_url(self):
        _, saida, _ = self.tratar()
        reais = [s for s in saida["sessoes"] if not s["futura_na_coleta"]]
        self.assertEqual([(s["id"], s["tipo"]) for s in reais],
                         [("2026-03-05-1a-sessao-ordinaria", "Ordinária"), ("2026-03-05-1a-sessao-extraordinaria", "Extraordinária")])
        self.assertTrue(all(s["url"] == f"{DADOS}/VOTACOES_05_03_2026.html" and s["categoria"] == "plenaria" for s in reais))
        pres = {(p["sessao_id"], p["vereador_id"]): p["situacao"] for p in saida["presencas"]}
        self.assertEqual(pres[("2026-03-05-1a-sessao-ordinaria", "parlamentar-2")], "Sem registro de presença")
        self.assertEqual(pres[("2026-03-05-1a-sessao-extraordinaria", "parlamentar-2")], "Licença")

    def test_pauta_vem_das_votacoes_com_ementa_do_projeto_e_resultado_literal(self):
        _, saida, _ = self.tratar()
        extra = [p for p in saida["pautas"] if p["sessao_id"] == "2026-03-05-1a-sessao-extraordinaria"]
        self.assertEqual([p["materia"] for p in extra], ["PL 7 /2026 , DO EXECUTIVO", "IND 3/2026, do Ver. VEREADOR UM (AAA)", "Prorrogação da sessão"])
        self.assertEqual(extra[0]["resultado"], "Aprovado")
        self.assertEqual(extra[0]["ementa"], "Dispõe sobre algo fictício.")
        self.assertEqual((extra[0]["autor_categorias"], extra[0]["autores_vereadores_ids"]), ("executivo", ""))
        self.assertEqual((extra[1]["autor_categorias"], extra[1]["autores_vereadores_ids"]), ("vereador", "parlamentar-1"))
        self.assertIsNone(extra[2]["resultado"])
        self.assertEqual(extra[2]["autor_categorias"], "")

    def test_votos_so_das_votacoes_nominais_sem_deduzir(self):
        _, saida, _ = self.tratar()
        self.assertEqual([(v["parlamentar"], v["vereador_id"], v["voto"]) for v in saida["votos"]],
                         [("VEREADOR UM", "parlamentar-1", "Sim"), ("VEREADORA DOIS", "parlamentar-2", "Não"), ("EX VEREADOR", None, "Abstenção")])
        ids_pauta = {p["votacao_id"] for p in saida["pautas"] if p["votacao_id"]}
        self.assertEqual(ids_pauta, {v["votacao_id"] for v in saida["votos"]})
        self.assertEqual(len(ids_pauta), 1)

    def test_pauta_prevista_so_para_datas_futuras(self):
        _, saida, _ = self.tratar()
        futuras = [s for s in saida["sessoes"] if s["futura_na_coleta"]]
        self.assertEqual([(s["id"], s["data"]) for s in futuras], [("pauta-2", "2026-12-20")])
        linhas = [p for p in saida["pautas"] if p["sessao_id"] == "pauta-2"]
        self.assertEqual([(p["materia"], p["ementa"], p["resultado"]) for p in linhas],
                         [("PL 7/2026", "Dispõe sobre algo fictício.", None), ("PL 1/2000", None, None)])

    def test_comissoes_pelos_cargos_e_sem_mesa(self):
        _, saida, _ = self.tratar()
        self.assertEqual([(c["comissao"], c["membro"], c["cargo"], c["lista"], c["vereador_id"], c["inicio"], c["fim"]) for c in saida["comissoes"]],
                         [("COMISSÃO FICTÍCIA UM", "VEREADOR UM", "Presidente", "em_exercicio", "parlamentar-1", "2026-01-10", None),
                          ("COMISSÃO FICTÍCIA UM", "VEREADORA DOIS", "Membro", "atuou_no_ano", "parlamentar-2", "2025-03-01", "2026-02-01")])

    def test_sem_dados_url_nao_coleta_sessoes(self):
        cfg = config()
        del cfg["camara"]["splegis_dados_url"]
        col, saida, falso = self.tratar(cfg)
        self.assertEqual(saida["presencas"], [])
        self.assertEqual(saida["votos"], [])
        self.assertFalse([s for s in saida["sessoes"] if not s["futura_na_coleta"]])
        self.assertTrue(any("splegis_dados_url" in a for a in col.avisos))
        self.assertFalse([u for u in falso.pedidos if u.startswith(DADOS)])

    def test_limite_de_sessoes_usa_os_dias_mais_recentes(self):
        r = respostas()
        r[f"{DADOS}/Presencas.html"] = '<script>calendarEvents = ["05/3/2026","04/3/2026"];</script>'
        r[f"{DADOS}/PRESENCAS_04_03_2026.xml"] = PRESENCAS
        r[f"{DADOS}/VOTACOES_04_03_2026.xml"] = VOTACOES
        col, saida, falso = self.tratar(falso=Falso(r), limite_sessoes=1)
        self.assertEqual({s["data"] for s in saida["sessoes"] if not s["futura_na_coleta"]}, {"2026-03-05"})
        self.assertIn("sessoes", col.atingiu)
        self.assertFalse([u for u in falso.pedidos if "04_03_2026" in u])

    def test_arquivo_de_dia_ausente_e_avisado_sem_parar(self):
        falso = Falso(respostas(), {f"{DADOS}/VOTACOES_05_03_2026.xml": 404})
        col, saida, _ = self.tratar(falso=falso)
        self.assertEqual(saida["votos"], [])
        self.assertTrue(saida["presencas"])
        self.assertTrue(any("votações ausente" in a for a in col.avisos))

    def test_erro_do_servidor_interrompe_a_coleta(self):
        falso = Falso(respostas(), {f"{DADOS}/PRESENCAS_05_03_2026.xml": 503})
        with self.assertRaises(splegis.ColetaErro):
            self.tratar(falso=falso)

    def test_falhas_de_autoria_param_a_consulta_depois_de_tres(self):
        r = respostas()
        http = {u: 500 for u in r if "ProjetosAutoresJSON" in u}
        col, saida, falso = self.tratar(falso=Falso(r, http))
        self.assertTrue(all(p["autores"] == [] for p in saida["proposicoes"]))
        self.assertEqual(len([u for u in falso.pedidos if "ProjetosAutoresJSON" in u]), 3)


class Config(unittest.TestCase):
    def grava(self, cfg):
        d = tempfile.mkdtemp()
        caminho = os.path.join(d, "cidade.config.json")
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        return caminho

    def test_valido(self):
        self.assertEqual(splegis.carregar_config(self.grava(config()))["camara"]["splegis_ws_url"], WS)

    def test_ws_ausente_ou_invalido(self):
        cfg = config()
        del cfg["camara"]["splegis_ws_url"]
        with self.assertRaises(splegis.ColetaErro):
            splegis.carregar_config(self.grava(cfg))
        with self.assertRaises(splegis.ColetaErro):
            splegis.carregar_config(self.grava(config(splegis_ws_url="ftp://x")))
        with self.assertRaises(splegis.ColetaErro):
            splegis.carregar_config(self.grava(config(splegis_dados_url="nada")))


class Gravacao(unittest.TestCase):
    def test_grava_json_utf8(self):
        with tempfile.TemporaryDirectory() as d:
            splegis.gravar(d, {"vereadores": [{"nome": "Vereador Único"}]})
            with open(os.path.join(d, "vereadores.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f), [{"nome": "Vereador Único"}])


if __name__ == "__main__":
    unittest.main()
