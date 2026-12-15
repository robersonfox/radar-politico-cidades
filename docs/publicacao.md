# Publicação no The Hakon

Este guia explica como publicar a wiki, os artigos e o perfil de uma cidade (exemplo: "Cidade Exemplo", handle `cidade-exemplo-em-dados`). Todos os comandos ficam em `publicar/` e exigem Node.js 20 ou superior.

## Preparação

1. `npm install`
2. Copie `cidade.config.exemplo.json` para `cidade.config.json` e preencha. Campos usados na publicação:
   - `perfil.handle`, `perfil.pubkey` (64 caracteres hexadecimais), `perfil.nome_exibicao` e `perfil.sobre`; são opcionais `perfil.imagem`, `perfil.banner` e `perfil.website` (sem eles, o perfil já publicado no The Hakon mantém a imagem e o banner que tiver);
   - `relays` (opcional): lista de `wss://` onde publicar; sem ela vale a lista padrão (`publicar/lib/relays-padrao.mjs`);
   - `thehakon.base_url` (padrão `https://thehakon.com`) e `thehakon.relays_leitura` (opcional; padrão: os mesmos `relays`).
3. Confirme que existem os arquivos gerados: eventos da wiki em `saida/wiki/eventos/*.json` e artigos em `saida/artigos/<d>.md` + `<d>.json`.

O arquivo `cidade.config.json` e a pasta `saida/` não vão para o Git.

Para usar outro arquivo de configuração: `--config caminho/arquivo.json` em qualquer comando.

## Regra principal: sem `--publicar`, nada é enviado

Todo comando que escreve só valida enquanto você não passar `--publicar`. Sem essa opção ele não pede a chave e não abre conexão de escrita. Rode sempre primeiro sem `--publicar`.

## Ordem recomendada

```
node publicar/tudo.mjs                 # valida tudo e mostra o plano
node publicar/tudo.mjs --publicar      # publica: perfil, artigos, wiki, cache, conferência
```

`tudo.mjs` pergunta a chave uma única vez, mostra o resumo (perfil e suas mudanças, quantidade de artigos e de páginas, relays, handle) e só continua se você digitar `publicar`.

Se uma etapa falhar, o comando interrompe e mostra como retomar, por exemplo:

```
node publicar/tudo.mjs --publicar --a-partir-de wiki --retomar
```

`--a-partir-de` aceita `perfil`, `artigos`, `wiki`, `cache` e `conferir`. Na etapa da wiki, `--retomar` pula as páginas já enviadas (registradas em `saida/publicados-wiki.log`).

## Comandos

| Comando | O que faz |
|---|---|
| `publicar/tudo.mjs` | Sequência completa com uma única pergunta da chave. Opções: `--publicar`, `--a-partir-de`, `--retomar`, `--pausa`, `--relay`, `--config`. |
| `publicar/perfil.mjs` | Publica o perfil (kind 0). Busca o perfil atual nos relays, mescla com o `cidade.config.json` (campos que você não define, como `nip05` e `lud16`, são preservados) e mostra a diferença antes de assinar. |
| `publicar/artigos.mjs` | Publica os artigos (kind 30023) de `saida/artigos`. Valida título (até 150 caracteres), resumo e `d` igual ao slug do título. Opção `--somente <d>`. |
| `publicar/wiki.mjs` | Publica as páginas da wiki (kind 30818). Opções: `--somente <nome>`, `--prefixo <texto>`, `--somente-alterados`, `--retomar`, `--pausa <ms>`, `--relay <url>` (repetível), `--apagar <d>...`. |
| `publicar/comparar.mjs` | Só lê os relays e grava `saida/alterados.txt` com as páginas diferentes ou ausentes. |
| `publicar/invalidar-cache.mjs` | Pede ao The Hakon que renove o cache das suas páginas (veja abaixo). |
| `publicar/conferir.mjs` | Só leitura, sem chave: compara perfil, artigos e wiki locais com o publicado. |

`--relay` (repetível) substitui, nesse comando, tanto os relays de escrita quanto os de leitura definidos no config.

### Cada evento publicado

- **Wiki**: ao fim do conteúdo vai o marcador invisível do The Hakon e a imagem "Written on The Hakon", que conta a visita em aplicativos Nostr. Republicar não duplica esse trecho.
- **Artigo**: tags `d`, `title`, `summary`, `image` (se houver), `t` e `published_at` (a data da publicação). Ao fim do conteúdo vai o mesmo marcador, o convite ao The Hakon com o link do seu perfil e a imagem de contagem de visitas.
- **created_at**: cada evento recebe um valor distinto e crescente, na ordem de envio, sem passar do horário atual.

## Atualizar só o que mudou

```
node publicar/comparar.mjs
node publicar/wiki.mjs --publicar --somente-alterados
```

Para um artigo: `node publicar/artigos.mjs --publicar --somente <d>`. Para uma página: `node publicar/wiki.mjs --publicar --somente <nome>`.

