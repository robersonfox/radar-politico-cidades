import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { basename, join } from 'node:path';
import { KIND_WIKI, LIMITE_BYTES, LIMITE_RESUMO_WIKI, conteudoDaWiki, tag, validarArtigo, validarPixelDaWiki } from './eventos.mjs';

const arquivosJson = (pasta) => (existsSync(pasta) ? readdirSync(pasta).filter((f) => f.endsWith('.json')).sort() : []);

export function validarEventoWiki(evento, { baseUrl, pubkey }) {
  const erros = [];
  const d = tag(evento, 'd');
  if (evento.kind !== KIND_WIKI) erros.push(`kind diferente de ${KIND_WIKI}`);
  if (!d) erros.push('sem tag d');
  if (!tag(evento, 'title')) erros.push('sem tag title');
  const resumo = tag(evento, 'summary');
  if (!resumo) erros.push('sem tag summary');
  else if ([...resumo].length > LIMITE_RESUMO_WIKI) erros.push(`summary com ${[...resumo].length} caracteres (máximo ${LIMITE_RESUMO_WIKI})`);
  for (const proibido of ['id', 'pubkey', 'sig']) if (proibido in evento) erros.push(`traz ${proibido}`);
  if (typeof evento.content !== 'string' || evento.content.trim() === '') erros.push('conteúdo vazio');
  else if (d) {
    const final = conteudoDaWiki(evento.content, { baseUrl, pubkey, d });
    erros.push(...validarPixelDaWiki(final, { baseUrl, pubkey, d }));
    if (conteudoDaWiki(final, { baseUrl, pubkey, d }) !== final) erros.push('pixel duplicaria ao republicar');
    if (Buffer.byteLength(JSON.stringify({ ...evento, content: final })) > LIMITE_BYTES) erros.push('acima de 128 KB com o pixel');
  }
  return erros;
}

export function validarHierarquia(eventos) {
  const pai = new Map(eventos.map((e) => [tag(e, 'd'), tag(e, 'parent')]));
  const erros = [];
  const raizes = [...pai].filter(([, p]) => p === undefined).map(([d]) => d);
  if (pai.size > 0 && raizes.length === 0) erros.push('nenhuma página raiz (sem parent)');
  let maior = 0;
  for (const [d, p] of pai) {
    if (p === undefined) continue;
    if (p === d) erros.push(`${d}: pai igual ao próprio d`);
    else if (!pai.has(p)) erros.push(`${d}: pai inexistente (${p})`);
    let n = 0;
    let x = d;
    const vistos = new Set();
    while (pai.get(x) !== undefined && !vistos.has(x)) {
      vistos.add(x);
      x = pai.get(x);
      n += 1;
    }
    if (vistos.has(x)) erros.push(`${d}: ciclo`);
    if (n > 4) erros.push(`${d}: ${n} ancestrais (máximo 4)`);
    maior = Math.max(maior, n);
  }
  return { erros, paginas: pai.size, raizes: raizes.length, profundidade: maior };
}

export function carregarWiki(cfg, { somente, prefixo, somenteAlterados } = {}) {
  if (!existsSync(cfg.pastaWiki)) throw new Error(`Pasta de eventos da wiki não encontrada: ${cfg.pastaWiki}`);
  let alterados = null;
  if (somenteAlterados) {
    if (!existsSync(cfg.arquivoAlterados)) throw new Error('saida/alterados.txt não existe. Rode antes: node publicar/comparar.mjs');
    alterados = new Set(readFileSync(cfg.arquivoAlterados, 'utf8').split('\n').filter(Boolean));
  }
  const todos = arquivosJson(cfg.pastaWiki).map((f) => ({ nome: basename(f, '.json'), evento: JSON.parse(readFileSync(join(cfg.pastaWiki, f), 'utf8')) }));
  const pai = new Map(todos.map((e) => [tag(e.evento, 'd'), tag(e.evento, 'parent')]));
  const nivel = (e) => {
    let n = 0;
    for (let atual = pai.get(tag(e.evento, 'd')); atual !== undefined && n < 10; atual = pai.get(atual)) n += 1;
    return n;
  };
  const itens = todos
    .filter((e) => (somente ? e.nome === somente : true))
    .filter((e) => (alterados ? alterados.has(tag(e.evento, 'd')) : true))
    .filter((e) => (prefixo ? e.nome.startsWith(prefixo) : true))
    .sort((a, b) => nivel(b) - nivel(a) || a.nome.localeCompare(b.nome))
    .map((e) => ({ ...e, d: tag(e.evento, 'd') }));
  const erros = [];
  for (const i of itens) {
    const e = validarEventoWiki(i.evento, { baseUrl: cfg.baseUrl, pubkey: cfg.perfil.pubkey });
    if (e.length > 0) erros.push(`${i.nome}: ${e.join('; ')}`);
  }
  const hierarquia = validarHierarquia(todos.map((e) => e.evento));
  erros.push(...hierarquia.erros.map((e) => `hierarquia ${e}`));
  return { itens, erros, hierarquia, total: todos.length };
}

export function carregarArtigos(cfg, { somente } = {}) {
  const itens = [];
  const erros = [];
  for (const f of arquivosJson(cfg.pastaArtigos)) {
    const d = basename(f, '.json');
    if (somente && d !== somente) continue;
    let artigo;
    try {
      artigo = JSON.parse(readFileSync(join(cfg.pastaArtigos, f), 'utf8'));
    } catch {
      erros.push(`${d}: JSON inválido`);
      continue;
    }
    const arquivoMd = join(cfg.pastaArtigos, `${d}.md`);
    const markdown = existsSync(arquivoMd) ? readFileSync(arquivoMd, 'utf8') : '';
    const e = validarArtigo(artigo, markdown);
    if (artigo.d !== d) e.push(`campo d (${artigo.d}) diferente do nome do arquivo (${d})`);
    if (e.length > 0) erros.push(`${d}: ${e.join('; ')}`);
    else itens.push({ d, artigo, markdown });
  }
  if (somente && itens.length === 0 && erros.length === 0) erros.push(`artigo não encontrado: ${somente}`);
  return { itens, erros };
}
