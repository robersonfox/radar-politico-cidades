#!/usr/bin/env python3
"""Coletor para portais de câmara com exportação pública por GET (JSON de proposições, CSV de sessões). Só biblioteca padrão.

Uso: python3 coletor/exportacao_json.py --config <caminho do cidade.config.json> [--anos 2026] [--limite 200]
Lê `camara.url_base`, `anos` e `data_coleta` do config e grava, relativo à pasta do config,
`dados/bruto/` (cache das respostas) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Coleta educada: uma requisição por vez, pausa mínima entre requisições, cache em disco.
"""
import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import USER_AGENT  # noqa: E402

PAGINAS = ("projetos-de-lei", "projetos-de-lei-complementar", "projetos-de-decreto-legislativo", "projetos-de-resolucao",
           "projetos-de-emenda-a-lei-organica", "projetos-de-lei-do-executivo", "projetos-de-lei-complementar-do-executivo",
           "leis-municipais", "decretos", "resolucoes", "emendas-a-lei-organica")


class ColetaErro(Exception):
    pass


def norm(texto):
    s = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in s if not unicodedata.combining(c)).upper().strip()


def slug(texto):
    s = re.sub(r"[^a-z0-9]+", "-", norm(texto).lower()).strip("-")
    return s or "sem-nome"


class Cliente:
    def __init__(self, base, pasta_bruto, pausa=2.0, max_requisicoes=100, abrir=None, dormir=time.sleep):
        self.base = base.rstrip("/")
        self.pasta = pasta_bruto
        self.pausa = max(pausa, 2.0)
        self.max = max_requisicoes
        self.abrir = abrir or self._abrir
        self.dormir = dormir
        self.requisicoes = 0
        self.do_cache = 0
        self._ultima = None
        os.makedirs(pasta_bruto, exist_ok=True)

    @staticmethod
    def _abrir(url):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=60) as r:
            dados = r.read()
        try:
            return dados.decode("utf-8-sig")
        except UnicodeDecodeError:
            return dados.decode("latin-1")

    def _arquivo(self, path, consulta):
        h = hashlib.sha1(f"{path}?{consulta}".encode()).hexdigest()[:10]
        return os.path.join(self.pasta, f"{slug(path)}__{h}.txt")

    def get(self, path, params=None, valido=None):
        consulta = urllib.parse.urlencode(sorted((params or {}).items()))
        arq = self._arquivo(path, consulta)
        if os.path.isfile(arq):
            self.do_cache += 1
            with open(arq, encoding="utf-8") as f:
                return f.read()
        if self.requisicoes >= self.max:
            raise ColetaErro(f"limite de {self.max} requisições atingido; aumente --max-requisicoes ou reduza o escopo")
        url = self.base + "/" + path.strip("/") + ("?" + consulta if consulta else "")
        if self._ultima is not None:
            falta = self.pausa - (time.monotonic() - self._ultima)
            if falta > 0:
                self.dormir(falta)
        self.requisicoes += 1
        try:
            corpo = self.abrir(url)
        except urllib.error.HTTPError as e:
            raise ColetaErro(f"HTTP {e.code} em {path}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ColetaErro(f"falha de rede em {path}: {e}")
        finally:
            self._ultima = time.monotonic()
        if valido is not None and not valido(corpo):
            raise ColetaErro(f"resposta inesperada em {path}")
        with open(arq, "w", encoding="utf-8") as f:
            f.write(corpo)
        return corpo


def lista_json(corpo):
    try:
        return isinstance(json.loads(corpo), list)
    except ValueError:
        return False


def csv_de_sessoes(corpo):
    cabecalho = norm(corpo.split("\n", 1)[0])
    return ";" in cabecalho and "DATA" in cabecalho and "TIPO" in cabecalho


def inteiro(v):
    return int(v) if isinstance(v, str) and v.strip().isdigit() else (v if isinstance(v, int) and not isinstance(v, bool) else None)


def grupo_do_tipo(tipo):
    n = norm(tipo)
    if n.startswith("INDICACAO"):
        return "indicacao"
    if n.startswith("MOCAO"):
        return "mocao"
    if n.startswith(("PROJETO", "PROPOSTA DE EMENDA")):
        return "projeto"
    if n.startswith(("LEI", "DECRETO", "RESOLUCAO", "EMENDA")):
        return "norma"
    return "outro"


def data_iso(texto):
    t = (texto or "").strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return m.group(0)
    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})", t)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def caminho(url):
    p = urllib.parse.urlsplit(url or "")
    return (p.path + ("?" + p.query if p.query else "")) if p.path else None


