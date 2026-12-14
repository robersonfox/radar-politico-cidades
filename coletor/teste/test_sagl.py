import json
import os
import sys
import tempfile
import unittest
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import sagl  # noqa: E402

BASE = "https://camara.exemplo.invalid"
CFG = {"camara": {"sagl_url": BASE, "url_base": BASE}, "data_coleta": "2026-06-01", "anos": [2026]}


def vereador(i, nome, partido, completo=None):
    return {"id": str(i), "nom_parlamentar": nome, "nom_completo": completo or nome, "nome_exibicao": nome, "partido_sigla": partido,
            "parlamentar_href": f"{BASE}/consultas/parlamentar/{i}"}


def materia(i, titulo, autores, data="2026-02-03", ementa="Dispõe sobre algo.\r\n"):
    return {"id": str(i), "title": titulo, "date": data, "description": ementa, "authorship": autores,
            "remoteUrl": f"{BASE}/consultas/materia/materia_mostrar_proc?cod_materia={i}"}


PARLAMENTAR = {"title": "Vereador Um", "description": "Parlamentar", "firstAuthor": True}
EXECUTIVO = {"title": "Prefeito Exemplo", "description": "Poder Executivo", "firstAuthor": True}

AGENDA = {
    "sessao": {"cod_sessao_plen": 7},
    "presenca_abertura": {"presentes": [], "faltas": [], "ausencias_justificadas": []},
    "presenca_ordem_dia": {"presentes": [{"cod_parlamentar": 10, "nom_parlamentar": "Vereador Um"},
                                         {"cod_parlamentar": 99, "nom_parlamentar": "Pessoa Fora"}],
                           "faltas": [{"cod_parlamentar": 11, "nom_parlamentar": "Vereadora Dois"}],
                           "ausencias_justificadas": [{"cod_parlamentar": 12, "nom_parlamentar": "Vereador Tres"}]},
    "presenca_encerramento": {"presentes": [], "faltas": [], "ausencias_justificadas": []},
    "expediente": [{"num_ordem": 1, "cod_materia": 100, "des_tipo_materia": "Requerimento", "num_ident_basica": 5, "ano_ident_basica": 2026,
                    "txt_ementa": "Requer algo.", "txt_observacao": "Requer algo.", "votacao": None,
                    "autores": [{"nom_autor_join": "Vereador Um"}], "links_sumula": [{"path": "/consultas/materia/materia_mostrar_proc?cod_materia=100"}]}],
    "ordem_dia": [{"num_ordem": 2, "cod_materia": 101, "des_tipo_materia": "Projeto de Lei Ordinária", "num_ident_basica": 9, "ano_ident_basica": 2026,
                   "txt_observacao": "Dispõe sobre algo.", "votacao": {"cod_votacao": 900, "nom_resultado": "Aprovado"},
                   "autores": [{"nom_autor_join": "Prefeito Exemplo"}], "links_sumula": []},
                  {"num_ordem": 1, "cod_materia": 102, "des_tipo_materia": "Requerimento", "num_ident_basica": 6, "ano_ident_basica": 2026,
                   "txt_observacao": "Requer outra coisa.", "votacao": {"cod_votacao": 901, "nom_resultado": "Rejeitado"},
                   "autores": [], "links_sumula": []}]}

VOTOS_P1 = {"pagina": 1, "total_paginas": 2, "ordenar": "data", "direcao": "desc", "itens": [
    {"cod_votacao": 900, "data": "05/03/2026", "votos": [{"nom_parlamentar": "Vereador Um", "voto": "Sim"},
                                                          {"nom_parlamentar": "Vereadora Dois", "voto": "Não"},
                                                          {"nom_parlamentar": "Pessoa Fora", "voto": "Sim"}]},
    {"cod_votacao": 555, "data": "05/03/2026", "votos": [{"nom_parlamentar": "Vereador Um", "voto": "Sim"}]}]}
VOTOS_P2 = {"pagina": 2, "total_paginas": 2, "ordenar": "data", "direcao": "desc", "itens": [
    {"cod_votacao": 901, "data": "05/03/2026", "votos": [{"nom_parlamentar": "Vereador Um", "voto": "Abstenção"}]}]}


