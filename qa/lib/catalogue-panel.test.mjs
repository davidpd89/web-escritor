// Test offline de qa/lib/catalogue-panel.mjs (#2767): node qa/lib/catalogue-panel.test.mjs (lo lanza
// tests/test_catalogue_panel_js.py). Sin navegador: una página falsa con los grupos tal como los deja
// scripts/build-reading-catalogue.py con las categorías de Amazon («genero» y «grupo» fuera de escena).
import assert from 'node:assert/strict';
import { GENRE_FACETS, TYPE_FACETS, cardFacetValues, revealFilter, visibleFacet } from './catalogue-panel.mjs';

const grupo = (key, offstage) => ({
  hidden: offstage, dataset: { facetGroup: key },
  hasAttribute: a => offstage && a === 'data-facet-offstage',
  closest: sel => (sel === '[data-facet-offstage]' && offstage ? grupo(key, offstage) : null),
});
const paginaFalsa = (grupos, tarjetas = [], rutas = null) => {
  const loc = elementos => ({
    count: async () => elementos.length,
    isVisible: async () => false, // sin botón «Filtrar»: escritorio
    getAttribute: async () => null,
    first() { return loc(elementos.slice(0, 1)); },
    evaluate: async fn => fn(elementos[0]),
    evaluateAll: async (fn, arg) => fn(elementos, arg),
  });
  globalThis.document = { querySelector: () => (rutas ? { textContent: JSON.stringify(rutas) } : null) };
  return {
    locator(sel) {
      if (sel === '[data-catalogue-book]:visible') return loc(tarjetas);
      const m = sel.match(/data-facet(?:-group)?="([\w-]+)"/);
      return loc(m && grupos[m[1]] ? [grupos[m[1]]] : []);
    },
    evaluate: async () => 0,
  };
};

// Con rutas de Amazon: «gen» y «tipo» se ven; «genero» y «grupo» están fuera de escena.
const conRutas = paginaFalsa({ gen: grupo('gen', false), genero: grupo('genero', true), tipo: grupo('tipo', false), grupo: grupo('grupo', true) });
assert.equal(await visibleFacet(conRutas, GENRE_FACETS), 'gen');
assert.equal(await visibleFacet(conRutas, TYPE_FACETS), 'tipo');
// Aunque se pida primero el grupo antiguo, uno fuera de escena nunca se elige.
assert.equal(await visibleFacet(conRutas, ['genero', 'gen']), 'gen');
assert.equal(await visibleFacet(conRutas, ['genero']), null);

// Sin rutas (fixtures, libros aún sin barrer): el «Género» de antes es el visible.
const sinRutas = paginaFalsa({ genero: grupo('genero', false), grupo: grupo('grupo', false) });
assert.equal(await visibleFacet(sinRutas, GENRE_FACETS), 'genero');
assert.equal(await visibleFacet(sinRutas, TYPE_FACETS), 'grupo');

// revealFilter falla al momento con un mensaje claro sobre un control fuera de escena (antes: 30 s de timeout).
await assert.rejects(revealFilter(conRutas, 'input[data-facet="genero"][value="fantasia"]'), /fuera de escena/);

// Valores por tarjeta: las facetas de Amazon salen de data-rutas + JSON de rutas; el resto de data-categories.
const rutas = { names: { tipo: [['ficcion', 'Ficción', 2]], gen: [['fantasia', 'Fantasía', 1], ['terror', 'Terror', 1]], sub: [], grande: [] },
  routes: ['0|0||', '0|1||'] };
const tarjetas = [{ dataset: { rutas: '0', categories: 'novela fantasia' } }, { dataset: { rutas: '1 0', categories: 'novela' } }, { dataset: {} }];
const pag = paginaFalsa({}, tarjetas, rutas);
assert.deepEqual(await cardFacetValues(pag, 'gen'), [['fantasia'], ['terror', 'fantasia'], []]);
assert.deepEqual(await cardFacetValues(pag, 'genero'), [['novela', 'fantasia'], ['novela'], []]);
assert.deepEqual(await cardFacetValues(paginaFalsa({}, tarjetas, null), 'gen'), [['novela', 'fantasia'], ['novela'], []]);

console.log('catalogue-panel.test: OK');
