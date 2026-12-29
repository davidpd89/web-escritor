import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const codigo = fs.readFileSync(new URL('../assets/404-redirect.js', import.meta.url), 'utf8');
const ORIGEN = 'https://sitio.test';
function destino(pathname, search = '', hash = '') {
  let ir = null;
  vm.runInNewContext(codigo, { location: { origin: ORIGEN, pathname, search, hash, replace: (u) => { ir = u; } } });
  return ir;
}

// Mayúsculas escritas a mano: a la ruta en minúsculas, conservando query y hash.
assert.equal(destino('/Cuaderno/', '?a=1', '#x'), ORIGEN + '/cuaderno/?a=1#x');
assert.equal(destino('/LIBROS/'), ORIGEN + '/libros/');
assert.equal(destino('/Herramientas'), ORIGEN + '/herramientas');
// Ya en minúsculas: no hay redirección (evita bucles en un 404 real).
assert.equal(destino('/esto-no-existe/'), null);
// El dominio delante sigue funcionando y no se rompe con las mayúsculas.
assert.equal(destino('/davidportodiaz.com/cuaderno/', '?q=1'), ORIGEN + '/cuaderno/?q=1');
assert.equal(destino('/www.davidportodiaz.com'), ORIGEN + '/');
// Barras de más no pueden sacar al lector del sitio (redirección abierta, Sonar S6105).
assert.equal(destino('//EVIL.com/x'), ORIGEN + '/evil.com/x');
assert.equal(destino('/davidportodiaz.com//evil.com/x'), ORIGEN + '/evil.com/x');
assert.ok(destino('/\\Evil.com').startsWith(ORIGEN + '/'));
// Atajos escritos a mano (hallazgo H-1 de Copilot QA): a su sección bajo /recomendaciones/, con el resto de la ruta.
assert.equal(destino('/novedades/'), ORIGEN + '/recomendaciones/novedades-de-la-semana/');
assert.equal(destino('/novedades', '?a=1'), ORIGEN + '/recomendaciones/novedades-de-la-semana/?a=1');
assert.equal(destino('/generos/fantasia/'), ORIGEN + '/recomendaciones/generos/fantasia/');
assert.equal(destino('/catalogo/'), ORIGEN + '/recomendaciones/');
// Los mismos atajos bajo /recomendaciones/ (QA web entera 24/12): "/recomendaciones/novedades/" daba 404.
assert.equal(destino('/recomendaciones/novedades/', '', '#q=1'), ORIGEN + '/recomendaciones/novedades-de-la-semana/#q=1');
assert.equal(destino('/recomendaciones/catalogo/'), ORIGEN + '/recomendaciones/');
// Si el atajo ya es la ruta pedida (un género o autor que no existe), se queda el 404: sin bucle.
assert.equal(destino('/recomendaciones/generos/no-existe/'), null);
assert.equal(destino('/recomendaciones/autores/nadie'), null);
assert.equal(destino('/recomendaciones/generos/'), null);
// Dirección de ficha recortada: al catálogo, no a «Libros de texto» (29/12); una ficha que no existe sigue en 404.
assert.equal(destino('/recomendaciones/libros/', '?a=1'), ORIGEN + '/recomendaciones/?a=1');
assert.equal(destino('/recomendaciones/libros'), ORIGEN + '/recomendaciones/');
assert.equal(destino('/recomendaciones/autor/'), ORIGEN + '/recomendaciones/autores/');
assert.equal(destino('/recomendaciones/libros/no-existe/'), null);
// Mayúsculas primero: un solo paso cada vez (el siguiente 404 aplica el atajo).
assert.equal(destino('/Novedades/'), ORIGEN + '/novedades/');
// Lo que no es atajo sigue siendo 404 (sin bucle).
assert.equal(destino('/recomendaciones/no-existe/'), null);
assert.equal(destino('/constructor/'), null);
// Categoría sin "/categorias/<tipo>/" (FUN-05 de Copilot QA): se busca en el índice publicado. Nombre aproximado (23/12):
// una única categoría que lo contiene; con dos candidatas, 404. Si el nombre está en dos tipos, manda el primero (Novela).
async function destinoCategoria(pathname, { ok = true, rutas = ['novela', 'novela/fantasia', 'novela/historica', 'novela/misterio-y-thriller',
  'novela/romantica-y-erotica', 'novela/terror', 'comic-y-manga/terror', 'infantil-y-juvenil', 'historia-y-ensayo', 'historia-y-ensayo/historia', 'cocina'] } = {}) {
  let ir = null;
  const pedidas = [];
  const html = rutas.map((s) => `<a href="/recomendaciones/categorias/${s}/">x</a>`).join('');
  const fetch = (u) => { pedidas.push(u); return Promise.resolve({ ok, text: () => Promise.resolve(html) }); };
  vm.runInNewContext(codigo, { fetch, location: { origin: ORIGEN, pathname, search: '', hash: '#f=1', replace: (u) => { ir = u; } } });
  for (let i = 0; i < 5; i++) await new Promise((res) => setTimeout(res, 0));
  return { ir, pedidas };
}
const A = ORIGEN + '/recomendaciones/categorias/';
for (const [de, a] of [['fantasia', 'novela/fantasia'], ['infantil', 'infantil-y-juvenil'], ['terror', 'novela/terror'], ['historia', 'historia-y-ensayo/historia'],
  ['thriller', 'novela/misterio-y-thriller'], ['novela-negra', 'novela/misterio-y-thriller'], ['romantica', 'novela/romantica-y-erotica'],
  ['romance', 'novela/romantica-y-erotica'], ['romantasy', 'novela/fantasia'], ['novela-historica', 'novela/historica'], ['recetas', 'cocina']]) {
  assert.equal((await destinoCategoria(`/recomendaciones/${de}/`)).ir, `${A}${a}/#f=1`, de);
}
assert.equal((await destinoCategoria('/recomendaciones/no-existe/')).ir, null);
assert.equal((await destinoCategoria('/recomendaciones/fantasia/', { ok: false, rutas: [] })).ir, null);
assert.deepEqual((await destinoCategoria('/recomendaciones/autores/x/')).pedidas, []);
console.log('PASS 404-redirect-mayusculas');
