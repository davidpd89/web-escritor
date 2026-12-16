// Recorrido de lector: portadas e imágenes (ronda 92).
// Uso: node qa/imagenes-portadas-recorrido.mjs <publicada|local> [nombre-informe.json]
// Comprueba por página: 404/5xx, naturalWidth 0, alt vacío/inglés/duplicado, hueco reservado (width+height o
// aspect-ratio), loading="lazy" bajo el pliegue y no en la imagen principal, srcset/sizes y desbordes de texto.
// Base cerrada (sin URLs libres) y el informe va siempre dentro de qa-artifacts/.
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const BASES = { publicada: 'https://davidportodiaz.com', local: 'http://127.0.0.1:4173' };
const clave = process.argv[2] || 'publicada';
if (!Object.hasOwn(BASES, clave)) {
  console.error('Base no válida: usa publicada o local');
  process.exit(2);
}
const BASE = BASES[clave];
const nombre = path.basename(process.argv[3] || 'imagenes-portadas-recorrido.json');
if (['', '.', '..'].includes(nombre)) {
  console.error('Nombre de informe no válido');
  process.exit(2);
}
const SALIDA = path.join('qa-artifacts', nombre);
const N_FICHAS = Number(process.env.QA_FICHAS || 80);
const N_AUTORES = Number(process.env.QA_AUTORES || 20);

