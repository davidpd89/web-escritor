import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import * as pw from 'playwright';

// Fallos de David en el catálogo, en Android Chrome (jefe09, 16/12/2026). Se emula un Pixel 7 por nombre.
//  «Próximos» al primer toque: mientras llegaba el índice (varios segundos en 4G) la pestaña no cambiaba y parecía
//     que no había pasado nada (o que volvía a «Ya publicados»).
// Las pruebas del botón «Filtrar por género» y de su hoja se fueron con ellos (#2695 y 24/12).
// Contra la web publicada: QA_ORIGIN (por defecto https://davidportodiaz.com). Para probar el código local sin
// desplegar, QA_ASSETS_DIR=<carpeta assets> sirve reading-catalogue.js/.css locales dentro de la página publicada.
const BASE = (process.env.QA_ORIGIN || 'https://davidportodiaz.com').replace(/\/$/, '');
const URL_CATALOGO = BASE + '/recomendaciones/';
const LOCAL = process.env.QA_ASSETS_DIR ? path.resolve(process.env.QA_ASSETS_DIR) : '';
const engine = pw.chromium;
const browser = await engine.launch({headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? {executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH} : {})});
const failures = [], notes = [];
const ctxNew = async (extra = {}) => {
  const ctx = await browser.newContext({...pw.devices['Pixel 7'], ...extra});
  if (LOCAL) await ctx.route(/\/assets\/reading-catalogue\.(js|css)(\?.*)?$/, route => {
    const file = path.join(LOCAL, new URL(route.request().url()).pathname.split('/').pop());
    route.fulfill({body: fs.readFileSync(file), contentType: file.endsWith('.js') ? 'text/javascript' : 'text/css', headers: {'cache-control': 'no-store'}});
  });
  return ctx;
};
const check = async (name, fn) => { try { await fn(); notes.push('OK   ' + name); } catch (error) { if (String(error.message).startsWith('SKIP ')) { notes.push('SKIP ' + name + ': ' + error.message.slice(5)); return; } failures.push(name + ': ' + (error.message || error).split('\n')[0]); notes.push('FAIL ' + name); } };

// «Próximos» al primer toque: la pestaña cambia al instante aunque el índice tarde (4G lento y CPU 4x).
await check('conmutador «Incluir próximamente»: responde al primer toque sin esperar al índice', async () => {
  const ctx = await ctxNew(), page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Emulation.setCPUThrottlingRate', {rate: 4});
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions', {offline: false, latency: 150, downloadThroughput: 1.6 * 1024 * 1024 / 8, uploadThroughput: 750 * 1024 / 8});
  let documents = 0;
  page.on('load', () => documents++);
  await page.goto(URL_CATALOGO, {waitUntil: 'commit'});
  await page.waitForSelector('[data-catalogue-toggle]', {state: 'attached'});
  await page.waitForFunction(() => document.querySelector('[data-catalogue-views]')?.hasAttribute('data-ready'), null, {timeout: 60000});
  const before = documents;
  const current = () => page.evaluate(() => document.querySelector('[data-catalogue-toggle]')?.getAttribute('aria-checked'));
  await page.tap('[data-catalogue-toggle]');
  await page.waitForTimeout(1200);
  const quick = await current();
  assert.equal(quick, 'true', 'a los 1,2 s del primer toque el conmutador sigue en aria-checked=' + quick);
  // Mientras llega el índice la lista anterior no puede parecer el resultado: atenuada y ocupada (18/12).
  const busy = await page.evaluate(() => { const r = document.querySelector('[data-reading-catalogue]'); return {ready: !!r.dataset.catalogueReady, loading: r.classList.contains('catalogue-is-loading'), aria: r.querySelector('.catalogue-grid')?.getAttribute('aria-busy')}; });
  if (!busy.ready) assert.ok(busy.loading && busy.aria === 'true', 'cargando el índice sin aviso: ' + JSON.stringify(busy));
  await page.waitForFunction(() => document.querySelector('[data-catalogue-count]')?.textContent.match(/^\d/), null, {timeout: 90000});
  await page.waitForFunction(() => document.querySelector('[data-reading-catalogue]')?.dataset.catalogueReady, null, {timeout: 90000});
  assert.equal(await current(), 'true', 'al terminar la carga el conmutador se apagó');
  assert.ok(await page.evaluate(() => { const r = document.querySelector('[data-reading-catalogue]'); return !r.classList.contains('catalogue-is-loading') && !r.querySelector('.catalogue-grid')?.hasAttribute('aria-busy'); }), 'la lista sigue atenuada tras cargar');
  assert.match(await page.evaluate(() => location.hash), /estado=todos/);
  notes.push('     cargas de documento tras el toque: ' + (documents - before));
  await ctx.close();
});

