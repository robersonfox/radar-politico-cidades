"""Skill atividade: proposições ao longo do tempo, por vereador e na lista de vereadores. Só biblioteca padrão."""
from collections import Counter

DADOS = ["proposicoes"]
MAX_LINHAS = 400
MAX_CARACTERES = 16000
MAX_BARRAS = 40
MAX_ROTULO = 40
MAX_DETALHE = 160
TIPOS = {"indicacao": ("indicação", "indicações"), "mocao": ("moção", "moções"), "projeto": ("projeto", "projetos"),
         "norma": ("norma", "normas"), "outro": ("outro", "outros")}
AVISO = ("Proposições são um dos tipos de atividade parlamentar; a contagem não mede sozinha a atuação do vereador "
         "(votações, comissões e presenças ficam em outras páginas).")
AVISO_AMOSTRA = "Os dados são uma amostra parcial: a contagem não cobre todas as proposições do período."
REGRA = "Proposição com vários autores conta para cada autor."


def _br_mes(mes):
    return f"{mes[5:7]}/{mes[:4]}"


def _periodo(ctx):
    anos = sorted(ctx["anos"])
    inicio, fim = f"{anos[0]}-01-01", f"{anos[-1]}-12-31"
    if inicio <= ctx["data_coleta"] < fim:
        fim = ctx["data_coleta"]
    return inicio, fim


def _meses(inicio, fim):
    a, m = int(inicio[:4]), int(inicio[5:7])
    fa, fm = int(fim[:4]), int(fim[5:7])
    meses = []
    while (a, m) <= (fa, fm):
        meses.append(f"{a:04d}-{m:02d}")
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return meses


def _contagens(ctx):
    if "_atividade" not in ctx:
        inicio, fim = _periodo(ctx)
        por_dia = {v["id"]: Counter() for v in ctx["vereadores"]}
        tipos_dia = {v["id"]: {} for v in ctx["vereadores"]}
        sem_data = Counter()
        for p in ctx["dados"]("proposicoes"):
            ids = {a["vereador_id"] for a in p["autores"] if a["categoria"] == "vereador" and a["vereador_id"] in por_dia}
            data = p.get("data_protocolo")
            for vid in ids:
                if not data:
                    sem_data[vid] += 1
                elif inicio <= data <= fim:
                    por_dia[vid][data] += 1
                    tipos_dia[vid].setdefault(data, Counter())[p.get("grupo") or "outro"] += 1
        ctx["_atividade"] = (inicio, fim, por_dia, sem_data, tipos_dia)
    return ctx["_atividade"]


def por_mes(por_dia):
    meses = Counter()
    for data, n in por_dia.items():
        meses[data[:7]] += n
    return meses


def tipos_por_mes(tipos_dia):
    meses = {}
    for data, c in tipos_dia.items():
        meses.setdefault(data[:7], Counter()).update(c)
    return meses


def _nome_tipo(grupo, n):
    singular, plural = TIPOS.get(grupo, TIPOS["outro"])
    return singular if n == 1 else plural


def detalhe(contagem):
    """Quebra por tipo: 'grupo' ou nome já no plural -> n. Ordem alfabética do nome; excedente de MAX_DETALHE vira 'outros'."""
    itens = sorted((_nome_tipo(g, n) if g in TIPOS else g, n) for g, n in contagem.items() if n > 0)
    partes = [f"{n} {nome}" for nome, n in itens]
    texto = ", ".join(partes)
    if len(texto) <= MAX_DETALHE:
        return texto
    for k in range(len(itens) - 1, 0, -1):
        resto = sum(n for _, n in itens[k:])
        texto = ", ".join(partes[:k] + [f"{resto} outros"])
        if len(texto) <= MAX_DETALHE:
            return texto
    return f"{sum(n for _, n in itens)} outros"


def _linha(chave, n, tipos):
    return f"{chave}: {n}" + (f" | {detalhe(tipos[chave])}" if tipos is not None else "")


