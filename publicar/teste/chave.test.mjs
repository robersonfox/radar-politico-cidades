import test from 'node:test';
import assert from 'node:assert/strict';
import { nsecEncode } from 'nostr-tools/nip19';
import { criarAssinante, exigirTerminal, interpretarChave, pedirAssinante } from '../lib/chave.mjs';
import { chaveDeTeste } from './ajuda.mjs';

test('recusa sem TTY', () => {
  assert.throws(() => exigirTerminal({ isTTY: false }, { isTTY: true }), /terminal interativo/);
  assert.throws(() => exigirTerminal({ isTTY: true }, { isTTY: false }), /terminal interativo/);
  assert.doesNotThrow(() => exigirTerminal({ isTTY: true }, { isTTY: true }));
});

test('pedirAssinante recusa entrada sem TTY antes de ler qualquer coisa', async () => {
  await assert.rejects(() => pedirAssinante('0'.repeat(64), { entrada: { isTTY: false }, saida: { isTTY: false } }), /terminal interativo/);
});

test('interpreta nsec e hexadecimal; rejeita npub e lixo sem vazar o texto', () => {
  const { chave } = chaveDeTeste();
  assert.deepEqual(interpretarChave(nsecEncode(chave)), chave);
  assert.deepEqual(interpretarChave(Buffer.from(chave).toString('hex')), chave);
  assert.throws(() => interpretarChave('npub1abc'), /chave pública/);
  const segredo = 'segredo-que-nao-pode-aparecer';
  assert.throws(() => interpretarChave(segredo), (e) => !e.message.includes(segredo));
});

test('aborta e zera a chave quando a pubkey difere do config', () => {
  const dono = chaveDeTeste();
  const outra = chaveDeTeste();
  assert.throws(() => criarAssinante(outra.chave, dono.pubkey), /outra conta/);
  assert.ok(outra.chave.every((b) => b === 0));
});

test('assinante assina com a chave certa e descarta depois do uso', () => {
  const { chave, pubkey } = chaveDeTeste();
  const assinante = criarAssinante(chave, pubkey);
  const e = assinante.assinar({ kind: 1, created_at: 1, tags: [], content: 'x' });
  assert.equal(e.pubkey, pubkey);
  assinante.descartar();
  assert.ok(chave.every((b) => b === 0));
  assert.throws(() => assinante.assinar({ kind: 1, created_at: 1, tags: [], content: 'x' }), /descartada/);
});
