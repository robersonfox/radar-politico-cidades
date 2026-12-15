# Formato dos dados tratados (`dados/tratado/`)

Este documento é o contrato entre um coletor (de qualquer plataforma de câmara municipal) e os geradores da wiki e dos artigos. O coletor lê o site da câmara, normaliza e grava arquivos JSON em `dados/tratado/`. Os geradores só leem esses arquivos. Todos os exemplos abaixo são fictícios; um conjunto completo está em `exemplo/dados/tratado/`.

Regras gerais:

- Um arquivo por tabela, codificação UTF-8, conteúdo: lista JSON de objetos (`[ {...}, {...} ]`).
- Datas no formato `AAAA-MM-DD` (texto). Horas como texto livre (ex.: `"15:00"`).
- `id` pode ser número ou texto, mas deve ser único dentro do arquivo e igual nas referências entre arquivos.
- Textos oficiais (ementa, título da matéria, situação, resultado, cargo, voto) são gravados exatamente como a câmara publica, sem corrigir nem resumir. A wiki os repete e o verificador exige que toda ementa exista literalmente nos dados.
- Links (`url`, `documento_url`) podem ser absolutos (`https://...`) ou relativos à `camara.url_base` do config (começando com `/`).
- Campos não usados pelos geradores podem existir e são ignorados.
- Só nome parlamentar, partido, cargo, foto oficial (link) e remuneração mensal publicada pela câmara dos vereadores: não coloque CPF, telefone, e-mail, endereço nem data de nascimento.
- Arquivo obrigatório ausente: o gerador falha. `votos.json` é opcional.

## `vereadores.json` (obrigatório)

| Campo | Tipo | Descrição |
|---|---|---|
| `id` | texto | Identificador estável do vereador. Ex.: `"vereador-um"` |
| `nome_parlamentar` | texto | Nome usado nas páginas e para gerar o `d` (`vereador-<nome sem acento>`). Deve ser único |
| `partido` | texto | Sigla em maiúsculas, como a câmara publica. Ex.: `"PSD"` |
| `url` | texto | Perfil oficial do vereador na câmara |
| `foto` | texto/null | Opcional. Link da foto oficial, no domínio da câmara. A wiki mostra a imagem no topo da página do vereador; o link é referenciado, não copiado. Cada coletor preenche o campo só quando a plataforma da câmara expõe a foto; hoje apenas `coletor/cmbh.py` o faz, e nos demais o campo fica ausente |

```json
{"id": "vereador-um", "nome_parlamentar": "Vereador Um", "partido": "PSD", "url": "/vereadores/vereador-um", "foto": "/fotos/vereador-um.jpg"}
```

## `proposicoes.json` (obrigatório)

Uma linha por proposição (indicação, moção, projeto, lei, portaria etc.) dentro dos anos do config.

| Campo | Tipo | Descrição |
|---|---|---|
| `id` | número/texto | Identificador na câmara |
| `grupo` | texto | Agrupamento usado pela wiki, um destes valores: `indicacao`, `mocao`, `projeto`, `norma`, `outro`. É o coletor que mapeia o tipo oficial para o grupo. `projeto` = projetos de lei, de decreto legislativo, de resolução e propostas de emenda; `norma` = leis, decretos legislativos, resoluções e emendas já editados; `outro` = atos administrativos (portarias), que não ganham página de vereador |
| `subtipo` | texto | Identificador do tipo oficial na plataforma. Ex.: `"indicacao"` |
| `subtipo_rotulo` | texto | Nome do tipo como a câmara escreve, usado nos títulos de seção do Executivo. Ex.: `"Projeto de Lei Ordinária"` |
| `titulo` | texto | Título oficial. Ex.: `"Indicação 1/2025"` |
| `numero` | inteiro/null | Número da proposição no ano |
| `ano_listagem` | inteiro | Ano usado para agrupar. Deve estar na lista `anos` do config |
| `data_protocolo` | texto/null | Data do protocolo (`AAAA-MM-DD`) |
| `situacao` | texto | Situação oficial, repetida sem interpretação |
| `autores` | lista | Cada item: `{"original": texto, "categoria": categoria, "vereador_id": id ou null}`. `categoria` é `vereador` (com `vereador_id` de `vereadores.json`), `executivo`, `mesa_diretora`, `comissao` ou `outro` |
| `ementa` | texto | Ementa literal |
| `url` | texto | Página da proposição na câmara |
| `origem` | texto | `"Executivo"` se a proposição é do Poder Executivo, senão `"Legislativo"`. As proposições `Executivo` com `grupo` `projeto` e `norma` formam a raiz do Executivo |

