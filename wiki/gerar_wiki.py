#!/usr/bin/env python3
"""Gera a raiz `vereadores` e as paginas de cada vereador (proposicoes por tipo e ano, presenca, votos nominais se os dados trouxerem).

Uso: python3 wiki/gerar_wiki.py   (le dados/tratado; nao usa rede; grava saida/wiki/entradas e saida/wiki/eventos)
"""
import re
import sys

import comum as C
import habilidades
from comum import esc, wl, url_macro, url_camara, tabela, br, milhar, paginar, item_proposicao, chave_data, rodape

ANOS = C.ANOS
# grupos de proposicao pelo campo `grupo` dos dados: (grupo, sufixo do d, nome, por_ano)
GRUPOS = [
    ("indicacao", "indicacoes", "Indicações", True),
    ("mocao", "mocoes", "Moções", False),
    ("projeto", "projetos", "Projetos", False),
    ("norma", "leis-e-normas", "Leis e outras normas", False),
]


def d_vereador(v):
    return "vereador-" + C.ascii_slug(v["nome_parlamentar"])


def montar():
    w = C.Wiki("vereadores", ["vereadores"])
    vers = sorted(C.J("vereadores"), key=lambda v: C.ascii_slug(v["nome_parlamentar"]))
    props = C.J("proposicoes")
    sess = {s["id"]: s for s in C.J("sessoes")}
    pres = C.J("presencas")
    com = C.J("comissoes")
    try:
        votos = C.J("votos")
    except FileNotFoundError:
        votos = []
    nomes = {v["id"]: v["nome_parlamentar"] for v in vers}
    ds = [d_vereador(v) for v in vers]
    if len(set(ds)) != len(ds):
        sys.exit("d de vereador repetido")
    por_ver = {v["id"]: [] for v in vers}
    for p in props:
        for vid in {a["vereador_id"] for a in p["autores"] if a["categoria"] == "vereador" and a["vereador_id"] in por_ver}:
            por_ver[vid].append(p)
    n_outro = sum(1 for p in props if "outro" in C.categorias(p))

    ctx = {"dados": C.J, "anos": C.config.anos_da_cobertura(C.CFG, C.COBERTURA), "amostra": C.AMOSTRA, "data_coleta": C.CFG["data_coleta"],
           "vereadores": vers, "d_vereador": d_vereador, "esc": esc, "wl": wl, "tabela": tabela, "comum": C}
    skills = habilidades.Habilidades(habilidades.descobrir(), ctx)
    for v in vers:
        montar_vereador(w, v, d_vereador(v), por_ver[v["id"]], nomes, sess, pres, com, votos, skills)
    montar_raiz(w, vers, props, n_outro, skills)
    extras = []
    for modulo, raiz in skills.com_paginas():
        extra = C.Wiki(raiz["d"], raiz["tags"])
        modulo.paginas(ctx, extra)
        extras.append(extra)
    return w, extras


