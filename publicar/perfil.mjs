#!/usr/bin/env node
// node publicar/perfil.mjs [--publicar] [--relay wss://...] [--config caminho]
// Busca o perfil atual nos relays de leitura, mescla com o config (preserva os demais campos) e mostra a diferença antes de assinar.
import { escolherAssinante } from './lib/assinador.mjs';
import { montarPerfil } from './lib/eventos.mjs';
import { fechar } from './lib/relays.mjs';
import { perguntar } from './lib/terminal.mjs';
import { buscarPerfilRemoto, conectarComAviso, contextoComum, falhar, mostrarDiffDoPerfil, publicarPerfil } from './lib/etapas.mjs';

async function principal() {
  const ctx = contextoComum(process.argv.slice(2));
  const { args, cfg } = ctx;
  const remoto = await buscarPerfilRemoto(cfg, ctx.relaysLeitura);
  console.log(`Perfil @${cfg.perfil.handle}: ${remoto ? 'já existe nos relays' : 'ainda não existe nos relays'}.`);
  mostrarDiffDoPerfil(montarPerfil(remoto, cfg.perfil, 0).diff);
  if (!args.tem('publicar')) return console.log('Validação concluída. Nada foi assinado nem enviado (use --publicar para publicar).');

  const assinante = await escolherAssinante(args, cfg.perfil.pubkey);
  try {
    console.log(`Relays: ${ctx.relays.join(', ')}`);
    if (!['', 's', 'sim'].includes((await perguntar('Publicar o perfil com essas mudanças [S/n]? ')).toLowerCase())) return console.log('Cancelado. Nada foi enviado.');
    const conexoes = await conectarComAviso(ctx.relays);
    const ok = await publicarPerfil({ cfg, assinante, conexoes, perfilRemoto: remoto, criadoEm: Math.floor(Date.now() / 1000) });
    fechar(conexoes);
    if (!ok) process.exitCode = 1;
  } finally {
    await assinante.descartar();
  }
}

principal().catch(falhar);
