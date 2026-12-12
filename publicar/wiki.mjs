#!/usr/bin/env node
// node publicar/wiki.mjs [--publicar] [--somente <nome>] [--prefixo <texto>] [--somente-alterados] [--retomar]
//   [--pausa 400] [--relay wss://...] [--config caminho] [--apagar <d>...]
// Sem --publicar só valida: não pede chave e não abre conexão de escrita.
import { carregarWiki } from './lib/conteudo.mjs';
import { sequenciaDeTempos } from './lib/eventos.mjs';
import { escolherAssinante } from './lib/assinador.mjs';
import { fechar } from './lib/relays.mjs';
import { perguntar } from './lib/terminal.mjs';
import { apagarPaginas, conectarComAviso, contextoComum, falhar, publicarWiki } from './lib/etapas.mjs';

async function apagar(ctx) {
  const { args, cfg } = ctx;
  const ds = args.lista('apagar');
  const invalidos = ds.filter((d) => !/^[\p{L}\p{N}-]+$/u.test(d));
  if (ds.length === 0 || invalidos.length > 0) throw new Error(ds.length === 0 ? 'Informe ao menos um d depois de --apagar.' : `d inválido: ${invalidos.join(', ')}`);
  console.log(`Páginas a apagar (${ds.length}): ${ds.join(', ')}`);
  if (!args.tem('publicar')) {
    console.log('Validação concluída. Nada foi assinado nem enviado (use --publicar junto com --apagar para enviar).');
    return;
  }
  const assinante = await escolherAssinante(args, cfg.perfil.pubkey, { kinds: [5] });
  try {
    console.log(`Relays: ${ctx.relays.join(', ')}`);
    if (!['', 's', 'sim'].includes((await perguntar('Apagar [S/n]? ')).toLowerCase())) return console.log('Cancelado. Nada foi enviado.');
    const conexoes = await conectarComAviso(ctx.relays);
    const ok = await apagarPaginas({ cfg, assinante, conexoes, relaysLeitura: ctx.relaysLeitura, ds, criadoEm: Math.floor(Date.now() / 1000) });
    fechar(conexoes);
    if (!ok) process.exitCode = 1;
  } finally {
    await assinante.descartar();
  }
}

async function principal() {
  const ctx = contextoComum(process.argv.slice(2));
  const { args, cfg } = ctx;
  if (args.tem('apagar')) return apagar(ctx);
  const plano = carregarWiki(cfg, { somente: args.valor('somente'), prefixo: args.valor('prefixo'), somenteAlterados: args.tem('somente-alterados') });
  if (plano.itens.length === 0) throw new Error('Nenhum evento encontrado com esse filtro.');
  for (const e of plano.erros) console.error(`ERRO ${e}`);
  console.log(`${plano.itens.length} eventos selecionados (${plano.total} na pasta), ${plano.erros.length} erros.`);
  console.log(`Hierarquia (parent): ${plano.hierarquia.paginas} páginas, ${plano.hierarquia.raizes} raízes, profundidade máxima ${plano.hierarquia.profundidade}.`);
  if (plano.erros.length > 0) process.exit(1);
  if (!args.tem('publicar')) return console.log('Validação concluída. Nada foi assinado nem enviado (use --publicar para publicar).');

  const assinante = await escolherAssinante(args, cfg.perfil.pubkey);
  try {
    console.log(`\nEventos: ${plano.itens.length} (kind 30818, identificador @${cfg.perfil.handle})`);
    console.log(`Relays: ${ctx.relays.join(', ')}`);
    if (!['', 's', 'sim'].includes((await perguntar('Publicar [S/n]? ')).toLowerCase())) return console.log('Cancelado. Nada foi enviado.');
    const conexoes = await conectarComAviso(ctx.relays);
    const agora = Math.floor(Date.now() / 1000);
    const r = await publicarWiki({ cfg, assinante, conexoes, itens: plano.itens, criadosEm: sequenciaDeTempos(plano.itens.length, agora), pausaMs: ctx.pausaMs, retomar: args.tem('retomar') });
    fechar(conexoes);
    console.log(`\nConcluído: ${r.ok} publicados${r.falhou ? `, falhou em ${r.falhou}. Para continuar de onde parou: --retomar` : '.'}`);
    if (r.falhou) process.exitCode = 1;
  } finally {
    await assinante.descartar();
  }
}

principal().catch(falhar);
