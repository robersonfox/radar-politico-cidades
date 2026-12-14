import os
import ssl
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import rails_votacoes as rv  # noqa: E402

BASE = "https://camara.exemplo.invalid"
VOTOS = "https://votacoes.camara.exemplo.invalid"
CFG = {"camara": {"url_base": BASE}, "anos": [2026], "data_coleta": "2026-03-20"}

VEREADORES = """<main><ul id="titulares">
<li class="column vereador"><a href="/vereadores/vereador-um"><img src="x.jpg"><h2>Vereador Um (PSD)</h2></a></li>
<li class="column vereador"><a href="/vereadores/vereadora-dois"><h2>Vereadora Dois (Republicanos)</h2></a></li>
<li class="column vereador"><a href="#"><h2>Vereador Tres (PT)</h2><span class="label">Substituindo Fulano</span></a></li>
</ul><ul id="suplentes"><li class="column vereador"><a href="/vereadores/vereador-um"><h2>Vereador Um (PSD)</h2></a></li></ul></main>"""


def lista_sessoes(itens):
    corpo = "".join(f"""<article class="item"><div class="content"><div class="description"><dl><dd>{t}</dd><dd>1ª Sessão Legislativa</dd>
<dd>Legislatura Exemplo</dd><dd>Segunda-feira, {d} {h}</dd></dl></div><div class="extra"><a class="ui button" href="{u}">Documentos</a></div></div></article>"""
                    for u, t, d, h in itens)
    return f'<div class="lista"><section class="ui relaxed divided items">{corpo}</section></div>'


def sessao(titulo, data, hora, pauta):
    return f"""<div id="conteudo"><h1 class="ui header">{titulo} {data}</h1>
<dl><dd>{titulo}</dd><dd>1ª Sessão Legislativa</dd><dd>Segunda-feira, {data} {hora}</dd></dl>
<section id="conteudo_livre"><p>PROPOSIÇÕES APRESENTADAS À MESA</p>{pauta}</section></div>"""


PAUTA = """
<p>DISCUSSÃO GERAL E VOTAÇÃO NOMINAL
<br />1.&nbsp;&nbsp;PROC. Nº 0010/26 – VETO PARCIAL ao PROJETO DE LEI DO LEGISLATIVO Nº 001/26, de autoria do Ver. Vereador Um, que denomina Rua Exemplo o logradouro fictício. (SEI 000.00001/2026-01)
<br />Pareceres:
<br />- da CCJ. Relator Ver. Vereador Tres: pela manutenção do Veto Parcial.</p>
<p>PROC. Nº 0020/26 – PROJETO DE LEI COMPLEMENTAR DO EXECUTIVO Nº 002/26, que altera o artigo fictício. (SEI 000.00002/2026-02)</p>
<p>3. PROC. Nº 0030/26 – PROJETO DE LEI DO LEGISLATIVO Nº 003/26, de autoria dos Vers. Vereador Um, Vereadora Dois e Vereador Tres, que institui a Semana Exemplo.</p>
<p>REQUERIMENTO - VOTAÇÃO
<br />4. REQ. Nº 005/26 – (Proc. nº 0040/26 – Verª Vereadora Dois) – requer seja encaminhada Moção fictícia.</p>
<p>Observação: apresentados na sessão anterior.</p>
"""

PROCESSO = """<main><div><h1 class="ui header">Processo 00010/26</h1>
<h2 class="ui header">PROC. Nº 00010/26 - PLE 001/26<p class="ui sub header">000.00001/2026-01 - DISPÕE SOBRE ASSUNTO FICTÍCIO.</p></h2>
<div class="tab"><dl class="dados"><dt>Processo:</dt><dd>00010/26</dd><dt>Data da Abertura:</dt><dd>10/02/2026</dd>
<dt>Autores</dt><dd>GOVERNO MUNICIPAL</dd><dt>Situação:</dt><dd>EM TRAMITAÇÃO</dd></dl></div></div></main>"""

