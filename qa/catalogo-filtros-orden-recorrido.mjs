// Recorrido exploratorio de FILTROS Y ORDENACIÓN de /recomendaciones/ como lector (samuel95, ronda 95).
//
// Combina filtros por la interfaz (casillas de faceta, extensión, precio, fechas, orden), y en cada estado comprueba:
//   · el recuento mostrado coincide con las tarjetas (primera página = min(24, recuento); «Página 1 de N»);
//   · la URL refleja el estado y al recargar se restaura (recuento, ids y controles);
//   · quitar filtros vuelve al estado anterior; «Restablecer» vuelve al inicial;
//   · «Atrás» restaura el estado previo;
//   · una combinación vacía muestra mensaje y una salida que funciona;
//   · fecha y precio ordenan bien (sin fecha / sin precio al final) en la primera y la última página;
//   · teclado (espacio en casilla, flechas en el orden) y móvil (hojas «Filtrar» y «Ordenar»).
//
// Uso: node qa/catalogo-filtros-orden-recorrido.mjs <publicada|local> [informe.json]
//   La base solo puede ser una de las dos de la lista; el informe va a qa-artifacts/<nombre>.
import path from 'node:path';
import fs from 'node:fs';
import { chromium } from 'playwright';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const baseKey = process.argv[2] || 'local';
if (!Object.hasOwn(BASES, baseKey)) { console.error('Base desconocida: usa «publicada» o «local».'); process.exit(2); }
const origin = BASES[baseKey];
const reportName = process.argv[3] ? path.basename(process.argv[3]) : '';
if (process.argv[3] && (['', '.', '..'].includes(reportName))) { console.error('Nombre de informe no válido.'); process.exit(2); }
const reportPath = reportName ? path.join('qa-artifacts', reportName) : '';
const SHOTS = path.join('qa-artifacts', 'catalogo-filtros-orden');
const SEED = Number(process.env.QA_FILTROS_SEED || 95);
const SCENARIOS = Number(process.env.QA_FILTROS_ESCENARIOS || 40);
const PAGE_SIZE = 24;

const rng = (seed => () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; })(SEED);
const pickOne = xs => xs[Math.floor(rng() * xs.length)];
const sample = (xs, n) => { const c = [...xs], out = []; while (c.length && out.length < n) out.push(c.splice(Math.floor(rng() * c.length), 1)[0]); return out; };

const fallos = [];
const consola = [];
let shotN = 0;
const fail = async (page, scenario, msg) => {
  fallos.push({ scenario, msg });
  console.log('FALLO', scenario, '→', msg);
  try { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, `fallo-${String(++shotN).padStart(2, '0')}.png`) }); } catch {}
};

const READY = () => { const r = document.querySelector('[data-reading-catalogue]'); if (r?.dataset.catalogueReady === 'true') return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; };
const settle = page => page.evaluate(async () => {
  const root = document.querySelector('[data-reading-catalogue]');
  for (let i = 0; i < 400 && (root.dataset.facetsPending || root.dataset.cataloguePainting); i++) await new Promise(r => requestAnimationFrame(() => setTimeout(r, 10)));
});
const snapshot = page => page.evaluate(() => {
  const root = document.querySelector('[data-reading-catalogue]');
  const cards = [...root.querySelectorAll('.catalogue-grid > [data-catalogue-book]')].filter(c => !c.hidden);
  const empty = root.querySelector('[data-catalogue-empty]');
  const fields = {};
  for (const f of root.querySelectorAll('[data-filter]')) { const k = f.dataset.filter; if (f.type === 'checkbox') { if (f.checked) fields[k] = '1'; } else if (f.value && !(k === 'orden' && f.value === 'editorial')) fields[k] = f.value; }
  const facets = {};
  for (const b of root.querySelectorAll('input[data-facet]')) if (b.checked) (facets[b.dataset.facet] ||= []).push(b.value);
  const pager = root.querySelector('[data-catalogue-pagination]');
  return {
    count: Number((root.querySelector('[data-catalogue-count]').textContent.replace(/\./g, '').match(/^\d+/) || [-1])[0]),
    countText: root.querySelector('[data-catalogue-count]').textContent,
    ids: cards.map(c => c.dataset.bookId),
    cards: cards.map(c => ({ id: c.dataset.bookId, published: c.dataset.published || '', month: c.dataset.publishedMonth || '', year: c.dataset.year || '', prices: c.dataset.formatPrices || '', pages: c.dataset.pages || '' })),
    hash: location.hash,
    emptyVisible: !!empty && !empty.hidden && empty.offsetParent !== null,
    emptyText: empty ? empty.textContent.trim().slice(0, 120) : '',
    pagerText: pager && !pager.hidden ? (pager.textContent.match(/Página (\d+) de (\d+)/) || []).slice(1).map(Number) : null,
    fields, facets,
    resetVisible: [...root.querySelectorAll('button')].some(b => /Restablecer|Eliminar filtros/.test(b.textContent) && b.offsetParent !== null),
  };
});
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const stateKey = s => ({ count: s.count, ids: s.ids, fields: s.fields, facets: s.facets });

