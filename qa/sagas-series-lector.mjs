// Recorrido «lector real» de sagas, series y obras relacionadas.
// Uso: node qa/sagas-series-lector.mjs <publicada|local> [nombre-del-informe]
// Para cada saga del texto propio de un autor (data/reading-author-texts) mira la ficha del autor y de sus tomos:
//   - la lista de la saga conserva el orden y el número de entradas de los datos;
//   - dos entradas distintas de una saga no apuntan a la misma ficha;
//   - «Orden de lectura: … libro N de M» coincide con la posición del tomo en la lista de la saga;
//   - «También te puede interesar» no incluye el propio libro ni otra edición suya ni repite obra.
// Recoge errores de consola y respuestas 4xx/5xx. Escribe qa-artifacts/<nombre>.json (+ capturas de lo raro).
// No falla el proceso salvo hallazgos reales (código 1): es regresión además de exploración.
import { chromium } from "playwright";
import fs from "node:fs/promises";
import path from "node:path";

const BASES = { publicada: "https://davidportodiaz.com", local: "http://127.0.0.1:4173" };
const modo = process.argv[2];
if (!Object.hasOwn(BASES, modo)) {
  console.error("Uso: node qa/sagas-series-lector.mjs <publicada|local> [nombre-del-informe]");
  process.exit(2);
}
const base = BASES[modo];
const nombre = path.basename(process.argv[3] || "sagas-series-lector");
if (["", ".", ".."].includes(nombre)) {
  console.error("Nombre de informe no válido");
  process.exit(2);
}
const salida = path.join("qa-artifacts", nombre);
await fs.mkdir(salida, { recursive: true });

const SAGAS = Number(process.env.QA_SAGAS || 40);
const FICHAS = Number(process.env.QA_FICHAS || 60);

// --- sagas con semilla fija (todas las que tienen al menos 3 entradas) ---
const dir = path.join("data", "reading-author-texts");
const candidatas = [];
for (const f of (await fs.readdir(dir)).sort()) {
  if (!f.endsWith(".json")) continue;
  const t = JSON.parse(await fs.readFile(path.join(dir, f), "utf8"));
  for (const s of t.sagas || []) if ((s.libros || []).length >= 3) candidatas.push({ slug: f.slice(0, -5), saga: s });
}
let semilla = 91;
const azar = () => ((semilla = (semilla * 1664525 + 1013904223) % 4294967296) / 4294967296);
const elegidas = candidatas
  .map((c) => [azar(), c])
  .sort((a, b) => a[0] - b[0])
  .slice(0, SAGAS)
  .map((x) => x[1]);

const hallazgos = [];
const red = [];
const consola = [];
const anota = (tipo, detalle) => hallazgos.push({ tipo, ...detalle });

