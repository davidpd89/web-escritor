#!/usr/bin/env node
// Recorrido de lector sobre /recomendaciones/ en un navegador y varios anchos (azar-t27, 25/12/2026).
// Uso: node qa/recorrido-lector-t27.mjs <chromium|firefox|webkit> <origen> <anchos separados por coma> [informe.json]
// En cada paso comprueba: lo marcado = URL = etiquetas activas; número de libros = tarjetas pintadas (con la página quieta
// y un segundo intento antes de darlo por fallo); sin errores de consola, sin desborde horizontal, sin saltos (CLS en Chromium).
// Solo lee: no toca nada del sitio.
import { chromium, firefox, webkit } from 'playwright';
import { writeFileSync, mkdirSync } from 'node:fs';
import path from 'node:path';
import { catalogoListo } from './lib/catalogo-listo.mjs';

const [navegador = 'chromium', origen0 = 'https://davidportodiaz.com', anchosArg = '320,390,768,1024,1366', informe] = process.argv.slice(2);
const ORIGEN = origen0.replace(/\/$/, '');
const ANCHOS = anchosArg.split(',').map(Number);
const MOTOR = { chromium, firefox, webkit }[navegador];
const RUTA = '/recomendaciones/';
const fallos = [], notas = [];
let ctx = '';

const mal = (msg) => { fallos.push(`[${navegador} ${ctx}] ${msg}`); console.log('  MAL ' + fallos.at(-1)); };
const num = (t) => { const m = (t || '').match(/\d[\d.]*/); return m ? Number(m[0].replace(/\./g, '')) : NaN; };
const pausa = (page, ms) => page.waitForTimeout(ms);

async function leer(page) {
  return page.evaluate(() => {
    const root = document.querySelector('[data-reading-catalogue]');
    const cards = [...document.querySelectorAll('[data-catalogue-book]')].filter(c => !c.hidden && c.getClientRects().length);
    const marcadas = [...document.querySelectorAll('input[data-facet]:checked')].map(b => b.dataset.facet + '=' + b.value).sort();
    const hash = new URLSearchParams(location.hash.slice(1));
    const enHash = [];
    for (const [k, v] of hash) if (['grupo', 'genero', 'edad', 'formato', 'tipo', 'gen', 'sub', 'grande'].includes(k)) enHash.push(k + '=' + v);
    const activo = document.querySelector('[data-catalogue-active]');
    const clear = document.querySelector('[data-catalogue-clear]');
    const campo = n => document.querySelector(`[data-filter="${n}"]`)?.value || '';
    return {
      cuenta: document.querySelector('[data-catalogue-count]')?.textContent?.trim() || '',
      tarjetas: cards.length,
      ids: cards.slice(0, 6).map(c => c.dataset.bookId),
      tamano: Number(root?.dataset.cataloguePageSize) || 48,
      marcadas, enHash: enHash.sort(),
      chips: activo && !activo.hidden ? activo.querySelectorAll('button, a').length : 0,
      limpiarVisible: !!(clear && !clear.hidden),
      pagina: Number(hash.get('pagina')) || 1,
      q: campo('q'), orden: campo('orden'), pmax: campo('precio_max'),
      desborde: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth,
      url: location.href,
    };
  });
}

// Coherencia: lo marcado, la URL, el número y las tarjetas. Si falla, repite con la página quieta antes de darlo por fallo.
async function coherente(page, etiqueta, { vacioOk = true, tope = 3 } = {}) {
  let ultimo = [];
  for (let intento = 0; intento < 2; intento++) {
    await catalogoListo(page, { timeout: 60000 }).catch(() => mal(`${etiqueta}: el catálogo no quedó quieto`));
    if (intento) await pausa(page, 1500);
    const s = await leer(page);
    const problemas = [];
    const total = num(s.cuenta);
    if (Number.isNaN(total)) problemas.push(`recuento ilegible «${s.cuenta}»`);
    else {
      const esperadas = Math.max(0, Math.min(s.tamano, total - (s.pagina - 1) * s.tamano));
      if (s.tarjetas !== esperadas) problemas.push(`recuento ${total} (pág ${s.pagina}) esperaría ${esperadas} tarjetas y hay ${s.tarjetas}`);
      if (total === 0 && !vacioOk) problemas.push('0 libros');
    }
    if (s.marcadas.join('|') !== s.enHash.join('|')) problemas.push(`marcado ${s.marcadas} ≠ URL ${s.enHash}`);
    if (s.marcadas.length && !s.limpiarVisible) problemas.push('hay filtros pero no se ofrece quitarlos');
    if (s.marcadas.length && s.chips < 1) problemas.push('hay filtros pero ninguna etiqueta activa');
    if (s.desborde > tope) problemas.push(`desborde horizontal de ${s.desborde}px`);
    if (!problemas.length) return s;
    ultimo = problemas;
  }
  mal(`${etiqueta}: ${ultimo.join('; ')}`);
  return leer(page);
}

