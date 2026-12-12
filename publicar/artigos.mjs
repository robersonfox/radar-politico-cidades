#!/usr/bin/env node
// node publicar/artigos.mjs [--publicar] [--somente <d>] [--pausa 400] [--relay wss://...] [--config caminho]
// Sem --publicar só valida: não pede chave e não abre conexão de escrita.
import { carregarArtigos } from './lib/conteudo.mjs';
import { sequenciaDeTempos } from './lib/eventos.mjs';
import { escolherAssinante } from './lib/assinador.mjs';
import { fechar } from './lib/relays.mjs';
import { perguntar } from './lib/terminal.mjs';
import { conectarComAviso, contextoComum, falhar, publicarArtigos } from './lib/etapas.mjs';

async function principal() {
  const ctx = contextoComum(process.argv.slice(2));
  const { args, cfg } = ctx;
  const plano = carregarArtigos(cfg, { somente: args.valor('somente') });
  for (const e of plano.erros) console.error(`ERRO ${e}`);
  console.log(`${plano.itens.length} artigos válidos, ${plano.erros.length} com erro.`);
  if (plano.erros.length > 0 || plano.itens.length === 0) process.exit(1);
  if (!args.tem('publicar')) return console.log('Validação concluída. Nada foi assinado nem enviado (use --publicar para publicar).');

  const assinante = await escolherAssinante(args, cfg.perfil.pubkey);
  try {
    console.log(`\nArtigos: ${plano.itens.length} (kind 30023, identificador @${cfg.perfil.handle})`);
    console.log(`Relays: ${ctx.relays.join(', ')}`);
    if (!['', 's', 'sim'].includes((await perguntar('Publicar [S/n]? ')).toLowerCase())) return console.log('Cancelado. Nada foi enviado.');
    const conexoes = await conectarComAviso(ctx.relays);
    const agora = Math.floor(Date.now() / 1000);
    const r = await publicarArtigos({ cfg, assinante, conexoes, itens: plano.itens, criadosEm: sequenciaDeTempos(plano.itens.length, agora), agora, pausaMs: ctx.pausaMs });
    fechar(conexoes);
    console.log(`\nConcluído: ${r.ok} publicados${r.falhou ? `, falhou em ${r.falhou}.` : '.'}`);
    if (r.falhou) process.exitCode = 1;
  } finally {
    await assinante.descartar();
  }
}

principal().catch(falhar);
