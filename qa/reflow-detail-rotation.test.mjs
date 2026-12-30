import test from 'node:test';
import assert from 'node:assert/strict';
import { selectFamilyRoutes, familyOf, routeBucket, SIBLINGS_AS_FAMILY } from './reflow-detail-rotation.mjs';

const books = Array.from({ length: 70 }, (_, i) => `/recomendaciones/libros/l${String(i).padStart(3, '0')}/`);
const authors = Array.from({ length: 21 }, (_, i) => `/recomendaciones/autores/a${String(i).padStart(3, '0')}/`);
const pages = Array.from({ length: 9 }, (_, i) => `/recomendaciones/pagina/${i + 2}/`);
const houses = Array.from({ length: 6 }, (_, i) => `/editoriales/e${i}/`);
const fixed = ['/', '/recomendaciones/', '/recomendaciones/libros/', '/editoriales/', '/blog/x/'];
const family = [...books, ...authors, ...pages, ...houses];
const all = [...fixed, ...family];
const size = (r) => (r.endsWith('l069/') ? 9e6 : r.length);

test('cada familia que crece con el catalogo se reconoce; las portadas de seccion no', () => {
  assert.equal(familyOf('/recomendaciones/libros/x/'), 'libros');
  assert.equal(familyOf('/recomendaciones/autores/x/'), 'autores');
  assert.equal(familyOf('/recomendaciones/editoriales/x/'), 'editoriales');
  assert.equal(familyOf('/recomendaciones/pagina/7/'), 'paginas');
  assert.equal(familyOf('/editoriales/x/'), 'editoriales-portada');
  for (const r of fixed) assert.equal(familyOf(r), null, r);
});

test('la familia sale de la forma de la ruta: tambien las secciones que aun no existen', () => {
  for (const s of ['actores', 'traductores', 'sagas', 'en-pantalla', 'seccion-futura']) {
    assert.equal(familyOf(`/recomendaciones/${s}/x/`), s);
    assert.equal(familyOf(`/recomendaciones/${s}/pagina/3/`), `${s}-paginas`);
    assert.equal(familyOf(`/recomendaciones/${s}/`), null);
  }
  assert.equal(familyOf('/recomendaciones/editoriales/x/pagina/2/'), 'editoriales-paginas');
  assert.equal(familyOf('/editoriales/x/pagina/2/'), 'editoriales-paginas');
});

test('una seccion nueva con miles de paginas no alarga el run', () => {
  const grown = [...all, ...Array.from({ length: 3000 }, (_, i) => `/recomendaciones/seccion-futura/n-${i}/`)];
  assert.equal(selectFamilyRoutes(grown, { budget: 20, cursor: 7, heaviest: 0 }).routes.length, fixed.length + 20);
});

test('fuera de recomendaciones rota el directorio con muchas hermanas; el pequeno va entero', () => {
  const dir = (n) => Array.from({ length: n }, (_, i) => `/atlas/c-${i}/`);
  const audited = (n) => selectFamilyRoutes([...all, ...dir(n)], { budget: 20, cursor: 7, heaviest: 0 }).routes.length;
  assert.equal(audited(SIBLINGS_AS_FAMILY), fixed.length + 20 + SIBLINGS_AS_FAMILY);
  assert.equal(audited(SIBLINGS_AS_FAMILY + 1), fixed.length + 20);
});

test('sin presupuesto (0 o invalido) devuelve todas las rutas', () => {
  for (const budget of [0, NaN, -3, 1e9]) {
    assert.equal(selectFamilyRoutes(all, { budget, heaviest: 0 }).routes.length, all.length);
  }
});

test('la duracion no crece con el catalogo: siempre el mismo numero de fichas', () => {
  const grown = [...all, ...Array.from({ length: 5000 }, (_, i) => `/recomendaciones/libros/n-${i}/`)];
  for (const list of [all, grown]) {
    const { routes } = selectFamilyRoutes(list, { budget: 20, cursor: 123456, heaviest: 0 });
    assert.equal(routes.length, fixed.length + 20);
  }
});

test('las paginas que no son de familia se recorren siempre', () => {
  let cursor = 0;
  for (let run = 0; run < 10; run++) {
    const sel = selectFamilyRoutes(all, { budget: 15, cursor, heaviest: 0 });
    for (const r of fixed) assert.ok(sel.routes.includes(r), `${r} run ${run}`);
    cursor = sel.next;
  }
});

test('encadenando el cursor, un ciclo cubre todas las fichas una vez cada una', () => {
  const seen = new Map();
  let cursor = 987654321;
  const { cycleRuns } = selectFamilyRoutes(all, { budget: 15, cursor, heaviest: 0 });
  assert.equal(cycleRuns, Math.ceil(family.length / 15));
  for (let run = 0; run < cycleRuns; run++) {
    const sel = selectFamilyRoutes(all, { budget: 15, cursor, heaviest: 0 });
    sel.routes.filter((r) => !fixed.includes(r)).forEach((r) => seen.set(r, (seen.get(r) || 0) + 1));
    cursor = sel.next;
  }
  assert.equal(seen.size, family.length);
  // Solo la ultima ventana, al dar la vuelta, puede repetir alguna.
  const repeated = [...seen.values()].filter((n) => n > 1).length;
  assert.ok(repeated < 15, String(repeated));
});

test('un run que falla no avanza: repetir el cursor repite la ventana', () => {
  const a = selectFamilyRoutes(all, { budget: 15, cursor: 42, heaviest: 0 });
  const b = selectFamilyRoutes(all, { budget: 15, cursor: 42, heaviest: 0 });
  assert.deepEqual(a.routes, b.routes);
  assert.equal(a.next, b.next);
});

test('las altas no mueven las fichas que ya tocaban en la ventana', () => {
  const sel = selectFamilyRoutes(all, { budget: 15, cursor: 0, heaviest: 0 });
  const grown = [...all, `/recomendaciones/libros/zz-nuevo/`];
  const after = new Set(selectFamilyRoutes(grown, { budget: 16, cursor: 0, heaviest: 0 }).routes);
  for (const r of sel.routes) assert.ok(after.has(r), r);
});

test('las fichas mas pesadas entran en todos los runs', () => {
  let cursor = 0;
  for (let run = 0; run < 8; run++) {
    const sel = selectFamilyRoutes(all, { budget: 10, cursor, heaviest: 1, sizeOf: size });
    assert.ok(sel.routes.includes('/recomendaciones/libros/l069/'));
    cursor = sel.next;
  }
});

test('el resultado no depende del orden de entrada', () => {
  const a = selectFamilyRoutes(all, { budget: 12, cursor: 5, heaviest: 2, sizeOf: size });
  const b = selectFamilyRoutes([...all].reverse(), { budget: 12, cursor: 5, heaviest: 2, sizeOf: size });
  assert.deepEqual(a.routes, b.routes);
  assert.equal(a.next, b.next);
});

test('routeBucket sigue repartiendo de forma aproximadamente uniforme', () => {
  const many = Array.from({ length: 7000 }, (_, i) => `/recomendaciones/libros/libro-${i}-97884${i}/`);
  const counts = Array(7).fill(0);
  many.forEach((r) => counts[routeBucket(r, 7)]++);
  for (const c of counts) assert.ok(c > 850 && c < 1150, String(counts));
});
