#!/usr/bin/env python3
"""Coletor para a Câmara Municipal de Belo Horizonte (portal Drupal próprio). Só biblioteca padrão.

Uso: python3 coletor/cmbh.py --config <cidade.config.json> [--anos 2025] [--limite 100] [--tipos projeto-de-lei indicacao]
                             [--pausa 5] [--max-requisicoes 3000] [--somente-cache]
Lê `camara.url_base`, `anos` e `data_coleta` do config e grava, relativo à pasta do config, `dados/bruto/` (cache das
respostas) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Vereadores vêm de /vereadores (HTML). Proposições vêm da busca do portal (POST em pesquisar.php), que exige a sessão
aberta pela própria página de pesquisa: o coletor abre a sessão, envia o Referer da página e reutiliza o cookie.
Coleta educada: uma requisição por vez, pausa de 5 s por padrão (o robots.txt da câmara pede Crawl-delay de 10 s; o
intervalo é configurável com --pausa), User-Agent identificado e cache em disco. Resposta vazia ou recusada interrompe a coleta.
Por padrão só os tipos de grupo indicacao, mocao e projeto; requerimentos entram com --tipos.
"""
import argparse
import http.client
import http.cookiejar
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import USER_AGENT, ColetaErro, gravar, norm, slug  # noqa: E402
from sistema_legislativo import Cliente, arvore, chave_nome, grupo_do_tipo, selecionar, texto, um  # noqa: E402

sys.dont_write_bytecode = True
PAGINA = "/atividade-legislativa/pesquisar-proposicoes"
BUSCA = "/sites/all/modules/proposicoes/pesquisar.php"
GRUPOS_PADRAO = {"indicacao", "mocao", "projeto"}
RECUSA = "fonte não autorizada"
MARCADORES = {"/vereadores": 'class="vereador"', PAGINA: 'name="stormCodex"'}
FOTO_SEGURA = re.compile(r"https?://[^\s\[\]{}]+")


# ---------------------------------------------------------------- parsers

def parse_vereadores(html):
    saida = []
    for bloco in selecionar(arvore(html), "div.vereador"):
        a = um(bloco, "span.field-content > a[href]")
        if a is None or not texto(a):
            continue
        foto = um(bloco, "div.views-field-field-foto img[src]")
        saida.append({"nome_parlamentar": texto(a), "partido": texto(um(bloco, "div.views-field-field-sigla div.field-content")),
                      "url": a.get("href", "").strip(), "foto": foto.get("src", "").strip() if foto is not None else None})
    return saida


def parse_tipos(html):
    """Opções do campo `tipo` da busca: [{'id', 'rotulo'}], sem a opção [Todos]."""
    seletor = um(arvore(html), "select#tipo")
    return [{"id": o.get("value", "").strip(), "rotulo": texto(o)} for o in (selecionar(seletor, "option") if seletor is not None else [])
            if o.get("value", "").strip()]


def parse_token(html):
    m = re.search(r'name="stormCodex"[^>]*value="([0-9a-f]+)"', html or "")
    return m.group(1) if m else None


def parse_total(html):
    m = re.search(r"de um total de (\d+) itens", html or "")
    return int(m.group(1)) if m else 0


def separar_autores(bruto):
    """'Ver.(a) A, Ver.(a) B' -> ['A', 'B']; outras autorias (Executivo, comissão) ficam inteiras."""
    partes = re.split(r"Ver\.\(a\)", bruto or "")
    nomes = [re.sub(r"\s+e$", "", p.strip(" ,;")) for p in partes]
    return [n for n in nomes if n]


def parse_lista(html):
    itens = []
    for li in selecionar(arvore(html), "ul.lista-pesquisas > li"):
        span = um(li, "h3 span[data-caminho]")
        if span is None:
            continue
        titulo = texto(span)
        campos = {}
        for p in selecionar(li, "p"):
            rotulo = um(p, "strong")
            if rotulo is not None:
                campos.setdefault(texto(rotulo).rstrip(":"), texto(p)[len(texto(rotulo)):].strip())
        m = re.search(r"(\d[\d.]*)\s*/\s*(\d{4})\s*$", titulo)
        url = span.get("data-caminho", "").strip()
        ident = re.search(r"[?&]id=([0-9a-zA-Z]+)", url)
        itens.append({"id": ident.group(1) if ident else slug(titulo), "titulo": titulo,
                      "numero": int(m.group(1).replace(".", "")) if m else None, "ano": int(m.group(2)) if m else None,
                      "autoria": campos.get("Autoria", ""), "ementa": campos.get("Ementa", ""),
                      "situacao": campos.get("Situação", ""), "url": url})
    return itens


def categoria_do_autor(nome):
    n = norm(nome)
    if "EXECUTIVO" in n or "PREFEIT" in n:
        return "executivo"
    if "MESA" in n:
        return "mesa_diretora"
    if "COMISS" in n:
        return "comissao"
    return "outro"


