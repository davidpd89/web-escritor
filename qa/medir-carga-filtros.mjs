// Carga del catálogo y uso de sus filtros, con red y CPU FIJAS (26/12/2026, encargo «que la web cargue mejor»).
// Una pasada = contexto nuevo (caché fría, sin service worker): carga, abrir el panel, abrir un grupo, tocar un filtro,
// escribir en el buscador y cambiar el orden, cada cosa medida en la propia página (frame en que se ve hecha).
// Para comparar dos versiones sobre el MISMO HTML publicado: node qa/proxy-publicada.mjs --dir ANTES --dir DESPUES
// (puertos 8791 y 8792, misma copia de la web) y una tanda por puerto.
// Uso: node qa/medir-carga-filtros.mjs --url http://127.0.0.1:8791/recomendaciones/ --etiqueta antes
//        [--perfil movil|ordenador] [--runs 1] [--json salida.jsonl] [--capturas DIR] [--resumen salida.jsonl]
//   movil      Pixel 7, CPU 4x, 4G lento (RTT 150 ms, 1,6 Mbit/s bajada, 750 kbit/s subida, perfil de Lighthouse)
//   ordenador  1366x900, CPU 1x, RTT 40 ms, 10 Mbit/s (perfil de ordenador de Lighthouse)
// --json añade una línea por pasada; --resumen FICHERO solo imprime la mediana por etiqueta y perfil.
// Métricas (ms): fcp, lcp, dcl; largas = tareas >50 ms hasta red en reposo tras load (máxima y suma); nodos del
// documento y de #catalogue-refine; html_kb (bytes por CDP); mercado_ini/fin = petición de reading-market.json.
// Interacciones (desde el toque hasta el frame con el resultado; «_larga» = la tarea más larga en ese tramo):
//   panel     móvil: el diálogo «Filtrar» abierto y pintado (ordenador: siempre visible, no aplica)
//   grupo     abrir «Tipo de libro» del panel hasta ver sus casillas
//   filtro    marcar la primera casilla de «Tipo de libro» hasta el recuento de resultados (filtro_res) y hasta los
//             recuentos del panel acabados (filtro)
//   buscar    de la última tecla de «tolkien» a la lista y el panel acabados
//   orden     elegir «Páginas · menor a mayor» hasta la lista reordenada y pintada
import { appendFileSync, mkdirSync, readFileSync } from 'node:fs';
import { cpus } from 'node:os';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const require = createRequire(pathToFileURL(process.cwd() + '/').href);
const { chromium, devices } = require('playwright');

const arg = (name, fallback) => { const i = process.argv.indexOf('--' + name); return i > 0 ? process.argv[i + 1] : fallback; };
const median = xs => { const s = xs.filter(x => x != null && Number.isFinite(x)).sort((a, b) => a - b); return s.length ? s[Math.floor((s.length - 1) / 2)] : null; };

const RESUMEN = arg('resumen', '');
if (RESUMEN) {
  const rows = readFileSync(RESUMEN, 'utf8').split('\n').filter(Boolean).map(l => JSON.parse(l));
  const keys = ['carga_pc', 'nodos', 'nodos_panel', 'html_kb', 'kb_carga', 'fcp', 'lcp', 'dcl', 'load', 'larga_max', 'largas_suma', 'largas_200', 'mercado_ini', 'mercado_fin', 'panel', 'grupo', 'grupo_larga', 'filtro_res', 'filtro', 'filtro_larga', 'buscar_res', 'buscar', 'buscar_larga', 'orden_res', 'orden', 'orden_larga'];
  const groups = new Map();
  for (const r of rows) { const k = r.perfil + " " + r.etiqueta; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(r); }
  for (const [k, rs] of groups) console.log(JSON.stringify({ serie: k, pasadas: rs.length, ...Object.fromEntries(keys.map(x => [x, median(rs.map(r => r[x]))])) }));
  process.exit(0);
}

