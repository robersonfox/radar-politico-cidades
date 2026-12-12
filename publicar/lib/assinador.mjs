import { randomBytes } from 'node:crypto';
import WebSocket from 'ws';
import { generateSecretKey, getPublicKey } from 'nostr-tools/pure';
import { npubEncode } from 'nostr-tools/nip19';
import { SimplePool, useWebSocketImplementation } from 'nostr-tools/pool';
import { BUNKER_REGEX, BunkerSigner, createNostrConnectURI, parseBunkerInput } from 'nostr-tools/nip46';
import { numeroPositivo } from './args.mjs';
import { exigirTerminal, lerOculto, pedirAssinante } from './chave.mjs';

export const ASSINADORES = ['local', 'bunker', 'nostrconnect'];
export const KINDS_PADRAO = [0, 30023, 30818, 27235];
const TEMPO_ASSINATURA_PADRAO_S = 120;
const ESPERA_APROVACAO_MS = 180000;

export function nomeDoAssinador(args) {
  const nome = args.valor('assinador');
  if (nome === undefined) {
    if (args.tem('assinador')) throw new Error(`Informe o valor de --assinador. Use: ${ASSINADORES.join(', ')}`);
    return 'local';
  }
  if (!ASSINADORES.includes(nome)) throw new Error(`--assinador inválido (${nome}). Use: ${ASSINADORES.join(', ')}`);
  return nome;
}

export function mascarar(texto, segredos = []) {
  let resultado = String(texto).replace(/(bunker|nostrconnect):\/\/\S+/g, '$1://***').replace(/secret=[^&\s"']+/g, 'secret=***');
  for (const segredo of segredos) if (segredo) resultado = resultado.split(segredo).join('***');
  return resultado;
}

function limparEntrada(texto) {
  return texto.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, '').replace(/[^\x21-\x7e]/g, '');
}

function relayAceito(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return false;
  }
  return u.protocol === 'wss:' || (u.protocol === 'ws:' && ['127.0.0.1', 'localhost', '[::1]'].includes(u.hostname));
}

function exigirRelays(relays, origem) {
  if (relays.length === 0 || !relays.every(relayAceito)) throw new Error(`${origem} precisa de ao menos um relay wss:// (ws:// só em localhost).`);
}

function traduzirErro(erro, { segredos, tempoS }) {
  const mensagem = mascarar(erro?.message ?? erro, segredos);
  if (/timeout after/.test(mensagem)) return new Error(`O assinador não respondeu em ${tempoS} s. Confira se o app assinador está aberto e aprove o pedido.`);
  if (/failed to send|subscription to the remote signer was closed|no relay|no relays/.test(mensagem)) return new Error(`Não foi possível falar com o relay do assinador: ${mensagem.slice(0, 200)}`);
  return new Error(`O assinador recusou ou falhou: ${mensagem.slice(0, 200)}`);
}

function novoPool() {
  useWebSocketImplementation(WebSocket);
  return new SimplePool();
}

const avisarAutorizacao = () => console.log('O assinador pediu uma autorização adicional; abra o app assinador e aprove.');

async function finalizarRemoto({ signer, pool, chaveCliente, pubkeyEsperada, conectar, segredos, tempoS, total }) {
  const relays = [...signer.bp.relays];
  const encerrar = async () => {
    await signer.close().catch(() => {});
    try {
      pool.close(relays);
    } catch {}
    chaveCliente.fill(0);
  };
  let pubkey;
  try {
    if (conectar) await signer.connect();
    pubkey = await signer.getPublicKey();
  } catch (erro) {
    await encerrar();
    throw traduzirErro(erro, { segredos, tempoS });
  }
  if (pubkey !== pubkeyEsperada) {
    await encerrar();
    const npub = (hex) => { try { return npubEncode(hex); } catch { return 'inválida'; } };
    throw new Error(`O assinador pertence a outra conta (${npub(pubkey)}). Esperado: ${npub(pubkeyEsperada)}. Nada foi enviado.`);
  }

  let contador = 0;
  let ativo = true;
  let fila = Promise.resolve();
  const assinarEmSerie = async (modelo) => {
    contador += 1;
    console.log(`  assinatura ${contador}${total ? ` de até ${total}` : ''} (kind ${modelo.kind}): aguardando o assinador...`);
    let assinado;
    try {
      assinado = await signer.signEvent(modelo);
    } catch (erro) {
      throw traduzirErro(erro, { segredos, tempoS });
    }
    const igual = assinado.pubkey === pubkey && assinado.kind === modelo.kind && assinado.content === modelo.content
      && assinado.created_at === modelo.created_at && JSON.stringify(assinado.tags) === JSON.stringify(modelo.tags);
    if (!igual) throw new Error('O assinador devolveu um evento diferente do pedido. Nada foi enviado com ele.');
    return assinado;
  };
  return {
    pubkey,
    assinar(modelo) {
      if (!ativo) throw new Error('O assinador já foi encerrado.');
      const execucao = fila.then(() => assinarEmSerie(modelo));
      fila = execucao.catch(() => {});
      return execucao;
    },
    async descartar() {
      if (!ativo) return;
      ativo = false;
      await encerrar();
    },
  };
}

