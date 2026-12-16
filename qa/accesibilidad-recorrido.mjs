// Recorrido exploratorio de accesibilidad y teclado (axe-core + Tab) a 390x844 táctil y 1280x800.
// Uso: SITE_ROOT=<carpeta del sitio> node qa/accesibilidad-recorrido.mjs [salida.json] [--max N]  (el informe va a qa-artifacts/<nombre>)
// No cambia nada: solo mide. Resumen por página: violaciones axe, errores de consola, 4xx/5xx,
// imágenes sin alt, encabezados saltados, botones sin nombre, enlace de salto y recorrido con Tab.
import { chromium } from 'playwright';
import { createServer } from 'node:http';
import { readFile, stat, writeFile, mkdir } from 'node:fs/promises';
import { resolve, extname, join, basename } from 'node:path';
import { createRequire } from 'node:module';
import { publicFile } from './lib/public-path.mjs';
import { readdirSync } from 'node:fs';

const require = createRequire(import.meta.url);
const AXE = await readFile(require.resolve('axe-core/axe.min.js'), 'utf8');
const ROOT = resolve(process.env.SITE_ROOT || process.cwd());
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.avif': 'image/avif', '.ico': 'image/x-icon', '.xml': 'application/xml', '.txt': 'text/plain' };

function sample(dir, n) {
  try {
    const all = readdirSync(join(ROOT, dir), { withFileTypes: true }).filter(d => d.isDirectory()).map(d => d.name).sort();
    const step = Math.max(1, Math.floor(all.length / n));
    return all.filter((_, i) => i % step === 0).slice(0, n).map(d => `/${dir}/${d}/`);
  } catch { return []; }
}

export function paginas() {
  return [
    '/', '/recomendaciones/', '/recomendaciones/pagina/2/', '/recomendaciones/pagina/7/', '/libros/', '/lecturas/',
    ...sample('recomendaciones/libros', 20), ...sample('recomendaciones/autores', 4), ...sample('recomendaciones/editoriales', 4),
    '/recomendaciones/autores/', '/recomendaciones/editoriales/', '/recomendaciones/magia-con-coste/', '/recomendaciones/portal-fantasy-espanol/',
    '/cuaderno/', '/cuaderno/fantasia-juvenil-espanola-portales-magia-coste/', '/cuaderno/herramientas-para-escritores/', '/herramientas/',
    '/herramientas/manuscrito/', '/herramientas/contador-palabras/', '/herramientas/limpiador-manuscritos/', '/herramientas/legibilidad/',
    '/herramientas/repeticiones/', '/herramientas/dialogo/', '/herramientas/variedad-lexica/', '/herramientas/personajes/', '/herramientas/nombres-personajes/',
    '/atlas-literario/', '/accesibilidad/', '/privacidad.html', '/no-existe-esta-pagina/',
  ];
}

