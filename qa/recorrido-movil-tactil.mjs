import { chromium } from 'playwright';
import fs from 'node:fs/promises';
import { auditTargetSizes } from './target-size-audit.mjs';

// Recorrido exploratorio MOVIL Y TACTIL (samuel82): 360x740 y 414x896 con has_touch/is_mobile.
// Mide por DOM, sin fallar: desbordamiento horizontal, elementos que sobresalen, objetivos tactiles < 24 px o pegados,
// zoom bloqueado, imagenes estiradas, pre/tablas que rompen el ancho, textos cortados, fijos que tapan el boton de compra
// o el pie, errores de consola y 4xx/5xx. Escribe resultados.json y resumen por tipo.
// Uso: MOV_BASE=https://davidportodiaz.com MOV_FICHAS=60 MOV_OUT=qa-artifacts/movil node qa/recorrido-movil-tactil.mjs
const BASE = (process.env.MOV_BASE || 'https://davidportodiaz.com').replace(/\/$/, '');
const OUT = process.env.MOV_OUT || 'qa-artifacts/movil';
const N = Number.parseInt(process.env.MOV_FICHAS || '60', 10);
const OTROS = Number.parseInt(process.env.MOV_OTROS || '14', 10);
const VIEWPORTS = { 'm360': { width: 360, height: 740 }, 'm414': { width: 414, height: 896 } };

async function locs(name) {
  const res = await fetch(`${BASE}/${name}`);
  return [...(await res.text()).matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => new URL(m[1]).pathname);
}
const pick = (l, n) => (l.length <= n ? l : Array.from({ length: n }, (_, i) => l[Math.floor(((i + 0.5) * l.length) / n)]));

const index = await locs('sitemap.xml').catch(() => []);
const hijos = (await Promise.all(index.map((p) => locs(p.slice(1)).catch(() => [])))).flat();
const todas = hijos.length ? hijos : await locs('sitemap-paginas.xml');
const re = (r) => todas.filter((p) => r.test(p));
const tipos = {
  portada: ['/'],
  catalogo: ['/recomendaciones/', '/recomendaciones/categorias/', '/recomendaciones/novedades-de-la-semana/', '/recomendaciones/autores/', '/recomendaciones/editoriales/'],
  ficha: pick(re(/^\/recomendaciones\/libros\/[^/]+\/$/), N),
  autor: pick(re(/^\/recomendaciones\/autores\/[^/]+\/$/), OTROS),
  editorial: pick(re(/^\/recomendaciones\/editoriales\/[^/]+\/$/), OTROS),
  categoria: pick(re(/^\/recomendaciones\/categorias\/.+\/$/), OTROS),
  articulo: pick(re(/^\/cuaderno\/[^/]+\/$/), OTROS),
  otras: pick(re(/^\/(herramientas|guias|recursos|libros|comunidad|premios|ferias|eventos)[^]*$/), OTROS),
};

