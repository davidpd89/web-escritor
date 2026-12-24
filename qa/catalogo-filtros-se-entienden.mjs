// ¿Se entiende el filtro? (David, 24/12/2026: «marcas un género y no se ve bien, no se entiende»)
// 1. «Género» sin tipo elegido lleva un subtítulo por tipo de libro y ninguna casilla queda fuera de él.
// 2. Con un filtro de categoría, cada tarjeta enseña esa categoría (antes, 1 de cada 4 enseñaba otra) y al quitarlo, la suya.
// 3. Próximamente, Kindle y Audiolibros caben en una fila y la página no se desborda, de 320 a 1024 px.
// Uso: node qa/catalogo-filtros-se-entienden.mjs [origen] [--segundos 40] [--local]
//   --local sirve el JS y el CSS del árbol de trabajo sobre el origen (probar una rama con los datos de producción).
import { chromium } from 'playwright';
import { readFileSync } from 'node:fs';
import { catalogoListo } from './lib/catalogo-listo.mjs';

const args = process.argv.slice(2), at = args.indexOf('--segundos');
const ORIGIN = (args.find(a => /^https?:/.test(a)) || process.env.QA_ORIGIN || 'http://127.0.0.1:4173').replace(/\/$/, '');
const LIMITE = (at >= 0 ? Number(args[at + 1]) : 40) * 1000, LOCAL = args.includes('--local');
const fallos = [], mal = msg => { fallos.push(msg); if (fallos.length <= 20) console.log('  MAL ' + msg); };

const browser = await chromium.launch(process.env.QA_BROWSER_CHANNEL ? { channel: process.env.QA_BROWSER_CHANNEL } : {});
const abrir = async (width, isMobile) => {
  const ctx = await browser.newContext({ viewport: { width, height: 844 }, isMobile, hasTouch: isMobile, locale: 'es-ES', serviceWorkers: 'block' });
  await ctx.addInitScript(() => { try { localStorage.setItem('nl-popup-ts', String(Date.now())); sessionStorage.setItem('dp-guia-web-v1', JSON.stringify({ ahora: 'no' })); } catch { /* sin almacenamiento */ } });
  if (LOCAL) for (const [ext, type] of [['js', 'application/javascript'], ['css', 'text/css']]) await ctx.route(url => url.pathname === '/assets/reading-catalogue.' + ext, r => r.fulfill({ contentType: type + '; charset=utf-8', body: readFileSync('assets/reading-catalogue.' + ext, 'utf8') }));
  const page = await ctx.newPage();
  page.on('pageerror', e => mal('error de JS: ' + e.message));
  await page.goto(ORIGIN + '/recomendaciones/', { waitUntil: 'load' });
  await page.evaluate(() => window.dispatchEvent(new HashChangeEvent('hashchange')));
  await catalogoListo(page);
  return page;
};
const poner = async (page, hash) => { await page.evaluate(h => { location.hash = h; }, hash); await page.waitForTimeout(40); await catalogoListo(page); };
const etiquetas = page => page.$$eval('.catalogue-grid .catalogue-card', cards => cards.map(c => ({ titulo: c.dataset.title, tags: [...c.querySelectorAll('.catalogue-tags--compact a')].map(a => a.textContent) })));

const page = await abrir(1366, false);
const grupo = await page.$eval('[data-facet-group="tipo"] .catalogue-facet__options', list => ({
  sueltas: [...list.querySelectorAll('label')].filter(l => !l.hidden && !l.dataset.section).map(l => l.innerText || l.textContent),
  vacios: [...list.querySelectorAll('[data-section-head]')].filter(h => !h.hidden && ![...list.querySelectorAll('label')].some(l => !l.hidden && l.dataset.section === h.dataset.sectionHead)).map(h => h.textContent),
  subtitulos: [...list.querySelectorAll('[data-section-head]')].filter(h => !h.hidden).length,
}));
if (!grupo.subtitulos) mal('«Género» sin subtítulos por tipo de libro');
if (grupo.sueltas.length) mal('géneros sin tipo de libro: ' + grupo.sueltas.join(', '));
if (grupo.vacios.length) mal('subtítulos sin géneros: ' + grupo.vacios.join(', '));

const antes = JSON.stringify(await etiquetas(page));
// Todos los géneros, y con el tiempo que quede sus subgéneros, en un orden repetible.
const filtros = await page.evaluate(() => {
  const data = JSON.parse(document.querySelector('script[data-catalogue-routes]').textContent), n = data.names, uno = new Set(), dos = new Set();
  for (const r of data.routes) {
    const [t, g, , G] = r.split('|').map(x => x.split(',').filter(Boolean).map(Number));
    if (!G.length || !t.length || n.tipo[t[0]][0].startsWith('edad-')) continue;
    const base = 'grande=' + n.grande[G[0]][0] + '&tipo=' + n.tipo[t[0]][0];
    uno.add(base); if (g.length) dos.add(base + '&gen=' + n.gen[g[0]][0]);
  }
  const subs = [...dos], paso = 37;
  return [...uno, ...subs.map((_, i) => subs[(i * paso) % subs.length])];
});
let probados = 0, tarjetas = 0; const inicio = Date.now();
for (const hash of filtros) {
  if (Date.now() - inicio > LIMITE) break;
  await poner(page, hash); probados++;
  const elegida = await page.evaluate(() => { const on = [...document.querySelectorAll('input[data-facet]:checked')]; return ['sub', 'gen', 'tipo', 'grande'].map(k => on.find(b => b.dataset.facet === k)).find(Boolean)?.nextElementSibling.textContent; });
  if (!elegida) { mal(hash + ': no queda nada marcado'); continue; }
  for (const c of await etiquetas(page)) { tarjetas++; if (!c.tags.includes(elegida)) mal(`${hash}: «${c.titulo}» enseña ${c.tags.join(', ') || 'nada'} y no «${elegida}»`); }
}
await poner(page, '');
if (JSON.stringify(await etiquetas(page)) !== antes) mal('al quitar el filtro las tarjetas no recuperan sus etiquetas');
await page.context().close();

for (const width of [320, 360, 390, 430, 768, 1024]) {
  const p = await abrir(width, width < 1000);
  const m = await p.evaluate(() => ({ desborde: document.documentElement.scrollWidth - innerWidth, filas: new Set([...document.querySelectorAll('.catalogue-results-head>.catalogue-views a')].filter(a => a.offsetParent).map(a => Math.round(a.getBoundingClientRect().top))).size }));
  if (m.desborde > 0) mal(`${width}px: desborda ${m.desborde}px`);
  if (m.filas > 1) mal(`${width}px: Próximamente/Kindle/Audiolibros en ${m.filas} filas`);
  await p.context().close();
}
await browser.close();
console.log(JSON.stringify({ origen: ORIGIN, filtros: probados, de: filtros.length, tarjetas, fallos: fallos.length }));
process.exit(fallos.length ? 1 : 0);
