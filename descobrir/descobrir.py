#!/usr/bin/env python3
"""Descobre o código IBGE, o site da câmara e a plataforma (SAPL, Sistema Legislativo, SPLEGIS, Câmara sem Papel, SAGL, Processo Legislativo Eletrônico da Ágape, Exportação JSON, Rails com votações em CSV, HTML paginado, Soluções Públicas ou SUAP) de uma cidade. Só biblioteca padrão.

Uso:
  python3 descobrir/descobrir.py "Nome da Cidade UF"
  python3 descobrir/descobrir.py "Nome/UF"
  python3 descobrir/descobrir.py "Nome/UF" --url https://site-da-camara.exemplo.invalid

Não grava nada: imprime um relatório e o trecho do cidade.config.json para a pessoa dona confirmar.
Uma requisição por vez, com pausa mínima de 2 segundos.
"""
import argparse
import difflib
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True
USER_AGENT = "radar-politico-cidades (pesquisa de dados publicos)"
IBGE_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"
PLATAFORMAS = {"SAPL": "sapl", "Sistema Legislativo": "sistema_legislativo", "SPLEGIS": "splegis", "Câmara sem Papel": "camara_sem_papel", "SAGL": "sagl", "Ágape SPL": "agape_spl", "Exportação JSON": "exportacao_json", "Rails com votações em CSV": "rails_votacoes", "HTML paginado": "html_paginado", "Soluções Públicas": "solucoes_publicas", "SUAP": "suap"}
PAUSA = 2.0
TIMEOUT = 8
LIMITE_CORPO = 600_000
UFS = {"AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE",
       "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"}


class DescobrirErro(Exception):
    pass


def sem_acento(texto):
    base = unicodedata.normalize("NFD", texto)
    return "".join(c for c in base if unicodedata.category(c) != "Mn")


def normalizar(texto):
    return re.sub(r"[^a-z0-9]+", " ", sem_acento(texto).lower()).strip()


def slug(nome):
    return re.sub(r"[^a-z0-9]", "", sem_acento(nome).lower())


def interpretar_entrada(texto):
    """Devolve (nome, uf) a partir de 'Nome/UF' ou 'Nome UF'."""
    texto = texto.strip()
    m = re.match(r"^(.+?)\s*[/,]\s*([A-Za-z]{2})$", texto) or re.match(r"^(.+?)\s+([A-Za-z]{2})$", texto)
    if not m:
        raise DescobrirErro('Informe a cidade como "Nome da Cidade UF" ou "Nome/UF" (UF com 2 letras).')
    nome, uf = m.group(1).strip(), m.group(2).upper()
    if uf not in UFS:
        raise DescobrirErro(f"UF inválida: {uf}.")
    return nome, uf


def decodificar(bruto, tipo):
    """Decodifica pelo charset do Content-Type ou do <meta>; sem declaração, UTF-8 e, se não for, latin-1."""
    m = re.search(r"(?i)charset=([\w.:-]+)", tipo) or re.search(rb'(?i)<meta[^>]+charset=["\']?([\w.:-]+)', bruto[:4096])
    if m:
        nome = m.group(1)
        try:
            return bruto.decode(nome.decode("ascii") if isinstance(nome, bytes) else nome, errors="replace")
        except LookupError:
            pass
    try:
        return bruto.decode("utf-8")
    except UnicodeDecodeError:
        return bruto.decode("latin-1")


class Cliente:
    """Faz uma requisição por vez, com pausa mínima entre elas."""

    def __init__(self, pausa=PAUSA, dormir=time.sleep, agora=time.monotonic):
        self.pausa, self.dormir, self.agora = pausa, dormir, agora
        self.ultima = None

    def buscar(self, url):
        """Devolve (status, url_final, corpo_texto, content_type). Levanta OSError em falha de rede."""
        if self.ultima is not None:
            falta = self.pausa - (self.agora() - self.ultima)
            if falta > 0:
                self.dormir(falta)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
        try:
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                    status, final, tipo = r.status, r.geturl(), r.headers.get("Content-Type", "")
                    bruto = r.read(LIMITE_CORPO)
            except urllib.error.HTTPError as e:
                status, final, tipo, bruto = e.code, url, "", b""
        finally:
            self.ultima = self.agora()
        return status, final, decodificar(bruto, tipo), tipo


