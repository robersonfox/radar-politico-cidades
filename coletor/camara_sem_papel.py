#!/usr/bin/env python3
"""Coletor para câmaras que usam a plataforma "Câmara sem Papel" (API JSON pública em `/api/`). Só biblioteca padrão.

Uso: python3 coletor/camara_sem_papel.py --config <caminho do cidade.config.json> [--anos 2026] [--limite 200]
                                         [--limite-sessoes 15] [--max-requisicoes 150]
Lê `camara.camara_sem_papel_url`, `anos` e `data_coleta` do config e grava, relativo à pasta do config,
`dados/bruto/` (cache das respostas) e `dados/tratado/*.json` (contrato em docs/formato-dos-dados.md).
Coleta educada: uma requisição por vez, pausa mínima de 2 s entre requisições, cache em disco.
"""
import argparse
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sapl  # noqa: E402
from sapl import ColetaErro, gravar, norm, slug  # noqa: E402

sys.dont_write_bytecode = True
TAMANHO_PAGINA = 100
VERSAO_API = 2
AREA = "LEG"


class Cliente(sapl.Cliente):
    def get(self, path, params=None):
        try:
            return super().get(path, params)
        except ValueError:
            raise ColetaErro(f"resposta que não é JSON em {path}")


def data_hora(texto):
    m = re.match(r"^\s*(\d{2})/(\d{2})/(\d{4})(?:\s+(\d{2}:\d{2}:\d{2}))?", texto or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}T{m.group(4) or '00:00:00'}" if m else None


def so_data(texto):
    iso = data_hora(texto)
    return iso[:10] if iso else None


def grupo_do_tipo(rotulo):
    n = norm(rotulo)
    if n.startswith("RESPOSTA"):
        return None
    if "INDICACAO" in n:
        return "indicacao"
    if "MOCAO" in n:
        return "mocao"
    if n.startswith(("PROJETO", "PROPOSTA DE EMENDA")):
        return "projeto"
    if n.startswith(("REQUERIMENTO", "VETO", "SANCAO")):
        return "outro"
    return None


def origem_do_tipo(item):
    return "Executivo" if "EXECU" in norm(f"{item.get('tipo') or ''} {item.get('origem') or ''}") else "Legislativo"


