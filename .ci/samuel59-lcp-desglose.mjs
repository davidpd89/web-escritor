// Desglose del LCP en vivo (TTFB, retraso de carga, duración de carga, retraso de render).
// Uso: node .ci/samuel59-lcp-desglose.mjs [variante,...] [ruta ...]
//  variantes: base | preconnect | preload | ambas  (se inyectan en el <head> interceptando el HTML)
// Red 4G emulada (9 Mbps / 170 ms), CPU x4, UA de Chrome móvil real. 3 pasadas, mediana.
import { chromium } from 'file:///C:/GIT/web-escritor/node_modules/playwright/index.mjs';
const variantes = (process.argv[2] || 'base,preconnect').split(',');
const rutas = process.argv.slice(3).length ? process.argv.slice(3) : [
  '/', '/recomendaciones/',
  '/recomendaciones/libros/pintamos-9791388372087/',
  '/recomendaciones/libros/adivinanza-9788409964246/',
  '/recomendaciones/libros/amanecer-en-bilbao-9791387806583/',
  '/recomendaciones/libros/andrea-memorias-con-nombre-de-mujer-9791388580529/',
];
const UA = 'Mozilla/5.0 (Linux; Android 11; moto g power) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36';
const HOST = 'https://davidpd89.github.io';
const med = a => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; };

async function pasada(browser, ruta, variante) {
  const c = await browser.newContext({ viewport: { width: 412, height: 823 }, deviceScaleFactor: 2, isMobile: true, userAgent: UA });
  try {
    const p = await c.newPage();
    if (variante !== 'base') {
      await p.route('https://davidportodiaz.com' + ruta, async route => {
        const r = await route.fetch();
        let html = await r.text();
        let ins = '';
        if (variante === 'preconnect' || variante === 'ambas') ins += `<link rel="preconnect" href="${HOST}">`;
        if (variante === 'preload' || variante === 'ambas') {
          const m = html.match(/<img[^>]*class="catalogue-book-cover"[^>]*src="([^"]+)"[^>]*srcset="([^"]+)"[^>]*sizes="([^"]+)"/);
          if (m) ins += `<link rel="preload" as="image" href="${m[1]}" imagesrcset="${m[2]}" imagesizes="${m[3]}" fetchpriority="high">`;
        }
        html = html.replace(/<head[^>]*>/i, s => s + ins);
        await route.fulfill({ response: r, body: html });
      });
    }
    const cdp = await c.newCDPSession(p);
    await cdp.send('Network.enable');
    await cdp.send('Network.setCacheDisabled', { cacheDisabled: true });
    await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 170, downloadThroughput: 9 * 1024 * 1024 / 8, uploadThroughput: 1.5 * 1024 * 1024 / 8 });
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
    await p.addInitScript(() => {
      window.__l = [];
      new PerformanceObserver(l => { for (const e of l.getEntries()) window.__l.push({ t: e.startTime, url: e.url, tag: e.element && e.element.tagName }); }).observe({ type: 'largest-contentful-paint', buffered: true });
    });
    await p.goto('https://davidportodiaz.com' + ruta, { waitUntil: 'load' });
    await p.waitForTimeout(4000);
    return await p.evaluate(() => {
      const l = window.__l[window.__l.length - 1];
      const nav = performance.getEntriesByType('navigation')[0];
      if (!l) return null;
      const r = l.url ? performance.getEntriesByName(l.url)[0] : null;
      const ttfb = nav.responseStart;
      if (!r) return { lcp: l.t, ttfb, tag: l.tag, ext: false };
      return { lcp: l.t, ttfb, tag: l.tag, ext: !l.url.includes('davidportodiaz'),
        carga_retraso: Math.max(0, r.startTime - ttfb), carga_dur: r.responseEnd - r.startTime,
        render_retraso: Math.max(0, l.t - r.responseEnd), conexion: r.connectEnd - r.domainLookupStart, redirect: r.redirectEnd - r.redirectStart };
    });
  } finally { await c.close(); }
}

const browser = await chromium.launch({ args: ['--disable-extensions'] });
try {
  const out = [];
  for (const v of variantes) for (const ruta of rutas) {
    const rs = [];
    for (let i = 0; i < 3; i++) { const r = await pasada(browser, ruta, v); if (r) rs.push(r); }
    const m = k => rs.length ? Math.round(med(rs.map(r => r[k] ?? 0))) : null;
    const f = { variante: v, ruta, n: rs.length, ext: rs.some(r => r.ext), tag: rs[0]?.tag, lcp: m('lcp'), ttfb: m('ttfb'), carga_retraso: m('carga_retraso'), carga_dur: m('carga_dur'), render_retraso: m('render_retraso'), conexion: m('conexion'), redirect: m('redirect') };
    out.push(f); console.log(JSON.stringify(f));
  }
} finally { await browser.close(); }