export async function conectarBunker({ uri, pubkeyEsperada, tempoS = TEMPO_ASSINATURA_PADRAO_S, total }) {
  const entrada = limparEntrada(uri);
  if (!BUNKER_REGEX.test(entrada)) throw new Error('URI inválida (esperado bunker://<pubkey>?relay=wss://...&secret=...).');
  const bp = await parseBunkerInput(entrada);
  exigirRelays(bp?.relays ?? [], 'A URI bunker');
  const chaveCliente = generateSecretKey();
  const pool = novoPool();
  const signer = BunkerSigner.fromBunker(chaveCliente, bp, { pool, timeout: tempoS * 1000, onauth: avisarAutorizacao });
  return finalizarRemoto({ signer, pool, chaveCliente, pubkeyEsperada, conectar: true, segredos: [entrada, bp.secret], tempoS, total });
}

export async function conectarNostrConnect({ relays, pubkeyEsperada, kinds = KINDS_PADRAO, tempoS = TEMPO_ASSINATURA_PADRAO_S, esperaMs = ESPERA_APROVACAO_MS, total }) {
  exigirRelays(relays, '--relay-signer');
  const chaveCliente = generateSecretKey();
  const segredo = randomBytes(16).toString('hex');
  const uri = createNostrConnectURI({ clientPubkey: getPublicKey(chaveCliente), relays, secret: segredo, perms: kinds.map((k) => `sign_event:${k}`), name: 'radar-politico-cidades' });
  console.log(`\nAbra esta URI no seu app assinador e aprove a conexão (aguardando por ${Math.round(esperaMs / 1000)} s):\n${uri}\n`);
  const pool = novoPool();
  let signer;
  try {
    signer = await BunkerSigner.fromURI(chaveCliente, uri, { pool, timeout: tempoS * 1000, onauth: avisarAutorizacao, skipSwitchRelays: true }, AbortSignal.timeout(esperaMs));
  } catch (erro) {
    try {
      pool.close(relays);
    } catch {}
    chaveCliente.fill(0);
    throw new Error(`A aprovação da conexão não chegou em ${Math.round(esperaMs / 1000)} s ou o relay do assinador está fora do ar (${mascarar(erro?.message, [segredo, uri]).slice(0, 120)}).`);
  }
  return finalizarRemoto({ signer, pool, chaveCliente, pubkeyEsperada, conectar: false, segredos: [segredo, uri], tempoS, total });
}

export async function escolherAssinante(args, pubkeyEsperada, { kinds = KINDS_PADRAO, total, entrada = process.stdin, saida = process.stdout } = {}) {
  const nome = nomeDoAssinador(args);
  if (nome === 'local') return pedirAssinante(pubkeyEsperada, { entrada, saida });
  const tempoS = numeroPositivo(args.valor('tempo-assinatura'), TEMPO_ASSINATURA_PADRAO_S, 'tempo-assinatura');
  if (tempoS === 0) throw new Error('Valor inválido para --tempo-assinatura: 0');
  exigirTerminal(entrada, saida, 'A conexão com o assinador remoto');
  if (nome === 'bunker') {
    const uri = await lerOculto('Cole a URI bunker:// do assinador (não aparece na tela): ', entrada, saida);
    return conectarBunker({ uri, pubkeyEsperada, tempoS, total });
  }
  return conectarNostrConnect({ relays: args.valores('relay-signer'), pubkeyEsperada, kinds, tempoS, total });
}
