# Coletor SAPL

`coletor/sapl.py` coleta, pela API JSON do SAPL (Interlegis), os dados de uma câmara e grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3. Use este conector quando o site da câmara tem a API do SAPL; para sites da plataforma Sistema Legislativo, veja [coletor-sistema-legislativo.md](coletor-sistema-legislativo.md).

```
python3 coletor/sapl.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200]
```

O config precisa de `camara.sapl_url` (ex.: `https://sapl.exemplo.invalid`), `anos` e `data_coleta`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das respostas) e `dados/tratado/`. Se `camara.url_base` for o mesmo endereço do SAPL, os links saem relativos; senão, absolutos.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). Há um teto de requisições (`--max-requisicoes`, padrão 150); ao atingi-lo a coleta para com mensagem.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de matérias |
| `--limite-sessoes` | 15 | Sessões plenárias mais recentes (até `data_coleta`) e, separadamente, reuniões de comissão mais recentes; presenças, pautas e votos vêm só dessas sessões plenárias |
| `--limite-normas` | 30 | Máximo de normas jurídicas |

Para uma coleta completa, use limites altos e aumente `--max-requisicoes`.

O coletor grava também `dados/tratado/cobertura.json` com `anos_coletados`, `limites` e `amostra`. `amostra` é `true` quando `--anos` é só parte dos anos do config ou quando algum limite foi atingido (resultados cortados). Nesse caso a wiki e os artigos dizem que se trata de uma amostra parcial.

## Mapeamento

- **vereadores**: mandatos da legislatura que contém `data_coleta`; partido da filiação vigente. Só nome parlamentar, partido e link (nenhum dado de contato ou pessoal).
- **proposicoes**: matérias legislativas (`grupo` pelo nome do tipo: indicação, moção, projetos; os demais tipos, como requerimento e veto, ficam em `outro`) e normas jurídicas (`grupo` `norma`; moções e respostas a requerimento são ignoradas nas normas). `situacao` é o status da última tramitação. Autoria vem de `base/autor` e do tipo do autor: Poder Executivo vira `executivo` (e `origem` `Executivo`), mesa, comissão e parlamentar têm categoria própria; autor parlamentar fora da legislatura vira `outro`. A `origem` de uma norma vem da matéria que a originou; sem matéria, fica `Legislativo` (o coletor avisa).
- **sessoes / presencas / pautas / votos**: sessões plenárias e reuniões de comissão; o SAPL só registra quem esteve presente, então `presencas.json` só tem `Presente` e ausência não vira linha. A pauta junta expediente (`apresentacao`) e ordem do dia (`discussao_votacao`). O voto é o que o SAPL publica por vereador; nunca é deduzido. Matéria que o SAPL não devolve na busca fica com o título extraído da pauta e sem ementa.
- **comissoes**: composições e participações dos períodos que cobrem cada ano coletado.

Campos ausentes na API ficam vazios ou nulos, e o coletor imprime avisos ao final. Revise o resultado e rode `bash wiki/roda.sh` para verificar.
