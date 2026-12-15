"""Pagina pai de cada entrada da wiki (tag parent do kind 30818). Uma unica regra para todos os geradores e para o verificador.

Profundidade maxima: 2 niveis abaixo da raiz (raiz -> pagina -> subpagina)."""
import re
import unicodedata

RAIZES = {"vereadores", "prefeito", "comissoes-e-sessoes"}
RAIZES_OPCIONAIS = {"bairros"}  # criadas por skills (ex.: bairros); so existem se a skill rodou


def normalizar(d):
    return "".join(c if unicodedata.category(c)[0] in "LN" else "-" for c in d.strip().lower())


def _mais_curto(d, prefixo, todas):
    candidatos = sorted((x for x in todas if x.startswith(prefixo) and d.startswith(x + "-")), key=len)
    return candidatos[0] if candidatos else None


def pai(d, todas=()):
    """d da pagina pai, ou None para as raizes. `todas` e o conjunto de d existentes (usado nas paginas de vereador e de comissao,
    cujas subpaginas e partes tem o d da pagina principal como prefixo)."""
    if d in RAIZES or d in RAIZES_OPCIONAIS:
        return None
    if d.startswith("bairros-"):
        return "bairros"
    if d.startswith("bairro-"):
        parte = re.fullmatch(r"(bairro-.+)-parte-\d+", d)
        return parte.group(1) if parte and parte.group(1) in todas else "bairros"
    if d.startswith("prefeito-"):
        return "prefeito"
    if d.startswith("vereador-"):
        return _mais_curto(d, "vereador-", todas) or "vereadores"
    if d.startswith("comissao-"):
        return _mais_curto(d, "comissao-", todas) or "comissoes-e-sessoes"
    if d.startswith("sessoes-plenarias-"):
        return "comissoes-e-sessoes"
    m = re.match(r"sessao-(\d{4})-", d)
    if m:
        return f"sessoes-plenarias-{m.group(1)}"
    raise ValueError(f"sem regra de pai para {d}")
