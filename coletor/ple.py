#!/usr/bin/env python3
"""Coletor para casas legislativas que usam a API pública do PLE (Processo Legislativo Eletrônico). Só biblioteca padrão.

Uso: python3 coletor/ple.py --config <caminho do cidade.config.json> [--anos 2026] [--limite 200]
Lê `camara.ple_url`, `anos` e `data_coleta` do config e grava, relativo à pasta do config,
`dados/bruto/` (cache das respostas) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Só proposições são coletadas; as demais tabelas saem como lista vazia.
Coleta educada: uma requisição por vez, pausa mínima entre requisições, cache em disco, sem nova tentativa em falha.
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import USER_AGENT  # noqa: E402

API = "/pleservico/api/public"
PAGE_SIZE = 50


class ColetaErro(Exception):
    pass


def norm(texto):
    s = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in s if not unicodedata.combining(c)).upper().strip()


def slug(texto):
    s = re.sub(r"[^a-z0-9]+", "-", norm(texto).lower()).strip("-")
    return s or "sem-nome"


class Cliente:
    def __init__(self, base, pasta_bruto, pausa=2.0, max_requisicoes=60, abrir=None, dormir=time.sleep):
        self.api = base.rstrip("/") + API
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
    def _abrir(url, corpo):
        req = urllib.request.Request(url, data=corpo.encode("utf-8"), method="POST", headers={
            "User-Agent": USER_AGENT, "Accept": "application/json", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8")

    def _arquivo(self, path, consulta, corpo):
        h = hashlib.sha1(f"{path}?{consulta}#{corpo}".encode()).hexdigest()[:10]
        return os.path.join(self.pasta, f"{slug(path)}__{h}.json")

    def post(self, path, filtro, params):
        consulta = urllib.parse.urlencode(sorted(params.items()), safe=",")
        corpo = json.dumps(filtro, sort_keys=True, ensure_ascii=False)
        arq = self._arquivo(path, consulta, corpo)
        if os.path.isfile(arq):
            self.do_cache += 1
            with open(arq, encoding="utf-8") as f:
                return json.load(f)
        if self.requisicoes >= self.max:
            raise ColetaErro(f"limite de {self.max} requisições atingido; aumente --max-requisicoes ou reduza o escopo")
        if self._ultima is not None:
            falta = self.pausa - (time.monotonic() - self._ultima)
            if falta > 0:
                self.dormir(falta)
        self.requisicoes += 1
        try:
            texto = self.abrir(f"{self.api}/{path.strip('/')}?{consulta}", corpo)
        except urllib.error.HTTPError as e:
            raise ColetaErro(f"HTTP {e.code} em {path}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ColetaErro(f"falha de rede em {path}: {e}")
        finally:
            self._ultima = time.monotonic()
        try:
            dados = json.loads(texto)
        except ValueError:
            raise ColetaErro(f"resposta que não é JSON em {path}")
        with open(arq, "w", encoding="utf-8") as f:
            f.write(texto)
        return dados


def grupo_do_tipo(rotulo):
    n = norm(rotulo)
    if n.startswith("INDICACAO"):
        return "indicacao"
    if n.startswith("MOCAO"):
        return "mocao"
    for prefixo in ("PROJETO", "PROPOSTA DE EMENDA"):
        if n.startswith(prefixo):
            return "projeto"
    for prefixo in ("LEI", "DECRETO", "RESOLUCAO", "EMENDA"):
        if n.startswith(prefixo):
            return "norma"
    return "outro"


def categoria_do_autor(texto):
    n = norm(texto)
    if "EXECUTIVO" in n or "GOVERNADOR" in n:
        return "executivo"
    if "MESA DIRETORA" in n:
        return "mesa_diretora"
    if n.startswith("COMISSAO"):
        return "comissao"
    return "outro"


def autores_da_proposicao(autoria):
    texto = (autoria or "").strip()
    if not texto:
        return []
    return [{"original": texto, "categoria": categoria_do_autor(texto), "vereador_id": None}]


def numero_da_sigla(sigla):
    m = re.search(r"(\d+)/(\d{4})\s*$", sigla or "")
    return int(m.group(1)) if m else None


def proposicao(item, ano, ple_url):
    rotulo = item.get("tipoProposicao") or ""
    autores = autores_da_proposicao(item.get("autoria"))
    return {
        "id": item["id"], "grupo": grupo_do_tipo(rotulo), "subtipo": slug(rotulo), "subtipo_rotulo": rotulo,
        "titulo": item.get("siglaNumeroAno") or item.get("descricaoProposicao") or rotulo,
        "numero": numero_da_sigla(item.get("siglaNumeroAno")), "ano_listagem": ano,
        "data_protocolo": item.get("dataLeitura"),
        "situacao": item.get("situacaoProposicao") or item.get("etapa") or "",
        "autores": autores, "ementa": item.get("ementa") or "",
        "url": ple_url.rstrip("/") + "/#/buscar-proposicao?buscar=true",
        "origem": "Executivo" if any(a["categoria"] == "executivo" for a in autores) else "Legislativo"}


class Coleta:
    def __init__(self, cli, cfg, anos, limite=200):
        self.c = cli
        self.cfg = cfg
        self.anos = anos
        self.limite = limite
        self.ple = cfg["camara"]["ple_url"]
        self.avisos = []
        self.atingiu = set()
        self.r_proposicoes = []

    def tratar(self):
        self.proposicoes()
        self.avisos.append("o PLE só publica proposições em JSON: vereadores, sessões, presenças, pautas, comissões e votos saem vazios")
        return {"vereadores": [], "proposicoes": self.r_proposicoes, "sessoes": [], "presencas": [], "pautas": [],
                "comissoes": [], "votos": []}

    def cobertura(self):
        amostra = not set(self.cfg["anos"]) <= set(self.anos) or bool(self.atingiu)
        return {"anos_coletados": sorted(self.anos), "amostra": amostra, "limites": {"materias": self.limite}}

    def proposicoes(self):
        vistos = set()
        anos = sorted(self.anos, reverse=True)
        for posicao, ano in enumerate(anos):
            pagina = 0
            while True:
                try:
                    r = self.c.post("proposicao/filter", {"ano": str(ano)},
                                    {"page": pagina, "size": PAGE_SIZE, "sort": "dataLeitura,DESC"})
                except ColetaErro as e:
                    self.avisos.append(f"proposições de {ano} interrompidas na página {pagina}: {e}")
                    self.atingiu.add("erro")
                    return
                itens = r.get("content") or []
                restante = self.limite - len(self.r_proposicoes)
                for item in itens[:restante]:
                    if item["id"] not in vistos:
                        vistos.add(item["id"])
                        self.r_proposicoes.append(proposicao(item, ano, self.ple))
                ultima = r.get("last", True) or not itens
                if len(self.r_proposicoes) >= self.limite:
                    if len(itens) > restante or not ultima or posicao < len(anos) - 1:
                        self.atingiu.add("materias")
                    return
                if ultima:
                    break
                pagina += 1


def carregar_config(caminho):
    with open(caminho, encoding="utf-8") as f:
        cfg = json.load(f)
    url = (cfg.get("camara") or {}).get("ple_url")
    if not isinstance(url, str) or not re.match(r"https?://[^/\s]+$", url.strip().rstrip("/")):
        raise ColetaErro("camara.ple_url ausente ou inválido no config (ex.: https://ple.exemplo.invalid)")
    cfg["camara"]["ple_url"] = url.strip().rstrip("/")
    date.fromisoformat(cfg["data_coleta"])
    return cfg


def gravar(pasta, saida):
    os.makedirs(pasta, exist_ok=True)
    for nome, linhas in saida.items():
        with open(os.path.join(pasta, nome + ".json"), "w", encoding="utf-8") as f:
            json.dump(linhas, f, ensure_ascii=False, indent=1)
            f.write("\n")


def principal(argv=None):
    ap = argparse.ArgumentParser(description="Coletor para casas legislativas que usam a API pública do PLE")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de proposições (padrão 200)")
    ap.add_argument("--max-requisicoes", type=int, default=60)
    a = ap.parse_args(argv)
    cfg = carregar_config(a.config)
    anos = a.anos or cfg["anos"]
    if not set(anos) <= set(cfg["anos"]):
        sys.exit("--anos deve estar contido em anos do config")
    raiz = os.path.dirname(os.path.abspath(a.config))
    cli = Cliente(cfg["camara"]["ple_url"], os.path.join(raiz, "dados", "bruto"), max_requisicoes=a.max_requisicoes)
    col = Coleta(cli, cfg, anos, a.limite)
    saida = col.tratar()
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