CAB1 = ("Projeto: PLL 001/26 - PROC. 0010/26 - VETO PARCIAL - Data de votação: 02/03/2026 - Autoria: Ver. Vereador Um - "
        "Resultado: Rejeitado - Horário de início: 16:30:24  - Horário de término: 16:32:45 - "
        "Link para projeto: http://camara.exemplo.invalid/processos/777")
CAB2 = ("Projeto: PLE 002/26 - PROC. 0020/26 - Data de votação: 02/03/2026 - Autoria: GOVERNO MUNICIPAL - "
        "Resultado: Aprovado - Horário de início: 17:00:00  - Horário de término: 17:02:00 - "
        "Link para projeto: http://camara.exemplo.invalid/processos/778")
CSV = (f'﻿Vereador,Partido,"{CAB1}","{CAB2}"\n'
       "Vereador Um,PSD,Sim,Não\n"
       "Vereadora Dois,REPUBLICANOS,Não,Não votou\n"
       "Vereador Tres,PT,Em licença ou afastado,Sim\n"
       "Suplente Fora,N/A,Suplente fora da vereança,Suplente fora da vereança\n"
       "Pessoa Desconhecida,XX,Sim,Sim\n")
CSV_SEM_NOMINAL = CSV.replace("Sim,Não\n", "Em licença ou afastado,Em licença ou afastado\n").replace("Não,Não votou\n", "Em licença ou afastado,Em licença ou afastado\n") \
    .replace("Em licença ou afastado,Sim\n", "Em licença ou afastado,Em licença ou afastado\n").replace("Sim,Sim\n", "Suplente fora da vereança,Suplente fora da vereança\n")


class Falso:
    def __init__(self, paginas=None):
        self.paginas = paginas or {
            BASE + "/vereadores": VEREADORES,
            BASE + "/sessoes_plenarias": lista_sessoes([
                ("/sessoes_plenarias/30", "3ª Sessão Ordinária", "30/03/2026", "14:00 / 14:10"),
                ("/sessoes_plenarias/20", "2ª Sessão Ordinária", "02/03/2026", "14:00 / 14:10"),
                ("/sessoes_plenarias/10", "1ª Sessão Extraordinária", "02/03/2026", "9:00")]),
            BASE + "/sessoes_plenarias?filtros=true&data=30%2F03%2F2026": lista_sessoes([
                ("/sessoes_plenarias/30", "3ª Sessão Ordinária", "30/03/2026", "14:00 / 14:10")]),
            BASE + "/sessoes_plenarias?filtros=true&data=02%2F03%2F2026": lista_sessoes([
                ("/sessoes_plenarias/20", "2ª Sessão Ordinária", "02/03/2026", "14:00 / 14:10"),
                ("/sessoes_plenarias/10", "1ª Sessão Extraordinária", "02/03/2026", "9:00"),
                ("/sessoes_plenarias/11", "2ª Sessão Extraordinária", "02/03/2026", "18:00")]),
            BASE + "/sessoes_plenarias/11": sessao("2ª Sessão Extraordinária", "02/03/2026", "18:00", ""),
            BASE + "/sessoes_plenarias/30": sessao("3ª Sessão Ordinária", "30/03/2026", "14:00", "<p>PROC. Nº 0050/26 – PROJETO DE LEI DO LEGISLATIVO Nº 009/26, de autoria do Ver. Vereador Um, que dispõe sobre algo.</p>"),
            BASE + "/sessoes_plenarias/20": sessao("2ª Sessão Ordinária", "02/03/2026", "14:00", PAUTA),
            BASE + "/sessoes_plenarias/10": sessao("1ª Sessão Extraordinária", "02/03/2026", "9:00", ""),
            VOTOS + "/votacoes/por_periodo?format=csv&mes=3&ano=2026": CSV,
            BASE + "/processos/777": PROCESSO,
            BASE + "/processos/778": PROCESSO.replace("PLE 001/26", "PLE 002/26"),
        }
        self.requisicoes, self.max, self.somente_cache, self.do_cache = 0, 1000, False, 0
        self.pedidas = []

    def get(self, url):
        self.pedidas.append(url)
        if url not in self.paginas:
            raise rv.ColetaErro(f"HTTP 404 em {url}")
        return self.paginas[url]


