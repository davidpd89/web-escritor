#!/usr/bin/env node
// Minifica en su sitio los .js y .css que recibe por stdin (una ruta relativa a argv[2] por línea) con esbuild.
// Lo llama scripts/minificar_assets.py desde build-public-dist.py, ANTES de la huella (ADR 0006): el repositorio
// sigue legible y solo el dist publicado va minificado.
//
// Condiciones (t24, 24/12/2026):
// - Sin bundle: cada fichero se transforma solo; los `import`/`export` y los módulos quedan como están.
// - No se renombran globales ni propiedades: en un script clásico (sin `import`/`export`) esbuild no toca los
//   nombres de primer nivel, y en un módulo conserva lo exportado; solo se acortan variables locales. Nunca
//   `mangleProps`.
// - Comentarios de licencia (`/*! ... */`, `@license`, `@preserve`) se conservan en su sitio (legalComments inline).
// - Objetivo fijo de navegadores (Safari 15 y equivalentes): esbuild no introduce sintaxis más nueva. Con Safari 14
//   esbuild rechaza la desestructuración que el código ya usa, así que el suelo real ya era ese.
// - Determinista: la misma entrada da los mismos bytes (necesario para que la huella no cambie entre dos builds).
// Cualquier error de esbuild sale con código 1 y el nombre del fichero: el despliegue para.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

let esbuild;
try {
  esbuild = await import("esbuild");
} catch (err) {
  console.error(`minificar_assets: no se puede cargar esbuild (¿falta npm ci?): ${err.message}`);
  process.exit(2);
}

const TARGET = ["es2022", "chrome100", "edge100", "firefox100", "safari15"];

const raiz = process.argv[2];
if (!raiz) {
  console.error("uso: node scripts/minificar_assets.mjs <raiz> < lista-de-rutas");
  process.exit(2);
}
const rutas = readFileSync(0, "utf8").split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
let antes = 0;
let despues = 0;
const errores = [];
for (const rel of rutas) {
  const fichero = join(raiz, rel);
  const fuente = readFileSync(fichero, "utf8");
  const loader = rel.endsWith(".css") ? "css" : "js";
  try {
    const r = await esbuild.transform(fuente, {
      loader,
      minify: true,
      legalComments: "inline",
      target: TARGET,
      // ASCII: el código escribe algunas tildes escapadas (\u00f3) y con "utf8" esbuild las sacaba crudas, de modo que
      // una página sin juego de caracteres declarado enseñaba «PrÃ³ximamente» (qa/reading-intake-browser, 25/12).
      charset: "ascii",
      sourcefile: rel,
      logLevel: "silent",
    });
    // Un fichero que ya es más corto (o vacío) se deja como está.
    if (r.code.length > 0 && Buffer.byteLength(r.code) < Buffer.byteLength(fuente)) {
      writeFileSync(fichero, r.code);
      despues += Buffer.byteLength(r.code);
    } else {
      despues += Buffer.byteLength(fuente);
    }
    antes += Buffer.byteLength(fuente);
  } catch (err) {
    const msg = (err.errors || []).map((e) => `${e.location ? `${e.location.line}:${e.location.column} ` : ""}${e.text}`).join("; ");
    errores.push(`${rel}: ${msg || err.message}`);
  }
}
if (errores.length) {
  console.error(`minificar_assets: esbuild falló en ${errores.length} fichero(s):`);
  for (const e of errores) console.error(`  ${e}`);
  process.exit(1);
}
console.log(JSON.stringify({ ficheros: rutas.length, antes, despues, esbuild: esbuild.version }));
