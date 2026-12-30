import assert from 'node:assert/strict';
import fs from 'node:fs';
import { elegirRutas, familia, turnoDelDia } from '../qa/lib/route-sample.mjs';

assert.equal(familia('/recomendaciones/libros/x/'), '/recomendaciones/libros/*/');
assert.equal(familia('/autores/'), '/autores/');

// Un catálogo del tamaño real (18.000 fichas) no puede recorrerse entero en un job de 40 min.
const libros = Array.from({ length: 18000 }, (_, i) => `/recomendaciones/libros/l${i}/`);
const sueltas = ['/', '/cuaderno/', '/atlas/', '/recomendaciones/'];
const rutas = [...sueltas, ...libros];
const hoy = elegirRutas(rutas, 7);
assert(hoy.length <= 400, `muestra demasiado grande: ${hoy.length}`);
for (const s of sueltas) assert(hoy.includes(s), `falta la página suelta ${s}`);

// La rotación cubre todas las fichas en pocas ejecuciones y sin repetir.
const vistas = new Set();
for (let dia = 0; dia < 180; dia++) elegirRutas(rutas, dia).forEach((r) => vistas.add(r));
assert.equal(vistas.size, rutas.length);

// Familias pequeñas entran enteras.
assert.deepEqual(elegirRutas(['/a/b/c/', '/a/b/d/'], 3), ['/a/b/c/', '/a/b/d/']);

assert.equal(turnoDelDia({ GITHUB_RUN_NUMBER: '42' }), 42);

// Los recorridos del sitio entero tienen que usar la muestra (si no, vuelven a crecer sin tope con el catálogo).
for (const qa of ['sitewide-console-errors-browser.mjs', 'section-context-parity.mjs']) {
  const src = fs.readFileSync(new URL(`../qa/${qa}`, import.meta.url), 'utf8');
  assert(/elegirRutas\(/.test(src), `${qa} debe auditar una muestra rotatoria`);
}
console.log('route-sample OK');
