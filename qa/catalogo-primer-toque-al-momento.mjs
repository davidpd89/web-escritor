// La primera pulsación del catálogo no espera al índice (David, 29/12: «alguien entra y pulsa en Novela: que se filtre al
// momento y ya salgan los subgéneros»). Antes tardaba 3-6 s: había que bajar y leer los datos de los 44.000 libros.
// Con el índice BLOQUEADO se comprueba que, solo con tarjetas/inicio-<tipo>.json:
//   pintado    cada botón de arriba deja lista, recuento, subgéneros y dirección iguales a los del filtro completo, y al
//              soltar el índice no cambia nada (ni una tarjeta se vuelve a crear, ni un recuento distinto a la vista,
//              ni la lista atenuada otra vez, aunque el resto del índice tarde: en móvil lento eran 4 s, 30/12).
//   seguidas   diez pulsaciones rápidas: queda la última.
//   quitar     poner y quitar el filtro vuelve a la lista de partida; «Atrás», también.
//   pagina     la página 2 pedida antes del índice es la página 2 de Novela.
//   sin-datos  si esos ficheros fallan, el filtro funciona como siempre, con el índice.
//   buscador   si lo primero es buscar, los precios y las listas de los botones no se bajan hasta tener los textos
//              (con red lenta le quitaban la mitad del ancho de banda, 30/12).
//   busqueda   la primera búsqueda enseña sus primeros libros con el índice bloqueado (tarjetas/buscar-<tres letras>.json),
//              y al soltarlo la lista completa empieza por los mismos, sin volver a crear las tarjetas (31/12).
//   corte      si los precios ya estaban bajando al tocar el buscador, se cortan y se vuelven a pedir tras los textos (31/12).
// Uso: QA_ORIGIN=http://127.0.0.1:4173 node qa/catalogo-primer-toque-al-momento.mjs   (QA_CHANNEL=msedge en local)
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const { chromium } = createRequire(pathToFileURL(process.cwd() + '/').href)('playwright');
const HUB = (process.env.QA_ORIGIN || 'https://davidportodiaz.com') + '/recomendaciones/';
const LIMITE = Number(process.env.QA_LIMITE_MS || 1500); // holgado: en Actions no se mide velocidad, sino que no espere al índice

const state = page => page.evaluate(() => {
  const r = document.querySelector('[data-reading-catalogue]'), text = s => r.querySelector(s)?.textContent.trim();
  const links = [...r.querySelectorAll('.catalogue-pagination')].find(n => !n.hidden);
  return {
    hash: location.hash, recuento: text('[data-catalogue-count]'), boton: text('[data-catalogue-apply]'),
    tarjetas: [...r.querySelectorAll('.catalogue-grid > li:not([hidden])')].map(li => li.dataset.bookId),
    hijos: [...r.querySelectorAll('.catalogue-cascade:not([hidden]) .catalogue-cascade__kids button')].map(b => b.textContent.trim()),
    paginas: links?.querySelector('.catalogue-pagination__position')?.textContent.trim(),
  };
});
const settled = page => page.waitForFunction(() => {
  const r = document.querySelector('[data-reading-catalogue]');
  return r.dataset.catalogueReady === 'true' && !r.dataset.facetsPending && !r.dataset.cataloguePainting && !r.classList.contains('catalogue-is-loading');
}, null, { timeout: 60000 });
const chip = (page, slug) => page.locator(`.catalogue-show-only--grandes label:has(input[value="${slug}"])`).first();
// La etiqueta «Novela ×» sale donde estaba el botón, y al quitarla vuelve el botón: un segundo toque ahí mismo antes de
// 0,7 s no cuenta (doble toque). Vale en los dos sentidos, así que se espera antes de poner y antes de quitar.
const press = async (page, slug) => { await page.waitForTimeout(800); await chip(page, slug).click(); };
const drop = async page => { await page.waitForTimeout(800); await page.locator('.catalogue-cascade__chip').first().click(); };
const painted = (page, hash, timeout = LIMITE) => page.waitForFunction(h => {
  const r = document.querySelector('[data-reading-catalogue]');
  return location.hash === h && !r.classList.contains('catalogue-is-loading') && /^\d/.test(r.querySelector('[data-catalogue-count]').textContent.trim());
}, hash, { timeout });

