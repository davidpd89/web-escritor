// Recorrido exploratorio como lector: enlaces de compra y precios en fichas (y portada/listas/autor).
// Uso: node qa/enlaces-compra-lector.mjs [BASE] [N_POR_GRUPO]   (BASE por defecto la web publicada)
// Cruza cada ficha con data/reading-catalogue/libros/*.json. Imprime un resumen y escribe el detalle en
// .ci/enlaces-compra-lector.json. Sale con 1 si hay hallazgos.
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';
import { enLaWeb } from './lib/reading-catalogue.mjs';

const BASE = (process.argv[2] || 'https://davidportodiaz.com').replace(/\/$/, '');
const N = Number(process.argv[3] || 10);
const TAG = 'davidporto-21';
const dir = 'data/reading-catalogue/libros';
const libros = fs.readdirSync(dir).filter(f => f.endsWith('.json')).flatMap(f => JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8')))
  .filter(enLaWeb);

const isbn10 = (i13) => {
  if (!/^978\d{10}$/.test(i13 || '')) return null;
  const d = i13.slice(3, 12).split('').map(Number);
  const s = d.reduce((a, x, k) => a + x * (10 - k), 0);
  const c = (11 - (s % 11)) % 11;
  return d.join('') + (c === 10 ? 'X' : String(c));
};
const euros = (c) => (c / 100).toFixed(2).replace('.', ',') + ' €';
const nombrePrecio = (b) => (b.formatos_compra || []).filter(f => f.precio_centimos);

// Muestra determinista y variada.
const pick = (arr, n) => { const out = []; const step = Math.max(1, Math.floor(arr.length / n)); for (let i = 0; i < arr.length && out.length < n; i += step) out.push(arr[i]); return out; };
const grupos = {
  novedad: libros.filter(b => (b.fecha_publicacion || '') >= '2026-09'),
  clasico: libros.filter(b => b.anio_publicacion && b.anio_publicacion < 1960),
  saga: libros.filter(b => /\b(vol\.?|libro|tomo|parte)\s*\d+|\b#\d+/i.test(b.titulo || '')),
  sinPortada: libros.filter(b => !b.portada_local),
  sinPrecio: libros.filter(b => !nombrePrecio(b).length && !b.pvp_centimos),
  sinFormatos: libros.filter(b => !(b.formatos_compra || []).length),
};
const muestra = [];
for (const [g, arr] of Object.entries(grupos)) for (const b of pick(arr, N)) muestra.push({ g, b });

const hallazgos = [];
const externos = new Map();
const hay = (tipo, url, detalle) => hallazgos.push({ tipo, url, detalle });

const browser = await chromium.launch();
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  let actual = '';
  page.on('console', m => { if (m.type() === 'error' && !/ERR_FAILED/.test(m.text())) hay('consola', actual, m.text().slice(0, 200)); });
  page.on('pageerror', e => hay('pageerror', actual, String(e).slice(0, 200)));
  page.on('response', r => { if (r.status() >= 400 && r.url().startsWith(BASE)) hay('http' + r.status(), actual, r.url()); });
  // No salimos a Amazon ni a otras tiendas: solo se inspeccionan los enlaces.
  await ctx.route(u => !u.href.startsWith(BASE) && !u.href.startsWith('data:'), r => r.abort());

  const revisar = async (url, b) => {
    actual = url;
    const resp = await page.goto(url, { waitUntil: 'load', timeout: 45000 }).catch(e => { hay('navegacion', url, String(e).slice(0, 120)); return null; });
    if (!resp) return;
    if (resp.status() >= 400) { hay('http' + resp.status(), url, 'página'); return; }
    const links = await page.$$eval('a[href]', as => as.map(a => ({ card: (() => { const c = a.closest('article, li, .catalogue-card, section'); return c ? [...document.querySelectorAll('article, li, .catalogue-card, section')].indexOf(c) : -1; })(), href: a.href, rel: a.rel, target: a.target, text: (a.innerText || '').trim().slice(0, 80), cls: a.className, aria: a.getAttribute('aria-label') || '', vis: !!(a.offsetWidth || a.offsetHeight) })));
    const amz = links.filter(l => /(^|\.)amazon\.[a-z.]+$|^amzn\.to$/.test(new URL(l.href).hostname));
    const otras = links.filter(l => /^https?:/.test(l.href) && !l.href.startsWith(BASE) && !amz.includes(l) && /casadellibro|fnac|agapea|bookshop|todostuslibros|lacasadellibro|iberlibro|gandhi|planetadelibros|buscalibre/.test(l.href));
    for (const l of amz) {
      const u = new URL(l.href);
      const esAutor = /\/stores\/author\//.test(u.pathname) || u.hash.toLowerCase() === '#customerreviews';
      if (!esAutor && u.hostname !== 'amzn.to' && u.searchParams.get('tag') !== TAG) hay('tag', url, l.href);
      const rel = new Set(l.rel.split(/\s+/));
      if (!esAutor && !(rel.has('sponsored') && rel.has('nofollow') && rel.has('noopener'))) hay('rel', url, `${l.rel} ${l.href}`);
      if (l.target !== '_blank') hay('target', url, `${l.target || '(vacío)'} ${l.href}`);
      if (/\/dp\/([^/?]+)/.test(u.pathname) && b) {
        const asin = u.pathname.match(/\/dp\/([^/?]+)/)[1];
        const esperados = new Set([isbn10(b.isbn13), ...(b.formatos_compra || []).map(f => (f.url || '').match(/\/dp\/([^/?]+)/)?.[1])].filter(Boolean));
        if (!esperados.has(asin)) hay('asin-ajeno', url, `${asin} no está en datos (${[...esperados].join(',')})`);
      }
      if (u.pathname === '/s' && b) {
        const k = (u.searchParams.get('k') || '').toLowerCase();
        const t = (b.titulo || '').toLowerCase().split(/[:(]/)[0].trim().slice(0, 12);
        if (k && !k.includes(b.isbn13 || '#') && !k.includes(t) && !/kindle|audible/.test(k)) hay('busqueda-ajena', url, `${k} vs ${b.titulo}`);
      }
    }
    // Duplicados exactos entre botones de compra visibles.
    const compra = amz.filter(l => l.vis && /catalogue-buy-link|catalogue-format/.test(l.cls));
    const vistos = new Map();
    for (const l of compra) { const k = l.card + '|' + l.href + '|' + l.cls; vistos.set(k, (vistos.get(k) || 0) + 1); }
    for (const [k, n] of vistos) if (n > 1) hay('boton-duplicado', url, k.slice(0, 160));
    if (b && !amz.some(l => /\/dp\/|\/s(?:\?|$)/.test(new URL(l.href).pathname) || new URL(l.href).pathname === '/s')) hay('sin-enlace-compra', url, b.titulo);
    for (const l of links) if (/^https?:/.test(l.href) && !l.href.startsWith(BASE) && !amz.includes(l)) externos.set(l.href, url);
    for (const l of otras) {
      if (l.target !== '_blank' || !/noopener/.test(l.rel)) hay('rel-otra-tienda', url, `${l.rel}|${l.target} ${l.href}`);
    }
    // Precios mostrados frente a datos.
    const texto = await page.evaluate(() => document.body.innerText);
    for (const m of texto.matchAll(/\d[\d.,]*\s?€|€\s?\d[\d.,]*|\d+\.\d{2}\s?EUR/g)) {
      const s = m[0];
      if (!/^\d{1,3}(\.\d{3})*,\d{2} €$/.test(s) && !/^\d+ €$/.test(s)) hay('formato-precio', url, JSON.stringify(s));
    }
    if (b) {
      const precios = new Set(nombrePrecio(b).map(f => euros(f.precio_centimos)));
      if (b.pvp_centimos) precios.add(euros(b.pvp_centimos));
      for (const f of b.formatos_compra || []) if (f.precio_referencia_centimos) precios.add(euros(f.precio_referencia_centimos));
      const mostrados = [...texto.matchAll(/\d{1,3}(?:\.\d{3})*,\d{2} €/g)].map(m => m[0]);
      for (const s of new Set(mostrados)) if (!precios.has(s)) hay('precio-no-en-datos', url, `${s} (datos: ${[...precios].join(' ') || 'ninguno'})`);
      for (const p of precios) if (nombrePrecio(b).some(f => euros(f.precio_centimos) === p) && !texto.includes(p)) hay('precio-ausente', url, `${p} está en datos y no en la página`);
    }
    return amz;
  };

  let n = 0;
  for (const { g, b } of muestra) {
    await revisar(`${BASE}/recomendaciones/libros/${b.slug}/`, b);
    if (++n % 15 === 0) console.log(`fichas ${n}/${muestra.length}`);
  }
  await page.goto(`${BASE}/recomendaciones/autores/`, { waitUntil: 'load' });
  const autores = (await page.$$eval('a[href*="/recomendaciones/autores/"]', as => [...new Set(as.map(a => new URL(a.href).pathname))].filter(p => p.split('/').filter(Boolean).length === 3)))
    .filter((_, i) => i % 40 === 0).slice(0, 8);
  for (const u of ['/', '/recomendaciones/', '/recomendaciones/autores/', ...autores]) await revisar(BASE + u, null);
  // Externos que no son Amazon: HEAD/GET desde el contexto de la API, sin navegador.
  for (const [href, desde] of [...externos].slice(0, 60)) {
    const r = await ctx.request.fetch(href, { method: 'GET', headers: { 'User-Agent': 'Mozilla/5.0' }, timeout: 15000, failOnStatusCode: false }).catch(() => null);
    if (r && r.status() === 404) hay('externo-404', desde, href);
  }

  // Móvil: el botón de compra de una ficha se puede tocar y abre pestaña nueva (aborta la red externa).
  const movil = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, hasTouch: true, isMobile: true });
  await movil.route(u => !u.href.startsWith(BASE), r => r.abort());
  const pm = await movil.newPage();
  for (const { b } of muestra.filter(x => x.g === 'novedad').slice(0, 5)) {
    const url = `${BASE}/recomendaciones/libros/${b.slug}/`;
    await pm.goto(url, { waitUntil: 'load' });
    const enlace = pm.locator('a.catalogue-buy-link:visible').first();
    if (!(await enlace.count())) { hay('movil-sin-boton', url, b.titulo); continue; }
    const caja = await enlace.boundingBox();
    if (!caja || caja.height < 40) hay('movil-objetivo-pequeno', url, JSON.stringify(caja));
    const [popup] = await Promise.all([pm.context().waitForEvent('page', { timeout: 5000 }).catch(() => null), enlace.tap().catch(e => hay('movil-tap', url, String(e).slice(0, 100)))]);
    if (!popup) hay('movil-sin-pestana', url, 'el toque no abre pestaña');
    else await popup.close();
  }
} finally {
  await browser.close();
}

const resumen = {};
for (const h of hallazgos) resumen[h.tipo] = (resumen[h.tipo] || 0) + 1;
fs.mkdirSync('.ci', { recursive: true });
fs.writeFileSync('.ci/enlaces-compra-lector.json', JSON.stringify({ base: BASE, fichas: muestra.length, hallazgos }, null, 1));
console.log('fichas:', muestra.length, 'resumen:', JSON.stringify(resumen));
for (const h of hallazgos.slice(0, 40)) console.log(h.tipo, '|', h.url.replace(BASE, ''), '|', h.detalle);
process.exit(hallazgos.length ? 1 : 0);