def calendario(itens, has_next=False):
    return {"items": itens, "pagination": {"has_next": has_next}}


def sessao(i, extenso, titulo="1ª Reunião Ordinária", tipo="Ordinária", link=None):
    return {"cod_sessao_plen": i, "titulo_html": f"<b>{titulo}</b>", "data_extenso": extenso, "hora_inicio": "15h00", "nom_sessao_tipo": tipo,
            "title_link": link, "actions": {"video": None}}


def dados():
    return {
        ("@@vereadores", (("op", "init"),)): {"grupos": {"titulares": [vereador(10, "Vereador Um", "AAA", "Fulano da Silva Exemplo"), vereador(11, "Vereadora Dois", "BBB")],
                                          "suplentes": [vereador(12, "Vereador Tres", "CCC")],
                                          "inativos": [vereador(11, "Vereadora Dois", "BBB")]}},
        ("@@materias", ()): {"filtros": {"tipo": [{"id": "10", "title": "Projeto de Lei Ordinária"}, {"id": "3", "title": "Requerimento"}]}},
        ("@@materias", (("ano", 2026), ("tipo", "10"))): {"items": [
            materia(101, "Projeto de Lei Ordinária nº 9/2026", [EXECUTIVO]),
            materia(103, "Projeto de Lei Ordinária nº 10/2026", [PARLAMENTAR, {"title": "Autor Sem Cadastro", "description": "Parlamentar"}])],
            "pagination": {"has_next": False, "total": 2}},
        ("@@materias", (("ano", 2026), ("tipo", "3"))): {"items": [
            materia(100, "Requerimento nº 5/2026", [PARLAMENTAR], ementa="Requer algo.")], "pagination": {"has_next": False, "total": 1}},
        ("@@materias/101", ()): {"processing": [{"title": "Recebimento", "last": False}, {"title": "Aprovada", "last": True}]},
        ("@@materias/103", ()): {"processing": []},
        ("@@materias/100", ()): {"processing": [{"title": "Protocolada", "last": True}]},
        ("@@normas", ()): {"filtros": {"tipo": [{"id": "1", "title": "Lei Ordinária"}]}},
        ("@@normas", (("ano", 2026), ("tipo", "1"))): {"items": [
            {"id": "50", "title": "Lei Ordinária nº 77/2026", "numNorma": "77", "anoNorma": 2026, "dataNormaBr": "01/03/2026",
             "ementa": "Institui algo.", "urlConsulta": f"{BASE}/consultas/norma_juridica/norma_juridica_mostrar_proc?cod_norma=50"},
            {"id": "51", "title": "Lei Ordinária nº 78/2026", "numNorma": "78", "anoNorma": 2026, "dataNormaBr": "02/03/2026",
             "ementa": "Institui outra coisa.", "urlConsulta": f"{BASE}/consultas/norma_juridica/norma_juridica_mostrar_proc?cod_norma=51"}]},
        ("@@normas/50", ()): {"status": "Em vigor", "materia": [{"autoria": [{"title": "Prefeito Exemplo"}]}]},
        ("@@normas/51", ()): {"status": "Em vigor", "materia": []},
        ("@@calendario_sessao", (("ano_sessao_sel", 2026), ("op", "init"), ("ordem_data", "desc"), ("page", 1))): calendario([
            sessao(8, "05 de setembro de 2026", "Futura"),
            sessao(7, "05 de março de 2026", link=f"{BASE}/consultas/sessao_plenaria/agenda?cod_sessao_plen=7"),
            sessao(6, "01 de fevereiro de 2026", "Solene", "Solene")]),
        ("@@agenda_sessao", (("cod_sessao_plen", 7),)): AGENDA,
        ("@@agenda_sessao", (("cod_sessao_plen", 6),)): {"sessao": {}, "expediente": [], "ordem_dia": []},
        ("@@votacao_nominal_materias_relatorio_json", (("ano", "2026"), ("format", "json"), ("pagina", 1))): VOTOS_P1,
        ("@@votacao_nominal_materias_relatorio_json", (("ano", "2026"), ("format", "json"), ("pagina", 2))): VOTOS_P2,
        ("@@comissoes", ()): {"items": [{"id": "1"}, {"id": "2"}]},
        ("@@comissoes/1", ()): {
            "title": "Comissão X", "tipo": "Permanente", "composicao_periodo_effective": 5,
            "composicao_periodos": [{"id": 5, "start": "2025-02-01", "end": "2026-12-31"}],
            "items": [{"id": "10", "nom_parlamentar": "Vereador Um", "cargo": "Presidente", "ativo": True, "dat_designacao": "01/02/2025", "dat_desligamento": ""},
                      {"id": "11", "nom_parlamentar": "Vereadora Dois", "cargo": "Membro", "ativo": False, "dat_designacao": "01/02/2025", "dat_desligamento": "10/03/2026"}],
            "reunioes": {"items": [{"id": "3", "title": "2ª Reunião Extraordinária", "data": "2026-03-06", "hora_abertura": "10:00"},
                                   {"id": "4", "title": "3ª Reunião Ordinária", "data": "2026-09-06", "hora_abertura": "10:00"},
                                   {"id": "5", "title": "1ª Reunião Ordinária", "data": "2025-03-06", "hora_abertura": "10:00"}]}},
        ("@@comissoes/2", ()): {
            "title": "Comissão Y", "tipo": "Especial", "composicao_periodo_effective": 6,
            "composicao_periodos": [{"id": 6, "start": "2021-02-01", "end": "2024-12-31"}],
            "items": [{"id": "10", "nom_parlamentar": "Vereador Um", "cargo": "Membro", "ativo": True}],
            "reunioes": {"items": [{"id": "9", "title": "1ª Reunião Ordinária", "data": "2026-03-07", "hora_abertura": "09:00"}]}},
    }