async function openCatalogue(context, hash = '') {
  const page = await context.newPage();
  page.on('pageerror', e => consola.push('pageerror: ' + e.message.slice(0, 160)));
  page.on('console', m => { if (m.type() === 'error') consola.push('console: ' + m.text().slice(0, 160)); });
  page.on('response', r => { if (r.status() >= 400 && new URL(r.url()).origin === origin) consola.push(`HTTP ${r.status()} ${new URL(r.url()).pathname}`); });
  await page.goto(`${origin}/recomendaciones/${hash}`, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(READY, null, { timeout: 90000 });
  await settle(page);
  await abrirPaneles(page);
  return page;
}

const abrirPaneles = page => page.evaluate(() => { for (const d of document.querySelectorAll('[data-reading-catalogue] details.catalogue-facet')) d.open = true; });
const facetBox = (page, k, v) => page.locator(`input[data-facet="${k}"][value="${v}"]`);
async function setFacet(page, k, v, on) {
  // Como lector: abre el grupo, despliega «Ver todas» si hace falta y marca con un clic real en su etiqueta.
  await page.evaluate(([k, v]) => { const b = document.querySelector(`input[data-facet="${k}"][value="${v}"]`); const g = b.closest('details'); if (g) g.open = true; const more = g?.querySelector('[data-facet-more]'); if (more && !more.hidden && b.closest('label').classList.contains('is-collapsed') && more.getAttribute('aria-expanded') !== 'true') more.click(); b.scrollIntoView({ block: 'center' }); }, [k, v]);
  const box = facetBox(page, k, v), label = box.locator('xpath=ancestor::label');
  // Una opción que el motor oculta (sin libros con los filtros actuales) no la puede pulsar un lector.
  if (!(await label.isVisible())) return false;
  if ((await box.isChecked()) !== on) await label.click({ timeout: 8000 });
  await settle(page);
  return true;
}
async function setField(page, name, value) {
  const f = page.locator(`[data-filter="${name}"]`);
  if (await f.evaluate(el => el.tagName) === 'SELECT') await f.selectOption(value); else { await f.fill(value); await f.press('Tab'); }
  await settle(page);
}

function checkInvariants(s, scenario, page, problems) {
  if (s.count < 0) problems.push('no hay recuento');
  const esperadas = Math.min(PAGE_SIZE, s.count);
  if (s.ids.length !== esperadas) problems.push(`recuento ${s.countText} pero ${s.ids.length} tarjetas visibles (esperadas ${esperadas})`);
  if (new Set(s.ids).size !== s.ids.length) problems.push('tarjetas repetidas en la página');
  if (s.count === 0 && !s.emptyVisible) problems.push('sin resultados y sin mensaje visible');
  if (s.count > 0 && s.emptyVisible) problems.push('hay resultados pero el mensaje de vacío está visible');
  if (s.count === 0 && !s.resetVisible) problems.push('sin resultados y sin forma de salir (Restablecer / Eliminar filtros)');
  if (s.count > PAGE_SIZE && s.pagerText && s.pagerText[1] !== Math.ceil(s.count / PAGE_SIZE)) problems.push(`«Página ${s.pagerText[0]} de ${s.pagerText[1]}» pero ${s.count} libros / ${PAGE_SIZE} = ${Math.ceil(s.count / PAGE_SIZE)}`);
}

const dayLo = c => c.published || (c.month ? c.month + '-01' : c.year ? c.year + '-01-01' : '');
const priceFor = (c, fmt) => { const m = new Map(c.prices.split(' ').filter(Boolean).map(x => x.split(':')).map(([f, p]) => [f, Number(p)])); return m.has(fmt) ? m.get(fmt) : null; };
function checkOrder(cardsAll, orden, problems, where) {
  const key = orden === 'fecha_asc' || orden === 'editorial' || orden === 'fecha_desc' ? c => dayLo(c) || null : orden.startsWith('precio_') ? c => priceFor(c, orden.slice(7)) : orden.startsWith('paginas') ? c => Number(c.pages) || null : null;
  if (!key) return;
  const asc = orden === 'fecha_asc' || orden.startsWith('precio_') || orden === 'paginas_asc';
  let seenNull = false, prev = null;
  for (const c of cardsAll) {
    const k = key(c);
    if (k == null) { seenNull = true; continue; }
    if (seenNull) { problems.push(`${where}: ${orden}: ${c.id} con valor aparece después de uno sin valor`); return; }
    if (prev != null && (asc ? k < prev : k > prev)) { problems.push(`${where}: ${orden}: ${c.id} (${k}) fuera de orden tras ${prev}`); return; }
    prev = k;
  }
}

async function lastPageCards(page, s) {
  if (!s.pagerText || s.pagerText[1] < 2) return [];
  const total = s.pagerText[1];
  const base = s.hash.replace(/([&#])pagina=\d+/, '$1').replace(/&&/g, '&').replace(/[&#]$/, '');
  const target = (base || '#') + (base && base !== '#' ? '&' : '#') + `pagina=${total}`;
  await page.evaluate(h => { location.hash = h; }, target);
  await page.waitForFunction(p => /Página (\d+) de/.exec(document.querySelector('[data-catalogue-pagination]')?.textContent || '')?.[1] === String(p), total, { timeout: 15000 }).catch(() => {});
  await settle(page);
  return (await snapshot(page)).cards;
}

async function recorrido(browser, perfil) {
  const context = await browser.newContext({ ...perfil.opts, serviceWorkers: 'block', deviceScaleFactor: 1 });
  await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} });
  const page = await openCatalogue(context);
  const controls = await page.evaluate(() => {
    const root = document.querySelector('[data-reading-catalogue]');
    const f = {};
    for (const b of root.querySelectorAll('input[data-facet]')) (f[b.dataset.facet] ||= []).push([b.value, Number(b.closest('label').dataset.count || 0)]);
    return { facets: f, orden: [...root.querySelectorAll('[data-filter="orden"] option')].filter(o => !o.disabled).map(o => o.value), paginas: [...root.querySelectorAll('[data-filter="paginas"] option')].map(o => o.value).filter(Boolean) };
  });
  const base = await snapshot(page);
  const problems0 = []; checkInvariants(base, 'base', page, problems0);
  for (const p of problems0) await fail(page, `${perfil.nombre}/base`, p);
  console.log(`[${perfil.nombre}] catálogo inicial: ${base.countText}`);

  // 1) Cada ordenación sola: recuento intacto, URL y orden correctos.
  for (const orden of controls.orden) {
    const name = `${perfil.nombre}/orden=${orden}`;
    await setField(page, 'orden', orden);
    const s = await snapshot(page), problems = [];
    checkInvariants(s, name, page, problems);
    if (s.count !== base.count) problems.push(`cambiar la ordenación cambió el recuento (${base.count} → ${s.count})`);
    if (orden !== 'editorial' && !s.hash.includes(`orden=${orden}`)) problems.push(`la URL no refleja la ordenación (${s.hash})`);
    checkOrder(s.cards, orden, problems, 'primera página');
    const last = await lastPageCards(page, s);
    checkOrder(last, orden, problems, 'última página');
    if (last.length && s.cards.length) { // sin valor al final: si la primera página ya tiene huecos, la última no puede tener valores
      const key = orden.startsWith('precio_') ? c => priceFor(c, orden.slice(7)) : orden.startsWith('fecha') || orden === 'editorial' ? c => dayLo(c) || null : orden.startsWith('paginas') ? c => Number(c.pages) || null : null;
      if (key && s.cards.some(c => key(c) == null) && last.some(c => key(c) != null)) problems.push('la primera página ya tiene libros sin valor y la última tiene libros con valor');
    }
    for (const p of problems) await fail(page, name, p);
    await setField(page, 'orden', 'editorial');
  }

  // 2) Escenarios combinados.
  const grupos = controls.facets.grupo.map(x => x[0]), generos = controls.facets.genero.map(x => x[0]), formatos = controls.facets.formato.map(x => x[0]);
  for (let i = 1; i <= SCENARIOS; i++) {
    const name = `${perfil.nombre}/escenario-${i}`;
    const pasos = []; // [tipo, clave, valor]
    if (rng() < 0.6) pasos.push(...sample(grupos, 1 + Math.floor(rng() * 2)).map(v => ['facet', 'grupo', v]));
    if (rng() < 0.7) pasos.push(...sample(generos, 1 + Math.floor(rng() * 3)).map(v => ['facet', 'genero', v]));
    if (rng() < 0.5) pasos.push(...sample(formatos, 1 + Math.floor(rng() * 2)).map(v => ['facet', 'formato', v]));
    if (rng() < 0.35) pasos.push(['field', 'paginas', pickOne(controls.paginas)]);
    if (rng() < 0.35) { pasos.push(['field', 'precio_min', String(pickOne([2, 5, 10, 15]))]); if (rng() < 0.6) pasos.push(['field', 'precio_max', String(pickOne([20, 30, 50]))]); }
    if (rng() < 0.3) pasos.push(['field', 'desde', pickOne(['2015-01-01', '2020-06-01', '2024-01-01'])]);
    if (rng() < 0.2) pasos.push(['field', 'hasta', pickOne(['2023-12-31', '2025-06-30'])]);
    if (rng() < 0.15) pasos.push(['field', 'q', pickOne(['amor', 'guerra', 'historia', 'zzzz-no-existe'])]);
    if (rng() < 0.8) pasos.push(['field', 'orden', pickOne(controls.orden)]);
    if (!pasos.length) pasos.push(['facet', 'genero', pickOne(generos)]);
    const p = await openCatalogue(context);
    const pila = [stateKey(await snapshot(p))];
    const problems = [];
    try {
      for (const paso of [...pasos]) {
        const [tipo, k, v] = paso;
        if (tipo === 'facet') { if (!(await setFacet(p, k, v, true))) { pasos.splice(pasos.indexOf(paso), 1); continue; } } else await setField(p, k, v);
        const s = await snapshot(p);
        const parcial = [];
        checkInvariants(s, name, p, parcial);
        for (const m of parcial) problems.push(`tras ${k}=${v}: ${m}`);
        if (tipo === 'field' && v && k !== 'orden' && !s.hash.includes(k + '=')) problems.push(`la URL no refleja ${k} (${s.hash})`);
        if (tipo === 'facet' && !s.hash.includes(k + '=' + v)) problems.push(`la URL no refleja ${k}=${v} (${s.hash})`);
        pila.push(stateKey(s));
      }
      const fin = await snapshot(p);
      checkOrder(fin.cards, fin.fields.orden || 'editorial', problems, 'primera página');
      if (fin.count > PAGE_SIZE) { checkOrder(await lastPageCards(p, fin), fin.fields.orden || 'editorial', problems, 'última página'); await p.evaluate(h => { location.hash = h; }, fin.hash || '#'); await settle(p); }
      // Recargar restaura recuento, controles y tarjetas.
      const antes = await snapshot(p);
      await p.reload({ waitUntil: 'domcontentloaded' });
      await p.waitForFunction(READY, null, { timeout: 90000 }); await settle(p); await abrirPaneles(p);
      const despues = await snapshot(p);
      if (antes.count !== despues.count) problems.push(`al recargar con ${antes.hash}: ${antes.count} → ${despues.count} libros`);
      else if (!same(antes.fields, despues.fields) || !same(antes.facets, despues.facets)) problems.push(`al recargar con ${antes.hash}, los controles no se restauran (${JSON.stringify(antes.fields)} ${JSON.stringify(antes.facets)} → ${JSON.stringify(despues.fields)} ${JSON.stringify(despues.facets)})`);
      else if (!same(antes.ids, despues.ids)) problems.push(`al recargar con ${antes.hash}, otras tarjetas en la primera página`);
      // Atrás: los filtros reemplazan la entrada del historial (diseño); paginar empuja una. Pasar a la página 2 y volver
      // debe dejar los mismos filtros, recuento y tarjetas.
      if (antes.count > PAGE_SIZE) {
        await p.locator('[data-catalogue-pagination] a[aria-label="Página 2"]').first().click({ timeout: 8000 }).catch(() => problems.push('no se pudo pasar a la página 2'));
        await settle(p);
        const dos = await snapshot(p);
        if (!/pagina=2/.test(dos.hash)) problems.push(`la URL de la página 2 no lleva pagina=2 (${dos.hash})`);
        if (same(dos.ids, antes.ids)) problems.push('la página 2 muestra las mismas tarjetas que la 1');
        await p.goBack({ waitUntil: 'domcontentloaded' }).catch(() => {});
        await p.waitForFunction(READY, null, { timeout: 30000 }).catch(() => {}); await settle(p); await abrirPaneles(p);
        const s = await snapshot(p);
        if (s.count !== antes.count || !same(s.ids, antes.ids) || !same(s.fields, antes.fields) || !same(s.facets, antes.facets)) problems.push(`Atrás desde la página 2 no restaura la 1 (${antes.hash} → ${s.hash}; ${antes.count} → ${s.count})`);
      }
      // Quitar filtros en orden inverso vuelve a cada estado previo; sin filtros, al inicial.
      for (let j = pasos.length - 1; j >= 0; j--) {
        const [tipo, k, v] = pasos[j];
        if (tipo === 'facet') await setFacet(p, k, v, false); else await setField(p, k, k === 'orden' ? 'editorial' : '');
        const s = await snapshot(p), esperado = pila[j];
        if (esperado && s.count !== esperado.count) problems.push(`al quitar ${k}=${v}: ${s.count} libros, antes de ponerlo había ${esperado.count}`);
        else if (esperado && !same(s.ids, esperado.ids)) problems.push(`al quitar ${k}=${v}: otras tarjetas que antes de ponerlo`);
      }
      const limpio = await snapshot(p);
      if (limpio.count !== base.count || !same(limpio.ids, base.ids)) problems.push(`tras quitar todo: ${limpio.count} libros (inicial ${base.count})`);
      if (/[#&](orden|genero|grupo|formato|paginas|precio_min|precio_max|desde|hasta|q)=/.test(limpio.hash)) problems.push(`tras quitar todo la URL conserva estado: ${limpio.hash}`);
      // Un vacío debe poder salirse con el botón.
      if (fin.count === 0) {
        await p.evaluate(h => { location.hash = h; }, fin.hash); await settle(p);
        const salir = p.locator('[data-reading-catalogue] button', { hasText: /Restablecer|Eliminar filtros/ });
        let ok = false;
        for (const i of [...Array(await salir.count()).keys()]) if (await salir.nth(i).isVisible()) { await salir.nth(i).click({ timeout: 5000 }); ok = true; break; }
        if (!ok) problems.push('no hay botón visible de salida en el estado vacío');
        // «Restablecer» (type=reset) aplica en la tarea siguiente (setTimeout 0): se espera a que el vacío desaparezca.
        await p.waitForFunction(() => document.querySelector('[data-catalogue-empty]').hidden, null, { timeout: 5000 }).catch(() => {});
        await settle(p);
        const salida = await snapshot(p);
        if (ok && salida.count !== base.count) problems.push(`la salida del vacío deja ${salida.count} libros (inicial ${base.count})`);
      }
    } catch (e) { problems.push('excepción: ' + String(e.stack).split('\n').filter(l => /Error|recorrido/.test(l)).slice(0, 3).join(' ← ').slice(0, 300)); }
    if (problems.length) await fail(p, name, problems.join(' || ') + ' | pasos: ' + pasos.map(x => x.slice(1).join('=')).join(' · '));
    await p.close().catch(() => {});
  }
  await context.close();
}


// Teclado: casilla con Espacio, orden con flechas, precio con Intro; el foco no se pierde al aplicar.
async function teclado(browser) {
  const nombre = 'teclado';
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, serviceWorkers: 'block', deviceScaleFactor: 1 });
  await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} });
  const page = await openCatalogue(context);
  const base = await snapshot(page);
  const box = facetBox(page, 'genero', 'historia');
  await box.focus(); await page.keyboard.press('Space'); await settle(page);
  let s = await snapshot(page);
  if (!s.facets.genero?.includes('historia')) await fail(page, `${nombre}/espacio`, 'Espacio no marca la casilla de género');
  if (s.count >= base.count) await fail(page, `${nombre}/espacio`, `marcar «historia» no reduce el recuento (${base.count} → ${s.count})`);
  if (!(await page.evaluate(() => document.activeElement?.dataset?.facet === 'genero'))) await fail(page, `${nombre}/foco`, 'tras marcar con el teclado el foco sale de la casilla');
  const orden = page.locator('[data-filter="orden"]');
  await orden.focus(); await page.keyboard.press('ArrowDown'); await settle(page);
  s = await snapshot(page);
  if (!s.hash.includes('orden=fecha_asc')) await fail(page, `${nombre}/orden`, `ArrowDown en el orden no aplica «Más antiguos» (${s.hash})`);
  const min = page.locator('[data-filter="precio_min"]');
  await min.focus(); await page.keyboard.type('10'); await page.keyboard.press('Enter'); await settle(page);
  s = await snapshot(page);
  if (!s.hash.includes('precio_min=10')) await fail(page, `${nombre}/precio`, `Intro en «Desde» no aplica el precio (${s.hash})`);
  if (await page.evaluate(() => location.pathname) !== '/recomendaciones/') await fail(page, `${nombre}/precio`, 'Intro en el precio navegó fuera del catálogo');
  // Quitar con el teclado: Espacio de nuevo.
  await box.focus(); await page.keyboard.press('Space'); await settle(page);
  s = await snapshot(page);
  if (s.facets.genero?.length) await fail(page, `${nombre}/quitar`, 'Espacio no desmarca la casilla');
  await context.close();
}

