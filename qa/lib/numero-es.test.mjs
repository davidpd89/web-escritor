import assert from 'node:assert/strict';
import test from 'node:test';
import {contadorEs} from './numero-es.mjs';

test('lee el punto de millar es-ES (antes parseInt daba 5 para «5.353»)', () => {
  assert.equal(Number.parseInt('5.353 libros', 10), 5, 'el fallo que reproducía qa/catalogue-facet-count-parity');
  assert.equal(contadorEs('5.353 libros'), 5353);
  assert.equal(contadorEs('1.787 libros · página 1 de 75'), 1787);
  assert.equal(contadorEs('12.345.678 libros'), 12345678);
  assert.equal(contadorEs('5 353 libros'), 5353);
});

test('contadores pequeños y vacíos', () => {
  assert.equal(contadorEs('1 libro'), 1);
  assert.equal(contadorEs('24 libros'), 24);
  assert.equal(contadorEs('999 libros'), 999);
  assert.equal(contadorEs('  0 libros'), 0);
  assert.ok(Number.isNaN(contadorEs('Sin resultados')));
  assert.ok(Number.isNaN(contadorEs('')));
  assert.ok(Number.isNaN(contadorEs(null)));
});

test('no inventa millares', () => {
  assert.equal(contadorEs('5 libros de 1.200'), 5);
});
