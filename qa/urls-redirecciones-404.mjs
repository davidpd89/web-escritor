// Recorrido de URLs, redirecciones y 404 como lector (ronda 89, samuel89).
//
// Uso: node qa/urls-redirecciones-404.mjs <publicada|local> <informe.json> [muestra]
//   - base: solo una de BASES (no se aceptan URLs libres).
//   - informe: solo el nombre del fichero; se escribe en qa-artifacts/.
//   - muestra: número entero (URLs de sitemap por cada sitemap hijo; 0 = todas). Por defecto 40.
import fs from 'node:fs';
import path from 'node:path';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const [baseArg, informeArg, muestraArg] = process.argv.slice(2);
if (!Object.hasOwn(BASES, baseArg ?? '')) {
  console.error('base: publicada | local');
  process.exit(2);
}
const informeNombre = path.basename(informeArg ?? '');
if (['', '.', '..'].includes(informeNombre)) {
  console.error('informe: nombre de fichero válido');
  process.exit(2);
}
const muestra = muestraArg === undefined ? 40 : Number.parseInt(muestraArg, 10);
if (!Number.isInteger(muestra) || muestra < 0) {
  console.error('muestra: entero >= 0');
  process.exit(2);
}
const BASE = BASES[baseArg];
const CONC = 12;
const fallos = [];
const fallo = (tipo, url, detalle) => fallos.push({ tipo, url, detalle });

async function pedir(url, opts = {}) {
  for (let intento = 0; intento < 3; intento++) {
    try {
      return await fetch(url, { redirect: 'manual', signal: AbortSignal.timeout(20000), ...opts });
    } catch (e) {
      if (intento === 2) return { status: 0, error: String(e), headers: new Headers(), text: async () => '' };
    }
  }
}

async function enParalelo(items, fn) {
  let i = 0;
  await Promise.all(Array.from({ length: CONC }, async () => {
    while (i < items.length) await fn(items[i++]);
  }));
}

const locs = (xml) => [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1].trim());
const atributo = (tag, nombre) => {
  const i = tag.indexOf(`${nombre}=`);
  if (i < 0) return '';
  const q = tag[i + nombre.length + 1];
  const f = tag.indexOf(q, i + nombre.length + 2);
  return f < 0 ? '' : tag.slice(i + nombre.length + 2, f);
};
const canonicalDe = (html) => {
  for (const trozo of html.split('<link').slice(1)) {
    const tag = trozo.slice(0, trozo.indexOf('>'));
    if (atributo(tag, 'rel') === 'canonical') return atributo(tag, 'href');
  }
  return '';
};
// 1. Sitemap
const rootXml = await (await pedir(`${BASE}/sitemap.xml`)).text();
const hijos = locs(rootXml).filter((u) => u.endsWith('.xml'));
const urlsSitemap = [];
for (const hijo of hijos.length ? hijos : [`${BASE}/sitemap.xml`]) {
  const ruta = new URL(hijo).pathname;
  const xml = hijos.length ? await (await pedir(`${BASE}${ruta}`)).text() : rootXml;
  let l = locs(xml);
  if (muestra && l.length > muestra) {
    const paso = l.length / muestra;
    l = Array.from({ length: muestra }, (_, k) => l[Math.floor(k * paso)]);
  }
  urlsSitemap.push(...l);
}
const rutas = [...new Set(urlsSitemap.map((u) => new URL(u).pathname + new URL(u).search))];
console.log(`sitemap: ${hijos.length} hijos, ${rutas.length} URL en muestra`);

const canonicas = new Map();
await enParalelo(rutas, async (ruta) => {
  const r = await pedir(`${BASE}${ruta}`);
  if (r.status !== 200) return fallo('sitemap-no-200', ruta, `HTTP ${r.status} ${r.headers.get('location') ?? r.error ?? ''}`);
  if (/\.(html?|xml|txt)$/.test(ruta) || !(r.headers.get('content-type') ?? '').includes('html')) return;
  const html = await r.text();
  const c = canonicalDe(html);
  canonicas.set(ruta, c);
  const esperada = `https://davidportodiaz.com${ruta}`;
  if (c && c !== esperada) fallo('canonical-distinta-sitemap', ruta, c);
  if (!c) fallo('sin-canonical', ruta, '');
});