def resolver_municipio(cliente, nome, uf):
    """Devolve {'codigo', 'nome'} ou levanta DescobrirErro listando opções."""
    try:
        status, _, corpo, _ = cliente.buscar(IBGE_URL.format(uf=uf))
    except OSError:
        raise DescobrirErro("Não foi possível acessar a API do IBGE. Tente de novo mais tarde.")
    if status != 200:
        raise DescobrirErro(f"A API do IBGE respondeu {status}.")
    try:
        municipios = json.loads(corpo)
    except ValueError:
        raise DescobrirErro("Resposta inesperada da API do IBGE.")
    if not isinstance(municipios, list):
        raise DescobrirErro("Resposta inesperada da API do IBGE.")
    alvo = normalizar(nome)
    exatos = [m for m in municipios if normalizar(m["nome"]) == alvo]
    if len(exatos) == 1:
        return {"codigo": str(exatos[0]["id"]), "nome": exatos[0]["nome"]}
    if len(exatos) > 1:
        opcoes = [f'{m["nome"]}/{uf} ({m["id"]})' for m in exatos]
        raise DescobrirErro("Nome ambíguo. Opções: " + "; ".join(opcoes))
    por_nome = {normalizar(m["nome"]): m for m in municipios}
    parecidos = difflib.get_close_matches(alvo, list(por_nome), n=5, cutoff=0.75)
    parecidos += [n for n in por_nome if alvo in n and n not in parecidos][:5]
    if parecidos:
        opcoes = [f'{por_nome[n]["nome"]}/{uf} ({por_nome[n]["id"]})' for n in parecidos[:5]]
        raise DescobrirErro(f'Não há município "{nome}" em {uf}. Nomes parecidos: ' + "; ".join(opcoes)
                            + ". Confirme o nome e rode de novo.")
    raise DescobrirErro(f'Município "{nome}" não encontrado em {uf}.')


def gerar_candidatos(nome, uf):
    s, u = slug(nome), uf.lower()
    bases = [f"{s}.{u}.leg.br", f"camara{s}.{u}.gov.br", f"{s}.cam.{u}.gov.br",
             f"camaramunicipal{s}.{u}.gov.br", f"sapl.{s}.{u}.leg.br"]
    hosts = [bases[0], f"www.{bases[0]}"] + bases[1:]
    return [f"https://{h}/" for h in hosts]


def titulo(html):
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def texto_visivel(html):
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    return re.sub(r"\s+", " ", re.sub(r"(?s)<[^>]+>", " ", html))


def verificar_site(html, nome_municipio):
    """O título ou o texto deve conter 'Câmara Municipal' e o nome do município."""
    t = normalizar(titulo(html) + " " + texto_visivel(html))
    return "camara municipal" in t and normalizar(nome_municipio) in t


def sinais(html, url):
    achados = []
    for m in re.finditer(r'(?i)<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)', html):
        achados.append(f"generator: {m.group(1)}")
    for rotulo, padrao in (("WordPress", r"wp-content|wp-includes"), ("Joomla", r"/components/com_|Joomla"),
                           ("Drupal", r"Drupal"), ("ASP.NET", r"__VIEWSTATE"), ("SAPL", r"sapl")):
        if re.search(padrao, html, re.I):
            achados.append(f"menção a {rotulo}")
    achados.append("host: " + urllib.parse.urlparse(url).netloc)
    return achados


def origem(url):
    p = urllib.parse.urlparse(url)
    netloc = p.netloc
    if (p.scheme, p.port) in (("https", 443), ("http", 80)):
        netloc = netloc.rsplit(":", 1)[0]
    return f"{p.scheme}://{netloc}"


