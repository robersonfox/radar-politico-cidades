# Coletor SUAP

`coletor/suap.py` coleta as **proposições** de uma câmara que publica a consulta pública de processos do SUAP (módulo Processo Eletrônico) e grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3 (`urllib` e `html.parser`, reaproveitando o leitor de HTML e o cliente com cache de [coletor-sistema-legislativo.md](coletor-sistema-legislativo.md)).

**Validação:** o conector foi validado com dados reais em **uma** instalação do SUAP, no ano corrente e apenas em parte das páginas (veja "O que foi validado" abaixo). Outras instalações podem exigir ajustes nos parsers.

Como reconhecer a plataforma: o site da câmara liga à consulta pública do SUAP (`<endereço do SUAP>/camara/consulta_publica/`), sem login nem captcha. O `descobrir/descobrir.py` identifica esse link e preenche `camara.suap_url` (veja [descobrir.md](descobrir.md)).

```
python3 coletor/suap.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200] [--max-requisicoes 100] [--somente-cache]
```

O config precisa de `camara.suap_url` (ex.: `https://suap.exemplo.invalid`, sem barra final), `anos` e `data_coleta`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das páginas) e `dados/tratado/`.

## O que o SUAP publica (e o que não)

A consulta pública é um formulário GET, em HTML, em `<suap_url>/camara/consulta_publica/?classificacao=<código>&ano=<ano>&consultapublicaprocesso_form=Enviar`, com resultado paginado (`&page=N`, 20 processos por página). Cada processo traz número, assunto (tipo, número e ementa em um só texto), interessados (autoria), setor, data de criação e situação. O detalhe do processo só lista arquivos PDF.

Não há, em página estruturada: votos, presenças, pautas, sessões, comissões nem lista de vereadores. Por isso `vereadores.json`, `sessoes.json`, `presencas.json`, `pautas.json`, `comissoes.json` e `votos.json` saem como **listas vazias** (a wiki omite as páginas correspondentes) e a autoria nunca é ligada a um vereador (`vereador_id` nulo). Se a câmara tiver outra fonte para vereadores, é preciso outro conector ou preenchimento à parte.

## Certificado do servidor

A verificação de TLS fica sempre ligada. Servidores que enviam a cadeia de certificado incompleta falham na coleta direta. Nesse caso o cache pode ser pré-carregado: baixe as páginas por outro meio, com a mesma pausa e os mesmos limites, e salve cada uma em `dados/bruto/<sha1 da URL completa, 16 primeiros caracteres>.html`; depois rode o conector com `--somente-cache`. A solução definitiva é o servidor passar a enviar a cadeia completa.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). O teto de requisições é `--max-requisicoes` (padrão 100); ao atingi-lo a coleta para com mensagem. Com `--somente-cache` nada vai à rede: se faltar uma página no cache, a execução para e informa qual.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de proposições (somando os anos). Os processos mais recentes vêm primeiro |
| `--max-requisicoes` | 100 | Teto de requisições de rede |
| `--somente-cache` | desligado | Não acessa a rede; falha se faltar página |

O coletor grava também `dados/tratado/cobertura.json` com `anos_coletados`, `limites` (`materias`) e `amostra`, que é `true` quando `--anos` é só parte dos anos do config ou quando o limite foi atingido. Para uma coleta completa, use `--limite` alto e aumente `--max-requisicoes` (um ano pode ter dezenas de páginas).

## Mapeamento

- **Classificações**: lidas do formulário público. As que se chamam "Legislativo" (por exemplo, Processo Legislativo) são coletadas; as demais (por exemplo, Processo Administrativo) não são proposições e são só citadas nos avisos.
- **Tipo e número**: o SUAP não tem campo de tipo da proposição; o tipo vem do início do assunto, no padrão `<tipo> nº <número>/<ano> - <ementa>`, e o `grupo` segue o mesmo critério do coletor Sistema Legislativo (projetos, propostas de emenda, leis, decretos, resoluções, indicações, moções, requerimentos). Processos cujo assunto não tem esse padrão ou cujo tipo não é proposição (ofícios, emendas, pareceres, arquivamentos) são ignorados, e o aviso final diz quantos e os tipos mais comuns. O `titulo` e a `ementa` são o texto do assunto, sem reescrever; erros de digitação da câmara permanecem.
- **proposicoes**: `id` é o identificador do processo na URL; `ano_listagem` é o ano da consulta (ano do processo), que pode diferir do ano do número da proposição; `data_protocolo` é a data de criação do processo; `situacao` é a situação exibida (por exemplo, "Em trâmite"); `url` é a página do processo no SUAP (endereço de `camara.suap_url`).
- **autores**: o campo "Interessados" dividido por vírgula. "Prefeito..." ou "Executivo" vira `executivo` (e `origem` `Executivo`), "Mesa..." vira `mesa_diretora`, "Comissão..." vira `comissao`; qualquer outro nome vira `outro`, porque não há lista de vereadores para confirmar quem é vereador.

## O que foi validado

Com dados reais de uma instalação do SUAP, no ano corrente, a partir de um cache pré-carregado (por causa da cadeia de certificado incompleta do servidor, que também impediu a coleta direta):

- O formulário foi lido e só a classificação legislativa foi usada; a administrativa foi ignorada.
- 33 das 66 páginas de resultado do ano foram lidas (a 34ª respondeu erro do servidor e a validação parou ali, sem insistir). Delas saíram 400 proposições (`--limite 400`), sem identificador repetido, todas com ementa; o restante dos processos lidos (ofícios, emendas, arquivamentos e similares) foi ignorado com aviso.
- O gerador da wiki e o verificador passaram sobre essa amostra; só as páginas do Executivo são geradas, porque não há vereadores.

## O que não foi validado

- A coleta do ano inteiro (todas as páginas) e de anos anteriores. Processos criados antes de 1º de fevereiro de 2022 podem exigir busca por texto de assunto no site, e o coletor não faz essa busca.
- A coleta direta pela rede (a validação usou cache pré-carregado).
- Outras instalações do SUAP, outras classificações além de legislativa e administrativa, e processos com vários interessados separados por outro caractere que não a vírgula.
- Qualquer dado de vereadores, sessões, presenças, pautas, comissões e votos: o conector não os coleta.

## Limitações

- O tipo da proposição depende de como a câmara escreve o assunto; grafias fora do padrão ficam de fora (com aviso) ou com o rótulo como foi escrito.
- Proposições cujo processo foi criado em outro ano podem aparecer no ano do processo.
- A coleta completa de um ano leva dezenas de requisições com pausa de 2 s.

## Testes

```
python3 -m unittest discover -s coletor/teste
```

Os testes usam HTML fictício e não acessam a rede.