class Falso:
    """Cliente simulado: sem rede, sem pausa."""
    def __init__(self, respostas=None):
        self.respostas = respostas or dados()
        self.chamadas = []

    def get(self, path, params=None):
        params = {k: v for k, v in (params or {}).items() if not (path == "@@materias" and k in ("page", "page_size"))}
        chave = (path, tuple(sorted(params.items())))
        self.chamadas.append(chave)
        if chave not in self.respostas:
            raise AssertionError(f"requisição inesperada: {chave}")
        return self.respostas[chave]


def coleta(**kw):
    detalhar = kw.pop("detalhar", False)
    col = sagl.Coleta(Falso(kw.pop("respostas", None)), kw.pop("cfg", CFG), kw.pop("anos", [2026]), detalhar=detalhar, **kw)
    return col, col.tratar()


class FuncoesTeste(unittest.TestCase):
    def test_data_extenso(self):
        self.assertEqual(sagl.data_extenso("31 de março de 2026"), "2026-03-31")
        self.assertEqual(sagl.data_extenso("05 de Setembro de 2026"), "2026-09-05")
        self.assertIsNone(sagl.data_extenso("sem data"))

    def test_hora_e_data_br(self):
        self.assertEqual(sagl.hora("09h23"), "09:23")
        self.assertEqual(sagl.hora("10:00"), "10:00")
        self.assertIsNone(sagl.hora(""))
        self.assertEqual(sagl.data_br("06/12/2026"), "2026-12-06")
        self.assertIsNone(sagl.data_br(""))

    def test_numero_e_partilha(self):
        self.assertEqual(sagl.numero_do_titulo("Projeto de Lei Ordinária nº 504/2025"), 504)
        self.assertIsNone(sagl.numero_do_titulo("Sem número"))
        self.assertEqual([sagl.partilha(10, 4), sagl.partilha(1, 5), sagl.partilha(7, 1)], [3, 1, 7])

    def test_categoria_do_autor(self):
        self.assertEqual(sagl.categoria_do_autor("Prefeito Exemplo", "Poder Executivo"), "executivo")
        self.assertEqual(sagl.categoria_do_autor("Mesa Diretora"), "mesa_diretora")
        self.assertEqual(sagl.categoria_do_autor("Comissão de Legislação"), "comissao")
        self.assertEqual(sagl.categoria_do_autor("Fulano", "Parlamentar"), "outro")

    def test_situacao_usa_a_ultima_tramitacao(self):
        self.assertEqual(sagl.situacao_da_materia({"processing": [{"title": "A", "last": False}, {"title": "B", "last": True}]}), "B")
        self.assertEqual(sagl.situacao_da_materia({"processing": [{"title": "A"}, {"title": "B"}]}), "A")
        self.assertEqual(sagl.situacao_da_materia({}), "")

    def test_presencas_usa_o_primeiro_registro_com_lista(self):
        agenda = {"presenca_abertura": {"presentes": [], "faltas": [], "ausencias_justificadas": []},
                  "presenca_ordem_dia": {"presentes": [{"cod_parlamentar": 1, "nom_parlamentar": "A"}], "faltas": [{"cod_parlamentar": 2, "nom_parlamentar": "B"}]},
                  "presenca_encerramento": {"presentes": [{"cod_parlamentar": 3, "nom_parlamentar": "C"}]}}
        self.assertEqual(sagl.presencas_da_agenda(agenda), [(1, "A", "Presente"), (2, "B", "Ausente")])
        self.assertEqual(sagl.presencas_da_agenda({}), [])


