# `cidade.config.json`

Arquivo único de configuração da cidade, na raiz do repositório. Ele não é versionado (está no `.gitignore`). Copie o modelo e edite:

```bash
cp cidade.config.exemplo.json cidade.config.json
```

Outro caminho pode ser indicado com a variável de ambiente `CIDADE_CONFIG`. Se o arquivo não existir ou tiver algum campo inválido, os geradores param com uma mensagem que lista todos os problemas.

A chave privada (nsec) nunca entra neste arquivo: só a chave pública (`pubkey`).

## Campos

| Campo | Obrigatório | Descrição |
|---|---|---|
| `cidade.nome` | sim | Nome da cidade, como aparece nos textos |
| `cidade.uf` | sim | Sigla do estado, duas letras (vira tag em minúsculas) |
| `cidade.slug` | sim | Minúsculas sem acento, números e hífens. Vira tag e parte das tags da wiki (`camara-<slug>`) |
| `camara.nome` | sim | Nome da câmara nos textos. Ex.: `Câmara Municipal de Cidade Exemplo` |
| `camara.url_base` | sim | Endereço do site da câmara, sem barra final. Todo link da wiki deve ser deste domínio |
| `camara.legislatura` | sim | Texto da legislatura. Ex.: `2025-2028` |
| `camara.inicio_legislatura` | não | Data de início (`AAAA-MM-DD`) |
| `camara.sapl_url` | não | Endereço do SAPL da câmara (sem `/api`), usado só pelo coletor `coletor/sapl.py`. Ex.: `https://sapl.exemplo.invalid`. Os coletores `coletor/sistema_legislativo.py`, `coletor/splegis.py`, `coletor/camara_sem_papel.py`, `coletor/sagl.py`, `coletor/agape_spl.py`, `coletor/exportacao_json.py`, `coletor/rails_votacoes.py`, `coletor/html_paginado.py`, `coletor/solucoes_publicas.py`, `coletor/ple.py` e `coletor/suap.py` não usam este campo |
| `camara.splegis_ws_url` | não | Endereço do `.asmx` do web service SPLEGIS, sem barra final. Ex.: `https://splegis.exemplo.invalid/ws/ws2.asmx`. Obrigatório só para `coletor/splegis.py` |
| `camara.splegis_dados_url` | não | Pasta dos arquivos XML estáticos de presenças e votações do SPLEGIS. Ex.: `https://dados.exemplo.invalid/pasta`. Usado só por `coletor/splegis.py`; sem ele, sessões, presenças, pauta e votos ficam vazios |
| `camara.camara_sem_papel_url` | não | Endereço do portal "Câmara sem Papel" da câmara (sem `/api`), usado só pelo coletor `coletor/camara_sem_papel.py`. Ex.: `https://spl.exemplo.invalid`. Costuma ser diferente de `camara.url_base` |
| `camara.sagl_url` | não | Endereço do portal SAGL que serve a API de dados abertos, usado só pelo coletor `coletor/sagl.py`. Se faltar, vale `camara.url_base`. Use o mesmo endereço em `url_base`, para que os links passem no verificador |
| `camara.url_votacoes` | não | Endereço do subdomínio de votos nominais, usado só pelo coletor `coletor/rails_votacoes.py`. Sem ele, usa `votacoes.` mais o domínio de `camara.url_base` (sem `www.`) |
| `camara.ple_url` | não | Endereço do PLE da casa legislativa (sem `/pleservico`), usado só pelo coletor `coletor/ple.py`. Ex.: `https://ple.exemplo.invalid` |
| `camara.suap_url` | não | Endereço do SUAP da câmara (sem barra final), usado só pelo coletor `coletor/suap.py`. Ex.: `https://suap.exemplo.invalid`. Obrigatório para esse coletor |
| `camara.plataforma` | não | `sapl`, `sistema_legislativo`, `splegis`, `camara_sem_papel`, `sagl`, `agape_spl`, `exportacao_json`, `rails_votacoes`, `html_paginado`, `solucoes_publicas` ou `suap`: conector indicado pelo `descobrir`. Só informativo; os coletores não dependem dele. O PLE (`coletor/ple.py`) não é detectado pelo `descobrir`: o `camara.ple_url` é informado à mão |
| `camara.url_vereadores`, `url_sessoes`, `url_comissoes`, `url_documentos` | não | Páginas de lista no site da câmara, usadas nos links de "Fonte". Se faltarem, vale `url_base` |
| `perfil.handle` | sim | Identificador do perfil no The Hakon, sem `@` |
| `perfil.pubkey` | sim | Chave pública hexadecimal (64 caracteres) |
| `perfil.nome_exibicao` | sim | Nome do perfil. Também é o nome do projeto nos artigos |
| `perfil.sobre` | sim | Descrição curta do perfil |
| `perfil.imagem`, `perfil.banner`, `perfil.website` | não | Endereços das imagens e do site do perfil |
| `relays` | não | Lista de relays (`wss://...`) usados na publicação. Se faltar, vale a lista padrão de `publicar/lib/relays-padrao.mjs` (relays públicos que aceitam escrita de qualquer autor). Não precisa pedir relays à pessoa |
| `thehakon.base_url` | sim | Endereço do The Hakon, normalmente `https://thehakon.com` |
| `textos.aviso_independente` | não | Frase de abertura de cada artigo e base do rodapé da wiki. Se faltar, vale um aviso padrão de projeto independente e não oficial |
| `textos.titulo_executivo` | não | Título da raiz do Executivo. Padrão: `Prefeito` |
| `textos.lista_neutralidade` | não | Caminho (a partir da raiz do repositório) de outra lista de palavras para o linter de neutralidade. Padrão: `wiki/neutralidade.txt` |
| `data_coleta` | sim | Data da coleta dos dados, `AAAA-MM-DD`. Aparece nos textos |
| `anos` | sim | Lista de anos cobertos. Ex.: `[2025, 2026]` |

## Onde cada campo é usado

- `wiki/` e `artigos/`: nomes, links da fonte, anos, data da coleta, aviso, handle (links entre os artigos e a wiki).
- `publicar/`: `perfil.*`, `relays` e `thehakon.base_url`.
- `exemplo/cidade.config.json`: cópia do modelo, com dados fictícios, usada por `bash wiki/roda.sh --exemplo`.
