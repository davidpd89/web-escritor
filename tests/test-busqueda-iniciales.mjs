// Los buscadores del catálogo y de autores ignoran puntos, espacios, guiones y apóstrofos:
// «JK» encuentra «J.K. Rowling». Se prueban las funciones reales extraídas de los assets.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const leer = f => readFileSync(new URL('../assets/' + f, import.meta.url), 'utf8');
const linea = (src, patron) => { const m = src.match(patron); assert.ok(m, 'no se encontró ' + patron); return m[0]; };

const catalogo = leer('reading-catalogue.js');
const autores = leer('catalogue-authors.js');

// reading-catalogue: normalize + compact + el emparejado por término.
const normalizeSrc = linea(catalogo, /const normalize = .*;/);
const compactCat = linea(catalogo, /const compact = .*;/);
const normalize = new Function(`${normalizeSrc}; return normalize;`)();
const compactC = new Function(`${normalizeSrc}; ${compactCat}; return compact;`)();
// autores: fold + compact.
const foldSrc = linea(autores, /const fold = .*;/);
const compactAut = linea(autores, /const compact = .*;/);
const compactA = new Function(`${foldSrc}; ${compactAut}; return compact;`)();

const coincide = (compact, hay, consulta) => {
  const flat = compact(hay);
  return consulta.split(/\s+/).filter(Boolean).every(t => { const c = compact(t); return c && flat.includes(c); });
};

const CASOS = [
  ['J.K. Rowling', ['JK', 'jk rowling', 'J.K.', 'J. K.', 'j k', 'j.k rowling', 'rowling jk', 'JK Rowling']],
  ['J. R. R. Tolkien', ['JRR', 'jrr tolkien', 'J.R.R.', 'j r r']],
  ["Patrick O'Brian", ['obrian', "o'brian", 'o brian', 'O’Brian']],
  ['Jean-Paul Sartre', ['jeanpaul', 'jean paul', 'jean-paul']],
  ['García Márquez', ['garcia marquez', 'GARCÍA']],
];

for (const [nombre, consultas] of CASOS) {
  test('buscador de catálogo: ' + nombre, () => {
    for (const q of consultas) assert.ok(coincide(compactC, nombre, q), `«${q}» no encuentra «${nombre}»`);
  });
  test('buscador de autores: ' + nombre, () => {
    for (const q of consultas) assert.ok(coincide(compactA, nombre, q), `«${q}» no encuentra «${nombre}»`);
  });
}

test('no encuentra lo que no está', () => {
  for (const c of [compactC, compactA]) {
    assert.ok(!coincide(c, 'J.K. Rowling', 'tolkien'));
    assert.ok(!coincide(c, 'J.K. Rowling', 'jkx'));
  }
});

test('una consulta solo de signos no coincide con todo', () => {
  assert.equal(compactC('.- \''), '');
  assert.equal(compactA('. - \''), '');
});

test('ambos buscadores aplican la forma compacta al emparejar', () => {
  // Forma perezosa: compactOf(card) calcula y cachea la forma compacta en compactIndex.
  assert.match(catalogo, /const compactOf = card => \{[^}]*compactIndex\.get\(card\)[^}]*compactIndex\.set\(card,[^}]*replace\(\/\[\^\\p\{L\}\\p\{N\}\]\+\/gu, ''\)/);
  assert.match(catalogo, /compactOf\(card\)\.includes\(flat\)/);
  assert.match(catalogo, /compact\(label\.textContent\)\.includes\(queryFlat\)/);
  assert.match(autores, /it\.flat\.includes\(flat\)/);
});

test('normalize del catálogo sigue ignorando tildes y comas', () => {
  assert.equal(normalize('García, Márquez'), 'garcia marquez');
});