class ParsersTeste(unittest.TestCase):
    def test_vereadores_sem_repetir_e_sem_perfil_quando_substituto(self):
        v = rv.parse_vereadores(VEREADORES)
        self.assertEqual([(x["nome_parlamentar"], x["partido"], x["url"]) for x in v], [
            ("Vereador Um", "PSD", "/vereadores/vereador-um"), ("Vereadora Dois", "REPUBLICANOS", "/vereadores/vereadora-dois"),
            ("Vereador Tres", "PT", "/vereadores")])

    def test_lista_de_sessoes(self):
        s = rv.parse_lista_sessoes(lista_sessoes([("/sessoes_plenarias/20", "2ª Sessão Ordinária", "02/03/2026", "9:00 / 9:10")]))
        self.assertEqual(s, [{"url": "/sessoes_plenarias/20", "titulo": "2ª Sessão Ordinária", "data": "2026-03-02", "hora": "09:00"}])

    def test_tipo_da_sessao(self):
        self.assertEqual(rv.tipo_da_sessao("48ª Sessão Extraordinária"), "Extraordinária")

    def test_itens_da_pauta(self):
        veto = rv.parse_item_pauta("1. PROC. Nº 0010/26 – VETO PARCIAL ao PROJETO DE LEI Nº 001/26, de autoria do Ver. Vereador Um, que denomina Rua Exemplo. (SEI 000.00001/2026-01)")
        self.assertEqual(veto, {"processo": "0010/26", "materia": "VETO PARCIAL ao PROJETO DE LEI Nº 001/26",
                                "autoria_original": "do Ver. Vereador Um", "ementa": "que denomina Rua Exemplo."})
        executivo = rv.parse_item_pauta("PROC. Nº 0020/26 – PROJETO DE LEI COMPLEMENTAR DO EXECUTIVO Nº 002/26, que altera o artigo.")
        self.assertEqual((executivo["autoria_original"], executivo["ementa"]), (None, "que altera o artigo."))
        req = rv.parse_item_pauta("4. REQ. Nº 005/26 – (Proc. nº 0040/26 – Verª Vereadora Dois) – requer Moção fictícia.")
        self.assertEqual(req, {"processo": "0040/26", "materia": "REQ. Nº 005/26", "autoria_original": "Verª Vereadora Dois",
                               "ementa": "requer Moção fictícia."})
        self.assertIsNone(rv.parse_item_pauta("Pareceres:"))

    def test_sessao_blocos_e_ordem(self):
        d = rv.parse_sessao(sessao("2ª Sessão Ordinária", "02/03/2026", "14:00", PAUTA))
        self.assertEqual((d["data"], d["hora"]), ("2026-03-02", "14:00"))
        self.assertEqual([(m["ordem"], m["processo"]) for m in d["materias"]], [(1, "0010/26"), (2, "0020/26"), (3, "0030/26"), (4, "0040/26")])
        self.assertEqual({m["bloco"] for m in d["materias"]}, {"discussao_votacao"})

    def test_bloco_apresentacao_vem_do_cabecalho_em_maiusculas(self):
        d = rv.parse_sessao(sessao("1ª Sessão", "02/03/2026", "14:00", "<p>PROC. Nº 0001/26 – INDICAÇÃO Nº 1/26, de autoria do Ver. Vereador Um, que indica algo.</p>"))
        self.assertEqual(d["materias"][0]["bloco"], "apresentacao")

    def test_processo(self):
        d = rv.parse_processo(PROCESSO)
        self.assertEqual((d["titulo"], d["sigla"], d["ementa"], d["abertura"], d["autores"], d["situacao"]), (
            "PROC. Nº 00010/26 - PLE 001/26", "PLE 001/26", "DISPÕE SOBRE ASSUNTO FICTÍCIO.", "2026-02-10", "GOVERNO MUNICIPAL", "EM TRAMITAÇÃO"))

    def test_grupo_e_numero_pela_sigla(self):
        self.assertEqual([rv.grupo_da_sigla(s) for s in ("PLL 001/26", "PLCE 019/25", "PR 092/26", "REQ 001/26", "")],
                         ["projeto", "projeto", "projeto", "outro", "outro"])
        self.assertEqual(rv.numero_de_sigla("PLCE 019/25"), 19)

    def test_csv_votos_so_o_que_a_camara_registra(self):
        v = rv.parse_votacoes_csv(CSV)
        self.assertEqual(len(v), 2)
        self.assertEqual((v[0]["titulo"], v[0]["data"], v[0]["inicio"], v[0]["resultado"], v[0]["processo"], v[0]["processo_id"]),
                         ("PLL 001/26 - PROC. 0010/26 - VETO PARCIAL", "2026-03-02", "16:30:24", "Rejeitado", "0010/26", 777))
        self.assertEqual([(x["parlamentar"], x["voto"]) for x in v[0]["votos"]],
                         [("Vereador Um", "Sim"), ("Vereadora Dois", "Não"), ("Pessoa Desconhecida", "Sim")])
        self.assertEqual([x["voto"] for x in v[1]["votos"]], ["Não", "Não votou", "Sim", "Sim"])

    def test_decodificar_latin1_e_utf8(self):
        self.assertEqual(rv.decodificar("Não".encode("latin-1")), "Não")
        self.assertEqual(rv.decodificar("﻿Não".encode("utf-8")), "Não")

    def test_id_da_votacao_e_estavel(self):
        self.assertEqual(rv.id_votacao({"data": "2026-03-02", "inicio": "16:30:24"}), 20260302163024)

    def test_votacoes_do_mesmo_dia_sem_horario_tem_ids_distintos(self):
        csv_ = ('Vereador,Partido,"Projeto: PLL 001/26 - PROC. 0010/26 - Data de votação: 02/03/2026 - Resultado: Rejeitado",'
                '"Projeto: PLE 002/26 - PROC. 0020/26 - Data de votação: 02/03/2026 - Resultado: Aprovado"\n'
                "Vereador Um,AAA,Sim,Não\n")
        ids = [rv.id_votacao(v) for v in rv.parse_votacoes_csv(csv_)]
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(set(ids)), 2)

    def test_votacoes_base_derivada_ou_do_config(self):
        self.assertEqual(rv.votacoes_base({"camara": {"url_base": "https://www.camara.exemplo.invalid"}}), VOTOS)
        self.assertEqual(rv.votacoes_base({"camara": {"url_base": BASE, "url_votacoes": "https://v.exemplo.invalid/"}}), "https://v.exemplo.invalid")


