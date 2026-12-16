// Ronda 86: ediciones, formatos y misma obra, vistos como lector (Playwright, chromium.launch() sin opciones).
// Uso: node qa/ediciones-formatos-lector.mjs <publicada|local> [informe.json]
// Recorre ~60 fichas con varias ediciones (más sueltas de control) y cruza lo visible y el JSON-LD con
// data/reading-catalogue: ISBN, formato, páginas, fecha, editorial, precio y que «otras ediciones» sean la misma obra.
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const base = BASES[process.argv[2]];
if (!base) { console.error('Primer argumento: publicada o local'); process.exit(2); }
const nombre = path.basename(process.argv[3] || 'ediciones-formatos-lector.json');
if (['', '.', '..'].includes(nombre)) { console.error('Nombre de informe no válido'); process.exit(2); }
const SAMPLE = 60;

const dir = 'data/reading-catalogue/libros';
const books = fs.readdirSync(dir).filter(f => f.endsWith('.json')).sort()
  .flatMap(f => JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'))).filter(b => b.estado === 'publicado');
const plain = t => String(t || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
const ADAPT = /\((?:comic|novela grafica|manga|graphic novel|adaptad[ao][^)]{0,40}|version (?:libre|juvenil|infantil)|resumen)\)/;
const workKey = t => plain(t).replace(ADAPT, ' ').replace(/\([^)]*\)|\[[^\]]*\]/g, ' ').replace(/:.*$/, '').replace(/[^a-z0-9]+/g, ' ').trim();
const adapt = t => (plain(t).match(ADAPT) || [''])[0];
const bySlug = new Map(books.map(b => [b.slug, b]));

const groups = new Map();
for (const b of books) {
  const k = (b.autores || []).join('|') + '#' + workKey(b.titulo);
  (groups.get(k) || groups.set(k, []).get(k)).push(b);
}
const multi = [...groups.values()].filter(g => g.length > 1);
const mixed = multi.filter(g => new Set(g.map(b => adapt(b.titulo))).size > 1);
const pick = [];
const take = b => { if (b && !pick.includes(b) && pick.length < SAMPLE) pick.push(b); };
for (const g of mixed) g.forEach(take);
for (const g of multi.filter(g => !mixed.includes(g)).slice(0, 36)) take(g[0]);
for (const b of books.filter(b => !(b.formatos_compra || []).length).slice(0, 5)) take(b);
for (const b of books.filter((b, i) => i % 1000 === 7)) take(b);

const formats = { 'tapa-dura': 'Hardcover', 'tapa-blanda': 'Paperback', ebook: 'EBook', audiolibro: 'AudiobookFormat' };
const problems = [];
const bad = (b, msg) => problems.push({ slug: b.slug, msg });

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
  let slug = '';
  page.on('console', m => { if (m.type() === 'error') problems.push({ slug, msg: 'consola: ' + m.text().slice(0, 160) }); });
  page.on('response', r => { if (r.status() >= 400 && r.url().startsWith(base)) problems.push({ slug, msg: `${r.status()} ${r.url()}` }); });
  for (const b of pick) {
    slug = b.slug;
    await page.goto(`${base}/recomendaciones/libros/${b.slug}/`, { waitUntil: 'domcontentloaded' });
    const info = await page.evaluate(() => ({
      ld: [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => { try { return JSON.parse(s.textContent); } catch { return null; } }),
      text: document.body.innerText,
      others: [...document.querySelectorAll('main a[href*="/recomendaciones/libros/"]')].filter(a => /Otras ediciones|también se publica/.test(a.closest('p')?.textContent || '')).map(a => a.getAttribute('href')),
    }));
    const book = (info.ld.flatMap(x => x?.['@graph'] || [x]).find(n => n?.['@type'] === 'Book'));
    if (!book) { bad(b, 'sin Book en JSON-LD'); continue; }
    if (b.isbn13 && book.isbn !== b.isbn13) bad(b, `isbn ${book.isbn} ≠ ${b.isbn13}`);
    if (b.numero_paginas && Number(book.numberOfPages) !== Number(b.numero_paginas)) bad(b, `páginas ${book.numberOfPages} ≠ ${b.numero_paginas}`);
    if (b.formato_edicion && book.bookFormat !== 'https://schema.org/' + formats[b.formato_edicion]) bad(b, `bookFormat ${book.bookFormat} ≠ ${b.formato_edicion}`);
    if (b.editorial && book.publisher?.name !== b.editorial) bad(b, `editorial ${book.publisher?.name} ≠ ${b.editorial}`);
    if (book.datePublished && b.fecha_publicacion && !String(b.fecha_publicacion).startsWith(book.datePublished.slice(0, 7))) bad(b, `fecha ${book.datePublished} ≠ ${b.fecha_publicacion}`);
    if (b.numero_paginas && !info.text.includes(String(b.numero_paginas))) bad(b, `la ficha no muestra ${b.numero_paginas} páginas`);
    if (book.offers) {
      const want = (b.formatos_compra || []).find(f => f.formato === b.formato_edicion);
      const shown = Math.round(Number(book.offers.price) * 100);
      if (want && want.precio_centimos && want.precio_centimos !== shown) bad(b, `precio ${shown} ≠ ${want.precio_centimos} (${b.formato_edicion})`);
    }
    for (const href of info.others) {
      const o = bySlug.get(href.split('/').filter(Boolean).pop());
      if (!o) { bad(b, `otra edición sin libro: ${href}`); continue; }
      if (workKey(o.titulo) !== workKey(b.titulo) || adapt(o.titulo) !== adapt(b.titulo)) bad(b, `otra edición de otra obra: «${o.titulo}»`);
    }
  }
} finally {
  await browser.close();
}
fs.mkdirSync('qa-artifacts', { recursive: true });
fs.writeFileSync(path.join('qa-artifacts', nombre), JSON.stringify({ base, fichas: pick.length, problems }, null, 1));
console.log(`${pick.length} fichas, ${problems.length} problemas`);
for (const p of problems.slice(0, 40)) console.log(`- ${p.slug}: ${p.msg}`);
process.exit(problems.length ? 1 : 0);
