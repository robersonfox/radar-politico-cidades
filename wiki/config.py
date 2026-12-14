"""Leitura e validação do cidade.config.json, caminhos de entrada e saída e regras de nome (d) compartilhadas.

Variáveis de ambiente (opcionais):
  CIDADE_CONFIG   caminho do config (padrão: cidade.config.json na raiz do repositório)
  DADOS_TRATADO   pasta com os dados tratados (padrão: dados/tratado)
  SAIDA_DIR       pasta de saída (padrão: saida)
  SKILLS_DIR      pasta das skills (padrão: skills)
"""
import json
import os
import re
import sys
import unicodedata
from datetime import date
from urllib.parse import urlparse

sys.dont_write_bytecode = True
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MSG_FALTA = "copie cidade.config.exemplo.json para cidade.config.json e edite"

TITULO_GLOSSARIO = "Glossário: o que cada palavra quer dizer"
TITULO_CLASSIFICACAO = "Classificação dos partidos: o que a pesquisa publicada diz"


class ConfigInvalida(Exception):
    pass


def slugify(texto):
    s = unicodedata.normalize("NFKD", texto)
    s = "".join(c for c in s if not 0x300 <= ord(c) <= 0x36F).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "untitled"


def titulo_apresentacao(cfg):
    return f"{cfg['perfil']['nome_exibicao']}: apresentação do projeto"


def d_artigos(cfg):
    return {"apresentacao": slugify(titulo_apresentacao(cfg)), "glossario": slugify(TITULO_GLOSSARIO),
            "classificacao": slugify(TITULO_CLASSIFICACAO)}


def _caminho(env, padrao):
    v = os.environ.get(env)
    if not v:
        return padrao
    return v if os.path.isabs(v) else os.path.abspath(v)


def caminho_config():
    return _caminho("CIDADE_CONFIG", os.path.join(RAIZ, "cidade.config.json"))


def caminho_tratado():
    return _caminho("DADOS_TRATADO", os.path.join(RAIZ, "dados", "tratado"))


def caminho_saida():
    return _caminho("SAIDA_DIR", os.path.join(RAIZ, "saida"))


def caminho_skills():
    return _caminho("SKILLS_DIR", os.path.join(RAIZ, "skills"))


def _texto(cfg, caminho, erros, obrigatorio=True):
    v = cfg
    for k in caminho.split("."):
        if not isinstance(v, dict) or k not in v:
            if obrigatorio:
                erros.append(f"campo obrigatório ausente: {caminho}")
            return None
        v = v[k]
    if not isinstance(v, str) or (obrigatorio and not v.strip()):
        if obrigatorio or not isinstance(v, str):
            erros.append(f"{caminho} deve ser um texto{' não vazio' if obrigatorio else ''}")
        return None
    return v.strip()


