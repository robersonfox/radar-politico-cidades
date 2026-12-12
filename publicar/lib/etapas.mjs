import { appendFileSync, existsSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname } from 'node:path';
import { lerArgumentos, numeroPositivo } from './args.mjs';
import { carregarConfig } from './config.mjs';
import { carregarArtigos, carregarWiki } from './conteudo.mjs';
import { KIND_ARTIGO, KIND_PERFIL, KIND_WIKI, montarArtigo, montarPerfil, lerPerfilRemoto, semPromocao, conteudoDaWiki, tag, tagsOrdenadas } from './eventos.mjs';
import { conectar, consultarVarios, pausa, publicarEvento } from './relays.mjs';

export function contextoComum(argv) {
  const args = lerArgumentos(argv);
  const cfg = carregarConfig(args.valor('config'));
  const informados = args.valores('relay');
  return {
    args,
    cfg,
    relays: informados.length > 0 ? informados : cfg.relays,
    relaysLeitura: informados.length > 0 ? informados : cfg.relaysLeitura,
    pausaMs: numeroPositivo(args.valor('pausa'), 400, 'pausa'),
  };
}

export function falhar(erro) {
  console.error(`ERRO: ${erro.message}`);
  process.exit(1);
}

export async function conectarComAviso(urls) {
  const conexoes = await conectar(urls, { aoFalhar: (url, erro) => console.error(`falhou ao conectar em ${url}: ${erro.message}`) });
  for (const c of conexoes) console.log(`conectado: ${c.url}`);
  if (conexoes.length === 0) throw new Error('Nenhum relay respondeu. Nada foi enviado.');
  return conexoes;
}

export async function buscarPerfilRemoto(cfg, relaysLeitura) {
  const { eventos, algumRespondeu } = await consultarVarios(relaysLeitura, [{ kinds: [KIND_PERFIL], authors: [cfg.perfil.pubkey] }], { tempoMs: 15000 });
  if (!algumRespondeu) throw new Error('Nenhum relay de leitura respondeu; não é possível preservar os campos atuais do perfil.');
  return lerPerfilRemoto(eventos);
}

export function mostrarDiffDoPerfil(diff) {
  if (diff.length === 0) console.log('Perfil: nenhuma mudança.');
  for (const { campo, antes, depois } of diff) console.log(`  ${campo}: ${antes === undefined ? '(vazio)' : JSON.stringify(antes)} -> ${JSON.stringify(depois)}`);
}

async function enviar(conexoes, assinado, rotulo) {
  const r = await publicarEvento(conexoes, assinado);
  console.log(`${r.aceites > 0 ? 'ok' : '--'} ${rotulo} (${r.aceites}/${r.total} relays)`);
  if (r.aceites === 0) console.error(`FALHOU ${rotulo}: ${r.resultados.map((x) => x.motivo || 'sem resposta').join(' | ')}`);
  return r.aceites > 0;
}

export async function publicarPerfil({ cfg, assinante, conexoes, perfilRemoto, criadoEm }) {
  const { modelo, diff } = montarPerfil(perfilRemoto, cfg.perfil, criadoEm);
  mostrarDiffDoPerfil(diff);
  return enviar(conexoes, await assinante.assinar(modelo), 'perfil (kind 0)');
}

export async function publicarArtigos({ cfg, assinante, conexoes, itens, criadosEm, agora, pausaMs }) {
  let ok = 0;
  for (const [i, { artigo, markdown }] of itens.entries()) {
    const modelo = montarArtigo(artigo, markdown, { pubkey: cfg.perfil.pubkey, baseUrl: cfg.baseUrl, handle: cfg.perfil.handle, agora, criadoEm: criadosEm[i] });
    if (!(await enviar(conexoes, await assinante.assinar(modelo), `artigo ${artigo.d}`))) return { ok, falhou: artigo.d };
    ok += 1;
    await pausa(pausaMs);
  }
  return { ok };
}

export async function publicarWiki({ cfg, assinante, conexoes, itens, criadosEm, pausaMs, retomar }) {
  const feitos = new Set(retomar && existsSync(cfg.arquivoLogWiki) ? readFileSync(cfg.arquivoLogWiki, 'utf8').split('\n').filter(Boolean) : []);
  mkdirSync(dirname(cfg.arquivoLogWiki), { recursive: true });
  if (!retomar) writeFileSync(cfg.arquivoLogWiki, '');
  let ok = 0;
  for (const [i, { nome, d, evento }] of itens.entries()) {
    if (feitos.has(nome)) continue;
    const modelo = { kind: KIND_WIKI, created_at: criadosEm[i], tags: evento.tags, content: conteudoDaWiki(evento.content, { baseUrl: cfg.baseUrl, pubkey: cfg.perfil.pubkey, d }) };
    if (!(await enviar(conexoes, await assinante.assinar(modelo), `wiki ${nome}`))) return { ok, falhou: nome };
    appendFileSync(cfg.arquivoLogWiki, `${nome}\n`);
    ok += 1;
    await pausa(pausaMs);
  }
  return { ok };
}

