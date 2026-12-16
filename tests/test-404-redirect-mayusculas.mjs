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
console.log('PASS 404-redirect-mayusculas');
