// «alanna» (errata de «Alana») daba 8 libros sin nada que ver: lo exacto casaba pegando palabras («…al Anna…»)
// y eso impedía probar las erratas. Si las erratas traen una palabra parecida de verdad, mandan ellas (20/12).
// Se prueba el oráculo (qa/catalogue-filter-reference.mjs), que el motor del navegador sigue por paridad.
import assert from 'node:assert/strict';
import test from 'node:test';
import { filtrar } from '../qa/catalogue-filter-reference.mjs';

const libro = (bookId, title, author, publisher = '') => ({ bookId, title, author, publisher, isbn: '', categories: '', group: 'ficcion', formats: '', published: '2024-01-01' });
const LIBROS = [
  libro('pegada', 'Carta al Anna que fui', 'Pere Soler', 'Club'),
  libro('alana', 'La mala costumbre', 'Alana S. Portero', 'Seix Barral'),
  libro('otro', 'Cien años de soledad', 'Gabriel García Márquez', 'Debolsillo'),
];
const ids = q => filtrar(LIBROS, { q }, { today: '2026-12-20' }).ids;

test('«alanna» trae a Alana primero, por delante de lo que solo casa pegando palabras', () => {
  assert.equal(ids('alanna')[0], 'alana');
});

test('lo exacto sigue mandando cuando hay palabra real', () => {
  assert.deepEqual(ids('alana'), ['alana']);
  assert.deepEqual(ids('anna'), ['pegada']);
});

test('la palabra entera parecida manda sobre el principio parecido (24/12: «el hobit» daba 99 libros)', () => {
  const libros = [libro('habitamos', 'El lugar que habitamos', 'Ana Ruiz'), libro('hobbit', 'El hobbit', 'J. R. R. Tolkien')];
  assert.deepEqual(filtrar(libros, { q: 'el hobit' }, { today: '2026-12-20' }).ids, ['hobbit']);
  assert.deepEqual(filtrar(libros, { q: 'habitem' }, { today: '2026-12-20' }).ids, ['habitamos']);
});

test('a un solo cambio va antes que a dos', () => {
  const libros = [libro('principe', 'El príncipe', 'Nicolás Maquiavelo'), libro('principito', 'El principito', 'Antoine de Saint-Exupéry')];
  assert.deepEqual(filtrar(libros, { q: 'el principto' }, { today: '2026-12-20' }).ids, ['principito', 'principe']);
});

test('«el» y «la» no deciden el orden si hay otra palabra', () => {
  const libros = [libro('joven', 'Quijote de guardia', 'Malaclypse El Joven'), { ...libro('quijote', 'El Quijote', 'Miguel de Cervantes'), published: '2025-01-01' }];
  assert.deepEqual(filtrar(libros, { q: 'el quijote' }, { today: '2026-12-20' }).ids, ['quijote', 'joven']);
  assert.deepEqual(filtrar(libros, { q: 'el' }, { today: '2026-12-20' }).ids[0], 'joven');
});

test('el título buscado entero va antes que otro que empieza igual, aunque sea más antiguo', () => {
  const libros = [{ ...libro('vigila', 'La asistenta te vigila (La asistenta 3)', 'Freida McFadden'), published: '2026-01-01' }, libro('asistenta', 'La asistenta: Edición limitada', 'Freida McFadden')];
  assert.deepEqual(filtrar(libros, { q: 'la asistenta' }, { today: '2026-12-20' }).ids, ['asistenta', 'vigila']);
});

test('el artículo o el «don» del título no lo deja detrás de los libros que hablan de él', () => {
  const libros = [libro('congo', 'Quijote en el Congo', 'Xavier Aldekoa'), libro('leer', 'Cómo leer El Quijote', 'Jesús Pons'),
    { ...libro('mancha', 'Don Quijote de la Mancha', 'Miguel de Cervantes'), published: '2025-01-01' }, { ...libro('entero', 'El Quijote (Clásicos)', 'Miguel de Cervantes'), published: '2016-04-07' }];
  assert.deepEqual(filtrar(libros, { q: 'quijote' }, { today: '2026-12-31' }).ids, ['entero', 'mancha', 'congo', 'leer']);
  // Con el artículo escrito, el título literal sigue mandando sobre el que no lo lleva.
  const sombras = [libro('con', 'La sombra', 'Ana Ruiz'), { ...libro('sin', 'Sombra', 'Eva Gil'), published: '2020-01-01' }];
  assert.deepEqual(filtrar(sombras, { q: 'sombra' }, { today: '2026-12-31' }).ids, ['sin', 'con']);
  assert.equal(filtrar(sombras, { q: 'la sombra' }, { today: '2026-12-31' }).ids[0], 'con');
});

test('en una serie o marca, el subtítulo no gana a los libros principales', () => {
  // «harry potter» daba primero «Harry Potter: Artefactos del Mundo Mágico» y, detrás, las novelas (01/01).
  const novelas = Array.from({ length: 9 }, (_, i) => ({ ...libro('novela' + i, `Harry Potter y la aventura ${i}`, 'J. K. Rowling'), published: `2025-01-0${9 - i}` }));
  const objetos = { ...libro('objetos', 'Harry Potter: Artefactos del Mundo Mágico', 'Jody Revenson'), published: '2020-01-01' };
  const entero = { ...libro('entero', 'Harry Potter', 'Ana Ruiz'), published: '2010-01-01' };
  assert.deepEqual(filtrar([objetos, entero, ...novelas], { q: 'harry potter' }, { today: '2027-01-01' }).ids, ['entero', ...novelas.map(b => b.bookId), 'objetos']);
  // Con pocos títulos no es una serie: el título sin subtítulo sigue siendo el más exacto.
  assert.equal(filtrar([objetos, ...novelas.slice(0, 3)], { q: 'harry potter' }, { today: '2027-01-01' }).ids[0], 'objetos');
});

test('sin palabra parecida, lo pegado se conserva', () => {
  const sinAlana = LIBROS.filter(b => b.bookId !== 'alana');
  assert.deepEqual(filtrar(sinAlana, { q: 'alanna' }, { today: '2026-12-20' }).ids, ['pegada']);
});

test('con una errata, las palabras seguidas en un campo van antes que repartidas entre autor y título', () => {
  // «harry poter» daba primero «Hierro y poder», de Harry Sidebottom (02/01).
  const libros = [{ ...libro('poder', 'Hierro y poder', 'Harry Sidebottom'), published: '2026-01-01' }, libro('potter', 'Harry Potter y la piedra filosofal', 'J. K. Rowling')];
  assert.deepEqual(filtrar(libros, { q: 'harry poter' }, { today: '2027-01-02' }).ids, ['potter', 'poder']);
});
