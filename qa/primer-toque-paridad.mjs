// Paridad del catálogo entre dos versiones de assets/reading-catalogue.js sobre la misma página y los mismos datos:
// el JS publicado frente al local (o --base otro fichero). Tras el primer toque en «Incluir próximamente», marcar un
// formato, buscar texto y buscar dentro de un filtro, el estado visible debe ser idéntico: recuento, tarjetas y su
// orden, paginación, casillas del panel (visibles, desactivadas, recuento, plegadas y su orden), cascada y chips.
// Sirve para cambios de rendimiento que no deben cambiar nada a la vista (23/12, primer toque a trozos).
// Paso «temprano» (26/12, índice partido): con red de móvil lento, un género marcado en cuanto se pinta la pestaña, antes
// de que llegue el resto del índice: mientras espera no debe enseñar un recuento (ni falso ni a medias), y al llegar, lo mismo
// que la otra versión. Se apunta lo que se ve justo después de marcarlo («mientras»).
// Uso: node qa/primer-toque-paridad.mjs [--url URL] [--js assets/reading-catalogue.js] [--base fichero] [--device "Pixel 7"]
//        [--solo-temprano]   (PARIDAD_VOLCADO=prefijo: escribe prefijo-<paso>.json con los dos estados si difieren)
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { rutaInforme } from './lib/salida-qa.mjs';

const require = createRequire(pathToFileURL(process.cwd() + '/').href);
const { chromium, devices } = require('playwright');
const arg = (name, fallback) => { const i = process.argv.indexOf('--' + name); return i > 0 ? process.argv[i + 1] : fallback; };
const URL_ = arg('url', 'https://davidportodiaz.com/recomendaciones/');
const JS = arg('js', 'assets/reading-catalogue.js');
const BASE = arg('base', '');
const DEVICE = arg('device', 'Pixel 7');

const settled = page => page.waitForFunction(() => {
  const r = document.querySelector('[data-reading-catalogue]');
  return r.dataset.catalogueReady === 'true' && !r.dataset.facetsPending && !r.dataset.cataloguePainting && !r.classList.contains('catalogue-is-loading');
}, null, { timeout: 120000 }).then(() => page.waitForTimeout(400));

const snapshot = page => page.evaluate(() => {
  const r = document.querySelector('[data-reading-catalogue]'), text = el => (el?.textContent || '').replace(/\s+/g, ' ').trim();
  const field = sel => { const f = r.querySelector(sel); return f ? [f.value, f.min, f.max, f.disabled] : null; };
  return {
    url: location.pathname + location.hash,
    recuento: text(r.querySelector('[data-catalogue-count]')),
    conmutador: r.querySelector('[data-catalogue-toggle]')?.getAttribute('aria-checked'),
    tarjetas: [...r.querySelectorAll('.catalogue-grid > li')].map(li => (li.hidden ? '-' : '') + li.dataset.bookId),
    paginacion: text(r.querySelector('.catalogue-pagination:not([hidden])')),
    activos: text(r.querySelector('[data-catalogue-active]')),
    cascada: text(r.querySelector('[data-catalogue-cascade]')),
    campos: ['estado', 'orden', 'precio_min', 'precio_max', 'desde', 'hasta', 'paginas'].map(k => [k, field(`[data-filter="${k}"]`)]),
    paginas: [...r.querySelectorAll('select[data-filter="paginas"] option')].map(o => o.value + (o.disabled ? '×' : '')),
    descuentos: [...r.querySelectorAll('[data-filter="descuento"] option')].map(o => o.value + (o.disabled ? '×' : '')),
    soloMostrar: [...r.querySelectorAll('input[data-show-only]')].map(s => s.value + (s.checked ? '✓' : '') + (s.disabled ? '×' : '')),
    grupos: [...r.querySelectorAll('[data-facet-group]')].map(g => ({
      k: g.dataset.facetGroup, hidden: g.hidden, open: g.open, elegidas: text(g.querySelector('[data-facet-selected]')),
      mas: g.querySelector('[data-facet-more]') ? [g.querySelector('[data-facet-more]').hidden, text(g.querySelector('[data-facet-more]'))] : null,
      opciones: [...g.querySelectorAll('.catalogue-facet__options > *')].map(el => {
        const box = el.querySelector('input');
        return box ? [box.value, el.hidden ? 'h' : '', box.disabled ? 'd' : '', box.checked ? 'c' : '', el.classList.contains('is-collapsed') ? 'p' : '', el.classList.contains('is-empty') ? 'e' : '', text(el.querySelector('[data-facet-count]'))].join('|') : '#' + (el.hidden ? 'h' : '') + text(el);
      }),
    })),
  };
});

