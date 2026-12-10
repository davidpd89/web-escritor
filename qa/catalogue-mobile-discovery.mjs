import assert from 'node:assert/strict';
import { chromium } from 'playwright';

// Descubrimiento móvil del catálogo (#1004): en ≤900 px la búsqueda queda a la vista y el
// resto de filtros se pliega tras «Filtros», para que la primera tarjeta aparezca tras un
// scroll corto. En main, a 390×844 la primera tarjeta empezaba a 1.985 px tras 1.228 px de filtros.
const origin = process.env.QA_ORIGIN || 'http://127.0.0.1:4173';
const url = `${origin}/recomendaciones/`;
// px desde el inicio. Móvil compacto (GPT d3, 10/12): la primera portada a <=450 px a 390x844
// (medido 446); 320 px suma una línea de controles. 768 conserva el presupuesto del encargo #1004.
const CARD_BUDGETS = { 320: 520, 390: 460, 768: 1000 };
const VIEWPORT_HEIGHT = 844;
const browser = await chromium.launch({ headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH } : {}) });

async function open(width, options = {}) {
  const context = await browser.newContext({ viewport: { width, height: VIEWPORT_HEIGHT }, reducedMotion: 'reduce', ...options });
  await context.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  const page = await context.newPage();
  await page.goto(options.hash ? url + options.hash : url, { waitUntil: 'load' });
  if (options.javaScriptEnabled !== false) await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
  return { context, page };
}
const top = (page, selector) => page.locator(selector).first().evaluate(e => Math.round(e.getBoundingClientRect().top + scrollY));

