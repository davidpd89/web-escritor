// Vistas del catálogo (N4, 09/12): «Ya publicados · Novedades · 7 días · Próximos · Todos» como enlaces con
// aria-current. Con el catálogo real generado: la vista de novedades solo enseña libros con fecha exacta entre hoy-6 y
// hoy (Madrid), de la más reciente a la más antigua; cambiar de vista conserva los demás filtros, no salta arriba,
// deja historial (Atrás vuelve) y no desborda en móvil. Entrar en Novedades ordena de la más reciente a la más
// antigua; «Ya publicados» con una búsqueda activa deja fuera los próximos. Un navegador fuera de España (UTC+14)
// ve la misma semana de Madrid.
import {chromium} from 'playwright';
import assert from 'node:assert/strict';

const base = process.env.RECOMMENDATIONS_BASE_URL || 'http://127.0.0.1:4173';
const browser = await chromium.launch({headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? {executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH} : {})});
const today = new Intl.DateTimeFormat('sv-SE', {timeZone: 'Europe/Madrid'}).format(new Date());
const dayMs = 86400000, since = new Date(Date.parse(today + 'T00:00:00Z') - 6 * dayMs).toISOString().slice(0, 10);
const results = [];

const visible = page => page.$$eval('.catalogue-grid > [data-catalogue-book]:not([hidden])', cards => cards.map(card => ({
  id: card.dataset.bookId, published: card.dataset.published || '', month: card.dataset.publishedMonth || '', year: card.dataset.year || ''})));
const current = page => page.$$eval('[data-catalogue-view][aria-current]', links => links.map(a => a.dataset.catalogueView));
// El catálogo hidrata al primer toque de un control (pointerdown/focusin/keydown) o con hash; selectOption no lo
// dispara: se hace como una persona (foco en «Ordenar por») y se espera a data-catalogue-ready.
const ready = async page => {
  await page.waitForFunction(() => !document.querySelector('[data-filter="estado"]')?.disabled && /\d/.test(document.querySelector('[data-catalogue-count]')?.textContent || ''), null, {timeout: 60000});
  await page.locator('[data-filter="orden"]').dispatchEvent('focusin');
  await page.waitForSelector('[data-reading-catalogue][data-catalogue-ready]', {state: 'attached', timeout: 60000});
};

