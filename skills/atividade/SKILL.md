---
name: atividade
description: Acrescenta às páginas de cada vereador e à página da lista de vereadores o bloco "Proposições ao longo do tempo" (gráfico de linha em cada vereador e gráfico de barras na lista). Ative ao gerar as páginas dos vereadores (passo de geração), quando houver proposicoes.json em dados/tratado.
---

# Skill atividade

## Quando ativar
Ao gerar as páginas dos vereadores (`bash wiki/roda.sh`). O gerador chama a skill sozinho se a pasta `skills/atividade/` existir. Se `proposicoes.json` não existir, a skill é ignorada.

## O que faz
- Página de cada vereador: gráfico de linha (bloco `chart`, por dia; por mês se passar dos limites do bloco), sem tabela. Ao passar o mouse, cada ponto mostra o total e a quebra por tipo (`2025-02-10: 2 | 1 indicação, 1 projeto`). Se o bloco passar de 16000 caracteres ou 400 linhas, tira primeiro o detalhe por tipo e só depois troca dia por mês. Vereador sem proposição no período recebe só uma frase.
- Página da lista de vereadores: um único gráfico de barras horizontais (`tipo: barras`) com todos os vereadores em ordem alfabética (não por quantidade), rótulo = nome parlamentar (sem `:`, até 40 caracteres) e valor = total no período, com a quebra por tipo ao passar o mouse (`3 indicações, 2 projetos`; excedente de 160 caracteres vira "outros"). Mais de 40 vereadores: vários gráficos, em ordem alfabética. Sem tabela mês a mês e sem gráfico por vereador.
- Proposição com vários autores conta para cada autor. O período vem de `anos` do config (ou `anos_coletados` de `cobertura.json`, se for amostra, e a página avisa), terminando em `data_coleta`. Proposição sem data de protocolo não entra e é informada.
- Sem ordenar por quantidade, sem rótulo de comparação, sem destaque de cor. Aviso fixo: a contagem não mede sozinha a atuação.

## Dados exigidos
`dados/tratado/proposicoes.json` (`data_protocolo`, `autores` com `categoria` e `vereador_id`), conforme [`docs/formato-dos-dados.md`](../../docs/formato-dos-dados.md).

## Como rodar e conferir
1. `bash wiki/roda.sh` (ou `--exemplo`); o verificador roda no final.
2. `python3 -m unittest discover -s skills/atividade/teste`.
3. Leia a página de um vereador e a lista: os blocos `[source,chart]` devem ter no máximo 400 linhas de dados e 16000 caracteres, e os valores devem bater com a contagem das proposições nos dados.
4. Confira com o site da câmara que os totais fazem sentido; a skill só repete o que está nos dados.
