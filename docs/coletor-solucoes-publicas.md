# Coletor Soluções Públicas

`coletor/solucoes_publicas.py` coleta, a partir das páginas HTML públicas, vereadores e proposições de uma câmara cujo site é gerenciado pela plataforma "Soluções Públicas" e grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3. Reaproveita de `coletor/sistema_legislativo.py` o leitor de HTML e o cliente com cache.

**Validação:** foi validado em **uma** câmara, com coleta real limitada de proposições de 2026 (tipos Projeto de Lei Ordinária, Projeto de Resolução, Indicação e Moção). Os totais por tipo da barra lateral e a quantidade de páginas de cada listagem foram lidos corretamente; os campos de cada proposição coletada foram conferidos contra a página da matéria. Outras câmaras com a mesma plataforma podem ter páginas ou nomes de classe diferentes e exigir ajustes; o coletor avisa quando não reconhece vereadores ou tipos.

**Não coletado, e por quê:** `sessoes.json`, `presencas.json`, `pautas.json` e `comissoes.json` saem **vazios** e `votos.json` não é gerado. Na câmara validada, a lista de sessões e a presença por sessão só existem em PDF; a página de presença traz apenas totais por vereador desde o início do mandato, que não cabem no formato por sessão. Por isso as páginas de comissões e sessões da wiki saem sem itens, e o texto fixo dessas páginas continua descrevendo o que elas mostrariam. Nunca se deduz voto.

Como reconhecer a plataforma: o rodapé do site tem link para `solucoespublicas.com` e existem os endereços `/vereadores` e `/atividade-legislativa/proposicoes`. O `descobrir/descobrir.py` identifica o link do rodapé (veja [descobrir.md](descobrir.md)).

```
python3 coletor/solucoes_publicas.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 100] [--tipos indicacao mocao]
```

O config precisa de `camara.url_base` (ex.: `https://camara.exemplo.invalid`), `anos` e `data_coleta`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das páginas) e `dados/tratado/`.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). Há um teto de requisições (`--max-requisicoes`, padrão 300); ao atingi-lo a coleta para com mensagem. Qualquer erro de rede ou resposta 4xx interrompe a coleta com a mensagem do erro; o coletor não tenta outro caminho. Com `--somente-cache` nada vai à rede e a falta de uma página no cache interrompe a execução.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 100 | Máximo de proposições (somando os tipos, na ordem da barra lateral do site). Cada proposição custa uma requisição, a da página da matéria |
| `--tipos` | todos | Só os tipos citados, pelo identificador da URL (ex.: `indicacao`, `mocao`, `projeto-de-lei-ordinaria`) |
| `--max-requisicoes` | 300 | Teto de requisições de rede |
| `--somente-cache` | desligado | Não acessa a rede; falha se faltar página |

O coletor grava `dados/tratado/cobertura.json` com `anos_coletados`, `limites.materias` e `amostra`, que é `true` quando `--anos` é só parte dos anos do config, quando `--tipos` limita os tipos ou quando o limite foi atingido.

## Mapeamento

- **Tipos**: lidos da barra lateral "Tipo de Proposição" de `<url_base>/atividade-legislativa/proposicoes`; o rótulo oficial define o `grupo` (mesma regra do coletor Sistema Legislativo: Indicação, Moção, "Projeto..." viram `indicacao`, `mocao`, `projeto`; Requerimento vira `outro`). Rótulos que não são proposições legislativas desse conjunto (na câmara validada, "Prestação de Contas do Executivo" e "Votação Personalizada") não são coletados e aparecem no aviso final. `subtipo` é o identificador do tipo na URL.
- **Listagem**: cada tipo é percorrido em `/atividade-legislativa/proposicoes/<tipo>[/<página>]`. A ordem do site é aproximadamente da mais recente para a mais antiga, mas não é garantida: o coletor para na primeira página que não tem nenhum item dos anos coletados ou posteriores, então um item fora de ordem em página mais adiante pode não ser coletado.
- **proposicoes**: título, número e ano vêm da listagem; `ementa` vem do campo "Assunto" da página da matéria (a listagem trunca a ementa com "..."; se a página da matéria também traz o texto truncado, ele é gravado como o site publica). `situacao` é o campo "Situação" da listagem, ou o da página da matéria; fica vazia quando o site não informa (o caso comum), e então a wiki mostra "Situação oficial:" em branco. `data_protocolo` é a data que o site mostra ao lado do documento principal da matéria; é descartada (fica nula) quando o ano dela difere do ano do título, o que ocorre quando o site publica uma data com erro de digitação. `origem` é `Executivo` quando a autoria é o Executivo Municipal.
- **autores**: nomes e links da listagem. Autor com link para um vereador de `vereadores.json` vira `vereador`; texto sem link vira `executivo`, `mesa_diretora`, `comissao` ou `outro` pelo nome. Autor que consta no site mas não está na lista atual de vereadores (por exemplo, vereador que deixou o cargo) vira `outro`.
- **vereadores**: página `/vereadores` (vereadores em exercício). Só nome parlamentar, partido e link; o `id` é o último trecho da URL do perfil.

Campos ausentes ficam vazios ou nulos e o coletor imprime avisos ao final. Revise o resultado e rode `bash wiki/roda.sh` para verificar.

## Limitações

- O layout das páginas é o da validação em uma câmara.
- A amostra por `--limite` percorre os tipos na ordem do menu do site, então os primeiros tipos ocupam a amostra; use `--tipos` para escolher.
- Votações, tramitação, pautas e presença por sessão não são lidas (ver acima).
- Uma coleta completa custa uma requisição por proposição mais as páginas de listagem; com milhares de proposições leva horas por causa da pausa de 2 s.

## Testes

```
python3 -m unittest discover -s coletor/teste
```

Os testes usam HTML fictício e não acessam a rede.
