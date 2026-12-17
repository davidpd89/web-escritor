// Test offline de qa/lib/salida-qa.mjs: node qa/lib/salida-qa.test.mjs (lo lanza tests/test_salida_qa_js.py).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { DIR_QA, RAIZ, directorioInforme, nombreInforme, rutaInforme, rutaSalidaSegura } from './salida-qa.mjs';

// Normales: relativas dentro del repo y absolutas dentro.
assert.equal(rutaSalidaSegura('artifacts/x/informe.json'), path.join(RAIZ, 'artifacts', 'x', 'informe.json'));
assert.equal(rutaSalidaSegura(path.join(RAIZ, 'qa-artifacts', 'a.json')), path.join(RAIZ, 'qa-artifacts', 'a.json'));
assert.equal(rutaSalidaSegura('a/../b.json'), path.join(RAIZ, 'b.json'));
assert.equal(rutaSalidaSegura('..fichero.json'), path.join(RAIZ, '..fichero.json'));

// ../ que se sale y absolutas fuera.
for (const mala of ['../fuera.json', 'qa/../../fuera.json', path.join(os.tmpdir(), 'x.json'),
  path.resolve(RAIZ, '..', 'otro-repo', 'x.json'), '', '   ']) {
  assert.throws(() => rutaSalidaSegura(mala), /ruta de salida/, `debía rechazar ${JSON.stringify(mala)}`);
}
assert.throws(() => rutaSalidaSegura(null), /ruta de salida/);
if (process.platform === 'win32') assert.throws(() => rutaSalidaSegura('D:\\fuera.json'), /ruta de salida/);

// Base propia y carpeta permitida extra.
const base = path.join(RAIZ, 'qa-artifacts');
assert.throws(() => rutaSalidaSegura('../package.json', base), /fuera de/);
const tmp = os.tmpdir();
assert.equal(rutaSalidaSegura(path.join(tmp, 'ok.json'), RAIZ, [tmp]), path.join(tmp, 'ok.json'));
assert.throws(() => rutaSalidaSegura(path.join(tmp, '..', 'no.json'), RAIZ, [tmp]), /fuera de/);

// Informes: solo cuenta el nombre y siempre en qa-artifacts/.
assert.equal(rutaInforme('../../etc/x.json'), path.join(DIR_QA, 'x.json'));
assert.equal(rutaInforme('C:/Windows/y.json'), path.join(DIR_QA, 'y.json'));
assert.equal(rutaInforme(undefined, 'defecto.json'), path.join(DIR_QA, 'defecto.json'));
assert.equal(directorioInforme('../fuera/.tmp-recorrido-js'), path.join(DIR_QA, '.tmp-recorrido-js'));
fs.rmSync(path.join(DIR_QA, '.tmp-recorrido-js'), { recursive: true, force: true });
for (const malo of ['..', '.', 'a/..']) assert.throws(() => nombreInforme(malo), /nombre de informe/);
assert.throws(() => nombreInforme(''), /nombre de informe/);

console.log('salida-qa.test: OK');
