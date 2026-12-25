#!/usr/bin/env node
// Coste de recalcular el estilo tras una escritura del DOM, como en un móvil
// medio (390x844, CPU x4). Sirve para ver si un selector caro (p. ej. un
// :has() con sujeto <html>/<body>) hace que cada cambio revise toda la página.
// Uso: node scripts/medir-recalculo.mjs URL [--parche f.json] [--veces 40]
// El parche tiene el formato de medir-movil.mjs: [{"url","de","a"}].
import { chromium } from 'playwright';
import { readFileSync } from 'node:fs';

const args = process.argv.slice(2);
const opt = (n, d) => { const i = args.indexOf(`--${n}`); return i >= 0 ? args[i + 1] : d; };
const URL_ = args[0];
const VECES = Number(opt('veces', '40'));
const PARCHE = opt('parche', '') ? JSON.parse(readFileSync(opt('parche'), 'utf8')) : [];

const browser = await chromium.launch({ args: ['--no-first-run', '--disable-extensions'] });
try {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  for (const trozo of new Set(PARCHE.map((x) => x.url))) {
    await page.route((u) => u.href.includes(trozo), async (route) => {
      const r = await route.fetch(); let cuerpo = await r.text();
      for (const x of PARCHE) if (x.url === trozo) cuerpo = cuerpo.split(x.de).join(x.a);
      await route.fulfill({ response: r, body: cuerpo });
    });
  }
  await page.goto(URL_, { waitUntil: 'load', timeout: 120000 });
  await page.waitForTimeout(3000);
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  const r = await page.evaluate((veces) => {
    // Escritura típica: añadir y quitar un nodo dentro de <main> y cambiar un atributo.
    const sitio = document.querySelector('main') || document.body;
    const probe = document.createElement('span');
    const ts = [];
    for (let i = 0; i < veces; i++) {
      const t0 = performance.now();
      if (i % 2) { sitio.appendChild(probe); probe.setAttribute('data-x', String(i)); } else probe.remove();
      getComputedStyle(document.body).color; // fuerza el recálculo de estilo
      ts.push(performance.now() - t0);
    }
    ts.sort((a, b) => a - b);
    return { mediana: +ts[Math.floor(ts.length / 2)].toFixed(2), max: +ts[ts.length - 1].toFixed(2), nodos: document.getElementsByTagName('*').length };
  }, VECES);
  console.log(JSON.stringify({ url: URL_, ...r }));
} finally {
  await browser.close();
}