def candidatos_sapl(html, url_site):
    achados = []
    for href in re.findall(r'(?i)href=["\']([^"\']+)', html):
        try:
            absoluto = urllib.parse.urljoin(url_site, href)
            p = urllib.parse.urlparse(absoluto)
        except ValueError:
            continue
        if p.scheme in ("http", "https") and p.netloc.lower().startswith("sapl."):
            achados.append(origem(absoluto))
    achados.append(origem(url_site))
    unicos = []
    for a in achados:
        if a not in unicos:
            unicos.append(a)
    return unicos[:3]


def api_sapl_responde(cliente, base):
    """True se `<base>/api/parlamentares/legislatura/` devolve JSON de lista paginada ou lista."""
    try:
        status, _, corpo, _ = cliente.buscar(base.rstrip("/") + "/api/parlamentares/legislatura/?format=json")
    except OSError:
        return False
    if status != 200:
        return False
    try:
        dados = json.loads(corpo)
    except ValueError:
        return False
    return isinstance(dados, list) or (isinstance(dados, dict) and "results" in dados)


def usa_sistema_legislativo(html):
    """True se links ou imagens da página apontam para o domínio da plataforma Sistema Legislativo."""
    return bool(re.search(r'(?i)(?:href|src)=["\'][^"\']*sistemalegislativo\.com\.br', html))


def usa_agape_spl(html):
    """True se a página traz o crédito da Ágape Consultoria ou links das consultas do Processo Legislativo Eletrônico."""
    return bool(re.search(r'(?i)(?:href|src)=["\'][^"\']*(?:agapeconsultoria\.com\.br|consulta-(?:producao|tipo)\.aspx)', html))


def usa_splegis(html):
    """True se links, imagens ou quadros da página apontam para um host da plataforma SPLEGIS."""
    return bool(re.search(r'(?i)(?:href|src)=["\'](?:https?:)?//[^/"\']*splegis[^/"\']*', html))


def endereco_camara_sem_papel(html):
    """Origem do host `*camarasempapel.*` citado em links ou imagens da página, ou None."""
    m = re.search(r'(?i)(?:href|src)=["\'](https?://[^"\'/\s]*camarasempapel\.[^"\'/\s]+)', html)
    return origem(m.group(1)) if m else None


def candidatos_sagl(html, url_site):
    achados = []
    for href in re.findall(r'(?i)href=["\']([^"\']+)', html):
        try:
            absoluto = urllib.parse.urljoin(url_site, href)
            p = urllib.parse.urlparse(absoluto)
        except ValueError:
            continue
        if p.scheme in ("http", "https") and p.netloc.lower().startswith(("e-processo.", "sagl.")):
            achados.append(origem(absoluto))
    if re.search(r"sagl-(?:header|footer)-root", html):
        achados.append(origem(url_site))
    unicos = []
    for a in achados:
        if a not in unicos:
            unicos.append(a)
    return unicos[:3]


def api_sagl_responde(cliente, base):
    """True se `<base>/@@vereadores?op=init` devolve JSON com o campo `grupos`."""
    try:
        status, _, corpo, _ = cliente.buscar(base.rstrip("/") + "/@@vereadores?op=init")
    except OSError:
        return False
    if status != 200:
        return False
    try:
        dados = json.loads(corpo)
    except ValueError:
        return False
    return isinstance(dados, dict) and isinstance(dados.get("grupos"), dict)


def usa_exportacao_json(html):
    """True se a página liga as listas de projetos de lei e de sessões no padrão dos portais com exportação pública."""
    return bool(re.search(r'(?i)href=["\'][^"\']*/legislacao/projetos-de-lei["\'/?]', html)
                and re.search(r'(?i)href=["\'][^"\']*/legislativo/sessoes/pautas["\'/?]', html))


def usa_rails_votacoes(html):
    """True se a página liga as sessões plenárias (/sessoes_plenarias) e um subdomínio votacoes.* de votos nominais."""
    return bool(re.search(r'(?i)href=["\'](?:https?://[^/"\']+)?/sessoes_plenarias', html)
                and re.search(r'(?i)href=["\']https?://votacoes\.', html))