export async function apagarPaginas({ cfg, assinante, conexoes, relaysLeitura, ds, criadoEm }) {
  const { eventos } = await consultarVarios(relaysLeitura, [{ kinds: [KIND_WIKI], authors: [cfg.perfil.pubkey], '#d': ds }]);
  console.log(`Versões encontradas nos relays: ${eventos.length}`);
  const tags = [...ds.map((d) => ['a', `${KIND_WIKI}:${cfg.perfil.pubkey}:${d}`]), ...eventos.map((e) => ['e', e.id]), ['k', String(KIND_WIKI)]];
  return enviar(conexoes, await assinante.assinar({ kind: 5, created_at: criadoEm, tags, content: 'página removida' }), `exclusão de ${ds.length} páginas`);
}

const porD = (eventos) => {
  const mapa = new Map();
  for (const e of eventos) {
    const d = tag(e, 'd');
    const atual = mapa.get(d);
    if (!atual || atual.created_at < e.created_at) mapa.set(d, e);
  }
  return mapa;
};

export async function lerDoRelay(cfg, relaysLeitura, kinds) {
  const { eventos, algumRespondeu } = await consultarVarios(relaysLeitura, [{ kinds, authors: [cfg.perfil.pubkey], limit: 1000 }]);
  if (!algumRespondeu) throw new Error('Nenhum relay de leitura respondeu.');
  return eventos;
}

export function compararWiki(cfg, locais, remotos) {
  const r = { iguais: [], diferentes: [], faltam: [], extras: [] };
  const noRelay = porD(remotos.filter((e) => e.kind === KIND_WIKI));
  for (const { d, evento } of locais) {
    const remoto = noRelay.get(d);
    if (!remoto) r.faltam.push(d);
    else if (semPromocao(remoto.content) !== evento.content || tagsOrdenadas(remoto.tags) !== tagsOrdenadas(evento.tags)) r.diferentes.push(d);
    else r.iguais.push(d);
  }
  const locaisD = new Set(locais.map((l) => l.d));
  r.extras = [...noRelay.keys()].filter((d) => !locaisD.has(d));
  const tempos = [...noRelay.values()].map((e) => e.created_at);
  r.temposRepetidos = tempos.length - new Set(tempos).size;
  r.totalRemoto = noRelay.size;
  return r;
}

export function compararArtigos(cfg, locais, remotos) {
  const r = { iguais: [], diferentes: [], faltam: [], extras: [] };
  const noRelay = porD(remotos.filter((e) => e.kind === KIND_ARTIGO));
  for (const { d, artigo, markdown } of locais) {
    const remoto = noRelay.get(d);
    if (!remoto) {
      r.faltam.push(d);
      continue;
    }
    const esperado = montarArtigo(artigo, markdown, { pubkey: cfg.perfil.pubkey, baseUrl: cfg.baseUrl, handle: cfg.perfil.handle, agora: 0, criadoEm: 0 });
    const semData = (tags) => tags.filter((t) => t[0] !== 'published_at');
    if (remoto.content !== esperado.content || tagsOrdenadas(semData(remoto.tags)) !== tagsOrdenadas(semData(esperado.tags))) r.diferentes.push(d);
    else r.iguais.push(d);
  }
  const locaisD = new Set(locais.map((l) => l.d));
  r.extras = [...noRelay.keys()].filter((d) => !locaisD.has(d));
  return r;
}

export function compararPerfil(cfg, remotos) {
  const atual = lerPerfilRemoto(remotos);
  if (!atual) return { existe: false, diff: [] };
  const { diff } = montarPerfil(atual, cfg.perfil, 0);
  return { existe: true, diff };
}

export function resumoDaComparacao(nome, r) {
  const partes = [`iguais ${r.iguais.length}`, `diferentes ${r.diferentes.length}`, `faltam ${r.faltam.length}`, `extras ${r.extras.length}`];
  if (r.temposRepetidos !== undefined) partes.push(`created_at repetidos ${r.temposRepetidos}`);
  const linhas = [`${nome}: ${partes.join(' | ')}`];
  for (const [rotulo, lista] of [['diferentes', r.diferentes], ['faltam', r.faltam], ['extras', r.extras]]) {
    if (lista.length > 0) linhas.push(`  ${rotulo}: ${lista.slice(0, 10).sort().join(', ')}${lista.length > 10 ? ` (+${lista.length - 10})` : ''}`);
  }
  return linhas.join('\n');
}


export async function conferirTudo(cfg, relaysLeitura) {
  const wiki = carregarWiki(cfg);
  const artigos = carregarArtigos(cfg);
  const remotos = await lerDoRelay(cfg, relaysLeitura, [KIND_PERFIL, KIND_ARTIGO, KIND_WIKI]);
  const rw = compararWiki(cfg, wiki.itens, remotos);
  const ra = compararArtigos(cfg, artigos.itens, remotos);
  const rp = compararPerfil(cfg, remotos);
  console.log(`Relays: ${relaysLeitura.join(', ')}`);
  console.log(resumoDaComparacao('wiki', rw));
  console.log(resumoDaComparacao('artigos', ra));
  console.log(`perfil: ${!rp.existe ? 'não encontrado' : rp.diff.length === 0 ? 'igual' : `diferente em ${rp.diff.map((d) => d.campo).join(', ')}`}`);
  return [rw, ra].every((r) => r.diferentes.length + r.faltam.length === 0) && rw.temposRepetidos === 0 && rp.existe && rp.diff.length === 0;
}
