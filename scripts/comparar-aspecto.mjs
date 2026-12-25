#!/usr/bin/env node
// Compara el aspecto de unas páginas entre una referencia git (antes) y el árbol
// de trabajo (después): captura de página entera y estilo calculado de cada
// nodo en 390, 768 y 1366 px. Sirve para cambios que no deben verse (p. ej.
// cambiar un html:has() por un atributo en <html>).
// Uso: node scripts/comparar-aspecto.mjs --base http://127.0.0.1:PUERTO [--ref origin/main] ruta [ruta...]  (rutas sin barra inicial: autor.html)
// --base es un servidor estático del árbol de trabajo (python -m http.server).
// Las respuestas de ficheros que difieren de --ref se sustituyen en «antes».
import { chromium } from 'playwright';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { writeFileSync, mkdirSync } from 'node:fs';

const args = process.argv.slice(2);
const opt = (n, d) => { const i = args.indexOf(`--${n}`); if (i < 0) return d; const v = args[i + 1]; args.splice(i, 2); return v; };
const BASE = opt('base', '').replace(/\/$/, '');
const REF = opt('ref', 'origin/main');
const RUTAS = args;
const GUARDAR = opt('guardar', ''); // carpeta donde dejar las capturas distintas
const ANCHOS = [390, 768, 1366];

const cambiados = execFileSync('git', ['diff', '-z', '--name-only', REF, '--'], { encoding: 'utf8' }).split('\0').filter(Boolean);
const antesDe = (rel) => { try { return execFileSync('git', ['show', `${REF}:${rel}`], { maxBuffer: 1 << 28 }); } catch { return null; } };

function relDe(url) {
  const p = decodeURIComponent(new URL(url).pathname).replace(/^\//, '');
  const cand = [p, p.endsWith('/') || !p ? `${p}index.html` : `${p}.html`, `${p}/index.html`];
  return cand.find((c) => cambiados.includes(c));
}

const ESTILOS = () => {
  const props = ['display', 'position', 'top', 'left', 'width', 'height', 'margin', 'padding', 'color', 'background', 'border', 'font', 'gap', 'grid-template-columns', 'transform', 'opacity', 'visibility', 'box-shadow', 'z-index', 'overflow', 'flex', 'order', 'text-align', 'line-height', 'letter-spacing', 'filter', 'content'];
  const out = [];
  for (const el of document.querySelectorAll('*')) {
    const cs = getComputedStyle(el); const b = el.getBoundingClientRect();
    out.push(el.tagName + '|' + props.map((p) => cs.getPropertyValue(p)).join('|') + '|' + [b.x, b.y, b.width, b.height].map(Math.round).join(','));
    for (const pse of ['::before', '::after']) { const c = getComputedStyle(el, pse); if (c.content !== 'none') out.push(pse + '|' + props.map((p) => c.getPropertyValue(p)).join('|')); }
  }
  return out;
};

const browser = await chromium.launch({ args: ['--no-first-run', '--disable-extensions'] });
let fallos = 0;
try {
  for (const ruta of RUTAS) {
    for (const ancho of ANCHOS) {
      const res = {};
      for (const lado of ['antes', 'despues']) {
        const ctx = await browser.newContext({ viewport: { width: ancho, height: 900 }, reducedMotion: 'reduce' });
        const page = await ctx.newPage();
        // Sin terceros (analítica, fuentes externas): misma página en las dos tandas.
        await page.route((u) => !u.href.startsWith(BASE), (r) => r.abort());
        if (lado === 'antes') {
          await page.route((u) => u.href.startsWith(BASE) && !!relDe(u.href), async (route) => {
            const cuerpo = antesDe(relDe(route.request().url()));
            if (cuerpo == null) return route.fulfill({ status: 404, body: '' });
            const r = await route.fetch();
            await route.fulfill({ response: r, body: cuerpo });
          });
        }
        await page.goto(BASE + '/' + ruta.replace(/^\/+/, ''), { waitUntil: 'load', timeout: 60000 });
        await page.evaluate(() => document.fonts.ready);
        // Imágenes diferidas: cargarlas todas para que la captura no dependa del momento.
        await page.evaluate(() => Promise.all([...document.images].map((i) => { i.loading = 'eager'; return i.decode().catch(() => {}); })));
        await page.waitForTimeout(800);
        const png = await page.screenshot({ fullPage: true, animations: 'disabled' });
        const estilos = await page.evaluate(ESTILOS);
        if (GUARDAR) { mkdirSync(GUARDAR, { recursive: true }); writeFileSync(`${GUARDAR}/${ruta.replace(/\W+/g, '_')}-${ancho}-${lado}.png`, png); }
        res[lado] = { png: createHash('sha1').update(png).digest('hex'), estilos };
        await ctx.close();
      }
      const a = res.antes.estilos; const d = res.despues.estilos;
      const difs = a.reduce((n, x, i) => n + (x !== d[i] ? 1 : 0), 0) + Math.abs(a.length - d.length);
      const igual = res.antes.png === res.despues.png && difs === 0;
      if (!igual) fallos++;
      console.log(`${igual ? 'IGUAL' : 'DISTINTO'} ${ruta} ${ancho}px captura=${res.antes.png === res.despues.png ? 'igual' : 'distinta'} nodos=${a.length} estilos-distintos=${difs}`);
      if (difs) { const i = a.findIndex((x, j) => x !== d[j]); console.log(`  1er cambio #${i}\n  antes:   ${a[i]?.slice(0, 300)}\n  después: ${d[i]?.slice(0, 300)}`); }
    }
  }
} finally {
  await browser.close();
}
process.exit(fallos ? 1 : 0);
