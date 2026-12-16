import assert from 'node:assert/strict';
import { chromium } from 'playwright';

// Un <dialog> modal abierto en móvil (menú Explorar; en /recomendaciones/ también las hojas de Filtros y Ordenar)
// no debe dejar desplazarse la página de detrás. Reproducción (samuel82): con el menú abierto, un gesto sobre el
// fondo oscuro llevaba la página de 0 a 300 px y, al llegar al final del menú, seguía hasta 3.500 px.
// Uso: QA_ORIGIN=http://127.0.0.1:4173 node qa/modal-bloquea-scroll-movil.mjs   (QA_RUTAS=/prensa.html,... para cambiar)
const origin = (process.env.QA_ORIGIN || 'http://127.0.0.1:4173').replace(/\/$/, '');
const rutas = (process.env.QA_RUTAS || '/prensa.html').split(',');
const viewports = [{ width: 360, height: 740 }, { width: 414, height: 896 }];
const browser = await chromium.launch();
const fallos = [];
try {
  for (const vp of viewports) {
    const ctx = await browser.newContext({ viewport: vp, hasTouch: true, isMobile: true, deviceScaleFactor: 1, locale: 'es-ES' });
    const page = await ctx.newPage();
    for (const ruta of rutas) {
      await page.goto(origin + ruta, { waitUntil: 'load' });
      await page.waitForTimeout(600);
      const y0 = await page.evaluate(() => scrollY);
      await page.locator('[data-explore-open]').first().tap();
      await page.waitForTimeout(1500);
      const etiqueta = `${vp.width}x${vp.height} ${ruta}`;
      await page.mouse.move(vp.width - 8, 300); // fondo oscuro a la derecha del panel
      await page.mouse.wheel(0, 300); await page.waitForTimeout(250);
      const yFondo = await page.evaluate(() => scrollY);
      if (yFondo !== y0) fallos.push(`${etiqueta}: el fondo se desplaza con el menú abierto (${y0} → ${yFondo})`);
      await page.mouse.move(80, 300); // sobre el propio panel, hasta pasar de su final
      for (let i = 0; i < 8; i++) { await page.mouse.wheel(0, 500); await page.waitForTimeout(120); }
      const yFinal = await page.evaluate(() => scrollY);
      if (yFinal !== y0) fallos.push(`${etiqueta}: al llegar al final del menú la página de detrás sigue (${y0} → ${yFinal})`);
      await page.keyboard.press('Escape'); await page.waitForTimeout(500);
      const libre = await page.evaluate(() => getComputedStyle(document.documentElement).overflow);
      if (libre === 'hidden') fallos.push(`${etiqueta}: la página sigue bloqueada tras cerrar el menú`);
      const yCierre = await page.evaluate(() => scrollY);
      if (Math.abs(yCierre - y0) > 4) fallos.push(`${etiqueta}: al cerrar el menú la página queda en ${yCierre}, no en ${y0}`);
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
assert.equal(fallos.length, 0, 'Modales sin bloqueo de scroll:\n' + fallos.join('\n'));
console.log('modal bloquea el scroll de fondo: OK en', viewports.length * rutas.length, 'casos');
