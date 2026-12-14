#!/usr/bin/env python3
"""Coletor para câmaras que usam a plataforma "Sistema Legislativo". Só biblioteca padrão (urllib + html.parser).

Uso: python3 coletor/sistema_legislativo.py --config <cidade.config.json> [--anos 2026] [--limite 200]
                                             [--limite-sessoes 15] [--max-requisicoes 300] [--somente-cache]
Lê `camara.url_base`, `anos` e `data_coleta` do config e grava, relativo à pasta do config, `dados/bruto/` (cache das
páginas HTML) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Coleta educada: uma requisição por vez, pausa mínima de 2 s entre requisições, cache em disco.
O cache é compatível entre execuções e coletores: o nome do arquivo é `sha1(url)[:16].html`, com a URL completa da página.
Com `--somente-cache` nada vai à rede: página ausente do cache interrompe a execução.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import USER_AGENT, ColetaErro, gravar, norm, slug  # noqa: E402

sys.dont_write_bytecode = True
ORDEM = "Documento.ano DESC,Documento.numero DESC"
TAMANHO_PADRAO = 20
MESES = {"janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
         "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
VAZIOS = {"br", "img", "input", "meta", "link", "hr", "area", "base", "col", "embed", "source", "track", "wbr", "param"}
BLOCOS = {"p", "div", "li", "ul", "ol", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "section", "br", "button", "table"}
ICONES = {"google-icon", "material-symbols-outlined"}


# ---------------------------------------------------------------- HTML mínimo (árvore + seletores)

class No:
    __slots__ = ("tag", "attrs", "filhos", "pai")

    def __init__(self, tag, attrs=None, pai=None):
        self.tag, self.attrs, self.filhos, self.pai = tag, dict(attrs or {}), [], pai

    def get(self, chave, padrao=None):
        v = self.attrs.get(chave)
        return padrao if v is None else v

    def classes(self):
        return set((self.attrs.get("class") or "").split())


class Construtor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.raiz = No("[raiz]")
        self.atual = self.raiz

    def _novo(self, tag, attrs):
        n = No(tag, [(k, v if v is not None else "") for k, v in attrs], self.atual)
        self.atual.filhos.append(n)
        return n

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            n = self.atual
            while n is not self.raiz and n.tag not in ("ul", "ol"):
                if n.tag == "li":
                    self.atual = n.pai
                    break
                n = n.pai
        n = self._novo(tag, attrs)
        if tag not in VAZIOS:
            self.atual = n

    def handle_startendtag(self, tag, attrs):
        self._novo(tag, attrs)

    def handle_endtag(self, tag):
        n = self.atual
        while n is not self.raiz:
            if n.tag == tag:
                self.atual = n.pai
                return
            n = n.pai

    def handle_data(self, dados):
        if self.atual.tag not in ("script", "style"):
            self.atual.filhos.append(dados)


def arvore(html):
    c = Construtor()
    c.feed(html or "")
    c.close()
    return c.raiz


def _descendentes(no):
    for f in no.filhos:
        if isinstance(f, No):
            yield f
            yield from _descendentes(f)


_TOKEN = re.compile(r"(>)|([^\s>]+)")
_PARTE = re.compile(r"\.([\w-]+)|#([\w-]+)|\[([\w-]+)(?:([\^\*\$]?=)[\"']?([^\]\"']*)[\"']?)?\]")


def _composto(texto):
    m = re.match(r"[A-Za-z][\w-]*", texto)
    tag = m.group(0).lower() if m else None
    return tag, _PARTE.findall(texto[m.end() if m else 0:])


def _sequencia(seletor):
    seq, comb = [], " "
    for filho, simples in _TOKEN.findall(seletor.strip()):
        if filho:
            comb = ">"
        else:
            seq.append((comb, _composto(simples)))
            comb = " "
    return seq


def _simples(no, composto):
    tag, partes = composto
    if tag and no.tag != tag:
        return False
    for cls, ident, attr, op, valor in partes:
        if cls and cls not in no.classes():
            return False
        if ident and no.get("id") != ident:
            return False
        if attr:
            atual = no.attrs.get(attr)
            if atual is None:
                return False
            if (op == "=" and atual != valor) or (op == "^=" and not atual.startswith(valor)) or \
                    (op == "*=" and valor not in atual) or (op == "$=" and not atual.endswith(valor)):
                return False
    return True


def _casa(no, seq, i):
    comb, composto = seq[i]
    if not _simples(no, composto):
        return False
    if i == 0:
        return True
    if comb == ">":
        return no.pai is not None and _casa(no.pai, seq, i - 1)
    p = no.pai
    while p is not None:
        if _casa(p, seq, i - 1):
            return True
        p = p.pai
    return False


def selecionar(no, seletor):
    """Subconjunto de seletores CSS: tag, .classe, #id, [attr], [attr^=x], [attr*=x], descendente, '>' e vírgula."""
    sequencias = [_sequencia(s) for s in seletor.split(",") if s.strip()]
    return [d for d in _descendentes(no) if any(_casa(d, s, len(s) - 1) for s in sequencias)]