const MEDIR = () => {
  const vw = document.documentElement.clientWidth;
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const desc = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const out = { vw, scrollW: document.documentElement.scrollWidth, bodyScrollW: document.body.scrollWidth };
  const meta = document.querySelector('meta[name=viewport]')?.content || '';
  out.zoomBloqueado = /user-scalable\s*=\s*(no|0)/i.test(meta) || /maximum-scale\s*=\s*1(\.0)?\b/i.test(meta);
  // elementos que sobresalen (excluye los dentro de contenedores con scroll propio)
  const sobresale = [];
  const enScroll = (e) => { for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) { const o = getComputedStyle(p).overflowX; if (o === 'auto' || o === 'scroll' || o === 'hidden' || o === 'clip') return true; } return false; };
  for (const e of document.body.querySelectorAll('*')) {
    if (!vis(e) || enScroll(e)) continue;
    const s = getComputedStyle(e); if (s.position === 'fixed') continue;
    const r = e.getBoundingClientRect();
    if (r.right > vw + 1 || r.left < -1) sobresale.push(desc(e) + ' [' + Math.round(r.left) + ',' + Math.round(r.right) + ']');
    if (sobresale.length > 6) break;
  }
  out.sobresale = sobresale;
  // objetivos tactiles
  const peq = []; const pegados = [];
  const objetivos = [...document.querySelectorAll('a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[tabindex]:not([tabindex="-1"])')].filter(vis);
  const rects = [];
  for (const e of objetivos) {
    const r = e.getBoundingClientRect();
    if (r.bottom < 0 || r.top > 1e5) continue;
    const display = getComputedStyle(e).display;
    // excepcion WCAG 2.5.8: enlace dentro de una frase (el bloque tiene >30 caracteres de texto que no son enlaces)
    let enLinea = false;
    if (display === 'inline' && e.tagName === 'A') {
      const bloque = e.closest('p,li,dd,td,figcaption,blockquote,div,section,nav');
      if (bloque) { const enl = [...bloque.querySelectorAll('a')].reduce((n, a) => n + a.textContent.length, 0); enLinea = bloque.textContent.length - enl > 30; }
    }
    const chico = r.width < 24 || r.height < 24;
    if (chico && !enLinea && !e.closest('.sr-only,.visually-hidden') && !e.classList.contains('sr-only') && !e.closest('[hidden],[aria-hidden=true]')) peq.push(desc(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height) + ' «' + (e.textContent || e.getAttribute('aria-label') || '').trim().slice(0, 24) + '»');
    if (!enLinea) rects.push({ e, r });
  }
  for (let i = 0; i < rects.length && pegados.length < 5; i++) for (let j = i + 1; j < rects.length; j++) {
    const a = rects[i].r, b = rects[j].r;
    if (rects[i].e.contains(rects[j].e) || rects[j].e.contains(rects[i].e)) continue;
    const dx = Math.max(0, Math.max(a.left, b.left) - Math.min(a.right, b.right));
    const dy = Math.max(0, Math.max(a.top, b.top) - Math.min(a.bottom, b.bottom));
    const solapa = Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 2;
    if (solapa && (a.width < 44 || a.height < 24 || b.width < 44 || b.height < 24)) { pegados.push('solape ' + desc(rects[i].e) + ' / ' + desc(rects[j].e)); break; }
    if (!solapa && dx < 4 && dy < 4 && (a.width < 24 || a.height < 24) && (b.width < 24 || b.height < 24)) { pegados.push('pegados ' + desc(rects[i].e) + ' / ' + desc(rects[j].e)); break; }
  }
  out.pequenos = peq.slice(0, 8); out.nPequenos = peq.length; out.pegados = pegados;
  // imagenes estiradas / rotas
  const img = [];
  for (const e of document.images) {
    if (!vis(e)) continue;
    if (e.complete && e.naturalWidth === 0 && e.currentSrc) { img.push('rota ' + e.currentSrc.slice(-50)); continue; }
    if (!e.naturalWidth) continue;
    const fit = getComputedStyle(e).objectFit;
    if (fit !== 'fill') continue;
    const r = e.getBoundingClientRect();
    const k = (r.width / r.height) / (e.naturalWidth / e.naturalHeight);
    if (r.width > 20 && (k > 1.08 || k < 0.92)) img.push('estirada ' + (e.currentSrc || '').slice(-50) + ' x' + k.toFixed(2));
  }
  out.imagenes = img.slice(0, 5);
  // pre/tablas/codigo que rompen
  const bloques = [];
  for (const e of document.querySelectorAll('pre,table,code,kbd,iframe,video,svg')) {
    if (!vis(e) || e.closest('svg') && e.tagName !== 'SVG') continue;
    const r = e.getBoundingClientRect();
    if (r.width > vw + 1 || r.right > vw + 1) {
      const s = getComputedStyle(e.parentElement);
      if (!['auto', 'scroll'].includes(s.overflowX)) bloques.push(desc(e) + ' w=' + Math.round(r.width));
    }
  }
  out.bloques = bloques.slice(0, 5);
  // texto cortado: overflow hidden con contenido mas ancho y sin ellipsis
  const cortado = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (!vis(e) || !e.childNodes.length || e.closest('.sr-only,.visually-hidden')) continue;
    const s = getComputedStyle(e);
    if ((s.overflowX === 'hidden' || s.overflowX === 'clip') && e.scrollWidth > e.clientWidth + 2 && s.textOverflow !== 'ellipsis' && (e.textContent || '').trim().length > 3 && !/^(img|svg|picture|video|canvas)$/i.test(e.tagName))
      cortado.push(desc(e) + ' ' + e.scrollWidth + '>' + e.clientWidth + ' «' + e.textContent.trim().slice(0, 30) + '»');
    if (cortado.length > 4) break;
  }
  out.cortado = cortado;
  // fijos/pegajosos: que no tapen mas de 1/3 de la pantalla
  const fijos = [];
  for (const e of document.body.querySelectorAll('*')) {
    const s = getComputedStyle(e); if (s.position !== 'fixed' && s.position !== 'sticky') continue;
    if (!vis(e)) continue; const r = e.getBoundingClientRect();
    if (r.height > innerHeight * 0.34 && r.width > vw * 0.5 && r.top <= innerHeight && r.bottom >= 0) fijos.push(desc(e) + ' h=' + Math.round(r.height));
  }
  out.fijosGrandes = fijos.slice(0, 4);
  // texto muy pequeno
  out.h1 = document.querySelector('h1')?.textContent.trim().slice(0, 60) || null;
  out.tieneCompra = !!document.querySelector('a[href*="amazon"],a[href*="amzn"]');
  out.tienePortada = !!document.querySelector('main img, .catalogue-cover img, [class*=cover] img');
  return out;
};

