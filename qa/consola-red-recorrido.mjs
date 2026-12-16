// Recorrido de consola y red como lector: abre ~150 páginas variadas y agrupa por causa los console.error,
// pageerror, requestfailed, respuestas 4xx/5xx y avisos de CSP / contenido mixto.
// Uso: node qa/consola-red-recorrido.mjs <publicada|local> [nombre-informe.json]
// Las rutas se muestrean de los sitemaps publicados (constantes); la base se elige por nombre, no por URL.
// Escribe qa-artifacts/<nombre>. Sale con 1 si hay causas propias sin lista de tolerados (regresión).
import { chromium } from "playwright";
import fs from "node:fs/promises";
import path from "node:path";

const BASES = { publicada: "https://davidportodiaz.com", local: "http://127.0.0.1:4173" };
const SITEMAPS = "https://davidportodiaz.com";
const baseKey = process.argv[2] || "publicada";
if (!Object.hasOwn(BASES, baseKey)) {
  console.error("Base no válida: usa 'publicada' o 'local'.");
  process.exit(2);
}
const base = BASES[baseKey];
const nombre = path.basename(process.argv[3] || "consola-red.json");
if (["", ".", ".."].includes(nombre)) {
  console.error("Nombre de informe no válido.");
  process.exit(2);
}
const outDir = "qa-artifacts";
await fs.mkdir(outDir, { recursive: true });