class VereadoresTeste(unittest.TestCase):
    def test_todos_os_grupos_sem_duplicar_e_so_nome_partido_url(self):
        col, s = coleta()
        self.assertEqual([v["id"] for v in s["vereadores"]], ["vereador-10", "vereador-11", "vereador-12"])
        self.assertEqual(set(s["vereadores"][0]), {"id", "nome_parlamentar", "partido", "url"})
        self.assertEqual(s["vereadores"][0]["partido"], "AAA")

    def test_resposta_sem_grupos_interrompe(self):
        respostas = dados()
        respostas[("@@vereadores", (("op", "init"),))] = {"outra": 1}
        with self.assertRaises(sagl.ColetaErro):
            coleta(respostas=respostas)


class ProposicoesTeste(unittest.TestCase):
    def test_grupo_origem_autores_e_ementa_literal(self):
        col, s = coleta()
        p = {x["id"]: x for x in s["proposicoes"]}
        self.assertEqual(p["101"]["grupo"], "projeto")
        self.assertEqual(p["101"]["origem"], "Executivo")
        self.assertEqual(p["101"]["ementa"], "Dispõe sobre algo.")
        self.assertEqual(p["101"]["numero"], 9)
        self.assertEqual(p["100"]["grupo"], "outro")
        self.assertEqual(p["103"]["origem"], "Legislativo")
        self.assertEqual([(a["categoria"], a["vereador_id"]) for a in p["103"]["autores"]], [("vereador", "vereador-10"), ("outro", None)])

    def test_situacao_vazia_sem_detalhar_e_preenchida_com_detalhar(self):
        col, s = coleta()
        self.assertEqual({x["situacao"] for x in s["proposicoes"] if x["grupo"] != "norma"}, {""})
        self.assertNotIn(("@@materias/101", ()), col.c.chamadas)
        col, s = coleta(detalhar=True)
        p = {x["id"]: x for x in s["proposicoes"]}
        self.assertEqual((p["101"]["situacao"], p["103"]["situacao"], p["100"]["situacao"]), ("Aprovada", "", "Protocolada"))

    def test_normas_trazem_situacao_e_origem_da_materia(self):
        col, s = coleta()
        n = {x["id"]: x for x in s["proposicoes"]}
        self.assertEqual((n["norma-50"]["grupo"], n["norma-50"]["situacao"], n["norma-50"]["origem"]), ("norma", "Em vigor", "Executivo"))
        self.assertEqual(n["norma-50"]["data_protocolo"], "2026-03-01")
        self.assertEqual(n["norma-50"]["numero"], 77)
        self.assertEqual(n["norma-51"]["origem"], "Legislativo")
        self.assertTrue(any("sem matéria de origem" in a for a in col.avisos))

    def test_limite_divide_entre_tipos_e_marca_amostra(self):
        col, s = coleta(limite=2, limite_normas=1)
        ids = [x["id"] for x in s["proposicoes"]]
        self.assertEqual(ids, ["101", "100", "norma-50"])
        self.assertTrue(col.cobertura()["amostra"])

    def test_limites_altos_nao_sao_amostra(self):
        col, s = coleta(limite=100, limite_sessoes=100, limite_normas=100, limite_comissoes=100)
        self.assertFalse(col.cobertura()["amostra"])
        self.assertEqual(col.cobertura()["limites"], {"materias": 100, "sessoes": 100, "normas": 100, "comissoes": 100})


