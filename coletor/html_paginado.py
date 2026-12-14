#!/usr/bin/env python3
"""Coletor para câmaras com portal próprio em HTML, com listas paginadas por `?pagina=N` e sem API. Só biblioteca padrão.

Uso: python3 coletor/html_paginado.py --config <cidade.config.json> [--anos 2026] [--limite 200]
                                      [--limite-sessoes 15] [--max-requisicoes 100] [--somente-cache]
Lê `camara.url_base`, `anos` e `data_coleta` do config e grava, relativo à pasta do config, `dados/bruto/` (cache das
páginas HTML) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Coleta educada: uma requisição por vez, pausa mínima de 2 s entre requisições, cache em disco.
Presença, pauta, comissões e votos só existem em PDF nesse portal: o coletor não lê PDF e grava essas listas vazias.
"""
import argparse
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import ColetaErro, gravar, slug  # noqa: E402
from sistema_legislativo import Cliente, arvore, chave_nome, data_br, grupo_do_tipo, selecionar, texto, um  # noqa: E402

sys.dont_write_bytecode = True
CAMINHO_VEREADORES = "/vereadores-atuais"
CAMINHO_PROPOSICOES = "/projetos-leix"
CAMINHO_SESSOES = "/sessoesx"


# ---------------------------------------------------------------- parsers

def sem_licenca(nome):
    return re.sub(r"\s+-\s+Licenciad[oa]\s*$", "", nome).strip()


def parse_vereadores(html):
    saida = []
    for titulo in selecionar(arvore(html), "h6.card-title"):
        coluna = titulo.pai
        while coluna.pai is not None and um(coluna, "a[href]") is None and len(selecionar(coluna.pai, "h6.card-title")) == 1:
            coluna = coluna.pai
        link = um(coluna, "a[href]")
        saida.append({
            "nome_parlamentar": sem_licenca(texto(titulo)),
            "partido": texto(um(coluna, "p.card-text")),
            "url": link.get("href", "").strip() if link is not None else "",
        })
    return saida


def _celulas_do_item(tabela):
    pares, rotulo = {}, None
    for c in selecionar(tabela, "tbody th, tbody td"):
        p = c.pai
        dentro_de_movimentacao = False
        while p is not None and p is not tabela:
            if "collapse" in p.classes():
                dentro_de_movimentacao = True
                break
            p = p.pai
        if dentro_de_movimentacao:
            continue
        if c.tag == "th":
            rotulo = texto(c)
        elif rotulo is not None:
            pares[rotulo] = texto(c)
            rotulo = None
    return pares


def parse_proposicoes(html):
    """Itens da lista de projetos de lei: título, número, ano, ementa, protocolo, datas, autoria, status e id interno."""
    itens = []
    for th in selecionar(arvore(html), "thead th[colspan]"):
        titulo = texto(th)
        m = re.match(r"(.+?)\s+N[ºo°]\s*([\d\.]+)\s+de\s+(\d{4})$", titulo)
        if not m:
            continue
        tabela = th.pai.pai.pai
        campos = _celulas_do_item(tabela)
        botao = um(tabela, "button[data-target]")
        interno = re.search(r"(\d+)$", botao.get("data-target", "")) if botao is not None else None
        itens.append({
            "id": int(interno.group(1)) if interno else None, "titulo": titulo, "rotulo": m.group(1).strip(),
            "numero": int(m.group(2).replace(".", "")), "ano": int(m.group(3)), "ementa": campos.get("Ementa", ""),
            "protocolo": campos.get("Protocolo", ""), "data_protocolo": data_br(campos.get("Data da Entrada")),
            "autores_original": campos.get("Autor", ""), "situacao": campos.get("Status", ""),
        })
    return itens


def parse_sessoes(html):
    saida = []
    for tr in selecionar(arvore(html), "tbody tr"):
        tds = [c for c in tr.filhos if hasattr(c, "tag") and c.tag == "td"]
        if len(tds) < 6:
            continue
        numero, legislatura, ano, data, categoria = (texto(c) for c in tds[:5])
        link = um(tds[5], "a[href]")
        if not data_br(data) or not numero.isdigit():
            continue
        saida.append({"numero": int(numero), "legislatura": legislatura, "ano": int(ano) if ano.isdigit() else None,
                      "data": data_br(data), "categoria": categoria, "url": link.get("href", "").strip() if link is not None else None})
    return saida


def total_paginas(html):
    paginas = [int(x) for x in re.findall(r"[?&]pagina=(\d+)", html)]
    return max(paginas) if paginas else 1


