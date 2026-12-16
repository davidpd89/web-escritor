// Recorrido de lector por páginas de autor y de sello: el recuento del encabezado coincide con los libros
// listados, el h1 es el nombre, las fichas enlazadas existen, no hay errores de consola ni 4xx/5xx.
// Uso: node qa/autores-sellos-recorrido.mjs <publicada|local> [informe.json] [N autores] [N sellos]
// El informe se escribe siempre dentro de qa-artifacts/ (solo se usa el nombre del fichero).
import { chromium } from 'playwright';
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const base = Object.hasOwn(BASES, process.argv[2]) ? BASES[process.argv[2]] : undefined;
if (!base) { console.error('Base desconocida: usa publicada o local'); process.exit(2); }
const nombreInforme = path.basename(process.argv[3] || 'autores-sellos-recorrido.json');
if (['', '.', '..'].includes(nombreInforme)) { console.error('Nombre de informe no válido'); process.exit(2); }
const nAutores = Math.min(Math.max(Number(process.argv[4]) || 60, 1), 300);
const nSellos = Math.min(Math.max(Number(process.argv[5]) || 30, 1), 150);

function muestra(urls, n) {
  const paso = Math.max(1, Math.floor(urls.length / n));
  return urls.filter((_, i) => i % paso === 0).slice(0, n);
}

async function urlsDeSitemap(request, prefijo) {
  const raiz = await request.get(base + '/sitemap.xml');
  const xml = await raiz.text();
  const hijos = xml.includes('<sitemapindex') ? [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map(m => m[1]) : [base + '/sitemap.xml'];
  const out = [];
  for (const h of hijos) {
    const t = h.endsWith('/sitemap.xml') && !xml.includes('<sitemapindex') ? xml : await (await request.get(base + new URL(h).pathname)).text();
    for (const m of t.matchAll(/<loc>([^<]+)<\/loc>/g)) {
      const p = new URL(m[1]).pathname;
      const resto = p.startsWith(prefijo) ? p.slice(prefijo.length) : '';
      if (resto && resto.endsWith('/') && !resto.slice(0, -1).includes('/')) out.push(p);
    }
  }
  return [...new Set(out)].sort((a, b) => a.localeCompare(b));
}

const navegador = await chromium.launch();
const informe = { base, autores: [], sellos: [], fallos: [] };
try {
  const contexto = await navegador.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
  const pagina = await contexto.newPage();
  const consola = [];
  const respuestas = [];
  pagina.on('console', m => { if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) consola.push(m.text()); });
  pagina.on('pageerror', e => consola.push(String(e)));
  pagina.on('response', r => { if (r.status() >= 400) respuestas.push(r.status() + ' ' + r.url()); });

  const autores = muestra(await urlsDeSitemap(contexto.request, '/recomendaciones/autores/'), nAutores);
  const sellos = muestra(await urlsDeSitemap(contexto.request, '/recomendaciones/editoriales/'), nSellos);

  async function leer(ruta, tipo) {
    consola.length = 0; respuestas.length = 0;
    const r = await pagina.goto(base + ruta, { waitUntil: 'load' });
    const fila = { ruta, estado: r.status(), fallos: [] };
    const d = await pagina.evaluate(() => {
      const h1 = document.querySelector('main h1')?.textContent.trim() || '';
      const recuento = document.querySelector('.catalogue-author-count')?.textContent.trim()
        || document.querySelector('main header p:not(.eyebrow)')?.textContent.trim() || '';
      const fichas = [...document.querySelectorAll('a.catalogue-list-ficha')].map(a => a.getAttribute('href'));
      const otras = [...document.querySelectorAll('main li p')].filter(p => p.textContent.startsWith('Otras ediciones')).flatMap(p => [...p.querySelectorAll('a')].map(a => a.getAttribute('href')));
      const desborda = document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
      return { h1, recuento, fichas, otras, desborda, titulo: document.title };
    });
    Object.assign(fila, { h1: d.h1, recuento: d.recuento, libros: d.fichas.length + d.otras.length });
    if (r.status() !== 200) fila.fallos.push('estado ' + r.status());
    if (!d.h1) fila.fallos.push('sin h1');
    if (d.h1 && !d.titulo.includes(d.h1.slice(0, 20))) fila.fallos.push('título de pestaña no nombra el h1: ' + d.titulo);
    if (d.desborda) fila.fallos.push('desbordamiento horizontal');
    const unicas = new Set([...d.fichas, ...d.otras]);
    if (tipo === 'autor') {
      const n = Number(d.recuento.split(' ')[0]);
      if (!(n > 0)) fila.fallos.push('recuento ilegible: ' + d.recuento);
      else if (unicas.size !== n) fila.fallos.push(`recuento ${n} y libros listados ${unicas.size}`);
    } else if (unicas.size === 0) {
      fila.fallos.push('sello sin libros listados');
    }
    for (const u of [...unicas].slice(0, 6)) {
      const f = await contexto.request.get(base + u);
      if (f.status() !== 200) fila.fallos.push('ficha ' + u + ' → ' + f.status());
    }
    if (consola.length) fila.fallos.push('consola: ' + consola.slice(0, 2).join(' | '));
    const malas = respuestas.filter(x => x.split(' ')[1].startsWith(base + '/'));  // las de terceros (analítica) no son del sitio
    if (malas.length) fila.fallos.push('4xx/5xx: ' + malas.slice(0, 3).join(' | '));
    return fila;
  }

  for (const ruta of autores) informe.autores.push(await leer(ruta, 'autor'));
  for (const ruta of sellos) informe.sellos.push(await leer(ruta, 'sello'));
  informe.fallos = [...informe.autores, ...informe.sellos].filter(f => f.fallos.length);
} finally {
  await navegador.close();
}
await mkdir('qa-artifacts', { recursive: true });
await writeFile(path.join('qa-artifacts', nombreInforme), JSON.stringify(informe, null, 1));
console.log(`autores ${informe.autores.length}, sellos ${informe.sellos.length}, con fallos ${informe.fallos.length}`);
for (const f of informe.fallos.slice(0, 40)) console.log(f.ruta, f.fallos.join(' ; '));
process.exit(informe.fallos.length ? 1 : 0);
