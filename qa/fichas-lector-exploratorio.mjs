// Prueba exploratoria "de lector real" sobre fichas de libro, autor, editorial y género.
// Uso: QA_ORIGIN=https://davidportodiaz.com QA_OUT=qa-artifacts/fichas node qa/fichas-lector-exploratorio.mjs
// Escribe <QA_OUT>/hallazgos.json (+ capturas de lo raro). No falla el proceso: es exploratorio.
import { chromium } from "playwright";
import fs from "node:fs/promises";

const origin = process.env.QA_ORIGIN || "https://davidportodiaz.com";
const out = process.env.QA_OUT || "qa-artifacts/fichas";
const N = Number(process.env.QA_FICHAS || 60);
await fs.mkdir(out, { recursive: true });

// --- selección variada de fichas (semilla fija) ---
let seed = 71;
const rnd = () => ((seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296);
async function locs(name) {
  const x = await (await fetch(`${origin}/${name}.xml`)).text();
  return [...x.matchAll(/<loc>([^<]+)/g)].map((m) => m[1].replace(/^https?:\/\/[^/]+/, ""));
}
const indice = await (await fetch(`${origin}/sitemap.xml`)).text();
const nombresLibros = [...indice.matchAll(/\/(sitemap-libros-[a-z0-9-]+)\.xml/g)].map((m) => m[1]);
const libros = (await Promise.all(nombresLibros.map(locs))).flat();
const muestra = Array.from({ length: Math.min(500, libros.length) }, () => libros[Math.floor(rnd() * libros.length)]);
const feats = [];
let idx = 0;
await Promise.all(Array.from({ length: 8 }, async () => {
  while (idx < muestra.length) {
    const u = muestra[idx++];
    try {
      const h = await (await fetch(origin + u)).text();
      const f = {
        u,
        sinPortada: !/class="catalogue-book-cover"/.test(h),
        saga: /catalogue-series|Saga|serie-/i.test(h),
        preventa: /preventa|Reserva|Pre-?order/i.test(h),
        sinPrecio: !/catalogue-buy-link/.test(h),
        largo: (h.match(/<h1>([^<]*)/)?.[1] || "").length > 70,
        otraVez: false,
      };
      feats.push(f);
    } catch {}
  }
}));
const elegidas = [];
const tomar = (pred, n) => { for (const f of feats.filter((f) => pred(f))) { if (elegidas.length >= N || n <= 0) break; if (!elegidas.includes(f.u)) { elegidas.push(f.u); n--; } } };
tomar((f) => f.sinPortada, 8); tomar((f) => f.saga, 8); tomar((f) => f.preventa, 8);
tomar((f) => f.sinPrecio, 8); tomar((f) => f.largo, 8); tomar(() => true, N);

const browser = await chromium.launch();
const hallazgos = [];
const vistos = new Set();
function anota(h) { const k = h.tipo + "|" + h.url + "|" + (h.detalle || "").slice(0, 80) + "|" + h.vp; if (!vistos.has(k)) { vistos.add(k); hallazgos.push(h); } }

const vps = [
  { nombre: "movil", viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 1 },
  { nombre: "escritorio", viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 },
];

async function revisar(page, url, vp, extra = {}) {
  const pagina = new URL(url, origin).pathname;
  const dom = await page.evaluate(() => {
    const r = {};
    const de = document.documentElement;
    r.desborda = de.scrollWidth > de.clientWidth + 1;
    r.anchoDoc = [de.scrollWidth, de.clientWidth];
    const vw = de.clientWidth;
    r.fuera = [];
    r.cortados = [];
    r.imgRotas = [];
    for (const el of document.querySelectorAll("main *, header *, footer *")) {
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden") continue;
      const b = el.getBoundingClientRect();
      if (!b.width || !b.height) continue;
      if (el.tagName === "IMG" && el.complete && el.naturalWidth === 0 && el.currentSrc) r.imgRotas.push(el.currentSrc);
      if (b.right > vw + 2 && !el.closest("[data-related-carousel] ul, [data-related-carousel] li, .sr-only, table, pre, code")) {
        const pad = el.closest("[style*='overflow'], .carousel, [class*=scroll]");
        if (!pad && r.fuera.length < 5) r.fuera.push(`${el.tagName.toLowerCase()}.${String(el.className).slice(0, 40)} right=${Math.round(b.right)}`);
      }
      if (/(hidden|clip)/.test(cs.overflow + cs.overflowX) && el.scrollWidth > el.clientWidth + 2 && el.clientWidth > 4 && !el.matches("img,svg")
        && cs.textOverflow !== "ellipsis" && !el.closest(".sr-only") && el.textContent.trim() && r.cortados.length < 5)
        r.cortados.push(`${el.tagName.toLowerCase()}.${String(el.className).slice(0, 40)} ${el.scrollWidth}>${el.clientWidth} «${el.textContent.trim().slice(0, 50)}»`);
    }
    // solapes entre elementos interactivos visibles
    const ints = [...document.querySelectorAll("main a, main button, main summary, header a, header button")]
      .filter((e) => { if (e.closest("[data-related-carousel]")) return false; const b = e.getBoundingClientRect(); const cs = getComputedStyle(e); return b.width > 4 && b.height > 4 && cs.visibility !== "hidden" && cs.display !== "none" && !e.closest("[aria-hidden=true]") && e.tabIndex >= 0; })
      .map((e) => ({ e, b: e.getBoundingClientRect() }));
    r.solapes = [];
    for (let i = 0; i < ints.length && r.solapes.length < 4; i++) for (let j = i + 1; j < ints.length; j++) {
      const a = ints[i], c = ints[j];
      if (a.e.contains(c.e) || c.e.contains(a.e)) continue;
      const w = Math.min(a.b.right, c.b.right) - Math.max(a.b.left, c.b.left);
      const h = Math.min(a.b.bottom, c.b.bottom) - Math.max(a.b.top, c.b.top);
      if (w > 6 && h > 6) { r.solapes.push(`${a.e.textContent.trim().slice(0, 25)} × ${c.e.textContent.trim().slice(0, 25)}`); break; }
    }
    // coherencia
    const h1 = document.querySelector("h1")?.textContent.trim() || "";
    r.h1 = h1;
    r.vacia = (document.querySelector("main")?.innerText || "").trim().length < 80;
    const ld = [...document.querySelectorAll('script[type="application/ld+json"]')].map((s) => { try { return JSON.parse(s.textContent); } catch { return { _roto: true }; } });
    r.ldRoto = ld.some((x) => x._roto);
    r.ld = JSON.stringify(ld).slice(0, 6000);
    r.fecha = document.querySelector("time.catalogue-date")?.getAttribute("datetime") || "";
    r.fechaTexto = document.querySelector("time.catalogue-date")?.textContent || "";
    r.novedadVisible = !!document.querySelector(".catalogue-novelty:not([hidden])");
    r.precios = [...document.querySelectorAll(".catalogue-format strong, .catalogue-buy-link")].map((e) => e.textContent.trim());
    r.autor = document.querySelector(".catalogue-author")?.textContent.trim() || "";
    r.sinopsis = document.querySelector("[data-catalogue-description]")?.textContent.trim() || "";
    r.titleTag = document.title;
    r.canonical = document.querySelector('link[rel=canonical]')?.href || "";
    r.textoRaro = (document.body.innerText.match(/undefined|NaN|\[object|null\b|\{\{|%s|None\b/g) || []).slice(0, 3);
    r.enlaces = [...document.querySelectorAll("main a[href], header a[href]")].map((a) => a.getAttribute("href")).filter((h) => h && h.startsWith("/") && !h.startsWith("//"));
    return r;
  });
  const reg = (tipo, detalle) => anota({ tipo, url: pagina, vp: vp.nombre, detalle, ...extra });
  if (dom.desborda) reg("desborda-horizontal", `scrollWidth ${dom.anchoDoc[0]} > ${dom.anchoDoc[1]}`);
  for (const f of dom.fuera) reg("fuera-de-pantalla", f);
  for (const c of dom.cortados) reg("texto-cortado", c);
  for (const s of dom.solapes) reg("solape", s);
  for (const i of [...new Set(dom.imgRotas)]) reg("imagen-rota", i);
  if (dom.vacia) reg("pagina-vacia", dom.h1);
  if (dom.ldRoto) reg("jsonld-roto", "");
  if (dom.textoRaro.length) reg("texto-basura", dom.textoRaro.join(","));
  return dom;
}

function coherencia(dom, url, vp) {
  const pagina = new URL(url, origin).pathname;
  const reg = (tipo, detalle) => anota({ tipo, url: pagina, vp: vp.nombre, detalle });
  const hoy = new Date().toISOString().slice(0, 10);
  const isbn = pagina.match(/(\d{13})\/?$/)?.[1];
  if (dom.fecha && dom.fecha > hoy && !/Preventa|Próximamente|Disponible a partir|prevent/i.test(dom.precios.join(" ") + dom.fechaTexto + dom.sinopsis))
    reg("fecha-futura-sin-preventa", `${dom.fecha} «${dom.fechaTexto}»`);
  if (dom.fecha && dom.fecha > hoy && /publicad|Publicación editorial/i.test(dom.sinopsis)) reg("fecha-futura-como-publicada", dom.sinopsis.slice(0, 160));
  if (dom.fecha && dom.fecha <= hoy && dom.novedadVisible && (Date.parse(hoy) - Date.parse(dom.fecha)) / 864e5 > 120) reg("novedad-vieja", dom.fecha);
  for (const p of dom.precios) { const m = p.match(/(\d[\d.]*),(\d+)\s*€/); if (m) { const v = parseFloat(m[1].replace(/\./g, "") + "." + m[2]); if (v < 1 || v > 400) reg("precio-raro", p); } if (/NaN|undefined|(^|\D)0,00 €/.test(p)) reg("precio-raro", p); }
  if (isbn && !dom.ld.includes(isbn)) reg("isbn-url-distinto-jsonld", isbn);
  if (dom.h1 && dom.titleTag && !dom.titleTag.toLowerCase().includes(dom.h1.toLowerCase().slice(0, 25))) reg("title-no-coincide-h1", `${dom.h1} | ${dom.titleTag}`);
  if (dom.autor && dom.autor !== dom.autor.trim().replace(/\s{2,}/g, " ")) reg("autor-espacios", dom.autor);
  if (dom.autor && /[A-Za-zÁÉÍÓÚÑáéíóúñ]\.[A-Za-zÁÉÍÓÚÑ]|^[a-záéíóúñ]|\s,|,,|\(|\)|\d/.test(dom.autor)) reg("autor-sospechoso", dom.autor);
  if (dom.autor && dom.autor === dom.autor.toUpperCase() && dom.autor.length > 6) reg("autor-en-mayusculas", dom.autor);
  if (dom.sinopsis && dom.h1 && /^[A-ZÁÉÍÓÚ]/.test(dom.sinopsis) && /…$|\.\.\.$/.test(dom.sinopsis)) reg("sinopsis-cortada", dom.sinopsis.slice(-80));
  if (dom.sinopsis && /^.{0,400}$/s.test(dom.sinopsis) && !/[.!?»"”)…]$/.test(dom.sinopsis)) reg("sinopsis-sin-cierre", dom.sinopsis.slice(-80));
  if (dom.sinopsis && dom.autor && dom.sinopsis.length > 60) {
    const m = dom.sinopsis.match(/^(.{3,120}?), de ([^.]{3,80})\./);
    if (m && m[2].trim() !== dom.autor && !dom.autor.includes(m[2].trim()) && !m[2].includes(dom.autor)) reg("sinopsis-de-otro-autor", `${m[2]} vs ${dom.autor}`);
    if (m && dom.h1 && !m[1].toLowerCase().includes(dom.h1.toLowerCase().slice(0, 12)) && !dom.h1.toLowerCase().includes(m[1].toLowerCase().slice(0, 12))) reg("sinopsis-de-otro-titulo", `${m[1]} vs ${dom.h1}`);
  }
}

const estado = { paginas: 0, recorridos: 0 };
// Un lector cierra el aviso emergente si estorba; se anota qué ocupa y si tiene cierre.
async function cerrarPopup(page, vp, url) {
  const info = await page.evaluate(() => {
    const d = document.querySelector("dialog[open]"); if (!d) return null;
    const b = d.getBoundingClientRect();
    const c = d.querySelector("button[aria-label*=errar i], button.close, [data-close], button");
    return { id: d.id, w: Math.round(b.width), h: Math.round(b.height), vh: innerHeight, vw: innerWidth, cierre: !!c, cierreTxt: c ? (c.getAttribute("aria-label") || c.textContent).trim().slice(0, 30) : "", fueraPantalla: b.bottom > innerHeight + 2 || b.right > innerWidth + 2 };
  });
  if (!info) return;
  const pagina = new URL(url, origin).pathname;
  anota({ tipo: "popup-abierto", url: pagina, vp: vp.nombre, detalle: JSON.stringify(info) });
  if (info.fueraPantalla || info.h > info.vh * 0.6) anota({ tipo: "popup-ocupa-mucho", url: pagina, vp: vp.nombre, detalle: JSON.stringify(info) });
  await page.keyboard.press("Escape");
  await page.waitForTimeout(300);
  if (await page.evaluate(() => !!document.querySelector("dialog[open]"))) {
    anota({ tipo: "popup-no-cierra-con-escape", url: pagina, vp: vp.nombre, detalle: JSON.stringify(info) });
    await page.evaluate(() => { const d = document.querySelector("dialog[open]"); const c = d.querySelector("button"); c ? c.click() : d.close(); });
    if (await page.evaluate(() => !!document.querySelector("dialog[open]"))) await page.evaluate(() => document.querySelector("dialog[open]").close());
  }
}
async function nuevoContexto(vp) {
  const ctx = await browser.newContext({ viewport: vp.viewport, hasTouch: !!vp.hasTouch, isMobile: !!vp.isMobile, deviceScaleFactor: 1, locale: "es-ES" });
  return ctx;
}
async function abrir(ctx, vp, url) {
  const page = await ctx.newPage();
  const errs = [];
  const pagina = new URL(url, origin).pathname;
  page.on("console", (m) => { if (m.type() === "error") { const t = m.text(); if (!/Failed to load resource/.test(t)) anota({ tipo: "console-error", url: pagina, vp: vp.nombre, detalle: t.slice(0, 200) }); } });
  page.on("pageerror", (e) => anota({ tipo: "pageerror", url: pagina, vp: vp.nombre, detalle: String(e).slice(0, 200) }));
  page.on("response", (r) => { if (r.status() >= 400) anota({ tipo: "http-" + r.status(), url: pagina, vp: vp.nombre, detalle: r.url().slice(0, 160) }); });
  page.on("requestfailed", (r) => { const f = r.failure()?.errorText || ""; if (!/ERR_ABORTED/.test(f)) anota({ tipo: "request-failed", url: pagina, vp: vp.nombre, detalle: `${r.url().slice(0, 140)} ${f}` }); });
  const resp = await page.goto(origin + url, { waitUntil: "load", timeout: 45000 }).catch((e) => { anota({ tipo: "goto-fallo", url: pagina, vp: vp.nombre, detalle: String(e).slice(0, 150) }); return null; });
  if (resp && resp.status() >= 400) anota({ tipo: "pagina-http-" + resp.status(), url: pagina, vp: vp.nombre, detalle: "" });
  await page.waitForTimeout(500);
  // desplazar hasta el final para que carguen las imágenes perezosas
  await page.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 600) { window.scrollTo(0, y); await new Promise((r) => setTimeout(r, 60)); } window.scrollTo(0, 0); });
  await page.waitForTimeout(400);
  return page;
}

async function foco(page, vp, url) {
  const pagina = new URL(url, origin).pathname;
  await page.evaluate(() => window.scrollTo(0, 0));
  for (let i = 0; i < 14; i++) {
    await page.keyboard.press("Tab");
    const r = await page.evaluate(() => {
      const e = document.activeElement; if (!e || e === document.body) return null;
      const cs = getComputedStyle(e), b = e.getBoundingClientRect();
      const visible = b.width > 0 && b.height > 0;
      const outline = cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0;
      const sombra = cs.boxShadow && cs.boxShadow !== "none";
      const cont = e.closest("a,button,summary") ? getComputedStyle(e.closest("a,button,summary")) : cs;
      return { t: e.tagName + ":" + (e.textContent || e.getAttribute("aria-label") || "").trim().slice(0, 30), visible, estilo: outline || sombra || cs.textDecorationLine !== "none" || cont.outlineStyle !== "none", oculto: b.bottom < 0 || b.top > innerHeight + 5 && false };
    });
    if (!r) { continue; }
    if (!r.visible) anota({ tipo: "foco-en-elemento-invisible", url: pagina, vp: vp.nombre, detalle: r.t });
    else if (!r.estilo) anota({ tipo: "foco-sin-estilo", url: pagina, vp: vp.nombre, detalle: r.t });
  }
}

const comprobados = new Map();
const cosecha = new Set();
async function estadoEnlace(ctx, href) {
  const k = href.split("#")[0];
  if (comprobados.has(k)) return comprobados.get(k);
  let s = 0;
  try { s = (await ctx.request.get(origin + k, { maxRedirects: 5, timeout: 30000 })).status(); } catch { s = -1; }
  comprobados.set(k, s);
  return s;
}

for (const vp of process.env.QA_SOLO_LISTADOS ? [] : vps) {
  const ctx = await nuevoContexto(vp);
  let n = 0;
  for (const url of elegidas) {
    n++;
    const page = await abrir(ctx, vp, url).catch((e) => { anota({ tipo: "abrir-fallo", url, vp: vp.nombre, detalle: String(e).slice(0, 120) }); return null; });
    if (!page) continue;
    estado.paginas++; estado.recorridos++;
    const dom = await revisar(page, url, vp);
    coherencia(dom, url, vp);
    // enlaces internos de la ficha
    if (vp.nombre === "movil" || n <= 20) {
      for (const h of [...new Set(dom.enlaces)].filter((x) => /^\/(recomendaciones|editoriales|autor|generos)/.test(x)).slice(0, 40)) {
        const s = await estadoEnlace(ctx, h);
        if (s >= 400 || s < 0) anota({ tipo: "enlace-roto", url: new URL(url, origin).pathname, vp: vp.nombre, detalle: `${h} → ${s}` });
      }
    }
    // desplegables
    await cerrarPopup(page, vp, url);
    for (const sum of await page.locator("main details > summary").all()) {
      await cerrarPopup(page, vp, url);
      const antes = await sum.evaluate((s) => s.parentElement.open);
      await sum.scrollIntoViewIfNeeded().catch(() => {});
      await sum.click({ timeout: 4000 }).catch((e) => anota({ tipo: "desplegable-no-clicable", url: new URL(url, origin).pathname, vp: vp.nombre, detalle: String(e).split("\n")[0].slice(0, 140) }));
      const despues = await sum.evaluate((s) => s.parentElement.open);
      if (antes === despues) anota({ tipo: "desplegable-no-cambia", url: new URL(url, origin).pathname, vp: vp.nombre, detalle: await sum.textContent() });
      await revisar(page, url, vp, { fase: "desplegado" });
    }
    // botones de compra: href con etiqueta de afiliado y destino amazon
    const compra = await page.evaluate(() => [...document.querySelectorAll("a.catalogue-format, a.catalogue-buy-link")].map((a) => ({ h: a.href, t: a.textContent.trim().slice(0, 40), tgt: a.target, rel: a.rel })));
    for (const c of compra) {
      if (!/^https:\/\/www\.amazon\.es\//.test(c.h)) anota({ tipo: "compra-destino-raro", url: new URL(url, origin).pathname, vp: vp.nombre, detalle: `${c.t} → ${c.h.slice(0, 100)}` });
      else if (!/tag=davidporto-21/.test(c.h)) anota({ tipo: "compra-sin-tag", url: new URL(url, origin).pathname, vp: vp.nombre, detalle: c.h.slice(0, 100) });
      if (c.tgt === "_blank" && !/noopener/.test(c.rel)) anota({ tipo: "compra-sin-noopener", url: new URL(url, origin).pathname, vp: vp.nombre, detalle: c.t });
    }
    // carrusel de relacionados
    const nx = page.locator("[data-related-next]");
    if (await nx.count() && await nx.first().isVisible()) {
      const pos0 = await page.evaluate(() => document.querySelector("#related-books-list")?.scrollLeft);
      await cerrarPopup(page, vp, url);
      await nx.first().scrollIntoViewIfNeeded(); await nx.first().click({ timeout: 5000 }).catch((e) => anota({ tipo: "carrusel-no-clicable", url: new URL(url, origin).pathname, vp: vp.nombre, detalle: String(e).slice(0, 120) })); await page.waitForTimeout(700);
      const pos1 = await page.evaluate(() => document.querySelector("#related-books-list")?.scrollLeft);
      if (pos0 === pos1) anota({ tipo: "carrusel-siguiente-no-mueve", url: new URL(url, origin).pathname, vp: vp.nombre, detalle: `${pos0}` });
    }
    // anterior / siguiente / compartir: cualquier enlace con ese texto
    const nav = await page.evaluate(() => [...document.querySelectorAll("a,button")].filter((e) => /^(←|→)?\s*(anterior|siguiente|compartir)/i.test(e.textContent.trim()) || /compartir/i.test(e.getAttribute("aria-label") || "")).map((e) => ({ t: e.textContent.trim().slice(0, 40), h: e.getAttribute("href"), v: !!e.offsetParent })));
    for (const x of nav) if (x.h && x.h.startsWith("/")) { const s = await estadoEnlace(ctx, x.h); if (s >= 400 || s < 0) anota({ tipo: "anterior-siguiente-roto", url: new URL(url, origin).pathname, vp: vp.nombre, detalle: `${x.t} ${x.h} → ${s}` }); }
    await cerrarPopup(page, vp, url);
    if (n <= 25) await foco(page, vp, url);
    // captura si algo raro en esta página
    const raros = hallazgos.filter((h) => h.url === new URL(url, origin).pathname && h.vp === vp.nombre && !/(?:^http-)|(?:enlace-roto)/.test(h.tipo) && !h.shot);
    if (raros.length) { const f = `${out}/${vp.nombre}-${new URL(url, origin).pathname.split("/").filter(Boolean).pop().slice(0, 60)}.png`; await page.screenshot({ path: f, fullPage: true }).catch(() => {}); raros.forEach((h) => (h.shot = f)); }
    await page.close();
  }
  await ctx.close();
}
// Enlaces a autor/editorial/género/saga que ve un lector en las fichas elegidas.
for (const u of elegidas) { try { const h = await (await fetch(origin + u)).text(); for (const m of h.matchAll(/href="(\/recomendaciones\/(?:autores|editoriales|generos)\/[^"#?]+)"/g)) cosecha.add(m[1]); for (const m of h.matchAll(/href="(\/[^"]*(?:saga|serie)[^"]*)"/g)) cosecha.add(m[1]); } catch {} }
// --- fase 2: autor, editorial, género, novedades de la semana, saga ---
function elegir(re, n) { const l = [...cosecha].filter((h) => re.test(h)).map((h) => h.split("#")[0]); return [...new Set(l)].sort(() => rnd() - 0.5).slice(0, n); }
const paginas2 = [
  ...elegir(/^\/recomendaciones\/autores\/[^/]+\/$/, 30),
  ...elegir(/^\/recomendaciones\/editoriales\/[^/]+\/$/, 18),
  ...elegir(/^\/recomendaciones\/generos\/[^/]+\/$/, 12),
  ...elegir(/saga|serie/, 4),
  "/recomendaciones/novedades-de-la-semana/", "/recomendaciones/categorias/novela/fantasia/",
];
for (const vp of vps) {
  const ctx = await nuevoContexto(vp);
  for (const url of paginas2) {
    const page = await abrir(ctx, vp, url).catch(() => null);
    if (!page) continue;
    estado.recorridos++;
    await cerrarPopup(page, vp, url);
    const dom = await revisar(page, url, vp, { fase: "listado" });
    const pagina = new URL(url, origin).pathname;
    const cuenta = await page.evaluate(() => {
      const tarjetas = [...document.querySelectorAll("main .catalogue-card, main ul.catalogue-author-books > li, main ul.catalogue-related__rejilla > li")].filter((e) => !e.closest("[data-related-carousel]") && !e.hidden && e.offsetParent !== null);
      const txt = (document.querySelector("main .catalogue-author-count, main .catalogue-results-count, main [data-results-count], main .catalogue-hero, main .catalogue-author-hero") || document.querySelector("main")).innerText;
      const m = [...txt.matchAll(/(\d[\d.]*)\s+(libros?|ediciones|obras?|títulos)/gi)].map((x) => [Number(x[1].replace(/\./g, "")), x[2]]);
      return { tarjetas: tarjetas.length, m: m.slice(0, 3), h1: document.querySelector("h1")?.textContent.trim(), sinTitulo: tarjetas.filter((t) => !t.querySelector("h2,h3,a")?.textContent.trim()).length,
        imgSinAlt: [...document.querySelectorAll("main img:not([alt])")].length,
        migas: [...document.querySelectorAll(".book-breadcrumb a")].map((a) => a.getAttribute("href")),
        pag: [...document.querySelectorAll("main a")].filter((a) => /^(←\s*)?(anterior|siguiente)/i.test(a.textContent.trim())).map((a) => [a.textContent.trim(), a.getAttribute("href")]),
        mas: document.querySelector("[data-load-more], .catalogue-more button")?.textContent.trim() || "" };
    });
    if (!cuenta.h1) anota({ tipo: "listado-sin-h1", url: pagina, vp: vp.nombre, detalle: "" });
    if (cuenta.tarjetas === 0 && !/novedades|categorias/.test(pagina)) anota({ tipo: "listado-sin-tarjetas", url: pagina, vp: vp.nombre, detalle: JSON.stringify(cuenta.m) });
    if (cuenta.m.length && cuenta.tarjetas && cuenta.m[0][0] !== cuenta.tarjetas && !cuenta.mas && !cuenta.pag.length) anota({ tipo: "recuento-no-cuadra", url: pagina, vp: vp.nombre, detalle: `texto ${JSON.stringify(cuenta.m)} vs tarjetas ${cuenta.tarjetas}` });
    if (cuenta.sinTitulo) anota({ tipo: "tarjeta-sin-titulo", url: pagina, vp: vp.nombre, detalle: String(cuenta.sinTitulo) });
    for (const h of [...cuenta.migas, ...cuenta.pag.map((x) => x[1])]) if (h && h.startsWith("/")) { const st = await estadoEnlace(ctx, h); if (st >= 400 || st < 0) anota({ tipo: "enlace-roto", url: pagina, vp: vp.nombre, detalle: `${h} → ${st}` }); }
    for (const h of [...new Set(dom.enlaces)].filter((x) => /^\/(recomendaciones|editoriales)/.test(x)).slice(0, 25)) { const st = await estadoEnlace(ctx, h); if (st >= 400 || st < 0) anota({ tipo: "enlace-roto", url: pagina, vp: vp.nombre, detalle: `${h} → ${st}` }); }
    // clic en la primera tarjeta y vuelta atrás
    const primera = page.locator("main .catalogue-card a[href*='/libros/'], main ul.catalogue-author-books a[href*='/libros/'], main ul.catalogue-related__rejilla a[href*='/libros/']").first();
    if (await primera.count()) {
      await primera.scrollIntoViewIfNeeded().catch(() => {});
      const href = await primera.getAttribute("href");
      await primera.click({ timeout: 5000 }).catch((e) => anota({ tipo: "tarjeta-no-clicable", url: pagina, vp: vp.nombre, detalle: String(e).slice(0, 120) }));
      await page.waitForLoadState("load").catch(() => {});
      if (href && !new URL(page.url()).pathname.startsWith(href.split("?")[0].replace(/\/$/, ""))) anota({ tipo: "tarjeta-lleva-a-otro-sitio", url: pagina, vp: vp.nombre, detalle: `${href} → ${page.url()}` });
      await page.goBack().catch(() => {});
      await page.waitForTimeout(400);
      if ((await page.evaluate(() => document.querySelectorAll("main .catalogue-card, main ul.catalogue-author-books > li, main ul.catalogue-related__rejilla > li").length)) === 0 && cuenta.tarjetas) anota({ tipo: "volver-atras-pierde-listado", url: pagina, vp: vp.nombre, detalle: "" });
    }
    await foco(page, vp, url);
    const raros = hallazgos.filter((h) => h.url === pagina && h.vp === vp.nombre && !/(?:^http-)|(?:enlace-roto)/.test(h.tipo) && !h.shot);
    if (raros.length) { const f = `${out}/L-${vp.nombre}-${pagina.split("/").filter(Boolean).slice(-2).join("-").slice(0, 60)}.png`; await page.screenshot({ path: f, fullPage: true }).catch(() => {}); raros.forEach((h) => (h.shot = f)); }
    await page.close();
  }
  await ctx.close();
}
await fs.writeFile(`${out}/hallazgos.json`, JSON.stringify({ origen: origin, fichas: elegidas, estado, hallazgos }, null, 1));
await browser.close();
const porTipo = {};
for (const h of hallazgos) porTipo[h.tipo] = (porTipo[h.tipo] || 0) + 1;
console.log(JSON.stringify({ fichas: elegidas.length, paginas: estado.paginas, hallazgos: hallazgos.length, porTipo }, null, 1));
