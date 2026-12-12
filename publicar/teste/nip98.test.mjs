import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { verifyEvent } from 'nostr-tools/pure';
import { cabecalhoNip98, invalidarCache } from '../lib/nip98.mjs';
import { chaveDeTeste } from './ajuda.mjs';

const decodificar = (cabecalho) => JSON.parse(Buffer.from(cabecalho.slice('Nostr '.length), 'base64').toString('utf8'));

test('NIP-98: assinatura válida e tags u, method e payload', async () => {
  const { assinar, pubkey } = chaveDeTeste();
  const corpo = Buffer.from('{}');
  const cabecalho = await cabecalhoNip98({ assinar, url: 'https://thehakon.exemplo.invalid/api/cache/invalidate', metodo: 'POST', corpo, agora: 1700000000 });
  assert.ok(cabecalho.startsWith('Nostr '));
  const e = decodificar(cabecalho);
  assert.equal(e.kind, 27235);
  assert.equal(e.pubkey, pubkey);
  assert.equal(e.created_at, 1700000000);
  assert.equal(verifyEvent(e), true);
  assert.deepEqual(e.tags, [
    ['u', 'https://thehakon.exemplo.invalid/api/cache/invalidate'],
    ['method', 'POST'],
    ['payload', createHash('sha256').update('{}').digest('hex')],
  ]);
});

test('invalidarCache envia POST com corpo {} e devolve só o status', async () => {
  const { assinar } = chaveDeTeste();
  const chamadas = [];
  const http = async (url, opcoes) => { chamadas.push({ url, opcoes }); return { status: 200, headers: new Headers() }; };
  assert.equal(await invalidarCache({ assinar, baseUrl: 'https://thehakon.exemplo.invalid', http }), 200);
  assert.equal(chamadas[0].url, 'https://thehakon.exemplo.invalid/api/cache/invalidate');
  assert.equal(chamadas[0].opcoes.method, 'POST');
  assert.equal(chamadas[0].opcoes.body.toString(), '{}');
});

test('invalidarCache trata 429 esperando o retry-after e tentando de novo', async () => {
  const { assinar } = chaveDeTeste();
  const respostas = [{ status: 429, headers: new Headers({ 'retry-after': '60' }) }, { status: 200, headers: new Headers() }];
  const esperas = [];
  const status = await invalidarCache({ assinar, baseUrl: 'https://thehakon.exemplo.invalid', http: async () => respostas.shift(), esperar: async (ms) => esperas.push(ms) });
  assert.equal(status, 200);
  assert.deepEqual(esperas, [61000]);
});