try {
  for (const width of [320, 390, 768]) {
    const { context, page } = await open(width);
    const card = await top(page, '[data-catalogue-book]:not([hidden])');
    assert.ok(card <= CARD_BUDGETS[width], `${width}px: la primera tarjeta empieza a ${card} px (presupuesto ${CARD_BUDGETS[width]})`);
    const search = page.locator('[data-filter="q"]');
    assert.equal(await search.isVisible(), true, `${width}px: la búsqueda no está a la vista`);
    assert.ok(await top(page, '[data-filter="q"]') < 844, `${width}px: la búsqueda queda fuera de la primera pantalla`);
    const toggle = page.locator('[data-catalogue-refine-toggle]');
    assert.equal(await toggle.isVisible(), true, `${width}px: falta el acceso a Filtros`);
    assert.equal(await toggle.isEnabled(), true, `${width}px: Filtros sigue deshabilitado con JS`);
    assert.equal(await toggle.getAttribute('aria-expanded'), 'false');
    assert.equal(await page.locator('[data-catalogue-refine]').isVisible(), false, `${width}px: los filtros no se pliegan`);
    assert.equal(await page.locator('[data-filter="orden"]').isVisible(), true, `${width}px: el orden no está accesible`);
    // Los rótulos «Mostrar» y «Ordenar por» se ocultan a la vista en móvil (font-size:0), no al lector de pantalla.
    for (const name of ['Mostrar', 'Ordenar por']) assert.equal(await page.getByRole('combobox', { name, exact: true }).count(), 1, `${width}px: el desplegable «${name}» perdió su nombre accesible`);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    assert.ok(overflow <= 0, `${width}px: scroll horizontal de ${overflow} px`);
    console.log(`${width}px: primera tarjeta a ${card} px`);
    await context.close();
  }

  // Cajón a 390 px (D1, GPT r2): abrir con teclado, filtrar detrás, «Ver» confirma; Escape, cerrar y Atrás
  // cancelan (vuelve lo que había al abrir); la URL no cambia hasta confirmar; restablecer desde el cajón.
  {
    const { context, page } = await open(390);
    const toggle = page.locator('[data-catalogue-refine-toggle]');
    const dialog = page.locator('[data-catalogue-refine-dialog]');
    const refine = page.locator('[data-catalogue-refine]');
    const see = page.locator('[data-catalogue-refine-apply]');
    const count = page.locator('[data-catalogue-count]');
    const boxes = page.locator('[data-facet-group="grupo"] input[data-facet]');
    const total = await count.innerText();
    const searchTop = await top(page, '[data-filter="q"]');
    const isOpen = () => dialog.evaluate(d => d.open && d.matches(':modal') && d.contains(document.querySelector('[data-catalogue-refine]')));
    const focusOnToggle = () => toggle.evaluate(e => e === document.activeElement);
    await toggle.focus();
    await page.keyboard.press('Enter');
    assert.equal(await toggle.getAttribute('aria-expanded'), 'true', 'Enter no abre Filtros');
    assert.equal(await isOpen(), true, 'Filtros no abre el cajón modal con el panel dentro');
    assert.equal(await refine.isVisible(), true);
    const box = await dialog.evaluate(d => { const r = d.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height) }; });
    assert.ok(box.w >= 390 && box.h >= 844, `el cajón no ocupa la pantalla (${box.w}×${box.h})`);
    assert.equal(await see.isVisible(), true, 'falta «Ver N» en el pie del cajón');
    assert.equal(await page.locator('[data-catalogue-refine-close]').isVisible(), true, 'falta cerrar en la cabecera del cajón');
    const before = page.url();
    await boxes.first().focus();
    await page.keyboard.press('Space');
    assert.equal(await boxes.first().isChecked(), true);
    assert.notEqual(await count.innerText(), total, 'el filtro no cambia el recuento');
    assert.match(await see.innerText(), /^ver \d/i, '«Ver» no muestra el recuento');
    assert.equal(page.url(), before, 'la URL cambia antes de confirmar');
    await see.click();
    assert.equal(await toggle.getAttribute('aria-expanded'), 'false', '«Ver» no cierra el cajón');
    assert.equal(await dialog.evaluate(d => d.open), false);
    assert.equal(await refine.isVisible(), false, 'el panel no vuelve plegado a su sitio');
    assert.equal(await focusOnToggle(), true, 'cerrar no devuelve el foco a Filtros');
    assert.match(page.url(), /#grupo=/, 'el filtro confirmado no llega a la URL compartible');
    assert.match(await toggle.innerText(), /1 activo\b/, 'el botón no resume el filtro activo');
    assert.equal(await page.locator('[data-catalogue-refine-apply]:visible').count(), 0, '«Ver» queda fuera del cajón');
    const confirmed = page.url(), filtered = await count.innerText();
    // Escape cancela lo cambiado desde que se abrió.
    await page.keyboard.press('Enter');
    await boxes.nth(1).check();
    assert.match(await toggle.innerText(), /2 activos/);
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => !document.querySelector('[data-catalogue-refine-dialog]').open);
    assert.equal(await focusOnToggle(), true, 'Escape no devuelve el foco a Filtros');
    assert.match(await toggle.innerText(), /1 activo\b/, 'Escape no descarta lo cambiado');
    assert.equal(await boxes.nth(1).isChecked(), false);
    assert.equal(page.url(), confirmed, 'Escape cambia la URL');
    assert.equal(await count.innerText(), filtered, 'Escape no recupera el recuento');
    // Atrás cierra el cajón y cancela, sin salir de la página.
    await toggle.click();
    await boxes.nth(1).check();
    await page.goBack();
    await page.waitForFunction(() => !document.querySelector('[data-catalogue-refine-dialog]').open);
    assert.equal(page.url(), confirmed, 'Atrás no vuelve a la URL confirmada');
    assert.equal(await boxes.nth(1).isChecked(), false, 'Atrás no descarta lo cambiado');
    assert.match(await toggle.innerText(), /1 activo\b/);
    // Cerrar (×) también cancela.
    await toggle.click();
    await boxes.nth(1).check();
    await page.locator('[data-catalogue-refine-close]').click();
    await page.waitForFunction(() => !document.querySelector('[data-catalogue-refine-dialog]').open);
    assert.equal(await boxes.nth(1).isChecked(), false, 'cerrar no descarta lo cambiado');
    // Cero resultados (GPT r2 09/12): «Ver» desactivado, motivo visible y anunciado; cerrar sigue cancelando.
    await toggle.click();
    await refine.locator('[data-filter="desde"]').fill('2100-12-31');
    await page.waitForFunction(() => document.querySelector('[data-catalogue-refine-apply]').disabled);
    assert.equal(await page.locator('[data-catalogue-refine-none]').isVisible(), true, 'cero resultados sin motivo en el cajón');
    await page.waitForFunction(() => /Ningún/.test(document.querySelector('[data-catalogue-refine-status]').textContent));
    await page.locator('[data-catalogue-refine-close]').click();
    await page.waitForFunction(() => !document.querySelector('[data-catalogue-refine-dialog]').open);
    assert.equal(page.url(), confirmed, 'cancelar desde cero resultados cambia la URL');
    assert.equal(await see.isDisabled(), false, '«Ver» sigue desactivado tras cancelar');
    await page.waitForFunction(() => !document.querySelector('[data-catalogue-refine-status]').textContent);
    // Restablecer dentro del cajón y confirmar.
    await toggle.click();
    await refine.locator('button[type="reset"]').click();
    await page.waitForFunction(() => !document.querySelector('[data-catalogue-refine-count]').textContent.trim());
    await see.click();
    await page.waitForFunction(() => !location.hash.includes('grupo='));
    assert.doesNotMatch(await toggle.innerText(), /activo/, 'Restablecer no limpia el resumen');
    assert.equal(await count.innerText(), total, 'Restablecer no recupera el recuento');
    assert.equal(await top(page, '[data-filter="q"]'), searchTop, 'el cajón desplaza la búsqueda');
    // El orden sigue en la cabecera de resultados y abrir ficha no depende de los filtros.
    await page.selectOption('[data-filter="orden"]', 'fecha_asc');
    assert.match(page.url(), /orden=fecha_asc/);
    assert.ok(await page.locator('[data-catalogue-book]:not([hidden]) .rl-book__title a').first().getAttribute('href'));
    // Pasar a escritorio con el cajón abierto: se cierra, conserva lo elegido y el panel vuelve al lateral.
    await toggle.click();
    await boxes.first().check();
    await page.setViewportSize({ width: 1280, height: VIEWPORT_HEIGHT });
    await page.waitForFunction(() => !document.querySelector('[data-catalogue-refine-dialog]').open);
    assert.equal(await refine.isVisible(), true, 'el panel no vuelve al lateral en escritorio');
    assert.match(page.url(), /#.*grupo=/, 'el cambio a escritorio pierde lo elegido');
    await context.close();
  }

  // «¿Qué te apetece sentir?» (D5): la faceta de emoción filtra como las demás casillas; el recuento de la casilla
  // es el de «Ver N» y cada ficha visible lleva esa emoción en sus datos. Sin veredictos publicados no hay faceta.
  {
    const { context, page } = await open(390);
    const group = page.locator('[data-facet-group="emocion"]');
    if (await group.count()) {
      await page.locator('[data-catalogue-refine-toggle]').click();
      await group.evaluate(e => { e.open = true; });
      assert.match(await group.locator('summary').innerText(), /apetece sentir/i);
      const box = group.locator('input[data-facet="emocion"]').first();
      const value = await box.getAttribute('value');
      assert.match(value, /^emocion-[a-z]+$/);
      const badge = Number((await box.locator('xpath=..').locator('[data-facet-count]').innerText()).replace(/\D/g, ''));
      assert.ok(badge > 0, `${value}: la casilla sale sin libros`);
      await box.check();
      assert.equal(Number((await page.locator('[data-catalogue-refine-apply]').innerText()).replace(/\D/g, '')), badge, `${value}: «Ver N» no coincide con la casilla`);
      await page.locator('[data-catalogue-refine-apply]').click();
      assert.match(page.url(), new RegExp('emocion=' + value));
      const cats = await page.locator('[data-catalogue-book]:visible').evaluateAll(cards => cards.map(c => c.dataset.categories.split(' ')));
      assert.ok(cats.length > 0 && cats.every(c => c.includes(value)), `${value}: hay fichas visibles sin esa emoción`);
      console.log(`emoción ${value}: ${badge} libros`);
    } else console.log('sin faceta de emoción (no hay veredictos publicados)');
    await context.close();
  }

  // URL compartida con filtros: el panel sigue plegado pero el resumen los cuenta.
  {
    const { context, page } = await open(390, { hash: '#formato=tapa-blanda&paginas=media' });
    const toggle = page.locator('[data-catalogue-refine-toggle]');
    assert.match(await toggle.innerText(), /2 activos/, 'los filtros de la URL no se resumen');
    assert.equal(await toggle.getAttribute('aria-expanded'), 'false');
    await context.close();
  }

  // Escritorio: panel siempre visible, sin botón de plegado.
  {
    const { context, page } = await open(1280);
    assert.equal(await page.locator('[data-catalogue-refine-toggle]').isVisible(), false, '1280px: el botón Filtros aparece en escritorio');
    assert.equal(await page.locator('[data-catalogue-refine]').isVisible(), true, '1280px: los filtros no se ven en escritorio');
    // Criterio: la primera tarjeta empieza dentro de la primera pantalla (alto del viewport), no un
    // número mágico que cada ajuste de cabecera/filtros (705 px tras #2011/#2015) deja atrás.
    const desktopCard = await top(page, '[data-catalogue-book]:not([hidden])');
    assert.ok(desktopCard < VIEWPORT_HEIGHT, `1280px: la primera tarjeta baja de la primera pantalla (${desktopCard} px, pantalla ${VIEWPORT_HEIGHT})`);
    await context.close();
  }

  // Sin JS: libros y enlaces disponibles; Filtros no es una acción falsa.
  {
    const { context, page } = await open(390, { javaScriptEnabled: false });
    assert.ok(await page.locator('[data-catalogue-book] .rl-book__title a[href]').count() > 0, 'sin JS no hay fichas enlazadas');
    // La cabecera sin JS del sitio añade ~64 px; lo que importa es que los filtros (inútiles sin JS) no se interpongan.
    assert.equal(await page.locator('[data-catalogue-refine]').isVisible(), false, 'sin JS los filtros deshabilitados ocupan la pantalla');
    assert.ok(await top(page, '[data-catalogue-book]') <= CARD_BUDGETS[390] + 100, 'sin JS la primera tarjeta queda lejos');
    assert.equal(await page.locator('[data-catalogue-refine-toggle]').isDisabled(), true, 'sin JS Filtros parece utilizable');
    await context.close();
  }
} finally {
  await browser.close();
}
console.log('PASS catalogue mobile discovery');
