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

`ctx` é um dicionário com: `dados(nome)` (lê `dados/tratado/<nome>.json`), `anos` (anos cobertos; em amostra, os de `cobertura.json`), `amostra` (booleano), `data_coleta` (`AAAA-MM-DD`), `vereadores` (lista de `vereadores.json` em ordem alfabética), `d_vereador(v)`, e os auxiliares de texto `esc`, `wl` e `tabela` (os mesmos de `wiki/comum.py`). As skills são chamadas em ordem alfabética de pasta. O código de descoberta está em `wiki/habilidades.py`.

## Regras

- Só biblioteca padrão e só leitura de `dados/tratado/`; sem rede.
- Texto escrito pela skill passa pelo verificador: neutralidade (`wiki/neutralidade.txt`), links permitidos, sem dado pessoal. Sem ranking, sem ordenar por quantidade, sem destaque.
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
2025-02-17: 1
2025-04-22: 2
----
```

Chaves: `titulo`, `por` (`dia` ou `mes`), `inicio` e `fim` (`AAAA-MM-DD`), `unidade`. Depois, uma linha por período com valor maior que zero: `AAAA-MM-DD: N` (`por: dia`) ou `AAAA-MM: N` (`por: mes`), com N inteiro; o renderizador completa os zeros entre `inicio` e `fim`. Máximo de 400 linhas de dados e 8000 caracteres por bloco. Se o formato for inválido, o renderizador mostra o bloco como código, então o conteúdo deve ser legível mesmo assim. Sempre acrescente abaixo do gráfico uma tabela de texto equivalente.

## Skills disponíveis

- [`atividade`](../skills/atividade/SKILL.md): proposições ao longo do tempo (gráfico e tabela por mês) em cada vereador e na lista de vereadores.

## Testes

`python3 -m unittest discover -s skills/<nome>/teste` e `python3 -m unittest discover -s wiki/teste` (este cobre a descoberta).
