#!/usr/bin/env python3
"""Coletor para câmaras com portal em Rails (HTML) e votos nominais em CSV por período. Só biblioteca padrão.

Uso: python3 coletor/rails_votacoes.py --config <cidade.config.json> [--anos 2026] [--limite 200]
                                       [--limite-sessoes 15] [--max-requisicoes 300] [--somente-cache]
Lê `camara.url_base` (e, se existir, `camara.url_votacoes`), `anos` e `data_coleta` do config e grava, relativo à pasta do
config, `dados/bruto/` (cache) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Coleta educada: uma requisição por vez, pausa mínima de 2 s entre requisições, cache em disco.
O cache usa o nome `sha1(url)[:16].html`, o mesmo dos outros coletores. Com `--somente-cache` nada vai à rede.
"""
import argparse
import csv
import io
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import USER_AGENT, ColetaErro, gravar, norm, slug  # noqa: E402
from sistema_legislativo import Cliente as ClienteBase  # noqa: E402
from sistema_legislativo import arvore, chave_nome, data_br, selecionar, texto, um  # noqa: E402

sys.dont_write_bytecode = True
SEM_VOTO = {"suplente fora da vereanca", "em licenca ou afastado"}
PREFIXOS_AUTORIA = {"DE", "DO", "DA", "DOS", "DAS", "AUTORIA", "VER", "VERS", "VERA", "VERAS", "VEREADOR", "VEREADORA",
                    "VEREADORES", "VEREADORAS"}
SEM_NOME = {"OUTROS", "OUTRAS"}
SIGLAS_EXECUTIVO = {"PLE", "PLCE"}
RE_ITEM_PROC = re.compile(r"^(?:\d+\s*\.\s*)?PROC\.?\s*N[ºo°]\s*(\d+/\d+)\s*[–-]\s*(.+)$", re.I)
RE_ITEM_REQ = re.compile(r"^(?:\d+\s*\.\s*)?(REQ\.?\s*N[ºo°]\s*[\d/]+)\s*[–-]\s*\(\s*Proc\.?\s*n[ºo°]\s*(\d+/\d+)\s*[–-]\s*(.*?)\)\s*[–-]\s*(.*)$", re.I)


# ---------------------------------------------------------------- helpers de texto

def sem_ws(s):
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def linhas_de(no):
    saida = []

    def visita(n):
        for f in n.filhos:
            if isinstance(f, str):
                saida.append(f)
            elif f.tag == "br":
                saida.append("\n")
            else:
                visita(f)
    visita(no)
    return [l for l in (sem_ws(x) for x in "".join(saida).split("\n")) if l]


def numero_de_sigla(sigla):
    m = re.search(r"(\d+)\s*/\s*\d+\s*$", sigla or "")
    return int(m.group(1)) if m else None


def grupo_da_sigla(sigla):
    s = re.sub(r"[^A-Z]", "", (sigla or "").split(" ")[0].upper())
    if s.startswith("IND"):
        return "indicacao"
    if s.startswith("MOC"):
        return "mocao"
    if re.match(r"(PL|PR|PDL|PEL)", s):
        return "projeto"
    return "outro"


def processo_id(url):
    m = re.search(r"/processos/(\d+)", url or "")
    return int(m.group(1)) if m else None


def caminho(url):
    p = urllib.parse.urlparse((url or "").strip())
    return p.path + (("?" + p.query) if p.query else "")


def votacoes_base(cfg):
    camara = cfg["camara"]
    if camara.get("url_votacoes"):
        return camara["url_votacoes"].strip().rstrip("/")
    p = urllib.parse.urlparse(camara["url_base"])
    host = re.sub(r"^www\.", "", p.netloc)
    return f"{p.scheme}://votacoes.{host}"


# ---------------------------------------------------------------- autoria

