---
name: atividade
description: Acrescenta às páginas de cada vereador e à página da lista de vereadores o bloco "Proposições ao longo do tempo" (gráfico e tabela por mês). Ative ao gerar as páginas dos vereadores (passo de geração), quando houver proposicoes.json em dados/tratado.
---

# Skill atividade

## Quando ativar
Ao gerar as páginas dos vereadores (`bash wiki/roda.sh`). O gerador chama a skill sozinho se a pasta `skills/atividade/` existir. Se `proposicoes.json` não existir, a skill é ignorada.

## O que faz
- Página de cada vereador: gráfico (bloco `chart`, por dia; por mês se passar dos limites do bloco) e, logo abaixo, tabela mês a mês de proposições. Vereador sem proposição no período recebe só uma frase.
- Página da lista de vereadores: uma tabela com vereadores em ordem alfabética (linhas) e meses (colunas), igual para todos, e um gráfico por mês para cada vereador com proposição, se o total couber em 40000 bytes; senão, só a tabela.
- Proposição com vários autores conta para cada autor. O período vem de `anos` do config (ou `anos_coletados` de `cobertura.json`, se for amostra, e a página avisa), terminando em `data_coleta`. Proposição sem data de protocolo não entra e é informada.
- Sem ordenar por quantidade, sem rótulo de comparação, sem destaque. Aviso fixo: a contagem não mede sozinha a atuação.

## Dados exigidos
`dados/tratado/proposicoes.json` (`data_protocolo`, `autores` com `categoria` e `vereador_id`), conforme [`docs/formato-dos-dados.md`](../../docs/formato-dos-dados.md).

## Como rodar e conferir
1. `bash wiki/roda.sh` (ou `--exemplo`); o verificador roda no final.
2. `python3 -m unittest discover -s skills/atividade/teste`.
3. Leia a página de um vereador e a lista: o bloco `[source,chart]` deve ter no máximo 400 linhas de dados e 8000 caracteres, e a tabela deve bater com a contagem das proposições nos dados.
4. Confira com o site da câmara que os totais fazem sentido; a skill só repete o que está nos dados.
