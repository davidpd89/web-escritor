// Recorrido de CLICS REALES de los filtros de ESCRITORIO en /recomendaciones/ (jefe19, 16/12/2026).
// Complementa a catalogue-filter-interaction-matrix (que aplica casi todo por URL) y a recorrido-bugs-movil (móvil, táctil):
// aquí se hace clic en las casillas de género, se teclean precio y fechas y se usa «Ordenar» con ratón, y se afirman invariantes:
//   1. casilla marcada ⇔ listado filtrado (cada tarjeta visible cumple la casilla) y contador = tarjetas esperadas del modelo;
//   2. «Ordenar» deja el inicio de los resultados a la vista (no el pie de página) y el orden es el pedido;
//   3. un valor sin libros queda desactivado (no se puede marcar y no lleva a un listado vacío);
//   4. «Borrar filtros» devuelve casillas, campos y contador al estado inicial.
// Uso: node qa/recorrido-clics-escritorio.mjs [local|publicada] [informe.json]   (exit 1 si hay hallazgos)
// El informe usa el formato {hallazgos:[{tipo,detalle,ruta}]} que lee scripts/bugs_web.py (fuente «escritorio»).
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';
import { rutaInforme } from './lib/salida-qa.mjs';
import { GENRE_FACETS, cardFacetValues, visibleFacet } from './lib/catalogue-panel.mjs';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const baseNombre = process.argv[2] || 'local';
if (!Object.hasOwn(BASES, baseNombre)) throw new Error('base: local | publicada');
const BASE = BASES[baseNombre];
const informe = process.argv[3] ? rutaInforme(process.argv[3]) : null;
const RUTA = '/recomendaciones/';
const hallazgos = [];
const bug = (tipo, detalle) => {
  if (hallazgos.some(h => h.tipo === tipo)) return;
  hallazgos.push({ tipo, detalle, ruta: RUTA });
  console.log(`  BUG ${tipo}: ${detalle}`);
};

