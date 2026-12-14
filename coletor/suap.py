#!/usr/bin/env python3
"""Coletor para câmaras que publicam a consulta pública de processos no SUAP. Só biblioteca padrão (urllib + html.parser).

Uso: python3 coletor/suap.py --config <cidade.config.json> [--anos 2026] [--limite 200] [--max-requisicoes 100] [--somente-cache]
Lê `camara.suap_url`, `anos` e `data_coleta` do config e grava, relativo à pasta do config, `dados/bruto/` (cache das
páginas HTML) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md). Só proposições: o resto fica como lista vazia.
Coleta educada: uma requisição por vez, pausa mínima de 2 s entre requisições, cache em disco.
O cache é compatível entre execuções e coletores: o nome do arquivo é `sha1(url)[:16].html`, com a URL completa da página.
Com `--somente-cache` nada vai à rede: página ausente do cache interrompe a execução.
"""
import argparse
import json
import math
import os
import re
import sys
import urllib.parse
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import ColetaErro, gravar, norm, slug  # noqa: E402
from sistema_legislativo import Cliente, arvore, data_br, grupo_do_tipo, selecionar, texto, ultimo_segmento, um  # noqa: E402

sys.dont_write_bytecode = True
CAMINHO = "/camara/consulta_publica/"
ASSUNTO = re.compile(r"^\s*(?P<tipo>\D+?)\s*(?:n[ºo°]\.?\s*)?(?P<numero>\d[\d.]*)\s*/\s*(?P<ano>\d{4})\b\s*(?:[-–—]\s*(?P<ementa>.*))?$", re.S)


# ---------------------------------------------------------------- parsers

def parse_classificacoes(html):
    """Opções do campo Classificação do formulário público: [{'codigo', 'rotulo'}]."""
    saida = []
    for i in selecionar(arvore(html), "input[name=classificacao]"):
        if i.get("value") and i.pai is not None:
            saida.append({"codigo": i.get("value"), "rotulo": texto(i.pai)})
    return saida


def total_itens(html):
    m = re.search(r"Total de ([\d\.]+) itens?", html)
    return int(m.group(1).replace(".", "")) if m else None


def parse_assunto(assunto):
    """'Projeto de Lei nº 5/2026 - Ementa.' -> tipo, número, ano, título e ementa literais; None se não tiver o padrão."""
    m = ASSUNTO.match(assunto or "")
    if not m:
        return None
    return {"tipo": m.group("tipo").strip(" -–—"), "numero": int(m.group("numero").replace(".", "")), "ano": int(m.group("ano")),
            "titulo": assunto[:m.end("ano")].strip(), "ementa": (m.group("ementa") or "").strip()}


def parse_pagina(html):
    """Processos de uma página de resultados da consulta pública."""
    itens = []
    for caixa in selecionar(arvore(html), "div.general-box"):
        link = um(caixa, "h3.title a")
        if link is None:
            continue
        campos = {}
        for it in selecionar(caixa, "dl.secondary-info div.list-item"):
            rotulo = texto(um(it, "dt")).rstrip(":").strip()
            campos[norm(rotulo)] = texto(um(it, "dd"))
        itens.append({
            "processo": texto(link).replace("Processo", "", 1).strip(),
            "url": link.get("href"),
            "situacao": texto(um(caixa, ".status-info .status")),
            "assunto": texto(um(caixa, ".extra-info dd")),
            "autores_original": campos.get("INTERESSADOS", ""),
            "data_protocolo": data_br(campos.get("DATA DE CRIACAO", "")),
        })
    return itens


def categoria_do_autor(nome):
    n = norm(nome)
    if n.startswith("PREFEIT") or "EXECUTIVO" in n:
        return "executivo"
    if n.startswith("MESA"):
        return "mesa_diretora"
    if n.startswith("COMISSA"):
        return "comissao"
    return "outro"


# ---------------------------------------------------------------- coleta

