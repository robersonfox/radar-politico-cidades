# Estrutura da wiki

Gerada por `wiki/roda.sh` a partir de `dados/tratado/` e de `cidade.config.json` (sem rede, sem assinatura). Os eventos kind 30818 não assinados ficam em `saida/wiki/eventos/` e o texto AsciiDoc em `saida/wiki/entradas/`. Regras: neutralidade total (ordem alfabética ou cronológica, sem nota, comparação ou adjetivo), só dado oficial com link da página da câmara, voto individual só quando a câmara publica o nome.

## 1. Raízes e hierarquia (máximo 2 níveis abaixo da raiz)

Toda página tem a tag `parent`, exceto as 3 raízes. A regra única está em `wiki/hierarquia.py` (`pai()`), usada pelos geradores e pelo `verificar.py`.

| Raiz (`d`) | Título | Gerador |
|---|---|---|
| `vereadores` | Vereadores | `gerar_wiki.py` |
| `prefeito` | Prefeito (ou o valor de `textos.titulo_executivo`) | `gerar_prefeito.py` |
| `comissoes-e-sessoes` | Comissões e sessões | `gerar_comissoes_sessoes.py` |
| `bairros` | Bairros (opcional) | skill `bairros`, chamada por `gerar_wiki.py`; só existe se algum bairro for citado nas ementas |

Árvore:

- `vereadores` -> `vereador-<nome>` (um por vereador) -> subpáginas: `-indicacoes-<ano>`, `-mocoes`, `-projetos`, `-leis-e-normas` (só as que têm itens), `-presenca`, `-votos` (só existe se os dados trouxerem votos nominais). Páginas grandes se dividem em `-parte-2`, `-parte-3` (filhas do mesmo pai).
- `prefeito` -> `prefeito-projetos-<ano>`, `prefeito-leis-<ano>`, `prefeito-vetos` (só as que têm itens).
- `bairros` -> `bairro-<nome>` (um por bairro citado nas ementas; listas longas se dividem em `-parte-N`, filhas do bairro; o pai é sempre `bairros`, nunca outro bairro cujo nome seja prefixo). Raiz opcional, criada pela skill `bairros`.
- `comissoes-e-sessoes` -> `comissao-<nome>` (uma por comissão dos dados) -> `comissao-<nome>-reunioes-<ano>`; e `sessoes-plenarias-<ano>` -> `sessao-AAAA-MM-DD-<tipo>` (uma por sessão plenária; sessões muito longas se dividem em `-parte-N`, filhas do índice do ano).
- Os artigos (apresentação, glossário e classificação dos partidos) não são páginas da wiki: ficam em `saida/artigos/` e são publicados como artigos do perfil. As páginas da wiki linkam para o glossário e para a classificação.

## 2. Convenção dos `d`

`vereador-<nome parlamentar sem acento>`, `prefeito-<assunto>`, `comissao-<nome sem "de/da/e">`, `sessoes-plenarias-<ano>`, `sessao-<data>-<tipo>` (duas sessões no mesmo dia e tipo ganham o id da câmara no sufixo). O `d` não muda depois de publicado. O `d` de um artigo é o título em minúsculas, sem acento, com tudo que não é letra ou número trocado por hífen (a mesma regra do The Hakon).

## 3. Onde entra cada dado

| Dado (`dados/tratado`) | Onde aparece |
|---|---|
| `vereadores` | raiz `vereadores`, título e partido de cada vereador |
| `proposicoes` (autoria de vereador, por `grupo`) | subpáginas do vereador, por tipo e ano |
| `proposicoes` (`origem` Executivo) | `prefeito-projetos-*` (`grupo` projeto) e `prefeito-leis-*` (`grupo` norma) |
| `pautas` (matéria que começa com "Veto") | `prefeito-vetos` |
| `comissoes` | página da comissão (membros por ano, cargo, período) e seção de comissões do vereador |
| `sessoes`, `pautas`, `presencas` | página da sessão plenária; reuniões de comissão nas páginas `-reunioes-<ano>`; presença no `-presenca` do vereador |
| `votos` | página da sessão e `vereador-<nome>-votos`, só quando os dados trazem voto nominal |

O formato de cada arquivo está em `formato-dos-dados.md`.

## 4. O que fica de fora

- Proposições com `grupo` `outro` (por exemplo portarias): contam na cobertura da raiz, sem página própria.
- Proposições da Mesa Diretora e de comissão: contam na cobertura da raiz, sem página própria de autor.
- Tramitação detalhada, anexos, atas e textos de PDF.
- Nome completo, filiação, nascimento e demais dados pessoais: só nome parlamentar, partido, cargo, foto oficial (link do site da câmara) e remuneração mensal publicada pela câmara.
- Autor x coautor: a câmara lista todos os autores num campo só; a wiki não separa.
- Qualquer classificação temática de assunto: não usada, só o tipo oficial.
- Votos: se os dados não trouxerem, nada é deduzido de placar ou resultado.
- Anos fora da lista `anos` do config.

## 5. Verificação

`wiki/verificar.py` confere:

- evento válido (kind, sem `id`/`pubkey`/`sig`, `d` igual ao arquivo, resumo de até 160 caracteres, conteúdo igual à entrada `.adoc`);
- só as raízes sem `parent`; `parent` existe e segue a regra; sem ciclos; profundidade até 2;
- wikilinks sem quebra;
- tamanho do evento abaixo de 112 KB (folga de 16 KB para o rodapé de visitas; o limite do relay é 128 KB);
- toda ementa existe literalmente nos dados;
- todo link é do domínio da câmara (`camara.url_base`), de um artigo do projeto ou da fonte acadêmica da classificação;
- sem e-mail, telefone ou CPF;
- linter de neutralidade: nenhuma palavra de `wiki/neutralidade.txt` (verbos que atribuem mérito, comparativos, adjetivos de julgamento) nos textos escritos pelo projeto. Ementas e textos copiados dos dados ficam de fora. A lista pode ser trocada por `textos.lista_neutralidade` no config;
- artigos em `saida/artigos/`: `d` igual ao slug do título, resumo de até 160 caracteres, tags, neutralidade e links permitidos.

Para testar o pipeline completo sem dados reais: `bash wiki/roda.sh --exemplo` e `python3 -m unittest discover -s wiki/teste`.
