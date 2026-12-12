"""Linter de neutralidade: acha palavras de julgamento em textos escritos pelo projeto (nunca em ementas nem em texto copiado dos dados)."""
import os
import re
import sys

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
PADRAO = os.path.join(AQUI, "neutralidade.txt")


def carregar_palavras(caminho=None):
    caminho = caminho or PADRAO
    with open(caminho, encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]


def achados(texto, palavras):
    """Palavras da lista que aparecem no texto (palavra inteira, sem diferenciar maiúsculas)."""
    encontrados = []
    for p in palavras:
        if re.search(r"(?<!\w)" + re.escape(p).replace(r"\ ", r"\s+") + r"(?!\w)", texto, re.IGNORECASE):
            encontrados.append(p)
    return encontrados