def um(no, seletor):
    achados = selecionar(no, seletor) if no is not None else []
    return achados[0] if achados else None


def remover(no):
    if no is not None and no.pai is not None:
        no.pai.filhos = [f for f in no.pai.filhos if f is not no]


def _coletar_texto(no, saida):
    for f in no.filhos:
        if isinstance(f, str):
            saida.append(f)
        elif not (f.classes() & ICONES):
            if f.tag in BLOCOS:
                saida.append(" ")
            _coletar_texto(f, saida)
            if f.tag in BLOCOS:
                saida.append(" ")


def texto(no):
    if no is None:
        return ""
    saida = []
    _coletar_texto(no, saida)
    return re.sub(r"\s+", " ", "".join(saida).replace("\xa0", " ")).strip()


# ---------------------------------------------------------------- helpers de texto e data

def chave_nome(s):
    return re.sub(r"\s+", " ", norm(s))


def data_br(s):
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def data_extenso(s):
    """'11 de dezembro de 2026 | Ordinária' -> '2026-12-11'."""
    m = re.search(r"(\d{1,2}) de (\w+) de (\d{4})", s or "")
    if not m or m.group(2).lower() not in MESES:
        return None
    return f"{m.group(3)}-{MESES[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"


def id_final(url):
    m = re.search(r"-(\d+)\s*$", url or "")
    return int(m.group(1)) if m else None


def ultimo_segmento(url):
    return urllib.parse.urlparse((url or "").strip()).path.rstrip("/").rsplit("/", 1)[-1]


def ultimo_numero(url):
    m = re.search(r"(\d+)/?$", url or "")
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- classificação por palavras-chave

def grupo_do_tipo(rotulo):
    """Grupo do contrato a partir do rótulo oficial do tipo; None para o que não é proposição (ex.: ofício)."""
    n = norm(rotulo)
    if n.startswith("INDICACAO"):
        return "indicacao"
    if n.startswith("MOCAO"):
        return "mocao"
    if n.startswith(("PROJETO", "PROPOSTA DE EMENDA")):
        return "projeto"
    if re.match(r"(LEI|DECRETO|RESOLUCAO)\b", n) or n.startswith("EMENDA A LEI ORGANICA"):
        return "norma"
    if n.startswith(("REQUERIMENTO", "PORTARIA", "INSTRUCAO NORMATIVA")):
        return "outro"
    return None


def parse_tipos(html):
    """Tipos de documento listados no índice do site: [{'tipo', 'subtipo', 'rotulo'}] na ordem do menu."""
    vistos, saida = set(), []
    for a in selecionar(arvore(html), "a[href]"):
        m = re.search(r"/documentos/tipo:([^/?#\s]+)/subtipo:([^/?#\s]+)", a.get("href"))
        rotulo = texto(a)
        if m and rotulo and (m.group(1), m.group(2)) not in vistos:
            vistos.add((m.group(1), m.group(2)))
            saida.append({"tipo": m.group(1), "subtipo": m.group(2), "rotulo": rotulo})
    return saida


# ---------------------------------------------------------------- parsers

def total_registros(html):
    m = re.search(r"\(([\d\.]+) registros? encontrados?", html)
    if m:
        return int(m.group(1).replace(".", ""))
    return 0 if "Nenhum registro encontrado" in html else None


