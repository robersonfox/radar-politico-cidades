#!/usr/bin/env python3
"""Coletor para câmaras que usam o "Processo Legislativo Eletrônico" (SPL, Ágape Consultoria; ASP.NET WebForms). Só biblioteca padrão.

Uso: python3 coletor/agape_spl.py --config <cidade.config.json> [--anos 2026] [--limite 200]
                                  [--limite-sessoes 15] [--max-requisicoes 300] [--somente-cache]
Lê `camara.url_base` (endereço que serve o SPL), `anos` e `data_coleta` do config e grava, relativo à pasta do config,
`dados/bruto/` (cache das páginas HTML) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Coleta educada: uma requisição por vez, pausa mínima de 2 s entre requisições, cache em disco, teto de requisições.
A paginação é feita com o __VIEWSTATE e o __EVENTVALIDATION da própria página pública, como o navegador faria. Sem login.
O cache de GET usa `sha1(url)[:16].html`; o de POST usa a URL mais os campos enviados (sem o estado do formulário).
Com `--somente-cache` nada vai à rede: página ausente do cache interrompe a execução.
"""
import argparse
import hashlib
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import USER_AGENT, ColetaErro, gravar, norm, slug  # noqa: E402
from sistema_legislativo import arvore, chave_nome, data_br, grupo_do_tipo, selecionar, texto, um  # noqa: E402

sys.dont_write_bytecode = True
ESTADO = {"__VIEWSTATE", "__VIEWSTATEGENERATOR", "__EVENTVALIDATION"}
SEM_ENVIO = {"submit", "button", "image", "reset", "file", "checkbox", "radio"}


# ---------------------------------------------------------------- formulário WebForms

def campos_do_formulario(html):
    """Campos que o navegador enviaria: ocultos (estado), textos e o item marcado de cada lista; sem botões."""
    raiz = arvore(html)
    campos = {}
    for i in selecionar(raiz, "input[name]"):
        if (i.get("type") or "text").lower() not in SEM_ENVIO:
            campos[i.get("name")] = i.get("value", "")
    for s in selecionar(raiz, "select[name]"):
        opcoes = selecionar(s, "option")
        marcada = next((o for o in opcoes if "selected" in o.attrs), opcoes[0] if opcoes else None)
        if marcada is not None:
            campos[s.get("name")] = marcada.get("value", texto(marcada))
    return campos


def alvo_do_postback(html, seletor):
    """Nome do controle em `__doPostBack('<nome>','')` do link que casa com o seletor; None se não houver ou estiver inativo."""
    a = um(arvore(html), seletor)
    m = re.search(r"__doPostBack\('([^']+)'", a.get("href", "")) if a is not None else None
    return m.group(1) if m else None


def postback(html, alvo, extra=None):
    campos = campos_do_formulario(html)
    campos.update(extra or {})
    campos["__EVENTTARGET"] = alvo
    campos["__EVENTARGUMENT"] = ""
    return campos


# ---------------------------------------------------------------- helpers

def limpa_nome(nome):
    return re.sub(r"\s*\(C[âa]mara Digital\)\s*$", "", nome or "").strip()


def total_registros(html):
    m = re.search(r"Localizada\(s\)\s*<strong>([\d\.]+)</strong>", html)
    return int(m.group(1).replace(".", "")) if m else None


def autor_do_link(a):
    m = re.search(r"autor=(\d+)", a.get("href", ""))
    return {"nome": texto(a), "autor_id": m.group(1) if m else None}


def categoria_do_autor(nome):
    k = chave_nome(nome)
    if "PODER EXECUTIVO" in k or k.startswith(("EXECUTIVO", "PREFEIT")):
        return "executivo"
    if k.startswith("MESA DIRETORA"):
        return "mesa_diretora"
    if k.startswith("COMISSAO"):
        return "comissao"
    return "outro"


# ---------------------------------------------------------------- parsers

