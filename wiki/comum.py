"""Utilitarios comuns dos geradores da wiki (AsciiDoc + eventos kind 30818 NAO assinados).

Le somente dados que ja estao em disco (dados/tratado) e o cidade.config.json. Nao usa rede, nao assina nada.
Cada gerador grava so os arquivos que ele mesmo criou (lista em saida/wiki/.manifesto-<gerador>.json) e apaga so os da execucao anterior.
"""
import json
import os
import re
import sys
import time
import unicodedata

import config
import hierarquia

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
CFG = config.carregar_ou_sair()
TRATADO = config.caminho_tratado()
if not os.path.isdir(TRATADO):
    sys.exit(f"{TRATADO} não existe; coloque ali os dados tratados (formato em docs/formato-dos-dados.md) ou rode com --exemplo")
SAIDA_WIKI = os.path.join(config.caminho_saida(), "wiki")
ENTRADAS = os.path.join(SAIDA_WIKI, "entradas")
EVENTOS = os.path.join(SAIDA_WIKI, "eventos")

BASE = CFG["camara"]["url_base"]
NOME_CIDADE = CFG["cidade"]["nome"]
NOME_CAMARA = CFG["camara"]["nome"]
NOME_PERFIL = CFG["perfil"]["nome_exibicao"]
IDENTIFIER = "@" + CFG["perfil"]["handle"]
TITULO_EXECUTIVO = CFG["textos"]["titulo_executivo"]
KIND = 30818
LIMITE_RELAY = 128 * 1024
DIVIDIR_ACIMA = 45 * 1000  # bytes do corpo; acima disso a pagina e dividida em partes
LEGISLATURA = CFG["camara"]["legislatura"]
ANOS = tuple(CFG["anos"])
COBERTURA = config.carregar_cobertura(TRATADO)
AMOSTRA = bool(COBERTURA and COBERTURA["amostra"])
ANOS_TEXTO = config.anos_texto(config.anos_da_cobertura(CFG, COBERTURA))
AVISO_AMOSTRA = (" " + config.AVISO_AMOSTRA) if AMOSTRA else ""
COLETADAS = "na amostra" if AMOSTRA else "coletadas"
TAGS_T_BASE = ["camara-" + CFG["cidade"]["slug"], CFG["cidade"]["slug"]]
URL_VEREADORES = CFG["camara"]["url_vereadores"]
URL_SESSOES = CFG["camara"]["url_sessoes"]
URL_COMISSOES = CFG["camara"]["url_comissoes"]
URL_DOCUMENTOS = CFG["camara"]["url_documentos"]
D_ARTIGOS = config.d_artigos(CFG)
URL_GLOSSARIO = f"/{IDENTIFIER}/{D_ARTIGOS['glossario']}"
URL_CLASSIFICACAO = f"/{IDENTIFIER}/{D_ARTIGOS['classificacao']}"
URL_APRESENTACAO = f"/{IDENTIFIER}/{D_ARTIGOS['apresentacao']}"


def J(nome):
    return json.load(open(os.path.join(TRATADO, nome + ".json"), encoding="utf-8"))


def data_coleta():
    return config.br_data(CFG["data_coleta"])


def categorias(p):
    return {a["categoria"] for a in p["autores"]}


# ---------------------------------------------------------------- escape de AsciiDoc
_SEMPRE = set("\\*_`#+|[]{}<>&~^\"'=$")


def esc(texto):
    """Texto do original -> AsciiDoc que exibe EXATAMENTE o mesmo texto (especiais viram &#NN;)."""
    s = re.sub(r"\s+", " ", str(texto)).strip()
    saida = []
    for i, c in enumerate(s):
        ant = s[i - 1] if i else ""
        prox = s[i + 1] if i + 1 < len(s) else ""
        cod = False
        if c in _SEMPRE:
            cod = True
        elif c == "-":
            cod = prox in "->=" and prox != "" or ant in "<-=" and ant != ""
        elif c in ".:;":
            cod = ant == c or prox == c
        elif c in "()":
            cod = ant == c or prox == c or (c == "(" and re.match(r"\((?:C|R|TM)\)", s[i:]) is not None)
        saida.append(f"&#{ord(c)};" if cod else c)
    return "".join(saida)