# ---------------------------------------------------------------- cliente com sessão

class ClienteCMBH(Cliente):
    def __init__(self, base, pasta_bruto, pausa=5.0, **kw):
        super().__init__(pasta_bruto, pausa=pausa, **kw)
        self.base = base
        self.abrir = self._abrir_sessao
        self.token = None
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def get(self, url, dados=None):
        chave = url if not dados else url + "#" + urllib.parse.urlencode(sorted(dados.items()))
        return super().get(chave)

    def _requisitar(self, url, dados=None, referer=None):
        cab = {"User-Agent": USER_AGENT, "Accept": "text/html"}
        if referer:
            cab.update({"Referer": referer, "Origin": self.base, "X-Requested-With": "XMLHttpRequest"})
        req = urllib.request.Request(url, data=dados, headers=cab)
        try:
            with self.opener.open(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.URLError:
            raise
        except (OSError, http.client.HTTPException) as e:
            raise urllib.error.URLError(str(e))

    def _iniciar_sessao(self):
        self.token = parse_token(self._requisitar(self.base + PAGINA))
        if not self.token:
            raise ColetaErro("token da busca não encontrado na página de pesquisa: o layout pode ter mudado")
        self.dormir(self.pausa)

    def _abrir_sessao(self, chave):
        url, _, dados = chave.partition("#")
        if not dados:
            corpo = self._requisitar(url)
            marcador = MARCADORES.get(url.replace(self.base, ""))
            if marcador and marcador not in corpo:
                raise ColetaErro(f"resposta inesperada em {url} (sem '{marcador}'): o layout pode ter mudado; nada foi gravado no cache")
            return corpo
        if self.token is None:
            self._iniciar_sessao()
        campos = dict(urllib.parse.parse_qsl(dados, keep_blank_values=True), stormCodex=self.token)
        corpo = self._requisitar(url, urllib.parse.urlencode(campos).encode(), self.base + PAGINA)
        if RECUSA in corpo:
            raise ColetaErro("o portal recusou a pesquisa (fonte não autorizada); a coleta foi interrompida")
        if not corpo.strip():
            raise ColetaErro("o portal devolveu resposta vazia à pesquisa; a coleta foi interrompida")
        if "resultadoPesquisaInterno" not in corpo:
            raise ColetaErro("resposta inesperada da pesquisa (sem 'resultadoPesquisaInterno'): o layout pode ter mudado; nada foi gravado no cache")
        return corpo


# ---------------------------------------------------------------- coleta

def campos_busca(tipo_id, ano, pagina):
    return {"metodo": "", "nomeProposicao": "", "paginaRequerida": str(pagina), "urlProposicao": "", "idProposicao": "",
            "buscarEmendas_proposicoes": "", "idTipoEmenda": "", "idTipoSubemenda": "", "idTipoEmendaDeRedacao": "",
            "drupalUsername": "deslogado-anonimo", "drupalEmail": "", "buscaViaUrl": "", "mobile": "0", "tipo": tipo_id,
            "numero": "[número]", "ano": str(ano), "buscarPorProtocolo": "false", "autor": "[autor]", "assunto": "[assunto]",
            "assunto2": "[assunto2]", "fase": "[Selecione]", "tramitando": "Tanto faz"}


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

    def tratar(self):
        self.vereadores()
        self.proposicoes()
        return {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": [], "presencas": [],
                "pautas": [], "comissoes": []}

    def vereadores(self):
        lidos = parse_vereadores(self.c.get(self.base + "/vereadores"))
        if not lidos:
            self.avisos.append("nenhum vereador reconhecido em /vereadores: o layout pode ser diferente")
        self.r_vereadores, self.por_nome = [], {}
        for v in lidos:
            reg = {"id": slug(urllib.parse.unquote(v["url"].rstrip("/").rsplit("/", 1)[-1])) if v["url"].rstrip("/").rsplit("/", 1)[-1] else slug(v["nome_parlamentar"]),
                   "nome_parlamentar": v["nome_parlamentar"], "partido": v["partido"], "url": v["url"], "foto": self.foto(v["foto"])}
            if any(r["id"] == reg["id"] for r in self.r_vereadores) or chave_nome(reg["nome_parlamentar"]) in self.por_nome:
                self.avisos.append(f"vereador repetido em /vereadores (id ou nome): {reg['nome_parlamentar']}")
            self.r_vereadores.append(reg)
            self.por_nome[chave_nome(v["nome_parlamentar"])] = reg

    def foto(self, src):
        """Link absoluto da foto, só se for do domínio da câmara e sem caracteres que alterem o AsciiDoc."""
        if not src:
            return None
        url = urllib.parse.urljoin(self.base + "/vereadores", src)
        mesmo_host = urllib.parse.urlparse(url).netloc.lower() == urllib.parse.urlparse(self.base).netloc.lower()
        if mesmo_host and FOTO_SEGURA.fullmatch(url):
            return url
        self.avisos.append(f"foto ignorada (fora do domínio da câmara ou com caracteres inválidos): {src[:80]}")
        return None

    def autor(self, nome, vereador):
        reg = self.por_nome.get(chave_nome(nome)) if vereador else None
        if reg:
            return {"original": nome, "categoria": "vereador", "vereador_id": reg["id"]}
        return {"original": nome, "categoria": "vereador" if vereador else categoria_do_autor(nome), "vereador_id": None}

    def autores(self, bruto):
        if "Ver.(a)" in (bruto or ""):
            return [self.autor(n, True) for n in separar_autores(bruto)]
        return [self.autor(bruto, False)] if bruto else []

    def proposicoes(self):
        tipos = parse_tipos(self.c.get(self.base + PAGINA))
        if not tipos:
            self.avisos.append("nenhum tipo de proposição reconhecido na página de pesquisa: o layout pode ser diferente")
        escolhidos = []
        for t in tipos:
            grupo = grupo_do_tipo(t["rotulo"])
            if self.tipos_pedidos:
                if slug(t["rotulo"]) in self.tipos_pedidos and grupo:
                    escolhidos.append((t, grupo))
                else:
                    self.parcial_por_tipos = True
            elif grupo in GRUPOS_PADRAO:
                escolhidos.append((t, grupo))
            else:
                self.parcial_por_tipos = True
        self.avisos.append("tipos coletados: " + ", ".join(t["rotulo"] for t, _ in escolhidos))
        self.r_proposicoes, vistos = [], set()
        for ano in self.anos:
            for t, grupo in escolhidos:
                if self.atingiu:
                    break
                self.tipo(t, grupo, ano, vistos)
        self.avisos.append("data de protocolo e votos: a lista da busca não publica; ficam vazios")

    def tipo(self, t, grupo, ano, vistos):
        pagina, ultima = 1, 1
        while pagina <= ultima:
            html = self.c.get(self.base + BUSCA, campos_busca(t["id"], ano, pagina))
            itens = parse_lista(html)
            if pagina == 1:
                if not itens:
                    return
                if not parse_total(html):
                    self.avisos.append(f"total de itens não reconhecido ({t['rotulo']} {ano}): só a primeira página foi lida")
                    self.parcial_por_tipos = True
                ultima = math.ceil(parse_total(html) / len(itens))
            if not itens or all(i["id"] in vistos for i in itens):
                return
            for i in itens:
                if i["id"] in vistos:
                    continue
                if len(self.r_proposicoes) >= self.limite:
                    self.atingiu = True
                    return
                vistos.add(i["id"])
                self.r_proposicoes.append(self.proposicao(t, grupo, i))
            pagina += 1

    def proposicao(self, t, grupo, i):
        autores = self.autores(i["autoria"])
        executivo = any(a["categoria"] == "executivo" for a in autores)
        return {"id": i["id"], "grupo": grupo, "subtipo": slug(t["rotulo"]), "subtipo_rotulo": t["rotulo"], "titulo": i["titulo"],
                "numero": i["numero"], "ano_listagem": i["ano"], "data_protocolo": None, "situacao": i["situacao"],
                "autores": autores, "ementa": i["ementa"], "url": self.base + PAGINA, "origem": "Executivo" if executivo else "Legislativo"}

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
    ap = argparse.ArgumentParser(description="Coletor para a Câmara Municipal de Belo Horizonte")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=100, help="máximo de proposições (padrão 100)")
    ap.add_argument("--tipos", nargs="+", help="só estes tipos, pelo nome em minúsculas e hifens (ex.: projeto-de-lei requerimento)")
    ap.add_argument("--pausa", type=float, default=5.0, help="segundos entre requisições (padrão 5; o robots.txt pede 10)")
    ap.add_argument("--max-requisicoes", type=int, default=3000)
    ap.add_argument("--somente-cache", action="store_true", help="não acessa a rede; falha se faltar resposta no cache")
    a = ap.parse_args(argv)
    cfg = carregar_config(a.config)
    anos = a.anos or cfg["anos"]
    if not set(anos) <= set(cfg["anos"]):
        sys.exit("--anos deve estar contido em anos do config")
    raiz = os.path.dirname(os.path.abspath(a.config))
    cli = ClienteCMBH(cfg["camara"]["url_base"], os.path.join(raiz, "dados", "bruto"), pausa=a.pausa,
                      max_requisicoes=a.max_requisicoes, somente_cache=a.somente_cache)
    col = Coleta(cli, cfg, anos, a.limite, a.tipos)
    try:
        saida = col.tratar()
    except (ColetaErro, urllib.error.URLError) as e:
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