def usa_html_paginado(html):
    """True se o menu da página traz os endereços padrão do portal HTML paginado (projetos-leix e sessoesx)."""
    return all(re.search(r'(?i)href=["\'][^"\']*/' + caminho + r'["\'/?#]', html) for caminho in ("projetos-leix", "sessoesx"))


def usa_solucoes_publicas(html):
    """True se um link da página aponta para o domínio da plataforma Soluções Públicas (rodapé do site)."""
    return bool(re.search(r'(?i)href=["\'](?:https?:)?//(?:www\.)?solucoespublicas\.com', html))


def endereco_suap(html, url_site):
    """Endereço do SUAP quando a página liga à consulta pública de processos (`/camara/consulta_publica/`); senão None."""
    m = re.search(r'(?i)href=["\'](https?://[^"\'/\s]+)/camara/consulta_publica/', html)
    if m:
        return m.group(1)
    if re.search(r'(?i)href=["\']/camara/consulta_publica/', html):
        return origem(url_site)
    return None


def identificar_plataforma(cliente, html, url_site):
    for base in candidatos_sapl(html, url_site):
        if api_sapl_responde(cliente, base):
            return {"plataforma": "SAPL", "sapl_url": base, "sagl_url": None, "sinais": []}
    if usa_sistema_legislativo(html):
        return {"plataforma": "Sistema Legislativo", "sapl_url": None, "sagl_url": None, "sinais": []}
    if usa_splegis(html):
        return {"plataforma": "SPLEGIS", "sapl_url": None, "sagl_url": None, "sinais": []}
    csp = endereco_camara_sem_papel(html)
    if csp:
        return {"plataforma": "Câmara sem Papel", "sapl_url": None, "sagl_url": None, "camara_sem_papel_url": csp, "sinais": []}
    for base in candidatos_sagl(html, url_site):
        if api_sagl_responde(cliente, base):
            return {"plataforma": "SAGL", "sapl_url": None, "sagl_url": base, "sinais": []}
    if usa_agape_spl(html):
        return {"plataforma": "Ágape SPL", "sapl_url": None, "sagl_url": None, "sinais": []}
    if usa_exportacao_json(html):
        return {"plataforma": "Exportação JSON", "sapl_url": None, "sagl_url": None, "sinais": []}
    if usa_rails_votacoes(html):
        return {"plataforma": "Rails com votações em CSV", "sapl_url": None, "sagl_url": None, "sinais": []}
    if usa_html_paginado(html):
        return {"plataforma": "HTML paginado", "sapl_url": None, "sagl_url": None, "sinais": []}
    if usa_solucoes_publicas(html):
        return {"plataforma": "Soluções Públicas", "sapl_url": None, "sagl_url": None, "sinais": []}
    suap = endereco_suap(html, url_site)
    if suap:
        return {"plataforma": "SUAP", "sapl_url": None, "sagl_url": None, "suap_url": suap, "sinais": []}
    return {"plataforma": "desconhecida", "sapl_url": None, "sagl_url": None, "sinais": sinais(html, url_site)}


def examinar(cliente, url, nome_municipio):
    """Busca a URL e devolve dict do site se for a câmara do município; senão None."""
    try:
        status, final, html, _ = cliente.buscar(url)
    except OSError:
        return None
    if status != 200 or not verificar_site(html, nome_municipio):
        return None
    site = {"url": final, "titulo": titulo(html)}
    site.update(identificar_plataforma(cliente, html, final))
    return site


def descobrir(cliente, entrada, url=None):
    nome, uf = interpretar_entrada(entrada)
    municipio = resolver_municipio(cliente, nome, uf)
    sites, vistos = [], set()
    if url and "://" not in url:
        url = "https://" + url
    urls = [url] if url else gerar_candidatos(municipio["nome"], uf)
    for candidato in urls:
        site = examinar(cliente, candidato, municipio["nome"])
        if site and urllib.parse.urlparse(site["url"]).netloc not in vistos:
            vistos.add(urllib.parse.urlparse(site["url"]).netloc)
            sites.append(site)
    return {"municipio": municipio, "uf": uf, "sites": sites, "testados": urls}


