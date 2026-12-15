import test from 'node:test';
import assert from 'node:assert/strict';
import { carregarConfig, validarConfig } from '../lib/config.mjs';
import { chaveDeTeste, configBruta } from './ajuda.mjs';
import { RELAYS_PADRAO } from '../lib/relays-padrao.mjs';

const { pubkey } = chaveDeTeste();

test('config válida usa os padrões do The Hakon', () => {
  const bruta = configBruta(pubkey);
  delete bruta.thehakon;
  const cfg = validarConfig(bruta);
  assert.equal(cfg.baseUrl, 'https://thehakon.com');
  assert.deepEqual(cfg.relaysLeitura, cfg.relays);
});

test('sem relays no config usa a lista padrão', () => {
  const bruta = configBruta(pubkey);
  delete bruta.relays;
  const cfg = validarConfig(bruta);
  assert.deepEqual(cfg.relays, RELAYS_PADRAO);
  assert.deepEqual(cfg.relaysLeitura, RELAYS_PADRAO);
});

test('base_url perde a barra final', () => {
  assert.equal(validarConfig(configBruta(pubkey, { thehakon: { base_url: 'https://thehakon.exemplo.invalid/' } })).baseUrl, 'https://thehakon.exemplo.invalid');
});

test('campos obrigatórios ausentes geram erro claro', () => {
  assert.throws(() => validarConfig({ perfil: { handle: 'Inválido!' }, relays: [] }), (e) => /perfil\.handle/.test(e.message) && /perfil\.pubkey/.test(e.message) && /relays/.test(e.message) && /nome_exibicao/.test(e.message));
});

test('imagem e banner do perfil são opcionais, mas se vierem precisam ser https', () => {
  const bruta = configBruta(pubkey);
  delete bruta.perfil.imagem;
  delete bruta.perfil.banner;
  const { perfil } = validarConfig(bruta);
  assert.equal(perfil.imagem, undefined);
  assert.equal(perfil.banner, undefined);
  assert.throws(() => validarConfig(configBruta(pubkey, { perfil: { ...bruta.perfil, imagem: 'http://x.invalid/a.png' } })), /perfil\.imagem/);
});

test('pubkey precisa ter 64 caracteres hexadecimais', () => {
  assert.throws(() => validarConfig(configBruta('abc')), /perfil\.pubkey/);
});

test('relay precisa ser wss', () => {
  assert.throws(() => validarConfig(configBruta(pubkey, { relays: ['https://x.invalid'] })), /relays/);
});

test('arquivo inexistente orienta o usuário', () => {
  assert.throws(() => carregarConfig('/caminho/que/nao/existe.json'), /não encontrado/);
});
