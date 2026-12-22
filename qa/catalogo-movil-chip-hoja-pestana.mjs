import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import * as pw from 'playwright';

// Tres fallos de David en el catálogo, en Android Chrome (jefe09, 16/12/2026). Se emula un Pixel 7 por nombre.
//  1. Chip de género «pegado»: tras tocar un chip y volver con Atrás, Android deja la pseudo-clase :hover en el chip y se
//     ve azul («marcado») con el listado sin filtrar. Clase: efectos :hover que pintan fondo sin @media (hover:hover).
//  2. Hoja «Género» con teclado: el teclado virtual solo encoge el viewport visual; la hoja, anclada abajo, quedaba tapada.
//  3. «Próximos» al primer toque: mientras llegaba el índice (varios segundos en 4G) la pestaña no cambiaba y parecía
//     que no había pasado nada (o que volvía a «Ya publicados»).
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
// El botón «Filtrar por género» y su hoja se retiraron con las rutas de Amazon (#2695): sin él, sus pruebas se saltan.
const sinBoton = async (page, selector) => { await page.waitForSelector('[data-reading-catalogue]'); if (!(await page.$(selector))) throw new Error('SKIP ' + selector + ' retirado (#2695)'); };
const check = async (name, fn) => { try { await fn(); notes.push('OK   ' + name); } catch (error) { if (String(error.message).startsWith('SKIP ')) { notes.push('SKIP ' + name + ': ' + error.message.slice(5)); return; } failures.push(name + ': ' + (error.message || error).split('\n')[0]); notes.push('FAIL ' + name); } };

// 1. Botón «Filtrar por género»: con puntero táctil (hover:none) un :hover residual no debe pintarlo.
await check('botón de género: :hover residual no lo marca en táctil', async () => {
  const ctx = await ctxNew(), page = await ctx.newPage();
  await page.goto(URL_CATALOGO, {waitUntil: 'domcontentloaded'});
  await sinBoton(page, '.quick-genres__all');
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Emulation.setEmulatedMedia', {features: [{name: 'hover', value: 'none'}, {name: 'any-hover', value: 'none'}]});
  await cdp.send('DOM.enable'); await cdp.send('CSS.enable');
  const {root} = await cdp.send('DOM.getDocument', {depth: 0});
  const selectors = ['.quick-genres__all'];
  for (const selector of selectors) {
    const {nodeId} = await cdp.send('DOM.querySelector', {nodeId: root.nodeId, selector});
    await cdp.send('CSS.forcePseudoState', {nodeId, forcedPseudoClasses: ['hover']});
    const paint = await page.$eval(selector, el => { const s = getComputedStyle(el); return {bg: s.backgroundColor, color: s.color, hover: el.matches(':hover') || null}; });
    assert.equal(paint.bg, 'rgb(255, 255, 255)', selector + ' sigue pintado con :hover en táctil (fondo ' + paint.bg + ')');
  }
  // Y con puntero fino (ratón, escritorio) el efecto se conserva: no es un cambio de diseño.
  const desk = await browser.newContext({viewport: {width: 1280, height: 800}}), dpage = await desk.newPage();
  if (LOCAL) await desk.route(/\/assets\/reading-catalogue\.(js|css)(\?.*)?$/, route => { const file = path.join(LOCAL, new URL(route.request().url()).pathname.split('/').pop()); route.fulfill({body: fs.readFileSync(file), contentType: file.endsWith('.js') ? 'text/javascript' : 'text/css'}); });
  await dpage.goto(URL_CATALOGO, {waitUntil: 'domcontentloaded'});
  await dpage.waitForSelector('.quick-genres__all');
  const dcdp = await desk.newCDPSession(dpage);
  await dcdp.send('DOM.enable'); await dcdp.send('CSS.enable');
  const droot = (await dcdp.send('DOM.getDocument', {depth: 0})).root;
  const {nodeId} = await dcdp.send('DOM.querySelector', {nodeId: droot.nodeId, selector: '.quick-genres__all'});
  await dcdp.send('CSS.forcePseudoState', {nodeId, forcedPseudoClasses: ['hover']});
  const desktop = await dpage.$eval('.quick-genres__all', el => getComputedStyle(el).backgroundColor);
  assert.notEqual(desktop, 'rgb(255, 255, 255)', 'con ratón el botón debe seguir resaltando al pasar');
  await desk.close();
  await ctx.close();
});

// 2. Hoja «Género» con teclado: viewport visual simulado (el emulador no abre teclado virtual).
await check('hoja de género: sube sobre el teclado y mantiene el campo visible', async () => {
  const ctx = await ctxNew(), page = await ctx.newPage();
  await page.addInitScript(() => {
    const vv = new EventTarget();
    Object.defineProperties(vv, {height: {get: () => innerHeight - (window.__kb || 0)}, width: {get: () => innerWidth}, offsetTop: {value: 0}, offsetLeft: {value: 0}, pageTop: {value: 0}, pageLeft: {value: 0}, scale: {value: 1}});
    Object.defineProperty(window, 'visualViewport', {value: vv, configurable: true});
    window.__teclado = px => { window.__kb = px; vv.dispatchEvent(new Event('resize')); };
  });
  await page.goto(URL_CATALOGO, {waitUntil: 'domcontentloaded'});
  await sinBoton(page, '[data-genres-open]');
  await page.tap('[data-genres-open]');
  await page.waitForFunction(() => document.querySelector('.genres-sheet')?.open);
  await page.fill('[data-genres-search]', 'fan');
  await page.evaluate(() => window.__teclado(330));
  await page.waitForTimeout(500);
  const m = await page.evaluate(() => {
    const sheet = document.querySelector('.genres-sheet').getBoundingClientRect(), input = document.querySelector('[data-genres-search]').getBoundingClientRect();
    const first = [...document.querySelectorAll('.genres-sheet__grid li')].find(li => !li.hidden)?.getBoundingClientRect();
    return {visible: visualViewport.height, sheetTop: sheet.top, sheetBottom: sheet.bottom, inputBottom: input.bottom, inputTop: input.top, firstBottom: first?.bottom ?? null, firstTop: first?.top ?? null};
  });
  assert.ok(m.sheetBottom <= m.visible + 1, 'la hoja acaba en ' + Math.round(m.sheetBottom) + 'px y el teclado empieza en ' + Math.round(m.visible) + 'px');
  assert.ok(m.sheetTop >= 0, 'la hoja se sale por arriba');
  assert.ok(m.inputTop >= 0 && m.inputBottom <= m.visible, 'el campo de búsqueda no queda a la vista');
  assert.ok(m.firstTop !== null && m.firstTop < m.visible, 'ningún resultado a la vista sobre el teclado');
  await page.evaluate(() => window.__teclado(0));
  await page.waitForTimeout(300);
  const back = await page.evaluate(() => { const s = document.querySelector('.genres-sheet'); return {lift: s.style.getPropertyValue('--sheet-lift'), bottom: Math.round(s.getBoundingClientRect().bottom), ih: innerHeight}; });
  assert.equal(back.lift, '', 'al cerrarse el teclado la hoja debe volver a su sitio');
  await ctx.close();
});

// 3. «Próximos» al primer toque: la pestaña cambia al instante aunque el índice tarde (4G lento y CPU 4x).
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

// 3b. Toque con ritmo humano (pulsar, 160 ms, soltar). page.tap no deja pausa y no lo veía: el pointerdown ponía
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
