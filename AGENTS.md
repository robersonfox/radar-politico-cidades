# Roteiro para agentes de IA

Este roteiro serve para qualquer agente de IA que ajude uma pessoa a criar a wiki de dados públicos da câmara municipal da sua cidade. Leia também o [`README.md`](README.md).

## Papéis

- **Pessoa dona do projeto:** escolhe a cidade, confirma o site oficial, revisa o resultado e publica com a própria chave.
- **Agente de IA (você):** descobre, coleta, gera, confere e prepara tudo. Para antes da publicação.

## Passo a passo

1. **Cidade.** Peça à pessoa o nome da cidade e a UF (ou a URL da câmara, se ela já souber).
2. **Descobrir.** Rode `python3 descobrir/descobrir.py "Nome da Cidade UF"` (ou com `--url <endereço>`). Mostre o relatório e peça que a pessoa **confirme que o site é o oficial da câmara**. Detalhes em [`docs/descobrir.md`](docs/descobrir.md). Se nada for encontrado, procure o site pela web e passe a URL em `--url`.
3. **Configuração.** Crie `cidade.config.json` (modelo: `cidade.config.exemplo.json`; campos em [`docs/cidade-config.md`](docs/cidade-config.md)) em um **diretório de trabalho fora deste repositório clonado**. Dados reais da cidade nunca entram no repositório público. Use `CIDADE_CONFIG`, `DADOS_TRATADO` e `SAIDA_DIR` (veja `wiki/roda.sh`) e `--config` nos comandos de `publicar/` para apontar para esse diretório. **Não peça relays à pessoa:** deixe o campo `relays` fora do config, e a publicação usa a lista padrão (relays públicos que aceitam escrita de qualquer autor).
4. **Coleta.** Use o conector da plataforma que o `descobrir` indicou (`camara.plataforma`). Hoje existem estes:
   - **SAPL** (`coletor/sapl.py`, [`docs/coletor-sapl.md`](docs/coletor-sapl.md)): use quando o site tem API do SAPL (`/api/`). Exige `camara.sapl_url`.
   - **Sistema Legislativo** (`coletor/sistema_legislativo.py`, [`docs/coletor-sistema-legislativo.md`](docs/coletor-sistema-legislativo.md)): use quando o site tem links ou imagens em `*.sistemalegislativo.com.br`. Lê as páginas HTML a partir de `camara.url_base`. Foi validado em uma câmara; outras podem exigir ajustes.
   - **Câmara sem Papel** (`coletor/camara_sem_papel.py`, [`docs/coletor-camara-sem-papel.md`](docs/coletor-camara-sem-papel.md)): use quando o site tem links para um portal `*camarasempapel.*` com API JSON em `/api/`. Exige `camara.camara_sem_papel_url`. Coleta vereadores, proposições e sessões; presenças, pautas, comissões e votos ficam vazios. Foi validado em uma câmara, em coleta limitada.
   - **SPLEGIS** (`coletor/splegis.py`, [`docs/coletor-splegis.md`](docs/coletor-splegis.md)): use quando o site tem links para hosts `*splegis*` (web service `.asmx` com métodos `*JSON` e XML estático de presenças e votações). Exige `camara.splegis_ws_url` e, para sessões, `camara.splegis_dados_url`. Foi validado em uma câmara; outras podem exigir ajustes.
   - **SAGL** (`coletor/sagl.py`, [`docs/coletor-sagl.md`](docs/coletor-sagl.md)): use quando o portal legislativo é um SAGL (Interlegis, 6.x) com API JSON de dados abertos (`@@vereadores`, `@@materias`). Exige `camara.sagl_url` ou `camara.url_base` apontando para o portal. Foi validado em uma câmara; outras versões podem exigir ajustes.
   - **Ágape SPL** (`coletor/agape_spl.py`, [`docs/coletor-agape-spl.md`](docs/coletor-agape-spl.md)): use quando o site é o "Processo Legislativo Eletrônico" da Ágape Consultoria (ASP.NET, páginas `consulta-producao.aspx`, `parlamentares.aspx`). Lê as páginas HTML públicas a partir de `camara.url_base` (o endereço do SPL). Foi validado em uma câmara, sem presenças, votos e comissões (listas vazias); outras podem exigir ajustes.
   - **Exportação JSON** (`coletor/exportacao_json.py`, [`docs/coletor-exportacao-json.md`](docs/coletor-exportacao-json.md)): use quando o site tem links `/legislacao/<tipo>/exportar?...formato=json` e `/legislativo/sessoes/exportar`. Lê `camara.url_base`; presenças, pautas, votos e comissões saem vazios. Foi validado em uma câmara.
   - **Rails com votações em CSV** (`coletor/rails_votacoes.py`, [`docs/coletor-rails-votacoes.md`](docs/coletor-rails-votacoes.md)): use quando o site tem `/sessoes_plenarias` e um subdomínio `votacoes.*` com votos nominais em CSV por período. Lê o HTML a partir de `camara.url_base`; proposições são derivadas dos processos citados nas votações. Foi validado em uma câmara.
   - **HTML paginado** (`coletor/html_paginado.py`, [`docs/coletor-html-paginado.md`](docs/coletor-html-paginado.md)): use quando o menu do site tem `/projetos-leix` e `/sessoesx` (portal próprio em HTML, sem API). Lê vereadores, projetos de lei e sessões; presença, pauta, comissões e votos (só em PDF) saem vazios. Foi validado em uma câmara.
   - **Soluções Públicas** (`coletor/solucoes_publicas.py`, [`docs/coletor-solucoes-publicas.md`](docs/coletor-solucoes-publicas.md)): use quando o rodapé do site cita `solucoespublicas.com` e há `/atividade-legislativa/proposicoes`. Coleta vereadores e proposições; sessões, presenças, pautas e votos ficam vazios. Foi validado em uma câmara.
   - **PLE** (`coletor/ple.py`, [`docs/coletor-ple.md`](docs/coletor-ple.md)): use quando a casa legislativa tem a API pública do Processo Legislativo Eletrônico (`/pleservico/api/public`). Exige `camara.ple_url`, informado à mão: o `descobrir` não detecta o PLE. Coleta só proposições; as demais tabelas saem vazias.
   - **SUAP** (`coletor/suap.py`, [`docs/coletor-suap.md`](docs/coletor-suap.md)): use quando a câmara publica a consulta pública de processos do SUAP (`/camara/consulta_publica/`). Exige `camara.suap_url`. Cobre só proposições; vereadores, sessões, presenças, pautas e votos saem vazios.
   - **CMBH** (`coletor/cmbh.py`, [`docs/coletor-cmbh.md`](docs/coletor-cmbh.md)): use para o portal próprio da Câmara Municipal de Belo Horizonte (`www.cmbh.mg.gov.br`, Drupal), que o `descobrir` não detecta: informe `camara.url_base` à mão. Coleta vereadores (com a foto oficial, como link) e proposições pela busca do portal, que exige sessão; sessões, presenças, pautas, comissões e votos ficam vazios. O `robots.txt` pede `Crawl-delay: 10`; a pausa padrão é 5 s (`--pausa`).

   Se a plataforma for outra, avise a pessoa de que falta conector e proponha criar um, respeitando [`docs/formato-dos-dados.md`](docs/formato-dos-dados.md).