const URL_ = arg('url', 'http://127.0.0.1:8791/recomendaciones/');
const ETIQUETA = arg('etiqueta', 'sin-etiqueta');
const PERFIL = arg('perfil', 'movil');
const RUNS = Number(arg('runs', '1'));
const OUT = arg('json', '');
const CAPTURAS = arg('capturas', '');
if (CAPTURAS) mkdirSync(CAPTURAS, { recursive: true });
const PERFILES = {
  movil: { device: devices['Pixel 7'], cpu: 4, red: { latency: 150, downloadThroughput: 1.6e6 / 8, uploadThroughput: 750e3 / 8 } },
  ordenador: { device: { viewport: { width: 1366, height: 900 }, deviceScaleFactor: 1, isMobile: false, hasTouch: false, userAgent: devices['Desktop Chrome'].userAgent }, cpu: 1, red: { latency: 40, downloadThroughput: 10e6 / 8, uploadThroughput: 10e6 / 8 } },
};
const P = PERFILES[PERFIL];
if (!P) throw new Error('--perfil movil | ordenador');

// Espera en la página al primer frame en que `cond` (texto de una función sin argumentos) se cumple; devuelve ms desde t0.
const waitFrame = (page, t0, cond, timeout = 60000) => page.evaluate(([t0, src, timeout]) => new Promise(done => {
  const ok = new Function('return (' + src + ')()');
  const end = performance.now() + timeout;
  const tick = () => { if (ok()) done(performance.now() - t0); else if (performance.now() > end) done(null); else requestAnimationFrame(tick); };
  tick();
}), [t0, cond.toString(), timeout]);
const now = page => page.evaluate(() => performance.now());
const settled = () => { const r = document.querySelector('[data-reading-catalogue]'); return r && !r.dataset.facetsPending && !r.dataset.cataloguePainting && !r.classList.contains('catalogue-is-loading') && !/Preparando/.test(r.querySelector('[data-catalogue-count]')?.textContent || ''); };
const idle = async page => { await page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => null); await waitFrame(page, 0, settled, 60000); await page.waitForTimeout(300); };
const longest = (page, from, to) => page.evaluate(([a, b]) => Math.round(Math.max(0, ...window.__m.long.filter(l => l.start + l.duration > a && l.start < b).map(l => l.duration))), [from, to]);

