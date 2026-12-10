import assert from 'node:assert/strict';
import test from 'node:test';
import { mismaRuta, rutaCanonica } from './lib/ruta-canonica.mjs';

test('/premios y /premios.html son la misma página', () => {
  for (const [a, b] of [['/premios', '/premios.html'], ['/autor', '/autor.html'], ['/prensa', '/prensa.html'],
    ['/eventos', '/eventos.html'], ['/ferias', '/ferias.html'], ['/libros/', '/libros/index.html'], ['/libros', '/libros/']]) {
    assert.ok(mismaRuta(a, b), `${a} = ${b}`);
  }
});

test('la raíz y las páginas distintas no se confunden', () => {
  assert.equal(rutaCanonica('/index.html'), '/');
  assert.equal(rutaCanonica('https://davidportodiaz.com/'), '/');
  assert.ok(!mismaRuta('/premios', '/prensa.html'));
  assert.ok(!mismaRuta('/libros/a/', '/libros/b/'));
});
