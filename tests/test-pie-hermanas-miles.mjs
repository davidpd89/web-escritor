// Pie «Anterior · Índice · Siguiente» de las fichas: «8.370 de 26.125», no «8370 de 26125» (ronda 88, formato español).
// Se prueba la función real extraída de assets/v1-editorial-interior-v4.js, como tests/test-busqueda-iniciales.mjs.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const src = readFileSync(new URL('../assets/v1-editorial-interior-v4.js', import.meta.url), 'utf8');
const definicion = src.match(/const miles = .*;/);

test('el pie de fichas hermanas formatea posición y total con punto de millar', () => {
  assert.ok(definicion, 'no hay const miles en v1-editorial-interior-v4.js');
  const miles = new Function(`${definicion[0]}; return miles;`)();
  assert.deepEqual([1, 999, 1000, 8370, 26125, 1234567].map(miles), ['1', '999', '1.000', '8.370', '26.125', '1.234.567']);
  assert.match(src, /count\.textContent = `\$\{miles\(entry\[1\] \+ 1\)\} de \$\{miles\(family\[3\]\)\}`;/, 'el recuento del pie debe pasar por miles()');
});
