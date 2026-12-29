// Browser contract for the five stable Explorar territories and effective
// findability of both published works. Books are children of the author camino, not
// top-level territories, but remain direct static links in the global footer
// and in /libros/ so JS is not required to discover or navigate to them.
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { createServer } from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { publicFile } from './lib/public-path.mjs';

const ROOT = process.cwd();
const MIME = new Map([
  ['.html', 'text/html; charset=utf-8'], ['.css', 'text/css; charset=utf-8'],
  ['.js', 'text/javascript; charset=utf-8'], ['.webp', 'image/webp'], ['.png', 'image/png'],
  ['.svg', 'image/svg+xml'], ['.woff2', 'font/woff2'], ['.ico', 'image/x-icon'],
]);
const server = createServer((req, res) => {
  const url = new URL(req.url, 'http://127.0.0.1');
  const clean = decodeURIComponent(url.pathname.split('?')[0]).replace(/^\/+/, '');
  const file = publicFile(ROOT, '/' + clean);
  if (!fs.existsSync(file) || !fs.statSync(file).isFile()) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { 'Content-Type': MIME.get(path.extname(file).toLowerCase()) || 'application/octet-stream' });
  res.end(fs.readFileSync(file));
});
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const ORIGIN = process.env.QA_ORIGIN || `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch({
  headless: true,
  ...(process.env.QA_CHROMIUM_EXECUTABLE_PATH ? { executablePath: process.env.QA_CHROMIUM_EXECUTABLE_PATH } : {}),
});

// Portada por caminos (#2552): Explorar abre con los tres caminos y las
// obras cuelgan de «David Porto Díaz».
const TOP_LEVEL = [
  ['/recomendaciones/', 'Busco libros para leer'],
  ['/david-porto-diaz/', 'David Porto Díaz'],
  ['/herramientas/', 'Soy escritor'],
];
const WORKS = [
  '/las-manecillas-del-recuerdo/',
  '/libros/samuel-entre-mundos/',
];

async function assertVisibleDirectWorkLinks(page, scope) {
  for (const href of WORKS) {
    const link = page.locator(`${scope} a[href="${href}"]`).first();
    assert(await link.count() > 0, `${scope}: falta enlace directo ${href}`);
    assert(await link.isVisible(), `${scope}: el enlace ${href} no es visible`);
  }
}

try {
  // A focused opener must not latch the Home masthead in compact mode.
  // Exercise both real scrolling and the scroll reset caused by dialog focus.
  for (const width of [390, 768, 1440]) {
    const context = await browser.newContext({ viewport: { width, height: 900 }, reducedMotion: 'reduce' });
    const page = await context.newPage();
    await page.addInitScript(() => sessionStorage.setItem('dp-intro-seen', '1'));
    await page.goto(`${ORIGIN}/`, { waitUntil: 'load' });
    for (const closeWith of ['button', 'Escape', 'backdrop']) {
      await page.locator('[data-explore-open]').click();
      await page.evaluate(() => window.scrollTo(0, 900));
      await page.waitForFunction(() => document.documentElement.classList.contains('lrb-compact'));
      await page.evaluate(() => window.scrollTo(0, 0));
      if (closeWith === 'button') await page.locator('[data-explore-close]').click();
      else if (closeWith === 'Escape') await page.keyboard.press('Escape');
      else {
        const bounds = await page.locator('[data-explore-dialog]').boundingBox();
        // Click the middle of the visible backdrop: with a modal open the page
        // keeps a stable scrollbar gutter, and its last pixels belong to <html>.
        const freeRight = await page.evaluate(() => document.documentElement.clientWidth);
        if (bounds.x + bounds.width < freeRight - 8) await page.mouse.click((bounds.x + bounds.width + freeRight) / 2, 450);
        else await page.locator('[data-explore-dialog]').evaluate(el => el.dispatchEvent(new MouseEvent('click', { bubbles: true })));
      }
      await page.waitForFunction(() => !document.querySelector('[data-explore-dialog]').open);
      await page.waitForFunction(() => !document.documentElement.classList.contains('lrb-compact'), null, { timeout: 2000 });
      // `visibility` va con transición: en su primer instante la cabecera aún consta como oculta.
      const recovered = await page.locator('.masthead-sticky').waitFor({ state: 'visible', timeout: 2000 }).then(() => true, () => false);
      const estado = recovered ? '' : await page.evaluate(() => {
        const el = document.querySelector('.masthead-sticky');
        const s = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        return JSON.stringify({ clases: document.documentElement.className, y: scrollY, visibility: s.visibility,
          transicion: s.transition, caja: [r.top, r.width, r.height],
          animaciones: el.getAnimations().map((a) => [a.transitionProperty, a.playState, a.currentTime]) });
      });
      assert(recovered, `${width}/${closeWith}: masthead must recover ${estado}`);
      assert(await page.locator('[data-explore-open]').isVisible(), `${width}/${closeWith}: opener must stay reachable`);
      // Continue scrolling while focus is still on the restored opener.
      await page.evaluate(() => window.scrollTo(0, 900));
      // The 80 ms restore fallback must not yank a reader who already scrolled on.
      await page.waitForTimeout(150);
      assert(await page.evaluate(() => window.scrollY > 800), `${width}/${closeWith}: scrolling right after closing is kept (actual ${await page.evaluate(() => window.scrollY)})`);
      await page.waitForFunction(() => document.documentElement.classList.contains('lrb-compact'));
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.waitForFunction(() => !document.documentElement.classList.contains('lrb-compact'), null, { timeout: 2000 });
    }
    await page.evaluate(() => window.scrollTo({ top: 900, behavior: 'instant' }));
    await page.waitForFunction(() => Math.abs(window.scrollY - 900) < 4);
    const openerBounds = await page.locator('[data-explore-open]').boundingBox();
    await page.mouse.click(openerBounds.x + openerBounds.width / 2, openerBounds.y + openerBounds.height / 2);
    await page.keyboard.press('Escape');
    await page.waitForTimeout(150);
    assert(await page.evaluate(() => Math.abs(window.scrollY - 900) < 4), `${width}: closing restores the original reading position (actual ${await page.evaluate(() => window.scrollY)})`);
    assert(await page.evaluate(() => document.activeElement.hasAttribute('data-explore-open')), `${width}: closing restores focus`);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForFunction(() => !document.documentElement.classList.contains('lrb-compact'), null, { timeout: 2000 });
    await context.close();
  }

  // Mobile + keyboard contract.
  {
    const context = await browser.newContext({ viewport: { width: 390, height: 900 }, hasTouch: true });
    const page = await context.newPage();
    await page.goto(`${ORIGIN}/`, { waitUntil: 'load' });

    // Direct one-click fallback is static and visible even outside Explorar.
    await assertVisibleDirectWorkLinks(page, 'footer.site-footer nav[aria-label="Obra"]');

    const trigger = page.locator('[data-explore-open]');
    await trigger.focus();
    await trigger.click();
    await page.waitForTimeout(80);

    const dialog = page.locator('[data-explore-dialog]');
    assert(await dialog.evaluate((el) => el.open), 'Explorar debe abrirse tras el clic');
    assert.equal(await page.locator('.explore-list').getAttribute('aria-label'), 'Destinos de la web', 'Explorar debe conservar nombre accesible');

    const rows = page.locator('.explore-list a.explore-row');
    // Fila 0: el menú lateral sustituyó al enlace de marca en la cabecera
    // (ya no hay logo/nombre clicable fuera del menú), así que "Inicio" es
    // ahora la primera fila, antes de los territorios estables.
    const first = {
      href: await rows.nth(0).getAttribute('href'),
      label: (await rows.nth(0).locator('strong').textContent())?.trim(),
    };
    assert.deepEqual(first, { href: '/recomendaciones/', label: 'Busco libros para leer' }, `la primera fila debe ser el Catálogo: ${JSON.stringify(first)}`);
    const firstFive = [];
    for (let i = 0; i < TOP_LEVEL.length; i++) {
      firstFive.push({
        href: await rows.nth(i).getAttribute('href'),
        label: (await rows.nth(i).locator('strong').textContent())?.trim(),
      });
    }
    assert.deepEqual(
      firstFive,
      TOP_LEVEL.map(([href, label]) => ({ href, label })),
      `los territorios estables deben abrir Explorar: ${JSON.stringify(firstFive)}`,
    );
    assert(!firstFive.some(({ href }) => WORKS.includes(href)), 'ningún libro individual puede ser territorio top-level');

    // Focus remains trapped in the modal; Escape closes and restores opener.
    for (let i = 0; i < 8; i++) {
      await page.keyboard.press('Tab');
      const inside = await page.evaluate(() => {
        const dialogNode = document.querySelector('[data-explore-dialog]');
        return Boolean(dialogNode && (dialogNode === document.activeElement || dialogNode.contains(document.activeElement)));
      });
      assert(inside, `el foco salió de Explorar en Tab ${i + 1}`);
    }
    await page.keyboard.press('Escape');
    await page.waitForTimeout(60);
    assert(!(await dialog.evaluate((el) => el.open)), 'Escape debe cerrar el diálogo');
    assert.equal(
      await page.evaluate(() => document.activeElement?.hasAttribute?.('data-explore-open')),
      true,
      'el foco debe volver al trigger tras Escape',
    );

    // Obras cuelga del camino «David Porto Díaz»: desplegar y un toque llega al hub.
    await trigger.click();
    await page.locator('[data-camino="author"] .explore-row__toggle').click();
    await page.locator('#explore-children-author a[href="/libros/"]').click();
    await page.waitForLoadState('load');
    assert.equal(new URL(page.url()).pathname, '/libros/', 'Obras debe navegar a /libros/ desde el camino del autor');
    await assertVisibleDirectWorkLinks(page, 'main');

    // Each canonical work is navigable from the Obras hub with a real anchor.
    for (const href of WORKS) {
      await page.goto(`${ORIGIN}/libros/`, { waitUntil: 'load' });
      const link = page.locator(`main a[href="${href}"]`).first();
      await link.click();
      await page.waitForLoadState('load');
      assert.equal(new URL(page.url()).pathname, href, `Obras no navegó correctamente a ${href}`);
    }
    await context.close();
  }

  // No-JS: Explorar itself is progressive enhancement, but both works must
  // still have visible one-click navigation and the Obras hub must expose them.
  {
    const context = await browser.newContext({ viewport: { width: 390, height: 900 }, javaScriptEnabled: false });
    const page = await context.newPage();
    await page.goto(`${ORIGIN}/`, { waitUntil: 'load' });
    await assertVisibleDirectWorkLinks(page, 'footer.site-footer nav[aria-label="Obra"]');
    await page.goto(`${ORIGIN}/libros/`, { waitUntil: 'load' });
    await assertVisibleDirectWorkLinks(page, 'main');
    await context.close();
  }

  // 320px + 200% text zoom: opening Explorar must not create horizontal
  // overflow and its author camino remains reachable.
  {
    const context = await browser.newContext({ viewport: { width: 320, height: 900 }, reducedMotion: 'reduce' });
    const page = await context.newPage();
    await page.goto(`${ORIGIN}/`, { waitUntil: 'load' });
    await page.locator('[data-explore-open]').click();
    await page.evaluate(() => { document.documentElement.style.fontSize = '200%'; });
    await page.waitForTimeout(80);
    const dimensions = await page.evaluate(() => ({
      documentScroll: document.documentElement.scrollWidth,
      documentClient: document.documentElement.clientWidth,
      dialogScroll: document.querySelector('[data-explore-dialog]')?.scrollWidth ?? 0,
      dialogClient: document.querySelector('[data-explore-dialog]')?.clientWidth ?? 0,
    }));
    assert(dimensions.documentScroll <= dimensions.documentClient + 1, `320px/200%: overflow documento ${JSON.stringify(dimensions)}`);
    assert(dimensions.dialogScroll <= dimensions.dialogClient + 1, `320px/200%: overflow diálogo ${JSON.stringify(dimensions)}`);
    assert(await page.locator('.explore-list a.explore-row[href="/david-porto-diaz/"]').isVisible(), '320px/200%: el camino del autor debe seguir visible en Explorar');
    await page.keyboard.press('Escape');
    await context.close();
  }

  console.log('explore-territories-browser: PASS');
} finally {
  await browser.close();
  await new Promise((resolve) => server.close(resolve));
}
