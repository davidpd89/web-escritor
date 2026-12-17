// Recorrido de lector por las páginas de lista (géneros, novedades de la semana, listas por tema, catálogo paginado).
// Comprueba por página: estado HTTP, errores de consola, respuestas 4xx/5xx, portadas rotas, desbordamiento horizontal,
// libros repetidos en las listas, recuento de la cabecera que no suma y listas vacías indexables.
// Uso: node qa/recorrido-listas-tematicas.mjs [publicada|local] [informe.json]
// La base solo puede ser una de las dos de abajo; el informe se escribe siempre en qa-artifacts/ con el nombre base indicado.
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const baseKey = process.argv[2] || 'publicada';
if (!Object.hasOwn(BASES, baseKey)) throw new Error('base desconocida: usa publicada o local');
const base = BASES[baseKey];
const reportName = path.basename(process.argv[3] || 'recorrido-listas-tematicas.json');
if (['', '.', '..'].includes(reportName)) throw new Error('nombre de informe no válido');
const outDir = 'qa-artifacts';
fs.mkdirSync(outDir, { recursive: true });

const CATALOGUE_PAGES = [2, 30, 90, 150, 220, 253, 273];
const findings = [];
const note = (url, kind, detail) => findings.push({ url, kind, detail });

const browser = await chromium.launch();
try {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
  const page = await context.newPage();
  let consoleErrors = [];
  let badResponses = [];
  page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 200)); });
  page.on('pageerror', (e) => consoleErrors.push('pageerror: ' + String(e.message).slice(0, 200)));
  page.on('response', (r) => { if (r.status() >= 400) badResponses.push(r.status() + ' ' + r.url().slice(0, 160)); });

  async function visit(url, shot) {
    consoleErrors = [];
    badResponses = [];
    const res = await page.goto(base + url, { waitUntil: 'load', timeout: 60000 });
    if (!res || res.status() >= 400) note(url, 'estado', String(res && res.status()));
    await page.waitForTimeout(400);
    const info = await page.evaluate(() => {
      const fichas = [...document.querySelectorAll('a.catalogue-list-ficha')].map((a) => a.getAttribute('href'));
      const cards = document.querySelectorAll('li.catalogue-card').length;
      const broken = [...document.images].filter((i) => i.complete && i.naturalWidth === 0 && i.currentSrc).map((i) => i.currentSrc.slice(0, 120));
      const robots = document.querySelector('meta[name="robots"]')?.content || '';
      const lead = document.querySelector('main h1 + p')?.textContent || '';
      return { fichas, cards, broken, robots, lead, h1: document.querySelector('h1')?.textContent || '',
        overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };
    });
    for (const e of consoleErrors) note(url, 'consola', e);
    for (const e of badResponses) note(url, 'respuesta', e);
    for (const b of info.broken) note(url, 'portada-rota', b);
    if (info.overflow > 1) note(url, 'desbordamiento', info.overflow + 'px');
    if (!info.h1) note(url, 'sin-h1', '');
    const dup = info.fichas.filter((f, i) => info.fichas.indexOf(f) !== i);
    if (dup.length) note(url, 'libro-repetido', [...new Set(dup)].join(' '));
    if (info.fichas.length + info.cards === 0 && /index/.test(info.robots) && /^\/recomendaciones\/(generos\/[a-z0-9-]+|pagina\/\d+|novedades-de-la-semana)\/$/.test(url)) note(url, 'lista-vacia-indexable', info.robots);
    const m = info.lead.match(/(\d[\d.]*) libros? en este catálogo \(([^)]*)\)/);
    if (m) {
      const parts = [...m[2].matchAll(/(\d[\d.]*) (?:ya publicados?|próximos? lanzamientos?|sin día)/g)].map((x) => Number(x[1].replace(/\./g, '')));
      const sum = parts.reduce((a, b) => a + b, 0);
      if (sum !== Number(m[1].replace(/\./g, ''))) note(url, 'recuento-no-suma', info.lead.slice(0, 140));
    }
    if (shot) await page.screenshot({ path: path.join(outDir, path.basename(shot)), fullPage: false });
    return info;
  }

  await page.goto(base + '/recomendaciones/generos/', { waitUntil: 'load' });
  const genres = await page.$$eval('a[href^="/recomendaciones/generos/"]', (as) => [...new Set(as.map((a) => a.getAttribute('href')).filter((h) => /^\/recomendaciones\/generos\/[a-z0-9-]+\/$/.test(h)))]);
  const urls = ['/recomendaciones/generos/', ...genres, '/recomendaciones/novedades-de-la-semana/', '/recomendaciones/magia-con-coste/', '/recomendaciones/portal-fantasy-espanol/',
    ...CATALOGUE_PAGES.map((n) => `/recomendaciones/pagina/${n}/`), '/premios', '/atlas-literario/'];
  let n = 0;
  for (const u of urls) {
    await visit(u, n === 1 ? 'listas-genero.png' : undefined);
    n += 1;
  }
  fs.writeFileSync(path.join(outDir, reportName), JSON.stringify({ base: baseKey, paginas: urls.length, hallazgos: findings }, null, 1));
  console.log(`${urls.length} páginas, ${findings.length} hallazgos`);
  for (const f of findings) console.log(` - ${f.url} [${f.kind}] ${f.detail}`);
  process.exitCode = findings.length ? 1 : 0;
} finally {
  await browser.close();
}
