# Coletor SPLEGIS

`coletor/splegis.py` coleta, a partir do web service público e dos arquivos XML estáticos de uma câmara que usa a plataforma "SPLEGIS", os dados de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3 (`urllib`, `json` e `xml.etree`).

**Validação:** foi validado em **uma** câmara, com uma coleta limitada de dados reais (um ano, poucas proposições e poucos dias de sessão). Outras câmaras com a mesma plataforma podem ter métodos, tipos ou nomes diferentes. Veja "O que foi validado" e "Limitações" abaixo.

Como reconhecer a plataforma: o site da câmara tem links ou quadros para hosts com "splegis" no nome (consulta, web service e armazenamento dos arquivos). O web service é um `.asmx` com métodos `*JSON` chamados por GET (ex.: `VereadoresCMSPJSON`, `ProjetosPorAnoJSON?ano=`). O `descobrir/descobrir.py` identifica o sinal nos links (veja [descobrir.md](descobrir.md)).

```
python3 coletor/splegis.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200] [--limite-sessoes 15]
```

## Config

Além dos campos de [cidade-config.md](cidade-config.md) (`camara.url_base`, `anos`, `data_coleta`):

| Campo | Obrigatório | Descrição |
|---|---|---|
| `camara.splegis_ws_url` | sim | Endereço do `.asmx` do web service, sem barra final. Ex.: `https://splegis.exemplo.invalid/ws/ws2.asmx` |
| `camara.splegis_dados_url` | não | Pasta dos arquivos estáticos (`Presencas.html`, `PRESENCAS_DD_MM_AAAA.xml`, `VOTACOES_DD_MM_AAAA.xml`). Ex.: `https://dados.exemplo.invalid/pasta`. Sem ele, sessões, presenças, pauta e votos ficam vazios e o coletor avisa |

Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache) e `dados/tratado/`.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). Não há nova tentativa: qualquer erro HTTP, falha de rede, timeout ou certificado inválido interrompe a coleta com mensagem, e a verificação TLS nunca é desligada. A única exceção é o arquivo diário de presenças ou de votações ausente (404), que é anotado como ausente (e não é pedido de novo) e a coleta segue para o próximo dia. Há um teto de requisições (`--max-requisicoes`, padrão 300). Com `--somente-cache` nada vai à rede.

As respostas do web service são grandes (a lista de proposições de um ano passa de 6 MB; a de vereadores, de 1,5 MB): por isso o cache em disco importa.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de proposições, as mais recentes entre os tipos coletados. **Cada proposição custa uma requisição de autoria** |
| `--limite-sessoes` | 15 | Dias de sessão plenária mais recentes (até `data_coleta`). Cada dia custa duas requisições (presenças e votações) |
| `--max-requisicoes` | 300 | Teto de requisições de rede |
| `--somente-cache` | desligado | Não acessa a rede; falha se faltar resposta no cache |

`dados/tratado/cobertura.json` traz `anos_coletados`, `limites` (`materias` e `sessoes`) e `amostra`, `true` quando `--anos` é só parte dos anos do config ou algum limite foi atingido.

## Mapeamento

