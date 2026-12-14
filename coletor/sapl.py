#!/usr/bin/env python3
"""Coletor genérico para câmaras que usam o SAPL (Interlegis). Só biblioteca padrão.

Uso: python3 coletor/sapl.py --config <caminho do cidade.config.json> [--anos 2026] [--limite 200]
Lê `camara.sapl_url`, `anos` e `data_coleta` do config e grava, relativo à pasta do config,
`dados/bruto/` (cache das respostas) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Coleta educada: uma requisição por vez, pausa mínima entre requisições, cache em disco.
"""
import argparse
import hashlib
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
USER_AGENT = "radar-politico-cidades (pesquisa de dados publicos)"
PAGE_SIZE = 100
LOTE = 40


class ColetaErro(Exception):
    pass


def norm(texto):
    s = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in s if not unicodedata.combining(c)).upper().strip()


def slug(texto):
    s = re.sub(r"[^a-z0-9]+", "-", norm(texto).lower()).strip("-")
    return s or "sem-nome"


class Cliente:
    def __init__(self, base, pasta_bruto, pausa=2.0, max_requisicoes=150, abrir=None, dormir=time.sleep):
        self.api = base.rstrip("/") + "/api/"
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
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8")

    def _arquivo(self, path, consulta):
        h = hashlib.sha1(f"{path}?{consulta}".encode()).hexdigest()[:10]
        return os.path.join(self.pasta, f"{slug(path)}__{h}.json")

    def get(self, path, params=None):
        consulta = urllib.parse.urlencode(sorted((params or {}).items()))
        arq = self._arquivo(path, consulta)
        if os.path.isfile(arq):
            self.do_cache += 1
            with open(arq, encoding="utf-8") as f:
                return json.load(f)
        if self.requisicoes >= self.max:
            raise ColetaErro(f"limite de {self.max} requisições atingido; aumente --max-requisicoes ou reduza o escopo")
        url = self.api + path.strip("/") + "/" + ("?" + consulta if consulta else "")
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
                    raise ColetaErro(f"HTTP {e.code} em {path}")
                if tentativa == 2 or self.requisicoes >= self.max:
                    raise ColetaErro(f"falha de rede em {path}: {e}")
                self.dormir(self.pausa * 2)
            finally:
                self._ultima = time.monotonic()
        dados = json.loads(corpo)
        with open(arq, "w", encoding="utf-8") as f:
            f.write(corpo)
        return dados

    def listar(self, path, params=None, limite=None):
        saida = []
        pagina = 1
        while True:
            p = dict(params or {})
            p.update({"page": pagina, "page_size": PAGE_SIZE})
            r = self.get(path, p)
            saida.extend(r["results"])
            if limite is not None and len(saida) >= limite:
                return saida[:limite]
            if not r["pagination"].get("next_page"):
                return saida
            pagina += 1

    def em_lote(self, path, campo, ids, params=None):
        ids = sorted({i for i in ids if i is not None})
        saida = []
        for i in range(0, len(ids), LOTE):
            p = dict(params or {})
            p[campo + "__in"] = ",".join(str(x) for x in ids[i:i + LOTE])
            saida.extend(self.listar(path, p))
        return saida


def grupo_da_materia(descricao):
    n = norm(descricao)
    if n.startswith("INDICACAO"):
        return "indicacao"
    if n.startswith("MOCAO"):
        return "mocao"
    for prefixo in ("PROJETO DE LEI", "PROJETO DE DECRETO", "PROJETO DE RESOLUCAO", "PROJETO DE EMENDA", "PROPOSTA DE EMENDA",
                    "LEI ORCAMENTARIA", "LEI DE DIRETRIZES", "PLANO PLURIANUAL"):
        if n.startswith(prefixo):
            return "projeto"
    return "outro"


def categoria_do_autor(autor, tipos_autor):
    nome = norm(autor.get("nome"))
    tipo = norm(tipos_autor.get(autor.get("tipo"), ""))
    if "EXECUTIVO" in nome or "PREFEIT" in nome:
        return "executivo"
    if "MESA DIRETORA" in tipo or "MESA DIRETORA" in nome:
        return "mesa_diretora"
    if tipo.startswith("COMISSA"):
        return "comissao"
    if tipo == "PARLAMENTAR":
        return "vereador"
    return "outro"


