# radar-politico-cidades

Ferramentas e um guia para que qualquer pessoa adicione uma cidade ao [The Hakon](https://thehakon.com): uma wiki com os dados públicos da câmara municipal.

## Ideia

Quem quiser criar a wiki da própria cidade precisa apenas de:

1. uma conta no The Hakon, com a chave privada (nsec) guardada em lugar seguro;
2. um agente de IA que siga o roteiro deste repositório;
3. o endereço do site da câmara municipal.

## Como funciona
O agente identifica a plataforma do site, coleta os dados publicados, confere os totais, gera as páginas da wiki e os artigos, valida tudo e deixa pronto o comando de publicação. A chave privada é digitada pela própria pessoa, no terminal dela, na hora de publicar. Ela nunca é entregue ao agente. Opcionalmente a assinatura pode ser remota (NIP-46, `--assinador bunker` ou `nostrconnect`), para quem já tem um assinador remoto: veja `docs/publicacao.md`.

## Experimente com a cidade de exemplo

Requisitos: Python 3.10 ou superior e Node.js 20 ou superior.

```
npm install
bash wiki/roda.sh --exemplo                                   # gera wiki e artigos em saida/ e valida
node publicar/tudo.mjs --config cidade.config.exemplo.json    # só valida e mostra o plano; não envia nada
npm test                                                      # testes da publicação
python3 -m unittest discover -s wiki/teste                    # testes dos geradores
```

Para a sua cidade: copie `cidade.config.exemplo.json` para `cidade.config.json`, preencha, coloque os dados em `dados/tratado` no formato de [`docs/formato-dos-dados.md`](docs/formato-dos-dados.md) e leia [`docs/publicacao.md`](docs/publicacao.md).

## Princípios

- Só dado público oficial, sempre com o link da fonte.
- Neutralidade total: sem nota, ranking, comparação ou adjetivo. Ordem alfabética ou cronológica.
- Linguagem neutra: "consta na autoria", nunca "fez", "atendeu" ou "realizou".
- Coleta educada: uma requisição por vez, com pausa entre elas.
- Só nome parlamentar, partido e cargo; nenhum dado pessoal.
- O projeto de cada cidade é independente e não oficial.

## Documentação

- [`AGENTS.md`](AGENTS.md): roteiro para o agente de IA que monta a wiki de uma cidade.
- [`docs/descobrir.md`](docs/descobrir.md): descobrir o site e a plataforma da câmara.
- [`docs/cidade-config.md`](docs/cidade-config.md): campos da configuração.
- [`docs/formato-dos-dados.md`](docs/formato-dos-dados.md): formato dos dados que os geradores leem.
- [`docs/estrutura-da-wiki.md`](docs/estrutura-da-wiki.md): páginas e hierarquia da wiki.
- [`docs/publicacao.md`](docs/publicacao.md): publicar no The Hakon.

## Licença

MIT. Veja [`LICENSE`](LICENSE).
