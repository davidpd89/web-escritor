import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { visibleFacet, TYPE_FACETS } from './lib/catalogue-panel.mjs';

// Descubrimiento móvil del catálogo (#1004): en ≤900 px la búsqueda queda a la vista y el
// resto de filtros se pliega tras «Filtros», para que la primera tarjeta aparezca tras un
// scroll corto. En main, a 390×844 la primera tarjeta empezaba a 1.985 px tras 1.228 px de filtros.
const origin = process.env.QA_ORIGIN || 'http://127.0.0.1:4173';
const url = `${origin}/recomendaciones/`;
// px desde el inicio. Con el diseño vigente (#2103) la primera tarjeta empieza a 1097 px a 320 y a
// 1061 px a 390; el margen sigue detectando filtros sin plegar (suman más de 1.000 px).
const CARD_BUDGET = 1150;
const VIEWPORT_HEIGHT = 844;
const browser = await chromium.launch({ headless: true });

async function open(width, options = {}) {
  // Móvil de verdad (isMobile + hasTouch): barras de desplazamiento superpuestas, como en un teléfono. En el Chromium de
  // escritorio sin barras, `html:has(dialog:modal){scrollbar-gutter:stable}` reserva 15 px fantasma al abrir Filtros, la
  // cabecera (336 px de contenido en 335 disponibles a 390) pasa a dos líneas y la búsqueda baja 21 px: 261 → 282 (17/12).
  const context = await browser.newContext({ viewport: { width, height: VIEWPORT_HEIGHT }, reducedMotion: 'reduce', isMobile: true, hasTouch: true, ...options });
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
    const card = await top(page, '.catalogue-card:not([hidden])');
    assert.ok(card <= CARD_BUDGET, `${width}px: la primera tarjeta empieza a ${card} px (presupuesto ${CARD_BUDGET})`);
    const search = page.locator('[data-filter="q"]');
    assert.equal(await search.isVisible(), true, `${width}px: la búsqueda no está a la vista`);
    assert.ok(await top(page, '[data-filter="q"]') < 844, `${width}px: la búsqueda queda fuera de la primera pantalla`);
    const toggle = page.locator('[data-catalogue-refine-toggle]');
    assert.equal(await toggle.isVisible(), true, `${width}px: falta el acceso a Filtros`);
    assert.equal(await toggle.isEnabled(), true, `${width}px: Filtros sigue deshabilitado con JS`);
    assert.equal(await toggle.getAttribute('aria-expanded'), 'false');
    assert.equal(await page.locator('[data-catalogue-refine]').isVisible(), false, `${width}px: los filtros no se pliegan`);
    assert.equal(await page.locator('[data-catalogue-mobile-sort]').isVisible(), true, `${width}px: el orden no está accesible`);
    await page.evaluate(()=>{const aviso=document.createElement('aside');aviso.className='dp-guia-aviso';aviso.dataset.qaGuide='';aviso.style.width='280px';aviso.style.height='120px';document.body.append(aviso);document.documentElement.setAttribute('data-guia-aviso','catalogo');});
    const guideBottom=await page.locator('[data-qa-guide]').evaluate(el=>el.getBoundingClientRect().bottom);
    const toolsTop=await page.locator('.catalogue-mobile-tools').evaluate(el=>el.getBoundingClientRect().top);
    assert.ok(guideBottom<=toolsTop,`${width}px: la guía tapa Ordenar/Filtrar`);
    await page.locator('[data-qa-guide]').evaluate(el=>{el.remove();document.documentElement.removeAttribute('data-guia-aviso');});
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    assert.ok(overflow <= 0, `${width}px: scroll horizontal de ${overflow} px`);
    console.log(`${width}px: primera tarjeta a ${card} px`);
    await context.close();
  }

  // Recorrido de teclado a 390 px: abrir, filtrar, Escape, restablecer.
  {
    const { context, page } = await open(390);
    const toggle = page.locator('[data-catalogue-refine-toggle]');
    const count = page.locator('[data-catalogue-count]');
    const total = await count.innerText();
    const searchTop = await top(page, '[data-filter="q"]');
    await toggle.focus();
    await page.keyboard.press('Enter');
    assert.equal(await toggle.getAttribute('aria-expanded'), 'true', 'Enter no abre Filtros');
    assert.equal(await page.locator('[data-catalogue-refine]').isVisible(), true);
    assert.equal(await top(page, '[data-filter="q"]'), searchTop, 'abrir Filtros desplaza la búsqueda');
    // El «Tipo de libro» que ve el lector (#2728: el grupo antiguo queda fuera de escena y no recibe el foco).
    const TYPE = await visibleFacet(page, TYPE_FACETS);
    assert.ok(TYPE, 'hay un grupo de tipo a la vista');
    const firstBox = () => page.locator(`[data-facet-group="${TYPE}"] input[data-facet]:not(:disabled)`).first();
    const openType = () => page.locator(`details[data-facet-group="${TYPE}"]`).evaluate(el => { el.open = true; });
    await openType();
    const box = firstBox();
    await box.focus();
    await page.keyboard.press('Space');
    assert.equal(await box.isChecked(), true);
    assert.match(await toggle.innerText(), /1 activo\b/, 'el botón no resume el filtro activo');
    assert.notEqual(await count.innerText(), total, 'el filtro no cambia el recuento');
    assert.match(page.url(), new RegExp(`#${TYPE}=`), 'el filtro no llega a la URL compartible');
    await page.keyboard.press('Escape');
    // El navegador avisa del cierre («close») en una tarea posterior a la tecla: leerlo al instante era una carrera.
    await page.waitForFunction(() => document.querySelector('[data-catalogue-refine-toggle]').getAttribute('aria-expanded') === 'false', null, { timeout: 5000 }).catch(() => {});
    assert.equal(await toggle.getAttribute('aria-expanded'), 'false', 'Escape no cierra Filtros');
    assert.equal(await page.locator('[data-catalogue-refine]').isVisible(), false);
    assert.equal(await toggle.evaluate(e => e === document.activeElement), true, 'Escape no devuelve el foco a Filtros');
    assert.match(await toggle.innerText(), /1 activo\b/, 'el resumen se pierde al cerrar');
    await page.keyboard.press('Enter');
    await page.locator('[data-catalogue-refine] button[type="reset"]').click();
    await page.waitForFunction(k => !location.hash.includes(`${k}=`), TYPE);
    assert.doesNotMatch(await toggle.innerText(), /activo/, 'Restablecer no limpia el resumen');
    assert.equal(await count.innerText(), total, 'Restablecer no recupera el recuento');
    // «Aplicar filtros» (pie del panel) hace lo mismo que «Ver N libros»: cierra la hoja y deja los resultados
    // a la vista, sin recargar. Antes se quedaba abierta y parecía que no pasaba nada (QA en vivo 16/12).
    await page.evaluate(() => { window.__sinRecarga = true; });
    await openType();
    await firstBox().focus();
    await page.keyboard.press('Space');
    await page.locator('[data-catalogue-refine] button[type="submit"]').click();
    await page.waitForFunction(() => !document.querySelector('[data-catalogue-refine]').open, null, { timeout: 5000 });
    assert.equal(await toggle.getAttribute('aria-expanded'), 'false', '«Aplicar filtros» no cierra Filtros');
    await page.waitForFunction(() => { const top = document.querySelector('.catalogue-results-head').getBoundingClientRect().top; return top > -60 && top < 220; }, null, { timeout: 5000 });
    assert.equal(await page.evaluate(() => window.__sinRecarga === true), true, '«Aplicar filtros» recarga la página');
    // La página baja sola a los resultados: «Filtrar» y «Ordenar» tienen que seguir a la vista (31/12).
    assert.equal(await page.evaluate(() => document.documentElement.hasAttribute('data-bajando')), false, 'al aplicar filtros se esconde la barra de Filtrar y Ordenar');
    await toggle.focus(); await page.keyboard.press('Enter');
    await page.locator('[data-catalogue-refine] button[type="reset"]').click();
    await page.waitForFunction(k => !location.hash.includes(`${k}=`), TYPE);
    // El orden sigue en la cabecera de resultados y abrir ficha no depende de los filtros.
    await page.keyboard.press('Escape');
    await page.locator('[data-catalogue-mobile-sort]').click();
    await page.locator('.catalogue-sort-sheet select').selectOption('fecha_asc');
    assert.match(page.url(), /orden=fecha_asc/);
    assert.ok(await page.locator('.catalogue-card:not([hidden]) .catalogue-card__ficha').first().getAttribute('href'));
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
    const desktopCard = await top(page, '.catalogue-card:not([hidden])');
    assert.ok(desktopCard < VIEWPORT_HEIGHT, `1280px: la primera tarjeta baja de la primera pantalla (${desktopCard} px, pantalla ${VIEWPORT_HEIGHT})`);
    await context.close();
  }

  // Sin JS: libros y enlaces disponibles; Filtros no es una acción falsa.
  {
    const { context, page } = await open(390, { javaScriptEnabled: false });
    assert.ok(await page.locator('.catalogue-card .catalogue-card__ficha[href]').count() > 0, 'sin JS no hay fichas enlazadas');
    // La cabecera sin JS del sitio añade ~64 px; lo que importa es que los filtros (inútiles sin JS) no se interpongan.
    assert.equal(await page.locator('[data-catalogue-refine]').isVisible(), false, 'sin JS los filtros deshabilitados ocupan la pantalla');
    assert.ok(await top(page, '.catalogue-card') <= CARD_BUDGET + 100, 'sin JS la primera tarjeta queda lejos');
    assert.equal(await page.locator('[data-catalogue-refine-toggle]').isDisabled(), true, 'sin JS Filtros parece utilizable');
    await context.close();
  }
} finally {
  await browser.close();
}
console.log('PASS catalogue mobile discovery');