def extrair_vereadores(pagina):
    """Cartões da lista de vereadores: (slug, nome parlamentar, partido, nome completo normalizado)."""
    saida = []
    cartoes = re.split(r'(?=<a\s[^>]*class="[^"]*vereador-card)', pagina)[1:]
    for c in cartoes:
        link = re.search(r'href="[^"]*?/vereador/([^"/?#]+)"', c)
        nome = re.search(r"<h3[^>]*>(.*?)</h3>\s*<span[^>]*>(.*?)</span>", c, re.S)
        if not link or not nome:
            continue
        parlamentar = html.unescape(re.sub(r"<[^>]+>", "", nome.group(1))).strip()
        partido = html.unescape(re.sub(r"<[^>]+>", "", nome.group(2))).strip()
        completo = re.search(r'data-name="([^"]*)"', c)
        chave = norm(html.unescape(completo.group(1))) if completo else ""
        prefixo = norm(parlamentar)
        if chave.startswith(prefixo + " "):
            chave = chave[len(prefixo) + 1:]
        saida.append((link.group(1), parlamentar, partido, chave))
    return saida


def categoria_do_autor(texto):
    n = norm(texto)
    if "EXECUTIVO" in n or "PREFEIT" in n:
        return "executivo"
    if "MESA DIRETORA" in n:
        return "mesa_diretora"
    if "COMISSAO" in n:
        return "comissao"
    if re.match(r"^VER\b", n):
        return "vereador"
    return "outro"


def nome_do_autor(texto):
    s = re.sub(r"^\s*Ver\.?[ªº]?\s+", "", texto or "", flags=re.I)
    return norm(re.sub(r"\s*\([^)]*\)\s*$", "", s))


def classificar_sessao(tipo):
    n = norm(tipo)
    if n.startswith("SESSAO"):
        return "plenaria"
    if n.startswith("REUNIAO"):
        return "comissao"
    return None


def tipo_da_sessao(tipo):
    return re.sub(r"^\s*Sess[ãa]o\s+", "", tipo or "", flags=re.I).strip()


def linhas_de_sessoes(corpo):
    leitor = csv.DictReader(io.StringIO(corpo), delimiter=";")
    return [{k.strip(): (v or "").strip() for k, v in linha.items() if k} for linha in leitor]


