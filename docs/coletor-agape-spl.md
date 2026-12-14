# Coletor Ágape SPL

`coletor/agape_spl.py` coleta, a partir das páginas HTML públicas, os dados de uma câmara que usa o "Processo Legislativo Eletrônico" (SPL) da Ágape Consultoria, feito em ASP.NET WebForms, e grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3 (`urllib` e `html.parser`).

**Validação:** foi validado com dados reais em **uma** câmara, em coleta limitada (ano corrente, poucas dezenas de proposições e 4 sessões). As páginas salvas de uma segunda câmara com a mesma plataforma foram lidas pelos mesmos parsers (vereadores, lista de proposições e lista de sessões), mas a coleta não foi executada nela. Outras câmaras podem ter versões diferentes da plataforma e exigir ajustes; o coletor avisa quando não reconhece vereadores ou tipos de proposição.

Como reconhecer a plataforma: o rodapé das páginas traz o crédito da Ágape Consultoria, o título é "Processo Legislativo Eletrônico" e há endereços como `parlamentares.aspx`, `consulta-producao.aspx` e `sessoes.aspx`. O `descobrir/descobrir.py` identifica esse sinal quando a página examinada tem o crédito ou links `consulta-producao.aspx`/`consulta-tipo.aspx` (veja [descobrir.md](descobrir.md)). O SPL costuma ficar em outro endereço que o do site institucional: nesse caso, informe o endereço do SPL com `--url` e use-o em `camara.url_base`.

```
python3 coletor/agape_spl.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200]
```

O config precisa de `camara.url_base` (ex.: `https://camara.exemplo.invalid`, o endereço que serve o SPL), `anos` e `data_coleta`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das páginas) e `dados/tratado/`.

## Como pagina

A listagem de proposições e a lista de sessões paginam por postback do WebForms. O coletor lê a página pública (GET), monta o POST com o `__VIEWSTATE`, o `__EVENTVALIDATION` e os demais campos do próprio formulário da página, e escolhe o link "Próxima" ou o tamanho de página (50 ou 100) como o navegador faria. Não usa login, área restrita nem a exportação por postback. Se uma resposta não trouxer o formulário da plataforma (por exemplo, uma página de verificação anti-robô, HTTP 4xx ou certificado inválido), a coleta para com mensagem; o coletor não tenta contornar nada nem desliga a verificação do certificado.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). O nome do cache de GET é `sha1(url)[:16].html`; o de POST usa a URL mais os campos enviados, sem o estado do formulário. Há um teto de requisições (`--max-requisicoes`, padrão 300); ao atingi-lo a coleta para com mensagem. Com `--somente-cache` nada vai à rede.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de proposições, dividido entre os tipos que têm proposições no ano (cota de cada tipo = o que falta ÷ tipos restantes) |
| `--limite-sessoes` | 15 | Sessões passadas mais recentes (até `data_coleta`) e, separadamente, no máximo o mesmo número de sessões futuras |
| `--max-requisicoes` | 300 | Teto de requisições de rede |
| `--somente-cache` | desligado | Não acessa a rede; falha se faltar página |

O coletor grava `dados/tratado/cobertura.json` com `anos_coletados`, `limites` (`materias` e `sessoes`) e `amostra`, que é `true` quando `--anos` é só parte dos anos do config ou quando alguma proposição ou sessão ficou de fora.

## Mapeamento

- **vereadores**: `parlamentares.aspx`, só o grupo "Ativo" (inativos e suplentes ficam de fora). Só nome parlamentar, partido e link do perfil; o coletor ignora telefone, e-mail e data de nascimento do perfil, que nem é aberto. O sufixo "(Câmara Digital)" que a plataforma acrescenta ao nome de algumas contas é removido do `nome_parlamentar`. O código de autor das listas (`consulta-producao.aspx?autor=`) é usado para ligar a autoria ao vereador.
- **proposicoes**: o índice `consulta-tipo.aspx` informa os tipos e os anos com proposições; cada tipo e ano é lido em `consulta-producao.aspx?tipo=<id>&ano_proposicao=<ano>`. O `grupo` vem do rótulo do tipo (mesmas regras do coletor Sistema Legislativo: Indicação, Moção, Projeto e Proposta de Emenda, Lei/Decreto/Resolução, Requerimento e Portaria; outros rótulos, como Emenda, Veto e "não identificado", não são coletados). Título, situação e ementa são os do site; a data do protocolo é a data da listagem. As páginas de detalhe (`processo.aspx`) não são lidas. `origem` é `Executivo` quando algum autor tem nome iniciado por "Executivo", "Prefeito" ou contém "Poder Executivo".
- **sessoes**: `sessoes.aspx` filtrada pelo ano (`dt_ini` e `dt_fim` na própria URL), do mais recente para o mais antigo; o coletor para de paginar ao juntar sessões passadas suficientes. Todas entram como `plenaria` (é o que a página lista, incluindo audiências públicas, com o tipo como o site escreve). `url` é a página de leitura da sessão quando existe, senão o primeiro documento.
- **pautas**: para cada sessão escolhida, as páginas de leitura `sessao-leitura.aspx` cujo rótulo contém "Expediente" (bloco `apresentacao`) ou "Ordem do dia" (bloco `discussao_votacao`). `resultado` é o texto do campo "Ação" da matéria, como o site publica (por exemplo, "Lida e Aprovada"). Só a primeira página de cada leitura é lida (100 matérias); o coletor avisa quando há mais páginas.

## O que não é coletado

- **presencas.json**: lista vazia. A presença só é publicada em PDF.
- **votos.json**: não é gerado. O voto de cada vereador só aparece em janela interna do processo e em PDF; nada é deduzido.
- **comissoes.json**: lista vazia; reuniões de comissão não entram em `sessoes.json`.
- **Sessões sem página de leitura** (por exemplo, extraordinárias e audiências): entram em `sessoes.json`, mas ficam sem pauta, pois a pauta só existe em PDF.

## Limitações

- A amostra por `--limite` divide a cota entre os tipos; tipos pequenos que não usam a cota liberam o restante para os seguintes, e tipos com muitas proposições (por exemplo, indicações) ficam representados só pelas mais recentes.
- Autoria escrita de forma diferente da lista de vereadores ativos (por exemplo, ex-vereador ou nome com título) vira `outro`.
- A ordem da lista de sessões (mais recente primeiro) é suposta para parar a paginação mais cedo.
- Nomes iguais de vereadores não são diferenciados.

## Testes

```
python3 -m unittest discover -s coletor/teste
```

Os testes usam HTML fictício e não acessam a rede.