try {
  for (const [viewport, timezoneId] of [[{width: 1280, height: 900}, 'Europe/Madrid'], [{width: 390, height: 844}, 'Europe/Madrid'], [{width: 320, height: 640}, 'Pacific/Kiritimati']]) {
    const label = `${viewport.width}px ${timezoneId}`;
    const context = await browser.newContext({viewport, reducedMotion: 'reduce', timezoneId});
    await context.addInitScript(() => localStorage.setItem('nl-popup-ts', String(Date.now())));
    const page = await context.newPage(), errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(base + '/recomendaciones/', {waitUntil: 'domcontentloaded'});
    await ready(page);
    const nav = page.locator('[data-catalogue-views]');
    assert.equal(await nav.getAttribute('aria-label'), 'Vistas del catálogo');
    assert.deepEqual(await current(page), ['publicados'], `${label}: al entrar, la vista actual es «Ya publicados»`);
    assert.ok((await visible(page)).length > 0, `${label}: el catálogo por defecto no está vacío`);
    assert.equal(await nav.evaluate(n => getComputedStyle(n).visibility), 'visible', `${label}: la barra se ve al hidratar`);
    assert.equal(await page.locator('[data-catalogue-upcoming]').isHidden(), true, `${label}: sin enlace duplicado a próximos`);
    // Móvil: la barra se desplaza dentro de sí misma; la página no desborda y cada enlace es pulsable (≥ 44 px).
    const layout = await page.evaluate(() => ({over: document.documentElement.scrollWidth - innerWidth, inner: (n => n.scrollWidth - n.clientWidth)(document.querySelector('[data-catalogue-views]')),
      heights: [...document.querySelectorAll('[data-catalogue-view]')].map(a => a.getBoundingClientRect().height)}));
    assert.ok(layout.over <= 1, `${label}: la página desborda ${layout.over}px`);
    assert.ok(layout.inner <= 1, `${label}: la barra de vistas no cabe y se recorta (${layout.inner}px)`);
    assert.ok(layout.heights.every(h => h >= 44), `${label}: enlaces de vista bajos ${layout.heights}`);

    await page.locator('[data-filter="orden"]').selectOption('fecha_asc');
    await page.waitForFunction(() => /orden=fecha_asc/.test(document.querySelector('[data-catalogue-view="proximos"]')?.getAttribute('href') || ''));
    assert.equal(new URLSearchParams((await page.locator('[data-catalogue-view="novedades"]').getAttribute('href')).slice(1)).get('orden'), null, `${label}: el enlace a Novedades vuelve al orden por fecha reciente`);
    const fresh = page.locator('[data-catalogue-view="novedades"]');
    await fresh.scrollIntoViewIfNeeded();
    const scrollBefore = await page.evaluate(() => scrollY);
    await fresh.click();
    await page.waitForFunction(() => document.querySelector('[data-catalogue-view="novedades"]')?.hasAttribute('aria-current'));
    assert.deepEqual(await current(page), ['novedades'], `${label}: aria-current solo en Novedades`);
    assert.match(page.url(), /estado=novedades/);
    assert.equal(await page.locator('[data-filter="estado"]').inputValue(), 'novedades', `${label}: el selector «Mostrar» sigue a la vista`);
    assert.equal(await page.locator('[data-filter="orden"]').inputValue(), 'editorial', `${label}: Novedades ordena de la más reciente`);
    assert.ok(Math.abs(await page.evaluate(() => scrollY) - scrollBefore) < 2, `${label}: cambiar de vista no salta arriba`);
    const books = await visible(page);
    assert.ok(books.every(b => /^\d{4}-\d{2}-\d{2}$/.test(b.published) && b.published >= since && b.published <= today),
      `${label}: fuera de la semana [${since}, ${today}]: ` + JSON.stringify(books.filter(b => !(b.published >= since && b.published <= today)).slice(0, 3)));
    const dates = books.map(b => b.published);
    assert.deepEqual(dates, [...dates].sort().reverse(), `${label}: de la más reciente a la más antigua`);
    // La última página es la que delata una ventana demasiado ancha (la primera siempre trae lo más reciente).
    const pages = Number((await page.locator('[data-catalogue-count]').innerText()).match(/de (\d+)$/)?.[1] || 1);
    if (pages > 1) {
      const last = page.locator(`[data-catalogue-pagination] button[aria-label="Página ${pages}"]`);
      assert.equal(await last.count(), 1, `${label}: botón de la última página`);
      await last.click();
      await page.waitForFunction(p => document.querySelector('[data-catalogue-count]')?.textContent.includes(`página ${p} de`), pages);
      const tail = await visible(page);
      assert.ok(tail.length && tail.every(b => b.published >= since && b.published <= today), `${label}: la última página se sale de la semana: ` + JSON.stringify(tail.slice(-3)));
    }
    if (!books.length) assert.equal(await page.locator('[data-catalogue-empty]').isHidden(), false, `${label}: sin novedades se ve el aviso de vacío`);

    // Los enlaces de vista conservan los demás filtros (orden) y solo cambian el estado.
    await page.locator('[data-filter="orden"]').selectOption('fecha_asc');
    await page.waitForFunction(() => /orden=fecha_asc/.test(document.querySelector('[data-catalogue-view="proximos"]')?.getAttribute('href') || ''));
    const href = new URLSearchParams((await page.locator('[data-catalogue-view="proximos"]').getAttribute('href')).slice(1));
    assert.equal(href.get('estado'), 'proximos'); assert.equal(href.get('orden'), 'fecha_asc');
    assert.equal(new URLSearchParams((await page.locator('[data-catalogue-view="publicados"]').getAttribute('href')).slice(1)).get('estado'), null);

    await page.locator('[data-catalogue-view="proximos"]').click();
    await page.waitForFunction(() => document.querySelector('[data-catalogue-view="proximos"]')?.hasAttribute('aria-current'));
    const upcoming = await visible(page);
    assert.ok(upcoming.length > 0 && upcoming.every(b => (b.published || b.month || b.year) >= today.slice(0, (b.published || b.month || b.year).length)), `${label}: Próximos solo trae lo que no ha salido`);
    // Atrás vuelve a Novedades (cada cambio de vista deja historial).
    await page.goBack();
    await page.waitForFunction(() => document.querySelector('[data-catalogue-view="novedades"]')?.hasAttribute('aria-current'));
    assert.match(page.url(), /estado=novedades/);
    // Con una búsqueda, el estado vacío enseña todo; «Ya publicados» lo restringe de verdad (estado=publicados).
    await page.goto(base + '/recomendaciones/#q=a&estado=todos', {waitUntil: 'domcontentloaded'});
    await ready(page);
    await page.locator('[data-catalogue-view="publicados"]').click();
    await page.waitForFunction(() => document.querySelector('[data-catalogue-view="publicados"]')?.hasAttribute('aria-current'));
    assert.match(page.url(), /estado=publicados/);
    const released = await visible(page);
    assert.ok(released.length > 0 && released.every(b => (b.published || b.month || b.year) <= today.slice(0, (b.published || b.month || b.year).length) || !(b.published || b.month || b.year)), `${label}: «Ya publicados» con búsqueda trae próximos`);
    // Enlace directo (compartido) a la vista.
    await page.goto(base + '/recomendaciones/#estado=novedades', {waitUntil: 'domcontentloaded'});
    await ready(page);
    await page.waitForFunction(() => document.querySelector('[data-catalogue-view="novedades"]')?.hasAttribute('aria-current'));
    assert.equal(await page.locator('[data-filter="estado"]').inputValue(), 'novedades');
    // Teclado: Tab llega a los enlaces y el foco se ve.
    await page.locator('[data-catalogue-view="proximos"]').focus();
    await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(() => document.activeElement?.dataset.catalogueView), 'todos', `${label}: Tab recorre las vistas en orden`);
    assert.notEqual(await page.locator('[data-catalogue-view="todos"]').evaluate(a => getComputedStyle(a).outlineStyle), 'none', `${label}: foco visible`);
    assert.deepEqual(errors, [], `${label}: errores de página`);
    results.push({viewport: label, novedades: books.length, proximos: upcoming.length});
    await context.close();
  }
  console.log(JSON.stringify({ok: true, since, today, results}));
} finally {
  await browser.close();
}
