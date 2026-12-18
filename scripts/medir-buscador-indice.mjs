// Medición del buscador del catálogo en móvil con 4G emulada: carga en frío (sin interacción) y primera búsqueda.
// Uso: node scripts/medir-buscador-indice.mjs [urlBase] [pasadas] [reading-catalogue.js]   (mediana de las pasadas; Playwright de node_modules)
// Con el tercer argumento se sirve ese JS en lugar del de la web (A/B de versiones con los mismos datos); saca también cada pasada.
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');

const base = (process.argv[2] || 'https://davidportodiaz.com').replace(/\/$/, '');
const pasadas = Number(process.argv[3] || 3);
const jsLocal = process.argv[4] ? (await import('node:fs')).readFileSync(process.argv[4], 'utf8') : null;
// Cloudflare da 403 al agente por defecto: se usa el de un Chrome móvil real.
const UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36';
const mediana = (xs) => { const s = [...xs].sort((a, b) => a - b); return s[Math.floor(s.length / 2)]; };

async function pasada(browser) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, userAgent: UA, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 170, downloadThroughput: (9 * 1024 * 1024) / 8, uploadThroughput: (9 * 1024 * 1024) / 8 });
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  let bytes = 0, indiceBytes = 0, indiceDesde = null;
  const urls = new Map();
  cdp.on('Network.requestWillBeSent', (e) => urls.set(e.requestId, e.request.url));
  cdp.on('Network.loadingFinished', (e) => { bytes += e.encodedDataLength; if (/indice-catalogo/.test(urls.get(e.requestId) || '')) indiceBytes += e.encodedDataLength; });
  if (jsLocal) await page.route('**/assets/reading-catalogue.js*', (route) => route.fulfill({ status: 200, contentType: 'application/javascript', body: jsLocal }));
  await page.addInitScript(() => {
    window.__lt = []; window.__lcp = 0; window.__json = 0;
    new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__lt.push([e.startTime, e.duration]); }).observe({ type: 'longtask', buffered: true });
    new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__lcp = e.startTime; }).observe({ type: 'largest-contentful-paint', buffered: true });
    const parse = Response.prototype.json;
    Response.prototype.json = async function () { const t = performance.now(); const r = await parse.call(this); if (/indice-catalogo/.test(this.url)) window.__json += performance.now() - t; return r; };
  });
  const tbt = (lt, desde, hasta) => Math.round(lt.filter(([s]) => s >= desde && s < hasta).reduce((a, [, d]) => a + Math.max(0, d - 50), 0));
  const r = {};
  const t0 = Date.now();
  await page.goto(base + '/recomendaciones/', { waitUntil: 'load', timeout: 120000 });
  await page.waitForTimeout(6000);
  const frio = await page.evaluate(() => ({ lt: window.__lt, lcp: window.__lcp, now: performance.now() }));
  r.carga_ms = Date.now() - t0;
  r.lcp_ms = Math.round(frio.lcp);
  r.tbt_frio_ms = tbt(frio.lt, 0, frio.now);
  r.kb_frio = Math.round(bytes / 1024);
  r.indice_pedido_en_frio = indiceBytes > 0;
  const kb0 = bytes, ini = Date.now();
  await page.waitForFunction(() => !document.querySelector('#catalogue-search-form fieldset[disabled]'), null, { timeout: 60000 });
  const antes = await page.textContent('[data-catalogue-count]');
  const marca = await page.evaluate(() => performance.now());
  await page.fill('[data-filter="q"]', 'quijote');
  await page.waitForFunction((a) => { const t = document.querySelector('[data-catalogue-count]').textContent.trim(); return /^[\d.]+ libros?$/.test(t) && t !== a.trim(); }, antes, { timeout: 90000 });
  r.buscar_ms = Date.now() - ini;
  r.resultado = (await page.textContent('[data-catalogue-count]')).trim();
  const fin = await page.evaluate(() => ({ lt: window.__lt, now: performance.now(), json: window.__json }));
  r.tbt_busqueda_ms = tbt(fin.lt, marca, fin.now);
  r.parse_json_ms = Math.round(fin.json);
  r.kb_busqueda = Math.round((bytes - kb0) / 1024);
  r.kb_indice = Math.round(indiceBytes / 1024);
  await ctx.close();
  return r;
}

const browser = await chromium.launch({ headless: true });
try {
  const runs = [];
  for (let i = 0; i < pasadas; i++) runs.push(await pasada(browser));
  const resumen = { base, pasadas, mediana: {} };
  for (const k of Object.keys(runs[0])) if (typeof runs[0][k] === 'number') resumen.mediana[k] = mediana(runs.map((x) => x[k]));
  resumen.pasadas_tbt_busqueda = runs.map((x) => x.tbt_busqueda_ms); resumen.resultado = runs.map((x) => x.resultado); resumen.indice_en_frio = runs.map((x) => x.indice_pedido_en_frio);
  console.log(JSON.stringify(resumen));
} finally { await browser.close(); }
