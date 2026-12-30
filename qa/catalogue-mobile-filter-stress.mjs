import assert from 'node:assert/strict';
import * as pw from 'playwright';
import {cataloguePageSize} from './lib/reading-catalogue.mjs';
import { pulsarFlotante } from './lib/flotantes.mjs';
const PAGE_SIZE = cataloguePageSize();
const {devices} = pw;
const engine = pw[process.env.QA_ENGINE || 'chromium'];

// Estrés del catálogo en móvil (390x844, táctil): abrir/cerrar el panel «Filtrar», marcar y desmarcar facetas
// encadenadas, ordenar, paginar, Atrás/Adelante y recargar, con semilla fija. Tras cada paso comprueba que
// (1) no hubo navegación completa no esperada (evento load o cambio de document), (2) el panel responde en 5 s,
// (3) no hay errores de consola, (4) el recuento coincide con las fichas, (5) el scroll lleva a los resultados.
// Motivo: David vio que en móvil «Filtrar» a veces recargaba la página o se quedaba pillado (14/12/2026).
const BASE = (process.env.QA_ORIGIN || process.env.SITE_BASE_URL || 'https://davidportodiaz.com').replace(/\/$/, '');
const SEED = Number(process.env.FUZZ_SEED || 20261214), RUNS = Number(process.env.FUZZ_RUNS || 30), STEPS = Number(process.env.FUZZ_STEPS || 12);
let s = SEED >>> 0;
const rng = () => { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ t >>> 15, t | 1); t ^= t + Math.imul(t ^ t >>> 7, t | 61); return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const pick = xs => xs[Math.floor(rng() * xs.length)];
const iphone = devices['iPhone 13'];
const browser = await engine.launch({headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? {executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH} : {})});
const failures = [], hydrateMs = [];
const settle = page => page.waitForFunction(() => {
  const r = document.querySelector('[data-reading-catalogue]');
  return r?.dataset.catalogueReady && !r.dataset.facetsPending && !r.dataset.cataloguePainting;
}, null, {timeout: 30000});
const state = page => page.evaluate(() => {
  const root = document.querySelector('[data-reading-catalogue]');
  const panel = document.querySelector('[data-catalogue-refine]');
  const text = root.querySelector('[data-catalogue-count]')?.textContent || '';
  const total = Number((text.match(/([\d.]+)/) || [])[1]?.replace(/\./g, '') || 0);
  const cards = [...root.querySelectorAll('[data-catalogue-book]')].filter(c => !c.hidden && c.offsetParent !== null).length;
  const head = (root.querySelector('.catalogue-results-head') || document.querySelector('.catalogue-results-head'))?.getBoundingClientRect();
  return {marker: window.__docMarker || null, open: Boolean(panel?.open), total, cards, headTop: head ? Math.round(head.top) : null, y: Math.round(scrollY), url: location.pathname + location.hash};
});
const withTimeout = (p, ms, what) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('BLOQUEADO >' + ms + 'ms: ' + what)), ms))]);