def inteiro(v):
    return int(v) if isinstance(v, str) and v.isdigit() else (v if isinstance(v, int) else None)


def hora_curta(h):
    return h[:5] if h else None


def tipo_da_reuniao(nome):
    n = norm(nome)
    if "EXTRAORDINARIA" in n:
        return "Extraordinária"
    if "ORDINARIA" in n:
        return "Ordinária"
    return "Reunião"


class Coleta:
    def __init__(self, cli, cfg, anos, limite=200, limite_sessoes=15, limite_normas=30):
        self.c = cli
        self.cfg = cfg
        self.anos = anos
        self.limite = limite
        self.limite_sessoes = limite_sessoes
        self.limite_normas = limite_normas
        self.coleta = cfg["data_coleta"]
        self.sapl = cfg["camara"]["sapl_url"].rstrip("/")
        base = cfg["camara"].get("url_base", "").rstrip("/")
        self.prefixo = "" if base == self.sapl else self.sapl
        self.avisos = []
        self.atingiu = set()

    def url(self, caminho):
        return self.prefixo + caminho

    def tratar(self):
        self.vereadores()
        self.tabelas_auxiliares()
        self.proposicoes()
        self.sessoes()
        saida = {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": self.r_sessoes,
                 "presencas": self.r_presencas, "pautas": self.r_pautas, "comissoes": self.r_comissoes, "votos": self.r_votos}
        return saida

    def cobertura(self):
        amostra = not set(self.cfg["anos"]) <= set(self.anos) or bool(self.atingiu)
        return {"anos_coletados": sorted(self.anos), "amostra": amostra,
                "limites": {"materias": self.limite, "sessoes": self.limite_sessoes, "normas": self.limite_normas}}

    def vereadores(self):
        c = self.c
        leg = c.listar("parlamentares/legislatura")
        if not leg:
            raise ColetaErro("a API não devolveu nenhuma legislatura em parlamentares/legislatura")
        atual = next((l for l in leg if l["data_inicio"] <= self.coleta <= (l["data_fim"] or "9999-12-31")), None) or max(leg, key=lambda l: l["numero"])
        mandatos = c.listar("parlamentares/mandato", {"legislatura": atual["id"]})
        self.parlamentares = {p["id"]: p for p in c.listar("parlamentares/parlamentar")}
        partidos = {p["id"]: p["sigla"] for p in c.listar("parlamentares/partido")}
        filiacao = {}
        for f in sorted(c.listar("parlamentares/filiacao"), key=lambda f: f["data"]):
            if f["data_desfiliacao"] is None or f["data_desfiliacao"] >= self.coleta:
                filiacao[f["parlamentar"]] = partidos.get(f["partido"], "")
        self.r_vereadores = []
        self.vid = {}
        for pid in sorted({m["parlamentar"] for m in mandatos}):
            p = self.parlamentares[pid]
            vid = f"parlamentar-{pid}"
            self.vid[pid] = vid
            self.r_vereadores.append({"id": vid, "nome_parlamentar": p["nome_parlamentar"], "partido": filiacao.get(pid, ""),
                                      "url": self.url(f"/parlamentar/{pid}")})
        self.legislatura = atual

    def tabelas_auxiliares(self):
        c = self.c
        self.tipos_materia = {t["id"]: t["descricao"] for t in c.listar("materia/tipomaterialegislativa")}
        self.tipos_autor = {t["id"]: t["descricao"] for t in c.listar("base/tipoautor")}
        self.autores = {a["id"]: a for a in c.listar("base/autor")}
        self.status = {s["id"]: s["descricao"] for s in c.listar("materia/statustramitacao")}
        self.tipos_norma = {t["id"]: t["descricao"] for t in c.listar("norma/tiponormajuridica")}

    def autores_da(self, ids):
        saida = []
        for aid in ids or []:
            a = self.autores.get(aid)
            if not a:
                continue
            cat = categoria_do_autor(a, self.tipos_autor)
            vid = self.vid.get(a.get("object_id")) if cat == "vereador" else None
            if cat == "vereador" and vid is None:
                cat = "outro"
            saida.append({"original": a["nome"], "categoria": cat, "vereador_id": vid})
        return saida

    def proposicoes(self):
        materias = []
        for ano in self.anos:
            falta = self.limite - len(materias)
            if falta <= 0:
                break
            materias += self.c.listar("materia/materialegislativa", {"ano": ano}, limite=falta)
        if len(materias) >= self.limite:
            self.atingiu.add("materias")
        self.materias = {m["id"]: m for m in materias}
        ultima = {}
        for t in sorted(self.c.em_lote("materia/tramitacao", "materia", self.materias), key=lambda t: (t["data_tramitacao"], t["id"])):
            ultima[t["materia"]] = self.status.get(t["status"], "")
        self.r_proposicoes = []
        for m in materias:
            self.r_proposicoes.append(self.proposicao(m, ultima.get(m["id"], "")))
        normas = []
        for ano in self.anos:
            falta = self.limite_normas - len(normas)
            if falta <= 0:
                break
            normas += self.c.listar("norma/normajuridica", {"ano": ano}, limite=falta)
        if len(normas) >= self.limite_normas:
            self.atingiu.add("normas")
        faltantes = [n["materia"] for n in normas if n.get("materia") and n["materia"] not in self.materias]
        for m in self.c.em_lote("materia/materialegislativa", "id", faltantes):
            self.materias.setdefault(m["id"], m)
        sem_origem = 0
        for n in normas:
            tipo = self.tipos_norma.get(n["tipo"], "")
            if norm(tipo).startswith(("MOCAO", "RESPOSTA")):
                continue
            m = self.materias.get(n.get("materia"))
            autores = self.autores_da(m["autores"]) if m else []
            if not m:
                sem_origem += 1
            self.r_proposicoes.append({
                "id": f"norma-{n['id']}", "grupo": "norma", "subtipo": slug(tipo), "subtipo_rotulo": tipo, "titulo": n["__str__"],
                "numero": inteiro(n["numero"]), "ano_listagem": n["ano"], "data_protocolo": n["data"],
                "situacao": "Publicada" if n.get("data_publicacao") else "", "autores": autores, "ementa": n["ementa"],
                "url": self.url(f"/norma/{n['id']}"), "origem": self.origem(autores)})
        if sem_origem:
            self.avisos.append(f"{sem_origem} norma(s) sem matéria de origem: origem registrada como Legislativo por falta de dado")

    @staticmethod
    def origem(autores):
        return "Executivo" if any(a["categoria"] == "executivo" for a in autores) else "Legislativo"

    def proposicao(self, m, situacao):
        tipo = self.tipos_materia.get(m["tipo"], "")
        autores = self.autores_da(m["autores"])
        return {"id": m["id"], "grupo": grupo_da_materia(tipo), "subtipo": slug(tipo), "subtipo_rotulo": tipo, "titulo": m["__str__"],
                "numero": m["numero"], "ano_listagem": m["ano"], "data_protocolo": m["data_apresentacao"], "situacao": situacao,
                "autores": autores, "ementa": m["ementa"], "url": self.url(f"/materia/{m['id']}"), "origem": self.origem(autores)}

    def sessoes(self):
        c = self.c
        tipos = {t["id"]: t["nome"] for t in c.listar("sessao/tiposessaoplenaria")}
        plenarias = []
        for ano in self.anos:
            plenarias += c.listar("sessao/sessaoplenaria", {"data_inicio__year": ano})
        plenarias = sorted((s for s in plenarias if s["data_inicio"] <= self.coleta), key=lambda s: (s["data_inicio"], s["id"]))
        if len(plenarias) > self.limite_sessoes:
            self.atingiu.add("sessoes")
        plenarias = plenarias[-self.limite_sessoes:]
        reunioes = []
        for ano in self.anos:
            reunioes += c.listar("comissoes/reuniao", {"data__year": ano})
        reunioes = sorted((r for r in reunioes if r["data"] <= self.coleta), key=lambda r: (r["data"], r["id"]))
        if len(reunioes) > self.limite_sessoes:
            self.atingiu.add("sessoes")
        reunioes = reunioes[-self.limite_sessoes:]
        comissoes = {x["id"]: x for x in c.listar("comissoes/comissao")}
        self.r_sessoes = [{"id": s["id"], "url": self.url(f"/sessao/{s['id']}"), "titulo": s["__str__"], "data": s["data_inicio"],
                           "hora": hora_curta(s["hora_inicio"]), "tipo": tipos.get(s["tipo"], ""), "categoria": "plenaria", "comissao": None,
                           "futura_na_coleta": False, "video": s.get("url_video") or None} for s in plenarias]
        for r in reunioes:
            self.r_sessoes.append({"id": f"reuniao-{r['id']}", "url": self.url(f"/comissao/reuniao/{r['id']}"), "titulo": r["nome"],
                                   "data": r["data"], "hora": hora_curta(r["hora_inicio"]), "tipo": tipo_da_reuniao(r["nome"]),
                                   "categoria": "comissao", "comissao": comissoes[r["comissao"]]["nome"] if r["comissao"] in comissoes else None,
                                   "futura_na_coleta": False, "video": r.get("url_video") or None})
        ids = [s["id"] for s in plenarias]
        self.presencas(ids)
        self.pautas(ids)
        self.comissoes_composicao(comissoes)

    def presencas(self, ids):
        self.r_presencas = []
        for p in self.c.em_lote("sessao/sessaoplenariapresenca", "sessao_plenaria", ids):
            vid = self.vid.get(p["parlamentar"])
            if vid:
                self.r_presencas.append({"sessao_id": p["sessao_plenaria"], "vereador_id": vid,
                                         "nome_completo": self.parlamentares[p["parlamentar"]]["nome_parlamentar"], "situacao": "Presente"})
        self.avisos.append("presença: o SAPL só lista quem esteve presente; ausências não são registradas como linhas")

    def pautas(self, sessoes_ids):
        c = self.c
        ordens = c.em_lote("sessao/ordemdia", "sessao_plenaria", sessoes_ids)
        expedientes = c.em_lote("sessao/expedientemateria", "sessao_plenaria", sessoes_ids)
        faltantes = [i["materia"] for i in ordens + expedientes if i["materia"] not in self.materias]
        for m in c.em_lote("materia/materialegislativa", "id", faltantes):
            self.materias[m["id"]] = m
        resultados = {t["id"]: t["nome"] for t in c.listar("sessao/tiporesultadovotacao")}
        regs = c.em_lote("sessao/registrovotacao", "ordem", [o["id"] for o in ordens]) + \
            c.em_lote("sessao/registrovotacao", "expediente", [e["id"] for e in expedientes])
        por_ordem = {("o", r["ordem"]): r for r in regs if r["ordem"]}
        por_exp = {("e", r["expediente"]): r for r in regs if r["expediente"]}
        self.r_pautas = []
        titulo_votacao = {}
        for bloco, itens, chave, mapa in (("apresentacao", expedientes, "e", por_exp), ("discussao_votacao", ordens, "o", por_ordem)):
            for it in sorted(itens, key=lambda i: (i["sessao_plenaria"], i["numero_ordem"], i["id"])):
                m = self.materias.get(it["materia"])
                if m:
                    titulo, ementa, autores = m["__str__"], m["ementa"], self.autores_da(m["autores"])
                else:
                    titulo = re.sub(r"^.*?\d+ - (.*?) em \d+ª.*$", r"\1", it["__str__"]) if " em " in it["__str__"] else it["__str__"]
                    ementa, autores = None, []
                reg = mapa.get((chave, it["id"]))
                resultado = resultados.get(reg["tipo_resultado_votacao"]) if reg else (it.get("resultado") or None)
                if reg:
                    titulo_votacao[reg["id"]] = titulo
                self.r_pautas.append({
                    "sessao_id": it["sessao_plenaria"], "bloco": bloco, "ordem": it["numero_ordem"], "materia": titulo, "resultado": resultado,
                    "autoria_original": ", ".join(a["original"] for a in autores),
                    "autores_vereadores_ids": ";".join(a["vereador_id"] for a in autores if a["vereador_id"]),
                    "autor_categorias": ";".join(sorted({a["categoria"] for a in autores})), "ementa": ementa,
                    "documento_url": self.url(f"/materia/{it['materia']}"), "votacao_id": reg["id"] if reg else None})
        sessao_da_votacao = {}
        for p in self.r_pautas:
            if p["votacao_id"] is not None:
                sessao_da_votacao[p["votacao_id"]] = p["sessao_id"]
        self.r_votos = []
        for v in self.c.em_lote("sessao/votoparlamentar", "votacao", sessao_da_votacao):
            vid = self.vid.get(v["parlamentar"])
            nome = self.parlamentares.get(v["parlamentar"], {}).get("nome_parlamentar", "")
            self.r_votos.append({"sessao_id": sessao_da_votacao[v["votacao"]], "votacao_id": v["votacao"], "materia": titulo_votacao[v["votacao"]],
                                 "vereador_id": vid, "parlamentar": nome, "voto": v["voto"]})

    def comissoes_composicao(self, comissoes):
        c = self.c
        tipos = {t["id"]: t["nome"] for t in c.listar("comissoes/tipocomissao")}
        cargos = {x["id"]: x["nome"] for x in c.listar("comissoes/cargocomissao")}
        periodos = {p["id"]: p for p in c.listar("comissoes/periodo")}
        composicoes = {x["id"]: x for x in c.listar("comissoes/composicao")}
        self.r_comissoes = []
        for p in c.listar("comissoes/participacao"):
            comp = composicoes.get(p["composicao"])
            if not comp:
                continue
            per = periodos[comp["periodo"]]
            com = comissoes.get(comp["comissao"])
            for ano in self.anos:
                fim = per["data_fim"]
                if com and int(per["data_inicio"][:4]) <= ano and (fim is None or ano <= int(fim[:4])):
                    em_exercicio = (fim is None or fim >= self.coleta) and p["data_desligamento"] is None
                    self.r_comissoes.append({
                        "ano_referencia": ano, "comissao": com["nome"], "tipo_comissao": tipos.get(com.get("tipo"), ""),
                        "lista": "em_exercicio" if em_exercicio else "atuou_no_ano", "cargo": cargos.get(p["cargo"], ""),
                        "membro": self.parlamentares.get(p["parlamentar"], {}).get("nome_parlamentar", ""),
                        "vereador_id": self.vid.get(p["parlamentar"]), "inicio": p["data_designacao"], "fim": p["data_desligamento"]})
        conhecidas = {r["comissao"] for r in self.r_comissoes}
        antes = len(self.r_sessoes)
        self.r_sessoes = [s for s in self.r_sessoes if s["categoria"] != "comissao" or s["comissao"] in conhecidas]
        if antes != len(self.r_sessoes):
            self.avisos.append(f"{antes - len(self.r_sessoes)} reunião(ões) de comissão descartada(s): comissão sem composição nos anos coletados")
        if not self.r_votos:
            self.avisos.append("nenhum voto nominal encontrado na amostra: votos.json vazio")


