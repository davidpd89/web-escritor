// «Quita lo que NO quieras ver» y el test del catálogo, como un usuario: lo que promete un botón es lo que sale.
// Uso: BASE_URL=http://127.0.0.1:8765 node qa/catalogue-elegir-browser.mjs [recorridos]
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';

const BASE = (process.env.QA_ORIGIN || process.env.BASE_URL || 'http://127.0.0.1:8765') + '/recomendaciones/';
const OUT = process.env.OUT_DIR || 'qa-artifacts/elegir';
const RECORRIDOS = Number(process.argv[2] || 40);
fs.mkdirSync(OUT, {recursive: true});

const browser = await chromium.launch();
const context = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, hasTouch: true, serviceWorkers: 'block'});
await context.addInitScript(() => { try { localStorage.setItem('nl-popup-dismissed', '1'); localStorage.setItem('guia-web-no', '1'); } catch {} });
const page = await context.newPage();
const errores = [];
page.on('pageerror', e => errores.push(e.message));
page.on('console', m => { if (m.type() === 'error') errores.push(m.text()); });
const limpia = () => page.addStyleTag({content: '#nl-popup-dialog,.guia-web,[class*="guia-web"]{display:none!important}'}).then(() => page.evaluate(() => document.getElementById('nl-popup-dialog')?.close()));
const numero = async () => {
  await page.waitForFunction(() => {
    const root = document.querySelector('[data-reading-catalogue]');
    // El catálogo no lee su índice hasta que se toca algo: sin toque no llega a estar listo.
    if (root.dataset.catalogueReady !== 'true') window.dispatchEvent(new HashChangeEvent('hashchange'));
    return root.dataset.catalogueReady === 'true' && !root.dataset.cataloguePainting && !root.dataset.facetsPending && /\d/.test(root.querySelector('[data-catalogue-count]').textContent);
  }, null, {timeout: 60000});
  await page.waitForTimeout(250);
  return Number((await page.locator('[data-catalogue-count]').first().textContent()).match(/[\d.]+/)[0].replace(/\./g, ''));
};
const foto = name => page.screenshot({path: `${OUT}/${name}.png`, timeout: 120000, animations: 'disabled'});
const abrir = async (hash = '') => { await page.goto(BASE + hash, {waitUntil: 'load', timeout: 90000}); await page.waitForTimeout(1500); await limpia(); };
const casilla = name => page.locator('.catalogue-hide__item', {hasText: name}).locator('input');

// 1. Quitar en la fila, recordar al volver y deshacer.
await abrir();
const total = await numero();
await foto('1-catalogo');
await casilla('Cómic y manga').click();
await page.waitForFunction(n => !document.querySelector('[data-catalogue-count]').textContent.replace(/\./g, '').includes(String(n)), total);
const sinComic = await numero();
assert.ok(sinComic < total, 'quitar cómic reduce la lista');
assert.match(page.url(), /sin=comic/);
assert.equal(await casilla('Cómic y manga').isChecked(), false);
await foto('2-sin-comic');
await abrir();
assert.equal(await numero(), sinComic, 'al volver sin filtros en la dirección se recuerda lo quitado');
assert.equal(await casilla('Cómic y manga').isChecked(), false);
await casilla('Cómic y manga').click();
await page.waitForTimeout(800);
assert.equal(await numero(), total, 'al marcar otra vez vuelve todo');
await abrir();
assert.equal(await numero(), total, 'lo deshecho no se recuerda');

// 2. «Ver más»: tipos y, con «Siguiente», géneros.
await page.locator('.catalogue-hide__more').click();
const hoja = page.locator('dialog.elegir-hoja');
await hoja.waitFor();
for (const t of ['Cómic y manga', 'Infantil', 'Juvenil', 'Manuales, economía y derecho']) await hoja.locator('.elegir-op', {hasText: t}).first().click();
await foto('3-ver-mas');
await hoja.getByRole('button', {name: 'Siguiente: quitar géneros'}).click();
await hoja.locator('h3').first().waitFor();
await foto('4-ver-mas-generos');
const antes = await hoja.locator('.elegir-boton').textContent();
await hoja.locator('.elegir-op', {hasText: 'Terror'}).first().click();
assert.notEqual(await hoja.locator('.elegir-boton').textContent(), antes, 'quitar un género quita libros');
const prometido = Number((await hoja.locator('.elegir-boton').textContent()).match(/[\d.]+/)[0].replace(/\./g, ''));
await hoja.locator('.elegir-boton').click();
await page.waitForTimeout(800);
assert.equal(await numero(), prometido, '«Aplicar» enseña los libros que anunciaba');
await foto('5-aplicado');
await page.evaluate(() => localStorage.removeItem('catalogo-sin'));

