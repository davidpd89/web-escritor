// Test offline de qa/lib/numero-es.mjs: node qa/lib/numero-es.test.mjs (lo lanza tests/test_qa_comercio_proximos.py).
import assert from 'node:assert/strict';
import { enteroEs } from './numero-es.mjs';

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
console.log('numero-es.test: OK');
