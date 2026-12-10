import assert from 'node:assert/strict';
import { canonicalPath } from '../qa/pagefind-path.mjs';

// Pagefind indexa /premios.html; el registro de contenido usa /premios (postdeploy-deep-audit, 10/12).
for (const [a, b] of [
  ['/premios.html', '/premios'],
  ['/autor.html', '/autor'],
  ['/prensa.html', '/prensa'],
  ['/eventos.html', '/eventos'],
  ['/ferias.html', '/ferias'],
  ['/recomendaciones/autores/han-kang/', '/recomendaciones/autores/han-kang'],
  ['/recomendaciones/autores/han-kang/index.html', '/recomendaciones/autores/han-kang'],
  ['/', '/'],
  ['/index.html', '/'],
]) assert.equal(canonicalPath(a), canonicalPath(b), `${a} != ${b}`);
assert.notEqual(canonicalPath('/premios.html'), canonicalPath('/prensa'));
console.log('PASS pagefind canonical path');
