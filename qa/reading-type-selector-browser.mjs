// Filtros con casillas junto al catálogo: tipo de libro, varias opciones a la vez y recuentos dependientes.
// Desde las categorías de Amazon (#2728) el «Tipo de libro» y el «Género» antiguos (grupo, genero) quedan fuera de escena:
// la prueba usa los grupos que ve el lector (visibleFacet) y lee los valores de cada tarjeta como el motor (cardFacetValues).
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const base = process.env.RECOMMENDATIONS_BASE_URL || process.env.QA_BASE_URL || 'http://127.0.0.1:4173';
import { openFilters, setFacet, visibleFacet, cardFacetValues, TYPE_FACETS, GENRE_FACETS } from './lib/catalogue-panel.mjs';
import {cataloguePageSize} from './lib/reading-catalogue.mjs';
const PAGE_SIZE = cataloguePageSize();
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
    // Las opciones de las rutas de Amazon (tipo, gen) las crea el motor: se espera a que estén y tengan número.
    await page.waitForFunction(keys => keys.some(k => { const d = document.querySelector(`details[data-facet-group="${k}"]`); return d && !d.hidden && !d.hasAttribute('data-facet-offstage') && d.querySelector('input[data-facet]'); }), TYPE_FACETS);
    const TYPE = await visibleFacet(page, TYPE_FACETS), GENRE = await visibleFacet(page, GENRE_FACETS);
    assert.ok(TYPE && GENRE && TYPE !== GENRE, `Se ven un grupo de tipo y otro de género (${TYPE}, ${GENRE})`);
    const visibleBooks = () => page.locator('[data-catalogue-book]:not([hidden])');
    const settle = () => page.waitForFunction(() => !document.querySelector('[data-facets-pending]'));
    const shownCount = async () => Number(((await page.locator('[data-catalogue-count]').textContent()).replace(/\./g, '').match(/\d+/) || ['0'])[0]);
    // Los recuentos los pinta el JS después de cargar: sin esperar a que todos tengan número, la suma salía 0 (run 41985418402).
    await page.waitForFunction(k => { const list = [...document.querySelectorAll(`input[data-facet="${k}"]`)]; return list.length >= 2 && list.every(r => /\d/.test(r.parentElement.querySelector('small')?.textContent || '')); }, TYPE);
    // Por defecto se ven los ya publicados: el total es el del contador, no el de todas las fichas del HTML.
    const total = await shownCount();
    const types = await page.locator(`input[data-facet="${TYPE}"]`).evaluateAll(list => list.map(r => ({ value: r.value, label: r.parentElement.querySelector('span')?.textContent.trim() || r.value, count: Number(r.parentElement.querySelector('small').textContent.replace(/\D/g, '')), checked: r.checked })));
    assert.ok(types.length >= 2 && types.every(t => !t.checked), 'Ningún tipo marcado: se ven todos los libros');
    if (TYPE === 'grupo') {
      assert.equal(types[0].value, 'novela', '«Novela» es la primera categoría');
      assert.equal(types.reduce((sum, t) => sum + t.count, 0), total, 'Cada libro pertenece a un único tipo');
    } else {
      // Una ficha puede estar en varias ramas de Amazon: cada opción cuenta como mucho el total y entre todas lo cubren.
      assert.ok(types.every(t => t.count <= total), 'Ninguna opción cuenta más libros que el total');
      assert.ok(types.reduce((sum, t) => sum + t.count, 0) >= total * 0.5, 'Las opciones de tipo cubren el catálogo');
    }
    // Las casillas viven junto al catálogo (columna lateral), no encima.
    const layout = await page.evaluate(() => { const side = document.querySelector('.catalogue-sidebar').getBoundingClientRect(), grid = document.querySelector('.catalogue-grid').getBoundingClientRect(); return { sideRight: side.right, gridLeft: grid.left, sideBottom: side.bottom, gridTop: grid.top }; });
    if (viewport.width > 900) assert.ok(layout.sideRight <= layout.gridLeft + 1, 'En escritorio los filtros quedan al lado del catálogo');

    const dates = await visibleBooks().evaluateAll(cards => cards.map(c => c.dataset.published || (c.dataset.publishedMonth ? c.dataset.publishedMonth + '-01' : c.dataset.year ? c.dataset.year + '-01-01' : '')));
    const dated = dates.filter(Boolean);
    assert.deepEqual(dated, [...dated].sort().reverse(), 'Orden por defecto: publicación más reciente primero');

    // Las opciones con más libros (todas, si es el «Tipo de libro» antiguo): filtrar muestra solo ese tipo y su número.
    const sample = TYPE === 'grupo' ? types.filter(t => t.count > 0) : [...types].sort((a, b) => b.count - a.count).slice(0, 5);
    for (const option of sample) {
      await setFacet(page, TYPE, option.value);
      await settle();
      const values = await cardFacetValues(page, TYPE);
      assert.ok(values.length > 0 && values.every(list => list.includes(option.value)), `Filtrar por ${TYPE}=${option.value} solo muestra ese tipo`);
      assert.equal(await shownCount(), option.count, `El contador de ${TYPE}=${option.value} es el de su casilla`);
      assert.match(await page.evaluate(() => location.hash), new RegExp(`${TYPE}=${option.value}`));
      await setFacet(page, TYPE, option.value, false);
      await settle();
    }

    // Varias opciones dentro de un mismo filtro suman (O); cruzar filtros distintos restringe (Y).
    const genres = (await page.locator(`input[data-facet="${GENRE}"]`).evaluateAll(list => list.filter(r => !r.disabled).map(r => ({ value: r.value, count: Number(r.parentElement.querySelector('small')?.textContent.replace(/\D/g, '') || 0) }))))
      .filter(g => g.count >= 5).sort((a, b) => b.count - a.count);
    assert.ok(genres.length >= 2, `Hay al menos dos géneros (${GENRE}) con libros`);
    const [g1, g2] = [genres[1], genres[2] || genres[0]];
    await setFacet(page, GENRE, g1.value);
    await settle();
    const first = await shownCount();
    await setFacet(page, GENRE, g2.value);
    await settle();
    const either = await shownCount();
    assert.ok(either >= first, `${g1.value} O ${g2.value} muestra al menos los de ${g1.value}`);
    const eitherIds = await cardFacetValues(page, GENRE);
    assert.ok(eitherIds.length > 0 && eitherIds.every(list => list.includes(g1.value) || list.includes(g2.value)), `Cada libro visible tiene ${g1.value} o ${g2.value}`);
    const hashNow = await page.evaluate(() => location.hash);
    assert.ok(hashNow.includes(`${GENRE}=${g1.value}`) && hashNow.includes(`${GENRE}=${g2.value}`), `El hash guarda las dos opciones (${hashNow})`);
    await page.goto(`${base}/recomendaciones/#${GENRE}=${g1.value}&${GENRE}=${g2.value}`, { waitUntil: 'load' });
    await page.waitForFunction(([k, v]) => document.querySelector(`input[data-facet="${k}"][value="${v}"]`)?.checked, [GENRE, g2.value]);
    await settle();
    assert.equal(await visibleBooks().count(), Math.min(either, PAGE_SIZE), 'Recuperar la URL restaura la selección múltiple');
    await page.waitForFunction(() => [...document.querySelectorAll('[data-rating-book]')].every(box => box.hidden || box.textContent.trim()));
    const ratings = (await page.locator('[data-rating-book] a').allTextContents()).map(t => t.replace(/\s+/g, ' ').trim());
    // Las tarjetas sin nota verificada no pintan nada (David, 2026-11-08): puede no haber ninguna en esta página.
    assert.ok(ratings.every(text => /^(Goodreads|Amazon|Hardcover|Google Books)/.test(text) && (/\d,\d+\s+\(\d/.test(text) || /· (ver opiniones|menos de 5 valoraciones)$/.test(text)) && !/0,0 \(0\)/.test(text)), 'Valoración: fuente y nota (n) verificada, o enlace neutro; nunca 0,0 (0)');
    const tagCounts = await page.locator('[data-catalogue-book] .catalogue-tags li').evaluateAll(list => list.length);
    assert.ok(await page.locator('[data-catalogue-book]').evaluateAll(cards => cards.every(c => c.querySelectorAll('.catalogue-tags li').length <= 3)), 'Máximo 3 categorías por tarjeta');
    assert.ok(tagCounts >= 0);
    assert.equal(await page.locator('.catalogue-extra-tags').count(), 0, 'Sin desplegable de «Más categorías» en las tarjetas');

    // Filtros dependientes: con un tipo elegido, las opciones sin libros compatibles quedan desactivadas y vuelven al quitarlo.
    await page.locator('[type="reset"]').first().click();
    await page.waitForFunction(() => document.querySelectorAll('input[data-facet]:checked').length === 0);
    await settle();
    // Un tipo mediano: deja géneros fuera sin vaciar el listado.
    const middle = [...types].filter(t => t.count > 0).sort((a, b) => a.count - b.count)[Math.floor(types.filter(t => t.count > 0).length / 2)];
    await setFacet(page, TYPE, middle.value);
    await settle();
    const disabledNow = await page.locator(`input[data-facet="${GENRE}"]:disabled`).evaluateAll(list => list.map(o => o.value));
    assert.ok(disabledNow.length > 0, `Con «${middle.value}» hay géneros sin libros desactivados`);
    await setFacet(page, TYPE, middle.value, false);
    await settle();
    const stillDisabled = await page.locator(`input[data-facet="${GENRE}"]:disabled`).evaluateAll(list => list.map(o => o.value));
    assert.ok(stillDisabled.length < disabledNow.length, 'Quitar el tipo vuelve a activar opciones');
    // Desactivada = 0 libros en la vista por defecto (ya publicados): se comprueba abriendo la URL, que no pasa por la casilla.
    // Un próximo lanzamiento no reactiva la opción.
    const countFor = async hash => {
      await page.evaluate(h => { location.hash = h; }, hash);
      await page.waitForFunction(h => location.hash === h && !document.querySelector('[data-facets-pending]'), hash);
      await page.waitForTimeout(150);
      return shownCount();
    };
    for (const value of disabledNow.slice(0, 3)) assert.equal(await countFor(`#${TYPE}=${middle.value}&${GENRE}=${value}`), 0, `La opción desactivada ${value} no tiene libros de ${middle.value} publicados`);
    for (const value of stillDisabled.slice(0, 3)) assert.equal(await countFor(`#${GENRE}=${value}`), 0, `Sin tipo elegido solo queda desactivado lo que no tiene ningún libro publicado (${value})`);
    assert.deepEqual(errors, [], 'Sin errores de JavaScript');
    await page.close();
  }
  console.log('PASS filtros con casillas, tipo de libro y orden por fecha (escritorio y móvil).');
} finally {
  await browser.close();
}
