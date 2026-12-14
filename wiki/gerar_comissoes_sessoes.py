#!/usr/bin/env python3
"""Gera a raiz `comissoes-e-sessoes`: comissoes (membros, reunioes), sessoes plenarias (presenca, pauta, resultado) e votos nominais se a coleta os trouxer.

Uso: python3 wiki/gerar_comissoes_sessoes.py   (le dados/tratado; sem rede)
"""
import re
import sys
import unicodedata

import comum as C
from comum import esc, wl, url_macro, url_camara, tabela, br, milhar, paginar, rodape

STOP = {"de", "da", "do", "dos", "das", "e", "a"}
ANOS = C.ANOS


def _norm(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def d_comissao(nome):
    toks = [t for t in C.ascii_slug(nome).split("-") if t not in STOP]
    return "comissao-" + "-".join(t for i, t in enumerate(toks) if not (i == 0 and t == "comissao"))


def eh_comissao(s):
    return s["categoria"] == "comissao"


def d_sessao(s):
    base = f"sessao-{s['data']}-{C.ascii_slug(s['tipo'])}"
    return base if s["id"] == _primeiro[base] else f"{base}-{s['id']}"


_primeiro = {}


def _indexar(sessoes):
    for s in sorted(sessoes, key=lambda s: (s["data"], str(s["id"]))):
        if not eh_comissao(s):
            _primeiro.setdefault(f"sessao-{s['data']}-{C.ascii_slug(s['tipo'])}", s["id"])


_indexar(C.J("sessoes"))


def casar_comissao(s, canon):
    t = _norm(s.get("comissao") or s["titulo"])
    achados = [c for c in canon if _norm(c) in t]
    if not achados:
        return None
    return max(achados, key=len)


def autoria_pauta(r, nomes):
    cats = (r["autor_categorias"] or "").split(";")
    out = [nomes[i] for i in (r["autores_vereadores_ids"] or "").split(";") if i in nomes]
    if "executivo" in cats:
        out.append("Poder Executivo")
    if "mesa_diretora" in cats:
        out.append("Mesa Diretora")
    if "comissao" in cats:
        out.append(r["autoria_original"])
    return ", ".join(sorted(set(out), key=C.ascii_slug))


def item_materia(r, nomes, votos_por_votacao):
    l = [f"* {esc(r['materia'])}" + (f" - Resultado: {esc(r['resultado'])}" if r["resultado"] else "") + " +"]
    a = autoria_pauta(r, nomes)
    if a:
        l.append(f"Autoria na Câmara: {esc(a)} +")
    if r["ementa"]:
        l.append(f"Ementa: {esc(r['ementa'])} +")
    vs = votos_por_votacao.get(r["votacao_id"]) if r["votacao_id"] else None
    if vs:
        txt = "; ".join(f"{esc(n)}: {esc(v)}" for n, v in sorted(vs, key=lambda x: C.ascii_slug(x[0])))
        l.append(f"Votos nominais publicados pela Câmara: {txt} +")
    l.append(url_macro(url_camara(r["documento_url"]), "Ver a matéria na Câmara") if r["documento_url"] else "Sem link da matéria na pauta.")
    return "\n".join(l)


def tabela_presenca(linhas, nomes):
    rows = sorted(((nomes.get(r["vereador_id"], r["nome_completo"]), r["situacao"]) for r in linhas), key=lambda x: C.ascii_slug(x[0]))
    return tabela(["Vereador", "Registro da Câmara"], [[wl(f"vereador-{C.ascii_slug(n)}", n) if n in nomes.values() else esc(n), esc(st)] for n, st in rows], "3,2")


def presenca_texto(linhas, nomes):
    por = {}
    for r in linhas:
        por.setdefault(r["situacao"], []).append(nomes.get(r["vereador_id"], r["nome_completo"]))
    return "; ".join(f"{esc(k)}: {esc(', '.join(sorted(v, key=C.ascii_slug)))}" for k, v in sorted(por.items()))


def montar():
    w = C.Wiki("comissoes_sessoes", ["comissoes", "sessoes"])
    vers = C.J("vereadores")
    nomes = {v["id"]: v["nome_parlamentar"] for v in vers}
    sessoes = sorted(C.J("sessoes"), key=lambda s: (s["data"], str(s["id"])))
    pres = {}
    for r in C.J("presencas"):
        if r["vereador_id"]:
            pres.setdefault(r["sessao_id"], []).append(r)
    pauta = {}
    for r in C.J("pautas"):
        pauta.setdefault(r["sessao_id"], []).append(r)
    try:
        votos = C.J("votos")
    except FileNotFoundError:
        votos = []
    vv = {}
    for x in votos:
        vv.setdefault(x["votacao_id"], []).append((nomes.get(x["vereador_id"]) or x["parlamentar"], x["voto"]))
    comis = C.J("comissoes")
    canon = sorted({c["comissao"] for c in comis})
    tipo_c = {c["comissao"]: c["tipo_comissao"] for c in comis}
    dc = {n: d_comissao(n) for n in canon}
    if len(set(dc.values())) != len(dc):
        sys.exit("d de comissao repetido")
    for a in dc.values():
        for b in dc.values():
            if a != b and b.startswith(a + "-"):
                sys.exit(f"d de comissao e prefixo de outro: {a}/{b}")

    plen = [s for s in sessoes if not eh_comissao(s)]
    reun = {n: [] for n in canon}
    sem = []
    for s in sessoes:
        if eh_comissao(s):
            c = casar_comissao(s, canon)
            (reun[c] if c else sem).append(s)
    if sem:
        sys.exit(f"reuniões de comissão sem comissão identificada: {[s['titulo'] for s in sem]}")

    # --- paginas de comissao
    for nome in canon:
        d = dc[nome]
        membros = [c for c in comis if c["comissao"] == nome]
        linhas = []
        for c in sorted(membros, key=lambda c: (c["ano_referencia"], C.ascii_slug(nomes.get(c["vereador_id"], c["membro"])))):
            vn = nomes.get(c["vereador_id"])
            quem = wl(f"vereador-{C.ascii_slug(vn)}", vn) if vn else esc(c["membro"])
            sit = "Em exercício" if c["lista"] == "em_exercicio" else "Atuou no ano" + (f" (de {br(c['inicio'])} a {br(c['fim'])})" if c["inicio"] and c["fim"] else "")
            linhas.append([str(c["ano_referencia"]), esc(c["cargo"]), quem, esc(sit)])
        por_ano = {a: [s for s in reun[nome] if s["data"].startswith(str(a))] for a in ANOS}
        corpo = [f"{esc(tipo_c[nome])}. Dados oficiais da {C.NOME_CAMARA}, coletados em {C.data_coleta()}; composição conforme a página de comissões da Câmara e reuniões listadas em {C.ANOS_TEXTO}.",
                 "== Membros por ano", "A Câmara lista os membros em exercício e os que atuaram em algum momento do ano. Ordem alfabética dentro de cada ano.",
                 tabela(["Ano", "Cargo", "Vereador", "Situação"], linhas, "1,2,3,3") if linhas else "A coleta não trouxe membros.",
                 "== Reuniões listadas pela Câmara"]
        subs = []
        for a in ANOS:
            if not por_ano[a]:
                continue
            ds = montar_reunioes(w, f"{d}-reunioes-{a}", nome, a, por_ano[a], pres, pauta, nomes, vv, d)
            subs.append(f"* {wl(ds[0], f'Reuniões de {a}')} ({len(por_ano[a])})")
        corpo += subs or [f"A Câmara não listou reuniões desta comissão em {C.ANOS_TEXTO}."]
        corpo.append(f"Veja também: {wl('comissoes-e-sessoes', 'Comissões e sessões')} - {wl('vereadores', 'Vereadores')}")
        corpo.append(rodape())
        w.guarda(d, nome, f"Membros por ano e reuniões de {C.ANOS_TEXTO} da {nome}, com dados oficiais da {C.NOME_CAMARA}. Sem nota nem interpretação.", "\n\n".join(corpo))

    # --- sessoes plenarias
    for a in ANOS:
        do_ano = [s for s in plen if s["data"].startswith(str(a))]
        linhas = []
        for s in sorted(do_ano, key=lambda s: (s["data"], str(s["id"])), reverse=True):
            montar_sessao(w, s, pres, pauta, nomes, vv)
            futura = s["futura_na_coleta"]
            cont = {}
            for r in pres.get(s["id"], []):
                cont[r["situacao"]] = cont.get(r["situacao"], 0) + 1
            txt = "pauta futura" if futura else (", ".join(f"{esc(k)}: {n}" for k, n in sorted(cont.items())) or "sem lista")
            linhas.append([esc(br(s["data"])), wl(d_sessao(s), s["titulo"]), esc(s["tipo"]), txt, str(len(pauta.get(s["id"], [])))])
        if not do_ano:
            continue
        corpo = [f"Sessões plenárias de {a} listadas pela {C.NOME_CAMARA} (dados coletados em {C.data_coleta()}). Cada sessão tem a presença registrada, as matérias da pauta e o resultado oficial. "
                 "Reuniões de comissão ficam nas páginas de cada comissão. Mais recentes primeiro.",
                 tabela(["Data", "Sessão", "Tipo", "Presença registrada", "Matérias"], linhas, "1,5,1,3,1"),
                 f"Veja também: {wl('comissoes-e-sessoes', 'Comissões e sessões')}", rodape()]
        w.guarda(f"sessoes-plenarias-{a}", f"Sessões plenárias de {a}", f"{len(do_ano)} sessões plenárias de {a} da {C.NOME_CAMARA}, com presença, pauta e resultado oficiais e link. Sem interpretação.", "\n\n".join(corpo))

    # --- raiz
    n_vot = len({x["votacao_id"] for x in votos})
    n_reun = sum(len(v) for v in reun.values())
    corpo = [f"Dados oficiais da {C.NOME_CAMARA} sobre comissões e sessões, coletados em {C.data_coleta()}; cobertura {C.ANOS_TEXTO}.{C.AVISO_AMOSTRA} Termos: {url_macro(C.URL_GLOSSARIO, 'Glossário')}.",
             "== Comissões (ordem alfabética)"]
    for nome in sorted(canon, key=C.ascii_slug):
        corpo.append(f"* {wl(dc[nome], nome)} - {esc(tipo_c[nome])}; reuniões listadas: {len(reun[nome])}")
    corpo.append("== Sessões plenárias")
    for a in ANOS:
        n = sum(1 for s in plen if s["data"].startswith(str(a)))
        if n:
            corpo.append(f"* {wl(f'sessoes-plenarias-{a}', f'Sessões plenárias de {a}')} ({n})")
    corpo += ["== O que as páginas mostram",
              "Para cada sessão plenária: tipo, data, hora, a chamada registrada pela Câmara (Presente, Ausente, Ausência justificada), as matérias da pauta com autoria e o resultado oficial (por exemplo Aprovado), com link. "
              "Para cada comissão: membros por ano, com cargo e período quando a Câmara informa, e as reuniões listadas.",
              "== O que não mostram",
              "Não há nota nem comparação. O resultado de uma matéria é o que a Câmara registra, e este projeto não interpreta. Não deduzimos voto de ninguém.",
              "== Votos nominais",
              (f"Nos dados atuais a Câmara publicou votos com o nome do vereador em {n_vot} votações; estão nas páginas das sessões e dos vereadores, exatamente como a Câmara os mostra."
               if n_vot else
               "Nos dados atuais não há votos nominais publicados pela Câmara. Se a Câmara os publicar, eles entrarão como dado oficial, sem interpretação."),
              "== Fonte",
              f"{url_macro(C.URL_SESSOES, 'Sessões no site da Câmara')} e {url_macro(C.URL_COMISSOES, 'comissões no site da Câmara')}.",
              f"Veja também: {wl('vereadores', 'Vereadores')} - {wl('prefeito', C.TITULO_EXECUTIVO)}",
              rodape(raiz=True)]
    w.guarda("comissoes-e-sessoes", "Comissões e sessões", f"Comissões, membros, sessões plenárias com presença, pauta e resultado oficial da {C.NOME_CAMARA}, {C.ANOS_TEXTO}. Projeto independente e não oficial.",
             "\n\n".join(corpo))
    return w


def montar_reunioes(w, d, nome, ano, lista, pres, pauta, nomes, vv, d_comissao_):
    itens = []
    for s in sorted(lista, key=lambda s: (s["data"], str(s["id"])), reverse=True):
        sec = f"{br(s['data'])} {s['hora'] or ''} - {s['titulo']}".replace("  ", " ")
        meta = [f"Tipo: {esc(s['tipo'])} +"]
        if s["futura_na_coleta"]:
            meta.append("Reunião posterior à data da coleta: só pauta, sem presença nem resultado. +")
        else:
            lp = pres.get(s["id"], [])
            meta.append(f"Presença registrada: {presenca_texto(lp, nomes)} +" if lp else "A Câmara não listou presença. +")
        meta.append(url_macro(url_camara(s["url"]), "Ver a reunião na Câmara"))
        itens.append((sec, "\n".join(meta) + "\n"))
        for r in sorted(pauta.get(s["id"], []), key=lambda r: (r["bloco"] != "apresentacao", r["ordem"])):
            itens.append((sec, item_materia(r, nomes, vv)))
    cab = (f"Reuniões de {esc(nome)} em {ano} listadas pela {C.NOME_CAMARA} (dados coletados em {C.data_coleta()}), com a presença registrada e as matérias da pauta. "
           f"Mais recentes primeiro. Volta: {wl(d_comissao_, nome)}.")
    return paginar(w, d, f"{nome}: reuniões de {ano}", f"{len(lista)} reuniões de {ano} da {nome}, com presença e pauta oficiais da {C.NOME_CAMARA} e link. Sem interpretação.", cab, itens)


def montar_sessao(w, s, pres, pauta, nomes, vv):
    d = d_sessao(s)
    cab = [f"Tipo: {esc(s['tipo'])}. Data: {br(s['data'])}" + (f", às {esc(s['hora'])}" if s["hora"] else "") + ". "
           f"{url_macro(url_camara(s['url']), 'Página da sessão na Câmara')}." + (f" {url_macro(s['video'], 'Vídeo')}." if s["video"] else ""),
           f"Dados oficiais da {C.NOME_CAMARA}, coletados em {C.data_coleta()}."]
    if s["futura_na_coleta"]:
        cab.append("Sessão posterior à data da coleta: só a pauta, sem presença nem resultado.")
    else:
        lp = pres.get(s["id"], [])
        cab.append("== Presença (chamada registrada pela Câmara)")
        cab.append(tabela_presenca(lp, nomes) if lp else "A Câmara não listou presença nesta sessão.")
    linhas = pauta.get(s["id"], [])
    itens = []
    for bloco, rot in (("apresentacao", "Matérias apresentadas"), ("discussao_votacao", "Matérias em discussão e votação")):
        for r in sorted((x for x in linhas if x["bloco"] == bloco), key=lambda r: r["ordem"]):
            itens.append((rot, item_materia(r, nomes, vv)))
    if not itens:
        cab.append("A pauta desta sessão não lista matérias.")
    cab.append(f"Resultado é o que a Câmara registra para cada matéria; este projeto não interpreta. Volta: {wl('sessoes-plenarias-' + s['data'][:4], 'Sessões plenárias de ' + s['data'][:4])}.")
    paginar(w, d, f"{br(s['data'])} - {s['titulo']}",
            f"Sessão {s['tipo'].lower()} de {br(s['data'])}: presença, matérias da pauta e resultado oficial da {C.NOME_CAMARA}, com link. Sem interpretação.",
            "\n\n".join(cab), itens)


def main():
    montar().escrever()


if __name__ == "__main__":
    main()