// Toque con ritmo humano (pulsar, 160 ms, soltar). page.tap no deja pausa y no lo veía: el pointerdown ponía
// #estado=todos, el hashchange invertía el href del conmutador y el clic nativo lo devolvía a «Solo ya publicados» (20/12).
await check('conmutador «Incluir próximamente»: un toque lento no lo vuelve a apagar', async () => {
  const ctx = await ctxNew(), page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await page.goto(URL_CATALOGO, {waitUntil: 'load'});
  await page.waitForFunction(() => document.querySelector('[data-catalogue-views]')?.hasAttribute('data-ready'), null, {timeout: 60000});
  const toggle = page.locator('[data-catalogue-toggle]');
  await toggle.scrollIntoViewIfNeeded();
  const box = await toggle.boundingBox(), point = {x: box.x + box.width / 2, y: box.y + box.height / 2};
  await cdp.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [point]});
  await page.waitForTimeout(160);
  await cdp.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
  await page.waitForFunction(() => document.querySelector('[data-reading-catalogue]')?.dataset.catalogueReady, null, {timeout: 90000});
  await page.waitForTimeout(1500);
  const state = await page.evaluate(() => ({hash: location.hash, checked: document.querySelector('[data-catalogue-toggle]').getAttribute('aria-checked')}));
  assert.equal(state.checked, 'true', 'tras el primer toque lento: ' + JSON.stringify(state));
  assert.match(state.hash, /estado=todos/, 'tras el primer toque lento el hash es ' + state.hash);
  await ctx.close();
});

await check('página 1: al hidratar no recorta los libros que pinta el servidor', async () => {
  // P10-7 (18/12): el JS paginaba de 24 en 24 y el servidor de 48; al hidratar desaparecían libros mientras se bajaba.
  const ctx = await ctxNew(), page = await ctx.newPage();
  await page.goto(URL_CATALOGO, {waitUntil: 'load'});
  const shown = () => page.evaluate(() => [...document.querySelectorAll('[data-catalogue-book]')].filter(c => !c.hidden && c.offsetParent !== null).length);
  const before = await shown();
  await page.waitForFunction(() => document.querySelector('[data-catalogue-views]')?.hasAttribute('data-ready'), null, {timeout: 60000});
  const todos = page.locator('[data-catalogue-toggle]:visible').first();
  await todos.tap();
  await page.waitForFunction(() => document.querySelector('[data-reading-catalogue]')?.dataset.catalogueReady, null, {timeout: 90000});
  await page.waitForTimeout(500);
  const after = await shown();
  assert.equal(after, before, 'el servidor pinta ' + before + ' libros y tras hidratar quedan ' + after);
  notes.push('     libros en la página 1 antes/después de hidratar: ' + before + '/' + after);
  await ctx.close();
});

await browser.close();
console.log(notes.join('\n'));
if (failures.length) { console.error('\n' + failures.join('\n')); process.exit(1); }
console.log('catalogo-movil-chip-hoja-pestana: sin fallos');