try {
  for (let run = 0; run < RUNS; run++) {
    if (process.env.FUZZ_ONLY && Number(process.env.FUZZ_ONLY) !== run) continue;
    s = (SEED + run * 7919) >>> 0; // semilla propia por secuencia: cualquier fallo se repite con FUZZ_ONLY=<run>
    const ctx = await browser.newContext({...iphone, viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true});
    const page = await ctx.newPage();
    let loads = 0, consoleErrors = [];
    await page.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} window.__docMarker = Math.random().toString(36).slice(2); });
    page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));
    page.on('console', m => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) consoleErrors.push('console: ' + m.text().slice(0, 160)); });
    page.on('load', () => loads++);
    const trace = [];
    const fail = (i, msg) => failures.push(`run ${run} paso ${i} [${trace.join(' > ')}]: ${msg}`);
    await page.goto(BASE + '/recomendaciones/', {waitUntil: 'load'});
    // El catálogo completo se hidrata con la primera interacción: el primer toque real es «Filtrar» (como el de David).
    const t0 = Date.now();
    await pulsarFlotante(page.locator('[data-catalogue-refine-toggle]'), { gesto: 'tap', timeout: 10000 });
    await page.waitForFunction(() => document.querySelector('[data-catalogue-refine]')?.open, null, {timeout: 5000}).catch(() => fail(-1, 'el primer toque en Filtrar no abrió el panel en 5 s'));
    await page.locator('[data-catalogue-apply]').tap({timeout: 5000}).catch(e => fail(-1, 'no se pudo cerrar el panel tras el primer toque: ' + String(e.message).split(/\r?\n/).slice(0, 9).join(' | ')));
    await settle(page);
    hydrateMs.push(Date.now() - t0);
    for (let i = 0; i < STEPS; i++) {
      const before = await state(page), loadsBefore = loads;
      let expectNav = false, label = '', kind = '';
      try {
        kind = pick(['open', 'facet', 'facet', 'sort', 'next', 'prev', 'back', 'forward', 'reload', 'open']);
        label = kind;
        const toggle = page.locator('[data-catalogue-refine-toggle]');
        if (kind === 'open') {
          if (before.open) { await withTimeout(page.locator('[data-catalogue-apply]').tap({timeout: 5000}), 6000, 'cerrar panel'); label = 'cerrar'; }
          else { await withTimeout(pulsarFlotante(toggle, { gesto: 'tap', timeout: 5000 }), 6000, 'abrir panel'); await page.waitForFunction(() => document.querySelector('[data-catalogue-refine]')?.open, null, {timeout: 5000}); label = 'abrir'; }
        } else if (kind === 'facet') {
          if (!before.open) { await withTimeout(pulsarFlotante(toggle, { gesto: 'tap', timeout: 5000 }), 6000, 'abrir panel'); await page.waitForFunction(() => document.querySelector('[data-catalogue-refine]')?.open, null, {timeout: 5000}); }
          const boxes = await page.$$('[data-catalogue-refine] input[data-facet]');
          const live = [];
          for (const b of boxes) if (await b.evaluate(x => !x.closest('label')?.hidden && !x.disabled && x.closest('label')?.offsetParent !== null)) live.push(b);
          if (!live.length) { label = 'facet(sin casillas visibles)'; }
          else {
            const b = pick(live); label = 'facet ' + await b.evaluate(x => { document.querySelectorAll('[data-stress-pick]').forEach(e => e.removeAttribute('data-stress-pick')); x.closest('details')?.setAttribute('open', ''); x.closest('label').setAttribute('data-stress-pick', ''); x.scrollIntoView({block: 'center'}); return x.dataset.facet + '=' + x.value; });
            await withTimeout(page.locator('[data-stress-pick]').tap({timeout: 5000}), 6000, label);
          }
        } else if (kind === 'sort') {
          if (before.open) await page.locator('[data-catalogue-apply]').tap({timeout: 5000});
          const btn = page.locator('[data-catalogue-mobile-sort]');
          await withTimeout(btn.tap({timeout: 5000}), 6000, 'abrir orden');
          const sel = page.locator('dialog.catalogue-sort-sheet select');
          await sel.waitFor({timeout: 5000});
          const values = await sel.evaluate(x => [...x.options].filter(o => !o.disabled && !o.hidden).map(o => o.value));
          const v = pick(values); label = 'orden ' + v;
          await sel.selectOption(v, {timeout: 5000});
          await page.waitForFunction(() => !document.querySelector('dialog.catalogue-sort-sheet'), null, {timeout: 5000});
        } else if (kind === 'next' || kind === 'prev') {
          if (before.open) await page.locator('[data-catalogue-apply]').tap({timeout: 5000});
          const btn = page.locator('.catalogue-pagination a', {hasText: kind === 'next' ? 'Siguiente' : 'Anterior'}).first();
          if (!await btn.count() || !await btn.isVisible()) { label = kind + '(no hay)'; }
          else { await btn.scrollIntoViewIfNeeded(); await withTimeout(btn.tap({timeout: 5000}), 6000, kind); }
        } else if (kind === 'back') { await page.goBack({waitUntil: 'commit'}).catch(() => {}); }
        else if (kind === 'forward') { await page.goForward({waitUntil: 'commit'}).catch(() => {}); }
        else { expectNav = true; await page.reload({waitUntil: 'load'}); }
        trace.push(label);
        if (page.url() === 'about:blank') break;
        if (kind === 'reload') {
          // sin hash el catálogo completo espera a la primera interacción: el toque en Filtrar la dispara, como en la vida real
          await pulsarFlotante(page.locator('[data-catalogue-refine-toggle]'), { gesto: 'tap', timeout: 10000 });
          await page.waitForFunction(() => document.querySelector('[data-catalogue-refine]')?.open, null, {timeout: 5000});
          await page.locator('[data-catalogue-apply]').tap({timeout: 5000});
          loads = loadsBefore + 1;
        }
        if (!/\/recomendaciones\/(pagina\/\d+\/)?$/.test(new URL(page.url()).pathname)) { fail(i, 'salió del listado: ' + page.url()); break; }
        await withTimeout(settle(page), 15000, 'settle tras ' + label);
        await page.waitForTimeout(200);
        const after = await state(page);
        if (!expectNav) {
          if (loads !== loadsBefore) fail(i, `evento load inesperado (${loads - loadsBefore})`);
          if (after.marker !== before.marker) fail(i, 'document distinto (navegación completa)');
        } else loads = loadsBefore + 1;
        if (consoleErrors.length) { fail(i, 'errores de consola: ' + consoleErrors.join(' | ')); consoleErrors = []; }
        if (after.total > 0 && after.cards === 0) fail(i, `recuento ${after.total} pero 0 fichas`);
        if (after.cards > PAGE_SIZE) fail(i, `${after.cards} fichas (>${PAGE_SIZE})`);
        const wasNav = ['next', 'prev'].includes(kind) && !label.includes('(no hay)');
        if (wasNav && after.headTop !== null && (after.headTop < -400 || after.headTop > 600)) fail(i, `el scroll no lleva a los resultados (cabecera en y=${after.headTop})`);
        // el panel debe seguir respondiendo: abrir y cerrar en < 5 s
        if (!after.open) {
          const t = page.locator('[data-catalogue-refine-toggle]');
          if (await t.isVisible()) {
            await withTimeout(pulsarFlotante(t, { gesto: 'tap', timeout: 5000 }), 6000, 'sondeo abrir');
            await page.waitForFunction(() => document.querySelector('[data-catalogue-refine]')?.open, null, {timeout: 5000});
            await withTimeout(page.locator('[data-catalogue-apply]').tap({timeout: 5000}), 6000, 'sondeo cerrar');
            await page.waitForFunction(() => !document.querySelector('[data-catalogue-refine]')?.open, null, {timeout: 5000});
          }
        }
        if (loads !== loadsBefore + (expectNav ? 1 : 0)) fail(i, 'load inesperado durante el sondeo del panel');
      } catch (e) {
        trace.push(label);
        fail(i, String(e.message).split(/\r?\n/).slice(0, process.env.QA_VERBOSE ? 12 : 1).join(' | '));
        break;
      }
    }
    await ctx.close();
  }
  // Fallo inyectado (versión de las páginas ≠ versión del catálogo, índice caído): el catálogo se recarga una vez para
  // ponerse al día, pero nunca con el panel «Filtrar» abierto: esperaría a que el lector lo cierre.
  if (!process.env.FUZZ_ONLY) {
    const ctx = await browser.newContext({...iphone, viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true});
    const page = await ctx.newPage();
    let loads = 0; page.on('load', () => loads++);
    if (process.env.QA_JS_OVERRIDE) await page.route(/\/assets\/reading-catalogue\.js/, r => r.fulfill({path: process.env.QA_JS_OVERRIDE, contentType: 'text/javascript'}));
    await page.route(/indice-catalogo(?:-vista|-resto)?\.json/, r => r.fulfill({status: 500, body: 'x'}));
    await page.route(/\/recomendaciones\/pagina\/\d+\/$/, async r => { const res = await r.fetch(); r.fulfill({response: res, body: (await res.text()).replace(/data-catalogue-version="[^"]*"/, 'data-catalogue-version="deadbeef"')}); });
    await page.addInitScript(() => { try { sessionStorage.removeItem('catalogue-reload'); } catch {} });
    await page.goto(BASE + '/recomendaciones/', {waitUntil: 'load'});
    await pulsarFlotante(page.locator('[data-catalogue-refine-toggle]'), { gesto: 'tap', timeout: 10000 });
    await page.waitForTimeout(20000);
    const stillOpen = await page.evaluate(() => Boolean(document.querySelector('[data-catalogue-refine]')?.open));
    if (loads !== 1 || !stillOpen) failures.push(`versión desfasada: recarga con el panel Filtrar abierto (loads=${loads}, panel abierto=${stillOpen})`);
    else {
      const reloaded = page.waitForEvent('load', {timeout: 15000});
      await page.locator('[data-catalogue-apply]').tap({timeout: 5000});
      await reloaded.catch(() => failures.push('versión desfasada: no se recargó tras cerrar el panel'));
    }
    await ctx.close();
  }
} finally { await browser.close(); }
if (failures.length) { console.error(`FAIL catalogue-mobile-filter-stress (${failures.length}) semilla ${SEED}\n` + failures.slice(0, 25).join('\n')); process.exit(1); }
console.log(`hidratación tras el primer toque: máx ${Math.max(...hydrateMs)} ms, mediana ${hydrateMs.sort((a, b) => a - b)[hydrateMs.length >> 1]} ms`);
console.log(`PASS catalogue-mobile-filter-stress (${RUNS} secuencias × ${STEPS} pasos, semilla ${SEED}, ${BASE})`);
