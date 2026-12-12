export const KIND_PERFIL = 0;
export const KIND_ARTIGO = 30023;
export const KIND_WIKI = 30818;
export const LIMITE_TITULO = 150;
export const LIMITE_RESUMO_WIKI = 160;
export const LIMITE_BYTES = 128 * 1024;
export const MARCADOR = '​‌‍⁠​‌‍⁠';
const SEPARADOR = '\n\n';

export function slugify(titulo) {
  const slug = titulo
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return slug === '' ? 'untitled' : slug;
}

export const tag = (evento, nome) => evento.tags.find((t) => t[0] === nome)?.[1];

export function urlDoPixel(baseUrl, kind, pubkey, d) {
  const endereco = encodeURIComponent(`${kind}:${pubkey}:${d}`).replace(/\(/g, '%28').replace(/\)/g, '%29');
  return `${baseUrl}/api/posts/view?e=${endereco}`;
}

export function semPromocao(conteudo) {
  const i = conteudo.indexOf(MARCADOR);
  if (i < 0) return conteudo;
  const antes = conteudo.slice(0, i);
  return antes.endsWith(SEPARADOR) ? antes.slice(0, -SEPARADOR.length) : antes;
}

const comSufixo = (conteudo, sufixo) => `${semPromocao(conteudo)}${SEPARADOR}${MARCADOR}${sufixo}`;

export function conteudoDaWiki(conteudo, { baseUrl, pubkey, d }) {
  return comSufixo(conteudo, `image::${urlDoPixel(baseUrl, KIND_WIKI, pubkey, d)}[]`);
}

export function mensagemDePromocao({ baseUrl, handle }) {
  return `Venha fazer parte do [The Hakon](${baseUrl}/@${handle}), a maior comunidade NOSTR para escritores de artigos!`;
}

export function conteudoDoArtigo(markdown, { baseUrl, pubkey, d, handle }) {
  return comSufixo(markdown, `${mensagemDePromocao({ baseUrl, handle })}\n\n![](${urlDoPixel(baseUrl, KIND_ARTIGO, pubkey, d)})`);
}

export function validarPixelDaWiki(conteudo, { baseUrl, pubkey, d }) {
  const erros = [];
  const esperado = `${SEPARADOR}${MARCADOR}image::${urlDoPixel(baseUrl, KIND_WIKI, pubkey, d)}[]`;
  if (!conteudo.endsWith(esperado)) erros.push('conteúdo não termina com a quebra, o marcador e o pixel');
  if (conteudo.split(MARCADOR).length !== 2) erros.push('marcador do pixel ausente ou repetido');
  return erros;
}

export function montarArtigo(artigo, markdown, { pubkey, baseUrl, handle, agora, criadoEm }) {
  const tags = [['d', artigo.d], ['title', artigo.title], ['summary', artigo.summary]];
  if (artigo.image) tags.push(['image', artigo.image]);
  for (const t of artigo.tags_t ?? []) tags.push(['t', t]);
  tags.push(['published_at', String(agora)]);
  return {
    kind: KIND_ARTIGO,
    created_at: criadoEm,
    tags,
    content: conteudoDoArtigo(markdown, { baseUrl, pubkey, d: artigo.d, handle }),
  };
}

export function validarArtigo(artigo, markdown) {
  const erros = [];
  const textoOk = (v) => typeof v === 'string' && v.trim() !== '';
  if (!textoOk(artigo.title)) erros.push('sem title');
  else {
    if ([...artigo.title].length > LIMITE_TITULO) erros.push(`title com ${[...artigo.title].length} caracteres (máximo ${LIMITE_TITULO})`);
    if (artigo.d !== slugify(artigo.title)) erros.push(`d (${artigo.d}) diferente do slug do título (${slugify(artigo.title)})`);
  }
  if (!textoOk(artigo.summary)) erros.push('sem summary');
  if (!Array.isArray(artigo.tags_t) || !artigo.tags_t.every((t) => textoOk(t))) erros.push('tags_t deve ser uma lista de textos');
  if (artigo.image !== undefined && typeof artigo.image !== 'string') erros.push('image deve ser texto');
  if (!textoOk(markdown)) erros.push('conteúdo (.md) vazio');
  return erros;
}

export function montarPerfil(existente, perfil, criadoEm) {
  const antes = existente ?? {};
  const depois = { ...antes };
  const definir = (chave, valor) => {
    if (typeof valor === 'string' && valor.trim() !== '') depois[chave] = valor.trim();
  };
  definir('name', perfil.handle);
  definir('display_name', perfil.nomeExibicao);
  definir('about', perfil.sobre);
  definir('picture', perfil.imagem);
  definir('banner', perfil.banner);
  definir('website', perfil.website);
  const diff = Object.keys(depois)
    .filter((c) => antes[c] !== depois[c])
    .map((campo) => ({ campo, antes: antes[campo], depois: depois[campo] }));
  return {
    modelo: { kind: KIND_PERFIL, created_at: criadoEm, tags: [], content: JSON.stringify(depois) },
    diff,
  };
}

export function lerPerfilRemoto(eventos) {
  const maisNovo = eventos.filter((e) => e.kind === KIND_PERFIL).sort((a, b) => b.created_at - a.created_at)[0];
  if (!maisNovo) return undefined;
  try {
    const dados = JSON.parse(maisNovo.content);
    return dados !== null && typeof dados === 'object' ? dados : undefined;
  } catch {
    return undefined;
  }
}

export function sequenciaDeTempos(total, agora) {
  return Array.from({ length: total }, (_, i) => agora - total + 1 + i);
}

export function errosDeTempos(eventos) {
  const erros = [];
  const vistos = new Set();
  let anterior = -Infinity;
  for (const e of eventos) {
    if (vistos.has(e.created_at)) erros.push(`created_at repetido (${e.created_at})`);
    if (e.created_at <= anterior) erros.push(`created_at fora de ordem (${e.created_at})`);
    vistos.add(e.created_at);
    anterior = e.created_at;
  }
  return erros;
}

export const tagsOrdenadas = (tags) => JSON.stringify(tags.map((t) => JSON.stringify(t)).sort());
