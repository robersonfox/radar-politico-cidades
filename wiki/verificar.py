#!/usr/bin/env python3
"""Verifica todos os eventos de saida/wiki/eventos contra saida/wiki/entradas e dados/tratado. Sem rede. Sai com erro se algum teste falhar.

1) evento valido (kind 30818, sem id/pubkey/sig, d = nome do arquivo, title, summary <= 160, conteudo = entrada .adoc);
2) hierarquia: so as raizes sem parent, parent existe e e o da regra, sem ciclos, profundidade <= 2;
3) wikilinks [[...]] sem quebra; 4) tamanho < 128 KB com folga para o rodape de visitas;
5) so dado oficial: toda ementa existe literalmente nos dados, todo link externo e do dominio da Camara, dos artigos do projeto ou da fonte academica citada;
6) varredura: e-mail, telefone, CPF e linter de neutralidade (wiki/neutralidade.txt) fora de ementas e de texto copiado dos dados;
7) artigos em saida/artigos (se existirem): d = slug do titulo, resumo <= 160, conteudo igual ao .md, neutralidade, links permitidos.
"""
import json
import os
import re
import sys
from urllib.parse import urlparse

import config
import hierarquia
import neutralidade

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
CFG = config.carregar_ou_sair()
TRAT = config.caminho_tratado()
if not os.path.isdir(TRAT):
    sys.exit(f"{TRAT} não existe; coloque ali os dados tratados (formato em docs/formato-dos-dados.md) ou rode com --exemplo")
SAIDA = config.caminho_saida()
EV, EN = os.path.join(SAIDA, "wiki", "eventos"), os.path.join(SAIDA, "wiki", "entradas")
AR = os.path.join(SAIDA, "artigos")
if not (os.path.isdir(EV) and os.path.isdir(EN)):
    sys.exit(f"{EV} ou {EN} não existe; gere a wiki antes (wiki/roda.sh)")
BASE = CFG["camara"]["url_base"]
HOST_CAMARA = config.host(BASE)
HANDLE = CFG["perfil"]["handle"]
BASE_HAKON = CFG["thehakon"]["base_url"]
D_ART = config.d_artigos(CFG)
FOLGA = 16 * 1024            # reserva para o rodape de visitas (pixel) e variacoes de assinatura
LIMITE = 128 * 1024 - FOLGA
PERMITIDOS = ("https://doi.org/", "http://www.scielo.br/", "https://www.scielo.br/")
_lista = CFG["textos"].get("lista_neutralidade")
PALAVRAS = neutralidade.carregar_palavras(os.path.join(config.RAIZ, _lista) if _lista else None)
RAIZES_ESPERADAS = hierarquia.RAIZES

erros = []


def falha(msg):
    erros.append(msg)


def J(n):
    with open(os.path.join(TRAT, n + ".json"), encoding="utf-8") as f:
        return json.load(f)


def ws(s):
    return re.sub(r"\s+", " ", s).strip()


def desescapa(s):
    return re.sub(r"&#(\d+);", lambda m: chr(int(m.group(1))), s)


def absoluta(u):
    return u if u.startswith("http") else BASE + u


def textos_dos_dados(obj, saida):
    if isinstance(obj, str):
        saida.add(ws(obj))
    elif isinstance(obj, list):
        for x in obj:
            textos_dos_dados(x, saida)
    elif isinstance(obj, dict):
        for x in obj.values():
            textos_dos_dados(x, saida)


eventos = {}
for f in sorted(os.listdir(EV)):
    if f.endswith(".json"):
        with open(os.path.join(EV, f), encoding="utf-8") as fh:
            eventos[f[:-5]] = json.load(fh)
adocs = {f[:-5] for f in os.listdir(EN) if f.endswith(".adoc")}
if set(eventos) != adocs:
    falha(f"entradas e eventos diferem: {sorted(set(eventos) ^ adocs)[:5]}")

# ---- verdade
EMENTAS = set()
LINKS = set()
TEXTOS_DADOS = set()
for nome in ("proposicoes", "pautas", "sessoes", "vereadores", "comissoes", "presencas", "votos"):
    try:
        dados = J(nome)
    except FileNotFoundError:
        if nome != "votos":
            falha(f"dados/tratado/{nome}.json ausente")
        continue
    textos_dos_dados(dados, TEXTOS_DADOS)
    if nome == "proposicoes":
        for p in dados:
            EMENTAS.add(ws(p["ementa"]))
            LINKS.add(absoluta(p["url"]))
    elif nome == "pautas":
        for r in dados:
            if r["ementa"]:
                EMENTAS.add(ws(r["ementa"]))
            if r["documento_url"]:
                LINKS.add(absoluta(r["documento_url"]))
    elif nome == "sessoes":
        for s in dados:
            LINKS.add(absoluta(s["url"]))
            if s.get("video"):
                LINKS.add(s["video"])
    elif nome == "vereadores":
        for v in dados:
            LINKS.add(absoluta(v["url"]))
