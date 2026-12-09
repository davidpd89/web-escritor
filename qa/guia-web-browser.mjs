// Guía por zonas (assets/guia-web.js): en cada zona con guía propia, el botón «?» abre Driver.js y cada paso
// apunta a un bloque que existe y se ve en la página real. Si un selector deja de existir, la guía se salta ese
// paso sin avisar; este QA lo detecta comparando los pasos que se muestran con un mínimo por zona.
// Uso: GUIA_BASE_URL (o RECOMMENDATIONS_BASE_URL) con la web servida; GUIA_PAGINAS=ruta1,ruta2 limita las rutas.
import {chromium} from 'playwright';
import assert from 'node:assert/strict';

const base = process.env.GUIA_BASE_URL || process.env.RECOMMENDATIONS_BASE_URL || 'http://127.0.0.1:4173';
// Ruta → [zona, mínimo de pasos visibles en escritorio, en móvil]. En móvil el catálogo pliega los filtros en un cajón
// y la guía enseña el botón «Filtros» en lugar de los dos pasos de filtros.
const ZONAS = {
  '/atlas-literario/': ['atlas', 3, 3],
  '/convocatorias-escritores/': ['convocatorias', 3, 3],
  '/editoriales/': ['editoriales', 3, 3],
  '/recomendaciones/': ['catalogo', 5, 4],
  '/recomendaciones/autores/': ['autores', 5, 5],
  '/recomendaciones/editoriales/': ['sellos', 3, 3],
  '/recomendaciones/generos/': ['generos', 2, 2],
};
const filtro = (process.env.GUIA_PAGINAS || '').split(',').map(s => s.trim()).filter(Boolean);
const rutas = filtro.length ? filtro : Object.keys(ZONAS);
const browser = await chromium.launch({headless: true, ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? {executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH} : {})});
const fallos = [];

try {
  for (const viewport of [{width: 1280, height: 900}, {width: 390, height: 844}]) {
    for (const ruta of rutas) {
      const [zona, minEscritorio, minMovil] = ZONAS[ruta] || ['?', 2, 2];
      const minimo = viewport.width > 900 ? minEscritorio : minMovil;
      const etiqueta = `${viewport.width}px ${ruta}`;
      const context = await browser.newContext({viewport, reducedMotion: 'reduce'});
      // Sin popup de newsletter ni aviso de la guía: se abre con el botón «?».
      await context.addInitScript(() => {
        localStorage.setItem('nl-popup-ts', String(Date.now()));
        sessionStorage.setItem('dp-guia-web-v1:ahora-no', '*');
      });
      const page = await context.newPage(), errores = [];
      page.on('pageerror', e => errores.push(e.message));
      try {
        const resp = await page.goto(base + ruta, {waitUntil: 'domcontentloaded'});
        assert.ok(resp && resp.ok(), `${etiqueta}: HTTP ${resp && resp.status()}`);
        const boton = page.locator('.dp-guia-boton');
        await boton.waitFor({state: 'attached', timeout: 20000});
        if (await boton.isHidden()) await page.locator('.dp-guia-aviso [data-guia="ahora-no"]').click();
        await boton.click();
        const progreso = page.locator('.driver-popover-progress-text');
        await progreso.waitFor({timeout: 15000});
        const total = Number((await progreso.textContent()).match(/de (\d+)/)?.[1] || 0);
        assert.ok(total >= minimo, `${etiqueta}: zona ${zona} muestra ${total} pasos (mínimo ${minimo})`);
        for (let i = 1; i <= total; i++) {
          await page.waitForFunction(n => document.querySelector('.driver-popover-progress-text')?.textContent?.startsWith(`${n} de`), i);
          const paso = await page.evaluate(() => {
            const el = document.querySelector('.driver-active-element');
            const r = el?.getBoundingClientRect();
            return {titulo: document.querySelector('.driver-popover-title')?.textContent?.trim() || '',
              texto: document.querySelector('.driver-popover-description')?.textContent?.trim() || '',
              area: r ? r.width * r.height : 0};
          });
          assert.ok(paso.titulo && paso.texto, `${etiqueta}: paso ${i} sin título o texto`);
          assert.ok(paso.area > 0, `${etiqueta}: paso ${i} («${paso.titulo}») apunta a un bloque sin tamaño`);
          await page.locator(i < total ? '.driver-popover-next-btn' : '.driver-popover-next-btn, .driver-popover-done-btn').first().click();
        }
        await page.waitForFunction(() => !document.querySelector('.driver-popover'), null, {timeout: 5000});
        const visto = await page.evaluate(z => JSON.parse(localStorage.getItem('dp-guia-web-v1') || '{}')[z], zona);
        assert.equal(visto, 'visto', `${etiqueta}: al terminar no queda la zona ${zona} como vista`);
        assert.deepEqual(errores, [], `${etiqueta}: errores de página`);
        console.log(`ok ${etiqueta}: ${zona}, ${total} pasos`);
      } catch (e) {
        fallos.push(e.message);
        console.error(`FALLO ${e.message}`);
      } finally {
        await context.close();
      }
    }
  }
} finally {
  await browser.close();
}
if (fallos.length) {
  console.error(`${fallos.length} fallo(s) en la guía por zonas`);
  process.exit(1);
}
