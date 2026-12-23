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
// Mayúsculas primero: un solo paso cada vez (el siguiente 404 aplica el atajo).
assert.equal(destino('/Novedades/'), ORIGEN + '/novedades/');
// Lo que no es atajo sigue siendo 404 (sin bucle).
assert.equal(destino('/recomendaciones/no-existe/'), null);
assert.equal(destino('/constructor/'), null);
// Género sin "/generos/" (FUN-05 de Copilot QA): solo si la página del género existe.
async function destinoGenero(pathname, existe) {
  let ir = null;
  const pedidas = [];
  const fetch = (u) => { pedidas.push(u); return Promise.resolve({ ok: existe }); };
  vm.runInNewContext(codigo, { fetch, location: { origin: ORIGEN, pathname, search: '', hash: '#f=1', replace: (u) => { ir = u; } } });
  await new Promise((r) => setTimeout(r, 0));
  return { ir, pedidas };
}
let r = await destinoGenero('/recomendaciones/infantil/', true);
assert.deepEqual(r.pedidas, [ORIGEN + '/recomendaciones/generos/infantil/']);
assert.equal(r.ir, ORIGEN + '/recomendaciones/generos/infantil/#f=1');
r = await destinoGenero('/recomendaciones/no-existe/', false);
assert.equal(r.ir, null);
r = await destinoGenero('/recomendaciones/autores/x/', true);
assert.deepEqual(r.pedidas, []);
// Nombre aproximado (23/12): un único género de la lista publicada que lo contiene; con dos candidatos, 404.
async function destinoAproximado(pathname) {
  let ir = null;
  const lista = ['fantasia', 'historia', 'novela-historica', 'misterio-y-thriller', 'romance', 'romantasy']
    .map((s) => `<a href="/recomendaciones/generos/${s}/">x</a>`).join('');
  const fetch = (u, o) => Promise.resolve(o && o.method === 'HEAD' ? { ok: false } : { ok: true, text: () => Promise.resolve(lista) });
  vm.runInNewContext(codigo, { fetch, location: { origin: ORIGEN, pathname, search: '', hash: '', replace: (u) => { ir = u; } } });
  for (let i = 0; i < 5; i++) await new Promise((res) => setTimeout(res, 0));
  return ir;
}
assert.equal(await destinoAproximado('/recomendaciones/thriller/'), ORIGEN + '/recomendaciones/generos/misterio-y-thriller/');
assert.equal(await destinoAproximado('/recomendaciones/novela-negra/'), ORIGEN + '/recomendaciones/generos/misterio-y-thriller/');
assert.equal(await destinoAproximado('/recomendaciones/romantica/'), ORIGEN + '/recomendaciones/generos/romance/');
assert.equal(await destinoAproximado('/recomendaciones/historica/'), null);
console.log('PASS 404-redirect-mayusculas');
