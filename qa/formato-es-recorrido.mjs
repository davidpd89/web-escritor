// Recorrido de lector: formato español de fechas, precios, números, plurales y comillas en ~80 páginas variadas.
// Uso: node qa/formato-es-recorrido.mjs <publicada|local> [informe.json]
//   publicada = https://davidportodiaz.com, local = http://127.0.0.1:4173 (no se admiten otras URLs).
//   El informe se escribe en qa-artifacts/<nombre-base>; no se aceptan rutas.
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const base = BASES[process.argv[2]];
if (!base) {
  console.error('Base: publicada | local');
  process.exit(2);
}
const nombre = path.basename(process.argv[3] || 'formato-es-recorrido.json');
if (['', '.', '..'].includes(nombre)) {
  console.error('Nombre de informe no válido');
  process.exit(2);
}
const N_FICHAS = Number(process.env.FORMATO_ES_FICHAS || 60);
const N_OTRAS = Number(process.env.FORMATO_ES_OTRAS || 25);

const MESES = 'enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre';
// Cada comprobación es una regex lineal (sin cuantificadores anidados) sobre el texto visible.
const REGLAS = [
  ['fecha ISO a la vista', /\b20\d\d-[01]\d-[0-3]\d\b/g],
  ['mes o día en inglés', /\b(?:January|February|March|April|June|July|August|September|October|November|December|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b/g],
  ['fecha en inglés (Mon DD, YYYY)', /\b(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec) \d{1,2}, \d{4}\b/g],
  ['precio con punto decimal', /\b\d{1,4}\.\d{2} ?€/g],
  ['precio con símbolo delante', /€ ?\d+[.,]\d{2}\b/g],
  ['NaN / undefined / null / [object', /\bNaN\b|\bundefined\b|\[object |\bnull\b/g],
  ['precio 0,00 €', /(?<![\d,.])0,00 ?€/g],
  ['plural 1 + plural', /\b1 (?:libros|páginas|ediciones|reseñas|autores|títulos|obras|valoraciones|votos|resultados|novedades|editoriales|lectores|días|meses|años|horas|minutos)\b/g],
  ['plural N + singular', /\b(?:[2-9]|\d{2,}) (?:libro|página|edición|reseña|autor|título|obra|valoración|voto|resultado|novedad|editorial|lector|día|mes|año)\b/g],
  // RAE: de cuatro cifras no se separa (1656 páginas); desde cinco, sí (26.125). Los ISBN/ASIN tienen 10 o 13 cifras.
  ['miles sin separador (5-9 cifras)', /(?<![\d.,/#_-])\d{5,9}(?![\d.,/_-]|\w)/g],
  ['miles con coma (inglés)', /\b\d{1,3},\d{3} (?:libros|páginas|ediciones|reseñas|autores|títulos|obras|valoraciones|votos|resultados)\b/g],
  ['0 páginas / 0 págs', /(?<![\d,.])0 (?:páginas|págs\.?)/g],
  ['comillas inglesas en lugar de «»', /“[^”\n]{2,80}”/g],
  ['fecha con mes en minúscula mal formada', new RegExp(`\\b\\d{1,2} de (?:${MESES.toUpperCase()}) de \\d{4}\\b`, 'g')],
  ['fecha mayúscula inicial en mes', new RegExp(`\\b\\d{1,2} de (?:${MESES.replace(/\|/g, '|').split('|').map((m) => m[0].toUpperCase() + m.slice(1)).join('|')}) de \\d{4}\\b`, 'g')],
];

async function texto(url) {
  const r = await fetch(url);
  return r.ok ? r.text() : '';
}
async function rutasDe(sitemap, hondo = 0) {
  const xml = await texto(sitemap);
  const locs = [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
  if (!hondo && /<sitemapindex/.test(xml)) {
    const hijos = [];
    for (const l of locs) hijos.push(...(await rutasDe(l, 1)));
    return hijos;
  }
  return locs;
}

function muestra(lista, n, paso) {
  const out = [];
  for (let i = paso % Math.max(1, Math.floor(lista.length / n)); out.length < n && i < lista.length; i += Math.max(1, Math.floor(lista.length / n))) out.push(lista[i]);
  return out;
}

// Cruce con el catálogo (ruta fija del repo): precios y fechas de la ficha frente a data/reading-catalogue/libros.
const CATALOGO = 'data/reading-catalogue/libros';
const porSlug = new Map();
if (fs.existsSync(CATALOGO)) {
  for (const f of fs.readdirSync(CATALOGO)) {
    for (const b of JSON.parse(fs.readFileSync(path.join(CATALOGO, f), 'utf8'))) porSlug.set(b.slug, b);
  }
}
const euros = (c) => `${Math.floor(c / 100)},${String(c % 100).padStart(2, '0')} €`;
const MES = MESES.split('|');
const fechaEs = (iso) => { const [y, m, d] = iso.split('-').map(Number); return `${d} de ${MES[m - 1]} de ${y}`; };
function cruzar(ficha, t) {
  const out = [];
  const permitidos = new Set();
  for (const o of ficha.formatos_compra || []) {
    for (const k of ['precio_centimos', 'precio_referencia_centimos']) if (Number.isInteger(o[k])) permitidos.add(euros(o[k]));
  }
  if (Number.isInteger(ficha.pvp_centimos)) permitidos.add(euros(ficha.pvp_centimos));
  for (const m of t.matchAll(/(?<![\d,.])(\d[\d.]*),(\d{2}) €/g)) {
    if (!permitidos.has(`${m[1].replace(/\./g, '')},${m[2]} €`) && !permitidos.has(m[0])) out.push(`precio ${m[0]} no está en los datos (${[...permitidos].join(' | ') || 'sin precios'})`);
  }
  if (ficha.fecha_publicacion && /^\d{4}-\d{2}-\d{2}$/.test(ficha.fecha_publicacion)) {
    if (!t.includes(fechaEs(ficha.fecha_publicacion))) out.push(`fecha ${fechaEs(ficha.fecha_publicacion)} no aparece en la ficha`);
    const futura = ficha.fecha_publicacion > new Date().toISOString().slice(0, 10);
    if (futura && /\bNovedad\b/.test(t.slice(0, 600))) out.push('novedad futura marcada como «Novedad»');
    if (!futura && /\bPróximamente\b/.test(t.slice(0, 600))) out.push('libro ya publicado marcado «Próximamente»');
  }
  const pg = String(ficha.numero_paginas); const pgPunto = pg.length > 3 ? `${pg.slice(0, -3)}.${pg.slice(-3)}` : pg;
  if (ficha.numero_paginas && !t.includes(`${pg} págin`) && !t.includes(`${pgPunto} págin`)) out.push(`páginas ${ficha.numero_paginas} no aparecen`);
  return out;
}

const todas = (await rutasDe(`${BASES.publicada}/sitemap.xml`)).map((u) => new URL(u).pathname);
const fichas = todas.filter((r) => r.startsWith('/recomendaciones/libros/'));
const otras = todas.filter((r) => !r.startsWith('/recomendaciones/libros/'));
const dia = Number(process.env.FORMATO_ES_TURNO || 0);
const rutas = [...new Set([...muestra(fichas, N_FICHAS, dia), ...muestra(otras, N_OTRAS, dia), '/', '/recomendaciones/', '/cuaderno/', '/lecturas/'])];

const browser = await chromium.launch();
const informe = [];
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1, locale: 'es-ES' });
  for (const ruta of rutas) {
    const page = await ctx.newPage();
    const fallos = [];
    page.on('pageerror', (e) => fallos.push(`js: ${e.message}`));
    page.on('console', (m) => { if (m.type() === 'error') fallos.push(`consola: ${m.text().slice(0, 140)}`); });
    page.on('response', (r) => { if (r.status() >= 400) fallos.push(`http ${r.status()}: ${r.url().slice(0, 140)}`); });
    try {
      await page.goto(base + ruta, { waitUntil: 'load', timeout: 45000 });
      await page.waitForTimeout(500);
      const t = await page.evaluate(() => document.body.innerText);
      const ficha = porSlug.get(ruta.split('/').filter(Boolean).pop());
      if (ficha && ruta.startsWith('/recomendaciones/libros/')) for (const f of cruzar(ficha, t)) fallos.push(`datos: ${f}`);
      for (const [regla, re] of REGLAS) {
        for (const m of t.matchAll(re)) {
          const i = m.index;
          fallos.push(`${regla}: «${t.slice(Math.max(0, i - 30), i + m[0].length + 30).replace(/\s+/g, ' ')}»`);
        }
      }
    } catch (e) {
      fallos.push(`navegación: ${String(e.message).slice(0, 120)}`);
    }
    if (fallos.length) informe.push({ ruta, fallos: [...new Set(fallos)].slice(0, 12) });
    await page.close();
  }
} finally {
  await browser.close();
}
fs.mkdirSync('qa-artifacts', { recursive: true });
fs.writeFileSync(path.join('qa-artifacts', nombre), JSON.stringify({ base, paginas: rutas.length, informe }, null, 1));
console.log(`${rutas.length} páginas, ${informe.length} con hallazgos`);
for (const { ruta, fallos } of informe) console.log(ruta, '\n  ' + fallos.join('\n  '));
process.exit(informe.length ? 1 : 0);
