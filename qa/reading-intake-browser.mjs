import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {readCatalogue, cataloguePageSize, enLaWeb} from './lib/reading-catalogue.mjs';
const PAGE_SIZE = cataloguePageSize();

const base = process.env.RECOMMENDATIONS_BASE_URL || 'http://127.0.0.1:4173';
const catalogue = readCatalogue();
// El catálogo no crea fichas: autores y editoriales sin página se muestran en texto, sin enlace.
const authorPages = new Set(JSON.parse(await fs.readFile('data/reading-authors.json', 'utf8')).autores.map(a => a.nombre));
const books = catalogue.libros.filter(enLaWeb);
const imported = books.filter(b => b.id.startsWith('isbn-'));
const browser = await chromium.launch({ headless: true });
await fs.mkdir('.ci/reading-intake-browser', { recursive: true });
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 900 }, reducedMotion: 'reduce' });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.clock.setFixedTime(new Date('2026-10-20T16:00:00Z'));
  await page.goto(base + '/recomendaciones/');
  await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
  await page.locator('[data-filter="q"]').waitFor({ state: 'visible' });
  // Solo la página visible tiene tarjetas en el DOM (buscador sin DOM, #2383); el total sale del dato de la raíz.
  assert.equal(await page.locator('[data-catalogue-book]').count(), Math.min(books.length, PAGE_SIZE));
  assert.equal(await page.locator('[data-reading-catalogue]').getAttribute('data-catalogue-total'), String(books.length));
  // Todos los ISBN los cubre tests/test_reading_catalogue_isbn_search_smoke.py en lineal; aquí una muestra repartida
  // (primero, último y ~40 entre medias). Antes se tecleaban los 4945: cuadrático, no cabía en el job al crecer (15/11).
  const step = Math.max(1, Math.floor(imported.length / 40));
  const probes = [...new Set([...imported.filter((_, i) => i % step === 0), imported.at(-1)].filter(Boolean))];
  for (const b of probes) {
    await page.locator('[data-filter="q"]').fill(b.isbn13);
    await page.waitForFunction(id => { const cards = [...document.querySelectorAll('[data-catalogue-book]')].filter(c => !c.hidden); return cards.length === 1 && cards[0].dataset.bookId === id; }, b.id);
    // ISBN is a useful lookup as well as title/author.
    assert.equal(await page.locator('[data-catalogue-book]:visible').count(), 1);
  }
  // Ficha a ficha lo cubre tests/test_reading_card_contract.py en todas; aquí basta una muestra fija que se renderiza.
  const sample = imported.filter((_, i) => i % Math.ceil(imported.length / 12 || 1) === 0);
  for (const b of sample) {
    await page.goto(base + '/recomendaciones/libros/' + b.slug + '/');
    // El H1 es el título limpio (display_title): un prefijo no vacío del original, sin el paréntesis de colección. Si otra
    // ficha comparte título, book_headings le añade « · autor/editorial/formato» para distinguirlas (H1 único).
    const h1 = (await page.locator('main h1').textContent()).trim(); // innerText parte la línea de la edición
    const clean = h1.split(' · ')[0];
    assert.ok(clean && b.titulo.startsWith(clean), `${b.slug}: «${clean}» (H1 «${h1}») no es prefijo de «${b.titulo}»`);
    await page.locator('.catalogue-book-cover, .pcover').first().evaluate(el => (el.decode ? el.decode() : null));
    // The main button names the edition it sells: «Comprar en Amazon · Tapa dura».
    // El comparador de ediciones lleva sus propios enlaces de compra (catalogue-editions__buy) y la barra del móvil el suyo: aquí, el botón principal.
    const search = page.locator('.bk-compra > a.catalogue-buy-link');
    assert.match(await search.textContent(), /^(?:Comprar|Ver) en Amazon(\s|$)/);
    // Straight to the Amazon product when its ASIN is verified; otherwise the ISBN search.
    const buy = new URL(await search.getAttribute('href'));
    if (!buy.pathname.startsWith('/dp/')) assert.equal(buy.searchParams.get('k'), b.isbn13);
    assert.equal(buy.searchParams.get('tag'), 'davidporto-21');
    assert.match(await search.getAttribute('rel'), /sponsored/);
    assert.equal(await page.locator('.catalogue-cover-panel > a').getAttribute('href'),await search.getAttribute('href'));
    const authors = await page.locator('.catalogue-author a').count();
    assert.equal(authors, b.autores.filter(name => authorPages.has(name)).length);
    for (const name of b.autores) assert((await page.locator('.catalogue-author').first().innerText()).includes(name));
    const ld = JSON.parse(await page.locator('script[type="application/ld+json"]').first().textContent());
    assert.equal(ld['@graph'].find(x => [].concat(x['@type']).includes('Book')).isbn, b.isbn13);
    assert(!JSON.stringify(ld).includes('aggregateRating'));
    if (!b.autopublicado && (b.editorial_slug || b.editorial_catalogo_slug)) {  // los autopublicados no tienen sello
    // #2042: todo sello tiene ficha de catálogo; mismo orden que book_publisher_slug (catálogo primero).
    const publisherHref = '/recomendaciones/editoriales/' + (b.editorial_catalogo_slug || b.editorial_slug) + '/';
    assert(await page.locator('main a[href="' + publisherHref + '"]').count(), 'La ficha enlaza a la página de su editorial');
    }
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  }
  await page.goto(base + '/mapa-del-sitio/');
  const accordion = page.locator('details.directory-reading-books').first();
  assert.equal(await accordion.getAttribute('open'), null);
  // Libro a libro no: las fichas se alcanzan por las páginas del catálogo (el mapa pesaba 4 MB, 07/12).
  assert.equal(await page.locator('main a[href^="/recomendaciones/libros/"]').count(), 0);
  assert(await page.locator('main a[href="/recomendaciones/"]').count());
  await accordion.locator('summary').focus(); await page.keyboard.press('Enter');
  assert(await accordion.locator('a').first().isVisible());
  for (const publisher of new Set(imported.filter(b => b.editorial_slug && !b.autopublicado).map(b => b.editorial_slug))) {
    await page.goto(base + '/editoriales/' + publisher + '/');
    const heading = page.getByRole('heading', { name: 'Libros de este sello en el catálogo de lectura' });
    assert(await heading.isVisible());
    assert.equal(await heading.locator('..').locator('ul a').count(), books.filter(b => b.editorial_slug === publisher && !b.autopublicado).length);
  }
  // Calendar boundaries use Madrid's civil day, including the DST change.
  for (const [now, today] of [['2026-10-20T22:30:00Z', '2026-10-21'], ['2026-10-25T23:30:00Z', '2026-10-26']]) {
    const dates = [0, 30, 31, -1].map(n => new Date(Date.parse(today + 'T00:00:00Z') - n * 86400000).toISOString().slice(0, 10));
    const boundary = await browser.newPage();
    await boundary.clock.setFixedTime(new Date(now));
    await boundary.route('**/novelty-test/', route => route.fulfill({ contentType: 'text/html', body: '<main data-reading-catalogue>' + [...dates, '2026-10', '2026', ''].map(s => '<p><span data-release-label="' + s + '" data-release-fallback="Libros recomendados">Libros recomendados</span></p>').join('') + '</main><script src="/assets/reading-catalogue.js?v=81"></script>' }));
    await boundary.goto(base + '/novelty-test/');
    assert.deepEqual(await boundary.locator('[data-release-label]').allTextContents(), ['Novedad', 'Novedad', 'Libros recomendados', 'Próximamente', 'Libros recomendados', 'Libros recomendados', 'Libros recomendados']);
    await boundary.close();
  }
  await page.goto(base + '/recomendaciones/');
  await page.screenshot({ path: '.ci/reading-intake-browser/catalogue-mobile.png', fullPage: true });
  if (imported.length) {
    await page.goto(base + '/recomendaciones/libros/' + imported[0].slug + '/');
    await page.screenshot({ path: '.ci/reading-intake-browser/book-mobile.png', fullPage: true });
  }
  assert.deepEqual(errors, []);
  // Lo esperado sigue la regla de book_publisher_slug (#2042): todo libro publicado cuyo sello de catálogo, o en su
  // defecto el del directorio, es ese. Se recorren solo los sellos de catálogo de los importados para no alargar la QA.
  const publisherSlug = b => b.autopublicado ? '' : b.editorial_catalogo_slug || b.editorial_slug || '';
  for (const publisher of new Set(imported.filter(b => b.editorial_catalogo_slug && !b.autopublicado).map(b => b.editorial_catalogo_slug))) {
    // Paginada de 96 en 96 (#1828): se suman los libros de todas sus páginas siguiendo rel="next".
    let next = base + '/recomendaciones/editoriales/' + publisher + '/';
    const listed = new Set();
    for (let guard = 0; next && guard < 200; guard++) {
      await page.goto(next);
      assert.equal(await page.locator('h1').count(), 1);
      // Los de «Próximos lanzamientos» y «Novedades» ya no se repiten en la lista (24/12: 41 en ella y 12 arriba): cuenta la
      // unión de las tres secciones, que es lo que ve el lector.
      const secciones = ['publisher-upcoming', 'publisher-recent', 'publisher-books'].map(id => `section[aria-labelledby="${id}"] .catalogue-grid > li a[href*="/recomendaciones/libros/"]`).join(', ');
      for (const href of await page.locator(secciones).evaluateAll(as => as.map(a => new URL(a.href).pathname))) listed.add(href);
      const rel = page.locator('.catalogue-static-pagination a[rel="next"]');
      next = await rel.count() ? new URL(await rel.first().getAttribute('href'), page.url()).href : '';
    }
    assert.equal(listed.size, books.filter(b => publisherSlug(b) === publisher).length, `La ficha del sello ${publisher} lista sus libros`);
  }
  console.log(`PASS ${imported.length} imported books (${sample.length} detail pages in browser), ${new Set(imported.map(b => b.editorial_slug || b.editorial_catalogo_slug)).size} publishers, sitemap disclosure, edition identity, author links, Madrid/DST novelty boundaries`);
} finally { await browser.close(); }
