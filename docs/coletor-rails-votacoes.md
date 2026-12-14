# Coletor Rails com votações em CSV

`coletor/rails_votacoes.py` coleta, a partir das páginas HTML públicas, os dados de uma câmara cujo portal é uma aplicação Rails com votos nominais publicados em CSV por período, e grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3 (`urllib`, `html.parser` e `csv`); reaproveita o leitor de HTML de `coletor/sistema_legislativo.py`.

**Validação:** foi validado em **uma** câmara, com uma coleta limitada (poucas sessões, ano corrente). Outras câmaras com a mesma plataforma podem ter páginas ou nomes de classe diferentes; o coletor interrompe se não reconhecer a lista de vereadores e avisa sobre o que não conseguiu coletar.

Como reconhecer a plataforma: a página inicial liga `/sessoes_plenarias` e um subdomínio `votacoes.<domínio da câmara>`; as páginas têm `/vereadores`, `/sessoes_plenarias/<id>` e `/processos/<id>`, e o subdomínio serve `/votacoes/por_periodo?format=csv&mes=<m>&ano=<aaaa>`. O `descobrir/descobrir.py` identifica esse sinal (veja [descobrir.md](descobrir.md)).

```
python3 coletor/rails_votacoes.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200] [--limite-sessoes 15]
```

O config precisa de `camara.url_base` (ex.: `https://camara.exemplo.invalid`), `anos` e `data_coleta`. O subdomínio de votos é `votacoes.` mais o domínio de `url_base` (sem `www.`); se for diferente, informe `camara.url_votacoes`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache) e `dados/tratado/`.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco (`dados/bruto/<sha1 da URL, 16 primeiros caracteres>.html`, a mesma convenção dos outros coletores): repetir o comando não repete requisições já feitas. Teto de requisições (`--max-requisicoes`, padrão 300); ao atingi-lo a coleta para. Com `--somente-cache` nada vai à rede.

Página que responde erro (4xx, 5xx, tempo esgotado) é registrada como aviso e aquele ponto é pulado, sem nova tentativa além das já previstas para erros 5xx. Falha de certificado interrompe a requisição na hora; a verificação de certificado nunca é desligada. O coletor não faz login e não acessa área restrita.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de proposições (processos buscados, do mais recente ao mais antigo pelo id) |
| `--limite-sessoes` | 15 | Sessões plenárias mais recentes (até `data_coleta`) e, separadamente, no máximo o mesmo número de sessões futuras |
| `--max-requisicoes` | 300 | Teto de requisições de rede |
| `--somente-cache` | desligado | Não acessa a rede; falha se faltar página |

O coletor grava sempre `dados/tratado/cobertura.json` com `amostra: true`, porque as proposições são derivadas (veja abaixo) e nunca formam a lista completa do ano. `limites` traz `proposicoes` e `sessoes`.

## Mapeamento