class AutoriaTeste(unittest.TestCase):
    def setUp(self):
        self.por_nome = {rv.chave_nome(n): {"id": rv.slug(n), "nome_parlamentar": n} for n in ("Vereador Um", "Vereador e Coletivo")}

    def test_vereadores_executivo_e_outros(self):
        a = rv.classificar_autoria("Vers. Vereador Um, Vereador e Coletivo e GOVERNO MUNICIPAL e OUTROS", self.por_nome)
        self.assertEqual([(x["original"], x["categoria"], x["vereador_id"]) for x in a], [
            ("Vereador Um", "vereador", "vereador-um"), ("Vereador e Coletivo", "vereador", "vereador-e-coletivo"),
            ("GOVERNO MUNICIPAL", "executivo", None)])

    def test_mesa_diretora_e_vazio(self):
        self.assertEqual(rv.classificar_autoria("Mesa Diretora", self.por_nome)[0]["categoria"], "mesa_diretora")
        self.assertEqual(rv.classificar_autoria("", self.por_nome), [])


class ColetaTeste(unittest.TestCase):
    def coletar(self, cli=None, **kw):
        col = rv.Coleta(cli or Falso(), CFG, [2026], **kw)
        col.tratar()
        return col

    def test_sessoes_pautas_e_vinculo_com_votos(self):
        col = self.coletar()
        self.assertEqual([(s["id"], s["futura_na_coleta"], s["tipo"]) for s in col.r_sessoes],
                         [(10, False, "Extraordinária"), (20, False, "Ordinária"), (11, False, "Extraordinária"), (30, True, "Ordinária")])
        pautas = {(p["sessao_id"], p["ordem"]): p for p in col.r_pautas}
        veto = pautas[(20, 1)]
        self.assertEqual((veto["resultado"], veto["documento_url"], veto["votacao_id"]), ("Rejeitado", "/processos/777", 20260302163024))
        self.assertEqual((veto["autores_vereadores_ids"], veto["autor_categorias"]), ("vereador-um", "vereador"))
        self.assertEqual(pautas[(20, 2)]["autor_categorias"], "executivo")
        self.assertEqual(pautas[(20, 3)]["autores_vereadores_ids"], "vereador-um;vereadora-dois;vereador-tres")
        self.assertIsNone(pautas[(20, 4)]["resultado"])
        self.assertIsNone(pautas[(30, 1)]["votacao_id"])

    def test_url_de_sessao_com_texto_apos_o_numero_ou_sem_numero(self):
        cli = Falso()
        cli.paginas[BASE + "/sessoes_plenarias"] = lista_sessoes([
            ("/sessoes_plenarias/20", "2ª Sessão Ordinária", "02/03/2026", "14:00 / 14:10"),
            ("/sessoes_plenarias/31-sessao-ordinaria", "3ª Sessão Ordinária", "04/03/2026", "14:00"),
            ("/sessoes_plenarias/sessao-solene", "4ª Sessão Solene", "05/03/2026", "14:00")])
        cli.paginas[BASE + "/sessoes_plenarias/31-sessao-ordinaria"] = sessao("3ª Sessão Ordinária", "04/03/2026", "14:00", "")
        cli.paginas[BASE + "/sessoes_plenarias/sessao-solene"] = sessao("4ª Sessão Solene", "05/03/2026", "14:00", "")
        col = self.coletar(cli)
        ids = [s["id"] for s in col.r_sessoes]
        self.assertIn(20, ids)
        self.assertIn(31, ids)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(any("sessao-solene" in a for a in col.avisos))

    def test_sessao_que_a_paginacao_nao_trouxe_vem_do_filtro_por_data(self):
        col = self.coletar()
        self.assertIn(11, [s["id"] for s in col.r_sessoes])
        self.assertIn(BASE + "/sessoes_plenarias?filtros=true&data=02%2F03%2F2026", col.c.pedidas)

    def test_votos_nominais_vao_para_a_sessao_da_mesma_data_e_processo(self):
        col = self.coletar()
        self.assertEqual({v["sessao_id"] for v in col.r_votos}, {20})
        sim = [v for v in col.r_votos if v["votacao_id"] == 20260302163024]
        self.assertEqual([(v["vereador_id"], v["voto"]) for v in sim], [("vereador-um", "Sim"), ("vereadora-dois", "Não"), (None, "Sim")])
        self.assertEqual(sim[0]["materia"], "PLL 001/26 - PROC. 0010/26 - VETO PARCIAL")

    def test_votacao_sem_sessao_na_data_e_ignorada_com_aviso(self):
        cli = Falso()
        cli.paginas[BASE + "/sessoes_plenarias"] = lista_sessoes([("/sessoes_plenarias/21", "4ª Sessão Ordinária", "04/03/2026", "14:00")])
        cli.paginas[BASE + "/sessoes_plenarias/21"] = sessao("4ª Sessão Ordinária", "04/03/2026", "14:00", "")
        col = self.coletar(cli)
        self.assertEqual(col.r_votos, [])
        self.assertTrue(any("2 votação(ões) do CSV sem sessão plenária" in a for a in col.avisos))

    def test_votacao_sem_voto_nominal_leva_so_o_resultado_para_a_pauta(self):
        cli = Falso()
        cli.paginas[VOTOS + "/votacoes/por_periodo?format=csv&mes=3&ano=2026"] = CSV_SEM_NOMINAL
        col = self.coletar(cli)
        veto = {(p["sessao_id"], p["ordem"]): p for p in col.r_pautas}[(20, 1)]
        self.assertEqual((veto["resultado"], veto["votacao_id"], col.r_votos), ("Rejeitado", None, []))

    def test_proposicoes_derivadas_das_votacoes(self):
        col = self.coletar()
        self.assertEqual([p["id"] for p in col.r_proposicoes], [778, 777])
        p = col.r_proposicoes[1]
        self.assertEqual((p["grupo"], p["subtipo"], p["numero"], p["ano_listagem"], p["data_protocolo"], p["origem"], p["url"]),
                         ("projeto", "ple", 1, 2026, "2026-02-10", "Executivo", "/processos/777"))
        self.assertEqual(p["autores"], [{"original": "GOVERNO MUNICIPAL", "categoria": "executivo", "vereador_id": None}])

    def test_limite_de_proposicoes_e_cobertura_sempre_amostra(self):
        col = self.coletar(limite=1)
        self.assertEqual(len(col.r_proposicoes), 1)
        self.assertEqual(col.cobertura(), {"anos_coletados": [2026], "amostra": True, "limites": {"proposicoes": 1, "sessoes": 15}})

    def test_limite_de_sessoes_fica_com_as_mais_recentes(self):
        col = self.coletar(limite_sessoes=1)
        self.assertEqual([s["id"] for s in col.r_sessoes], [11, 30])

    def test_listas_sem_dado_na_plataforma_ficam_vazias(self):
        saida = rv.Coleta(Falso(), CFG, [2026]).tratar()
        self.assertEqual((saida["presencas"], saida["comissoes"]), ([], []))

    def test_pagina_com_erro_vira_aviso_e_a_coleta_segue(self):
        cli = Falso()
        del cli.paginas[BASE + "/processos/777"]
        col = self.coletar(cli)
        self.assertEqual([p["id"] for p in col.r_proposicoes], [778])
        self.assertTrue(any("processo 777 não coletado" in a for a in col.avisos))

    def test_teto_de_requisicoes_interrompe_a_coleta(self):
        cli = Falso()
        cli.requisicoes, cli.max = 5, 5
        cli.get = mock.Mock(side_effect=rv.ColetaErro("limite de 5 requisições atingido"))
        with self.assertRaises(rv.ColetaErro):
            rv.Coleta(cli, CFG, [2026]).tratar()

    def test_layout_desconhecido_interrompe(self):
        cli = Falso({BASE + "/vereadores": "<main>nada</main>"})
        with self.assertRaises(rv.ColetaErro):
            rv.Coleta(cli, CFG, [2026]).tratar()


class ClienteTeste(unittest.TestCase):
    def test_falha_de_certificado_nao_e_repetida(self):
        erro = urllib.error.URLError(ssl.SSLCertVerificationError("certificado inválido"))
        with mock.patch("urllib.request.urlopen", side_effect=erro):
            with self.assertRaises(rv.ColetaErro) as e:
                rv.Cliente._abrir(BASE + "/vereadores")
        self.assertIn("certificado", str(e.exception))


if __name__ == "__main__":
    unittest.main()
