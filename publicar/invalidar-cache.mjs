#!/usr/bin/env node
// node publicar/invalidar-cache.mjs [--publicar] [--config caminho]
// POST assinado (NIP-98) em <base_url>/api/cache/invalidate. Sem --publicar só mostra o destino.
import { pedirAssinante } from './lib/chave.mjs';
import { invalidarCache } from './lib/nip98.mjs';
import { contextoComum, falhar } from './lib/etapas.mjs';

async function principal() {
  const { args, cfg } = contextoComum(process.argv.slice(2));
  console.log(`Destino: ${cfg.baseUrl}/api/cache/invalidate`);
  if (!args.tem('publicar')) return console.log('Validação concluída. Nada foi assinado nem enviado (use --publicar para invalidar).');
  const assinante = await pedirAssinante(cfg.perfil.pubkey);
  try {
    const status = await invalidarCache({ assinar: assinante.assinar, baseUrl: cfg.baseUrl, esperar: (ms) => { console.log(`Limite de 10 por minuto atingido; aguardando ${Math.round(ms / 1000)} s para tentar de novo.`); return new Promise((r) => setTimeout(r, ms)); } });
    console.log(`Status: ${status}`);
    if (status !== 200) process.exitCode = 1;
  } finally {
    assinante.descartar();
  }
}

principal().catch(falhar);