async function open(browser, { hold = true, broken = false } = {}) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: 'es-ES', serviceWorkers: 'block' });
  const page = await context.newPage(), run = { page, context, documents: 0, errors: [] };
  let release; const free = new Promise(done => { release = done; });
  run.release = release;
  page.on('pageerror', e => run.errors.push(e.message));
  page.on('request', r => { if (r.isNavigationRequest() && r.frame() === page.mainFrame()) run.documents++; });
  if (hold) await page.route(/\/recomendaciones\/indice-[a-z-]+\.json/, async route => {
    await free;
    if (/indice-resto/.test(route.request().url())) await new Promise(done => setTimeout(done, 2000)); // más que los 400 ms de «Buscando…»
    await route.continue().catch(() => {});
  });
  if (broken) await page.route(/\/tarjetas\/inicio-/, route => route.fulfill({ status: 404, body: '' }));
  const ready = broken || !hold ? null : page.waitForResponse(r => /\/tarjetas\/inicio-novela\.json/.test(r.url()), { timeout: 30000 });
  await page.goto(HUB, { waitUntil: 'load', timeout: 60000 });
  if (ready) await (await ready).finished();
  await page.waitForTimeout(300); // los demás inicio-*, que van detrás
  run.close = async name => {
    assert.equal(run.documents, 1, `${name}: la página se ha recargado`);
    assert.deepEqual(run.errors, [], `${name}: errores de JavaScript`);
    await context.close(); console.log('ok', name);
  };
  return run;
}

