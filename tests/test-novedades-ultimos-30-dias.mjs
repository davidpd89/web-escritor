// «Sí, de los últimos 30 días» (asistente del catálogo) cuenta los días en Madrid, no en UTC:
// entre las 00:00 y las 02:00 de Madrid el día UTC aún es el de ayer y la ventana salía de 31 días.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const src = readFileSync(new URL('../assets/reading-catalogue.js', import.meta.url), 'utf8');
const ini = src.indexOf('const madridDate = ');
const finLinea = src.indexOf('const daysAgo = ');
assert.ok(ini > 0 && finLinea > ini, 'no se encontró el reloj de Madrid del catálogo');
const fin = src.indexOf('\n', finLinea);
const reloj = src.slice(ini, fin);
const desdeConReloj = ahora => new Function('Date0', `const RealDate = Date0; const Date = class extends RealDate { constructor(...a) { super(...(a.length ? a : [${ahora}])); } static now() { return ${ahora}; } }; ${reloj}; return daysAgo(30);`)(Date);

test('el asistente pide los últimos 30 días contados en Madrid', () => {
  assert.ok(!/Date\.now\(\) - 30 \* 86400000/.test(src), 'la ventana de 30 días no debe salir del reloj UTC');
  // 2026-12-16 23:30 UTC = 17 de diciembre, 00:30 en Madrid → desde el 17 de noviembre
  assert.equal(desdeConReloj(Date.UTC(2026, 11, 16, 23, 30)), '2026-11-17');
  // 2026-12-17 03:00 UTC = 04:00 en Madrid, mismo día → mismo resultado
  assert.equal(desdeConReloj(Date.UTC(2026, 11, 17, 3, 0)), '2026-11-17');
  // verano: 2026-07-14 22:30 UTC = 15 de julio, 00:30 en Madrid
  assert.equal(desdeConReloj(Date.UTC(2026, 6, 14, 22, 30)), '2026-06-15');
});