// ¿algo fijo tapa el boton de compra o el pie al llegar a ellos?
const TAPADO = async (page) => {
  return page.evaluate(() => {
    const res = [];
    const prueba = (e, etiqueta) => {
      e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect();
      if (r.width === 0) return;
      const pts = [[r.left + r.width / 2, r.top + r.height / 2], [r.left + 3, r.top + r.height / 2]];
      for (const [x, y] of pts) { const t = document.elementFromPoint(x, y); if (t && t !== e && !e.contains(t) && !t.contains(e)) { res.push(etiqueta + ' tapado por ' + t.tagName.toLowerCase() + '.' + String(t.className).slice(0, 40)); break; } }
    };
    const buy = document.querySelector('a[href*="amazon"],a[href*="amzn"]'); if (buy) prueba(buy, 'compra');
    window.scrollTo(0, document.documentElement.scrollHeight);
    const foot = document.querySelector('footer a[href], footer button');
    if (foot) { const r = foot.getBoundingClientRect(); const t = document.elementFromPoint(r.left + r.width / 2, Math.min(r.top + r.height / 2, innerHeight - 1)); if (t && t !== foot && !foot.contains(t) && !t.contains(foot) && r.top < innerHeight && r.bottom > 0) res.push('pie tapado por ' + t.tagName.toLowerCase() + '.' + String(t.className).slice(0, 40)); }
    window.scrollTo(0, 0);
    return res;
  });
};