def carregar_config(caminho):
    with open(caminho, encoding="utf-8") as f:
        cfg = json.load(f)
    url = (cfg.get("camara") or {}).get("sapl_url")
    if not isinstance(url, str) or not re.match(r"https?://[^/\s]+", url):
        raise ColetaErro("camara.sapl_url ausente ou inválido no config (ex.: https://sapl.exemplo.invalid)")
    cfg["camara"]["sapl_url"] = re.sub(r"/api/?$", "", url.strip().rstrip("/"))
    date.fromisoformat(cfg["data_coleta"])
    return cfg


def gravar(pasta, saida):
    os.makedirs(pasta, exist_ok=True)
    for nome, linhas in saida.items():
        with open(os.path.join(pasta, nome + ".json"), "w", encoding="utf-8") as f:
            json.dump(linhas, f, ensure_ascii=False, indent=1)
            f.write("\n")


def principal(argv=None):
    ap = argparse.ArgumentParser(description="Coletor para câmaras que usam o SAPL")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de matérias (padrão 200)")
    ap.add_argument("--limite-sessoes", type=int, default=15, help="máximo de sessões plenárias e de reuniões de comissão")
    ap.add_argument("--limite-normas", type=int, default=30)
    ap.add_argument("--max-requisicoes", type=int, default=150)
    a = ap.parse_args(argv)
    cfg = carregar_config(a.config)
    anos = a.anos or cfg["anos"]
    if not set(anos) <= set(cfg["anos"]):
        sys.exit("--anos deve estar contido em anos do config")
    raiz = os.path.dirname(os.path.abspath(a.config))
    cli = Cliente(cfg["camara"]["sapl_url"], os.path.join(raiz, "dados", "bruto"), max_requisicoes=a.max_requisicoes)
    col = Coleta(cli, cfg, anos, a.limite, a.limite_sessoes, a.limite_normas)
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
