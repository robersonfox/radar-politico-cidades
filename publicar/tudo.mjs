#!/usr/bin/env node
// node publicar/tudo.mjs [--publicar] [--a-partir-de perfil|artigos|wiki|cache|conferir] [--retomar] [--pausa 400] [--relay wss://...] [--config caminho]
//   [--assinador local|bunker|nostrconnect] [--relay-signer wss://...] [--tempo-assinatura 120]
// Sequência: perfil, artigos, wiki, invalidação de cache, conferência. A chave é pedida uma única vez.
// Sem --publicar valida tudo e imprime o plano, sem pedir chave e sem abrir conexão.
import { carregarArtigos, carregarWiki } from './lib/conteudo.mjs';
import { sequenciaDeTempos } from './lib/eventos.mjs';
import { escolherAssinante, nomeDoAssinador } from './lib/assinador.mjs';
import { montarPerfil } from './lib/eventos.mjs';
import { invalidarCache } from './lib/nip98.mjs';
import { fechar } from './lib/relays.mjs';
import { perguntar } from './lib/terminal.mjs';
import { buscarPerfilRemoto, conectarComAviso, conferirTudo, contextoComum, falhar, mostrarDiffDoPerfil, publicarArtigos, publicarPerfil, publicarWiki } from './lib/etapas.mjs';

const ETAPAS = ['perfil', 'artigos', 'wiki', 'cache', 'conferir'];

async function principal() {
  const ctx = contextoComum(process.argv.slice(2));
  const { args, cfg } = ctx;
  const inicio = args.valor('a-partir-de') ?? 'perfil';
  if (!ETAPAS.includes(inicio)) throw new Error(`--a-partir-de inválido (${inicio}). Use: ${ETAPAS.join(', ')}`);
  const roda = (etapa) => ETAPAS.indexOf(etapa) >= ETAPAS.indexOf(inicio);
  const comando = (etapa) => `node publicar/tudo.mjs --publicar --a-partir-de ${etapa}${etapa === 'wiki' ? ' --retomar' : ''}`;

  const wiki = carregarWiki(cfg);
  const artigos = carregarArtigos(cfg);
  for (const e of [...wiki.erros, ...artigos.erros]) console.error(`ERRO ${e}`);
  if (wiki.erros.length + artigos.erros.length > 0) throw new Error('Corrija os erros de validação antes de publicar.');
  if (wiki.itens.length === 0) throw new Error('Nenhuma página de wiki encontrada em saida/wiki/eventos.');

  const quantidades = { perfil: roda('perfil') ? 1 : 0, artigos: roda('artigos') ? artigos.itens.length : 0, wiki: roda('wiki') ? wiki.itens.length : 0 };
  const resumo = [
    `Perfil: @${cfg.perfil.handle} (kind 0): ${quantidades.perfil} evento`,
    `Artigos (kind 30023): ${quantidades.artigos}`,
    `Páginas da wiki (kind 30818): ${quantidades.wiki}`,
    `Relays de escrita: ${ctx.relays.join(', ')}`,
    `Assinador: ${nomeDoAssinador(args)}`,
    `Invalidação de cache: ${cfg.baseUrl}/api/cache/invalidate (${roda('cache') ? 'sim' : 'não'})`,
    `Conferência final: ${roda('conferir') ? 'sim' : 'não'}`,
  ];
  console.log(resumo.join('\n'));
  if (!args.tem('publicar')) return console.log('\nValidação concluída. Nada foi assinado nem enviado (use --publicar para publicar).');

  const assinante = await escolherAssinante(args, cfg.perfil.pubkey, { total: quantidades.perfil + quantidades.artigos + quantidades.wiki + (roda('cache') ? 1 : 0) });
  let etapaAtual = 'perfil';
  try {
    const remoto = quantidades.perfil > 0 ? await buscarPerfilRemoto(cfg, ctx.relaysLeitura) : undefined;
    if (quantidades.perfil > 0) {
      console.log('\nMudanças no perfil:');
      mostrarDiffDoPerfil(montarPerfil(remoto, cfg.perfil, 0).diff);
    }
    console.log(`\n${resumo.join('\n')}`);
    if ((await perguntar('Digite "publicar" para confirmar: ')) !== 'publicar') return console.log('Cancelado. Nada foi enviado.');

    const conexoes = await conectarComAviso(ctx.relays);
    const agora = Math.floor(Date.now() / 1000);
    const total = quantidades.perfil + quantidades.artigos + quantidades.wiki;
    const tempos = sequenciaDeTempos(total, agora);
    const cortar = (de, n) => tempos.slice(de, de + n);
    const falha = (motivo) => {
      fechar(conexoes);
      console.error(`\nInterrompido na etapa "${etapaAtual}": ${motivo}\nPara retomar: ${comando(etapaAtual)}`);
      process.exitCode = 1;
    };

    if (roda('perfil')) {
      etapaAtual = 'perfil';
      if (!(await publicarPerfil({ cfg, assinante, conexoes, perfilRemoto: remoto, criadoEm: tempos[0] }))) return falha('não foi aceito por nenhum relay');
    }
    if (roda('artigos')) {
      etapaAtual = 'artigos';
      const r = await publicarArtigos({ cfg, assinante, conexoes, itens: artigos.itens, criadosEm: cortar(quantidades.perfil, artigos.itens.length), agora, pausaMs: ctx.pausaMs });
      if (r.falhou) return falha(`artigo ${r.falhou} não foi aceito`);
    }
    if (roda('wiki')) {
      etapaAtual = 'wiki';
      const r = await publicarWiki({ cfg, assinante, conexoes, itens: wiki.itens, criadosEm: cortar(quantidades.perfil + quantidades.artigos, wiki.itens.length), pausaMs: ctx.pausaMs, retomar: args.tem('retomar') });
      if (r.falhou) return falha(`página ${r.falhou} não foi aceita`);
    }
    fechar(conexoes);
    if (roda('cache')) {
      etapaAtual = 'cache';
      const status = await invalidarCache({ assinar: assinante.assinar, baseUrl: cfg.baseUrl, esperar: (ms) => { console.log(`Limite de 10 por minuto atingido; aguardando ${Math.round(ms / 1000)} s.`); return new Promise((r) => setTimeout(r, ms)); } });
      console.log(`Invalidação de cache: status ${status}`);
      if (status !== 200) return falha(`o servidor respondeu ${status}`);
    }
  } finally {
    await assinante.descartar();
  }
  if (process.exitCode) return;
  if (roda('conferir')) {
    console.log('\nConferindo o que está publicado:');
    const limpo = await conferirTudo(cfg, ctx.relaysLeitura);
    console.log(limpo ? 'Conferência: tudo publicado e igual ao local.' : 'Conferência: há diferenças (relays podem demorar a replicar; rode node publicar/conferir.mjs em instantes).');
    if (!limpo) process.exitCode = 1;
  }
}

principal().catch(falhar);
