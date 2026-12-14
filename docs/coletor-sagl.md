# Coletor SAGL

`coletor/sagl.py` coleta, pela API JSON pública de dados abertos do SAGL (Interlegis, versão 6.x), os dados de uma câmara e grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3. A API do SAGL não é a do SAPL (`/api/`): as rotas são `@@vereadores`, `@@materias`, `@@normas`, `@@calendario_sessao`, `@@agenda_sessao`, `@@comissoes` e `@@votacao_nominal_materias_relatorio_json`. Para o SAPL, veja [coletor-sapl.md](coletor-sapl.md); para o Sistema Legislativo, [coletor-sistema-legislativo.md](coletor-sistema-legislativo.md).

```
python3 coletor/sagl.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200] [--detalhar]
```

O config precisa de `camara.sagl_url` (endereço do portal que serve a API, ex.: `https://portal.exemplo.invalid`) ou, se faltar, usa `camara.url_base`; precisa também de `anos` e `data_coleta`. Os links gravados vêm da própria API (absolutos) ou são montados a partir de `camara.sagl_url`. O verificador exige que todo link seja do domínio de `camara.url_base`, então use o mesmo endereço nos dois campos. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das respostas) e `dados/tratado/`.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). Há um teto de requisições (`--max-requisicoes`, padrão 300); ao atingi-lo a coleta para com mensagem. Erro de rede, resposta 4xx, resposta que não é JSON ou certificado inválido interrompem a coleta com mensagem: o conector não tenta outro caminho e não desliga a verificação do certificado. O que já foi baixado fica no cache.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de matérias, dividido entre os tipos e os anos |
| `--limite-sessoes` | 15 | Sessões plenárias mais recentes (até `data_coleta`) e, separadamente, reuniões de comissão mais recentes; presenças, pautas e votos vêm só dessas sessões plenárias |
| `--limite-normas` | 30 | Máximo de normas jurídicas (1 requisição de detalhe por norma) |
| `--limite-comissoes` | 30 | Máximo de comissões lidas (1 requisição, de resposta grande, por comissão) |
| `--detalhar` | desligado | Lê a última tramitação de cada matéria para preencher `situacao` (1 requisição por matéria) |

O coletor grava também `dados/tratado/cobertura.json` com `anos_coletados`, `limites` e `amostra`. `amostra` é `true` quando `--anos` é só parte dos anos do config ou quando algum limite cortou resultados.

## Mapeamento

- **vereadores**: os grupos `titulares`, `suplentes` e `inativos` da legislatura atual que a API devolve. Só nome parlamentar, partido e link do perfil.
- **proposicoes**: matérias de cada tipo (a listagem exige `tipo`; os tipos vêm da própria API) e normas. `grupo` pelo nome do tipo (projetos de lei, de decreto legislativo, de resolução e propostas de emenda viram `projeto`; requerimento, veto e demais ficam em `outro`; normas viram `norma`). A autoria vem da listagem; autor que casa com um vereador pelo nome vira `vereador`, e Poder Executivo, mesa e comissão têm categoria própria. A `origem` de uma norma vem da matéria de origem informada no detalhe da norma; sem matéria, fica `Legislativo` e o coletor avisa. `situacao` da matéria só é preenchida com `--detalhar` (título da última tramitação); sem a opção fica vazia. `situacao` da norma é o status do detalhe (ex.: "Em vigor"). Espaços repetidos e quebras de linha das ementas são reduzidos a um espaço.
- **sessoes / presencas / pautas**: sessões plenárias do calendário até `data_coleta` (as futuras são ignoradas) e reuniões de comissão. A presença é lida do primeiro registro da sessão que traz lista (abertura, ordem do dia ou encerramento), com `Presente`, `Ausente` e `Ausência justificada`. A pauta junta o expediente (`apresentacao`) e a ordem do dia (`discussao_votacao`); o resultado é o da votação registrada na agenda, quando existe.
- **votos**: o SAGL publica voto por vereador apenas das votações nominais. O coletor liga cada votação da pauta (`cod_votacao`) às linhas dessa lista e grava o voto exatamente como a câmara publica, inclusive `Ausente`. Votação simbólica não tem voto por vereador: fica sem linhas. Nunca se deduz voto.
- **comissoes**: composição do período que a API devolve como atual, para os anos coletados que caem nesse período; anos fora dele ficam sem membros. As reuniões de comissão vêm do detalhe de cada comissão.

Campos ausentes na API ficam vazios ou nulos, e o coletor imprime avisos ao final. Revise o resultado e rode `bash wiki/roda.sh` para verificar.

## Estado da validação

Validado em uma câmara, com coleta real limitada ao ano corrente (poucos itens): vereadores, matérias de todos os tipos, normas e detalhe, calendário, agenda com presença e pauta, comissões (composição e reuniões) e o gerador e o verificador sobre a amostra. A ligação entre a votação da pauta e a lista de votos nominais foi conferida em uma sessão com votação nominal, a partir de respostas reais guardadas em cache, sem nova coleta. Não foi validado: coleta completa (todos os anos e limites altos), anos anteriores, paginação do calendário com mais de uma página em coleta real, composição de comissões de períodos antigos, e câmaras de outras versões do SAGL. As rotas e os campos podem variar entre versões e instalações; se a API responder de outra forma, o coletor para com mensagem.