// atras: en vez de un género, una categoría grande (deja paso en el historial) y «Atrás» en seguida, aún sin el resto.
async function temprano(browser, file, atras = false) {
  const context = await browser.newContext({ ...devices[DEVICE], serviceWorkers: 'block' });
  if (file) { const body = readFileSync(file, 'utf8'); await context.route(/\/assets\/reading-catalogue\.js(\?.*)?$/, route => route.fulfill({ status: 200, contentType: 'application/javascript; charset=utf-8', body })); }
  await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch { /* sin storage */ } });
  const page = await context.newPage(), cdp = await context.newCDPSession(page);
  const errores = [];
  page.on('pageerror', e => errores.push(e.message));
  await cdp.send('Network.enable');
  // Como un móvil (CPU 4x): sin limitar la CPU, los recuentos de la pestaña acaban antes que su página y el panel guarda el
  // orden de esa pestaña; en el móvil el segundo toque llega antes y el orden («data-base», el de la primera pintura) sale
  // del filtro marcado, también con el JS de main.
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 150, downloadThroughput: 1.6e6 / 8, uploadThroughput: 750e3 / 8 });
  await page.goto(URL_, { waitUntil: 'load', timeout: 180000 });
  await page.waitForTimeout(800);
  await (devices[DEVICE].hasTouch ? page.locator('[data-catalogue-toggle]').tap() : page.locator('[data-catalogue-toggle]').click());
  await page.waitForFunction(() => { const r = document.querySelector('[data-reading-catalogue]'); return !r.classList.contains('catalogue-is-loading') && !r.dataset.cataloguePainting && !/Preparando/.test(r.querySelector('[data-catalogue-count]').textContent); }, null, { timeout: 120000 });
  const mientras = await page.evaluate(atras => {
    const b = [...document.querySelectorAll(`input[data-facet="${atras ? 'grande' : 'grupo'}"]`)].find(x => !x.disabled && !x.checked);
    b.checked = true; b.dispatchEvent(new Event('change', { bubbles: true }));
    const url = location.pathname + location.hash;
    if (atras) history.back();
    const r = document.querySelector('[data-reading-catalogue]');
    return { grupo: b.value, url, recuento: r.querySelector('[data-catalogue-count]').textContent.replace(/\s+/g, ' ').trim(), cargando: r.classList.contains('catalogue-is-loading'), vista: performance.getEntriesByType('resource').some(e => /indice-catalogo-vista/.test(e.name) && e.responseStatus === 200), resto: performance.getEntriesByType('resource').some(e => /indice-catalogo-resto/.test(e.name) && e.responseEnd > 0) };
  }, atras);
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 });
  await settled(page);
  const out = { mientras, temprano: await snapshot(page), errores };
  await context.close();
  return out;
}

