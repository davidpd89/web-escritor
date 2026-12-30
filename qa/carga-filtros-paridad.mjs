// Paridad del catálogo entre dos versiones del JS sobre la MISMA copia de la web (26/12/2026): mismas tarjetas, orden,
// recuentos, panel, cascada, filtros activos y dirección tras cada paso (abrir el panel, marcar tipo y género, atrás,
// ordenar, buscar, entrar con filtros en la dirección), en móvil y en ordenador. Además, en la carga y antes de tocar nada,
// la versión nueva no crea las casillas de Tipo/Género/Subgénero ni pide reading-market.json antes del evento load
// (con el JS de main esas dos comprobaciones fallan).
// Uso: node qa/proxy-publicada.mjs --dir ANTES --dir DESPUES   (8791 = antes, 8792 = después)
//      node qa/carga-filtros-paridad.mjs [--antes http://127.0.0.1:8791] [--despues http://127.0.0.1:8792] [--perfiles movil,ordenador]
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { pulsarFlotante } from './lib/flotantes.mjs';

const require = createRequire(pathToFileURL(process.cwd() + '/').href);
const { chromium, devices } = require('playwright');
const arg = (name, fallback) => { const i = process.argv.indexOf('--' + name); return i > 0 ? process.argv[i + 1] : fallback; };
const ANTES = arg('antes', 'http://127.0.0.1:8791'), DESPUES = arg('despues', 'http://127.0.0.1:8792');
const PERFILES = arg('perfiles', 'movil,ordenador').split(',');
const DEVICE = { movil: devices['Pixel 7'], ordenador: { viewport: { width: 1366, height: 900 }, userAgent: devices['Desktop Chrome'].userAgent } };

const settled = () => { const r = document.querySelector('[data-reading-catalogue]'); return r && r.dataset.catalogueReady === 'true' && !r.dataset.facetsPending && !r.dataset.cataloguePainting && !r.classList.contains('catalogue-is-loading') && !/Preparando/.test(r.querySelector('[data-catalogue-count]')?.textContent || ''); };
// Con 0 libros, las sugerencias para ampliar la búsqueda se cuentan a trozos después (renderRelax): se esperan también.
const relaxed = () => { const empty = document.querySelector('[data-catalogue-empty]'); return !empty || empty.hidden || Boolean(empty.querySelector('.catalogue-relax:not([hidden])')); };
const idle = async page => { await page.waitForFunction(settled, null, { timeout: 90000, polling: 100 }); await page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => null); await page.waitForFunction(settled, null, { timeout: 90000, polling: 100 }); await page.waitForFunction(relaxed, null, { timeout: 60000, polling: 100 }); await page.waitForTimeout(200); };
const snapshot = page => page.evaluate(() => {
  const panel = document.querySelector('#catalogue-refine'), text = el => (el?.textContent || '').replace(/\s+/g, ' ').trim();
  return {
    url: location.pathname + location.hash, titulo: document.title, recuento: text(document.querySelector('[data-catalogue-count]')),
    tarjetas: [...document.querySelectorAll('.catalogue-grid > *')].map(c => (c.hidden ? '!' : '') + (c.dataset.bookId || text(c).slice(0, 30))),
    paginas: text(document.querySelector('.catalogue-pagination')),
    grupos: [...panel.querySelectorAll('details.catalogue-facet')].map(d => [d.dataset.facetGroup || d.dataset.panelSection, d.open, d.hidden, text(d.querySelector('[data-facet-selected]'))]),
    casillas: [...panel.querySelectorAll('.catalogue-check, [data-section-head]')].map(l => {
      const i = l.querySelector('input');
      return [l.hidden, l.className, i ? [i.id, i.checked, i.disabled] : text(l), text(l.querySelector('span')), text(l.querySelector('small')), l.dataset.count ?? '', l.dataset.section ?? '', l.classList.contains('is-collapsed')];
    }),
    mas: [...panel.querySelectorAll('[data-facet-more]')].map(b => [b.hidden, text(b)]),
    cascada: text(document.querySelector('.catalogue-cascade')), fila: [...document.querySelectorAll('.catalogue-show-only input')].map(i => [i.value, i.checked, i.disabled]),
    activos: text(document.querySelector('.catalogue-active, [data-catalogue-active]')),
    orden: document.querySelector('[data-filter="orden"]')?.value, ordenes: [...document.querySelectorAll('[data-filter="orden"] option')].map(o => [o.value, o.hidden, o.disabled]),
    foco: document.activeElement?.id || document.activeElement?.tagName,
  };
});

