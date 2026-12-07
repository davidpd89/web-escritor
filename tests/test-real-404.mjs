import assert from 'node:assert/strict';
import { causaInfra, comprobar404, directivasRobots } from '../qa/lib/real-404.mjs';

const resp = (status, body, headers = {}) => ({ status, body, url: 'https://example.test/x/', headers: new Headers(headers) });

// noindex por meta o por cabecera X-Robots-Tag (con o sin agente delante).
assert.deepEqual(comprobar404('/x/', resp(404, '<meta name="robots" content="noindex, follow">')), { infra: '', error: '' });
assert.deepEqual(comprobar404('/x/', resp(404, '', { 'x-robots-tag': 'noindex' })), { infra: '', error: '' });
assert.ok(directivasRobots(resp(404, '', { 'x-robots-tag': 'googlebot: noindex' })).includes('noindex'));

// 404 vacía del proxy (06/12): fallo de la web con diagnóstico completo.
const vacia = comprobar404('/editoriales/x/', resp(404, '', { 'cf-ray': 'abc-MAD', 'content-type': 'text/plain' }));
assert.equal(vacia.infra, '');
assert.match(vacia.error, /must declare noindex/);
for (const campo of ['status=404', 'url=https://example.test/x/', 'content-type=text/plain', 'cf-ray=abc-MAD', 'cf-cache-status=-', 'len=0', 'inicio=""']) {
  assert.ok(vacia.error.includes(campo), campo + ' en ' + vacia.error);
}

// Estado distinto de 404 y «index» explícito.
assert.match(comprobar404('/x/', resp(200, '<title>Inicio</title>')).error, /real 404.*title=Inicio/);
assert.match(comprobar404('/x/', resp(404, '<meta name="robots" content="noindex">', { 'x-robots-tag': 'index' })).error, /must not declare index/);

// Cupo de Workers agotado o límite: INFRA, no fallo de la web.
const cupo = comprobar404('/x/', resp(429, 'error code: 1027'));
assert.equal(cupo.error, '');
assert.match(cupo.infra, /^INFRA \/x\/: Cloudflare 1027 \(cupo diario de Workers agotado\)/);
assert.match(causaInfra(resp(503, 'error code: 1015')), /1015/);
assert.equal(causaInfra(resp(429, 'slow down')), '429 tras reintentos');
assert.equal(causaInfra(resp(404, '')), '');

console.log('PASS real-404');
