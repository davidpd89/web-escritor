import assert from 'node:assert/strict';
import { chromium } from 'playwright';

// El botón «×» (.record-remove) de la ficha del objeto heredado declara min-width:2.75rem, pero la regla
// `html.v1 :is(…, .record-row) > * {min-width:0}` (misma especificidad, cargada después) lo anulaba: el botón medía
// ~24-25 px de ancho en 360 px, justo en el límite de WCAG 2.5.8. Debe medir 44 px.
// Uso: QA_ORIGIN=http://127.0.0.1:4173 node qa/objeto-heredado-boton-quitar-movil.mjs
const origin = (process.env.QA_ORIGIN || 'http://127.0.0.1:4173').replace(/\/$/, '');
const browser = await chromium.launch();
try {
  for (const width of [360, 414]) {
    const ctx = await browser.newContext({ viewport: { width, height: 800 }, hasTouch: true, isMobile: true, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    await page.goto(origin + '/recursos/ficha-historia-objeto-heredado/', { waitUntil: 'load' });
    await page.waitForTimeout(800);
    const medidas = await page.evaluate(() => [...document.querySelectorAll('.record-remove')].map((e) => { const r = e.getBoundingClientRect(); return { w: r.width, h: r.height }; }));
    assert.ok(medidas.length > 0, `${width}px: no hay botones .record-remove`);
    for (const m of medidas) assert.ok(m.w >= 43.5 && m.h >= 43.5, `${width}px: .record-remove mide ${m.w.toFixed(1)}x${m.h.toFixed(1)} (mínimo 44x44)`);
    await ctx.close();
  }
} finally {
  await browser.close();
}
console.log('.record-remove mide 44x44 en 360 y 414 px');
