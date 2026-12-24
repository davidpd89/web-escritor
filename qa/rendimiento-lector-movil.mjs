import { chromium } from 'playwright';
import fs from 'node:fs/promises';

// Recorrido de rendimiento como lector movil (390x844, CPU x4, 4G simulada por CDP).
// 5 paginas de cada tipo (portada, catalogo, ficha, autor, editorial, genero, articulo, herramienta).
// Por pagina: LCP, CLS, long tasks, peso, peticiones, 4xx/5xx, errores de consola, imagenes mucho mayores que su
// caja, imagenes sin width/height, recursos que bloquean el render, cabeceras de cache de los assets con ?v=.
// No falla nunca: escribe un JSON y un resumen. Uso: PERF_BASE=https://davidportodiaz.com node qa/rendimiento-lector-movil.mjs
const BASE = (process.env.PERF_BASE || 'https://davidportodiaz.com').replace(/\/$/, '');
const OUT = process.env.PERF_OUT || 'artifacts/rendimiento-lector';
const PER_TYPE = Number.parseInt(process.env.PERF_PER_TYPE || '5', 10);
const ONLY = (process.env.PERF_ONLY || '').split(',').filter(Boolean);

async function sitemapLocs(name) {
  const res = await fetch(`${BASE}/${name}`);
  const xml = await res.text();
  return [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => new URL(m[1]).pathname);
}
function pick(list, n) {
  if (list.length <= n) return list;
  const step = Math.floor(list.length / n);
  return Array.from({ length: n }, (_, i) => list[i * step + 1 < list.length ? i * step + 1 : i * step]);
}

const pages = await sitemapLocs('sitemap-paginas.xml');
const libros = await sitemapLocs('sitemap-libros-m.xml');
const autores = (await sitemapLocs('sitemap-autores.xml')).filter((p) => /autores\/[^/]+\/$/.test(p) && p !== '/recomendaciones/autores/');
const editoriales = (await sitemapLocs('sitemap-editoriales.xml')).filter((p) => /editoriales\/[^/]+\/$/.test(p));
const types = {
  portada: ['/'],
  catalogo: ['/recomendaciones/', '/recomendaciones/categorias/', '/recomendaciones/novedades-de-la-semana/', '/recomendaciones/autores/', '/recomendaciones/editoriales/'],
  ficha: pick(libros, PER_TYPE),
  autor: pick(autores, PER_TYPE),
  editorial: pick(editoriales, PER_TYPE),
  categoria: pick(pages.filter((p) => /^\/recomendaciones\/categorias\/.+\/$/.test(p)), PER_TYPE),
  articulo: pick(pages.filter((p) => /^\/cuaderno\/[^/]+\/$/.test(p) && !p.includes('/temas/')), PER_TYPE),
  herramienta: pick(pages.filter((p) => /^\/herramientas\/[^/]+\/$/.test(p)), PER_TYPE),
};

const INIT = () => {
  window.__perf = { lcp: 0, lcpEl: '', cls: 0, shifts: [], longTasks: 0, tbt: 0 };
  new PerformanceObserver((l) => {
    for (const e of l.getEntries()) {
      window.__perf.lcp = e.startTime;
      window.__perf.lcpEl = e.element ? `${e.element.tagName.toLowerCase()}${e.element.id ? '#' + e.element.id : ''}${e.url ? ' ' + e.url.slice(-60) : ''}` : '';
    }
  }).observe({ type: 'largest-contentful-paint', buffered: true });
  new PerformanceObserver((l) => {
    for (const e of l.getEntries()) {
      if (e.hadRecentInput) continue;
      window.__perf.cls += e.value;
      const src = (e.sources || [])[0];
      window.__perf.shifts.push({ v: +e.value.toFixed(4), t: Math.round(e.startTime), n: src && src.node ? `${src.node.nodeName.toLowerCase()}${src.node.className ? '.' + String(src.node.className).split(' ')[0] : ''}` : '' });
    }
  }).observe({ type: 'layout-shift', buffered: true });
  new PerformanceObserver((l) => {
    for (const e of l.getEntries()) { window.__perf.longTasks += 1; window.__perf.tbt += Math.max(0, e.duration - 50); }
  }).observe({ type: 'longtask', buffered: true });
};

