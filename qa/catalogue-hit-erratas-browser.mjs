// Buscador en modo errata («alanna» → «… parecidos»): antes no se resaltaba nada porque markHits solo marcaba
// subcadenas exactas. Ahora marca la palabra parecida que trajo el libro (20/12). Con el JS del árbol servido
// sobre QA_ORIGIN (por defecto producción): node qa/catalogue-hit-erratas-browser.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { chromium } from 'playwright';

const origin = process.env.QA_ORIGIN || 'https://davidportodiaz.com';
const js = readFileSync(new URL('../assets/reading-catalogue.js', import.meta.url), 'utf8');
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  if (!process.env.QA_ORIGIN_SIN_JS_LOCAL) await page.route(/\/assets\/reading-catalogue\.js/, r => r.fulfill({ body: js, contentType: 'application/javascript' }));
  const buscar = async q => {
    await page.goto(`${origin}/recomendaciones/?q=${encodeURIComponent(q)}`, { waitUntil: 'networkidle' });
    // La búsqueda se aplica tras cargar el catálogo: se espera a que el contador refleje la consulta y acabe de pintar.
    await page.waitForFunction(() => /parecidos|\d/.test(document.querySelector('[data-catalogue-count]')?.textContent || '')
      && !document.querySelector('[data-catalogue-painting]') && document.querySelector('mark.catalogue-hit'), null, { timeout: 30000 }).catch(() => {});
    return {
      cuenta: await page.locator('[data-catalogue-count]').first().textContent(),
      marcas: await page.locator('mark.catalogue-hit').allTextContents(),
    };
  };
  const errata = await buscar('alanna');
  assert.match(errata.cuenta, /parecidos/, `«alanna» no entró en modo errata: ${errata.cuenta}`);
  assert.ok(errata.marcas.some(m => /^alana$/i.test(m)), `«alanna» no resalta «Alana»: ${JSON.stringify(errata.marcas.slice(0, 10))}`);
  const exacta = await buscar('alana');
  assert.doesNotMatch(exacta.cuenta, /parecidos/);
  assert.ok(exacta.marcas.length && exacta.marcas.every(m => /^alana$/i.test(m.normalize('NFD').replace(/\p{M}/gu, ''))), `«alana» marca de más: ${JSON.stringify(exacta.marcas.slice(0, 10))}`);
  console.log('ok: errata', errata.cuenta.trim(), errata.marcas.slice(0, 5), '| exacta', exacta.marcas.length, 'marcas');
} finally {
  await browser.close();
}
