// Primer toque en el conmutador de vistas de /recomendaciones/ en móvil emulado (CPU 4x): INP y tiempo hasta ver la vista.
// Uso: node qa/medir-primer-toque.mjs [--url URL] [--js assets/reading-catalogue.js] [--runs 3] [--device "Pixel 7"] [--cpu 4]
// Con --js se sirve ese fichero en lugar del /assets/reading-catalogue.js publicado: mismo HTML y datos, solo cambia el
// script (medir antes y después sin desplegar). El toque va por CDP (Input.dispatchTouchEvent) y la comprobación de
// «lista» la hace la propia página en cada frame: ni el tap de Playwright ni su sondeo por rAF cuentan en la medida.
// Métricas (ms desde el timeStamp del pointerdown):
//   inp_ms             mayor duración (Event Timing) de la interacción del toque: lo que tarda en pintarse la respuesta.
//   marcada_ms         frame en que el conmutador ya se ve activado.
//   lista_ms           frame en que la vista pedida está aplicada (recuento final, sin aviso de carga ni tarjetas a medias).
//   facetas_ms         frame en que el panel de filtros tiene sus recuentos (data-facets-pending fuera).
//   tarea_larga_max_ms y tbt_ms: tareas largas (>50 ms) desde el toque hasta facetas_ms + 2 s.
// Con DETALLE=1 añade las tareas largas y los Long Animation Frames con sus scripts.
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const require = createRequire(pathToFileURL(process.cwd() + '/').href);
const { chromium, devices } = require('playwright');

const arg = (name, fallback) => { const i = process.argv.indexOf('--' + name); return i > 0 ? process.argv[i + 1] : fallback; };
const URL_ = arg('url', 'https://davidportodiaz.com/recomendaciones/');
const JS = arg('js', '');
const RUNS = Number(arg('runs', '3'));
const DEVICE = arg('device', 'Pixel 7');
const CPU = Number(arg('cpu', '4'));
const TAB = arg('tab', '[data-catalogue-toggle]');
const WAIT = Number(arg('wait', '1500'));
const DETAIL = Boolean(process.env.DETALLE);
const code = JS ? readFileSync(JS, 'utf8') : null;
const median = xs => { const s = xs.filter(x => x != null).sort((a, b) => a - b); return s.length ? s[Math.floor((s.length - 1) / 2)] : null; };

