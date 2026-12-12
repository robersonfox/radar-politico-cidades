import test from 'node:test';
import assert from 'node:assert/strict';
import { PassThrough } from 'node:stream';
import { WebSocketServer } from 'ws';
import WebSocket from 'ws';
import { generateSecretKey, getPublicKey, finalizeEvent, verifyEvent } from 'nostr-tools/pure';
import { matchFilters } from 'nostr-tools/filter';
import { encrypt, decrypt, getConversationKey } from 'nostr-tools/nip44';
import { conectarBunker, conectarNostrConnect, escolherAssinante, mascarar, nomeDoAssinador } from '../lib/assinador.mjs';
import { lerArgumentos } from '../lib/args.mjs';
import { invalidarCache } from '../lib/nip98.mjs';
import { publicarArtigos, publicarPerfil, publicarWiki } from '../lib/etapas.mjs';
import { carregarArtigos, carregarWiki } from '../lib/conteudo.mjs';
import { chaveDeTeste, projetoDeTeste } from './ajuda.mjs';

function relayDeMensagens() {
  const servidor = new WebSocketServer({ host: '127.0.0.1', port: 0 });
  const assinaturas = new Set();
  servidor.on('connection', (socket) => {
    socket.on('message', (dados) => {
      const m = JSON.parse(dados.toString());
      if (m[0] === 'REQ') assinaturas.add({ socket, id: m[1], filtros: m.slice(2) });
      else if (m[0] === 'CLOSE') {
        for (const a of assinaturas) if (a.socket === socket && a.id === m[1]) assinaturas.delete(a);
      } else if (m[0] === 'EVENT') {
        socket.send(JSON.stringify(['OK', m[1].id, true, '']));
        for (const a of assinaturas) if (matchFilters(a.filtros, m[1])) a.socket.send(JSON.stringify(['EVENT', a.id, m[1]]));
      }
    });
    socket.on('close', () => { for (const a of assinaturas) if (a.socket === socket) assinaturas.delete(a); });
  });
  return new Promise((resolver) => servidor.on('listening', () => resolver({ servidor, url: `ws://127.0.0.1:${servidor.address().port}` })));
}

function signerFalso({ relay, usuario, segredo, comportamento = 'aprovar', pubkeyDevolvida, atrasoMs = 15 }) {
  const chave = generateSecretKey();
  const pubkey = getPublicKey(chave);
  const registro = { pedidos: [], simultaneos: 0, maxSimultaneos: 0, conectou: false };
  const socket = new WebSocket(relay);
  const pronto = new Promise((resolver) => socket.once('open', () => {
    socket.send(JSON.stringify(['REQ', 's', { kinds: [24133], '#p': [pubkey] }]));
    resolver();
  }));
  const responder = (clientePubkey, corpo) => {
    const conv = getConversationKey(chave, clientePubkey);
    const evento = finalizeEvent({ kind: 24133, created_at: Math.floor(Date.now() / 1000), tags: [['p', clientePubkey]], content: encrypt(JSON.stringify(corpo), conv) }, chave);
    socket.send(JSON.stringify(['EVENT', evento]));
  };
  socket.on('message', async (dados) => {
    const m = JSON.parse(dados.toString());
    if (m[0] !== 'EVENT') return;
    const req = JSON.parse(decrypt(m[2].content, getConversationKey(chave, m[2].pubkey)));
    registro.pedidos.push(req.method);
    registro.simultaneos += 1;
    registro.maxSimultaneos = Math.max(registro.maxSimultaneos, registro.simultaneos);
    await new Promise((r) => setTimeout(r, atrasoMs));
    registro.simultaneos -= 1;
    const cliente = m[2].pubkey;
    if (req.method === 'connect') {
      registro.conectou = req.params[1] === segredo;
      return responder(cliente, { id: req.id, result: registro.conectou ? 'ack' : undefined, error: registro.conectou ? undefined : 'segredo inválido' });
    }
    if (req.method === 'get_public_key') return responder(cliente, { id: req.id, result: pubkeyDevolvida ?? usuario.pubkey });
    if (req.method === 'sign_event') {
      if (comportamento === 'silencio') return;
      if (comportamento === 'recusar') return responder(cliente, { id: req.id, error: 'recusado pelo usuário' });
      return responder(cliente, { id: req.id, result: JSON.stringify(finalizeEvent(JSON.parse(req.params[0]), usuario.chave)) });
    }
    responder(cliente, { id: req.id, error: 'método desconhecido' });
  });
  return { pubkey, registro, pronto, fechar: () => socket.close() };
}