async function domAudit(page) {
  return page.evaluate(() => {
    const vh = innerHeight;
    const out = { oversized: [], noSize: [], noLazyBelow: [], lazyAbove: [], blocking: [], fontFaces: [], overflowX: document.documentElement.scrollWidth - innerWidth };
    for (const img of document.images) {
      const r = img.getBoundingClientRect();
      const src = (img.currentSrc || img.src || '').slice(-70);
      if (!img.getAttribute('width') || !img.getAttribute('height')) {
        if (!img.closest('svg')) out.noSize.push(`${src} ${Math.round(r.width)}x${Math.round(r.height)}`);
      }
      if (img.naturalWidth && r.width > 8 && img.naturalWidth > r.width * 2.2) {
        out.oversized.push(`${src} nat=${img.naturalWidth} caja=${Math.round(r.width)} x${(img.naturalWidth / r.width).toFixed(1)}`);
      }
      const top = r.top + scrollY;
      if (top > vh * 1.5 && img.loading !== 'lazy' && img.fetchPriority !== 'low') out.noLazyBelow.push(`${src} top=${Math.round(top)}`);
      if (top < vh * 0.5 && img.loading === 'lazy' && r.width > 100) out.lazyAbove.push(`${src} top=${Math.round(top)}`);
    }
    for (const s of document.querySelectorAll('head script[src]:not([async]):not([defer]):not([type=module])')) out.blocking.push('script ' + s.src.slice(-60));
    for (const l of document.querySelectorAll('head link[rel=stylesheet]')) {
      if (!l.media || l.media === 'all') out.blocking.push('css ' + l.href.slice(-60));
    }
    for (const f of document.fonts) out.fontFaces.push(`${f.family} ${f.weight} ${f.status}`);
    return out;
  });
}

const browser = await chromium.launch();
const report = [];
try {
  for (const [type, urls] of Object.entries(types)) {
    if (ONLY.length && !ONLY.includes(type)) continue;
    for (const url of urls) {
      const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true });
      const page = await context.newPage();
      const cdp = await context.newCDPSession(page);
      await cdp.send('Network.enable');
      await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 150, downloadThroughput: (1.6 * 1024 * 1024) / 8, uploadThroughput: (750 * 1024) / 8 });
      await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
      await page.addInitScript(INIT);
      const reqs = new Map();
      const bad = [];
      const consoleErrors = [];
      page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 200)); });
      page.on('pageerror', (e) => consoleErrors.push('pageerror ' + String(e).slice(0, 200)));
      page.on('response', (r) => {
        if (r.status() >= 400) bad.push(`${r.status()} ${r.url().slice(0, 120)}`);
      });
      cdp.on('Network.responseReceived', (e) => reqs.set(e.requestId, { url: e.response.url, type: e.type, headers: e.response.headers, status: e.response.status, size: 0 }));
      cdp.on('Network.loadingFinished', (e) => { const r = reqs.get(e.requestId); if (r) r.size = e.encodedDataLength; });
      const item = { type, url, error: '' };
      try {
        await page.goto(BASE + url, { waitUntil: 'load', timeout: 90000 });
        await page.waitForTimeout(2500);
        await page.mouse.wheel(0, 3000);
        await page.waitForTimeout(1500);
        const perf = await page.evaluate(() => window.__perf);
        const audit = await domAudit(page);
        const all = [...reqs.values()];
        const total = all.reduce((s, r) => s + r.size, 0);
        const byType = {};
        for (const r of all) byType[r.type] = (byType[r.type] || 0) + r.size;
        const versioned = all.filter((r) => /[?&]v=/.test(r.url) && r.url.startsWith(BASE));
        const noCache = versioned.filter((r) => !/max-age=(\d{5,})|immutable/.test(r.headers['cache-control'] || '')).map((r) => `${r.url.slice(BASE.length, BASE.length + 70)} cc=${r.headers['cache-control'] || '-'}`);
        const big = all.filter((r) => r.size > 150000).map((r) => `${r.type} ${Math.round(r.size / 1024)}KB ${r.url.slice(-70)}`);
        Object.assign(item, { lcp: Math.round(perf.lcp), lcpEl: perf.lcpEl, cls: +perf.cls.toFixed(4), shifts: perf.shifts.slice(0, 4), longTasks: perf.longTasks, tbt: Math.round(perf.tbt), kb: Math.round(total / 1024), reqs: all.length, byTypeKb: Object.fromEntries(Object.entries(byType).map(([k, v]) => [k, Math.round(v / 1024)])), bad, consoleErrors, big, noCacheVersioned: noCache, ...audit });
        if (process.env.PERF_SHOTS && (perf.cls > 0.05 || bad.length)) await page.screenshot({ path: `${OUT}/${type}-${url.replace(/\W+/g, '_').slice(0, 60)}.png` });
      } catch (e) {
        item.error = String(e).slice(0, 200);
      }
      report.push(item);
      await context.close();
    }
  }
} finally {
  await browser.close();
}
await fs.mkdir(OUT, { recursive: true });
await fs.writeFile(`${OUT}/informe.json`, JSON.stringify(report, null, 1));
for (const r of report) {
  console.log(`${r.type.padEnd(11)} ${r.url.slice(0, 55).padEnd(55)} LCP ${r.lcp} CLS ${r.cls} TBT ${r.tbt} ${r.kb}KB ${r.reqs}req bad=${(r.bad || []).length} err=${(r.consoleErrors || []).length} big=${(r.oversized || []).length} nosize=${(r.noSize || []).length} blk=${(r.blocking || []).length} ox=${r.overflowX}${r.error ? ' ERROR ' + r.error : ''}`);
}