async function once(browser) {
  const context = await browser.newContext({ ...devices[DEVICE] });
  if (code) await context.route(/\/assets\/reading-catalogue\.js(\?.*)?$/, route => route.fulfill({ status: 200, contentType: 'application/javascript; charset=utf-8', body: code }));
  await context.addInitScript(([sel]) => {
    try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch { /* sin storage */ }
    const T = window.__toque = { events: [], long: [], loaf: [], t0: null, marked: null, ready: null, facets: null };
    new PerformanceObserver(list => { for (const e of list.getEntries()) if (e.interactionId) T.events.push({ name: e.name, start: e.startTime, duration: e.duration, id: e.interactionId, ps: e.processingStart, pe: e.processingEnd }); }).observe({ type: 'event', durationThreshold: 16, buffered: true });
    new PerformanceObserver(list => { for (const e of list.getEntries()) T.long.push({ start: e.startTime, duration: e.duration }); }).observe({ type: 'longtask', buffered: true });
    try { new PerformanceObserver(list => { for (const e of list.getEntries()) T.loaf.push({ start: e.startTime, duration: e.duration, scripts: e.scripts.map(x => [x.invoker, x.sourceFunctionName || '', Math.round(x.duration)]) }); }).observe({ type: 'long-animation-frame', buffered: true }); } catch { /* sin LoAF */ }
    const check = now => {
      const root = document.querySelector('[data-reading-catalogue]'), tab = document.querySelector(sel), count = root?.querySelector('[data-catalogue-count]');
      const on = tab && (tab.getAttribute('aria-checked') === 'true' || tab.getAttribute('aria-current') === 'true');
      if (on && T.marked == null) T.marked = now;
      const select = root?.querySelector('[data-filter="estado"]'), want = new URLSearchParams(location.hash.slice(1)).get('estado');
      if (on && T.ready == null && (!select || !want || select.value === want) && !root.classList.contains('catalogue-is-loading') && !/Preparando/.test(count?.textContent || '') && !root.dataset.cataloguePainting) T.ready = now;
      if (T.ready != null && T.facets == null && !root.dataset.facetsPending) T.facets = now;
      if (T.facets == null) requestAnimationFrame(check);
    };
    addEventListener('pointerdown', e => { if (T.t0 == null) { T.t0 = e.timeStamp; requestAnimationFrame(check); } }, true);
  }, [TAB]);
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: CPU });
  await page.goto(URL_, { waitUntil: 'load', timeout: 180000 });
  const box = await page.locator(TAB).boundingBox();
  // El lector toca poco después de ver la página: sin esperar a la red ni a que el navegador quede en reposo.
  await page.waitForTimeout(WAIT);
  const x = box.x + box.width / 2, y = box.y + box.height / 2;
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  const deadline = Date.now() + 120000;
  let r;
  for (;;) {
    await new Promise(res => setTimeout(res, 250));
    r = await page.evaluate(() => ({ t0: window.__toque.t0, facets: window.__toque.facets }));
    if (r.facets != null || Date.now() > deadline) break;
  }
  await page.waitForTimeout(2000);
  r = await page.evaluate(() => window.__toque);
  const t0 = r.t0, end = (r.facets ?? Infinity) + 2000;
  // La interacción del toque es la primera tras t0; su peor evento da el INP y su desglose (espera, proceso, pintado).
  const firstId = Math.min(...r.events.filter(e => e.start >= t0 - 1).map(e => e.id));
  const worst = r.events.filter(e => e.id === firstId).sort((a, b) => b.duration - a.duration)[0];
  const after = r.long.filter(l => l.start + l.duration >= t0 && l.start <= end);
  const rel = v => v == null ? null : Math.round(v - t0);
  const out = {
    inp_ms: worst ? Math.round(worst.duration) : null,
    inp_desglose: worst ? `${worst.name}: espera ${Math.round(worst.ps - worst.start)} + proceso ${Math.round(worst.pe - worst.ps)} + pintado ${Math.round(worst.start + worst.duration - worst.pe)}` : null,
    marcada_ms: rel(r.marked), lista_ms: rel(r.ready), facetas_ms: rel(r.facets),
    tarea_larga_max_ms: Math.round(Math.max(0, ...after.map(l => l.duration))),
    tbt_ms: Math.round(after.reduce((s, l) => s + Math.max(0, l.duration - 50), 0)),
    recuento: (await page.locator('[data-catalogue-count]').textContent()).trim(),
    tarjetas: await page.locator('.catalogue-grid > li:not([hidden])').count(),
  };
  if (DETAIL) {
    out.largas = after.map(l => [Math.round(l.start - t0), Math.round(l.duration)]);
    out.red = await page.evaluate(t0 => performance.getEntriesByType('resource').filter(e => e.responseEnd >= t0 && /recomendaciones|market/.test(e.name)).map(e => [e.name.replace(location.origin, '').slice(0, 60), Math.round(e.startTime - t0), Math.round(e.responseEnd - t0), Math.round(e.transferSize / 1024) + 'KB']), t0);
    out.loaf = r.loaf.filter(l => (l.start + l.duration >= t0 - 3000 && l.start <= t0 + 1500) || l.duration > 400).map(l => [Math.round(l.start - t0), Math.round(l.duration), l.scripts.filter(s => s[2] >= 20)]);
  }
  await context.close();
  return out;
}

const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME || undefined, args: ['--disable-extensions'] });
const runs = [];
try {
  for (let i = 0; i < RUNS; i++) { const r = await once(browser); runs.push(r); console.log(JSON.stringify({ pasada: i + 1, ...r })); }
} finally { await browser.close(); }
const keys = ['inp_ms', 'marcada_ms', 'lista_ms', 'facetas_ms', 'tarea_larga_max_ms', 'tbt_ms'];
console.log(JSON.stringify({ mediana: Object.fromEntries(keys.map(k => [k, median(runs.map(r => r[k]))])), js: JS || 'publicado', url: URL_, device: DEVICE, cpu: CPU, pasadas: RUNS }));
