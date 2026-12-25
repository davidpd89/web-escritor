#!/usr/bin/env node
// Mide la web publicada como un móvil normal: Chromium 390x844, CPU x4 y red
// «Slow 4G» de Lighthouse (150 ms, 1,6 Mbps bajada, 750 kbps subida) por CDP.
// Una página cada vez, contexto nuevo (caché fría) en cada repetición.
// Uso: node scripts/medir-movil.mjs [--base URL] [--reps 3] [--solo clave,clave] [--salida f.json]
import { chromium } from 'playwright';
import { readFileSync, writeFileSync } from 'node:fs';

const args = process.argv.slice(2);
const opt = (n, d) => { const i = args.indexOf(`--${n}`); return i >= 0 ? args[i + 1] : d; };
const BASE = opt('base', 'https://davidportodiaz.com').replace(/\/$/, '');
const REPS = Number(opt('reps', '3'));
const SOLO = opt('solo', '') ? opt('solo').split(',') : null;
const SALIDA = opt('salida', '');
// --parche f.json: [{"url": "trozo de URL", "de": "texto", "a": "texto"}] aplicado a
// las respuestas antes de que lleguen al navegador (medir un arreglo aún sin
// publicar). Esas respuestas se piden fuera del navegador y no pasan por la red
// emulada: para comparar, mide el «antes» con el mismo parche y "a" == "de".
const PARCHE = opt('parche', '') ? JSON.parse(readFileSync(opt('parche'), 'utf8')) : [];

export const PAGINAS = {
  portada: '/',
  catalogo: '/recomendaciones/',
  ficha: '/recomendaciones/libros/una-promesa-a-okinawa-9791399272796/',
  autor: '/recomendaciones/autores/stephen-king/',
  editorial: '/recomendaciones/editoriales/penguin-bolsillo/',
  categoria: '/recomendaciones/categorias/novela/accion-y-aventura/',
  catalogo_p2: '/recomendaciones/pagina/2/',
  atlas: '/atlas-literario/',
  concursos: '/convocatorias-escritores/',
};

const RED = { offline: false, latency: 150, downloadThroughput: 1.6 * 1024 * 1024 / 8, uploadThroughput: 750 * 1024 / 8 };

const OBSERVADORES = () => {
  window.__m = { lcp: 0, lcpEl: '', cls: 0, lt: [], ev: [] };
  new PerformanceObserver((l) => { for (const e of l.getEntries()) { window.__m.lcp = e.startTime; window.__m.lcpEl = e.element ? (e.element.tagName + '.' + (e.element.className || '')).slice(0, 80) : (e.url || ''); } }).observe({ type: 'largest-contentful-paint', buffered: true });
  new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__m.cls += e.value; }).observe({ type: 'layout-shift', buffered: true });
  try { new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__m.lt.push(e.duration); }).observe({ type: 'longtask', buffered: true }); } catch {}
  new PerformanceObserver((l) => { for (const e of l.getEntries()) if (e.interactionId) window.__m.ev.push({ id: e.interactionId, d: e.duration, n: e.name, t: e.startTime }); }).observe({ type: 'event', buffered: true, durationThreshold: 16 });
};

async function interaccion(page, nombre, fn) {
  const t0 = await page.evaluate(() => performance.now());
  let ok = true;
  try { await fn(); } catch (e) { ok = false; }
  await page.waitForTimeout(1200);
  const d = await page.evaluate((t) => Math.max(0, ...window.__m.ev.filter((e) => e.t >= t).map((e) => e.d)), t0).catch(() => null);
  return { nombre, ok, inp: d };
}

async function interacciones(page, clave) {
  const out = [];
  const visible = async (sel) => (await page.locator(sel).first().isVisible().catch(() => false));
  out.push(await interaccion(page, 'abrir menú', async () => { await page.locator('.explore-trigger').first().click({ timeout: 5000 }); }));
  await page.keyboard.press('Escape').catch(() => {});
  await page.locator('[data-explore-close]').first().click({ timeout: 1500 }).catch(() => {});
  if (clave === 'concursos') {
    out.push(await interaccion(page, 'escribir en buscador', async () => {
      const q = page.locator('[data-radar-search]').first();
      await q.click({ timeout: 5000 });
      await q.pressSequentially('premio', { delay: 120 });
    }));
    out.push(await interaccion(page, 'filtrar tipo', async () => {
      const s = page.locator('select[data-radar-type]').first();
      const vals = await s.locator('option').evaluateAll((o) => o.map((x) => x.value));
      await s.selectOption(vals[vals.length - 1], { timeout: 5000 });
    }));
    return out;
  }
  if (!['catalogo', 'catalogo_p2', 'categoria', 'autor', 'editorial'].includes(clave)) return out;
  // Esperar a que el catálogo se active (los controles nacen disabled).
  await page.waitForSelector('input[data-filter="q"]:not([disabled])', { timeout: 20000 }).catch(() => {});
  out.push(await interaccion(page, 'abrir filtros', async () => {
    const sel = (await visible('[data-genres-open]')) ? '[data-genres-open]' : '[data-catalogue-unfold=""]';
    await page.locator(sel).first().click({ timeout: 5000 });
  }));
  await page.locator('[data-genres-close]').first().click({ timeout: 1500 }).catch(() => {});
  out.push(await interaccion(page, 'marcar categoría', async () => { await page.locator('label:has(> input[data-show-only])').first().click({ timeout: 5000 }); }));
  out.push(await interaccion(page, 'escribir en buscador', async () => {
    const q = page.locator('input[data-filter="q"]').first();
    await q.click({ timeout: 5000 });
    await q.pressSequentially('agatha', { delay: 120 });
  }));
  out.push(await interaccion(page, 'ordenar', async () => {
    const s = page.locator('select[data-filter="orden"]').first();
    const vals = await s.locator('option').evaluateAll((o) => o.map((x) => x.value));
    await s.selectOption(vals[vals.length - 1], { timeout: 5000 });
  }));
  out.push(await interaccion(page, 'pasar página', async () => {
    await page.locator('a.catalogue-pagination__step:visible, a[href*="pagina"]:visible').first().click({ timeout: 5000, noWaitAfter: true });
  }));
  return out;
}