class SessoesTeste(unittest.TestCase):
    def setUp(self):
        self.col, self.s = coleta()

    def test_ignora_futuras_e_monta_url_quando_o_calendario_nao_traz(self):
        plen = {x["id"]: x for x in self.s["sessoes"] if x["categoria"] == "plenaria"}
        self.assertEqual(set(plen), {6, 7})
        self.assertEqual(plen[7]["titulo"], "1ª Reunião Ordinária")
        self.assertEqual((plen[7]["data"], plen[7]["hora"], plen[7]["tipo"]), ("2026-03-05", "15:00", "Ordinária"))
        self.assertEqual(plen[6]["url"], f"{BASE}/consultas/sessao_plenaria/agenda_sessao_plen_mostrar_proc?cod_sessao_plen=6")
        self.assertTrue(all(x["futura_na_coleta"] is False for x in self.s["sessoes"]))

    def test_presenca_registrada_como_a_camara_publica(self):
        linhas = {(p["nome_completo"], p["situacao"], p["vereador_id"]) for p in self.s["presencas"]}
        self.assertEqual(linhas, {("Vereador Um", "Presente", "vereador-10"), ("Pessoa Fora", "Presente", None),
                                  ("Vereadora Dois", "Ausente", "vereador-11"), ("Vereador Tres", "Ausência justificada", "vereador-12")})

    def test_pauta_blocos_ordem_autoria_e_resultado(self):
        pautas = [(p["bloco"], p["ordem"], p["materia"], p["resultado"], p["votacao_id"]) for p in self.s["pautas"]]
        self.assertEqual(pautas, [("apresentacao", 1, "Requerimento nº 5/2026", None, None),
                                  ("discussao_votacao", 1, "Requerimento nº 6/2026", "Rejeitado", 901),
                                  ("discussao_votacao", 2, "Projeto de Lei Ordinária nº 9/2026", "Aprovado", 900)])
        pl = self.s["pautas"][2]
        self.assertEqual((pl["autor_categorias"], pl["autores_vereadores_ids"], pl["ementa"]), ("executivo", "", "Dispõe sobre algo."))
        self.assertEqual(self.s["pautas"][0]["autores_vereadores_ids"], "vereador-10")
        self.assertEqual(pl["documento_url"], f"{BASE}/consultas/materia/materia_mostrar_proc?cod_materia=101")

    def test_item_sem_materia_e_sem_link_fica_sem_documento_url(self):
        col, _ = coleta()
        linha = col.pauta(7, "apresentacao", {"num_ordem": 1, "enunciado": "Leitura de correspondências", "autores": []})
        self.assertIsNone(linha["documento_url"])

    def test_limite_de_sessoes_fica_com_as_mais_recentes_e_marca_amostra(self):
        col, s = coleta(limite_sessoes=1)
        self.assertEqual([x["id"] for x in s["sessoes"] if x["categoria"] == "plenaria"], [7])
        self.assertTrue(col.cobertura()["amostra"])

    def test_pagina_o_calendario_ate_atingir_o_limite(self):
        respostas = dados()
        chave = ("@@calendario_sessao", (("ano_sessao_sel", 2026), ("op", "init"), ("ordem_data", "desc"), ("page", 1)))
        respostas[chave] = calendario([sessao(8, "05 de setembro de 2026", "Futura")], has_next=True)
        respostas[chave[:1] + (chave[1][:3] + (("page", 2),),)] = calendario([sessao(7, "05 de março de 2026")], has_next=False)
        col, s = coleta(respostas=respostas, limite_sessoes=1)
        self.assertEqual([x["id"] for x in s["sessoes"] if x["categoria"] == "plenaria"], [7])
        self.assertFalse(any(c[0] == "@@agenda_sessao" and c[1] == (("cod_sessao_plen", 6),) for c in col.c.chamadas))


