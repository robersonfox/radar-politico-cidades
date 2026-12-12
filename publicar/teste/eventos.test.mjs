import test from 'node:test';
import assert from 'node:assert/strict';
import { MARCADOR, conteudoDaWiki, conteudoDoArtigo, errosDeTempos, lerPerfilRemoto, montarArtigo, montarPerfil, semPromocao, sequenciaDeTempos, slugify, tag, urlDoPixel, validarArtigo, validarPixelDaWiki } from '../lib/eventos.mjs';
import { chaveDeTeste } from './ajuda.mjs';

const { pubkey } = chaveDeTeste();
const base = { baseUrl: 'https://thehakon.exemplo.invalid', pubkey };

test('slugify remove acentos e pontuação como o The Hakon', () => {
  assert.equal(slugify('Gastos da Câmara: 2024 (resumo)!'), 'gastos-da-camara-2024-resumo');
  assert.equal(slugify('!!!'), 'untitled');
});

test('pixel da wiki é idempotente e validável', () => {
  const uma = conteudoDaWiki('= Página\n\nTexto.', { ...base, d: 'pagina' });
  assert.equal(conteudoDaWiki(uma, { ...base, d: 'pagina' }), uma);
  assert.deepEqual(validarPixelDaWiki(uma, { ...base, d: 'pagina' }), []);
  assert.equal(semPromocao(uma), '= Página\n\nTexto.');
  assert.ok(uma.includes(`${MARCADOR}image::${urlDoPixel(base.baseUrl, 30818, pubkey, 'pagina')}[]`));
});

test('evento de artigo traz tags d, title, summary, image, t e published_at', () => {
  const artigo = { d: 'gastos', title: 'Gastos', summary: 'Resumo.', tags_t: ['dados', 'camara'], image: 'https://camara.exemplo.invalid/capa.png' };
  const e = montarArtigo(artigo, '# Gastos', { ...base, handle: 'cidade-exemplo-em-dados', agora: 1000, criadoEm: 990 });
  assert.equal(e.kind, 30023);
  assert.equal(e.created_at, 990);
  assert.deepEqual(e.tags.map((t) => t[0]), ['d', 'title', 'summary', 'image', 't', 't', 'published_at']);
  assert.equal(tag(e, 'published_at'), '1000');
  assert.equal(e.content, conteudoDoArtigo('# Gastos', { ...base, d: 'gastos', handle: 'cidade-exemplo-em-dados' }));
  assert.ok(e.content.includes('/@cidade-exemplo-em-dados'));
  assert.ok(e.content.includes(`![](${urlDoPixel(base.baseUrl, 30023, pubkey, 'gastos')})`));
  assert.equal(semPromocao(e.content), '# Gastos');
});

test('artigo sem imagem não leva tag image', () => {
  const e = montarArtigo({ d: 'a', title: 'A', summary: 'R', tags_t: [], image: '' }, 'x', { ...base, handle: 'h', agora: 1, criadoEm: 1 });
  assert.equal(tag(e, 'image'), undefined);
});

test('validação de artigo: título, d e resumo', () => {
  assert.deepEqual(validarArtigo({ d: 'gastos', title: 'Gastos', summary: 'R', tags_t: [] }, 'texto'), []);
  assert.match(validarArtigo({ d: 'outro', title: 'Gastos', summary: 'R', tags_t: [] }, 'texto').join(), /diferente do slug/);
  assert.match(validarArtigo({ d: 'x', title: 'x'.repeat(151), summary: 'R', tags_t: [] }, 'texto').join(), /máximo 150/);
  assert.match(validarArtigo({ d: 'gastos', title: 'Gastos', summary: '', tags_t: [] }, 'texto').join(), /sem summary/);
  assert.match(validarArtigo({ d: 'gastos', title: 'Gastos', summary: 'R', tags_t: [] }, '  ').join(), /vazio/);
});

test('perfil: mescla preservando campos existentes e mostra só o que muda', () => {
  const perfil = { handle: 'cidade-exemplo-em-dados', nomeExibicao: 'Cidade Exemplo em Dados', sobre: 'Sobre.', imagem: 'https://camara.exemplo.invalid/p.png', banner: 'https://camara.exemplo.invalid/b.png', website: undefined };
  const { modelo, diff } = montarPerfil({ name: 'antigo', nip05: 'cidade-exemplo-em-dados@thehakon.exemplo.invalid', lud16: 'a@b.invalid' }, perfil, 5);
  const conteudo = JSON.parse(modelo.content);
  assert.equal(modelo.kind, 0);
  assert.equal(conteudo.name, 'cidade-exemplo-em-dados');
  assert.equal(conteudo.nip05, 'cidade-exemplo-em-dados@thehakon.exemplo.invalid');
  assert.equal(conteudo.lud16, 'a@b.invalid');
  assert.equal(conteudo.banner, perfil.banner);
  assert.ok(diff.some((d) => d.campo === 'name' && d.antes === 'antigo'));
  assert.ok(!diff.some((d) => d.campo === 'nip05'));
  assert.equal(montarPerfil(conteudo, perfil, 6).diff.length, 0);
});

test('lerPerfilRemoto escolhe o kind 0 mais novo', () => {
  const eventos = [{ kind: 0, created_at: 1, content: '{"name":"a"}' }, { kind: 0, created_at: 2, content: '{"name":"b"}' }];
  assert.equal(lerPerfilRemoto(eventos).name, 'b');
  assert.equal(lerPerfilRemoto([]), undefined);
});

test('created_at distintos e crescentes na ordem de envio', () => {
  const tempos = sequenciaDeTempos(5, 1000);
  assert.deepEqual(tempos, [996, 997, 998, 999, 1000]);
  assert.deepEqual(errosDeTempos(tempos.map((created_at) => ({ created_at }))), []);
  assert.equal(errosDeTempos([{ created_at: 1 }, { created_at: 1 }]).length > 0, true);
  assert.equal(errosDeTempos([{ created_at: 2 }, { created_at: 1 }]).length > 0, true);
});