Para remover páginas que não existem mais: `node publicar/wiki.mjs --apagar <d> [<d>...] --publicar` (pedido de exclusão, kind 5). O `comparar` lista as páginas que estão só nos relays.

## Segurança da chave privada

- A chave (nsec) é digitada pela própria pessoa, em um terminal interativo, com a digitação oculta.
- Ela nunca é lida de argumento, variável de ambiente, arquivo ou entrada redirecionada (pipe). Sem terminal interativo o comando recusa e não continua.
- Ela nunca é impressa, gravada em disco ou registrada em log. Fica só na memória do processo e é zerada ao terminar.
- O programa confere que a chave digitada corresponde a `perfil.pubkey` do config. Se for de outra conta, aborta antes de enviar qualquer coisa.
- Mensagens de erro não repetem o texto digitado.
- Não entregue a chave a agentes de IA, não cole em conversas nem em arquivos do projeto.

## Assinatura remota (NIP-46): opcional

No computador, o caminho mais simples continua sendo o padrão: digitar a chave (nsec) no terminal, como descrito acima. A assinatura remota serve a quem já tem um assinador remoto e prefere que a chave privada nunca passe por este processo, por exemplo um serviço web de assinatura ou um bunker que a própria pessoa rode em outra máquina. Funciona com qualquer assinador que aceite `bunker://` ou `nostrconnect://` (NIP-46, criptografia NIP-44); não foi testado com nenhum aplicativo ou serviço específico.

Opções (valem para `tudo.mjs`, `perfil.mjs`, `artigos.mjs`, `wiki.mjs` e `invalidar-cache.mjs`):

| Opção | O que faz |
|---|---|
| `--assinador local` | Padrão: a nsec é digitada no terminal. |
| `--assinador bunker` | Pede, em prompt oculto, a URI `bunker://<pubkey>?relay=...&secret=...` do seu assinador. |
| `--assinador nostrconnect --relay-signer wss://...` | Gera e imprime em texto uma URI `nostrconnect://...`. Cole-a no navegador ou no assinador do computador e aprove a conexão (espera até 180 s). `--relay-signer` pode ser repetido. A URI pede permissão só para `sign_event` dos kinds usados (0, 30023, 30818 e 27235; na exclusão de páginas, só o kind 5) e não contém chave privada. |
| `--tempo-assinatura <segundos>` | Limite de espera por cada assinatura (padrão 120). |

Regras:

- A URI `bunker://` contém um segredo de conexão. Ela é digitada ou colada pela pessoa em prompt oculto, só em terminal interativo: nunca por argumento, variável de ambiente, arquivo ou pipe. Não é impressa, gravada em log nem repetida em mensagens de erro.
- O par de chaves do cliente NIP-46 é efêmero: gerado a cada execução, só em memória.
- Relays do assinador precisam ser `wss://` (`ws://` só em localhost).
- A conta devolvida pelo assinador (`get_public_key`, e não a da URI) precisa ser igual a `perfil.pubkey`; senão o comando aborta antes de assinar qualquer coisa.
- Sem `--publicar` nada conecta a assinador algum; com `--publicar` ainda é preciso digitar `publicar`.
- As assinaturas são pedidas uma de cada vez, com contador de progresso. O evento devolvido é conferido (mesmo kind, conteúdo, tags e `created_at` pedidos); se vier diferente, o comando para.
- Erros mostram se o assinador recusou, se o relay dele está fora do ar ou se o tempo esgotou.

Limites: o assinador precisa aprovar cada evento, ou a pessoa precisa conceder permissão por kind. Uma publicação completa tem dezenas de eventos; se o assinador não permitir autoaprovar por kind, serão dezenas de aprovações. Se uma etapa falhar no meio, use as instruções de retomada de sempre.

## Cache do servidor do The Hakon e invalidação

O The Hakon guarda páginas em cache por algum tempo, então uma publicação nova pode demorar a aparecer. O `tudo.mjs` faz a invalidação automaticamente ao final. Para fazer à parte: `node publicar/invalidar-cache.mjs --publicar`.

O pedido é um `POST` em `<base_url>/api/cache/invalidate`, assinado com NIP-98 (evento kind 27235 com as tags `u`, `method` e `payload`), com o mesmo terminal e a mesma chave. O servidor aceita até 10 pedidos por minuto por conta. Se responder 429, o comando espera o tempo indicado e tenta uma vez mais. O comando imprime apenas o status HTTP (200 indica sucesso). Se a invalidação falhar, a publicação não é desfeita: o cache expira sozinho depois.

## Conferir o resultado

```
node publicar/conferir.mjs
```

Mostra, para wiki e artigos, quantos itens estão iguais, diferentes, faltando ou a mais nos relays, além de `created_at` repetidos nas páginas da wiki, e se o perfil publicado coincide com o config. Se houver diferença logo após publicar, aguarde alguns instantes (os relays podem demorar a replicar) e rode de novo.

## Testes

`npm test` roda os testes automatizados. Nenhum deles usa a internet ou chaves reais; usam chaves geradas na hora, um relay local em memória e, na assinatura remota, um assinador falso em processo.
