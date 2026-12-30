import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';
import { assertRadarLiveClock } from './radar-live-clock-contract.mjs';
import { pulsarFlotante } from './lib/flotantes.mjs';

// Concursos literarios como quien los busca: la página usa el motor del catálogo (assets/reading-catalogue.js) y aquí se
// comprueba con sus propios datos publicados, sin convocatorias fijas, que caducan. El reloj se fija en el día generado.
const ORIGIN = process.env.QA_ORIGIN || 'http://127.0.0.1:4173';
const OUT = process.env.QA_OUT || 'qa-artifacts/concursos';
const URL_PAGINA = `${ORIGIN}/convocatorias-escritores/`;
fs.mkdirSync(OUT, { recursive: true });
const radar = JSON.parse(fs.readFileSync('convocatorias-escritores/opportunities.json', 'utf8'));
const abiertos = [...radar.items, ...(radar.unconfirmed || []), ...(radar.watchlist || [])], cerrados = radar.expired || [];

const browser = await chromium.launch({ headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH } : {}) });
const errores = [];
async function abre(hash = '', { width = 1280, height = 900, js = true } = {}) {
  const context = await browser.newContext({ viewport: { width, height }, javaScriptEnabled: js, reducedMotion: 'reduce' });
  const page = await context.newPage();
  page.on('pageerror', (e) => errores.push(e.message));
  if (js) await page.clock.setFixedTime(new Date(`${radar.generated_for}T12:00:00+01:00`));
  assert.equal((await page.goto(URL_PAGINA + hash, { waitUntil: 'load' })).status(), 200);
  if (js) await page.waitForFunction(() => { const s = document.querySelector('[data-radar-search]'); return s && !s.disabled; });
  return { context, page };
}
const cuenta = async (page) => Number((await page.locator('[data-radar-count]').textContent()).replace(/\./g, '').match(/\d+/)[0]);
// El motor deja en la página solo las fichas que tocan: el total se lee sin JavaScript.
const visibles = (page) => page.locator('[data-radar-item]:visible').evaluateAll((l) => l.map((e) => ({ ...e.dataset })));
const sinDesborde = async (page, donde) => assert.ok(await page.evaluate(async () => { await document.fonts.ready; await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); return document.documentElement.scrollWidth - document.documentElement.clientWidth; }) <= 1, `${donde}: se sale a lo ancho`);