5. **Geração.** Rode `bash wiki/roda.sh`. Confira os totais (vereadores, sessões, documentos) contra o site da câmara e confira o resultado do verificador. O gerador aplica sozinho as skills presentes em `skills/` (ex.: `atividade`, que acrescenta o gráfico de proposições nas páginas dos vereadores e o gráfico de barras na lista de vereadores; `bairros`, que cria a raiz `bairros` e uma página por bairro citado nas ementas, sem ser lista oficial): leia o `SKILL.md` de cada uma, confira os dados que ela exige e rode os testes dela. Convenção em [`docs/skills.md`](docs/skills.md).
6. **Revisão.** Leia uma amostra das páginas geradas. Neutralidade: sem nota, ranking nem adjetivos; ordem alfabética ou cronológica.
7. **Plano.** Rode `node publicar/tudo.mjs --config <caminho do config>` **sem** `--publicar` e mostre o plano (quantidades, perfil, relays).
8. **PARE.** Peça que a pessoa rode o comando de publicação (`node publicar/tudo.mjs --publicar ...`) no próprio terminal e digite a chave (nsec) ali. Quem já tem um assinador remoto pode usar `--assinador bunker` ou `--assinador nostrconnect` (veja [`docs/publicacao.md`](docs/publicacao.md)); o passo final continua sendo a pessoa rodar o comando no próprio terminal.

## Regras do agente

- Nunca peça, leia, receba, mostre ou guarde a nsec nem a URI `bunker://` (ela contém um segredo de conexão). Se a pessoa colar uma chave ou URI na conversa, não use e oriente a gerar outra.
- Nunca assine nem envie eventos.
- Coleta educada: uma requisição por vez, pausa de 2 segundos, User-Agent identificado e cache das respostas.
- Só dados públicos. Dos vereadores, apenas nome parlamentar, partido, cargo, foto (o link da foto oficial publicada pela câmara) e a remuneração mensal publicada pela câmara, só valores oficiais, que a skill apenas soma, sem estimar nem corrigir: nada de CPF, telefone, e-mail ou endereço.
- Textos oficiais literais, sem reescrever. Nunca deduza votos.
- Dados reais da cidade ficam fora do repositório público.