def classificar_autoria(textual, por_nome):
    """Lista de {"original", "categoria", "vereador_id"} a partir do texto de autoria; nomes de vereadores têm prioridade."""
    textual = sem_ws(textual)
    if not textual:
        return []
    base = norm(textual)
    if len(base) != len(textual):
        return [{"original": textual, "categoria": "outro", "vereador_id": None}]
    achados, usado = [], [False] * len(textual)
    for chave, v in sorted(por_nome.items(), key=lambda kv: -len(kv[0])):
        for m in re.finditer(r"(?<![A-Z0-9])" + re.escape(chave) + r"(?![A-Z0-9])", base):
            if not any(usado[m.start():m.end()]):
                for i in range(m.start(), m.end()):
                    usado[i] = True
                achados.append((m.start(), {"original": textual[m.start():m.end()], "categoria": "vereador", "vereador_id": v["id"]}))
    resto = "".join("|" if usado[i] else c for i, c in enumerate(textual))
    for parte in re.split(r"\||,|;|\s+e\s+", resto, flags=re.I):
        palavras = parte.strip().split()
        while palavras and norm(palavras[0]).strip(".ªº") in PREFIXOS_AUTORIA:
            palavras.pop(0)
        nome = " ".join(palavras)
        if not nome or norm(nome) in SEM_NOME:
            continue
        n = norm(nome)
        cat = "executivo" if re.search(r"GOVERNO|EXECUTIVO|PREFEIT", n) else "mesa_diretora" if "MESA" in n else \
            "comissao" if "COMISS" in n else "outro"
        pos = textual.find(nome)
        achados.append((pos if pos >= 0 else len(textual), {"original": nome, "categoria": cat, "vereador_id": None}))
    return [a for _, a in sorted(achados, key=lambda x: x[0])]


# ---------------------------------------------------------------- parsers

def parse_vereadores(html):
    saida, vistos = [], set()
    for li in selecionar(arvore(html), "li.vereador"):
        m = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", texto(um(li, "h2")))
        if not m or not m.group(1) or slug(m.group(1)) in vistos:
            continue
        vistos.add(slug(m.group(1)))
        a = um(li, "a")
        href = a.get("href", "#") if a is not None else "#"
        saida.append({"nome_parlamentar": m.group(1), "partido": m.group(2).upper(), "url": "/vereadores" if href in ("", "#") else href})
    return saida


def parse_lista_sessoes(html):
    saida = []
    for it in selecionar(arvore(html), "article.item"):
        dds = [texto(d) for d in selecionar(it, "dd")]
        a = um(it, "a[href^=/sessoes_plenarias/]")
        data = next((data_br(d) for d in dds if data_br(d)), None)
        if a is None or not dds or not data:
            continue
        hora = re.search(r"\d{2}/\d{2}/\d{4}\s+(\d{1,2}:\d{2})", " ".join(dds))
        saida.append({"url": a.get("href"), "titulo": dds[0], "data": data, "hora": hora.group(1).zfill(5) if hora else None})
    return saida


def tipo_da_sessao(titulo):
    m = re.search(r"Sess[ãa]o\s+(\w+)", titulo or "", re.I)
    return m.group(1) if m else "Sessão"


def parse_item_pauta(linha):
    """Uma linha de pauta com número de processo -> dict (processo, materia, autoria_original, ementa) ou None."""
    m = RE_ITEM_REQ.match(linha)
    if m:
        return {"processo": m.group(2), "materia": sem_ws(m.group(1)), "autoria_original": sem_ws(m.group(3)) or None,
                "ementa": sem_ws(m.group(4)) or None}
    m = RE_ITEM_PROC.match(linha)
    if not m:
        return None
    resto = re.sub(r"\s*\(SEI [^)]*\)\s*\.?\s*$", "", m.group(2)).strip()
    corte = re.search(r",\s+de\s+autoria\s+", resto)
    if corte:
        materia, resto_autoria = resto[:corte.start()], resto[corte.end():]
        q = re.search(r",\s+(que\s)", resto_autoria)
        autoria = resto_autoria[:q.start()] if q else resto_autoria
        ementa = resto_autoria[q.start(1):] if q else None
    else:
        q = re.search(r",\s+(que\s)", resto)
        materia, autoria, ementa = (resto[:q.start()], None, resto[q.start(1):]) if q else (resto, None, None)
    return {"processo": m.group(1), "materia": sem_ws(materia), "autoria_original": sem_ws(autoria) or None, "ementa": sem_ws(ementa) or None}


