// Pestañas del catálogo al primer toque en móvil, con red y CPU de móvil FIJAS (26/12/2026).
// El recorrido móvil (qa/recorrido-bugs-movil.mjs) mide sin limitar nada en un PC que puede ir cargado: no separa
// lo que es de la web de lo que es de la máquina. Esto repite cada pestaña N veces en contexto nuevo (caché fría,
// como el recorrido) y desglosa red, lectura del JSON, JS y pintado.
// Con DETALLE=1 añade la línea de tiempo (tareas largas, red y marcas de pintado y facetas).
// Uso: node qa/medir-pestanas-movil.mjs [--url URL] [--js assets/reading-catalogue.js] [--runs 5] [--device "Pixel 7"]
//        [--cpu 4] [--red 4g-lento|4g|sin] [--tabs proximos,novedades,todos] [--wait 800] [--json salida.json]
//        [--capturas DIR]
// Red (CDP Network.emulateNetworkConditions, valores fijos):
//   4g-lento  RTT 150 ms, bajada 1,6 Mbit/s, subida 750 kbit/s (perfil móvil de Lighthouse)
//   4g        RTT 60 ms, bajada 9 Mbit/s, subida 1,5 Mbit/s
//   sin       sin límite
// Acción, como el recorrido: «todos» toca el conmutador (toque CDP); «proximos» y «novedades», enlace profundo (hash).
// Métricas (ms desde la acción):
//   activa_ms   frame en que la vista pedida está aplicada y pintada (sin aviso de carga ni tarjetas a medias)
//   lista_ms    además el panel tiene sus recuentos (lo que espera el recorrido, LISTO)
//   red_ms      fin de la última respuesta CRÍTICA: índice del catálogo (entero, o su vista si está partido; el resto va
//               detrás de las tarjetas y no cuenta) y HTML de /pagina/N/ de las tarjetas a pintar
//   json_ms     análisis del índice: response.json() desde que llegó el último byte (sin la espera de red)
//   js_ms       suma de tareas largas (>50 ms) entre la acción y activa_ms
//   tras_red_ms activa_ms - red_ms: lo que tarda en verse una vez llegó todo lo necesario (JS, espera y pintado)
//   kb          bytes (CDP) de las respuestas críticas; kb_total, todo lo pedido tras la acción (p. ej. indice-textos)
//   paginas     peticiones de HTML de /pagina/N/ para el contenido de las tarjetas
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { pathToFileURL } from 'node:url';
import { RAIZ, rutaSalidaSegura } from './lib/salida-qa.mjs';

const require = createRequire(pathToFileURL(process.cwd() + '/').href);
const { chromium, devices } = require('playwright');

const arg = (name, fallback) => { const i = process.argv.indexOf('--' + name); return i > 0 ? process.argv[i + 1] : fallback; };
const URL_ = arg('url', 'https://davidportodiaz.com/recomendaciones/');
const JS = arg('js', '');
const RUNS = Number(arg('runs', '5'));
const DEVICE = arg('device', 'Pixel 7');
const CPU = Number(arg('cpu', '4'));
const RED = arg('red', '4g-lento');
const TABS = arg('tabs', 'proximos,novedades,todos').split(',');
const WAIT = Number(arg('wait', '800'));
const salida = ruta => ruta && rutaSalidaSegura(ruta, RAIZ, [tmpdir()]); // dentro del repo o de la carpeta temporal
const OUT = salida(arg('json', ''));
// --capturas DIR: al acabar cada pasada, ya asentada (panel, red en reposo, portadas y fuentes), captura del móvil en
// DIR/<pestaña>-<pasada>.png: con el mismo HTML, antes y después del cambio deben salir idénticas.
const CAPTURAS = salida(arg('capturas', ''));
if (CAPTURAS) mkdirSync(CAPTURAS, { recursive: true });
const REDES = {
  '4g-lento': { latency: 150, downloadThroughput: 1.6e6 / 8, uploadThroughput: 750e3 / 8 },
  '4g': { latency: 60, downloadThroughput: 9e6 / 8, uploadThroughput: 1.5e6 / 8 },
  sin: null,
};
if (!Object.hasOwn(REDES, RED)) throw new Error('--red 4g-lento | 4g | sin');
const code = JS ? readFileSync(JS, 'utf8') : null;
const pct = (xs, q) => { const s = xs.filter(x => x != null).sort((a, b) => a - b); return s.length ? s[Math.min(s.length - 1, Math.floor(q * (s.length - 1) + 0.5))] : null; };
const median = xs => pct(xs, 0.5);

