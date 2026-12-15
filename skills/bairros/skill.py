"""Skill bairros: raiz `bairros` e uma página por bairro citado nas ementas das proposições dos vereadores. Só biblioteca padrão."""
import re
import unicodedata
from difflib import SequenceMatcher

DADOS = ["proposicoes"]
RAIZ = {"d": "bairros", "tags": ["bairro"]}
MAX_PALAVRAS = 6
PARAR = {"rua", "avenida", "av", "praca", "prefeitura", "municipio", "camara", "rodovia", "estrada", "travessa", "alameda", "beco",
         "viaduto", "br", "mg"}
CONECTIVOS = {"da", "de", "do", "das", "dos", "di", "du"}

TOKEN = r"[A-ZÀ-ÝÇ0-9][\wÀ-ÿ'’\-]*"
CONECTIVO = r"(?:d[aeo]s?|di|du)"
NOME = rf"{TOKEN}(?:\s+(?:{CONECTIVO}\s+)?{TOKEN})*"
RE_CHAVE = re.compile(r"\b[Bb]airro(s?)\s+")
RE_NOME = re.compile(NOME)
RE_SEPARADOR = re.compile(r"\s*(?:,|\se)\s+")


# ---------------------------------------------------------------- extração

def chave(nome):
    """Grafia sem acento, caixa e pontuação, com hífens: é também o que vai no `d` da página, então grafias que dão o mesmo `d` ficam juntas."""
    sem = "".join(c for c in unicodedata.normalize("NFKD", nome) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", sem.lower()).strip("-")


def _limpar(nome):
    """Corta o nome na primeira palavra de rua ou órgão ('Centro Prefeitura' -> 'Centro'); sem nome sobra None."""
    palavras = []
    for t in nome.split():
        if chave(t) in PARAR:
            break
        palavras.append(t)
    while palavras and chave(palavras[-1]) in CONECTIVOS:
        palavras.pop()
    if not palavras or all(chave(t).isdigit() for t in palavras) or len(palavras) > MAX_PALAVRAS:
        return None
    return " ".join(palavras)


def _maiuscula(texto):
    letras = [c for c in texto if c.isalpha()]
    return bool(letras) and sum(c.isupper() for c in letras) / len(letras) > 0.6


def extrair_bairros(ementa):
    """Nomes escritos depois de 'bairro'/'bairros' na ementa, como estão escritos. Ementa em caixa alta é ignorada."""
    if not ementa or _maiuscula(ementa):
        return []
    nomes = []
    for achado in RE_CHAVE.finditer(ementa):
        plural = bool(achado.group(1))
        pos = achado.end()
        while True:
            m = RE_NOME.match(ementa, pos)
            if not m:
                break
            nome = _limpar(m.group(0))
            if nome:
                nomes.append(nome)
            if not plural:
                break
            sep = RE_SEPARADOR.match(ementa, m.end())
            if not sep:
                break
            pos = sep.end()
    return nomes


def agrupar(ctx):
    """{chave: {'nome': grafia mais usada, 'grafias': Counter, 'props': [proposições]}} das proposições com autoria de vereador."""
    from collections import Counter
    ids = {v["id"] for v in ctx["vereadores"]}
    grupos = {}
    for p in ctx["dados"]("proposicoes"):
        if not any(a["categoria"] == "vereador" and a["vereador_id"] in ids for a in p["autores"]):
            continue
        for nome in set(extrair_bairros(p.get("ementa"))):
            if not chave(nome):
                continue
            g = grupos.setdefault(chave(nome), {"grafias": Counter(), "props": [], "ids": set()})
            g["grafias"][nome] += 1
            if p["id"] not in g["ids"]:
                g["ids"].add(p["id"])
                g["props"].append(p)
    for g in grupos.values():
        g["nome"] = sorted(g["grafias"].items(), key=lambda x: (-x[1], x[0]))[0][0]
    return grupos


def parecidos(chaves):
    """Pares de nomes parecidos (grafia próxima, ou um é o outro com um prefixo). Só informa: não junta nomes."""
    chaves = sorted(chaves)
    pares = []
    for i, a in enumerate(chaves):
        for b in chaves[i + 1:]:
            if b.endswith("-" + a) or a.endswith("-" + b):
                pares.append((a, b))
            elif abs(len(a) - len(b)) <= 4:
                m = SequenceMatcher(None, a, b)
                if m.real_quick_ratio() >= 0.9 and m.quick_ratio() >= 0.9 and m.ratio() >= 0.9:
                    pares.append((a, b))
    return pares


# ---------------------------------------------------------------- páginas

def _plural(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


def paginas(ctx, w):
    C = ctx["comum"]
    grupos = agrupar(ctx)
    if not grupos:
        return
    d_de = {k: "bairro-" + k + ("-nome" if re.search(r"-parte-\d+$", k) else "") for k in grupos}
    ordem = sorted(grupos)
    nomes_vereadores = {v["id"]: v["nome_parlamentar"] for v in ctx["vereadores"]}
    escopo = (f"Proposições dos {len(ctx['vereadores'])} vereadores da legislatura atual, {C.ANOS_TEXTO}, lidas nas "
              f"{C.url_macro(C.URL_GLOSSARIO, 'ementas')} (resumo oficial de cada proposição), conforme o site da Câmara em {C.data_coleta()}. "
              f"Proposições do Executivo, da Mesa Diretora e de outros anos não entram. Os números são contagem deste projeto, feita por um programa."
              f"{C.AVISO_AMOSTRA}")
    for k in ordem:
        _pagina_bairro(C, w, grupos[k], d_de[k], nomes_vereadores, escopo, ctx)
    _pagina_raiz(C, w, grupos, d_de, ordem, escopo, ctx)


def _pagina_bairro(C, w, g, d, nomes_vereadores, escopo, ctx):
    nome = g["nome"]
    props = sorted(g["props"], key=C.chave_data, reverse=True)
    contagem = {}
    for p in props:
        for vid in {a["vereador_id"] for a in p["autores"] if a["categoria"] == "vereador" and a["vereador_id"] in nomes_vereadores}:
            contagem[vid] = contagem.get(vid, 0) + 1
    por_vereador = [f"* {C.wl(ctx['d_vereador']({'nome_parlamentar': nomes_vereadores[vid]}), nomes_vereadores[vid])}: "
                    f"{_plural(n, 'proposição', 'proposições')}" for vid, n in
                    sorted(contagem.items(), key=lambda x: C.ascii_slug(nomes_vereadores[x[0]]))]
    outras = [x for x in g["grafias"] if x != nome]
    grafias = (f" O nome também aparece escrito como: {', '.join(C.esc(x) for x in sorted(outras))}." if outras else "")
    cab = "\n\n".join([
        f"O nome aparece como está escrito nas ementas.{grafias} Não é lista oficial de bairros: {C.wl('bairros', 'veja como foi feita a lista')}. {escopo}",
        f"== Proposições que citam {C.esc(nome)}",
        f"Proposições achadas nestes dados que citam este bairro (contagem deste projeto, feita por um programa que lê as ementas): {len(props)}. "
        f"Mais recentes primeiro. Uma proposição que cita dois bairros aparece nas duas páginas.",
        "=== Vereadores com proposições neste bairro",
        "Ordem alfabética do nome, sem nota nem comparação. O número é a quantidade de proposições deste bairro em que o vereador consta na autoria; "
        "a Câmara lista todos os autores no mesmo campo e uma proposição com vários autores conta para cada um deles.",
        "\n".join(por_vereador),
        "=== Lista completa",
    ])
    fim = f"Veja também: {C.wl('bairros', 'Bairros')} - {C.wl('vereadores', 'Vereadores')}"
    C.paginar(w, d, f"Bairro {nome}",
              f"{len(props)} proposições de vereadores que citam o bairro {nome}, {C.ANOS_TEXTO}, com link da Câmara. Conteúdo não oficial.",
              cab, [("Lista completa", C.item_proposicao(p, nomes_vereadores)) for p in props], fim)


def _pagina_raiz(C, w, grupos, d_de, ordem, escopo, ctx):
    cidade = C.CFG["cidade"]["nome"]
    cab = "\n\n".join([
        f"*Esta página não é a lista oficial de bairros de {C.esc(cidade)}.* Ela mostra só os *{len(grupos)} nomes que aparecem escritos como "
        f"\"bairro\" nas ementas* das proposições dos vereadores. Um bairro que nunca foi citado não está aqui, e isso não quer dizer que ele não exista.",
        "Os nomes estão como foram escritos nas ementas. Podem ser bairro, parte de bairro, nome popular ou erro de digitação. "
        "Não corrigimos nem juntamos nomes por conta própria. Um nome é lido só quando vem escrito com inicial maiúscula depois da palavra \"bairro\".",
        escopo,
        "== Como achar o seu bairro",
        "Use a busca do navegador (Ctrl+F no computador) nesta página, ou a pesquisa no topo do blog, que procura pelo título. "
        "Cada bairro tem a sua própria página, com o título \"Bairro (nome)\". Se o seu bairro tem mais de uma forma de escrever, procure pelas duas.",
    ])
    itens = []
    for k in ordem:
        inicial = k[:1].upper() if k[:1].isalpha() else "0-9"
        n = len(grupos[k]["props"])
        itens.append((f"Bairros citados, letra {inicial}",
                      f"* {C.wl(d_de[k], grupos[k]['nome'])} - {_plural(n, 'proposição achada', 'proposições achadas')} nestes dados"))
    pares = parecidos(list(grupos))
    if pares:
        itens.append(("Nomes parecidos", "Nomes escritos de forma parecida. Podem ser o mesmo bairro ou bairros diferentes; este projeto não os junta.\n"))
        itens += [("Nomes parecidos", f"* {C.wl(d_de[a], grupos[a]['nome'])} e {C.wl(d_de[b], grupos[b]['nome'])}") for a, b in pares]
    fim = "\n\n".join([
        f"== Fonte\n\n{C.url_macro(C.URL_DOCUMENTOS, 'Proposições na Câmara')}. Dados coletados em {C.data_coleta()}.",
        f"Veja também: {C.wl('vereadores', 'Vereadores')} - {C.wl('prefeito', 'Prefeito')}",
    ])
    C.paginar(w, "bairros", "Bairros",
              f"{len(grupos)} bairros citados em proposições dos vereadores, {C.ANOS_TEXTO}, com suas proposições. Não é lista oficial completa de bairros.",
              cab, itens, fim)