async function recorrido(base, perfil) {
  const browser = await chromium.launch({ headless: true, args: ['--disable-extensions'] });
  const pasos = {};
  try {
    const context = await browser.newContext({ ...DEVICE[perfil], serviceWorkers: 'block' });
    await context.addInitScript(() => {
      try { localStorage.setItem('nl-popup-ts', String(Date.now())); localStorage.setItem('dp-guia-web-v1', JSON.stringify({ todo: 'no' })); } catch { /* sin storage */ }
      window.__mercadoAntesDeLoad = false;
      const original = window.fetch;
      window.fetch = function (input, init) { if (String(input?.url || input).includes('reading-market.json') && document.readyState !== 'complete') window.__mercadoAntesDeLoad = true; return original.call(this, input, init); };
    });
    const page = await context.newPage();
    const errores = [];
    page.on('pageerror', e => errores.push(String(e)));
    await page.goto(base + '/recomendaciones/', { waitUntil: 'load', timeout: 120000 });
    await page.waitForTimeout(1500);
    pasos.carga = await page.evaluate(() => ({
      casillas_amazon: document.querySelectorAll('#catalogue-refine [data-facet-group="tipo"] input, #catalogue-refine [data-facet-group="gen"] input, #catalogue-refine [data-facet-group="sub"] input').length,
      grande: document.querySelectorAll('#catalogue-refine [data-facet-group="grande"] input').length,
      mercado_antes_de_load: window.__mercadoAntesDeLoad, nodos: document.getElementsByTagName('*').length,
    }));
    const tipo = page.locator('#catalogue-refine [data-facet-group="tipo"]');
    if (perfil === 'movil') await pulsarFlotante(page.locator('[data-catalogue-refine-toggle]'));
    await tipo.locator('summary').click();
    await idle(page);
    pasos.panel = await snapshot(page);
    // La opción visible con más libros del grupo (la primera puede no tener géneros ni subgéneros por debajo).
    const marcar = async k => {
      const v = await page.evaluate(k => [...document.querySelectorAll(`#catalogue-refine [data-facet-group="${k}"] .catalogue-check:not([hidden]) input`)]
        .sort((a, b) => Number(b.closest('label').dataset.count || 0) - Number(a.closest('label').dataset.count || 0))[0]?.value, k);
      await page.locator(`#catalogue-refine [data-facet-group="${k}"] input[value="${v}"] + span`).click(); await idle(page); return v;
    };
    pasos.valor_tipo = await marcar('tipo');
    pasos.tipo = await snapshot(page);
    // El tipo marcado puede no tener géneros (baja directo al subgénero): el primero visible de los dos.
    pasos.valor_gen = await marcar(await page.locator('#catalogue-refine [data-facet-group="gen"] .catalogue-check:not([hidden])').count() ? 'gen' : 'sub');
    pasos.gen = await snapshot(page);
    await page.goBack(); await idle(page);
    pasos.atras = await snapshot(page);
    if (perfil === 'movil') { await page.keyboard.press('Escape'); await page.waitForTimeout(300); await page.locator('[data-catalogue-mobile-sort]').click(); await page.locator('.catalogue-sort-sheet select').selectOption('paginas_asc'); }
    else await page.locator('[data-filter="orden"]').first().selectOption('paginas_asc');
    await idle(page);
    pasos.orden = await snapshot(page);
    const q = page.locator('input[data-filter="q"]').first();
    await q.click(); await q.pressSequentially('tolkien', { delay: 60 }); await page.waitForTimeout(400); await idle(page);
    pasos.buscar = await snapshot(page);
    await q.fill(''); await idle(page);
    pasos.sin_buscar = await snapshot(page);
    // Entrar con filtros en la dirección (enlace compartido) y moverse con el teclado por el panel.
    await page.goto(base + '/recomendaciones/#' + new URLSearchParams({ tipo: pasos.valor_tipo, orden: 'paginas_asc', pagina: '2' }), { waitUntil: 'load' });
    await page.reload({ waitUntil: 'load' });
    await idle(page);
    pasos.enlace = await snapshot(page);
    if (perfil === 'ordenador') {
      await page.locator('#catalogue-refine [data-facet-group="sub"] summary').focus(); await page.keyboard.press('Enter'); await page.keyboard.press('Tab'); await page.keyboard.press('Tab'); await page.keyboard.press('Space'); await idle(page);
      pasos.teclado = await snapshot(page);
    }
    // Primer toque de todos en «Subgénero» (en el móvil, nada más abrir el panel): en el primer frame ya están sus casillas.
    const fresh = await context.newPage();
    await fresh.goto(base + '/recomendaciones/', { waitUntil: 'load' });
    await fresh.evaluate(() => document.addEventListener('click', () => requestAnimationFrame(() => {
      const g = document.querySelector('#catalogue-refine [data-facet-group="sub"]');
      window.__primerFrame = [g.open, [...g.querySelectorAll('.catalogue-check')].filter(l => !l.hidden).length];
    }), true));
    if (perfil === 'movil') await pulsarFlotante(fresh.locator('[data-catalogue-refine-toggle]'));
    await fresh.locator('#catalogue-refine [data-facet-group="sub"] summary').click();
    await fresh.waitForFunction(() => window.__primerFrame?.[0]);
    pasos.primer_frame_subgenero = await fresh.evaluate(() => window.__primerFrame);
    pasos.errores = errores;
    await context.close();
  } finally { await browser.close(); }
  return pasos;
}

let fallos = 0;
for (const perfil of PERFILES) {
  const a = await recorrido(ANTES, perfil), d = await recorrido(DESPUES, perfil);
  console.log(JSON.stringify({ perfil, carga_antes: a.carga, carga_despues: d.carga, errores: [...a.errores, ...d.errores] }));
  const pasos = Object.keys(a).filter(k => !['carga', 'errores'].includes(k));
  for (const k of pasos) {
    try { assert.deepEqual(d[k], a[k]); console.log(`${perfil} ${k}: igual`); } catch (e) { fallos++; console.log(`${perfil} ${k}: DISTINTO\n${String(e.message).split('\n').slice(0, 40).join('\n')}`); }
  }
  try {
    assert.equal(d.carga.casillas_amazon, 0, 'sin casillas de Tipo/Género/Subgénero en la carga');
    assert.ok(d.carga.grande > 0, 'la fila de grupos sí tiene las suyas');
    assert.equal(d.carga.mercado_antes_de_load, false, 'reading-market.json no se pide antes del evento load');
    assert.deepEqual(d.errores, []);
    console.log(`${perfil} carga: casillas diferidas y mercado tras load`);
  } catch (e) { fallos++; console.log(`${perfil} carga: FALLA ${e.message}`); }
}
process.exit(fallos ? 1 : 0);