async function once(browser, tab) {
  // Sin service worker: sus fetch salen de otro destino y ni la red limitada ni los bytes de CDP los ven (26/12: el
  // índice de 495 KB «llegaba» en 66 ms con 1,6 Mbit/s). El SW solo los pasa a la red, así que no cambia lo medido.
  const context = await browser.newContext({ ...devices[DEVICE], serviceWorkers: 'block' });
  if (code) await context.route(/\/assets\/reading-catalogue\.js(\?.*)?$/, route => route.fulfill({ status: 200, contentType: 'application/javascript; charset=utf-8', body: code }));
  await context.addInitScript(([want, capturas]) => {
    try { localStorage.setItem('nl-popup-ts', String(Date.now())); } catch { /* sin storage */ }
    // Con capturas, sin la guía de la web: su aviso y su botón salen por temporizador y no son del catálogo.
    if (capturas) try { localStorage.setItem('dp-guia-web-v1', JSON.stringify({ todo: 'no' })); } catch { /* sin storage */ }
    const T = window.__pest = { t0: null, active: null, listo: null, long: [], json: [] };
    new PerformanceObserver(list => { for (const e of list.getEntries()) T.long.push({ start: e.startTime, duration: e.duration }); }).observe({ type: 'longtask', buffered: true });
    const json = Response.prototype.json;
    Response.prototype.json = function () {
      const s = performance.now(), url = this.url;
      return json.call(this).then(v => { if (/indice-/.test(url)) T.json.push({ url: url.replace(/^.*\//, '').replace(/\?.*/, ''), start: s, end: performance.now() }); return v; });
    };
    const view = r => r.querySelector('[data-filter=estado]')?.value || (r.querySelector('input[data-filter=q]')?.value.trim() ? 'todos' : 'publicados');
    T.marks = []; T.loaf = [];
    try { new PerformanceObserver(list => { for (const e of list.getEntries()) T.loaf.push({ start: e.startTime, duration: e.duration, scripts: e.scripts.map(x => [x.invoker.slice(0, 50), x.sourceFunctionName || '', x.sourceCharPosition, Math.round(x.duration)]) }); }).observe({ type: 'long-animation-frame', buffered: true }); } catch { /* sin LoAF */ }
    addEventListener('DOMContentLoaded', () => {
      const r = document.querySelector('[data-reading-catalogue]');
      if (r) new MutationObserver(ms => { for (const m of ms) T.marks.push([performance.now(), m.attributeName, r.getAttribute(m.attributeName) == null ? 'fuera' : 'puesto']); }).observe(r, { attributes: true, attributeFilter: ['data-catalogue-painting', 'data-facets-pending', 'class'] });
    });
    T.check = now => {
      const r = document.querySelector('[data-reading-catalogue]');
      const ok = r && view(r) === want && !r.classList.contains('catalogue-is-loading') && !r.dataset.cataloguePainting && !/Preparando/.test(r.querySelector('[data-catalogue-count]')?.textContent || '');
      if (ok && T.active == null) T.active = now;
      if (ok && T.listo == null && !r.dataset.facetsPending) T.listo = now;
      if (T.listo == null) requestAnimationFrame(T.check);
    };
  }, [tab, Boolean(CAPTURAS)]);
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  if (CPU > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: CPU });
  // Bytes por CDP (Resource Timing da transferSize 0 en esta web): peticiones tras la acción, por id.
  const reqs = new Map(); let accion = false;
  cdp.on('Network.requestWillBeSent', e => { if (accion) reqs.set(e.requestId, { url: e.request.url, bytes: 0 }); });
  cdp.on('Network.loadingFinished', e => { const q = reqs.get(e.requestId); if (q) q.bytes = e.encodedDataLength; });
  await cdp.send('Network.enable');
  if (REDES[RED]) await cdp.send('Network.emulateNetworkConditions', { offline: false, ...REDES[RED] });
  const tCarga = Date.now();
  await page.goto(URL_, { waitUntil: 'load', timeout: 180000 });
  const carga_ms = Date.now() - tCarga;
  await page.waitForTimeout(WAIT); // primer toque real, como el recorrido: sin esperar a la hidratación
  accion = true;
  if (tab === 'todos') {
    const box = await page.locator('[data-catalogue-toggle]').boundingBox();
    await page.evaluate(() => { window.__pest.t0 = performance.now(); requestAnimationFrame(window.__pest.check); });
    const x = box.x + box.width / 2, y = box.y + box.height / 2;
    if (devices[DEVICE].hasTouch) {
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    } else await page.mouse.click(x, y); // ordenador (--device "Desktop Chrome"): sin pantalla táctil
  } else {
    await page.evaluate(v => { window.__pest.t0 = performance.now(); requestAnimationFrame(window.__pest.check); location.hash = 'estado=' + v; }, tab);
  }
  const deadline = Date.now() + 120000;
  while (Date.now() < deadline && !(await page.evaluate(() => window.__pest.listo != null))) await new Promise(res => setTimeout(res, 250));
  let captura = null;
  if (CAPTURAS) {
    await page.waitForLoadState('networkidle', { timeout: 20000 }).catch(() => null);
    // Solo las imágenes a la vista: las diferidas (loading=lazy) de más abajo no se cargan nunca y la espera no acabaría.
    await page.evaluate(async () => {
      // Todas las fuentes declaradas, no solo las ya pedidas: la del menú de secciones llegaba a veces tarde y «Concursos»
      // pasaba a otra línea en una de las dos capturas (26/12).
      await Promise.all([...document.fonts].map(f => f.load().catch(() => null)));
      await document.fonts.ready;
      const vista = [...document.images].filter(i => !i.complete && i.getBoundingClientRect().top < innerHeight && i.getBoundingClientRect().bottom > 0);
      await Promise.race([Promise.all(vista.map(i => new Promise(ok => { i.addEventListener('load', ok); i.addEventListener('error', ok); }))), new Promise(ok => setTimeout(ok, 15000))]);
    });
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(500);
    captura = `${CAPTURAS}/${tab}-${runs.filter(x => x.tab === tab).length + 1}.png`;
    await page.screenshot({ path: captura, animations: 'disabled', caret: 'hide' });
  }
  const r = await page.evaluate(() => {
    const T = window.__pest, end = T.active ?? Infinity;
    const res = performance.getEntriesByType('resource').filter(e => e.startTime >= T.t0 - 1 && e.startTime <= end);
    const html = res.filter(e => /\/recomendaciones\/pagina\/\d+\//.test(e.name));
    return {
      t0: T.t0, active: T.active, listo: T.listo,
      redFin: Math.max(...res.filter(e => /indice-catalogo(?:-vista)?\.json|\/recomendaciones\/pagina\/\d+\//.test(e.name)).map(e => e.responseEnd)),
      kb: Math.round(res.reduce((s, e) => s + (e.transferSize || 0), 0) / 1024),
      peticiones: res.length, paginas: html.length, paginas_kb: Math.round(html.reduce((s, e) => s + (e.transferSize || 0), 0) / 1024),
      indice: res.filter(e => /indice-/.test(e.name)).map(e => `${e.name.replace(/^.*\//, '').replace(/\?.*/, '')} ${Math.round(e.transferSize / 1024)} KB ${Math.round(e.startTime - T.t0)}-${Math.round(e.responseEnd - T.t0)}`),
      json: T.json.filter(j => j.start >= T.t0 - 1 && j.start <= end && /indice-catalogo(?:-vista)?\.json/.test(j.url)).reduce((s, j) => {
        const idx = res.find(e => /indice-catalogo(?:-vista)?\.json/.test(e.name));
        return s + (j.end - Math.max(j.start, idx ? idx.responseEnd : j.start));
      }, 0),
      js: T.long.filter(l => l.start + l.duration >= T.t0 && l.start <= end).reduce((s, l) => s + l.duration, 0),
      largaMax: Math.max(0, ...T.long.filter(l => l.start + l.duration >= T.t0 && l.start <= end).map(l => l.duration)),
      detalle: {
        largas: T.long.filter(l => l.start + l.duration >= T.t0 && l.start <= (T.listo ?? Infinity)).map(l => [Math.round(l.start - T.t0), Math.round(l.duration)]),
        red: performance.getEntriesByType('resource').filter(e => e.responseEnd >= T.t0).map(e => [e.name.replace(location.origin, '').slice(0, 50), Math.round(e.startTime - T.t0), Math.round(e.responseEnd - T.t0)]),
        loaf: T.loaf.filter(l => l.start + l.duration >= T.t0 && l.start <= (T.listo ?? Infinity) && l.duration > 100).map(l => [Math.round(l.start - T.t0), Math.round(l.duration), l.scripts.filter(x => x[3] >= 30)]),
        marcas: T.marks.filter(m => m[0] >= T.t0).map(m => [Math.round(m[0] - T.t0), m[1], m[2]]),
      },
      recuento: document.querySelector('[data-catalogue-count]')?.textContent.trim().slice(0, 60),
      tarjetas: [...document.querySelectorAll('[data-catalogue-book]')].filter(c => !c.hidden && c.getClientRects().length).length,
    };
  });
  const sel = [...reqs.values()].filter(q => !/goatcounter|data:/.test(q.url));
  const pag = sel.filter(q => /\/recomendaciones\/pagina\/\d+\//.test(q.url));
  r.kb_total = Math.round(sel.reduce((s, q) => s + q.bytes, 0) / 1024); r.peticiones = sel.length;
  r.kb = Math.round(sel.filter(q => /indice-catalogo(?:-vista)?\.json|\/recomendaciones\/pagina\/\d+\//.test(q.url)).reduce((s, q) => s + q.bytes, 0) / 1024);
  r.paginas = pag.length; r.paginas_kb = Math.round(pag.reduce((s, q) => s + q.bytes, 0) / 1024);
  r.indice = sel.filter(q => /indice-/.test(q.url)).map(q => `${q.url.replace(/^.*\//, '').replace(/\?.*/, '')} ${Math.round(q.bytes / 1024)} KB`).concat(r.indice.map(t => t.replace(/ 0 KB/, '')));
  await context.close();
  const rel = v => v == null ? null : Math.round(v - r.t0);
  return {
    tab, carga_ms, activa_ms: rel(r.active), lista_ms: rel(r.listo), red_ms: rel(r.redFin), tras_red_ms: r.active == null ? null : Math.round(r.active - r.redFin), json_ms: Math.round(r.json), js_ms: Math.round(r.js),
    tarea_larga_max_ms: Math.round(r.largaMax), kb: r.kb, kb_total: r.kb_total, peticiones: r.peticiones, paginas: r.paginas, paginas_kb: r.paginas_kb,
    indice: r.indice, captura, recuento: r.recuento, tarjetas: r.tarjetas, ...(process.env.DETALLE ? { detalle: r.detalle } : {}),
  };
}

const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME || undefined, args: ['--disable-extensions', '--disable-quic'] }); // sin QUIC: la limitación de red de CDP y los bytes de CDP fallan con h3
const runs = [];
try {
  for (let i = 0; i < RUNS; i++) for (const tab of TABS) { const r = await once(browser, tab); runs.push(r); console.log(JSON.stringify({ pasada: i + 1, ...r })); }
} finally { await browser.close(); }
const keys = ['activa_ms', 'lista_ms', 'red_ms', 'tras_red_ms', 'json_ms', 'js_ms', 'tarea_larga_max_ms', 'kb', 'peticiones', 'paginas'];
const resumen = TABS.map(tab => {
  const rs = runs.filter(r => r.tab === tab);
  return { tab, ...Object.fromEntries(keys.flatMap(k => [[k + '_med', median(rs.map(r => r[k]))], [k + '_max', Math.max(...rs.map(r => r[k] ?? Infinity))]])) };
});
for (const s of resumen) console.log(JSON.stringify({ resumen: s.tab, ...s }));
console.log(JSON.stringify({ js: JS || 'publicado', url: URL_, device: DEVICE, cpu: CPU, red: RED, red_valores: REDES[RED], pasadas: RUNS }));
if (OUT) writeFileSync(OUT, JSON.stringify({ condiciones: { js: JS || 'publicado', url: URL_, device: DEVICE, cpu: CPU, red: RED, red_valores: REDES[RED], wait: WAIT, pasadas: RUNS }, resumen, runs }, null, 1));