def url_macro(url, texto):
    return f"link:++{url}++[{texto}]"


def url_camara(caminho):
    return caminho if caminho.startswith("http") else BASE + caminho


def wl(d, texto):
    return f"[[{d}|{esc(texto)}]]"


def tabela(cab, linhas, cols):
    out = [f'[%header,cols="{cols}"]', "|===", " ".join(f"|{c}" for c in cab)]
    for l in linhas:
        out.append(" ".join(f"|{c}" for c in l))
    out.append("|===")
    return "\n".join(out)


def ascii_slug(nome):
    s = "".join(c for c in unicodedata.normalize("NFD", nome) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def br(data_iso):
    a, m, d = data_iso.split("-")
    return f"{d}/{m}/{a}"


def milhar(n):
    return f"{n:,}".replace(",", ".")


def resumo160(s):
    if len(s) <= 160:
        return s
    corte = s[:159].rsplit(" ", 1)[0].rstrip(",;:. ")
    return corte + "…"


# ---------------------------------------------------------------- notas padrao
NOTA_PROJETO = CFG["textos"]["aviso_independente"] + " Confira sempre na fonte oficial."


def rodape(raiz=False):
    if not raiz:
        return f"'''\n\n_{esc(NOTA_PROJETO)}_"
    como = (f"Como conferir: cada item traz o link da página da Câmara onde o dado está. Como corrigir: aponte o erro ao perfil "
            f"{NOME_PERFIL} ({IDENTIFIER}) neste site; a correção é feita na página.")
    return (f"'''\n\n_{esc(NOTA_PROJETO)} Dados oficiais do site da Câmara, coletados em {data_coleta()}. "
            f"Termos: {url_macro(URL_GLOSSARIO, 'Glossário')}._\n\n_{esc(como)}_")


# ---------------------------------------------------------------- registro e escrita
class Wiki:
    def __init__(self, nome, tags_extra):
        self.nome = nome
        self.tags = TAGS_T_BASE + list(tags_extra)
        self.entradas = {}

    def guarda(self, d, titulo, resumo, corpo):
        corpo = re.sub(r"\n{3,}", "\n\n", corpo).strip("\n") + "\n"
        while True:
            novo = re.sub(r"(\n\* [^\n]*)\n\n(?=\* )", r"\1\n", corpo)
            if novo == corpo:
                break
            corpo = novo
        if d in self.entradas:
            sys.exit(f"d repetido: {d}")
        self.entradas[d] = {"title": titulo, "summary": resumo160(resumo), "body": corpo}

    def evento(self, d, criado):
        e = self.entradas[d]
        tags = [["d", d], ["title", e["title"]], ["summary", e["summary"]]]
        p = hierarquia.pai(d, self.entradas)
        if p:
            tags.append(["parent", p])
        tags += [["t", t] for t in self.tags]
        return {"kind": KIND, "created_at": criado, "tags": tags, "content": e["body"]}

    def escrever(self):
        os.makedirs(ENTRADAS, exist_ok=True)
        os.makedirs(EVENTOS, exist_ok=True)
        manifesto = os.path.join(SAIDA_WIKI, f".manifesto-{self.nome}.json")
        if os.path.exists(manifesto):
            for d in json.load(open(manifesto, encoding="utf-8")):
                for pasta, ext in ((ENTRADAS, ".adoc"), (EVENTOS, ".json")):
                    cam = os.path.join(pasta, d + ext)
                    if os.path.exists(cam):
                        os.remove(cam)
        criado = int(time.time())
        maior = ("", 0)
        for d, e in self.entradas.items():
            open(os.path.join(ENTRADAS, d + ".adoc"), "w", encoding="utf-8").write(e["body"])
            ev = self.evento(d, criado)
            json.dump(ev, open(os.path.join(EVENTOS, d + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            n = len(e["body"].encode("utf-8"))
            if n > maior[1]:
                maior = (d, n)
        json.dump(sorted(self.entradas), open(manifesto, "w", encoding="utf-8"), ensure_ascii=False)
        print(f"[{self.nome}] {len(self.entradas)} páginas gravadas; maior corpo: {maior[0]} ({maior[1]} bytes)")


def paginar(w, d, titulo, resumo, cab, itens, fim=""):
    """Registra a pagina `d`; se passar de DIVIDIR_ACIMA bytes, divide em d, d-parte-2, ...
    `itens`: lista de (secao, texto_do_item); os itens de uma secao ficam juntos, em ordem. Retorna a lista de d criados."""
    reserva = len((cab + fim + rodape()).encode("utf-8")) + 2500

    def monta(chunk, i, n, ds):
        partes, atual = [], None
        for sec, txt in chunk:
            if sec != atual:
                atual = sec
                partes.append(f"\n== {esc(sec)}" + (" (continuação)" if i > 1 and not partes else "") + "\n")
            partes.append(txt)
        return "\n".join(partes)

    blocos, atual, tam = [], [], 0
    limite = DIVIDIR_ACIMA - reserva
    for it in itens:
        t = len(it[1].encode("utf-8")) + 20
        if atual and tam + t > limite:
            blocos.append(atual)
            atual, tam = [], 0
        atual.append(it)
        tam += t
    blocos.append(atual)
    n = len(blocos)
    ds = [d] + [f"{d}-parte-{i}" for i in range(2, n + 1)]
    nav = ""
    if n > 1:
        nav = "Esta lista tem " + str(n) + " partes: " + " - ".join(wl(x, f"Parte {i}") for i, x in enumerate(ds, 1)) + "."
    for i, (dd, bloco) in enumerate(zip(ds, blocos), 1):
        corpo_itens = monta(bloco, i, n, ds)
        if i == 1:
            corpo = "\n\n".join(x for x in (cab, nav, corpo_itens, fim) if x)
            t, r = titulo, resumo
        else:
            corpo = "\n\n".join(x for x in (f"Continuação de {wl(d, titulo)}.", nav, corpo_itens, fim) if x)
            t, r = f"{titulo} (parte {i} de {n})", f"Parte {i} de {n}. {resumo}"
        w.guarda(dd, t, r, corpo + "\n\n" + rodape())
    return ds


def item_proposicao(p, nomes_vereadores, com_autoria=True):
    """Item de lista (AsciiDoc) de uma proposicao, so com campos oficiais."""
    data = br(p["data_protocolo"]) if p.get("data_protocolo") else "sem data de protocolo"
    linhas = [f"* *{data}* - {esc(p['titulo'])} +", f"Situação oficial: {esc(p['situacao'])} +"]
    if com_autoria:
        aut = autoria(p, nomes_vereadores)
        if aut:
            linhas.append(f"Autoria na Câmara: {esc(aut)} +")
    linhas.append(f"Ementa: {esc(p['ementa'])} +")
    linhas.append(url_macro(url_camara(p["url"]), "Ver na Câmara"))
    return "\n".join(linhas)


def autoria(p, nomes_vereadores):
    nomes = []
    for a in p["autores"]:
        if a["categoria"] == "vereador" and a["vereador_id"] in nomes_vereadores:
            nomes.append(nomes_vereadores[a["vereador_id"]])
        elif a["categoria"] == "executivo":
            nomes.append("Poder Executivo")
        elif a["categoria"] == "mesa_diretora":
            nomes.append("Mesa Diretora")
        elif a["categoria"] == "comissao":
            nomes.append(a["original"])
    return ", ".join(sorted(set(nomes), key=lambda s: ascii_slug(s)))


def chave_data(p):
    num = p.get("numero") or 0
    return (p.get("data_protocolo") or "", num, p["id"])
