// Primera búsqueda escrita en /recomendaciones/ en móvil emulado (CPU 4x): hilo bloqueado e INP al teclear.
// Uso: node qa/medir-primera-busqueda.mjs [--url URL] [--js assets/reading-catalogue.js] [--runs 3] [--device "Pixel 7"]
//        [--cpu 4] [--texto "dragon"] [--gap 120] [--wait 1500]
// Con --js se sirve ese fichero en lugar del /assets/reading-catalogue.js publicado (antes/después sin desplegar).
// El texto entra letra a letra con teclas reales (keydown/input/keyup) con --gap ms entre letras, como alguien que teclea.
// Métricas (ms desde el primer evento input):
//   inp_ms             mayor duración (Event Timing) entre las interacciones del tecleo.
//   resultado_ms       último cambio del recuento ([data-catalogue-count]) antes de quedar quieto 2 s.
//   tarea_larga_max_ms y tbt_ms: tareas largas (>50 ms) desde la primera letra hasta resultado_ms + 2 s.
// Con DETALLE=1 añade las tareas largas.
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
const TEXT = arg('texto', 'dragon');
const GAP = Number(arg('gap', '120'));
const WAIT = Number(arg('wait', '1500'));
const DETAIL = Boolean(process.env.DETALLE);
const code = JS ? readFileSync(JS, 'utf8') : null;
const median = xs => { const s = xs.filter(x => x != null).sort((a, b) => a - b); return s.length ? s[Math.floor((s.length - 1) / 2)] : null; };

async function once(browser) {
  const context = await browser.newContext({ ...devices[DEVICE] });
  if (code) await context.route(/\/assets\/reading-catalogue\.js(\?.*)?$/, route => route.fulfill({ status: 200, contentType: 'application/javascript; charset=utf-8', body: code }));
  await context.addInitScript(() => {
    try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch { /* sin storage */ }
    const T = window.__busca = { events: [], long: [], t0: null, last: null, count: null };
    new PerformanceObserver(list => { for (const e of list.getEntries()) if (e.interactionId) T.events.push({ start: e.startTime, duration: e.duration }); }).observe({ type: 'event', durationThreshold: 16, buffered: true });
    new PerformanceObserver(list => { for (const e of list.getEntries()) T.long.push({ start: e.startTime, duration: e.duration }); }).observe({ type: 'longtask', buffered: true });
    addEventListener('input', e => {
      if (T.t0 != null || !e.target?.matches?.('[data-filter="q"]')) return;
      T.t0 = e.timeStamp;
      const count = document.querySelector('[data-catalogue-count]');
      if (count) new MutationObserver(() => { T.last = performance.now(); T.count = count.textContent.trim(); }).observe(count, { childList: true, characterData: true, subtree: true });
    }, true);
  });
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: CPU });
  await page.goto(URL_, { waitUntil: 'load', timeout: 180000 });
  await page.waitForTimeout(WAIT);
  const found = await page.evaluate(() => { const f = document.querySelector('[data-filter="q"]'); if (!f) return false; f.focus(); return true; });
  if (!found) throw new Error('sin campo [data-filter="q"] en ' + URL_);
  for (const ch of TEXT) { await page.keyboard.type(ch); await page.waitForTimeout(GAP); }
  // Quieto = el recuento no cambia en 2 s (máximo 120 s).
  const deadline = Date.now() + 120000;
  let r, prev = null, still = 0;
  for (;;) {
    await new Promise(res => setTimeout(res, 250));
    r = await page.evaluate(() => ({ last: window.__busca.last }));
    still = r.last === prev && r.last != null ? still + 250 : 0;
    prev = r.last;
    if (still >= 2000 || Date.now() > deadline) break;
  }
  r = await page.evaluate(() => window.__busca);
  const t0 = r.t0, end = (r.last ?? t0) + 2000;
  const typed = r.events.filter(e => e.start >= t0 - 1);
  const after = r.long.filter(l => l.start + l.duration >= t0 && l.start <= end);
  const out = {
    inp_ms: typed.length ? Math.round(Math.max(...typed.map(e => e.duration))) : null,
    resultado_ms: r.last == null ? null : Math.round(r.last - t0),
    tarea_larga_max_ms: Math.round(Math.max(0, ...after.map(l => l.duration))),
    tbt_ms: Math.round(after.reduce((s, l) => s + Math.max(0, l.duration - 50), 0)),
    recuento: r.count,
    tarjetas: await page.locator('.catalogue-grid > li:not([hidden])').count(),
  };
  if (DETAIL) out.largas = after.map(l => [Math.round(l.start - t0), Math.round(l.duration)]);
  await context.close();
  return out;
}

const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME || undefined, args: ['--disable-extensions'] });
const runs = [];
try {
  for (let i = 0; i < RUNS; i++) { const r = await once(browser); runs.push(r); console.log(JSON.stringify({ pasada: i + 1, ...r })); }
} finally { await browser.close(); }
const keys = ['inp_ms', 'resultado_ms', 'tarea_larga_max_ms', 'tbt_ms'];
console.log(JSON.stringify({ mediana: Object.fromEntries(keys.map(k => [k, median(runs.map(r => r[k]))])), js: JS || 'publicado', url: URL_, device: DEVICE, cpu: CPU, texto: TEXT, pasadas: RUNS }));
