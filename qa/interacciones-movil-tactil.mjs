import { chromium } from 'playwright';
import { pulsarFlotante } from './lib/flotantes.mjs';

// Interacciones tactiles en movil (360x740 y 414x896, has_touch): menu «Explorar», filtros del catalogo, orden y
// boton de compra de una ficha. Por viewport y pagina comprueba que se abren con un toque (tap), que el panel cabe
// en la pantalla, que no hay scroll horizontal con el panel abierto, que se cierran (boton y Escape) y que el scroll
// del fondo queda bloqueado mientras esta abierto. Falla (exit 1) con la lista de problemas.
// Uso: MOV_BASE=https://davidportodiaz.com node qa/interacciones-movil-tactil.mjs
const BASE = (process.env.MOV_BASE || 'https://davidportodiaz.com').replace(/\/$/, '');
const VIEWPORTS = [{ width: 360, height: 740 }, { width: 414, height: 896 }];
const RUTAS = (process.env.MOV_RUTAS || '/,/recomendaciones/,/recomendaciones/autores/,/cuaderno/que-es-el-portal-fantasy/,/herramientas/legibilidad/').split(',');
const problemas = [];
const nota = (vp, ruta, txt) => problemas.push(`${vp.width}x${vp.height} ${ruta}: ${txt}`);

