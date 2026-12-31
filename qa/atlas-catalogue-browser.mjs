// QA del índice de ciudades del Atlas: filtros combinados, búsqueda, restablecer, URL, teclado y sin JS.
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { pulsarFlotante } from './lib/flotantes.mjs';

const BASE = process.env.QA_ORIGIN || 'http://127.0.0.1:4173';
// Marca un filtro como lo haría quien visita la página: en el móvil abre antes la hoja de filtros y luego el grupo.
const filtrar = async (page, grupo, valor) => {
  const hoja = page.locator('[data-catalogue-refine]');
  if (!(await hoja.isVisible())) {
    await pulsarFlotante(page.locator('[data-catalogue-refine-toggle]'));
  }
  const facet = page.locator(`[data-facet-group="${grupo}"]`);
  if (!(await facet.evaluate((el) => el.open))) await facet.locator('summary').click();
  await page.locator(`input[data-facet="${grupo}"][value="${valor}"]`).check();
};
// En el móvil la hoja es modal: para volver a la página se cierra con «Ver N ciudades».
const cerrarHoja = async (page) => {
  const ver = page.locator('dialog[data-catalogue-refine][open] [data-catalogue-apply]');
  if (await ver.count()) await ver.click();
};
const browser = await chromium.launch({ headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH } : {}) });
try {
  for (const width of [390, 1280]) {
    const context = await browser.newContext({ viewport: { width, height: 900 } });
    await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(`${BASE}/atlas-literario/`);
    await page.waitForSelector('[data-catalogue-filters] fieldset:not([disabled])', { state: 'attached' });
    // El recuento del estado es el total de coincidencias; en pantalla se muestran de 24 en 24.
    const visible = async () => parseInt(await page.locator('[data-atlas-count]').innerText(), 10);
    const rendered = () => page.locator('[data-atlas-card]:not([hidden])').count();
    const total = await visible();
    assert.ok(total >= 20, `${width}: índice con ${total} ciudades`);
    assert.equal(total, await page.locator('[data-atlas-card]').count(), `${width}: el recuento es el de las tarjetas`);
    assert.equal(await rendered(), Math.min(total, 24), `${width}: primera página`);
    if (total > 24) {
      await page.locator('[data-atlas-more]').click();
      assert.equal(await rendered(), Math.min(total, 48), `${width}: mostrar más`);
    }

    const cumplen = (pais, tiene) => page.evaluate(([a, b]) => [...document.querySelectorAll('[data-atlas-card]')]
      .filter((el) => a.includes(el.dataset.pais) && (!b || el.dataset.tiene.split(' ').includes(b))).length, [pais, tiene]);
    await filtrar(page, 'pais', 'espana');
    const spain = await visible();
    assert.ok(spain > 0 && spain < total, `${width}: filtro de país`);
    assert.equal(spain, await cumplen(['espana']), `${width}: solo ciudades de España`);
    if (width < 900) {
      const hoja = page.locator('dialog[data-catalogue-refine]');
      assert.equal(await hoja.evaluate((el) => el.matches(':modal')), true, `${width}: la hoja de filtros es modal`);
      assert.match(await hoja.locator('[data-catalogue-apply]').innerText(), new RegExp(`Ver ${spain} ciudad`, 'i'), `${width}: el botón dice cuántas`);
      await page.keyboard.press('Escape');
      assert.equal(await hoja.isVisible(), false, `${width}: Escape cierra la hoja`);
      await pulsarFlotante(page.locator('[data-catalogue-mobile-sort]'));
      await page.locator('.catalogue-sort-sheet select').selectOption('az');
      assert.ok(page.url().includes('orden=az'), `${width}: ordenar desde la hoja`);
      assert.equal(await page.locator('.catalogue-sort-sheet').count(), 0, `${width}: elegir orden cierra la hoja`);
    }
    await filtrar(page, 'pais', 'irlanda');
    assert.equal(await visible(), await cumplen(['espana', 'irlanda']), `${width}: dos países suman`);
    await filtrar(page, 'tiene', 'lugares');
    assert.equal(await visible(), await cumplen(['espana', 'irlanda'], 'lugares'), `${width}: filtros combinados`);
    assert.ok(page.url().includes('pais=espana') && page.url().includes('tiene=lugares'), `${width}: estado en la URL`);

    await page.getByRole('button', { name: 'Restablecer' }).click();
    await page.waitForFunction((n) => parseInt(document.querySelector('[data-atlas-count]').textContent, 10) === n, total);
    assert.equal(await visible(), total, `${width}: restablecer`);
    await cerrarHoja(page);

    await page.locator('input[data-filter="q"]').fill('pessoa');
    const found = await visible();
    assert.ok(found >= 1 && found < total, `${width}: búsqueda`);
    await page.locator('input[data-filter="q"]').fill('zzzz-sin-resultados');
    assert.equal(await visible(), 0);
    assert.equal(await page.locator('[data-atlas-empty]').isVisible(), true, `${width}: estado vacío`);
    if (width < 900) await pulsarFlotante(page.locator('[data-catalogue-refine-toggle]'));
    await page.getByRole('button', { name: 'Restablecer' }).click();
    await page.waitForFunction((n) => parseInt(document.querySelector('[data-atlas-count]').textContent, 10) === n, total);

    // Estado compartible: abrir con filtros en la URL.
    await page.goto(`${BASE}/atlas-literario/?pais=espana`);
    await page.waitForSelector('[data-catalogue-filters] fieldset:not([disabled])', { state: 'attached' });
    assert.equal(await visible(), spain, `${width}: filtros desde la URL`);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}: sin desborde`);
    assert.deepEqual(errors, [], `${width}: sin errores de consola`);
    await context.close();
  }
  // Teclado: «Mostrar más» con foco + Enter lleva el foco a la primera entrada
  // nueva (nunca a BODY), en la última tanda y en una intermedia (fixture).
  const focusInfo = (page) => page.evaluate(() => {
    const el = document.activeElement;
    const card = el && el.closest('[data-atlas-card]');
    const cards = Array.from(document.querySelectorAll('[data-atlas-card]'));
    return {
      tag: el ? el.tagName : null,
      cardIndex: card ? cards.indexOf(card) : -1,
      visible: Boolean(el && el.getClientRects().length),
      buttonVisible: !document.querySelector('[data-atlas-more-wrap]').hidden,
      status: document.querySelector('[data-atlas-count]').textContent,
    };
  });
  for (const width of [390, 1280]) {
    const context = await browser.newContext({ viewport: { width, height: 900 } });
    await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(`${BASE}/atlas-literario/`);
    await page.waitForSelector('[data-catalogue-filters] fieldset:not([disabled])', { state: 'attached' });
    const total = await page.locator('[data-atlas-card]').count();
    // El catálogo real crece: se recorren todas las tandas de 24, sea cual sea el total.
    assert.ok(total > 24, `${width}: el catálogo real necesita más de una tanda (${total})`);
    const batches = Math.ceil(total / 24);
    let info;
    for (let batch = 1; batch < batches; batch += 1) {
      await page.locator('[data-atlas-more]').focus();
      await page.keyboard.press('Enter');
      info = await focusInfo(page);
      assert.equal(info.tag, 'A', `${width}: tanda ${batch + 1}, foco en un enlace (${info.tag})`);
      assert.equal(info.cardIndex, batch * 24, `${width}: tanda ${batch + 1}, foco en la primera entrada nueva`);
    }
    assert.ok(info.visible && !info.buttonVisible, `${width}: destino visible y botón retirado`);
    assert.match(info.status, /se muestran todos/, `${width}: anuncio de la ampliación`);
    await page.keyboard.press('Tab');
    info = await focusInfo(page);
    assert.notEqual(info.tag, 'BODY', `${width}: el siguiente Tab sigue en el contenido`);

    // Restablecer por teclado no deja el foco en el botón deshabilitado.
    await filtrar(page, 'pais', 'irlanda');
    assert.equal(await page.locator('[data-atlas-more-wrap]').isHidden(), true, `${width}: total <= 24 sin botón`);
    await page.getByRole('button', { name: 'Restablecer' }).focus();
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => document.querySelector('button[type="reset"]').disabled);
    const destino = width < 900 ? '[data-catalogue-apply]' : 'input[data-filter="q"]';
    assert.equal(await page.evaluate((s) => document.activeElement.matches(s), destino), true, `${width}: foco tras restablecer`);
    await context.close();

    // Fixture con el triple de entradas: tanda intermedia con el botón presente.
    const fixture = await browser.newContext({ viewport: { width, height: 900 } });
    await fixture.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} });
    await fixture.route(/\/assets\/atlas-catalogue\.js/, async (route) => {
      const response = await route.fetch();
      const clone = "document.querySelectorAll('[data-atlas-card]').forEach(function (c) { c.parentNode.appendChild(c.cloneNode(true)); c.parentNode.appendChild(c.cloneNode(true)); });\n";
      await route.fulfill({ response, body: clone + (await response.text()) });
    });
    const big = await fixture.newPage();
    big.on('pageerror', (e) => errors.push(e.message));
    await big.goto(`${BASE}/atlas-literario/`);
    await big.waitForSelector('[data-catalogue-filters] fieldset:not([disabled])', { state: 'attached' });
    const bigTotal = await big.locator('[data-atlas-card]').count();
    await big.locator('[data-atlas-more]').focus();
    await big.keyboard.press('Enter');
    info = await focusInfo(big);
    assert.equal(info.cardIndex, 24, `${width}: tanda intermedia, foco en la entrada 25`);
    assert.ok(info.buttonVisible, `${width}: tanda intermedia conserva el botón`);
    assert.equal(info.status, `${bigTotal} resultados · se muestran 48`, `${width}: anuncio intermedio`);
    // Puntero: el clic sigue el mismo criterio.
    await big.locator('[data-atlas-more]').click();
    info = await focusInfo(big);
    assert.equal(info.cardIndex, 48, `${width}: clic, foco en la entrada 49`);
    assert.ok(await big.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}: sin desborde`);
    assert.deepEqual(errors, [], `${width}: sin errores de consola (teclado)`);
    await fixture.close();
  }

  const nojs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 900 } });
  const page = await nojs.newPage();
  await page.goto(`${BASE}/atlas-literario/`);
  assert.ok((await page.locator('[data-atlas-card]:visible').count()) >= 20, 'sin JS se ven todas las ciudades');
  await nojs.close();
  console.log('PASS atlas catalogue: filtros, búsqueda, URL, restablecer, vacío, teclado en Mostrar más y sin JS');
} finally {
  await browser.close();
}
