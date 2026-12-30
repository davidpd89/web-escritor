// «Atrás» deshace el último filtro y «Adelante» lo repone, sin salir de /recomendaciones/ (David, 28/12).
// Antes solo dejaban paso en el historial las vistas y las páginas: tras filtrar, «Atrás» sacaba de la web.
// Uso: QA_ORIGIN=http://127.0.0.1:4173 node qa/reading-catalogue-atras-browser.mjs
import assert from 'node:assert/strict';
import {chromium} from 'playwright';

const BASE = process.env.QA_ORIGIN || 'http://127.0.0.1:4173';
const browser = await chromium.launch({channel: process.env.CHANNEL || undefined});
const listo = p => p.waitForFunction(() => {
  const r = document.querySelector('[data-reading-catalogue]');
  return r?.dataset.catalogueReady && !r.dataset.facetsPending && !r.dataset.cataloguePainting && !/Preparando/.test(r.querySelector('[data-catalogue-count]').textContent);
}, null, {timeout: 60000});
const reposo = async p => { await p.waitForTimeout(400); await listo(p); };
const estado = p => p.evaluate(() => ({
  url: location.pathname + location.hash,
  total: document.querySelector('[data-catalogue-count]').textContent,
  marcadas: [...document.querySelectorAll('[data-catalogue-filters] input[data-facet]:checked')].map(x => x.dataset.facet + '=' + x.value).sort((a, b) => a.localeCompare(b)),
  campos: [...document.querySelectorAll('[data-filter]')].map(x => x.dataset.filter + '=' + (x.type === 'checkbox' ? x.checked : x.value)),
}));