class Coleta:
    def __init__(self, cli, cfg, anos, limite=200, limite_sessoes=15):
        self.c = cli
        self.cfg = cfg
        self.anos = anos
        self.limite = limite
        self.limite_sessoes = limite_sessoes
        self.coleta = cfg["data_coleta"]
        self.site = cfg["camara"]["camara_sem_papel_url"]
        self.avisos = []
        self.atingiu = set()

    def paginar(self, path, params):
        pagina = 1
        while True:
            p = {"v": VERSAO_API, "qtd": TAMANHO_PAGINA, **params}
            if pagina > 1:
                p["pag"] = pagina
            r = self.c.get(path, p)
            dados = r.get("dados") if isinstance(r, dict) else None
            if not isinstance(dados, list):
                raise ColetaErro(f"resposta inesperada em {path}")
            yield from dados
            if not dados or not (r.get("paginacao") or {}).get("proxima"):
                return
            pagina += 1

    def tratar(self):
        self.vereadores()
        self.proposicoes()
        self.autoria()
        self.sessoes()
        return {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": self.r_sessoes,
                "presencas": [], "pautas": [], "comissoes": [], "votos": []}

    def cobertura(self):
        amostra = not set(self.cfg["anos"]) <= set(self.anos) or bool(self.atingiu)
        return {"anos_coletados": sorted(self.anos), "amostra": amostra,
                "limites": {"materias": self.limite, "sessoes": self.limite_sessoes}}

    def vereadores(self):
        self.r_vereadores = []
        self.vid = {}
        for v in self.paginar("Vereador", {}):
            if v.get("situacao") != "Ativo":
                continue
            vid = f"vereador-{v['ID']}"
            self.vid[str(v["ID"])] = vid
            self.r_vereadores.append({"id": vid, "nome_parlamentar": (v.get("nome_parlamentar") or v["nome"]).strip(),
                                      "partido": (v.get("partido_sigla") or "").strip(),
                                      "url": f"{self.site}/parlamentar.aspx?id={v['ID']}"})
        nomes = [r["nome_parlamentar"] for r in self.r_vereadores]
        if len(nomes) != len(set(nomes)):
            self.avisos.append("nome parlamentar repetido entre vereadores em exercício")
        if not self.r_vereadores:
            self.avisos.append("nenhum vereador com situação Ativo")

    def proposicoes(self):
        self.r_proposicoes = []
        vistos = set()
        for ano in self.anos:
            if len(self.r_proposicoes) >= self.limite:
                break
            for item in self.paginar("proposicao", {"area": AREA, "ano": ano}):
                grupo = grupo_do_tipo(item.get("tipo"))
                if grupo is None or item["ID"] in vistos:
                    continue
                if len(self.r_proposicoes) >= self.limite:
                    break
                vistos.add(item["ID"])
                self.r_proposicoes.append(self.proposicao(item, grupo))
        if len(self.r_proposicoes) >= self.limite:
            self.atingiu.add("materias")

    def proposicao(self, item, grupo):
        rotulo = (item["tipo"] or "").strip()
        return {"id": item["ID"], "grupo": grupo, "subtipo": slug(rotulo), "subtipo_rotulo": rotulo,
                "titulo": f"{rotulo} {item['numero']}/{item['ano']}", "numero": item["numero"], "ano_listagem": item["ano"],
                "data_protocolo": so_data(item.get("data")), "situacao": item.get("situacao") or "", "autores": [],
                "ementa": item.get("ementa") or "", "url": f"{self.site}/processo.aspx?id={item['processo']}",
                "origem": origem_do_tipo(item), "_data": data_hora(item.get("data"))}

    def autoria(self):
        porid = {r["id"]: r for r in self.r_proposicoes}
        datas = [r["_data"] for r in self.r_proposicoes if r["_data"]]
        if not porid or not datas:
            self.limpar_auxiliar()
            return
        corte = min(datas)
        anos = sorted({r["ano_listagem"] for r in self.r_proposicoes})
        filtros = self.c.get("proposicao_filtros", {"v": VERSAO_API, "area": AREA})
        autores = [(a["autor_id"], self.vid[str(a["autor_vereador"]["vereador_id"])]) for a in filtros.get("autores", [])
                   if (a.get("autor_vereador") or {}).get("vereador_id") is not None
                   and str(a["autor_vereador"]["vereador_id"]) in self.vid]
        nome = {r["id"]: r["nome_parlamentar"] for r in self.r_vereadores}
        encontrados = {}
        for autor_id, vid in autores:
            for ano in anos:
                for item in self.paginar("proposicao", {"area": AREA, "ano": ano, "autor_id": autor_id}):
                    quando = data_hora(item.get("data"))
                    if quando and quando < corte:
                        break
                    if item["ID"] in porid:
                        encontrados.setdefault(item["ID"], set()).add(vid)
        for pid, vids in encontrados.items():
            porid[pid]["autores"] = [{"original": nome[v], "categoria": "vereador", "vereador_id": v} for v in sorted(vids)]
        self.avisos.append("autoria: só vereadores em exercício; proposição sem autor identificado fica com lista vazia")
        self.limpar_auxiliar()

    def limpar_auxiliar(self):
        for r in self.r_proposicoes:
            r.pop("_data", None)

    def sessoes(self):
        minimo = min(self.anos)
        passadas, futuras = [], []
        for s in self.paginar("sessao", {}):
            iso = so_data(s.get("data"))
            if not iso:
                continue
            ano = int(iso[:4])
            if ano < minimo:
                break
            if ano not in self.anos:
                continue
            (futuras if iso > self.coleta else passadas).append(s)
            if len(passadas) > self.limite_sessoes:
                self.atingiu.add("sessoes")
                break
        passadas = passadas[:self.limite_sessoes]
        futuras = futuras[-self.limite_sessoes:]
        self.r_sessoes = [self.sessao(s) for s in sorted(passadas + futuras, key=lambda s: (data_hora(s["data"]), s["id"]))]

    def sessao(self, s):
        tipo = (s.get("tipo") or "").strip()
        iso = so_data(s["data"])
        return {"id": s["id"], "url": f"{self.site}/sessoes.aspx", "titulo": (s.get("descricao") or "").strip() or f"Sessão {tipo} {s.get('numero')}",
                "data": iso, "hora": (s.get("horario") or "").strip() or None, "tipo": tipo, "categoria": "plenaria", "comissao": None,
                "futura_na_coleta": iso > self.coleta, "video": None}


def carregar_config(caminho):
    with open(caminho, encoding="utf-8") as f:
        cfg = json.load(f)
    url = (cfg.get("camara") or {}).get("camara_sem_papel_url")
    if not isinstance(url, str) or not re.match(r"https?://[^/\s]+", url):
        raise ColetaErro("camara.camara_sem_papel_url ausente ou inválido no config (ex.: https://camara.exemplo.invalid)")
    cfg["camara"]["camara_sem_papel_url"] = re.sub(r"/api/?$", "", url.strip().rstrip("/"))
    date.fromisoformat(cfg["data_coleta"])
    return cfg


def principal(argv=None):
    ap = argparse.ArgumentParser(description='Coletor para câmaras que usam a plataforma "Câmara sem Papel"')
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de proposições (padrão 200)")
    ap.add_argument("--limite-sessoes", type=int, default=15, help="máximo de sessões passadas e de sessões futuras")
    ap.add_argument("--max-requisicoes", type=int, default=150)
    a = ap.parse_args(argv)
    try:
        cfg = carregar_config(a.config)
    except ColetaErro as e:
        sys.exit(f"config inválido: {e}")
    anos = a.anos or cfg["anos"]
    if not set(anos) <= set(cfg["anos"]):
        sys.exit("--anos deve estar contido em anos do config")
    raiz = os.path.dirname(os.path.abspath(a.config))
    cli = Cliente(cfg["camara"]["camara_sem_papel_url"], os.path.join(raiz, "dados", "bruto"), max_requisicoes=a.max_requisicoes)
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
    print("aviso: presenças, pautas, comissões e votos não são publicados pela API: arquivos gravados vazios")


if __name__ == "__main__":
    principal()