try {
  // 1. Por defecto, solo los abiertos y del que cierra antes al que cierra después.
  {
    const { context, page } = await abre();
    assert.equal(await cuenta(page), abiertos.length);
    const lista = await visibles(page);
    assert.ok(lista.every((x) => !x.cierre || x.cierre >= radar.generated_for), 'se ve un concurso cerrado sin pedirlo');
    const fechas = lista.map((x) => x.cierre).filter(Boolean);
    assert.deepEqual(fechas, [...fechas].sort((a, b) => a.localeCompare(b)), 'no van por fecha de cierre');
    assert.equal(await page.locator('.section-context [aria-current="page"]').getAttribute('href'), '/convocatorias-escritores/');
    assert.equal((await page.locator('.section-context__title').textContent()).trim(), 'Herramientas', 'los concursos van en el menú de escritores');
    assert.equal(await page.locator('[data-radar-calendar]').getAttribute('href'), '/convocatorias-escritores/deadlines.ics');

    // Las que solo conoce Convoca lo dicen y no prometen las bases, también después de que el JS ponga los estados al día.
    const dudosa = page.locator('.radar-card--unconfirmed:visible').first();
    if (await dudosa.count()) {
      assert.equal((await dudosa.locator('[data-radar-status]').textContent()).trim(), 'Sin confirmar');
      assert.match(await dudosa.locator('[data-radar-source]').textContent(), /Ver en Convoca/);
    }

    // 2. Conmutador de cerrados, orden por premio y vuelta atrás.
    if (cerrados.length) {
      await page.locator('[data-catalogue-toggle]').click();
      assert.equal(await cuenta(page), abiertos.length + cerrados.length);
      await page.goBack();
      await page.waitForFunction((n) => document.querySelector('[data-radar-count]').textContent.startsWith(String(n)), abiertos.length);
    }
    await page.locator('select[data-filter="orden"]').selectOption('premio_desc');
    const premios = (await visibles(page)).map((x) => Number(x.premio) || 0);
    assert.deepEqual(premios, [...premios].sort((a, b) => b - a), 'no van por premio');

    // 3. «Leer más» abre los requisitos sin saltar a las bases (el enlace del título ocupa toda la tarjeta).
    const detalle = page.locator('.concurso-detalle:visible').first();
    if (await detalle.count()) { await detalle.locator('summary').click({ timeout: 5000 }); assert.ok(await detalle.evaluate((d) => d.open)); }
    await context.close();
  }

  // 4. Cada opción de cada filtro: la cuenta es la de las fichas que la llevan y el enlace se puede compartir.
  {
    const { context, page } = await abre('', { js: false });
    const datos = await page.locator('[data-radar-item]').evaluateAll((l) => l.map((e) => ({ cierre: e.dataset.cierre, cat: e.dataset.categories.split(' ') })));
    const vigentes = datos.filter((x) => !x.cierre || x.cierre >= radar.generated_for);
    const opciones = await page.locator('.catalogue-facets [data-facet-group] input[type=checkbox]').evaluateAll((l) => l.map((i) => [i.closest('[data-facet-group]').dataset.facetGroup, i.value]));
    assert.ok(new Set(opciones.map(([g]) => g)).size >= 4 || !abiertos.length, 'faltan grupos de filtros');
    await context.close();
    for (const [grupo, valor] of opciones) {
      const { context: c, page: p } = await abre(`#${grupo}=${encodeURIComponent(valor)}`);
      assert.equal(await cuenta(p), vigentes.filter((x) => x.cat.includes(valor)).length, `${grupo}=${valor}`);
      await c.close();
    }
  }

  // 5. Buscador: un nombre que existe, uno que no y quitar los filtros.
  if (abiertos.length) {
    const { context, page } = await abre();
    const nombre = abiertos[0].title;
    await page.locator('[data-radar-search]').fill(nombre.toLocaleUpperCase('es'));
    await page.waitForFunction((t) => document.querySelector('[data-radar-item]:not([hidden])')?.dataset.title === t, nombre);
    await page.locator('[data-radar-search]').fill('zzzz-sin-resultados');
    await page.locator('[data-radar-filter-empty]').waitFor({ state: 'visible' });
    await page.locator('[data-radar-clear]').click();
    await page.waitForFunction((n) => document.querySelector('[data-radar-count]').textContent.startsWith(String(n)), abiertos.length);
    await context.close();
  }

  // 6. Anchos, panel del móvil y sin JavaScript.
  for (const width of [320, 390, 768, 1024, 1440]) {
    const { context, page } = await abre('', { width });
    await sinDesborde(page, `${width}px`);
    await page.screenshot({ path: path.join(OUT, `concursos-${width}.png`) });
    if (width === 390) {
      await pulsarFlotante(page.locator('[data-catalogue-refine-toggle]'));
      await page.locator('[data-catalogue-apply]').waitFor({ state: 'visible' });
      await sinDesborde(page, 'panel del móvil');
      await page.screenshot({ path: path.join(OUT, 'concursos-390-panel.png') });
    }
    await context.close();
  }
  {
    const { context, page } = await abre('', { js: false });
    assert.equal(await page.locator('[data-radar-item]:visible').count(), abiertos.length + cerrados.length, 'sin JavaScript se ven todos, cada uno con su estado');
    await context.close();
  }
  assert.deepEqual(errores, []);
  await assertRadarLiveClock(browser, ORIGIN);
} finally {
  await browser.close();
}
console.log(`OK concursos: ${abiertos.length} abiertos, ${cerrados.length} cerrados`);
