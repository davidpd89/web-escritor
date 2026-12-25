// Test offline de qa/lib/numero-es.mjs: node qa/lib/numero-es.test.mjs (lo lanza tests/test_qa_comercio_proximos.py).
import assert from 'node:assert/strict';
import { enteroEs, precioInvalido } from './numero-es.mjs';

assert.equal(enteroEs('1.787 libros'), 1787);
assert.equal(enteroEs('5.353'), 5353);
assert.equal(enteroEs('26.125 libros'), 26125);
assert.equal(enteroEs('1.234.567 libros'), 1234567);
assert.equal(enteroEs('24 libros'), 24);
assert.equal(enteroEs('1 libro'), 1);
assert.equal(enteroEs('1000 libros'), 1000);
assert.equal(enteroEs('0 libros'), 0);
assert.equal(enteroEs('  12 libros'), 12);
assert.throws(() => enteroEs('sin resultados'), /no empieza por un número/);
assert.throws(() => enteroEs(''), /no empieza por un número/);
// precioInvalido: «30,00 €», «100,00 €» o «1.000,00 €» son precios buenos (recorrido móvil 25/12).
assert.equal(precioInvalido('Tapa blanda 30,00 € (otra pestaña)'), false);
assert.equal(precioInvalido('Kindle 100,00 €'), false);
assert.equal(precioInvalido('Tapa dura 1.000,00 €'), false);
assert.equal(precioInvalido('Kindle 9,99 €'), false);
assert.equal(precioInvalido('Kindle 0,00 €'), true);
assert.equal(precioInvalido('Kindle 0,00€'), true);
assert.equal(precioInvalido('Tapa blanda NaN €'), true);
assert.equal(precioInvalido('undefined'), true);
console.log('numero-es.test: OK');
