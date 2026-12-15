---
name: remuneracao
description: Acrescenta à página da lista de vereadores o card "Valor gasto com a classe" (soma da remuneração total) e, na página de cada vereador, um card com a remuneração dele e um gráfico mensal. Ative ao gerar as páginas dos vereadores, quando houver remuneracoes.json em dados/tratado.
---

# Skill remuneracao

## Quando ativar
Ao gerar as páginas dos vereadores (`bash wiki/roda.sh`). O gerador chama a skill sozinho se a pasta `skills/remuneracao/` existir. Se `remuneracoes.json` não existir, a skill é ignorada. A skill **não coleta**: ela só lê `dados/tratado/remuneracoes.json`, que vem de um coletor (veja `docs/formato-dos-dados.md`).

## O que faz
- Página da lista de vereadores: seção "Remuneração dos vereadores" com um card (bloco de destaque `****`) com o título **Valor gasto com a classe**, "R$" pequeno e o valor grande (`[small]#R$# [big]#1.234.567,00#`), a legenda do período e de quantos vereadores têm valor nos dados. Só o total da classe: sem valor por vereador na lista.
- Página de cada vereador: seção "Remuneração" com o card "Remuneração total do vereador" (soma do período), um gráfico de linha por mês (bloco `chart`, `por: mes`, `unidade: reais`, valor inteiro em reais e o valor exato em `R$ 18.402,02` ao passar o mouse) e os avisos. Vereador sem valor recebe só uma frase.
- O período vai do primeiro ao último mês com valor nos dados, limitado a `anos` do config e a `data_coleta`. O gráfico e o card de cada vereador vão do primeiro ao último mês com valor dele (quem assumiu depois não ganha zeros antes), e meses sem valor nesse intervalo aparecem como zero e são contados na legenda ("o total é parcial"). Se o bloco passar dos limites (400 linhas, 16000 caracteres) ou não houver valor mensal, o gráfico é omitido e o texto avisa.
- Linhas do mesmo vereador e mês são somadas. Linhas inválidas (vereador desconhecido, mês inválido, valor negativo, com mais de 2 casas ou de 1 bilhão ou mais) ou fora do período são ignoradas e contadas na página. Valor em centavos exatos; a skill só soma, sem corrigir nem estimar.
- Sem comparar vereadores, sem ordenar por valor, sem adjetivos; o número grande é a única exceção à regra de "sem destaque" e foi pedido expressamente. O título do card é a fórmula pedida pela pessoa; a legenda diz exatamente o que foi somado (a remuneração total que a câmara publica, e não todo o custo com a classe).

## Dados exigidos
`dados/tratado/remuneracoes.json` (`vereador_id`, `mes`, `valor`), conforme [`docs/formato-dos-dados.md`](../../docs/formato-dos-dados.md). O verificador exige que o texto passe pela neutralidade e não traga dado pessoal.

## Limite conhecido
O estilo do card (`[small]`, `[big]`, papel `card-remuneracao`) depende do renderizador do The Hakon. Se ele não aplicar, o texto continua legível ("R$ 1.234.567,00") mas sem o destaque. Confira a página publicada. A forma do card está em uma função (`_card` em `skill.py`), para trocar o desenho em um único lugar.

## Como rodar e conferir
1. `bash wiki/roda.sh` (ou `--exemplo`); o verificador roda no final.
2. `python3 -m unittest discover -s skills/remuneracao/teste`.
3. Confira o total da classe e o valor de um vereador contra o portal da transparência da câmara; a skill só repete o que está nos dados.
