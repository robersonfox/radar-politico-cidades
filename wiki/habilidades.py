"""Descobre as skills em skills/<nome>/skill.py e chama as que estiverem presentes (convenção em docs/skills.md)."""
import importlib.util
import os
import sys

import config

sys.dont_write_bytecode = True


def descobrir(pasta=None, tratado=None):
    pasta = pasta or config.caminho_skills()
    tratado = tratado or config.caminho_tratado()
    if not os.path.isdir(pasta):
        return []
    modulos = []
    for nome in sorted(os.listdir(pasta)):
        arquivo = os.path.join(pasta, nome, "skill.py")
        if nome[0] in "._" or not os.path.isfile(arquivo):
            continue
        spec = importlib.util.spec_from_file_location("skill_" + nome.replace("-", "_"), arquivo)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        if all(os.path.isfile(os.path.join(tratado, d + ".json")) for d in getattr(modulo, "DADOS", [])):
            modulos.append(modulo)
    return modulos


class Habilidades:
    def __init__(self, modulos, ctx):
        self.modulos = modulos
        self.ctx = ctx

    def _blocos(self, funcao, *args):
        textos = (getattr(m, funcao)(self.ctx, *args) for m in self.modulos if hasattr(m, funcao))
        return [t for t in textos if t]

    def com_paginas(self):
        """Módulos que criam páginas próprias: declaram `RAIZ` ({'d', 'tags'}) e `paginas(ctx, wiki)`."""
        return [(m, m.RAIZ) for m in self.modulos if hasattr(m, "paginas") and hasattr(m, "RAIZ")]

    def vereador(self, v):
        return self._blocos("bloco_vereador", v)

    def lista(self):
        return self._blocos("bloco_lista")