// 2. Variantes
function variantes(ruta) {
  const v = [];
  if (ruta.endsWith('/') && ruta !== '/') v.push(['sin-barra', ruta.slice(0, -1)]);
  if (ruta.endsWith('/')) v.push(['index-html', `${ruta}index.html`]);
  v.push(['utm', `${ruta}?utm_source=qa&utm_medium=x`]);
  v.push(['query-vacia', `${ruta}?`]);
  return v;
}
const muestraVar = rutas.filter((r) => !/\.[a-z]+$/.test(r)).filter((_, i) => i % Math.max(1, Math.floor(rutas.length / 150)) === 0);
await enParalelo(muestraVar, async (ruta) => {
  for (const [nombre, v] of variantes(ruta)) {
    let url = `${BASE}${v}`;
    let saltos = 0;
    let r;
    for (; saltos < 6; saltos++) {
      r = await pedir(url);
      const loc = r.headers.get('location');
      if (r.status >= 300 && r.status < 400 && loc) url = new URL(loc, url).href; else break;
    }
    const final = new URL(url);
    if (r.status !== 200) { fallo(`variante-${nombre}-no-200`, v, `HTTP ${r.status} tras ${saltos} saltos`); continue; }
    if (saltos > 1) fallo(`variante-${nombre}-cadena`, v, `${saltos} saltos hasta ${final.pathname}`);
    const html = await r.text();
    const c = canonicalDe(html);
    const esperada = `https://davidportodiaz.com${ruta}`;
    if ((final.pathname + final.search) !== ruta && c !== esperada) fallo(`variante-${nombre}-canonical`, v, `final ${final.pathname}${final.search} canonical ${c}`);
  }
});

// 3. 404 reales
const inexistentes = ['/esto-no-existe-qa/', '/esto-no-existe-qa', '/libros/no-existe-qa-isbn/', '/recomendaciones/no-existe-qa/', '/autores/no-existe-qa/', '/editoriales/no-existe-qa/', '/x.html', '/assets/no-existe-qa.css', '/data/no-existe-qa.json', '/cuaderno/no-existe-qa/'];
let html404 = '';
for (const ruta of inexistentes) {
  const r = await pedir(`${BASE}${ruta}`);
  if (r.status !== 404) { fallo('404-no-es-404', ruta, `HTTP ${r.status} ${r.headers.get('location') ?? ''}`); continue; }
  if (!html404 && (r.headers.get('content-type') ?? '').includes('html')) html404 = await r.text();
}
if (html404) {
  if (!html404.includes('rel="stylesheet"')) fallo('404-sin-estilos', '404', '');
  if (!html404.includes('noindex')) fallo('404-sin-noindex', '404', '');
  if (!html404.includes('href="/mapa-del-sitio/"')) fallo('404-sin-enlaces-utiles', '404', '');
  if (!html404.includes('data-assistant-search-open')) fallo('404-sin-buscador', '404', '');
  // Mayúsculas: el alojamiento distingue mayúsculas (404); la 404 reenvía a minúsculas con JS.
  const js = await (await pedir(`${BASE}/assets/404-redirect.js`)).text();
  if (!js.includes('toLowerCase')) fallo('404-mayusculas-sin-reenvio', '/assets/404-redirect.js', '');
  for (const m of html404.matchAll(/(?:href|src)=["'](\/assets\/[^"'?#]+)/g)) {
    const r = await pedir(`${BASE}${m[1]}`);
    if (r.status !== 200) fallo('404-recurso-roto', m[1], `HTTP ${r.status}`);
  }
}

// 4. Informe
fs.mkdirSync('qa-artifacts', { recursive: true });
fs.writeFileSync(path.join('qa-artifacts', informeNombre), JSON.stringify({ base: baseArg, urls: rutas.length, fallos }, null, 1));
const porTipo = {};
for (const f of fallos) porTipo[f.tipo] = (porTipo[f.tipo] ?? 0) + 1;
console.log(JSON.stringify(porTipo, null, 1));
process.exit(fallos.length ? 1 : 0);
