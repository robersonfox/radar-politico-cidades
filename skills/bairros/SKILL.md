---
name: bairros
description: Cria a raiz `bairros` e uma página por bairro citado nas ementas das proposições dos vereadores (nomes como a câmara escreve, com a lista de proposições e dos vereadores de cada um). Ative ao gerar a wiki (passo de geração), quando houver proposicoes.json em dados/tratado.
---

# Skill bairros

## Quando ativar
Ao gerar a wiki (`bash wiki/roda.sh`). O gerador chama a skill sozinho se a pasta `skills/bairros/` existir. Se `proposicoes.json` não existir, a skill é ignorada. Se nenhuma ementa citar bairro, nenhuma página é criada.

## O que faz
- Lê a `ementa` das proposições em que algum vereador consta na autoria e extrai o nome escrito depois de "bairro" ou "bairros" (com inicial maiúscula; em "bairros" aceita lista separada por vírgula ou "e"). Ementa escrita em caixa alta é ignorada, porque não dá para separar o nome do resto da frase.
- Raiz `bairros`: aviso de que **não é a lista oficial de bairros**, os nomes em ordem alfabética por letra, com a contagem de proposições de cada um, e a seção "Nomes parecidos" (grafia próxima, ou um nome igual a outro com prefixo). Os nomes **não são corrigidos nem juntados**.
- Página `bairro-<nome>`: proposições que citam o bairro (mais recentes primeiro, com ementa literal, situação oficial e link da Câmara), vereadores com proposições no bairro em ordem alfabética, e as grafias alternativas do nome. Listas longas se dividem em `-parte-N`.
- Uma proposição que cita dois bairros aparece nas duas páginas. Sem nota, sem ordenação por quantidade, sem comparação entre bairros.

## Dados exigidos
`dados/tratado/proposicoes.json` (`ementa`, `autores` com `categoria` e `vereador_id`, `data_protocolo` para ordenar) e `vereadores.json`, conforme [`docs/formato-dos-dados.md`](../../docs/formato-dos-dados.md).

## Limites conhecidos
- A extração é por texto: pode pegar parte do nome, nome popular ou algo que não é bairro, e perde o bairro que a ementa não cita com a palavra "bairro". A página avisa isso.
- Só proposições de vereadores. Executivo, Mesa Diretora e comissões não entram.
- Não há `ruas-repetidas`, `localidades` nem página de bairros por vereador.

## Como rodar e conferir
1. `bash wiki/roda.sh` (ou `--exemplo`); o verificador roda no final.
2. `python3 -m unittest discover -s skills/bairros/teste`.
3. Leia a raiz `bairros` e duas páginas de bairro; compare dois ou três nomes e contagens com a busca de proposições no site da câmara.