LINKS |= {CFG["camara"][k] for k in ("url_base", "url_vereadores", "url_sessoes", "url_comissoes", "url_documentos")}
with open(os.path.join(AQUI, "classificacao-f1.json"), encoding="utf-8") as fh:
    f1 = json.load(fh)["fonte"]
LINKS.add(f1["url"])
TEXTOS_DADOS_REPROVADOS = sorted((t for t in TEXTOS_DADOS if t and neutralidade.achados(t, PALAVRAS)), key=len, reverse=True)


def link_permitido(u):
    if u in LINKS or u.startswith(PERMITIDOS):
        return True
    if urlparse(u).netloc.lower() == HOST_CAMARA:
        return True
    for chave in ("apresentacao", "glossario", "classificacao"):
        if u == f"/@{HANDLE}/{D_ART[chave]}":
            return os.path.exists(os.path.join(AR, D_ART[chave] + ".json"))
    return False


def texto_do_projeto(corpo):
    """Texto escrito pelo projeto: sem linhas de ementa, sem URLs e sem trechos copiados dos dados que contenham palavra reprovada."""
    sem = "\n".join(l for l in corpo.split("\n") if not l.startswith("Ementa:"))
    sem = re.sub(r"link:\+\+.*?\+\+", "", sem)
    txt = ws(desescapa(sem))
    for t in TEXTOS_DADOS_REPROVADOS:
        txt = txt.replace(t, " ")
    return txt