```json
{"id": 1001, "grupo": "indicacao", "subtipo": "indicacao", "subtipo_rotulo": "Indicação", "titulo": "Indicação 1/2025", "numero": 1,
 "ano_listagem": 2025, "data_protocolo": "2025-02-17", "situacao": "Protocolado",
 "autores": [{"original": "Vereador Um", "categoria": "vereador", "vereador_id": "vereador-um"}],
 "ementa": "Indica ao Poder Executivo a manutenção da iluminação da Praça Exemplo.", "url": "/documentos/indicacao-1-2025-1001", "origem": "Legislativo"}
```

## `sessoes.json` (obrigatório)

Uma linha por reunião, plenária ou de comissão.

| Campo | Tipo | Descrição |
|---|---|---|
| `id` | número/texto | Identificador na câmara |
| `url` | texto | Página da reunião |
| `titulo` | texto | Título oficial |
| `data` | texto | `AAAA-MM-DD` |
| `hora` | texto/null | Hora da reunião |
| `tipo` | texto | Tipo da sessão (ex.: `"Ordinária"`, `"Extraordinária"`); entra no `d` da página: `sessao-<data>-<tipo>`. Duas sessões plenárias no mesmo dia e tipo ganham o `id` no sufixo |
| `categoria` | texto | `plenaria` ou `comissao` |
| `comissao` | texto/null | Nome da comissão (igual ao `comissao` de `comissoes.json`) quando `categoria` é `comissao` |
| `futura_na_coleta` | booleano | `true` se a data é posterior à `data_coleta`: só pauta, sem presença nem resultado |
| `video` | texto/null | Link do vídeo, se houver |

## `presencas.json` (obrigatório; pode ser lista vazia)

| Campo | Tipo | Descrição |
|---|---|---|
| `sessao_id` | número/texto | `id` em `sessoes.json` |
| `vereador_id` | texto/null | `id` em `vereadores.json`; linhas com `null` são ignoradas |
| `nome_completo` | texto | Nome como aparece na lista de presença (usado só se o vereador não for encontrado) |
| `situacao` | texto | Registro da câmara. Ex.: `"Presente"`, `"Ausente"`, `"Ausência justificada"` |

## `pautas.json` (obrigatório; pode ser lista vazia)

Uma linha por matéria da pauta de uma reunião.

| Campo | Tipo | Descrição |
|---|---|---|
| `sessao_id` | número/texto | `id` em `sessoes.json` |
| `bloco` | texto | `apresentacao` (matérias apresentadas) ou `discussao_votacao` (em discussão e votação) |
| `ordem` | inteiro | Ordem na pauta |
| `materia` | texto | Título da matéria. Matérias que começam com `Veto` formam a página de vetos do Executivo |
| `resultado` | texto/null | Resultado oficial. Ex.: `"Aprovado"` |
| `autoria_original` | texto | Autoria como a câmara escreve (usada quando a categoria é `comissao`) |
| `autores_vereadores_ids` | texto | `id` dos vereadores autores, separados por `;` (vazio se nenhum) |
| `autor_categorias` | texto | Categorias de autoria, separadas por `;`: `vereador`, `executivo`, `mesa_diretora`, `comissao`, `outro` |
| `ementa` | texto/null | Ementa literal |
| `documento_url` | texto/null | Página da matéria na câmara |
| `votacao_id` | número/texto/null | Liga a matéria às linhas de `votos.json` |

## `comissoes.json` (obrigatório; pode ser lista vazia)

Uma linha por membro de comissão em cada ano.

