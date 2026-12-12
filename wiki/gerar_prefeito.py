#!/usr/bin/env python3
"""Gera a raiz `prefeito`: projetos do Poder Executivo, leis de autoria do Poder Executivo e vetos que constam nas pautas.

Uso: python3 wiki/gerar_prefeito.py   (le dados/tratado; sem rede)
"""
import re

import comum as C
from comum import esc, wl, url_macro, url_camara, tabela, br, paginar, item_proposicao, chave_data, rodape

ANOS = C.ANOS


def montar():
    w = C.Wiki("prefeito", ["prefeito", "poder-executivo"])
    props = [p for p in C.J("proposicoes") if p["origem"] == "Executivo"]
    sessoes = {s["id"]: s for s in C.J("sessoes")}
    pautas = C.J("pautas")
    proj = [p for p in props if p["grupo"] == "projeto"]
    leis = [p for p in props if p["grupo"] == "norma"]
    linhas, subs = [], {}
    for a in ANOS:
        for suf, lista, rot, titulo in (("projetos", proj, "Projetos enviados", "projetos do Poder Executivo"),
                                        ("leis", leis, "Leis", "leis de autoria do Poder Executivo")):
            fl = sorted((p for p in lista if p["ano_listagem"] == a), key=chave_data, reverse=True)
            if not fl:
                continue
            d = f"prefeito-{suf}-{a}"
            itens = []
            for rotulo in sorted({p["subtipo_rotulo"] for p in fl}, key=C.ascii_slug):
                for p in (x for x in fl if x["subtipo_rotulo"] == rotulo):
                    itens.append((rotulo, item_proposicao(p, {})))
            if suf == "projetos":
                cab = (f"Proposições de {a} que a {C.NOME_CAMARA} lista com autoria \"Poder Executivo\": projetos de lei e outras propostas enviados à Câmara. "
                       f"Total: {len(fl)}. Dados coletados em {C.data_coleta()}. A situação é a que a Câmara registra. Mais recentes primeiro. Volta: {wl('prefeito', C.TITULO_EXECUTIVO)}.")
            else:
                cab = (f"Leis de {a} que a {C.NOME_CAMARA} lista com autoria \"Poder Executivo\" na área de leis municipais. Total: {len(fl)}. "
                       f"Dados coletados em {C.data_coleta()}. A situação é a que a Câmara registra (a palavra Arquivado, por exemplo, é repetida sem interpretação). Mais recentes primeiro. "
                       f"Volta: {wl('prefeito', C.TITULO_EXECUTIVO)}.")
            ds = paginar(w, d, f"{C.TITULO_EXECUTIVO}: {titulo} em {a}", f"{len(fl)} {titulo} em {a}, com ementa, situação oficial e link da Câmara. Sem nota nem opinião.", cab, itens)
            subs[(suf, a)] = (ds[0], len(fl))
    # vetos (pautas)
    vetos = [r for r in pautas if re.match(r"(?i)veto\b", r["materia"] or "")]
    itens = []
    for r in sorted(vetos, key=lambda r: (sessoes[r["sessao_id"]]["data"], r["ordem"]), reverse=True):
        s = sessoes[r["sessao_id"]]
        l = [f"* *{br(s['data'])}* - {esc(r['materia'])}" + (f" - Resultado: {esc(r['resultado'])}" if r["resultado"] else "") + " +",
             f"Ementa: {esc(r['ementa'])} +"]
        l.append(url_macro(url_camara(r["documento_url"]), "Ver a matéria na Câmara") + " - " + url_macro(url_camara(s["url"]), "Ver a sessão na Câmara")
                 if r["documento_url"] else url_macro(url_camara(s["url"]), "Ver a sessão na Câmara"))
        itens.append(("Vetos na pauta das sessões", "\n".join(l)))
    if itens:
        cab = (f"Matérias cujo título começa com \"Veto\" nas pautas das sessões da {C.NOME_CAMARA} em {C.ANOS_TEXTO} (dados coletados em {C.data_coleta()}). "
               f"O resultado é o registrado pela Câmara, sem interpretação. Total: {len(itens)}. Volta: {wl('prefeito', C.TITULO_EXECUTIVO)}.")
        ds = paginar(w, "prefeito-vetos", f"{C.TITULO_EXECUTIVO}: vetos nas pautas das sessões", f"{len(itens)} vetos que constam nas pautas das sessões de {C.ANOS_TEXTO}, com resultado oficial e link da Câmara. Sem opinião.", cab, itens)
        subs[("vetos", 0)] = (ds[0], len(itens))

    tab = []
    for a in ANOS:
        np_, nl = sum(1 for p in proj if p["ano_listagem"] == a), sum(1 for p in leis if p["ano_listagem"] == a)
        tab.append([str(a), wl(subs[("projetos", a)][0], str(np_)) if ("projetos", a) in subs else "0",
                    wl(subs[("leis", a)][0], str(nl)) if ("leis", a) in subs else "0"])
    corpo = [f"Dados oficiais da {C.NOME_CAMARA} sobre o que o Poder Executivo (Prefeitura) encaminhou e as leis listadas com autoria do Poder Executivo, coletados em {C.data_coleta()}. "
             f"Cobertura: {C.ANOS_TEXTO}.{C.AVISO_AMOSTRA} Termos: {url_macro(C.URL_GLOSSARIO, 'Glossário')}. Veja também os {wl('vereadores', 'vereadores')}.",
             "== Números por ano", "Cada número leva à lista, com ementa, situação oficial e link da Câmara. \"Autoria Poder Executivo\" é como a Câmara cadastra o autor.",
             tabela(["Ano", "Projetos enviados à Câmara", "Leis de autoria do Poder Executivo"], tab, "1,3,3"),
             "== Vetos"]
    corpo.append(f"A Câmara registra vetos nas pautas das sessões: {wl('prefeito-vetos', 'ver a lista')} ({subs[('vetos', 0)][1]})." if ("vetos", 0) in subs
                 else f"Os dados não trazem vetos nas pautas das sessões de {C.ANOS_TEXTO}.")
    corpo += ["Este projeto não deduz veto, sanção nem retirada a partir de outros campos.",
              "== O que não mostra",
              f"Não há nota nem opinião sobre o {C.TITULO_EXECUTIVO} ou sobre as propostas. Leis de autoria dos vereadores ficam nas páginas de cada vereador. Só os anos de {C.ANOS_TEXTO} fazem parte desta cobertura.",
              "== Fonte",
              f"{url_macro(C.URL_DOCUMENTOS, 'Documentos no site da Câmara')}.",
              rodape(raiz=True)]
    w.guarda("prefeito", C.TITULO_EXECUTIVO, f"Projetos do Poder Executivo, leis de sua autoria e vetos nas pautas da {C.NOME_CAMARA}, {C.ANOS_TEXTO}, só com dados oficiais. Projeto independente e não oficial.",
             "\n\n".join(corpo))
    return w


def main():
    montar().escrever()


if __name__ == "__main__":
    main()