def validar(cfg):
    """Devolve o config normalizado (sem barra final nas URLs, handle sem @) ou levanta ConfigInvalida com todos os problemas."""
    erros = []
    if not isinstance(cfg, dict):
        raise ConfigInvalida("o config deve ser um objeto JSON")
    for c in ("cidade.nome", "cidade.uf", "cidade.slug", "camara.nome", "camara.url_base", "camara.legislatura", "perfil.handle",
              "perfil.pubkey", "perfil.nome_exibicao", "perfil.sobre", "thehakon.base_url", "data_coleta"):
        _texto(cfg, c, erros)
    for c in ("camara.inicio_legislatura", "camara.url_vereadores", "camara.url_sessoes", "camara.url_comissoes", "camara.url_documentos",
              "perfil.imagem", "perfil.banner", "perfil.website", "textos.aviso_independente", "textos.titulo_executivo", "textos.lista_neutralidade"):
        _texto(cfg, c, erros, obrigatorio=False)
    if erros:
        raise ConfigInvalida("; ".join(erros))
    uf = cfg["cidade"]["uf"].strip()
    if not re.fullmatch(r"[A-Za-z]{2}", uf):
        erros.append("cidade.uf deve ter duas letras")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", cfg["cidade"]["slug"].strip()):
        erros.append("cidade.slug deve ter só minúsculas sem acento, números e hífens (ex.: cidade-exemplo)")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", cfg["perfil"]["handle"].strip().lstrip("@")):
        erros.append("perfil.handle deve ter só minúsculas sem acento, números e hífens (ex.: cidade-exemplo-em-dados)")
    if not re.fullmatch(r"[0-9a-f]{64}", cfg["perfil"]["pubkey"].strip()):
        erros.append("perfil.pubkey deve ter 64 caracteres hexadecimais (chave pública, nunca a privada)")
    for c in ("camara.url_base", "camara.url_vereadores", "camara.url_sessoes", "camara.url_comissoes", "camara.url_documentos", "thehakon.base_url"):
        v = _texto(cfg, c, [], obrigatorio=False)
        if v is not None and not re.match(r"https?://[^/\s]+", v):
            erros.append(f"{c} deve começar com http:// ou https://")
    try:
        date.fromisoformat(cfg["data_coleta"].strip())
    except ValueError:
        erros.append("data_coleta deve estar no formato AAAA-MM-DD")
    anos = cfg.get("anos")
    if not isinstance(anos, list) or not anos or not all(isinstance(a, int) and not isinstance(a, bool) and 1900 < a < 2200 for a in anos):
        erros.append("anos deve ser uma lista de anos inteiros, ex.: [2025, 2026]")
    relays = cfg.get("relays")
    if relays is not None and (not isinstance(relays, list) or not relays or not all(isinstance(r, str) and r.startswith("wss://") for r in relays)):
        erros.append("relays deve ser uma lista de endereços wss://")
    if erros:
        raise ConfigInvalida("; ".join(erros))
    out = json.loads(json.dumps(cfg))
    for sec in ("cidade", "camara", "perfil", "thehakon"):
        for k, v in out[sec].items():
            if isinstance(v, str):
                out[sec][k] = v.strip()
    for k in ("url_base", "url_vereadores", "url_sessoes", "url_comissoes", "url_documentos"):
        if k in out["camara"]:
            out["camara"][k] = out["camara"][k].rstrip("/")
    out["thehakon"]["base_url"] = out["thehakon"]["base_url"].rstrip("/")
    out["perfil"]["handle"] = out["perfil"]["handle"].lstrip("@")
    out["cidade"]["uf"] = out["cidade"]["uf"].upper()
    out["data_coleta"] = out["data_coleta"].strip()
    out.setdefault("textos", {})
    camara = out["camara"]["nome"]
    out["textos"].setdefault("aviso_independente",
                             f"Este projeto é independente e não é oficial. Não tem ligação com a {camara} nem com a Prefeitura de {out['cidade']['nome']}.")
    out["textos"].setdefault("titulo_executivo", "Prefeito")
    out["camara"].setdefault("url_vereadores", out["camara"]["url_base"])
    out["camara"].setdefault("url_sessoes", out["camara"]["url_base"])
    out["camara"].setdefault("url_comissoes", out["camara"]["url_base"])
    out["camara"].setdefault("url_documentos", out["camara"]["url_base"])
    return out


def carregar(caminho=None):
    caminho = caminho or caminho_config()
    if not os.path.isfile(caminho):
        raise ConfigInvalida(f"config não encontrado em {caminho}: {MSG_FALTA}")
    try:
        with open(caminho, encoding="utf-8") as f:
            cfg = json.load(f)
    except json.JSONDecodeError as e:
        raise ConfigInvalida(f"config com JSON inválido ({e}): corrija {caminho} ou {MSG_FALTA}")
    try:
        return validar(cfg)
    except ConfigInvalida as e:
        raise ConfigInvalida(f"config inválido em {caminho}: {e}")


def carregar_ou_sair(caminho=None):
    try:
        return carregar(caminho)
    except ConfigInvalida as e:
        sys.exit(str(e))


def host(url):
    return urlparse(url).netloc.lower()


def anos_texto(anos):
    anos = [str(a) for a in anos]
    return anos[0] if len(anos) == 1 else ", ".join(anos[:-1]) + " e " + anos[-1]


AVISO_AMOSTRA = "Esta é uma amostra parcial: nem todas as proposições e reuniões do período foram coletadas."


def carregar_cobertura(tratado):
    caminho = os.path.join(tratado, "cobertura.json")
    if not os.path.isfile(caminho):
        return None
    try:
        with open(caminho, encoding="utf-8") as f:
            cob = json.load(f)
    except json.JSONDecodeError as e:
        sys.exit(f"cobertura.json com JSON inválido ({e}): corrija {caminho} ou apague o arquivo")
    anos = cob.get("anos_coletados") if isinstance(cob, dict) else None
    if not isinstance(anos, list) or not anos or not all(isinstance(a, int) and not isinstance(a, bool) for a in anos) or not isinstance(cob.get("amostra"), bool):
        sys.exit(f"cobertura.json inválido em {caminho}: esperado anos_coletados (lista de anos) e amostra (true ou false)")
    return cob


def anos_da_cobertura(cfg, cobertura):
    if cobertura and cobertura["amostra"]:
        return sorted(cobertura["anos_coletados"])
    return cfg["anos"]


def br_data(iso):
    a, m, d = iso.split("-")
    return f"{d}/{m}/{a}"