// Con la lista ordenada por precio salen menos libros: el botón anuncia esos.
await abrir('#orden=precio_ebook');
const conPrecio = await numero();
await page.locator('.catalogue-hide__more').click();
await hoja.locator('.elegir-op', {hasText: 'Cocina'}).first().click();
const anunciados = Number((await hoja.locator('.elegir-boton').textContent()).match(/[\d.]+/)[0].replace(/\./g, ''));
assert.ok(anunciados <= conPrecio, `con orden por precio anuncia ${anunciados} de ${conPrecio}`);
await hoja.locator('.elegir-boton').click();
await page.waitForTimeout(800);
assert.equal(await numero(), anunciados, '«Aplicar» con orden por precio');
await page.evaluate(() => localStorage.removeItem('catalogo-sin'));

// 3. El test: recorridos al azar (semilla fija). Nunca cero y siempre el número anunciado.
let semilla = 7;
const azar = n => { semilla = (semilla * 48271) % 2147483647; return semilla % n; };
let largo = 0, fotos = 0;
for (let r = 0; r < RECORRIDOS; r++) {
  await abrir('#r=' + r);
  await page.evaluate(() => localStorage.removeItem('catalogo-sin'));
  await page.locator('.catalogue-elegir-test').click();
  await hoja.waitFor();
  // La primera pregunta sale antes que los libros; el recorrido empieza cuando ya se puede avanzar.
  await hoja.getByRole('button', {name: 'Siguiente', exact: true}).waitFor({timeout: 60000});
  let pasos = 0, ultimo = 0;
  for (;;) {
    const siguiente = hoja.getByRole('button', {name: 'Siguiente', exact: true});
    if (!await siguiente.count()) break;
    const titulo = await hoja.locator('h2').textContent();
    const opciones = hoja.locator('.elegir-op');
    const n = await opciones.count();
    assert.ok(n >= 2, 'pregunta sin opciones: ' + titulo);
    const marcas = azar(3);
    for (let i = 0; i < marcas; i++) {
      const box = opciones.nth(azar(n - 1)).locator('input');
      if (await box.isEnabled() && !await box.isChecked()) await box.click();
    }
    if (fotos < 8 && r < 3) await foto(`test-${r}-${pasos}-${++fotos}`);
    assert.equal(await siguiente.isEnabled(), true, 'camino sin salida en: ' + titulo);
    const ver = await hoja.locator('.elegir-sec').textContent();
    ultimo = Number(ver.match(/[\d.]+/)[0].replace(/\./g, ''));
    assert.ok(ultimo > 0, 'cero libros en: ' + titulo);
    if (r % 3 === 0 && pasos === 2 + azar(4)) break;
    await siguiente.click();
    pasos++;
    assert.ok(pasos < 60, 'el test no termina');
  }
  largo = Math.max(largo, pasos);
  const final = hoja.locator('.elegir-pie button').last();
  if (!await hoja.getByRole('button', {name: 'Siguiente', exact: true}).count()) ultimo = Number((await final.textContent()).match(/[\d.]+/)[0].replace(/\./g, ''));
  await final.click();
  await page.waitForTimeout(900);
  assert.equal(await numero(), ultimo, `recorrido ${r}: prometía ${ultimo}; ${page.url()}`);
}

// 4. «Atrás» del móvil: vuelve a la pregunta anterior y, en la primera, cierra.
await abrir();
await page.evaluate(() => localStorage.removeItem('catalogo-sin'));
await page.locator('.catalogue-elegir-test').click();
await hoja.locator('.elegir-op').first().click();
await hoja.getByRole('button', {name: 'Siguiente', exact: true}).click();
await page.goBack();
assert.equal(await hoja.locator('h2').textContent(), '¿Qué te traes entre manos?');
assert.equal(await hoja.locator('.elegir-op input').first().isChecked(), true, '«atrás» conserva lo marcado');
await page.goBack();
await hoja.waitFor({state: 'detached'});
assert.ok(page.url().startsWith(BASE));

// 5. Portátil.
await page.setViewportSize({width: 1366, height: 768});
await abrir();
await numero();
await foto('6-portatil');
await page.locator('.catalogue-elegir-test').click();
await hoja.waitFor();
await foto('7-portatil-test');

const ancho = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
assert.ok(ancho <= 0, 'sin desplazamiento lateral');
await browser.close();
assert.deepEqual(errores.filter(e => !/favicon|analytics|gc\.zgo|clarity|Failed to load resource/i.test(e)), []);
console.log(`OK: ${RECORRIDOS} recorridos del test, hasta ${largo} preguntas; total ${total}`);
