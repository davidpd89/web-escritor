import assert from 'node:assert/strict';
import test from 'node:test';
import { auditScope, scopePages } from './lib/audit-scope.mjs';

const pages = [
  ...['index.html', 'editoriales/a.html', 'herramientas/b.html'].map(sourceFile => ({ sourceFile })),
  ...Array.from({ length: 5000 }, (_, i) => ({ sourceFile: `recomendaciones/libro-${i}/index.html` })),
];
const quiet = fn => { const log = console.log; console.log = () => {}; try { return fn(); } finally { console.log = log; } };

test('por defecto recorre el sitio entero', () => {
  assert.equal(auditScope({}).mode, 'completo');
  assert.equal(quiet(() => scopePages(pages, { env: {} })).length, pages.length);
});

test('la muestra conserva todas las páginas fijas y acota las fichas', () => {
  const env = { AUDIT_SCOPE: 'muestra', AUDIT_SAMPLE: '200', EXPECTED_RELEASE_SHA: 'abc' };
  const out = quiet(() => scopePages(pages, { env }));
  assert.equal(out.length, 203);
  for (const f of ['index.html', 'editoriales/a.html', 'herramientas/b.html']) assert.ok(out.some(x => x.sourceFile === f), f);
  assert.equal(new Set(out).size, out.length);
});

test('la muestra es estable por SHA y rota entre despliegues', () => {
  const pick = sha => quiet(() => scopePages(pages, { env: { AUDIT_SCOPE: 'muestra', AUDIT_SAMPLE: '200', EXPECTED_RELEASE_SHA: sha } }))
    .map(x => x.sourceFile).join();
  assert.equal(pick('abc'), pick('abc'));
  assert.notEqual(pick('abc'), pick('def'));
});

test('las tandas de noches seguidas cubren el sitio entero sin repetir', () => {
  const tanda = dia => quiet(() => scopePages(pages, { env: { AUDIT_SCOPE: 'tanda', AUDIT_SAMPLE: '500', AUDIT_DIA: String(dia) } }))
    .map(x => x.sourceFile);
  const noches = Array.from({ length: 10 }, (_, i) => tanda(20000 + i));
  const fichas = noches.flat().filter(f => f.startsWith('recomendaciones/'));
  assert.equal(fichas.length, 5000);
  assert.equal(new Set(fichas).size, 5000);
  for (const n of noches) {
    assert.ok(n.includes('index.html') && n.includes('editoriales/a.html'));
    assert.ok(n.length < 700, String(n.length));
  }
});

test('acepta rutas sueltas y rechaza un ámbito desconocido', () => {
  const files = pages.map(x => x.sourceFile);
  const out = quiet(() => scopePages(files, { env: { AUDIT_SCOPE: 'muestra', AUDIT_SAMPLE: '10' } }));
  assert.equal(out.length, 13);
  assert.throws(() => auditScope({ AUDIT_SCOPE: 'todo' }), /AUDIT_SCOPE desconocido/);
});
