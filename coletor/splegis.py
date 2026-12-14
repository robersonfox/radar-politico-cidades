#!/usr/bin/env python3
"""Coletor para câmaras que usam o SPLEGIS (web service ASMX com métodos *JSON e arquivos XML estáticos). Só biblioteca padrão.

Uso: python3 coletor/splegis.py --config <caminho do cidade.config.json> [--anos 2026] [--limite 200]
Lê `camara.splegis_ws_url`, `camara.splegis_dados_url` (opcional), `anos` e `data_coleta` do config e grava, relativo à pasta do config,
`dados/bruto/` (cache das respostas) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Coleta educada: uma requisição por vez, pausa mínima entre requisições, cache em disco.
"""
import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import USER_AGENT  # noqa: E402


class ColetaErro(Exception):
    pass


def norm(texto):
    s = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in s if not unicodedata.combining(c)).upper().strip()


def slug(texto):
    s = re.sub(r"[^a-z0-9]+", "-", norm(texto).lower()).strip("-")
    return s or "sem-nome"


def espacos(texto):
    return re.sub(r"\s+", " ", html.unescape(texto or "")).strip()


class Cliente:
    def __init__(self, pasta_bruto, pausa=2.0, max_requisicoes=300, abrir=None, dormir=time.sleep, somente_cache=False):
        self.pasta = pasta_bruto
        self.pausa = max(pausa, 2.0)
        self.max = max_requisicoes
        self.abrir = abrir or self._abrir
        self.dormir = dormir
        self.somente_cache = somente_cache
        self.requisicoes = 0
        self.do_cache = 0
        self._ultima = None
        self.ausentes = set()
        os.makedirs(pasta_bruto, exist_ok=True)

    @staticmethod
    def _abrir(url):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, application/xml, text/html"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dados = r.read()
        try:
            return dados.decode("utf-8-sig")
        except UnicodeDecodeError:
            return dados.decode("latin-1")

    def _arquivo(self, url):
        return os.path.join(self.pasta, hashlib.sha1(url.encode()).hexdigest()[:16])

    def get(self, url, aceitar_ausente=False):
        arq = self._arquivo(url)
        if arq in self.ausentes or (self.somente_cache and os.path.isfile(arq + ".ausente")):
            self.do_cache += 1
            return None
        if os.path.isfile(arq):
            self.do_cache += 1
            with open(arq, encoding="utf-8") as f:
                return f.read()
        if self.somente_cache:
            raise ColetaErro(f"página fora do cache (--somente-cache): {url}")
        if self.requisicoes >= self.max:
            raise ColetaErro(f"limite de {self.max} requisições atingido; aumente --max-requisicoes ou reduza o escopo")
        if self._ultima is not None:
            falta = self.pausa - (time.monotonic() - self._ultima)
            if falta > 0:
                self.dormir(falta)
        self.requisicoes += 1
        try:
            corpo = self.abrir(url)
        except urllib.error.HTTPError as e:
            if aceitar_ausente and e.code in (404, 410):
                self.ausentes.add(arq)
                open(arq + ".ausente", "w").close()
                return None
            raise ColetaErro(f"HTTP {e.code} em {url}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ColetaErro(f"falha de rede em {url}: {e}")
        finally:
            self._ultima = time.monotonic()
        with open(arq, "w", encoding="utf-8") as f:
            f.write(corpo)
        return corpo

    def get_json(self, url):
        try:
            return json.loads(self.get(url))
        except ValueError:
            raise ColetaErro(f"resposta que não é JSON em {url}")


def data_iso(texto):
    return texto[:10] if texto else None


def data_br_para_iso(texto):
    m = re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*", texto or "")
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else None


def data_iso_para_arquivo(iso):
    a, m, d = iso.split("-")
    return f"{d}_{m}_{a}"


def datas_do_calendario(pagina):
    m = re.search(r"calendarEvents\s*=\s*\[([^\]]*)\]", pagina or "")
    if not m:
        return []
    datas = {data_br_para_iso(x) for x in re.findall(r'"([^"]+)"', m.group(1))}
    return sorted(d for d in datas if d)


def parse_votacoes(xml):
    """Lista de sessões do arquivo de votações de um dia: [{nome, data, votacoes: [...]}]."""
    raiz = ET.fromstring(xml.encode("utf-8"))
    saida = []
    for s in raiz.findall("Sessao"):
        votacoes = []
        for v in s.findall("Votacao"):
            votacoes.append({
                "id": v.get("VotacaoID"), "tipo": v.get("TipoVotacao"), "materia": espacos(v.get("Materia")),
                "ementa": espacos(v.get("Ementa")), "resultado": espacos(v.get("Resultado")) or None,
                "votos": [{"nome": e.get("Nome"), "id": e.get("IDParlamentar"), "voto": e.get("Voto")} for e in v.findall("Vereador")]})
        saida.append({"nome": s.get("Nome"), "data": data_br_para_iso(s.get("Data")), "votacoes": votacoes})
    return saida


def situacao_da_presenca(texto):
    limpo = espacos(re.sub(r"<sup>.*?</sup>|<[^>]+>", "", texto or ""))
    return limpo or "Sem registro de presença"


def parse_presencas(xml):
    """Lista de vereadores do arquivo de presenças de um dia: [{nome, id, sessoes: {nome da sessão: situação}}]."""
    raiz = ET.fromstring(xml.encode("utf-8"))
    return [{"nome": v.get("Nome"), "id": v.get("IDParlamentar"),
             "sessoes": {s.get("Nome"): situacao_da_presenca(s.get("Presenca")) for s in v.findall("Sessao")}}
            for v in raiz.findall("Vereador")]


def parse_materia(texto):
    """Separa 'PL 806 /2026 , DO EXECUTIVO' em (tipo, número, ano, autoria)."""
    m = re.match(r"^\s*([A-Za-z][\w.\-]*)\s+(\d+)\s*/\s*(\d{4})\s*(?:,\s*(?:do|da|dos|das)\s+(.*))?$", texto or "", re.I | re.S)
    if not m:
        return None, None, None, ""
    return m.group(1).upper(), int(m.group(2)), int(m.group(3)), espacos(m.group(4))


def tipo_da_sessao(nome):
    n = norm(nome)
    if "EXTRAORDINARIA" in n:
        return "Extraordinária"
    if "ORDINARIA" in n:
        return "Ordinária"
    if "SOLENE" in n:
        return "Solene"
    return "Sessão"


def grupo_do_tipo(nome):
    n = norm(nome)
    if n.startswith("INDICACAO"):
        return "indicacao"
    if n.startswith("MOCAO"):
        return "mocao"
    for prefixo in ("PROJETO", "PLANO PLURIANUAL", "LEI ORCAMENTARIA"):
        if n.startswith(prefixo):
            return "projeto"
    return None


def categoria_do_promovente(tipo):
    n = norm(tipo)
    if n == "VEREADOR":
        return "vereador"
    if n == "EXECUTIVO":
        return "executivo"
    if n.startswith("MESA"):
        return "mesa_diretora"
    if n.startswith("COMISSAO"):
        return "comissao"
    return "outro"


def categoria_da_autoria(nome):
    n = norm(nome)
    if "EXECUTIVO" in n or "PREFEIT" in n:
        return "executivo"
    if n.startswith("MESA"):
        return "mesa_diretora"
    if n.startswith("COMISSAO"):
        return "comissao"
    return None


class Coleta:
    def __init__(self, cli, cfg, anos, limite=200, limite_sessoes=15):
        self.c = cli
        self.cfg = cfg
        self.anos = anos
        self.limite = limite
        self.limite_sessoes = limite_sessoes
        self.coleta = cfg["data_coleta"]
        camara = cfg["camara"]
        self.ws = camara["splegis_ws_url"].rstrip("/")
        self.dados = (camara.get("splegis_dados_url") or "").rstrip("/")
        self.url_pagina = camara.get("url_documentos") or camara["url_base"]
        self.url_vereadores = camara.get("url_vereadores") or camara["url_base"]
        self.avisos = []
        self.atingiu = set()

    def metodo(self, nome, **params):
        consulta = urllib.parse.urlencode(params)
        return f"{self.ws}/{nome}" + ("?" + consulta if consulta else "")

    def tratar(self):
        c = self.c
        self.vereadores_json = c.get_json(self.metodo("VereadoresCMSPJSON"))
        self.comissoes_json = {x["chave"]: x for x in c.get_json(self.metodo("ComissoesCMSPJSON"))}
        self.promoventes = {x["chave"]: x for x in c.get_json(self.metodo("PromoventesCMSPJSON"))}
        self.categorias_por_nome = {}
        for x in self.promoventes.values():
            cat = categoria_do_promovente((x.get("tipo") or {}).get("nome", ""))
            self.categorias_por_nome.setdefault(norm(x["nome"]), set()).add(cat)
        self.tipos = {t["sigla"]: t["nome"] for t in c.get_json(self.metodo("TiposDeMateriaJSON"))}
        self.projetos = {}
        for ano in self.anos:
            for p in c.get_json(self.metodo("ProjetosPorAnoJSON", ano=ano)):
                self.projetos[(p["tipo"], p["numero"], p["ano"])] = p
        self.dias = self.coletar_dias()
        self.vereadores()
        self.proposicoes()
        self.sessoes()
        self.comissoes()
        return {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": self.r_sessoes,
                "presencas": self.r_presencas, "pautas": self.r_pautas, "comissoes": self.r_comissoes, "votos": self.r_votos}

    def cobertura(self):
        amostra = not set(self.cfg["anos"]) <= set(self.anos) or bool(self.atingiu)
        return {"anos_coletados": sorted(self.anos), "amostra": amostra,
                "limites": {"materias": self.limite, "sessoes": self.limite_sessoes}}

    def coletar_dias(self):
        if not self.dados:
            self.avisos.append("camara.splegis_dados_url ausente: sessões, presenças, pauta e votos não coletados")
            return []
        datas = [d for d in datas_do_calendario(self.c.get(self.dados + "/Presencas.html"))
                 if int(d[:4]) in self.anos and d <= self.coleta]
        if not datas:
            self.avisos.append("nenhuma data de sessão encontrada no calendário de presenças para os anos coletados")
        if len(datas) > self.limite_sessoes:
            self.atingiu.add("sessoes")
        dias = []
        for d in datas[-self.limite_sessoes:]:
            arq = data_iso_para_arquivo(d)
            pres = self.c.get(f"{self.dados}/PRESENCAS_{arq}.xml", aceitar_ausente=True)
            vot = self.c.get(f"{self.dados}/VOTACOES_{arq}.xml", aceitar_ausente=True)
            if pres is None:
                self.avisos.append(f"{d}: arquivo de presenças ausente")
            if vot is None:
                self.avisos.append(f"{d}: arquivo de votações ausente")
            dias.append({"data": d, "arquivo": arq, "presencas": parse_presencas(pres) if pres else [],
                         "sessoes": parse_votacoes(vot) if vot else []})
        return dias

    def vereadores(self):
        coleta = self.coleta
        candidatos = [x for x in self.vereadores_json
                      if any(m["inicio"][:10] <= coleta <= (m["fim"] or "9999-12-31")[:10] for m in x.get("mandatos", []))]
        em_sessao = {int(p["id"]) for d in self.dias for p in d["presencas"] if p["id"]}
        if em_sessao:
            candidatos = [x for x in candidatos if x["chave"] in em_sessao]
        else:
            self.avisos.append("sem lista de presença na amostra: vereadores = todos com mandato vigente, incluindo quem pode estar licenciado")
        self.r_vereadores = []
        self.vid = {}
        for x in sorted(candidatos, key=lambda x: x["chave"]):
            filiacoes = sorted((f for f in x.get("filiacoes", []) if f["inicio"][:10] <= coleta), key=lambda f: f["inicio"])
            partido = filiacoes[-1]["partido"]["sigla"] if filiacoes else ""
            vid = f"parlamentar-{x['chave']}"
            self.vid[x["chave"]] = vid
            self.r_vereadores.append({"id": vid, "nome_parlamentar": x["nome"], "partido": partido, "url": self.url_vereadores})
        self.nome_vereador = {norm(r["nome_parlamentar"]): r["id"] for r in self.r_vereadores}

    def autores_do_projeto(self, p):
        r = self.c.get_json(self.metodo("ProjetosAutoresJSON", ano=p["ano"], tipo=p["tipo"], numero=p["numero"]))
        saida = []
        for item in r:
            for a in item.get("autores", []):
                tipo = (self.promoventes.get(a["chave"]) or {}).get("tipo") or {}
                cat = categoria_do_promovente(tipo.get("nome", ""))
                vid = self.vid.get(a["chave"]) if cat == "vereador" else None
                if cat == "vereador" and vid is None:
                    cat = "outro"
                saida.append({"original": a["nome"], "categoria": cat, "vereador_id": vid})
        return saida

    def proposicoes(self):
        candidatos = []
        for (tipo, numero, ano), p in self.projetos.items():
            grupo = grupo_do_tipo(self.tipos.get(tipo, ""))
            if grupo:
                candidatos.append((p, grupo))
        candidatos.sort(key=lambda x: (x[0]["data"], int(x[0]["chave"])), reverse=True)
        if len(candidatos) > self.limite:
            self.atingiu.add("materias")
        self.r_proposicoes = []
        self.autores_por_materia = {}
        falhas = 0
        for p, grupo in candidatos[:self.limite]:
            autores = []
            if falhas < 3:
                try:
                    autores = self.autores_do_projeto(p)
                except ColetaErro as e:
                    falhas += 1
                    self.avisos.append(f"autoria não coletada: {e}")
                    if falhas == 3:
                        self.avisos.append("3 falhas na consulta de autoria: consulta interrompida, demais proposições sem autoria")
            self.autores_por_materia[(p["tipo"], p["numero"], p["ano"])] = autores
            nome = self.tipos[p["tipo"]]
            self.r_proposicoes.append({
                "id": p["chave"], "grupo": grupo, "subtipo": slug(nome), "subtipo_rotulo": nome,
                "titulo": f"{p['tipo']} {p['numero']}/{p['ano']}", "numero": p["numero"], "ano_listagem": p["ano"],
                "data_protocolo": data_iso(p["data"]), "situacao": "", "autores": autores, "ementa": espacos(p["ementa"]),
                "url": self.url_pagina,
                "origem": "Executivo" if any(a["categoria"] == "executivo" for a in autores) else "Legislativo"})
        self.avisos.append("situação das proposições não coletada (o web service não a traz na listagem): campo vazio")

    def ementa_da(self, tipo, numero, ano, alternativa=None):
        p = self.projetos.get((tipo, numero, ano))
        return espacos(p["ementa"]) if p else (alternativa or None)

    def autoria_da(self, tipo, numero, ano, texto):
        autores = self.autores_por_materia.get((tipo, numero, ano))
        if autores:
            return autores
        saida = []
        for nome in [x.strip() for x in re.split(r"[,;]", texto or "") if x.strip()]:
            chave = norm(re.sub(r"^Vereador(?:a)?\s+|^Ver\.\s*|\s*\([^)]*\)\s*$", "", nome, flags=re.I))
            vid = self.nome_vereador.get(chave)
            cats = self.categorias_por_nome.get(chave, set()) - {"vereador"}
            cat = "vereador" if vid else (next(iter(cats)) if len(cats) == 1 else categoria_da_autoria(nome) or "outro")
            saida.append({"original": nome, "categoria": cat, "vereador_id": vid})
        return saida

    @staticmethod
    def linha_pauta(sessao_id, ordem, titulo, resultado, autores, ementa, votacao_id):
        return {"sessao_id": sessao_id, "bloco": "discussao_votacao", "ordem": ordem, "materia": titulo, "resultado": resultado,
                "autoria_original": ", ".join(a["original"] for a in autores),
                "autores_vereadores_ids": ";".join(a["vereador_id"] for a in autores if a["vereador_id"]),
                "autor_categorias": ";".join(sorted({a["categoria"] for a in autores})), "ementa": ementa,
                "documento_url": None, "votacao_id": votacao_id}

    def sessoes(self):
        self.r_sessoes, self.r_presencas, self.r_pautas, self.r_votos = [], [], [], []
        sem_id = 0
        for dia in self.dias:
            url = f"{self.dados}/VOTACOES_{dia['arquivo']}.html"
            nomes = []
            for s in dia["sessoes"]:
                nomes.append(s["nome"])
            for p in dia["presencas"]:
                for nome in p["sessoes"]:
                    if nome not in nomes:
                        nomes.append(nome)
            ids = {nome: f"{dia['data']}-{slug(nome)}" for nome in nomes}
            for nome in nomes:
                self.r_sessoes.append({"id": ids[nome], "url": url, "titulo": nome, "data": dia["data"], "hora": None,
                                       "tipo": tipo_da_sessao(nome), "categoria": "plenaria", "comissao": None,
                                       "futura_na_coleta": False, "video": None})
            for p in dia["presencas"]:
                vid = self.vid.get(int(p["id"])) if p["id"] else None
                sem_id += vid is None
                for nome, situacao in p["sessoes"].items():
                    self.r_presencas.append({"sessao_id": ids[nome], "vereador_id": vid, "nome_completo": p["nome"], "situacao": situacao})
            for s in dia["sessoes"]:
                for ordem, v in enumerate(s["votacoes"], 1):
                    tipo, numero, ano, autoria = parse_materia(v["materia"])
                    votacao_id = f"{ids[s['nome']]}-{v['id']}" if v["votos"] else None
                    self.r_pautas.append(self.linha_pauta(ids[s["nome"]], ordem, v["materia"], v["resultado"],
                                                          self.autoria_da(tipo, numero, ano, autoria),
                                                          self.ementa_da(tipo, numero, ano, v["ementa"]), votacao_id))
                    for voto in v["votos"]:
                        vid = self.vid.get(int(voto["id"])) if voto["id"] else None
                        self.r_votos.append({"sessao_id": ids[s["nome"]], "votacao_id": votacao_id, "materia": v["materia"],
                                             "vereador_id": vid, "parlamentar": voto["nome"], "voto": voto["voto"]})
        if sem_id:
            self.avisos.append(f"{sem_id} linha(s) de presença de parlamentar sem cadastro entre os vereadores listados: vereador_id vazio")
        self.pauta_prevista()
        self.avisos.append("presença: situação repetida como a Câmara publica; campo em branco vira 'Sem registro de presença'")
        self.avisos.append("votos: só votações nominais; votação simbólica não traz o voto de cada vereador e não é deduzida")
        if not self.r_votos:
            self.avisos.append("nenhum voto nominal encontrado na amostra: votos.json vazio")

    def pauta_prevista(self):
        if int(self.coleta[:4]) not in self.anos:
            return
        futuras = [p for p in self.c.get_json(self.metodo("PautasSessoesPlenariasJSON", Ano=self.coleta[:4]))
                   if data_iso(p["data"]) > self.coleta]
        for p in futuras:
            sid = f"pauta-{p['chave']}"
            self.r_sessoes.append({"id": sid, "url": self.url_pagina, "titulo": "Pauta prevista de sessão plenária", "data": data_iso(p["data"]),
                                   "hora": None, "tipo": "Prevista", "categoria": "plenaria", "comissao": None,
                                   "futura_na_coleta": True, "video": None})
            for ordem, item in enumerate(p["projetos"], 1):
                titulo = f"{item['tipo']} {item['numero']}/{item['ano']}"
                autores = self.autores_por_materia.get((item["tipo"], item["numero"], item["ano"]), [])
                self.r_pautas.append(self.linha_pauta(sid, ordem, titulo, None, autores,
                                                      self.ementa_da(item["tipo"], item["numero"], item["ano"]), None))

    def comissoes(self):
        coleta = self.coleta
        self.r_comissoes = []
        for x in self.vereadores_json:
            for k in x.get("cargos", []):
                com = self.comissoes_json.get(k["ente"]["chave"])
                if not com or not k["ente"]["nome"].startswith("Comissão - "):
                    continue
                inicio, fim = data_iso(k["inicio"]), data_iso(k.get("fim"))
                for ano in self.anos:
                    if int(inicio[:4]) <= ano <= int((fim or "9999")[:4]):
                        em_exercicio = ano == int(coleta[:4]) and (fim is None or fim >= coleta)
                        self.r_comissoes.append({
                            "ano_referencia": ano, "comissao": com["nome"], "tipo_comissao": "Comissão",
                            "lista": "em_exercicio" if em_exercicio else "atuou_no_ano", "cargo": k["nome"], "membro": x["nome"],
                            "vereador_id": self.vid.get(x["chave"]), "inicio": inicio, "fim": fim})
        self.r_comissoes.sort(key=lambda r: (r["ano_referencia"], r["comissao"], r["membro"], r["inicio"]))
        self.avisos.append("comissões: composição vem dos cargos dos vereadores; reuniões de comissão não são coletadas")


def carregar_config(caminho):
    with open(caminho, encoding="utf-8") as f:
        cfg = json.load(f)
    camara = cfg.get("camara") or {}
    for campo in ("splegis_ws_url", "splegis_dados_url"):
        valor = camara.get(campo)
        if valor is not None and (not isinstance(valor, str) or not re.match(r"https?://[^/\s]+", valor)):
            raise ColetaErro(f"camara.{campo} inválido no config (ex.: https://splegis.exemplo.invalid/ws/ws2.asmx)")
    if not camara.get("splegis_ws_url"):
        raise ColetaErro("camara.splegis_ws_url ausente no config (ex.: https://splegis.exemplo.invalid/ws/ws2.asmx)")
    date.fromisoformat(cfg["data_coleta"])
    return cfg


def gravar(pasta, saida):
    os.makedirs(pasta, exist_ok=True)
    for nome, linhas in saida.items():
        with open(os.path.join(pasta, nome + ".json"), "w", encoding="utf-8") as f:
            json.dump(linhas, f, ensure_ascii=False, indent=1)
            f.write("\n")


def principal(argv=None):
    ap = argparse.ArgumentParser(description="Coletor para câmaras que usam o SPLEGIS")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de proposições; cada uma custa uma consulta de autoria (padrão 200)")
    ap.add_argument("--limite-sessoes", type=int, default=15, help="máximo de dias de sessão plenária, os mais recentes (padrão 15)")
    ap.add_argument("--max-requisicoes", type=int, default=300)
    ap.add_argument("--somente-cache", action="store_true", help="não acessa a rede; falha se faltar resposta no cache")
    a = ap.parse_args(argv)
    try:
        cfg = carregar_config(a.config)
    except ColetaErro as e:
        sys.exit(str(e))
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
