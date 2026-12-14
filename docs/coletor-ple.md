# Coletor PLE

`coletor/ple.py` coleta as proposições publicadas pela API pública do PLE (Processo Legislativo Eletrônico) de uma casa legislativa e grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3.

**Escopo:** só proposições. A API pública não traz parlamentares, sessões, presenças, pautas, comissões nem votos, então `vereadores.json`, `sessoes.json`, `presencas.json`, `pautas.json`, `comissoes.json` e `votos.json` saem como lista vazia. Nada é deduzido. Neste conector "parlamentares" são os deputados distritais; o contrato de dados mantém a chave `vereadores`.

**Validação:** feita em **uma** casa legislativa, com coleta limitada de 100 proposições do ano corrente. Validado com dados reais: o POST com filtro por ano devolve JSON paginado; a paginação funciona e não repete ids; as 100 proposições vieram do ano pedido; ementa, tipo, sigla/número/ano, data de leitura, autoria e etapa foram mapeados; o gerador e o verificador da wiki rodaram sobre a amostra. Não validado: comparação dos totais com a tela do site (é uma página dinâmica, sem lista em HTML), coleta completa de um ano (milhares de proposições), anos anteriores, e os endpoints de detalhe da API (não funcionaram nos testes feitos; o coletor não os usa).

```
python3 coletor/ple.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200] [--max-requisicoes 60]
```

O config precisa de `camara.ple_url` (ex.: `https://ple.exemplo.invalid`, sem o caminho da API), `anos` e `data_coleta`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das respostas) e `dados/tratado/`. O `descobrir` não reconhece esta plataforma (não há assinatura genérica confiável na página inicial): informe `camara.ple_url` à mão.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). Há um teto de requisições (`--max-requisicoes`, padrão 60). Em qualquer falha (erro de rede, HTTP 4xx/5xx, timeout, certificado inválido, resposta que não é JSON) o coletor não tenta de novo: para, registra o aviso, grava o que já tinha e marca `cobertura.json` como amostra. A verificação de certificado TLS nunca é desligada.

## Como funciona

`POST <ple_url>/pleservico/api/public/proposicao/filter?page=N&size=50&sort=dataLeitura,DESC` com corpo `{"ano": "<ano>"}`. A resposta é paginada (`content`, `last`); o coletor percorre as páginas do ano mais recente para o mais antigo até o `--limite` (padrão 200) ou a última página.

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de proposições (somando os anos) |
| `--max-requisicoes` | 60 | Teto de requisições de rede |

`cobertura.json` traz `anos_coletados`, `limites` (`materias`) e `amostra`, que é `true` quando `--anos` é parte dos anos do config, quando o limite cortou resultados ou quando houve falha.

## Mapeamento

- `id`: id da proposição. `subtipo_rotulo`: `tipoProposicao` como a casa escreve; `subtipo`: o mesmo texto em minúsculas sem acento, com hífens.
- `grupo`, pelo início do rótulo: "Indicação" → `indicacao`; "Moção" → `mocao`; "Projeto..." e "Proposta de Emenda..." → `projeto`; "Lei...", "Decreto...", "Resolução..." e "Emenda..." → `norma`; os demais (por exemplo, "Requerimento") → `outro`.
- `titulo`: `siglaNumeroAno` literal (ex.: `PL 1/2026`); `numero`: o número dessa sigla. `ano_listagem`: o ano pedido.
- `data_protocolo`: recebe `dataLeitura`, a única data da listagem; não é a data do protocolo.
- `situacao`: `situacaoProposicao` quando vem preenchida; a listagem a devolve nula, então na prática é a `etapa` literal (ex.: "Apresentação").
- `ementa`: literal, inclusive espaços finais.
- `autores`: a `autoria` literal vira um único item. `Poder Executivo` → `executivo`; "Mesa Diretora" → `mesa_diretora`; começa com "Comissão" → `comissao`; qualquer outra (por exemplo, "Deputado ...") → `outro`, com `vereador_id` nulo, porque não há lista de parlamentares. Autoria múltipla, se a casa a escrever em um só texto, fica em um só item.
- `origem`: `Executivo` quando a autoria é o Poder Executivo; senão `Legislativo`.
- `url`: a página de busca de proposições do PLE (`<ple_url>/#/buscar-proposicao?buscar=true`). Não há link estável por proposição verificado, então todas apontam para a busca.

## Limitações

- Sem parlamentares, a wiki gera a página de parlamentares vazia ("0 vereadores") e nenhuma página individual; as proposições aparecem na raiz do Executivo (as de `origem` `Executivo`, com `grupo` `projeto` ou `norma`) e não por autor. O rótulo "Prefeito" pode ser trocado por `textos.titulo_executivo` (ex.: "Governador").
- As páginas de sessões e comissões ficam sem conteúdo.
- O `ano` do filtro é o da proposição; datas de leitura podem cair em outro ano.
- O tipo da proposição que o coletor não reconhece vira `outro`.

## Testes

```
python3 -m unittest discover -s coletor/teste
```

Os testes usam respostas fictícias e não acessam a rede.
