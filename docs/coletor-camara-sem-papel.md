# Coletor Câmara sem Papel

`coletor/camara_sem_papel.py` coleta, pela API JSON pública, os dados de uma câmara que usa a plataforma "Câmara sem Papel" (também chamada "Processo Legislativo Eletrônico") e grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3.

**Validação:** foi validado com dados reais em **uma** câmara, em coleta limitada (ano corrente, poucas dezenas de proposições). A API foi vista respondendo igual em uma segunda câmara da plataforma (apenas a lista de vereadores); o restante não foi testado lá. Câmaras com versões ou configurações diferentes podem exigir ajustes.

Como reconhecer a plataforma: o site da câmara tem links para um endereço `*camarasempapel.*` (portal de processo legislativo, em páginas `.aspx`), e a API responde em `<endereço>/api/Vereador/?v=2`. O `descobrir/descobrir.py` identifica o link e preenche o config (veja [descobrir.md](descobrir.md)).

```
python3 coletor/camara_sem_papel.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200] [--limite-sessoes 15]
```

O config precisa de `camara.camara_sem_papel_url` (ex.: `https://spl.exemplo.invalid`, o endereço do portal que serve `/api/`, que costuma ser diferente do site institucional em `camara.url_base`), `anos` e `data_coleta`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das respostas) e `dados/tratado/`.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). Há um teto de requisições (`--max-requisicoes`, padrão 150); ao atingi-lo a coleta para com mensagem. Resposta que não seja JSON (erro, página de verificação) e erros HTTP 4xx interrompem a coleta; o coletor não tenta contornar nada nem desliga a verificação de certificado.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de proposições (somando os anos, mais recentes primeiro) |
| `--limite-sessoes` | 15 | Sessões já realizadas mais recentes e, separadamente, sessões futuras mais próximas |
| `--max-requisicoes` | 150 | Teto de requisições de rede |

O coletor grava também `dados/tratado/cobertura.json` (`anos_coletados`, `limites` com `materias` e `sessoes`, `amostra`), com `amostra` verdadeiro quando `--anos` é só parte dos anos do config ou algum limite foi atingido.

## Mapeamento

- **vereadores**: `/api/Vereador/`, só `situacao` igual a `Ativo`. Grava `nome_parlamentar`, partido (sigla) e o link do perfil (`/parlamentar.aspx?id=<ID>`). Os demais campos da API (e-mail, telefone, gabinete, redes sociais, biografia) são descartados.
- **proposicoes**: `/api/proposicao/?area=LEG&ano=<ano>`, paginado, mais recentes primeiro. O tipo oficial define o `grupo`: contém "Indicação" → `indicacao`; contém "Moção" → `mocao`; começa com "Projeto" ou "Proposta de Emenda" → `projeto`; começa com "Requerimento", "Veto" ou "Sanção" → `outro`. Outros tipos (balancetes, prestação de contas, respostas, emendas, tipos de teste etc.) não são coletados. `titulo` é montado como `<tipo> <número>/<ano>`; ementa e situação são gravadas como a API entrega (a ementa pode ter quebras de linha nas pontas). `data_protocolo` vem do campo `data`. `origem` é `Executivo` quando o tipo cita o Executivo (ex.: "Projeto de Lei do Executivo"); senão `Legislativo`. O `url` é a página `/processo.aspx?id=<processo>` do portal.
- **autoria**: a lista de proposições não traz autor. O coletor lê os autores em `/api/proposicao_filtros/` e, para cada vereador em exercício, consulta `/api/proposicao/?autor_id=<id>` nos anos coletados, parando ao passar da proposição mais antiga da amostra. É o passo que mais gasta requisições (aproximadamente uma por vereador e ano). Autores que não são vereadores em exercício não são identificados: a proposição fica com `autores` vazio. Nunca se deduz autoria do texto da ementa.
- **sessoes**: `/api/sessao/`, só sessões plenárias (a API não lista reuniões de comissão). `titulo` é a descrição da sessão ou, se vazia, `Sessão <tipo> <número>`. O `url` é a página geral de sessões do portal (`/sessoes.aspx`). O filtro de ano da API não funciona para sessões; o coletor lê da mais recente para trás e para ao passar do primeiro ano coletado.
- **presencas, pautas, comissoes, votos**: **não coletados**. A API pública não os expõe (os endereços testados responderam vazio ou 404), então os arquivos são gravados como lista vazia e a wiki omite essas páginas. Nenhum voto é deduzido.

## O que foi validado com dados reais e o que não foi

Validado (coleta limitada, ano corrente): lista de vereadores em exercício e partidos; paginação, filtro por ano e por autor das proposições; mapeamento de tipo, número, ano, data, situação e ementa; datas de sessões e ordenação; geração da wiki e verificador sobre a amostra.

Não validado: conferência campo a campo com as páginas HTML do portal (as páginas montam os dados por JavaScript); coletas completas de vários anos; comportamento com mais de uma legislatura; câmaras com tipos de proposição diferentes dos vistos; o contador `total` da API, que não foi tratado como confiável (a paginação segue o campo `proxima`).

## Limitações

- Sem presença, pauta, comissões e votos: a wiki gerada tem vereadores, proposições e sessões.
- Autoria cobre só vereadores em exercício; suplentes e ex-vereadores ficam sem identificação.
- Tipos de proposição fora do mapeamento acima são ignorados.

## Testes

```
python3 -m unittest discover -s coletor/teste
```

Os testes usam respostas fictícias e não acessam a rede.