async function abrirPanel(page) {
  const t = page.locator('[data-catalogue-refine-toggle]');
  if (await t.isVisible().catch(() => false) && (await t.getAttribute('aria-expanded')) !== 'true') {
    await t.click(); await pausa(page, 300);
  }
  const f = page.locator('[data-catalogue-unfold=""]');
  if (await f.isVisible().catch(() => false)) { await f.click().catch(() => {}); await pausa(page, 200); }
}
async function aplicar(page) {
  const ap = page.locator('[data-catalogue-apply]');
  if (await ap.isVisible().catch(() => false)) await ap.click().catch(() => {});
  await pausa(page, 200);
}

// Casillas utilizables por faceta (visibles de verdad, no apagadas).
async function casillas(page) {
  return page.evaluate(() => {
    const out = {};
    for (const b of document.querySelectorAll('input[data-facet]')) {
      if (b.disabled || b.closest('[hidden], [data-facet-offstage]')) continue;
      (out[b.dataset.facet] ||= []).push(b.value);
    }
    return out;
  });
}

async function pulsarCasilla(page, facet, value, marcar = true) {
  await abrirPanel(page);
  const sel = `input[data-facet="${facet}"][value="${value}"]`;
  const caja = page.locator(sel).first();
  const sec = page.locator(`[data-catalogue-unfold="${facet}"]`);
  if (!(await caja.isVisible().catch(() => false)) && await sec.isVisible().catch(() => false)) { await sec.click().catch(() => {}); await pausa(page, 200); }
  await caja.scrollIntoViewIfNeeded().catch(() => {});
  if ((await caja.isChecked().catch(() => !marcar)) === marcar) return;
  const etiqueta = page.locator(`label:has(${sel})`).first();
  if (await etiqueta.isVisible().catch(() => false)) await etiqueta.click({ timeout: 8000 }).catch(() => caja.evaluate(e => e.click()));
  else await caja.evaluate(e => e.click());
  await aplicar(page);
}

async function quitarConChip(page) {
  const chip = page.locator('[data-catalogue-active] button, [data-catalogue-active] a').first();
  if (!(await chip.isVisible().catch(() => false))) return false;
  await chip.click({ timeout: 8000 }); await aplicar(page); return true;
}
async function borrarTodo(page) {
  const b = page.locator('[data-catalogue-clear-all], [data-catalogue-clear]').locator('visible=true').first();
  if (await b.count()) { await b.click({ timeout: 8000 }); await aplicar(page); return true; }
  return false;
}

async function paso(nombre, fn) {
  const antes = fallos.length;
  try { await fn(); } catch (e) { mal(`${nombre}: excepción ${String(e.message || e).split('\n')[0]}`); }
  console.log(`  ${fallos.length === antes ? 'OK ' : 'MAL'} ${nombre}`);
}

