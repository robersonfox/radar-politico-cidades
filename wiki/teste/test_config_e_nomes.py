import copy
import json
import os
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import config  # noqa: E402
import neutralidade  # noqa: E402

EXEMPLO = os.path.join(config.RAIZ, "cidade.config.exemplo.json")


def exemplo():
    with open(EXEMPLO, encoding="utf-8") as f:
        return json.load(f)


class ConfigTest(unittest.TestCase):
    def test_exemplo_valido(self):
        cfg = config.carregar(EXEMPLO)
        self.assertEqual(cfg["cidade"]["uf"], "XX")
        self.assertEqual(cfg["perfil"]["handle"], "cidade-exemplo-em-dados")
        self.assertEqual(cfg["camara"]["url_base"], "https://camara.exemplo.invalid")

    def test_arquivo_ausente_orienta_a_copiar_o_modelo(self):
        with self.assertRaises(config.ConfigInvalida) as e:
            config.carregar(os.path.join(tempfile.gettempdir(), "nao-existe-cidade.config.json"))
        self.assertIn("copie cidade.config.exemplo.json para cidade.config.json e edite", str(e.exception))

    def test_json_invalido(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            f.write("{ nao e json")
        try:
            with self.assertRaises(config.ConfigInvalida) as e:
                config.carregar(f.name)
            self.assertIn("JSON inválido", str(e.exception))
        finally:
            os.remove(f.name)

    def test_campos_invalidos_sao_todos_listados(self):
        cfg = exemplo()
        cfg["cidade"]["uf"] = "XYZ"
        cfg["perfil"]["pubkey"] = "nsec-nao-e-chave-publica"
        cfg["relays"] = ["https://nao-e-wss.invalid"]
        cfg["anos"] = []
        cfg["data_coleta"] = "01/03/2026"
        with self.assertRaises(config.ConfigInvalida) as e:
            config.validar(cfg)
        msg = str(e.exception)
        for trecho in ("cidade.uf", "perfil.pubkey", "relays", "anos", "data_coleta"):
            self.assertIn(trecho, msg)

    def test_relays_pode_ficar_de_fora(self):
        cfg = exemplo()
        del cfg["relays"]
        config.validar(cfg)

    def test_campo_obrigatorio_ausente(self):
        cfg = exemplo()
        del cfg["camara"]["nome"]
        with self.assertRaises(config.ConfigInvalida) as e:
            config.validar(cfg)
        self.assertIn("camara.nome", str(e.exception))

    def test_normalizacao_e_padroes(self):
        cfg = exemplo()
        cfg["perfil"]["handle"] = "@cidade-exemplo-em-dados"
        cfg["camara"]["url_base"] = "https://camara.exemplo.invalid/"
        cfg["cidade"]["uf"] = "xx"
        del cfg["textos"]
        for k in ("url_vereadores", "url_sessoes", "url_comissoes", "url_documentos"):
            del cfg["camara"][k]
        norm = config.validar(copy.deepcopy(cfg))
        self.assertEqual(norm["perfil"]["handle"], "cidade-exemplo-em-dados")
        self.assertEqual(norm["camara"]["url_base"], "https://camara.exemplo.invalid")
        self.assertEqual(norm["cidade"]["uf"], "XX")
        self.assertEqual(norm["camara"]["url_sessoes"], "https://camara.exemplo.invalid")
        self.assertIn("independente e não é oficial", norm["textos"]["aviso_independente"])
        self.assertEqual(norm["textos"]["titulo_executivo"], "Prefeito")


class SlugTest(unittest.TestCase):
    def test_slugify_como_o_the_hakon(self):
        self.assertEqual(config.slugify("Glossário: o que cada palavra quer dizer"), "glossario-o-que-cada-palavra-quer-dizer")
        self.assertEqual(config.slugify("  Ação!! Número 5 "), "acao-numero-5")
        self.assertEqual(config.slugify("???"), "untitled")

    def test_d_dos_artigos_vem_do_titulo(self):
        d = config.d_artigos(config.carregar(EXEMPLO))
        self.assertEqual(d["apresentacao"], "cidade-exemplo-em-dados-apresentacao-do-projeto")
        self.assertEqual(d["classificacao"], "classificacao-dos-partidos-o-que-a-pesquisa-publicada-diz")


class NeutralidadeTest(unittest.TestCase):
    def setUp(self):
        self.palavras = neutralidade.carregar_palavras()

    def test_aceita_texto_neutro(self):
        txt = "Proposições em que o vereador consta na autoria, em ordem alfabética, com a situação como a Câmara registra. A melhoria da praça consta na ementa."
        self.assertEqual(neutralidade.achados(txt, self.palavras), [])

    def test_rejeita_verbo_de_merito(self):
        self.assertIn("fez", neutralidade.achados("O vereador fez muito pela cidade.", self.palavras))
        self.assertIn("realizou", neutralidade.achados("A Câmara Realizou a obra.", self.palavras))

    def test_rejeita_ranking_e_comparativo(self):
        achados = neutralidade.achados("Ranking dos vereadores: o melhor e o pior.", self.palavras)
        for p in ("ranking", "melhor", "pior"):
            self.assertIn(p, achados)

    def test_expressao_com_mais_de_uma_palavra(self):
        self.assertIn("mais atuante", neutralidade.achados("O mais  atuante da casa", self.palavras))


if __name__ == "__main__":
    unittest.main()
