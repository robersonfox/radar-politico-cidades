#!/usr/bin/env python3
"""Coletor para câmaras que usam a plataforma "Soluções Públicas". Só biblioteca padrão (urllib + html.parser).

Uso: python3 coletor/solucoes_publicas.py --config <cidade.config.json> [--anos 2026] [--limite 100]
                                          [--tipos indicacao mocao] [--max-requisicoes 300] [--somente-cache]
Lê `camara.url_base`, `anos` e `data_coleta` do config e grava, relativo à pasta do config, `dados/bruto/` (cache das
páginas HTML) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Coleta educada: uma requisição por vez, pausa mínima de 2 s entre requisições, cache em disco.
O cache usa o nome `sha1(url)[:16].html`, o mesmo do coletor Sistema Legislativo.
Com `--somente-cache` nada vai à rede: página ausente do cache interrompe a execução.
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import ColetaErro, gravar, norm, slug  # noqa: E402
from sistema_legislativo import Cliente, arvore, chave_nome, data_br, grupo_do_tipo, selecionar, texto, um  # noqa: E402

sys.dont_write_bytecode = True
CAMINHO = "/atividade-legislativa/proposicoes"
TRUNCADA = re.compile(r"\.\.\.\s*$")


# ---------------------------------------------------------------- parsers

def ultimo_segmento(url):
    return urllib.parse.urlparse((url or "").strip()).path.rstrip("/").rsplit("/", 1)[-1]


def parse_tipos(html):
    """Tipos listados na barra lateral: [{'slug', 'rotulo', 'total'}] na ordem do site, sem repetir."""
    vistos, saida = set(), []
    for a in selecionar(arvore(html), "div.list-group > a.list-group-item[href]"):
        slug_tipo = ultimo_segmento(a.get("href"))
        selo = um(a, "span.badge")
        rotulo = texto(a)
        if selo is not None:
            rotulo = rotulo[len(texto(selo)):].strip()
        if CAMINHO + "/" + slug_tipo not in urllib.parse.urlparse(a.get("href")).path or slug_tipo in vistos or not rotulo:
            continue
        vistos.add(slug_tipo)
        total = re.sub(r"\D", "", texto(selo))
        saida.append({"slug": slug_tipo, "rotulo": rotulo, "total": int(total) if total else None})
    return saida


def ultima_pagina(html):
    paginas = [int(a.get("data-ci-pagination-page")) for a in selecionar(arvore(html), "ul.pagination a[data-ci-pagination-page]")
               if a.get("data-ci-pagination-page", "").isdigit()]
    return max(paginas) if paginas else 1


def parse_lista(html):
    """Itens da listagem: título, identificação, ementa (pode vir truncada com '...'), autores e link do detalhe."""
    itens = []
    for painel in selecionar(arvore(html), "div.rg-index-item"):
        titulo = texto(um(painel, ".panel-title"))
        campos, rotulo = {}, None
        dl = um(painel, "dl")
        for f in (dl.filhos if dl is not None else []):
            if isinstance(f, str):
                continue
            if f.tag == "dt":
                rotulo = texto(f).rstrip(":")
            elif f.tag == "dd" and rotulo:
                campos.setdefault(rotulo, f)
        autores = []
        if "Autoria" in campos:
            autores = [{"nome": a.get("title", "").strip() or texto(a), "url": a.get("href", "").strip()}
                       for a in selecionar(campos["Autoria"], "a[href]")]
            if not autores and texto(campos["Autoria"]):
                autores = [{"nome": texto(campos["Autoria"]), "url": ""}]
        link = um(painel, "a.btn[href]")
        m = re.search(r"(\d[\d.]*)\s*/\s*(\d{4})\s*$", titulo)
        itens.append({
            "titulo": titulo,
            "numero": int(m.group(1).replace(".", "")) if m else None,
            "ano": int(m.group(2)) if m else None,
            "ementa": texto(campos.get("Ementa/Assunto")),
            "autores": autores,
            "situacao": texto(campos.get("Situação")),
            "url": link.get("href", "").strip() if link is not None else None,
        })
    return itens


def parse_detalhe(html):
    """Página da matéria: assunto (ementa literal), situação e data do documento principal."""
    raiz = arvore(html)
    assunto = ""
    for li in selecionar(raiz, "li.list-group-item"):
        rotulo = um(li, "strong")
        if rotulo is not None and texto(rotulo) == "Assunto:":
            assunto = texto(li)[len("Assunto:"):].strip()
    situacao = ""
    alerta = um(raiz, "div.rg-alert")
    if alerta is not None:
        bruto = texto(alerta)
        if bruto.startswith("Situação atual:"):
            situacao = bruto[len("Situação atual:"):].strip()
    data = None
    for a in selecionar(raiz, "a.list-group-item[href]"):
        if "/docs/proposicoes/" in a.get("href", ""):
            data = data_br(texto(a))
            break
    return {"ementa": assunto, "situacao": situacao, "data": data}


def parse_vereadores(html):
    saida = []
    for a in selecionar(arvore(html), "div.panel-veradores a[href]"):
        nome = texto(um(a, "strong.panel-title"))
        if nome:
            saida.append({"nome_parlamentar": nome, "partido": texto(um(a, "strong.sigla-partido")), "url": a.get("href", "").strip()})
    return saida


def categoria_do_autor(nome):
    n = norm(nome)
    if "EXECUTIVO" in n or "PREFEIT" in n:
        return "executivo"
    if "MESA" in n:
        return "mesa_diretora"
    if "COMISS" in n:
        return "comissao"
    return "outro"


# ---------------------------------------------------------------- coleta

class Coleta:
    def __init__(self, cli, cfg, anos, limite=100, tipos=None):
        self.c = cli
        self.cfg = cfg
        self.anos = sorted(anos)
        self.limite = limite
        self.tipos_pedidos = tipos
        self.base = cfg["camara"]["url_base"]
        self.avisos = []
        self.atingiu = False
        self.parcial_por_tipos = False

    def pagina(self, caminho):
        return self.c.get(self.base + caminho)

    def tratar(self):
        self.vereadores()
        self.proposicoes()
        return {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": [], "presencas": [],
                "pautas": [], "comissoes": []}

    def vereadores(self):
        lidos = parse_vereadores(self.pagina("/vereadores"))
        if not lidos:
            self.avisos.append("nenhum vereador reconhecido em /vereadores: o layout pode ser diferente")
        self.r_vereadores, self.por_url, self.por_nome = [], {}, {}
        for v in lidos:
            reg = {"id": ultimo_segmento(v["url"]) or slug(v["nome_parlamentar"]), "nome_parlamentar": v["nome_parlamentar"],
                   "partido": v["partido"], "url": v["url"]}
            self.r_vereadores.append(reg)
            self.por_url[ultimo_segmento(v["url"])] = reg
            self.por_nome[chave_nome(v["nome_parlamentar"])] = reg

    def autor(self, a):
        reg = self.por_url.get(ultimo_segmento(a["url"])) if "/vereadores/" in a["url"] else None
        reg = reg or self.por_nome.get(chave_nome(a["nome"]))
        if reg:
            return {"original": a["nome"], "categoria": "vereador", "vereador_id": reg["id"]}
        return {"original": a["nome"], "categoria": categoria_do_autor(a["nome"]), "vereador_id": None}

    def proposicoes(self):
        indice = parse_tipos(self.pagina(CAMINHO))
        if not indice:
            self.avisos.append("nenhum tipo de proposição reconhecido na barra lateral: o layout pode ser diferente")
        escolhidos = []
        for t in indice:
            if self.tipos_pedidos and t["slug"] not in self.tipos_pedidos:
                self.parcial_por_tipos = True
            elif grupo_do_tipo(t["rotulo"]):
                escolhidos.append(t)
        ignorados = [t["rotulo"] for t in indice if not grupo_do_tipo(t["rotulo"])]
        if ignorados:
            self.avisos.append("tipos não coletados: " + ", ".join(ignorados))
        self.r_proposicoes, vistos = [], set()
        for t in escolhidos:
            if self.atingiu:
                break
            self.tipo(t, vistos)
        self.avisos.append("situação, data de protocolo e votos: só o que a página da matéria publica; vazio quando ausente")

    def tipo(self, t, vistos):
        grupo = grupo_do_tipo(t["rotulo"])
        n, ultima = 1, 1
        while n <= ultima:
            html = self.pagina(f"{CAMINHO}/{t['slug']}" + (f"/{n}" if n > 1 else ""))
            if n == 1:
                ultima = ultima_pagina(html)
            itens = parse_lista(html)
            if not any(i["ano"] and i["ano"] >= self.anos[0] for i in itens):
                return
            for i in itens:
                if i["ano"] not in self.anos or not i["url"]:
                    continue
                if len(self.r_proposicoes) >= self.limite:
                    self.atingiu = True
                    return
                if i["url"] not in vistos:
                    vistos.add(i["url"])
                    self.r_proposicoes.append(self.proposicao(t, grupo, i))
            n += 1

    def proposicao(self, t, grupo, i):
        detalhe = parse_detalhe(self.c.get(i["url"]))
        autores = [self.autor(a) for a in i["autores"]]
        executivo = any(a["categoria"] == "executivo" for a in autores) or "EXECUTIVO" in norm(t["rotulo"])
        pid = re.search(r"(\d+)/?$", i["url"])
        return {
            "id": int(pid.group(1)) if pid else slug(i["titulo"]), "grupo": grupo, "subtipo": t["slug"], "subtipo_rotulo": t["rotulo"],
            "titulo": i["titulo"], "numero": i["numero"], "ano_listagem": i["ano"],
            "data_protocolo": detalhe["data"] if (detalhe["data"] or "")[:4] == str(i["ano"]) else None,
            "situacao": i["situacao"] or detalhe["situacao"], "autores": autores, "ementa": detalhe["ementa"] or i["ementa"], "url": i["url"],
            "origem": "Executivo" if executivo else "Legislativo"}

    def cobertura(self):
        parcial = self.atingiu or self.parcial_por_tipos or set(self.anos) != set(self.cfg["anos"])
        return {"anos_coletados": self.anos, "amostra": parcial, "limites": {"materias": self.limite}}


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
    ap = argparse.ArgumentParser(description="Coletor para câmaras que usam a plataforma Soluções Públicas")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=100, help="máximo de proposições (padrão 100)")
    ap.add_argument("--tipos", nargs="+", help="só estes tipos, pelo identificador da URL (ex.: indicacao mocao)")
    ap.add_argument("--max-requisicoes", type=int, default=300)
    ap.add_argument("--somente-cache", action="store_true", help="não acessa a rede; falha se faltar página no cache")
    a = ap.parse_args(argv)
    cfg = carregar_config(a.config)
    anos = a.anos or cfg["anos"]
    if not set(anos) <= set(cfg["anos"]):
        sys.exit("--anos deve estar contido em anos do config")
    raiz = os.path.dirname(os.path.abspath(a.config))
    cli = Cliente(os.path.join(raiz, "dados", "bruto"), max_requisicoes=a.max_requisicoes, somente_cache=a.somente_cache)
    col = Coleta(cli, cfg, anos, a.limite, a.tipos)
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
