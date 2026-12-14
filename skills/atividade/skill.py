"""Skill atividade: proposições ao longo do tempo, por vereador e na lista de vereadores. Só biblioteca padrão."""
from collections import Counter

DADOS = ["proposicoes"]
MAX_LINHAS = 400
MAX_CARACTERES = 8000
MAX_BYTES_GRAFICOS_LISTA = 40000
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
        sem_data = Counter()
        for p in ctx["dados"]("proposicoes"):
            ids = {a["vereador_id"] for a in p["autores"] if a["categoria"] == "vereador" and a["vereador_id"] in por_dia}
            data = p.get("data_protocolo")
            for vid in ids:
                if not data:
                    sem_data[vid] += 1
                elif inicio <= data <= fim:
                    por_dia[vid][data] += 1
        ctx["_atividade"] = (inicio, fim, por_dia, sem_data)
    return ctx["_atividade"]


def por_mes(por_dia):
    meses = Counter()
    for data, n in por_dia.items():
        meses[data[:7]] += n
    return meses


def grafico(titulo, por, inicio, fim, serie):
    linhas = [f"titulo: {titulo}", f"por: {por}", f"inicio: {inicio}", f"fim: {fim}", "unidade: proposições"]
    linhas += [f"{k}: {n}" for k, n in sorted(serie.items()) if n > 0]
    return "[source,chart]\n----\n" + "\n".join(linhas) + "\n----"


def cabe(texto):
    conteudo = texto.split("\n")[2:-1]
    dados = [l for l in conteudo if l[:1].isdigit()]
    return len(dados) <= MAX_LINHAS and len("\n".join(conteudo)) <= MAX_CARACTERES


def _aviso_periodo(ctx, inicio, fim):
    texto = f"Período: {_br_mes(inicio[:7])} a {_br_mes(fim[:7])}, por data de protocolo."
    return texto + (" " + AVISO_AMOSTRA if ctx["amostra"] else "")


def bloco_vereador(ctx, v):
    esc = ctx["esc"]
    inicio, fim, por_dia, sem_data = _contagens(ctx)
    dias = por_dia[v["id"]]
    cab = f"== Proposições ao longo do tempo\n\n{_aviso_periodo(ctx, inicio, fim)} {REGRA} {AVISO}"
    if sem_data[v["id"]]:
        cab += f" Proposições sem data de protocolo, fora desta contagem: {sem_data[v['id']]}."
    if not dias:
        return cab + "\n\nNenhuma proposição com este vereador na autoria no período."
    titulo = f"Proposições por dia: {v['nome_parlamentar']}"
    g = grafico(titulo, "dia", inicio, fim, dias)
    if not cabe(g):
        g = grafico(f"Proposições por mês: {v['nome_parlamentar']}", "mes", inicio, fim, por_mes(dias))
    meses = por_mes(dias)
    linhas = [[esc(_br_mes(m)), str(meses.get(m, 0))] for m in _meses(inicio, fim)]
    partes = [cab, f"Total no período: {sum(dias.values())}."]
    if cabe(g):
        partes.append(g)
    partes.append(ctx["tabela"](["Mês", "Proposições"], linhas, "1,1"))
    return "\n\n".join(partes)


def bloco_lista(ctx):
    esc, wl = ctx["esc"], ctx["wl"]
    inicio, fim, por_dia, sem_data = _contagens(ctx)
    meses = _meses(inicio, fim)
    vers = sorted(ctx["vereadores"], key=lambda v: ctx["d_vereador"](v))
    mensal = {v["id"]: por_mes(por_dia[v["id"]]) for v in vers}
    cab = ["Vereador"] + [esc(_br_mes(m)) for m in meses] + ["Total"]
    linhas = [[wl(ctx["d_vereador"](v), v["nome_parlamentar"])] + [str(mensal[v["id"]].get(m, 0)) for m in meses] + [str(sum(mensal[v["id"]].values()))] for v in vers]
    partes = ["== Proposições ao longo do tempo",
              f"{_aviso_periodo(ctx, inicio, fim)} Vereadores em ordem alfabética, mesma escala de meses para todos. {REGRA} {AVISO}",
              ctx["tabela"](cab, linhas, "3," + ",".join("1" for _ in meses) + ",1")]
    graficos = [(v, grafico(f"Proposições por mês: {v['nome_parlamentar']}", "mes", inicio, fim, mensal[v["id"]])) for v in vers if mensal[v["id"]]]
    if graficos and all(cabe(g) for _, g in graficos) and sum(len(g.encode("utf-8")) for _, g in graficos) <= MAX_BYTES_GRAFICOS_LISTA:
        partes.append("Gráficos por mês, na mesma ordem. Vereadores sem proposição no período constam só na tabela.")
        for v, g in graficos:
            partes += [f"*{wl(ctx['d_vereador'](v), v['nome_parlamentar'])}*", g]
    return "\n\n".join(partes)