function leerCatalogo() {
  const dir = path.join('data', 'reading-catalogue', 'libros');
  const libros = [];
  for (const f of fs.readdirSync(dir).filter((x) => x.endsWith('.json')).sort()) {
    libros.push(...JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8')));
  }
  return libros;
}

function repartir(lista, n) {
  if (lista.length <= n) return lista;
  const paso = lista.length / n;
  return Array.from({ length: n }, (_, i) => lista[Math.floor(i * paso)]);
}

function muestra(libros) {
  const pub = libros.filter((l) => l.estado === 'publicado' && l.slug);
  const sinPortada = pub.filter((l) => !l.portada_local);
  const sinPrecio = pub.filter((l) => !l.pvp_centimos && !(l.formatos_compra || []).some((f) => f.precio_centimos));
  const porFecha = [...pub].sort((a, b) => String(b.fecha_publicacion).localeCompare(String(a.fecha_publicacion)));
  const porAnio = [...pub].filter((l) => l.anio_publicacion).sort((a, b) => a.anio_publicacion - b.anio_publicacion);
  const saga = pub.filter((l) => /\b(vol|n[ºo°]|tomo|libro)\b|\b\d{1,2}\b/i.test(l.titulo || ''));
  const largo = (l) => (l.titulo || '').length + (l.autores || []).join(' ').length + (l.editorial || '').length;
  const provisionales = pub.filter((l) => /^https:\/\/(www\.)?(todostuslibros|amazon)/.test(l.portada_fuente_url || '') && !l.portada_sustituida)
    .sort((a, b) => largo(b) - largo(a));
  const grupos = [
    provisionales.slice(0, Math.ceil(N_FICHAS / 4)),
    repartir(porFecha.slice(0, 400), Math.ceil(N_FICHAS / 5)),
    repartir(porAnio.slice(0, 600), Math.ceil(N_FICHAS / 5)),
    repartir(saga, Math.ceil(N_FICHAS / 5)),
    repartir(sinPortada, Math.ceil(N_FICHAS / 5)),
    repartir(sinPrecio, Math.ceil(N_FICHAS / 5)),
    repartir(pub, Math.ceil(N_FICHAS / 5)),
  ];
  const vistos = new Set();
  const salida = [];
  for (const g of grupos) for (const l of g) if (!vistos.has(l.slug) && salida.length < N_FICHAS) { vistos.add(l.slug); salida.push(l); }
  return salida;
}

// Se ejecuta dentro de la página.
function medirImagenes() {
  const alto = window.innerHeight;
  const esc = (s) => String(s || '').replace(/\s+/g, ' ').trim();
  return [...document.images].map((img) => {
    const r = img.getBoundingClientRect();
    const cs = getComputedStyle(img);
    const vecino = esc((img.closest('a,figure,li,article') || img.parentElement || {}).innerText);
    return {
      src: img.currentSrc || img.src,
      alt: img.getAttribute('alt'),
      natural: [img.naturalWidth, img.naturalHeight],
      completa: img.complete,
      attrs: [img.getAttribute('width'), img.getAttribute('height')],
      aspect: cs.aspectRatio,
      caja: [Math.round(r.width), Math.round(r.height)],
      top: Math.round(r.top + window.scrollY),
      visible: r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none',
      loading: img.getAttribute('loading'),
      fetchpriority: img.getAttribute('fetchpriority'),
      srcset: img.getAttribute('srcset'),
      sizes: img.getAttribute('sizes'),
      vecino: vecino.slice(0, 200),
      pliegue: alto,
    };
  });
}

function medirDesbordes() {
  const fuera = [];
  for (const el of document.querySelectorAll('[class*="cover"],[class*="portada"],[class*="fallback"],[class*="placeholder"]')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none') continue;
    const hijos = [el, ...el.querySelectorAll('*')];
    for (const h of hijos) {
      if (h.scrollWidth > h.clientWidth + 1 && h.clientWidth > 0 && getComputedStyle(h).overflowX !== 'visible') {
        fuera.push({ clase: String(el.className).slice(0, 80), texto: (h.innerText || '').slice(0, 60), sw: h.scrollWidth, cw: h.clientWidth });
      }
    }
  }
  return fuera.slice(0, 5);
}

function medirPortadasTipograficas() {
  const fallos = [];
  for (const p of document.querySelectorAll('.pcover')) {
    const r = p.getBoundingClientRect();
    if (!r.width) continue;
    const marco = p.querySelector('.pcover__frame');
    const m = marco ? marco.getBoundingClientRect() : r;
    for (const parte of p.querySelectorAll('.pcover__a,.pcover__t,.pcover__s,.pcover__e')) {
      const b = parte.getBoundingClientRect();
      if (b.height && (b.bottom > m.bottom + 1 || b.top < m.top - 1 || b.right > m.right + 1 || b.left < m.left - 1)) {
        fallos.push({ parte: parte.className, texto: parte.textContent.slice(0, 50), ancho: Math.round(r.width), b: [b.top - m.top, m.bottom - b.bottom, b.left - m.left, m.right - b.right].map(Math.round) });
      }
    }
    const a = p.querySelector('.pcover__a').getBoundingClientRect();
    const mid = p.querySelector('.pcover__mid').getBoundingClientRect();
    const e = p.querySelector('.pcover__e').getBoundingClientRect();
    if (mid.top < a.bottom - 1 || mid.bottom > e.top + 1) fallos.push({ parte: 'solape', texto: p.textContent.slice(0, 50), ancho: Math.round(r.width), b: [mid.top - a.bottom, e.top - mid.bottom] });
    if (p.scrollHeight > p.clientHeight + 1) fallos.push({ parte: 'scrollHeight', texto: p.textContent.slice(0, 50), ancho: Math.round(r.width), b: [p.scrollHeight, p.clientHeight] });
  }
  return fallos.slice(0, 6);
}

const INGLES = /\b(cover|the|book|of the|image|picture|photo)\b/i;

function evaluar(url, ancho, imgs, desbordes) {
  const fallos = [];
  const marca = (tipo, img, extra = '') => fallos.push({ url, ancho, tipo, src: (img.src || '').slice(-90), alt: img.alt, extra });
  for (const img of imgs) {
    if (!img.visible) continue;
    if (img.completa && img.natural[0] === 0) marca('naturalWidth0', img);
    if (img.alt === null) marca('sin-alt', img);
    else if (img.alt.trim() === '') { if (!img.vecino) marca('alt-vacio-sin-texto-vecino', img); }
    else if (INGLES.test(img.alt)) marca('alt-ingles', img);
    else if (img.vecino && img.alt && esc2(img.vecino) === esc2(img.alt)) marca('alt-duplica-vecino', img);
    if (img.attrs[0] && img.attrs[1] && img.natural[0] > 0) {
      const dif = Math.abs(img.attrs[0] / img.attrs[1] - img.natural[0] / img.natural[1]) / (img.natural[0] / img.natural[1]);
      if (dif > 0.06) marca('proporcion-attrs-distinta-del-fichero', img, `attrs=${img.attrs.join('x')} natural=${img.natural.join('x')}`);
    }
    const reserva = (img.attrs[0] && img.attrs[1]) || (img.aspect && img.aspect !== 'auto');
    if (!reserva) marca('sin-hueco-reservado', img);
    const bajo = img.top > img.pliegue;
    if (bajo && img.loading !== 'lazy') marca('bajo-pliegue-sin-lazy', img, `top=${img.top}`);
    if (!bajo && img.loading === 'lazy' && img.caja[0] * img.caja[1] > 40000 && img.top < 300) marca('principal-con-lazy', img, `top=${img.top}`);
    if (ancho <= 480 && img.natural[0] > img.caja[0] * 3 && img.natural[0] > 600) marca('imagen-enorme-en-movil', img, `natural=${img.natural[0]} caja=${img.caja[0]}`);
    if (img.srcset && !img.sizes && /\d+w/.test(img.srcset)) marca('srcset-w-sin-sizes', img);
  }
  for (const d of desbordes) fallos.push({ url, ancho, tipo: 'texto-desborda', extra: JSON.stringify(d) });
  return fallos;
}
const esc2 = (s) => String(s).toLowerCase().replace(/\s+/g, ' ').trim();

const libros = leerCatalogo();
const fichas = muestra(libros);
const navegador = await chromium.launch();
const resultado = { base: BASE, fichas: fichas.length, paginas: [], fallos: [], red: [], consola: [] };
try {
  const ctxD = await navegador.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
  const ctxM = await navegador.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, isMobile: true });

  async function visitar(ctx, ancho, ruta, titulo) {
    const page = await ctx.newPage();
    const url = BASE + ruta;
    page.on('response', (r) => {
      if (r.status() >= 400) resultado.red.push({ pagina: ruta, status: r.status(), url: r.url().slice(0, 160), tipo: r.request().resourceType() });
    });
    page.on('console', (m) => { if (m.type() === 'error') resultado.consola.push({ pagina: ruta, texto: m.text().slice(0, 200) }); });
    page.on('pageerror', (e) => resultado.consola.push({ pagina: ruta, texto: 'pageerror ' + String(e).slice(0, 200) }));
    try {
      await page.goto(url, { waitUntil: 'load', timeout: 45000 });
      await page.evaluate(async () => {
        const h = document.documentElement.scrollHeight;
        for (let y = 0; y < Math.min(h, 12000); y += 600) { window.scrollTo(0, y); await new Promise((r) => setTimeout(r, 60)); }
        window.scrollTo(0, 0);
      });
      await page.waitForTimeout(500);
      const f0 = [];
      const imgs = await page.evaluate(medirImagenes);
      const desb = await page.evaluate(medirDesbordes);
      for (const d of await page.evaluate(medirPortadasTipograficas)) f0.push({ url: ruta, ancho, tipo: 'portada-tipografica', extra: JSON.stringify(d) });
      const h1 = await page.evaluate(() => (document.querySelector('h1') || {}).innerText || '');
      const f = evaluar(ruta, ancho, imgs, desb);
      f.push(...f0);
      if (titulo) {
        const cubierta = imgs.find((i) => i.visible && /portada|cover|reading-covers/i.test(i.src) && i.top < 1200);
        if (cubierta && cubierta.alt) {
          const base = esc2(titulo).replace(/[^\p{L}\p{N} ]/gu, '').split(' ').filter((w) => w.length > 3).slice(0, 3);
          const alt = esc2(cubierta.alt);
          if (base.length && !base.some((w) => alt.includes(w))) f.push({ url: ruta, ancho, tipo: 'alt-no-coincide-titulo', alt: cubierta.alt, extra: titulo });
        }
      }
      resultado.paginas.push({ ruta, ancho, h1: h1.slice(0, 80), imagenes: imgs.length, fallos: f.length });
      resultado.fallos.push(...f);
    } catch (e) {
      resultado.fallos.push({ url: ruta, ancho, tipo: 'navegacion', extra: String(e).slice(0, 150) });
    } finally {
      await page.close();
    }
  }

  const fijas = ['/', '/recomendaciones/', '/recomendaciones/pagina/2/', '/recomendaciones/autores/', '/recomendaciones/editoriales/', '/libros/', '/las-manecillas-del-recuerdo/'];
  for (const r of fijas) { await visitar(ctxD, 1280, r); await visitar(ctxM, 390, r); }

  // Listas temáticas y autores descubiertos desde el catálogo publicado.
  const descubrir = await ctxD.newPage();
  await descubrir.goto(BASE + '/recomendaciones/', { waitUntil: 'load' });
  const enlaces = await descubrir.evaluate(() => [...document.querySelectorAll('a[href^="/recomendaciones/"]')].map((a) => a.getAttribute('href')));
  await descubrir.goto(BASE + '/recomendaciones/autores/', { waitUntil: 'load' });
  const autoresLinks = await descubrir.evaluate(() => [...document.querySelectorAll('a[href^="/recomendaciones/autores/"]')].map((a) => a.getAttribute('href')));
  await descubrir.close();
  const listas = [...new Set(enlaces.filter((h) => !/\/(libros|autores|editoriales|pagina)\//.test(h) && h !== '/recomendaciones/'))].slice(0, 12);
  const autores = repartir([...new Set(autoresLinks.filter((h) => h !== '/recomendaciones/autores/'))], N_AUTORES);
  for (const r of listas) await visitar(ctxD, 1280, r);
  for (const r of autores) await visitar(ctxD, 1280, r);

  for (let i = 0; i < fichas.length; i++) {
    const l = fichas[i];
    await visitar(ctxD, 1280, `/recomendaciones/libros/${l.slug}/`, l.titulo);
    if (i % 4 === 0) await visitar(ctxM, 390, `/recomendaciones/libros/${l.slug}/`, l.titulo);
  }
} finally {
  await navegador.close();
}
fs.mkdirSync('qa-artifacts', { recursive: true });
fs.writeFileSync(SALIDA, JSON.stringify(resultado, null, 1));
const porTipo = {};
for (const f of resultado.fallos) porTipo[f.tipo] = (porTipo[f.tipo] || 0) + 1;
console.log(JSON.stringify({ paginas: resultado.paginas.length, fallos: porTipo, red4xx: resultado.red.length, consola: resultado.consola.length, informe: SALIDA }, null, 1));
