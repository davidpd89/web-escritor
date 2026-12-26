// Vistas del catálogo. Desde el 20/12 la barra es un conmutador «Incluir próximamente» (role=switch: alterna
// publicados ↔ todos) más los accesos a las páginas de Kindle y audiolibros. Novedades y próximos siguen como
// enlaces profundos (#estado=novedades|proximos) que gobierna el select oculto «Mostrar».
//
// Oráculo independiente del JS de producción: tras hidratar se leen las fechas de TODAS las fichas (data-dates o
// data-published) y Node calcula qué libros caen en [hoy-6, hoy]. El reloj del navegador se congela en un día con al
// menos una novedad (la fecha exacta más reciente ya publicada), así que la prueba no puede aprobar con una lista vacía
// ni cambiar de resultado si la ejecución cruza la medianoche. Un navegador en UTC+14 ve la misma semana de Madrid.
//
// Revisión GPT r1 (10/12): extractor con data-dates (como el filtro), reloj congelado, recuento exacto contra el
// oráculo, pulsar la vista actual no hace nada, búsqueda sin estado = vista «Todos», cambio de día sin recargar.
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {fillSearch, setOrden} from './lib/catalogue-panel.mjs';
import {fichasDelIndice} from './lib/catalogo-indice.mjs';
import {reglas} from './lib/reglas-catalogo.mjs';
import {listaCambiada} from './lib/catalogo-listo.mjs';