def parse_lista(html):
    """Itens de /documentos/...: título, data do protocolo, situação, autores, ementa e link."""
    itens = []
    for desc in selecionar(arvore(html), "p.document-desc"):
        coluna = desc.pai
        linha = coluna.pai if coluna is not None else None
        titulo = texto(um(coluna, ".title-link"))
        sub = texto(um(coluna, ".sub-title"))
        link = um(linha, "a.btn-more") if linha is not None else None
        m_sit = re.search(r"Situação:\s*(.*?)(?:,\s*Processo:|$)", sub)
        m_num = re.search(r"(\d[\d.]*)\s*/\s*(\d{4})", titulo)
        itens.append({
            "titulo": titulo,
            "numero": int(m_num.group(1).replace(".", "")) if m_num else None,
            "data_protocolo": data_br(sub),
            "situacao": m_sit.group(1).strip() if m_sit else "",
            "autores_original": texto(um(coluna, ".autores")),
            "ementa": texto(desc),
            "url": link.get("href") if link is not None else None,
        })
    return itens


def parse_vereadores(html):
    saida = []
    for a in selecionar(arvore(html), "ul.list-vereadores a.list-link"):
        img = um(a, "img")
        saida.append({
            "nome_completo": (img.get("alt", "") if img is not None else "").strip(),
            "nome_parlamentar": texto(um(a, ".vereador-nome")),
            "partido": texto(um(a, ".vereador-desc")),
            "url": a.get("href", "").strip(),
        })
    return saida


def link_do_mandato(html):
    for a in selecionar(arvore(html), "a[href]"):
        m = re.search(r"/vereadores/mandato:[^/?#\s]+/exercicio:1\b", a.get("href"))
        if m:
            return m.group(0)
    return None


def parse_comissoes(html, ano_padrao=None):
    m = re.search(r"Membros em exercicio no ano (\d{4})", html)
    ano = int(m.group(1)) if m else ano_padrao
    saida = []
    for li in selecionar(arvore(html), "ul.list-comissao > li.list-item"):
        nome = texto(um(li, ".comissao-name"))
        tipo = texto(um(li, ".comissao-desc"))
        for ul in selecionar(li, ".comissao-detalhes ul.comissao-membros"):
            atuou = texto(um(ul, "p")).startswith("Membros que atuaram")
            for item in selecionar(ul, "li.comissao-membros-item"):
                bruto = texto(um(item, ".comissao-membros-nome"))
                periodo = re.search(r"\(De (\d{2}/\d{2}/\d{4}) at[ée] (\d{2}/\d{2}/\d{4})\)", bruto)
                membro = re.sub(r"\s*\(De .*?\)\s*$", "", bruto).strip()
                membro = re.sub(r"^\*+\s*|\s*\*+$", "", membro)
                saida.append({
                    "ano_referencia": ano, "comissao": nome, "tipo_comissao": tipo,
                    "lista": "atuou_no_ano" if atuou else "em_exercicio",
                    "cargo": texto(um(item, ".comissao-membros-cargo")), "membro": membro,
                    "inicio": data_br(periodo.group(1)) if periodo else None,
                    "fim": data_br(periodo.group(2)) if periodo else None,
                })
    return saida


def parse_lista_sessoes(html):
    saida = []
    for a in selecionar(arvore(html), "ul.list-sessoes a.list-link"):
        t = texto(a)
        m = re.match(r"(\d{2}/\d{2}/\d{4})\s*-\s*(.*)$", t)
        saida.append({"data": data_br(t), "titulo": m.group(2) if m else t, "url": a.get("href", "").strip()})
    paginas = [int(x) for x in re.findall(r"/page:(\d+)", html)]
    return saida, (max(paginas) if paginas else 1)


def _ementa_do_item(p):
    filhos = list(p.filhos)
    while filhos and isinstance(filhos[0], str) and not filhos[0].strip():
        filhos.pop(0)
    if filhos and isinstance(filhos[0], No) and filhos[0].tag == "strong" and texto(filhos[0]) == "Ementa":
        filhos.pop(0)
    tmp = No("p")
    tmp.filhos = filhos
    return texto(tmp)


