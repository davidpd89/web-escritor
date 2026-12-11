// Filtros con casillas junto al catálogo: tipo de libro, varias opciones a la vez y recuentos dependientes.
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const base = process.env.RECOMMENDATIONS_BASE_URL || process.env.QA_BASE_URL || 'http://127.0.0.1:4173';
// En móvil (≤900 px) los filtros se pliegan tras «Filtros» (#1004): abrirlos como haría el lector.
const openFilters = async page => { const toggle = page.locator('[data-catalogue-refine-toggle]'); if (await toggle.isVisible() && await toggle.getAttribute('aria-expanded') === 'false') await toggle.click(); };
// En móvil el cajón es modal y la URL se fija al pulsar «Ver N libros»: confirmar, leer el hash y reabrir.
const closeFilters = async page => { if (await page.evaluate(() => document.querySelector('[data-catalogue-refine-dialog]')?.open)) await page.locator('[data-catalogue-refine-apply]').click(); };
const committedHash = async page => { await closeFilters(page); const hash = await page.evaluate(() => location.hash); await openFilters(page); return hash; };
const browser = await chromium.launch(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH } : {});
try {
  for (const viewport of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    const page = await browser.newPage({ viewport });
    const errors = [];
    page.on('pageerror', error => errors.push(String(error)));
    // Sin intro ni popup de newsletter: con más libros la prueba dura más y el popup tapaba las casillas.
    await page.addInitScript(() => { try { sessionStorage.setItem('dp-intro-seen', '1'); localStorage.setItem('nl-popup-ts', String(Date.now())); localStorage.setItem('nl-subscribed', '1'); } catch {} });
    await page.goto(`${base}/recomendaciones/`, { waitUntil: 'load' });
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    // El botón «Filtros» del móvil lo prepara la vista mejorada: se abre cuando ya está lista.
    await openFilters(page);
    const box = (facet, value) => page.locator(`input[data-facet="${facet}"][value="${value}"]`);
    const visibleBooks = () => page.locator('[data-catalogue-book]:not([hidden])');
    await page.locator('input[data-facet="grupo"]').first().waitFor({ state: 'attached' });
    await page.waitForFunction(() => !document.querySelector('input[data-facet="grupo"]').disabled || document.querySelector('[data-facet-count]').textContent.includes('('));
    // Los recuentos los pinta el JS después de cargar: sin esperar a que todos tengan número, la suma salía 0 (run 41985418402).
    await page.waitForFunction(() => [...document.querySelectorAll('input[data-facet="grupo"]')].every(r => /\d/.test(r.parentElement.querySelector('small')?.textContent || '')));
    // Por defecto se ven los ya publicados: el total es el del contador, no el de todas las fichas del HTML.
    const total = Number((await page.locator('[data-catalogue-count]').textContent()).replace(/\./g, '').match(/\d+/)[0]);
    const types = await page.locator('input[data-facet="grupo"]').evaluateAll(list => list.map(r => ({ value: r.value, count: Number(r.parentElement.querySelector('small').textContent.replace(/\D/g, '')), checked: r.checked })));
    assert.ok(types.length >= 2 && types.every(t => !t.checked), 'Ningún tipo marcado: se ven todos los libros');
    assert.equal(types[0].value, 'novela', '«Novela» es la primera categoría');
    assert.equal(types.reduce((sum, t) => sum + t.count, 0), total, 'Cada libro pertenece a un único tipo');
    // Las casillas viven junto al catálogo (columna lateral), no encima.
    const layout = await page.evaluate(() => { const side = document.querySelector('.catalogue-sidebar').getBoundingClientRect(), grid = document.querySelector('[data-catalogue-grid]').getBoundingClientRect(); return { sideRight: side.right, gridLeft: grid.left, sideBottom: side.bottom, gridTop: grid.top }; });
    if (viewport.width > 900) assert.ok(layout.sideRight <= layout.gridLeft + 1, 'En escritorio los filtros quedan al lado del catálogo');

    const dates = await visibleBooks().evaluateAll(cards => cards.map(c => c.dataset.published || (c.dataset.publishedMonth ? c.dataset.publishedMonth + '-01' : c.dataset.year ? c.dataset.year + '-01-01' : '')));
    const dated = dates.filter(Boolean);
    assert.deepEqual(dated, [...dated].sort().reverse(), 'Orden por defecto: publicación más reciente primero');

    for (const option of types.filter(t => t.count > 0)) {
      await page.locator(`details[data-facet-group="grupo"]`).evaluate(el => { el.open = true; });
      await box('grupo', option.value).check();
      await page.waitForFunction(() => !document.querySelector('[data-facets-pending]'));
      const groups = await visibleBooks().evaluateAll(cards => cards.map(c => c.dataset.group));
      assert.ok(groups.length > 0 && groups.every(group => group === option.value), `Filtrar por ${option.value} solo muestra ese tipo`);
      assert.match(await committedHash(page), new RegExp(`grupo=${option.value}`));
      await box('grupo', option.value).uncheck();
      await page.waitForFunction(() => !document.querySelector('[data-facets-pending]'));
    }

    // Varias opciones dentro de un mismo filtro suman (O); cruzar filtros distintos restringe (Y).
    await page.locator('details[data-facet-group="genero"]').evaluate(el => { el.open = true; });
    await box('genero', 'fantasia').check();
    await page.waitForFunction(() => !document.querySelector('[data-facets-pending]'));
    const fantasy = await visibleBooks().count();
    await box('genero', 'terror').check();
    await page.waitForFunction(() => !document.querySelector('[data-facets-pending]'));
    const either = await visibleBooks().count();
    assert.ok(either >= fantasy, 'Fantasía O Terror muestra al menos los de Fantasía');
    const eitherIds = await visibleBooks().evaluateAll(cards => cards.map(c => c.dataset.categories.split(' ').some(x => x === 'fantasia' || x === 'terror')));
    assert.ok(eitherIds.every(Boolean), 'Cada libro visible tiene Fantasía o Terror');
    assert.match(await committedHash(page), /genero=fantasia.*genero=terror|genero=terror.*genero=fantasia/);
    await page.goto(`${base}/recomendaciones/#genero=fantasia&genero=terror`, { waitUntil: 'load' });
    await page.waitForFunction(() => document.querySelector('input[data-facet="genero"][value="terror"]')?.checked);
    assert.equal(await visibleBooks().count(), Math.min(either, 24), 'Recuperar la URL restaura la selección múltiple');
    await page.waitForFunction(() => [...document.querySelectorAll('[data-rating-book]')].every(box => box.hidden || box.textContent.trim()));
    const ratings = (await page.locator('[data-rating-book] a').allTextContents()).map(t => t.replace(/\s+/g, ' ').trim());
    // Las tarjetas sin nota verificada no pintan nada (David, 2026-11-08): puede no haber ninguna en esta página.
    assert.ok(ratings.every(text => /^(Goodreads|Amazon|Hardcover|Google Books)/.test(text) && (/\d,\d+\s+\(\d/.test(text) || /· (ver opiniones|menos de 5 valoraciones)$/.test(text)) && !/0,0 \(0\)/.test(text)), 'Valoración: fuente y nota (n) verificada, o enlace neutro; nunca 0,0 (0)');
    const tagCounts = await page.locator('[data-catalogue-book] .catalogue-tags li').evaluateAll(list => list.length);
    assert.ok(await page.locator('[data-catalogue-book]').evaluateAll(cards => cards.every(c => c.querySelectorAll('.catalogue-tags li').length <= 3)), 'Máximo 3 categorías por tarjeta');
    assert.ok(tagCounts >= 0);
    assert.equal(await page.locator('.catalogue-extra-tags').count(), 0, 'Sin desplegable de «Más categorías» en las tarjetas');

    // Filtros dependientes: con un tipo elegido, las opciones sin libros compatibles quedan desactivadas y vuelven al quitarlo.
    await openFilters(page);
    await page.locator('[type="reset"]').first().click();
    await page.waitForFunction(() => document.querySelectorAll('input[data-facet]:checked').length === 0);
    await page.locator('details[data-facet-group="grupo"]').evaluate(el => { el.open = true; });
    await box('grupo', 'cocina').check();
    await page.waitForFunction(() => !document.querySelector('[data-facets-pending]'));
    const disabledNow = await page.locator('input[data-facet="genero"]:disabled').evaluateAll(list => list.map(o => o.value));
    assert.ok(disabledNow.length > 0, 'Con «Cocina» hay géneros sin libros desactivados');
    // Como en la vista por defecto, cuentan los ya publicados: un próximo lanzamiento no reactiva la opción.
    const releasedIn = (group, value) => page.locator(`[data-catalogue-book][data-group="${group}"][data-categories~="${value}"]`).evaluateAll(cards => cards.filter(c => { const d = c.dataset.published || c.dataset.publishedMonth || c.dataset.year || ''; return !d || d <= new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Madrid'}).format(new Date()); }).length);
    for (const value of disabledNow.slice(0, 5)) {
      assert.equal(await releasedIn('cocina', value), 0, `La opción desactivada ${value} no tiene libros de cocina publicados`);
    }
    await box('grupo', 'cocina').uncheck();
    await page.waitForFunction(() => !document.querySelector('[data-facets-pending]'));
    const stillDisabled = await page.locator('input[data-facet="genero"]:disabled').evaluateAll(list => list.map(o => o.value));
    // Cuentan los ya publicados (vista por defecto); una categoría con solo próximos lanzamientos también se desactiva.
    const releasedWith = value => page.locator(`[data-catalogue-book][data-categories~="${value}"]`).evaluateAll(cards => cards.filter(c => { const d = c.dataset.published || c.dataset.publishedMonth || c.dataset.year || ''; return !d || d <= new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Madrid'}).format(new Date()); }).length);
    for (const value of stillDisabled) assert.equal(await releasedWith(value), 0, `Sin tipo elegido solo queda desactivado lo que no tiene ningún libro publicado (${value})`);
    assert.ok(stillDisabled.length < disabledNow.length, 'Quitar el tipo vuelve a activar opciones');
    assert.deepEqual(errors, [], 'Sin errores de JavaScript');
    await page.close();
  }
  console.log('PASS filtros con casillas, tipo de libro y orden por fecha (escritorio y móvil).');
} finally {
  await browser.close();
}