| Campo | Tipo | Descrição |
|---|---|---|
| `ano_referencia` | inteiro | Ano da composição |
| `comissao` | texto | Nome oficial. Gera o `d` `comissao-<nome sem acento, sem "de/da/e">`; os nomes não podem gerar `d` repetido nem um `d` que seja prefixo de outro |
| `tipo_comissao` | texto | Ex.: `"Comissão permanente"` |
| `lista` | texto | `em_exercicio` ou `atuou_no_ano` |
| `cargo` | texto | Ex.: `"Presidente"`, `"Relator"`, `"Membro"` |
| `membro` | texto | Nome como a câmara publica |
| `vereador_id` | texto/null | `id` em `vereadores.json` |
| `inicio`, `fim` | texto/null | Período (`AAAA-MM-DD`), quando a câmara informa |

## `votos.json` (opcional)

Só existe se a câmara publica o voto com o nome do vereador. Nunca deduza voto.

| Campo | Tipo | Descrição |
|---|---|---|
| `sessao_id` | número/texto | `id` em `sessoes.json` |
| `votacao_id` | número/texto | Igual ao `votacao_id` em `pautas.json` |
| `materia` | texto | Título da matéria votada |
| `vereador_id` | texto/null | `id` em `vereadores.json` |
| `parlamentar` | texto | Nome como a câmara publica (usado se o vereador não for encontrado) |
| `voto` | texto | Registro da câmara. Ex.: `"Favorável"`, `"Contra"`, `"Abstenção"` |

## `remuneracoes.json` (opcional)

Remuneração total paga a cada vereador por mês, como a câmara publica (portal da transparência). Só a skill `remuneracao` lê este arquivo; nenhum coletor o grava hoje. Sem o arquivo, a skill é ignorada.

| Campo | Tipo | Descrição |
|---|---|---|
| `vereador_id` | texto | `id` do vereador em `vereadores.json` |
| `mes` | texto | `AAAA-MM`, mês de competência |
| `valor` | número | Valor em reais, com até 2 casas decimais, maior ou igual a zero |

```json
{"vereador_id": "vereador-um", "mes": "2025-02", "valor": 18402.02}
```

Linhas do mesmo vereador e mês são somadas. Linhas com vereador desconhecido, mês inválido, valor negativo ou fora do período são ignoradas e contadas no texto da página. O coletor grava uma linha por pagamento publicado e não repete linhas (a skill soma o que está no arquivo, então uma linha repetida dobra o mês) e registra no próprio doc se o valor é bruto ou líquido e se inclui verbas. Valores com mais de 2 casas ou de 1 bilhão de reais ou mais são ignorados. Só valores publicados pela câmara; a skill apenas soma, sem estimar nem corrigir.

## `cobertura.json` (opcional)

Gravado pelos coletores (SAPL, Sistema Legislativo, SPLEGIS, Câmara sem Papel, SAGL, Ágape SPL, Exportação JSON, Rails com votações em CSV, HTML paginado, Soluções Públicas, PLE e SUAP; o Sistema Legislativo, o SPLEGIS, a Câmara sem Papel, o Ágape SPL, a Exportação JSON e o HTML paginado gravam só `materias` e `sessoes` em `limites`, o Rails com votações em CSV só `proposicoes` e `sessoes`, e as Soluções Públicas, o PLE e o SUAP só `materias`). Diz se os dados são uma amostra: `{"anos_coletados": [2026], "amostra": true, "limites": {"materias": 200, "sessoes": 15, "normas": 30}}`. Com `amostra` verdadeiro, as páginas e os artigos usam `anos_coletados` nos textos de cobertura e avisam que a coleta é parcial. Sem o arquivo, os dados são tratados como completos e os anos vêm do config.

## O que pode ficar específico demais para um modelo único

- `grupo` e `origem` dependem de o coletor mapear o tipo oficial da câmara; câmaras com tipos diferentes (por exemplo, sem "moção") apenas deixam o grupo sem linhas.
- `futura_na_coleta` e `categoria`/`comissao` em `sessoes.json` precisam ser calculados pelo coletor (a lista de reuniões nem sempre separa comissão de plenário).
- `autor_categorias`, `autores_vereadores_ids` e `autoria_original` em `pautas.json` repetem em texto o que `autores` faz em `proposicoes.json`.
- Câmaras que não publicam presença, pauta, votos ou composição de comissões: entregue as listas vazias; as páginas correspondentes são omitidas.
- A raiz do Executivo assume prefeito (`textos.titulo_executivo` no config muda só o título).
