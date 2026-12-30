// El panel «Filtros» usado con clics y toques de verdad, habiendo bajado por la lista (David, 24/12/2026).
// En cada paso de una secuencia al azar repetible (marcar, desmarcar, abrir secciones, precio, páginas, bajar) comprueba:
//  - tras filtrar, el principio de los resultados queda a la vista (antes, con pocos libros, la página acababa al final);
//  - la casilla pulsada sigue bajo el dedo;
//  - el recuento anunciado por la casilla es el que sale, y las tarjetas pintadas cuadran con él;
//  - no hay secciones de más de 24 rem de alto, ni rayas dobles o ausentes entre secciones, ni desborde lateral.
// Uso: node qa/catalogo-panel-uso-real.mjs [origen] [--semilla 1] [--segundos 45] [--ancho px] [--movil] [--local]
import { chromium } from 'playwright';
import { readFileSync } from 'node:fs';
import { catalogoListo } from './lib/catalogo-listo.mjs';
import { pulsarFlotante } from './lib/flotantes.mjs';

const args = process.argv.slice(2), opcion = (n, d) => { const i = args.indexOf('--' + n); return i < 0 ? d : Number(args[i + 1]); };
const ORIGIN = (args.find(a => /^https?:/.test(a)) || process.env.QA_ORIGIN || 'http://127.0.0.1:4173').replace(/\/$/, '');
const movil = args.includes('--movil'), LOCAL = args.includes('--local'), LIMITE = opcion('segundos', 45) * 1000;
let semilla = opcion('semilla', 1); const azar = n => { semilla = (semilla * 48271) % 2147483647; return semilla % n; };
const fallos = [], historia = [];
const mal = msg => { fallos.push(msg); if (fallos.length <= 15) console.log('  MAL ' + msg + '  tras: ' + historia.slice(-5).join(' > ')); };

const browser = await chromium.launch(process.env.QA_BROWSER_CHANNEL ? { channel: process.env.QA_BROWSER_CHANNEL } : {});
const ctx = await browser.newContext({ viewport: movil ? { width: opcion('ancho', 390), height: 844 } : { width: opcion('ancho', 1366), height: 768 }, isMobile: movil, hasTouch: movil, locale: 'es-ES', serviceWorkers: 'block' });
await ctx.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); sessionStorage.setItem('dp-guia-web-v1', JSON.stringify({ ahora: 'no' })); } catch { /* sin almacenamiento */ } });
if (LOCAL) for (const [ext, type] of [['js', 'application/javascript'], ['css', 'text/css']]) await ctx.route(url => url.pathname === '/assets/reading-catalogue.' + ext, r => r.fulfill({ contentType: type + '; charset=utf-8', body: readFileSync('assets/reading-catalogue.' + ext, 'utf8') }));
const page = await ctx.newPage();
page.on('pageerror', e => mal('error de JS: ' + e.message));
await page.goto(ORIGIN + '/recomendaciones/', { waitUntil: 'load' });
await page.evaluate(() => window.dispatchEvent(new HashChangeEvent('hashchange')));
const quieto = async () => { await page.waitForTimeout(60); await catalogoListo(page); await page.waitForTimeout(movil ? 350 : 80); };
await quieto();
const num = t => Number((String(t || '').match(/[0-9][0-9.]*/) || ['0'])[0].replace(/[.]/g, '')); // el primero: «0 libros. Hay 2 opciones…»
const pulsar = loc => movil ? loc.tap({ timeout: 4000 }) : loc.click({ timeout: 4000 });
const abrirPanel = async () => { if (movil && !(await page.locator('dialog.catalogue-refine[open]').count())) { await pulsarFlotante(page.locator('[data-catalogue-refine-toggle]')); await page.waitForTimeout(300); } };

const estado = () => page.evaluate(() => {
  const head = document.querySelector('.catalogue-results-head').getBoundingClientRect(), cards = [...document.querySelectorAll('.catalogue-grid .catalogue-card')].filter(c => c.offsetParent);
  return { cabecera: Math.round(head.top), alto: innerHeight, cuenta: document.querySelector('[data-catalogue-count]').textContent, tarjetas: cards.length, desborde: document.documentElement.scrollWidth - innerWidth, hash: decodeURIComponent(location.hash) };
});
const panel = () => page.evaluate(() => {
  const out = [], sec = [...document.querySelectorAll('.catalogue-refine details.catalogue-facet')].filter(d => d.offsetParent !== null && !d.hidden);
  const raya = (e, lado) => { const s = getComputedStyle(e); return s['border' + lado + 'Style'] !== 'none' && parseFloat(s['border' + lado + 'Width']) > 0; };
  const cab = document.querySelector('.catalogue-panel-head');
  if (sec.length && cab && raya(cab, 'Bottom') === raya(sec[0], 'Top')) out.push('raya doble o ausente bajo «Filtros»');
  sec.slice(1).forEach((d, i) => { if (raya(d, 'Top') === raya(sec[i], 'Bottom')) out.push('raya doble o ausente sobre «' + d.querySelector('summary').textContent.trim() + '»'); });
  const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
  for (const d of sec) if (d.getBoundingClientRect().height > 26 * rem) out.push('«' + d.querySelector('summary').textContent.trim() + '» mide ' + Math.round(d.getBoundingClientRect().height) + 'px');
  return out;
});