const browser = await chromium.launch();
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  page.on("console", (m) => { if (m.type() === "error") consola.push({ url: page.url(), texto: m.text().slice(0, 200) }); });
  page.on("response", (r) => { if (r.status() >= 400) red.push({ url: r.url(), estado: r.status() }); });

  const extrae = () => {
    const secciones = [...document.querySelectorAll("section.catalogue-author-text")].filter((s) => s.querySelector("#sagas"));
    const out = [];
    for (const s of secciones) {
      for (const h of s.querySelectorAll("h3")) {
        const ol = h.nextElementSibling;
        if (!ol || ol.tagName !== "OL") continue;
        out.push({
          nombre: h.textContent.trim(),
          items: [...ol.querySelectorAll("li")].map((li) => {
            const a = li.querySelector("a");
            const href = a ? new URL(a.href).pathname : "";
            return { texto: li.textContent.replace(/\s+/g, " ").trim(), interno: href.startsWith("/recomendaciones/libros/") ? href : "" };
          }),
        });
      }
    }
    return out;
  };

  const fichasVistas = new Set();
  let ficha = 0;
  for (const { slug, saga } of elegidas) {
    const urlAutor = `/recomendaciones/autores/${slug}/`;
    const r = await page.goto(base + urlAutor, { waitUntil: "domcontentloaded" }).catch(() => null);
    if (!r || r.status() >= 400) { anota("autor-sin-pagina", { slug, estado: r?.status() ?? 0 }); continue; }
    const pintadas = (await page.evaluate(extrae)).find((s) => s.nombre === saga.nombre);
    if (!pintadas) { anota("saga-no-pintada", { slug, saga: saga.nombre }); continue; }
    if (pintadas.items.length !== saga.libros.length) anota("saga-longitud", { slug, saga: saga.nombre, datos: saga.libros.length, pagina: pintadas.items.length });
    pintadas.items.forEach((it, i) => {
      if (!it.texto.startsWith(saga.libros[i].replace(/\s+/g, " ").trim().slice(0, 20))) anota("saga-orden", { slug, saga: saga.nombre, posicion: i + 1, datos: saga.libros[i], pagina: it.texto });
    });
    const porHref = new Map();
    pintadas.items.forEach((it, i) => { if (it.interno) porHref.set(it.interno, [...(porHref.get(it.interno) || []), i + 1]); });
    for (const [href, pos] of porHref) {
      if (pos.length > 1) anota("saga-dos-entradas-una-ficha", { slug, saga: saga.nombre, ficha: href, posiciones: pos });
    }
    // fichas de los tomos (como mucho 2 por saga, hasta FICHAS)
    for (const [href, pos] of [...porHref].slice(0, 2)) {
      if (ficha >= FICHAS || fichasVistas.has(href)) continue;
      fichasVistas.add(href); ficha++;
      const rf = await page.goto(base + href, { waitUntil: "domcontentloaded" }).catch(() => null);
      if (!rf || rf.status() >= 400) { anota("ficha-sin-pagina", { href, estado: rf?.status() ?? 0 }); continue; }
      const f = await page.evaluate(() => {
        const t = [...document.querySelectorAll(".catalogue-isbn-facts p")].map((p) => p.textContent).find((x) => x.startsWith("Orden de lectura"));
        const rel = [...document.querySelectorAll("#related-books-list li")].map((li) => ({
          href: new URL(li.querySelector("a[href]:not([aria-hidden])").href).pathname,
          titulo: li.querySelector("a:not([aria-hidden]):not(.catalogue-related__cover)")?.textContent.trim() || "",
          autor: li.querySelector("p")?.textContent.trim() || "",
        }));
        const primero = document.querySelector(".catalogue-author a")?.getAttribute("href") || "";
        return { primero, orden: t || "", h1: document.querySelector("h1")?.textContent.trim() || "", rel, ruta: location.pathname };
      });
      const m = /es el libro (\d+) de (\d+) de la saga/.exec(f.orden);
      // La ficha toma la saga del texto de su PRIMER autor: en una obra a cuatro manos la lista del otro puede diferir.
      if (m && f.primero.includes(`/autores/${slug}/`) && (!pos.includes(Number(m[1])) || Number(m[2]) !== saga.libros.length)) {
        anota("orden-lectura-incoherente", { ficha: href, frase: f.orden, posicionesEnLista: pos, total: saga.libros.length });
        await page.screenshot({ path: path.join(salida, `orden-${ficha}.png`) });
      }
      const vistos = new Set();
      for (const x of f.rel) {
        if (x.href === f.ruta) anota("relacionado-es-el-propio", { ficha: href });
        const clave = `${x.autor}|${x.titulo.toLowerCase()}`;
        if (vistos.has(clave) || x.titulo.toLowerCase() === f.h1.toLowerCase()) {
          anota("relacionado-otra-edicion", { ficha: href, relacionado: x.titulo, enlace: x.href });
          await page.screenshot({ path: path.join(salida, `relacionados-${ficha}.png`), fullPage: false });
        }
        vistos.add(clave);
      }
    }
  }
} finally {
  await browser.close();
}
const informe = { base: modo, sagas: elegidas.length, hallazgos, red, consola };
await fs.writeFile(path.join(salida, "informe.json"), JSON.stringify(informe, null, 1));
const porTipo = {};
for (const h of hallazgos) porTipo[h.tipo] = (porTipo[h.tipo] || 0) + 1;
console.log(JSON.stringify({ sagas: elegidas.length, hallazgos: porTipo, red: red.length, consola: consola.length }));
process.exit(hallazgos.length ? 1 : 0);