const browser = await chromium.launch({ channel: process.env.QA_CHANNEL || undefined });
try {
  // Lo que da el filtro completo, botón a botón: la referencia.
  const full = await open(browser, { hold: false }), wanted = {}, start = await state(full.page);
  const slugs = await full.page.evaluate(() => [...document.querySelectorAll('.catalogue-show-only--grandes input')].filter(i => i.closest('label').offsetParent).map(i => i.value));
  assert.ok(slugs.includes('novela') && slugs.length > 3, 'faltan los botones de arriba');
  await full.page.locator('[data-filter="q"]').first().focus(); await settled(full.page);
  for (const slug of slugs) {
    await press(full.page, slug); await full.page.waitForFunction(h => location.hash === h, '#grande=' + slug); await settled(full.page);
    wanted[slug] = await state(full.page);
    await drop(full.page); await full.page.waitForFunction(() => !location.hash); await settled(full.page);
  }
  assert.ok(wanted.novela.hijos.length > 3, 'Novela sin subgéneros');
  await full.close('referencia');

  await Promise.all([
    (async () => {
      const run = await open(browser), { page } = run;
      for (const slug of slugs) {
        await press(page, slug); await painted(page, '#grande=' + slug);
        assert.deepEqual(await state(page), wanted[slug], `${slug}: lo pintado sin el índice no es lo del filtro completo`);
        if (slug !== slugs.at(-1)) { await drop(page); await painted(page, ''); }
      }
      await page.evaluate(() => {
        const r = document.querySelector('[data-reading-catalogue]'), look = () => { const t = r.querySelector('[data-catalogue-count]').textContent.trim() + (r.classList.contains('catalogue-is-loading') ? ' (atenuada)' : ''); if (window.__seen.at(-1) !== t) window.__seen.push(t); requestAnimationFrame(look); };
        window.__seen = []; window.__cards = [...r.querySelectorAll('.catalogue-grid > li')]; look();
      });
      run.release(); await settled(page);
      assert.deepEqual(await state(page), wanted[slugs.at(-1)], 'al llegar el índice cambia lo pintado');
      assert.deepEqual(await page.evaluate(() => window.__seen), [wanted[slugs.at(-1)].recuento], 'el recuento va y vuelve o la lista se atenúa otra vez');
      assert.ok(await page.evaluate(() => window.__cards.every(li => li.isConnected)), 'al llegar el índice se vuelven a crear las tarjetas');
      await run.close('pintado');
    })(),
    (async () => {
      const run = await open(browser), { page } = run, two = [slugs[0], slugs[1]];
      // En la misma tarea o casi: más rápido que cualquier dedo.
      await page.evaluate(async two => {
        const box = slug => document.querySelector(`.catalogue-show-only--grandes input[value="${slug}"]`);
        for (let i = 0; i < 10; i++) {
          const on = box(two[i >> 1 & 1]); on.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); on.click();
          if (i % 3 === 0) await new Promise(done => setTimeout(done, 20));
        }
        for (const slug of two) if (box(slug).checked) box(slug).click();
        box(two[1]).click();
      }, two);
      await painted(page, '#grande=' + two[1]);
      assert.deepEqual(await state(page), wanted[two[1]], 'tras pulsar seguido no queda lo último');
      run.release(); await settled(page);
      assert.deepEqual(await state(page), wanted[two[1]], 'tras pulsar seguido y llegar el índice no queda lo último');
      await run.close('seguidas');
    })(),
  ]);
  for (const words of ['quijote', 'harry potter', 'garcia lorca']) {
    const run = await open(browser), { page } = run, box = page.locator('[data-reading-catalogue] [data-filter="q"]').first();
    await box.click(); await box.pressSequentially(words, { delay: 40 });
    await page.waitForFunction(q => document.querySelector('[data-reading-catalogue]').dataset.cataloguePreview === q, words, { timeout: LIMITE + 3000 });
    const first = (await state(page)).tarjetas;
    assert.ok(first.length, `${words}: la búsqueda espera al índice`);
    await page.evaluate(() => { window.__cards = [...document.querySelectorAll('.catalogue-grid > li')]; });
    run.release();
    await page.waitForFunction(() => { const r = document.querySelector('[data-reading-catalogue]'); return !r.dataset.cataloguePreview && /^\d/.test(r.querySelector('[data-catalogue-count]').textContent.trim()); }, null, { timeout: 60000 });
    await settled(page);
    assert.deepEqual((await state(page)).tarjetas.slice(0, first.length), first, `${words}: la lista completa no empieza por lo que se enseñó`);
    assert.ok(await page.evaluate(() => window.__cards.every(li => li.isConnected && li.querySelector('h3'))), `${words}: las tarjetas se vuelven a crear o quedan vacías`);
    await box.fill(''); await page.waitForFunction(() => !location.hash); await settled(page);
    assert.deepEqual((await state(page)).tarjetas, start.tarjetas, `${words}: vaciar la búsqueda no devuelve la lista de partida`);
    await run.close('busqueda ' + words);
  }
  {
    // Los precios y las valoraciones llegan con la búsqueda a medio escribir: no se come ninguna letra.
    const run = await open(browser, { hold: false }), { page } = run, box = page.locator('[data-reading-catalogue] [data-filter="q"]').first();
    let send; const market = new Promise(done => { send = done; });
    await page.route(/reading-market\.json/, async route => { await market; await route.continue().catch(() => {}); });
    await page.reload({ waitUntil: 'load' }); run.documents--;
    await box.click(); await box.pressSequentially('don', { delay: 40 });
    await page.waitForFunction(() => location.hash === '#q=don', null, { timeout: 60000 }); await settled(page);
    const rest = ' quijote de la mancha miguel de cervantes', came = page.waitForResponse(/reading-market\.json/);
    const typing = box.pressSequentially(rest, { delay: 120 }); send(); await typing; await came; await page.waitForTimeout(1500); await settled(page);
    assert.equal(await box.inputValue(), 'don' + rest, 'al llegar los precios se pierden letras de la búsqueda');
    assert.equal(new URLSearchParams(await page.evaluate(() => location.hash.slice(1))).get('q'), 'don' + rest, 'la dirección no queda con lo último escrito');
    await run.close('letras');
  }
  await Promise.all([
    (async () => {
      const run = await open(browser), { page } = run;
      await press(page, 'novela'); await painted(page, '#grande=novela');
      await drop(page); await painted(page, '');
      assert.deepEqual(await state(page), start, 'quitar el filtro no devuelve la lista de partida');
      await press(page, 'novela'); await painted(page, '#grande=novela');
      await page.goBack(); await painted(page, '');
      assert.deepEqual(await state(page), start, '«Atrás» no devuelve la lista de partida');
      run.release(); await settled(page);
      assert.deepEqual({ ...await state(page), boton: '' }, { ...start, boton: '' }, 'al llegar el índice cambia la lista de partida'); // el botón pasa de «Ver resultados» a «Ver N libros»
      await run.close('quitar');
    })(),
    (async () => {
      const run = await open(browser), { page } = run;
      await press(page, 'novela'); await painted(page, '#grande=novela');
      await page.locator('[data-catalogue-pagination] a').first().click();
      run.release();
      await page.waitForFunction(() => /grande=novela/.test(location.hash) && /pagina=2/.test(location.hash), null, { timeout: 30000 }); await settled(page);
      const now = await state(page);
      assert.equal(now.recuento, wanted.novela.recuento);
      assert.match(now.paginas, /^Página 2 de /);
      assert.ok(now.tarjetas.length && now.tarjetas.every(id => !wanted.novela.tarjetas.includes(id)), 'la página 2 repite tarjetas de la 1');
      await run.close('pagina');
    })(),
    (async () => {
      const run = await open(browser, { broken: true }), { page } = run;
      await press(page, 'novela'); run.release();
      await painted(page, '#grande=novela', 60000); await settled(page);
      assert.deepEqual(await state(page), wanted.novela, 'sin los ficheros de la primera pulsación el filtro no llega');
      await run.close('sin-datos');
    })(),
    (async () => {
      const context = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: 'es-ES', serviceWorkers: 'block' });
      const page = await context.newPage(), asked = [], errors = [];
      let release; const free = new Promise(done => { release = done; });
      page.on('pageerror', e => errors.push(e.message));
      page.on('request', r => { const m = /reading-market|tarjetas\/inicio-|indice-textos/.exec(r.url()); if (m) asked.push(m[0]); });
      await page.route(/indice-textos/, async route => { await free; await route.continue().catch(() => {}); });
      // El reposo del navegador se retiene hasta haber tocado el buscador: así el orden no depende de la máquina.
      await page.addInitScript(() => { window.__idle = []; window.requestIdleCallback = fn => window.__idle.push(fn); });
      await page.goto(HUB, { waitUntil: 'load', timeout: 60000 });
      await page.waitForFunction(() => window.__idle.length > 1);
      await page.evaluate(() => {
        const box = document.querySelector('[data-reading-catalogue] [data-filter="q"]');
        box.focus(); box.value = 'quijote'; box.dispatchEvent(new Event('input', { bubbles: true }));
        window.requestIdleCallback = fn => setTimeout(fn, 0); for (const fn of window.__idle) fn();
      });
      await page.waitForTimeout(1500);
      assert.deepEqual(asked, ['indice-textos'], 'con la búsqueda esperando a los textos se baja algo que no necesita');
      const market = page.waitForRequest(/reading-market/, { timeout: 30000 });
      release(); await market; await settled(page);
      const found = await state(page);
      assert.match(found.recuento, /^\d+ libros?$/); assert.ok(found.tarjetas.length, 'la búsqueda no pinta nada');
      assert.deepEqual(errors, [], 'buscador: errores de JavaScript');
      await context.close(); console.log('ok', 'buscador');
    })(),
    (async () => {
      const context = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: 'es-ES', serviceWorkers: 'block' });
      const page = await context.newPage(), steps = [], errors = [];
      let release, open; const texts = new Promise(done => { release = done; }), market = new Promise(done => { open = done; });
      page.on('pageerror', e => errors.push(e.message));
      page.on('requestfailed', r => { if (/reading-market/.test(r.url())) steps.push('corte'); });
      page.on('requestfinished', r => { if (/reading-market/.test(r.url())) steps.push('precios'); });
      await page.route(/reading-market/, async route => { await market; await route.continue().catch(() => {}); });
      await page.route(/indice-textos/, async route => { await texts; await route.continue().catch(() => {}); });
      const first = page.waitForRequest(/reading-market/, { timeout: 60000 });
      await page.goto(HUB, { waitUntil: 'load', timeout: 60000 }); await first;
      const cut = page.waitForEvent('requestfailed', { predicate: r => /reading-market/.test(r.url()), timeout: 10000 });
      await page.locator('[data-reading-catalogue] [data-filter="q"]').first().fill('quijote');
      await cut;
      const again = page.waitForRequest(/reading-market/, { timeout: 30000 });
      release(); await again; open(); await settled(page);
      await page.waitForFunction(() => /^\d+ libros?$/.test(document.querySelector('[data-catalogue-count]').textContent.trim()), null, { timeout: 30000 });
      assert.ok((await state(page)).tarjetas.length, 'tras el corte la búsqueda no pinta nada');
      assert.deepEqual(steps, ['corte', 'precios'], 'los precios se cortan una vez y acaban llegando');
      assert.deepEqual(errors, [], 'corte: errores de JavaScript');
      await context.close(); console.log('ok', 'corte');
    })(),
  ]);
} finally { await browser.close(); }
