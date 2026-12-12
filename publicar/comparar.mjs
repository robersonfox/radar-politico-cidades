#!/usr/bin/env node
// node publicar/comparar.mjs [--relay wss://...] [--config caminho]
// Só lê dos relays. Grava saida/alterados.txt (diferentes e faltantes) para: node publicar/wiki.mjs --publicar --somente-alterados
import { writeFileSync } from 'node:fs';
import { carregarWiki } from './lib/conteudo.mjs';
import { KIND_WIKI } from './lib/eventos.mjs';
import { compararWiki, contextoComum, falhar, lerDoRelay, resumoDaComparacao } from './lib/etapas.mjs';

async function principal() {
  const { cfg, relaysLeitura } = contextoComum(process.argv.slice(2));
  const plano = carregarWiki(cfg);
  if (plano.erros.length > 0) {
    plano.erros.forEach((e) => console.error(`ERRO ${e}`));
    throw new Error('Corrija os erros de validação antes de comparar.');
  }
  const remotos = await lerDoRelay(cfg, relaysLeitura, [KIND_WIKI]);
  if (remotos.length === 0) throw new Error('Os relays devolveram 0 wikis. Não dá para comparar com segurança; nada foi gravado. Na primeira publicação use: node publicar/wiki.mjs --publicar');
  const r = compararWiki(cfg, plano.itens, remotos);
  console.log(`Relays: ${relaysLeitura.join(', ')}`);
  console.log(resumoDaComparacao('wiki', r));
  const lista = [...r.diferentes, ...r.faltam].sort();
  writeFileSync(cfg.arquivoAlterados, lista.join('\n') + (lista.length ? '\n' : ''));
  console.log(`Gravado ${cfg.arquivoAlterados} (${lista.length} páginas).`);
}

principal().catch(falhar);
