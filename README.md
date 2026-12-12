# radar-politico-cidades

Ferramentas e um guia para que qualquer pessoa adicione uma cidade ao [The Hakon](https://thehakon.com) (rede Nostr): uma wiki com os dados públicos da câmara municipal, sempre com o link da fonte oficial.

**Estado: em construção.** Este repositório ainda não tem código. A proposta e os princípios estão abaixo.

## Ideia

Quem quiser criar a wiki da própria cidade precisa apenas de:

1. uma conta no The Hakon, com a chave privada (nsec) guardada em lugar seguro;
2. um agente de IA que siga o roteiro deste repositório;
3. o endereço do site da câmara municipal.

O agente identifica a plataforma do site, coleta os dados publicados, confere os totais, gera as páginas da wiki e os artigos, valida tudo e deixa pronto o comando de publicação. A chave privada é digitada pela própria pessoa, no terminal dela, na hora de publicar. Ela nunca é entregue ao agente.

## Princípios

- Só dado público oficial, sempre com o link da fonte.
- Neutralidade total: sem nota, ranking, comparação ou adjetivo. Ordem alfabética ou cronológica.
- Linguagem neutra: "consta na autoria", nunca "fez", "atendeu" ou "realizou".
- Coleta educada: uma requisição por vez, com pausa, e sem contornar bloqueios.
- Só nome parlamentar, partido e cargo; nenhum dado pessoal.
- O projeto de cada cidade é independente e não oficial.

## Licença

MIT. Veja [`LICENSE`](LICENSE).