async function medirUna(browser, url, clave) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36 medir-movil' });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.setCacheDisabled', { cacheDisabled: true });
  await cdp.send('Network.emulateNetworkConditions', RED);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  const tipos = new Map(); const peso = {};
  cdp.on('Network.responseReceived', (e) => tipos.set(e.requestId, e.type));
  cdp.on('Network.loadingFinished', (e) => { const t = tipos.get(e.requestId) || 'Other'; peso[t] = (peso[t] || 0) + e.encodedDataLength; });
  for (const trozo of new Set(PARCHE.map((x) => x.url))) {
    await page.route((u) => u.href.includes(trozo), async (route) => {
      const r = await route.fetch(); let cuerpo = await r.text();
      for (const x of PARCHE) if (x.url === trozo) cuerpo = cuerpo.split(x.de).join(x.a);
      await route.fulfill({ response: r, body: cuerpo });
    });
  }
  await page.addInitScript(OBSERVADORES);
  const t0 = Date.now();
  await page.goto(url, { waitUntil: 'load', timeout: 120000 });
  const carga = Date.now() - t0;
  await page.waitForTimeout(2500);
  const base = await page.evaluate(() => ({ lcp: window.__m.lcp, lcpEl: window.__m.lcpEl, cls: window.__m.cls, lt: window.__m.lt.slice(), alto: document.documentElement.scrollHeight, dom: document.getElementsByTagName('*').length }));
  const pesoCarga = { ...peso };
  const inter = await interacciones(page, clave);
  const ltTotal = await page.evaluate(() => window.__m.lt).catch(() => base.lt);
  await ctx.close();
  return {
    carga, lcp: Math.round(base.lcp), lcpEl: base.lcpEl, cls: +base.cls.toFixed(3), alto: base.alto, dom: base.dom,
    tareasLargas: base.lt.length, bloqueo: Math.round(base.lt.reduce((a, d) => a + Math.max(0, d - 50), 0)),
    tareaMax: Math.round(Math.max(0, ...base.lt)), tareasLargasTotal: (ltTotal || []).length,
    peso: Object.fromEntries(Object.entries(pesoCarga).map(([k, v]) => [k, Math.round(v / 1024)])),
    inter,
  };
}

const med = (xs) => { const s = xs.filter((x) => x != null).sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)] : null; };

async function main() {
  const browser = await chromium.launch({ args: ['--no-first-run', '--disable-extensions'] });
  const res = {};
  try {
    for (const [clave, ruta] of Object.entries(PAGINAS)) {
      if (SOLO && !SOLO.includes(clave)) continue;
      res[clave] = [];
      for (let i = 0; i < REPS; i++) {
        try { res[clave].push(await medirUna(browser, BASE + ruta, clave)); }
        catch (e) { res[clave].push({ error: String(e).slice(0, 200) }); }
      }
      const ok = res[clave].filter((r) => !r.error);
      const pesoTot = (r) => Object.values(r.peso).reduce((a, b) => a + b, 0);
      const inters = {};
      for (const r of ok) for (const x of r.inter) (inters[x.nombre] ||= []).push(x.ok ? x.inp : null);
      const pesoMed = {};
      for (const t of new Set(ok.flatMap((r) => Object.keys(r.peso)))) pesoMed[t] = med(ok.map((r) => r.peso[t] || 0));
      console.log(JSON.stringify({ clave, n: ok.length, lcp: med(ok.map((r) => r.lcp)), cls: med(ok.map((r) => r.cls)), tbt: med(ok.map((r) => r.bloqueo)), lt: med(ok.map((r) => r.tareasLargas)), ltMax: med(ok.map((r) => r.tareaMax)), kb: med(ok.map(pesoTot)), alto: med(ok.map((r) => r.alto)), dom: med(ok.map((r) => r.dom)), lcpEl: ok[0]?.lcpEl, peso: pesoMed, inp: Object.fromEntries(Object.entries(inters).map(([k, v]) => [k, med(v)])), errores: res[clave].filter((r) => r.error).map((r) => r.error) }));
    }
  } finally {
    await browser.close();
  }
  if (SALIDA) writeFileSync(SALIDA, JSON.stringify(res, null, 1));
}

main().catch((e) => { console.error(e); process.exit(1); });
