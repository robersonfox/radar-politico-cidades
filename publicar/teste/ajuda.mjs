import { generateSecretKey, getPublicKey, finalizeEvent } from 'nostr-tools/pure';
import { mkdtempSync, mkdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { carregarConfig } from '../lib/config.mjs';

export function chaveDeTeste() {
  const chave = generateSecretKey();
  return { chave, pubkey: getPublicKey(chave), assinar: (modelo) => finalizeEvent(modelo, chave) };
}

export function configBruta(pubkey, extra = {}) {
  return {
    perfil: {
      handle: 'cidade-exemplo-em-dados',
      pubkey,
      nome_exibicao: 'Cidade Exemplo em Dados',
      sobre: 'Dados públicos da câmara municipal de Cidade Exemplo.',
      imagem: 'https://camara.exemplo.invalid/perfil.png',
      banner: 'https://camara.exemplo.invalid/banner.png',
      website: 'https://camara.exemplo.invalid',
    },
    relays: ['wss://relay.exemplo.invalid'],
    thehakon: { base_url: 'https://thehakon.exemplo.invalid' },
    ...extra,
  };
}

export function projetoDeTeste({ wikis = [], artigos = [] } = {}) {
  const { pubkey } = chaveDeTeste();
  const raiz = mkdtempSync(join(tmpdir(), 'radar-teste-'));
  mkdirSync(join(raiz, 'saida', 'wiki', 'eventos'), { recursive: true });
  mkdirSync(join(raiz, 'saida', 'artigos'), { recursive: true });
  writeFileSync(join(raiz, 'cidade.config.json'), JSON.stringify(configBruta(pubkey)));
  for (const w of wikis) {
    writeFileSync(join(raiz, 'saida', 'wiki', 'eventos', `${w.d}.json`), JSON.stringify({
      kind: 30818,
      tags: [['d', w.d], ['title', w.d], ['summary', 'Resumo.'], ...(w.parent ? [['parent', w.parent]] : [])],
      content: `= ${w.d}\n\nTexto da página ${w.d}.`,
    }));
  }
  for (const a of artigos) {
    writeFileSync(join(raiz, 'saida', 'artigos', `${a.d}.json`), JSON.stringify({ d: a.d, title: a.title, summary: 'Resumo do artigo.', tags_t: ['dados'], image: '' }));
    writeFileSync(join(raiz, 'saida', 'artigos', `${a.d}.md`), `# ${a.title}\n\nTexto.`);
  }
  return { raiz, cfg: carregarConfig(join(raiz, 'cidade.config.json')), pubkey };
}
