#!/usr/bin/env python3
"""Gera os 3 artigos do perfil (apresentação, glossário, classificação dos partidos) a partir de modelos, do config e das contagens dos dados.

Uso: python3 artigos/gerar_artigos.py   (le dados/tratado e cidade.config.json; sem rede; grava saida/artigos/<d>.md e <d>.json)
Os eventos NAO sao assinados aqui; a publicacao e feita por publicar/.
"""
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(AQUI), "wiki"))
sys.dont_write_bytecode = True
import config  # noqa: E402

CFG = config.carregar_ou_sair()
TRATADO = config.caminho_tratado()
COBERTURA = config.carregar_cobertura(TRATADO)
ANOS_COBERTOS = config.anos_texto(config.anos_da_cobertura(CFG, COBERTURA))
SAIDA = os.path.join(config.caminho_saida(), "artigos")
MODELOS = os.path.join(AQUI, "modelos")
D = config.d_artigos(CFG)
HANDLE = CFG["perfil"]["handle"]
BASE_HAKON = CFG["thehakon"]["base_url"]
NOME_PROJETO = CFG["perfil"]["nome_exibicao"]
TITULO_EXECUTIVO = CFG["textos"]["titulo_executivo"]
TAGS = ["camara-municipal", "dados-abertos", "transparencia", CFG["cidade"]["slug"], CFG["cidade"]["uf"].lower()]


def J(nome):
    caminho = os.path.join(TRATADO, nome + ".json")
    if not os.path.exists(caminho):
        return []
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def milhar(n):
    return f"{n:,}".replace(",", ".")


def resumo160(s):
    if len(s) <= 160:
        return s
    return s[:159].rsplit(" ", 1)[0].rstrip(",;:. ") + "…"


def juntar(nomes):
    nomes = list(nomes)
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]


def link_artigo(chave):
    return f"{BASE_HAKON}/@{HANDLE}/{D[chave]}"


def link_wiki(d):
    return f"{BASE_HAKON}/@{HANDLE}/wiki/{d}"


def titulo_artigo(chave):
    return {"apresentacao": config.titulo_apresentacao(CFG), "glossario": config.TITULO_GLOSSARIO, "classificacao": config.TITULO_CLASSIFICACAO}[chave]


def modelo(nome, campos):
    with open(os.path.join(MODELOS, nome + ".md"), encoding="utf-8") as f:
        texto = f.read()
    texto = re.sub(r"\{\{(\w+)\}\}", lambda m: campos[m.group(1)], texto)
    return texto.rstrip("\n") + "\n"


def campos_comuns():
    return {"aviso": CFG["textos"]["aviso_independente"], "nome_projeto": NOME_PROJETO, "nome_camara": CFG["camara"]["nome"],
            "nome_cidade": CFG["cidade"]["nome"], "url_camara": CFG["camara"]["url_base"], "handle": HANDLE,
            "data_coleta": config.br_data(CFG["data_coleta"]), "anos": ANOS_COBERTOS, "aviso_amostra": (" " + config.AVISO_AMOSTRA) if COBERTURA and COBERTURA["amostra"] else "", "legislatura": CFG["camara"]["legislatura"],
            "link_glossario": link_artigo("glossario"), "link_classificacao": link_artigo("classificacao")}


def contar_paginas_wiki():
    pasta = os.path.join(config.caminho_saida(), "wiki", "eventos")
    return len([f for f in os.listdir(pasta) if f.endswith(".json")]) if os.path.isdir(pasta) else None