def parse_vereadores(html):
    """Vereadores do grupo "Ativo": nome parlamentar, partido, perfil e o id de autor usado nas listas de proposições."""
    saida = []
    for grupo in selecionar(arvore(html), ".custom-fieldset"):
        if not norm(texto(um(grupo, ".custom-legend"))).startswith("ATIV"):
            continue
        for card in selecionar(grupo, ".custom-user-profile"):
            nome = um(card, "a.kt-widget__username")
            if nome is None:
                continue
            autor = next((m.group(1) for m in (re.search(r"consulta-producao\.aspx\?autor=(\d+)", a.get("href")) for a in
                                                  selecionar(card, "a[href]")) if m), None)
            saida.append({"nome_parlamentar": limpa_nome(texto(nome)), "partido": texto(um(card, "small")).strip("() "),
                          "url": nome.get("href", "").strip(), "autor_id": autor})
    return saida


def parse_tipos(html):
    """Tipos de proposição do índice por tipo: [{'tipo', 'rotulo', 'anos'}] na ordem do site."""
    saida = []
    for card in selecionar(arvore(html), ".card"):
        titulo = um(card, ".card-title")
        links = [re.search(r"consulta-producao\.aspx\?tipo=(\d+)&(?:amp;)?ano_proposicao=(\d+)", a.get("href", ""))
                 for a in selecionar(card, "a[href]")]
        links = [m for m in links if m]
        if titulo is not None and links:
            saida.append({"tipo": links[0].group(1), "rotulo": re.sub(r"\s*\(\d[\d\.]*\)\s*$", "", texto(titulo)),
                          "anos": sorted({int(m.group(2)) for m in links}, reverse=True)})
    return saida


def parse_lista(html):
    """Itens de uma listagem de proposições: id, título, ementa, data do protocolo, situação e autores (nome e id de autor)."""
    itens = []
    for it in selecionar(arvore(html), ".kt-widget5__item"):
        titulo = um(it, "a.kt-widget5__title")
        if titulo is None:
            continue
        infos = selecionar(it, ".kt-widget5__info")
        dados = texto(infos[0]) if infos else ""
        quadro_autores = next((i for i in infos if texto(i).startswith("Autor")), None)
        m_id = re.search(r"\bID:\s*(\d+)", dados) or re.search(r"processo\.aspx\?id=(\d+)", titulo.get("href", ""))
        m_sit = re.search(r"Situação:\s*(.*?)(?:\s+Atividade Atual:|$)", dados)
        m_data = re.search(r"Data:\s*(\d{2}/\d{2}/\d{4})", dados)
        m_num = re.search(r"(\d[\d\.]*)\s*/\s*(\d{4})", texto(titulo))
        autores = [autor_do_link(a) for a in selecionar(quadro_autores, "a[href]")] if quadro_autores is not None else []
        itens.append({
            "id": int(m_id.group(1)) if m_id else None, "titulo": texto(titulo),
            "numero": int(m_num.group(1).replace(".", "")) if m_num else None,
            "ano": int(m_num.group(2)) if m_num else None,
            "ementa": texto(um(it, "a.kt-widget5__desc")),
            "data_protocolo": data_br(m_data.group(1)) if m_data else None,
            "situacao": m_sit.group(1).strip() if m_sit else "", "autores": autores})
    return itens


def parse_lista_sessoes(html):
    """Sessões da página: id, título, tipo, data, hora e links (leituras por fase e documentos)."""
    saida = []
    for td in selecionar(arvore(html), "#tabela td"):
        c_titulo, c_links, c_data = um(td, ".col-sm-4"), um(td, ".col-sm-6"), um(td, ".col-sm-2")
        if c_titulo is None or c_data is None:
            continue
        titulo = texto(um(c_titulo, "strong"))
        leituras, documentos = [], []
        for a in selecionar(c_links, "a[href]") if c_links is not None else []:
            href = a.get("href", "").strip()
            m = re.search(r"sessao-leitura\.aspx\?id=(\d+)&(?:amp;)?tip=(\d+)", href)
            if m:
                leituras.append({"rotulo": texto(a), "id": int(m.group(1)), "url": href})
            else:
                documentos.append(href)
        m_id = next((re.search(r"/SES/(\d+)/", d) for d in documentos if re.search(r"/SES/(\d+)/", d)), None)
        m_hora = re.search(r"Hor[áa]rio\s*(\d{2}:\d{2})", texto(c_data))
        saida.append({
            "id": leituras[0]["id"] if leituras else (int(m_id.group(1)) if m_id else None),
            "titulo": titulo, "tipo": re.sub(r"\s*N[°º].*$", "", titulo).strip() or titulo,
            "data": data_br(texto(c_data)), "hora": m_hora.group(1) if m_hora else None,
            "leituras": leituras, "documentos": documentos})
    return saida


