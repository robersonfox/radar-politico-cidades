import { readFileSync, existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { RELAYS_PADRAO } from './relays-padrao.mjs';

const RAIZ_PADRAO = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const HEX64 = /^[0-9a-f]{64}$/;

const textoNaoVazio = (v) => typeof v === 'string' && v.trim() !== '';
const urlHttps = (v) => {
  try {
    return new URL(v).protocol === 'https:';
  } catch {
    return false;
  }
};
const urlRelay = (v) => {
  try {
    return ['wss:', 'ws:'].includes(new URL(v).protocol);
  } catch {
    return false;
  }
};

export function validarConfig(bruto) {
  const erros = [];
  const perfil = bruto?.perfil ?? {};
  if (!textoNaoVazio(perfil.handle) || !/^[a-z0-9-]+$/.test(perfil.handle)) erros.push('perfil.handle obrigatório (minúsculas, números e hífen)');
  if (!HEX64.test(perfil.pubkey ?? '')) erros.push('perfil.pubkey obrigatório (64 caracteres hexadecimais minúsculos)');
  if (!textoNaoVazio(perfil.nome_exibicao)) erros.push('perfil.nome_exibicao obrigatório');
  if (!textoNaoVazio(perfil.sobre)) erros.push('perfil.sobre obrigatório');
  if (!urlHttps(perfil.imagem)) erros.push('perfil.imagem obrigatório (URL https)');
  if (!urlHttps(perfil.banner)) erros.push('perfil.banner obrigatório (URL https)');
  if (perfil.website !== undefined && perfil.website !== '' && !urlHttps(perfil.website)) erros.push('perfil.website deve ser uma URL https');
  const relays = bruto?.relays ?? RELAYS_PADRAO;
  if (!Array.isArray(relays) || relays.length === 0 || !relays.every(urlRelay)) erros.push('relays deve ser uma lista de URLs wss://');
  const hakon = bruto?.thehakon ?? {};
  if (hakon.base_url !== undefined && !urlHttps(hakon.base_url)) erros.push('thehakon.base_url deve ser uma URL https');
  if (hakon.relays_leitura !== undefined && !(Array.isArray(hakon.relays_leitura) && hakon.relays_leitura.length > 0 && hakon.relays_leitura.every(urlRelay))) {
    erros.push('thehakon.relays_leitura deve ser uma lista de URLs wss://');
  }
  if (erros.length > 0) throw new Error(`cidade.config.json inválido:\n- ${erros.join('\n- ')}`);
  const baseUrl = (hakon.base_url ?? 'https://thehakon.com').replace(/\/+$/, '');
  return {
    perfil: {
      handle: perfil.handle,
      pubkey: perfil.pubkey,
      nomeExibicao: perfil.nome_exibicao.trim(),
      sobre: perfil.sobre.trim(),
      imagem: perfil.imagem,
      banner: perfil.banner,
      website: textoNaoVazio(perfil.website) ? perfil.website : undefined,
    },
    relays: [...relays],
    baseUrl,
    relaysLeitura: hakon.relays_leitura ? [...hakon.relays_leitura] : [...relays],
  };
}

export function carregarConfig(caminho) {
  const arquivo = resolve(caminho ?? join(RAIZ_PADRAO, 'cidade.config.json'));
  if (!existsSync(arquivo)) {
    throw new Error(`Arquivo de configuração não encontrado: ${arquivo}. Copie cidade.config.exemplo.json para cidade.config.json e preencha.`);
  }
  let bruto;
  try {
    bruto = JSON.parse(readFileSync(arquivo, 'utf8'));
  } catch {
    throw new Error(`${arquivo} não é um JSON válido.`);
  }
  const raiz = dirname(arquivo);
  const cfg = validarConfig(bruto);
  return {
    ...cfg,
    raiz,
    pastaWiki: join(raiz, 'saida', 'wiki', 'eventos'),
    pastaArtigos: join(raiz, 'saida', 'artigos'),
    arquivoAlterados: join(raiz, 'saida', 'alterados.txt'),
    arquivoLogWiki: join(raiz, 'saida', 'publicados-wiki.log'),
  };
}