def parse_sessao(html):
    raiz = arvore(html)
    dl = um(raiz, "#conteudo dl")
    dds = [texto(d) for d in selecionar(dl, "dd")] if dl is not None else []
    titulo = texto(um(raiz, "#conteudo h1"))
    data = next((data_br(d) for d in dds if data_br(d)), None) or data_br(titulo)
    hora = re.search(r"\d{2}/\d{2}/\d{4}\s+(\d{1,2}:\d{2})", " ".join(dds))
    materias, bloco = [], "discussao_votacao"
    for p in selecionar(raiz, "#conteudo_livre p"):
        for linha in linhas_de(p):
            item = parse_item_pauta(linha)
            if item:
                materias.append({**item, "bloco": bloco, "ordem": len(materias) + 1})
            elif linha.upper() == linha and re.search(r"APRESENTAD", linha):
                bloco = "apresentacao"
            elif linha.upper() == linha and re.search(r"DISCUSS|VOTA[ÇC]|PAUTA|ORDEM DO DIA", linha):
                bloco = "discussao_votacao"
    return {"titulo": dds[0] if dds else titulo, "data": data, "hora": hora.group(1).zfill(5) if hora else None, "materias": materias}


def parse_processo(html):
    raiz = arvore(html)
    h2 = um(raiz, "main h2.header")
    sub = um(h2, ".sub")
    ementa = texto(sub)
    if sub is not None:
        sub.pai.filhos = [f for f in sub.pai.filhos if f is not sub]
    titulo = texto(h2)
    dados = {}
    dl = um(raiz, "dl.dados")
    if dl is not None:
        chave = None
        for f in dl.filhos:
            if getattr(f, "tag", None) == "dt":
                chave = texto(f).rstrip(":").strip().lower()
            elif getattr(f, "tag", None) == "dd" and chave:
                dados[chave] = texto(f)
    sigla = titulo.split(" - ", 1)[1].strip() if " - " in titulo else ""
    return {"titulo": titulo, "sigla": sigla, "ementa": re.sub(r"^[\d.]+/\d{4}-\d+\s*[-–]\s*", "", ementa).strip(),
            "abertura": data_br(dados.get("data da abertura")), "autores": dados.get("autores", ""),
            "situacao": dados.get("situação", "")}


def decodificar(dados):
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("latin-1")


def parse_votacoes_csv(conteudo):
    """CSV matriz vereador x votação -> lista de votações com seus votos nominais (só o que o CSV registra)."""
    linhas = list(csv.reader(io.StringIO(conteudo.lstrip("\ufeff"))))
    if not linhas or len(linhas[0]) < 3:
        return []
    cab = linhas[0]
    saida = []
    for col in range(2, len(cab)):
        h = cab[col]
        d = re.search(r"Data de vota[çc][ãa]o:\s*(\d{2}/\d{2}/\d{4})", h)
        if not d:
            continue
        titulo = re.sub(r"^Projeto:\s*", "", h[:d.start()]).strip()
        titulo = re.sub(r"\s+-\s*$", "", titulo)
        res = re.search(r"Resultado:\s*(.*?)(?:\s+-\s+Hor[áa]rio de in[íi]cio:|\s+-\s+Link para projeto:|$)", h)
        ini = re.search(r"Hor[áa]rio de in[íi]cio:\s*(\d{1,2}:\d{2}(?::\d{2})?)", h)
        link = re.search(r"Link para projeto:\s*(\S+)", h)
        proc = re.search(r"PROC\.\s*(\d+/\d+)", titulo)
        votos = []
        for l in linhas[1:]:
            if len(l) > col and l[0].strip() and l[col].strip() and norm(l[col]).lower() not in SEM_VOTO:
                votos.append({"parlamentar": l[0].strip(), "voto": l[col].strip()})
        saida.append({"titulo": titulo, "data": data_br(d.group(1)), "inicio": ini.group(1) if ini else None, "coluna": col,
                      "resultado": res.group(1).strip() if res else None, "processo": proc.group(1) if proc else None,
                      "processo_id": processo_id(link.group(1)) if link else None, "votos": votos})
    return saida


