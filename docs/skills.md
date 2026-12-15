# Skills

Uma skill é uma extensão em `skills/<nome>/` que acrescenta texto às páginas geradas da wiki. O gerador descobre as skills presentes na pasta `skills/`: não há lista no código nem configuração. Sem skills, ou sem os dados que uma skill exige, a geração segue como antes.

## Estrutura

```
skills/<nome>/
  SKILL.md      frontmatter name e description; quando ativar, o que faz, dados exigidos, como rodar e conferir
  skill.py      módulo Python, só biblioteca padrão
  teste/        testes unittest com dados fictícios
```

Pastas que começam com `.` ou `_` e pastas sem `skill.py` são ignoradas. A pasta pode ser trocada pela variável `SKILLS_DIR` (padrão: `skills/`).

## Contrato do `skill.py`

| Nome | Obrigatório | Descrição |
|---|---|---|
| `DADOS` | não | Lista de arquivos de `dados/tratado/` sem a extensão (ex.: `["proposicoes"]`). Se algum faltar, a skill é ignorada |
| `bloco_vereador(ctx, vereador)` | não | Devolve AsciiDoc (texto, com o título de seção `==`) para o fim do resumo da página de cada vereador, ou `None` |
| `bloco_lista(ctx)` | não | Devolve AsciiDoc para a página da lista de vereadores (`vereadores`), ou `None` |
| `RAIZ` e `paginas(ctx, wiki)` | não, sempre juntos | Para a skill que cria páginas próprias. `RAIZ` é `{"d": "<raiz>", "tags": [...]}`; o gerador cria uma `Wiki` com esse `d` e as `tags` e passa ao `paginas`, que registra as páginas nela (`wiki.guarda(...)` ou `ctx["comum"].paginar(wiki, ...)`). A raiz precisa estar em `RAIZES_OPCIONAIS` de `wiki/hierarquia.py`, com a regra de pai das páginas filhas. Sem páginas registradas, o gerador apenas apaga as páginas da execução anterior dessa raiz |

`ctx` é um dicionário com: `dados(nome)` (lê `dados/tratado/<nome>.json`), `anos` (anos cobertos; em amostra, os de `cobertura.json`), `amostra` (booleano), `data_coleta` (`AAAA-MM-DD`), `vereadores` (lista de `vereadores.json` em ordem alfabética), `d_vereador(v)`, e os auxiliares de texto `esc`, `wl` e `tabela` (os mesmos de `wiki/comum.py`) e `comum` (o próprio módulo `wiki/comum.py`, para `paginar`, `item_proposicao`, `url_macro`, `ascii_slug` e as constantes do config). As skills são chamadas em ordem alfabética de pasta. O código de descoberta está em `wiki/habilidades.py`.

## Regras

- Só biblioteca padrão e só leitura de `dados/tratado/`; sem rede.
- Texto escrito pela skill passa pelo verificador: neutralidade (`wiki/neutralidade.txt`), links permitidos, sem dado pessoal. Sem ranking, sem ordenar por quantidade, sem destaque (única exceção: o número grande do card da skill `remuneracao`, pedido expressamente).
- Respeitar o limite de evento (131072 bytes; o verificador usa 114688) e usar textos oficiais literais.
- Em amostra parcial (`cobertura.json`), dizer que a contagem é parcial.
- Dados reais da cidade ficam fora do repositório; testes só com dados fictícios.

## Bloco `chart`

Gráficos são blocos de código com linguagem `chart` (em AsciiDoc, `[source,chart]`), com linhas `chave: valor`:

```
[source,chart]
----
titulo: Proposições por dia: Vereador Um
por: dia
inicio: 2025-01-01
fim: 2026-03-01
unidade: proposições
2025-02-17: 1 | 1 indicação
2025-04-22: 2 | 1 indicação, 1 projeto
----
```

Chaves: `tipo` (`linha`, o padrão, ou `barras`), `titulo` (até 80 caracteres), `unidade` (até 30), e, só na linha, `por` (`dia` ou `mes`), `inicio` e `fim` (`AAAA-MM-DD`). Depois, as linhas de dados, com N inteiro e um detalhe opcional depois de `|` (texto puro, uma linha, até 160 caracteres), mostrado ao passar o mouse. Máximo de 400 linhas de dados e 16000 caracteres por bloco. Se o formato for inválido, o renderizador mostra o bloco como código, então o conteúdo deve ser legível mesmo assim.

- **Linha**: uma linha por período com valor maior que zero, `AAAA-MM-DD: N | detalhe` (`por: dia`) ou `AAAA-MM: N | detalhe` (`por: mes`); o renderizador completa os zeros entre `inicio` e `fim`.
- **Barras**: sem `por`, `inicio` e `fim`; uma linha por barra, `Rótulo: N | detalhe`, com N inteiro maior ou igual a zero. O rótulo tem até 40 caracteres e não tem `:`; a ordem escrita é preservada; no máximo 40 barras.

```
[source,chart]
----
tipo: barras
titulo: Proposições por vereador
unidade: proposições
Vereador Um: 3 | 2 indicações, 1 projeto
Vereador Dois: 0
----
```

## Skills disponíveis

- [`bairros`](../skills/bairros/SKILL.md): raiz `bairros` e uma página por bairro citado nas ementas das proposições dos vereadores, com os nomes como a câmara escreve (não é lista oficial de bairros).
- [`remuneracao`](../skills/remuneracao/SKILL.md): card "Valor gasto com a classe" na lista de vereadores e, em cada vereador, card com a remuneração total e gráfico mensal, a partir de `remuneracoes.json`.
- [`atividade`](../skills/atividade/SKILL.md): proposições ao longo do tempo: gráfico de linha em cada vereador e gráfico de barras na lista de vereadores, com a quebra por tipo ao passar o mouse.

## Testes

`python3 -m unittest discover -s skills/<nome>/teste` e `python3 -m unittest discover -s wiki/teste` (este cobre a descoberta).