def montar_vereador(w, v, d, minhas, nomes, sess, pres, com, votos, skills):
    nome = v["nome_parlamentar"]
    tipos = []  # (d_sub, rotulo, total por ano)
    subs = []
    for grupo, suf, rotulo, por_ano in GRUPOS:
        lista = sorted((p for p in minhas if p["grupo"] == grupo), key=chave_data, reverse=True)
        if not lista:
            continue
        contagem = {a: sum(1 for p in lista if p["ano_listagem"] == a) for a in ANOS}
        outros = len(lista) - sum(contagem.values())
        tipos.append((rotulo, contagem, len(lista), outros))
        fatias = [(f"{suf}-{a}", f"{rotulo} de {a}", [p for p in lista if p["ano_listagem"] == a]) for a in ANOS] if por_ano \
            else [(suf, rotulo, lista)]
        for dsuf, rot, fl in fatias:
            if not fl:
                continue
            dsub = f"{d}-{dsuf}"
            itens = [(rot, item_proposicao(p, nomes)) for p in fl]
            cab = (f"{esc(rot)} em que {esc(nome)} consta na autoria, segundo a {C.NOME_CAMARA} (dados coletados em {C.data_coleta()}). "
                   f"Total desta página: {len(fl)}. Mais recentes primeiro. A Câmara lista todos os autores no mesmo campo; este projeto não separa autor de coautor. "
                   f"Volta: {wl(d, nome)}.")
            paginar(w, dsub, f"{nome}: {rot.lower()}",
                                 f"{len(fl)} {'registro' if len(fl) == 1 else 'registros'} de {rot.lower()} com autoria de {nome}, com ementa, situação oficial e link da Câmara. Sem nota nem comparação.",
                                 cab, itens)
            subs.append((dsub, rot, len(fl)))
    # presenca
    linhas_pl, linhas_co = [], []
    cont = {"plen": {}, "com": {}}
    for r in pres:
        if r["vereador_id"] != v["id"]:
            continue
        s = sess.get(r["sessao_id"])
        if not s or s["futura_na_coleta"]:
            continue
        com_ = "com" if s["categoria"] == "comissao" else "plen"
        cont[com_][r["situacao"]] = cont[com_].get(r["situacao"], 0) + 1
        (linhas_co if com_ == "com" else linhas_pl).append((s, r["situacao"]))
    if linhas_pl or linhas_co:
        import gerar_comissoes_sessoes as GCS  # d das paginas de sessao
        def linha(s, st, plen):
            alvo = wl(GCS.d_sessao(s), s["titulo"]) if plen else esc(s["titulo"])
            return [esc(br(s["data"])), alvo, esc(st), url_macro(url_camara(s["url"]), "Câmara")]
        cab_t = ["Data", "Reunião", "Registro da Câmara", "Fonte"]
        itens = []
        for rot, linhas, plen in (("Sessões plenárias", linhas_pl, True), ("Reuniões de comissão", linhas_co, False)):
            if not linhas:
                continue
            linhas.sort(key=lambda x: (x[0]["data"], x[0]["id"]), reverse=True)
            cs = cont["plen" if plen else "com"]
            resumo_cont = "; ".join(f"{esc(k)}: {n}" for k, n in sorted(cs.items()))
            itens.append((rot, f"Total de registros: {len(linhas)}. {resumo_cont}.\n\n" +
                          tabela(cab_t, [linha(s, st, plen) for s, st in linhas], "1,5,2,1")))
        # a tabela de cada secao deve ficar inteira: um item por secao
        cab = (f"Registro de presença de {esc(nome)} nas reuniões listadas pela {C.NOME_CAMARA}, em {C.ANOS_TEXTO}, conforme a lista de presença da página de cada reunião "
               f"(dados coletados em {C.data_coleta()}). A lista mostra só o que a Câmara registra (Presente, Ausente, Ausência justificada). "
               f"Não mede atuação, não há nota nem comparação entre vereadores. Reuniões futuras na data da coleta não entram. "
               f"Volta: {wl(d, nome)}.")
        paginar(w, f"{d}-presenca", f"{nome}: presença nas reuniões",
                f"Presença de {nome} nas reuniões de {C.ANOS_TEXTO}, reunião por reunião, como a Câmara registra, com link. Sem nota nem comparação.", cab, itens)
        subs.append((f"{d}-presenca", "Presença nas reuniões", len(linhas_pl) + len(linhas_co)))
    # votos nominais (so se a coleta trouxe)
    meus_votos = [x for x in votos if x.get("vereador_id") == v["id"]]
    if meus_votos:
        itens = []
        for x in sorted(meus_votos, key=lambda x: (sess[x["sessao_id"]]["data"], x["votacao_id"]), reverse=True):
            s = sess[x["sessao_id"]]
            itens.append(("Votos nominais", f"* *{esc(br(s['data']))}* - {esc(x['materia'])} +\nVoto registrado pela Câmara: {esc(x['voto'])} +\n"
                          f"{url_macro(url_camara(s['url']), 'Ver a reunião na Câmara')}"))
        cab = (f"Votos nominais de {esc(nome)} exatamente como a página da reunião, na {C.NOME_CAMARA}, os mostra. Este projeto não interpreta nem resume votos. "
               f"Volta: {wl(d, nome)}.")
        paginar(w, f"{d}-votos", f"{nome}: votos nominais registrados",
                f"Votos nominais de {nome} como a Câmara os publica na página de cada reunião, com link. Sem interpretação.", cab, itens)
        subs.append((f"{d}-votos", "Votos nominais", len(meus_votos)))

    # pagina principal
    corpo = ([f"image::{url_camara(v['foto'])}[Foto de {esc(nome)}]"] if re.fullmatch(r"https?://[^\s\[\]{}]+", url_camara(v.get("foto") or "")) and v.get("foto") else []) + [f"Partido: *{esc(v['partido'])}*. Legislatura {esc(C.LEGISLATURA)}. {url_macro(url_camara(v['url']), 'Perfil oficial deste vereador na Câmara')}.",
             f"Dados oficiais da {C.NOME_CAMARA}, coletados em {C.data_coleta()}; cobertura: proposições, reuniões e comissões de {C.ANOS_TEXTO}.{C.AVISO_AMOSTRA}",
             "== O que esta página mostra e o que não mostra",
             "Mostra: as proposições em que o vereador consta na autoria, por tipo e ano; a presença registrada pela Câmara nas reuniões; as comissões de que a Câmara o lista como membro; "
             "e os votos nominais, se a Câmara os publica na página da reunião.",
             "Não mostra: nota, ordenação por desempenho nem interpretação de voto. A quantidade de proposições não mede atuação. "
             "Votos só aparecem quando a Câmara os publica com o nome do vereador."]
    if tipos:
        corpo.append("== Proposições em que consta na autoria")
        corpo.append("A Câmara lista todos os autores no mesmo campo, então os números incluem proposições assinadas em conjunto. Tipos como a Câmara classifica.")
        linhas = [[esc(r)] + [str(c[a]) for a in ANOS] + [str(tot)] for r, c, tot, _ in tipos]
        corpo.append(tabela(["Tipo"] + [str(a) for a in ANOS] + ["Total"], linhas, "3," + ",".join("1" for _ in ANOS) + ",1"))
    corpo += skills.vereador(v)
    corpo.append("== Páginas deste vereador")
    corpo += [f"* {wl(dd, rot)} ({n})" for dd, rot, n in subs]
    if not subs:
        corpo.append("Nenhuma página adicional: a coleta não trouxe proposições nem presença deste vereador.")
    minhas_com = [c for c in com if c["vereador_id"] == v["id"]]
    if minhas_com:
        import gerar_comissoes_sessoes as GCS
        corpo.append("== Comissões em que a Câmara o lista")
        itens = sorted(minhas_com, key=lambda c: (c["ano_referencia"], c["comissao"], c["cargo"]))
        for c in itens:
            per = f" (de {br(c['inicio'])} a {br(c['fim'])})" if c["inicio"] and c["fim"] else ""
            corpo.append(f"* {c['ano_referencia']}: {wl(GCS.d_comissao(c['comissao']), c['comissao'])} - {esc(c['cargo'])}{esc(per)}")
    corpo.append(f"== Fonte\n\n{url_macro(url_camara(v['url']), 'Perfil do vereador na Câmara')} e {url_macro(C.URL_VEREADORES, 'lista de vereadores da legislatura')}.")
    corpo.append(f"Veja também: {wl('vereadores', 'Vereadores')} - {url_macro(C.URL_CLASSIFICACAO, 'Classificação dos partidos')} - {wl('comissoes-e-sessoes', 'Comissões e sessões')}")
    corpo.append(rodape())
    w.guarda(d, f"{nome}: proposições, presença e comissões", f"Proposições, presença nas reuniões e comissões de {nome} ({v['partido']}), {C.ANOS_TEXTO}, com dados da Câmara. Sem nota nem comparação.",
             "\n\n".join(corpo))


