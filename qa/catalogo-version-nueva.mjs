// Una publicación con el catálogo abierto no recarga la página ni pierde el filtro (David, 29/12: «pulsas en Novela, se
// queda recargando, parece que carga pero vuelve atrás»). La web se publica varias veces al día: la página abierta, o el
// HTML a medio propagar, se encuentra datos de otra versión. Cuatro recorridos, cada uno en su pestaña:
//   html-viejo  HTML de la versión anterior con los datos ya nuevos; se pulsa «Novela» con la página cargada.
//   al-abrir    lo mismo, pulsando nada más pintarse.
//   publicada   se publica otra versión con el catálogo ya filtrado; se busca y se vuelve a filtrar.
//   sin-textos  lo mismo, buscando antes de que hayan llegado los textos: son ellos los que descubren la versión nueva y
//               la búsqueda se quedaba sin llegar a la dirección (30/12; en Actions caducaba según lo rápido que fuera).
// En todos: un solo documento cargado, el filtro en la dirección, el recuento de los datos y ni un paso por «sin filtrar».
// Uso: QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogo-version-nueva.mjs   (QA_CHANNEL=msedge en local)
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const { chromium } = createRequire(pathToFileURL(process.cwd() + '/').href)('playwright');
const HUB = (process.env.QA_ORIGIN || 'https://davidportodiaz.com') + '/recomendaciones/';
const OLD = '0'.repeat(16), NEW = 'f'.repeat(16), PUBLISHED = new Set(['publicada', 'sin-textos']);

const settled = page => page.waitForFunction(() => {
  const r = document.querySelector('[data-reading-catalogue]');
  return r.dataset.catalogueReady === 'true' && !r.dataset.facetsPending && !r.dataset.cataloguePainting && !r.classList.contains('catalogue-is-loading');
}, null, { timeout: 60000 });
const state = page => page.evaluate(() => {
  const r = document.querySelector('[data-reading-catalogue]');
  return { version: r.dataset.catalogueVersion, hash: location.hash, recuento: r.querySelector('[data-catalogue-count]').textContent.trim(), tarjetas: [...r.querySelectorAll('.catalogue-grid > li:not([hidden])')].map(li => li.dataset.bookId) };
});
const novela = page => page.locator('.catalogue-show-only--grandes label:visible').filter({ hasText: /^\s*Novela/ }).first().click({ timeout: 20000 });

async function open(browser, mode) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: 'es-ES', serviceWorkers: 'block' });
  const page = await context.newPage(), run = { page, context, documents: 0, published: false, errors: [] };
  let real = '';
  page.on('pageerror', e => run.errors.push(e.message));
  if (mode) await page.route(u => u.pathname.startsWith('/recomendaciones/') && /(\/|\.json)$/.test(u.pathname), async route => {
    const request = route.request(), isDocument = request.resourceType() === 'document', isHtml = new URL(request.url()).pathname.endsWith('/');
    if (isDocument) run.documents++;
    if (mode === 'sin-textos' && !run.published && request.url().includes('/indice-textos.json')) return route.abort().catch(() => {});
    const first = isDocument && run.documents === 1;
    try {
      const response = await route.fetch();
      let body = await response.text();
      if (isHtml) real = body.match(/data-catalogue-version="([0-9a-f]+)"/)?.[1] || real;
      if (PUBLISHED.has(mode)) { if (run.published) body = body.replaceAll(real, NEW); }
      else if (first) body = body.replace(/(data-catalogue-version=")[0-9a-f]+/, '$1' + OLD);
      await route.fulfill({ response, body });
    } catch { await route.abort().catch(() => {}); } // pestaña cerrada con la petición a medias
  });
  // Cada recuento que se llega a ver, para cazar el «vuelve atrás».
  await page.addInitScript(() => {
    const seen = window.__seen = [];
    const look = () => {
      const text = document.querySelector('[data-reading-catalogue] [data-catalogue-count]')?.textContent.trim();
      if (text && seen.at(-1) !== text) seen.push(text);
      requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  });
  await page.goto(HUB, { waitUntil: mode === 'al-abrir' ? 'domcontentloaded' : 'load', timeout: 60000 });
  return run;
}
const seenSince = page => page.evaluate(() => window.__seen.splice(0));

const browser = await chromium.launch({ channel: process.env.QA_CHANNEL || undefined });
try {
  const base = await open(browser, '');
  const [all] = await seenSince(base.page).then(list => list.length ? list : state(base.page).then(s => [s.recuento]));
  await novela(base.page); await settled(base.page);
  const wanted = await state(base.page);
  assert.equal(wanted.hash, '#grande=novela');
  assert.notEqual(wanted.recuento, all, 'Novela tiene que acotar el catálogo');
  await base.context.close();

  const check = async (mode, run) => {
    const now = await state(run.page);
    assert.equal(run.documents, 1, `${mode}: la página se ha recargado`);
    assert.deepEqual([now.hash, now.recuento, now.tarjetas], [wanted.hash, wanted.recuento, wanted.tarjetas], `${mode}: Novela no queda como en una visita normal`);
    assert.deepEqual(run.errors, [], `${mode}: errores de JavaScript`);
    return now;
  };
  await Promise.all((process.env.QA_MODOS?.split(',') || ['html-viejo', 'al-abrir', 'publicada', 'sin-textos']).map(async mode => {
    const run = await open(browser, mode), { page } = run;
    if (mode !== 'al-abrir') await page.waitForTimeout(500);
    await seenSince(page);
    await novela(page); await settled(page);
    await check(mode, run);
    const seen = await seenSince(page), at = seen.indexOf(wanted.recuento);
    assert.ok(at >= 0 && seen.slice(at).every(text => text === wanted.recuento), `${mode}: el recuento va y vuelve: ${seen.join(' → ')}`);
    if (PUBLISHED.has(mode)) {
      run.published = true;
      const search = page.locator('[data-filter="q"]').first();
      await search.fill('quijote');
      await page.waitForFunction(version => document.querySelector('[data-reading-catalogue]').dataset.catalogueVersion === version, NEW, { timeout: 60000 });
      await page.waitForFunction(() => /q=quijote/.test(location.hash), null, { timeout: 60000 });
      await settled(page);
      const found = await state(page);
      assert.match(found.recuento, /^\d/, `${mode}: la búsqueda termina con un recuento`);
      assert.notEqual(found.recuento, wanted.recuento);
      await search.fill('');
      await page.waitForFunction(() => location.hash === '#grande=novela', null, { timeout: 30000 });
      await settled(page);
      assert.equal((await check(mode, run)).version, NEW, 'la página no ha adoptado la versión nueva');
    }
    await run.context.close();
    console.log('ok', mode);
  }));
} finally { await browser.close(); }