const server = createServer(async (req, res) => {
  try {
    let file = publicFile(ROOT, new URL(req.url, 'http://x').pathname);
    if (!file) { res.writeHead(403).end(); return; }
    let s = await stat(file).catch(() => null);
    if (s?.isDirectory()) { file = join(file, 'index.html'); s = await stat(file).catch(() => null); }
    if (!s) throw new Error('404');
    res.writeHead(200, { 'Content-Type': MIME[extname(file)] || 'application/octet-stream' });
    res.end(await readFile(file));
  } catch {
    const nf = await readFile(join(ROOT, '404.html')).catch(() => 'no encontrado');
    res.writeHead(404, { 'Content-Type': 'text/html; charset=utf-8' }).end(nf);
  }
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const origin = `http://127.0.0.1:${server.address().port}`;

const PERFILES = [
  ['movil', { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 1 }],
  ['escritorio', { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 }],
];

async function medir(page, perfil) {
  return page.evaluate(() => {
    const vis = el => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
    const nombre = el => (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') && document.getElementById(el.getAttribute('aria-labelledby').split(' ')[0])?.textContent || el.textContent || el.getAttribute('title') || el.querySelector('img[alt]')?.alt || '').trim();
    const imgs = [...document.images].filter(vis);
    const sinAlt = imgs.filter(i => !i.hasAttribute('alt')).map(i => i.currentSrc.slice(-60));
    const altInutil = imgs.filter(i => /^(image|imagen|foto|img|portada)?\s*[\d._-]*(\.(jpg|png|webp))?$/i.test((i.alt || '').trim()) && i.alt.trim()).map(i => i.alt);
    const hs = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(vis).map(h => +h.tagName[1]);
    const saltos = []; hs.forEach((h, i) => { if (i && h > hs[i - 1] + 1) saltos.push(`h${hs[i - 1]}->h${h}`); });
    const botonesSinNombre = [...document.querySelectorAll('button,[role=button],a[href]')].filter(vis).filter(b => !nombre(b)).map(b => b.outerHTML.slice(0, 120));
    const expanded = [...document.querySelectorAll('[aria-expanded]')].map(b => ({ id: b.id, cls: b.className.slice(0, 40), exp: b.getAttribute('aria-expanded'), ctl: b.getAttribute('aria-controls'), ctlOk: !b.getAttribute('aria-controls') || !!document.getElementById(b.getAttribute('aria-controls')) }));
    const idsDup = [...document.querySelectorAll('[id]')].map(e => e.id).filter((id, i, a) => a.indexOf(id) !== i);
    const skip = document.querySelector('a[href^="#"]:is(.skip-link,.saltar,[class*=skip],[class*=salt])') || [...document.querySelectorAll('a[href^="#"]')].find(a => /salt|skip|contenido/i.test(a.textContent));
    const skipOk = skip ? !!document.querySelector(skip.getAttribute('href')) : null;
    const h1 = document.querySelectorAll('h1').length;
    const lang = document.documentElement.lang;
    const desborda = document.documentElement.scrollWidth > innerWidth + 1;
    return { sinAlt, altInutil, saltos, botonesSinNombre, expanded, idsDup, skip: skip ? skip.textContent.trim() : null, skipOk, h1, lang, desborda, live: [...document.querySelectorAll('[aria-live],[role=status],[role=alert]')].map(e => `${e.tagName}#${e.id}.${e.getAttribute('aria-live') || e.getAttribute('role')}`) };
  });
}

async function tab(page, pasos = 24) {
  const res = { sinFoco: [], total: 0, trampa: false, orden: [] };
  await page.evaluate(() => { document.activeElement?.blur?.(); window.scrollTo(0, 0); });
  let previo = '';
  const vistos = new Map();
  for (let i = 0; i < pasos; i++) {
    await page.keyboard.press('Tab');
    await page.waitForTimeout(200); // el enlace de salto entra con una transición
    const info = await page.evaluate(() => {
      const el = document.activeElement;
      if (!el || el === document.body) return { body: true };
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      const ow = Number.parseFloat(cs.outlineWidth) > 0 && cs.outlineStyle !== 'none';
      const bs = cs.boxShadow !== 'none';
      return { tag: el.tagName.toLowerCase(), id: el.id, txt: (el.getAttribute('aria-label') || el.textContent || el.getAttribute('href') || '').trim().slice(0, 40), foco: ow || bs, oculto: r.width === 0 || r.height === 0 || r.bottom < 0 || r.top > innerHeight + 2000, sticky: !!el.closest('[style*=fixed]') };
    });
    if (info.body) { res.orden.push('(body)'); continue; }
    const k = `${info.tag}#${info.id}:${info.txt}`;
    vistos.set(k, (vistos.get(k) || 0) + 1);
    res.orden.push(k);
    res.total++;
    if (!info.foco) res.sinFoco.push(k);
    if (info.oculto) res.sinFoco.push('OCULTO ' + k);
    previo = k;
  }
  res.trampa = [...vistos.values()].some(v => v >= 4);
  return res;
}

async function main() {
  const salida = process.argv[2] && !process.argv[2].startsWith('--') ? process.argv[2] : null;
  const max = +(process.argv[process.argv.indexOf('--max') + 1] || 0) || Infinity;
  const lista = paginas().slice(0, max);
  const browser = await chromium.launch();
  const informe = [];
  try {
    for (const [pn, opts] of PERFILES) {
      const ctx = await browser.newContext(opts);
      await ctx.route(u => u.origin !== origin, r => r.abort());
      await ctx.addInitScript(() => { window.__ANALYTICS_CONSENT_GRACE_MS__ = 600000; });
      for (const url of lista) {
        const page = await ctx.newPage();
        const consola = [], red = [];
        page.on('console', m => { if (m.type() === 'error' && !/Content Security Policy/.test(m.text()))  // axe inyecta estilos y pide hojas: no es del sitio
           consola.push(m.text().slice(0, 160)); });
        page.on('pageerror', e => consola.push('pageerror ' + String(e).slice(0, 160)));
        page.on('response', r => { if (r.status() >= 400) red.push(`${r.status()} ${r.url().replace(origin, '')}`); });
        const fila = { perfil: pn, url };
        try {
          await page.goto(origin + url, { waitUntil: 'load', timeout: 30000 });
          await page.waitForTimeout(500);
          await page.evaluate(AXE);
          const axe = await page.evaluate(() => axe.run(document, { resultTypes: ['violations'] }));
          fila.axe = axe.violations.map(v => ({ id: v.id, impact: v.impact, n: v.nodes.length, ej: v.nodes.slice(0, 2).map(n => n.target.join(' ').slice(0, 100)) }));
          Object.assign(fila, await medir(page, pn));
          fila.tab = await tab(page);
          fila.consola = consola; fila.red = red;
        } catch (e) { fila.error = String(e).slice(0, 200); }
        informe.push(fila);
        await page.close();
      }
      await ctx.close();
    }
  } finally {
    await browser.close();
    server.close();
  }
  if (salida) {
    // Solo cuenta el nombre: los informes van siempre a qa-artifacts/ (SonarCloud: path traversal, como #2326/#2327)
    const nombre = basename(salida);
    if (!nombre || nombre === '.' || nombre === '..') throw new Error(`nombre de informe no válido: ${salida}`);
    const dir = resolve(import.meta.dirname, '..', 'qa-artifacts');
    await mkdir(dir, { recursive: true });
    await writeFile(join(dir, nombre), JSON.stringify(informe, null, 1));
  }
  return informe;
}

const informe = await main();
const resumen = {};
for (const f of informe) {
  const p = (k, v) => { (resumen[k] ||= []).push(`${f.perfil}${f.url}${v ? ' ' + v : ''}`); };
  if (f.error) p('ERROR', f.error);
  for (const v of f.axe || []) p(`axe:${v.id}(${v.impact})`, `${v.n} ${v.ej[0]}`);
  if (f.sinAlt?.length) p('img-sin-alt', f.sinAlt[0]);
  if (f.altInutil?.length) p('alt-inutil', f.altInutil[0]);
  if (f.saltos?.length) p('encabezados-saltados', f.saltos.join(','));
  if (f.botonesSinNombre?.length) p('sin-nombre', f.botonesSinNombre[0]);
  if (f.idsDup?.length) p('ids-duplicados', f.idsDup.slice(0, 3).join(','));
  if (f.skip === null && f.url !== '/no-existe-esta-pagina/') p('sin-enlace-salto');
  if (f.skipOk === false) p('salto-roto');
  if (f.h1 !== 1) p('h1', String(f.h1));
  if (f.desborda) p('desborda-horizontal');
  if (f.consola?.length) p('consola', f.consola[0]);
  if (f.red?.length && f.url !== '/no-existe-esta-pagina/') p('red', f.red.slice(0, 2).join(' '));
  if (f.tab?.sinFoco.length) p('foco-invisible', f.tab.sinFoco.slice(0, 2).join(' | '));
  if (f.tab?.trampa) p('trampa-foco?', f.tab.orden.slice(0, 8).join(' > '));
  for (const e of f.expanded || []) if (!e.ctlOk) p('aria-controls-roto', JSON.stringify(e));
}
console.log(`${informe.length} medidas (${new Set(informe.map(f => f.url)).size} páginas)`);
for (const [k, v] of Object.entries(resumen)) console.log(`\n## ${k} (${v.length})\n` + v.slice(0, 5).join('\n'));