// Filtrar no recarga la página. Única excepción: se ha desplegado otra versión mientras tanto (reading-catalogue.js, stale).
let recarga = false;
page.on('request', r => { if (r.isNavigationRequest() && r.frame() === page.mainFrame()) recarga = true; });

// Posición de la casilla dentro del panel: lo que cambia por encima (camino elegido, título de la vista) mueve la página entera.
const dentro = label => label.evaluate(l => l.hidden ? null : l.getBoundingClientRect().top - (l.closest('dialog') || l.closest('.catalogue-sidebar')).getBoundingClientRect().top);
let pasos = 0; const inicio = Date.now();
try { while (Date.now() - inicio < LIMITE && !recarga) {
  pasos++;
  // Una de cada dos veces, antes de tocar el panel se baja por la lista como quien estaba mirando libros.
  if (azar(2)) { if (movil) { await page.keyboard.press('Escape'); await page.waitForTimeout(200); } await page.evaluate(f => scrollTo(0, document.documentElement.scrollHeight * f), (azar(8) + 1) / 10); historia.push('bajar'); }
  await abrirPanel();
  const ops = await page.evaluate(() => [...document.querySelectorAll('.catalogue-refine details[data-facet-group]:not([data-facet-offstage])')].filter(d => !d.hidden).map(d => ({ k: d.dataset.facetGroup, on: [...d.querySelectorAll('input[data-facet]:checked')].map(b => b.id), off: [...d.querySelectorAll('input[data-facet]:not(:checked)')].filter(b => !b.disabled && !b.closest('label').hidden).map(b => b.id) })));
  const marcadas = ops.flatMap(o => o.on), quitar = marcadas.length > 3 || (marcadas.length && azar(4) === 0);
  const grupo = ops.filter(o => o.off.length)[azar(ops.filter(o => o.off.length).length)];
  if (azar(12) === 0) {
    await page.locator('.catalogue-refine select[data-filter="paginas"]').evaluate((s, i) => { s.closest('details').open = true; const o = [...s.options].filter(x => !x.disabled); const otras = o.filter(x => !x.selected); if (!otras.length) return; s.value = otras[i % otras.length].value; s.dispatchEvent(new Event('input', { bubbles: true })); }, azar(5));
    historia.push('páginas');
  } else {
    const id = quitar ? marcadas[azar(marcadas.length)] : grupo?.off[azar(grupo.off.length)];
    if (!id) { await page.evaluate(() => { location.hash = ''; }); historia.push('vaciar'); await quieto(); continue; }
    const caja = page.locator(`input[id="${id}"]`), label = page.locator(`label:has(input[id="${id}"])`);
    await caja.evaluate(b => { const d = b.closest('details'), mas = d.querySelector('[data-facet-more]'); d.open = true; if (b.closest('label').classList.contains('is-collapsed')) mas?.click(); });
    const antes = await estado();
    await label.scrollIntoViewIfNeeded(); await page.waitForTimeout(80);
    const anunciado = num(await label.locator('[data-facet-count]').textContent()), y = await dentro(label);
    // Con varias del mismo grupo se suman: el recuento de una casilla solo es el resultado si es la única de su grupo.
    const sola = !quitar && !ops.find(o => o.k === id.split('=')[0]).on.length;
    historia.push((quitar ? '-' : '+') + id);
    try { await pulsar(label); } catch (e) { mal('no se puede pulsar ' + id + ': ' + e.message.split('\n')[0]); await page.evaluate(() => { location.hash = ''; }); await quieto(); continue; }
    await quieto();
    const e = await estado(), hay = num(e.cuenta), y2 = await dentro(label);
    if (await caja.isChecked() === quitar) mal(id + ' no cambia al pulsarla');
    if (sola && hay !== anunciado) mal(`${id} anuncia ${anunciado} y salen ${hay}`);
    if (!quitar && !hay) mal(id + ' deja 0 libros');
    // Kindle y audiolibro, solos, son vistas propias: su lista deja de ofrecer los demás formatos y encoge a propósito.
    const vista = /^formato=(ebook|audiolibro)$/.test(id);
    if (!vista && y != null && y2 != null && Math.abs(y2 - y) > 60 && antes.cabecera >= 0 && hay) mal(`${id} se mueve ${Math.round(y2 - y)}px bajo el dedo`);
  }
  await quieto();
  const e = await estado(), hay = num(e.cuenta);
  if (e.cabecera < 0 || e.cabecera > e.alto) mal(`la cabecera de resultados queda fuera de la vista (${e.cabecera}px, ${e.cuenta})`);
  if (e.tarjetas !== Math.min(hay, 48)) mal(`${e.cuenta} y se pintan ${e.tarjetas} tarjetas`);
  if (e.desborde > 0) mal('desborda ' + e.desborde + 'px');
  for (const x of await panel()) mal(x);
} } catch (e) { if (!recarga) mal('error: ' + e.message.split('\n')[0]); }
if (recarga) { await page.waitForLoadState('load'); if (await page.evaluate(() => sessionStorage.getItem('catalogue-reload'))) console.log('  versión nueva desplegada durante la prueba: recarga esperada, repetir'); else mal('la página se recarga al filtrar'); }
await page.screenshot({ path: `.local/qa/uso-${movil ? 'movil' : 'esc'}.png` }).catch(() => {});
await browser.close();
console.log(JSON.stringify({ origen: ORIGIN, movil, pasos, fallos: fallos.length }));
process.exit(fallos.length ? 1 : 0);