// Vistas «Novedades», «Próximos», «Todos» con cada ordenación.
async function vistas(browser) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, serviceWorkers: 'block', deviceScaleFactor: 1 });
  await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} });
  const page = await openCatalogue(context);
  const ordenes = await page.evaluate(() => [...document.querySelectorAll('[data-filter="orden"] option')].filter(o => !o.disabled).map(o => o.value));
  for (const estado of ['novedades', 'proximos', 'todos']) {
    for (const orden of ordenes) {
      const name = `vistas/${estado}/${orden}`, problems = [];
      await page.evaluate(h => { location.hash = h; }, `#estado=${estado}&orden=${orden}`); await settle(page);
      const s = await snapshot(page);
      checkInvariants(s, name, page, problems);
      if (!s.hash.includes(`estado=${estado}`)) problems.push(`la URL pierde la vista (${s.hash})`);
      if (!(orden === 'editorial' && (estado === 'novedades' || estado === 'proximos'))) checkOrder(s.cards, orden, problems, 'primera página');
      if (s.count > PAGE_SIZE) { const last = await lastPageCards(page, s); if (!(orden === 'editorial' && (estado === 'novedades' || estado === 'proximos'))) checkOrder(last, orden, problems, 'última página'); }
      for (const m of problems) await fail(page, name, m);
    }
  }
  await context.close();
}