class Coleta:
    def __init__(self, cli, cfg, anos, limite=200):
        self.c = cli
        self.cfg = cfg
        self.anos = anos
        self.limite = limite
        self.suap = cfg["camara"]["suap_url"]
        self.avisos = []
        self.atingiu = False
        self.r_proposicoes = []

    def url(self, classificacao, ano, pagina=1):
        u = f"{self.suap}{CAMINHO}?classificacao={urllib.parse.quote(classificacao)}&ano={ano}&consultapublicaprocesso_form=Enviar"
        return u + (f"&page={pagina}" if pagina > 1 else "")

    def tratar(self):
        self.proposicoes()
        return {"vereadores": [], "proposicoes": self.r_proposicoes, "sessoes": [], "presencas": [], "pautas": [], "comissoes": [], "votos": []}

    def cobertura(self):
        amostra = not set(self.cfg["anos"]) <= set(self.anos) or self.atingiu
        return {"anos_coletados": sorted(self.anos), "amostra": amostra, "limites": {"materias": self.limite}}

    def classificacoes(self):
        opcoes = parse_classificacoes(self.c.get(self.suap + CAMINHO))
        usadas = [o for o in opcoes if "LEGISLATIV" in norm(o["rotulo"])]
        for o in opcoes:
            if o not in usadas:
                self.avisos.append(f"classificação {o['codigo']} ({o['rotulo']}) não é proposição e não foi coletada")
        if not usadas:
            self.avisos.append("nenhuma classificação legislativa reconhecida no formulário: o layout do site pode exigir ajuste")
        return usadas

    def proposicoes(self):
        ignorados = {}
        vistos = set()
        usadas = self.classificacoes()
        for ano in self.anos:
            for cl in usadas:
                self.percorrer(cl["codigo"], ano, vistos, ignorados)
        if ignorados:
            principais = ", ".join(f"{t} ({n})" for t, n in sorted(ignorados.items(), key=lambda x: -x[1])[:5])
            self.avisos.append(f"{sum(ignorados.values())} processo(s) sem tipo de proposição reconhecido foram ignorados; mais comuns: {principais}")
        if len(self.r_proposicoes) >= self.limite:
            self.atingiu = True

    def percorrer(self, codigo, ano, vistos, ignorados):
        pagina, tamanho = 1, None
        while len(self.r_proposicoes) < self.limite:
            html = self.c.get(self.url(codigo, ano, pagina))
            itens = parse_pagina(html)
            if not itens:
                break
            tamanho = tamanho or len(itens)
            for i in itens:
                if len(self.r_proposicoes) >= self.limite:
                    break
                p = self.proposicao(i, ano)
                if p is None:
                    rotulo = ((parse_assunto(i["assunto"]) or {}).get("tipo") or i["assunto"].split(" ")[0]).lower()
                    ignorados[rotulo] = ignorados.get(rotulo, 0) + 1
                elif p["id"] not in vistos:
                    vistos.add(p["id"])
                    self.r_proposicoes.append(p)
            total = total_itens(html)
            if total is None or pagina >= math.ceil(total / tamanho):
                break
            pagina += 1

    def proposicao(self, i, ano):
        a = parse_assunto(i["assunto"])
        grupo = grupo_do_tipo(a["tipo"]) if a else None
        if not grupo:
            return None
        autores = [{"original": n, "categoria": categoria_do_autor(n), "vereador_id": None}
                   for n in (x.strip() for x in i["autores_original"].split(",")) if n]
        return {"id": ultimo_segmento(i["url"]) or i["processo"], "grupo": grupo, "subtipo": slug(a["tipo"]), "subtipo_rotulo": a["tipo"],
                "titulo": a["titulo"], "numero": a["numero"], "ano_listagem": ano, "data_protocolo": i["data_protocolo"],
                "situacao": i["situacao"], "autores": autores, "ementa": a["ementa"],
                "url": urllib.parse.urljoin(self.suap + "/", i["url"]),
                "origem": "Executivo" if any(x["categoria"] == "executivo" for x in autores) else "Legislativo"}


def carregar_config(caminho):
    with open(caminho, encoding="utf-8") as f:
        cfg = json.load(f)
    url = (cfg.get("camara") or {}).get("suap_url")
    if not isinstance(url, str) or not re.match(r"https?://[^/\s]+", url):
        raise ColetaErro("camara.suap_url ausente ou inválido no config (ex.: https://suap.exemplo.invalid)")
    cfg["camara"]["suap_url"] = url.strip().rstrip("/")
    date.fromisoformat(cfg["data_coleta"])
    return cfg


def principal(argv=None):
    ap = argparse.ArgumentParser(description="Coletor para câmaras que publicam a consulta pública de processos no SUAP")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de proposições (padrão 200)")
    ap.add_argument("--max-requisicoes", type=int, default=100)
    ap.add_argument("--somente-cache", action="store_true", help="não acessa a rede; falha se faltar página no cache")
    a = ap.parse_args(argv)
    cfg = carregar_config(a.config)
    anos = a.anos or cfg["anos"]
    if not set(anos) <= set(cfg["anos"]):
        sys.exit("--anos deve estar contido em anos do config")
    raiz = os.path.dirname(os.path.abspath(a.config))
    cli = Cliente(os.path.join(raiz, "dados", "bruto"), max_requisicoes=a.max_requisicoes, somente_cache=a.somente_cache)
    col = Coleta(cli, cfg, anos, a.limite)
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
