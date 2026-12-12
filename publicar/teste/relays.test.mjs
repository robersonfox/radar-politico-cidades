import test from 'node:test';
import assert from 'node:assert/strict';
import { WebSocketServer } from 'ws';
import { verifyEvent } from 'nostr-tools/pure';
import { conectar, consultar, fechar, publicarEvento } from '../lib/relays.mjs';
import { publicarArtigos, publicarPerfil, publicarWiki } from '../lib/etapas.mjs';
import { KIND_WIKI } from '../lib/eventos.mjs';
import { carregarArtigos, carregarWiki } from '../lib/conteudo.mjs';
import { chaveDeTeste, projetoDeTeste } from './ajuda.mjs';

function relayLocal({ rejeitar = false } = {}) {
  const recebidos = [];
  const servidor = new WebSocketServer({ host: '127.0.0.1', port: 0 });
  servidor.on('connection', (socket) => {
    socket.on('message', (dados) => {
      const m = JSON.parse(dados.toString());
      if (m[0] === 'EVENT') {
        recebidos.push(m[1]);
        socket.send(JSON.stringify(['OK', m[1].id, !rejeitar, rejeitar ? 'blocked: teste' : '']));
      } else if (m[0] === 'REQ') {
        for (const e of recebidos) socket.send(JSON.stringify(['EVENT', m[1], e]));
        socket.send(JSON.stringify(['EOSE', m[1]]));
      }
    });
  });
  return new Promise((resolver) => servidor.on('listening', () => resolver({ servidor, recebidos, url: `ws://127.0.0.1:${servidor.address().port}` })));
}

test('publica, conta aceites por relay e consulta de volta', async () => {
  const bom = await relayLocal();
  const ruim = await relayLocal({ rejeitar: true });
  const { assinar } = chaveDeTeste();
  const conexoes = await conectar([bom.url, ruim.url]);
  const evento = assinar({ kind: 1, created_at: 10, tags: [], content: 'teste' });
  const r = await publicarEvento(conexoes, evento);
  assert.equal(r.aceites, 1);
  assert.equal(r.total, 2);
  assert.match(r.resultados.find((x) => x.url === ruim.url).motivo, /blocked/);
  const lido = await consultar(bom.url, [{ kinds: [1] }]);
  assert.equal(lido.respondeu, true);
  assert.equal(lido.eventos.length, 1);
  fechar(conexoes);
  bom.servidor.close();
  ruim.servidor.close();
});

test('relay inacessível é reportado sem derrubar a conexão dos demais', async () => {
  const bom = await relayLocal();
  const falhas = [];
  const conexoes = await conectar(['ws://127.0.0.1:1', bom.url], { aoFalhar: (url) => falhas.push(url) });
  assert.equal(conexoes.length, 1);
  assert.deepEqual(falhas, ['ws://127.0.0.1:1']);
  fechar(conexoes);
  bom.servidor.close();
});

test('fluxo completo contra relay local: perfil, artigos e wiki saem assinados, com created_at distintos e crescentes', async () => {
  const relay = await relayLocal();
  const { raiz, cfg } = projetoDeTeste({ wikis: [{ d: 'raiz' }, { d: 'filha', parent: 'raiz' }], artigos: [{ d: 'gastos', title: 'Gastos' }, { d: 'obras', title: 'Obras' }] });
  void raiz;
  const dono = chaveDeTeste();
  const assinante = { pubkey: dono.pubkey, assinar: dono.assinar };
  const cfgDono = { ...cfg, perfil: { ...cfg.perfil, pubkey: dono.pubkey } };
  const conexoes = await conectar([relay.url]);
  const wiki = carregarWiki(cfgDono);
  const artigos = carregarArtigos(cfgDono);
  assert.deepEqual([...wiki.erros, ...artigos.erros], []);
  const silencio = console.log;
  console.log = () => {};
  try {
    assert.equal(await publicarPerfil({ cfg: cfgDono, assinante, conexoes, perfilRemoto: undefined, criadoEm: 100 }), true);
    assert.equal((await publicarArtigos({ cfg: cfgDono, assinante, conexoes, itens: artigos.itens, criadosEm: [101, 102], agora: 102, pausaMs: 0 })).ok, 2);
    assert.equal((await publicarWiki({ cfg: cfgDono, assinante, conexoes, itens: wiki.itens, criadosEm: [103, 104], pausaMs: 0, retomar: false })).ok, 2);
  } finally {
    console.log = silencio;
  }
  assert.deepEqual(relay.recebidos.map((e) => e.kind), [0, 30023, 30023, 30818, 30818]);
  assert.deepEqual(relay.recebidos.map((e) => e.created_at), [100, 101, 102, 103, 104]);
  assert.ok(relay.recebidos.every((e) => verifyEvent(e) && e.pubkey === dono.pubkey));
  assert.equal(relay.recebidos.filter((e) => e.kind === KIND_WIKI)[0].tags.find((t) => t[0] === 'd')[1], 'filha');
  fechar(conexoes);
  relay.servidor.close();
});