// PERFIL_CPU=1: perfil de CPU de cada interacción (CDP Profiler) y las funciones con más tiempo propio (nombre:línea).
const perfiles = [];
async function profStart(cdp) { if (!process.env.PERFIL_CPU) return; await cdp.send('Profiler.enable'); await cdp.send('Profiler.setSamplingInterval', { interval: 200 }); await cdp.send('Profiler.start'); }
async function profStop(cdp, name) {
  if (!process.env.PERFIL_CPU) return;
  const { profile } = await cdp.send('Profiler.stop');
  const dt = new Map(), self = new Map(), byId = new Map(profile.nodes.map(n => [n.id, n]));
  for (let i = 0; i < profile.samples.length; i++) dt.set(profile.samples[i], (dt.get(profile.samples[i]) || 0) + (profile.timeDeltas[i] || 0));
  for (const [id, us] of dt) { const f = byId.get(id).callFrame, k = (f.functionName || '(anon)') + ':' + (f.lineNumber + 1) + ' ' + f.url.replace(/^.*\//, '').slice(0, 24); self.set(k, (self.get(k) || 0) + us); }
  perfiles.push([name, [...self].sort((a, b) => b[1] - a[1]).slice(0, 14).map(([k, us]) => k + ' ' + Math.round(us / 1000))]);
}

// TIEMPOS=1 con una copia instrumentada del JS (window.__t: ms acumulados, veces, máximo por función), por tramo.
async function tiempos(page, name) {
  if (!process.env.TIEMPOS) return;
  const t = await page.evaluate(() => { const t = window.__t || {}; window.__t = {}; return t; });
  perfiles.push([name, Object.entries(t).sort((a, b) => b[1][0] - a[1][0]).map(([k, [sum, n, max]]) => `${k} ${Math.round(sum)}/${n}/max ${Math.round(max)}`)]);
}

async function tap(page, cdp, locator) {
  const box = await locator.boundingBox();
  const x = box.x + box.width / 2, y = box.y + box.height / 2;
  if (P.device.hasTouch) {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  } else await page.mouse.click(x, y);
}

async function snap(page, name) {
  if (!CAPTURAS) return;
  await page.evaluate(async () => {
    await Promise.all([...document.fonts].map(f => f.load().catch(() => null)));
    const vista = [...document.images].filter(i => !i.complete && i.getBoundingClientRect().top < innerHeight && i.getBoundingClientRect().bottom > 0);
    await Promise.race([Promise.all(vista.map(i => new Promise(ok => { i.addEventListener('load', ok); i.addEventListener('error', ok); }))), new Promise(ok => setTimeout(ok, 15000))]);
  });
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${CAPTURAS}/${PERFIL}-${ETIQUETA}-${name}.png`, animations: 'disabled', caret: 'hide' });
}

// Carga del PC (todas las CPU) durante `ms`: con otros trabajadores en la máquina, se apunta con cada pasada.
const pcLoad = async (ms = 1000) => {
  const t = () => cpus().reduce((a, c) => { const tot = Object.values(c.times).reduce((x, y) => x + y, 0); return [a[0] + tot - c.times.idle, a[1] + tot]; }, [0, 0]);
  const a = t(); await new Promise(r => setTimeout(r, ms)); const b = t();
  return Math.round(100 * (b[0] - a[0]) / (b[1] - a[1]));
};

async function once(browser, n) {
  const carga_pc = await pcLoad();
  const context = await browser.newContext({ ...P.device, serviceWorkers: 'block' });
  await context.addInitScript(() => {
    try { localStorage.setItem('nl-popup-ts', String(Date.now())); localStorage.setItem('dp-guia-web-v1', JSON.stringify({ todo: 'no' })); } catch { /* sin storage */ }
    const M = window.__m = { long: [], lcp: 0, fcp: null, loaf: [] };
    new PerformanceObserver(l => { for (const e of l.getEntries()) M.long.push({ start: e.startTime, duration: e.duration }); }).observe({ type: 'longtask', buffered: true });
    new PerformanceObserver(l => { for (const e of l.getEntries()) M.lcp = e.startTime; }).observe({ type: 'largest-contentful-paint', buffered: true });
    new PerformanceObserver(l => { for (const e of l.getEntries()) if (e.name === 'first-contentful-paint') M.fcp = e.startTime; }).observe({ type: 'paint', buffered: true });
    try { new PerformanceObserver(l => { for (const e of l.getEntries()) if (e.duration > 150) M.loaf.push([Math.round(e.startTime), Math.round(e.duration), 'render ' + Math.round(e.startTime + e.duration - (e.renderStart || e.startTime + e.duration)), e.scripts.filter(x => x.duration > 30).map(x => [x.invoker.slice(0, 40), x.sourceFunctionName, x.sourceCharPosition, Math.round(x.duration), 'forzado ' + Math.round(x.forcedStyleAndLayoutDuration)])]); }).observe({ type: 'long-animation-frame', buffered: true }); } catch { /* sin LoAF */ }
  });
  const page = await context.newPage();
  const errores = [];
  page.on('pageerror', e => errores.push(String(e).slice(0, 200)));
  const cdp = await context.newCDPSession(page);
  if (P.cpu > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: P.cpu });
  const reqs = new Map();
  cdp.on('Network.requestWillBeSent', e => reqs.set(e.requestId, { url: e.request.url, tipo: e.type, bytes: 0 }));
  cdp.on('Network.loadingFinished', e => { const q = reqs.get(e.requestId); if (q) q.bytes = e.encodedDataLength; });
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions', { offline: false, ...P.red });
  await page.goto(URL_, { waitUntil: 'load', timeout: 180000 });
  await page.waitForLoadState('networkidle', { timeout: 60000 }).catch(() => null);
  // La ventana de la carga llega hasta leer el mercado (antes se pedía al arrancar; ahora, tras load con el hilo libre):
  // su tarea cuenta en las dos versiones.
  await page.waitForFunction(() => performance.getEntriesByType('resource').some(e => /reading-market\.json/.test(e.name) && e.responseEnd > 0), null, { timeout: 30000 }).catch(() => null);
  await page.waitForTimeout(1500);
  const carga = await page.evaluate(() => {
    const M = window.__m, nav = performance.getEntriesByType('navigation')[0], end = performance.now();
    const market = performance.getEntriesByType('resource').find(e => /reading-market\.json/.test(e.name));
    return {
      fcp: M.fcp, lcp: M.lcp, dcl: nav.domContentLoadedEventEnd, load: nav.loadEventEnd,
      larga_max: Math.max(0, ...M.long.filter(l => l.start < end).map(l => l.duration)),
      largas_suma: M.long.reduce((s, l) => s + l.duration, 0), largas_200: M.long.filter(l => l.duration > 200).length,
      largas: M.long.map(l => [Math.round(l.start), Math.round(l.duration)]), loaf: M.loaf.slice(),
      nodos: document.getElementsByTagName('*').length, nodos_panel: document.querySelector('#catalogue-refine')?.getElementsByTagName('*').length ?? null,
      mercado_ini: market ? market.startTime : null, mercado_fin: market ? market.responseEnd : null,
    };
  });
  const sel = [...reqs.values()];
  const r = { etiqueta: ETIQUETA, perfil: PERFIL, pasada: n, carga_pc, ...carga,
    html_kb: Math.round((sel.find(q => q.tipo === 'Document')?.bytes || 0) / 1024), kb_carga: Math.round(sel.reduce((s, q) => s + q.bytes, 0) / 1024) };
  await snap(page, 'carga');
  await tiempos(page, 'carga');

  // Abrir el panel (móvil) y su grupo «Tipo de libro»: el primer toque hidrata el catálogo (baja el índice).
  const group = page.locator('#catalogue-refine [data-facet-group="tipo"]');
  if (PERFIL === 'movil') {
    const t0 = await now(page);
    await tap(page, cdp, page.locator('[data-catalogue-refine-toggle]'));
    r.panel = await waitFrame(page, t0, () => { const p = document.querySelector('#catalogue-refine'); return p?.open && p.getBoundingClientRect().height > 100; });
  }
  let t0 = await now(page);
  await profStart(cdp);
  await tap(page, cdp, group.locator('summary'));
  r.grupo = await waitFrame(page, t0, () => { const g = document.querySelector('#catalogue-refine [data-facet-group="tipo"]'); return g?.open && [...g.querySelectorAll('.catalogue-check')].some(l => l.getClientRects().length); });
  r.grupo_larga = await longest(page, t0, t0 + (r.grupo ?? 0) + 1);
  await idle(page);
  await profStop(cdp, 'grupo+hidratar');
  await tiempos(page, 'grupo+hidratar');
  await snap(page, 'panel');

  // Tocar un filtro: la primera casilla visible de «Tipo de libro».
  const before = await page.evaluate(() => document.querySelector('[data-catalogue-count]').textContent);
  const box = group.locator('.catalogue-check:not([hidden])').first();
  r.filtro_valor = await box.locator('input').getAttribute('value');
  t0 = await now(page);
  await profStart(cdp);
  await tap(page, cdp, box.locator('span').first());
  r.orden_res = null;
  r.filtro_res = await waitFrame(page, t0, new Function(`return document.querySelector('[data-catalogue-count]').textContent !== ${JSON.stringify(before)}`));
  r.filtro = await waitFrame(page, t0, settled);
  if (r.filtro == null) r.atasco = await page.evaluate(() => { const x = document.querySelector('[data-reading-catalogue]'); return JSON.stringify({ ...x.dataset, cls: x.className, n: x.querySelector('[data-catalogue-count]')?.textContent }).slice(0, 400); });
  r.filtro_larga = await longest(page, t0, t0 + (r.filtro ?? 0) + 1);
  await profStop(cdp, 'filtro');
  await tiempos(page, 'filtro');
  r.filtro_recuento = await page.evaluate(() => document.querySelector('[data-catalogue-count]').textContent.trim());
  r.filtro_panel = await page.evaluate(() => [...document.querySelectorAll('#catalogue-refine .catalogue-check:not([hidden]) small[data-facet-count]')].slice(0, 400).map(s => s.textContent).join(''));
  await idle(page);
  await snap(page, 'filtro');
  await tap(page, cdp, box.locator('span').first());
  await idle(page);
  if (PERFIL === 'movil') { await page.keyboard.press('Escape'); await page.waitForTimeout(400); }

  // Buscar: «tolkien» tecleado (100 ms entre letras: la ráfaga espera a que se deje de escribir).
  const search = page.locator('input[data-filter="q"]').first();
  await search.click();
  await tiempos(page, 'quitar filtro');
  const before2 = await page.evaluate(() => document.querySelector('[data-catalogue-count]').textContent);
  await profStart(cdp);
  await search.pressSequentially('tolkien', { delay: 100 });
  t0 = await now(page);
  r.buscar_res = await waitFrame(page, t0, new Function(`return document.querySelector('[data-catalogue-count]').textContent !== ${JSON.stringify(before2)}`));
  r.buscar = await waitFrame(page, t0, new Function(`return document.querySelector('[data-catalogue-count]').textContent !== ${JSON.stringify(before2)} && (${settled.toString()})()`));
  r.buscar_larga = await longest(page, t0 - 800, t0 + (r.buscar ?? 0) + 1);
  await profStop(cdp, 'buscar');
  await tiempos(page, 'buscar');
  r.buscar_recuento = await page.evaluate(() => document.querySelector('[data-catalogue-count]').textContent.trim());
  await search.fill('');
  await idle(page);

  // Orden: «Páginas · menor a mayor» (en el móvil, desde la hoja «Ordenar»).
  const first = () => document.querySelector('.catalogue-grid > *')?.dataset.bookId || document.querySelector('.catalogue-grid > *')?.textContent.slice(0, 40);
  const before3 = await page.evaluate(first);
  let select = page.locator('[data-filter="orden"]').first();
  if (PERFIL === 'movil') { await tap(page, cdp, page.locator('[data-catalogue-mobile-sort]')); select = page.locator('.catalogue-sort-sheet select'); }
  t0 = await now(page);
  await profStart(cdp);
  await select.selectOption('paginas_asc');
  r.orden_res = await waitFrame(page, t0, new Function(`const f = (${first.toString()})(); return f && f !== ${JSON.stringify(before3)}`));
  r.orden = await waitFrame(page, t0, new Function(`const f = (${first.toString()})(); return f && f !== ${JSON.stringify(before3)} && (${settled.toString()})()`));
  r.orden_larga = await longest(page, t0, t0 + (r.orden ?? 0) + 1);
  await profStop(cdp, 'orden');
  await tiempos(page, 'orden');
  r.errores = errores;
  for (const k of Object.keys(r)) if (typeof r[k] === 'number') r[k] = Math.round(r[k]);
  await context.close();
  return r;
}

const browser = await chromium.launch({ headless: true, args: ['--disable-extensions', '--disable-quic'] });
try {
  for (let i = 1; i <= RUNS; i++) {
    const r = await once(browser, i);
    const { largas, loaf, filtro_panel, ...corto } = r;
    console.log(JSON.stringify({ ...corto, largas: largas.filter(l => l[1] > 100), filtro_panel_len: filtro_panel.length }));
    if (process.env.DETALLE) console.log(JSON.stringify(loaf));
    for (const p of perfiles.splice(0)) console.log(JSON.stringify(p));
    if (OUT) appendFileSync(OUT, JSON.stringify(r) + '\n');
  }
} finally { await browser.close(); }
