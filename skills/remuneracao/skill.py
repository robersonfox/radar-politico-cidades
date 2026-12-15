"""Skill remuneracao: card com o valor pago à classe na lista de vereadores e, em cada vereador, card e gráfico mensal. Só biblioteca padrão."""
import calendar
import math
import re

DADOS = ["remuneracoes"]
MES = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])")
MAX_TITULO = 80
AVISO = ("Remuneração total como a câmara a publica: linhas do mesmo vereador e do mesmo mês são somadas, sem correção nem estimativa. "
         "Mês sem valor nos dados não significa que não houve pagamento.")
AVISO_AMOSTRA = "Os dados são uma amostra parcial: o valor não cobre todos os meses do período."


def reais(centavos):
    return f"{centavos // 100:,}".replace(",", ".") + f",{centavos % 100:02d}"


def _br_mes(mes):
    return f"{mes[5:7]}/{mes[:4]}"


def _valor_valido(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor) and valor >= 0


def _dados(ctx):
    if "_remuneracao" not in ctx:
        ids = {v["id"] for v in ctx["vereadores"]}
        anos = sorted(ctx["anos"])
        inicio, fim = f"{anos[0]}-01", ctx["data_coleta"][:7]
        por_vereador, ignorados = {}, 0
        for r in ctx["dados"]("remuneracoes"):
            mes, vid, valor = r.get("mes"), r.get("vereador_id"), r.get("valor")
            if vid not in ids or not isinstance(mes, str) or not MES.fullmatch(mes) or not _valor_valido(valor) or not inicio <= mes <= fim:
                ignorados += 1
                continue
            meses = por_vereador.setdefault(vid, {})
            meses[mes] = meses.get(mes, 0) + round(valor * 100)
        todos = [m for meses in por_vereador.values() for m in meses]
        periodo = (min(todos), max(todos)) if todos else None
        ctx["_remuneracao"] = (por_vereador, periodo, ignorados)
    return ctx["_remuneracao"]


def _card(titulo, centavos, legenda):
    return f"[.card-remuneracao]\n****\n*{titulo}*\n\n[small]#R$# [big]#{reais(centavos)}#\n\n{legenda}\n****"


def _meses(inicio, fim):
    a, m = int(inicio[:4]), int(inicio[5:7])
    fa, fm = int(fim[:4]), int(fim[5:7])
    meses = []
    while (a, m) <= (fa, fm):
        meses.append(f"{a:04d}-{m:02d}")
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return meses


def _avisos(ctx, ignorados):
    texto = AVISO + (" " + AVISO_AMOSTRA if ctx["amostra"] else "")
    if ignorados:
        texto += f" Linhas dos dados fora do período ou sem vereador conhecido, não somadas: {ignorados}."
    return texto


def bloco_lista(ctx):
    por_vereador, periodo, ignorados = _dados(ctx)
    if not periodo:
        return None
    total = sum(sum(m.values()) for m in por_vereador.values())
    legenda = (f"Soma da remuneração total paga aos vereadores de {_br_mes(periodo[0])} a {_br_mes(periodo[1])}. "
               f"Vereadores com valor nos dados: {len(por_vereador)} de {len(ctx['vereadores'])}.")
    return "\n\n".join(["== Remuneração dos vereadores", _card("Valor gasto com a classe", total, legenda), _avisos(ctx, ignorados)])


def _grafico(nome, periodo, meses):
    titulo = f"Remuneração por mês: {nome}"
    if len(titulo) > MAX_TITULO:
        titulo = "Remuneração por mês"
    fim = f"{periodo[1]}-{calendar.monthrange(int(periodo[1][:4]), int(periodo[1][5:7]))[1]:02d}"
    linhas = [f"titulo: {titulo}", "por: mes", f"inicio: {periodo[0]}-01", f"fim: {fim}", "unidade: reais"]
    linhas += [f"{mes}: {(c + 50) // 100} | R$ {reais(c)}" for mes, c in sorted(meses.items()) if (c + 50) // 100 > 0]
    return "[source,chart]\n----\n" + "\n".join(linhas) + "\n----"


def bloco_vereador(ctx, v):
    por_vereador, periodo, ignorados = _dados(ctx)
    if not periodo:
        return None
    cab = "== Remuneração"
    meses = por_vereador.get(v["id"])
    if not meses:
        return f"{cab}\n\nNenhum valor de remuneração deste vereador nos dados, de {_br_mes(periodo[0])} a {_br_mes(periodo[1])}."
    legenda = f"Soma da remuneração total paga de {_br_mes(periodo[0])} a {_br_mes(periodo[1])}."
    sem_valor = [m for m in _meses(*periodo) if m not in meses]
    avisos = _avisos(ctx, ignorados)
    if sem_valor:
        avisos += f" Meses sem valor nos dados deste vereador: {len(sem_valor)} (aparecem como zero no gráfico)."
    return "\n\n".join([cab, _card("Remuneração total do vereador", sum(meses.values()), legenda), _grafico(v["nome_parlamentar"], periodo, meses), avisos])