def total_paginas(html):
    m = re.search(r'TotalPages"[^>]*value="(\d+)"', html) or re.search(r'value="(\d+)"[^>]*TotalPages"', html)
    return int(m.group(1)) if m else 1


def parse_leitura(html):
    """Matérias de uma página de leitura da sessão (expediente ou ordem do dia): ordem, título, autoria, ementa e ação."""
    materias = []
    for td in selecionar(arvore(html), "table[id$=grv_sessoes_proposicoes] td"):
        m = {"ordem": None, "titulo": "", "url": None, "autores": [], "ementa": "", "resultado": None}
        for d in selecionar(td, "div.ajustar_fonte"):
            t = texto(d)
            if t.startswith("Ordem:"):
                a = um(d, "a[href]")
                m["ordem"] = int(re.match(r"Ordem:\s*(\d+)", t).group(1)) if re.match(r"Ordem:\s*\d+", t) else None
                m["titulo"] = texto(a)
                m["url"] = a.get("href", "").strip() if a is not None else None
            elif t.startswith("Autor:"):
                m["autores"] = [autor_do_link(a) for a in selecionar(d, "a[href]")]
            elif t.startswith("Ação:"):
                m["resultado"] = t[len("Ação:"):].strip() or None
            elif um(d, "a[href]") is not None and um(d, "strong") is None:
                m["ementa"] = t
        if m["titulo"]:
            materias.append(m)
    return materias


# ---------------------------------------------------------------- acesso às páginas