def lista_wiki():
    vers, props, sessoes = J("vereadores"), J("proposicoes"), J("sessoes")
    pautas, votos, comis = J("pautas"), J("votos"), J("comissoes")
    anos = CFG["anos"]
    L = []
    n_paginas = contar_paginas_wiki()
    if n_paginas is not None:
        L.append(f"A wiki tem {milhar(n_paginas)} páginas, a partir de três páginas principais: Vereadores, Comissões e sessões e {TITULO_EXECUTIVO}. "
                 f"Os dados cobrem {ANOS_COBERTOS}.")
    L.append(f"- **Vereadores:** {len(vers)} na legislatura, em ordem alfabética. Cada um tem páginas com as proposições em que consta na autoria, "
             f"a presença registrada nas reuniões, as comissões de que faz parte e, quando a Câmara publica, os votos nominais.")
    por_rotulo = {}
    for p in props:
        por_rotulo[p["subtipo_rotulo"]] = por_rotulo.get(p["subtipo_rotulo"], 0) + 1
    detalhe = "; ".join(f"{r}: {milhar(n)}" for r, n in sorted(por_rotulo.items(), key=lambda x: config.slugify(x[0])))
    L.append(f"- **Proposições de {ANOS_COBERTOS}:** {milhar(len(props))} {'registro' if len(props) == 1 else 'registros'}. Por tipo, como a Câmara classifica: {detalhe}.")
    plen = [s for s in sessoes if s["categoria"] == "plenaria"]
    reun = [s for s in sessoes if s["categoria"] == "comissao"]
    L.append(f"- **Sessões:** {milhar(len(sessoes))} reuniões no total, das quais {milhar(len(plen))} sessões plenárias e {milhar(len(reun))} reuniões de comissão. "
             f"Cada sessão plenária tem uma página com a presença, a pauta e o resultado de cada matéria.")
    if votos:
        nv = len({v["votacao_id"] for v in votos})
        L.append(f"- **Votações nominais:** votos individuais: {milhar(len(votos))}, em {milhar(nv)} votações, todos como a Câmara publica. O projeto não resume nem interpreta.")
    else:
        L.append("- **Votações nominais:** os dados atuais não trazem votos com o nome do vereador. Se a Câmara os publicar, eles entram como a Câmara mostra.")
    n_com = len({c["comissao"] for c in comis})
    L.append(f"- **Comissões:** {n_com} no total, com os membros, os cargos e as reuniões de cada ano.")
    exe = [p for p in props if p["origem"] == "Executivo"]
    projetos = [p for p in exe if p["grupo"] == "projeto"]
    leis = [p for p in exe if p["grupo"] == "norma"]
    por_ano_p = ", ".join(f"{sum(1 for p in projetos if p['ano_listagem'] == a)} em {a}" for a in anos)
    por_ano_l = ", ".join(f"{sum(1 for p in leis if p['ano_listagem'] == a)} em {a}" for a in anos)
    vetos = sum(1 for r in pautas if re.match(r"(?i)veto\b", r["materia"] or ""))
    L.append(f"- **{TITULO_EXECUTIVO} (Poder Executivo):** projetos enviados à Câmara: {len(projetos)} ({por_ano_p}); leis de autoria do Poder Executivo: {len(leis)} "
             f"({por_ano_l}), conforme o autor cadastrado pela Câmara; vetos que constam nas pautas das sessões: {vetos}.")
    L.append(f"- **Partidos:** o artigo [Classificação dos partidos]({link_artigo('classificacao')}) mostra a categoria que uma pesquisa acadêmica publicada dá a cada partido. "
             f"O projeto não classifica vereadores.")
    return "\n".join(L) if n_paginas is None else L[0] + "\n\n" + "\n".join(L[1:])


def lista_leitura(com_classificacao=True):
    itens = [("Vereadores", link_wiki("vereadores")), ("Comissões e sessões", link_wiki("comissoes-e-sessoes")), (TITULO_EXECUTIVO, link_wiki("prefeito"))]
    if com_classificacao:
        itens.append(("Classificação dos partidos: o que a pesquisa publicada diz", link_artigo("classificacao")))
    itens.append(("Glossário", link_artigo("glossario")))
    return "\n".join(f"- [{t}]({u})" for t, u in itens)


def gerar_apresentacao():
    c = campos_comuns()
    c["lista_wiki"] = lista_wiki()
    c["lista_leitura"] = lista_leitura()
    resumo = f"Projeto independente, não oficial. Dados públicos da {CFG['camara']['nome']}, com link para a fonte em cada página."
    return "apresentacao", modelo("apresentacao", c), resumo


