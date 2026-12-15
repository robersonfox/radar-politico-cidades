# Coletor CMBH (Câmara Municipal de Belo Horizonte)

`coletor/cmbh.py` coleta vereadores e proposições do portal próprio da Câmara Municipal de Belo Horizonte (Drupal, sem API) e grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3. Reaproveita de `coletor/sistema_legislativo.py` o leitor de HTML e o cliente com cache.

**Validação:** foi validado na própria câmara de Belo Horizonte, com coleta real de Projetos de Lei de 2025 (630 itens, 90 páginas de 7). O portal não é uma plataforma reconhecida pelo `descobrir`: informe `camara.url_base` (`https://www.cmbh.mg.gov.br`) à mão.

**Não coletado, e por quê:** `sessoes.json`, `presencas.json`, `pautas.json` e `comissoes.json` saem **vazios** e `votos.json` não é gerado. A busca de proposições não publica data de protocolo nem votos, então `data_protocolo` fica nula. Nunca se deduz voto.

```
python3 coletor/cmbh.py --config /caminho/para/cidade.config.json [--anos 2025] [--limite 100] [--tipos projeto-de-lei indicacao] [--pausa 5]
```

O config precisa de `camara.url_base`, `anos` e `data_coleta`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das respostas) e `dados/tratado/`.

## Como a busca funciona

- **Vereadores:** página `/vereadores` (HTML). Nome parlamentar, partido, link do perfil e **foto** (link da imagem no domínio da câmara; a wiki referencia o link, não copia o arquivo). O `id` é o último trecho da URL do perfil, sem acento.
- **Proposições:** o formulário de `/atividade-legislativa/pesquisar-proposicoes` envia um POST para `/sites/all/modules/proposicoes/pesquisar.php`. O servidor **recusa** o POST sem sessão ("Pesquisa de fonte não autorizada") e devolve resposta vazia se faltar o token. Por isso o coletor abre a sessão na página de pesquisa, guarda o cookie e o token `stormCodex`, e envia o `Referer` da própria página, como o navegador faz. Recusa ou resposta vazia interrompem a coleta; o coletor não tenta outro caminho nem guarda a resposta no cache.
- **Paginação:** 7 itens por página; o total vem de "de um total de N itens". Cada tipo e ano é percorrido de `paginaRequerida` 1 até a última.
- **Tipos:** lidos do campo `tipo` da página de pesquisa. Por padrão entram os de grupo `indicacao`, `mocao` e `projeto`. Requerimentos e os demais tipos só entram com `--tipos` (pelo nome em minúsculas e hifens, ex.: `requerimento`); ofício, denúncia e similares não viram proposição.
- **autores:** a autoria vem como "Ver.(a) Nome"; o nome é ligado ao vereador pelo nome parlamentar, sem acento nem diferença de maiúsculas. Autoria sem "Ver.(a)" vira `executivo`, `mesa_diretora`, `comissao` ou `outro` pelo texto.
- **url:** o portal não tem link público por proposição no domínio da câmara; todas apontam para a página de pesquisa.

## Coleta educada

Uma requisição por vez, User-Agent identificado e cache em disco: repetir o comando não repete requisições já feitas (apague `dados/bruto/` para recoletar). O `robots.txt` da câmara pede `Crawl-delay: 10`; a pausa padrão é de **5 s** (`--pausa`) por decisão de quem opera, e quem preferir seguir o pedido do site usa `--pausa 10`. Há um teto de requisições (`--max-requisicoes`, padrão 3000). Com `--somente-cache` nada vai à rede.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 100 | Máximo de proposições |
| `--tipos` | indicação, moção e projetos | Só os tipos citados |
| `--pausa` | 5 | Segundos entre requisições |
| `--max-requisicoes` | 3000 | Teto de requisições de rede |
| `--somente-cache` | desligado | Não acessa a rede; falha se faltar resposta |

`dados/tratado/cobertura.json` registra `anos_coletados`, `limites.materias` e `amostra` (`true` quando o limite foi atingido, `--tipos` restringe os tipos ou `--anos` é parte do config).

## Limitações

- O portal pode mudar o formulário, o token ou a verificação de sessão; o coletor avisa quando não reconhece vereadores ou tipos.
- Sete itens por requisição: milhares de proposições levam horas por causa da pausa.
- A foto depende do link da câmara continuar válido.

## Testes

```
python3 -m unittest coletor/teste/test_cmbh.py
```

Os testes usam HTML fictício e não acessam a rede.