// Móvil: hojas «Filtrar» y «Ordenar».
async function movil(browser) {
  const nombre = 'movil';
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, serviceWorkers: 'block', deviceScaleFactor: 1 });
  await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} });
  const page = await openCatalogue(context);
  const base = await snapshot(page);
  const desbordaX = () => page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  if (await desbordaX()) await fail(page, `${nombre}/base`, 'la página desborda en horizontal');
  await page.locator('[data-catalogue-refine-toggle]').tap({ timeout: 8000 });
  await page.waitForTimeout(400);
  await abrirPaneles(page);
  const gen = facetBox(page, 'genero', 'historia'), fmt = facetBox(page, 'formato', 'ebook');
  for (const b of [gen, fmt]) { await b.scrollIntoViewIfNeeded(); await b.locator('xpath=ancestor::label').tap({ timeout: 8000 }); await settle(page); }
  const verText = await page.locator('[data-catalogue-apply]').first().textContent();
  const verN = Number((verText.replace(/\./g, '').match(/\d+/) || [-1])[0]);
  await page.screenshot({ path: path.join(SHOTS, 'movil-hoja-filtrar.png') }).catch(() => {});
  await page.locator('[data-catalogue-apply]').first().tap({ timeout: 8000 });
  await settle(page);
  let s = await snapshot(page);
  if (s.count !== verN) await fail(page, `${nombre}/ver`, `el botón decía «${verText.trim()}» y quedaron ${s.count}`);
  if (!s.hash.includes('genero=historia') || !s.hash.includes('formato=ebook')) await fail(page, `${nombre}/url`, `la URL no refleja los filtros (${s.hash})`);
  const hoja = await page.evaluate(() => { const a = document.querySelector('[data-catalogue-apply]'); return a && a.offsetParent !== null; });
  if (hoja) await fail(page, `${nombre}/cerrar`, 'la hoja «Filtrar» sigue abierta tras «Ver N libros»');
  const problems = []; checkInvariants(s, nombre, page, problems); for (const m of problems) await fail(page, `${nombre}/filtrado`, m);
  // Ordenar desde la hoja móvil.
  await page.locator('[data-catalogue-mobile-sort]').tap({ timeout: 8000 });
  await page.waitForTimeout(300);
  await page.locator('.catalogue-sort-sheet select').selectOption('precio_ebook');
  await settle(page);
  s = await snapshot(page);
  if (!s.hash.includes('orden=precio_ebook')) await fail(page, `${nombre}/orden`, `elegir orden en la hoja no llega a la URL (${s.hash})`);
  const sheetOpen = await page.locator('.catalogue-sort-sheet').isVisible().catch(() => false);
  if (sheetOpen) await fail(page, `${nombre}/orden`, 'la hoja «Ordenar» sigue abierta tras elegir');
  const op = []; checkOrder(s.cards, 'precio_ebook', op, 'primera página'); for (const m of op) await fail(page, `${nombre}/orden`, m);
  // Recargar restaura, y los filtros se quitan.
  await page.reload({ waitUntil: 'domcontentloaded' }); await page.waitForFunction(READY, null, { timeout: 90000 }); await settle(page);
  const r = await snapshot(page);
  if (r.count !== s.count || !same(r.ids, s.ids)) await fail(page, `${nombre}/recarga`, `al recargar: ${s.count} → ${r.count}`);
  if (await desbordaX()) await fail(page, `${nombre}/filtrado`, 'la página desborda en horizontal con filtros');
  await page.locator('[data-catalogue-clear], button:has-text("Eliminar filtros")').first().tap({ timeout: 5000 }).catch(() => {});
  await settle(page);
  const z = await snapshot(page);
  if (z.fields.q || z.facets.genero?.length || z.facets.formato?.length) await fail(page, `${nombre}/quitar`, 'Eliminar filtros no desmarca todo');
  await context.close();
}