try {
  for (const viewport of [{width: 1280, height: 900}, {width: 390, height: 844}]) {
    const context = await browser.newContext({viewport});
    await context.addInitScript(() => localStorage.setItem('nl-popup-ts', String(Date.now())));
    const page = await context.newPage();
    const errores = [];
    page.on('pageerror', e => errores.push(e.message));
    await page.goto(BASE + '/recomendaciones/', {waitUntil: 'load'});
    // En móvil el panel empieza cerrado y sus controles no reciben el foco: se abre con «Filtrar», como una persona.
    const abrir = page.locator('button:visible').filter({hasText: 'Filtrar'}).first();
    if (viewport.width < 900) await abrir.click(); else await page.locator('[data-catalogue-filters] summary').first().focus();
    await listo(page);

    const marcar = (faceta, valor) => page.evaluate(([f, v]) => {
      const x = document.querySelector(`input[data-facet="${f}"][value="${v}"]`); x.closest('details')?.setAttribute('open', ''); x.click();
    }, [faceta, valor]);
    const escribir = async (campo, texto) => {
      await page.evaluate(k => { const x = document.querySelector(`[data-filter="${k}"]`); for (let d = x.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; x.focus(); }, campo);
      await page.keyboard.type(texto, {delay: 60});
    };
    const pasos = [
      ['grupo', () => marcar('grupo', 'novela')],
      ['orden', () => page.evaluate(() => { const s = document.querySelector('[data-filter="orden"]'); s.value = [...s.options].find(o => !o.selected && !o.disabled && !/^precio_/.test(o.value)).value; s.dispatchEvent(new Event('input', {bubbles: true})); })],
      ['precio máximo', () => escribir('precio_max', '15')],
      // En móvil el buscador queda debajo del panel: primero se cierra con «Ver N libros».
      ['texto', async () => { if (viewport.width < 900) await page.locator('[data-catalogue-apply]').click(); await page.locator('[data-filter="q"]').click(); await page.keyboard.type('casa', {delay: 60}); }],
    ];
    const estados = [await estado(page)];
    for (const [nombre, hacer] of pasos) {
      const antes = await page.evaluate(() => history.length);
      await hacer(); await reposo(page);
      const e = await estado(page);
      assert.notEqual(e.url, estados.at(-1).url, `${nombre}: el filtro llega a la dirección`);
      assert.equal(await page.evaluate(() => history.length) - antes, 1, `${nombre}: un solo paso en el historial, también al teclear`);
      estados.push(e);
    }
    for (let i = estados.length - 2; i >= 0; i--) {
      await page.goBack(); await reposo(page);
      assert.deepEqual(await estado(page), estados[i], `«Atrás» deshace ${pasos[i][0]}`);
    }
    for (let i = 1; i < estados.length; i++) {
      await page.goForward(); await reposo(page);
      assert.deepEqual(await estado(page), estados[i], `«Adelante» repone ${pasos[i - 1][0]}`);
    }
    // Empezar con un espacio no gasta el paso: lo que se escribe después se deshace igual.
    await page.goto(BASE + '/recomendaciones/#genero=terror', {waitUntil: 'load'}); await page.reload(); await listo(page);
    const antesEspacio = await estado(page);
    await page.locator('[data-filter="q"]').click(); await page.keyboard.type(' '); await reposo(page);
    await page.keyboard.type('casa', {delay: 60}); await reposo(page);
    assert.notEqual((await estado(page)).url, antesEspacio.url, 'espacio y texto: el filtro llega a la dirección');
    await page.goBack(); await reposo(page);
    assert.deepEqual(await estado(page), antesEspacio, '«Atrás» deshace lo escrito tras un espacio');
    // «Atrás» con letras aún sin filtrar (ráfaga de tecleo): se queda en la página a la que vuelve y no crea otro paso.
    await page.goto(BASE + '/recomendaciones/#genero=terror', {waitUntil: 'load'}); await page.reload(); await listo(page);
    const antesRafaga = await estado(page);
    await page.evaluate(() => { const s = document.querySelector('[data-filter="orden"]'); s.value = [...s.options].find(o => !o.selected && !o.disabled && !/^precio_/.test(o.value)).value; s.dispatchEvent(new Event('input', {bubbles: true})); });
    await reposo(page);
    const ordenada = await estado(page);
    assert.ok(antesRafaga.marcadas.includes('genero=terror') && ordenada.url !== antesRafaga.url, 'la prueba parte de un filtro que existe');
    await page.evaluate(() => {
      const q = document.querySelector('[data-filter="q"]');
      for (const letras of ['c', 'ca', 'cas']) { q.value = letras; q.dispatchEvent(new Event('input', {bubbles: true})); }
      history.back();
    });
    await page.waitForTimeout(500); await reposo(page);
    const trasRafaga = await estado(page);
    assert.ok([antesRafaga.url, ordenada.url].includes(trasRafaga.url), `«Atrás» durante el tecleo no vuelve a filtrar solo: ${trasRafaga.url}`);
    assert.ok(trasRafaga.campos.includes('q='), '«Atrás» durante el tecleo descarta lo que no se había filtrado');
    // Una fecha con el foco puesto también se deshace.
    const antesFecha = await estado(page);
    await page.evaluate(() => { const x = document.querySelector('[data-filter="desde"]'); for (let d = x.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; document.querySelector('[data-catalogue-filters]').closest('[hidden]')?.removeAttribute('hidden'); x.focus(); x.value = '2015-01-01'; x.dispatchEvent(new Event('change', {bubbles: true})); });
    await reposo(page);
    assert.notEqual((await estado(page)).url, antesFecha.url, 'fecha: el filtro llega a la dirección');
    await page.goBack(); await reposo(page);
    assert.deepEqual(await estado(page), antesFecha, '«Atrás» deshace la fecha que tiene el foco');
    // Precio al revés (de 20 a 15): se ponen en orden al salir de la casilla.
    if (viewport.width >= 900) {
      await page.goto(BASE + '/recomendaciones/#precio_min=20', {waitUntil: 'load'}); await page.reload(); await listo(page);
      await escribir('precio_max', '15'); await page.keyboard.press('Tab'); await reposo(page);
      const campos = (await estado(page)).campos;
      assert.ok(campos.includes('precio_min=15') && campos.includes('precio_max=20'), 'precio al revés: se ordena');
      // Escribir desde antes de que cargue el catálogo: un solo paso.
      await page.goto(BASE + '/recomendaciones/', {waitUntil: 'commit'});
      const q = page.locator('[data-filter="q"]'); await q.waitFor(); await q.click();
      const pasosAntes = await page.evaluate(() => history.length);
      await page.keyboard.type('ca'); await listo(page); await reposo(page); await page.keyboard.type('sa', {delay: 60}); await reposo(page);
      assert.equal(await q.inputValue(), 'casa');
      assert.ok(await page.evaluate(() => history.length) - pasosAntes <= 1, 'escribir mientras carga: un solo paso');
    }
    // Entrar con el filtro en ?q= (buscador de la cabecera, Google): avisa desde el principio de que esa lista no es la pedida
    // y pide los textos a la vez que el índice. Un parámetro ajeno (utm_source) no cuenta como filtro.
    const alEntrar = async consulta => {
      const otra = await context.newPage(), pedidos = [];
      otra.on('request', r => { if (/\/indice-(textos|catalogo-vista)\.json/.test(r.url())) pedidos.push(r.url().includes('textos') ? 'textos' : 'indice'); });
      await otra.goto(`${BASE}/recomendaciones/?${consulta}`, {waitUntil: 'domcontentloaded'});
      const cargando = await otra.evaluate(() => document.querySelector('[data-reading-catalogue]').classList.contains('catalogue-is-loading'));
      const url = otra.url();
      if (cargando) await listo(otra);
      await otra.close();
      return {cargando, pedidos: pedidos.slice(0, 2).sort((x, y) => x.localeCompare(y)), url};
    };
    const conTexto = await alEntrar('q=casa');
    assert.ok(conTexto.cargando, '?q=: la lista sin filtrar se atenúa mientras carga');
    assert.deepEqual(conTexto.pedidos, ['indice', 'textos'], '?q=: índice y textos se piden a la vez');
    assert.ok(conTexto.url.includes('q=casa'), '?q=: el texto sigue en la dirección');
    assert.equal((await alEntrar('utm_source=x')).cargando, false, 'utm_source no es un filtro');
    assert.deepEqual(errores, [], 'Sin errores de página');
    await context.close();
    console.log(`PASS ${viewport.width}px: ${pasos.length} pasos atrás y adelante`);
  }
} finally {
  await browser.close();
}
