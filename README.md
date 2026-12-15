# radar-politico-cidades

Ferramentas e um guia para que qualquer pessoa adicione uma cidade ao [The Hakon](https://thehakon.com): uma wiki com os dados públicos da câmara municipal.

## Ideia

Quem quiser criar a wiki da própria cidade precisa apenas de:

1. uma conta no The Hakon, com a chave privada (nsec) guardada em lugar seguro;
2. um agente de IA que siga o roteiro deste repositório;
3. o endereço do site da câmara municipal.

## Como funciona

O agente identifica a plataforma do site, coleta os dados publicados, confere os totais, gera as páginas da wiki e os artigos, valida tudo e deixa pronto o comando de publicação. A chave privada é digitada pela própria pessoa, no terminal dela, na hora de publicar. Ela nunca é entregue ao agente. Opcionalmente a assinatura pode ser remota (NIP-46, `--assinador bunker` ou `nostrconnect`), para quem já tem um assinador remoto: veja `docs/publicacao.md`.

## Passo a passo para a sua cidade

Antes de começar: conta no The Hakon com a chave (nsec) guardada em lugar seguro, Python 3.10 ou superior e Node.js 20 ou superior. Abra um agente de IA dentro deste repositório clonado e peça que siga o [`AGENTS.md`](AGENTS.md). Os passos são estes:

1. **Cidade.** Diga ao agente o nome da cidade e a UF, ou o endereço do site da câmara.
2. **Descobrir.** O agente roda `python3 descobrir/descobrir.py "Cidade UF"`, que acha o código IBGE e o site da câmara e identifica a plataforma. Você confirma que o site é o oficial.
3. **Configuração.** O agente cria o `cidade.config.json` numa pasta fora deste repositório, com o nome da cidade, o endereço do perfil, a chave pública (nunca a privada) e os anos. Dados reais da cidade nunca entram neste repositório.
4. **Coleta.** O agente usa o conector da plataforma ([SAPL](docs/coletor-sapl.md), [Sistema Legislativo](docs/coletor-sistema-legislativo.md), [SPLEGIS](docs/coletor-splegis.md), [Câmara sem Papel](docs/coletor-camara-sem-papel.md), [SAGL](docs/coletor-sagl.md), [Ágape SPL](docs/coletor-agape-spl.md), [Exportação JSON](docs/coletor-exportacao-json.md), [Rails com votações em CSV](docs/coletor-rails-votacoes.md), [HTML paginado](docs/coletor-html-paginado.md), [Soluções Públicas](docs/coletor-solucoes-publicas.md), [PLE](docs/coletor-ple.md) ou [SUAP](docs/coletor-suap.md)). Se for outra plataforma, falta conector: ele avisa e propõe criar um que siga [`docs/formato-dos-dados.md`](docs/formato-dos-dados.md). A coleta completa leva horas por causa da pausa entre as requisições; para testar, use a amostra (`--anos`, `--limite`), e as páginas avisam que são parciais.
5. **Geração.** `bash wiki/roda.sh` gera as páginas da wiki e os artigos e roda o verificador. O agente confere os totais contra o site da câmara. As skills de `skills/` (como a `atividade`, com gráficos de proposições) entram sozinhas; veja [`docs/skills.md`](docs/skills.md).
6. **Revisão.** Leia uma amostra das páginas: sem nota, ranking nem adjetivos. Confira sempre com a fonte oficial.
7. **Plano.** `node publicar/tudo.mjs --config <caminho do config>` sem `--publicar` mostra quantas páginas e artigos vão subir e para quais relays. Nada é assinado nem enviado.
8. **Publicação, feita por você.** O agente para aqui. No seu terminal, rode o mesmo comando com `--publicar` e digite a chave no prompt oculto, ou assine por NIP-46 (`--assinador bunker` ou `nostrconnect`). Depois digite `publicar` para confirmar. Veja [`docs/publicacao.md`](docs/publicacao.md).
9. **Depois.** O comando limpa o cache do perfil e confere os relays. A página aparece em `thehakon.com/@<endereço do perfil>`.

O `--publicar` e os assinadores NIP-46 ainda não foram testados de ponta a ponta com um relay e um assinador reais.

## Experimente com a cidade de exemplo

Requisitos: Python 3.10 ou superior e Node.js 20 ou superior.

```
npm install
bash wiki/roda.sh --exemplo                                   # gera wiki e artigos em saida/ e valida
node publicar/tudo.mjs --config cidade.config.exemplo.json    # só valida e mostra o plano; não envia nada
npm test                                                      # testes da publicação
python3 -m unittest discover -s wiki/teste                    # testes dos geradores
python3 -m unittest discover -s skills/atividade/teste        # testes da skill atividade
```

Para a sua cidade: copie `cidade.config.exemplo.json` para `cidade.config.json`, preencha, coloque os dados em `dados/tratado` no formato de [`docs/formato-dos-dados.md`](docs/formato-dos-dados.md) e leia [`docs/publicacao.md`](docs/publicacao.md).

## Princípios

- Só dado público oficial, sempre com o link da fonte.
- Neutralidade total: sem nota, ranking ou adjetivo. A única comparação é o gráfico de proposições por vereador, em ordem alfabética e sem destaque. Ordem alfabética ou cronológica.
- Linguagem neutra: "consta na autoria", nunca "fez", "atendeu" ou "realizou".
- Coleta educada: uma requisição por vez, com pausa entre elas.
- Só nome parlamentar, partido, cargo, foto oficial (link do site da câmara) e a remuneração que a câmara publica; nenhum outro dado pessoal.
- O projeto de cada cidade é independente e não oficial.

## Documentação

- [`AGENTS.md`](AGENTS.md): roteiro para o agente de IA que monta a wiki de uma cidade.
- [`docs/descobrir.md`](docs/descobrir.md): descobrir o site e a plataforma da câmara.
- [`docs/coletor-sapl.md`](docs/coletor-sapl.md) e [`docs/coletor-sistema-legislativo.md`](docs/coletor-sistema-legislativo.md): conectores de coleta (SAPL, Sistema Legislativo e SPLEGIS; o Sistema Legislativo e o SPLEGIS foram validados em uma câmara cada).
- [`docs/coletor-splegis.md`](docs/coletor-splegis.md): conector do SPLEGIS (web service e XML estático).
- [`docs/coletor-camara-sem-papel.md`](docs/coletor-camara-sem-papel.md): conector Câmara sem Papel (API JSON; validado em uma câmara; sem presenças, pautas, comissões e votos).
- [`docs/coletor-sagl.md`](docs/coletor-sagl.md): conector do SAGL (API JSON de dados abertos; validado em uma câmara).
- [`docs/coletor-agape-spl.md`](docs/coletor-agape-spl.md): conector do Ágape SPL (páginas HTML públicas; validado em uma câmara; sem presenças, votos e comissões).
- [`docs/coletor-exportacao-json.md`](docs/coletor-exportacao-json.md): conector Exportação JSON (listas exportadas em JSON pelo portal; validado em uma câmara; sem presenças, pautas, votos e comissões).
- [`docs/coletor-rails-votacoes.md`](docs/coletor-rails-votacoes.md): conector Rails com votações em CSV (HTML das sessões e votos nominais em CSV; validado em uma câmara).
- [`docs/coletor-html-paginado.md`](docs/coletor-html-paginado.md): conector para portais próprios em HTML paginado (vereadores, projetos de lei e sessões; validado em uma câmara).
- [`docs/coletor-solucoes-publicas.md`](docs/coletor-solucoes-publicas.md): conector Soluções Públicas (vereadores e proposições; validado em uma câmara; sem sessões, presenças, pautas e votos).
- [`docs/coletor-ple.md`](docs/coletor-ple.md): conector da API pública do PLE (só proposições; validado em uma casa legislativa distrital).
- [`docs/coletor-suap.md`](docs/coletor-suap.md): conector do SUAP (consulta pública de processos; só proposições).
- [`docs/coletor-cmbh.md`](docs/coletor-cmbh.md): conector da Câmara Municipal de Belo Horizonte (portal próprio, busca com sessão; vereadores com foto e proposições; sem sessões, presenças, pautas, comissões e votos).
- [`docs/cidade-config.md`](docs/cidade-config.md): campos da configuração.
- [`docs/formato-dos-dados.md`](docs/formato-dos-dados.md): formato dos dados que os geradores leem.
- [`docs/skills.md`](docs/skills.md): skills (extensões que acrescentam blocos às páginas, como o gráfico de proposições).
- [`docs/estrutura-da-wiki.md`](docs/estrutura-da-wiki.md): páginas e hierarquia da wiki.
- [`docs/publicacao.md`](docs/publicacao.md): publicar no The Hakon.

## Licença

MIT. Veja [`LICENSE`](LICENSE).