// Enlaces compartidos con valores raros: lo que no es un filtro válido se ignora (no filtra, no deja chip ni control sucio).
async function urlsRaras(browser) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, serviceWorkers: 'block', deviceScaleFactor: 1 });
  await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch {} });
  const page = await openCatalogue(context);
  const base = await snapshot(page);
  const ignoradas = ['#orden=zzz', '#precio_min=abc', '#precio_min=-5', '#precio_max=-1', '#desde=notadate', '#genero=inexistente', '#paginas=zzz', '#estado=zzz', '#pagina=0', '#pagina=-3'];
  for (const h of ignoradas) {
    await page.evaluate(x => { location.hash = x; }, h); await settle(page);
    const s = await snapshot(page), problems = [];
    if (s.count !== base.count) problems.push(`un valor no válido filtra: ${s.count} libros (sin filtro ${base.count})`);
    const chip = await page.locator('.catalogue-active .catalogue-chip').allTextContents();
    if (chip.length) problems.push(`deja chips de filtro activos: ${chip.join(' / ')}`);
    if (/precio_(min|max)/.test(h)) { const v = await page.locator(`[data-filter="${h.slice(1).split('=')[0]}"]`).inputValue(); if (v) problems.push(`el campo conserva el valor no válido «${v}»`); }
    for (const m of problems) await fail(page, `urlsRaras/${h}`, m);
  }
  await page.evaluate(() => { location.hash = '#precio_min=50&precio_max=10'; }); await settle(page);
  const inv = await snapshot(page), p2 = []; checkInvariants(inv, 'invertido', page, p2); for (const m of p2) await fail(page, 'urlsRaras/precio-invertido', m);
  await page.evaluate(() => { location.hash = '#pagina=999999'; }); await settle(page);
  const ult = await snapshot(page);
  if (!ult.pagerText || ult.pagerText[0] !== ult.pagerText[1] || !ult.ids.length) await fail(page, 'urlsRaras/pagina-enorme', `una página inexistente no se ajusta a la última (${JSON.stringify(ult.pagerText)}, ${ult.ids.length} tarjetas)`);
  await context.close();
}

const browser = await chromium.launch();
try {
  await recorrido(browser, { nombre: 'escritorio', opts: { viewport: { width: 1280, height: 900 } } });
  await teclado(browser);
  await urlsRaras(browser);
  await vistas(browser);
  await movil(browser);
} finally {
  await browser.close();
}
const errores = [...new Set(consola)];
console.log(`\nFallos: ${fallos.length}; errores de consola/HTTP: ${errores.length}`);
for (const e of errores.slice(0, 20)) console.log(' ', e);
if (reportPath) { fs.mkdirSync('qa-artifacts', { recursive: true }); fs.writeFileSync(reportPath, JSON.stringify({ base: baseKey, fallos, errores }, null, 1)); }
process.exit(fallos.length ? 1 : 0);