class Coleta:
    def __init__(self, cli, cfg, anos, limite=200, limite_sessoes=15, paginas=PAGINAS):
        self.c = cli
        self.cfg = cfg
        self.anos = anos
        self.limite = limite
        self.limite_sessoes = limite_sessoes
        self.paginas = paginas
        self.coleta = cfg["data_coleta"]
        self.avisos = []
        self.atingiu = set()
        self.falhas = False

    def tratar(self):
        self.vereadores()
        self.proposicoes()
        self.sessoes()
        return {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": self.r_sessoes,
                "presencas": [], "pautas": [], "comissoes": [], "votos": []}

    def cobertura(self):
        amostra = not set(self.cfg["anos"]) <= set(self.anos) or bool(self.atingiu) or self.falhas
        return {"anos_coletados": sorted(self.anos), "amostra": amostra,
                "limites": {"materias": self.limite, "sessoes": self.limite_sessoes}}

    def falha(self, e):
        self.falhas = True
        self.avisos.append(f"ponto não coletado: {e}")

    def vereadores(self):
        cartoes = extrair_vereadores(self.c.get("/vereadores"))
        if not cartoes:
            raise ColetaErro("nenhum vereador reconhecido em /vereadores")
        self.r_vereadores = []
        self.por_nome = {}
        for slug_v, parlamentar, partido, completo in cartoes:
            vid = f"vereador-{slug_v}"
            self.r_vereadores.append({"id": vid, "nome_parlamentar": parlamentar, "partido": partido, "url": f"/vereador/{slug_v}"})
            for chave in (completo, norm(parlamentar)):
                if chave:
                    self.por_nome.setdefault(chave, vid)
        nomes = [v["nome_parlamentar"] for v in self.r_vereadores]
        if len(set(nomes)) != len(nomes):
            self.avisos.append("nomes parlamentares repetidos na lista de vereadores")

    def autores_da(self, proponente):
        if not proponente:
            return []
        cat = categoria_do_autor(proponente)
        vid = self.por_nome.get(nome_do_autor(proponente)) if cat == "vereador" else None
        if cat == "vereador" and vid is None:
            cat = "outro"
        return [{"original": proponente, "categoria": cat, "vereador_id": vid}]

    def proposicoes(self):
        self.r_proposicoes = []
        ids = set()
        sem_origem = 0
        restantes = len(self.paginas)
        for pagina in self.paginas:
            falta = self.limite - len(self.r_proposicoes)
            if falta <= 0:
                self.atingiu.add("materias")
                break
            cota = -(-falta // restantes)
            restantes -= 1
            itens = []
            for ano in self.anos:
                try:
                    corpo = self.c.get(f"/legislacao/{pagina}/exportar", {"ano": ano, "formato": "json"}, lista_json)
                except ColetaErro as e:
                    self.falha(e)
                    continue
                itens += [i for i in json.loads(corpo) if isinstance(i, dict)]
            if len(itens) > cota:
                self.atingiu.add("materias")
            for it in itens[:cota]:
                p = self.proposicao(pagina, it, ids)
                if p is None:
                    continue
                if norm(p["subtipo_rotulo"]).startswith("LEI") and not p["autores"] and p["origem"] == "Legislativo":
                    sem_origem += 1
                self.r_proposicoes.append(p)
        if sem_origem:
            self.avisos.append(f"{sem_origem} lei(s) sem autoria na exportação: origem registrada como Legislativo por falta de dado")

    def proposicao(self, pagina, it, ids):
        tipo = it.get("tipo") or ""
        ano = inteiro(it.get("ano"))
        numero = inteiro(it.get("numero"))
        if ano not in self.anos or not tipo:
            return None
        if it.get("id") is not None:
            pid = it["id"]
            url = f"/legislacao/norma/{pid}?fonte=api&pagina={pagina}"
        else:
            pid = f"{pagina}-{ano}-{numero}"
            url = "/legislacao/" + pagina + "?" + urllib.parse.urlencode({"ano": ano, "numero": numero})
        if pid in ids:
            n = 2
            while f"{pid}-{n}" in ids:
                n += 1
            pid = f"{pid}-{n}"
        ids.add(pid)
        autores = self.autores_da(it.get("proponente"))
        executivo = "EXECUTIVO" in norm(tipo) or any(a["categoria"] == "executivo" for a in autores)
        return {"id": pid, "grupo": grupo_do_tipo(tipo), "subtipo": slug(tipo), "subtipo_rotulo": tipo, "titulo": f"{tipo} {numero}/{ano}",
                "numero": numero, "ano_listagem": ano, "data_protocolo": data_iso(it.get("data_publicacao")),
                "situacao": it.get("status") or "", "autores": autores, "ementa": it.get("ementa") or "", "url": url,
                "origem": "Executivo" if executivo else "Legislativo"}

    def sessoes(self):
        plenarias = []
        descartadas = 0
        hoje = date.fromisoformat(self.coleta)
        for ano in sorted(self.anos, reverse=True):
            ultimo = hoje.month if ano == hoje.year else 12
            for mes in range(ultimo, 0, -1):
                if len(plenarias) > self.limite_sessoes:
                    break
                try:
                    corpo = self.c.get("/legislativo/sessoes/exportar", {"ano": ano, "mes": mes, "formato": "csv"}, csv_de_sessoes)
                    linhas = linhas_de_sessoes(corpo)
                except (ColetaErro, csv.Error) as e:
                    self.falha(e)
                    continue
                if len(linhas) >= 100:
                    self.avisos.append(f"{mes:02d}/{ano}: a exportação pode estar truncada em 100 linhas")
                for linha in linhas:
                    categoria = classificar_sessao(linha.get("Tipo"))
                    data = data_iso(linha.get("Data"))
                    sid = re.search(r"/sessao/(\d+)", linha.get("Pauta", ""))
                    if categoria is None or not data or not sid or data > self.coleta:
                        descartadas += 1
                        continue
                    if categoria == "comissao":
                        descartadas += 1
                        continue
                    plenarias.append({"id": int(sid.group(1)), "url": caminho(linha["Pauta"]), "titulo": linha.get("Sessão", ""),
                                      "data": data, "hora": None, "tipo": tipo_da_sessao(linha.get("Tipo")), "categoria": "plenaria",
                                      "comissao": None, "futura_na_coleta": False, "video": linha.get("Transmissão") or None})
        plenarias.sort(key=lambda s: (s["data"], s["id"]))
        if len(plenarias) > self.limite_sessoes:
            self.atingiu.add("sessoes")
        self.r_sessoes = plenarias[-self.limite_sessoes:]
        if descartadas:
            self.avisos.append(f"{descartadas} linha(s) de sessões descartada(s): reuniões de comissão (sem composição publicada), audiências, "
                               "datas futuras ou linhas sem identificador")
        self.avisos.append("presenças, pautas, votos e comissões: a exportação não traz esses dados; arquivos gravados vazios")


def carregar_config(caminho_config):
    with open(caminho_config, encoding="utf-8") as f:
        cfg = json.load(f)
    url = (cfg.get("camara") or {}).get("url_base")
    if not isinstance(url, str) or not re.match(r"https?://[^/\s]+", url):
        raise ColetaErro("camara.url_base ausente ou inválido no config (ex.: https://camara.exemplo.invalid)")
    cfg["camara"]["url_base"] = url.strip().rstrip("/")
    date.fromisoformat(cfg["data_coleta"])
    return cfg


def gravar(pasta, saida):
    os.makedirs(pasta, exist_ok=True)
    for nome, linhas in saida.items():
        with open(os.path.join(pasta, nome + ".json"), "w", encoding="utf-8") as f:
            json.dump(linhas, f, ensure_ascii=False, indent=1)
            f.write("\n")


def principal(argv=None):
    ap = argparse.ArgumentParser(description="Coletor para portais com exportação pública em JSON e CSV")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de proposições, repartido entre as páginas (padrão 200)")
    ap.add_argument("--limite-sessoes", type=int, default=15, help="máximo de sessões plenárias mais recentes")
    ap.add_argument("--paginas", nargs="+", default=list(PAGINAS), help="páginas de /legislacao/ com exportação (padrão: lista da plataforma)")
    ap.add_argument("--max-requisicoes", type=int, default=100)
    a = ap.parse_args(argv)
    cfg = carregar_config(a.config)
    anos = a.anos or cfg["anos"]
    if not set(anos) <= set(cfg["anos"]):
        sys.exit("--anos deve estar contido em anos do config")
    raiz = os.path.dirname(os.path.abspath(a.config))
    cli = Cliente(cfg["camara"]["url_base"], os.path.join(raiz, "dados", "bruto"), max_requisicoes=a.max_requisicoes)
    col = Coleta(cli, cfg, anos, a.limite, a.limite_sessoes, tuple(a.paginas))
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