def parse_sessao(html):
    raiz = arvore(html)
    sub = texto(um(raiz, ".wrap-title-page .title p"))
    pauta = texto(um(raiz, "#pauta-sessao .into"))
    hora = re.search(r"Data:\s*\d{2}/\d{2}/\d{4} às (\d{2}:\d{2})", pauta)
    presencas = []
    for a in selecionar(raiz, ".wrap-presencas a.item-full-people"):
        presencas.append({"nome_completo": texto(um(a, ".title")), "situacao": texto(um(a, ".info")),
                          "vereador_url": a.get("href", "").strip()})
    video = um(raiz, '.wrap-videos-sessao iframe[src^="http"], .wrap-videos-sessao iframe[src^="//"], '
                     '.wrap-videos-sessao a[href^="http"]')
    link_video = (video.get("src") or video.get("href")) if video is not None else None
    if link_video and link_video.startswith("//"):
        link_video = "https:" + link_video
    materias = []
    for bloco_id, nome in (("materias-apresentacao-bloco", "apresentacao"), ("materias-discussao-bloco", "discussao_votacao")):
        sec = um(raiz, "#" + bloco_id)
        if sec is None:
            continue
        for ordem, it in enumerate(selecionar(sec, ".item-full-accordion"), 1):
            titulo = um(it, ".open-accordion span.title")
            res = um(titulo, ".resultado-votacao") if titulo is not None else None
            resultado = texto(res)
            remover(res)
            ementa_p = um(it, ".content-accordion p")
            doc = um(it, 'a[href^="/documento/"]')
            voto = um(it, "a[data-ajax]")
            materias.append({
                "bloco": nome, "ordem": ordem, "titulo": texto(titulo), "resultado": resultado or None,
                "autoria_original": ", ".join(t for t in (texto(s) for s in selecionar(it, ".author span")) if t),
                "ementa": _ementa_do_item(ementa_p) if ementa_p is not None else "",
                "documento_url": doc.get("href") if doc is not None else None,
                "votacao_url": voto.get("data-ajax") if voto is not None else None,
            })
    return {"titulo": texto(um(raiz, ".wrap-title-page h1")), "data": data_extenso(sub),
            "tipo": sub.split("|")[-1].strip() if "|" in sub else None, "hora": hora.group(1) if hora else None,
            "presencas": presencas, "video": link_video, "materias": materias}


def parse_votos(html):
    return [{"parlamentar": texto(um(it, ".title")), "voto": texto(um(it, ".info"))}
            for it in selecionar(arvore(html), ".item-small-people")]


# ---------------------------------------------------------------- acesso às páginas

class Cliente:
    def __init__(self, pasta_bruto, pausa=2.0, max_requisicoes=150, abrir=None, dormir=time.sleep, somente_cache=False):
        self.pasta = pasta_bruto
        self.pausa = max(pausa, 2.0)
        self.max = max_requisicoes
        self.abrir = abrir or self._abrir
        self.dormir = dormir
        self.somente_cache = somente_cache
        self.requisicoes = 0
        self.do_cache = 0
        self._ultima = None
        if not somente_cache:
            os.makedirs(pasta_bruto, exist_ok=True)

    @staticmethod
    def _abrir(url):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8", "replace")

    def _arquivo(self, url):
        return os.path.join(self.pasta, hashlib.sha1(url.encode()).hexdigest()[:16] + ".html")

    def get(self, url):
        arq = self._arquivo(url)
        if os.path.isfile(arq):
            self.do_cache += 1
            with open(arq, encoding="utf-8", errors="replace") as f:
                return f.read()
        if self.somente_cache:
            raise ColetaErro(f"página ausente do cache (--somente-cache): {url}")
        if self.requisicoes >= self.max:
            raise ColetaErro(f"limite de {self.max} requisições atingido; aumente --max-requisicoes ou reduza o escopo")
        if self._ultima is not None:
            falta = self.pausa - (time.monotonic() - self._ultima)
            if falta > 0:
                self.dormir(falta)
        corpo = None
        for tentativa in range(3):
            self.requisicoes += 1
            try:
                corpo = self.abrir(url)
                break
            except (urllib.error.URLError, TimeoutError) as e:
                if isinstance(e, urllib.error.HTTPError) and e.code < 500:
                    raise ColetaErro(f"HTTP {e.code} em {url}")
                if tentativa == 2 or self.requisicoes >= self.max:
                    raise ColetaErro(f"falha de rede em {url}: {e}")
                self.dormir(self.pausa * 2)
            finally:
                self._ultima = time.monotonic()
        with open(arq, "w", encoding="utf-8") as f:
            f.write(corpo)
        return corpo


# ---------------------------------------------------------------- coleta