let seed = 94 + (process.env.QA_SEMILLA ? Number(process.env.QA_SEMILLA) % 1000 : 0);
const rnd = () => ((seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296);
const pick = (arr, n) => {
  const copia = [...arr];
  const res = [];
  while (res.length < n && copia.length) res.push(copia.splice(Math.floor(rnd() * copia.length), 1)[0]);
  return res;
};
async function locs(nombreSitemap) {
  const r = await fetch(`${SITEMAPS}/${nombreSitemap}.xml`);
  if (!r.ok) return [];
  const x = await r.text();
  const res = [];
  let i = 0;
  for (;;) {
    const a = x.indexOf("<loc>", i);
    if (a < 0) break;
    const b = x.indexOf("</loc>", a);
    if (b < 0) break;
    const url = x.slice(a + 5, b);
    const k = url.indexOf("/", url.indexOf("//") + 2);
    res.push(k < 0 ? "/" : url.slice(k));
    i = b + 6;
  }
  return res;
}

// --- selección de páginas ---
const paginas = await locs("sitemap-paginas");
const autores = (await locs("sitemap-autores")).filter((u) => u.split("/").length > 4);
const editoriales = (await locs("sitemap-editoriales")).filter((u) => u.split("/").length > 3);
const letras = ["a", "c", "e", "l", "m", "p", "s", "t"];
const libros = (await Promise.all(letras.map((l) => locs(`sitemap-libros-${l}`)))).flat();
// Fichas por estrato cruzando con data/reading-catalogue (si el árbol lo tiene): novedad, clásico, sin portada, sin precio.
async function estratos() {
  const dir = path.join("data", "reading-catalogue", "libros");
  let ficheros = [];
  try { ficheros = (await fs.readdir(dir)).filter((f) => f.endsWith(".json")).sort(); } catch { return []; }
  const todos = [];
  for (const f of ficheros) {
    const j = JSON.parse(await fs.readFile(path.join(dir, f), "utf8"));
    todos.push(...(Array.isArray(j) ? j : Object.values(j).find(Array.isArray) || []));
  }
  const ok = todos.filter((b) => b.slug && b.estado === "publicado");
  const sinPrecio = (b) => !b.pvp_centimos && !(b.formatos_compra || []).some((x) => x.precio_centimos);
  const grupos = [
    ok.filter((b) => (b.fecha_publicacion || "") >= "2026-10-01"),
    ok.filter((b) => b.anio_publicacion && b.anio_publicacion < 1990),
    ok.filter((b) => !b.portada_local),
    ok.filter(sinPrecio),
    ok.filter((b) => !b.sinopsis_completa && !b.descripcion_breve),
    ok.filter((b) => (b.autores || []).length > 2),
  ];
  return grupos.flatMap((g) => pick(g, 8)).map((b) => `/recomendaciones/libros/${b.slug}/`);
}
const deEstrato = await estratos();
const por = (prefijo) => paginas.filter((u) => u.startsWith(prefijo));
const recoSueltas = paginas.filter((u) => u.startsWith("/recomendaciones/") && !u.startsWith("/recomendaciones/libros/") && !u.startsWith("/recomendaciones/autores/"));
const filtros = ["#q=amor", "#q=zzqxjw-sin-resultados", "#pagina=2", "#pagina=7", "#novedad=30", "#q=saga&pagina=2", "#tag=fantasia", "#orden=reciente"].map((h) => `/recomendaciones/${h}`);
const lista = [
  "/", "/libros/", ...filtros,
  "/pagina-que-no-existe-xyz/", "/recomendaciones/libros/no-existe-0000000000000/", "/cuaderno/no-existe/",
  ...deEstrato, ...pick(libros, 62 - deEstrato.length), ...pick(autores, 20), ...pick(editoriales, 12), ...pick(recoSueltas, 12),
  ...pick(por("/cuaderno/"), 8), ...pick(por("/herramientas/"), 10), ...pick(por("/atlas-literario/"), 8),
  ...pick(paginas.filter((u) => u.split("/").length === 3 && u !== "/"), 10),
];
const urls = [...new Set(lista)].slice(0, 150);

// --- causa normalizada: sin slugs, ISBN ni cifras sueltas ---
const normaliza = (s) => String(s).replace(/https?:\/\/[^\s)'"]+/g, (u) => { try { const x = new URL(u); return x.origin + x.pathname.replace(/\/recomendaciones\/(libros|autores)\/[^/]+/, "/recomendaciones/$1/*").replace(/\/editoriales\/[^/]+/, "/editoriales/*"); } catch { return u; } }).replace(/\d{4,}/g, "N").slice(0, 300);

const causas = new Map();
const anota = (tipo, texto, pagina, extra = {}) => {
  const clave = `${tipo}|${normaliza(texto)}`;
  const c = causas.get(clave) || { tipo, causa: normaliza(texto), paginas: [], ...extra };
  if (c.paginas.length < 6 && !c.paginas.includes(pagina)) c.paginas.push(pagina);
  c.total = (c.total || 0) + 1;
  causas.set(clave, c);
};

// Interacciones de lector sobre el catálogo: buscar, filtrar y paginar, recogiendo los mismos errores.
async function interacciones(context) {
  const page = await context.newPage();
  const ruta = "/recomendaciones/ (interacción)";
  page.setDefaultTimeout(3000);
  page.on("console", (m) => { const x = m.text(); if (!/^Failed to load resource/.test(x) && (m.type() === "error" || m.type() === "warning")) anota("interaccion-" + m.type(), x, ruta); });
  page.on("pageerror", (e) => anota("pageerror", e.message, ruta));
  page.on("response", (r) => { if (r.status() >= 400) anota("http-" + r.status(), r.url(), ruta, { propio: new URL(r.url()).host === new URL(base).host }); });
  try {
    await page.goto(base + "/recomendaciones/", { waitUntil: "load", timeout: 45000 });
    await page.waitForTimeout(1500);
    const buscador = page.locator('[data-reading-catalogue] input[type="search"]').first();
    if (await buscador.count()) {
      for (const q of ["amor", "zzqxjw", "<b>x</b>", "ñandú", ""]) { await buscador.fill(q); await page.waitForTimeout(500); }
    }
    for (const sel of await page.locator("[data-reading-catalogue] select").all()) {
      const opts = await sel.locator("option").evaluateAll((o) => o.map((x) => x.value));
      for (const v of opts.slice(0, 3)) { await sel.selectOption(v).catch(() => {}); await page.waitForTimeout(300); }
    }
    for (const c of (await page.locator("[data-reading-catalogue] input[type=checkbox]").all()).slice(0, 8)) { await c.check({ timeout: 2000, force: true }).catch(() => {}); await page.waitForTimeout(250); }
    for (const b of (await page.locator("[data-catalogue-pagination] a, [data-catalogue-pagination] button").all()).slice(0, 3)) { await b.click({ timeout: 2000 }).catch(() => {}); await page.waitForTimeout(400); }
  } catch (e) { anota("navegacion", e.message.split("\n")[0], ruta); }
  await page.close();
}

const browser = await chromium.launch();
try {
  const hostBase = new URL(base).host;
  for (const [vp, tope] of [[{ width: 1280, height: 800 }, urls.length], [{ width: 390, height: 844 }, 60]]) {
  const context = await browser.newContext({ viewport: vp, deviceScaleFactor: 1, hasTouch: vp.width < 600 });
  const cola = urls.slice(0, tope);
  const trabajador = async () => {
    const page = await context.newPage();
    for (;;) {
      const ruta = cola.shift();
      if (ruta === undefined) break;
      const esPropio = (u) => { try { return new URL(u).host === hostBase; } catch { return false; } };
      const onConsole = (m) => {
        const t = m.type();
        const texto = m.text();
        const csp = /Content Security Policy|Mixed Content|blocked by CSP|Refused to/i.test(texto);
        if (/^Failed to load resource/.test(texto)) return; // ya sale como http-NNN o documento-NNN
        if (t === "error" || csp) anota(csp ? "csp-mixto" : "console.error", texto, ruta);
        else if (t === "warning") anota("console.warning", texto, ruta);
      };
      const onError = (e) => anota("pageerror", e.message, ruta);
      const onFail = (r) => {
        const err = r.failure()?.errorText || "";
        if (err.includes("ERR_ABORTED")) return;
        anota("requestfailed", `${err} ${r.url()}`, ruta, { propio: esPropio(r.url()) });
      };
      const onResp = (r) => {
        if (r.status() >= 400 && r.request().resourceType() !== "document") anota("http-" + r.status(), r.url(), ruta, { propio: esPropio(r.url()) });
      };
      const t0 = Date.now();
      if (process.env.QA_VERBOSO) console.error("-> " + ruta);
      page.on("console", onConsole);
      page.on("pageerror", onError);
      page.on("requestfailed", onFail);
      page.on("response", onResp);
      try {
        const resp = await page.goto(base + ruta, { waitUntil: "load", timeout: 45000 });
        const esperado404 = ruta.includes("no-existe") || ruta.includes("que-no-existe");
        if (resp && resp.status() >= 400 && !esperado404) anota("documento-" + resp.status(), ruta, ruta);
        await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight)).catch(() => {});
        await page.waitForTimeout(1200);
      } catch (e) {
        anota("navegacion", e.message.split("\n")[0], ruta);
      }
      if (Date.now() - t0 > 20000) console.error(`lenta (${Math.round((Date.now() - t0) / 1000)} s): ${ruta}`);
      page.off("console", onConsole);
      page.off("pageerror", onError);
      page.off("requestfailed", onFail);
      page.off("response", onResp);
    }
    await page.close();
  };
  await Promise.all(Array.from({ length: 4 }, trabajador));
  await interacciones(context);
  await context.close();
  }
} finally {
  await browser.close();
}

const informe = { base: baseKey, paginas: urls.length, causas: [...causas.values()].sort((a, b) => b.total - a.total) };
await fs.writeFile(path.join(outDir, nombre), JSON.stringify(informe, null, 2));
console.log(`${urls.length} páginas, ${informe.causas.length} causas -> ${path.join(outDir, nombre)}`);
for (const c of informe.causas) console.log(`[${c.tipo}] x${c.total} ${c.causa}\n    ej: ${c.paginas.slice(0, 3).join(" ")}`);
process.exit(informe.causas.some((c) => c.propio !== false && c.tipo !== "http-404" ) ? 1 : 0);
