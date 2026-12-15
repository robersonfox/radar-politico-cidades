import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import config  # noqa: E402

RAIZ = config.RAIZ
RODA = os.path.join(RAIZ, "wiki", "roda.sh")
LIMITE_RELAY = 128 * 1024


def roda(saida, args=(), extra_env=None):
    env = dict(os.environ, SAIDA_DIR=saida)
    env.update(extra_env or {})
    return subprocess.run(["bash", RODA, *args], cwd=RAIZ, env=env, capture_output=True, text=True)


def ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def todos_os_textos(saida):
    for pasta in ("wiki/entradas", "artigos"):
        for nome in sorted(os.listdir(os.path.join(saida, pasta))):
            yield nome, ler(os.path.join(saida, pasta, nome))


class PipelineExemploTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saida = tempfile.mkdtemp(prefix="saida-exemplo-")
        cls.r = roda(cls.saida, ("--exemplo",))
        cls.cfg = config.carregar(os.path.join(RAIZ, "exemplo", "cidade.config.json"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.saida, ignore_errors=True)

    def test_pipeline_passa_na_verificacao(self):
        self.assertEqual(self.r.returncode, 0, self.r.stdout + self.r.stderr)
        self.assertIn("OK: todos os testes passaram", self.r.stdout)

    def test_gera_eventos_nao_assinados_abaixo_do_limite(self):
        pasta = os.path.join(self.saida, "wiki", "eventos")
        arquivos = [f for f in os.listdir(pasta) if f.endswith(".json")]
        self.assertEqual(len(arquivos), 39)
        raizes = 0
        for f in arquivos:
            ev = json.loads(ler(os.path.join(pasta, f)))
            self.assertEqual(ev["kind"], 30818)
            for campo in ("id", "pubkey", "sig"):
                self.assertNotIn(campo, ev)
            self.assertLess(len(ev["content"].encode("utf-8")), LIMITE_RELAY)
            self.assertLess(os.path.getsize(os.path.join(pasta, f)), LIMITE_RELAY)
            raizes += not any(t[0] == "parent" for t in ev["tags"])
        self.assertEqual(raizes, 3)
        self.assertEqual(len(os.listdir(os.path.join(self.saida, "wiki", "entradas"))), 39)

    def test_artigos_seguem_o_contrato(self):
        pasta = os.path.join(self.saida, "artigos")
        jsons = [f for f in os.listdir(pasta) if f.endswith(".json")]
        self.assertEqual(len(jsons), 3)
        for f in jsons:
            meta = json.loads(ler(os.path.join(pasta, f)))
            self.assertEqual(set(meta), {"d", "title", "summary", "tags_t", "image"})
            self.assertEqual(meta["d"], config.slugify(meta["title"]))
            self.assertEqual(f, meta["d"] + ".json")
            self.assertLessEqual(len(meta["summary"]), 160)
            self.assertLessEqual(len(meta["title"]), 150)
            for tag in ("camara-municipal", "dados-abertos", "transparencia", "cidade-exemplo", "xx"):
                self.assertIn(tag, meta["tags_t"])
            md = ler(os.path.join(pasta, meta["d"] + ".md"))
            self.assertTrue(md.startswith("**" + self.cfg["textos"]["aviso_independente"] + "**"))
            self.assertTrue(md.strip())

    def test_apresentacao_traz_contagens_dos_dados(self):
        d = config.d_artigos(self.cfg)["apresentacao"]
        md = ler(os.path.join(self.saida, "artigos", d + ".md"))
        self.assertIn("13 registros", md)
        self.assertIn("6 reuniões no total", md)
        self.assertIn("A wiki tem 39 páginas", md)

    def test_classificacao_mostra_so_partidos_presentes(self):
        d = config.d_artigos(self.cfg)["classificacao"]
        md = ler(os.path.join(self.saida, "artigos", d + ".md"))
        for partido in ("AVANTE", "NOVO", "PDT", "PSD"):
            self.assertIn(f"**{partido}**", md)
        self.assertIn("**MDB**", md)
        self.assertNotIn("**REDE**", md)
        self.assertNotIn("ficam sem categoria aqui", md)

    def test_classificacao_lista_partido_sem_classificacao(self):
        dados = tempfile.mkdtemp(prefix="dados-sem-classificacao-")
        saida = tempfile.mkdtemp(prefix="saida-sem-classificacao-")
        try:
            tratado = os.path.join(dados, "tratado")
            shutil.copytree(os.path.join(RAIZ, "exemplo", "dados", "tratado"), tratado)
            caminho = os.path.join(tratado, "vereadores.json")
            vereadores = json.loads(ler(caminho))
            vereadores[-1]["partido"] = "XYZ"
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump(vereadores, f, ensure_ascii=False)
            r = roda(saida, (), {"DADOS_TRATADO": tratado, "CIDADE_CONFIG": os.path.join(RAIZ, "exemplo", "cidade.config.json")})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            d = config.d_artigos(self.cfg)["classificacao"]
            md = ler(os.path.join(saida, "artigos", d + ".md"))
            self.assertIn("XYZ (Vereador Cinco)", md)
            self.assertNotIn("**XYZ**", md)
        finally:
            shutil.rmtree(dados, ignore_errors=True)
            shutil.rmtree(saida, ignore_errors=True)

    def roda_com_foto(self, foto):
        dados = tempfile.mkdtemp(prefix="dados-foto-")
        saida = tempfile.mkdtemp(prefix="saida-foto-")
        try:
            tratado = os.path.join(dados, "tratado")
            shutil.copytree(os.path.join(RAIZ, "exemplo", "dados", "tratado"), tratado)
            caminho = os.path.join(tratado, "vereadores.json")
            vereadores = json.loads(ler(caminho))
            vereadores[0]["foto"] = foto
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump(vereadores, f, ensure_ascii=False)
            r = roda(saida, (), {"DADOS_TRATADO": tratado, "CIDADE_CONFIG": os.path.join(RAIZ, "exemplo", "cidade.config.json")})
            adoc = os.path.join(saida, "wiki", "entradas", "vereador-vereador-um.adoc")
            return r, (ler(adoc) if os.path.exists(adoc) else "")
        finally:
            shutil.rmtree(dados, ignore_errors=True)
            shutil.rmtree(saida, ignore_errors=True)

    def test_foto_do_vereador_aparece_no_topo_da_pagina(self):
        r, pagina = self.roda_com_foto("/fotos/vereador-um.jpg")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(pagina.startswith("image::https://camara.exemplo.invalid/fotos/vereador-um.jpg[Foto de Vereador Um]"), pagina[:200])

    def test_verificador_reprova_foto_fora_do_dominio_da_camara(self):
        r, _ = self.roda_com_foto("https://outro-site.invalid/foto.jpg")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("imagem fora do dominio da Camara", r.stdout)

    def test_foto_com_atributo_injetado_nao_entra_na_pagina(self):
        r, pagina = self.roda_com_foto("/x.jpg[,,link=https://outro.invalid]")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("image::", pagina)

    def test_skill_bairros_cria_raiz_e_pagina_do_bairro_citado_na_ementa(self):
        dados = tempfile.mkdtemp(prefix="dados-bairros-")
        saida = tempfile.mkdtemp(prefix="saida-bairros-")
        try:
            tratado = os.path.join(dados, "tratado")
            shutil.copytree(os.path.join(RAIZ, "exemplo", "dados", "tratado"), tratado)
            caminho = os.path.join(tratado, "proposicoes.json")
            props = json.loads(ler(caminho))
            alvo = next(p for p in props if any(a["categoria"] == "vereador" for a in p["autores"]))
            alvo["ementa"] = "Indica a poda de árvores na Rua Exemplo, no Bairro Jardim Exemplo."
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump(props, f, ensure_ascii=False)
            r = roda(saida, (), {"DADOS_TRATADO": tratado, "CIDADE_CONFIG": os.path.join(RAIZ, "exemplo", "cidade.config.json")})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            entradas = os.path.join(saida, "wiki", "entradas")
            self.assertIn("Jardim Exemplo", ler(os.path.join(entradas, "bairros.adoc")))
            pagina = ler(os.path.join(entradas, "bairro-jardim-exemplo.adoc"))
            self.assertIn("Ementa: Indica a poda de árvores", pagina)
            evento = json.loads(ler(os.path.join(saida, "wiki", "eventos", "bairro-jardim-exemplo.json")))
            self.assertIn(["parent", "bairros"], evento["tags"])
        finally:
            shutil.rmtree(dados, ignore_errors=True)
            shutil.rmtree(saida, ignore_errors=True)

    def test_pagina_de_bairro_de_execucao_anterior_e_removida_quando_a_ementa_deixa_de_citar(self):
        dados = tempfile.mkdtemp(prefix="dados-bairros2-")
        saida = tempfile.mkdtemp(prefix="saida-bairros2-")
        try:
            tratado = os.path.join(dados, "tratado")
            shutil.copytree(os.path.join(RAIZ, "exemplo", "dados", "tratado"), tratado)
            caminho = os.path.join(tratado, "proposicoes.json")
            props = json.loads(ler(caminho))
            original = ler(caminho)
            alvo = next(p for p in props if any(a["categoria"] == "vereador" for a in p["autores"]))
            alvo["ementa"] = "Indica a poda de árvores no Bairro Jardim Exemplo."
            env = {"DADOS_TRATADO": tratado, "CIDADE_CONFIG": os.path.join(RAIZ, "exemplo", "cidade.config.json")}
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump(props, f, ensure_ascii=False)
            self.assertEqual(roda(saida, (), env).returncode, 0)
            entradas = os.path.join(saida, "wiki", "entradas")
            self.assertTrue(os.path.exists(os.path.join(entradas, "bairro-jardim-exemplo.adoc")))
            with open(caminho, "w", encoding="utf-8") as f:
                f.write(original)
            r = roda(saida, (), env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertFalse(os.path.exists(os.path.join(entradas, "bairro-jardim-exemplo.adoc")))
            self.assertFalse(os.path.exists(os.path.join(entradas, "bairros.adoc")))
        finally:
            shutil.rmtree(dados, ignore_errors=True)
            shutil.rmtree(saida, ignore_errors=True)

    def test_sem_bairro_nas_ementas_nao_cria_a_raiz(self):
        self.assertFalse(os.path.exists(os.path.join(self.saida, "wiki", "entradas", "bairros.adoc")))

    def test_verificador_reprova_palavra_de_julgamento(self):
        saida = tempfile.mkdtemp(prefix="saida-neg-")
        try:
            self.assertEqual(roda(saida, ("--exemplo",)).returncode, 0)
            d = "prefeito"
            for pasta, ext in (("wiki/entradas", ".adoc"), ("wiki/eventos", ".json")):
                caminho = os.path.join(saida, pasta, d + ext)
                texto = ler(caminho)
                texto = texto.replace("Não há nota nem opinião", "O prefeito fez muito. Não há nota nem opinião", 1)
                with open(caminho, "w", encoding="utf-8") as f:
                    f.write(texto)
            r = subprocess.run([sys.executable, os.path.join(RAIZ, "wiki", "verificar.py")], cwd=RAIZ, capture_output=True, text=True,
                               env=dict(os.environ, SAIDA_DIR=saida, CIDADE_CONFIG=os.path.join(RAIZ, "exemplo", "cidade.config.json"),
                                        DADOS_TRATADO=os.path.join(RAIZ, "exemplo", "dados", "tratado")))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("palavra de julgamento 'fez'", r.stdout)
        finally:
            shutil.rmtree(saida, ignore_errors=True)


class CoberturaTest(unittest.TestCase):
    def gera(self, cobertura):
        origem = os.path.join(RAIZ, "exemplo", "dados", "tratado")
        base = tempfile.mkdtemp(prefix="cobertura-")
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        tratado = os.path.join(base, "tratado")
        shutil.copytree(origem, tratado)
        if cobertura is not None:
            with open(os.path.join(tratado, "cobertura.json"), "w", encoding="utf-8") as f:
                json.dump(cobertura, f)
        saida = os.path.join(base, "saida")
        r = roda(saida, extra_env={"CIDADE_CONFIG": os.path.join(RAIZ, "exemplo", "cidade.config.json"), "DADOS_TRATADO": tratado})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return "\n".join(t for _, t in todos_os_textos(saida))

    def test_sem_cobertura_nao_ha_aviso_de_amostra(self):
        self.assertNotIn(config.AVISO_AMOSTRA, self.gera(None))

    def test_cobertura_completa_nao_ha_aviso_de_amostra(self):
        textos = self.gera({"anos_coletados": [2025], "amostra": False, "limites": {}})
        self.assertNotIn(config.AVISO_AMOSTRA, textos)

    def test_amostra_usa_anos_coletados_e_avisa(self):
        textos = self.gera({"anos_coletados": [2025], "amostra": True, "limites": {"materias": 5, "sessoes": 5, "normas": 5}})
        self.assertIn(config.AVISO_AMOSTRA, textos)
        self.assertIn("Cobertura: proposições, reuniões e comissões de 2025.", textos)
        self.assertIn("2025 na amostra:", textos)
        self.assertNotIn("2025 coletadas:", textos)


class NomesVemDoConfigTest(unittest.TestCase):
    def test_nenhum_nome_fixo_no_codigo(self):
        """Com outro config, nenhum texto gerado pode conservar o nome da cidade do exemplo: tudo vem do config."""
        with open(os.path.join(RAIZ, "exemplo", "cidade.config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        texto = json.dumps(cfg, ensure_ascii=False)
        texto = (texto.replace("Cidade Exemplo", "Município Teste Alfa").replace("cidade-exemplo", "teste-alfa")
                 .replace("camara.exemplo.invalid", "legislativo.teste-alfa.invalid").replace('"XX"', '"ZZ"'))
        tmp = tempfile.mkdtemp(prefix="cfg-alt-")
        try:
            caminho = os.path.join(tmp, "cidade.config.json")
            with open(caminho, "w", encoding="utf-8") as f:
                f.write(texto)
            saida = os.path.join(tmp, "saida")
            r = roda(saida, extra_env={"CIDADE_CONFIG": caminho, "DADOS_TRATADO": os.path.join(RAIZ, "exemplo", "dados", "tratado")})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            proibidos = ("Cidade Exemplo", "cidade-exemplo", "camara.exemplo.invalid", "exemplo.invalid/imagem")
            nomes_ok = 0
            for nome, conteudo in todos_os_textos(saida):
                for p in proibidos:
                    self.assertNotIn(p, conteudo, f"{nome} conserva '{p}'")
                nomes_ok += "Município Teste Alfa" in conteudo
            self.assertGreater(nomes_ok, 10)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