- **vereadores**: página `/vereadores` (titulares, quem substitui e quem está em licença). Só nome parlamentar, partido (em maiúsculas) e link; quem substitui não tem perfil próprio e recebe o link da lista.
- **sessoes**: lista `/sessoes_plenarias?page=N` (poucos itens por página) para achar as datas mais recentes; para cada data, o filtro `/sessoes_plenarias?filtros=true&data=DD/MM/AAAA` traz todas as sessões do dia, porque a paginação pode omitir ou repetir sessões da mesma data. Todas são `plenaria`; reuniões de comissão não são coletadas.
- **pautas**: texto da aba Agenda de cada sessão. Cada linha que começa com `PROC. Nº` (ou o formato de requerimento `REQ. Nº ... (Proc. nº ...)`) vira uma matéria: `materia` é o tipo e o número, `ementa` é o trecho literal que começa em "que ..." e `autoria_original` é o trecho "de autoria ...". Pareceres e observações não entram. A pauta de uma sessão passada é a agenda publicada, não prova de que a matéria foi votada naquele dia. A separação em `autoria_original` e `ementa` depende do texto seguir o padrão acima; fora dele, a matéria sai sem ementa.
- **votos**: CSV por mês (`<url_votacoes>/votacoes/por_periodo?format=csv&mes=&ano=`), um por mês coberto pelas sessões passadas escolhidas. Cada coluna é uma votação (cabeçalho traz título, data, resultado, horário e o link do processo) e cada linha um vereador. O voto é o texto da célula (`Sim`, `Não`, `Abstenção`, `Não votou`, `Justificado`, `Representação externa`), nunca deduzido. Células `Em licença ou afastado` e `Suplente fora da vereança` não são voto e ficam de fora; votação em que todas as células são assim (sem registro nominal) não gera `votos.json` nem `votacao_id`, mas seu resultado vai para a pauta. O CSV não traz a sessão: a votação vai para a sessão coletada da mesma data; se houver mais de uma, vale a que tem o mesmo número de processo na pauta e, se ainda houver dúvida, a de maior horário de início anterior ao início da votação. Votação sem sessão coletada na mesma data é ignorada com aviso. `votacao_id` é a data e a hora de início da votação (`AAAAMMDDHHMMSS`).
- **resultado** na pauta: o resultado literal do cabeçalho do CSV, quando a matéria tem votação coletada na mesma sessão (casando pelo número do processo); senão fica nulo.
- **proposicoes**: esta plataforma não tem lista de proposições por ano (o índice de processos responde um PDF). Por isso as proposições são derivadas: o coletor busca a página `/processos/<id>` de cada processo citado nas votações coletadas, no máximo `--limite`. Não é o universo de proposições do ano nem das sessões: processos só citados na pauta, sem votação coletada, não entram (a pauta não traz o id). `ano_listagem` é o ano da votação mais recente coletada, e `data_protocolo` é a data de abertura do processo. O site publica só a sigla do tipo (ex.: `PLE`, `PLL`); `subtipo_rotulo` repete a sigla, `grupo` vem do prefixo (`PL*`, `PR`, `PDL`, `PEL*` = `projeto`; `IND*` = `indicacao`; `MOC*` = `mocao`; o resto = `outro`) e `origem` é `Executivo` quando a sigla é `PLE`/`PLCE` ou o autor é o governo municipal. A ementa é o texto do cabeçalho do processo depois do número SEI.
- **presencas** e **comissoes**: a plataforma não os publica nas páginas coletadas; os arquivos ficam como lista vazia e as páginas correspondentes da wiki são omitidas.

## O que foi validado com dados reais e o que não foi

Validado em uma câmara (coleta limitada, ano corrente): lista de vereadores (todos os itens da página reconhecidos, mesmo total do site), lista de sessões e filtro por data, pauta de sessões plenárias, CSV de votos de um mês, páginas de processo, vínculo entre votação, pauta e sessão (o resultado e o número de votos Sim e Não conferem com o resultado do cabeçalho em amostras), geração da wiki e verificador sobre a amostra.

Não validado: mais de um mês de CSV por coleta, sessões de anos anteriores, sessões solenes e de comissão, sessões com mais de uma votação do mesmo processo no mesmo segundo, pauta com item de formato diferente dos dois descritos, paginação longa, câmaras diferentes da validada.

## Limitações

- O layout das páginas é o da validação. Mudanças de HTML podem exigir ajustes nos parsers.
- Vereador que aparece no CSV e não está na lista atual (por exemplo, quem saiu) fica com `vereador_id` nulo e o nome como o CSV publica; o coletor avisa.
- Autoria escrita de forma diferente do nome parlamentar vira `outro`.
- A pauta de uma sessão pode repetir requerimentos e matérias pendentes que aparecem em várias sessões.

## Testes

```
python3 -m unittest discover -s coletor/teste
```

Os testes usam HTML e CSV fictícios e não acessam a rede.