class Cliente:
    def __init__(self, pasta_bruto, pausa=2.0, max_requisicoes=150, abrir=None, dormir=time.sleep, somente_cache=False):
        self.pasta = pasta_bruto
        self.pausa = max(pausa, 2.0)
        self.max = max_requisicoes
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.abrir = abrir or self._abrir
        self.dormir = dormir
        self.somente_cache = somente_cache
        self.requisicoes = 0
        self.do_cache = 0
        self._ultima = None
        if not somente_cache:
            os.makedirs(pasta_bruto, exist_ok=True)

    def _abrir(self, url, dados=None):
        corpo = urllib.parse.urlencode(dados).encode() if dados is not None else None
        req = urllib.request.Request(url, data=corpo, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
        with self.opener.open(req, timeout=60) as r:
            return r.read().decode("utf-8", "replace")

    @staticmethod
    def chave(url, dados=None, pagina=None):
        if dados is None:
            return url
        extra = f"\npagina={pagina}" if pagina is not None else ""
        return url + "\n" + urllib.parse.urlencode(sorted((k, v) for k, v in dados.items() if k not in ESTADO)) + extra

    def _arquivo(self, chave):
        return os.path.join(self.pasta, hashlib.sha1(chave.encode()).hexdigest()[:16] + ".html")

    def get(self, url):
        return self._buscar(url, None)

    def post(self, url, dados, pagina=None):
        return self._buscar(url, dados, pagina)

    def _buscar(self, url, dados, pagina=None):
        arq = self._arquivo(self.chave(url, dados, pagina))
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
                corpo = self.abrir(url) if dados is None else self.abrir(url, dados)
                break
            except (urllib.error.URLError, TimeoutError) as e:
                if isinstance(e, urllib.error.HTTPError) and e.code < 500:
                    raise ColetaErro(f"HTTP {e.code} em {url}")
                if tentativa == 2 or self.requisicoes >= self.max:
                    raise ColetaErro(f"falha de rede em {url}: {e}")
                self.dormir(self.pausa * 2)
            finally:
                self._ultima = time.monotonic()
        if "__VIEWSTATE" not in corpo:
            raise ColetaErro(f"resposta sem o formulário da plataforma (possível verificação anti-robô ou página de erro): {url}")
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

    def url(self, caminho):
        return urllib.parse.urljoin(self.base + "/", caminho)

    def tratar(self):
        self.vereadores()
        self.proposicoes()
        self.sessoes()
        self.avisos.append("presença e voto nominal: a plataforma só os publica em PDF ou em janela interna; presencas.json vazio e votos.json não gerado")
        self.avisos.append("comissões: não coletadas; comissoes.json vazio")
        return {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": self.r_sessoes,
                "presencas": [], "pautas": self.r_pautas, "comissoes": []}

    def cobertura(self):
        amostra = not set(self.cfg["anos"]) <= set(self.anos) or bool(self.atingiu)
        return {"anos_coletados": sorted(self.anos), "amostra": amostra,
                "limites": {"materias": self.limite, "sessoes": self.limite_sessoes}}

    # vereadores
    def vereadores(self):
        lista = parse_vereadores(self.c.get(self.url("parlamentares.aspx")))
        self.r_vereadores = []
        self.por_autor, self.por_nome = {}, {}
        for v in lista:
            reg = {"id": slug(v["nome_parlamentar"]), "nome_parlamentar": v["nome_parlamentar"], "partido": v["partido"],
                   "url": self.url(v["url"])}
            self.r_vereadores.append(reg)
            self.por_nome[chave_nome(v["nome_parlamentar"])] = reg
            if v["autor_id"]:
                self.por_autor[v["autor_id"]] = reg
        if not lista:
            self.avisos.append("nenhum vereador reconhecido na página de parlamentares: o layout do site pode exigir ajuste")

    def autor(self, a):
        reg = self.por_autor.get(a["autor_id"]) or self.por_nome.get(chave_nome(limpa_nome(a["nome"])))
        if reg:
            return {"original": a["nome"], "categoria": "vereador", "vereador_id": reg["id"]}
        return {"original": a["nome"], "categoria": categoria_do_autor(a["nome"]), "vereador_id": None}

    # proposições
    def itens_do_tipo(self, url, maximo):
        html = self.c.get(url)
        total = total_registros(html)
        itens = parse_lista(html)
        if maximo > len(itens) and total is not None and total > len(itens):
            tamanho = "50" if maximo <= 50 else "100"
            ddl = um(arvore(html), "select[id$=ddl_ItensExibidos]")
            if ddl is not None:
                html = self.c.post(url, postback(html, ddl.get("name"), {ddl.get("name"): tamanho}))
                itens = parse_lista(html)
                proxima = alvo_do_postback(html, "a[id$=lbNext]")
                pagina = 1
                while len(itens) < maximo and proxima:
                    pagina += 1
                    html = self.c.post(url, postback(html, proxima), pagina=pagina)
                    mais = parse_lista(html)
                    if not mais:
                        break
                    itens += mais
                    proxima = alvo_do_postback(html, "a[id$=lbNext]")
        return itens, total

    def proposicoes(self):
        tipos = []
        for t in parse_tipos(self.c.get(self.url("consulta-tipo.aspx"))):
            grupo = grupo_do_tipo(t["rotulo"])
            if grupo:
                tipos.append(dict(t, grupo=grupo))
        if not tipos:
            self.avisos.append("nenhum tipo de proposição reconhecido no índice por tipo: o layout do site pode exigir ajuste")
        self.r_proposicoes = []
        vistos = set()
        for n_ano, ano in enumerate(sorted(self.anos, reverse=True)):
            do_ano = [t for t in tipos if ano in t["anos"]]
            falta_ano = -(-(self.limite - len(self.r_proposicoes)) // (len(self.anos) - n_ano))
            ate = len(self.r_proposicoes) + max(falta_ano, 0)
            for i, tipo in enumerate(do_ano):
                falta = ate - len(self.r_proposicoes)
                if falta <= 0:
                    break
                maximo = -(-falta // (len(do_ano) - i))
                url = self.url(f"consulta-producao.aspx?tipo={tipo['tipo']}&ano_proposicao={ano}")
                itens, total = self.itens_do_tipo(url, maximo)
                novos, locais = [], set()
                for it in itens:
                    if it["id"] not in vistos and it["id"] not in locais:
                        locais.add(it["id"])
                        novos.append(it)
                novos = novos[:maximo]
                if total is not None and total <= maximo and len({it["id"] for it in itens}) != total:
                    self.avisos.append(f"{tipo['rotulo']}/{ano}: o site informa {total} registro(s) e a leitura trouxe {len({it['id'] for it in itens})} único(s)")
                if total is not None and total > len(novos):
                    self.atingiu.add("materias")
                for it in novos:
                    vistos.add(it["id"])
                    self.r_proposicoes.append(self.proposicao(it, tipo, ano))

    def proposicao(self, it, tipo, ano):
        autores = [self.autor(a) for a in it["autores"]]
        executivo = any(a["categoria"] == "executivo" for a in autores)
        return {"id": it["id"], "grupo": tipo["grupo"], "subtipo": tipo["tipo"], "subtipo_rotulo": tipo["rotulo"],
                "titulo": it["titulo"], "numero": it["numero"], "ano_listagem": ano, "data_protocolo": it["data_protocolo"],
                "situacao": it["situacao"], "autores": autores, "ementa": it["ementa"],
                "url": self.url(f"processo.aspx?id={it['id']}"), "origem": "Executivo" if executivo else "Legislativo"}

    # sessões
    def sessoes_do_ano(self, ano):
        url = self.url(f"sessoes.aspx?dt_ini=01-01-{ano}&dt_fim=31-12-{ano}")
        html = self.c.get(url)
        itens = parse_lista_sessoes(html)
        paginas, pagina = total_paginas(html), 1
        while pagina < paginas and alvo_do_postback(html, "a[id$=lbNext]"):
            if sum(1 for s in itens if s["data"] and s["data"] <= self.coleta) >= self.limite_sessoes:
                self.atingiu.add("sessoes")
                break
            html = self.c.post(url, postback(html, alvo_do_postback(html, "a[id$=lbNext]")))
            itens += parse_lista_sessoes(html)
            pagina += 1
        return [s for s in itens if s["data"] and s["data"][:4] == str(ano)]

    def sessoes(self):
        todas = []
        for ano in sorted(self.anos, reverse=True):
            todas += self.sessoes_do_ano(ano)
            if sum(1 for s in todas if s["data"] <= self.coleta) >= self.limite_sessoes:
                break
        for s in todas:
            s["id"] = s["id"] or slug(f"{s['titulo']}-{s['data']}")
        unicas = {s["id"]: s for s in todas}
        passadas = sorted((s for s in unicas.values() if s["data"] <= self.coleta), key=lambda s: (s["data"], str(s["id"])))
        futuras = sorted((s for s in unicas.values() if s["data"] > self.coleta), key=lambda s: (s["data"], str(s["id"])))
        if len(passadas) > self.limite_sessoes or len(futuras) > self.limite_sessoes:
            self.atingiu.add("sessoes")
        self.r_sessoes, self.r_pautas = [], []
        for s in passadas[-self.limite_sessoes:] + futuras[:self.limite_sessoes]:
            self.sessao(s)

    def sessao(self, s):
        link = s["leituras"][0]["url"] if s["leituras"] else (s["documentos"][0] if s["documentos"] else "sessoes.aspx")
        self.r_sessoes.append({
            "id": s["id"], "url": self.url(link), "titulo": s["titulo"], "data": s["data"], "hora": s["hora"], "tipo": s["tipo"],
            "categoria": "plenaria", "comissao": None, "futura_na_coleta": s["data"] > self.coleta, "video": None})
        for leitura in s["leituras"]:
            n = norm(leitura["rotulo"])
            bloco = "discussao_votacao" if "ORDEM DO DIA" in n else "apresentacao" if "EXPEDIENTE" in n else None
            if bloco is None:
                continue
            html = self.c.get(self.url(leitura["url"]))
            if total_paginas(html) > 1:
                self.avisos.append(f"sessão {s['id']}, {leitura['rotulo']}: só a primeira página da pauta foi lida ({total_paginas(html)} páginas no site)")
            for m in parse_leitura(html):
                aut = [self.autor(a) for a in m["autores"]]
                self.r_pautas.append({
                    "sessao_id": s["id"], "bloco": bloco, "ordem": m["ordem"], "materia": m["titulo"], "resultado": m["resultado"],
                    "autoria_original": ", ".join(a["original"] for a in aut),
                    "autores_vereadores_ids": ";".join(a["vereador_id"] for a in aut if a["vereador_id"]),
                    "autor_categorias": ";".join(sorted({a["categoria"] for a in aut})), "ementa": m["ementa"] or None,
                    "documento_url": self.url(m["url"]) if m["url"] else None, "votacao_id": None})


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
    ap = argparse.ArgumentParser(description="Coletor para câmaras que usam o Processo Legislativo Eletrônico (SPL, Ágape)")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de proposições (padrão 200)")
    ap.add_argument("--limite-sessoes", type=int, default=15, help="máximo de sessões passadas e de sessões futuras")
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
