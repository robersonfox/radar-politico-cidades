#!/usr/bin/env python3
"""Coletor para câmaras que usam o SAGL (Interlegis) com a API JSON pública de dados abertos. Só biblioteca padrão.

Uso: python3 coletor/sagl.py --config <caminho do cidade.config.json> [--anos 2026] [--limite 200]
                              [--limite-sessoes 15] [--limite-normas 30] [--limite-comissoes 30] [--detalhar]
Lê `camara.sagl_url` (ou `camara.url_base`), `anos` e `data_coleta` do config e grava, relativo à pasta do config,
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
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapl import USER_AGENT, ColetaErro, gravar, grupo_da_materia, norm, slug, tipo_da_reuniao  # noqa: E402

sys.dont_write_bytecode = True
PAGE_SIZE = 100
MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
         "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
ROTA_VOTOS = "@@votacao_nominal_materias_relatorio_json"


def limpa(texto):
    return " ".join((texto or "").split())


def sem_tags(texto):
    return limpa(html.unescape(re.sub(r"<[^>]+>", " ", texto or "")))


def data_extenso(texto):
    m = re.match(r"\s*(\d{1,2}) de ([a-zç]+) de (\d{4})", norm(texto).lower())
    if not m or m.group(2) not in MESES:
        return None
    return f"{m.group(3)}-{MESES[m.group(2)]:02d}-{int(m.group(1)):02d}"


def data_br(texto):
    m = re.match(r"\s*(\d{2})/(\d{2})/(\d{4})", texto or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def hora(texto):
    m = re.match(r"\s*(\d{1,2})[h:](\d{2})", texto or "")
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else None


def numero_do_titulo(titulo):
    m = re.search(r"n[ºo°]\s*(\d+)\s*/\s*\d{4}", titulo or "")
    return int(m.group(1)) if m else None


def partilha(falta, restantes):
    return max(1, -(-falta // max(restantes, 1)))


def categoria_do_autor(nome, descricao=""):
    n = norm(f"{nome} {descricao}")
    if "EXECUTIV" in n or "PREFEIT" in n:
        return "executivo"
    if "MESA DIRETORA" in n:
        return "mesa_diretora"
    if "COMISSAO" in n:
        return "comissao"
    return "outro"


def situacao_da_materia(detalhe):
    tramites = detalhe.get("processing") or []
    ultimo = next((t for t in tramites if t.get("last")), tramites[0] if tramites else None)
    return limpa(ultimo.get("title")) if ultimo else ""


def presencas_da_agenda(agenda):
    for chave in ("presenca_abertura", "presenca_ordem_dia", "presenca_encerramento"):
        bloco = agenda.get(chave) or {}
        if any(bloco.get(k) for k in ("presentes", "faltas", "ausencias_justificadas")):
            saida = []
            for k, situacao in (("presentes", "Presente"), ("faltas", "Ausente"), ("ausencias_justificadas", "Ausência justificada")):
                saida += [(p["cod_parlamentar"], p["nom_parlamentar"], situacao) for p in bloco.get(k) or []]
            return saida
    return []


class Cliente:
    def __init__(self, base, pasta_bruto, pausa=2.0, max_requisicoes=300, abrir=None, dormir=time.sleep):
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
        url = f"{self.base}/{path.strip('/')}" + ("?" + consulta if consulta else "")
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
        try:
            dados = json.loads(corpo)
        except ValueError:
            raise ColetaErro(f"resposta que não é JSON em {path}: a coleta para neste ponto")
        with open(arq, "w", encoding="utf-8") as f:
            f.write(corpo)
        return dados


class Coleta:
    def __init__(self, cli, cfg, anos, limite=200, limite_sessoes=15, limite_normas=30, limite_comissoes=30, detalhar=False):
        self.c = cli
        self.cfg = cfg
        self.anos = anos
        self.limite = limite
        self.limite_sessoes = limite_sessoes
        self.limite_normas = limite_normas
        self.limite_comissoes = limite_comissoes
        self.detalhar = detalhar
        self.coleta = cfg["data_coleta"]
        self.base = cfg["camara"]["sagl_url"].rstrip("/")
        self.avisos = []
        self.atingiu = set()

    def tratar(self):
        self.vereadores()
        self.proposicoes()
        self.normas()
        self.sessoes()
        self.comissoes()
        return {"vereadores": self.r_vereadores, "proposicoes": self.r_proposicoes, "sessoes": self.r_sessoes,
                "presencas": self.r_presencas, "pautas": self.r_pautas, "comissoes": self.r_comissoes, "votos": self.r_votos}

    def cobertura(self):
        amostra = not set(self.cfg["anos"]) <= set(self.anos) or bool(self.atingiu)
        return {"anos_coletados": sorted(self.anos), "amostra": amostra,
                "limites": {"materias": self.limite, "sessoes": self.limite_sessoes, "normas": self.limite_normas,
                            "comissoes": self.limite_comissoes}}

    def vereadores(self):
        d = self.c.get("@@vereadores", {"op": "init"})
        grupos = d.get("grupos")
        if not isinstance(grupos, dict):
            raise ColetaErro("resposta de @@vereadores sem 'grupos': a versão do SAGL pode exigir ajuste do conector")
        self.r_vereadores = []
        self.por_cod, self.por_nome = {}, {}
        for grupo in ("titulares", "suplentes", "inativos"):
            for p in grupos.get(grupo) or []:
                if str(p["id"]) in self.por_cod:
                    continue
                reg = {"id": f"vereador-{p['id']}", "nome_parlamentar": p["nom_parlamentar"], "partido": p.get("partido_sigla") or "",
                       "url": p.get("parlamentar_href") or ""}
                self.r_vereadores.append(reg)
                self.por_cod[str(p["id"])] = reg
                for campo in ("nom_parlamentar", "nom_completo", "nome_exibicao"):
                    if p.get(campo):
                        self.por_nome.setdefault(norm(p[campo]), reg)

    def autor(self, nome, descricao=""):
        reg = self.por_nome.get(norm(nome))
        if reg:
            return {"original": nome, "categoria": "vereador", "vereador_id": reg["id"]}
        return {"original": nome, "categoria": categoria_do_autor(nome, descricao), "vereador_id": None}

    @staticmethod
    def origem(autores):
        return "Executivo" if any(a["categoria"] == "executivo" for a in autores) else "Legislativo"

    def proposicoes(self):
        c = self.c
        tipos = [(t["id"], t["title"]) for t in c.get("@@materias")["filtros"]["tipo"]]
        combos = [(ano, tid, rotulo) for ano in self.anos for tid, rotulo in tipos]
        self.r_proposicoes = []
        for i, (ano, tid, rotulo) in enumerate(combos):
            falta = self.limite - len(self.r_proposicoes)
            if falta <= 0:
                break
            cota = partilha(falta, len(combos) - i)
            itens, pagina = [], 1
            while True:
                r = c.get("@@materias", {"ano": ano, "tipo": tid, "page": pagina, "page_size": min(PAGE_SIZE, cota)})
                itens += r["items"]
                if len(itens) >= cota or not r["pagination"].get("has_next"):
                    break
                pagina += 1
            if len(itens) > cota or r["pagination"].get("has_next"):
                self.atingiu.add("materias")
            for it in itens[:cota]:
                self.r_proposicoes.append(self.proposicao(it, tid, rotulo, ano))
        if len(self.r_proposicoes) >= self.limite:
            self.atingiu.add("materias")
        if not self.detalhar:
            self.avisos.append("situação das proposições vazia: use --detalhar para ler a última tramitação de cada matéria (1 requisição por matéria)")

    def proposicao(self, it, tid, rotulo, ano):
        autores = [self.autor(a["title"], a.get("description") or "") for a in it.get("authorship") or []]
        situacao = situacao_da_materia(self.c.get(f"@@materias/{it['id']}")) if self.detalhar else ""
        return {"id": it["id"], "grupo": grupo_da_materia(rotulo), "subtipo": slug(rotulo), "subtipo_rotulo": rotulo, "titulo": it["title"],
                "numero": numero_do_titulo(it["title"]), "ano_listagem": ano, "data_protocolo": (it.get("date") or "")[:10] or None,
                "situacao": situacao, "autores": autores, "ementa": limpa(it.get("description")),
                "url": it.get("remoteUrl") or f"{self.base}/consultas/materia/materia_mostrar_proc?cod_materia={it['id']}",
                "origem": self.origem(autores)}

    def normas(self):
        c = self.c
        tipos = [(t["id"], t["title"]) for t in c.get("@@normas")["filtros"]["tipo"]]
        combos = [(ano, tid, rotulo) for ano in self.anos for tid, rotulo in tipos]
        escolhidas = []
        for i, (ano, tid, rotulo) in enumerate(combos):
            falta = self.limite_normas - len(escolhidas)
            if falta <= 0:
                break
            cota = partilha(falta, len(combos) - i)
            itens = c.get("@@normas", {"ano": ano, "tipo": tid})["items"]
            if len(itens) > cota:
                self.atingiu.add("normas")
            escolhidas += [(it, rotulo) for it in itens[:cota]]
        if len(escolhidas) >= self.limite_normas:
            self.atingiu.add("normas")
        sem_origem = 0
        for it, rotulo in escolhidas:
            det = c.get(f"@@normas/{it['id']}")
            origens = det.get("materia") or []
            autores = [self.autor(a["title"]) for m in origens for a in m.get("autoria") or []]
            if not origens:
                sem_origem += 1
            self.r_proposicoes.append({
                "id": f"norma-{it['id']}", "grupo": "norma", "subtipo": slug(rotulo), "subtipo_rotulo": rotulo, "titulo": it["title"],
                "numero": int(it["numNorma"]) if str(it.get("numNorma", "")).isdigit() else None, "ano_listagem": it["anoNorma"],
                "data_protocolo": data_br(it.get("dataNormaBr")), "situacao": limpa(det.get("status")), "autores": autores,
                "ementa": limpa(it.get("ementa") or it.get("description")), "url": it.get("urlConsulta") or it.get("uri_consulta_publica") or "",
                "origem": self.origem(autores)})
        if sem_origem:
            self.avisos.append(f"{sem_origem} norma(s) sem matéria de origem: origem registrada como Legislativo por falta de dado")

    def lista_plenarias(self):
        plenarias, completo = [], True
        for ano in sorted(self.anos, reverse=True):
            pagina = 1
            while True:
                d = self.c.get("@@calendario_sessao", {"op": "init", "ano_sessao_sel": ano, "ordem_data": "desc", "page": pagina})
                for it in d["items"]:
                    data = data_extenso(it.get("data_extenso"))
                    if data is None:
                        self.avisos.append(f"sessão {it.get('cod_sessao_plen')} sem data reconhecida: ignorada")
                    elif data <= self.coleta:
                        plenarias.append((data, it))
                tem_mais = d["pagination"].get("has_next")
                if len(plenarias) >= self.limite_sessoes:
                    completo = not tem_mais and ano == min(self.anos) and len(plenarias) == self.limite_sessoes
                    break
                if not tem_mais:
                    break
                pagina += 1
            if len(plenarias) >= self.limite_sessoes:
                break
        if not completo:
            self.atingiu.add("sessoes")
        plenarias.sort(key=lambda x: (x[0], x[1]["cod_sessao_plen"]))
        return plenarias[-self.limite_sessoes:]

    def sessoes(self):
        plenarias = self.lista_plenarias()
        self.r_sessoes, self.r_presencas, self.r_pautas, self.r_votos = [], [], [], []
        votacoes = {}
        for data, it in plenarias:
            sid = it["cod_sessao_plen"]
            self.r_sessoes.append({
                "id": sid, "url": it.get("title_link") or f"{self.base}/consultas/sessao_plenaria/agenda_sessao_plen_mostrar_proc?cod_sessao_plen={sid}", "titulo": sem_tags(it.get("titulo_html")), "data": data,
                "hora": hora(it.get("hora_inicio")), "tipo": it.get("nom_sessao_tipo") or "Reunião", "categoria": "plenaria",
                "comissao": None, "futura_na_coleta": False, "video": (it.get("actions") or {}).get("video") or None})
            agenda = self.c.get("@@agenda_sessao", {"cod_sessao_plen": sid})
            for cod, nome, situacao in presencas_da_agenda(agenda):
                reg = self.por_cod.get(str(cod))
                self.r_presencas.append({"sessao_id": sid, "vereador_id": reg["id"] if reg else None, "nome_completo": nome, "situacao": situacao})
            for bloco, chave in (("apresentacao", "expediente"), ("discussao_votacao", "ordem_dia")):
                for item in sorted(agenda.get(chave) or [], key=lambda i: i.get("num_ordem") or 0):
                    linha = self.pauta(sid, bloco, item)
                    self.r_pautas.append(linha)
                    if linha["votacao_id"] is not None:
                        votacoes[linha["votacao_id"]] = (sid, linha["materia"], data)
        self.votos(votacoes)
        self.avisos.append("presença: lida do primeiro registro da sessão que traz lista (abertura, ordem do dia ou encerramento), como a câmara publica")

    def pauta(self, sid, bloco, item):
        titulo = f"{item['des_tipo_materia']} nº {item['num_ident_basica']}/{item['ano_ident_basica']}" if item.get("des_tipo_materia") \
            else limpa(item.get("enunciado") or item.get("txt_observacao"))
        autores = [self.autor(a["nom_autor_join"]) for a in item.get("autores") or []]
        votacao = item.get("votacao")
        links = item.get("links_sumula") or []
        if links and links[0].get("path"):
            caminho = links[0]["path"]
        elif item.get("cod_materia") is not None:
            caminho = f"/consultas/materia/materia_mostrar_proc?cod_materia={item['cod_materia']}"
        else:
            caminho = None
        return {"sessao_id": sid, "bloco": bloco, "ordem": item.get("num_ordem") or 0, "materia": titulo,
                "resultado": limpa(votacao.get("nom_resultado")) or None if votacao else None,
                "autoria_original": ", ".join(a["original"] for a in autores),
                "autores_vereadores_ids": ";".join(a["vereador_id"] for a in autores if a["vereador_id"]),
                "autor_categorias": ";".join(sorted({a["categoria"] for a in autores})),
                "ementa": limpa(item.get("txt_ementa") or item.get("txt_observacao")) or None,
                "documento_url": self.base + caminho if caminho else None, "votacao_id": votacao.get("cod_votacao") if votacao else None}

    def votos(self, votacoes):
        pendentes = dict(votacoes)
        for ano in sorted({v[2][:4] for v in votacoes.values()}, reverse=True):
            menor = min(v[2] for v in votacoes.values() if v[2][:4] == ano)
            pagina = 1
            while True:
                r = self.c.get(ROTA_VOTOS, {"ano": ano, "format": "json", "pagina": pagina})
                if r.get("pagina") != pagina:
                    self.avisos.append(f"votos {ano}: a API não paginou como esperado; leitura interrompida na página {pagina}")
                    break
                for it in r.get("itens") or []:
                    alvo = pendentes.pop(it["cod_votacao"], None)
                    if alvo is None:
                        continue
                    for v in it.get("votos") or []:
                        reg = self.por_nome.get(norm(v["nom_parlamentar"]))
                        self.r_votos.append({"sessao_id": alvo[0], "votacao_id": it["cod_votacao"], "materia": alvo[1],
                                             "vereador_id": reg["id"] if reg else None, "parlamentar": v["nom_parlamentar"], "voto": v["voto"]})
                faltam_no_ano = any(v[2][:4] == ano for v in pendentes.values())
                ordenado = r.get("ordenar") == "data" and r.get("direcao") == "desc"
                ultima = data_br((r.get("itens") or [{}])[-1].get("data")) if r.get("itens") else None
                if not faltam_no_ano or pagina >= (r.get("total_paginas") or 1) or (ordenado and ultima and ultima < menor):
                    break
                pagina += 1
        if not self.r_votos:
            self.avisos.append("nenhum voto nominal encontrado na amostra: votos.json vazio")

    def comissoes(self):
        c = self.c
        lista = c.get("@@comissoes")["items"]
        if len(lista) > self.limite_comissoes:
            self.atingiu.add("comissoes")
        self.r_comissoes, reunioes = [], []
        for cm in lista[:self.limite_comissoes]:
            d = c.get(f"@@comissoes/{cm['id']}")
            periodo = next((p for p in d.get("composicao_periodos") or [] if p["id"] == d.get("composicao_periodo_effective")), None)
            if not periodo:
                continue
            nome, tipo = d["title"], d.get("tipo") or ""
            for ano in self.anos:
                if int(periodo["start"][:4]) <= ano <= int(periodo["end"][:4]):
                    for m in d.get("items") or []:
                        reg = self.por_cod.get(str(m["id"]))
                        em_exercicio = periodo["end"] >= self.coleta and bool(m.get("ativo")) and not m.get("dat_desligamento")
                        self.r_comissoes.append({
                            "ano_referencia": ano, "comissao": nome, "tipo_comissao": tipo, "lista": "em_exercicio" if em_exercicio else "atuou_no_ano",
                            "cargo": m.get("cargo") or "", "membro": m["nom_parlamentar"], "vereador_id": reg["id"] if reg else None,
                            "inicio": data_br(m.get("dat_designacao")), "fim": data_br(m.get("dat_desligamento"))})
            for r in (d.get("reunioes") or {}).get("items") or []:
                if r.get("data") and r["data"][:4] in {str(a) for a in self.anos} and r["data"] <= self.coleta:
                    reunioes.append((r["data"], r, cm["id"], nome))
        conhecidas = {r["comissao"] for r in self.r_comissoes}
        descartadas = len([x for x in reunioes if x[3] not in conhecidas])
        reunioes = sorted((x for x in reunioes if x[3] in conhecidas), key=lambda x: (x[0], x[1]["id"]))
        if len(reunioes) > self.limite_sessoes:
            self.atingiu.add("sessoes")
        for data, r, cid, nome in reunioes[-self.limite_sessoes:]:
            self.r_sessoes.append({
                "id": f"reuniao-{r['id']}", "url": f"{self.base}/consultas/comissao/comissao_ficha?cod_comissao={cid}",
                "titulo": f"{limpa(r['title'])} - {nome}", "data": data, "hora": hora(r.get("hora_abertura")), "tipo": tipo_da_reuniao(r["title"]),
                "categoria": "comissao", "comissao": nome, "futura_na_coleta": False, "video": None})
        if descartadas:
            self.avisos.append(f"{descartadas} reunião(ões) de comissão descartada(s): comissão sem composição nos anos coletados")
        self.avisos.append("comissões: só a composição do período atual que o SAGL devolve; anos fora desse período ficam sem membros")


def carregar_config(caminho):
    with open(caminho, encoding="utf-8") as f:
        cfg = json.load(f)
    camara = cfg.get("camara") or {}
    url = camara.get("sagl_url") or camara.get("url_base")
    if not isinstance(url, str) or not re.match(r"https?://[^/\s]+", url):
        raise ColetaErro("camara.sagl_url (ou camara.url_base) ausente ou inválido no config (ex.: https://camara.exemplo.invalid)")
    cfg["camara"]["sagl_url"] = url.strip().rstrip("/")
    date.fromisoformat(cfg["data_coleta"])
    return cfg


def principal(argv=None):
    ap = argparse.ArgumentParser(description="Coletor para câmaras que usam o SAGL com API de dados abertos")
    ap.add_argument("--config", required=True)
    ap.add_argument("--anos", type=int, nargs="+", help="subconjunto dos anos do config")
    ap.add_argument("--limite", type=int, default=200, help="máximo de matérias (padrão 200)")
    ap.add_argument("--limite-sessoes", type=int, default=15, help="máximo de sessões plenárias e de reuniões de comissão")
    ap.add_argument("--limite-normas", type=int, default=30)
    ap.add_argument("--limite-comissoes", type=int, default=30)
    ap.add_argument("--detalhar", action="store_true", help="lê a última tramitação de cada matéria para preencher a situação (1 requisição por matéria)")
    ap.add_argument("--max-requisicoes", type=int, default=300)
    a = ap.parse_args(argv)
    cfg = carregar_config(a.config)
    anos = a.anos or cfg["anos"]
    if not set(anos) <= set(cfg["anos"]):
        sys.exit("--anos deve estar contido em anos do config")
    raiz = os.path.dirname(os.path.abspath(a.config))
    cli = Cliente(cfg["camara"]["sagl_url"], os.path.join(raiz, "dados", "bruto"), max_requisicoes=a.max_requisicoes)
    col = Coleta(cli, cfg, anos, a.limite, a.limite_sessoes, a.limite_normas, a.limite_comissoes, a.detalhar)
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
