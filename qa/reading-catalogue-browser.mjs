import { chromium } from 'playwright';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import {readCatalogue, enLaWeb} from './lib/reading-catalogue.mjs';
import {checkCatalogueDateInput} from './lib/catalogue-date-input.mjs';
import {cataloguePageSize} from './lib/reading-catalogue.mjs';
import {librosDelIndice} from './lib/catalogo-indice.mjs';
import { catalogoListo } from './lib/catalogo-listo.mjs';
import { pulsarFlotante } from './lib/flotantes.mjs';
const PAGE_SIZE = cataloguePageSize();

const BASE = process.env.RECOMMENDATIONS_BASE_URL || 'http://127.0.0.1:4173';
const OUT = process.env.RECOMMENDATIONS_ARTIFACT_DIR || '.ci/reading-catalogue';
const publicData = readCatalogue();
const realCount = publicData.libros.filter(enLaWeb).length;
// En el DOM solo están las tarjetas de la página visible: el resto de libros (mismos data-*) sale del índice del catálogo.
const allBooks = librosDelIndice;
await fs.mkdir(OUT, { recursive: true });
const fixturePath = `${OUT}/fixture.json`;
execFileSync(process.env.PYTHON || 'python', ['tests/test-reading-catalogue.py', '--browser-fixture', fixturePath], { stdio: 'inherit' });
const fixture = JSON.parse(await fs.readFile(fixturePath, 'utf8'));
// En móvil (≤900 px) los filtros se pliegan tras «Filtros» (#1004): abrirlos como haría el lector.
// En móvil el panel es un diálogo modal que deja el buscador inerte: el lector lo cierra con «Aplicar» antes de escribir.
const closeFilters = async page => { const apply = page.locator('[data-catalogue-apply]:visible'); if (await apply.count()) await apply.first().click(); };
const openFilters = async page => { const toggle = page.locator('[data-catalogue-refine-toggle]'); if (await toggle.isVisible() && await toggle.getAttribute('aria-expanded') === 'false') await pulsarFlotante(toggle); };
const browser = await chromium.launch({ headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH } : {}) });
// El aviso flotante de la guía (fijo abajo a la izquierda) aparece con retraso y, en runners lentos, intercepta clics
// como «Restablecer» (18/12, #2513 y #2518). Aquí se prueba el catálogo, no la guía (eso es qa/guia-web-browser.mjs):
// cada contexto la aplaza para la sesión, igual que «Ahora no» de una lectora.
const newContextSinGuia = browser.newContext.bind(browser);
browser.newContext = async (...args) => {
  const context = await newContextSinGuia(...args);
  await context.addInitScript(() => { try { sessionStorage.setItem('dp-guia-web-v1:ahora-no', '*'); } catch {} });
  return context;
};
try {
  // Full static discovery and a failed enhancement must never hide books or
  // present a page-sized subset as global search results.
  {
    const context = await browser.newContext({ javaScriptEnabled: false });
    const page = await context.newPage();
    // Sin JS se recorre el catálogo entero siguiendo «Siguiente» (el paginador solo muestra una ventana de números).
    const seen = [];
    for (let url = `${BASE}/recomendaciones/`, hops = 0; url; hops++) {
      assert(hops < 10000, 'cadena Siguiente sin fin');
      await page.goto(url);
      seen.push(...await page.locator('[data-catalogue-book]').evaluateAll(xs => xs.map(x => x.dataset.bookId)));
      assert.equal(await page.locator('link[rel=canonical]').getAttribute('href'), 'https://davidportodiaz.com' + new URL(url).pathname);
      assert(await page.locator('a[data-catalogue-page][aria-label]').count() <= 5);
      assert(await page.locator('form[data-catalogue-jump]').isHidden());
      const next = page.locator('a[data-catalogue-page][rel=next]');
      url = await next.count() ? await next.getAttribute('href').then(h => new URL(h, url).href) : null;
    }
    assert.equal(seen.length, realCount);
    assert.equal(new Set(seen).size, realCount);
    await context.close();
  }
  // Con JS, la caja «Ir a la página» lleva a /pagina/N/ y acota fuera de rango.
  {
    const context = await browser.newContext({ serviceWorkers: 'block' });
    await context.addInitScript(() => { localStorage.setItem('nl-popup-ts', String(Date.now())); });
    const page = await context.newPage();
    const total = Math.ceil(realCount / PAGE_SIZE);
    if (total > 2) {
      await page.goto(`${BASE}/recomendaciones/pagina/2/`);
      const jump = page.locator('form[data-catalogue-jump]');
      await jump.waitFor({ state: 'visible' });
      await jump.locator('input').fill(String(total - 1));
      await Promise.all([page.waitForURL(`**/recomendaciones/pagina/${total - 1}/`), jump.locator('button').click()]);
      await page.evaluate(() => { const i = document.querySelector('form[data-catalogue-jump] input'); i.value = '999999'; i.form.dispatchEvent(new Event('submit', {cancelable: true})); });
      await page.waitForURL(`**/recomendaciones/pagina/${total}/`);
    }
    await context.close();
  }
  for (const fault of ['unavailable', 'stale']) {
    // La descarga llega tras el primer uso, cuando el service worker ya controla la página y sus fetch no pasan por page.route.
    const context = await browser.newContext({ serviceWorkers: 'block' });
    await context.addInitScript(() => { localStorage.setItem('nl-popup-ts', String(Date.now())); });
    const page = await context.newPage();
    let fetched = 0;
    // Este escenario prueba la ruta de respaldo (páginas HTML); con el índice no se descarga la página 2 al filtrar.
    // Con su vista y su resto (índice partido, 26/12): si no, el JS nuevo pinta con la vista y no prueba el respaldo.
    await page.route(/\/recomendaciones\/indice-catalogo(?:-vista|-resto)?\.json/, route => route.abort());
    await page.route('**/recomendaciones/pagina/2/', async route => {
      if (route.request().resourceType() === 'document') return route.continue();
      fetched++;
      if (fault === 'unavailable') return route.fulfill({status:503,contentType:'text/html',body:'Unavailable'});
      const response = await route.fetch();
      return route.fulfill({response,body:(await response.text()).replace(/data-catalogue-version="[^"]+"/, 'data-catalogue-version="old"')});
    });
    await page.goto(`${BASE}/recomendaciones/`, { waitUntil: 'networkidle' });
    // Bajo demanda: sin tocar filtros ni buscador no se descarga el resto del catálogo y la página estática está entera.
    assert.equal(fetched, 0);
    assert.equal(await page.locator('[data-catalogue-book]:visible').count(), Math.min(realCount,PAGE_SIZE));
    await page.locator('[data-filter="q"]').focus();
    await page.waitForFunction(() => document.querySelector('[data-catalogue-count]').textContent.includes('No se pudo'));
    assert(fetched > 0);
    assert(await page.locator('[data-catalogue-filters] fieldset').evaluate(el => el.disabled));
    assert(await page.locator('[data-catalogue-static-pagination]').isVisible());
    assert.equal(await page.locator('[data-catalogue-book]:visible').count(), Math.min(realCount,PAGE_SIZE));
    await page.locator('a[data-catalogue-page]').first().click();
    await page.waitForLoadState('domcontentloaded');
    assert.equal(new URL(page.url()).pathname, '/recomendaciones/pagina/2/');
    assert.equal(await page.locator('[data-reading-catalogue]').count(), 0);
    assert.equal(await page.locator('[data-catalogue-book]').count(), Math.min(realCount - PAGE_SIZE,PAGE_SIZE));
    await context.close();
  }
  // Tras publicar, el navegador puede servir el índice desde caché con la versión anterior y las páginas
  // ya nuevas: se recarga una vez y el catálogo queda completo y filtrable.
  {
    // Sin service worker: la recarga llega tras el primer uso y él la serviría sin pasar por page.route.
    const context = await browser.newContext({ serviceWorkers: 'block' });
    await context.addInitScript(() => { localStorage.setItem('nl-popup-ts', String(Date.now())); });
    const page = await context.newPage();
    let served = 0;
    await page.route('**/assets/reading-market.json', route => route.fulfill({ status: 404, body: '' }));
    const hubHtml = await fs.readFile('recomendaciones/index.html', 'utf8');
    // Las reconfirmadas en el último barrido van sin fecha: la pone ofertas-estado.json.
    const sweep = JSON.parse(await fs.readFile('recomendaciones/ofertas-estado.json', 'utf8')).comprobado;
    const checkedDates = [sweep, ...[...hubHtml.matchAll(/data-offer-checked="(\d{4}-\d{2}-\d{2})"/g)].map(match => match[1])].filter(Boolean).sort((a, b) => a.localeCompare(b));
    assert.ok(checkedDates.length > 0, 'no static offer check dates available');
    const marketClock = new Date(checkedDates.at(-1) + 'T12:00:00Z');
    await page.clock.install({ time: marketClock });
    await page.route('**/recomendaciones/', async route => {
      const response = await route.fetch();
      if (served++) return route.fulfill({ response });
      return route.fulfill({ response, body: (await response.text()).replace(/data-catalogue-version="[^"]+"/, 'data-catalogue-version="cached"') });
    });
    await page.goto(`${BASE}/recomendaciones/`);
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    assert.equal(served, 2);
    // Solo la página visible tiene tarjetas en el DOM (buscador sin 26.125 <li>); el total sale del dato de la raíz.
    assert.equal(await page.locator('[data-catalogue-book]').count(), Math.min(realCount, PAGE_SIZE));
    assert.equal(await page.locator('[data-reading-catalogue]').getAttribute('data-catalogue-total'), String(realCount));
    assert.doesNotMatch(await page.locator('[data-catalogue-count]').innerText(), /No se pudo/);
    // Discount filter over the whole catalogue: 5/10/25/50 % must match the red badges Amazon confirmed (static data only).
    const madrid = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid' }).format(marketClock);
    // Las fichas hidratadas se rellenan al mostrarse: el descuento confirmado se lee de data-format-discounts («formato:%:fecha»).
    // La vista por defecto no muestra los libros sin portada: se esperan solo los demás.
    const best = await allBooks(page).then(books => books.filter(b => !b['no-cover'])).then(books => page.evaluate(([books, today, sweep]) => books.map(card => Math.max(0, ...(card['format-discounts'] || '').split(' ').filter(Boolean).map(x => x.split(':')).filter(([, , d]) => (Date.parse(today) - Date.parse(d || sweep)) / 864e5 <= 3).map(([, pct]) => Number(pct)))), [books, madrid, sweep]));
    // Descuentos vigentes: solo se espera la insignia si alguna ficha tiene uno (> 0). Con el barrido de precios
    // de hace más de 3 días no hay ninguno y entonces no debe verse ninguna (17/12/2026: 30 s de espera en vano).
    // Y solo si la tiene alguna de las tarjetas pintadas: con el catálogo por fecha, la primera página puede no traer ninguna.
    const shownIds = await page.locator('[data-catalogue-book]').evaluateAll(cards => cards.map(c => c.dataset.bookId));
    const shownPct = new Map((await allBooks(page)).filter(b => !b['no-cover']).map((b, i) => [b['book-id'] ?? b.id, best[i]]));
    const anyCurrent = shownIds.some(id => shownPct.get(id) > 0);
    if (anyCurrent) await page.waitForFunction(() => document.querySelector('.catalogue-format__off.is-current'), null, { polling: 250 });
    else console.log(`::warning::Sin descuentos vigentes en la primera página (último barrido de precios: ${sweep}). Aviso, no fallo.`);
    const badges = await page.locator('[data-catalogue-book] .catalogue-format__off.is-current').count();
    if (anyCurrent) assert.ok(badges > 0, 'no discount badges rendered');
    else assert.equal(badges, 0, 'discount badges rendered without any current discount');
    for (const checked of await page.locator('.catalogue-format__off.is-current').evaluateAll((els, s) => els.map(e => e.dataset.offerChecked || s), sweep)) assert.ok((Date.parse(madrid) - Date.parse(checked)) / 864e5 <= 3, `expired badge ${checked}`);
    await page.locator('[data-filter="estado"]').evaluate(el => { el.value = 'todos'; for (const t of ['input', 'change']) el.dispatchEvent(new Event(t, { bubbles: true })); });
    await openFilters(page);
    await page.locator('[data-facet-group="formato"]').evaluate(d => { d.open = true; });
    const discountBox = page.locator('[data-filter="descuento"]');
    // La casilla mira todo el catálogo; las insignias, solo las tarjetas pintadas (24/12/2026: ofertas fuera de la primera página).
    if (!best.some(pct => pct > 0)) {
      // Sin descuentos vigentes la casilla sale desactivada: es lo correcto, no hay nada que filtrar (18/12/2026).
      assert.ok(await discountBox.isDisabled(), 'descuento enabled without any current discount');
    } else {
    await discountBox.check();
    await page.waitForFunction(n => new RegExp('^' + n + ' libros?(?: |$)').test(document.querySelector('[data-catalogue-count]').textContent.replace(/\./g, '')) || (n === 0 && !document.querySelector('[data-catalogue-empty]').hidden), best.filter(pct => pct >= 1).length);
    assert.equal(new URLSearchParams(new URL(page.url()).hash.slice(1)).get('descuento'), '1');
    await discountBox.uncheck();
    // Los enlaces antiguos mantienen sus umbrales aunque el control visible sea una casilla.
    for (const threshold of [5, 10, 25, 50]) {
      await page.evaluate(v => { const hash = new URLSearchParams(location.hash.slice(1)); hash.set('descuento', v); location.hash = hash.toString(); }, String(threshold));
      const expected = best.filter(pct => pct >= threshold).length;
      await page.waitForFunction(n => new RegExp('^' + n + ' libros?(?: |$)').test(document.querySelector('[data-catalogue-count]').textContent.replace(/\./g, '')) || (n === 0 && !document.querySelector('[data-catalogue-empty]').hidden), expected);
      console.log(`descuento >= ${threshold} %: ${expected} libros`);
    }
    }
    // Las ofertas se filtran solo con «Ofertas» (descuento de Amazon); no hay temporadas propias (David, 08/11).
    assert.equal(await page.locator('[data-facet="temporada"], [data-facet="tematica"], [data-facet="contenido"]').count(), 0);
    await context.close();
  }
  for (const width of [320, 390, 768, 1024, 1440]) {
    const context = await browser.newContext({ viewport: { width, height: 1000 }, reducedMotion: 'reduce' });
    // El popup de newsletter se abre por temporizador en /cuaderno/ y tapa el clic en runners lentos.
    await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(`${BASE}/recomendaciones/`);
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    await openFilters(page);
    assert.match(await page.locator('h1').textContent(), /Catálogo/);
    // Solo la página visible tiene tarjetas en el DOM (buscador sin 26.125 <li>); el total sale del dato de la raíz.
    assert.equal(await page.locator('[data-catalogue-book]').count(), Math.min(realCount, PAGE_SIZE));
    assert.equal(await page.locator('[data-reading-catalogue]').getAttribute('data-catalogue-total'), String(realCount));
    assert(await page.locator('[data-catalogue-empty]').isHidden());
    // El menú de sección sale de scripts/build-section-context-nav.py (pre-renderizado; qa/section-context-parity.mjs
    // lo cruza con el JS). Aquí se compara con lo servido, no con una lista copiada que se queda vieja (#2676).
    const servido = await (await fetch(`${BASE}/recomendaciones/`)).text();
    const esperados = await page.evaluate(html => [...new DOMParser().parseFromString(html, 'text/html')
      .querySelectorAll('.section-context__links a')].map(a => a.textContent.trim()), servido);
    assert(esperados.length >= 3 && esperados.includes('Catálogo'), `menú de sección pre-renderizado incompleto: ${esperados}`);
    assert.deepEqual(await page.locator('.section-context__links a').allInnerTexts(), esperados);
    // Con categorías de Amazon (#2686) se elige en cascada, como en Pasajes (22/12): grupo arriba, el camino en chips
    // con × y debajo solo los hijos con libros, en orden alfabético (maqueta 4). Un grupo no marca en bloque sus tipos.
    if (await page.locator('details[data-facet-group="tipo"][data-route-facet]').count()) {
      // Tipo, Género y Subgénero también en el panel (David, 23/12): las mismas casillas que la cascada, no ocultas.
      for (const k of ['tipo', 'gen', 'sub']) {
        assert(await page.locator(`details[data-facet-group="${k}"][data-route-facet]`).evaluate(d => !d.hidden && !d.hasAttribute('data-facet-offstage')), `El panel enseña ${k}`);
      }
      // En pantallas estrechas el panel de filtros es un diálogo modal que tapa la fila de grupos: se cierra para elegir.
      const refine = page.locator('[data-catalogue-refine-toggle]');
      if (await refine.isVisible() && await refine.getAttribute('aria-expanded') === 'true') await page.keyboard.press('Escape');
      await page.waitForFunction(() => !document.querySelector('[data-catalogue-refine][open]') || !matchMedia('(max-width:900px)').matches);
      // Maqueta 4 (David, 23/12): como mucho 8 grupos fijos arriba y en su orden (los que tienen libros en la página).
      const ORDEN_GRUPOS = ['Novela', 'Cómic y manga', 'Infantil y juvenil', 'Historia y ensayo', 'Salud y crecimiento', 'Cocina', 'Ocio y viajes', 'Estudio y trabajo'];
      const grupos = await page.locator('.catalogue-show-only--grandes label span').allTextContents();
      assert(grupos.length <= 8 && grupos.every(g => ORDEN_GRUPOS.includes(g)), `Fila de arriba con los 8 grupos fijos: ${grupos.join(', ')}`);
      assert.deepEqual(grupos, ORDEN_GRUPOS.filter(g => grupos.includes(g)), 'Los grupos de arriba van en su orden fijo');
      // Fila 004 (jefe 24/12, por delegación de David): sin scroll lateral, como mucho 2 líneas y «Ver todas» al final,
      // siempre visible, que abre la hoja con las categorías que tienen página (enlaces <a href>, 2 columnas en móvil); Escape la cierra.
      const fila = await page.locator('.catalogue-show-only--grandes').evaluate(row => {
        const vis = [...row.querySelectorAll('.catalogue-show-only__item')].filter(e => !e.hidden && e.offsetParent);
        const r = row.getBoundingClientRect(), all = row.querySelector('.catalogue-show-only__all');
        const a = all?.getBoundingClientRect();
        return {scroll: row.scrollWidth > row.clientWidth + 1, lineas: new Set(vis.map(e => Math.round(e.getBoundingClientRect().top))).size,
          ultima: vis.at(-1) === all, dentro: Boolean(a && a.height && a.bottom <= r.bottom + 0.5 && a.right <= r.right + 0.5)};
      });
      assert(!fila.scroll, 'La fila de grupos no tiene scroll lateral');
      assert(fila.lineas <= 2, `La fila de grupos ocupa como mucho 2 líneas (${fila.lineas})`);
      assert(fila.ultima && fila.dentro, '«Ver todas» es el último chip y se ve entero');
      await page.locator('.catalogue-show-only__all').click();
      const hoja = page.locator('.genres-sheet[open]');
      await hoja.waitFor();
      assert(await hoja.locator('.genres-sheet__grid a[href^="/recomendaciones/categorias/"]').count() > 10, 'La hoja enseña las categorías como enlaces');
      if ((page.viewportSize()?.width || 0) < 700) {
        assert.equal(await hoja.locator('.genres-sheet__grid').evaluate(g => getComputedStyle(g).gridTemplateColumns.split(' ').length), 2, 'Hoja de categorías en 2 columnas en móvil');
      }
      await page.keyboard.press('Escape');
      await page.waitForFunction(() => !document.querySelector('.genres-sheet[open]'));
      const grande = page.locator('.catalogue-show-only--grandes label:not(.is-empty)').first();
      const grupoElegido = (await grande.locator('span').textContent()).trim();
      // El camino sale en el mismo toque, sin esperar a contar los libros (24/12): si tarda, se vuelve a tocar.
      assert.equal(await grande.locator('input').evaluate(i => { i.click(); return document.querySelectorAll('.catalogue-cascade__chip').length; }), 1, 'El grupo elegido se ve en el mismo toque');
      await page.waitForFunction(() => document.querySelectorAll('.catalogue-cascade__chip').length === 1 && !document.querySelector('[data-reading-catalogue]').dataset.facetsPending);
      assert(await page.locator('.catalogue-show-only--grandes').isHidden(), 'Con un grupo elegido la fila de grupos deja sitio al camino');
      assert.equal(await page.locator('input[data-facet="tipo"]:checked').count(), 0, 'Elegir un grupo no marca sus tipos');
      // Dos toques seguidos en la × quitan la categoría y nada más: el segundo caía en la fila de grupos y volvía a
      // marcar una (David, 24/12). Y lo que el panel abrió solo se cierra con ella.
      const equis = await page.locator('.catalogue-cascade__chip').first().boundingBox();
      for (const espera of [150, 900]) { await page.mouse.click(equis.x + equis.width - 14, equis.y + equis.height / 2); await page.waitForTimeout(espera); }
      assert.equal(await page.locator('.catalogue-cascade__chip').count(), 0, 'Dos toques seguidos en la × no eligen otra categoría');
      assert.deepEqual(await page.locator('[data-facet-group="gen"], [data-facet-group="sub"]').evaluateAll(ds => ds.map(d => d.open)), [false, false], 'Sin categoría, Género y Subgénero no se quedan desplegados');
      await grande.click();
      await page.waitForFunction(() => document.querySelectorAll('.catalogue-cascade__chip').length === 1 && !document.querySelector('[data-reading-catalogue]').dataset.facetsPending);
      const kidCounts = async () => page.locator('.catalogue-cascade__kid:not([data-route-sibling]) small').evaluateAll(xs => xs.map(x => Number(x.textContent.replace(/\D/g, ''))));
      const kidNames = async () => page.locator('.catalogue-cascade__kid:not([data-route-sibling])').evaluateAll(xs => xs.map(x => x.firstChild.textContent.trim()));
      const first = await kidCounts();
      assert(first.length > 0 && first.every(n => n > 0), 'Debajo del grupo hay hijos con libros');
      const names = await kidNames();
      if (await page.locator('.catalogue-cascade__more').count() === 0) {
        assert.deepEqual(names, [...names].sort((x, y) => x.localeCompare(y, 'es')), 'Los hijos van en orden alfabético (maqueta 4)');
      }
      // Novela ofrece también Poesía y Teatro (tipos de su grupo): elegir uno deja el camino Novela › Poesía.
      const hermano = page.locator('.catalogue-cascade__kid[data-route-sibling]').first();
      if (await hermano.count()) {
        const nombre = (await hermano.evaluate(x => x.firstChild.textContent)).trim();
        await hermano.click();
        await page.waitForFunction(() => document.querySelectorAll('.catalogue-cascade__chip').length === 2 && !document.querySelector('[data-reading-catalogue]').dataset.facetsPending);
        const camino = await page.locator('.catalogue-cascade__chip span:first-child').allTextContents();
        assert.deepEqual(camino, [grupoElegido, nombre], 'El camino de Poesía/Teatro empieza por su grupo');
        assert(await page.locator('.catalogue-cascade__kid').count() > 0, 'Debajo de Poesía/Teatro salen sus géneros');
        // Quitar Poesía/Teatro vuelve a su grupo, no a todo el catálogo (David, 22/12; QA en producción 24/12).
        await page.locator('.catalogue-cascade__chip').last().click();
        await page.waitForFunction(() => document.querySelectorAll('.catalogue-cascade__chip').length === 1 && !document.querySelector('[data-reading-catalogue]').dataset.facetsPending);
        assert.deepEqual(await page.locator('.catalogue-cascade__chip span:first-child').allTextContents(), [grupoElegido], 'Quitar Poesía/Teatro vuelve a su grupo');
      }
      // Atrás y Adelante recorren los pasos de la cascada sin salir de la página (antes era replaceState: Atrás salía).
      const pasoGrupo = page.url();
      await page.locator('.catalogue-cascade__kid:not([data-route-sibling])').first().click();
      await page.waitForFunction(() => document.querySelectorAll('.catalogue-cascade__chip').length === 2 && !document.querySelector('[data-reading-catalogue]').dataset.facetsPending);
      const pasoHijo = page.url();
      assert.notEqual(pasoHijo, pasoGrupo, 'La URL refleja el hijo elegido');
      await page.goBack();
      await page.waitForFunction(() => document.querySelectorAll('.catalogue-cascade__chip').length === 1 && !document.querySelector('[data-reading-catalogue]').dataset.facetsPending);
      assert.equal(page.url(), pasoGrupo, 'Atrás vuelve al grupo');
      await page.goForward();
      await page.waitForFunction(() => document.querySelectorAll('.catalogue-cascade__chip').length === 2 && !document.querySelector('[data-reading-catalogue]').dataset.facetsPending);
      assert.equal(page.url(), pasoHijo, 'Adelante vuelve al hijo');
      await page.locator('.catalogue-cascade__chip').last().click();
      await page.waitForFunction(() => document.querySelectorAll('.catalogue-cascade__chip').length === 1 && !document.querySelector('[data-reading-catalogue]').dataset.facetsPending);
      await page.locator('.catalogue-cascade__kid').first().click();
      await page.waitForFunction(() => document.querySelectorAll('.catalogue-cascade__chip').length === 2 && !document.querySelector('[data-reading-catalogue]').dataset.facetsPending);
      assert.equal(await page.locator('[data-catalogue-active] .catalogue-chip').count(), 0, 'El camino no se repite en la barra de filtros activos');
      await page.locator('.catalogue-cascade__chip').first().click();
      await page.waitForFunction(() => !document.querySelector('.catalogue-cascade__chip'));
      assert.equal(await page.locator('input[data-facet]:checked').count(), 0, 'Quitar el grupo quita lo que cuelga de él');
      assert(await page.locator('.catalogue-show-only--grandes').isVisible());
      await page.waitForFunction(([n, size]) => document.querySelectorAll('[data-catalogue-book]:not([hidden])').length === Math.min(n,size), [realCount, PAGE_SIZE]);
      await openFilters(page);
    } else {
    await page.locator('details[data-facet-group="genero"]').evaluate(d => { d.open = true; });
    // Solo se ofrecen categorías con libros publicados: ninguna casilla muerta.
    const offered = await page.locator('input[data-facet="genero"]').evaluateAll(xs => xs.map(x => x.value));
    const counts = (await allBooks(page)).map(x => x.categories || '').join(' ').split(/\s+/);
    // «Sin género indicado» y «Sin edad indicada» son valores de reserva permanentes: existen aunque hoy no quede ningún libro sin esa faceta.
    assert.deepEqual(offered.filter(v => !counts.includes(v) && !['sin-genero', 'sin-edad'].includes(v)), [], 'Categorías ofrecidas sin libros');
    // Romantasy (romance + fantasía) se deriva y aparece en cuanto hay libros de ambos géneros.
    assert.equal(await page.locator('input[data-facet="genero"][value="romantasy"]').count(), counts.includes('romantasy') ? 1 : 0);
    // Con un tipo de libro elegido, los géneros sin resultados bajan al final y quedan desactivados.
    await page.locator('input[data-facet="grupo"][value="novela"]').check();
    // Los recuentos de facetas se pintan un frame después de los resultados (INP): esperar a que terminen.
    await page.waitForFunction(() => !document.querySelector('[data-facets-pending]'));
    // Los géneros van agrupados bajo su tipo de libro (#2607): las vacías bajan al final de su sección.
    const genreState = await page.locator('details[data-facet-group="genero"] input[data-facet]').evaluateAll(xs => xs.map(x => ({off: x.disabled, s: x.closest('[data-section]')?.dataset.section || ''})));
    const bySection = new Map();
    for (const g of genreState) bySection.set(g.s, [...(bySection.get(g.s) || []), g]);
    assert(genreState.some(g => g.off) && genreState.some(g => !g.off), 'Con un tipo elegido hay géneros con y sin resultados');
    for (const [s, gs] of bySection) { const i = gs.findIndex(g => g.off); assert(i < 0 || gs.slice(i).every(g => g.off), `Las opciones vacías van al final de su sección (${s || 'sin sección'})`); }
    await page.locator('input[data-facet="grupo"][value="novela"]').uncheck();
    await page.locator('input[data-facet="grupo"][value="cocina"]').check();
    await page.getByRole('button', { name: 'Restablecer' }).click();
    assert.equal(await page.locator('input[data-facet]:checked').count(), 0);
    await page.waitForFunction(([n, size]) => document.querySelectorAll('[data-catalogue-book]:not([hidden])').length === Math.min(n,size), [realCount, PAGE_SIZE]);
    }
    assert.equal(await page.locator('[data-catalogue-book]:visible').count(), Math.min(realCount,PAGE_SIZE));
    await page.locator('[data-catalogue-filters] button[type="submit"]').focus();
    await page.keyboard.press('Enter');
    assert.equal(await page.locator('[data-catalogue-book]:visible').count(), Math.min(realCount,PAGE_SIZE));
    await page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth + 1);
    await page.evaluate(() => { document.activeElement?.blur(); window.scrollTo({ top: 0, behavior: 'instant' }); });
    // Reintenta el scroll dentro de la espera: carga perezosa o anclaje de scroll pueden recolocarlo y scrollY puede quedar fraccional.
    await page.waitForFunction(() => { if (Math.round(window.scrollY) > 1) window.scrollTo({ top: 0, behavior: 'instant' }); return Math.round(window.scrollY) <= 1; }, null, { polling: 100 });
    await page.screenshot({ path: `${OUT}/catalogue-${width}.png`, fullPage: true });
    await page.goto(`${BASE}/cuaderno/`);
    assert.equal(await page.locator('.cuaderno-feature h2 a, .cuaderno-entry h3 a').count(), 8);
    // On mobile the reachable link lives in a closed footer <details>: open it as a reader would.
    await page.locator('footer.site-footer details.ft-group').filter({ has: page.locator('a[href="/recomendaciones/"]') }).first().locator('summary').click();
    await page.getByRole('link', { name: 'Libros recomendados', exact: true }).first().click();
    assert.equal(new URL(page.url()).pathname, '/recomendaciones/');
    assert.deepEqual(errors, []);
    await context.close();
  }
  // ISBN-13 con separadores: mismas fichas y conservación de la consulta original.
  {
    const context = await browser.newContext({ viewport: { width: 390, height: 900 } });
    const page = await context.newPage();
    await page.goto(`${BASE}/recomendaciones/`);
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    const query = page.locator('[data-filter="q"]');
    const setQuery = async value => {
      await query.fill(value);
      await page.waitForFunction(q => new URLSearchParams(location.hash.slice(1)).get('q') === q, value);
      await catalogoListo(page); // la dirección cambia antes que la lista: la anterior sigue atenuada hasta la nueva
    };
    const visibleIds = () => page.locator('[data-catalogue-book]:visible').evaluateAll(nodes => nodes.map(node => node.dataset.bookId).sort());
    await setQuery('9791388092268');
    const expected = await visibleIds();
    assert(expected.includes('isbn-9791388092268'), 'El ISBN original debe encontrar Ponte fino');
    for (const value of ['979-13-8809-226-8', '979 13 8809 226 8', 'ISBN 979-13-8809-226-8', 'ISBN-13: 979-13-8809-226-8']) {
      await setQuery(value);
      assert.deepEqual(await visibleIds(), expected, `Resultados distintos para ${value}`);
    }
    const persisted = 'ISBN 979-13-8809-226-8';
    await setQuery(persisted);
    assert.equal(new URLSearchParams(new URL(page.url()).hash.slice(1)).get('q'), persisted);
    await page.reload();
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    await catalogoListo(page);
    assert.equal(await query.inputValue(), persisted);
    assert.deepEqual(await visibleIds(), expected);
    for (const prefix of ['979-13-8809', '9791388092']) {
      await setQuery(prefix);
      assert((await visibleIds()).includes('isbn-9791388092268'), `El prefijo ${prefix} debe encontrar Ponte fino`);
    }
    await setQuery('9790000000000');
    assert.deepEqual(await visibleIds(), []);
    assert(await page.locator('[data-catalogue-empty]').isVisible());
    await setQuery('1984');
    assert((await visibleIds()).includes('isbn-9788491058298'));
    await setQuery('La hipótesis más peligrosa');
    const accented = await visibleIds();
    assert(accented.includes('isbn-9791387846008'));
    await setQuery('La hipotesis mas peligrosa');
    assert.deepEqual(await visibleIds(), accented);
    await setQuery('Martín Berasategui');
    const author = await visibleIds();
    assert(author.includes('isbn-9791388092268'));
    await setQuery('Martin Berasategui');
    assert.deepEqual(await visibleIds(), author);
    const multipleAuthors = publicData.libros.find(b => enLaWeb(b) && b.autores.length > 1);
    assert(multipleAuthors, 'Debe probarse una ficha con varios autores');
    await setQuery(multipleAuthors.autores.join(' '));
    assert((await visibleIds()).includes(multipleAuthors.id), 'La búsqueda debe conservar todos los autores sin duplicarlos en data-search');
    await setQuery(multipleAuthors.autores.join(', '));
    assert((await visibleIds()).includes(multipleAuthors.id), 'Las comas entre autores no deben impedir la búsqueda');
    await context.close();
  }
  // Libro real de la carga automática (sin libros hechos a mano): mismo componente de compra que los demás.
  {
    const context = await browser.newContext({ viewport: { width: 390, height: 900 } });
    const page = await context.newPage();
    await page.goto(`${BASE}/recomendaciones/libros/coraline-edicion-ilustrada-coleccion-salamandra-middle-grade-9788418637032/`);
    // Homónimo: el H1 añade el autor en su propia línea; textContent lee el texto, no la maquetación.
    assert.match((await page.locator('main h1').textContent()).trim(), /^Coraline( · .+)?$/);
    await page.locator('.catalogue-book-cover, .pcover').first().evaluate(el => (el.decode ? el.decode() : null));
    const coverLink = page.locator('.catalogue-cover-panel > a');
    assert((await page.locator('a[data-purchase-format]').evaluateAll(as => as.map(a => a.getAttribute('href')))).includes(await coverLink.getAttribute('href')), 'la portada lleva a uno de los formatos de compra');
    assert.match(await coverLink.getAttribute('rel'), /sponsored/);
    await coverLink.focus();
    assert(await coverLink.evaluate(a => a === document.activeElement));
    assert(await page.locator('[data-purchase-format]').count() >= 1);
    assert.equal(await page.locator('audio,[data-catalogue-speak],.catalogue-fragment').count(), 0, 'No non-scalable audio or sample UI');
    const reviews = page.locator('details').filter({ has: page.locator('summary', { hasText: 'Opiniones y referencias externas' }) });
    if (await reviews.count()) { // solo las fichas con opiniones lo tienen: cerrado de inicio y abre al pulsar
      assert.equal(await reviews.getAttribute('open'), null);
      await reviews.locator('summary').click();
      assert(await reviews.locator('a').first().isVisible());
    }
    assert(!/Voz sintética|Esta comprobación no implica|compras adscritas/.test(await page.locator('main').innerText()));
    await page.screenshot({ path: `${OUT}/ficha-mobile.png`, fullPage: true });
    await context.close();
  }
  // Large text and custom spacing must preserve all content on narrow screens.
  for (const width of [320, 390, 768]) {
    const context = await browser.newContext({ viewport: { width, height: 900 }, reducedMotion: 'reduce' });
    const page = await context.newPage();
    for (const route of ['/recomendaciones/', '/recomendaciones/libros/coraline-edicion-ilustrada-coleccion-salamandra-middle-grade-9788418637032/', '/recomendaciones/autores/neil-gaiman/']) {
      for (const css of ['html{font-size:200%!important}', '*{line-height:1.5!important;letter-spacing:.12em!important;word-spacing:.16em!important}p{margin-bottom:2em!important}', 'html{font-size:200%!important}*{line-height:1.5!important;letter-spacing:.12em!important;word-spacing:.16em!important}p{margin-bottom:2em!important}']) {
        await page.goto(`${BASE}${route}`);
        await page.addStyleTag({ content: css });
        await page.evaluate(() => document.fonts.ready);
        const overflow = await page.locator('main *').evaluateAll(nodes => nodes.flatMap(node => {
          const r = node.getBoundingClientRect(), s = getComputedStyle(node);
          // Un carrusel (contenedor con scroll horizontal propio que sí cabe) deja su
          // contenido alcanzable: lo que vigila esta prueba es que se salga de él.
          for (let a = node.parentElement; a && a !== document.body; a = a.parentElement) {
            const as = getComputedStyle(a);
            // Lo mismo una línea recortada a propósito con puntos suspensivos (autor de la tarjeta, «Tarjetas iguales»
            // #2779, aprobado por David): el texto se corta dentro de su caja, que sí cabe; la ficha lo da entero.
            if (/auto|scroll/.test(as.overflowX) || (/hidden|clip/.test(as.overflowX) && as.textOverflow === 'ellipsis')) {
              const ar = a.getBoundingClientRect();
              if (ar.right <= innerWidth + 1 && ar.left >= -1) return [];
            }
          }
          return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && (r.right > innerWidth + 1 || r.left < -1) ? [{ tag: node.tagName, class: node.className, right: r.right, left: r.left }] : [];
        }));
        assert.deepEqual(overflow, [], `${route} @ ${width}: ${css}`);
      }
    }
    await context.close();
  }
  // Rendered data uses intercepted, isolated fixtures; no synthetic books on the site.
  const context = await browser.newContext({ viewport: { width: 390, height: 900 }, reducedMotion: 'reduce' });
  await context.route('**/recomendaciones/', route => route.fulfill({ contentType: 'text/html; charset=utf-8', body: fixture.hub }));
  await context.route('**/recomendaciones/libros/contrato-uno/', route => route.fulfill({ contentType: 'text/html; charset=utf-8', body: fixture.book }));
  await context.route('**/assets/reading-covers/*.png', route => route.fulfill({ contentType: 'image/png', body: Buffer.from(fixture.cover, 'base64') }));
  const page = await context.newPage();
  await page.clock.install({ time: new Date('2026-10-20T12:00:00Z') });
  await page.goto(`${BASE}/recomendaciones/`);
  assert.equal(await page.locator('[data-catalogue-book]:visible').count(), 2);
  await openFilters(page);
  await page.locator('details[data-facet-group="genero"]').evaluate(d => { d.open = true; }); await page.locator('input[data-facet="genero"][value="romantasy"]').check();
  assert.equal(await page.locator('[data-catalogue-book]:visible').count(), 1);
  const href = await page.locator('[data-catalogue-book]:visible .catalogue-card__ficha').getAttribute('href');
  await page.locator('input[data-facet="genero"][value="romantasy"]').uncheck(); await page.locator('input[data-facet="genero"][value="fantasia"]').check();
  assert.equal(await page.locator('[data-catalogue-book]:visible .catalogue-card__ficha').getAttribute('href'), href);
  await closeFilters(page);
  await page.locator('[data-filter="q"]').fill('TITULO');
  await page.locator('[data-filter="q"]').press('Enter');
  assert.equal(await page.locator('[data-catalogue-book]:visible').count(), 1);
  await page.reload();
  assert.equal(await page.locator('[data-filter="q"]').inputValue(), 'TITULO');
  await openFilters(page);
  await page.getByRole('button', { name: 'Restablecer' }).click();
  // «Novedades» se quitó (09/11): un enlace antiguo #novedad=180 equivale a «Publicado desde» hace 180 días.
  assert.equal(await page.locator('[data-filter="novedad"]').count(), 0);
  await page.goto('about:blank'); await page.goto(`${BASE}/recomendaciones/#novedad=180`);
  await page.waitForFunction(() => document.querySelector('[data-filter="desde"]').value !== '');
  assert.equal(await page.locator('[data-catalogue-book]:visible').count(), 1);
  // Resumen de filtros: etiqueta con ×, «Eliminar filtros» junto al recuento y «Eliminar todos».
  assert.match(await page.locator('.catalogue-chip').first().innerText(), /^Publicado desde \d\d\/\d\d\/\d{4}/);
  assert(await page.locator('[data-catalogue-clear]').isVisible());
  await page.locator('.catalogue-chip').first().click();
  assert.equal(await page.locator('[data-filter="desde"]').inputValue(), '');
  assert.equal(await page.locator('[data-catalogue-active]').isVisible(), false);
  assert.equal(await page.locator('[data-catalogue-clear]').isVisible(), false);
  await openFilters(page);
  // Mismo contrato de entrada en escritorio y en el panel móvil, con fixture aislada.
  for (const width of [1440, 390]) {
    await page.setViewportSize({width, height: 1000});
    await openFilters(page);
    await checkCatalogueDateInput(page);
  }
  await page.locator('[data-panel-section="paginas"]').evaluate(d => { d.open = true; });
  // Las extensiones sin libros están desactivadas: se elige la primera que tenga alguno.
  assert((await page.locator('[data-filter="paginas"] option:not([value=""]):not(:disabled)').count()) > 0, 'el filtro de páginas nunca se queda sin opciones activas'); // fixture sin páginas: nada que discriminar
  await page.locator('[data-filter="paginas"]').selectOption(await page.locator('[data-filter="paginas"] option:not([value=""]):not(:disabled)').first().getAttribute('value'));
  await closeFilters(page);
  await page.locator('[data-filter="q"]').fill('a');
  // Solo las etiquetas de filtros activos: con 0 resultados, las sugerencias «Quitar…» también son .catalogue-chip.
  assert.equal(await page.locator('[data-catalogue-active] .catalogue-chip').count(), 2);
  await page.getByRole('button', { name: 'Eliminar todos', exact: true }).click();
  assert.equal(await page.locator('[data-catalogue-active] .catalogue-chip').count(), 0);
  assert.equal(await page.locator('[data-filter="paginas"]').inputValue(), '');
  await openFilters(page);
  await page.getByRole('button', { name: 'Restablecer' }).click();
  await closeFilters(page);
  await page.locator('[data-filter="q"]').fill('zzzz');
  // Escritura seguida (<180 ms) se aplaza un instante para no repintar a cada tecla: esperar al resultado.
  await page.locator('[data-catalogue-empty]').waitFor({ state: 'visible' });
  assert.equal(await page.locator('[data-catalogue-book]:visible').count(), 0);
  assert(await page.locator('[data-catalogue-empty]').isVisible());
  await page.goto(`${BASE}${href}`);
  assert.equal(await page.locator('link[rel="canonical"]').getAttribute('href'), `https://davidportodiaz.com${href}`);
  assert.equal(await page.locator('main h1').innerText(), 'Título de prueba técnica');
  await page.locator('.catalogue-book-cover, .pcover').first().evaluate(el => (el.decode ? el.decode() : null));
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  await page.screenshot({ path: `${OUT}/book-fixture-mobile.png`, fullPage: true });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({ path: `${OUT}/book-fixture-desktop.png`, fullPage: true });
  await page.reload();
  assert.equal(await page.locator('[data-catalogue-speak],audio,.catalogue-fragment').count(),0);
  await context.close();
  const nojs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 900 } });
  const staticPage = await nojs.newPage();
  await staticPage.goto(`${BASE}/recomendaciones/`);
  assert(await staticPage.locator('[data-catalogue-book] h3 a').first().isVisible());
  assert(await staticPage.locator('input[data-facet="genero"]').first().isDisabled());
  await nojs.route('**/recomendaciones/', route => route.fulfill({ contentType: 'text/html; charset=utf-8', body: fixture.hub }));
  await staticPage.reload();
  assert.equal(await staticPage.locator('[data-catalogue-book]').count(), 2);
  assert.equal(await staticPage.locator('[data-catalogue-book] .catalogue-card__ficha').first().getAttribute('href'), href);
  await nojs.close();
  console.log('PASS catálogo navegador: 5 tamaños, vacío real, filtros combinados, URL única, teclado, novedades, fichas y sin JS.');
} finally {
  await browser.close();
}