def grafico(titulo, por, inicio, fim, serie, tipos=None):
    linhas = [f"titulo: {titulo}", f"por: {por}", f"inicio: {inicio}", f"fim: {fim}", "unidade: proposições"]
    linhas += [_linha(k, n, tipos) for k, n in sorted(serie.items()) if n > 0]
    return "[source,chart]\n----\n" + "\n".join(linhas) + "\n----"


def cabe(texto):
    conteudo = texto.split("\n")[2:-1]
    dados = [l for l in conteudo if l[:1].isdigit()]
    return len(dados) <= MAX_LINHAS and len("\n".join(conteudo)) <= MAX_CARACTERES


def _aviso_periodo(ctx, inicio, fim):
    texto = f"Período: {_br_mes(inicio[:7])} a {_br_mes(fim[:7])}, por data de protocolo."
    return texto + (" " + AVISO_AMOSTRA if ctx["amostra"] else "")


def bloco_vereador(ctx, v):
    inicio, fim, por_dia, sem_data, tipos_dia = _contagens(ctx)
    dias = por_dia[v["id"]]
    cab = f"== Proposições ao longo do tempo\n\n{_aviso_periodo(ctx, inicio, fim)} {REGRA} {AVISO}"
    if sem_data[v["id"]]:
        cab += f" Proposições sem data de protocolo, fora desta contagem: {sem_data[v['id']]}."
    if not dias:
        return cab + "\n\nNenhuma proposição com este vereador na autoria no período."
    nome = v["nome_parlamentar"]
    meses, tipos_mes = por_mes(dias), tipos_por_mes(tipos_dia[v["id"]])
    tentativas = [(f"Proposições por dia: {nome}", "dia", dias, tipos_dia[v["id"]]), (f"Proposições por dia: {nome}", "dia", dias, None),
                  (f"Proposições por mês: {nome}", "mes", meses, tipos_mes), (f"Proposições por mês: {nome}", "mes", meses, None)]
    partes = [cab, f"Total no período: {sum(dias.values())}."]
    for titulo, por, serie, tipos in tentativas:
        g = grafico(titulo, por, inicio, fim, serie, tipos)
        if cabe(g):
            partes.append(g)
            break
    return "\n\n".join(partes)


def _rotulo(nome):
    nome = " ".join(nome.replace(":", " -").split())
    return nome if len(nome) <= MAX_ROTULO else nome[:MAX_ROTULO - 1].rstrip() + "…"


def _barras(titulo, vers, totais, tipos):
    linhas = ["tipo: barras", f"titulo: {titulo}", "unidade: proposições"]
    for v in vers:
        tipos_v = tipos[v["id"]]
        linha = f"{_rotulo(v['nome_parlamentar'])}: {totais[v['id']]}"
        linhas.append(linha + (f" | {detalhe(tipos_v)}" if tipos_v else ""))
    return "[source,chart]\n----\n" + "\n".join(linhas) + "\n----"


def bloco_lista(ctx):
    inicio, fim, por_dia, sem_data, tipos_dia = _contagens(ctx)
    vers = sorted(ctx["vereadores"], key=lambda v: ctx["d_vereador"](v))
    totais = {v["id"]: sum(por_dia[v["id"]].values()) for v in vers}
    tipos = {v["id"]: sum(tipos_dia[v["id"]].values(), Counter()) for v in vers}
    partes = ["== Proposições ao longo do tempo",
              f"{_aviso_periodo(ctx, inicio, fim)} Vereadores em ordem alfabética. {REGRA} {AVISO}"]
    grupos = [vers[i:i + MAX_BARRAS] for i in range(0, len(vers), MAX_BARRAS)]
    for i, grupo in enumerate(grupos, 1):
        titulo = "Proposições por vereador" + (f" ({i} de {len(grupos)})" if len(grupos) > 1 else "")
        partes.append(_barras(titulo, grupo, totais, tipos))
    return "\n\n".join(partes)
