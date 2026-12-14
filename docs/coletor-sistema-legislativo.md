# Coletor Sistema Legislativo

`coletor/sistema_legislativo.py` coleta, a partir das páginas HTML públicas, os dados de uma câmara que usa a plataforma "Sistema Legislativo" e grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3 (`urllib` e `html.parser`).

**Validação:** foi validado em **uma** câmara. Outras câmaras com a mesma plataforma podem ter páginas ou nomes de classe diferentes e exigir ajustes nos parsers; o coletor avisa quando não reconhece vereadores ou tipos de documento.

Como reconhecer a plataforma: o site da câmara tem links ou imagens em `*.sistemalegislativo.com.br` e endereços do tipo `/documentos/tipo:.../subtipo:...`, `/sessoes/ano:AAAA` e `/vereadores`. O `descobrir/descobrir.py` identifica esse sinal (veja [descobrir.md](descobrir.md)).

```
python3 coletor/sistema_legislativo.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200]
```

O config precisa de `camara.url_base` (ex.: `https://camara.exemplo.invalid`, o endereço que serve a plataforma), `anos` e `data_coleta`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das páginas) e `dados/tratado/`.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). Há um teto de requisições (`--max-requisicoes`, padrão 300, maior que o do SAPL porque cada votação nominal é uma página); ao atingi-lo a coleta para com mensagem.

## Cache compatível

Cada página é salva em `dados/bruto/<sha1 da URL completa, 16 primeiros caracteres>.html`. Quem já tem um cache bruto com essa convenção (mesma URL, mesmo hash) reaproveita as páginas sem pedir de novo. As URLs seguem o padrão da plataforma, por exemplo `<url_base>/documentos/tipo:<tipo>/subtipo:<subtipo>/ano:<ano>/ordem:Documento.ano%20DESC%2CDocumento.numero%20DESC[/page:<n>]`.

Com `--somente-cache` nada vai à rede: se faltar uma página no cache, a execução para e informa qual. Serve para regerar os dados tratados a partir de um cache existente.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de proposições (somando todos os tipos e anos, na ordem do menu do site) |
| `--limite-sessoes` | 15 | Sessões plenárias mais recentes (até `data_coleta`) e, separadamente, reuniões de comissão mais recentes; no máximo o mesmo número de sessões futuras de cada categoria. Presenças, pauta e votos vêm das sessões escolhidas |
| `--max-requisicoes` | 300 | Teto de requisições de rede |
| `--somente-cache` | desligado | Não acessa a rede; falha se faltar página |

Para uma coleta completa, use limites altos e aumente `--max-requisicoes`. O coletor grava também `dados/tratado/cobertura.json` com `anos_coletados`, `limites` (`materias` e `sessoes`) e `amostra`, que é `true` quando `--anos` é só parte dos anos do config ou quando algum limite foi atingido.

## Mapeamento

- **Tipos de proposição**: não ficam fixos no código. O coletor lê o índice `<url_base>/documentos`, junta os links `.../tipo:X/subtipo:Y` e usa o rótulo oficial do menu para decidir o `grupo`: começa com "Indicação" → `indicacao`; "Moção" → `mocao`; "Projeto..." e "Proposta de Emenda..." → `projeto`; "Lei...", "Decreto...", "Resolução..." e "Emenda à Lei Orgânica" → `norma`; "Requerimento", "Portaria" e "Instrução Normativa" → `outro`. Outros rótulos (por exemplo, ofícios) não são coletados. `subtipo` é o identificador do tipo na URL e `subtipo_rotulo` é o rótulo do menu.
- **proposicoes**: vêm das páginas de listagem por tipo e ano (título, número, data do protocolo, situação, autoria e ementa como o site publica); as páginas de detalhe não são lidas. `origem` é `Executivo` quando algum autor é o Poder Executivo ou o rótulo do tipo cita o Executivo; senão `Legislativo`. A autoria vira `vereador` (nome completo ou parlamentar igual ao de um vereador listado), `executivo`, `mesa_diretora`, `comissao` ou `outro`.
- **vereadores**: página de vereadores em exercício (o link `mandato:.../exercicio:1` é descoberto em `/vereadores`). Só nome parlamentar, partido e link. O nome completo é usado apenas para casar autoria e presença e não é gravado.
- **comissoes**: página `/comissoes` (que traz o ano corrente) e `/comissoes/ano:<ano>` para os outros anos coletados; `lista` é `em_exercicio` ou `atuou_no_ano`, como o site separa.
- **sessoes / presencas / pautas / votos**: lista `/sessoes/ano:<ano>` e página de cada sessão escolhida. A sessão é de comissão quando o título cita "Comissão" e o nome casa com uma comissão de `comissoes.json`; reuniões de comissão sem composição são descartadas, com aviso. A presença é o que a página publica (`Presente`, `Ausente`). Pauta é a lista de matérias de apresentação e de discussão e votação, com o resultado literal. O voto de cada vereador vem da página de votação nominal da própria sessão (só no domínio da câmara) e nunca é deduzido.

Campos ausentes ficam vazios ou nulos e o coletor imprime avisos ao final. Revise o resultado e rode `bash wiki/roda.sh` para verificar.

## Limitações

- O layout das páginas é o da validação em uma câmara. Mudanças de HTML entre câmaras ou versões da plataforma podem exigir ajustes em `coletor/sistema_legislativo.py`.
- A amostra por `--limite` percorre os tipos na ordem do menu do site, então tipos listados primeiro ocupam a amostra.
- Autoria escrita de forma abreviada ou diferente do nome do vereador vira `outro`.
- Nomes iguais de vereadores com mesmo nome completo ou parlamentar não são diferenciados.

## Testes

```
python3 -m unittest discover -s coletor/teste
```

Os testes usam HTML fictício e não acessam a rede.
