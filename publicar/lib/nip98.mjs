import { createHash } from 'node:crypto';

export const NIP98_KIND = 27235;

export async function cabecalhoNip98({ assinar, url, metodo, corpo, agora = Math.floor(Date.now() / 1000) }) {
  const payload = createHash('sha256').update(corpo).digest('hex');
  const evento = await assinar({
    kind: NIP98_KIND,
    created_at: agora,
    tags: [['u', url], ['method', metodo], ['payload', payload]],
    content: '',
  });
  return `Nostr ${Buffer.from(JSON.stringify(evento), 'utf8').toString('base64')}`;
}

export async function invalidarCache({ assinar, baseUrl, http = fetch, esperar = (ms) => new Promise((r) => setTimeout(r, ms)), maxEsperaSegundos = 90 }) {
  const url = `${baseUrl}/api/cache/invalidate`;
  const corpo = Buffer.from('{}', 'utf8');
  const enviar = async () => http(url, {
    method: 'POST',
    headers: { Authorization: await cabecalhoNip98({ assinar, url, metodo: 'POST', corpo }), 'Content-Type': 'application/json' },
    body: corpo,
  });
  let resposta = await enviar();
  if (resposta.status === 429) {
    const segundos = Math.min(Number(resposta.headers.get('retry-after')) || 60, maxEsperaSegundos);
    await esperar(segundos * 1000 + 1000);
    resposta = await enviar();
  }
  return resposta.status;
}