class Coleta:
    def __init__(self, cli, cfg, anos, limite=200, limite_sessoes=15):
        self.c = cli
        self.cfg = cfg
        self.anos = anos
        self.limite = limite
        self.limite_sessoes = limite_sessoes
        self.coleta = cfg["data_coleta"]
        self.base = cfg["camara"]["url_base"].rstrip("/")
        self.avisos = []
        self.atingiu = set()

    def pagina(self, caminho):
        return self.c.get(caminho if re.match(r"https?://", caminho) else self.base + caminho)

    def tratar(self):
        self.vereadores()
        self.comissoes()
        self.proposicoes()
        self.sessoes()
        return {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": self.r_sessoes,
                "presencas": self.r_presencas, "pautas": self.r_pautas, "comissoes": self.r_comissoes, "votos": self.r_votos}

    def cobertura(self):
        amostra = not set(self.cfg["anos"]) <= set(self.anos) or bool(self.atingiu)
        return {"anos_coletados": sorted(self.anos), "amostra": amostra,
                "limites": {"materias": self.limite, "sessoes": self.limite_sessoes}}

    # vereadores
    def vereadores(self):
        html = self.pagina("/vereadores")
        mandato = link_do_mandato(html)
        lista = parse_vereadores(self.pagina(mandato) if mandato else html)
        self.r_vereadores = []
        self.por_url, self.por_completo, self.por_parlamentar = {}, {}, {}
        for v in lista:
            vid = slug(ultimo_segmento(v["url"]) or v["nome_parlamentar"])
            reg = {"id": vid, "nome_parlamentar": v["nome_parlamentar"], "partido": v["partido"], "url": v["url"]}
            self.r_vereadores.append(reg)
            self.por_url[v["url"]] = reg
            if v["nome_completo"]:
                self.por_completo[chave_nome(v["nome_completo"])] = reg
            self.por_parlamentar[chave_nome(v["nome_parlamentar"])] = reg
        if not lista:
            self.avisos.append("nenhum vereador reconhecido na página de vereadores: o layout do site pode exigir ajuste")

    def vereador_por_nome(self, nome):
        k = chave_nome(nome)
        return self.por_completo.get(k) or self.por_parlamentar.get(k)

    def autor(self, nome):
        reg = self.vereador_por_nome(nome)
        k = chave_nome(nome)
        if reg:
            return {"original": nome, "categoria": "vereador", "vereador_id": reg["id"]}
        if "PODER EXECUTIVO" in k or k.startswith("PREFEIT"):
            cat = "executivo"
        elif k == "MESA DIRETORA":
            cat = "mesa_diretora"
        elif k.startswith("COMISSAO"):
            cat = "comissao"
        else:
            cat = "outro"
        return {"original": nome, "categoria": cat, "vereador_id": None}

    def autores(self, texto_autores):
        return [self.autor(p.strip()) for p in (texto_autores or "").split(",") if p.strip()]

    # comissões
    def comissoes(self):
        html = self.pagina("/comissoes")
        m = re.search(r"Membros em exercicio no ano (\d{4})", html)
        atual = int(m.group(1)) if m else None
        self.r_comissoes = []
        for ano in self.anos:
            h = html if ano == atual else self.pagina(f"/comissoes/ano:{ano}")
            for r in parse_comissoes(h, ano):
                reg = self.vereador_por_nome(r["membro"])
                r["vereador_id"] = reg["id"] if reg else None
                self.r_comissoes.append(r)
        self.nomes_comissoes = sorted({r["comissao"] for r in self.r_comissoes}, key=len, reverse=True)

    # proposições
    def url_lista(self, tipo, ano, pagina=1):
        u = f"{self.base}/documentos/tipo:{tipo['tipo']}/subtipo:{tipo['subtipo']}/ano:{ano}/ordem:" + urllib.parse.quote(ORDEM)
        return u + (f"/page:{pagina}" if pagina > 1 else "")

    def itens_do_tipo(self, tipo, ano, maximo):
        h = self.c.get(self.url_lista(tipo, ano))
        total = total_registros(h)
        itens = parse_lista(h)
        tamanho = len(itens) or TAMANHO_PADRAO
        paginas = -(-(total or 0) // tamanho)
        for p in range(2, paginas + 1):
            if len(itens) >= maximo:
                break
            mais = parse_lista(self.c.get(self.url_lista(tipo, ano, p)))
            if not mais:
                break
            itens += mais
        return itens, total

    def proposicoes(self):
        tipos = []
        for t in parse_tipos(self.pagina("/documentos")):
            grupo = grupo_do_tipo(t["rotulo"])
            if grupo:
                tipos.append(dict(t, grupo=grupo))
        if not tipos:
            self.avisos.append("nenhum tipo de documento reconhecido no índice de documentos: o layout do site pode exigir ajuste")
        self.r_proposicoes = []
        vistos = set()
        for ano in self.anos:
            for tipo in tipos:
                falta = self.limite - len(self.r_proposicoes)
                if falta <= 0:
                    break
                itens, total = self.itens_do_tipo(tipo, ano, falta)
                lidos = len({i["url"] for i in itens})
                if total is not None and total <= falta and lidos != total:
                    self.avisos.append(f"{tipo['rotulo']}/{ano}: o site informa {total} registro(s) e a leitura trouxe {lidos} único(s)")
                gravadas = 0
                for i in itens:
                    if gravadas >= falta:
                        break
                    if i["url"] in vistos:
                        continue
                    vistos.add(i["url"])
                    gravadas += 1
                    self.r_proposicoes.append(self.proposicao(i, tipo, ano))
        if len(self.r_proposicoes) >= self.limite:
            self.atingiu.add("materias")

    def proposicao(self, i, tipo, ano):
        autores = self.autores(i["autores_original"])
        executivo = any(a["categoria"] == "executivo" for a in autores) or "EXECUTIVO" in norm(tipo["rotulo"])
        return {"id": id_final(i["url"]) or slug(ultimo_segmento(i["url"])), "grupo": tipo["grupo"], "subtipo": tipo["subtipo"],
                "subtipo_rotulo": tipo["rotulo"], "titulo": i["titulo"], "numero": i["numero"], "ano_listagem": ano,
                "data_protocolo": i["data_protocolo"], "situacao": i["situacao"], "autores": autores, "ementa": i["ementa"],
                "url": i["url"], "origem": "Executivo" if executivo else "Legislativo"}

    # sessões
    def lista_sessoes(self):
        todas = []
        for ano in self.anos:
            u = f"/sessoes/ano:{ano}"
            itens, ultima = parse_lista_sessoes(self.pagina(u))
            p = 2
            while p <= ultima:
                mais, u_pag = parse_lista_sessoes(self.pagina(f"{u}/page:{p}"))
                itens += mais
                ultima = max(ultima, u_pag)
                p += 1
            todas += [s for s in itens if s["data"] and s["data"][:4] == str(ano)]
        unicas = {}
        for s in todas:
            unicas.setdefault(s["url"], s)
        return list(unicas.values())

    def nome_da_comissao(self, titulo):
        n = norm(titulo)
        for nome in self.nomes_comissoes:
            if norm(nome) in n:
                return nome
        m = re.search(r"Comiss[ãa]o[^-|]*", titulo)
        return m.group(0).strip() if m else None

    def sessoes(self):
        todas = sorted(self.lista_sessoes(), key=lambda s: (s["data"], s["url"]))
        escolhidas, descartadas = [], 0
        for categoria in ("plenaria", "comissao"):
            grupo = []
            for s in todas:
                eh_comissao = bool(re.search(r"Comiss[ãa]o", s["titulo"]))
                if (categoria == "comissao") != eh_comissao:
                    continue
                s["comissao"] = self.nome_da_comissao(s["titulo"]) if eh_comissao else None
                if eh_comissao and s["comissao"] not in self.nomes_comissoes:
                    descartadas += 1
                    continue
                grupo.append(s)
            passadas = [s for s in grupo if s["data"] <= self.coleta]
            futuras = [s for s in grupo if s["data"] > self.coleta]
            if len(passadas) > self.limite_sessoes or len(futuras) > self.limite_sessoes:
                self.atingiu.add("sessoes")
            for s in passadas[-self.limite_sessoes:] + futuras[:self.limite_sessoes]:
                escolhidas.append((categoria, s))
        if descartadas:
            self.avisos.append(f"{descartadas} reunião(ões) de comissão descartada(s): comissão sem composição nos anos coletados")
        self.r_sessoes, self.r_presencas, self.r_pautas, self.r_votos = [], [], [], []
        for categoria, s in sorted(escolhidas, key=lambda x: (x[1]["data"], x[1]["url"])):
            self.sessao(categoria, s)
        self.avisos.append("presença: registrada como a câmara publica (Presente, Ausente etc.) quando a sessão traz a lista")
        if not self.r_votos:
            self.avisos.append("nenhum voto nominal encontrado na amostra: votos.json vazio")

    def sessao(self, categoria, item):
        d = parse_sessao(self.pagina(item["url"]))
        sid = id_final(item["url"]) or slug(ultimo_segmento(item["url"]))
        titulo = d["titulo"] or item["titulo"]
        data = d["data"] or item["data"]
        self.r_sessoes.append({
            "id": sid, "url": item["url"], "titulo": titulo, "data": data, "hora": d["hora"], "tipo": d["tipo"] or "Reunião",
            "categoria": categoria, "comissao": item["comissao"], "futura_na_coleta": data > self.coleta, "video": d["video"]})
        for p in d["presencas"]:
            reg = self.por_url.get(p["vereador_url"]) or self.vereador_por_nome(p["nome_completo"])
            self.r_presencas.append({"sessao_id": sid, "vereador_id": reg["id"] if reg else None,
                                     "nome_completo": p["nome_completo"], "situacao": p["situacao"]})
        for m in d["materias"]:
            aut = self.autores(m["autoria_original"])
            vid = ultimo_numero(m["votacao_url"]) if m["votacao_url"] else None
            self.r_pautas.append({
                "sessao_id": sid, "bloco": m["bloco"], "ordem": m["ordem"], "materia": m["titulo"], "resultado": m["resultado"],
                "autoria_original": m["autoria_original"], "autores_vereadores_ids": ";".join(a["vereador_id"] for a in aut if a["vereador_id"]),
                "autor_categorias": ";".join(sorted({a["categoria"] for a in aut})), "ementa": m["ementa"],
                "documento_url": m["documento_url"], "votacao_id": vid})
            if vid is not None:
                self.votos(sid, vid, m)

    def votos(self, sid, vid, materia):
        url = urllib.parse.urljoin(self.base + "/", materia["votacao_url"])
        if urllib.parse.urlparse(url).netloc != urllib.parse.urlparse(self.base).netloc:
            self.avisos.append(f"votação {vid} fora do domínio da câmara: não coletada")
            return
        for v in parse_votos(self.c.get(url)):
            reg = self.por_parlamentar.get(chave_nome(v["parlamentar"]))
            self.r_votos.append({"sessao_id": sid, "votacao_id": vid, "materia": materia["titulo"],
                                 "vereador_id": reg["id"] if reg else None, "parlamentar": v["parlamentar"], "voto": v["voto"]})


def carregar_config(caminho):
    with open(caminho, encoding="utf-8") as f:
        cfg = json.load(f)
    url = (cfg.get("camara") or {}).get("url_base")
    if not isinstance(url, str) or not re.match(r"https?://[^/\s]+", url):
        raise ColetaErro("camara.url_base ausente ou inválido no config (ex.: https://camara.exemplo.invalid)")
    cfg["camara"]["url_base"] = url.strip().rstrip("/")
    date.fromisoformat(cfg["data_coleta"])
    return cfg


def principal(argv=None):
    ap = argparse.ArgumentParser(description="Coletor para câmaras que usam a plataforma Sistema Legislativo")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de proposições (padrão 200)")
    ap.add_argument("--limite-sessoes", type=int, default=15, help="máximo de sessões plenárias e de reuniões de comissão")
    ap.add_argument("--max-requisicoes", type=int, default=300)
    ap.add_argument("--somente-cache", action="store_true", help="não acessa a rede; falha se faltar página no cache")
    a = ap.parse_args(argv)
    cfg = carregar_config(a.config)
    anos = a.anos or cfg["anos"]
    if not set(anos) <= set(cfg["anos"]):
        sys.exit("--anos deve estar contido em anos do config")
    raiz = os.path.dirname(os.path.abspath(a.config))
    cli = Cliente(os.path.join(raiz, "dados", "bruto"), max_requisicoes=a.max_requisicoes, somente_cache=a.somente_cache)
    col = Coleta(cli, cfg, anos, a.limite, a.limite_sessoes)
    try:
        saida = col.tratar()
    except ColetaErro as e:
        sys.exit(f"coleta interrompida: {e}")
    gravar(os.path.join(raiz, "dados", "tratado"), {**saida, "cobertura": col.cobertura()})
    print(f"requisições: {cli.requisicoes} (cache: {cli.do_cache})")
    for k, v in saida.items():
        print(f"{k}: {len(v)}")
    if col.cobertura()["amostra"]:
        print("aviso: coleta parcial (amostra); registrada em cobertura.json")
    for av in col.avisos:
        print("aviso:", av)


if __name__ == "__main__":
    principal()
