import assert from 'node:assert/strict';
import { evaluateChromeContamination } from '../qa/pagefind-chrome-guard.mjs';

const pages = (n, prefix = '/p') => Array.from({ length: n }, (_, i) => ({ url: `${prefix}${i}/` }));
const catalogue = (n) => pages(n, '/recomendaciones/libros/l');

// Legitimo: 9 de cientos de paginas (el caso de main el 16/12) + catalogo que no cuenta.
const all = [...pages(300), ...catalogue(500)];
assert.equal(evaluateChromeContamination([...pages(9), ...catalogue(200)], all).ok, true);

// Contaminado: coinciden todas las paginas no-catalogo.
assert.equal(evaluateChromeContamination(all, all).ok, false);
assert.equal(evaluateChromeContamination(pages(300), all).ok, false);

// Contaminado en un sitio pequeno (56 paginas, caso original del comentario).
const small = pages(56);
assert.equal(evaluateChromeContamination(small, small).ok, false);
assert.equal(evaluateChromeContamination(pages(9), small).ok, true);

// Indice casi vacio: no se da por bueno.
assert.equal(evaluateChromeContamination(pages(1), pages(3)).ok, false);

console.log('pagefind-chrome-guard: PASS');
