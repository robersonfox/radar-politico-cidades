import test from 'node:test';
import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { carregarArtigos, carregarWiki, validarHierarquia } from '../lib/conteudo.mjs';
import { projetoDeTeste } from './ajuda.mjs';

test('wiki: ordena filhos antes dos pais e valida a hierarquia', () => {
  const { cfg } = projetoDeTeste({ wikis: [{ d: 'raiz' }, { d: 'filha', parent: 'raiz' }, { d: 'neta', parent: 'filha' }] });
  const plano = carregarWiki(cfg);
  assert.deepEqual(plano.erros, []);
  assert.deepEqual(plano.itens.map((i) => i.d), ['neta', 'filha', 'raiz']);
  assert.equal(plano.hierarquia.profundidade, 2);
});

test('wiki: filtros somente e prefixo', () => {
  const { cfg } = projetoDeTeste({ wikis: [{ d: 'vereador-a' }, { d: 'vereador-b' }, { d: 'bairros' }] });
  assert.deepEqual(carregarWiki(cfg, { somente: 'bairros' }).itens.map((i) => i.d), ['bairros']);
  assert.equal(carregarWiki(cfg, { prefixo: 'vereador-' }).itens.length, 2);
});

test('wiki: pai inexistente e ciclo são erros', () => {
  const { erros } = validarHierarquia([
    { tags: [['d', 'a'], ['parent', 'zzz']] },
    { tags: [['d', 'b'], ['parent', 'c']] },
    { tags: [['d', 'c'], ['parent', 'b']] },
  ]);
  assert.ok(erros.some((e) => /pai inexistente/.test(e)));
  assert.ok(erros.some((e) => /ciclo/.test(e)));
});

test('wiki: evento com id ou sem resumo é recusado', () => {
  const { cfg } = projetoDeTeste({ wikis: [{ d: 'raiz' }] });
  writeFileSync(`${cfg.pastaWiki}/ruim.json`, JSON.stringify({ id: 'x', kind: 30818, tags: [['d', 'ruim'], ['title', 'Ruim']], content: 'x' }));
  const plano = carregarWiki(cfg);
  assert.match(plano.erros.join('\n'), /sem tag summary/);
  assert.match(plano.erros.join('\n'), /traz id/);
});

test('--somente-alterados sem alterados.txt orienta rodar comparar', () => {
  const { cfg } = projetoDeTeste({ wikis: [{ d: 'raiz' }] });
  assert.throws(() => carregarWiki(cfg, { somenteAlterados: true }), /comparar/);
});

test('artigos: carrega os válidos e relata título/d divergentes', () => {
  const { cfg } = projetoDeTeste({ artigos: [{ d: 'gastos', title: 'Gastos' }, { d: 'errado', title: 'Outro título' }] });
  const r = carregarArtigos(cfg);
  assert.deepEqual(r.itens.map((i) => i.d), ['gastos']);
  assert.match(r.erros.join(), /errado: .*diferente do slug/);
  assert.match(carregarArtigos(cfg, { somente: 'nao-existe' }).erros.join(), /não encontrado/);
});