const browser = await chromium.launch();
try {
  for (const vp of VIEWPORTS) {
    const ctx = await browser.newContext({ viewport: vp, hasTouch: true, isMobile: true, deviceScaleFactor: 1, locale: 'es-ES' });
    const page = await ctx.newPage();
    for (const ruta of RUTAS) {
      await page.goto(BASE + ruta, { waitUntil: 'load' });
      // la portada abre con una introduccion animada: se entra con su boton
      const entrar = page.locator('[data-intro] button, [data-intro] a').first();
      if (ruta === '/' && await entrar.isVisible().catch(() => false)) { await entrar.tap(); await page.waitForTimeout(1200); }
      await page.waitForTimeout(600);
      // --- menu Explorar
      const abrir = page.locator('[data-explore-open]').first();
      if (!(await abrir.isVisible())) { nota(vp, ruta, 'no hay boton de menu visible'); continue; }
      await abrir.tap();
      await page.waitForTimeout(1500); // termina la animacion de entrada del panel
      const exp = await abrir.getAttribute('aria-expanded');
      const dlg = page.locator('#explore-dialog');
      if (exp !== 'true') nota(vp, ruta, `menu: aria-expanded=${exp} tras tocar`);
      const m = await dlg.evaluate((d) => { const r = d.getBoundingClientRect(); const s = getComputedStyle(d); return { visible: r.width > 0 && s.visibility !== 'hidden', left: r.left, right: r.right, top: r.top, bottom: r.bottom, sw: d.scrollWidth, cw: d.clientWidth, de: document.documentElement.scrollWidth - document.documentElement.clientWidth, bodyOverflow: getComputedStyle(document.body).overflow, htmlOverflow: getComputedStyle(document.documentElement).overflow, vh: innerHeight, vw: innerWidth }; }).catch(() => null);
      if (!m || !m.visible) nota(vp, ruta, 'menu: el panel no se ve tras tocar');
      else {
        if (m.right > m.vw + 1 || m.left < -1) nota(vp, ruta, `menu: panel fuera de pantalla ${Math.round(m.left)}..${Math.round(m.right)} de ${m.vw}`);
        if (m.sw > m.cw + 1) nota(vp, ruta, `menu: contenido del panel mas ancho (${m.sw}>${m.cw})`);
        if (m.de > 0) nota(vp, ruta, `menu: scroll horizontal de pagina ${m.de}px con el menu abierto`);
        if (!/hidden|clip/.test(m.bodyOverflow + m.htmlOverflow)) {
          // si no bloquea con overflow, el fondo no debe desplazarse con un gesto
          const y0 = await page.evaluate(() => scrollY); await page.mouse.wheel(0, 400); await page.waitForTimeout(200);
          const y1 = await page.evaluate(() => scrollY); if (y1 !== y0) nota(vp, ruta, `menu: el fondo se desplaza con el menu abierto (${y0}->${y1})`);
        }
        // cada enlace del primer nivel debe ser alcanzable sin ser tapado
        const tapados = await dlg.evaluate((d) => { const out = []; for (const a of d.querySelectorAll('a[href]')) { const r = a.getBoundingClientRect(); if (!r.width || !r.height) continue; if (r.bottom < 0 || r.top > innerHeight) continue; const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); if (t && t !== a && !a.contains(t)) out.push((a.textContent || '').trim().slice(0, 25) + ' <- ' + t.tagName.toLowerCase() + '.' + String(t.className).slice(0, 30)); } return out.slice(0, 3); });
        if (tapados.length) nota(vp, ruta, `menu: enlaces tapados ${tapados.join('; ')}`);
      }
      await page.keyboard.press('Escape'); await page.waitForTimeout(400);
      if (await abrir.getAttribute('aria-expanded') !== 'false') nota(vp, ruta, 'menu: Escape no lo cierra');
      // reabrir y cerrar con el boton
      await abrir.tap(); await page.waitForTimeout(400);
      const cerrar = page.locator('[data-explore-close]').first();
      if (await cerrar.isVisible()) { await cerrar.tap(); await page.waitForTimeout(400); if (await abrir.getAttribute('aria-expanded') !== 'false') nota(vp, ruta, 'menu: el boton Cerrar no lo cierra'); }
      else nota(vp, ruta, 'menu: sin boton Cerrar visible');
      if (await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth) > 0) nota(vp, ruta, 'scroll horizontal tras cerrar el menu');
    }
    // --- catalogo: Filtrar / Ordenar
    await page.goto(BASE + '/recomendaciones/', { waitUntil: 'load' });
    await page.waitForTimeout(2500);
    const total0 = await page.locator('[data-catalogue-count]').first().innerText().catch(() => '');
    const filtrar = page.locator('[data-catalogue-refine-toggle]').first();
    await pulsarFlotante(filtrar, { gesto: 'tap' }); await page.waitForTimeout(500);
    if (await filtrar.getAttribute('aria-expanded') !== 'true') nota(vp, '/recomendaciones/', 'Filtrar no se abre con un toque');
    const panel = await page.locator('[data-catalogue-refine]').evaluate((e) => { const r = e.getBoundingClientRect(); return { visible: r.height > 0, right: r.right, vw: innerWidth, de: document.documentElement.scrollWidth - document.documentElement.clientWidth, sw: e.scrollWidth, cw: e.clientWidth }; });
    if (!panel.visible) nota(vp, '/recomendaciones/', 'panel de filtros sin altura tras abrir');
    if (panel.right > panel.vw + 1 || panel.de > 0 || panel.sw > panel.cw + 1) nota(vp, '/recomendaciones/', `panel de filtros desborda ${JSON.stringify(panel)}`);
    // un filtro de genero por toque debe cambiar el recuento
    const caja = await page.locator('[data-catalogue-refine] details[open] label:has(input[type=checkbox])').first().boundingBox();
    if (caja) {
      await page.touchscreen.tap(caja.x + caja.width / 2, caja.y + caja.height / 2);
      await page.waitForTimeout(1000);
      const total1 = await page.locator('[data-catalogue-count]').first().innerText().catch(() => '');
      if (total1 === total0) nota(vp, '/recomendaciones/', `tocar un filtro no cambia el recuento (${total0})`);
    } else nota(vp, '/recomendaciones/', 'no hay ninguna casilla de filtro visible en el panel abierto');
    // el panel es una hoja inferior: se cierra con su boton «Ver N libros»; despues los resultados deben ser visibles
    await page.locator('[data-catalogue-apply]').first().tap(); await page.waitForTimeout(800);
    if (await page.locator('[data-catalogue-refine]').isVisible()) nota(vp, '/recomendaciones/', 'el boton «Ver N libros» no cierra el panel de filtros');
    // las barras fijas no deben tapar el primer boton de compra de una tarjeta al hacer scroll hasta el
    const compra = page.locator('.catalogue-card:not([hidden]) .catalogue-buy-link').first();
    if (await compra.count()) {
      await compra.evaluate((e) => e.scrollIntoView({ block: 'center' }));
      const quien = await compra.evaluate((e) => { const r = e.getBoundingClientRect(); const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return t && t !== e && !e.contains(t) ? t.tagName.toLowerCase() + '.' + String(t.className).slice(0, 40) : null; });
      if (quien) nota(vp, '/recomendaciones/', `boton de compra tapado por ${quien}`);
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
if (problemas.length) { console.error('PROBLEMAS (' + problemas.length + '):\n' + problemas.join('\n')); process.exit(1); }
console.log('interacciones tactiles OK en', VIEWPORTS.length, 'viewports x', RUTAS.length, 'paginas + catalogo');
