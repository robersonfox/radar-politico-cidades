import { finalizeEvent, getPublicKey } from 'nostr-tools/pure';
import { decode, npubEncode } from 'nostr-tools/nip19';

export function exigirTerminal(entrada = process.stdin, saida = process.stdout, assunto = 'A chave privada') {
  if (!entrada.isTTY || !saida.isTTY) {
    throw new Error(`${assunto} só é pedida em um terminal interativo (TTY). Rode o comando direto no seu terminal, sem pipe, sem redirecionamento e sem automação.`);
  }
}

export function interpretarChave(texto) {
  const entrada = texto.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, '').replace(/[^\x21-\x7e]/g, '').replace(/^["']|["']$/g, '');
  if (entrada.startsWith('npub')) throw new Error('Isso é uma chave pública (npub). É preciso a chave privada (nsec).');
  if (entrada.startsWith('nsec')) {
    let decodificado;
    try {
      decodificado = decode(entrada);
    } catch {
      throw new Error('Chave privada inválida (nsec não decodifica).');
    }
    if (decodificado.type !== 'nsec') throw new Error('Chave privada inválida.');
    return decodificado.data;
  }
  if (/^[0-9a-fA-F]{64}$/.test(entrada)) return Uint8Array.from(Buffer.from(entrada, 'hex'));
  throw new Error('Formato de chave não reconhecido (esperado nsec1… ou 64 caracteres hexadecimais).');
}

export function criarAssinante(chave, pubkeyEsperada) {
  const pubkey = getPublicKey(chave);
  if (pubkey !== pubkeyEsperada) {
    chave.fill(0);
    throw new Error(`A chave digitada é de outra conta (${npubEncode(pubkey)}). Esperado: ${npubEncode(pubkeyEsperada)}. Nada foi enviado.`);
  }
  let ativa = true;
  return {
    pubkey,
    assinar(modelo) {
      if (!ativa) throw new Error('A chave já foi descartada.');
      return finalizeEvent(modelo, chave);
    },
    descartar() {
      chave.fill(0);
      ativa = false;
    },
  };
}

export function lerOculto(pergunta, entrada, saida) {
  return new Promise((resolver, rejeitar) => {
    const partes = [];
    saida.write(pergunta);
    entrada.setRawMode(true);
    entrada.resume();
    entrada.setEncoding('utf8');
    const encerrar = () => {
      entrada.setRawMode(false);
      entrada.pause();
      entrada.removeListener('data', aoReceber);
      saida.write('\n');
    };
    const aoReceber = (trecho) => {
      for (const c of trecho) {
        if (c === '\r' || c === '\n') {
          encerrar();
          resolver(partes.join(''));
          return;
        }
        if (c === '\u0003') {
          encerrar();
          rejeitar(new Error('Cancelado.'));
          return;
        }
        if (c === '\u007f' || c === '\b') partes.pop();
        else partes.push(c);
      }
    };
    entrada.on('data', aoReceber);
  });
}

export async function pedirAssinante(pubkeyEsperada, { entrada = process.stdin, saida = process.stdout } = {}) {
  exigirTerminal(entrada, saida);
  const bruta = await lerOculto('Cole a chave privada (nsec; não aparece na tela): ', entrada, saida);
  return criarAssinante(interpretarChave(bruta), pubkeyEsperada);
}