async function cenario(opcoes = {}) {
  const relay = await relayDeMensagens();
  const usuario = chaveDeTeste();
  const segredo = 'segredo-de-conexao-123456';
  const signer = signerFalso({ relay: relay.url, usuario, segredo, ...opcoes });
  await signer.pronto;
  const uri = `bunker://${signer.pubkey}?relay=${encodeURIComponent(relay.url)}&secret=${segredo}`;
  const encerrar = () => { signer.fechar(); relay.servidor.close(); };
  return { relay, usuario, segredo, signer, uri, encerrar };
}

function capturarSaida() {
  const linhas = [];
  const originais = { log: console.log, error: console.error, warn: console.warn };
  for (const k of Object.keys(originais)) console[k] = (...a) => linhas.push(a.join(' '));
  return { linhas, restaurar: () => Object.assign(console, originais) };
}

test('bunker: conecta, confere a pubkey do signer e assina com a conta do config', async () => {
  const c = await cenario();
  const saida = capturarSaida();
  let assinante;
  try {
    assinante = await conectarBunker({ uri: c.uri, pubkeyEsperada: c.usuario.pubkey, tempoS: 5 });
    const e = await assinante.assinar({ kind: 1, created_at: 100, tags: [['t', 'x']], content: 'olá' });
    assert.equal(e.pubkey, c.usuario.pubkey);
    assert.equal(verifyEvent(e), true);
    assert.equal(c.signer.registro.conectou, true);
    assert.deepEqual(c.signer.registro.pedidos, ['connect', 'get_public_key', 'sign_event']);
  } finally {
    saida.restaurar();
    await assinante?.descartar();
    c.encerrar();
  }
});

test('bunker: pubkey devolvida pelo signer diferente do config aborta sem assinar', async () => {
  const outra = chaveDeTeste();
  const c = await cenario({ pubkeyDevolvida: chaveDeTeste().pubkey });
  try {
    await assert.rejects(() => conectarBunker({ uri: c.uri, pubkeyEsperada: outra.pubkey, tempoS: 5 }), /outra conta/);
    assert.equal(c.signer.registro.pedidos.includes('sign_event'), false);
  } finally {
    c.encerrar();
  }
});

test('bunker: recusa do signer vira mensagem clara e não vaza a URI nem o segredo', async () => {
  const c = await cenario({ comportamento: 'recusar' });
  const saida = capturarSaida();
  let assinante;
  try {
    assinante = await conectarBunker({ uri: c.uri, pubkeyEsperada: c.usuario.pubkey, tempoS: 5 });
    await assert.rejects(() => assinante.assinar({ kind: 1, created_at: 1, tags: [], content: 'x' }), (e) => /recusou ou falhou/.test(e.message) && !e.message.includes(c.segredo) && !e.message.includes(c.uri));
  } finally {
    saida.restaurar();
    await assinante?.descartar();
    c.encerrar();
  }
  assert.ok(!saida.linhas.join('\n').includes(c.segredo));
});

test('bunker: signer que não responde estoura o tempo com mensagem clara', async () => {
  const c = await cenario({ comportamento: 'silencio' });
  const saida = capturarSaida();
  let assinante;
  try {
    assinante = await conectarBunker({ uri: c.uri, pubkeyEsperada: c.usuario.pubkey, tempoS: 0.3 });
    await assert.rejects(() => assinante.assinar({ kind: 1, created_at: 1, tags: [], content: 'x' }), /não respondeu em 0\.3 s/);
  } finally {
    saida.restaurar();
    await assinante?.descartar();
    c.encerrar();
  }
});

test('bunker: relay do signer fora do ar dá erro claro sem expor o segredo', async () => {
  const usuario = chaveDeTeste();
  const segredo = 'segredo-fora-do-ar-999';
  const uri = `bunker://${getPublicKey(generateSecretKey())}?relay=${encodeURIComponent('ws://127.0.0.1:1')}&secret=${segredo}`;
  await assert.rejects(() => conectarBunker({ uri, pubkeyEsperada: usuario.pubkey, tempoS: 3 }), (e) => /relay do assinador|recusou ou falhou/.test(e.message) && !e.message.includes(segredo));
});

