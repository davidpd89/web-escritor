// «Quita lo que NO quieras ver» (sin) y lo elegido dentro de un tipo en el test (solo): la regla del catálogo.
import test from 'node:test';
import assert from 'node:assert/strict';
import {reglas} from './reglas-catalogo.mjs';

const ruta = (tipo, gen = []) => ({tipo, gen, sub: [], grande: []});
const libro = (group, categories = '') => ({group, categories});
const terror = [ruta(['terror'], ['paranormal'])];
const romance = [ruta(['romantica'])];

test('sin filtros pasa todo', () => assert.equal(reglas.picksOk(libro('comic'), {}, []), true));

test('quitar un tipo quita solo ese tipo', () => {
  assert.equal(reglas.picksOk(libro('comic'), {sin: 'comic|manuales'}, []), false);
  assert.equal(reglas.picksOk(libro('novela'), {sin: 'comic|manuales'}, []), true);
});

test('quitar un género dentro de un tipo no toca el mismo género en otro', () => {
  const v = {sin: 'novela:terror'};
  assert.equal(reglas.picksOk(libro('novela'), v, terror), false);
  assert.equal(reglas.picksOk(libro('novela'), v, romance), true);
  assert.equal(reglas.picksOk(libro('comic'), v, terror), true);
});

test('lo elegido en un tipo no vacía los demás tipos', () => {
  const v = {solo: 'novela:terror'};
  assert.equal(reglas.picksOk(libro('novela'), v, terror), true);
  assert.equal(reglas.picksOk(libro('novela'), v, romance), false);
  assert.equal(reglas.picksOk(libro('comic'), v, romance), true);
});

test('varios del mismo nivel suman; niveles distintos se piden a la vez', () => {
  assert.equal(reglas.picksOk(libro('novela'), {solo: 'novela:terror|novela:romantica'}, romance), true);
  assert.equal(reglas.picksOk(libro('novela'), {solo: 'novela:terror|novela>paranormal'}, terror), true);
  assert.equal(reglas.picksOk(libro('novela'), {solo: 'novela:terror|novela>otro'}, terror), false);
  assert.equal(reglas.picksOk(libro('comic'), {solo: 'comic:manga|comic@edad-9-12'}, [ruta(['manga'])]), false);
});

test('«sin sagas» quita los libros de saga', () => {
  assert.equal(reglas.picksOk(libro('novela', 'narrativa de-saga'), {sin: 'saga'}, []), false);
  assert.equal(reglas.picksOk(libro('novela', 'narrativa'), {sin: 'saga'}, []), true);
});

test('una ficha mal escrita en la dirección no rompe ni filtra', () => {
  assert.equal(reglas.picksOk(libro('novela'), {solo: '<script>|novela:'}, terror), true);
});

test('sin concretar la edición especial, sigue pidiendo edición especial', async () => {
  const {criterios} = await import('../../assets/catalogue-elegir.mjs');
  assert.deepEqual(criterios({edicion: ['edicion-especial']}).edicion, ['edicion-especial']);
  assert.deepEqual(criterios({edicion: ['edicion-especial'], subedicion: ['edicion-limitada']}).edicion, ['edicion-limitada']);
});