async function recorrido(browser, ancho) {
  ctx = `${ancho}px`;
  const alto = ancho < 700 ? 800 : 900;
  const context = await browser.newContext({ viewport: { width: ancho, height: alto }, reducedMotion: 'reduce', hasTouch: ancho < 700, isMobile: ancho < 700 && navegador !== 'firefox' });
  await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} window.__cls = 0; try { new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; }).observe({ type: 'layout-shift', buffered: true }); } catch {} });
  const page = await context.newPage();
  const errores = [];
  page.on('console', m => { if (m.type() === 'error' && !/favicon|ERR_BLOCKED|googletag|analytics|adsbygoogle|Failed to load resource/i.test(m.text())) errores.push(m.text().slice(0, 200)); });
  page.on('pageerror', e => errores.push('pageerror: ' + String(e.message).slice(0, 200)));
  // La web hidrata el catálogo al primer toque (sin hash en la URL, por diseño: rendimiento): hasta entonces
  // `catalogueReady` no llega nunca. Un lector lo provoca al tocar el buscador; el recorrido hace lo mismo.
  const hidratar = async (p) => { await p.locator('[data-filter="q"]').first().focus({ timeout: 10000 }).catch(() => {}); await catalogoListo(p, { timeout: 90000 }); };
  const ir = async (url) => { await page.goto(ORIGEN + url, { waitUntil: 'domcontentloaded', timeout: 60000 }); await hidratar(page).catch(() => mal(`${url}: el catálogo no quedó listo tras tocar el buscador`)); };

  let base;
  await paso('carga inicial', async () => { await ir(RUTA); base = await coherente(page, 'inicio'); });
  const caj = await casillas(page);
  notas.push(`${navegador} ${ancho}: facetas ${Object.entries(caj).map(([k, v]) => k + ':' + v.length).join(' ')}`);
  const facetas = Object.keys(caj).filter(k => ['grupo', 'genero', 'tipo', 'gen', 'edad', 'formato'].includes(k));

  // 1) Cada tipo de libro, edad y formato por separado y quitado con la ×.
  for (const f of facetas) {
    const valores = caj[f].slice(0, f === 'formato' ? 4 : 3);
    for (const v of valores) {
      await paso(`filtro ${f}=${v} y quitar con ×`, async () => {
        await pulsarCasilla(page, f, v);
        const s = await coherente(page, `${f}=${v}`);
        if (!s.marcadas.includes(`${f}=${v}`)) mal(`${f}=${v} no quedó marcado`);
        if (!(await quitarConChip(page))) mal(`${f}=${v}: no hay × que pulsar`);
        const r = await coherente(page, `${f}=${v} quitado`);
        if (r.marcadas.length) mal(`tras la × siguen marcados ${r.marcadas}`);
        if (base && num(r.cuenta) !== num(base.cuenta)) mal(`tras quitar ${f}=${v} el recuento ${r.cuenta} ≠ inicial ${base.cuenta}`);
      });
    }
  }

  // 2) Tope de precio.
  await paso('tope de precio', async () => {
    await abrirPanel(page);
    const sec = page.locator('[data-catalogue-unfold="formato"]');
    if (await sec.isVisible().catch(() => false)) await sec.click().catch(() => {});
    const campo = page.locator('[data-filter="precio_max"]');
    if (!(await campo.isVisible().catch(() => false))) { notas.push(`${navegador} ${ancho}: campo de precio no visible`); return; }
    await campo.fill('10'); await campo.press('Enter').catch(() => {}); await aplicar(page);
    const s = await coherente(page, 'precio ≤10');
    if (s.pmax !== '10') mal(`el tope no queda en el campo (${s.pmax})`);
    await campo.fill(''); await campo.press('Enter').catch(() => {}); await aplicar(page);
    await coherente(page, 'precio quitado');
  });

  // 3) Combinaciones de dos y tres filtros; quitar con × y con «Borrar filtros».
  const elegidas = facetas.filter(f => caj[f]?.length).slice(0, 3).map(f => [f, caj[f][caj[f].length > 1 ? 1 : 0]]);
  await paso(`combinar ${elegidas.length} filtros`, async () => {
    const vistos = [];
    for (const [f, v] of elegidas) { await pulsarCasilla(page, f, v); vistos.push(await coherente(page, `combinado ${f}=${v}`, { vacioOk: true })); }
    const cuentas = vistos.map(s => num(s.cuenta));
    for (let i = 1; i < cuentas.length; i++) if (cuentas[i] > cuentas[i - 1] && !vistos[i].marcadas.some(m => m.startsWith(elegidas[i][0] + '=') && vistos[i - 1].marcadas.some(x => x.startsWith(elegidas[i][0] + '=')))) mal(`añadir un filtro de otra faceta subió el recuento (${cuentas[i - 1]} → ${cuentas[i]})`);
    if (await quitarConChip(page)) await coherente(page, 'un filtro menos con ×');
    if (!(await borrarTodo(page))) mal('no hay «Borrar filtros»/«Quitar filtros» con filtros puestos');
    const r = await coherente(page, 'tras Borrar filtros');
    if (r.marcadas.length || r.limpiarVisible) mal(`Borrar filtros deja ${r.marcadas} / botón ${r.limpiarVisible}`);
    if (base && num(r.cuenta) !== num(base.cuenta)) mal(`Borrar filtros: ${r.cuenta} ≠ inicial ${base.cuenta}`);
  });

  // 4) Atrás y adelante, compartir la URL, recargar.
  await paso('atrás/adelante, compartir URL y recargar con filtros', async () => {
    if (!elegidas.length) return;
    const [f1, v1] = elegidas[0];
    await pulsarCasilla(page, f1, v1); const a = await coherente(page, 'filtro para historial');
    if (elegidas[1]) { await pulsarCasilla(page, elegidas[1][0], elegidas[1][1]); }
    const b = await coherente(page, 'dos filtros para historial');
    await page.goBack(); const atras = await coherente(page, 'atrás');
    if (elegidas[1] && atras.marcadas.join() !== a.marcadas.join()) mal(`atrás: ${atras.marcadas} ≠ ${a.marcadas}`);
    await page.goForward(); const adelante = await coherente(page, 'adelante');
    if (adelante.marcadas.join() !== b.marcadas.join()) mal(`adelante: ${adelante.marcadas} ≠ ${b.marcadas}`);
    const otra = await context.newPage();
    await otra.goto(page.url(), { waitUntil: 'domcontentloaded' }); await hidratar(otra);
    const c = await coherente(otra, 'URL compartida');
    if (c.marcadas.join() !== b.marcadas.join() || num(c.cuenta) !== num(b.cuenta)) mal(`URL compartida da ${c.marcadas} / ${c.cuenta}, no ${b.marcadas} / ${b.cuenta}`);
    await otra.close();
    await page.bringToFront(); await pausa(page, 400);
    const d = await coherente(page, 'volver a la pestaña');
    if (d.cuenta !== b.cuenta) mal(`al volver de pestaña ${d.cuenta} ≠ ${b.cuenta}`);
    await page.reload({ waitUntil: 'domcontentloaded' }); await hidratar(page);
    const e = await coherente(page, 'recargar');
    if (e.marcadas.join() !== b.marcadas.join() || e.cuenta !== b.cuenta) mal(`recargar da ${e.marcadas} / ${e.cuenta}, no ${b.marcadas} / ${b.cuenta}`);
    await borrarTodo(page); await coherente(page, 'limpio tras historial');
  });

  // 5) Pestañas de vista (los enlaces de vista del catálogo) y vuelta.
  await paso('cambiar de vista y volver', async () => {
    const vistas = page.locator('[data-catalogue-view]').locator('visible=true');
    const n = await vistas.count();
    if (n < 2) { notas.push(`${navegador} ${ancho}: ${n} vistas visibles`); return; }
    for (let i = 1; i < Math.min(n, 3); i++) { await vistas.nth(i).click(); await coherente(page, `vista ${i}`); }
    await vistas.nth(0).click(); const r = await coherente(page, 'vuelta a la primera vista');
    if (base && r.cuenta !== base.cuenta) notas.push(`${navegador} ${ancho}: primera vista ${r.cuenta} vs inicio ${base.cuenta}`);
  });
  await ir(RUTA);

  // 6) Búsqueda: tildes, sin ellas, errata, ISBN.
  await paso('buscar con tildes, sin ellas, con errata y por ISBN', async () => {
    const q = page.locator('[data-filter="q"]').first();
    const buscar = async (texto) => { await q.fill(texto); await q.press('Enter'); await pausa(page, 600); await catalogoListo(page, { timeout: 90000 }); await pausa(page, 800); return coherente(page, `buscar «${texto}»`); };
    const tild = await buscar('García Márquez'); const sin = await buscar('garcia marquez'); const err = await buscar('garcia marqes');
    if (!(num(tild.cuenta) > 0)) mal(`«García Márquez» no da nada (${tild.cuenta})`);
    if (num(tild.cuenta) !== num(sin.cuenta)) mal(`con tildes ${tild.cuenta} ≠ sin ellas ${sin.cuenta}`);
    if (!(num(err.cuenta) > 0)) mal(`la errata «garcia marqes» no da nada (${err.cuenta})`);
    await q.fill(''); await q.press('Enter'); await catalogoListo(page); await pausa(page, 600);
    const isbn = await page.evaluate(() => document.querySelector('[data-catalogue-book][data-isbn]')?.dataset.isbn);
    if (isbn) { const r = await buscar(isbn); if (!(num(r.cuenta) >= 1)) mal(`ISBN ${isbn} sin resultados (${r.cuenta})`); else if (!(await page.locator(`[data-catalogue-book][data-isbn="${isbn}"]`).count())) mal(`ISBN ${isbn}: el libro no sale en las tarjetas`); }
    await q.fill(''); await q.press('Enter'); await catalogoListo(page); await pausa(page, 600);
    await coherente(page, 'búsqueda vaciada');
  });
  await ir(RUTA);

  // 7) Cada orden.
  await paso('cada orden', async () => {
    const orden = page.locator('select[data-filter="orden"]').first();
    let opciones = await orden.evaluate(s => [...s.options].filter(o => !o.disabled && !o.hidden).map(o => [o.value, o.textContent.trim()])).catch(() => []);
    if (!opciones.length) { await abrirPanel(page); const m = page.locator('[data-catalogue-mobile-sort]'); if (await m.isVisible().catch(() => false)) await m.click(); opciones = await orden.evaluate(s => [...s.options].filter(o => !o.disabled && !o.hidden).map(o => [o.value, o.textContent.trim()])).catch(() => []); }
    if (opciones.length < 5) mal(`pocas opciones de orden: ${opciones.map(o => o[1])}`);
    const total0 = num((await leer(page)).cuenta);
    for (const [valor, texto] of opciones) {
      if (await orden.isVisible().catch(() => false)) await orden.selectOption(valor); else await orden.evaluate((s, v) => { s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }, valor);
      await aplicar(page);
      const s = await coherente(page, `orden ${texto}`);
      if (num(s.cuenta) !== total0) mal(`orden «${texto}» cambia el recuento ${total0} → ${s.cuenta}`);
      if (valor !== 'editorial' && s.orden !== valor) mal(`orden «${texto}» no queda en el selector (${s.orden})`);
      if (valor.startsWith('precio_')) {
        const fmt = valor.slice(7);
        const precios = await page.evaluate(f => [...document.querySelectorAll('[data-catalogue-book]')].filter(c => !c.hidden).map(c => { const m = (c.dataset.formatPrices || '').split(' ').map(x => x.split(':')).find(x => x[0] === f); return m ? Number(m[1]) : null; }), fmt);
        const con = precios.filter(p => p !== null);
        if (con.length > 1 && con.some((p, i) => i && p < con[i - 1])) mal(`orden «${texto}»: precios no ascendentes ${con.slice(0, 8)}`);
        const primeroSin = precios.indexOf(null); if (primeroSin >= 0 && precios.slice(primeroSin).some(p => p !== null)) mal(`orden «${texto}»: libros sin precio antes de otros con precio`);
      }
    }
    if (await orden.isVisible().catch(() => false)) await orden.selectOption('editorial'); await aplicar(page);
    await coherente(page, 'orden restablecido');
  });
  await ir(RUTA);

  // 8) Páginas 2 y 3, ficha y vuelta.
  await paso('páginas 2 y 3, ficha y vuelta', async () => {
    const primera = (await leer(page)).ids;
    for (const n of [2, 3]) {
      const enlace = page.locator(`[data-catalogue-pagination] a, [data-catalogue-static-pagination] a`).filter({ hasText: new RegExp(`^\\s*${n}\\s*$`) }).first();
      if (await enlace.isVisible().catch(() => false)) { await enlace.click(); } else { await page.evaluate(n => { location.hash = 'pagina=' + n; }, n); mal(`no hay enlace visible a la página ${n} (se fuerza por URL)`); }
      await catalogoListo(page, { timeout: 90000 });
      const s = await coherente(page, `página ${n}`);
      if (s.pagina !== n) mal(`página ${n}: la URL dice ${s.pagina}`);
      if (s.ids[0] === primera[0]) mal(`página ${n} repite la primera tarjeta de la 1`);
    }
    const ficha = page.locator('[data-catalogue-book]:not([hidden]) .catalogue-card__ficha').first();
    if (await ficha.count()) {
      const pag = (await leer(page)).pagina; const href = await ficha.getAttribute('href');
      await ficha.scrollIntoViewIfNeeded().catch(() => {});
      await ficha.click({ timeout: 8000 }); await page.waitForLoadState('domcontentloaded');
      if (!(await page.locator('h1').first().isVisible().catch(() => false))) mal(`la ficha ${href} no muestra título`);
      const desb = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth); if (desb > 3) mal(`ficha con desborde de ${desb}px`);
      await page.goBack({ waitUntil: 'domcontentloaded' }); await catalogoListo(page, { timeout: 90000 });
      const v = await coherente(page, 'vuelta de la ficha');
      if (v.pagina !== pag) mal(`volver de la ficha cae en la página ${v.pagina}, no en la ${pag}`);
    } else notas.push(`${navegador} ${ancho}: sin enlace de ficha en las tarjetas`);
  });
  await ir(RUTA);

  // 9) Modo oscuro y letra al 200 %.
  await paso('modo oscuro', async () => {
    await page.emulateMedia({ colorScheme: 'dark' }); await pausa(page, 400);
    const s = await coherente(page, 'oscuro');
    const claro = await page.evaluate(() => { const c = getComputedStyle(document.body); const lum = x => { const m = x.match(/\d+(\.\d+)?/g)?.map(Number) || [0, 0, 0]; return (0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]) / 255; }; return { fondo: lum(c.backgroundColor), texto: lum(c.color) }; });
    if (Math.abs(claro.fondo - claro.texto) < 0.3) mal(`oscuro: fondo y texto casi iguales (${claro.fondo.toFixed(2)} / ${claro.texto.toFixed(2)})`);
    if (!s.tarjetas) mal('oscuro: sin tarjetas');
    await page.emulateMedia({ colorScheme: 'light' });
  });
  await paso('letra al 200 %', async () => {
    await page.addStyleTag({ content: 'html{font-size:200% !important}' }); await pausa(page, 500);
    const s = await coherente(page, 'letra 200 %', { tope: 3 });
    if (!s.tarjetas) mal('200 %: sin tarjetas');
    const buscador = page.locator('[data-filter="q"]').first();
    if (!(await buscador.isVisible().catch(() => false))) mal('200 %: el buscador no se ve');
    const cortado = await page.evaluate(() => [...document.querySelectorAll('[data-catalogue-book] h3, .catalogue-count-line, .catalogue-sort')].filter(e => e.getClientRects().length && e.scrollWidth > e.clientWidth + 2).length);
    if (cortado) mal(`200 %: ${cortado} elementos con texto cortado`);
  });

  const cls = await page.evaluate(() => window.__cls).catch(() => 0);
  if (navegador === 'chromium' && cls > 0.25) mal(`saltos de diseño acumulados CLS=${cls.toFixed(3)}`);
  notas.push(`${navegador} ${ancho}: CLS ${Number(cls || 0).toFixed(3)}`);
  if (errores.length) mal(`errores de consola/página: ${[...new Set(errores)].slice(0, 4).join(' | ')}`);
  await context.close();
}

const browser = await MOTOR.launch({ headless: true });
try { for (const a of ANCHOS) { console.log(`== ${navegador} ${a}px`); await recorrido(browser, a); } }
finally { await browser.close(); }
console.log(`\n${navegador}: ${fallos.length} fallos`);
for (const n of notas) console.log('  nota ' + n);
if (informe) { mkdirSync(path.dirname(informe), { recursive: true }); writeFileSync(informe, JSON.stringify({ navegador, fallos, notas }, null, 1)); }
process.exit(fallos.length ? 1 : 0);
