import importlib.util
import os
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("skill_bairros", os.path.join(AQUI, "..", "skill.py"))
sk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sk)


def prop(ementa, vereador="v1", categoria="vereador"):
    return {"id": ementa, "ementa": ementa, "autores": [{"original": "X", "categoria": categoria, "vereador_id": vereador}]}


def ctx(props):
    return {"vereadores": [{"id": "v1", "nome_parlamentar": "Vereador Um"}], "dados": lambda nome: props}


class TestExtracao(unittest.TestCase):
    def test_nome_simples_termina_no_ponto(self):
        self.assertEqual(sk.extrair_bairros("Dá o nome de Rua Um a Rua 12, localizada no Bairro Novo Aarão Reis."), ["Novo Aarão Reis"])

    def test_conectivos_fazem_parte_do_nome(self):
        self.assertEqual(sk.extrair_bairros("obras no bairro Jardim dos Comerciários, na rua X"), ["Jardim dos Comerciários"])

    def test_bairros_no_plural_aceita_lista(self):
        self.assertEqual(sk.extrair_bairros("coleta nos bairros Centro, Cristais e Bela Fama."), ["Centro", "Cristais", "Bela Fama"])

    def test_singular_nao_continua_depois_da_virgula(self):
        self.assertEqual(sk.extrair_bairros("no bairro Centro, Cristais é vizinho"), ["Centro"])

    def test_para_em_palavra_minuscula_e_sem_espaco_antes_da_frase_seguinte(self):
        self.assertEqual(sk.extrair_bairros("morador do bairro Bela Fama.A Câmara manifesta pesar"), ["Bela Fama"])
        self.assertEqual(sk.extrair_bairros("no bairro Santa Rita para pedestres"), ["Santa Rita"])

    def test_bairro_com_minuscula_ou_ementa_em_caixa_alta_nao_gera_nome(self):
        self.assertEqual(sk.extrair_bairros("no bairro do centro da cidade"), [])
        self.assertEqual(sk.extrair_bairros("REPARO NO BAIRRO NOVA SUIÇA NA RUA DOIS"), [])
        self.assertEqual(sk.extrair_bairros(None), [])


    def test_corta_o_nome_em_palavra_de_rua_ou_orgao_e_recusa_numero(self):
        self.assertEqual(sk.extrair_bairros("no bairro Centro Prefeitura Municipal de X"), ["Centro"])
        self.assertEqual(sk.extrair_bairros("nos bairros Centro e Avenida Brasil."), ["Centro"])
        self.assertEqual(sk.extrair_bairros("no bairro 100 da cidade"), [])
        self.assertEqual(sk.extrair_bairros("no bairro Vila Nova da Rua Um"), ["Vila Nova"])


class TestAgrupar(unittest.TestCase):
    def test_junta_so_grafia_igual_sem_acento_e_caixa_e_guarda_a_mais_usada(self):
        grupos = sk.agrupar(ctx([prop("no bairro Água Limpa."), prop("no Bairro Agua Limpa."), prop("no bairro Água Limpa e rua")]))
        self.assertEqual(list(grupos), ["agua-limpa"])
        self.assertEqual(grupos["agua-limpa"]["nome"], "Água Limpa")
        self.assertEqual(len(grupos["agua-limpa"]["props"]), 3)

    def test_grafias_que_dao_o_mesmo_d_ficam_juntas_e_nao_somem(self):
        grupos = sk.agrupar(ctx([prop("no bairro Jardim-América."), prop("no bairro Jardim América.")]))
        self.assertEqual(list(grupos), ["jardim-america"])
        self.assertEqual(len(grupos["jardim-america"]["props"]), 2)

    def test_nomes_diferentes_nao_sao_juntados(self):
        grupos = sk.agrupar(ctx([prop("no bairro Maria Teresa."), prop("no bairro Maria Tereza.")]))
        self.assertEqual(sorted(grupos), ["maria-teresa", "maria-tereza"])

    def test_so_proposicao_com_vereador_conhecido_na_autoria(self):
        grupos = sk.agrupar(ctx([prop("no bairro Centro.", categoria="executivo"), prop("no bairro Sion.", vereador="outro"),
                                 prop("no bairro Tirol.")]))
        self.assertEqual(list(grupos), ["tirol"])

    def test_proposicao_que_cita_dois_bairros_conta_nos_dois_e_o_mesmo_bairro_duas_vezes_conta_uma(self):
        grupos = sk.agrupar(ctx([prop("nos bairros Centro e Tirol, no bairro Centro.")]))
        self.assertEqual({k: len(g["props"]) for k, g in grupos.items()}, {"centro": 1, "tirol": 1})


class TestParecidos(unittest.TestCase):
    def test_grafia_proxima_e_prefixo_sao_sinalizados_sem_juntar(self):
        pares = sk.parecidos(["maria-teresa", "maria-tereza", "vista-alegre", "vila-vista-alegre", "centro"])
        self.assertIn(("maria-teresa", "maria-tereza"), pares)
        self.assertIn(("vila-vista-alegre", "vista-alegre"), [tuple(sorted(p, key=len, reverse=True)) for p in pares])
        self.assertFalse(any("centro" in p for p in pares))


if __name__ == "__main__":
    unittest.main()