def id_votacao(v):
    if not v["inicio"] and v.get("coluna") is not None:
        hora = str(v["coluna"]).zfill(6)
    else:
        hora = re.sub(r"\D", "", v["inicio"] or "").ljust(6, "0")[:6]
    return int(v["data"].replace("-", "") + hora)


# ---------------------------------------------------------------- acesso às páginas

class Cliente(ClienteBase):
    @staticmethod
    def _abrir(url):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/csv"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return decodificar(r.read())
        except urllib.error.URLError as e:
            if isinstance(e.reason, ssl.SSLError):
                raise ColetaErro(f"falha de certificado em {url}: {e.reason}")
            raise


# ---------------------------------------------------------------- coleta

class Coleta:
    def __init__(self, cli, cfg, anos, limite=200, limite_sessoes=15):
        self.c = cli
        self.cfg = cfg
        self.anos = anos
        self.limite = limite
        self.limite_sessoes = limite_sessoes
        self.coleta = cfg["data_coleta"]
        self.base = cfg["camara"]["url_base"]
        self.base_votos = votacoes_base(cfg)
        self.avisos = []
        self.atingiu = set()

    def pagina(self, url):
        return self.c.get(url)

    def tentar(self, url, o_que):
        try:
            return self.pagina(url)
        except ColetaErro as e:
            if self.c.somente_cache or (self.c.requisicoes >= self.c.max and "limite" in str(e)):
                raise
            self.avisos.append(f"{o_que} não coletado(a): {e}")
            return None

    def tratar(self):
        self.vereadores()
        self.sessoes()
        self.votacoes()
        self.proposicoes()
        return {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": self.r_sessoes, "presencas": [],
                "pautas": self.r_pautas, "comissoes": [], "votos": self.r_votos}

    def cobertura(self):
        return {"anos_coletados": self.anos, "amostra": True,
                "limites": {"proposicoes": self.limite, "sessoes": self.limite_sessoes}}

    def vereadores(self):
        lista = parse_vereadores(self.pagina(self.base + "/vereadores"))
        if not lista:
            raise ColetaErro("nenhum vereador reconhecido em /vereadores: o layout não é o esperado")
        self.r_vereadores = [{"id": slug(v["nome_parlamentar"]), **v} for v in lista]
        self.por_nome = {chave_nome(v["nome_parlamentar"]): v for v in self.r_vereadores}

    def sessoes(self):
        itens, pagina, fim = [], 1, False
        while not fim:
            url = f"{self.base}/sessoes_plenarias" + (f"?page={pagina}" if pagina > 1 else "")
            html = self.tentar(url, f"lista de sessões (página {pagina})")
            pag = parse_lista_sessoes(html) if html else []
            if not pag:
                break
            for s in pag:
                if int(s["data"][:4]) < min(self.anos):
                    fim = True
                elif int(s["data"][:4]) in self.anos and s["url"] not in {i["url"] for i in itens}:
                    itens.append(s)
            if len({s["data"] for s in itens if s["data"] <= self.coleta}) > self.limite_sessoes:
                fim = True
            pagina += 1
        passadas = sorted({s["data"] for s in itens if s["data"] <= self.coleta})
        futuras = sorted({s["data"] for s in itens if s["data"] > self.coleta})
        if len(passadas) > self.limite_sessoes:
            self.atingiu.add("sessoes")
        for data in passadas[-self.limite_sessoes:] + futuras[:self.limite_sessoes]:
            filtro = urllib.parse.quote(f"{data[8:10]}/{data[5:7]}/{data[:4]}", safe="")
            html = self.tentar(f"{self.base}/sessoes_plenarias?filtros=true&data={filtro}", f"sessões de {data}")
            for s in parse_lista_sessoes(html) if html else []:
                if s["url"] not in {i["url"] for i in itens}:
                    itens.append(s)
        passadas = [s for s in itens if s["data"] <= self.coleta]
        futuras = [s for s in itens if s["data"] > self.coleta]
        escolhidas = sorted(passadas, key=lambda s: (s["data"], s["hora"] or "", s["url"]))[-self.limite_sessoes:] if passadas else []
        escolhidas += sorted(futuras, key=lambda s: (s["data"], s["hora"] or "", s["url"]))[:self.limite_sessoes]
        self.r_sessoes, self.r_pautas = [], []
        for s in sorted(escolhidas, key=lambda s: (s["data"], s["hora"] or "", s["url"])):
            self.sessao(s)
        self.avisos.append("presença e comissões: a plataforma não publica nas páginas coletadas; presencas.json e comissoes.json ficam vazios")

    def sessao(self, item):
        achado = re.search(r"/sessoes_plenarias/(\d+)", item["url"])
        if achado is None:
            self.avisos.append(f"sessão {item['titulo']}: endereço sem número de sessão ({item['url']}); ignorada")
            return
        html = self.tentar(urllib.parse.urljoin(self.base + "/", item["url"].lstrip("/")), f"sessão {item['titulo']}")
        if html is None:
            return
        d = parse_sessao(html)
        sid = int(achado.group(1))
        data = d["data"] or item["data"]
        self.r_sessoes.append({"id": sid, "url": item["url"], "titulo": d["titulo"] or item["titulo"], "data": data,
                               "hora": d["hora"] or item["hora"], "tipo": tipo_da_sessao(d["titulo"] or item["titulo"]),
                               "categoria": "plenaria", "comissao": None, "futura_na_coleta": data > self.coleta, "video": None})
        for m in d["materias"]:
            aut = classificar_autoria(m["autoria_original"] or "", self.por_nome)
            if not m["autoria_original"] and re.search(r"EXECUTIVO", m["materia"].upper()):
                aut = [{"original": "Poder Executivo", "categoria": "executivo", "vereador_id": None}]
            self.r_pautas.append({
                "sessao_id": sid, "bloco": m["bloco"], "ordem": m["ordem"], "materia": m["materia"], "resultado": None,
                "autoria_original": m["autoria_original"] or "",
                "autores_vereadores_ids": ";".join(a["vereador_id"] for a in aut if a["vereador_id"]),
                "autor_categorias": ";".join(sorted({a["categoria"] for a in aut})), "ementa": m["ementa"],
                "documento_url": None, "votacao_id": None, "_processo": m["processo"]})

    def meses(self):
        datas = [s["data"] for s in self.r_sessoes if not s["futura_na_coleta"]]
        if not datas:
            return []
        saida, (a, m) = [], (int(min(datas)[:4]), int(min(datas)[5:7]))
        fim = (int(max(datas)[:4]), int(max(datas)[5:7]))
        while (a, m) <= fim:
            saida.append((a, m))
            a, m = (a + 1, 1) if m == 12 else (a, m + 1)
        return saida

    def sessao_da_votacao(self, v):
        candidatas = [s for s in self.r_sessoes if s["data"] == v["data"] and not s["futura_na_coleta"]]
        if len(candidatas) > 1 and v["processo"]:
            com_proc = [s for s in candidatas if any(p["sessao_id"] == s["id"] and p["_processo"] == v["processo"] for p in self.r_pautas)]
            if len(com_proc) == 1:
                return com_proc[0]
        if len(candidatas) > 1 and v["inicio"]:
            antes = [s for s in candidatas if s["hora"] and s["hora"] <= v["inicio"][:5]]
            return max(antes, key=lambda s: s["hora"]) if antes else candidatas[0]
        return candidatas[0] if candidatas else None

    def votacoes(self):
        self.r_votos, self.processos = [], {}
        sem_sessao = 0
        for ano, mes in self.meses():
            url = f"{self.base_votos}/votacoes/por_periodo?format=csv&mes={mes}&ano={ano}"
            conteudo = self.tentar(url, f"votações de {mes:02d}/{ano}")
            for v in parse_votacoes_csv(conteudo or ""):
                sessao = self.sessao_da_votacao(v)
                if sessao is None:
                    sem_sessao += 1
                    continue
                vid = id_votacao(v)
                for p in self.r_pautas:
                    if p["sessao_id"] == sessao["id"] and p["_processo"] == v["processo"]:
                        p["resultado"] = p["resultado"] or v["resultado"]
                        p["votacao_id"] = p["votacao_id"] or (vid if v["votos"] else None)
                        if p["documento_url"] is None and v["processo_id"]:
                            p["documento_url"] = f"/processos/{v['processo_id']}"
                for x in v["votos"]:
                    reg = self.por_nome.get(chave_nome(x["parlamentar"]))
                    self.r_votos.append({"sessao_id": sessao["id"], "votacao_id": vid, "materia": v["titulo"],
                                         "vereador_id": reg["id"] if reg else None, "parlamentar": x["parlamentar"], "voto": x["voto"]})
                if v["processo_id"]:
                    ano_voto = int(v["data"][:4])
                    self.processos[v["processo_id"]] = max(ano_voto, self.processos.get(v["processo_id"], 0))
        if sem_sessao:
            self.avisos.append(f"{sem_sessao} votação(ões) do CSV sem sessão plenária coletada na mesma data: ignorada(s)")
        desconhecidos = sorted({x["parlamentar"] for x in self.r_votos if not x["vereador_id"]})
        if desconhecidos:
            self.avisos.append(f"{len(desconhecidos)} parlamentar(es) do CSV fora da lista de vereadores (vereador_id nulo): {', '.join(desconhecidos)}")
        if not self.r_votos:
            self.avisos.append("nenhum voto nominal encontrado na amostra: votos.json vazio")
        for p in self.r_pautas:
            p.pop("_processo")

    def proposicoes(self):
        self.r_proposicoes = []
        ids = sorted(self.processos, reverse=True)
        if len(ids) > self.limite:
            self.atingiu.add("proposicoes")
        for pid in ids[:self.limite]:
            html = self.tentar(f"{self.base}/processos/{pid}", f"processo {pid}")
            if html is None:
                continue
            d = parse_processo(html)
            if not d["titulo"]:
                self.avisos.append(f"processo {pid}: página sem título reconhecido")
                continue
            aut = classificar_autoria(d["autores"], self.por_nome)
            sigla = d["sigla"].split(" ")[0].upper()
            executivo = sigla in SIGLAS_EXECUTIVO or any(a["categoria"] == "executivo" for a in aut)
            self.r_proposicoes.append({
                "id": pid, "grupo": grupo_da_sigla(d["sigla"]), "subtipo": sigla.lower() or "processo",
                "subtipo_rotulo": sigla or "Processo", "titulo": d["titulo"], "numero": numero_de_sigla(d["sigla"]),
                "ano_listagem": self.processos[pid], "data_protocolo": d["abertura"], "situacao": d["situacao"],
                "autores": aut, "ementa": d["ementa"], "url": f"/processos/{pid}",
                "origem": "Executivo" if executivo else "Legislativo"})
        self.avisos.append("proposições: derivadas dos processos citados nas votações coletadas, não são a lista completa do ano; "
                           "ano_listagem é o ano da votação mais recente coletada")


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
    ap = argparse.ArgumentParser(description="Coletor para câmaras com portal Rails e votos nominais em CSV por período")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de proposições (padrão 200)")
    ap.add_argument("--limite-sessoes", type=int, default=15, help="máximo de sessões plenárias passadas e de futuras")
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
    print("aviso: coleta parcial (amostra); registrada em cobertura.json")
    for av in col.avisos:
        print("aviso:", av)


if __name__ == "__main__":
    principal()