def montar_raiz(w, vers, props, n_outro, skills):
    n_ver = sum(1 for p in props if "vereador" in C.categorias(p))
    corpo = [f"Dados oficiais da {C.NOME_CAMARA} sobre os {len(vers)} vereadores da legislatura {esc(C.LEGISLATURA)}, coletados em {C.data_coleta()}. "
             f"Cobertura: proposições, reuniões e comissões de {C.ANOS_TEXTO}.{C.AVISO_AMOSTRA} Termos: {url_macro(C.URL_GLOSSARIO, 'Glossário')}.",
             "== Vereadores (ordem alfabética)"]
    corpo += [f"* {wl(d_vereador(v), v['nome_parlamentar'])} - {esc(v['partido'])}" for v in vers]
    corpo += skills.lista()
    corpo += ["== O que a página de cada vereador mostra",
              "As proposições em que ele consta na autoria, por tipo (indicações, moções, projetos, leis e outras normas) e ano, com ementa, situação oficial e link da Câmara; "
              "a presença registrada pela Câmara nas reuniões; as comissões de que é membro; e votos nominais, se a Câmara os publica.",
              "== O que não mostra",
              "Não há nota nem ordenação por desempenho entre vereadores. O gráfico de proposições mostra só a contagem de cada vereador, em ordem alfabética; a quantidade de proposições ou de presenças não mede atuação. Este projeto não deduz voto. "
              "O nome usado é o nome parlamentar da Câmara.",
              "== Cobertura dos dados",
              f"Proposições de {C.ANOS_TEXTO} {C.COLETADAS}: {milhar(len(props))}, das quais {milhar(n_ver)} com ao menos um vereador na autoria. "
              f"Registros com autoria que não é vereador, Poder Executivo, Mesa Diretora nem comissão (por exemplo atos administrativos): {milhar(n_outro)}; não aparecem nas páginas dos vereadores.",
              "== Fonte",
              f"{url_macro(C.URL_VEREADORES, 'Vereadores da legislatura no site da Câmara')}.",
              f"Veja também: {wl('prefeito', C.TITULO_EXECUTIVO)} - {wl('comissoes-e-sessoes', 'Comissões e sessões')} - {url_macro(C.URL_CLASSIFICACAO, 'Classificação dos partidos')}",
              rodape(raiz=True)]
    w.guarda("vereadores", "Vereadores", f"Proposições, presença e comissões dos {len(vers)} vereadores de {C.NOME_CIDADE}, {C.ANOS_TEXTO}, com dados oficiais da Câmara. Projeto independente e não oficial.",
             "\n\n".join(corpo))


def main():
    w, extras = montar()
    w.escrever()
    for extra in extras:
        extra.escrever()


if __name__ == "__main__":
    main()
