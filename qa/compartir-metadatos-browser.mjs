// Recorrido como lector de pestaña, compartir y metadatos sociales (ronda 87).
// Uso: node qa/compartir-metadatos-browser.mjs <publicada|local> [informe.json]
// La base se elige entre dos valores fijos; el informe se escribe siempre dentro de qa-artifacts/.
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const ORIGEN_SITEMAP = 'https://davidportodiaz.com';
const baseNombre = process.argv[2] || 'publicada';
if (!Object.hasOwn(BASES, baseNombre)) {
  console.error('Base no válida: usa publicada o local');
  process.exit(2);
}
const BASE = BASES[baseNombre];
const informeArg = process.argv[3] || 'compartir-metadatos.json';
const informeNombre = path.basename(informeArg);
if (['', '.', '..'].includes(informeNombre)) {
  console.error('Nombre de informe no válido');
  process.exit(2);
}
const INFORME = path.join('qa-artifacts', informeNombre);

const N_FICHAS = 60;
const N_OTRAS = 80;
const hallazgos = [];
const fallo = (url, regla, detalle) => hallazgos.push({ url, regla, detalle });

async function texto(url) {
  const r = await fetch(url, { redirect: 'follow' });
  return { status: r.status, cuerpo: await r.text(), tipo: r.headers.get('content-type') || '' };
}
function locs(xml) {
  return [...xml.matchAll(/<loc>([^<]*)<\/loc>/g)].map((m) => m[1]);
}
function repartido(lista, n) {
  if (lista.length <= n) return lista;
  const paso = lista.length / n;
  return Array.from({ length: n }, (_, i) => lista[Math.floor(i * paso)]);
}
const aLocal = (u) => u.replace(ORIGEN_SITEMAP, BASE);

async function urlsMuestra() {
  const indice = locs((await texto(`${BASE}/sitemap.xml`)).cuerpo).map(aLocal);
  const grupos = { fichas: [], autores: [], editoriales: [], paginas: [] };
  for (const sm of indice) {
    const nombre = sm.split('/').pop();
    const clave = nombre.startsWith('sitemap-libros') ? 'fichas'
      : nombre.startsWith('sitemap-autores') ? 'autores'
        : nombre.startsWith('sitemap-editoriales') ? 'editoriales' : 'paginas';
    const r = await texto(sm);
    if (r.status === 200) grupos[clave].push(...locs(r.cuerpo).map(aLocal));
  }
  const otras = [
    ...repartido(grupos.paginas, N_OTRAS - 20),
    ...repartido(grupos.autores, 10),
    ...repartido(grupos.editoriales, 10),
  ];
  return { fichas: repartido(grupos.fichas, N_FICHAS), otras: [...new Set(otras)] };
}

const meta = (html, atr, val) => {
  const re = new RegExp(`<meta\\s[^>]*${atr}=["']${val}["'][^>]*>`, 'i');
  const m = html.match(re);
  if (!m) return null;
  const c = m[0].match(/content=("([^"]*)"|'([^']*)')/i);
  return c ? (c[2] ?? c[3]) : null;
};
const enlaceRel = (html, rel) => {
  const out = [];
  for (const m of html.matchAll(/<link\s[^>]*>/gi)) {
    if (new RegExp(`rel=["'][^"']*\\b${rel}\\b`, 'i').test(m[0])) {
      const h = m[0].match(/href=("([^"]*)"|'([^']*)')/i);
      if (h) out.push({ href: h[2] ?? h[3], etiqueta: m[0] });
    }
  }
  return out;
};
const absoluta = (href, pagina) => new URL(href, pagina).href;
const ENTIDAD = /&(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-f]+);/i;
const RECURSOS = new Map();
async function estado(url, tipoEsperado) {
  if (!RECURSOS.has(url)) {
    let res;
    try {
      let r = await fetch(url, { method: 'HEAD', redirect: 'follow' });
      if (r.status === 405 || r.status === 403) r = await fetch(url, { redirect: 'follow' });
      res = { status: r.status, tipo: r.headers.get('content-type') || '' };
    } catch (e) { res = { status: 0, tipo: String(e.message) }; }
    RECURSOS.set(url, res);
  }
  return RECURSOS.get(url);
}

const titulos = new Map();
const descripciones = new Map();
const feeds = new Set();