class VotosTeste(unittest.TestCase):
    def test_liga_votos_pela_votacao_da_pauta_e_descarta_o_resto(self):
        col, s = coleta()
        self.assertEqual({v["votacao_id"] for v in s["votos"]}, {900, 901})
        v = {(x["votacao_id"], x["parlamentar"]): x for x in s["votos"]}
        self.assertEqual(v[(900, "Vereador Um")]["voto"], "Sim")
        self.assertEqual(v[(900, "Vereador Um")]["vereador_id"], "vereador-10")
        self.assertEqual(v[(900, "Vereador Um")]["materia"], "Projeto de Lei Ordinária nº 9/2026")
        self.assertEqual(v[(900, "Vereador Um")]["sessao_id"], 7)
        self.assertIsNone(v[(900, "Pessoa Fora")]["vereador_id"])
        self.assertEqual(v[(901, "Vereador Um")]["voto"], "Abstenção")

    def test_para_de_paginar_quando_acha_todas_as_votacoes(self):
        respostas = dados()
        respostas[("@@votacao_nominal_materias_relatorio_json", (("ano", "2026"), ("format", "json"), ("pagina", 1)))] = {
            **VOTOS_P1, "itens": VOTOS_P1["itens"] + [{"cod_votacao": 901, "data": "03/03/2026", "votos": []}]}
        col, s = coleta(respostas=respostas)
        self.assertFalse(any(c[1] and ("pagina", 2) in c[1] for c in col.c.chamadas))

    def test_sem_votos_nominais_avisa(self):
        respostas = dados()
        respostas[("@@votacao_nominal_materias_relatorio_json", (("ano", "2026"), ("format", "json"), ("pagina", 1)))] = {
            "pagina": 1, "total_paginas": 1, "itens": []}
        col, s = coleta(respostas=respostas)
        self.assertEqual(s["votos"], [])
        self.assertTrue(any("nenhum voto nominal" in a for a in col.avisos))

    def test_pagina_ignorada_pela_api_interrompe_com_aviso(self):
        respostas = dados()
        respostas[("@@votacao_nominal_materias_relatorio_json", (("ano", "2026"), ("format", "json"), ("pagina", 2)))] = VOTOS_P1
        respostas[("@@votacao_nominal_materias_relatorio_json", (("ano", "2026"), ("format", "json"), ("pagina", 1)))] = {
            **VOTOS_P1, "itens": [VOTOS_P1["itens"][1]]}
        col, s = coleta(respostas=respostas)
        self.assertEqual(s["votos"], [])
        self.assertTrue(any("não paginou" in a for a in col.avisos))

    def test_para_de_paginar_quando_a_pagina_ja_e_anterior_as_sessoes(self):
        respostas = dados()
        respostas[("@@votacao_nominal_materias_relatorio_json", (("ano", "2026"), ("format", "json"), ("pagina", 1)))] = {
            **VOTOS_P1, "itens": [{"cod_votacao": 555, "data": "01/03/2026", "votos": []}]}
        col, s = coleta(respostas=respostas)
        self.assertEqual(s["votos"], [])
        self.assertFalse(any(c[1] and ("pagina", 2) in c[1] for c in col.c.chamadas))