- **vereadores**: `VereadoresCMSPJSON` traz todos os vereadores da história. Ficam os que têm mandato vigente em `data_coleta` **e** aparecem na lista de presença de algum dia coletado (o arquivo de presença lista todos os vereadores em exercício no dia, presentes ou não). Sem isso, um titular afastado continuaria com mandato vigente no cadastro. Se nenhum dia for coletado, vale só o mandato vigente e o coletor avisa. O partido é a última filiação até `data_coleta`. Só nome parlamentar, partido e link (`camara.url_vereadores` ou `url_base`; o web service não traz página por vereador).
- **proposicoes**: `ProjetosPorAnoJSON` filtrado pelos tipos de `TiposDeMateriaJSON` cujo rótulo oficial começa com "Indicação" (`indicacao`), "Moção" (`mocao`), "Projeto", "Plano Plurianual" ou "Lei Orçamentária" (`projeto`). Os demais tipos (requerimentos, despachos, ofícios etc.) não são coletados. A autoria vem de `ProjetosAutoresJSON` (uma requisição por proposição) e a categoria, do tipo do promovente em `PromoventesCMSPJSON`: vereador, Executivo, Mesa, comissão ou outro. `origem` é `Executivo` quando algum autor é do Executivo. O título é `TIPO número/ano`. `url` é `camara.url_documentos` (ou `url_base`), porque o web service não traz um endereço por proposição. **`situacao` fica vazia**: a listagem não a traz.
- **sessoes / presencas**: as datas vêm do calendário de `Presencas.html`; cada dia lê `PRESENCAS_DD_MM_AAAA.xml` e `VOTACOES_DD_MM_AAAA.xml`. O `id` da sessão é `AAAA-MM-DD-<nome da sessão>` e `url` é a página `VOTACOES_DD_MM_AAAA.html` do dia. Presença é o que o arquivo publica (`Presente`, `Licença`); campo em branco vira `Sem registro de presença`; notas de rodapé são removidas. Hora e vídeo ficam vazios. Reuniões de comissão não são coletadas.
- **pautas**: sessões realizadas têm a pauta montada a partir das votações do dia (`bloco` `discussao_votacao`), com a matéria e o resultado como o arquivo publica. A ementa vem de `ProjetosPorAnoJSON` quando a proposição está nos anos coletados; senão, do próprio arquivo de votações (com entidades HTML decodificadas e espaços repetidos reduzidos). Autoria vem da proposição coletada ou do texto "do ..." da matéria, e fica `outro` quando não casa com nenhum nome conhecido (a Câmara trunca textos longos de autoria). `documento_url` fica vazio. A pauta **prevista** (`PautasSessoesPlenariasJSON`) entra só para datas posteriores a `data_coleta`, como sessão `futura_na_coleta`; para datas passadas, o web service só traz a pauta prevista, não a realizada.
- **votos**: só votações **nominais** (as que listam cada vereador). Votação simbólica lista apenas quem votou contra, sem os demais votos; isso não é convertido em voto, e nenhum voto é deduzido. `votacao_id` é `<id da sessão>-<VotacaoID>` e só existe nas votações nominais.
- **comissoes**: `ComissoesCMSPJSON` traz só os nomes. A composição vem dos cargos de cada vereador cujo órgão é uma dessas comissões, para cada ano coletado em que o cargo esteve vigente. `lista` é `em_exercicio` só no ano de `data_coleta` e com cargo sem data de fim (ou fim posterior a `data_coleta`); senão `atuou_no_ano`. `tipo_comissao` é sempre `Comissão`. Cargos da Mesa não entram.

Campos ausentes ficam vazios ou nulos e o coletor imprime avisos ao final. Revise o resultado e rode `bash wiki/roda.sh` para verificar.

## O que foi validado

Numa coleta real limitada de um ano, com 10 proposições e 4 dias de sessão: a lista de 55 vereadores coincide com a lista de presença do dia mais recente; os números das proposições mais recentes por tipo coincidem com a contagem do ano; em todas as votações nominais coletadas o número de votos é igual a Sim + Não + Abstenção + Branco informado no próprio arquivo; presenças, votos e pauta de sessões realizadas, a pauta prevista e as comissões geraram a wiki e passaram no verificador. O reconhecimento no `descobrir` foi testado na página inicial do site real.

## O que não foi validado

- Câmaras diferentes da usada na validação (tipos de matéria, nomes de métodos e formato dos arquivos XML podem variar).
- Volume completo: coletas com centenas de proposições e de dias de sessão.
- Presenças e votos de dias muito antigos (os formatos dos arquivos XML podem ter mudado).
- Reuniões de comissão, situação das proposições, páginas de proposição e de vereador: não coletadas.

## Limitações

- A amostra por `--limite` usa as proposições mais recentes; sessões usam os dias mais recentes.
- Vereador que aparece nos arquivos do dia sem cadastro entre os vereadores listados fica com `vereador_id` vazio.
- Nomes iguais de promoventes com tipos diferentes (por exemplo, quem foi vereador e depois prefeito) são resolvidos pelo tipo não vereador quando o nome não é de um vereador listado.

## Testes

```
python3 -m unittest discover -s coletor/teste
```

Os testes usam dados fictícios e não acessam a rede.