await fs.mkdir(OUT, { recursive: true });
const browser = await chromium.launch();
const resultados = [];
const bases = new Set([new URL(BASE).origin]);
try {
  for (const [vn, vp] of Object.entries(VIEWPORTS)) {
    const ctx = await browser.newContext({ viewport: vp, hasTouch: true, isMobile: true, deviceScaleFactor: 1, locale: 'es-ES' });
    const page = await ctx.newPage();
    let errs = [];
    page.on('console', (m) => { if (m.type() === 'error') errs.push('console: ' + m.text().slice(0, 140)); });
    page.on('pageerror', (e) => errs.push('pageerror: ' + String(e.message).slice(0, 140)));
    page.on('response', (r) => { if (r.status() >= 400 && bases.has(new URL(r.url()).origin)) errs.push(r.status() + ' ' + r.url().slice(-80)); });
    for (const [tipo, rutas] of Object.entries(tipos)) for (const ruta of rutas) {
      errs = [];
      let r = { vp: vn, tipo, ruta };
      try {
        const resp = await page.goto(BASE + ruta, { waitUntil: 'load', timeout: 45000 });
        r.status = resp?.status();
        await page.waitForTimeout(700);
        Object.assign(r, await page.evaluate(MEDIR));
        // criterio WCAG 2.5.8 del repo (excepciones de espacio, en linea y equivalente): qa/target-size-audit.mjs
        const ts = await auditTargetSizes(page, { minimum: 24 });
        r.objetivosFallan = (ts.failures || []).map((f) => `${f.selector || f.target || JSON.stringify(f).slice(0, 80)} ${f.width ?? ''}x${f.height ?? ''}`.slice(0, 120));
        r.tapado = await TAPADO(page);
        r.errores = [...errs];
        const raro = r.scrollW > r.vw || r.sobresale?.length || r.pegados?.length || r.imagenes?.length || r.bloques?.length || r.cortado?.length || r.tapado?.length || r.fijosGrandes?.length || r.zoomBloqueado;
        if (raro) { const f = `${OUT}/${vn}-${tipo}-${ruta.replace(/[^a-z0-9]+/gi, '_').slice(0, 60)}.png`; await page.screenshot({ path: f }); r.captura = f; }
      } catch (e) { r.fallo = String(e.message).slice(0, 160); }
      resultados.push(r);
    }
    await ctx.close();
  }
} finally { await browser.close(); }
await fs.writeFile(`${OUT}/resultados.json`, JSON.stringify(resultados, null, 1));
const cuenta = (f) => resultados.filter((r) => f(r)).length;
console.log('paginas x viewport:', resultados.length, 'paginas distintas:', new Set(resultados.map((r) => r.ruta)).size);
console.log('desbordamiento horizontal:', cuenta((r) => r.scrollW > r.vw), '| sobresalen:', cuenta((r) => r.sobresale?.length), '| zoom bloqueado:', cuenta((r) => r.zoomBloqueado),
  '| con objetivos <24px:', cuenta((r) => r.nPequenos), '| objetivos que fallan WCAG 2.5.8:', cuenta((r) => r.objetivosFallan?.length), '| pegados:', cuenta((r) => r.pegados?.length), '| imagenes raras:', cuenta((r) => r.imagenes?.length),
  '| bloques:', cuenta((r) => r.bloques?.length), '| cortado:', cuenta((r) => r.cortado?.length), '| tapado:', cuenta((r) => r.tapado?.length), '| fijos grandes:', cuenta((r) => r.fijosGrandes?.length),
  '| errores:', cuenta((r) => r.errores?.length), '| fallos:', cuenta((r) => r.fallo));
const agr = {};
for (const r of resultados) for (const k of ['sobresale', 'pequenos', 'objetivosFallan', 'pegados', 'imagenes', 'bloques', 'cortado', 'tapado', 'fijosGrandes', 'errores'])
  for (const v of r[k] || []) { const clave = k + ' | ' + v.replace(/\d+(?:x\d+)?/g, (m) => {
    if (m.includes('x')) return 'AxB';
    return m.length >= 3 ? 'N' : m;
  }).slice(0, 90); (agr[clave] ||= { n: 0, ej: r.tipo + ' ' + r.ruta }).n++; }
for (const [k, v] of Object.entries(agr).sort((a, b) => b[1].n - a[1].n).slice(0, 40)) console.log(String(v.n).padStart(4), k, '←', v.ej);