const browser = await chromium.launch({
  headless: true,
  ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH } : {}),
});
try {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, serviceWorkers: 'block' });
  await context.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch { /* sin storage */ } });
  // Autocomprobación del recorrido: QA_MUTAR=<nombre> rompe a propósito reading-catalogue.js y el recorrido DEBE ponerse rojo.
  const MUTACIONES = {
    'sin-desactivar': [/if \(box\.disabled !== off\) box\.disabled = off;/, ''],
    'casilla-sin-filtrar': [/const page = found\.slice\(/, 'const page = cards.slice('],
  };
  if (process.env.QA_MUTAR) {
    const [patron, reemplazo] = MUTACIONES[process.env.QA_MUTAR] || (() => { throw new Error('mutación desconocida'); })();
    await context.route('**/assets/reading-catalogue.js*', async route => {
      const resp = await route.fetch();
      const cuerpo = await resp.text();
      if (!patron.test(cuerpo)) throw new Error(`la mutación ${process.env.QA_MUTAR} ya no encaja en reading-catalogue.js`);
      await route.fulfill({ response: resp, body: cuerpo.replace(patron, reemplazo) });
    });
  }
  const page = await context.newPage();
  const errores = [];
  page.on('pageerror', e => errores.push(e.message.slice(0, 160)));
  await page.goto(BASE + RUTA, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => {
    const r = document.querySelector('[data-reading-catalogue]');
    if (r?.dataset.catalogueReady === 'true') return !r.dataset.facetsPending;
    window.dispatchEvent(new HashChangeEvent('hashchange')); // el catálogo completo se hidrata con el primer gesto
    return false;
  }, null, { timeout: 60000 });

  const asentado = () => page.waitForFunction(() => {
    const r = document.querySelector('[data-reading-catalogue]');
    return !r.dataset.facetsPending && !r.dataset.cataloguePainting;
  }, null, { timeout: 20000 }).then(() => page.waitForTimeout(250));
  const contador = () => page.locator('[data-catalogue-count]').first().innerText()
    .then(t => Number(t.replace(/\./g, '').match(/^\d+/)?.[0] || 0));
  const tarjetas = () => page.locator('[data-catalogue-book]:visible').evaluateAll(cs => cs.map(c => ({ ...c.dataset })));
  const reiniciar = async () => {
    await page.locator('[data-catalogue-filters] [type="reset"]').first().click();
    await page.waitForFunction(() => !location.hash);
    await asentado();
  };

  const total0 = await contador();
  if (!(total0 > 100)) bug('catalogo-incompleto', `solo ${total0} libros en el contador inicial`);

  // ---- 1. Casillas de género con clic real ----
  // El grupo de género que VE el lector (#2767): con las categorías de Amazon es «gen» y el «genero» antiguo queda
  // fuera de escena (sin caja: el clic agotaba el tiempo). Si ninguno se ve, es un hallazgo del panel, no del recorrido.
  const FACETA = await visibleFacet(page, GENRE_FACETS);
  if (!FACETA) throw new Error(`ningún grupo de género visible en el panel (${GENRE_FACETS.join(', ')})`);
  const grupo = page.locator(`[data-facet-group="${FACETA}"]`);
  await grupo.evaluate(d => { d.open = true; });
  const opciones = await page.locator(`input[data-facet="${FACETA}"]`).evaluateAll(bs => bs.map(b => ({
    valor: b.value, desactivada: b.disabled, cuenta: Number(b.closest('label')?.dataset.count || 0),
    oculta: !!b.closest('label')?.hidden || b.closest('label')?.classList.contains('is-collapsed') || !b.closest('label')?.getClientRects().length,
  })));
  const activas = opciones.filter(o => !o.desactivada && !o.oculta && o.cuenta > 0).slice(0, 3);
  if (activas.length < 2) bug('sin-generos-activos', `solo ${activas.length} géneros marcables en «${FACETA}»`);

  const casilla = v => page.locator(`input[data-facet="${FACETA}"][value="${v}"]`);
  const clicEn = async v => {
    const caja = casilla(v);
    await caja.scrollIntoViewIfNeeded();
    await caja.locator('xpath=ancestor::label').click(); // clic del ratón sobre la etiqueta, como un lector
    await asentado();
  };
  const hallazgoCasillas = async donde => {
    const marcadas = await page.locator(`input[data-facet="${FACETA}"]:checked`).evaluateAll(bs => bs.map(b => b.value));
    const cards = await cardFacetValues(page, FACETA);
    const n = await contador();
    if (marcadas.length) {
      const fuera = cards.filter(vs => !vs.some(x => marcadas.includes(x)));
      if (fuera.length) bug('casilla-sin-filtrar', `${donde}: con «${marcadas}» marcadas hay ${fuera.length} tarjetas de otro género`);
      const hash = new URLSearchParams(location_hash(await page.url())).getAll(FACETA);
      // Un género con página propia (/recomendaciones/generos/<id>/) va en la ruta, no en el hash.
      hash.push(...await page.evaluate(f => { try { const r = JSON.parse(document.querySelector('[data-reading-catalogue]')?.dataset.catalogueFormatRoutes || '{}'); return Object.keys(r).filter(k => k.startsWith(f + ':') && r[k].url === location.pathname).map(k => k.slice(f.length + 1)); } catch { return []; } }, FACETA));
      if (marcadas.some(m => !hash.includes(m))) bug('casilla-sin-url', `${donde}: casilla marcada que no consta en la URL (${hash})`);
    }
    return { marcadas, n, visibles: cards.length };
  };
  // Invariante 3: toda opción (de cualquier grupo) sin libros y sin marcar está desactivada y atenuada.
  const sinLibros = async donde => {
    const mal = await page.locator('input[data-facet]').evaluateAll(bs => bs
      .filter(b => !b.checked && Number(b.closest('label')?.dataset.count) === 0 && !b.closest('label').hidden && !b.disabled)
      .map(b => `${b.dataset.facet}=${b.value}`));
    if (mal.length) bug('valor-sin-libros-activo', `${donde}: opciones con 0 libros pero marcables: ${mal.slice(0, 5).join(', ')}`);
  };
  const location_hash = url => new URL(url).hash.slice(1);

  const esperado = {};
  for (const o of activas) {
    await clicEn(o.valor);
    const r = await hallazgoCasillas(`género ${o.valor}`);
    await sinLibros(`con «${o.valor}» marcado`);
    esperado[o.valor] = r.n;
    if (!(await casilla(o.valor).isChecked())) bug('casilla-no-queda-marcada', `«${o.valor}» no queda marcada tras el clic`);
    if (r.n === 0 || r.visibles === 0) bug('casilla-lleva-a-vacio', `«${o.valor}» (cuenta ${o.cuenta}) deja ${r.n} resultados y ${r.visibles} tarjetas`);
    await clicEn(o.valor); // desmarcar: vuelve al total anterior
    const tras = await contador();
    if (tras !== total0) bug('casilla-no-revierte', `desmarcar «${o.valor}» deja ${tras} en vez de ${total0}`);
  }

  // Dos casillas del mismo grupo suman (OR): el contador no baja del mayor de los dos.
  if (activas.length >= 2) {
    await clicEn(activas[0].valor);
    await clicEn(activas[1].valor);
    const union = await contador();
    const suelo = Math.max(esperado[activas[0].valor], esperado[activas[1].valor]);
    if (union < suelo) bug('or-no-suma', `«${activas[0].valor}» + «${activas[1].valor}» dan ${union}, menos que ${suelo} de una sola`);
    await hallazgoCasillas('dos géneros');
    await reiniciar();
  }

  // ---- precio y fecha tecleados ----
  await reiniciar();
  const precio = page.locator('[data-filter="precio_max"]').first();
  if (await precio.count()) {
    await precio.scrollIntoViewIfNeeded().catch(() => null);
    if (!(await precio.isVisible())) await page.locator('[data-facet-group="precio"], details:has([data-filter="precio_max"])').first().evaluate(d => { d.open = true; }).catch(() => null);
    await precio.fill('10');
    await precio.dispatchEvent('change');
    await asentado();
    const n = await contador();
    const cards = await tarjetas();
    const formato = await page.locator('[data-filter="precio_formato"]').first().inputValue().catch(() => '');
    const caras = cards.filter(c => {
      const cents = (c.formatPrices || '').split(' ').filter(Boolean).map(p => p.split(':')).filter(([f]) => !formato || f === formato).map(([, v]) => Number(v));
      return cents.length && Math.min(...cents) > 1000;
    });
    if (caras.length) bug('precio-max-no-filtra', `precio máximo 10 € deja ${caras.length} tarjetas más caras`);
    await sinLibros('con precio máximo 10 €');
    if (n >= total0) bug('precio-max-sin-efecto', `precio máximo 10 € no reduce el contador (${n} de ${total0})`);
    await reiniciar();
  }
  const desde = page.locator('[data-filter="desde"]').first();
  if (await desde.count()) {
    if (!(await desde.isVisible())) await page.locator('details:has([data-filter="desde"])').first().evaluate(d => { d.open = true; }).catch(() => null);
    await desde.fill('2020-01-01');
    await desde.dispatchEvent('change');
    await asentado();
    const antiguas = (await tarjetas()).filter(c => (c.published || '') && c.published < '2020-01-01');
    if (antiguas.length) bug('fecha-desde-no-filtra', `desde 2020-01-01 deja ${antiguas.length} tarjetas anteriores`);
    if ((await contador()) >= total0) bug('fecha-desde-sin-efecto', 'desde 2020-01-01 no reduce el contador');
    await reiniciar();
  }

  // ---- 2. Ordenar con ratón: lleva al inicio de los resultados ----
  const orden = page.locator('select[data-filter="orden"]').first();
  const opcionesOrden = await orden.locator('option:not([disabled])').evaluateAll(os => os.map(o => o.value).filter(Boolean));
  const pedido = opcionesOrden.find(v => /paginas_desc/.test(v)) || opcionesOrden[1];
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight)); // el lector está abajo, en el pie
  await page.waitForTimeout(300);
  await page.evaluate(() => window.scrollTo(0, document.querySelector('.catalogue-results-head, [data-catalogue-count]').getBoundingClientRect().top + scrollY + 600));
  await orden.scrollIntoViewIfNeeded();
  await orden.selectOption(pedido);
  await asentado();
  await page.waitForTimeout(900); // desplazamiento suave
  const pos = await page.evaluate(() => {
    const cab = document.querySelector('.catalogue-results-head') || document.querySelector('[data-catalogue-count]');
    const primera = [...document.querySelectorAll('[data-catalogue-book]')].find(c => c.getClientRects().length);
    return { cabeza: cab.getBoundingClientRect().top, primera: primera?.getBoundingClientRect().top ?? null, vh: innerHeight };
  });
  if (pos.primera === null || pos.primera < 0 || pos.primera > pos.vh - 40) {
    bug('ordenar-no-lleva-al-inicio', `tras «Ordenar» la primera tarjeta queda en y=${Math.round(pos.primera)} (ventana ${pos.vh}); cabecera en y=${Math.round(pos.cabeza)}`);
  }
  const paginas = (await tarjetas()).map(c => Number(c.pages) || null).filter(Number.isFinite);
  if (/desc/.test(pedido) && paginas.some((v, i) => i && v > paginas[i - 1])) bug('orden-incorrecto', `«${pedido}» deja las páginas desordenadas`);
  await reiniciar();

  const totalFinal = await contador();
  if (totalFinal !== total0) bug('reiniciar-no-restaura', `tras borrar filtros el contador es ${totalFinal} y era ${total0}`);
  if (await page.locator('input[data-facet]:checked').count()) bug('reiniciar-deja-casillas', 'quedan casillas marcadas tras borrar filtros');
  if (errores.length) bug('error-javascript', errores[0]);
  await context.close();
} catch (error) {
  bug('recorrido-interrumpido', String(error.message).split(/\r?\n/)[0]); // una excepción también es rojo, con informe
} finally {
  await browser.close();
}

if (informe) {
  fs.mkdirSync(path.dirname(informe), { recursive: true });
  fs.writeFileSync(informe, JSON.stringify({ base: baseNombre, hallazgos }, null, 2));
}
console.log(hallazgos.length ? `FAIL recorrido-clics-escritorio: ${hallazgos.length} hallazgo(s)` : 'PASS recorrido-clics-escritorio');
process.exit(hallazgos.length ? 1 : 0);