async function recorrer(browser, file) {
  const context = await browser.newContext({ ...devices[DEVICE] });
  if (file) { const body = readFileSync(file, 'utf8'); await context.route(/\/assets\/reading-catalogue\.js(\?.*)?$/, route => route.fulfill({ status: 200, contentType: 'application/javascript; charset=utf-8', body })); }
  await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch { /* sin storage */ } });
  const page = await context.newPage();
  const errores = [];
  page.on('pageerror', e => errores.push(e.message));
  await page.goto(URL_, { waitUntil: 'load', timeout: 180000 });
  await page.waitForTimeout(800);
  const out = {};
  await (devices[DEVICE].hasTouch ? page.locator('[data-catalogue-toggle]').tap() : page.locator('[data-catalogue-toggle]').click());
  await settled(page); out.toque = await snapshot(page);
  // Marcar un formato (como desde el panel): la primera casilla de formato con libros.
  await page.evaluate(() => { const b = [...document.querySelectorAll('input[data-facet="formato"]')].find(x => !x.disabled && !x.checked && x.value !== 'ebook' && x.value !== 'audiolibro'); b.checked = true; b.dispatchEvent(new Event('change', { bubbles: true })); });
  await settled(page); out.formato = await snapshot(page);
  await page.evaluate(() => { const q = document.querySelector('[data-filter="q"]'); q.value = 'amor'; q.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.waitForTimeout(400); await settled(page); out.busqueda = await snapshot(page);
  // Buscar dentro de un filtro repinta el panel sin cambiar el estado (con la caché de recuentos, sin recorrer las tarjetas).
  await page.evaluate(() => { const f = document.querySelector('[data-facet-search]'); if (f) { f.value = 'no'; f.dispatchEvent(new Event('input', { bubbles: true })); } });
  await page.waitForTimeout(400); out.buscarEnFiltro = await snapshot(page);
  out.errores = errores;
  await context.close();
  return out;
}

const browser = await chromium.launch({ headless: true, args: ['--disable-extensions'] });
let fallos = 0;
try {
  const soloTemprano = process.argv.includes('--solo-temprano');
  const [a, b] = soloTemprano ? [{ errores: [] }, { errores: [] }] : [await recorrer(browser, BASE), await recorrer(browser, JS)];
  const [ta, tb] = [await temprano(browser, BASE), await temprano(browser, JS)];
  a.temprano = ta.temprano; b.temprano = tb.temprano; a.errores.push(...ta.errores); b.errores.push(...tb.errores);
  const [aa, ab] = [await temprano(browser, BASE, true), await temprano(browser, JS, true)];
  a.atrasTemprano = aa.temprano; b.atrasTemprano = ab.temprano; a.errores.push(...aa.errores); b.errores.push(...ab.errores);
  console.log('«Atrás» antes del resto, base:', JSON.stringify(aa.mientras), '· nuevo:', JSON.stringify(ab.mientras));
  console.log('mientras llega el índice, base:', JSON.stringify(ta.mientras), '· nuevo:', JSON.stringify(tb.mientras));
  // Un número en el recuento antes de tener el resto del índice sería un recuento falso o a medias (sin vista, con el índice
  // entero, como el JS de antes, sí lo hay).
  if (tb.mientras.vista && !tb.mientras.resto && /\d/.test(tb.mientras.recuento)) { fallos++; console.log('RECUENTO SIN EL RESTO DEL ÍNDICE:', tb.mientras.recuento); }
  for (const paso of soloTemprano ? ['temprano', 'atrasTemprano'] : ['toque', 'formato', 'busqueda', 'buscarEnFiltro', 'temprano', 'atrasTemprano']) {
    const x = JSON.stringify(a[paso]), y = JSON.stringify(b[paso]);
    if (x === y) { console.log(`OK ${paso}: ${a[paso].recuento} · ${a[paso].tarjetas.length} tarjetas · ${a[paso].grupos.reduce((n, g) => n + g.opciones.length, 0)} opciones`); continue; }
    fallos++;
    if (process.env.PARIDAD_VOLCADO) writeFileSync(rutaInforme(`${process.env.PARIDAD_VOLCADO}-${paso}.json`), JSON.stringify({ base: a[paso], nuevo: b[paso] }, null, 1));
    for (const k of Object.keys(a[paso])) if (JSON.stringify(a[paso][k]) !== JSON.stringify(b[paso][k])) console.log(`DIFERENTE ${paso}.${k}:\n  base  ${JSON.stringify(a[paso][k]).slice(0, 600)}\n  nuevo ${JSON.stringify(b[paso][k]).slice(0, 600)}`);
  }
  if (a.errores.length || b.errores.length) { fallos++; console.log('errores de página', a.errores, b.errores); }
} finally { await browser.close(); }
console.log(fallos ? `PARIDAD FALLA (${fallos})` : 'PARIDAD OK');
process.exit(fallos ? 1 : 0);