async function revisar(page, url, esFicha) {
  const errores = [];
  const alErr = (m) => { if (m.type() === 'error') errores.push(m.text().slice(0, 160)); };
  const alResp = (r) => { if (r.status() >= 400) errores.push(`${r.status()} ${r.url().slice(0, 140)}`); };
  page.on('console', alErr);
  page.on('response', alResp);
  const resp = await page.goto(url, { waitUntil: 'load', timeout: 45000 }).catch((e) => ({ error: e }));
  if (!resp || resp.error) { fallo(url, 'carga', String(resp?.error?.message || 'sin respuesta')); page.off('console', alErr); page.off('response', alResp); return; }
  const status = resp.status();
  const html = await resp.text();
  if (status >= 400 && !url.includes('ronda87')) { fallo(url, 'estado', String(status)); }
  const tituloDom = await page.title();
  const rutaPag = new URL(url).pathname;
  const es404 = status === 404;

  // Pestaña
  if (!tituloDom.trim()) fallo(url, 'title-vacio', '');
  if (tituloDom.length > 75) fallo(url, 'title-largo', `${tituloDom.length}: ${tituloDom}`);
  if (ENTIDAD.test(tituloDom)) fallo(url, 'title-entidad', tituloDom);
  if (/\bundefined\b|\bnull\b|\bNaN\b|\[object/.test(tituloDom)) fallo(url, 'title-basura', tituloDom);
  const sitio = (tituloDom.match(/David Porto/gi) || []).length;
  if (sitio > 1) fallo(url, 'title-sitio-duplicado', tituloDom);
  const partes = tituloDom.split(/\s[|—–-]\s/).map((s) => s.trim().toLowerCase());
  if (new Set(partes).size !== partes.length) fallo(url, 'title-parte-repetida', tituloDom);
  if (!es404) {
    if (titulos.has(tituloDom)) fallo(url, 'title-duplicado', `${tituloDom} (igual que ${titulos.get(tituloDom)})`);
    else titulos.set(tituloDom, url);
  }

  // Descripción
  const desc = meta(html, 'name', 'description');
  if (!desc) fallo(url, 'description-ausente', '');
  else {
    if (ENTIDAD.test(desc)) fallo(url, 'description-entidad', desc.slice(0, 120));
    if (/\bundefined\b|\bnull\b|\bNaN\b/.test(desc)) fallo(url, 'description-basura', desc.slice(0, 120));
    if (desc.length < 50 || desc.length > 320) fallo(url, 'description-longitud', `${desc.length}`);
    if (!es404) {
      if (descripciones.has(desc)) fallo(url, 'description-duplicada', `igual que ${descripciones.get(desc)}`);
      else descripciones.set(desc, url);
    }
  }

  // Sociales
  const og = Object.fromEntries(['title', 'description', 'image', 'url', 'type'].map((k) => [k, meta(html, 'property', `og:${k}`)]));
  const card = meta(html, 'name', 'twitter:card');
  if (!es404) {
    for (const k of ['title', 'description', 'image', 'url']) if (!og[k]) fallo(url, `og-${k}-ausente`, '');
    if (!card) fallo(url, 'twitter-card-ausente', '');
  }
  for (const k of ['title', 'description']) if (og[k] && ENTIDAD.test(og[k])) fallo(url, `og-${k}-entidad`, og[k].slice(0, 120));
  const canon = enlaceRel(html, 'canonical')[0]?.href;
  if (!es404) {
    if (!canon) fallo(url, 'canonical-ausente', '');
    else if (og.url && canon !== og.url) fallo(url, 'canonical-distinto-og-url', `${canon} / ${og.url}`);
    if (canon && new URL(canon).pathname.replace(/index\.html$/, '') !== rutaPag.replace(/index\.html$/, '') && status === 200) {
      fallo(url, 'canonical-otra-ruta', canon);
    }
  }
  if (og.image) {
    const abs = absoluta(og.image, url);
    const aServir = abs.replace(ORIGEN_SITEMAP, BASE);
    const e = await estado(aServir);
    if (e.status !== 200) fallo(url, 'og-image-no-200', `${e.status} ${og.image}`);
    else if (!/^image\//i.test(e.tipo)) fallo(url, 'og-image-no-imagen', `${e.tipo} ${og.image}`);
    if (esFicha && /og-default|logo|favicon|placeholder|sin-portada/i.test(og.image)) fallo(url, 'og-image-generica-en-ficha', og.image);
    if (esFicha && og.title) {
      const pj = await page.evaluate(() => {
        const i = document.querySelector('.reading-cover img, .book-cover img, img[class*=cover]');
        return i ? i.currentSrc || i.src : null;
      });
      if (pj) {
        const a = path.basename(new URL(pj).pathname).replace(/\.\w+$/, '').replace(/-\d{3,4}$/, '');
        const b = path.basename(new URL(abs).pathname).replace(/\.\w+$/, '').replace(/-\d{3,4}$/, '');
        if (a !== b) fallo(url, 'og-image-no-es-la-portada', `og=${og.image} página=${pj}`);
      }
    }
  }

  // Iconos y manifest
  if (!es404) {
    for (const rel of ['icon', 'apple-touch-icon', 'manifest']) {
      const ls = enlaceRel(html, rel);
      if (!ls.length) { fallo(url, `${rel}-ausente`, ''); continue; }
      for (const l of ls) {
        const e = await estado(absoluta(l.href, url).replace(ORIGEN_SITEMAP, BASE));
        if (e.status !== 200) fallo(url, `${rel}-no-200`, `${e.status} ${l.href}`);
      }
    }
  }
  for (const l of enlaceRel(html, 'alternate')) {
    if (/rss|atom|xml/i.test(l.etiqueta)) feeds.add(absoluta(l.href, url).replace(ORIGEN_SITEMAP, BASE));
  }

  // Botones de compartir
  const botones = await page.evaluate(() => {
    const out = [];
    for (const a of document.querySelectorAll('a[href]')) {
      const h = a.getAttribute('href');
      if (/twitter\.com\/intent|x\.com\/intent|facebook\.com\/sharer|wa\.me|api\.whatsapp|t\.me\/share|linkedin\.com\/(sharing|shareArticle)|pinterest\.com\/pin\/create|bsky\.app\/intent|mailto:\?/i.test(h)) out.push({ h, t: a.textContent.trim().slice(0, 40) });
    }
    for (const b of document.querySelectorAll('[data-share],[data-share-url],button[class*=share],button[id*=share]')) {
      out.push({ h: b.getAttribute('data-share-url') || b.getAttribute('data-share') || '', t: 'btn:' + b.textContent.trim().slice(0, 30) });
    }
    return out;
  });
  for (const b of botones) {
    if (b.h.startsWith('http') || b.h.startsWith('mailto')) {
      const dec = decodeURIComponent(b.h);
      if (/undefined|null|\[object/.test(dec)) fallo(url, 'compartir-basura', b.h.slice(0, 160));
      const destino = (canon || url).replace(ORIGEN_SITEMAP, '');
      if (!dec.includes(new URL(canon || url).pathname.replace(/index\.html$/, '')) && !dec.includes(destino)) fallo(url, 'compartir-url-ajena', b.h.slice(0, 160));
    }
  }
  page.off('console', alErr);
  page.off('response', alResp);
  const utiles = errores.filter((e) => !/analytics|googletagmanager|cloudflareinsights|beacon/i.test(e) && !(es404 && /(?:^404 )|(?:status of 404)/.test(e)));
  if (utiles.length) fallo(url, 'consola-o-red', utiles.slice(0, 3).join(' | '));
}

async function revisarFeed(url) {
  const r = await texto(url);
  if (r.status !== 200) return fallo(url, 'feed-no-200', String(r.status));
  if (!/^\s*<\?xml|^\s*<(rss|feed)/.test(r.cuerpo)) return fallo(url, 'feed-no-xml', r.cuerpo.slice(0, 60));
  if (/&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-f]+;)/i.test(r.cuerpo.replace(/<!\[CDATA\[[\s\S]*?\]\]>/g, ''))) fallo(url, 'feed-ampersand-sin-escapar', '');
  const enlaces = [...r.cuerpo.matchAll(/<link>([^<]+)<\/link>|<link[^>]*href="([^"]+)"/g)].map((m) => m[1] || m[2]).filter((u) => /^https?:/.test(u));
  for (const u of repartido([...new Set(enlaces)], 12)) {
    const e = await estado(u.replace(ORIGEN_SITEMAP, BASE));
    if (e.status !== 200) fallo(url, 'feed-enlace-roto', `${e.status} ${u}`);
  }
}

const { fichas, otras } = await urlsMuestra();
const rutas404 = [`${BASE}/esta-pagina-no-existe-ronda87/`];
const navegador = await chromium.launch();
try {
  const ctx = await navegador.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  for (const u of otras) await revisar(page, u, false);
  for (const u of fichas) await revisar(page, u, true);
  for (const u of rutas404) await revisar(page, u, false);
  for (const f of feeds) await revisarFeed(f);
} finally {
  await navegador.close();
}
fs.mkdirSync('qa-artifacts', { recursive: true });
fs.writeFileSync(INFORME, JSON.stringify({ base: BASE, paginas: otras.length + fichas.length + 1, feeds: [...feeds], hallazgos }, null, 2));
const porRegla = {};
for (const h of hallazgos) porRegla[h.regla] = (porRegla[h.regla] || 0) + 1;
console.log(`Páginas: ${otras.length} + ${fichas.length} fichas; feeds: ${feeds.size}; hallazgos: ${hallazgos.length}`);
console.log(JSON.stringify(porRegla));
process.exit(hallazgos.length ? 1 : 0);