R = {"eventos": len(eventos), "ementas_conferidas": 0, "links_conferidos": 0, "wikilinks": 0, "maior_bytes": 0, "maior_d": ""}
ds = set(eventos)
pais = {}
for d, ev in eventos.items():
    tags = {}
    for t in ev["tags"]:
        tags.setdefault(t[0], []).append(t[1:])
    if ev.get("kind") != 30818:
        falha(f"{d}: kind != 30818")
    if any(k in ev for k in ("id", "pubkey", "sig")):
        falha(f"{d}: evento tem id/pubkey/sig")
    if tags.get("d") != [[d]]:
        falha(f"{d}: tag d incorreta")
    if len(tags.get("title", [])) != 1 or not tags["title"][0][0].strip():
        falha(f"{d}: title ausente")
    resumo = (tags.get("summary") or [[""]])[0][0]
    if not resumo or len(resumo) > 160:
        falha(f"{d}: summary ausente ou com {len(resumo)} caracteres")
    with open(os.path.join(EN, d + ".adoc"), encoding="utf-8") as fh:
        if fh.read() != ev["content"]:
            falha(f"{d}: conteudo difere da entrada .adoc")
    pl = tags.get("parent", [])
    if d in RAIZES_ESPERADAS or d in hierarquia.RAIZES_OPCIONAIS:
        if pl:
            falha(f"{d}: raiz com parent")
    else:
        if len(pl) != 1:
            falha(f"{d}: deve ter exatamente um parent")
        else:
            pais[d] = pl[0][0]
            if pais[d] not in ds:
                falha(f"{d}: parent {pais[d]} nao existe")
            try:
                if hierarquia.pai(d, ds) != pais[d]:
                    falha(f"{d}: parent {pais[d]} difere da regra {hierarquia.pai(d, ds)}")
            except ValueError as e:
                falha(str(e))
    if len(ev["tags"][0]) != 2 or not any(t[0] == "t" for t in ev["tags"]):
        falha(f"{d}: tags")
    # tamanho
    e2 = dict(ev, id="0" * 64, pubkey="0" * 64, sig="0" * 128)
    n = len(json.dumps(["EVENT", e2], ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    if n > R["maior_bytes"]:
        R["maior_bytes"], R["maior_d"] = n, d
    if n > LIMITE:
        falha(f"{d}: evento com {n} bytes (limite {LIMITE} com folga para o rodape)")
    corpo = ev["content"]
    # wikilinks
    for alvo in re.findall(r"\[\[([^\[\]|]+)(?:\|[^\[\]]+)?\]\]", corpo):
        R["wikilinks"] += 1
        if hierarquia.normalizar(alvo) not in ds:
            falha(f"{d}: wikilink quebrado [[{alvo}]]")
    # links externos
    for u in re.findall(r"link:\+\+(.*?)\+\+\[", corpo):
        R["links_conferidos"] += 1
        if not link_permitido(u):
            falha(f"{d}: link nao oficial/desconhecido ou artigo ausente {u}")
    for linha in re.findall(r"^image::.*$", corpo, flags=re.M):
        m = re.fullmatch(r"image::(https?://[^\s\[\]{}]+)\[Foto de [^\[\]]*\]", linha)
        R["links_conferidos"] += 1
        if not m:
            falha(f"{d}: linha de imagem fora do padrao ou com caracteres invalidos: {linha[:80]}")
        elif not link_permitido(m.group(1)):
            falha(f"{d}: imagem fora do dominio da Camara {m.group(1)}")
    # ementas
    for linha in corpo.split("\n"):
        m = re.match(r"Ementa: (.*?)(?: \+)?$", linha)
        if m:
            R["ementas_conferidas"] += 1
            if ws(desescapa(m.group(1))) not in EMENTAS:
                falha(f"{d}: ementa nao encontrada nos dados: {m.group(1)[:60]}")
    # varredura (fora das ementas)
    sem_ementa = "\n".join(l for l in corpo.split("\n") if not l.startswith("Ementa:"))
    sem_ementa = re.sub(r"link:\+\+.*?\+\+", "", sem_ementa)
    if re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", desescapa(sem_ementa).replace("@" + HANDLE, "")):
        falha(f"{d}: parece conter e-mail")
    if re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\(\d{2}\)\s?\d{4,5}-\d{4}", desescapa(corpo)):
        falha(f"{d}: parece conter CPF ou telefone")
    titulo, resumo_txt = tags["title"][0][0], resumo
    for p in neutralidade.achados(texto_do_projeto(corpo + "\n" + titulo + "\n" + resumo_txt), PALAVRAS):
        falha(f"{d}: palavra de julgamento '{p}' em texto do projeto")

# raizes presentes
for r in RAIZES_ESPERADAS:
    if r not in ds:
        falha(f"raiz ausente: {r}")
# ciclos e profundidade
prof_max = 0
for d in pais:
    visto, atual, prof = {d}, d, 0
    while atual in pais:
        atual = pais[atual]
        prof += 1
        if atual in visto:
            falha(f"ciclo em {d}")
            break
        visto.add(atual)
    if prof > 2:
        falha(f"{d}: profundidade {prof} (maximo 2)")
    prof_max = max(prof_max, prof)
sem_pai = sorted(d for d in ds if d not in pais)
if set(sem_pai) != (set(RAIZES_ESPERADAS) | hierarquia.RAIZES_OPCIONAIS) & ds:
    falha(f"paginas sem parent alem das raizes: {sorted(set(sem_pai) - set(RAIZES_ESPERADAS) - hierarquia.RAIZES_OPCIONAIS)}")

# ---- artigos
n_artigos = 0
if os.path.isdir(AR):
    for f in sorted(os.listdir(AR)):
        if not f.endswith(".json"):
            continue
        n_artigos += 1
        with open(os.path.join(AR, f), encoding="utf-8") as fh:
            a = json.load(fh)
        d = f[:-5]
        if set(a) != {"d", "title", "summary", "tags_t", "image"}:
            falha(f"artigo {d}: campos do json diferentes do contrato")
            continue
        if a["d"] != d or a["d"] != config.slugify(a["title"]):
            falha(f"artigo {d}: d difere do slug do título")
        if not a["summary"] or len(a["summary"]) > 160:
            falha(f"artigo {d}: summary ausente ou com {len(a['summary'])} caracteres")
        if len(a["title"]) > 150:
            falha(f"artigo {d}: título com mais de 150 caracteres")
        if not a["tags_t"]:
            falha(f"artigo {d}: sem tags")
        if not os.path.exists(os.path.join(AR, d + ".md")):
            falha(f"artigo {d}: .md ausente")
            continue
        with open(os.path.join(AR, d + ".md"), encoding="utf-8") as fh:
            md = fh.read()
        for p in neutralidade.achados(texto_do_projeto(md + "\n" + a["title"] + "\n" + a["summary"]), PALAVRAS):
            falha(f"artigo {d}: palavra de julgamento '{p}'")
        if re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", re.sub(r"\(.*?\)", "", md).replace("@" + HANDLE, "")):
            falha(f"artigo {d}: parece conter e-mail")
        for u in re.findall(r"\]\((.*?)\)", md):
            R["links_conferidos"] += 1
            m = re.fullmatch(re.escape(BASE_HAKON) + "/@" + re.escape(HANDLE) + r"/(?:wiki/)?([^/]+)", u)
            if m:
                alvo = m.group(1)
                if "/wiki/" in u:
                    if alvo not in ds:
                        falha(f"artigo {d}: link para página da wiki inexistente {u}")
                elif not os.path.exists(os.path.join(AR, alvo + ".json")):
                    falha(f"artigo {d}: link para artigo inexistente {u}")
            elif not (link_permitido(u) and not u.startswith("/@")):
                falha(f"artigo {d}: link não permitido {u}")

por_raiz = {}
for d in ds:
    x = d
    while x in pais:
        x = pais[x]
    por_raiz[x] = por_raiz.get(x, 0) + 1
print(f"eventos: {R['eventos']}; por raiz: {dict(sorted(por_raiz.items()))}; artigos: {n_artigos}")
print(f"wikilinks conferidos: {R['wikilinks']}; links externos conferidos: {R['links_conferidos']}; ementas conferidas literalmente: {R['ementas_conferidas']}")
print(f"profundidade maxima: {prof_max}; maior evento: {R['maior_d']} ({R['maior_bytes']} bytes de {128 * 1024}; limite de verificacao {LIMITE})")
if erros:
    print(f"FALHOU: {len(erros)} problema(s)")
    for e in erros[:40]:
        print(" -", e)
    sys.exit(1)
print("OK: todos os testes passaram")