test('bunker: URI inválida ou com relay inseguro é recusada sem repetir o texto', async () => {
  const segredo = 'segredo-xyz-777';
  await assert.rejects(() => conectarBunker({ uri: `lixo?secret=${segredo}`, pubkeyEsperada: '0'.repeat(64) }), (e) => /URI inválida/.test(e.message) && !e.message.includes(segredo));
  await assert.rejects(() => conectarBunker({ uri: `bunker://${'a'.repeat(64)}?relay=ws://relay.exemplo.invalid&secret=${segredo}`, pubkeyEsperada: '0'.repeat(64) }), (e) => /wss:\/\//.test(e.message) && !e.message.includes(segredo));
});

test('publica perfil, artigos e wiki em série pelo bunker e a invalidação de cache também passa pelo signer', async () => {
  const c = await cenario();
  const { cfg } = projetoDeTeste({ wikis: [{ d: 'a' }, { d: 'b' }], artigos: [{ d: 'um-artigo', title: 'Um artigo' }] });
  const cfgDono = { ...cfg, perfil: { ...cfg.perfil, pubkey: c.usuario.pubkey } };
  const recebidos = [];
  const relayEscrita = new WebSocketServer({ host: '127.0.0.1', port: 0 });
  relayEscrita.on('connection', (s) => s.on('message', (d) => { const m = JSON.parse(d.toString()); if (m[0] === 'EVENT') { recebidos.push(m[1]); s.send(JSON.stringify(['OK', m[1].id, true, ''])); } }));
  await new Promise((r) => relayEscrita.on('listening', r));
  const { conectar, fechar } = await import('../lib/relays.mjs');
  const conexoes = await conectar([`ws://127.0.0.1:${relayEscrita.address().port}`]);
  const saida = capturarSaida();
  let assinante;
  try {
    assinante = await conectarBunker({ uri: c.uri, pubkeyEsperada: c.usuario.pubkey, tempoS: 5, total: 5 });
    const wiki = carregarWiki(cfgDono);
    const artigos = carregarArtigos(cfgDono);
    assert.equal(await publicarPerfil({ cfg: cfgDono, assinante, conexoes, perfilRemoto: undefined, criadoEm: 100 }), true);
    assert.equal((await publicarArtigos({ cfg: cfgDono, assinante, conexoes, itens: artigos.itens, criadosEm: [101], agora: 101, pausaMs: 0 })).ok, 1);
    assert.equal((await publicarWiki({ cfg: cfgDono, assinante, conexoes, itens: wiki.itens, criadosEm: [102, 103], pausaMs: 0, retomar: false })).ok, 2);
    const http = async (url, opcoes) => {
      const evento = JSON.parse(Buffer.from(opcoes.headers.Authorization.slice(6), 'base64').toString('utf8'));
      assert.equal(evento.kind, 27235);
      assert.equal(evento.pubkey, c.usuario.pubkey);
      return { status: 200, headers: new Headers() };
    };
    assert.equal(await invalidarCache({ assinar: assinante.assinar, baseUrl: 'https://thehakon.exemplo.invalid', http }), 200);
  } finally {
    saida.restaurar();
    fechar(conexoes);
    await assinante?.descartar();
    relayEscrita.close();
    c.encerrar();
  }
  assert.deepEqual(recebidos.map((e) => e.kind), [0, 30023, 30818, 30818]);
  assert.deepEqual(recebidos.map((e) => e.created_at), [100, 101, 102, 103]);
  assert.ok(recebidos.every((e) => verifyEvent(e) && e.pubkey === c.usuario.pubkey));
  assert.equal(c.signer.registro.maxSimultaneos, 1);
  assert.equal(c.signer.registro.pedidos.filter((p) => p === 'sign_event').length, 5);
  const texto = saida.linhas.join('\n');
  assert.match(texto, /assinatura 5 de até 5 \(kind 27235\)/);
  assert.ok(!texto.includes(c.segredo) && !texto.includes(c.uri));
});

test('assinatura simultânea pedida ao assinador remoto é enfileirada em série', async () => {
  const c = await cenario({ atrasoMs: 40 });
  const saida = capturarSaida();
  let assinante;
  try {
    assinante = await conectarBunker({ uri: c.uri, pubkeyEsperada: c.usuario.pubkey, tempoS: 5 });
    const modelos = [1, 2, 3].map((n) => ({ kind: 1, created_at: n, tags: [], content: `e${n}` }));
    const assinados = await Promise.all(modelos.map((m) => assinante.assinar(m)));
    assert.deepEqual(assinados.map((e) => e.created_at), [1, 2, 3]);
    assert.equal(c.signer.registro.maxSimultaneos, 1);
  } finally {
    saida.restaurar();
    await assinante?.descartar();
    c.encerrar();
  }
});

test('nostrconnect: imprime a URI sem chave privada, pede só sign_event dos kinds usados e conecta após a aprovação', async () => {
  const relay = await relayDeMensagens();
  const usuario = chaveDeTeste();
  const saida = capturarSaida();
  let assinante;
  let signerSocket;
  try {
    const conectando = conectarNostrConnect({ relays: [relay.url], pubkeyEsperada: usuario.pubkey, tempoS: 5, esperaMs: 5000 });
    await new Promise((r) => setTimeout(r, 100));
    const uri = saida.linhas.join('\n').match(/nostrconnect:\/\/\S+/)[0];
    const url = new URL(uri);
    assert.equal(url.searchParams.get('perms'), 'sign_event:0,sign_event:30023,sign_event:30818,sign_event:27235');
    const segredo = url.searchParams.get('secret');
    const clientePubkey = url.hostname;
    const chaveSigner = generateSecretKey();
    signerSocket = new WebSocket(relay.url);
    await new Promise((r) => signerSocket.once('open', r));
    const conv = getConversationKey(chaveSigner, clientePubkey);
    signerSocket.on('message', (d) => {
      const m = JSON.parse(d.toString());
      if (m[0] !== 'EVENT') return;
      const req = JSON.parse(decrypt(m[2].content, conv));
      const resposta = (corpo) => signerSocket.send(JSON.stringify(['EVENT', finalizeEvent({ kind: 24133, created_at: Math.floor(Date.now() / 1000), tags: [['p', clientePubkey]], content: encrypt(JSON.stringify({ id: req.id, ...corpo }), conv) }, chaveSigner)]));
      if (req.method === 'get_public_key') resposta({ result: usuario.pubkey });
      if (req.method === 'sign_event') resposta({ result: JSON.stringify(finalizeEvent(JSON.parse(req.params[0]), usuario.chave)) });
    });
    signerSocket.send(JSON.stringify(['REQ', 's', { kinds: [24133], '#p': [getPublicKey(chaveSigner)] }]));
    signerSocket.send(JSON.stringify(['EVENT', finalizeEvent({ kind: 24133, created_at: Math.floor(Date.now() / 1000), tags: [['p', clientePubkey]], content: encrypt(JSON.stringify({ id: 'x', result: segredo }), conv) }, chaveSigner)]));
    assinante = await conectando;
    const e = await assinante.assinar({ kind: 0, created_at: 5, tags: [], content: '{}' });
    assert.equal(e.pubkey, usuario.pubkey);
  } finally {
    saida.restaurar();
    await assinante?.descartar();
    signerSocket?.close();
    relay.servidor.close();
  }
});

test('nostrconnect: sem aprovação dentro do prazo falha com mensagem clara e sem o segredo', async () => {
  const relay = await relayDeMensagens();
  const saida = capturarSaida();
  try {
    await assert.rejects(() => conectarNostrConnect({ relays: [relay.url], pubkeyEsperada: '0'.repeat(64), tempoS: 1, esperaMs: 300 }), (e) => {
      const segredo = new URL(saida.linhas.join('\n').match(/nostrconnect:\/\/\S+/)[0]).searchParams.get('secret');
      return /aprovação da conexão não chegou/.test(e.message) && !e.message.includes(segredo);
    });
  } finally {
    saida.restaurar();
    relay.servidor.close();
  }
});

test('escolherAssinante: nome inválido, sem TTY e sem relay do signer recusam antes de qualquer conexão', async () => {
  const semTty = { isTTY: false };
  await assert.rejects(() => escolherAssinante(lerArgumentos(['--assinador', 'x']), '0'.repeat(64)), /--assinador inválido/);
  await assert.rejects(() => escolherAssinante(lerArgumentos(['--assinador', 'bunker']), '0'.repeat(64), { entrada: semTty, saida: semTty }), /terminal interativo/);
  await assert.rejects(() => escolherAssinante(lerArgumentos(['--assinador', 'nostrconnect']), '0'.repeat(64), { entrada: semTty, saida: semTty }), /terminal interativo/);
  const tty = new PassThrough();
  tty.isTTY = true;
  tty.setRawMode = () => {};
  await assert.rejects(() => escolherAssinante(lerArgumentos(['--assinador', 'nostrconnect']), '0'.repeat(64), { entrada: tty, saida: tty }), /relay wss/);
  assert.equal(nomeDoAssinador(lerArgumentos([])), 'local');
});

test('escolherAssinante bunker: a URI digitada no TTY não é exibida de volta', async () => {
  const c = await cenario();
  const entrada = new PassThrough();
  entrada.isTTY = true;
  entrada.setRawMode = () => {};
  const saida = new PassThrough();
  saida.isTTY = true;
  const exibido = [];
  saida.on('data', (d) => exibido.push(d.toString()));
  const saidaConsole = capturarSaida();
  let assinante;
  try {
    const escolhendo = escolherAssinante(lerArgumentos(['--assinador', 'bunker']), c.usuario.pubkey, { entrada, saida });
    await new Promise((r) => setTimeout(r, 50));
    entrada.write(`${c.uri}\n`);
    assinante = await escolhendo;
    assert.equal(assinante.pubkey, c.usuario.pubkey);
  } finally {
    saidaConsole.restaurar();
    await assinante?.descartar();
    c.encerrar();
  }
  assert.ok(!exibido.join('').includes(c.segredo));
  assert.ok(!saidaConsole.linhas.join('\n').includes(c.segredo));
});

test('mascarar remove URIs e segredos do texto', () => {
  const texto = mascarar('falhou bunker://abc?relay=wss://r&secret=SEGREDO e secret=OUTRO e valor-solto', ['valor-solto']);
  assert.ok(!/SEGREDO|OUTRO|valor-solto|abc\?relay/.test(texto));
});