class ComissoesTeste(unittest.TestCase):
    def setUp(self):
        self.col, self.s = coleta()

    def test_composicao_do_periodo_que_cobre_o_ano(self):
        linhas = {(c["comissao"], c["membro"]): c for c in self.s["comissoes"]}
        self.assertEqual(set(linhas), {("Comissão X", "Vereador Um"), ("Comissão X", "Vereadora Dois")})
        um, dois = linhas[("Comissão X", "Vereador Um")], linhas[("Comissão X", "Vereadora Dois")]
        self.assertEqual((um["ano_referencia"], um["cargo"], um["lista"], um["tipo_comissao"], um["inicio"], um["fim"]),
                         (2026, "Presidente", "em_exercicio", "Permanente", "2025-02-01", None))
        self.assertEqual((dois["lista"], dois["fim"], dois["vereador_id"]), ("atuou_no_ano", "2026-03-10", "vereador-11"))

    def test_reunioes_so_de_comissao_com_composicao_e_ate_a_coleta(self):
        reunioes = [x for x in self.s["sessoes"] if x["categoria"] == "comissao"]
        self.assertEqual([x["id"] for x in reunioes], ["reuniao-3"])
        self.assertEqual((reunioes[0]["comissao"], reunioes[0]["tipo"], reunioes[0]["hora"]), ("Comissão X", "Extraordinária", "10:00"))
        self.assertEqual(reunioes[0]["titulo"], "2ª Reunião Extraordinária - Comissão X")
        self.assertTrue(any("descartada" in a for a in self.col.avisos))

    def test_limite_de_comissoes(self):
        col, s = coleta(limite_comissoes=1)
        self.assertEqual({c["comissao"] for c in s["comissoes"]}, {"Comissão X"})
        self.assertTrue(col.cobertura()["amostra"])


class ConfigTeste(unittest.TestCase):
    def carregar(self, camara):
        with tempfile.TemporaryDirectory() as d:
            caminho = os.path.join(d, "c.json")
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump({"camara": camara, "data_coleta": "2026-06-01", "anos": [2026]}, f)
            return sagl.carregar_config(caminho)

    def test_sagl_url_tem_prioridade_e_cai_para_url_base(self):
        self.assertEqual(self.carregar({"sagl_url": "https://dados.exemplo.invalid/", "url_base": BASE})["camara"]["sagl_url"], "https://dados.exemplo.invalid")
        self.assertEqual(self.carregar({"url_base": BASE + "/"})["camara"]["sagl_url"], BASE)

    def test_sem_endereco_valido_falha(self):
        with self.assertRaises(sagl.ColetaErro):
            self.carregar({"url_base": "camara"})


class ClienteTeste(unittest.TestCase):
    def novo(self, pasta, respostas, max_requisicoes=300):
        self.urls = []
        self.pausas = []

        def abrir(url):
            self.urls.append(url)
            r = respostas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r if isinstance(r, str) else json.dumps(r)
        return sagl.Cliente(BASE + "/", pasta, abrir=abrir, dormir=self.pausas.append, max_requisicoes=max_requisicoes)

    def test_cache_evita_repetir_requisicao(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [{"a": 1}])
            self.assertEqual(c.get("@@x", {"ano": 2026}), {"a": 1})
            self.assertEqual(c.get("@@x", {"ano": 2026}), {"a": 1})
            self.assertEqual((len(self.urls), c.requisicoes, c.do_cache), (1, 1, 1))
            self.assertEqual(self.urls[0], f"{BASE}/@@x?ano=2026")

    def test_pausa_minima_de_dois_segundos(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [{}, {}])
            c.get("x")
            c.get("y")
            self.assertTrue(self.pausas and self.pausas[0] > 1.5)

    def test_teto_de_requisicoes(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [{}, {}], max_requisicoes=1)
            c.get("x")
            with self.assertRaises(sagl.ColetaErro):
                c.get("y")

    def test_erro_4xx_para_sem_nova_tentativa(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, [urllib.error.HTTPError(BASE, 403, "proibido", {}, None), {}])
            with self.assertRaises(sagl.ColetaErro):
                c.get("x")
            self.assertEqual(len(self.urls), 1)

    def test_erro_5xx_repete_ate_tres_vezes_e_para(self):
        with tempfile.TemporaryDirectory() as d:
            erro = urllib.error.HTTPError(BASE, 503, "indisponível", {}, None)
            c = self.novo(d, [erro, erro, erro])
            with self.assertRaises(sagl.ColetaErro):
                c.get("x")
            self.assertEqual(len(self.urls), 3)

    def test_resposta_que_nao_e_json_para_e_nao_entra_no_cache(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.novo(d, ["<html>verificação</html>"])
            with self.assertRaises(sagl.ColetaErro):
                c.get("x")
            self.assertEqual(os.listdir(d), [])


if __name__ == "__main__":
    unittest.main()