def tipo_da_sessao(categoria):
    return re.sub(r"^Sess[ãa]o\s+", "", categoria, flags=re.I).strip() or "Reunião"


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

    def pagina(self, caminho, numero=1):
        url = self.base + caminho
        return self.c.get(url + f"?pagina={numero}" if numero > 1 else url)

    def tratar(self):
        self.vereadores()
        self.proposicoes()
        self.sessoes()
        self.avisos.append("presenças, pautas, comissões e votos só existem em PDF no portal: listas vazias")
        return {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": self.r_sessoes,
                "presencas": [], "pautas": [], "comissoes": [], "votos": []}

    def cobertura(self):
        amostra = not set(self.cfg["anos"]) <= set(self.anos) or bool(self.atingiu)
        return {"anos_coletados": sorted(self.anos), "amostra": amostra,
                "limites": {"materias": self.limite, "sessoes": self.limite_sessoes}}

    def vereadores(self):
        lista = parse_vereadores(self.pagina(CAMINHO_VEREADORES))
        self.r_vereadores, self.por_nome, vistos = [], {}, set()
        for v in lista:
            vid = slug(v["nome_parlamentar"])
            if vid in vistos:
                self.avisos.append(f"vereador com nome repetido ignorado: {v['nome_parlamentar']}")
                continue
            vistos.add(vid)
            reg = {"id": vid, "nome_parlamentar": v["nome_parlamentar"], "partido": v["partido"], "url": v["url"]}
            self.r_vereadores.append(reg)
            self.por_nome[chave_nome(v["nome_parlamentar"])] = reg
        if not lista:
            self.avisos.append("nenhum vereador reconhecido na página de vereadores: o layout do site pode exigir ajuste")

    def autor(self, nome):
        k = chave_nome(sem_licenca(nome))
        reg = self.por_nome.get(k)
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

    def autores(self, bruto):
        bruto = (bruto or "").strip()
        if not bruto:
            return []
        if chave_nome(sem_licenca(bruto)) in self.por_nome:
            return [self.autor(bruto)]
        partes = [p.strip() for p in re.split(r",|;|\se\s", bruto) if p.strip()]
        return [self.autor(p) for p in partes] if len(partes) > 1 else [self.autor(bruto)]

    def proposicoes(self):
        self.r_proposicoes, vistos = [], set()
        menor_ano = min(self.anos)
        numero, ultima = 1, 1
        while numero <= ultima:
            html = self.pagina(CAMINHO_PROPOSICOES, numero)
            ultima = total_paginas(html)
            itens = parse_proposicoes(html)
            if not itens:
                break
            for i in itens:
                chave = i["id"] if i["id"] is not None else f"{i['numero']}-{i['ano']}"
                if i["ano"] not in self.anos or chave in vistos:
                    continue
                if len(self.r_proposicoes) >= self.limite:
                    break
                vistos.add(chave)
                self.r_proposicoes.append(self.proposicao(i))
            if len(self.r_proposicoes) >= self.limite:
                self.atingiu.add("materias")
                break
            if all(i["ano"] < menor_ano for i in itens):
                break
            numero += 1
        if not self.r_proposicoes:
            self.avisos.append("nenhuma proposição reconhecida na lista de projetos de lei: o layout do site pode exigir ajuste")
        self.avisos.append("proposições: só a lista de projetos de lei em tramitação; leis, resoluções e demais tipos não são coletados")

    def proposicao(self, i):
        autores = self.autores(i["autores_original"])
        return {"id": i["id"] if i["id"] is not None else f"{i['numero']}-{i['ano']}", "grupo": grupo_do_tipo(i["rotulo"]) or "projeto",
                "subtipo": slug(i["rotulo"]), "subtipo_rotulo": i["rotulo"], "titulo": i["titulo"], "numero": i["numero"],
                "ano_listagem": i["ano"], "data_protocolo": i["data_protocolo"], "situacao": i["situacao"], "autores": autores,
                "ementa": i["ementa"], "url": CAMINHO_PROPOSICOES,
                "origem": "Executivo" if any(a["categoria"] == "executivo" for a in autores) else "Legislativo"}

    def sessoes(self):
        menor_ano = min(self.anos)
        todas, numero, ultima = [], 1, 1
        while numero <= ultima:
            html = self.pagina(CAMINHO_SESSOES, numero)
            itens = parse_sessoes(html)
            if not itens:
                break
            ultima = total_paginas(html)
            todas += [s for s in itens if s["data"][:4] in {str(a) for a in self.anos}]
            passadas = [s for s in todas if s["data"] <= self.coleta]
            if len(passadas) >= self.limite_sessoes or all(s["data"][:4] < str(menor_ano) for s in itens):
                break
            numero += 1
        passadas = sorted((s for s in todas if s["data"] <= self.coleta), key=lambda s: (s["data"], s["numero"]))
        futuras = sorted((s for s in todas if s["data"] > self.coleta), key=lambda s: (s["data"], s["numero"]))
        if len(passadas) > self.limite_sessoes or len(futuras) > self.limite_sessoes or numero < ultima:
            self.atingiu.add("sessoes")
        escolhidas = passadas[-self.limite_sessoes:] + futuras[:self.limite_sessoes]
        self.r_sessoes = [{
            "id": f"{s['data'][:4]}-{slug(tipo_da_sessao(s['categoria']))}-{s['numero']}", "url": s["url"] or CAMINHO_SESSOES, "titulo": s["categoria"], "data": s["data"],
            "hora": None, "tipo": tipo_da_sessao(s["categoria"]), "categoria": "plenaria", "comissao": None,
            "futura_na_coleta": s["data"] > self.coleta, "video": None} for s in escolhidas]
        if not self.r_sessoes:
            self.avisos.append("nenhuma sessão reconhecida na lista de sessões: o layout do site pode exigir ajuste")
        self.avisos.append("sessões: só a lista com o link da ata em PDF (sem hora, presença ou pauta)")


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
    ap = argparse.ArgumentParser(description="Coletor para câmaras com portal próprio em HTML paginado")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de proposições (padrão 200)")
    ap.add_argument("--limite-sessoes", type=int, default=15, help="máximo de sessões passadas e de sessões futuras")
    ap.add_argument("--max-requisicoes", type=int, default=100)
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