def gerar_glossario():
    resumo = "Explicações simples dos termos legislativos usados na wiki, válidas para a maioria das câmaras municipais. Projeto independente e não oficial."
    return "glossario", modelo("glossario", campos_comuns()), resumo


def nota(x):
    return f"{x:.3f}".replace(".", ",")


def gerar_classificacao():
    with open(os.path.join(os.path.dirname(AQUI), "wiki", "classificacao-f1.json"), encoding="utf-8") as f:
        f1 = json.load(f)
    fonte, partidos = f1["fonte"], f1["partidos"]
    vers = J("vereadores")
    por_partido = {}
    for v in vers:
        por_partido.setdefault(v["partido"], []).append(v["nome_parlamentar"])
    ordem = sorted(por_partido, key=config.slugify)
    com = [p for p in ordem if p in partidos]
    sem = [p for p in ordem if p not in partidos]
    nomes = lambda p: juntar(sorted(por_partido[p], key=config.slugify))
    c = campos_comuns()
    c.update({"fonte_titulo": fonte["titulo"], "fonte_autoria": fonte["autoria"], "fonte_veiculo": fonte["veiculo"], "fonte_licenca": fonte["licenca"],
              "fonte_url": fonte["url"], "fonte_doi": fonte["doi"], "fonte_metodo": fonte["metodo"]})
    c["lista_faixas"] = "\n".join(f"- {x}" for x in fonte["categorias_originais"])
    c["lista_partidos"] = "\n".join(f"- **{p}** ({nota(partidos[p]['media_ponderada'])}, {partidos[p]['categoria_na_fonte']}): {nomes(p)}." for p in com) \
        or "Nenhum dos partidos com vereador consta na tabela usada por este projeto."
    c["bloco_sem_classificacao"] = (f"Partidos com vereador que ainda não constam na tabela usada por este projeto, e por isso ficam sem categoria aqui: "
                                    f"{juntar(f'{p} ({nomes(p)})' for p in sem)}.\n\n") if sem else ""
    atencao = [f"- **{p}:** {partidos[p]['atencao']}" for p in com if partidos[p].get("atencao")]
    c["lista_atencao"] = "\n".join(atencao)
    c["fonte_conferencia"] = (f"Os valores foram conferidos na Tabela 1 do artigo em {fonte['acesso']}. {fonte['observacao_geral']} "
                              f"Base de dados aberta: {fonte['dados_abertos']}.")
    c["lista_leitura_classificacao"] = "\n".join(f"- [{t}]({u})" for t, u in
                                                 (("Vereadores", link_wiki("vereadores")), (config.titulo_apresentacao(CFG), link_artigo("apresentacao")),
                                                  ("Glossário", link_artigo("glossario"))))
    texto = modelo("classificacao", c)
    texto = texto.replace("\n\n\n", "\n\n")
    resumo = f"Como ler a classificação esquerda-direita dos partidos com vereador em {CFG['cidade']['nome']}, segundo uma pesquisa acadêmica publicada. Sem opinião."
    return "classificacao", texto, resumo


def main():
    os.makedirs(SAIDA, exist_ok=True)
    for gerar in (gerar_apresentacao, gerar_glossario, gerar_classificacao):
        chave, md, resumo = gerar()
        titulo = titulo_artigo(chave)
        d = config.slugify(titulo)
        assert d == D[chave]
        if len(titulo) > 150:
            sys.exit(f"título com mais de 150 caracteres: {titulo}")
        resumo = resumo160(resumo)
        meta = {"d": d, "title": titulo, "summary": resumo, "tags_t": TAGS, "image": ""}
        with open(os.path.join(SAIDA, d + ".md"), "w", encoding="utf-8") as f:
            f.write(md)
        with open(os.path.join(SAIDA, d + ".json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"[artigos] {d} ({len(md.encode('utf-8'))} bytes)")


if __name__ == "__main__":
    main()