const base = process.env.RECOMMENDATIONS_BASE_URL || 'http://127.0.0.1:4173';
const browser = await chromium.launch({headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? {executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH} : {})});
const dayMs = 86400000;
const realToday = new Intl.DateTimeFormat('sv-SE', {timeZone: 'Europe/Madrid'}).format(new Date());
// Date.parse antes de toISOString: una fecha imposible (2026-13-01) da false, no RangeError (GPT r2).
const validDay = s => { if (!/^\d{4}-\d{2}-\d{2}$/.test(s || '')) return false; const t = Date.parse(s + 'T00:00:00Z'); return Number.isFinite(t) && new Date(t).toISOString().slice(0, 10) === s; };
const shift = (day, n) => new Date(Date.parse(day + 'T00:00:00Z') + n * dayMs).toISOString().slice(0, 10);
// Instante UTC en que empieza el día `day` en Madrid (UTC+1 en invierno, UTC+2 en verano).
const madridMidnight = day => [1, 2].map(h => Date.parse(day + 'T00:00:00Z') - h * 3600000)
  .find(t => new Intl.DateTimeFormat('sv-SE', {timeZone: 'Europe/Madrid', hour: '2-digit', hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit'}).format(new Date(t)) === day + ' 00');
const results = [];

const extract = cards => cards.map(card => ({
  d: {...card.dataset}, id: card.dataset.bookId, hasDates: card.dataset.dates !== undefined,
  dates: card.dataset.dates === undefined ? [card.dataset.published || ''] : card.dataset.dates.split(/\s+/).filter(Boolean),
  published: card.dataset.published || '', month: card.dataset.publishedMonth || '', year: card.dataset.year || ''}));
const visible = async page => (await listaCambiada(page), page.$$eval('.catalogue-grid > [data-catalogue-book]:not([hidden])', extract));
// Todo el catálogo sale del índice: en el DOM solo está la página visible (#2383).
const allCards = async page => extract(await fichasDelIndice(page));
// Vista efectiva: la del select oculto (vacío = publicados, o todos si hay búsqueda).
const current = page => page.evaluate(() => [document.querySelector('[data-filter="estado"]').value || (document.querySelector('[data-filter="q"]')?.value.trim() ? 'todos' : 'publicados')]);
const toggle = page => page.locator('[data-catalogue-toggle]');
// El href lleva la ruta delante («/recomendaciones/#estado=todos…», Pa11y G1 24/12): se lee su hash, no slice(1).
const toggleEstado = async page => new URLSearchParams(new URL(await toggle(page).getAttribute('href'), base).hash.slice(1)).get('estado');
const switchOn = async page => (await toggle(page).getAttribute('aria-checked')) === 'true';
const waitView = (page, v) => page.waitForFunction(v => (document.querySelector('[data-filter="estado"]')?.value || (document.querySelector('[data-filter="q"]')?.value.trim() ? 'todos' : 'publicados')) === v, v);
// Novedades y próximos ya no tienen enlace en la barra: se llega por hash, conservando los demás parámetros.
const goView = async (page, v) => { await page.evaluate(v => { const p = new URLSearchParams(location.hash.slice(1)); p.set('estado', v); if (v === 'novedades') p.delete('orden'); location.hash = p.toString(); }, v); await waitView(page, v); };
const count = async page => Number(((await page.locator('[data-catalogue-count]').innerText()).match(/^[\d.\s]+/)?.[0] || '').replace(/\D/g, ''));
const byText = (a, b) => String(a).localeCompare(String(b));
const weekOf = (book, today) => book.dates.filter(d => validDay(d) && d >= shift(today, -6) && d <= today).sort(byText).pop() || '';
// Próximos: la regla de la web (qa/lib/reglas-catalogo.mjs), no una copia: alguna edición con fecha exacta futura o,
// sin data-dates, el primer día posible (día, mes o año) futuro.
const upcomingOf = (book, today) => reglas.upcomingBy(book.d, today);
// El catálogo hidrata al primer toque de un control (pointerdown/focusin/keydown) o con hash; selectOption no lo
// dispara: se hace como una persona (foco en «Ordenar por») y se espera a data-catalogue-ready.
const ready = async page => {
  await page.waitForFunction(() => !document.querySelector('[data-filter="estado"]')?.disabled && /\d/.test(document.querySelector('[data-catalogue-count]')?.textContent || ''), null, {timeout: 60000});
  await page.locator('[data-filter="orden"]').dispatchEvent('focusin');
  await page.waitForSelector('[data-reading-catalogue][data-catalogue-ready]', {state: 'attached', timeout: 60000});
};
const newPage = async (viewport, timezoneId, clock) => {
  const context = await browser.newContext({viewport, reducedMotion: 'reduce', timezoneId});
  await context.addInitScript(() => localStorage.setItem('nl-popup-ts', String(Date.now())));
  const page = await context.newPage(), errors = [];
  page.on('pageerror', e => errors.push(e.message));
  if (clock?.fixed) await page.clock.setFixedTime(new Date(clock.fixed));
  if (clock?.install) await page.clock.install({time: new Date(clock.install)});
  return {context, page, errors};
};

try {
  // 1) Día de referencia: la fecha exacta más reciente ya publicada (así Novedades nunca puede estar vacía).
  const probe = await newPage({width: 1280, height: 900}, 'Europe/Madrid');
  await probe.page.goto(base + '/recomendaciones/', {waitUntil: 'domcontentloaded'});
  await ready(probe.page);
  const catalogue = await allCards(probe.page);
  await probe.context.close();
  const today = catalogue.flatMap(b => b.dates).filter(d => validDay(d) && d <= realToday).sort(byText).pop();
  assert.ok(today, 'el catálogo no tiene ninguna fecha exacta ya publicada');
  const since = shift(today, -6), noon = Date.parse(today + 'T11:00:00Z');
  const expected = catalogue.filter(b => weekOf(b, today));
  assert.ok(expected.length > 0, 'el oráculo debe tener al menos una novedad');
  assert.equal(new Set(catalogue.map(b => b.id)).size, catalogue.length, 'ids de ficha repetidos en el catálogo');
  const expectedUpcoming = catalogue.filter(b => upcomingOf(b, today));

  for (const [viewport, timezoneId] of [[{width: 1280, height: 900}, 'Europe/Madrid'], [{width: 390, height: 844}, 'Europe/Madrid'], [{width: 320, height: 640}, 'Pacific/Kiritimati'], [{width: 1280, height: 900}, 'America/Los_Angeles']]) {
    const label = `${viewport.width}px ${timezoneId}`;
    const {context, page, errors} = await newPage(viewport, timezoneId, {fixed: noon});
    await page.goto(base + '/recomendaciones/', {waitUntil: 'domcontentloaded'});
    // «Resumen de la semana» es otra página: se ve y funciona antes de hidratar (fuera de la barra oculta).
    const week = page.locator('.catalogue-views__week');
    assert.equal(await week.isVisible(), true, `${label}: el resumen semanal se ve sin JS`);
    assert.equal(await week.evaluate(a => !a.closest('[data-catalogue-views]')), true, `${label}: el resumen va fuera de la barra de vistas`);
    const weekHref = await week.getAttribute('href');
    assert.ok(weekHref && !weekHref.startsWith('#'), `${label}: el resumen enlaza a otra página (${weekHref})`);
    assert.equal((await page.request.get(new URL(weekHref, base).href)).status(), 200, `${label}: el resumen semanal responde 200`);
    await ready(page);
    const nav = page.getByRole('navigation', {name: 'Vistas del catálogo'});
    assert.equal(await nav.getByRole('tab').count(), 0, `${label}: enlaces, no tabs ARIA`);
    assert.deepEqual(await current(page), ['publicados'], `${label}: al entrar, la vista actual es «Ya publicados»`);
    assert.equal(await switchOn(page), false, `${label}: «Incluir próximamente» apagado al entrar`);
    assert.equal(await toggle(page).getAttribute('role'), 'switch', `${label}: el conmutador es role=switch`);
    assert.ok((await visible(page)).length > 0, `${label}: el catálogo por defecto no está vacío`);
    assert.equal(await nav.evaluate(n => getComputedStyle(n).visibility), 'visible', `${label}: la barra se ve al hidratar`);
    assert.equal(await page.locator('[data-catalogue-upcoming]').count(), 0, `${label}: sin enlace duplicado a próximos`);
    assert.equal(await page.locator('[data-catalogue-count]').getAttribute('role'), 'status');
    for (const path of ['/recomendaciones/kindle/', '/recomendaciones/audiolibros/']) assert.equal(await nav.locator(`a[href="${path}"]`).count(), 1, `${label}: acceso a ${path} en la barra`);
    // La barra salta de línea (no se desplaza): la página no desborda, nada se recorta y cada enlace es pulsable (≥ 44 px).
    const layout = await page.evaluate(() => ({over: document.documentElement.scrollWidth - innerWidth, inner: (n => n.scrollWidth - n.clientWidth)(document.querySelector('[data-catalogue-views]')),
      heights: [...document.querySelectorAll('[data-catalogue-views] a')].map(a => a.getBoundingClientRect().height)}));
    assert.ok(layout.over <= 1, `${label}: la página desborda ${layout.over}px`);
    assert.ok(layout.inner <= 1, `${label}: la barra de vistas no cabe y se recorta (${layout.inner}px)`);
    assert.ok(layout.heights.every(h => h >= 44), `${label}: enlaces de vista bajos ${layout.heights}`);

    // El conmutador conserva los demás filtros (orden) y solo cambia el estado.
    await setOrden(page, 'fecha_asc');
    await page.waitForFunction(() => /orden=fecha_asc/.test(document.querySelector('[data-catalogue-toggle]')?.getAttribute('href') || ''));
    assert.equal(await toggleEstado(page), 'todos', `${label}: apagado, el conmutador lleva a «todos»`);
    // Teclado: Espacio enciende el conmutador, el foco se queda y la página no salta.
    await toggle(page).scrollIntoViewIfNeeded();
    const scrollBefore = await page.evaluate(() => scrollY);
    await toggle(page).focus();
    await page.keyboard.press('Space');
    await page.waitForFunction(() => document.querySelector('[data-catalogue-toggle]')?.getAttribute('aria-checked') === 'true');
    assert.deepEqual(await current(page), ['todos'], `${label}: encendido = todos`);
    assert.equal(await toggle(page).evaluate(a => document.activeElement === a), true, `${label}: el foco sigue en el conmutador`);
    assert.match(page.url(), /estado=todos/);
    assert.equal(await page.locator('[data-filter="orden"]').inputValue(), 'fecha_asc', `${label}: el conmutador no cambia el orden`);
    assert.ok(Math.abs(await page.evaluate(() => scrollY) - scrollBefore) < 2, `${label}: cambiar de vista no salta arriba`);
    assert.equal(await toggleEstado(page), null, `${label}: encendido, el conmutador vuelve a publicados`);
    // Intro lo apaga otra vez (un enlace con role=switch responde a las dos teclas).
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => document.querySelector('[data-catalogue-toggle]')?.getAttribute('aria-checked') === 'false');
    assert.deepEqual(await current(page), ['publicados'], `${label}: apagado = publicados`);

    await goView(page, 'novedades');
    assert.equal(await switchOn(page), false, `${label}: Novedades no enciende «Incluir próximamente»`);
    assert.equal(await page.locator('[data-filter="estado"]').inputValue(), 'novedades', `${label}: el selector «Mostrar» sigue a la vista`);
    assert.equal(await page.locator('[data-filter="orden"]').inputValue(), 'editorial', `${label}: Novedades ordena de la más reciente`);
    // Recuento exacto contra el oráculo y pertenencia por cualquier edición.
    assert.equal(await count(page), expected.length, `${label}: Novedades [${since}, ${today}] debe traer ${expected.length}`);
    const books = await visible(page);
    assert.ok(books.length > 0, `${label}: la primera página de Novedades no puede estar vacía`);
    assert.ok(books.every(b => weekOf(b, today)), `${label}: fuera de la semana: ` + JSON.stringify(books.filter(b => !weekOf(b, today)).slice(0, 3)));
    const keys = books.map(b => weekOf(b, today));
    assert.deepEqual(keys, [...keys].sort(byText).reverse(), `${label}: de la edición más reciente a la más antigua`);
    // La última página es la que delata una ventana demasiado ancha (la primera siempre trae lo más reciente).
    const pages = Number(await page.locator('[data-catalogue-pagination] input[max]').getAttribute('max'));
    if (pages > 1) {
      const last = page.locator(`[data-catalogue-pagination] a[aria-label="Página ${pages}"]`);
      assert.equal(await last.count(), 1, `${label}: botón de la última página`);
      await last.click();
      await page.waitForFunction(p => document.querySelector('.catalogue-pagination [aria-current="page"]')?.textContent === String(p), pages);
      const tail = await visible(page);
      assert.ok(tail.length && tail.every(b => weekOf(b, today)), `${label}: la última página se sale de la semana: ` + JSON.stringify(tail.slice(-3)));
    }

    await goView(page, 'proximos');
    assert.equal(await switchOn(page), true, `${label}: Próximos enciende «Incluir próximamente»`);
    const upcoming = await visible(page);
    // Puede no haber próximos, pero el recuento debe ser el del oráculo (un filtro que no devuelve nada no aprueba).
    assert.equal(await count(page), expectedUpcoming.length, `${label}: Próximos debe traer ${expectedUpcoming.length}`);
    assert.ok(upcoming.every(b => b.dates.some(d => validDay(d) ? d > today : (d || b.month || b.year) >= today.slice(0, (d || b.month || b.year).length))), `${label}: Próximos solo trae lo que no ha salido`);
    // Atrás vuelve a Novedades (cada cambio de vista deja historial) y Adelante a Próximos.
    await page.goBack();
    await waitView(page, 'novedades');
    assert.match(page.url(), /estado=novedades/);
    await page.goForward();
    await waitView(page, 'proximos');

    // Con una búsqueda y sin estado, se mira todo: la vista actual es «Todos», no «Ya publicados».
    await page.goto(base + '/recomendaciones/#q=a', {waitUntil: 'domcontentloaded'});
    await ready(page);
    await page.waitForFunction(() => document.querySelector('[data-catalogue-toggle]')?.getAttribute('aria-checked') === 'true');
    assert.deepEqual(await current(page), ['todos'], `${label}: búsqueda sin estado = vista «Todos»`);
    // Apagar el conmutador con búsqueda la restringe de verdad (estado=publicados).
    await toggle(page).click();
    await page.waitForFunction(() => document.querySelector('[data-catalogue-toggle]')?.getAttribute('aria-checked') === 'false');
    assert.match(page.url(), /estado=publicados/);
    const released = await visible(page);
    assert.ok(released.length > 0 && released.every(b => b.dates.some(d => validDay(d) ? d <= today : !(d || b.month || b.year) || (d || b.month || b.year) <= today.slice(0, (d || b.month || b.year).length))), `${label}: «Ya publicados» con búsqueda trae próximos`);
    // Cero resultados y recuperación sin recargar.
    await page.goto(base + '/recomendaciones/#estado=novedades&q=qa-zzzx-no-existe-99217', {waitUntil: 'domcontentloaded'});
    await ready(page);
    await page.waitForFunction(() => !document.querySelector('[data-catalogue-empty]')?.hidden);
    assert.equal((await visible(page)).length, 0);
    assert.deepEqual(await current(page), ['novedades']);
    await fillSearch(page, '');
    await page.waitForFunction(() => document.querySelector('[data-catalogue-empty]')?.hidden);
    assert.equal(await count(page), expected.length, `${label}: al borrar la búsqueda vuelven las novedades`);
    // Enlace directo (compartido) a la vista y Tab / Mayús+Tab entre enlaces.
    await page.goto(base + '/recomendaciones/#estado=novedades', {waitUntil: 'domcontentloaded'});
    await ready(page);
    await waitView(page, 'novedades');
    assert.equal(await page.locator('[data-filter="estado"]').inputValue(), 'novedades');
    await toggle(page).focus();
    assert.notEqual(await toggle(page).evaluate(a => getComputedStyle(a).outlineStyle), 'none', `${label}: foco visible`);
    await page.keyboard.press('Tab');
    // El enlace entra en Kindle con los demás filtros (#2577, syncMode): aquí lleva #estado=novedades. Se mira el destino.
    assert.equal(await page.evaluate(() => (document.activeElement?.getAttribute('href') || '').split('#')[0]), '/recomendaciones/kindle/', `${label}: Tab pasa del conmutador a Kindle`);
    await page.keyboard.press('Shift+Tab');
    assert.equal(await page.evaluate(() => document.activeElement?.hasAttribute('data-catalogue-toggle')), true, `${label}: Mayús+Tab vuelve al conmutador`);
    assert.deepEqual(errors, [], `${label}: errores de página`);
    results.push({viewport: label, novedades: expected.length, proximos: upcoming.length});
    await context.close();
  }

  // 2) Cambio de día sin recargar: abierta a las 23:59:30 del día anterior, tras la medianoche de Madrid entra el día nuevo.
  const midnight = madridMidnight(today);
  const prevExpected = catalogue.filter(b => weekOf(b, shift(today, -1)));
  const {context, page, errors} = await newPage({width: 1280, height: 900}, 'Europe/Madrid', {install: midnight - 30000});
  await page.goto(base + '/recomendaciones/#estado=novedades', {waitUntil: 'domcontentloaded'});
  await ready(page);
  await waitView(page, 'novedades');
  assert.equal(await count(page), prevExpected.length, `medianoche: antes, novedades de [${shift(since, -1)}, ${shift(today, -1)}]`);
  // Por identificador, no solo por recuento: si sale un libro y entra otro el número no cambia (GPT r2). Los que
  // entran llevan fecha de hoy y van primero; si caben en la primera página, deben aparecer tras la medianoche.
  const prevIds = new Set(prevExpected.map(b => b.id)), entering = expected.filter(b => !prevIds.has(b.id)).map(b => b.id);
  const firstBefore = new Set((await visible(page)).map(b => b.id));
  assert.ok(entering.every(id => !firstBefore.has(id)), 'medianoche: antes ya se veían libros de mañana');
  const historyBefore = await page.evaluate(() => history.length);
  await page.clock.fastForward(61000);
  await page.waitForFunction(n => Number((document.querySelector('[data-catalogue-count]')?.textContent.match(/^[\d.\s]+/)?.[0] || '').replace(/\D/g, '')) === n, expected.length, {timeout: 10000});
  // Tras la medianoche van primero los libros con una edición de hoy (freshDate = hoy).
  const todays = expected.filter(b => weekOf(b, today) === today).map(b => b.id), todaySet = new Set(todays);
  const firstAfter = (await visible(page)).map(b => b.id);
  if (todays.length <= firstAfter.length) assert.deepEqual(todays.filter(id => !firstAfter.includes(id)), [], 'medianoche: faltan en la primera página los libros de hoy');
  else assert.deepEqual(firstAfter.filter(id => !todaySet.has(id)), [], 'medianoche: la primera página debe ser de libros de hoy');
  assert.equal(await page.evaluate(() => history.length), historyBefore, 'medianoche: el refresco no añade historial');
  assert.deepEqual(errors, [], 'medianoche: errores de página');
  await context.close();
  results.push({medianoche: {antes: prevExpected.length, despues: expected.length, entran: entering.length}});

  // 3) La semana es la de Madrid aunque el navegador esté en UTC: a las 23:30 UTC del día anterior en Madrid ya es hoy.
  const utc = await newPage({width: 1280, height: 900}, 'UTC', {fixed: midnight + 30 * 60000});
  await utc.page.goto(base + '/recomendaciones/#estado=novedades', {waitUntil: 'domcontentloaded'});
  await ready(utc.page);
  await waitView(utc.page, 'novedades');
  assert.equal(await count(utc.page), expected.length, `UTC 00:30 Madrid: la semana es [${since}, ${today}]`);
  assert.deepEqual(utc.errors, [], 'UTC: errores de página');
  await utc.context.close();
  console.log(JSON.stringify({ok: true, since, today, results}));
} finally {
  await browser.close();
}