def bloco_config(resultado, site):
    camara = {"url_base": site["sagl_url"] or origem(site["url"])}
    if site["sapl_url"]:
        camara["sapl_url"] = site["sapl_url"]
    if site.get("camara_sem_papel_url"):
        camara["camara_sem_papel_url"] = site["camara_sem_papel_url"]
    if site.get("suap_url"):
        camara["suap_url"] = site["suap_url"]
    if site["plataforma"] in PLATAFORMAS:
        camara["plataforma"] = PLATAFORMAS[site["plataforma"]]
    return {"cidade": {"nome": resultado["municipio"]["nome"], "uf": resultado["uf"]}, "camara": camara}


def relatorio(resultado):
    m, linhas = resultado["municipio"], []
    linhas.append(f'Município: {m["nome"]}/{resultado["uf"]}  |  código IBGE: {m["codigo"]}')
    if not resultado["sites"]:
        linhas += ["", f'Nenhum endereço servido entre os {len(resultado["testados"])} testados.',
                   "Informe a URL oficial da câmara e rode de novo com --url <endereço>.",
                   "(O agente de IA também pode procurar o site na web e passar a URL em --url.)"]
        return "\n".join(linhas)
    linhas.append("Sites encontrados:")
    for s in resultado["sites"]:
        linhas.append(f'  - {s["url"]}  [{s["titulo"]}]')
        if s["plataforma"] == "SAPL":
            linhas.append(f'    plataforma: SAPL  |  API: {s["sapl_url"]}/api/')
        elif s["plataforma"] == "Sistema Legislativo":
            linhas.append("    plataforma: Sistema Legislativo")
        elif s["plataforma"] == "SPLEGIS":
            linhas.append("    plataforma: SPLEGIS")
        elif s["plataforma"] == "Câmara sem Papel":
            linhas.append(f'    plataforma: Câmara sem Papel  |  API: {s["camara_sem_papel_url"]}/api/')
        elif s["plataforma"] == "SAGL":
            linhas.append(f'    plataforma: SAGL  |  API: {s["sagl_url"]}/@@vereadores')
        elif s["plataforma"] == "Ágape SPL":
            linhas.append("    plataforma: Ágape SPL")
        elif s["plataforma"] == "Exportação JSON":
            linhas.append("    plataforma: Exportação JSON")
        elif s["plataforma"] == "Rails com votações em CSV":
            linhas.append("    plataforma: Rails com votações em CSV")
        elif s["plataforma"] == "HTML paginado":
            linhas.append("    plataforma: HTML paginado")
        elif s["plataforma"] == "Soluções Públicas":
            linhas.append("    plataforma: Soluções Públicas")
        elif s["plataforma"] == "SUAP":
            linhas.append(f'    plataforma: SUAP  |  consulta pública: {s["suap_url"]}/camara/consulta_publica/')
        else:
            linhas.append("    plataforma: desconhecida  |  sinais: " + "; ".join(s["sinais"]))
    escolhido = next((s for s in resultado["sites"] if s["plataforma"] in PLATAFORMAS), resultado["sites"][0])
    linhas += ["", "Campos para cidade.config.json (nada foi gravado):",
               json.dumps(bloco_config(resultado, escolhido), ensure_ascii=False, indent=2), "",
               "CONFIRME com a pessoa responsável se este é o site oficial da câmara antes de seguir."]
    if escolhido["plataforma"] not in PLATAFORMAS:
        linhas.append("Plataforma sem conector pronto: veja o AGENTS.md (passo 4).")
    return "\n".join(linhas)


def principal(argv=None, cliente=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cidade", help='"Nome da Cidade UF" ou "Nome/UF"')
    ap.add_argument("--url", help="URL da câmara já conhecida: pula a geração de candidatos e só verifica/identifica")
    args = ap.parse_args(argv)
    try:
        resultado = descobrir(cliente or Cliente(), args.cidade, args.url)
    except DescobrirErro as e:
        print(f"ERRO: {e}", file=sys.stderr)
        return 1
    print(relatorio(resultado))
    return 0 if resultado["sites"] else 2


if __name__ == "__main__":
    sys.exit(principal())
