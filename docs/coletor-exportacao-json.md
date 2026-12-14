# Coletor Exportação JSON

`coletor/exportacao_json.py` coleta os dados de portais de câmara que publicam **exportação pública por GET**: um JSON por tipo de proposição e ano, um CSV de sessões com filtros de ano e mês e a página de vereadores. Grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3. Não faz login e não acessa área restrita.

**Validação:** foi validado em **uma** câmara. Outros portais com o mesmo padrão podem ter páginas, campos ou nomes de tipo diferentes. Quando uma página de exportação não responde ou não devolve JSON, o coletor registra o aviso, segue para as demais e marca a coleta como parcial.

Como reconhecer o padrão: o site tem páginas `/legislacao/<tipo>` (por exemplo `/legislacao/projetos-de-lei`), com links de exportação `/legislacao/<tipo>/exportar?ano=AAAA&formato=json`, e `/legislativo/sessoes/pautas` com exportação em `/legislativo/sessoes/exportar`. O `descobrir/descobrir.py` identifica o sinal pelos links `/legislacao/projetos-de-lei` e `/legislativo/sessoes/pautas` na página inicial (veja [descobrir.md](descobrir.md)); é só uma pista, confirme abrindo uma página de exportação.

```
python3 coletor/exportacao_json.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200]
```

O config precisa de `camara.url_base` (ex.: `https://camara.exemplo.invalid`), `anos` e `data_coleta`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das respostas) e `dados/tratado/`.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). Há um teto de requisições (`--max-requisicoes`, padrão 100); ao atingi-lo a coleta para com mensagem. Erro HTTP, falha de rede, certificado inválido ou resposta que não seja JSON (ou CSV) em um ponto encerram aquele ponto, sem nova tentativa e sem cache; o coletor registra o aviso e continua com os demais. A verificação do certificado nunca é desligada.

Uma coleta completa de um ano usa cerca de 1 requisição por tipo de proposição, 1 para vereadores e 1 por mês de sessões.

## Opções

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de proposições, repartido entre as páginas de tipo: cada uma recebe uma cota e a sobra de uma página vai para as seguintes |
| `--limite-sessoes` | 15 | Sessões plenárias mais recentes (até `data_coleta`). Os meses são pedidos do mais recente para o mais antigo até juntar o suficiente |
| `--paginas` | lista da plataforma | Páginas de `/legislacao/` a exportar (ex.: `projetos-de-lei leis-municipais`) |
| `--max-requisicoes` | 100 | Teto de requisições de rede |

O coletor grava `dados/tratado/cobertura.json` com `anos_coletados`, `limites` (`materias` e `sessoes`) e `amostra`, que é `true` quando `--anos` é só parte dos anos do config, quando algum limite foi atingido ou quando algum ponto falhou.

## Mapeamento

- **vereadores**: página `/vereadores` (cartões com nome parlamentar, partido e link do perfil). Só nome parlamentar, partido e link vão para o arquivo. O nome completo do cartão serve apenas para casar a autoria e não é gravado.
- **proposicoes**: exportação JSON de cada página de tipo e ano (`numero`, `tipo`, `ano`, `ementa`, `proponente`, `status`, `data_publicacao`). Ementa e situação são copiadas sem alteração. `grupo` vem do rótulo do tipo: "Projeto..." → `projeto`; "Lei...", "Decreto...", "Resolução..." e "Emenda..." → `norma`; "Indicação" e "Moção" → `indicacao` e `mocao`; o resto → `outro`. `origem` é `Executivo` quando o rótulo do tipo cita o Executivo ou a autoria é do Executivo; senão `Legislativo`.
- **Autoria**: o campo `proponente` é gravado como publicado. A autoria vira `vereador` quando o nome (sem "Ver." e sem a sigla) é igual ao nome completo ou ao nome parlamentar de um vereador listado; sem correspondência vira `outro`. Também reconhece `executivo`, `mesa_diretora` e `comissao` pelo texto.
- **sessoes**: CSV de sessões por ano e mês. Entram só as sessões plenárias (tipo começando por "Sessão") até `data_coleta`; `tipo` é o rótulo sem a palavra "Sessão" (ex.: `Ordinária`). `hora` fica nula (a exportação não traz horário). `video` vem da coluna de transmissão, quando preenchida.
- **presencas, pautas, comissoes, votos**: gravados como **lista vazia**. A exportação não traz esses dados (pauta e ata são PDFs), então este coletor não os preenche e nunca deduz voto ou presença. As páginas correspondentes da wiki saem sem dados.

## Limitações

- `situacao` e `data_protocolo` ficam vazios quando a exportação traz `status` e `data_publicacao` vazios. Quando `data_publicacao` existe, ela é usada em `data_protocolo` (é a data de publicação, não a do protocolo).
- Leis e outras normas sem campo `proponente` ficam sem autoria e com `origem` `Legislativo` por falta de dado; o coletor avisa a quantidade.
- As exportações de normas não trazem identificador: o `id` é `<página>-<ano>-<número>` (com sufixo quando o número se repete) e a `url` aponta para a lista filtrada por ano e número.
- Reuniões de comissão e audiências são descartadas (sem composição de comissões, a wiki não as liga a nenhuma comissão). A exportação de sessões devolve no máximo 100 linhas por consulta; por isso a consulta é mensal, e o coletor avisa quando um mês chega a 100 linhas.
- Autoria escrita de forma diferente da grafia do nome na lista de vereadores vira `outro`. Autores de legislaturas anteriores também.
- Só os anos do config e a lista atual de vereadores; vereadores de mandatos anteriores não aparecem.

## O que foi validado com dados reais

Em uma câmara, com coleta limitada ao ano corrente: a lista de vereadores (35 cartões, mesmo total da página) e a exportação de projetos de lei (525 itens, mesmo total que a página de listagem informa). Foram lidas as exportações de leis, decretos legislativos, resoluções e projetos do Executivo, e as sessões plenárias do último mês coincidiram com as da página de pautas. O gerador da wiki e o verificador passaram sobre a amostra.

**Não validado:** as exportações que vieram vazias no ano coletado (projetos de lei complementar e emendas à lei orgânica), anos anteriores, o limite de 100 linhas em meses cheios e qualquer portal além dessa câmara.

## Testes

```
python3 -m unittest discover -s coletor/teste
```

Os testes usam dados fictícios e não acessam a rede.
