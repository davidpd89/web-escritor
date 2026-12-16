// Buscador del catálogo: el emoji o las etiquetas HTML pegadas no deben vaciar una búsqueda con palabras
// («quijote 😀» daba 0 libros; «<b>quijote</b>» también). Se prueba la función real extraída del asset.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const src = readFileSync(new URL('../assets/reading-catalogue.js', import.meta.url), 'utf8');
const normalizeSrc = src.match(/const normalize = .*;/)[0];
const m = src.match(/const searchQuery = raw => \{[\s\S]*?\n  \};/);
assert.ok(m, 'no se encontró searchQuery');
const searchQuery = new Function(`${normalizeSrc}; ${m[0]}; return searchQuery;`)();

test('emoji y símbolos sueltos se ignoran si hay palabras', () => {
  assert.equal(searchQuery('quijote 😀'), 'quijote');
  assert.equal(searchQuery('libros 📖 de terror 😱'), 'libros de terror');
  assert.equal(searchQuery('sancho & quijote'), 'sancho quijote');
});

test('las etiquetas HTML pegadas se quitan', () => {
  assert.equal(searchQuery('<b>quijote</b>'), 'quijote');
  assert.equal(searchQuery('el <i>principito</i>'), 'el principito');
});

test('una consulta solo de símbolos se conserva tal cual', () => {
  assert.equal(searchQuery('*'), '*');
  assert.equal(searchQuery('%'), '%');
  assert.equal(searchQuery('😀'), '😀');
});

test('lo que ya funcionaba sigue igual', () => {
  assert.equal(searchQuery('Cien años de soledad'), 'cien anos de soledad');
  assert.equal(searchQuery('c++'), 'c++');
  assert.equal(searchQuery('AT&T'), 'at&t');
  assert.equal(searchQuery('ISBN: 978 84 13445564'), '9788413445564');
  assert.equal(searchQuery('978-84-134-4556-4'), '9788413445564');
  assert.equal(searchQuery("o'brien"), "o'brien");
});
